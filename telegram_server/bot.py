#!/usr/bin/env python3
import asyncio
import hmac
import html
import io
import json
import logging
import os
from contextlib import asynccontextmanager
from typing import Any

from dotenv import load_dotenv
from telegram import (
    BotCommand,
    BotCommandScopeChat,
    BotCommandScopeDefault,
    LabeledPrice,
    MenuButtonCommands,
    MenuButtonWebApp,
    Update,
    WebAppInfo,
)
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    PreCheckoutQueryHandler,
    filters,
)

import db
import i18n
import keyboards as kb
import webapp

load_dotenv()

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("cheating_mommy_bot")

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
REGISTER_DEFAULT_BALANCE = int(os.getenv("REGISTER_DEFAULT_BALANCE", "50").strip() or 50)
BOT_MODE = os.getenv("BOT_MODE", "auto").strip().lower() or "auto"

WEBHOOK_URL = os.getenv("WEBHOOK_URL", "").strip().rstrip("/")
WEBHOOK_PATH = os.getenv("WEBHOOK_PATH", "telegram").strip().strip("/") or "telegram"
WEBHOOK_LISTEN = os.getenv("WEBHOOK_LISTEN", "0.0.0.0").strip() or "0.0.0.0"
WEBHOOK_PORT = int(os.getenv("PORT", os.getenv("WEBHOOK_PORT", "8080")).strip() or 8080)
WEBHOOK_SECRET_TOKEN = os.getenv("WEBHOOK_SECRET_TOKEN", "").strip() or None
WEBHOOK_SET_ON_START = (
    os.getenv("WEBHOOK_SET_ON_START", "true").strip().lower()
    in ("1", "true", "yes", "y", "on")
)

ADMIN_USER_IDS: list[int] = []
for _part in os.getenv("ADMIN_USER_IDS", "").split(","):
    _part = _part.strip()
    if _part.isdigit():
        ADMIN_USER_IDS.append(int(_part))


def resolve_bot_mode() -> str:
    if BOT_MODE in ("webhook", "polling"):
        return BOT_MODE
    return "webhook" if os.getenv("K_SERVICE") else "polling"


def is_admin(update: Update) -> bool:
    uid = update.effective_user.id if update.effective_user else None
    return uid is not None and uid in ADMIN_USER_IDS


def esc(val: Any) -> str:
    return html.escape(str(val or ""))


def _format_until(dt: Any) -> str:
    if not dt:
        return "None"
    return dt.strftime("%Y-%m-%d %H:%M UTC")


def _parse_bool_token(s: str) -> bool | None:
    t = s.strip().lower()
    if t in ("1", "true", "yes", "y", "on", "approve", "approved", "ok"):
        return True
    if t in ("0", "false", "no", "n", "off", "reject", "rejected", "cancel"):
        return False
    return None


async def _get_lang(update: Update) -> str:
    user = update.effective_user
    if not user:
        return "en"
    fallback = i18n.normalize_lang(getattr(user, "language_code", None))
    return await asyncio.to_thread(db.get_user_lang, user.id, fallback)


async def _get_ui_mode(update: Update) -> str:
    user = update.effective_user
    if not user:
        return "app"
    return await asyncio.to_thread(db.get_user_ui_mode, user.id, "app")


def get_webapp_url() -> str:
    if WEBHOOK_URL and WEBHOOK_URL.startswith("https://"):
        return f"{WEBHOOK_URL}/app"
    return ""


def _commands_for_lang(lang: str, include_admin: bool = False) -> list[BotCommand]:
    cmds = [
        BotCommand("start", i18n.t(lang, "cmd_start")),
        BotCommand("menu", i18n.t(lang, "cmd_menu")),
        BotCommand("plans", i18n.t(lang, "cmd_plans")),
        BotCommand("topup", i18n.t(lang, "cmd_topup")),
        BotCommand("promo", i18n.t(lang, "cmd_promo")),
        BotCommand("rotate", i18n.t(lang, "cmd_rotate")),
        BotCommand("reset_device", i18n.t(lang, "cmd_reset_device")),
        BotCommand("support", i18n.t(lang, "cmd_support")),
        BotCommand("settings", i18n.t(lang, "cmd_settings")),
        BotCommand("mode", i18n.t(lang, "cmd_mode")),
        BotCommand("lang", i18n.t(lang, "cmd_lang")),
        BotCommand("cancel", i18n.t(lang, "cmd_cancel")),
    ]
    if include_admin:
        cmds.extend(
            [
                BotCommand("admin", i18n.t(lang, "cmd_admin")),
                BotCommand("edit_plans", i18n.t(lang, "cmd_edit_plans")),
                BotCommand("user", i18n.t(lang, "cmd_user")),
                BotCommand("promo_gen", i18n.t(lang, "cmd_promo_gen")),
            ]
        )
    return cmds


async def _sync_user_command_menu(bot: Any, user_id: int, lang: str, user_is_admin: bool) -> None:
    try:
        await bot.set_my_commands(
            _commands_for_lang(lang, include_admin=user_is_admin),
            scope=BotCommandScopeChat(chat_id=user_id),
        )
    except Exception:
        pass


async def _sync_chat_menu_button(bot: Any, user_id: int, lang: str, ui_mode: str) -> None:
    try:
        app_url = get_webapp_url()
        if db.normalize_ui_mode(ui_mode) == "app" and app_url:
            await bot.set_chat_menu_button(
                chat_id=user_id,
                menu_button=MenuButtonWebApp(
                    text=i18n.t(lang, "menu_btn_app"),
                    web_app=WebAppInfo(url=app_url),
                ),
            )
        else:
            await bot.set_chat_menu_button(
                chat_id=user_id,
                menu_button=MenuButtonCommands(),
            )
    except Exception as exc:
        logger.debug("set_chat_menu_button skipped for %s: %s", user_id, exc)


async def _sync_user_preferences(
    bot: Any,
    user_id: int,
    lang: str,
    ui_mode: str,
    user_is_admin: bool,
) -> None:
    await asyncio.gather(
        _sync_user_command_menu(bot, user_id, lang, user_is_admin),
        _sync_chat_menu_button(bot, user_id, lang, ui_mode),
    )


async def _reply_or_edit(update: Update, text: str, reply_markup: Any = None) -> None:
    if update.callback_query and update.callback_query.message:
        try:
            await update.callback_query.edit_message_text(
                text=text,
                parse_mode=ParseMode.HTML,
                reply_markup=reply_markup,
            )
            return
        except Exception:
            await update.callback_query.message.reply_text(
                text=text,
                parse_mode=ParseMode.HTML,
                reply_markup=reply_markup,
            )
            return
    if update.message:
        await update.message.reply_text(
            text=text,
            parse_mode=ParseMode.HTML,
            reply_markup=reply_markup,
        )


async def _dashboard_payload(tg_user_id: int, tg_username: str, lang: str = "en") -> tuple[str, Any]:
    summary = await asyncio.to_thread(db.get_user_summary, tg_user_id)
    user_is_admin = tg_user_id in ADMIN_USER_IDS
    if not summary:
        return (
            i18n.t(lang, "not_registered"),
            kb.main_menu_keyboard(user_is_admin, lang),
        )
    eff_lang = summary.get("lang") or lang
    status_text = i18n.t(eff_lang, "status_active") if summary["enabled"] else i18n.t(eff_lang, "status_disabled")
    unl_line = (
        i18n.t(eff_lang, "unlimited_until_line", until=_format_until(summary["unlimited_until"]))
        if summary["is_unlimited"]
        else ""
    )
    text = i18n.t(
        eff_lang,
        "dashboard",
        status=status_text,
        balance=summary["balance"],
        unl_line=unl_line,
        username=esc(tg_username or summary["tg_username"] or "user"),
        uid=tg_user_id,
    )
    return text, kb.main_menu_keyboard(user_is_admin, eff_lang)


def _format_device_status(device_id: str, lang: str = "en") -> str:
    clean = str(device_id or "").strip()
    if not clean:
        return i18n.t(lang, "device_unbound")
    return i18n.t(lang, "device_bound_fmt", prefix=esc(clean[:12]))


async def _settings_payload(
    tg_user_id: int,
    lang: str = "en",
    ui_mode: str | None = None,
) -> tuple[str, Any]:
    mode = db.normalize_ui_mode(ui_mode) if ui_mode else await asyncio.to_thread(db.get_user_ui_mode, tg_user_id, "app")
    mode_label = i18n.t(lang, "mode_app" if mode == "app" else "mode_buttons")
    return i18n.t(lang, "settings_title", mode_label=mode_label), kb.settings_keyboard(lang, mode)


async def _app_launcher_payload(
    tg_user_id: int,
    tg_username: str,
    lang: str = "en",
    *,
    tab: str = "home",
) -> tuple[str, Any]:
    app_url = get_webapp_url()
    if not app_url:
        if tab == "plans":
            return await _plans_payload(tg_user_id, lang)
        if tab == "key":
            return await _balance_payload(tg_user_id, lang)
        return await _dashboard_payload(tg_user_id, tg_username, lang)

    summary = await asyncio.to_thread(db.get_user_summary, tg_user_id)
    if not summary:
        return i18n.t(lang, "not_registered"), kb.back_home_keyboard(lang)

    eff_lang = summary.get("lang") or lang
    status_text = i18n.t(eff_lang, "status_active") if summary["enabled"] else i18n.t(eff_lang, "status_disabled")
    unl_line = (
        i18n.t(eff_lang, "unlimited_until_line", until=_format_until(summary["unlimited_until"]))
        if summary["is_unlimited"]
        else ""
    )
    text = i18n.t(
        eff_lang,
        "dashboard",
        status=status_text,
        balance=summary["balance"],
        unl_line=unl_line,
        username=esc(tg_username or summary["tg_username"] or "user"),
        uid=tg_user_id,
    )
    return text, kb.app_launcher_keyboard(app_url, eff_lang, tab=tab)


async def _send_classic_dashboard(
    bot: Any,
    tg_user_id: int,
    tg_username: str,
    lang: str = "en",
    prefix: str = "",
) -> None:
    text, markup = await _dashboard_payload(tg_user_id, tg_username, lang)
    await bot.send_message(
        chat_id=tg_user_id,
        text=prefix + text,
        parse_mode=ParseMode.HTML,
        reply_markup=markup,
    )


async def _balance_payload(tg_user_id: int, lang: str = "en") -> tuple[str, Any]:
    summary = await asyncio.to_thread(db.get_user_summary, tg_user_id)
    if not summary:
        return i18n.t(lang, "start_first"), kb.back_home_keyboard(lang)
    eff_lang = summary.get("lang") or lang
    status = i18n.t(eff_lang, "status_enabled") if summary["enabled"] else i18n.t(eff_lang, "status_disabled")
    unl_text = (
        f"<code>{_format_until(summary['unlimited_until'])}</code>"
        if summary["is_unlimited"]
        else f"<code>{i18n.t(eff_lang, 'inactive')}</code>"
    )
    device_text = f"<code>{_format_device_status(summary.get('device_id', ''), eff_lang)}</code>"
    text = i18n.t(
        eff_lang,
        "balance_view",
        status=status,
        balance=summary["balance"],
        unl_text=unl_text,
        device_text=device_text,
        access_key=esc(summary["access_key"]),
    )
    return text, kb.balance_key_keyboard(summary["access_key"], eff_lang)


async def _plans_payload(tg_user_id: int | None = None, lang: str = "en") -> tuple[str, Any]:
    if tg_user_id is not None:
        prices, summary = await asyncio.gather(
            asyncio.to_thread(db.get_prices),
            asyncio.to_thread(db.get_user_summary, tg_user_id),
        )
    else:
        prices = await asyncio.to_thread(db.get_prices)
        summary = None

    eff_lang = (summary.get("lang") if summary else None) or lang
    per_req = prices.get("per request", 15)
    lines = [i18n.t(eff_lang, "plans_header")]
    if summary:
        lines.append(i18n.t(eff_lang, "plans_your_balance", balance=summary["balance"]))
        if summary["is_unlimited"]:
            lines.append(
                i18n.t(eff_lang, "plans_unlimited_until", until=_format_until(summary["unlimited_until"]))
            )
        lines.append("")
    lines.append(i18n.t(eff_lang, "plans_payg", per_req=per_req))
    lines.append(i18n.t(eff_lang, "plans_passes_title"))
    for key in db.sorted_plan_keys(prices):
        lines.append(
            i18n.t(eff_lang, "plans_item", label=esc(kb.format_plan_label(key, eff_lang)), cost=prices[key])
        )
    lines.append(i18n.t(eff_lang, "plans_footer"))
    return "\n".join(lines), kb.plans_keyboard(prices, eff_lang)


async def _admin_prices_payload(lang: str = "en") -> tuple[str, Any]:
    prices, pay_info = await asyncio.gather(
        asyncio.to_thread(db.get_prices),
        asyncio.to_thread(db.get_payment_instructions),
    )
    return i18n.t(lang, "adm_prices_panel", pay_info=esc(pay_info)), kb.admin_prices_keyboard(prices, lang)


async def _topup_payload(tg_user_id: int, lang: str = "en") -> tuple[str, Any]:
    pay_info, summary, stars_cfg = await asyncio.gather(
        asyncio.to_thread(db.get_payment_instructions),
        asyncio.to_thread(db.get_user_summary, tg_user_id),
        asyncio.to_thread(db.get_stars_config),
    )
    eff_lang = (summary.get("lang") if summary else None) or lang
    bal_line = i18n.t(eff_lang, "topup_cur_bal", balance=summary["balance"]) if summary else ""
    text = i18n.t(eff_lang, "topup_menu", bal_line=bal_line, pay_info=esc(pay_info))
    return text, kb.topup_amounts_keyboard(eff_lang, stars_enabled=bool(stars_cfg.get("enabled", True)))


def _help_text(user_is_admin: bool, lang: str = "en") -> str:
    text = i18n.t(lang, "help_user")
    if user_is_admin:
        text += i18n.t(lang, "help_admin")
    return text


def _topup_draft_text(
    amount: int,
    balance: int | None,
    pay_info: str,
    note: str = "",
    has_photo: bool = False,
    lang: str = "en",
) -> str:
    bal_line = i18n.t(lang, "topup_bal_short", balance=balance) if balance is not None else ""
    note_val = f"<code>{esc(note[:300])}</code>" if note else i18n.t(lang, "word_none")
    photo_status = i18n.t(lang, "photo_attached") if has_photo else i18n.t(lang, "photo_optional")
    return i18n.t(
        lang,
        "topup_draft",
        amount=amount,
        bal_line=bal_line,
        pay_info=esc(pay_info[:300]),
        note=note_val,
        photo_status=photo_status,
    )


def _topup_submitted_text(pending: dict[str, Any], lang: str = "en") -> str:
    text = i18n.t(lang, "topup_submitted", req_id=esc(pending["id"]), amount=pending["amount"])
    if pending.get("note"):
        text += i18n.t(lang, "topup_submitted_note", note=esc(str(pending["note"])[:400]))
    text += i18n.t(lang, "topup_submitted_tail")
    return text


async def _submit_topup_draft(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    *,
    tg_user_id: int,
    tg_username: str,
    chat_id: int,
    amount: int,
    note: str = "",
    photo_file_id: str = "",
    lang: str = "en",
) -> None:
    summary = await asyncio.to_thread(db.get_user_summary, tg_user_id)
    if not summary:
        await asyncio.to_thread(db.clear_session, tg_user_id)
        await _reply_or_edit(update, i18n.t(lang, "start_first"), kb.back_home_keyboard(lang))
        return
    eff_lang = summary.get("lang") or lang
    try:
        pending = await asyncio.to_thread(
            db.create_pending_topup,
            chat_id=chat_id,
            tg_user_id=tg_user_id,
            tg_username=tg_username,
            access_key=summary["access_key"],
            amount=amount,
            note=note,
            photo_file_id=photo_file_id,
        )
    except db.BotDbError as exc:
        await _reply_or_edit(update, f"❌ {esc(i18n.err_text(eff_lang, exc))}", kb.back_home_keyboard(eff_lang))
        return

    await asyncio.to_thread(db.clear_session, tg_user_id)
    confirm_text = _topup_submitted_text(pending, eff_lang)

    if update.callback_query and update.callback_query.message:
        q = update.callback_query
        if photo_file_id and q.message.photo:
            try:
                await q.edit_message_caption(
                    caption=confirm_text,
                    parse_mode=ParseMode.HTML,
                    reply_markup=kb.back_home_keyboard(eff_lang),
                )
            except Exception:
                await q.message.reply_photo(
                    photo=photo_file_id,
                    caption=confirm_text,
                    parse_mode=ParseMode.HTML,
                    reply_markup=kb.back_home_keyboard(eff_lang),
                )
        elif photo_file_id:
            await q.message.reply_photo(
                photo=photo_file_id,
                caption=confirm_text,
                parse_mode=ParseMode.HTML,
                reply_markup=kb.back_home_keyboard(eff_lang),
            )
        else:
            await _reply_or_edit(update, confirm_text, kb.back_home_keyboard(eff_lang))
    elif update.message:
        if photo_file_id:
            await update.message.reply_photo(
                photo=photo_file_id,
                caption=confirm_text,
                parse_mode=ParseMode.HTML,
                reply_markup=kb.back_home_keyboard(eff_lang),
            )
        else:
            await update.message.reply_text(
                confirm_text,
                parse_mode=ParseMode.HTML,
                reply_markup=kb.back_home_keyboard(eff_lang),
            )

    await _notify_admins_topup(context.bot, pending, photo_file_id=photo_file_id)


async def _notify_admins_topup(
    bot: Any,
    pending: dict[str, Any],
    photo_file_id: str = "",
    photo_bytes: bytes | None = None,
) -> None:
    req_id = pending["id"]
    uname = pending.get("tg_username") or "no_username"
    text = (
        f"💳 <b>Top-Up Request</b> <code>{esc(req_id)}</code>\n\n"
        f"<b>From:</b> @{esc(uname)} (id: <code>{esc(pending['tg_user_id'])}</code>)\n"
        f"<b>Amount:</b> <code>{pending['amount']}</code> credits\n"
        f"<b>Access key:</b> <code>{esc(pending.get('access_key', ''))}</code>\n"
    )
    if pending.get("note"):
        text += f"<b>Note:</b> <code>{esc(str(pending['note'])[:450])}</code>\n"

    for admin_id in ADMIN_USER_IDS:
        try:
            adm_lang = await asyncio.to_thread(db.get_user_lang, admin_id, "en")
            markup = kb.topup_admin_review_keyboard(req_id, adm_lang)
            if photo_file_id:
                await bot.send_photo(
                    chat_id=admin_id,
                    photo=photo_file_id,
                    caption=text,
                    parse_mode=ParseMode.HTML,
                    reply_markup=markup,
                )
            elif photo_bytes:
                await bot.send_photo(
                    chat_id=admin_id,
                    photo=io.BytesIO(photo_bytes),
                    caption=text,
                    parse_mode=ParseMode.HTML,
                    reply_markup=markup,
                )
            else:
                await bot.send_message(
                    chat_id=admin_id,
                    text=text,
                    parse_mode=ParseMode.HTML,
                    reply_markup=markup,
                )
        except Exception as exc:
            logger.warning("Failed to notify admin %s about topup %s: %s", admin_id, req_id, exc)


async def _forward_support_to_admins(
    bot: Any,
    update: Update,
    text: str,
    photo_file_id: str = "",
) -> None:
    u = update.effective_user
    uid = u.id if u else 0
    uname = (u.username or "no_username") if u else "unknown"
    chat_id = update.effective_chat.id if update.effective_chat else uid

    header = (
        f"📩 <b>Support Message</b>\n"
        f"<b>From:</b> @{esc(uname)} (id: <code>{uid}</code>)\n"
    )
    if text:
        header += f"\n<code>{esc(text)}</code>\n"
    header += "\n<i>Reply to this message directly to answer the user.</i>"

    for admin_id in ADMIN_USER_IDS:
        try:
            if photo_file_id:
                sent = await bot.send_photo(
                    chat_id=admin_id,
                    photo=photo_file_id,
                    caption=header,
                    parse_mode=ParseMode.HTML,
                )
            else:
                sent = await bot.send_message(
                    chat_id=admin_id,
                    text=header,
                    parse_mode=ParseMode.HTML,
                )
            await asyncio.to_thread(
                db.save_support_link,
                admin_id,
                sent.message_id,
                chat_id,
                uid,
                uname,
            )
        except Exception as exc:
            logger.warning("Failed forwarding support message to %s: %s", admin_id, exc)


def _user_card_text(summary: dict[str, Any], lang: str = "en") -> str:
    status = i18n.t(lang, "status_enabled") if summary["enabled"] else i18n.t(lang, "status_disabled")
    unl = (
        f"<code>{_format_until(summary['unlimited_until'])}</code>"
        if summary["is_unlimited"]
        else f"<code>{i18n.t(lang, 'inactive')}</code>"
    )
    dev_status = _format_device_status(summary.get("device_id", ""), lang)
    return (
        "👤 <b>User Details</b>\n\n"
        f"<b>Telegram ID:</b> <code>{esc(summary['tg_user_id'])}</code>\n"
        f"<b>Username:</b> @{esc(summary.get('tg_username') or 'no_username')}\n"
        f"<b>Lang:</b> <code>{esc(summary.get('lang', 'en'))}</code>\n"
        f"<b>Status:</b> {status}\n"
        f"<b>Balance:</b> <code>{summary['balance']}</code>\n"
        f"<b>Unlimited:</b> {unl}\n"
        f"<b>Device:</b> <code>{dev_status}</code>\n"
        f"<b>Access Key:</b> <code>{esc(summary['access_key'])}</code>"
    )


# ==================== Command Handlers ====================

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not user or not update.message:
        return
    await asyncio.to_thread(db.clear_session, user.id)
    uname = user.username or ""
    note = " ".join(context.args).strip() if context.args else ""
    initial_lang = i18n.normalize_lang(getattr(user, "language_code", None))

    existing = await asyncio.to_thread(db.get_user_summary, user.id)
    is_priv = bool(update.effective_chat and update.effective_chat.type == "private")
    app_url = get_webapp_url()
    if existing:
        eff_lang = existing.get("lang") or initial_lang
        eff_mode = db.normalize_ui_mode(existing.get("ui_mode"))
        await _sync_user_preferences(context.bot, user.id, eff_lang, eff_mode, is_admin(update))
        if is_priv and eff_mode == "app" and app_url:
            text, markup = await _app_launcher_payload(user.id, uname, eff_lang, tab="home")
        else:
            text, markup = await _dashboard_payload(user.id, uname, eff_lang)
        await update.message.reply_text(text, parse_mode=ParseMode.HTML, reply_markup=markup)
        return

    try:
        reg = await asyncio.to_thread(
            db.register_user,
            user.id,
            uname,
            REGISTER_DEFAULT_BALANCE,
            note,
            initial_lang,
        )
        await _sync_user_preferences(context.bot, user.id, reg["lang"], "app", is_admin(update))
        msg = i18n.t(
            reg["lang"],
            "welcome_registered",
            balance=reg["balance"],
            access_key=esc(reg["access_key"]),
        )
        markup = (
            kb.app_launcher_keyboard(app_url, reg["lang"], tab="settings")
            if (is_priv and app_url)
            else kb.balance_key_keyboard(reg["access_key"], reg["lang"])
        )
        await update.message.reply_text(msg, parse_mode=ParseMode.HTML, reply_markup=markup)
    except db.BotDbError as exc:
        if exc.code == "already_registered":
            eff_lang = await _get_lang(update)
            eff_mode = await _get_ui_mode(update)
            if is_priv and eff_mode == "app" and app_url:
                text, markup = await _app_launcher_payload(user.id, uname, eff_lang, tab="home")
            else:
                text, markup = await _dashboard_payload(user.id, uname, eff_lang)
            await update.message.reply_text(text, parse_mode=ParseMode.HTML, reply_markup=markup)
        else:
            await update.message.reply_text(
                f"❌ {esc(i18n.err_text(initial_lang, exc))}",
                parse_mode=ParseMode.HTML,
            )


async def cmd_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not user:
        return
    await asyncio.to_thread(db.clear_session, user.id)
    lang = await _get_lang(update)
    is_priv = bool(update.effective_chat and update.effective_chat.type == "private")
    if is_priv and await _get_ui_mode(update) == "app" and get_webapp_url():
        text, markup = await _app_launcher_payload(user.id, user.username or "", lang, tab="home")
    else:
        text, markup = await _dashboard_payload(user.id, user.username or "", lang)
    await _reply_or_edit(update, text, markup)


async def cmd_settings(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not user:
        return
    await asyncio.to_thread(db.clear_session, user.id)
    lang = await _get_lang(update)
    text, markup = await _settings_payload(user.id, lang)
    await _reply_or_edit(update, text, markup)


async def cmd_mode(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not user:
        return
    await asyncio.to_thread(db.clear_session, user.id)
    lang = await _get_lang(update)
    args = context.args or []
    if not args:
        text, markup = await _settings_payload(user.id, lang)
        await _reply_or_edit(update, text, markup)
        return

    raw = args[0].strip().lower()
    if raw in ("a", "app", "miniapp", "webapp", "w", "widget", "widgets"):
        chosen = "app"
    elif raw in ("b", "btn", "button", "buttons", "classic"):
        chosen = "buttons"
    else:
        text, markup = await _settings_payload(user.id, lang)
        await _reply_or_edit(update, text, markup)
        return

    await asyncio.to_thread(db.set_user_ui_mode, user.id, chosen)
    await _sync_user_preferences(context.bot, user.id, lang, chosen, is_admin(update))
    is_priv = bool(update.effective_chat and update.effective_chat.type == "private")
    if chosen == "app" and is_priv and get_webapp_url():
        text, markup = await _app_launcher_payload(user.id, user.username or "", lang, tab="home")
        await _reply_or_edit(update, i18n.t(lang, "mode_switched_app") + text, markup)
        return

    text, markup = await _dashboard_payload(user.id, user.username or "", lang)
    prefix = i18n.t(lang, "mode_switched_app" if chosen == "app" else "mode_switched_buttons")
    await _reply_or_edit(update, prefix + text, markup)


async def cmd_lang(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not user:
        return
    await asyncio.to_thread(db.clear_session, user.id)
    args = context.args or []
    if args and args[0].strip().lower() in ("en", "eng", "ru", "rus"):
        chosen = i18n.normalize_lang(args[0])
        await asyncio.to_thread(db.set_user_lang, user.id, chosen)
        ui_mode = await _get_ui_mode(update)
        await _sync_user_preferences(context.bot, user.id, chosen, ui_mode, is_admin(update))
        text, markup = await _settings_payload(user.id, chosen, ui_mode=ui_mode)
        await _reply_or_edit(update, i18n.t(chosen, "lang_updated") + text, markup)
        return
    lang = await _get_lang(update)
    text, markup = await _settings_payload(user.id, lang)
    await _reply_or_edit(update, text, markup)


async def cmd_balance(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not user:
        return
    await asyncio.to_thread(db.clear_session, user.id)
    lang = await _get_lang(update)
    is_priv = bool(update.effective_chat and update.effective_chat.type == "private")
    if is_priv and await _get_ui_mode(update) == "app" and get_webapp_url():
        text, markup = await _app_launcher_payload(user.id, user.username or "", lang, tab="settings")
    else:
        text, markup = await _balance_payload(user.id, lang)
    await _reply_or_edit(update, text, markup)


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    lang = await _get_lang(update)
    await _reply_or_edit(update, _help_text(is_admin(update), lang), kb.back_home_keyboard(lang))


async def cmd_plans(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not user:
        return
    await asyncio.to_thread(db.clear_session, user.id)
    lang = await _get_lang(update)
    is_priv = bool(update.effective_chat and update.effective_chat.type == "private")
    if is_priv and await _get_ui_mode(update) == "app" and get_webapp_url():
        text, markup = await _app_launcher_payload(user.id, user.username or "", lang, tab="plans")
    else:
        text, markup = await _plans_payload(user.id, lang)
    await _reply_or_edit(update, text, markup)


async def cmd_rotate(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not user:
        return
    await asyncio.to_thread(db.clear_session, user.id)
    lang = await _get_lang(update)
    summary = await asyncio.to_thread(db.get_user_summary, user.id)
    if not summary:
        await _reply_or_edit(update, i18n.t(lang, "start_first"), kb.back_home_keyboard(lang))
        return
    await _reply_or_edit(update, i18n.t(lang, "rotate_ask"), kb.rotate_confirm_keyboard(lang))


async def cmd_reset_device(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not user:
        return
    await asyncio.to_thread(db.clear_session, user.id)
    lang = await _get_lang(update)
    summary = await asyncio.to_thread(db.get_user_summary, user.id)
    if not summary:
        await _reply_or_edit(update, i18n.t(lang, "start_first"), kb.back_home_keyboard(lang))
        return
    await _reply_or_edit(update, i18n.t(lang, "reset_device_confirm"), kb.device_reset_confirm_keyboard(lang))


async def cmd_topup(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not user or not update.message:
        return
    await asyncio.to_thread(db.clear_session, user.id)
    lang = await _get_lang(update)
    summary = await asyncio.to_thread(db.get_user_summary, user.id)
    if not summary:
        await update.message.reply_text(i18n.t(lang, "start_first"))
        return

    args = context.args or []
    if args:
        access_key = summary["access_key"]
        try:
            amount = int(args[0])
            note = " ".join(args[1:]).strip()
        except ValueError:
            if len(args) >= 2:
                access_key = args[0].strip()
                try:
                    amount = int(args[1])
                except ValueError:
                    await update.message.reply_text(i18n.t(lang, "topup_usage"))
                    return
                note = " ".join(args[2:]).strip()
            else:
                await update.message.reply_text(i18n.t(lang, "topup_usage"))
                return

        try:
            pending = await asyncio.to_thread(
                db.create_pending_topup,
                chat_id=update.effective_chat.id,
                tg_user_id=user.id,
                tg_username=user.username or "",
                access_key=access_key,
                amount=amount,
                note=note,
            )
        except db.BotDbError as exc:
            await update.message.reply_text(f"❌ {esc(i18n.err_text(lang, exc))}")
            return

        await update.message.reply_text(
            _topup_submitted_text(pending, lang),
            parse_mode=ParseMode.HTML,
            reply_markup=kb.back_home_keyboard(lang),
        )
        await _notify_admins_topup(context.bot, pending)
        return

    text, markup = await _topup_payload(user.id, lang)
    await update.message.reply_text(
        text,
        parse_mode=ParseMode.HTML,
        reply_markup=markup,
    )


async def cmd_promo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not user or not update.message:
        return
    lang = await _get_lang(update)
    args = context.args or []
    if not args:
        await asyncio.to_thread(db.set_session, user.id, "await_promo_code", {})
        await update.message.reply_text(
            i18n.t(lang, "promo_prompt"),
            parse_mode=ParseMode.HTML,
            reply_markup=kb.cancel_keyboard("menu:home", lang),
        )
        return

    code = args[0].strip()
    try:
        res = await asyncio.to_thread(db.redeem_promo, user.id, user.username or "", code)
        await update.message.reply_text(
            i18n.t(
                lang,
                "promo_applied",
                code=esc(res["promo_code"]),
                bonus=res["bonus"],
                new_balance=res["new_balance"],
            ),
            parse_mode=ParseMode.HTML,
            reply_markup=kb.back_home_keyboard(lang),
        )
    except db.BotDbError as exc:
        await update.message.reply_text(f"❌ {esc(i18n.err_text(lang, exc))}")


async def cmd_support(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not user or not update.message:
        return
    lang = await _get_lang(update)
    args = context.args or []

    # Backward-compatible admin direct message: /message <id|@user> <text...>
    if is_admin(update) and len(args) >= 2:
        target = args[0].strip()
        text = " ".join(args[1:]).strip()
        chat_id: int | None = None
        if target.isdigit():
            chat_id = int(target)
        else:
            found = await asyncio.to_thread(db.lookup_user, target)
            if found and str(found["tg_user_id"]).isdigit():
                chat_id = int(found["tg_user_id"])
            else:
                try:
                    t = target if target.startswith("@") else f"@{target}"
                    chat = await context.bot.get_chat(t)
                    chat_id = chat.id
                except Exception:
                    chat_id = None
        if chat_id is None:
            await update.message.reply_text(i18n.t(lang, "adm_user_not_found"))
            return
        try:
            u_lang = await asyncio.to_thread(db.get_user_lang, chat_id, "en")
            await context.bot.send_message(
                chat_id=chat_id,
                text=i18n.t(u_lang, "admin_msg_hdr", text=esc(text)),
                parse_mode=ParseMode.HTML,
            )
            await update.message.reply_text("✅ Sent to user.")
        except Exception as exc:
            await update.message.reply_text(f"❌ Failed to send: {exc}")
        return

    text = " ".join(args).strip()
    if text:
        await _forward_support_to_admins(context.bot, update, text)
        await update.message.reply_text(
            i18n.t(lang, "support_sent"),
            reply_markup=kb.back_home_keyboard(lang),
        )
        return

    await asyncio.to_thread(db.set_session, user.id, "await_support_msg", {})
    await update.message.reply_text(
        i18n.t(lang, "support_prompt"),
        parse_mode=ParseMode.HTML,
        reply_markup=kb.cancel_keyboard("menu:home", lang),
    )


async def cmd_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not user:
        return
    await asyncio.to_thread(db.clear_session, user.id)
    lang = await _get_lang(update)
    text, markup = await _dashboard_payload(user.id, user.username or "", lang)
    await _reply_or_edit(update, i18n.t(lang, "canceled") + text, markup)


# ==================== Admin Commands ====================

async def cmd_admin(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    lang = await _get_lang(update)
    if not is_admin(update):
        await _reply_or_edit(update, i18n.t(lang, "unauthorized"))
        return
    await asyncio.to_thread(db.clear_session, update.effective_user.id)
    await _reply_or_edit(update, i18n.t(lang, "adm_panel"), kb.admin_menu_keyboard(lang))


async def cmd_edit_plans(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    lang = await _get_lang(update)
    if not is_admin(update):
        await _reply_or_edit(update, i18n.t(lang, "unauthorized"))
        return
    await asyncio.to_thread(db.clear_session, update.effective_user.id)
    args = context.args or []
    if args:
        action = args[0].strip().lower()
        try:
            if action in ("add", "edit", "set") and len(args) >= 3:
                plan_key = args[1].strip()
                price = int(args[2].strip())
                await asyncio.to_thread(db.add_or_update_plan, plan_key, price)
                text, markup = await _admin_prices_payload(lang)
                await _reply_or_edit(
                    update,
                    f"✅ Saved plan <code>{esc(plan_key)}</code> = <code>{price}</code>.\n\n{text}",
                    markup,
                )
                return
            if action in ("remove", "del", "delete", "rm") and len(args) >= 2:
                plan_key = args[1].strip()
                await asyncio.to_thread(db.delete_plan, plan_key)
                text, markup = await _admin_prices_payload(lang)
                await _reply_or_edit(
                    update,
                    f"🗑 Removed plan <code>{esc(plan_key)}</code>.\n\n{text}",
                    markup,
                )
                return
            await _reply_or_edit(
                update,
                "Usage:\n"
                "/edit_plans — Open Plan Manager UI\n"
                "/edit_plans add &lt;plan&gt; &lt;price&gt; <i>(e.g. 12h 450, 7d 2500, 1m 7000)</i>\n"
                "/edit_plans remove &lt;plan&gt;",
            )
            return
        except ValueError:
            await _reply_or_edit(update, "❌ Price must be a non-negative integer.")
            return
        except db.BotDbError as exc:
            await _reply_or_edit(update, f"❌ {esc(i18n.err_text(lang, exc))}")
            return

    text, markup = await _admin_prices_payload(lang)
    await _reply_or_edit(update, text, markup)


async def cmd_user(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update) or not update.message:
        return
    lang = await _get_lang(update)
    args = context.args or []
    if not args:
        await asyncio.to_thread(db.set_session, update.effective_user.id, "adm_lookup_user", {})
        await update.message.reply_text(
            i18n.t(lang, "adm_lookup_prompt"),
            parse_mode=ParseMode.HTML,
            reply_markup=kb.cancel_keyboard("adm:home", lang),
        )
        return
    summary = await asyncio.to_thread(db.lookup_user, args[0])
    if not summary:
        await update.message.reply_text(i18n.t(lang, "adm_user_not_found"))
        return
    await update.message.reply_text(
        _user_card_text(summary, lang),
        parse_mode=ParseMode.HTML,
        reply_markup=kb.admin_user_actions_keyboard(summary["tg_user_id"], summary["enabled"], lang),
    )


async def cmd_toggle(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    lang = await _get_lang(update)
    if not is_admin(update) or not update.message:
        await _reply_or_edit(update, i18n.t(lang, "unauthorized"))
        return
    args = context.args or []
    if len(args) < 2:
        await update.message.reply_text("Usage: /toggle <access_key_or_id> <on|off>")
        return
    decision = _parse_bool_token(args[1])
    if decision is None:
        await update.message.reply_text("Second arg must be on/off.")
        return
    target = args[0].strip()
    try:
        if target.isdigit():
            res = await asyncio.to_thread(db.admin_toggle_user, tg_user_id=target, enabled=decision)
        else:
            res = await asyncio.to_thread(db.admin_toggle_user, access_key=target, enabled=decision)
        await update.message.reply_text(f"✅ Key enabled = <code>{res['enabled']}</code>", parse_mode=ParseMode.HTML)
    except db.BotDbError as exc:
        await update.message.reply_text(f"❌ {esc(i18n.err_text(lang, exc))}")


async def cmd_promo_gen(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    lang = await _get_lang(update)
    if not is_admin(update) or not update.message:
        await _reply_or_edit(update, i18n.t(lang, "unauthorized"))
        return
    args = context.args or []
    if not args:
        await asyncio.to_thread(db.set_session, update.effective_user.id, "adm_promo_gen", {})
        await update.message.reply_text(
            i18n.t(lang, "adm_promo_prompt"),
            parse_mode=ParseMode.HTML,
            reply_markup=kb.cancel_keyboard("adm:promos", lang),
        )
        return
    try:
        amount = int(args[0])
        max_uses = int(args[1]) if len(args) >= 2 else 0
        days_valid = int(args[2]) if len(args) >= 3 else 0
        prefix = args[3].strip().upper() if len(args) >= 4 else ""
        note = " ".join(args[4:]).strip() if len(args) >= 5 else ""
        res = await asyncio.to_thread(
            db.generate_promo,
            amount=amount,
            max_uses=max_uses,
            days_valid=days_valid,
            prefix=prefix,
            note=note,
        )
        exp_str = _format_until(res["expires_at"]) if res.get("expires_at") else "Never"
        await update.message.reply_text(
            f"✅ <b>Promo Created</b>\n\n"
            f"<b>Code:</b> <code>{esc(res['code'])}</code>\n"
            f"<b>Bonus:</b> <code>+{res['amount']}</code>\n"
            f"<b>Max Uses:</b> <code>{res['max_uses'] or 'unlimited'}</code>\n"
            f"<b>Expires:</b> <code>{exp_str}</code>\n\n"
            f"Redeem: <code>/promo {esc(res['code'])}</code>",
            parse_mode=ParseMode.HTML,
        )
    except ValueError:
        await update.message.reply_text("Usage: /promo_gen <amount> [max_uses] [days_valid] [prefix]")
    except db.BotDbError as exc:
        await update.message.reply_text(f"❌ {esc(i18n.err_text(lang, exc))}")


async def cmd_topup_control(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    lang = await _get_lang(update)
    if not is_admin(update) or not update.message:
        await _reply_or_edit(update, i18n.t(lang, "unauthorized"))
        return
    args = context.args or []
    if len(args) < 3:
        await update.message.reply_text("Usage: /topup_control <access_key> <amount> <true|false>")
        return
    access_key = args[0].strip()
    try:
        amount = int(args[1].strip())
    except ValueError:
        await update.message.reply_text(i18n.t(lang, "amount_int_err"))
        return
    decision = _parse_bool_token(args[2])
    if decision is None:
        await update.message.reply_text("Decision must be true/false.")
        return
    pending = await asyncio.to_thread(db.find_pending_topup_by_key_amount, access_key, amount)
    if not pending:
        await update.message.reply_text("❌ No pending topup found for that key + amount.")
        return
    try:
        res = await asyncio.to_thread(
            db.resolve_pending_topup,
            pending["id"],
            approve=decision,
            admin_id=update.effective_user.id,
        )
        await _notify_user_topup_resolution(context.bot, res)
        await update.message.reply_text(
            f"{'✅ Approved' if decision else '🛑 Rejected'} request <code>{esc(pending['id'])}</code>.",
            parse_mode=ParseMode.HTML,
        )
    except db.BotDbError as exc:
        await update.message.reply_text(f"❌ {esc(i18n.err_text(lang, exc))}")


async def _notify_user_topup_resolution(bot: Any, res: dict[str, Any]) -> None:
    chat_id = res.get("chat_id")
    if not chat_id:
        return
    try:
        u_lang = await asyncio.to_thread(db.get_user_lang, res.get("tg_user_id") or chat_id, "en")
        if res["status"] == "approved":
            msg = i18n.t(
                u_lang,
                "topup_approved_user",
                amount=res["amount"],
                new_balance=res["new_balance"],
            )
        else:
            msg = i18n.t(
                u_lang,
                "topup_rejected_user",
                req_id=esc(res["id"]),
                amount=res["amount"],
            )
        await bot.send_message(chat_id=chat_id, text=msg, parse_mode=ParseMode.HTML)
    except Exception:
        pass


async def _notify_admins_device_reset(bot: Any, req: dict[str, Any]) -> None:
    req_id = req["id"]
    uname = req.get("tg_username") or "no_username"
    user_tag = f"@{esc(uname)}" if uname != "no_username" else "<code>no_username</code>"
    for admin_id in ADMIN_USER_IDS:
        try:
            adm_lang = await asyncio.to_thread(db.get_user_lang, admin_id, "en")
            text = i18n.t(
                adm_lang,
                "reset_device_admin_notif",
                req_id=esc(req_id),
                user_tag=user_tag,
                uid=esc(req.get("tg_user_id", "")),
                device_id=esc(req.get("device_id", "")),
            )
            await bot.send_message(
                chat_id=admin_id,
                text=text,
                parse_mode=ParseMode.HTML,
                reply_markup=kb.device_reset_admin_review_keyboard(req_id, adm_lang),
            )
        except Exception as exc:
            logger.warning("Failed to notify admin %s about device reset %s: %s", admin_id, req_id, exc)


async def _notify_user_device_reset_resolution(bot: Any, res: dict[str, Any]) -> None:
    chat_id = res.get("chat_id") or res.get("tg_user_id")
    if not chat_id:
        return
    try:
        u_lang = await asyncio.to_thread(db.get_user_lang, res.get("tg_user_id") or chat_id, "en")
        if res["status"] == "approved":
            msg = i18n.t(u_lang, "reset_device_approved_user")
        else:
            msg = i18n.t(u_lang, "reset_device_rejected_user", req_id=esc(res["id"]))
        await bot.send_message(chat_id=int(chat_id), text=msg, parse_mode=ParseMode.HTML)
    except Exception:
        pass


# ==================== Callback Query Router ====================

async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    if not q or not q.data or not update.effective_user:
        return
    await q.answer()
    data = q.data
    uid = update.effective_user.id
    uname = update.effective_user.username or ""
    lang = await _get_lang(update)

    # Unified Settings (Language + UI Mode)
    if data in ("menu:settings", "menu:lang"):
        await asyncio.to_thread(db.clear_session, uid)
        text, markup = await _settings_payload(uid, lang)
        await _reply_or_edit(update, text, markup)
        return

    if data.startswith("lang:set:"):
        chosen = i18n.normalize_lang(data.split(":", 2)[2])
        await asyncio.to_thread(db.set_user_lang, uid, chosen)
        ui_mode = await _get_ui_mode(update)
        await _sync_user_preferences(context.bot, uid, chosen, ui_mode, is_admin(update))
        text, markup = await _settings_payload(uid, chosen, ui_mode=ui_mode)
        await _reply_or_edit(update, i18n.t(chosen, "lang_updated") + text, markup)
        return

    if data.startswith("mode:set:"):
        chosen = db.normalize_ui_mode(data.split(":", 2)[2])
        await asyncio.to_thread(db.set_user_ui_mode, uid, chosen)
        await _sync_user_preferences(context.bot, uid, lang, chosen, is_admin(update))
        is_priv = bool(update.effective_chat and update.effective_chat.type == "private")
        if chosen == "app" and is_priv and get_webapp_url():
            text, markup = await _app_launcher_payload(uid, uname, lang, tab="home")
            await _reply_or_edit(update, i18n.t(lang, "mode_switched_app") + text, markup)
            return
        text, markup = await _dashboard_payload(uid, uname, lang)
        prefix = i18n.t(lang, "mode_switched_app" if chosen == "app" else "mode_switched_buttons")
        await _reply_or_edit(update, prefix + text, markup)
        return

    # User navigation
    if data == "menu:home":
        await asyncio.to_thread(db.clear_session, uid)
        text, markup = await _dashboard_payload(uid, uname, lang)
        await _reply_or_edit(update, text, markup)
        return

    if data == "menu:balance":
        await asyncio.to_thread(db.clear_session, uid)
        text, markup = await _balance_payload(uid, lang)
        await _reply_or_edit(update, text, markup)
        return

    if data == "menu:plans":
        await asyncio.to_thread(db.clear_session, uid)
        text, markup = await _plans_payload(uid, lang)
        await _reply_or_edit(update, text, markup)
        return

    if data == "menu:topup":
        await asyncio.to_thread(db.clear_session, uid)
        text, markup = await _topup_payload(uid, lang)
        await _reply_or_edit(update, text, markup)
        return

    if data == "menu:promo":
        await asyncio.to_thread(db.set_session, uid, "await_promo_code", {})
        await _reply_or_edit(update, i18n.t(lang, "promo_prompt"), kb.cancel_keyboard("menu:home", lang))
        return

    if data == "menu:support":
        await asyncio.to_thread(db.set_session, uid, "await_support_msg", {})
        await _reply_or_edit(update, i18n.t(lang, "support_prompt"), kb.cancel_keyboard("menu:home", lang))
        return

    if data == "menu:help":
        await asyncio.to_thread(db.clear_session, uid)
        await _reply_or_edit(update, _help_text(uid in ADMIN_USER_IDS, lang), kb.back_home_keyboard(lang))
        return

    # Key rotation
    if data == "rotate:ask":
        await _reply_or_edit(update, i18n.t(lang, "rotate_ask"), kb.rotate_confirm_keyboard(lang))
        return

    if data == "rotate:confirm":
        try:
            res = await asyncio.to_thread(db.rotate_user_key, uid, uname)
            await _reply_or_edit(
                update,
                i18n.t(lang, "rotate_done", access_key=esc(res["access_key"])),
                kb.balance_key_keyboard(res["access_key"], lang),
            )
        except db.BotDbError as exc:
            await _reply_or_edit(update, f"❌ {esc(i18n.err_text(lang, exc))}", kb.back_home_keyboard(lang))
        return

    # Device unbind / reset
    if data == "dev_reset:ask":
        await _reply_or_edit(update, i18n.t(lang, "reset_device_confirm"), kb.device_reset_confirm_keyboard(lang))
        return

    if data == "dev_reset:confirm":
        try:
            chat_id = update.effective_chat.id if update.effective_chat else uid
            req = await asyncio.to_thread(
                db.create_device_reset_request,
                chat_id=chat_id,
                tg_user_id=uid,
                tg_username=uname,
            )
            await _notify_admins_device_reset(context.bot, req)
            await _reply_or_edit(
                update,
                i18n.t(lang, "reset_device_req_submitted", req_id=esc(req["id"])),
                kb.back_home_keyboard(lang),
            )
        except db.BotDbError as exc:
            await _reply_or_edit(update, f"❌ {esc(i18n.err_text(lang, exc))}", kb.back_home_keyboard(lang))
        return

    # Plans
    if data.startswith("plan:ask:"):
        plan_key = data.split(":", 2)[2]
        prices, summary, stars_cfg = await asyncio.gather(
            asyncio.to_thread(db.get_prices),
            asyncio.to_thread(db.get_user_summary, uid),
            asyncio.to_thread(db.get_stars_config),
        )
        if plan_key not in prices:
            await _reply_or_edit(update, i18n.t(lang, "plan_not_found"), kb.back_home_keyboard(lang))
            return
        cost = prices[plan_key]
        label = kb.format_plan_label(plan_key, lang)
        bal_lines = ""
        if summary:
            bal = summary["balance"]
            bal_lines = i18n.t(lang, "plan_confirm_bal", balance=bal)
            if bal >= cost:
                bal_lines += i18n.t(lang, "plan_confirm_after", after=bal - cost)
            else:
                bal_lines += i18n.t(lang, "plan_confirm_short", diff=cost - bal)
        stars_cost = (
            db.calc_plan_stars(plan_key, prices, stars_cfg)
            if stars_cfg.get("enabled", True) and int(cost or 0) > 0
            else None
        )
        await _reply_or_edit(
            update,
            i18n.t(lang, "plan_confirm_head", label=esc(label), cost=cost) + bal_lines,
            kb.plan_confirm_keyboard(plan_key, lang, stars_cost=stars_cost),
        )
        return

    if data.startswith("plan:buy:"):
        plan_key = data.split(":", 2)[2]
        try:
            res = await asyncio.to_thread(db.buy_unlimited_plan, uid, plan_key)
            action_word = i18n.t(lang, "plan_extended" if res["extended"] else "plan_activated")
            await _reply_or_edit(
                update,
                i18n.t(
                    lang,
                    "plan_purchased",
                    action=action_word,
                    label=esc(kb.format_plan_label(res["plan_key"], lang)),
                    price=res["price"],
                    balance=res["balance"],
                    until=_format_until(res["unlimited_until"]),
                ),
                kb.back_home_keyboard(lang),
            )
        except db.BotDbError as exc:
            prices = await asyncio.to_thread(db.get_prices)
            await _reply_or_edit(
                update,
                f"❌ {esc(i18n.err_text(lang, exc))}",
                kb.plans_keyboard(prices, lang),
            )
        return

    # Topup guided flow
    if data.startswith("topup:amt:"):
        amount = int(data.split(":", 2)[2])
        pay_info, summary = await asyncio.gather(
            asyncio.to_thread(db.get_payment_instructions),
            asyncio.to_thread(db.get_user_summary, uid),
        )
        await asyncio.to_thread(
            db.set_session,
            uid,
            "await_topup_draft",
            {"amount": amount, "note": "", "photo_file_id": ""},
        )
        bal = summary["balance"] if summary else None
        await _reply_or_edit(
            update,
            _topup_draft_text(amount, bal, pay_info, note="", has_photo=False, lang=lang),
            kb.topup_confirm_keyboard(has_photo=False, lang=lang),
        )
        return

    if data == "topup:custom":
        await asyncio.to_thread(db.set_session, uid, "await_topup_amount", {})
        await _reply_or_edit(
            update,
            i18n.t(lang, "topup_custom_prompt"),
            kb.cancel_keyboard("menu:topup", lang),
        )
        return

    if data == "topup:submit":
        sess = await asyncio.to_thread(db.get_session, uid)
        if not sess or sess.get("state") != "await_topup_draft":
            await _reply_or_edit(update, i18n.t(lang, "topup_draft_expired"), kb.topup_amounts_keyboard(lang))
            return
        sdata = sess.get("data", {})
        amount = int(sdata.get("amount", 0) or 0)
        note = str(sdata.get("note", "") or "")
        photo_id = str(sdata.get("photo_file_id", "") or "")
        chat_id = update.effective_chat.id if update.effective_chat else uid
        await _submit_topup_draft(
            update,
            context,
            tg_user_id=uid,
            tg_username=uname,
            chat_id=chat_id,
            amount=amount,
            note=note,
            photo_file_id=photo_id,
            lang=lang,
        )
        return

    if data == "topup:rm_photo":
        sess = await asyncio.to_thread(db.get_session, uid)
        if not sess or sess.get("state") != "await_topup_draft":
            await _reply_or_edit(update, i18n.t(lang, "topup_draft_expired"), kb.topup_amounts_keyboard(lang))
            return
        sdata = dict(sess.get("data", {}))
        sdata["photo_file_id"] = ""
        amount = int(sdata.get("amount", 0) or 0)
        note = str(sdata.get("note", "") or "")
        await asyncio.to_thread(db.set_session, uid, "await_topup_draft", sdata)
        pay_info, summary = await asyncio.gather(
            asyncio.to_thread(db.get_payment_instructions),
            asyncio.to_thread(db.get_user_summary, uid),
        )
        bal = summary["balance"] if summary else None
        draft_txt = _topup_draft_text(amount, bal, pay_info, note=note, has_photo=False, lang=lang)
        if q.message and q.message.photo:
            await q.message.reply_text(
                draft_txt,
                parse_mode=ParseMode.HTML,
                reply_markup=kb.topup_confirm_keyboard(has_photo=False, lang=lang),
            )
        else:
            await _reply_or_edit(update, draft_txt, kb.topup_confirm_keyboard(has_photo=False, lang=lang))
        return

    # Telegram Stars instant top-up / plan callbacks
    if data == "stars:menu":
        stars_cfg = await asyncio.to_thread(db.get_stars_config)
        if not stars_cfg.get("enabled", True):
            await _reply_or_edit(update, i18n.t(lang, "stars_disabled"), kb.topup_amounts_keyboard(lang, stars_enabled=False))
            return
        await _reply_or_edit(
            update,
            i18n.t(lang, "stars_menu", rate=stars_cfg["kzt_per_star"]),
            kb.stars_topup_keyboard(stars_cfg, lang),
        )
        return

    if data.startswith("stars:topup:"):
        try:
            kzt_amt = int(data.split(":", 2)[2])
        except ValueError:
            await _reply_or_edit(update, i18n.t(lang, "err_invalid_amount"), kb.back_home_keyboard(lang))
            return
        chat_id = update.effective_chat.id if update.effective_chat else uid
        try:
            await _send_star_invoice(
                context.bot,
                chat_id,
                uid=uid,
                kind="topup",
                lang=lang,
                kzt_amount=kzt_amt,
            )
        except db.BotDbError as exc:
            await _reply_or_edit(update, f"❌ {esc(i18n.err_text(lang, exc))}", kb.back_home_keyboard(lang))
        return

    if data.startswith("stars:plan:"):
        plan_key = data.split(":", 2)[2]
        chat_id = update.effective_chat.id if update.effective_chat else uid
        try:
            await _send_star_invoice(
                context.bot,
                chat_id,
                uid=uid,
                kind="plan",
                lang=lang,
                plan_key=plan_key,
            )
        except db.BotDbError as exc:
            await _reply_or_edit(update, f"❌ {esc(i18n.err_text(lang, exc))}", kb.back_home_keyboard(lang))
        return

    # Admin-only callbacks
    if not is_admin(update):
        await _reply_or_edit(update, i18n.t(lang, "unauthorized"), kb.back_home_keyboard(lang))
        return

    if data.startswith("topup_adm:"):
        _, action, req_id = data.split(":", 2)
        approve = action == "app"
        try:
            res = await asyncio.to_thread(
                db.resolve_pending_topup, req_id, approve=approve, admin_id=uid
            )
            await _notify_user_topup_resolution(context.bot, res)
            status_line = (
                f"✅ <b>Approved</b> by admin <code>{uid}</code> (new balance: <code>{res['new_balance']}</code>)"
                if approve
                else f"🛑 <b>Rejected</b> by admin <code>{uid}</code>"
            )
            caption_or_text = (
                f"💳 <b>Top-Up</b> <code>{esc(req_id)}</code>\n"
                f"<b>User:</b> @{esc(res.get('tg_username') or res['tg_user_id'])}\n"
                f"<b>Amount:</b> <code>{res['amount']}</code>\n\n"
                f"{status_line}"
            )
            if q.message and q.message.photo:
                await q.edit_message_caption(caption=caption_or_text, parse_mode=ParseMode.HTML)
            else:
                await _reply_or_edit(update, caption_or_text)
        except db.BotDbError as exc:
            await _reply_or_edit(update, f"⚠️ {esc(i18n.err_text(lang, exc))}", kb.admin_menu_keyboard(lang))
        return

    if data.startswith("dev_adm:"):
        _, action, req_id = data.split(":", 2)
        approve = action == "app"
        try:
            res = await asyncio.to_thread(
                db.resolve_device_reset_request, req_id, approve=approve, admin_id=uid
            )
            await _notify_user_device_reset_resolution(context.bot, res)
            status_line = (
                f"✅ <b>Approved</b> by admin <code>{uid}</code> (PC unbound)"
                if approve
                else f"🛑 <b>Rejected</b> by admin <code>{uid}</code>"
            )
            txt = (
                f"🖥 <b>PC Reset</b> <code>{esc(req_id)}</code>\n"
                f"<b>User:</b> @{esc(res.get('tg_username') or res['tg_user_id'])}\n"
                f"<b>Device ID:</b> <code>{esc(res.get('device_id', ''))}</code>\n\n"
                f"{status_line}"
            )
            await _reply_or_edit(update, txt)
        except db.BotDbError as exc:
            await _reply_or_edit(update, f"⚠️ {esc(i18n.err_text(lang, exc))}", kb.admin_menu_keyboard(lang))
        return

    if data == "adm:home":
        await asyncio.to_thread(db.clear_session, uid)
        await _reply_or_edit(update, i18n.t(lang, "adm_panel"), kb.admin_menu_keyboard(lang))
        return

    if data == "adm:pending":
        items = await asyncio.to_thread(db.list_pending_topups, 10)
        if not items:
            await _reply_or_edit(update, i18n.t(lang, "adm_no_pending"), kb.admin_menu_keyboard(lang))
            return
        lines = [i18n.t(lang, "adm_pending_hdr")]
        for item in items:
            uname_str = item.get("tg_username") or item.get("tg_user_id", "")
            lines.append(
                f"• <code>{esc(item['id'])}</code> — @{esc(uname_str)}: <b>{item['amount']}</b>"
                + (f" ({esc(item['note'])})" if item.get("note") else "")
            )
        await _reply_or_edit(update, "\n".join(lines), kb.admin_pending_list_keyboard(items, lang))
        return

    if data == "adm:lookup":
        await asyncio.to_thread(db.set_session, uid, "adm_lookup_user", {})
        await _reply_or_edit(update, i18n.t(lang, "adm_lookup_prompt"), kb.cancel_keyboard("adm:home", lang))
        return

    if data == "adm:promos":
        promos = await asyncio.to_thread(db.list_promos, 12)
        await _reply_or_edit(update, i18n.t(lang, "adm_promos_hdr"), kb.admin_promos_keyboard(promos, lang))
        return

    if data == "adm_p:new":
        await asyncio.to_thread(db.set_session, uid, "adm_promo_gen", {})
        await _reply_or_edit(update, i18n.t(lang, "adm_promo_prompt"), kb.cancel_keyboard("adm:promos", lang))
        return

    if data.startswith("adm_p:tog:"):
        code = data.split(":", 2)[2]
        await asyncio.to_thread(db.toggle_promo, code)
        promos = await asyncio.to_thread(db.list_promos, 12)
        await _reply_or_edit(
            update,
            i18n.t(lang, "adm_promos_updated", code=esc(code)),
            kb.admin_promos_keyboard(promos, lang),
        )
        return

    if data == "adm:prices":
        text, markup = await _admin_prices_payload(lang)
        await _reply_or_edit(update, text, markup)
        return

    if data == "adm:payment":
        await asyncio.to_thread(db.set_session, uid, "adm_edit_payment", {})
        await _reply_or_edit(update, i18n.t(lang, "adm_pay_prompt"), kb.cancel_keyboard("adm:prices", lang))
        return

    if data == "adm_pr:add":
        await asyncio.to_thread(db.set_session, uid, "adm_add_plan", {})
        await _reply_or_edit(update, i18n.t(lang, "adm_add_plan_prompt"), kb.cancel_keyboard("adm:prices", lang))
        return

    if data.startswith("adm_pr:edit:"):
        price_key = data.split(":", 2)[2]
        await asyncio.to_thread(db.set_session, uid, "adm_edit_price", {"key": price_key})
        await _reply_or_edit(
            update,
            i18n.t(lang, "adm_edit_price_prompt", key=esc(price_key)),
            kb.cancel_keyboard("adm:prices", lang),
        )
        return

    if data.startswith("adm_pr:del_ask:"):
        plan_key = data.split(":", 2)[2]
        await _reply_or_edit(
            update,
            i18n.t(lang, "adm_del_plan_ask", label=esc(kb.format_plan_label(plan_key, lang)), key=esc(plan_key)),
            kb.admin_plan_delete_confirm_keyboard(plan_key, lang),
        )
        return

    if data.startswith("adm_pr:del_ok:"):
        plan_key = data.split(":", 2)[2]
        try:
            await asyncio.to_thread(db.delete_plan, plan_key)
            text, markup = await _admin_prices_payload(lang)
            await _reply_or_edit(update, f"🗑 <code>{esc(plan_key)}</code>.\n\n{text}", markup)
        except db.BotDbError as exc:
            await _reply_or_edit(update, f"❌ {esc(i18n.err_text(lang, exc))}", kb.admin_menu_keyboard(lang))
        return

    if data == "adm:stats":
        st = await asyncio.to_thread(db.get_stats)
        await _reply_or_edit(update, i18n.t(lang, "adm_stats", **st), kb.admin_menu_keyboard(lang))
        return

    if data == "adm:broadcast":
        await asyncio.to_thread(db.set_session, uid, "adm_broadcast_text", {})
        await _reply_or_edit(update, i18n.t(lang, "adm_bc_prompt"), kb.cancel_keyboard("adm:home", lang))
        return

    if data == "adm_bc:send":
        sess = await asyncio.to_thread(db.get_session, uid)
        if not sess or sess.get("state") != "adm_broadcast_confirm":
            await _reply_or_edit(update, i18n.t(lang, "adm_bc_expired"), kb.admin_menu_keyboard(lang))
            return
        msg_text = sess.get("data", {}).get("text", "")
        await asyncio.to_thread(db.clear_session, uid)
        user_ids = await asyncio.to_thread(db.list_all_user_ids)
        sent_ok = 0
        failed = 0
        for target_id in user_ids:
            try:
                u_lang = await asyncio.to_thread(db.get_user_lang, target_id, "en")
                await context.bot.send_message(
                    chat_id=target_id,
                    text=i18n.t(u_lang, "broadcast_user_hdr", text=esc(msg_text)),
                    parse_mode=ParseMode.HTML,
                )
                sent_ok += 1
            except Exception:
                failed += 1
        await _reply_or_edit(
            update,
            i18n.t(lang, "adm_bc_done", sent=sent_ok, failed=failed),
            kb.admin_menu_keyboard(lang),
        )
        return

    if data.startswith("adm_u:"):
        parts = data.split(":")
        action = parts[1]
        target_uid = parts[2]
        if action == "tog":
            res = await asyncio.to_thread(db.admin_toggle_user, tg_user_id=target_uid)
            summary = await asyncio.to_thread(db.get_user_summary, target_uid)
            if summary:
                await _reply_or_edit(
                    update,
                    _user_card_text(summary, lang),
                    kb.admin_user_actions_keyboard(target_uid, res["enabled"], lang),
                )
        elif action in ("add", "sub"):
            await asyncio.to_thread(
                db.set_session,
                uid,
                "adm_user_balance",
                {"target_uid": target_uid, "sign": 1 if action == "add" else -1},
            )
            verb = "+" if action == "add" else "-"
            await _reply_or_edit(
                update,
                f"💵 Send integer amount ({verb}) for <code>{esc(target_uid)}</code>:",
                kb.cancel_keyboard("adm:home", lang),
            )
        elif action == "msg":
            await asyncio.to_thread(db.set_session, uid, "adm_user_msg", {"target_uid": target_uid})
            await _reply_or_edit(
                update,
                f"✉️ Send message for <code>{esc(target_uid)}</code>:",
                kb.cancel_keyboard("adm:home", lang),
            )
        elif action == "unl" and len(parts) >= 4:
            plan_key = parts[3]
            await asyncio.to_thread(db.admin_grant_unlimited, target_uid, plan_key)
            summary = await asyncio.to_thread(db.get_user_summary, target_uid)
            if summary:
                await _reply_or_edit(
                    update,
                    _user_card_text(summary, lang),
                    kb.admin_user_actions_keyboard(target_uid, summary["enabled"], lang),
                )
        elif action == "dev":
            await asyncio.to_thread(db.reset_user_device, target_uid, admin_override=True)
            summary = await asyncio.to_thread(db.get_user_summary, target_uid)
            if summary:
                await _reply_or_edit(
                    update,
                    f"{i18n.t(lang, 'adm_device_reset_done')}\n\n{_user_card_text(summary, lang)}",
                    kb.admin_user_actions_keyboard(target_uid, summary["enabled"], lang),
                )


# ==================== Message / Photo / Reply Handlers ====================

async def handle_admin_reply_to_support(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    msg = update.message
    if not msg or not msg.reply_to_message or not is_admin(update):
        return False
    admin_chat_id = update.effective_chat.id if update.effective_chat else 0
    reply_msg_id = msg.reply_to_message.message_id
    link = await asyncio.to_thread(db.get_support_link, admin_chat_id, reply_msg_id)
    if not link:
        return False

    user_chat_id = int(link["user_chat_id"])
    u_lang = await asyncio.to_thread(db.get_user_lang, link.get("user_id") or user_chat_id, "en")
    text = (msg.text or msg.caption or "").strip()
    try:
        if msg.photo:
            await context.bot.send_photo(
                chat_id=user_chat_id,
                photo=msg.photo[-1].file_id,
                caption=(
                    i18n.t(u_lang, "support_reply_hdr", text=esc(text))
                    if text
                    else i18n.t(u_lang, "support_reply_photo")
                ),
                parse_mode=ParseMode.HTML,
            )
        elif text:
            await context.bot.send_message(
                chat_id=user_chat_id,
                text=i18n.t(u_lang, "support_reply_hdr", text=esc(text)),
                parse_mode=ParseMode.HTML,
            )
        else:
            await msg.reply_text("❌ Unsupported reply content.")
            return True
        await msg.reply_text(f"✅ Reply delivered to @{link.get('username') or link.get('user_id')}.")
    except Exception as exc:
        await msg.reply_text(f"❌ Failed to deliver reply: {exc}")
    return True


async def handle_photo_caption(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.message
    user = update.effective_user
    if not msg or not msg.photo or not user:
        return

    if await handle_admin_reply_to_support(update, context):
        return

    lang = await _get_lang(update)
    cap = (msg.caption or "").strip()
    photo_id = msg.photo[-1].file_id

    # Caption commands (/topup, /support, /message)
    if cap.startswith("/topup"):
        parts = cap.split()
        summary = await asyncio.to_thread(db.get_user_summary, user.id)
        if not summary:
            await msg.reply_text(i18n.t(lang, "start_first"))
            return
        if len(parts) < 2:
            await msg.reply_text(i18n.t(lang, "topup_photo_usage"))
            return
        access_key = summary["access_key"]
        try:
            amount = int(parts[1])
            note = " ".join(parts[2:]).strip()
        except ValueError:
            if len(parts) >= 3:
                access_key = parts[1]
                try:
                    amount = int(parts[2])
                except ValueError:
                    await msg.reply_text(i18n.t(lang, "amount_int_err"))
                    return
                note = " ".join(parts[3:]).strip()
            else:
                await msg.reply_text(i18n.t(lang, "amount_int_err"))
                return
        try:
            pending = await asyncio.to_thread(
                db.create_pending_topup,
                chat_id=msg.chat_id,
                tg_user_id=user.id,
                tg_username=user.username or "",
                access_key=access_key,
                amount=amount,
                note=note,
                photo_file_id=photo_id,
            )
        except db.BotDbError as exc:
            await msg.reply_text(f"❌ {esc(i18n.err_text(lang, exc))}")
            return
        await msg.reply_photo(
            photo=photo_id,
            caption=_topup_submitted_text(pending, lang),
            parse_mode=ParseMode.HTML,
            reply_markup=kb.back_home_keyboard(lang),
        )
        await _notify_admins_topup(context.bot, pending, photo_file_id=photo_id)
        return

    if cap.startswith("/support") or cap.startswith("/message"):
        note = cap.split(maxsplit=1)[1].strip() if " " in cap else ""
        await _forward_support_to_admins(context.bot, update, note, photo_file_id=photo_id)
        await msg.reply_text(i18n.t(lang, "support_photo_sent"), reply_markup=kb.back_home_keyboard(lang))
        return

    # Otherwise check active session
    sess = await asyncio.to_thread(db.get_session, user.id)
    if not sess:
        return
    state = sess.get("state")
    if state == "await_topup_draft":
        sdata = dict(sess.get("data", {}))
        amount = int(sdata.get("amount", 0) or 0)
        note = cap if cap else str(sdata.get("note", "") or "")
        sdata["photo_file_id"] = photo_id
        sdata["note"] = note
        await asyncio.to_thread(db.set_session, user.id, "await_topup_draft", sdata)
        pay_info, summary = await asyncio.gather(
            asyncio.to_thread(db.get_payment_instructions),
            asyncio.to_thread(db.get_user_summary, user.id),
        )
        bal = summary["balance"] if summary else None
        await msg.reply_photo(
            photo=photo_id,
            caption=_topup_draft_text(amount, bal, pay_info, note=note, has_photo=True, lang=lang),
            parse_mode=ParseMode.HTML,
            reply_markup=kb.topup_confirm_keyboard(has_photo=True, lang=lang),
        )
    elif state == "await_support_msg":
        await asyncio.to_thread(db.clear_session, user.id)
        await _forward_support_to_admins(context.bot, update, cap, photo_file_id=photo_id)
        await msg.reply_text(i18n.t(lang, "support_photo_sent"), reply_markup=kb.back_home_keyboard(lang))


async def handle_text_session(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.message
    user = update.effective_user
    if not msg or not msg.text or not user:
        return

    if await handle_admin_reply_to_support(update, context):
        return

    sess = await asyncio.to_thread(db.get_session, user.id)
    if not sess:
        return

    lang = await _get_lang(update)
    state = sess.get("state")
    sdata = sess.get("data", {})
    raw_text = msg.text.strip()

    if state == "await_promo_code":
        await asyncio.to_thread(db.clear_session, user.id)
        try:
            res = await asyncio.to_thread(db.redeem_promo, user.id, user.username or "", raw_text)
            await msg.reply_text(
                i18n.t(
                    lang,
                    "promo_applied",
                    code=esc(res["promo_code"]),
                    bonus=res["bonus"],
                    new_balance=res["new_balance"],
                ),
                parse_mode=ParseMode.HTML,
                reply_markup=kb.back_home_keyboard(lang),
            )
        except db.BotDbError as exc:
            await msg.reply_text(
                f"❌ {esc(i18n.err_text(lang, exc))}",
                reply_markup=kb.back_home_keyboard(lang),
            )
        return

    if state == "await_support_msg":
        await asyncio.to_thread(db.clear_session, user.id)
        await _forward_support_to_admins(context.bot, update, raw_text)
        await msg.reply_text(i18n.t(lang, "support_sent"), reply_markup=kb.back_home_keyboard(lang))
        return

    if state == "await_topup_amount":
        try:
            amount = int(raw_text)
            if amount <= 0:
                raise ValueError
        except ValueError:
            await msg.reply_text(
                i18n.t(lang, "topup_invalid_int"),
                reply_markup=kb.cancel_keyboard("menu:topup", lang),
            )
            return
        pay_info, summary = await asyncio.gather(
            asyncio.to_thread(db.get_payment_instructions),
            asyncio.to_thread(db.get_user_summary, user.id),
        )
        bal = summary["balance"] if summary else None
        await asyncio.to_thread(
            db.set_session,
            user.id,
            "await_topup_draft",
            {"amount": amount, "note": "", "photo_file_id": ""},
        )
        await msg.reply_text(
            _topup_draft_text(amount, bal, pay_info, note="", has_photo=False, lang=lang),
            parse_mode=ParseMode.HTML,
            reply_markup=kb.topup_confirm_keyboard(has_photo=False, lang=lang),
        )
        return

    if state == "await_topup_draft":
        amount = int(sdata.get("amount", 0) or 0)
        photo_id = str(sdata.get("photo_file_id", "") or "")
        if raw_text.lower() == "confirm":
            await _submit_topup_draft(
                update,
                context,
                tg_user_id=user.id,
                tg_username=user.username or "",
                chat_id=msg.chat_id,
                amount=amount,
                note=str(sdata.get("note", "") or ""),
                photo_file_id=photo_id,
                lang=lang,
            )
            return
        updated_data = dict(sdata)
        updated_data["note"] = raw_text
        await asyncio.to_thread(db.set_session, user.id, "await_topup_draft", updated_data)
        pay_info, summary = await asyncio.gather(
            asyncio.to_thread(db.get_payment_instructions),
            asyncio.to_thread(db.get_user_summary, user.id),
        )
        bal = summary["balance"] if summary else None
        draft_txt = _topup_draft_text(amount, bal, pay_info, note=raw_text, has_photo=bool(photo_id), lang=lang)
        if photo_id:
            await msg.reply_photo(
                photo=photo_id,
                caption=draft_txt,
                parse_mode=ParseMode.HTML,
                reply_markup=kb.topup_confirm_keyboard(has_photo=True, lang=lang),
            )
        else:
            await msg.reply_text(
                draft_txt,
                parse_mode=ParseMode.HTML,
                reply_markup=kb.topup_confirm_keyboard(has_photo=False, lang=lang),
            )
        return

    if not is_admin(update):
        return

    if state == "adm_lookup_user":
        await asyncio.to_thread(db.clear_session, user.id)
        summary = await asyncio.to_thread(db.lookup_user, raw_text)
        if not summary:
            await msg.reply_text(i18n.t(lang, "adm_user_not_found"), reply_markup=kb.admin_menu_keyboard(lang))
            return
        await msg.reply_text(
            _user_card_text(summary, lang),
            parse_mode=ParseMode.HTML,
            reply_markup=kb.admin_user_actions_keyboard(summary["tg_user_id"], summary["enabled"], lang),
        )
        return

    if state == "adm_user_balance":
        try:
            amt = int(raw_text)
            if amt <= 0:
                raise ValueError
        except ValueError:
            await msg.reply_text(i18n.t(lang, "topup_invalid_int"))
            return
        await asyncio.to_thread(db.clear_session, user.id)
        target_uid = sdata["target_uid"]
        delta = amt * int(sdata.get("sign", 1))
        await asyncio.to_thread(db.admin_adjust_balance, target_uid, delta)
        summary = await asyncio.to_thread(db.get_user_summary, target_uid)
        if summary:
            await msg.reply_text(
                _user_card_text(summary, lang),
                parse_mode=ParseMode.HTML,
                reply_markup=kb.admin_user_actions_keyboard(target_uid, summary["enabled"], lang),
            )
        return

    if state == "adm_user_msg":
        await asyncio.to_thread(db.clear_session, user.id)
        target_uid = sdata["target_uid"]
        try:
            u_lang = await asyncio.to_thread(db.get_user_lang, target_uid, "en")
            await context.bot.send_message(
                chat_id=int(target_uid),
                text=i18n.t(u_lang, "admin_msg_hdr", text=esc(raw_text)),
                parse_mode=ParseMode.HTML,
            )
            await msg.reply_text("✅ Message delivered.", reply_markup=kb.admin_menu_keyboard(lang))
        except Exception as exc:
            await msg.reply_text(f"❌ Failed to deliver: {exc}", reply_markup=kb.admin_menu_keyboard(lang))
        return

    if state == "adm_promo_gen":
        parts = raw_text.split()
        await asyncio.to_thread(db.clear_session, user.id)
        try:
            amount = int(parts[0])
            max_uses = int(parts[1]) if len(parts) >= 2 else 0
            days_valid = int(parts[2]) if len(parts) >= 3 else 0
            prefix = parts[3].strip().upper() if len(parts) >= 4 else ""
            res = await asyncio.to_thread(
                db.generate_promo,
                amount=amount,
                max_uses=max_uses,
                days_valid=days_valid,
                prefix=prefix,
            )
            await msg.reply_text(
                f"✅ <b>Promo Created:</b> <code>{esc(res['code'])}</code> (+{res['amount']})",
                parse_mode=ParseMode.HTML,
                reply_markup=kb.admin_menu_keyboard(lang),
            )
        except Exception as exc:
            await msg.reply_text(f"❌ Invalid promo args: {exc}", reply_markup=kb.admin_menu_keyboard(lang))
        return

    if state == "adm_edit_price":
        try:
            new_val = int(raw_text)
            if new_val < 0:
                raise ValueError
        except ValueError:
            await msg.reply_text("❌ Price must be an integer >= 0:")
            return
        await asyncio.to_thread(db.clear_session, user.id)
        await asyncio.to_thread(db.add_or_update_plan, sdata["key"], new_val)
        text, markup = await _admin_prices_payload(lang)
        await msg.reply_text(
            f"✅ Updated <code>{esc(sdata['key'])}</code> = <code>{new_val}</code>.\n\n{text}",
            parse_mode=ParseMode.HTML,
            reply_markup=markup,
        )
        return

    if state == "adm_add_plan":
        parts = raw_text.split()
        if len(parts) < 2:
            await msg.reply_text(
                i18n.t(lang, "adm_add_plan_prompt"),
                parse_mode=ParseMode.HTML,
                reply_markup=kb.cancel_keyboard("adm:prices", lang),
            )
            return
        plan_key = parts[0].strip()
        try:
            price = int(parts[1].strip())
            await asyncio.to_thread(db.add_or_update_plan, plan_key, price)
        except ValueError:
            await msg.reply_text("❌ Price must be a non-negative integer:", reply_markup=kb.cancel_keyboard("adm:prices", lang))
            return
        except db.BotDbError as exc:
            await msg.reply_text(
                f"❌ {esc(i18n.err_text(lang, exc))}",
                reply_markup=kb.cancel_keyboard("adm:prices", lang),
            )
            return
        await asyncio.to_thread(db.clear_session, user.id)
        text, markup = await _admin_prices_payload(lang)
        await msg.reply_text(
            f"✅ Added plan <code>{esc(db.canonical_plan_key(plan_key))}</code> = <code>{price}</code>.\n\n{text}",
            parse_mode=ParseMode.HTML,
            reply_markup=markup,
        )
        return

    if state == "adm_edit_payment":
        await asyncio.to_thread(db.clear_session, user.id)
        updated = await asyncio.to_thread(db.set_payment_instructions, raw_text)
        await msg.reply_text(
            f"✅ Payment instructions updated:\n\n<i>{esc(updated)}</i>",
            parse_mode=ParseMode.HTML,
            reply_markup=kb.admin_menu_keyboard(lang),
        )
        return

    if state == "adm_broadcast_text":
        await asyncio.to_thread(db.set_session, user.id, "adm_broadcast_confirm", {"text": raw_text})
        await msg.reply_text(
            i18n.t(lang, "adm_bc_preview", text=esc(raw_text)),
            parse_mode=ParseMode.HTML,
            reply_markup=kb.broadcast_confirm_keyboard(lang),
        )


# ==================== Telegram Stars Payments ====================


def _parse_star_payload(payload: str) -> dict[str, Any] | None:
    parts = str(payload or "").strip().split(":")
    if len(parts) != 5 or parts[0] != "cm":
        return None
    kind = parts[1]
    uid = parts[2]
    target = parts[3]
    try:
        stars_amount = int(parts[4])
    except ValueError:
        return None
    if not uid.isdigit() or stars_amount <= 0:
        return None
    if kind == "topup":
        try:
            kzt_amount = int(target)
        except ValueError:
            return None
        if kzt_amount <= 0:
            return None
        return {"kind": "topup", "uid": uid, "kzt_amount": kzt_amount, "stars_amount": stars_amount}
    if kind == "plan" and target:
        return {"kind": "plan", "uid": uid, "plan_key": target, "stars_amount": stars_amount}
    return None


async def _prepare_star_invoice(
    *,
    uid: int,
    kind: str,
    lang: str,
    kzt_amount: int = 0,
    plan_key: str = "",
) -> dict[str, Any]:
    stars_cfg, summary, prices = await asyncio.gather(
        asyncio.to_thread(db.get_stars_config),
        asyncio.to_thread(db.get_user_summary, uid),
        asyncio.to_thread(db.get_prices),
    )
    if not stars_cfg.get("enabled", True):
        raise db.BotDbError("stars_disabled", i18n.t(lang, "stars_disabled"))
    if not summary:
        raise db.BotDbError("not_registered", "Please run /start first to register.")
    if not summary.get("enabled", True):
        raise db.BotDbError("disabled", "Your key is disabled. Contact support.")

    clean_kind = str(kind or "").strip().lower()
    if clean_kind == "topup":
        amt = int(kzt_amount or 0)
        min_kzt = int(stars_cfg.get("min_kzt", 100) or 100)
        if amt < min_kzt:
            raise db.BotDbError("invalid_amount", f"Minimum instant Stars top-up is {min_kzt} KZT.")
        stars_amount = db.calc_stars_for_kzt(amt, float(stars_cfg["kzt_per_star"]))
        payload = f"cm:topup:{uid}:{amt}:{stars_amount}"
        title = i18n.t(lang, "stars_invoice_topup_title", amount=amt)[:32]
        description = i18n.t(lang, "stars_invoice_topup_desc", amount=amt)[:255]
        price_label = f"+{amt} KZT"
        return {
            "kind": "topup",
            "kzt_amount": amt,
            "plan_key": "",
            "stars_amount": stars_amount,
            "payload": payload,
            "title": title,
            "description": description,
            "price_label": price_label,
        }

    if clean_kind == "plan":
        canonical = db.canonical_plan_key(plan_key)
        if canonical not in prices or db.parse_plan_delta(canonical) is None:
            raise db.BotDbError("unknown_plan", f"Unknown plan '{plan_key}'.")
        stars_amount = db.calc_plan_stars(canonical, prices, stars_cfg)
        label = kb.format_plan_label(canonical, lang)
        payload = f"cm:plan:{uid}:{canonical}:{stars_amount}"
        title = i18n.t(lang, "stars_invoice_plan_title", label=label)[:32]
        description = i18n.t(lang, "stars_invoice_plan_desc", label=label)[:255]
        price_label = f"{label}"
        return {
            "kind": "plan",
            "kzt_amount": 0,
            "plan_key": canonical,
            "stars_amount": stars_amount,
            "payload": payload,
            "title": title,
            "description": description,
            "price_label": price_label,
        }

    raise db.BotDbError("invalid_input", "Invalid invoice kind.")


async def _create_star_invoice_link(
    bot: Any,
    *,
    uid: int,
    kind: str,
    lang: str,
    kzt_amount: int = 0,
    plan_key: str = "",
) -> dict[str, Any]:
    spec = await _prepare_star_invoice(
        uid=uid,
        kind=kind,
        lang=lang,
        kzt_amount=kzt_amount,
        plan_key=plan_key,
    )
    url = await bot.create_invoice_link(
        title=spec["title"],
        description=spec["description"],
        payload=spec["payload"],
        provider_token="",
        currency="XTR",
        prices=[LabeledPrice(spec["price_label"], spec["stars_amount"])],
    )
    return {
        "invoice_url": url,
        "stars_amount": spec["stars_amount"],
        "kzt_amount": spec["kzt_amount"],
        "plan_key": spec["plan_key"],
    }


async def _send_star_invoice(
    bot: Any,
    chat_id: int,
    *,
    uid: int,
    kind: str,
    lang: str,
    kzt_amount: int = 0,
    plan_key: str = "",
) -> dict[str, Any]:
    spec = await _prepare_star_invoice(
        uid=uid,
        kind=kind,
        lang=lang,
        kzt_amount=kzt_amount,
        plan_key=plan_key,
    )
    await bot.send_invoice(
        chat_id=chat_id,
        title=spec["title"],
        description=spec["description"],
        payload=spec["payload"],
        provider_token="",
        currency="XTR",
        prices=[LabeledPrice(spec["price_label"], spec["stars_amount"])],
    )
    return spec


async def handle_pre_checkout(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.pre_checkout_query
    if not query:
        return
    user = query.from_user
    fallback_lang = i18n.normalize_lang(getattr(user, "language_code", None))
    lang = await asyncio.to_thread(db.get_user_lang, user.id, fallback_lang)

    if str(query.currency or "").upper() != "XTR":
        await query.answer(ok=False, error_message="Unsupported currency.")
        return

    parsed = _parse_star_payload(query.invoice_payload)
    if not parsed or parsed["uid"] != str(user.id) or int(query.total_amount) != parsed["stars_amount"]:
        await query.answer(ok=False, error_message="Invalid payment payload.")
        return

    stars_cfg, summary, prices = await asyncio.gather(
        asyncio.to_thread(db.get_stars_config),
        asyncio.to_thread(db.get_user_summary, user.id),
        asyncio.to_thread(db.get_prices),
    )
    if not stars_cfg.get("enabled", True):
        await query.answer(ok=False, error_message=i18n.t(lang, "stars_disabled"))
        return
    if not summary or not summary.get("enabled", True):
        await query.answer(ok=False, error_message=i18n.t(lang, "err_disabled"))
        return

    try:
        if parsed["kind"] == "topup":
            if parsed["kzt_amount"] < int(stars_cfg.get("min_kzt", 100) or 100):
                await query.answer(ok=False, error_message=i18n.t(lang, "err_invalid_amount"))
                return
            expected = db.calc_stars_for_kzt(parsed["kzt_amount"], float(stars_cfg["kzt_per_star"]))
        else:
            expected = db.calc_plan_stars(parsed["plan_key"], prices, stars_cfg)
    except db.BotDbError as exc:
        await query.answer(ok=False, error_message=i18n.err_text(lang, exc))
        return

    if expected != parsed["stars_amount"]:
        await query.answer(ok=False, error_message=i18n.t(lang, "stars_rate_changed"))
        return

    await query.answer(ok=True)


async def handle_successful_payment(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.message
    user = update.effective_user
    if not msg or not user or not msg.successful_payment:
        return

    sp = msg.successful_payment
    if str(sp.currency or "").upper() != "XTR":
        return

    parsed = _parse_star_payload(sp.invoice_payload)
    if not parsed or parsed["uid"] != str(user.id):
        logger.warning("Invalid successful_payment payload for user %s: %r", user.id, sp.invoice_payload)
        return

    lang = await asyncio.to_thread(db.get_user_lang, user.id, i18n.normalize_lang(user.language_code))
    uname = user.username or ""
    charge_id = sp.telegram_payment_charge_id

    try:
        if parsed["kind"] == "topup":
            res = await asyncio.to_thread(
                db.fulfill_star_topup,
                tg_user_id=user.id,
                tg_username=uname,
                charge_id=charge_id,
                stars_amount=int(sp.total_amount),
                kzt_amount=parsed["kzt_amount"],
                payload=sp.invoice_payload,
            )
            if not res.get("already_processed"):
                await msg.reply_text(
                    i18n.t(
                        lang,
                        "stars_topup_paid_user",
                        stars=res["stars_amount"],
                        amount=res["kzt_amount"],
                        new_balance=res["new_balance"],
                    ),
                    parse_mode=ParseMode.HTML,
                    reply_markup=kb.back_home_keyboard(lang),
                )
        else:
            res = await asyncio.to_thread(
                db.fulfill_star_plan,
                tg_user_id=user.id,
                tg_username=uname,
                charge_id=charge_id,
                stars_amount=int(sp.total_amount),
                plan_key=parsed["plan_key"],
                payload=sp.invoice_payload,
            )
            if not res.get("already_processed"):
                action_word = i18n.t(lang, "plan_extended" if res.get("extended") else "plan_activated")
                label = kb.format_plan_label(res["plan_key"], lang)
                until_str = _format_until(res["unlimited_until"])
                await msg.reply_text(
                    i18n.t(
                        lang,
                        "stars_plan_paid_user",
                        action=action_word,
                        label=esc(label),
                        stars=res["stars_amount"],
                        until=until_str,
                    ),
                    parse_mode=ParseMode.HTML,
                    reply_markup=kb.back_home_keyboard(lang),
                )
    except Exception as exc:
        logger.exception("Failed fulfilling Telegram Stars payment %s: %s", charge_id, exc)
        return

    if res.get("already_processed"):
        return

    stars_cfg = await asyncio.to_thread(db.get_stars_config)
    if not stars_cfg.get("notify_admins", True):
        return

    user_tag = f"@{esc(uname)}" if uname else "<code>no_username</code>"
    for admin_id in ADMIN_USER_IDS:
        try:
            adm_lang = await asyncio.to_thread(db.get_user_lang, admin_id, "en")
            if res["kind"] == "topup":
                note_txt = i18n.t(
                    adm_lang,
                    "stars_admin_topup_notif",
                    user_tag=user_tag,
                    uid=user.id,
                    stars=res["stars_amount"],
                    amount=res["kzt_amount"],
                    new_balance=res["new_balance"],
                    charge_id=esc(charge_id),
                )
            else:
                label = kb.format_plan_label(res["plan_key"], adm_lang)
                note_txt = i18n.t(
                    adm_lang,
                    "stars_admin_plan_notif",
                    user_tag=user_tag,
                    uid=user.id,
                    label=esc(label),
                    stars=res["stars_amount"],
                    until=_format_until(res["unlimited_until"]),
                    charge_id=esc(charge_id),
                )
            await context.bot.send_message(chat_id=admin_id, text=note_txt, parse_mode=ParseMode.HTML)
        except Exception as exc:
            logger.warning("Failed sending Stars payment notification to admin %s: %s", admin_id, exc)


async def cmd_refund_stars(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    lang = await _get_lang(update)
    if not is_admin(update) or not update.message:
        await _reply_or_edit(update, i18n.t(lang, "unauthorized"))
        return
    args = context.args or []
    if not args:
        await update.message.reply_text(i18n.t(lang, "stars_refund_usage"))
        return
    charge_id = args[0].strip()
    rec = await asyncio.to_thread(db.get_star_payment, charge_id)
    if not rec:
        await update.message.reply_text(f"❌ Star payment '{charge_id}' not found.")
        return
    try:
        await context.bot.refund_star_payment(
            user_id=int(rec["tg_user_id"]),
            telegram_payment_charge_id=charge_id,
        )
        res = await asyncio.to_thread(
            db.mark_star_payment_refunded,
            charge_id,
            admin_id=update.effective_user.id,
        )
        await update.message.reply_text(
            i18n.t(lang, "stars_refund_done", stars=res["stars_amount"], charge_id=esc(charge_id)),
            parse_mode=ParseMode.HTML,
        )
    except Exception as exc:
        await update.message.reply_text(f"❌ Refund failed: {esc(str(exc))}", parse_mode=ParseMode.HTML)


# ==================== App Wiring & Entrypoint ====================

async def configure_commands(app: Application) -> None:
    try:
        await app.bot.set_my_commands(_commands_for_lang("en", include_admin=False), scope=BotCommandScopeDefault())
        await app.bot.set_my_commands(
            _commands_for_lang("ru", include_admin=False),
            scope=BotCommandScopeDefault(),
            language_code="ru",
        )
        if app_url := get_webapp_url():
            await app.bot.set_chat_menu_button(
                menu_button=MenuButtonWebApp(text=i18n.t("en", "menu_btn_app"), web_app=WebAppInfo(url=app_url))
            )
        for admin_id in ADMIN_USER_IDS:
            adm_lang = await asyncio.to_thread(db.get_user_lang, admin_id, "en")
            adm_mode = await asyncio.to_thread(db.get_user_ui_mode, admin_id, "app")
            await _sync_user_preferences(app.bot, admin_id, adm_lang, adm_mode, user_is_admin=True)
    except Exception as exc:
        logger.warning("Could not set bot command menu: %s", exc)


def build_application() -> Application:
    if not BOT_TOKEN:
        raise SystemExit("Missing BOT_TOKEN in environment.")

    app = Application.builder().token(BOT_TOKEN).post_init(configure_commands).build()

    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("menu", cmd_menu))
    app.add_handler(CommandHandler("settings", cmd_settings))
    app.add_handler(CommandHandler("mode", cmd_mode))
    app.add_handler(CommandHandler("lang", cmd_lang))
    app.add_handler(CommandHandler("balance", cmd_balance))
    app.add_handler(CommandHandler("help", cmd_help))
    app.add_handler(CommandHandler("plans", cmd_plans))
    app.add_handler(CommandHandler("price", cmd_plans))
    app.add_handler(CommandHandler("rotate", cmd_rotate))
    app.add_handler(CommandHandler("reset_device", cmd_reset_device))
    app.add_handler(CommandHandler("topup", cmd_topup))
    app.add_handler(CommandHandler("promo", cmd_promo))
    app.add_handler(CommandHandler("support", cmd_support))
    app.add_handler(CommandHandler("message", cmd_support))
    app.add_handler(CommandHandler("cancel", cmd_cancel))

    app.add_handler(CommandHandler("admin", cmd_admin))
    app.add_handler(CommandHandler("edit_plans", cmd_edit_plans))
    app.add_handler(CommandHandler("user", cmd_user))
    app.add_handler(CommandHandler("toggle", cmd_toggle))
    app.add_handler(CommandHandler("promo_gen", cmd_promo_gen))
    app.add_handler(CommandHandler("topup_control", cmd_topup_control))
    app.add_handler(CommandHandler("refund_stars", cmd_refund_stars))

    app.add_handler(PreCheckoutQueryHandler(handle_pre_checkout))
    app.add_handler(MessageHandler(filters.SUCCESSFUL_PAYMENT, handle_successful_payment))
    app.add_handler(CallbackQueryHandler(handle_callback))
    app.add_handler(MessageHandler(filters.PHOTO, handle_photo_caption))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text_session))

    return app


def run_webhook_server() -> None:
    import uvicorn
    from fastapi import FastAPI, HTTPException, Request

    tg_app = build_application()

    @asynccontextmanager
    async def lifespan(_web_app: FastAPI):
        await tg_app.initialize()
        await configure_commands(tg_app)
        await tg_app.start()
        if WEBHOOK_SET_ON_START and WEBHOOK_URL:
            target_url = f"{WEBHOOK_URL}/{WEBHOOK_PATH}"
            await tg_app.bot.set_webhook(
                url=target_url,
                secret_token=WEBHOOK_SECRET_TOKEN,
                allowed_updates=Update.ALL_TYPES,
            )
            logger.info("Telegram webhook configured -> %s", target_url)
        try:
            yield
        finally:
            await tg_app.stop()
            await tg_app.shutdown()

    web_app = FastAPI(title="Cheating Mommy Telegram Bot", lifespan=lifespan)

    webapp.register_webapp_routes(
        web_app,
        bot_token=BOT_TOKEN,
        get_bot=lambda: tg_app.bot,
        admin_user_ids=ADMIN_USER_IDS,
        default_balance=REGISTER_DEFAULT_BALANCE,
        notify_admins_topup=_notify_admins_topup,
        notify_user_topup_resolution=_notify_user_topup_resolution,
        notify_admins_device_reset=_notify_admins_device_reset,
        notify_user_device_reset_resolution=_notify_user_device_reset_resolution,
        sync_user_preferences=_sync_user_preferences,
        send_classic_dashboard=_send_classic_dashboard,
        create_star_invoice_link=_create_star_invoice_link,
    )

    @web_app.get("/")
    @web_app.get("/health")
    async def health():
        return {"status": "online", "service": "telegram-bot", "mode": "webhook"}

    @web_app.post(f"/{WEBHOOK_PATH}")
    async def telegram_webhook(request: Request):
        if WEBHOOK_SECRET_TOKEN:
            secret_hdr = request.headers.get("x-telegram-bot-api-secret-token", "")
            if not hmac.compare_digest(secret_hdr, WEBHOOK_SECRET_TOKEN):
                raise HTTPException(status_code=403, detail="Invalid webhook secret")
        payload = await request.json()
        update = Update.de_json(payload, tg_app.bot)
        if update is not None:
            await tg_app.process_update(update)
        return {"ok": True}

    logger.info("Starting webhook server on %s:%s/%s", WEBHOOK_LISTEN, WEBHOOK_PORT, WEBHOOK_PATH)
    uvicorn.run(web_app, host=WEBHOOK_LISTEN, port=WEBHOOK_PORT, log_level="info")


def main() -> None:
    mode = resolve_bot_mode()
    if mode == "webhook":
        run_webhook_server()
    else:
        logger.info("Starting Telegram bot in local polling mode...")
        tg_app = build_application()
        tg_app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
