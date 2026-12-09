from __future__ import annotations

import asyncio
import logging
import secrets
from datetime import datetime, timezone
from typing import Any

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, JSONResponse

import db

logger = logging.getLogger("cheating_mommy_remote")

VALID_ACTIONS: tuple[str, ...] = (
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


def sanitize_actions(raw_actions: Any) -> list[str]:
    if not isinstance(raw_actions, list):
        return []
    seen: set[str] = set()
    clean: list[str] = []
    for item in raw_actions:
        key = str(item or "").strip()
        if key in VALID_ACTIONS and key not in seen:
            seen.add(key)
            clean.append(key)
    return clean


class RemoteRelayHub:
    """In-memory WebSocket hub routing trigger commands to connected desktop clients."""

    def __init__(self) -> None:
        self._connections: dict[str, dict[str, Any]] = {}
        self._pending_acks: dict[str, asyncio.Future[dict[str, Any]]] = {}

    async def register(
        self,
        key_hash: str,
        ws: WebSocket,
        actions: list[str],
        device_id: str = "",
    ) -> list[str]:
        clean = sanitize_actions(actions)
        prev = self._connections.get(key_hash)
        if prev and prev.get("ws") is not ws:
            try:
                await prev["ws"].close(code=4001, reason="Replaced by newer session")
            except Exception:
                pass
        self._connections[key_hash] = {
            "ws": ws,
            "actions": clean,
            "device_id": device_id,
            "connected_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        }
        return clean

    def update_actions(self, key_hash: str, ws: WebSocket, actions: list[str]) -> list[str]:
        clean = sanitize_actions(actions)
        entry = self._connections.get(key_hash)
        if entry and entry.get("ws") is ws:
            entry["actions"] = clean
        return clean

    def unregister(self, key_hash: str, ws: WebSocket) -> None:
        entry = self._connections.get(key_hash)
        if entry and entry.get("ws") is ws:
            self._connections.pop(key_hash, None)

    def status(self, key_hash: str) -> dict[str, Any]:
        entry = self._connections.get(key_hash)
        if not entry:
            return {"online": False, "actions": [], "connected_at": None}
        return {
            "online": True,
            "actions": list(entry.get("actions") or []),
            "connected_at": entry.get("connected_at"),
        }

    def resolve_ack(self, req_id: str, payload: dict[str, Any]) -> None:
        fut = self._pending_acks.get(req_id)
        if fut and not fut.done():
            fut.set_result(payload)

    async def trigger(self, key_hash: str, action: str) -> dict[str, Any]:
        clean_action = str(action or "").strip()
        if clean_action not in VALID_ACTIONS:
            raise HTTPException(status_code=400, detail=f"Unknown action '{clean_action}'.")

        entry = self._connections.get(key_hash)
        if not entry:
            raise HTTPException(status_code=409, detail="Desktop app is offline.")

        allowed = entry.get("actions") or []
        if clean_action not in allowed:
            raise HTTPException(status_code=403, detail=f"Action '{clean_action}' is not enabled for server triggers.")

        req_id = f"TRG-{secrets.token_hex(6)}"
        loop = asyncio.get_running_loop()
        fut: asyncio.Future[dict[str, Any]] = loop.create_future()
        self._pending_acks[req_id] = fut

        ws: WebSocket = entry["ws"]
        try:
            await ws.send_json({"type": "trigger", "action": clean_action, "req_id": req_id})
            ack = await asyncio.wait_for(fut, timeout=3.5)
        except asyncio.TimeoutError:
            return {"ok": True, "action": clean_action, "status": "sent", "message": "Triggered"}
        except Exception as exc:
            self.unregister(key_hash, ws)
            raise HTTPException(status_code=409, detail="Desktop connection dropped.") from exc
        finally:
            self._pending_acks.pop(req_id, None)

        if not ack.get("ok", True):
            raise HTTPException(status_code=409, detail=str(ack.get("message") or "Busy"))
        return {
            "ok": True,
            "action": clean_action,
            "status": str(ack.get("status") or "triggered"),
            "message": str(ack.get("message") or "Triggered"),
        }


REMOTE_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no" />
  <title>Cheating Mommy Remote</title>
  <style>
    :root {
      --bg: #08090a;
      --surface: #0f1011;
      --surface-2: #161718;
      --border: #23252a;
      --border-strong: #383b3f;
      --text: #ffffff;
      --body: #d0d6e0;
      --hint: #8a8f98;
      --brand: #6c7ee1;
      --brand-soft: rgba(108, 126, 225, 0.14);
      --ok: #27a644;
      --ok-soft: rgba(39, 166, 68, 0.14);
      --danger: #eb5757;
      --danger-soft: rgba(235, 87, 87, 0.14);
    }
    * { box-sizing: border-box; -webkit-tap-highlight-color: transparent; }
    html, body {
      margin: 0; padding: 0; width: 100%; overflow-x: clip;
      background: var(--bg); color: var(--text);
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      -webkit-font-smoothing: antialiased;
      touch-action: pan-y;
    }
    .wrap {
      max-width: 460px; margin: 0 auto; min-height: 100vh;
      padding: 20px 16px 36px; display: flex; flex-direction: column; gap: 14px;
    }
    .head {
      display: flex; align-items: center; justify-content: space-between; gap: 12px;
    }
    .brand { display: flex; align-items: center; gap: 10px; min-width: 0; }
    .brand img {
      width: 34px; height: 34px; border-radius: 9px; border: 1px solid var(--border);
      background: var(--surface); padding: 4px; object-fit: contain;
    }
    .title { font-size: 17px; font-weight: 600; letter-spacing: -0.02em; }
    .sub { font-size: 12.5px; color: var(--hint); }
    .card {
      background: var(--surface); border: 1px solid var(--border); border-radius: 14px;
      padding: 16px; display: flex; flex-direction: column; gap: 12px;
    }
    .badge {
      display: inline-flex; align-items: center; gap: 6px; padding: 4px 10px;
      border-radius: 999px; font-size: 12px; font-weight: 500; white-space: nowrap;
    }
    .badge-dot { width: 6px; height: 6px; border-radius: 50%; background: currentColor; }
    .badge-ok { background: var(--ok-soft); color: var(--ok); }
    .badge-off { background: var(--danger-soft); color: var(--danger); }
    .field {
      width: 100%; border: 1px solid var(--border); background: var(--surface-2);
      color: var(--text); border-radius: 10px; padding: 11px 12px;
      font-size: 15px; outline: none; font-family: ui-monospace, Menlo, Consolas, monospace;
    }
    .field:focus { border-color: var(--brand); }
    .btn {
      border: 1px solid transparent; border-radius: 10px; padding: 12px 14px;
      font-size: 14.5px; font-weight: 500; cursor: pointer; font-family: inherit;
      display: flex; align-items: center; justify-content: space-between; gap: 10px;
      transition: transform 0.1s ease, opacity 0.12s ease;
    }
    .btn:active { transform: scale(0.98); opacity: 0.86; }
    .btn-primary { background: #ffffff; color: #08090a; justify-content: center; font-weight: 600; }
    .btn-ghost {
      background: var(--surface-2); border-color: var(--border); color: var(--hint);
      padding: 7px 11px; font-size: 12.5px; border-radius: 8px;
    }
    .trigger-grid { display: flex; flex-direction: column; gap: 9px; }
    .trigger-btn {
      width: 100%; background: var(--surface-2); border: 1px solid var(--border-strong);
      color: var(--text); padding: 15px 16px; border-radius: 12px; text-align: left;
    }
    .trigger-btn.accent {
      background: var(--brand-soft); border-color: var(--brand);
    }
    .trigger-btn:disabled { opacity: 0.45; cursor: default; transform: none; }
    .t-title { font-size: 15px; font-weight: 600; display: block; }
    .t-hint { font-size: 12px; color: var(--hint); display: block; margin-top: 2px; }
    .t-tag {
      font-size: 11px; color: var(--brand); font-family: ui-monospace, monospace;
      background: rgba(108,126,225,0.12); padding: 3px 8px; border-radius: 999px;
    }
    .toast {
      position: fixed; left: 50%; bottom: 24px; transform: translateX(-50%) translateY(10px);
      background: #1c1d21; border: 1px solid var(--border-strong); color: #fff;
      padding: 10px 16px; border-radius: 999px; font-size: 13px; font-weight: 500;
      opacity: 0; pointer-events: none; transition: opacity 0.16s ease, transform 0.16s ease;
      max-width: calc(100vw - 32px); text-align: center;
    }
    .toast.show { opacity: 1; transform: translateX(-50%) translateY(0); }
    .empty { color: var(--hint); font-size: 13.5px; line-height: 1.45; text-align: center; padding: 12px 4px; }
  </style>
</head>
<body>
  <div class="wrap">
    <div class="head">
      <div class="brand">
        <img src="/app/icon.png" alt="CM" onerror="this.style.display='none'" />
        <div>
          <div class="title">Cheating Mommy</div>
          <div class="sub">Remote Trigger Panel</div>
        </div>
      </div>
      <div id="statusBadge"></div>
    </div>
    <div id="main"></div>
  </div>
  <div class="toast" id="toast"></div>

  <script>
    (function () {
      const STORAGE_KEY = "cm_remote_access_key";
      const mainEl = document.getElementById("main");
      const badgeEl = document.getElementById("statusBadge");
      const toastEl = document.getElementById("toast");
      let toastTimer = null;
      let pollTimer = null;
      let currentKey = "";
      try { currentKey = sessionStorage.getItem(STORAGE_KEY) || ""; } catch (_) {}

      function esc(v) {
        return String(v == null ? "" : v)
          .replace(/&/g, "&amp;").replace(/</g, "&lt;")
          .replace(/>/g, "&gt;").replace(/"/g, "&quot;");
      }

      function showToast(msg) {
        toastEl.textContent = String(msg || "");
        toastEl.classList.add("show");
        clearTimeout(toastTimer);
        toastTimer = setTimeout(() => toastEl.classList.remove("show"), 2400);
      }

      async function postJson(path, body) {
        const res = await fetch(path, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body || {})
        });
        let data = {};
        try { data = await res.json(); } catch (_) {}
        if (!res.ok) throw new Error(data.detail || data.message || ("HTTP " + res.status));
        return data;
      }

      function renderLogin(errorMsg) {
        clearInterval(pollTimer);
        badgeEl.innerHTML = "";
        mainEl.innerHTML = `
          <div class="card">
            <div>
              <div style="font-size:15px;font-weight:600;margin-bottom:4px;">Enter Access Key</div>
              <div class="sub">Paste your Cheating Mommy access key to load active server triggers for your PC.</div>
            </div>
            <input class="field" id="keyInput" type="password" placeholder="Access key..." autocomplete="off" />
            ${errorMsg ? `<div style="color:var(--danger);font-size:13px;">${esc(errorMsg)}</div>` : ""}
            <button class="btn btn-primary" id="connectBtn" type="button">Connect</button>
          </div>
        `;
        const inp = document.getElementById("keyInput");
        document.getElementById("connectBtn").onclick = async () => {
          const val = (inp.value || "").trim();
          if (!val) return showToast("Enter your access key");
          await loadSession(val, true);
        };
      }

      function renderControls(data) {
        const online = Boolean(data.online);
        const actions = Array.isArray(data.actions) ? data.actions : [];
        const meta = data.action_meta || {};

        badgeEl.innerHTML = online
          ? `<span class="badge badge-ok"><span class="badge-dot"></span>PC Online</span>`
          : `<span class="badge badge-off"><span class="badge-dot"></span>PC Offline</span>`;

        const btns = actions.length
          ? actions.map((act) => {
              const m = meta[act] || { title: act, short: act, hint: "" };
              const isPrimary = act === "answer_key";
              return `
                <button class="btn trigger-btn ${isPrimary ? "accent" : ""}" type="button" data-act="${esc(act)}" ${online ? "" : "disabled"}>
                  <span>
                    <span class="t-title">${esc(m.title)}</span>
                    ${m.hint ? `<span class="t-hint">${esc(m.hint)}</span>` : ""}
                  </span>
                  <span class="t-tag">${esc(m.short)}</span>
                </button>
              `;
            }).join("")
          : `<div class="empty">${online ? "No actions are configured for Server trigger in Launcher → Config → Bindings." : "Start Cheating Mommy on your PC with at least one action set to Server trigger."}</div>`;

        mainEl.innerHTML = `
          <div class="card">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;">
              <span class="sub">${online ? "Tap an action to trigger on PC" : "Waiting for PC connection..."}</span>
              <button class="btn btn-ghost" id="signOutBtn" type="button">Sign Out</button>
            </div>
            <div class="trigger-grid">${btns}</div>
          </div>
        `;

        document.getElementById("signOutBtn").onclick = () => {
          currentKey = "";
          try { sessionStorage.removeItem(STORAGE_KEY); } catch (_) {}
          renderLogin("");
        };

        mainEl.querySelectorAll("[data-act]").forEach((btn) => {
          btn.onclick = async () => {
            const act = btn.getAttribute("data-act");
            btn.disabled = true;
            try {
              const out = await postJson("/api/remote/trigger", { access_key: currentKey, action: act });
              showToast(out.message || "Triggered");
            } catch (err) {
              showToast(err.message);
            } finally {
              btn.disabled = false;
            }
          };
        });
      }

      async function loadSession(keyVal, save) {
        try {
          const data = await postJson("/api/remote/session", { access_key: keyVal });
          currentKey = keyVal;
          if (save) {
            try { sessionStorage.setItem(STORAGE_KEY, keyVal); } catch (_) {}
          }
          renderControls(data);
          clearInterval(pollTimer);
          pollTimer = setInterval(() => {
            if (currentKey) {
              postJson("/api/remote/session", { access_key: currentKey })
                .then(renderControls)
                .catch(() => {});
            }
          }, 5000);
        } catch (err) {
          currentKey = "";
          try { sessionStorage.removeItem(STORAGE_KEY); } catch (_) {}
          renderLogin(err.message);
        }
      }

      if (currentKey) {
        loadSession(currentKey, false);
      } else {
        renderLogin("");
      }
    })();
  </script>
</body>
</html>
"""


def _validate_access_key(raw_key: str) -> tuple[str, dict[str, Any]]:
    cleaned = str(raw_key or "").strip()
    if not cleaned:
        raise HTTPException(status_code=401, detail="Missing access key.")
    key_hash = db.hash_key(cleaned)
    snap = db.get_db().collection(db.COLLECTION_KEYS).document(key_hash).get()
    if not snap.exists:
        raise HTTPException(status_code=401, detail="Invalid access key.")
    data = snap.to_dict() or {}
    if not data.get("enabled", True):
        raise HTTPException(status_code=403, detail="Access key is disabled.")
    return key_hash, data


def register_remote_routes(web_app: FastAPI, *, hub: RemoteRelayHub) -> None:
    """Registers Cloud Remote Trigger web UI, REST API, and PC WebSocket endpoint."""

    @web_app.get("/remote")
    async def serve_remote_page():
        return HTMLResponse(content=REMOTE_HTML, headers={"Cache-Control": "no-store"})

    @web_app.post("/api/remote/session")
    async def api_remote_session(request: Request):
        body = await request.json()
        raw_key = str(body.get("access_key") or "")
        key_hash, _ = await asyncio.to_thread(_validate_access_key, raw_key)
        st = hub.status(key_hash)
        return JSONResponse({"ok": True, **st, "action_meta": ACTION_META})

    @web_app.post("/api/remote/trigger")
    async def api_remote_trigger(request: Request):
        body = await request.json()
        raw_key = str(body.get("access_key") or "")
        action = str(body.get("action") or "").strip()
        key_hash, _ = await asyncio.to_thread(_validate_access_key, raw_key)
        out = await hub.trigger(key_hash, action)
        return JSONResponse(out)

    @web_app.websocket("/ws/remote/pc")
    async def ws_remote_pc(websocket: WebSocket):
        await websocket.accept()
        key_hash = ""
        try:
            hello = await asyncio.wait_for(websocket.receive_json(), timeout=10.0)
            raw_key = str((hello or {}).get("access_key") or "").strip()
            device_id = str((hello or {}).get("device_id") or "").strip()
            actions = (hello or {}).get("actions") or []

            try:
                key_hash, key_data = await asyncio.to_thread(_validate_access_key, raw_key)
            except HTTPException as exc:
                await websocket.send_json({"type": "error", "message": exc.detail})
                await websocket.close(code=4401)
                return

            bound_device = str(key_data.get("device_id") or "").strip()
            if bound_device and device_id and bound_device != device_id:
                await websocket.send_json({"type": "error", "message": "Device mismatch"})
                await websocket.close(code=4403)
                return

            clean_actions = await hub.register(key_hash, websocket, actions, device_id=device_id)
            await websocket.send_json({"type": "registered", "actions": clean_actions})

            while True:
                msg = await websocket.receive_json()
                if not isinstance(msg, dict):
                    continue
                mtype = str(msg.get("type") or "")
                if mtype == "ping":
                    await websocket.send_json({"type": "pong"})
                elif mtype == "update_actions":
                    updated = hub.update_actions(key_hash, websocket, msg.get("actions") or [])
                    await websocket.send_json({"type": "actions_updated", "actions": updated})
                elif mtype == "ack":
                    req_id = str(msg.get("req_id") or "")
                    if req_id:
                        hub.resolve_ack(req_id, msg)
        except WebSocketDisconnect:
            pass
        except Exception as exc:
            logger.debug("PC remote socket ended (%s): %s", key_hash[:8] if key_hash else "unauth", exc)
        finally:
            if key_hash:
                hub.unregister(key_hash, websocket)
