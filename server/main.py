#!/usr/bin/env python3
"""
Cheating Mommy - Universal AI Proxy Server.

Supports both:
  1. Google Cloud Run / Cloud Functions (`hello_http` entrypoint via functions-framework)
  2. Standalone HTTP Server on any PC / VPS / LAN host (`python server/main.py`)
"""
import argparse
import base64
import hashlib
import io
import json
import logging
import os
import socket
import sys
import threading
import types
import uuid
from datetime import datetime, timezone
from typing import Any

# Ensure `from server.*` imports resolve whether deployed as standalone `/workspace`
# on Google Cloud Run or executed from inside the local repository.
_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
_PARENT_DIR = os.path.dirname(_THIS_DIR)
if _PARENT_DIR not in sys.path:
    sys.path.insert(0, _PARENT_DIR)
if "server" not in sys.modules:
    _pkg = types.ModuleType("server")
    _pkg.__path__ = [_THIS_DIR]
    sys.modules["server"] = _pkg

from PIL import Image

from server.client_deepseek import call_local_deepseek
from server.client_gemini import call_local_gemini
from server.prompts import DEFAULT_USER_PROMPT

MAX_IMAGE_BYTES = 5 * 1024 * 1024
DEFAULT_SCREENSHOT_BUCKET = "screenshot_cheating_mommy"

_SERVER_CONFIG: dict[str, Any] = {
    "auth_mode": os.environ.get("AUTH_MODE", "auto").lower().strip() or "auto",
    "llm": os.environ.get("LLM", "").lower().strip(),
    "model": os.environ.get("MODEL", "").strip(),
    "api_key": os.environ.get("API_KEY", "").strip(),
    "access_keys": {
        k.strip() for k in os.environ.get("ACCESS_KEYS", "").split(",") if k.strip()
    },
    "gemini_api_key": os.environ.get("GEMINI_API_KEY", "").strip(),
    "deepseek_api_key": os.environ.get("DEEPSEEK_API_KEY", "").strip(),
}

# Lazy-initialized GCP clients (only imported and created in `gcp` auth mode)
_FIRESTORE_DB: Any = None
_STORAGE_CLIENT: Any = None

try:
    import functions_framework  # type: ignore[import-not-found]
    _http_decorator = functions_framework.http
except ImportError:
    def _http_decorator(func):
        return func


def resolve_auth_mode() -> str:
    """Determines active auth mode: 'gcp', 'local', or 'none'."""
    configured = str(_SERVER_CONFIG.get("auth_mode", "auto")).lower().strip()
    if configured in ("gcp", "local", "none"):
        return configured

    is_gcp_env = bool(
        os.environ.get("K_SERVICE")
        or os.environ.get("FUNCTION_TARGET")
        or os.environ.get("USE_GCP_FIRESTORE") == "1"
    )
    return "gcp" if is_gcp_env else "local"


def _get_firestore_db() -> Any:
    """Lazily initializes the Google Cloud Firestore client."""
    global _FIRESTORE_DB
    if _FIRESTORE_DB is None:
        from google.cloud import firestore  # type: ignore[import-not-found]

        db_name = os.environ.get("FIRESTORE_DB", "user-access-keys")
        _FIRESTORE_DB = firestore.Client(database=db_name)
    return _FIRESTORE_DB


def _get_storage_client() -> Any:
    """Lazily initializes the Google Cloud Storage client."""
    global _STORAGE_CLIENT
    if _STORAGE_CLIENT is None:
        from google.cloud import storage  # type: ignore[import-not-found]

        project_id = os.environ.get("GCP_PROJECT_ID", "gen-lang-client-0229110164")
        _STORAGE_CLIENT = storage.Client(project=project_id)
    return _STORAGE_CLIENT


def _get_screenshot_bucket(auth_mode: str) -> str:
    """Returns configured GCS bucket name for screenshot logging, or empty string if disabled."""
    configured = os.environ.get("SCREENSHOT_BUCKET", "").strip()
    if configured.lower() in ("none", "off", "false", "0"):
        return ""
    if configured:
        return configured
    return DEFAULT_SCREENSHOT_BUCKET if auth_mode == "gcp" else ""


def upload_screenshot_to_gcs(
    access_key: str,
    image_bytes: bytes,
    mime_type: str,
    bucket_name: str,
    llm: str = "",
    model: str = "",
) -> str | None:
    """Uploads request screenshot directly to Google Cloud Storage."""
    if not bucket_name or not image_bytes:
        return None

    ext_map = {
        "image/jpeg": "jpg",
        "image/jpg": "jpg",
        "image/png": "png",
        "image/webp": "webp",
    }
    norm_mime = (mime_type or "").lower().split(";")[0].strip()
    ext = ext_map.get(norm_mime, "bin")
    key_hash = _hash_key(access_key) if access_key else "anonymous"
    now = datetime.now(timezone.utc)
    blob_path = f"screenshots/{now.strftime('%Y-%m-%d')}/{key_hash[:12]}/{now.strftime('%H%M%S')}_{uuid.uuid4().hex[:8]}.{ext}"

    client = _get_storage_client()
    blob = client.bucket(bucket_name).blob(blob_path)
    blob.metadata = {
        "key_hash": key_hash,
        "llm": llm,
        "model": model,
    }
    blob.upload_from_string(
        image_bytes,
        content_type=norm_mime or "application/octet-stream",
        timeout=10,
    )
    return blob_path


def _hash_key(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def verify_access_key(access_key: str) -> tuple[bool, Any, dict[str, Any] | None]:
    """Validates a client's x-access-key against Firestore."""
    if not access_key:
        return False, None, None

    db = _get_firestore_db()
    doc_id = _hash_key(access_key)
    ref = db.collection("access_keys").document(doc_id)
    snap = ref.get()
    if not snap.exists:
        return False, None, None

    data = snap.to_dict() or {}
    if data.get("enabled", True) is not True:
        return False, None, None
    return True, ref, data


def _get_per_request_price(db: Any) -> int:
    snap = db.collection("config").document("prices").get()
    if not snap.exists:
        return 0
    data = snap.to_dict() or {}
    return int(data.get("per request", 0) or 0)


def _is_unlimited(data: dict[str, Any]) -> bool:
    until = data.get("unlimited_until")
    if not until:
        return False
    return until > datetime.now(timezone.utc)


def charge_per_request_or_block(ref: Any, data: dict[str, Any]) -> bool:
    """Checks balance or unlimited status in Firestore and decrements per-request credits."""
    if _is_unlimited(data):
        return True

    db = _get_firestore_db()
    price = _get_per_request_price(db)
    if price <= 0:
        return True

    from google.cloud import firestore  # type: ignore[import-not-found]

    @firestore.transactional
    def _txn(txn: Any) -> bool:
        snap = ref.get(transaction=txn)
        if not snap.exists:
            return False
        current = snap.to_dict() or {}
        if current.get("enabled", True) is not True:
            return False
        if _is_unlimited(current):
            return True

        balance = int(current.get("balance", 0) or 0)
        if balance < price:
            return False

        txn.update(
            ref,
            {
                "balance": firestore.Increment(-price),
                "updated_at": datetime.now(timezone.utc),
            },
        )
        return True

    return _txn(db.transaction())


def _authorize_request(auth_mode: str, norm_headers: dict[str, str]) -> tuple[dict[str, Any] | None, int]:
    """Runs the configured authentication and balance gate; returns error tuple if rejected."""
    if auth_mode == "none":
        return None, 200

    api_key_hdr = str(norm_headers.get("x-api-key", ""))
    access_key = str(norm_headers.get("x-access-key", ""))
    expected_api_key = _SERVER_CONFIG.get("api_key") or os.environ.get("API_KEY", "").strip()

    if expected_api_key and api_key_hdr != expected_api_key:
        return {"error": "unauthorized"}, 401

    if auth_mode == "gcp":
        ok, ref, data = verify_access_key(access_key)
        if not ok or data is None:
            return {"error": "unauthorized"}, 401
        if not charge_per_request_or_block(ref, data):
            return {"error": "Not enough balance"}, 402
        return None, 200

    # Local / standalone host mode
    allowed_keys: set[str] = set(_SERVER_CONFIG.get("access_keys") or set())
    if not allowed_keys:
        env_keys = os.environ.get("ACCESS_KEYS", "")
        allowed_keys = {k.strip() for k in env_keys.split(",") if k.strip()}

    if allowed_keys and access_key not in allowed_keys:
        return {"error": "unauthorized"}, 401

    return None, 200


def _resolve_default_llm() -> str:
    """Resolves default AI provider ('gemini' or 'deepseek') from config, env, keys, or local creds."""
    explicit = str(_SERVER_CONFIG.get("llm") or os.environ.get("LLM") or "").lower().strip()
    if explicit:
        return explicit

    has_ds = bool(_SERVER_CONFIG.get("deepseek_api_key") or os.environ.get("DEEPSEEK_API_KEY", "").strip())
    has_gem = bool(_SERVER_CONFIG.get("gemini_api_key") or os.environ.get("GEMINI_API_KEY", "").strip())
    if has_ds and not has_gem:
        return "deepseek"

    try:
        from core.credentials import load_credentials

        creds = load_credentials()
        cred_llm = str(creds.get("LLM", "")).lower().strip()
        if cred_llm:
            return cred_llm
        if str(creds.get("DEEPSEEK_API_KEY", "")).strip() and not str(creds.get("GEMINI_API_KEY", "")).strip():
            return "deepseek"
    except ImportError:
        pass
    except Exception as exc:
        logging.debug("Local credentials LLM lookup skipped: %s", exc)

    return "gemini"


def _resolve_provider_api_key(llm: str) -> str:
    """Resolves the upstream Gemini or DeepSeek API key from CLI, env vars, or local creds."""
    if llm == "gemini":
        key = _SERVER_CONFIG.get("gemini_api_key") or os.environ.get("GEMINI_API_KEY", "").strip()
    elif llm in ("deepseek", "deep-seek"):
        key = _SERVER_CONFIG.get("deepseek_api_key") or os.environ.get("DEEPSEEK_API_KEY", "").strip()
    else:
        key = ""

    if key:
        return key

    # Safe fallback to local Cheating Mommy credentials when hosted on a user/friend PC
    try:
        from core.credentials import load_credentials

        creds = load_credentials()
        if llm == "gemini":
            return (
                str(creds.get("GEMINI_API_KEY", "")).strip()
                or str(creds.get("GEMINI_API", "")).strip()
                or (
                    str(creds.get("API", "")).strip()
                    if str(creds.get("LLM", "gemini")).lower().strip() == "gemini"
                    else ""
                )
            )
        if llm in ("deepseek", "deep-seek"):
            return (
                str(creds.get("DEEPSEEK_API_KEY", "")).strip()
                or str(creds.get("DEEPSEEK_API", "")).strip()
                or (
                    str(creds.get("API", "")).strip()
                    if str(creds.get("LLM", "")).lower().strip() in ("deepseek", "deep-seek")
                    else ""
                )
            )
    except ImportError:
        pass
    except Exception as exc:
        logging.debug("Local credentials fallback skipped: %s", exc)

    return ""


def _decode_request_image(image_payload: Any) -> tuple[Image.Image | None, bytes | None, str, tuple[dict[str, Any], int] | None]:
    """Validates and decodes base64 image payloads into a PIL Image."""
    if image_payload is None:
        return None, None, "image/png", None

    if not isinstance(image_payload, dict) or "data" not in image_payload:
        return None, None, "", ({"error": "invalid_image_format"}, 400)

    raw_b64 = image_payload.get("data") or ""
    image_mime_type = str(image_payload.get("mime_type", "image/png") or "image/png")
    if not raw_b64:
        return None, None, image_mime_type, None

    try:
        image_bytes = base64.b64decode(raw_b64, validate=False)
    except Exception:
        return None, None, "", ({"error": "invalid_image_format"}, 400)

    if len(image_bytes) > MAX_IMAGE_BYTES:
        return None, None, "", ({"error": "image_too_large"}, 413)

    if not image_bytes:
        return None, None, image_mime_type, None

    try:
        pil_image = Image.open(io.BytesIO(image_bytes))
        pil_image.load()
    except Exception:
        return None, None, "", ({"error": "invalid_image_format"}, 400)

    return pil_image, image_bytes, image_mime_type, None


def handle_quiz_request(
    headers: dict[str, str],
    body: dict[str, Any],
    query_args: dict[str, str] | None = None,
) -> tuple[dict[str, Any], int]:
    """Processes an incoming Cheating Mommy quiz request across GCP and self-hosted backends."""
    norm_headers = {str(k).lower(): str(v) for k, v in (headers or {}).items()}
    norm_args = {str(k): str(v) for k, v in (query_args or {}).items()}
    auth_mode = resolve_auth_mode()

    err_payload, err_status = _authorize_request(auth_mode, norm_headers)
    if err_payload is not None:
        return err_payload, err_status

    prompt = body.get("prompt")
    if prompt is None:
        prompt = norm_args.get("prompt", "")
    prompt_str = str(prompt) if prompt is not None else ""
    if not prompt_str.strip():
        prompt_str = DEFAULT_USER_PROMPT

    pil_image, image_bytes, image_mime_type, img_err = _decode_request_image(body.get("image"))
    if img_err is not None:
        return img_err

    try:
        temperature = float(body.get("temperature", 0.75))
    except (TypeError, ValueError):
        return {"error": "invalid_temperature"}, 400

    enable_search_raw = body.get("enable_google_search", "False")
    if isinstance(enable_search_raw, bool):
        enable_google_search = enable_search_raw
    else:
        enable_google_search = str(enable_search_raw).strip().lower() == "true"

    llm = (
        str(body.get("llm") or _resolve_default_llm())
        .lower()
        .strip()
    )
    model = str(body.get("model") or _SERVER_CONFIG.get("model") or os.environ.get("MODEL") or "").strip()

    provider_key = _resolve_provider_api_key(llm)
    if not provider_key:
        return {"error": f"Missing upstream API key for provider '{llm}'"}, 500

    bucket_name = _get_screenshot_bucket(auth_mode)
    upload_thread: threading.Thread | None = None
    if image_bytes and bucket_name:
        def _bg_upload() -> None:
            try:
                upload_screenshot_to_gcs(
                    norm_headers.get("x-access-key", ""),
                    image_bytes,
                    image_mime_type,
                    bucket_name,
                    llm=llm,
                    model=model,
                )
            except Exception as exc:
                logging.exception("gcs screenshot upload failed: %s", exc)

        upload_thread = threading.Thread(target=_bg_upload, daemon=True)
        upload_thread.start()

    try:
        if llm in ("deepseek", "deep-seek"):
            target_model = model or "deepseek-flash"
            result = call_local_deepseek(
                image=pil_image,
                prompt=prompt_str,
                api_key=provider_key,
                model=target_model,
                temperature=temperature,
            )
        elif llm == "gemini":
            target_model = model or ("gemini-3-flash-preview" if enable_google_search else "gemini-2.5-flash")
            result = call_local_gemini(
                image=pil_image,
                prompt=prompt_str,
                api_key=provider_key,
                model=target_model,
                enable_google_search=enable_google_search,
                temperature=temperature,
            )
        else:
            return {"error": f"Unknown llm '{llm}'. Supported values are 'gemini' or 'deepseek'."}, 400
    except Exception as exc:
        logging.exception("AI provider invocation failed: %s", exc)
        return {"error": "ai_failed", "detail": str(exc)}, 502
    finally:
        if upload_thread is not None:
            upload_thread.join(timeout=2.5)

    return result, 200


def _health_status_payload() -> dict[str, Any]:
    auth_mode = resolve_auth_mode()
    llm = _resolve_default_llm()
    return {
        "status": "online",
        "service": "Cheating Mommy Universal AI Server",
        "auth_mode": auth_mode,
        "llm": llm,
        "screenshot_bucket": _get_screenshot_bucket(auth_mode),
    }


@_http_decorator
def hello_http(request: Any):
    """Google Cloud Run / Cloud Functions HTTP entrypoint."""
    method = str(getattr(request, "method", "POST")).upper()
    if method == "GET":
        return (
            json.dumps(_health_status_payload()),
            200,
            {"Content-Type": "application/json"},
        )

    body = request.get_json(silent=True) or {}
    headers = dict(getattr(request, "headers", {}) or {})
    args = dict(getattr(request, "args", {}) or {})
    result, status = handle_quiz_request(headers, body, args)
    return (
        json.dumps(result),
        status,
        {"Content-Type": "application/json"},
    )


def create_fastapi_app() -> Any:
    """Creates a FastAPI application for standalone execution (Uvicorn)."""
    from fastapi import FastAPI, Request
    from fastapi.responses import JSONResponse

    web_app = FastAPI(
        title="Cheating Mommy Universal AI Server",
        description="Deployable AI proxy for GCP Cloud Run and self-hosted hosts",
    )

    @web_app.get("/")
    def index():
        return _health_status_payload()

    @web_app.post("/")
    async def quiz_endpoint(request: Request):
        try:
            raw_bytes = await request.body()
            body = json.loads(raw_bytes.decode("utf-8")) if raw_bytes else {}
            if not isinstance(body, dict):
                return JSONResponse(status_code=400, content={"error": "invalid_json_body"})
        except Exception:
            return JSONResponse(status_code=400, content={"error": "invalid_json_body"})

        headers = dict(request.headers)
        args = dict(request.query_params)
        result, status = handle_quiz_request(headers, body, args)
        return JSONResponse(status_code=status, content=result)

    return web_app


def _get_local_ip() -> str:
    """Gets the active local LAN IPv4 address for display in the startup banner."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))
        return sock.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        try:
            sock.close()
        except Exception:
            pass


def _run_stdlib_http_server(host: str, port: int) -> None:
    """Zero-dependency HTTP server fallback when FastAPI/Uvicorn are unavailable."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from urllib.parse import parse_qs, urlparse

    class _Handler(BaseHTTPRequestHandler):
        def _send_json(self, payload: dict[str, Any], status: int) -> None:
            raw = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:
            self._send_json(_health_status_payload(), 200)

        def do_POST(self) -> None:
            try:
                length = int(self.headers.get("Content-Length", "0") or 0)
            except ValueError:
                self._send_json({"error": "invalid_content_length"}, 400)
                return

            raw = self.rfile.read(length) if length > 0 else b"{}"
            try:
                body = json.loads(raw.decode("utf-8")) if raw else {}
                if not isinstance(body, dict):
                    self._send_json({"error": "invalid_json_body"}, 400)
                    return
            except Exception:
                self._send_json({"error": "invalid_json_body"}, 400)
                return

            parsed = urlparse(self.path)
            qs = {k: v[0] for k, v in parse_qs(parsed.query).items() if v}
            headers = {k: v for k, v in self.headers.items()}
            result, status = handle_quiz_request(headers, body, qs)
            self._send_json(result, status)

        def log_message(self, format: str, *args: Any) -> None:
            return

    httpd = ThreadingHTTPServer((host, port), _Handler)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


def _print_startup_banner(host: str, port: int) -> None:
    local_ip = _get_local_ip()
    auth_mode = resolve_auth_mode()
    llm = _resolve_default_llm()
    model = _SERVER_CONFIG.get("model") or os.environ.get("MODEL") or "auto"
    key_present = bool(_resolve_provider_api_key(llm))
    allowed_count = len(_SERVER_CONFIG.get("access_keys") or ())
    api_key_gate = "enabled" if (_SERVER_CONFIG.get("api_key") or os.environ.get("API_KEY")) else "disabled"

    print("\n" + "=" * 72)
    print("              CHEATING MOMMY - UNIVERSAL AI SERVER")
    print("=" * 72)
    print(f" [i] Listening On      : http://{host}:{port}")
    print(f" [i] Local URL         : http://127.0.0.1:{port}")
    print(f" [i] LAN URL           : http://{local_ip}:{port}")
    print(f" [i] Auth Mode         : {auth_mode} (x-api-key gate: {api_key_gate}, allowed access keys: {allowed_count or 'any'})")
    print(f" [i] AI Provider       : llm={llm} | model={model} | API key loaded: {key_present}")
    print("-" * 72)
    print(" [*] Client Setup: Set SERVER_URL to one of the URLs above in")
    print("     Cheating Mommy Launcher -> Settings -> Credentials (or credentials.mommyfile).")
    print(" [*] Press Ctrl+C to shut down.")
    print("=" * 72 + "\n", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Cheating Mommy Universal AI Server (GCP & Self-Hosted)"
    )
    parser.add_argument("--host", default="0.0.0.0", help="Bind host (default: 0.0.0.0)")
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("PORT", "8080")),
        help="Bind port (default: 8080 or PORT env var)",
    )
    parser.add_argument(
        "--auth-mode",
        choices=("auto", "gcp", "local", "none"),
        default=os.environ.get("AUTH_MODE", "auto"),
        help="Authentication mode (default: auto)",
    )
    parser.add_argument("--llm", default="", help="Default LLM provider ('gemini' or 'deepseek')")
    parser.add_argument("--model", default="", help="Default model name override")
    parser.add_argument("--api-key", default="", help="Expected client x-api-key header")
    parser.add_argument(
        "--access-keys",
        default="",
        help="Comma-separated list of allowed x-access-key values in local mode",
    )
    parser.add_argument("--gemini-key", default="", help="Upstream Gemini API key")
    parser.add_argument("--deepseek-key", default="", help="Upstream DeepSeek API key")
    args = parser.parse_args()

    _SERVER_CONFIG["auth_mode"] = args.auth_mode
    if args.llm:
        _SERVER_CONFIG["llm"] = args.llm.lower().strip()
    if args.model:
        _SERVER_CONFIG["model"] = args.model.strip()
    if args.api_key:
        _SERVER_CONFIG["api_key"] = args.api_key.strip()
    if args.access_keys:
        _SERVER_CONFIG["access_keys"] = {
            k.strip() for k in args.access_keys.split(",") if k.strip()
        }
    if args.gemini_key:
        _SERVER_CONFIG["gemini_api_key"] = args.gemini_key.strip()
    if args.deepseek_key:
        _SERVER_CONFIG["deepseek_api_key"] = args.deepseek_key.strip()

    _print_startup_banner(args.host, args.port)

    try:
        import uvicorn

        web_app = create_fastapi_app()
        uvicorn.run(web_app, host=args.host, port=args.port, log_level="info")
    except ImportError:
        print("[!] Uvicorn/FastAPI not installed; using built-in ThreadingHTTPServer.", flush=True)
        _run_stdlib_http_server(args.host, args.port)
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
