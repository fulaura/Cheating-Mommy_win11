#!/usr/bin/env python3
import asyncio
import hmac
import html
import logging
import os
from contextlib import asynccontextmanager
from typing import Any

from dotenv import load_dotenv
from telegram import (
    BotCommand,
    BotCommandScopeChat,
    BotCommandScopeDefault,
    Update,
)
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

import db
import keyboards as kb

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


async def _dashboard_payload(tg_user_id: int, tg_username: str) -> tuple[str, Any]:
    summary = await asyncio.to_thread(db.get_user_summary, tg_user_id)
    user_is_admin = tg_user_id in ADMIN_USER_IDS
    if not summary:
        return (
            "❌ Account not found. Send /start to register.",
            kb.main_menu_keyboard(user_is_admin),
        )
    status_emoji = "🟢 Active" if summary["enabled"] else "🔴 Disabled"
    unl_line = (
        f"♾️ <b>Unlimited until:</b> <code>{_format_until(summary['unlimited_until'])}</code>\n"
        if summary["is_unlimited"]
        else ""
    )
    text = (
        "🌿 <b>Cheating Mommy Dashboard</b>\n\n"
        f"<b>Status:</b> {status_emoji}\n"
        f"<b>Balance:</b> <code>{summary['balance']}</code> credits\n"
        f"{unl_line}"
        f"<b>Account:</b> @{esc(tg_username or summary['tg_username'] or 'user')} "
        f"(<code>{tg_user_id}</code>)\n\n"
        "Use the buttons below to manage your key, plans, top-ups, and promos."
    )
    return text, kb.main_menu_keyboard(user_is_admin)


async def _balance_payload(tg_user_id: int) -> tuple[str, Any]:
    summary = await asyncio.to_thread(db.get_user_summary, tg_user_id)
    if not summary:
        return (
            "❌ You are not registered yet. Send /start to register.",
            kb.back_home_keyboard(),
        )
    status = "🟢 Enabled" if summary["enabled"] else "🔴 Disabled"
    unl_text = (
        f"<code>{_format_until(summary['unlimited_until'])}</code>"
        if summary["is_unlimited"]
        else "<code>Inactive</code>"
    )
    text = (
        "💰 <b>Balance &amp; Access Key</b>\n\n"
        f"<b>Status:</b> {status}\n"
        f"<b>Balance:</b> <code>{summary['balance']}</code> credits\n"
        f"<b>Unlimited:</b> {unl_text}\n\n"
        f"<b>Access Key:</b>\n<code>{esc(summary['access_key'])}</code>"
    )
    return text, kb.balance_key_keyboard(summary["access_key"])


async def _plans_payload(tg_user_id: int | None = None) -> tuple[str, Any]:
    if tg_user_id is not None:
        prices, summary = await asyncio.gather(
            asyncio.to_thread(db.get_prices),
            asyncio.to_thread(db.get_user_summary, tg_user_id),
        )
    else:
        prices = await asyncio.to_thread(db.get_prices)
        summary = None

    per_req = prices.get("per request", 15)
    lines = ["⚡ <b>Unlimited Plans &amp; Pricing</b>\n"]
    if summary:
        lines.append(f"💰 <b>Your Balance:</b> <code>{summary['balance']}</code> credits")
        if summary["is_unlimited"]:
            lines.append(f"♾️ <b>Unlimited until:</b> <code>{_format_until(summary['unlimited_until'])}</code>")
        lines.append("")
    lines.append(f"• <b>Pay-as-you-go:</b> <code>{per_req}</code> credits / request\n")
    lines.append("<b>Unlimited Passes</b> <i>(extends remaining time if already active)</i>:")
    for key in ("24h", "48h", "trimester"):
        if key in prices:
            lines.append(f"• <b>{esc(kb.format_plan_label(key))}:</b> <code>{prices[key]}</code> credits")
    for key in sorted(prices.keys()):
        if key not in ("per request", "24h", "48h", "trimester"):
            lines.append(f"• <b>{esc(key)}:</b> <code>{prices[key]}</code> credits")
    lines.append("\nTap a plan below to purchase using your credit balance:")
    return "\n".join(lines), kb.plans_keyboard(prices)


async def _topup_payload(tg_user_id: int) -> tuple[str, Any]:
    pay_info, summary = await asyncio.gather(
        asyncio.to_thread(db.get_payment_instructions),
        asyncio.to_thread(db.get_user_summary, tg_user_id),
    )
    bal_line = f"💰 <b>Current Balance:</b> <code>{summary['balance']}</code> credits\n\n" if summary else ""
    text = (
        "💳 <b>Request Credit Top-Up</b>\n\n"
        f"{bal_line}"
        f"<i>{esc(pay_info)}</i>\n\n"
        "Select a credit amount below (or tap Custom Amount):"
    )
    return text, kb.topup_amounts_keyboard()


def _help_text(user_is_admin: bool) -> str:
    text = (
        "❓ <b>Cheating Mommy Help</b>\n\n"
        "<b>User Commands:</b>\n"
        "/start — Register or open dashboard\n"
        "/menu — Open interactive dashboard\n"
        "/plans — View prices &amp; buy unlimited pass\n"
        "/topup — Request credit top-up (supports receipt photo)\n"
        "/promo &lt;code&gt; — Redeem a promo code\n"
        "/rotate — Generate a new access key\n"
        "/support &lt;text&gt; — Contact admins\n"
        "/cancel — Cancel current action\n\n"
        "<i>Tip: In Cheating Mommy Launcher → Config → Credentials, paste your Access Key and leave SERVER_URL empty (cloud default).</i>"
    )
    if user_is_admin:
        text += (
            "\n\n<b>Admin Shortcuts:</b>\n"
            "/admin — Open Admin Panel\n"
            "/user &lt;id | @username | key&gt; — Manage a user\n"
            "/promo_gen &lt;amount&gt; [max_uses] [days] [prefix] — Quick promo\n"
            "• Reply directly to any forwarded support message to respond."
        )
    return text


async def _notify_admins_topup(bot: Any, pending: dict[str, Any], photo_file_id: str = "") -> None:
    req_id = pending["id"]
    uname = pending.get("tg_username") or "no_username"
    text = (
        f"💳 <b>Top-Up Request</b> <code>{esc(req_id)}</code>\n\n"
        f"<b>From:</b> @{esc(uname)} (id: <code>{esc(pending['tg_user_id'])}</code>)\n"
        f"<b>Amount:</b> <code>{pending['amount']}</code> credits\n"
        f"<b>Access key:</b> <code>{esc(pending.get('access_key', ''))}</code>\n"
    )
    if pending.get("note"):
        text += f"<b>Note:</b> <code>{esc(pending['note'])}</code>\n"

    markup = kb.topup_admin_review_keyboard(req_id)
    for admin_id in ADMIN_USER_IDS:
        try:
            if photo_file_id:
                await bot.send_photo(
                    chat_id=admin_id,
                    photo=photo_file_id,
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


def _user_card_text(summary: dict[str, Any]) -> str:
    status = "🟢 Enabled" if summary["enabled"] else "🔴 Disabled"
    unl = (
        f"<code>{_format_until(summary['unlimited_until'])}</code>"
        if summary["is_unlimited"]
        else "<code>Inactive</code>"
    )
    return (
        "👤 <b>User Details</b>\n\n"
        f"<b>Telegram ID:</b> <code>{esc(summary['tg_user_id'])}</code>\n"
        f"<b>Username:</b> @{esc(summary.get('tg_username') or 'no_username')}\n"
        f"<b>Status:</b> {status}\n"
        f"<b>Balance:</b> <code>{summary['balance']}</code> credits\n"
        f"<b>Unlimited:</b> {unl}\n"
        f"<b>Access Key:</b> <code>{esc(summary['access_key'])}</code>"
    )


# ==================== Command Handlers ====================

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not user or not update.message:
        return
    await asyncio.to_thread(db.clear_session, user.id)
    if is_admin(update):
        try:
            await context.bot.set_my_commands(
                USER_COMMANDS + ADMIN_EXTRA_COMMANDS,
                scope=BotCommandScopeChat(chat_id=user.id),
            )
        except Exception:
            pass
    uname = user.username or ""
    note = " ".join(context.args).strip() if context.args else ""

    existing = await asyncio.to_thread(db.get_user_summary, user.id)
    if existing:
        text, markup = await _dashboard_payload(user.id, uname)
        await update.message.reply_text(text, parse_mode=ParseMode.HTML, reply_markup=markup)
        return

    try:
        reg = await asyncio.to_thread(
            db.register_user,
            user.id,
            uname,
            REGISTER_DEFAULT_BALANCE,
            note,
        )
        msg = (
            "✅ <b>Welcome to Cheating Mommy!</b>\n\n"
            f"Your account is registered with <code>{reg['balance']}</code> starting credits.\n\n"
            f"<b>Your Access Key (tap button below to copy):</b>\n"
            f"<code>{esc(reg['access_key'])}</code>"
        )
        await update.message.reply_text(
            msg,
            parse_mode=ParseMode.HTML,
            reply_markup=kb.balance_key_keyboard(reg["access_key"]),
        )
    except db.BotDbError as exc:
        if exc.code == "already_registered":
            text, markup = await _dashboard_payload(user.id, uname)
            await update.message.reply_text(text, parse_mode=ParseMode.HTML, reply_markup=markup)
        else:
            await update.message.reply_text(f"❌ {esc(exc.message)}", parse_mode=ParseMode.HTML)


async def cmd_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not user:
        return
    await asyncio.to_thread(db.clear_session, user.id)
    text, markup = await _dashboard_payload(user.id, user.username or "")
    await _reply_or_edit(update, text, markup)


async def cmd_balance(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not user:
        return
    await asyncio.to_thread(db.clear_session, user.id)
    text, markup = await _balance_payload(user.id)
    await _reply_or_edit(update, text, markup)


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _reply_or_edit(update, _help_text(is_admin(update)), kb.back_home_keyboard())


async def cmd_plans(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not user:
        return
    await asyncio.to_thread(db.clear_session, user.id)
    text, markup = await _plans_payload(user.id)
    await _reply_or_edit(update, text, markup)


async def cmd_rotate(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not user:
        return
    await asyncio.to_thread(db.clear_session, user.id)
    summary = await asyncio.to_thread(db.get_user_summary, user.id)
    if not summary:
        await _reply_or_edit(update, "❌ You are not registered. Send /start first.")
        return
    text = (
        "🔄 <b>Rotate Access Key?</b>\n\n"
        "Your current key will be <b>disabled immediately</b> and replaced with a new one. "
        "Your balance and unlimited pass will stay intact."
    )
    await _reply_or_edit(update, text, kb.rotate_confirm_keyboard())


async def cmd_topup(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not user or not update.message:
        return
    await asyncio.to_thread(db.clear_session, user.id)
    summary = await asyncio.to_thread(db.get_user_summary, user.id)
    if not summary:
        await update.message.reply_text("❌ You are not registered. Send /start first.")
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
                    await update.message.reply_text("Usage: /topup <amount> [note...]")
                    return
                note = " ".join(args[2:]).strip()
            else:
                await update.message.reply_text("Usage: /topup <amount> [note...]")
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
            await update.message.reply_text(f"❌ {esc(exc.message)}")
            return

        await update.message.reply_text(
            f"✅ <b>Top-up request submitted</b> (<code>{esc(pending['id'])}</code>)\n"
            f"<b>Amount:</b> <code>{amount}</code> credits\n"
            "Admins have been notified and will review it shortly.",
            parse_mode=ParseMode.HTML,
            reply_markup=kb.back_home_keyboard(),
        )
        await _notify_admins_topup(context.bot, pending)
        return

    text, markup = await _topup_payload(user.id)
    await update.message.reply_text(
        text,
        parse_mode=ParseMode.HTML,
        reply_markup=markup,
    )


async def cmd_promo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not user or not update.message:
        return
    args = context.args or []
    if not args:
        await asyncio.to_thread(db.set_session, user.id, "await_promo_code", {})
        await update.message.reply_text(
            "🎁 <b>Redeem Promo Code</b>\n\nSend your promo code in the next message:",
            parse_mode=ParseMode.HTML,
            reply_markup=kb.cancel_keyboard("menu:home"),
        )
        return

    code = args[0].strip()
    try:
        res = await asyncio.to_thread(db.redeem_promo, user.id, user.username or "", code)
        await update.message.reply_text(
            f"✅ <b>Promo applied!</b>\n\n"
            f"<b>Code:</b> <code>{esc(res['promo_code'])}</code>\n"
            f"<b>Bonus:</b> <code>+{res['bonus']}</code> credits\n"
            f"<b>New Balance:</b> <code>{res['new_balance']}</code>",
            parse_mode=ParseMode.HTML,
            reply_markup=kb.back_home_keyboard(),
        )
    except db.BotDbError as exc:
        await update.message.reply_text(f"❌ {esc(exc.message)}")


async def cmd_support(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not user or not update.message:
        return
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
            await update.message.reply_text("❌ Could not resolve target user.")
            return
        try:
            await context.bot.send_message(
                chat_id=chat_id,
                text=f"💬 <b>Message from Admin:</b>\n\n{esc(text)}",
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
            "✅ Message sent to support.",
            reply_markup=kb.back_home_keyboard(),
        )
        return

    await asyncio.to_thread(db.set_session, user.id, "await_support_msg", {})
    await update.message.reply_text(
        "💬 <b>Support</b>\n\nSend your message or screenshot below and it will be forwarded to an admin:",
        parse_mode=ParseMode.HTML,
        reply_markup=kb.cancel_keyboard("menu:home"),
    )


async def cmd_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not user:
        return
    await asyncio.to_thread(db.clear_session, user.id)
    text, markup = await _dashboard_payload(user.id, user.username or "")
    await _reply_or_edit(update, "✖️ Action canceled.\n\n" + text, markup)


# ==================== Admin Commands ====================

async def cmd_admin(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update):
        await _reply_or_edit(update, "Unauthorized.")
        return
    await asyncio.to_thread(db.clear_session, update.effective_user.id)
    await _reply_or_edit(
        update,
        "🛠 <b>Admin Panel</b>\n\nChoose an action below:",
        kb.admin_menu_keyboard(),
    )


async def cmd_user(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update) or not update.message:
        return
    args = context.args or []
    if not args:
        await asyncio.to_thread(db.set_session, update.effective_user.id, "adm_lookup_user", {})
        await update.message.reply_text(
            "👥 Send a user's <b>Telegram ID</b>, <b>@username</b>, or <b>access key</b>:",
            parse_mode=ParseMode.HTML,
            reply_markup=kb.cancel_keyboard("adm:home"),
        )
        return
    summary = await asyncio.to_thread(db.lookup_user, args[0])
    if not summary:
        await update.message.reply_text("❌ User not found.")
        return
    await update.message.reply_text(
        _user_card_text(summary),
        parse_mode=ParseMode.HTML,
        reply_markup=kb.admin_user_actions_keyboard(summary["tg_user_id"], summary["enabled"]),
    )


async def cmd_toggle(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update) or not update.message:
        await _reply_or_edit(update, "Unauthorized.")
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
        await update.message.reply_text(f"❌ {esc(exc.message)}")


async def cmd_promo_gen(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update) or not update.message:
        await _reply_or_edit(update, "Unauthorized.")
        return
    args = context.args or []
    if not args:
        await asyncio.to_thread(db.set_session, update.effective_user.id, "adm_promo_gen", {})
        await update.message.reply_text(
            "🎟 <b>Create Promo Code</b>\n\n"
            "Send: <code>&lt;amount&gt; [max_uses] [days_valid] [prefix]</code>\n"
            "Example: <code>100 50 7 SPRING</code>",
            parse_mode=ParseMode.HTML,
            reply_markup=kb.cancel_keyboard("adm:promos"),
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
        await update.message.reply_text(f"❌ {esc(exc.message)}")


async def cmd_topup_control(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update) or not update.message:
        await _reply_or_edit(update, "Unauthorized.")
        return
    args = context.args or []
    if len(args) < 3:
        await update.message.reply_text("Usage: /topup_control <access_key> <amount> <true|false>")
        return
    access_key = args[0].strip()
    try:
        amount = int(args[1].strip())
    except ValueError:
        await update.message.reply_text("Amount must be an integer.")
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
        await update.message.reply_text(f"❌ {esc(exc.message)}")


async def _notify_user_topup_resolution(bot: Any, res: dict[str, Any]) -> None:
    chat_id = res.get("chat_id")
    if not chat_id:
        return
    try:
        if res["status"] == "approved":
            msg = (
                "✅ <b>Top-Up Approved!</b>\n\n"
                f"<b>Added:</b> <code>+{res['amount']}</code> credits\n"
                f"<b>New Balance:</b> <code>{res['new_balance']}</code> credits"
            )
        else:
            msg = (
                "🛑 <b>Top-Up Rejected</b>\n\n"
                f"<b>Request:</b> <code>{esc(res['id'])}</code>\n"
                f"<b>Amount:</b> <code>{res['amount']}</code> credits\n"
                "If this is a mistake, contact /support."
            )
        await bot.send_message(chat_id=chat_id, text=msg, parse_mode=ParseMode.HTML)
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

    # User navigation
    if data == "menu:home":
        await asyncio.to_thread(db.clear_session, uid)
        text, markup = await _dashboard_payload(uid, uname)
        await _reply_or_edit(update, text, markup)
        return

    if data == "menu:balance":
        await asyncio.to_thread(db.clear_session, uid)
        text, markup = await _balance_payload(uid)
        await _reply_or_edit(update, text, markup)
        return

    if data == "menu:plans":
        await asyncio.to_thread(db.clear_session, uid)
        text, markup = await _plans_payload(uid)
        await _reply_or_edit(update, text, markup)
        return

    if data == "menu:topup":
        await asyncio.to_thread(db.clear_session, uid)
        text, markup = await _topup_payload(uid)
        await _reply_or_edit(update, text, markup)
        return

    if data == "menu:promo":
        await asyncio.to_thread(db.set_session, uid, "await_promo_code", {})
        await _reply_or_edit(
            update,
            "🎁 <b>Redeem Promo Code</b>\n\nSend your promo code in chat:",
            kb.cancel_keyboard("menu:home"),
        )
        return

    if data == "menu:support":
        await asyncio.to_thread(db.set_session, uid, "await_support_msg", {})
        await _reply_or_edit(
            update,
            "💬 <b>Contact Support</b>\n\nSend your message or screenshot in chat:",
            kb.cancel_keyboard("menu:home"),
        )
        return

    if data == "menu:help":
        await asyncio.to_thread(db.clear_session, uid)
        await _reply_or_edit(update, _help_text(uid in ADMIN_USER_IDS), kb.back_home_keyboard())
        return

    # Key rotation
    if data == "rotate:ask":
        await _reply_or_edit(
            update,
            "🔄 <b>Confirm Key Rotation</b>\n\nYour old access key will stop working immediately.",
            kb.rotate_confirm_keyboard(),
        )
        return

    if data == "rotate:confirm":
        try:
            res = await asyncio.to_thread(db.rotate_user_key, uid, uname)
            await _reply_or_edit(
                update,
                "✅ <b>Key Rotated</b>\n\n<b>New Access Key:</b>\n"
                f"<code>{esc(res['access_key'])}</code>",
                kb.balance_key_keyboard(res["access_key"]),
            )
        except db.BotDbError as exc:
            await _reply_or_edit(update, f"❌ {esc(exc.message)}", kb.back_home_keyboard())
        return

    # Plans
    if data.startswith("plan:ask:"):
        plan_key = data.split(":", 2)[2]
        prices, summary = await asyncio.gather(
            asyncio.to_thread(db.get_prices),
            asyncio.to_thread(db.get_user_summary, uid),
        )
        if plan_key not in prices:
            await _reply_or_edit(update, "❌ Plan not found.", kb.back_home_keyboard())
            return
        cost = prices[plan_key]
        label = kb.format_plan_label(plan_key)
        bal_lines = ""
        if summary:
            bal = summary["balance"]
            bal_lines = f"<b>Your Balance:</b> <code>{bal}</code> credits\n"
            if bal >= cost:
                bal_lines += f"<b>After Purchase:</b> <code>{bal - cost}</code> credits\n"
            else:
                bal_lines += f"⚠️ <i>Need {cost - bal} more credits (tap Back or Top Up).</i>\n"
        await _reply_or_edit(
            update,
            f"⚡ <b>Confirm Plan Purchase</b>\n\n"
            f"<b>Plan:</b> {esc(label)}\n"
            f"<b>Cost:</b> <code>{cost}</code> credits\n"
            f"{bal_lines}",
            kb.plan_confirm_keyboard(plan_key),
        )
        return

    if data.startswith("plan:buy:"):
        plan_key = data.split(":", 2)[2]
        try:
            res = await asyncio.to_thread(db.buy_unlimited_plan, uid, plan_key)
            action_word = "extended" if res["extended"] else "activated"
            await _reply_or_edit(
                update,
                f"✅ <b>Unlimited {action_word}!</b>\n\n"
                f"<b>Plan:</b> {esc(kb.format_plan_label(res['plan_key']))}\n"
                f"<b>Charged:</b> <code>{res['price']}</code> credits\n"
                f"<b>Remaining Balance:</b> <code>{res['balance']}</code> credits\n"
                f"<b>Active Until:</b> <code>{_format_until(res['unlimited_until'])}</code>",
                kb.back_home_keyboard(),
            )
        except db.BotDbError as exc:
            await _reply_or_edit(update, f"❌ {esc(exc.message)}", kb.plans_keyboard(await asyncio.to_thread(db.get_prices)))
        return

    # Topup guided flow
    if data.startswith("topup:amt:"):
        amount = int(data.split(":", 2)[2])
        pay_info = await asyncio.to_thread(db.get_payment_instructions)
        await asyncio.to_thread(db.set_session, uid, "await_topup_proof", {"amount": amount})
        await _reply_or_edit(
            update,
            f"💳 <b>Top-Up: {amount} credits</b>\n\n"
            f"<i>{esc(pay_info)}</i>\n\n"
            "Now send a <b>payment screenshot photo</b> or type a short note (or <code>confirm</code>) to submit your request:",
            kb.cancel_keyboard("menu:topup"),
        )
        return

    if data == "topup:custom":
        await asyncio.to_thread(db.set_session, uid, "await_topup_amount", {})
        await _reply_or_edit(
            update,
            "✏️ Send the credit <b>amount</b> (integer) you want to top up:",
            kb.cancel_keyboard("menu:topup"),
        )
        return

    # Admin-only callbacks
    if not is_admin(update):
        await _reply_or_edit(update, "Unauthorized.", kb.back_home_keyboard())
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
            await _reply_or_edit(update, f"⚠️ {esc(exc.message)}", kb.admin_menu_keyboard())
        return

    if data == "adm:home":
        await asyncio.to_thread(db.clear_session, uid)
        await _reply_or_edit(update, "🛠 <b>Admin Panel</b>\n\nChoose an action:", kb.admin_menu_keyboard())
        return

    if data == "adm:pending":
        items = await asyncio.to_thread(db.list_pending_topups, 10)
        if not items:
            await _reply_or_edit(update, "✅ No pending top-up requests.", kb.admin_menu_keyboard())
            return
        lines = ["📋 <b>Pending Top-Ups</b>\n"]
        for item in items:
            uname_str = item.get("tg_username") or item.get("tg_user_id", "")
            lines.append(
                f"• <code>{esc(item['id'])}</code> — @{esc(uname_str)}: <b>{item['amount']}</b> credits"
                + (f" ({esc(item['note'])})" if item.get("note") else "")
            )
        await _reply_or_edit(update, "\n".join(lines), kb.admin_pending_list_keyboard(items))
        return

    if data == "adm:lookup":
        await asyncio.to_thread(db.set_session, uid, "adm_lookup_user", {})
        await _reply_or_edit(
            update,
            "👥 Send the user's <b>Telegram ID</b>, <b>@username</b>, or <b>access key</b>:",
            kb.cancel_keyboard("adm:home"),
        )
        return

    if data == "adm:promos":
        promos = await asyncio.to_thread(db.list_promos, 12)
        await _reply_or_edit(
            update,
            "🎟 <b>Promo Manager</b>\n\nTap a promo to toggle active/disabled:",
            kb.admin_promos_keyboard(promos),
        )
        return

    if data == "adm_p:new":
        await asyncio.to_thread(db.set_session, uid, "adm_promo_gen", {})
        await _reply_or_edit(
            update,
            "🎟 Send: <code>&lt;amount&gt; [max_uses] [days_valid] [prefix]</code>\n"
            "Example: <code>200 100 7 LAUNCH</code>",
            kb.cancel_keyboard("adm:promos"),
        )
        return

    if data.startswith("adm_p:tog:"):
        code = data.split(":", 2)[2]
        await asyncio.to_thread(db.toggle_promo, code)
        promos = await asyncio.to_thread(db.list_promos, 12)
        await _reply_or_edit(
            update,
            f"🎟 <b>Promo Manager</b> (updated <code>{esc(code)}</code>)",
            kb.admin_promos_keyboard(promos),
        )
        return

    if data == "adm:prices":
        prices = await asyncio.to_thread(db.get_prices)
        pay_info = await asyncio.to_thread(db.get_payment_instructions)
        await _reply_or_edit(
            update,
            f"💵 <b>Prices &amp; Payment Info</b>\n\n<b>Payment info:</b> <i>{esc(pay_info)}</i>\n\nTap any item to edit:",
            kb.admin_prices_keyboard(prices),
        )
        return

    if data == "adm:payment":
        await asyncio.to_thread(db.set_session, uid, "adm_edit_payment", {})
        await _reply_or_edit(
            update,
            "💳 Send the new <b>payment instructions</b> message shown to users during top-ups:",
            kb.cancel_keyboard("adm:prices"),
        )
        return

    if data.startswith("adm_pr:edit:"):
        price_key = data.split(":", 2)[2]
        await asyncio.to_thread(db.set_session, uid, "adm_edit_price", {"key": price_key})
        await _reply_or_edit(
            update,
            f"✏️ Send the new integer credit price for <code>{esc(price_key)}</code>:",
            kb.cancel_keyboard("adm:prices"),
        )
        return

    if data == "adm:stats":
        st = await asyncio.to_thread(db.get_stats)
        await _reply_or_edit(
            update,
            "📊 <b>Bot &amp; Service Stats</b>\n\n"
            f"<b>Registered Users:</b> <code>{st['total_users']}</code>\n"
            f"<b>Active Keys:</b> <code>{st['active_keys']}</code>\n"
            f"<b>Active Unlimited Passes:</b> <code>{st['active_unlimited']}</code>\n"
            f"<b>Pending Top-Ups:</b> <code>{st['pending_topups']}</code>",
            kb.admin_menu_keyboard(),
        )
        return

    if data == "adm:broadcast":
        await asyncio.to_thread(db.set_session, uid, "adm_broadcast_text", {})
        await _reply_or_edit(
            update,
            "📢 Send the <b>announcement text</b> to preview before broadcasting to all users:",
            kb.cancel_keyboard("adm:home"),
        )
        return

    if data == "adm_bc:send":
        sess = await asyncio.to_thread(db.get_session, uid)
        if not sess or sess.get("state") != "adm_broadcast_confirm":
            await _reply_or_edit(update, "⚠️ Broadcast draft expired.", kb.admin_menu_keyboard())
            return
        msg_text = sess.get("data", {}).get("text", "")
        await asyncio.to_thread(db.clear_session, uid)
        user_ids = await asyncio.to_thread(db.list_all_user_ids)
        sent_ok = 0
        failed = 0
        for target_id in user_ids:
            try:
                await context.bot.send_message(
                    chat_id=target_id,
                    text=f"📢 <b>Announcement</b>\n\n{esc(msg_text)}",
                    parse_mode=ParseMode.HTML,
                )
                sent_ok += 1
            except Exception:
                failed += 1
        await _reply_or_edit(
            update,
            f"✅ Broadcast complete: <code>{sent_ok}</code> sent, <code>{failed}</code> failed.",
            kb.admin_menu_keyboard(),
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
                    _user_card_text(summary),
                    kb.admin_user_actions_keyboard(target_uid, res["enabled"]),
                )
        elif action in ("add", "sub"):
            await asyncio.to_thread(
                db.set_session,
                uid,
                "adm_user_balance",
                {"target_uid": target_uid, "sign": 1 if action == "add" else -1},
            )
            verb = "add" if action == "add" else "deduct"
            await _reply_or_edit(
                update,
                f"💵 Send integer amount to <b>{verb}</b> for user <code>{esc(target_uid)}</code>:",
                kb.cancel_keyboard("adm:home"),
            )
        elif action == "msg":
            await asyncio.to_thread(db.set_session, uid, "adm_user_msg", {"target_uid": target_uid})
            await _reply_or_edit(
                update,
                f"✉️ Send message for user <code>{esc(target_uid)}</code>:",
                kb.cancel_keyboard("adm:home"),
            )
        elif action == "unl" and len(parts) >= 4:
            plan_key = parts[3]
            await asyncio.to_thread(db.admin_grant_unlimited, target_uid, plan_key)
            summary = await asyncio.to_thread(db.get_user_summary, target_uid)
            if summary:
                await _reply_or_edit(
                    update,
                    _user_card_text(summary),
                    kb.admin_user_actions_keyboard(target_uid, summary["enabled"]),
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
    text = (msg.text or msg.caption or "").strip()
    try:
        if msg.photo:
            await context.bot.send_photo(
                chat_id=user_chat_id,
                photo=msg.photo[-1].file_id,
                caption=f"💬 <b>Support Reply:</b>\n\n{esc(text)}" if text else "💬 <b>Support Reply</b>",
                parse_mode=ParseMode.HTML,
            )
        elif text:
            await context.bot.send_message(
                chat_id=user_chat_id,
                text=f"💬 <b>Support Reply:</b>\n\n{esc(text)}",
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

    cap = (msg.caption or "").strip()
    photo_id = msg.photo[-1].file_id

    # Caption commands (/topup, /support, /message)
    if cap.startswith("/topup"):
        parts = cap.split()
        summary = await asyncio.to_thread(db.get_user_summary, user.id)
        if not summary:
            await msg.reply_text("❌ You are not registered. Use /start first.")
            return
        if len(parts) < 2:
            await msg.reply_text("Usage (photo caption): /topup <amount> [note...]")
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
                    await msg.reply_text("Amount must be an integer.")
                    return
                note = " ".join(parts[3:]).strip()
            else:
                await msg.reply_text("Amount must be an integer.")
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
            await msg.reply_text(f"❌ {esc(exc.message)}")
            return
        await msg.reply_text(
            f"✅ <b>Top-up request submitted</b> (<code>{esc(pending['id'])}</code>)",
            parse_mode=ParseMode.HTML,
            reply_markup=kb.back_home_keyboard(),
        )
        await _notify_admins_topup(context.bot, pending, photo_file_id=photo_id)
        return

    if cap.startswith("/support") or cap.startswith("/message"):
        note = cap.split(maxsplit=1)[1].strip() if " " in cap else ""
        await _forward_support_to_admins(context.bot, update, note, photo_file_id=photo_id)
        await msg.reply_text("✅ Screenshot sent to support.", reply_markup=kb.back_home_keyboard())
        return

    # Otherwise check active session
    sess = await asyncio.to_thread(db.get_session, user.id)
    if not sess:
        return
    state = sess.get("state")
    if state == "await_topup_proof":
        amount = int(sess.get("data", {}).get("amount", 0) or 0)
        summary = await asyncio.to_thread(db.get_user_summary, user.id)
        if not summary:
            await msg.reply_text("❌ You are not registered. Use /start first.")
            return
        await asyncio.to_thread(db.clear_session, user.id)
        pending = await asyncio.to_thread(
            db.create_pending_topup,
            chat_id=msg.chat_id,
            tg_user_id=user.id,
            tg_username=user.username or "",
            access_key=summary["access_key"],
            amount=amount,
            note=cap,
            photo_file_id=photo_id,
        )
        await msg.reply_text(
            f"✅ <b>Top-up receipt submitted!</b> (<code>{esc(pending['id'])}</code>)\n"
            f"<b>Amount:</b> <code>{amount}</code> credits",
            parse_mode=ParseMode.HTML,
            reply_markup=kb.back_home_keyboard(),
        )
        await _notify_admins_topup(context.bot, pending, photo_file_id=photo_id)
    elif state == "await_support_msg":
        await asyncio.to_thread(db.clear_session, user.id)
        await _forward_support_to_admins(context.bot, update, cap, photo_file_id=photo_id)
        await msg.reply_text("✅ Screenshot sent to support.", reply_markup=kb.back_home_keyboard())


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

    state = sess.get("state")
    sdata = sess.get("data", {})
    raw_text = msg.text.strip()

    if state == "await_promo_code":
        await asyncio.to_thread(db.clear_session, user.id)
        try:
            res = await asyncio.to_thread(db.redeem_promo, user.id, user.username or "", raw_text)
            await msg.reply_text(
                f"✅ <b>Promo applied!</b>\n\n"
                f"<b>Code:</b> <code>{esc(res['promo_code'])}</code>\n"
                f"<b>Bonus:</b> <code>+{res['bonus']}</code> credits\n"
                f"<b>New Balance:</b> <code>{res['new_balance']}</code>",
                parse_mode=ParseMode.HTML,
                reply_markup=kb.back_home_keyboard(),
            )
        except db.BotDbError as exc:
            await msg.reply_text(f"❌ {esc(exc.message)}", reply_markup=kb.back_home_keyboard())
        return

    if state == "await_support_msg":
        await asyncio.to_thread(db.clear_session, user.id)
        await _forward_support_to_admins(context.bot, update, raw_text)
        await msg.reply_text("✅ Message sent to support.", reply_markup=kb.back_home_keyboard())
        return

    if state == "await_topup_amount":
        try:
            amount = int(raw_text)
            if amount <= 0:
                raise ValueError
        except ValueError:
            await msg.reply_text("❌ Please enter a positive integer amount:", reply_markup=kb.cancel_keyboard("menu:topup"))
            return
        pay_info = await asyncio.to_thread(db.get_payment_instructions)
        await asyncio.to_thread(db.set_session, user.id, "await_topup_proof", {"amount": amount})
        await msg.reply_text(
            f"💳 <b>Top-Up: {amount} credits</b>\n\n"
            f"<i>{esc(pay_info)}</i>\n\n"
            "Now send your <b>payment screenshot photo</b> or type a short note (or <code>confirm</code>):",
            parse_mode=ParseMode.HTML,
            reply_markup=kb.cancel_keyboard("menu:topup"),
        )
        return

    if state == "await_topup_proof":
        amount = int(sdata.get("amount", 0) or 0)
        summary = await asyncio.to_thread(db.get_user_summary, user.id)
        if not summary:
            await asyncio.to_thread(db.clear_session, user.id)
            await msg.reply_text("❌ You are not registered. Use /start first.")
            return
        await asyncio.to_thread(db.clear_session, user.id)
        note = "" if raw_text.lower() == "confirm" else raw_text
        pending = await asyncio.to_thread(
            db.create_pending_topup,
            chat_id=msg.chat_id,
            tg_user_id=user.id,
            tg_username=user.username or "",
            access_key=summary["access_key"],
            amount=amount,
            note=note,
        )
        await msg.reply_text(
            f"✅ <b>Top-up request submitted</b> (<code>{esc(pending['id'])}</code>)\n"
            f"<b>Amount:</b> <code>{amount}</code> credits",
            parse_mode=ParseMode.HTML,
            reply_markup=kb.back_home_keyboard(),
        )
        await _notify_admins_topup(context.bot, pending)
        return

    if not is_admin(update):
        return

    if state == "adm_lookup_user":
        await asyncio.to_thread(db.clear_session, user.id)
        summary = await asyncio.to_thread(db.lookup_user, raw_text)
        if not summary:
            await msg.reply_text("❌ User not found.", reply_markup=kb.admin_menu_keyboard())
            return
        await msg.reply_text(
            _user_card_text(summary),
            parse_mode=ParseMode.HTML,
            reply_markup=kb.admin_user_actions_keyboard(summary["tg_user_id"], summary["enabled"]),
        )
        return

    if state == "adm_user_balance":
        try:
            amt = int(raw_text)
            if amt <= 0:
                raise ValueError
        except ValueError:
            await msg.reply_text("❌ Enter a positive integer:")
            return
        await asyncio.to_thread(db.clear_session, user.id)
        target_uid = sdata["target_uid"]
        delta = amt * int(sdata.get("sign", 1))
        await asyncio.to_thread(db.admin_adjust_balance, target_uid, delta)
        summary = await asyncio.to_thread(db.get_user_summary, target_uid)
        if summary:
            await msg.reply_text(
                _user_card_text(summary),
                parse_mode=ParseMode.HTML,
                reply_markup=kb.admin_user_actions_keyboard(target_uid, summary["enabled"]),
            )
        return

    if state == "adm_user_msg":
        await asyncio.to_thread(db.clear_session, user.id)
        target_uid = sdata["target_uid"]
        try:
            await context.bot.send_message(
                chat_id=int(target_uid),
                text=f"💬 <b>Message from Admin:</b>\n\n{esc(raw_text)}",
                parse_mode=ParseMode.HTML,
            )
            await msg.reply_text("✅ Message delivered.", reply_markup=kb.admin_menu_keyboard())
        except Exception as exc:
            await msg.reply_text(f"❌ Failed to deliver: {exc}", reply_markup=kb.admin_menu_keyboard())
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
                reply_markup=kb.admin_menu_keyboard(),
            )
        except Exception as exc:
            await msg.reply_text(f"❌ Invalid promo args: {exc}", reply_markup=kb.admin_menu_keyboard())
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
        prices = await asyncio.to_thread(db.set_price, sdata["key"], new_val)
        await msg.reply_text(
            f"✅ Updated <code>{esc(sdata['key'])}</code> = <code>{new_val}</code>.",
            parse_mode=ParseMode.HTML,
            reply_markup=kb.admin_prices_keyboard(prices),
        )
        return

    if state == "adm_edit_payment":
        await asyncio.to_thread(db.clear_session, user.id)
        updated = await asyncio.to_thread(db.set_payment_instructions, raw_text)
        await msg.reply_text(
            f"✅ Payment instructions updated:\n\n<i>{esc(updated)}</i>",
            parse_mode=ParseMode.HTML,
            reply_markup=kb.admin_menu_keyboard(),
        )
        return

    if state == "adm_broadcast_text":
        await asyncio.to_thread(db.set_session, user.id, "adm_broadcast_confirm", {"text": raw_text})
        await msg.reply_text(
            f"📢 <b>Broadcast Preview</b>\n\n{esc(raw_text)}",
            parse_mode=ParseMode.HTML,
            reply_markup=kb.broadcast_confirm_keyboard(),
        )


# ==================== App Wiring & Entrypoint ====================

USER_COMMANDS = [
    BotCommand("start", "Register or open dashboard"),
    BotCommand("menu", "Open interactive menu"),
    BotCommand("plans", "View prices & buy unlimited pass"),
    BotCommand("topup", "Request credit top-up"),
    BotCommand("promo", "Redeem a promo code"),
    BotCommand("rotate", "Rotate your access key"),
    BotCommand("support", "Contact admin support"),
    BotCommand("cancel", "Cancel current action"),
]
ADMIN_EXTRA_COMMANDS = [
    BotCommand("admin", "Open Admin Panel"),
    BotCommand("user", "Look up and manage a user"),
    BotCommand("promo_gen", "Generate a promo code"),
]


async def configure_commands(app: Application) -> None:
    try:
        await app.bot.set_my_commands(USER_COMMANDS, scope=BotCommandScopeDefault())
        for admin_id in ADMIN_USER_IDS:
            try:
                await app.bot.set_my_commands(
                    USER_COMMANDS + ADMIN_EXTRA_COMMANDS,
                    scope=BotCommandScopeChat(chat_id=admin_id),
                )
            except Exception:
                pass
    except Exception as exc:
        logger.warning("Could not set bot command menu: %s", exc)


def build_application() -> Application:
    if not BOT_TOKEN:
        raise SystemExit("Missing BOT_TOKEN in environment.")

    app = Application.builder().token(BOT_TOKEN).post_init(configure_commands).build()

    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("menu", cmd_menu))
    app.add_handler(CommandHandler("balance", cmd_balance))
    app.add_handler(CommandHandler("help", cmd_help))
    app.add_handler(CommandHandler("plans", cmd_plans))
    app.add_handler(CommandHandler("price", cmd_plans))
    app.add_handler(CommandHandler("rotate", cmd_rotate))
    app.add_handler(CommandHandler("topup", cmd_topup))
    app.add_handler(CommandHandler("promo", cmd_promo))
    app.add_handler(CommandHandler("support", cmd_support))
    app.add_handler(CommandHandler("message", cmd_support))
    app.add_handler(CommandHandler("cancel", cmd_cancel))

    app.add_handler(CommandHandler("admin", cmd_admin))
    app.add_handler(CommandHandler("user", cmd_user))
    app.add_handler(CommandHandler("toggle", cmd_toggle))
    app.add_handler(CommandHandler("promo_gen", cmd_promo_gen))
    app.add_handler(CommandHandler("topup_control", cmd_topup_control))

    app.add_handler(CallbackQueryHandler(handle_callback))
    app.add_handler(MessageHandler(filters.PHOTO, handle_photo_caption))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text_session))

    return app


def run_webhook_server() -> None:
    import uvicorn
    from fastapi import FastAPI, Header, HTTPException, Request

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
