from __future__ import annotations

import asyncio
import html
import json
import os
import secrets
import socket
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable

import websockets

from core.credentials import get_appdata_dir
from core.security import get_device_id

ACTION_KEYS: tuple[str, ...] = (
    "toggle_commands",
    "window_visibility",
    "answer_key",
    "copy_key",
    "type_key",
    "info_key",
    "context_key",
)

ACTION_META: dict[str, dict[str, str]] = {
    "answer_key": {"title": "Find & Click Answer", "short": "Answer", "hint": "OCR + AI click"},
    "copy_key": {"title": "Copy Answer", "short": "Copy", "hint": "AI to clipboard"},
    "type_key": {"title": "Solve & Type Answer", "short": "Type", "hint": "AI natural typing"},
    "info_key": {"title": "Log Answer", "short": "Info", "hint": "Overlay log only"},
    "context_key": {"title": "Context Window", "short": "Context", "hint": "Toggle context prompt"},
    "window_visibility": {"title": "Window Visibility", "short": "Window", "hint": "Show / hide overlay"},
    "toggle_commands": {"title": "Toggle Commands", "short": "Lock", "hint": "Arm / disarm triggers"},
}

DEFAULT_RELAY_URL = "https://telegram-bot-tzmixqkmzq-ew.a.run.app"


def get_lan_ip() -> str:
    """Returns the primary local network IPv4 address using a non-blocking UDP probe."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.settimeout(0.3)
        sock.connect(("8.8.8.8", 80))
        ip = str(sock.getsockname()[0] or "").strip()
        if ip and not ip.startswith("127."):
            return ip
    except OSError:
        pass
    finally:
        try:
            sock.close()
        except Exception:
            pass
    return "127.0.0.1"


def parse_external_triggers_config(config: dict[str, Any] | None) -> dict[str, Any]:
    """Parses `external_triggers` config section into clean lists and connection settings."""
    cfg = (config or {}).get("external_triggers")
    if not isinstance(cfg, dict):
        cfg = {}

    actions_raw = cfg.get("actions")
    if not isinstance(actions_raw, dict):
        actions_raw = {}

    direct_actions: list[str] = []
    server_actions: list[str] = []
    for key in ACTION_KEYS:
        entry = actions_raw.get(key)
        if not isinstance(entry, dict):
            continue
        if bool(entry.get("direct", False)):
            direct_actions.append(key)
        if bool(entry.get("server", False)):
            server_actions.append(key)

    direct_cfg = cfg.get("direct") if isinstance(cfg.get("direct"), dict) else {}
    try:
        direct_port = int(direct_cfg.get("port", 8765))
    except (TypeError, ValueError):
        direct_port = 8765
    if direct_port < 1024 or direct_port > 65535:
        direct_port = 8765
    auto_close_qr = bool(direct_cfg.get("auto_close_qr", True))

    server_cfg = cfg.get("server") if isinstance(cfg.get("server"), dict) else {}
    server_url = str(server_cfg.get("url") or "").strip().rstrip("/")
    if not server_url:
        server_url = DEFAULT_RELAY_URL

    return {
        "direct_actions": direct_actions,
        "server_actions": server_actions,
        "direct_port": direct_port,
        "auto_close_qr": auto_close_qr,
        "server_url": server_url,
    }


def _render_direct_html(actions: list[str], token: str) -> str:
    buttons_html = []
    for act in actions:
        meta = ACTION_META.get(act, {"title": act, "short": act, "hint": ""})
        is_primary = act == "answer_key"
        buttons_html.append(
            f'<button class="btn trigger-btn {"accent" if is_primary else ""}" type="button" data-act="{html.escape(act)}">'
            f'<span><span class="t-title">{html.escape(meta["title"])}</span>'
            f'<span class="t-hint">{html.escape(meta["hint"])}</span></span>'
            f'<span class="t-tag">{html.escape(meta["short"])}</span>'
            f"</button>"
        )
    buttons_block = "\n".join(buttons_html) or '<div class="empty">No Direct actions enabled.</div>'

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no" />
  <title>Cheating Mommy Direct Remote</title>
  <style>
    :root {{
      --bg: #08090a; --surface: #0f1011; --surface-2: #161718;
      --border: #23252a; --border-strong: #383b3f;
      --text: #ffffff; --hint: #8a8f98; --brand: #6c7ee1;
      --brand-soft: rgba(108, 126, 225, 0.14);
      --ok: #27a644; --ok-soft: rgba(39, 166, 68, 0.14);
    }}
    * {{ box-sizing: border-box; -webkit-tap-highlight-color: transparent; }}
    html, body {{
      margin: 0; padding: 0; width: 100%; overflow-x: clip;
      background: var(--bg); color: var(--text);
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      touch-action: pan-y;
    }}
    .wrap {{ max-width: 460px; margin: 0 auto; padding: 20px 16px 36px; display: flex; flex-direction: column; gap: 14px; }}
    .head {{ display: flex; align-items: center; justify-content: space-between; gap: 10px; }}
    .title {{ font-size: 17px; font-weight: 600; }}
    .sub {{ font-size: 12.5px; color: var(--hint); }}
    .badge {{
      display: inline-flex; align-items: center; gap: 6px; padding: 4px 10px;
      border-radius: 999px; font-size: 12px; font-weight: 500;
      background: var(--ok-soft); color: var(--ok);
    }}
    .badge-dot {{ width: 6px; height: 6px; border-radius: 50%; background: currentColor; }}
    .card {{
      background: var(--surface); border: 1px solid var(--border);
      border-radius: 14px; padding: 14px; display: flex; flex-direction: column; gap: 10px;
    }}
    .trigger-btn {{
      width: 100%; background: var(--surface-2); border: 1px solid var(--border-strong);
      color: var(--text); padding: 15px 16px; border-radius: 12px; text-align: left;
      display: flex; align-items: center; justify-content: space-between; gap: 10px; cursor: pointer;
      font-family: inherit;
    }}
    .trigger-btn.accent {{ background: var(--brand-soft); border-color: var(--brand); }}
    .trigger-btn:active {{ transform: scale(0.98); opacity: 0.86; }}
    .trigger-btn:disabled {{ opacity: 0.5; cursor: default; }}
    .t-title {{ font-size: 15px; font-weight: 600; display: block; }}
    .t-hint {{ font-size: 12px; color: var(--hint); display: block; margin-top: 2px; }}
    .t-tag {{ font-size: 11px; color: var(--brand); background: rgba(108,126,225,0.12); padding: 3px 8px; border-radius: 999px; }}
    .toast {{
      position: fixed; left: 50%; bottom: 24px; transform: translateX(-50%) translateY(10px);
      background: #1c1d21; border: 1px solid var(--border-strong); color: #fff;
      padding: 10px 16px; border-radius: 999px; font-size: 13px; opacity: 0; pointer-events: none;
      transition: opacity 0.16s ease, transform 0.16s ease;
    }}
    .toast.show {{ opacity: 1; transform: translateX(-50%) translateY(0); }}
    .empty {{ text-align: center; color: var(--hint); padding: 16px; font-size: 13.5px; }}
  </style>
</head>
<body>
  <div class="wrap">
    <div class="head">
      <div>
        <div class="title">Cheating Mommy</div>
        <div class="sub">Direct Local Remote</div>
      </div>
      <span class="badge"><span class="badge-dot"></span>LAN Connected</span>
    </div>
    <div class="card">{buttons_block}</div>
  </div>
  <div class="toast" id="toast"></div>
  <script>
    (function () {{
      const TOKEN = {json.dumps(token)};
      const toastEl = document.getElementById("toast");
      let tmr = null;
      function showToast(msg) {{
        toastEl.textContent = String(msg || "");
        toastEl.classList.add("show");
        clearTimeout(tmr);
        tmr = setTimeout(() => toastEl.classList.remove("show"), 2000);
      }}
      document.querySelectorAll("[data-act]").forEach((btn) => {{
        btn.onclick = async () => {{
          const act = btn.getAttribute("data-act");
          btn.disabled = true;
          try {{
            const res = await fetch("/api/trigger", {{
              method: "POST",
              headers: {{ "Content-Type": "application/json", "X-Remote-Token": TOKEN }},
              body: JSON.stringify({{ action: act, token: TOKEN }})
            }});
            const data = await res.json();
            if (!res.ok) throw new Error(data.detail || "Failed");
            showToast(data.message || "Triggered");
          }} catch (err) {{
            showToast(err.message);
          }} finally {{
            btn.disabled = false;
          }}
        }};
      }});
    }})();
  </script>
</body>
</html>"""


class DirectTriggerServer:
    """Lightweight LAN HTTP server exposing Direct trigger buttons authenticated by session token."""

    def __init__(
        self,
        port: int,
        actions: list[str],
        dispatch_fn: Callable[[str], tuple[bool, str]],
        commands_enabled_getter: Callable[[], bool],
        on_connect: Callable[[], None] | None = None,
    ) -> None:
        self.requested_port = int(port)
        self.actions = list(actions)
        self.token = secrets.token_urlsafe(12)
        self.dispatch_fn = dispatch_fn
        self.commands_enabled_getter = commands_enabled_getter
        self.on_connect = on_connect
        self._httpd: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self.actual_port: int = self.requested_port

    def start(self) -> int:
        parent = self

        class _Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:
                return

            def _send_json(self, code: int, payload: dict[str, Any]) -> None:
                raw = json.dumps(payload).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def _extract_token(self, parsed: urllib.parse.ParseResult, body: dict[str, Any] | None = None) -> str:
                hdr = str(self.headers.get("X-Remote-Token") or "").strip()
                if hdr:
                    return hdr
                qs = urllib.parse.parse_qs(parsed.query)
                if "token" in qs and qs["token"]:
                    return str(qs["token"][0]).strip()
                if body and body.get("token"):
                    return str(body["token"]).strip()
                return ""

            def do_GET(self) -> None:
                parsed = urllib.parse.urlparse(self.path)
                tok = self._extract_token(parsed)
                if not secrets.compare_digest(tok, parent.token):
                    self._send_json(403, {"ok": False, "detail": "Invalid token"})
                    return
                if parsed.path == "/api/status":
                    self._send_json(
                        200,
                        {
                            "ok": True,
                            "actions": parent.actions,
                            "commands_enabled": bool(parent.commands_enabled_getter()),
                        },
                    )
                    return
                if parent.on_connect:
                    try:
                        parent.on_connect()
                    except Exception:
                        pass
                page = _render_direct_html(parent.actions, parent.token).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(page)))
                self.end_headers()
                self.wfile.write(page)

            def do_POST(self) -> None:
                parsed = urllib.parse.urlparse(self.path)
                if parsed.path != "/api/trigger":
                    self._send_json(404, {"ok": False, "detail": "Not found"})
                    return
                try:
                    length = int(self.headers.get("Content-Length") or 0)
                    raw_body = self.rfile.read(min(length, 16384))
                    body = json.loads(raw_body.decode("utf-8")) if raw_body else {}
                except Exception:
                    body = {}
                tok = self._extract_token(parsed, body)
                if not secrets.compare_digest(tok, parent.token):
                    self._send_json(403, {"ok": False, "detail": "Invalid token"})
                    return
                action = str(body.get("action") or "").strip()
                if action not in parent.actions:
                    self._send_json(403, {"ok": False, "detail": f"Action '{action}' is not enabled."})
                    return
                ok, msg = parent.dispatch_fn(action)
                self._send_json(200 if ok else 409, {"ok": ok, "message": msg})

        self._httpd = ThreadingHTTPServer(("0.0.0.0", self.requested_port), _Handler)
        self.actual_port = int(self._httpd.server_address[1])
        self._thread = threading.Thread(target=self._httpd.serve_forever, name="DirectTriggerHTTP", daemon=True)
        self._thread.start()
        return self.actual_port

    def stop(self) -> None:
        if self._httpd is not None:
            try:
                self._httpd.shutdown()
                self._httpd.server_close()
            except Exception:
                pass
            self._httpd = None


class ServerTriggerClient:
    """Outbound WebSocket client keeping PC registered on the Cloud Relay server."""

    def __init__(
        self,
        relay_url: str,
        access_key: str,
        actions: list[str],
        dispatch_fn: Callable[[str], tuple[bool, str]],
    ) -> None:
        self.relay_url = relay_url.strip().rstrip("/")
        self.access_key = access_key.strip()
        self.actions = list(actions)
        self.dispatch_fn = dispatch_fn
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def _build_ws_url(self) -> str:
        url = self.relay_url
        if url.startswith("https://"):
            ws_base = "wss://" + url[len("https://"):]
        elif url.startswith("http://"):
            ws_base = "ws://" + url[len("http://"):]
        else:
            ws_base = "wss://" + url
        return f"{ws_base.rstrip('/')}/ws/remote/pc"

    def start(self) -> None:
        if not self.access_key:
            print("[external_triggers] Skipping Server Relay: ACCESS_KEY is not set.", flush=True)
            return
        self._thread = threading.Thread(target=self._run_thread, name="ServerTriggerWS", daemon=True)
        self._thread.start()

    def _run_thread(self) -> None:
        try:
            asyncio.run(self._loop())
        except Exception:
            pass

    async def _loop(self) -> None:
        ws_url = self._build_ws_url()
        device_id = get_device_id()
        backoff = 2.0
        while not self._stop_event.is_set():
            try:
                async with websockets.connect(ws_url, ping_interval=25, ping_timeout=10) as ws:
                    await ws.send(
                        json.dumps(
                            {
                                "access_key": self.access_key,
                                "device_id": device_id,
                                "actions": self.actions,
                            }
                        )
                    )
                    hello_ack = json.loads(await asyncio.wait_for(ws.recv(), timeout=10.0))
                    if hello_ack.get("type") == "error":
                        print(f"[external_triggers] Relay auth error: {hello_ack.get('message')}", flush=True)
                        return
                    backoff = 2.0
                    print(f"[external_triggers] Server Relay connected ({len(self.actions)} actions)", flush=True)

                    while not self._stop_event.is_set():
                        try:
                            raw = await asyncio.wait_for(ws.recv(), timeout=1.0)
                        except asyncio.TimeoutError:
                            continue
                        try:
                            msg = json.loads(raw)
                        except Exception:
                            continue
                        if not isinstance(msg, dict):
                            continue
                        if msg.get("type") == "trigger":
                            act = str(msg.get("action") or "")
                            req_id = str(msg.get("req_id") or "")
                            ok, status_msg = (False, "Action not allowed") if act not in self.actions else self.dispatch_fn(act)
                            await ws.send(
                                json.dumps(
                                    {
                                        "type": "ack",
                                        "req_id": req_id,
                                        "ok": ok,
                                        "status": "triggered" if ok else "busy",
                                        "message": status_msg,
                                    }
                                )
                            )
            except Exception as exc:
                if self._stop_event.is_set():
                    break
                print(f"[external_triggers] Relay reconnect in {int(backoff)}s ({exc})", flush=True)
                self._stop_event.wait(backoff)
                backoff = min(backoff * 1.8, 15.0)

    def stop(self) -> None:
        self._stop_event.set()


class ExternalTriggerManager:
    """Starts Direct LAN server / QR popup and/or Cloud Relay client only if enabled."""

    def __init__(
        self,
        *,
        ctx: Any,
        ui_root: Any,
        action_handlers: dict[str, Callable[[], None]],
        commands_enabled_getter: Callable[[], bool],
        is_context_open_getter: Callable[[], bool] | None = None,
    ) -> None:
        self.ctx = ctx
        self.ui_root = ui_root
        self.action_handlers = action_handlers
        self.commands_enabled_getter = commands_enabled_getter
        self.is_context_open_getter = is_context_open_getter
        self.direct_server: DirectTriggerServer | None = None
        self.server_client: ServerTriggerClient | None = None
        self.qr_popup: Any = None
        self._session_file = os.path.join(get_appdata_dir(), "remote_session.json")

        cfg = parse_external_triggers_config(getattr(ctx, "config", {}) or {})
        self._direct_actions = cfg["direct_actions"]
        self._server_actions = cfg["server_actions"]
        self._direct_port = cfg["direct_port"]
        self._auto_close_qr = cfg["auto_close_qr"]
        self._server_url = cfg["server_url"]

    def _dispatch_action(self, action: str) -> tuple[bool, str]:
        if self.is_context_open_getter and self.is_context_open_getter():
            return False, "Context window is open"
        handler = self.action_handlers.get(action)
        if not handler:
            return False, f"Unsupported action '{action}'"
        if action != "toggle_commands" and not self.commands_enabled_getter():
            return False, "Commands locked (toggle_commands disabled)"
        try:
            handler()
            return True, f"Triggered {action}"
        except Exception as exc:
            return False, str(exc)

    def start(self) -> None:
        # Start nothing at all unless at least one Direct or Server trigger is configured
        if not self._direct_actions and not self._server_actions:
            return

        if self._direct_actions:
            self.direct_server = DirectTriggerServer(
                port=self._direct_port,
                actions=self._direct_actions,
                dispatch_fn=self._dispatch_action,
                commands_enabled_getter=self.commands_enabled_getter,
                on_connect=lambda: self.qr_popup.mark_connected() if self.qr_popup else None,
            )
            try:
                actual_port = self.direct_server.start()
            except OSError:
                # Retry ephemeral port if requested port is busy
                self.direct_server = DirectTriggerServer(
                    port=0,
                    actions=self._direct_actions,
                    dispatch_fn=self._dispatch_action,
                    commands_enabled_getter=self.commands_enabled_getter,
                    on_connect=lambda: self.qr_popup.mark_connected() if self.qr_popup else None,
                )
                actual_port = self.direct_server.start()

            lan_ip = get_lan_ip()
            display_url = f"http://{lan_ip}:{actual_port}"
            full_url = f"{display_url}/?token={self.direct_server.token}"
            print(f"[external_triggers] Direct LAN server -> {display_url}", flush=True)
            try:
                os.makedirs(os.path.dirname(self._session_file), exist_ok=True)
                with open(self._session_file, "w", encoding="utf-8") as f:
                    json.dump(
                        {
                            "url": full_url,
                            "display_url": display_url,
                            "actions": self._direct_actions,
                            "started_at": time.time(),
                        },
                        f,
                        indent=2,
                    )
            except Exception:
                pass

            if self.ui_root is not None:
                def _show_qr() -> None:
                    try:
                        from ui.qr_popup import DirectQRPopup
                        self.qr_popup = DirectQRPopup(
                            self.ui_root,
                            full_url,
                            display_url=display_url,
                            auto_close=self._auto_close_qr,
                        )
                    except Exception as exc:
                        print(f"[external_triggers] Could not open QR popup: {exc}", flush=True)

                try:
                    self.ui_root.after(150, _show_qr)
                except Exception:
                    pass

        if self._server_actions:
            from server.engine import get_ai_setting
            access_key = get_ai_setting("access_key", self.ctx.config, self.ctx.credentials, default="")
            self.server_client = ServerTriggerClient(
                relay_url=self._server_url,
                access_key=access_key,
                actions=self._server_actions,
                dispatch_fn=self._dispatch_action,
            )
            self.server_client.start()

    def stop(self) -> None:
        if self.direct_server:
            self.direct_server.stop()
            self.direct_server = None
        if self.server_client:
            self.server_client.stop()
            self.server_client = None
        if self.qr_popup:
            try:
                self.qr_popup.close()
            except Exception:
                pass
            self.qr_popup = None
        try:
            if os.path.isfile(self._session_file):
                os.remove(self._session_file)
        except Exception:
            pass
