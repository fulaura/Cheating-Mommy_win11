from __future__ import annotations

import os
from typing import Any
from PIL import Image

from core.config import (
    DEFAULT_API_KEY,
    DEFAULT_DEEPSEEK_MODEL,
    DEFAULT_GEMINI_MODEL,
    DEFAULT_GEMINI_SEARCH_MODEL,
    DEFAULT_LLM,
    DEFAULT_SERVER_URL,
    is_valid_local_dev_key,
    load_app_metadata,
    load_config,
)
from core.credentials import load_credentials
from server.client_cloud import call_remote_cloud_server
from server.client_deepseek import call_local_deepseek
from server.client_gemini import call_local_gemini
from server.prompts import DEFAULT_USER_PROMPT, DEVICE_SYS_INSTRUCTION, DEVICE_USER_PROMPT
from server.schemas import normalize_device_response


def get_ai_setting(
    key: str,
    config: dict[str, Any],
    creds: dict[str, str],
    default: str = "",
) -> str:
    # 1. Check AppData credentials.mommyfile (creds) first
    for variant in (key, key.upper(), key.lower()):
        if variant in creds and str(creds[variant]).strip():
            return str(creds[variant]).strip()

    # 2. Check environment variables
    for env_key in (key, key.upper(), f"AI_{key.upper()}"):
        env_val = os.environ.get(env_key)
        if env_val and env_val.strip():
            return env_val.strip()

    # 3. Fallback to config (if configured in config.json)
    ai_cfg = config.get("ai")
    if isinstance(ai_cfg, dict):
        val = ai_cfg.get(key)
        if val is not None and str(val).strip():
            return str(val).strip()
    api_cfg = config.get("api")
    if isinstance(api_cfg, dict):
        val = api_cfg.get(key)
        if val is not None and str(val).strip():
            return str(val).strip()
    val = config.get(key)
    if val is not None and str(val).strip():
        return str(val).strip()
    return default


def get_api_key(llm: str, config: dict[str, Any], creds: dict[str, str]) -> str:
    norm_llm = "deepseek" if llm in ("deepseek", "deep-seek") else str(llm or "").lower().strip()
    if norm_llm == "deepseek":
        candidates = ("deepseek_api_key", "deepseek_api", "deepseek_key")
    elif norm_llm == "gemini":
        candidates = ("gemini_api_key", "gemini_api", "gemini_key")
    else:
        candidates = (f"{norm_llm}_api_key", f"{norm_llm}_api", f"{norm_llm}_key")

    for k in candidates:
        val = get_ai_setting(k, config, creds)
        if val:
            return val

    # Legacy single-provider 'api' setting (never fall back to 'api_key', which is the proxy server header)
    return get_ai_setting("api", config, creds)


def _normalize_server_url(raw_url: str) -> str:
    """Ensures server URLs carry a scheme (http:// for LAN/loopback, https:// otherwise)."""
    cleaned = raw_url.strip()
    low = cleaned.lower()
    if low.startswith("http://") or low.startswith("https://"):
        return cleaned
    if low.startswith(("127.", "localhost", "192.168.", "10.", "172.")):
        return f"http://{cleaned}"
    return f"https://{cleaned}"


def get_effective_ai_mode_and_url(config: dict[str, Any], creds: dict[str, str]) -> tuple[str, str]:
    access_key = get_ai_setting("access_key", config, creds, default="")
    can_use_local = is_valid_local_dev_key(access_key)

    def _resolve_candidate(raw_url: str) -> tuple[str, str]:
        if raw_url.lower() == "local":
            return ("local", "") if can_use_local else ("server", DEFAULT_SERVER_URL)
        if raw_url.lower().strip() in ("", "https://", "http://", "https", "http"):
            return "server", DEFAULT_SERVER_URL
        return "server", _normalize_server_url(raw_url)

    explicit_mode = get_ai_setting("mode", config, creds).lower().strip()
    if explicit_mode == "local":
        return ("local", "") if can_use_local else ("server", DEFAULT_SERVER_URL)

    for k in ("SERVER_URL", "server_url", "URL", "url"):
        if k in creds and str(creds[k]).strip():
            return _resolve_candidate(str(creds[k]).strip())

    ai_cfg = config.get("ai") if isinstance(config.get("ai"), dict) else {}
    for k in ("url", "server_url"):
        if k in ai_cfg and str(ai_cfg[k]).strip():
            return _resolve_candidate(str(ai_cfg[k]).strip())
        if k in config and str(config[k]).strip():
            return _resolve_candidate(str(config[k]).strip())

    return "server", DEFAULT_SERVER_URL


def solve_quiz(
    image: Image.Image | None,
    *,
    prompt: str = "",
    config: dict[str, Any],
    creds: dict[str, str],
    app_version: str = "",
    enable_google_search: bool = False,
    context: str = "",
) -> dict:
    mode, server_url = get_effective_ai_mode_and_url(config, creds)
    effective_prompt = prompt if prompt else DEFAULT_USER_PROMPT
    if context and str(context).strip():
        effective_prompt = f"{effective_prompt}\n\nContext:\n{str(context).strip()}"

    if mode == "local":
        llm = get_ai_setting("llm", config, creds, default=DEFAULT_LLM).lower().strip()
        api_key = get_api_key(llm, config, creds)
        model = get_ai_setting("model", config, creds, default="").strip()

        if llm == "gemini":
            target_model = model or (DEFAULT_GEMINI_SEARCH_MODEL if enable_google_search else DEFAULT_GEMINI_MODEL)
            print(f"Calling local Gemini API (model={target_model}, search={enable_google_search})...", flush=True)
            return call_local_gemini(
                image=image,
                prompt=effective_prompt,
                api_key=api_key,
                model=model,
                enable_google_search=enable_google_search,
            )
        elif llm in ("deepseek", "deep-seek"):
            target_model = model or DEFAULT_DEEPSEEK_MODEL
            print(f"Calling local DeepSeek API (model={target_model})...", flush=True)
            return call_local_deepseek(
                image=image,
                prompt=effective_prompt,
                api_key=api_key,
                model=target_model,
            )
        else:
            raise ValueError(f"Unknown llm {llm!r}. Supported values are 'gemini' or 'deepseek'.")

    # Mode == "server"
    search_desc = " with Google Search" if enable_google_search else ""
    print(f"Calling remote server{search_desc} ({server_url})...", flush=True)

    client_api_key = str(creds.get("API_KEY") or "").strip() or DEFAULT_API_KEY
    access_key = creds.get("ACCESS_KEY", "")
    eff_version = str(app_version or "").strip() or load_app_metadata()[1]

    return call_remote_cloud_server(
        server_url,
        api_key=client_api_key,
        access_key=access_key,
        app_version=eff_version,
        image=image,
        prompt=effective_prompt,
        enable_google_search=enable_google_search,
    )


def solve_device_query(
    image: Image.Image | None,
    *,
    prompt: str = "",
    config: dict[str, Any] | None = None,
    creds: dict[str, str] | None = None,
    app_version: str = "",
    device_context: str = "",
) -> dict[str, Any]:
    """
    Solves test questions received from the ESP32 device ("Mommy Tool").
    Returns normalized dictionary:
    {
        "number": int,   # Question number if visible (0 if none)
        "option": int,   # 1-based option index (1=A, 2=B, 3=C...)
        "answer": str    # Answer text
    }
    """
    cfg = config if config is not None else load_config()
    cr = creds if creds is not None else load_credentials()

    eff_device_ctx = (
        device_context
        if device_context
        else cfg.get("device", {}).get("device_context", "")
    )
    eff_device_ctx = str(eff_device_ctx).strip()

    base_prompt = prompt.strip() if prompt and prompt.strip() else DEVICE_USER_PROMPT
    if eff_device_ctx:
        effective_prompt = f"{base_prompt}\n\nDevice Context:\n{eff_device_ctx}"
    else:
        effective_prompt = base_prompt

    mode, server_url = get_effective_ai_mode_and_url(cfg, cr)
    raw_result: dict[str, Any] = {}

    if mode == "local":
        llm = get_ai_setting("llm", cfg, cr, default=DEFAULT_LLM).lower().strip()
        api_key = get_api_key(llm, cfg, cr)
        model = get_ai_setting("model", cfg, cr, default="").strip()

        if llm == "gemini":
            from google import genai
            target_model = model or DEFAULT_GEMINI_MODEL
            print(f"[Device Pipeline] Calling local Gemini API (model={target_model})...", flush=True)

            device_schema = genai.types.Schema(
                type=genai.types.Type.OBJECT,
                required=["option", "answer"],
                properties={
                    "question": genai.types.Schema(type=genai.types.Type.STRING),
                    "number": genai.types.Schema(type=genai.types.Type.INTEGER),
                    "option": genai.types.Schema(type=genai.types.Type.INTEGER),
                    "answer": genai.types.Schema(type=genai.types.Type.STRING),
                },
            )

            raw_result = call_local_gemini(
                image=image,
                prompt=effective_prompt,
                api_key=api_key,
                model=target_model,
                enable_google_search=False,
                system_instruction=DEVICE_SYS_INSTRUCTION,
                response_schema=device_schema,
            )
        elif llm in ("deepseek", "deep-seek"):
            target_model = model or DEFAULT_DEEPSEEK_MODEL
            print(f"[Device Pipeline] Calling local DeepSeek API (model={target_model})...", flush=True)
            dev_cfg = cfg.get("device", {}) if isinstance(cfg, dict) else {}
            max_tokens = int(dev_cfg.get("max_tokens", 16384) or 16384)
            timeout = int(dev_cfg.get("timeout", 90) or 90)
            raw_result = call_local_deepseek(
                image=image,
                prompt=effective_prompt,
                api_key=api_key,
                model=target_model,
                system_instruction=DEVICE_SYS_INSTRUCTION,
                max_tokens=max_tokens,
                timeout=timeout,
            )
        else:
            raise ValueError(f"Unknown llm {llm!r}. Supported values are 'gemini' or 'deepseek'.")
    else:
        # Remote Cloud Run server
        print(f"[Device Pipeline] Calling remote cloud server ({server_url})...", flush=True)
        client_api_key = str(cr.get("API_KEY") or "").strip() or DEFAULT_API_KEY
        access_key = cr.get("ACCESS_KEY", "")
        eff_version = str(app_version or "").strip() or load_app_metadata()[1]

        cloud_prompt = f"{DEVICE_SYS_INSTRUCTION}\n\n{effective_prompt}"
        raw_result = call_remote_cloud_server(
            server_url,
            api_key=client_api_key,
            access_key=access_key,
            app_version=eff_version,
            image=image,
            prompt=cloud_prompt,
            enable_google_search=False,
        )

    normalized = normalize_device_response(raw_result)
    return normalized


def warmup_ai_connection(config: dict[str, Any], creds: dict[str, str]) -> None:
    """Pre-warms the active AI client or HTTP/TLS connection pool in the background."""
    try:
        mode, server_url = get_effective_ai_mode_and_url(config, creds)
        if mode == "local":
            llm = get_ai_setting("llm", config, creds, default=DEFAULT_LLM).lower().strip()
            api_key = get_api_key(llm, config, creds)
            if llm == "gemini" and api_key:
                from server.client_gemini import _get_local_gemini_client

                _get_local_gemini_client(api_key)
            elif llm in ("deepseek", "deep-seek"):
                from server.client_deepseek import get_deepseek_session

                get_deepseek_session()
        elif server_url:
            from server.client_cloud import get_cloud_session

            session = get_cloud_session()
            session.get(server_url, timeout=3)
    except Exception:
        pass

