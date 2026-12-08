from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import html
import json
import logging
import os
import time
import urllib.parse
from pathlib import Path
from typing import Any, Callable

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse

import db
import i18n
import remote_relay

logger = logging.getLogger("cheating_mommy_webapp")

_HTML_PATH = Path(__file__).with_name("webapp.html")
_ICON_PATH = Path(__file__).with_name("icon_2.png")
MAX_INIT_DATA_AGE_SEC = 86400
MAX_PHOTO_BYTES = 4 * 1024 * 1024


def verify_telegram_init_data(
    init_data: str,
    bot_token: str,
    max_age_sec: int = MAX_INIT_DATA_AGE_SEC,
) -> dict[str, Any]:
    """Verifies Telegram WebApp initData HMAC-SHA256 signature and returns parsed user dict."""
    if not init_data or not bot_token:
        raise ValueError("Missing Telegram authentication data.")

    pairs = urllib.parse.parse_qsl(init_data, keep_blank_values=True)
    data_map: dict[str, str] = {}
    provided_hash = ""
    for k, v in pairs:
        if k == "hash":
            provided_hash = v.strip().lower()
        else:
            data_map[k] = v

    if not provided_hash:
        raise ValueError("Missing signature hash.")

    auth_date_str = data_map.get("auth_date", "")
    try:
        auth_ts = int(auth_date_str)
    except ValueError as exc:
        raise ValueError("Invalid auth_date.") from exc

    if max_age_sec > 0 and (time.time() - auth_ts) > max_age_sec:
        raise ValueError("Session expired. Reopen the Mini App from Telegram.")

    check_string = "\n".join(f"{k}={data_map[k]}" for k in sorted(data_map.keys()))
    secret_key = hmac.new(b"WebAppData", bot_token.encode("utf-8"), hashlib.sha256).digest()
    expected_hash = hmac.new(secret_key, check_string.encode("utf-8"), hashlib.sha256).hexdigest().lower()

    if not hmac.compare_digest(provided_hash, expected_hash):
        raise ValueError("Invalid Telegram signature.")

    user_raw = data_map.get("user", "")
    try:
        user_obj = json.loads(user_raw) if user_raw else {}
    except json.JSONDecodeError as exc:
        raise ValueError("Invalid user payload.") from exc

    if not isinstance(user_obj, dict) or not user_obj.get("id"):
        raise ValueError("Missing Telegram user ID.")
    return user_obj


def _serialize_summary(summary: dict[str, Any]) -> dict[str, Any]:
    until = summary.get("unlimited_until")
    until_str = until.strftime("%Y-%m-%d %H:%M UTC") if until else None
    return {
        "tg_user_id": str(summary.get("tg_user_id", "")),
        "tg_username": str(summary.get("tg_username", "")),
        "lang": str(summary.get("lang", "en")),
        "ui_mode": db.normalize_ui_mode(summary.get("ui_mode")),
        "access_key": str(summary.get("access_key", "")),
        "balance": int(summary.get("balance", 0) or 0),
        "enabled": bool(summary.get("enabled", True)),
        "device_id": str(summary.get("device_id", "")),
        "unlimited_until": until_str,
        "is_unlimited": bool(summary.get("is_unlimited", False)),
    }


def _decode_b64_photo(raw_b64: str) -> bytes | None:
    text = (raw_b64 or "").strip()
    if not text:
        return None
    if "," in text and text.startswith("data:"):
        text = text.split(",", 1)[1]
    try:
        raw = base64.b64decode(text, validate=False)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid photo encoding.") from exc
    if len(raw) > MAX_PHOTO_BYTES:
        raise HTTPException(status_code=413, detail="Photo exceeds 4 MB limit.")
    return raw or None


def register_webapp_routes(
    web_app: FastAPI,
    *,
    bot_token: str,
    get_bot: Callable[[], Any],
    admin_user_ids: list[int],
    default_balance: int,
    notify_admins_topup: Callable[..., Any],
    notify_user_topup_resolution: Callable[..., Any],
    sync_user_preferences: Callable[..., Any],
    send_classic_dashboard: Callable[..., Any],
    create_star_invoice_link: Callable[..., Any] | None = None,
    notify_admins_device_reset: Callable[..., Any] | None = None,
    notify_user_device_reset_resolution: Callable[..., Any] | None = None,
) -> None:
    """Attaches Telegram Mini App UI, HMAC-authenticated API routes, and Remote Relay routes."""
    hub = remote_relay.RemoteRelayHub()
    remote_relay.register_remote_routes(web_app, hub=hub)

    async def _auth_user(request: Request) -> tuple[int, str, str]:
        init_data = request.headers.get("x-telegram-init-data", "")
        try:
            u = verify_telegram_init_data(init_data, bot_token)
        except ValueError as exc:
            raise HTTPException(status_code=401, detail=str(exc)) from exc
        uid = int(u["id"])
        uname = str(u.get("username") or "")
        fallback_lang = i18n.normalize_lang(u.get("language_code"))
        return uid, uname, fallback_lang

    async def _ensure_summary_state(uid: int, uname: str, fallback_lang: str) -> dict[str, Any]:
        summary = await asyncio.to_thread(db.get_user_summary, uid)
        if not summary:
            try:
                await asyncio.to_thread(
                    db.register_user,
                    uid,
                    uname,
                    default_balance,
                    "miniapp",
                    fallback_lang,
                )
            except db.BotDbError:
                pass
            summary = await asyncio.to_thread(db.get_user_summary, uid)
        if not summary:
            raise HTTPException(status_code=404, detail="User account unavailable.")

        prices, pay_info, stars_cfg = await asyncio.gather(
            asyncio.to_thread(db.get_prices),
            asyncio.to_thread(db.get_payment_instructions),
            asyncio.to_thread(db.get_stars_config),
        )
        plan_order = db.sorted_plan_keys(prices)
        plan_stars: dict[str, int] = {}
        for k in plan_order:
            if int(prices.get(k, 0) or 0) > 0:
                plan_stars[k] = db.calc_plan_stars(k, prices, stars_cfg)
        key_hash = str(summary.get("key_hash") or (db.hash_key(summary["access_key"]) if summary.get("access_key") else ""))
        return {
            "ok": True,
            "summary": _serialize_summary(summary),
            "prices": prices,
            "plan_order": plan_order,
            "payment_instructions": pay_info,
            "stars": {
                "enabled": bool(stars_cfg.get("enabled", True)),
                "kzt_per_star": float(stars_cfg.get("kzt_per_star", 5.5)),
                "min_kzt": int(stars_cfg.get("min_kzt", 100)),
                "plan_stars": plan_stars,
            },
            "remote": hub.status(key_hash) if key_hash else {"online": False, "actions": [], "connected_at": None},
            "is_admin": uid in admin_user_ids,
        }

    async def _fetch_bot_star_balance(token: str) -> int | None:
        if not token:
            return None
        try:
            async with httpx.AsyncClient(timeout=4.0) as client:
                resp = await client.post(f"https://api.telegram.org/bot{token}/getMyStarBalance")
                data = resp.json()
                if data.get("ok") and isinstance(data.get("result"), dict):
                    return int(data["result"].get("amount", 0) or 0)
        except Exception as exc:
            logger.warning("Failed fetching getMyStarBalance: %s", exc)
        return None

    async def _build_admin_overview() -> dict[str, Any]:
        stats, pending, pending_resets, prices, pay_info, stars_cfg, star_payments, bot_star_bal = await asyncio.gather(
            asyncio.to_thread(db.get_stats),
            asyncio.to_thread(db.list_pending_topups, 20),
            asyncio.to_thread(db.list_pending_device_resets, 20),
            asyncio.to_thread(db.get_prices),
            asyncio.to_thread(db.get_payment_instructions),
            asyncio.to_thread(db.get_stars_config),
            asyncio.to_thread(db.list_recent_star_payments, 15),
            _fetch_bot_star_balance(bot_token),
        )
        clean_pending = [
            {
                "id": item["id"],
                "tg_user_id": str(item.get("tg_user_id", "")),
                "tg_username": str(item.get("tg_username", "")),
                "amount": int(item.get("amount", 0) or 0),
                "note": str(item.get("note", "") or ""),
            }
            for item in pending
        ]
        clean_resets = [
            {
                "id": item["id"],
                "tg_user_id": str(item.get("tg_user_id", "")),
                "tg_username": str(item.get("tg_username", "")),
                "device_id": str(item.get("device_id", "") or ""),
            }
            for item in pending_resets
        ]
        clean_stars = []
        for item in star_payments:
            created = item.get("created_at")
            created_str = created.strftime("%Y-%m-%d %H:%M UTC") if hasattr(created, "strftime") else ""
            clean_stars.append(
                {
                    "charge_id": str(item.get("charge_id", "")),
                    "kind": str(item.get("kind", "")),
                    "plan_key": str(item.get("plan_key", "") or ""),
                    "status": str(item.get("status", "paid")),
                    "tg_user_id": str(item.get("tg_user_id", "")),
                    "tg_username": str(item.get("tg_username", "")),
                    "stars_amount": int(item.get("stars_amount", 0) or 0),
                    "kzt_amount": int(item.get("kzt_amount", 0) or 0),
                    "created_at": created_str,
                }
            )
        return {
            "ok": True,
            "stats": stats,
            "pending_topups": clean_pending,
            "pending_device_resets": clean_resets,
            "prices": prices,
            "plan_order": db.sorted_plan_keys(prices),
            "payment_instructions": pay_info,
            "stars_config": stars_cfg,
            "recent_star_payments": clean_stars,
            "bot_star_balance": bot_star_bal,
        }

    @web_app.get("/app")
    async def serve_webapp():
        if not _HTML_PATH.is_file():
            raise HTTPException(status_code=404, detail="webapp.html not found")
        html_text = _HTML_PATH.read_text(encoding="utf-8")
        return HTMLResponse(
            content=html_text,
            headers={"Cache-Control": "no-store"},
        )

    @web_app.get("/app/icon.png")
    async def serve_webapp_icon():
        if not _ICON_PATH.is_file():
            raise HTTPException(status_code=404, detail="icon_2.png not found")
        return FileResponse(
            path=str(_ICON_PATH),
            media_type="image/png",
            headers={"Cache-Control": "public, max-age=86400"},
        )

    @web_app.get("/api/app/state")
    async def api_state(request: Request):
        uid, uname, fallback_lang = await _auth_user(request)
        return JSONResponse(await _ensure_summary_state(uid, uname, fallback_lang))

    @web_app.post("/api/app/plan/buy")
    async def api_plan_buy(request: Request):
        uid, uname, fallback_lang = await _auth_user(request)
        body = await request.json()
        plan_key = str(body.get("plan_key") or "").strip()
        lang = await asyncio.to_thread(db.get_user_lang, uid, fallback_lang)
        try:
            res = await asyncio.to_thread(db.buy_unlimited_plan, uid, plan_key)
        except db.BotDbError as exc:
            raise HTTPException(status_code=400, detail=i18n.err_text(lang, exc)) from exc
        action_word = i18n.t(lang, "plan_extended" if res["extended"] else "plan_activated")
        label = i18n.format_plan_label(res["plan_key"], lang)
        msg = f"{label}: {action_word}!"
        return {"ok": True, "message": msg, "state": await _ensure_summary_state(uid, uname, lang)}

    @web_app.post("/api/app/key/rotate")
    async def api_key_rotate(request: Request):
        uid, uname, fallback_lang = await _auth_user(request)
        lang = await asyncio.to_thread(db.get_user_lang, uid, fallback_lang)
        try:
            await asyncio.to_thread(db.rotate_user_key, uid, uname)
        except db.BotDbError as exc:
            raise HTTPException(status_code=400, detail=i18n.err_text(lang, exc)) from exc
        msg = "✅ Ключ доступа обновлён" if lang == "ru" else "✅ Access key rotated"
        return {"ok": True, "message": msg, "state": await _ensure_summary_state(uid, uname, lang)}

    @web_app.post("/api/app/device/reset")
    async def api_device_reset(request: Request):
        uid, uname, fallback_lang = await _auth_user(request)
        lang = await asyncio.to_thread(db.get_user_lang, uid, fallback_lang)
        try:
            req = await asyncio.to_thread(
                db.create_device_reset_request,
                chat_id=uid,
                tg_user_id=uid,
                tg_username=uname,
            )
        except db.BotDbError as exc:
            raise HTTPException(status_code=400, detail=i18n.err_text(lang, exc)) from exc
        if notify_admins_device_reset is not None:
            await notify_admins_device_reset(get_bot(), req)
        msg = (
            f"📨 Запрос #{req['id']} отправлен админам"
            if lang == "ru"
            else f"📨 Reset request #{req['id']} sent to admins"
        )
        return {"ok": True, "req_id": req["id"], "message": msg, "state": await _ensure_summary_state(uid, uname, lang)}

    @web_app.get("/api/app/remote/status")
    async def api_remote_status(request: Request):
        uid, _, _ = await _auth_user(request)
        summary = await asyncio.to_thread(db.get_user_summary, uid)
        if not summary:
            return JSONResponse({"ok": True, "online": False, "actions": [], "connected_at": None})
        key_hash = str(summary.get("key_hash") or (db.hash_key(summary["access_key"]) if summary.get("access_key") else ""))
        return JSONResponse({"ok": True, **hub.status(key_hash)})

    @web_app.post("/api/app/remote/trigger")
    async def api_remote_trigger(request: Request):
        uid, _, _ = await _auth_user(request)
        body = await request.json()
        action = str(body.get("action") or "").strip()
        summary = await asyncio.to_thread(db.get_user_summary, uid)
        if not summary:
            raise HTTPException(status_code=404, detail="User account unavailable.")
        if not summary.get("enabled", True):
            raise HTTPException(status_code=403, detail="Access key is disabled.")
        key_hash = str(summary.get("key_hash") or (db.hash_key(summary["access_key"]) if summary.get("access_key") else ""))
        out = await hub.trigger(key_hash, action)
        return JSONResponse(out)

    @web_app.post("/api/app/promo/redeem")
    async def api_promo_redeem(request: Request):
        uid, uname, fallback_lang = await _auth_user(request)
        body = await request.json()
        code = str(body.get("code") or "").strip()
        lang = await asyncio.to_thread(db.get_user_lang, uid, fallback_lang)
        try:
            res = await asyncio.to_thread(db.redeem_promo, uid, uname, code)
        except db.BotDbError as exc:
            raise HTTPException(status_code=400, detail=i18n.err_text(lang, exc)) from exc
        msg = f"+{res['bonus']} ({res['promo_code']})"
        return {"ok": True, "message": msg, "state": await _ensure_summary_state(uid, uname, lang)}

    @web_app.post("/api/app/topup/submit")
    async def api_topup_submit(request: Request):
        uid, uname, fallback_lang = await _auth_user(request)
        body = await request.json()
        lang = await asyncio.to_thread(db.get_user_lang, uid, fallback_lang)
        try:
            amount = int(body.get("amount", 0))
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=i18n.t(lang, "amount_int_err")) from exc
        note = str(body.get("note") or "").strip()[:450]
        photo_bytes = _decode_b64_photo(str(body.get("photo_b64") or ""))

        summary = await asyncio.to_thread(db.get_user_summary, uid)
        if not summary:
            raise HTTPException(status_code=404, detail=i18n.t(lang, "err_not_registered"))
        try:
            pending = await asyncio.to_thread(
                db.create_pending_topup,
                chat_id=uid,
                tg_user_id=uid,
                tg_username=uname,
                access_key=summary["access_key"],
                amount=amount,
                note=note,
            )
        except db.BotDbError as exc:
            raise HTTPException(status_code=400, detail=i18n.err_text(lang, exc)) from exc

        await notify_admins_topup(get_bot(), pending, photo_bytes=photo_bytes)
        msg = f"✅ #{pending['id']} (+{amount})"
        return {"ok": True, "req_id": pending["id"], "message": msg, "state": await _ensure_summary_state(uid, uname, lang)}

    @web_app.post("/api/app/support/send")
    async def api_support_send(request: Request):
        uid, uname, fallback_lang = await _auth_user(request)
        body = await request.json()
        text = str(body.get("text") or "").strip()
        lang = await asyncio.to_thread(db.get_user_lang, uid, fallback_lang)
        if not text:
            raise HTTPException(status_code=400, detail="Empty message")

        bot = get_bot()
        header = (
            "💬 <b>Support Message (Mini App)</b>\n"
            f"<b>From:</b> @{html.escape(uname or 'no_username')} (id: <code>{uid}</code>)\n\n"
            f"{html.escape(text[:3000])}"
        )
        for admin_id in admin_user_ids:
            try:
                sent = await bot.send_message(chat_id=admin_id, text=header, parse_mode="HTML")
                await asyncio.to_thread(db.save_support_link, admin_id, sent.message_id, uid, uid, uname)
            except Exception as exc:
                logger.warning("Failed sending Mini App support to %s: %s", admin_id, exc)
        return {"ok": True, "message": "✅ Sent" if lang == "en" else "✅ Отправлено"}

    @web_app.post("/api/app/settings")
    async def api_settings(request: Request):
        uid, uname, fallback_lang = await _auth_user(request)
        body = await request.json()
        cur_lang = await asyncio.to_thread(db.get_user_lang, uid, fallback_lang)
        new_lang = cur_lang
        if "lang" in body and body["lang"]:
            new_lang = await asyncio.to_thread(db.set_user_lang, uid, str(body["lang"]))

        new_mode = await asyncio.to_thread(db.get_user_ui_mode, uid, "app")
        switched_to_buttons = False
        if "ui_mode" in body and body["ui_mode"]:
            new_mode = await asyncio.to_thread(db.set_user_ui_mode, uid, str(body["ui_mode"]))
            switched_to_buttons = new_mode == "buttons"

        await sync_user_preferences(get_bot(), uid, new_lang, new_mode, uid in admin_user_ids)
        if switched_to_buttons:
            await send_classic_dashboard(get_bot(), uid, uname, new_lang, prefix=i18n.t(new_lang, "mode_switched_buttons"))

        msg = (
            i18n.t(new_lang, "mode_buttons" if new_mode == "buttons" else "mode_app")
            if "ui_mode" in body
            else ("English" if new_lang == "en" else "Русский")
        )
        return {
            "ok": True,
            "message": f"✅ {msg}",
            "switched_to_buttons": switched_to_buttons,
            "state": await _ensure_summary_state(uid, uname, new_lang),
        }

    def _require_admin(uid: int) -> None:
        if uid not in admin_user_ids:
            raise HTTPException(status_code=403, detail="Unauthorized")

    @web_app.get("/api/app/admin/overview")
    async def api_admin_overview(request: Request):
        uid, _, _ = await _auth_user(request)
        _require_admin(uid)
        return JSONResponse(await _build_admin_overview())

    @web_app.post("/api/app/admin/topup/resolve")
    async def api_admin_topup_resolve(request: Request):
        uid, _, fallback_lang = await _auth_user(request)
        _require_admin(uid)
        body = await request.json()
        req_id = str(body.get("req_id") or "").strip()
        approve = bool(body.get("approve"))
        lang = await asyncio.to_thread(db.get_user_lang, uid, fallback_lang)
        try:
            res = await asyncio.to_thread(db.resolve_pending_topup, req_id, approve=approve, admin_id=uid)
        except db.BotDbError as exc:
            raise HTTPException(status_code=400, detail=i18n.err_text(lang, exc)) from exc
        await notify_user_topup_resolution(get_bot(), res)
        return {"ok": True, "message": "✅ Done", "overview": await _build_admin_overview()}

    @web_app.post("/api/app/admin/device_reset/resolve")
    async def api_admin_device_reset_resolve(request: Request):
        uid, _, fallback_lang = await _auth_user(request)
        _require_admin(uid)
        body = await request.json()
        req_id = str(body.get("req_id") or "").strip()
        approve = bool(body.get("approve"))
        lang = await asyncio.to_thread(db.get_user_lang, uid, fallback_lang)
        try:
            res = await asyncio.to_thread(db.resolve_device_reset_request, req_id, approve=approve, admin_id=uid)
        except db.BotDbError as exc:
            raise HTTPException(status_code=400, detail=i18n.err_text(lang, exc)) from exc
        if notify_user_device_reset_resolution is not None:
            await notify_user_device_reset_resolution(get_bot(), res)
        return {"ok": True, "message": "✅ Done", "overview": await _build_admin_overview()}

    @web_app.post("/api/app/admin/plans/save")
    async def api_admin_plans_save(request: Request):
        uid, _, fallback_lang = await _auth_user(request)
        _require_admin(uid)
        body = await request.json()
        plan_key = str(body.get("plan_key") or "").strip()
        price = int(body.get("price", -1))
        lang = await asyncio.to_thread(db.get_user_lang, uid, fallback_lang)
        try:
            await asyncio.to_thread(db.add_or_update_plan, plan_key, price)
        except db.BotDbError as exc:
            raise HTTPException(status_code=400, detail=i18n.err_text(lang, exc)) from exc
        return {"ok": True, "message": "✅ Plan saved", "overview": await _build_admin_overview()}

    @web_app.post("/api/app/admin/plans/delete")
    async def api_admin_plans_delete(request: Request):
        uid, _, fallback_lang = await _auth_user(request)
        _require_admin(uid)
        body = await request.json()
        plan_key = str(body.get("plan_key") or "").strip()
        lang = await asyncio.to_thread(db.get_user_lang, uid, fallback_lang)
        try:
            await asyncio.to_thread(db.delete_plan, plan_key)
        except db.BotDbError as exc:
            raise HTTPException(status_code=400, detail=i18n.err_text(lang, exc)) from exc
        return {"ok": True, "message": "✅ Plan removed", "overview": await _build_admin_overview()}

    @web_app.post("/api/app/stars/invoice")
    async def api_stars_invoice(request: Request):
        uid, _, fallback_lang = await _auth_user(request)
        if create_star_invoice_link is None:
            raise HTTPException(status_code=503, detail="Stars invoices are not configured.")
        body = await request.json()
        kind = str(body.get("kind") or "topup").strip().lower()
        kzt_amount = 0
        if "kzt_amount" in body and body["kzt_amount"] is not None:
            try:
                kzt_amount = int(body.get("kzt_amount"))
            except (TypeError, ValueError) as exc:
                raise HTTPException(status_code=400, detail="Invalid KZT amount.") from exc
        plan_key = str(body.get("plan_key") or "").strip()
        lang = await asyncio.to_thread(db.get_user_lang, uid, fallback_lang)
        try:
            out = await create_star_invoice_link(
                get_bot(),
                uid=uid,
                kind=kind,
                lang=lang,
                kzt_amount=kzt_amount,
                plan_key=plan_key,
            )
        except db.BotDbError as exc:
            raise HTTPException(status_code=400, detail=i18n.err_text(lang, exc)) from exc
        return {"ok": True, **out}

    @web_app.post("/api/app/admin/stars/config")
    async def api_admin_stars_config(request: Request):
        uid, uname, fallback_lang = await _auth_user(request)
        _require_admin(uid)
        body = await request.json()
        lang = await asyncio.to_thread(db.get_user_lang, uid, fallback_lang)
        try:
            await asyncio.to_thread(
                db.update_stars_config,
                enabled=body.get("enabled") if "enabled" in body else None,
                kzt_per_star=body.get("kzt_per_star") if "kzt_per_star" in body else None,
                min_kzt=body.get("min_kzt") if "min_kzt" in body else None,
                notify_admins=body.get("notify_admins") if "notify_admins" in body else None,
                plan_star_overrides=body.get("plan_star_overrides") if "plan_star_overrides" in body else None,
            )
        except db.BotDbError as exc:
            raise HTTPException(status_code=400, detail=i18n.err_text(lang, exc)) from exc
        msg = "✅ Настройки Stars сохранены" if lang == "ru" else "✅ Stars settings saved"
        return {
            "ok": True,
            "message": msg,
            "overview": await _build_admin_overview(),
            "state": await _ensure_summary_state(uid, uname, lang),
        }
