from __future__ import annotations

import re
from typing import Any

SUPPORTED_LANGS = ("en", "ru")


def normalize_lang(code: str | None) -> str:
    if code and str(code).strip().lower().startswith("ru"):
        return "ru"
    return "en"


def _ru_plural(n: int, one: str, few: str, many: str) -> str:
    mod100 = n % 100
    mod10 = n % 10
    if 11 <= mod100 <= 14:
        return many
    if mod10 == 1:
        return one
    if 2 <= mod10 <= 4:
        return few
    return many


def format_plan_label(plan_key: str, lang: str = "en") -> str:
    l = normalize_lang(lang)
    k = plan_key.strip().lower()
    if k == "trimester":
        return "10 недель (Триместр)" if l == "ru" else "10 Weeks (Trimester)"
    m = re.fullmatch(r"(\d+)(mo|[hdwm])", k)
    if not m:
        return plan_key
    n = int(m.group(1))
    unit = m.group(2)
    if l == "ru":
        forms = {
            "h": ("час", "часа", "часов"),
            "d": ("день", "дня", "дней"),
            "w": ("неделя", "недели", "недель"),
            "m": ("месяц", "месяца", "месяцев"),
            "mo": ("месяц", "месяца", "месяцев"),
        }.get(unit)
        if forms:
            return f"{n} {_ru_plural(n, *forms)}"
        return plan_key
    names = {"h": "Hour", "d": "Day", "w": "Week", "m": "Month", "mo": "Month"}
    word = names.get(unit, unit)
    return f"{n} {word}{'' if n == 1 else 's'}"


TRANSLATIONS: dict[str, dict[str, str]] = {
    "en": {
        # Buttons
        "btn_balance": "💰 Balance & Key",
        "btn_plans": "⚡ Plans",
        "btn_topup": "💳 Top Up",
        "btn_promo": "🎁 Promo Code",
        "btn_support": "💬 Support",
        "btn_help": "❓ Help",
        "btn_lang": "🌐 Language: EN",
        "btn_settings": "⚙️ Settings (Lang & Mode)",
        "btn_open_app": "Open Cheating Mommy App",
        "menu_btn_app": "Open App",
        "btn_mode_app": "✨ Mini App Mode",
        "btn_mode_buttons": "🔘 Classic Buttons",
        "btn_admin": "🛠 Admin Panel",
        "btn_copy_key": "📋 Copy Access Key",
        "btn_rotate_key": "🔄 Rotate Key",
        "btn_reset_device": "🖥 Reset Bound PC",
        "btn_confirm_reset_device": "✅ Send Reset Request",
        "btn_main_menu": "⬅️ Main Menu",
        "btn_confirm_rotate": "✅ Confirm Rotate",
        "btn_cancel": "❌ Cancel",
        "btn_confirm_purchase": "✅ Confirm Purchase",
        "btn_back_plans": "⬅️ Back to Plans",
        "btn_custom_amount": "✏️ Custom Amount",
        "btn_submit_request": "✅ Submit Request",
        "btn_remove_photo": "🗑 Remove Photo",
        "btn_approve": "✅ Approve",
        "btn_reject": "❌ Reject",
        "btn_pending_topups": "📋 Pending Topups",
        "btn_user_lookup": "👥 User Lookup",
        "btn_promos": "🎟 Promos",
        "btn_prices_pay": "💵 Plans & Pay",
        "btn_broadcast": "📢 Broadcast",
        "btn_stats": "📊 Stats",
        "btn_refresh": "🔄 Refresh",
        "btn_back_admin": "⬅️ Admin Panel",
        "btn_add_balance": "➕ Add Balance",
        "btn_deduct": "➖ Deduct",
        "btn_disable_key": "🚫 Disable Key",
        "btn_enable_key": "✅ Enable Key",
        "btn_message": "✉️ Message",
        "btn_create_promo": "➕ Create Promo",
        "btn_add_plan": "➕ Add Plan",
        "btn_payment_info": "💳 Payment Info",
        "btn_remove": "🗑 Remove",
        "btn_confirm_remove": "✅ Confirm Remove",
        "btn_send_broadcast": "📢 Send Broadcast",
        "btn_plan_row": "⚡ {label} — {cost} credits",
        "btn_per_req_row": "✏️ per request: {cost} credits",
        # Language & Display Settings
        "lang_title": "🌐 <b>Choose Language</b>\n\nCurrent language: <b>English</b>",
        "lang_updated": "✅ Language switched to <b>English</b>.\n\n",
        "mode_app": "✨ Mini App Mode",
        "mode_buttons": "🔘 Classic Buttons",
        "settings_title": (
            "⚙️ <b>Settings</b>\n\n"
            "<b>Language:</b> <code>English</code>\n"
            "<b>Interface Mode:</b> <code>{mode_label}</code>\n\n"
            "<i>• Mini App Mode opens an interactive themed dashboard app.\n"
            "• Classic Buttons uses standard Telegram inline buttons.</i>"
        ),
        "mode_switched_app": "✅ Interface switched to <b>✨ Mini App Mode</b>.\n\n",
        "mode_switched_buttons": "✅ Interface switched to <b>🔘 Classic Buttons</b>.\n\n",
        "cmd_settings": "Language & display mode settings",
        "cmd_mode": "Switch Mini App / Classic Buttons mode",
        # General & dashboard
        "not_registered": "❌ Account not found. Send /start to register.",
        "start_first": "❌ You are not registered yet. Send /start to register.",
        "unauthorized": "Unauthorized.",
        "canceled": "✖️ Action canceled.\n\n",
        "status_active": "🟢 Active",
        "status_disabled": "🔴 Disabled",
        "status_enabled": "🟢 Enabled",
        "inactive": "Inactive",
        "unlimited_until_line": "♾️ <b>Unlimited until:</b> <code>{until}</code>\n",
        "dashboard": (
            "🌿 <b>Cheating Mommy Dashboard</b>\n\n"
            "<b>Status:</b> {status}\n"
            "<b>Balance:</b> <code>{balance}</code> credits\n"
            "{unl_line}"
            "<b>Account:</b> @{username} (<code>{uid}</code>)\n\n"
            "Use the buttons below to manage your key, plans, top-ups, and promos."
        ),
        "welcome_registered": (
            "✅ <b>Welcome to Cheating Mommy!</b>\n\n"
            "Your account is registered with <code>{balance}</code> starting credits.\n\n"
            "<b>Your Access Key (tap button below to copy):</b>\n"
            "<code>{access_key}</code>"
        ),
        "balance_view": (
            "💰 <b>Balance &amp; Access Key</b>\n\n"
            "<b>Status:</b> {status}\n"
            "<b>Balance:</b> <code>{balance}</code> credits\n"
            "<b>Unlimited:</b> {unl_text}\n"
            "<b>Device:</b> {device_text}\n\n"
            "<b>Access Key:</b>\n<code>{access_key}</code>"
        ),
        "device_unbound": "Not bound yet",
        "device_bound_fmt": "Bound ({prefix}…)",
        # Plans
        "plans_header": "⚡ <b>Unlimited Plans &amp; Pricing</b>\n",
        "plans_your_balance": "💰 <b>Your Balance:</b> <code>{balance}</code> credits",
        "plans_unlimited_until": "♾️ <b>Unlimited until:</b> <code>{until}</code>",
        "plans_payg": "• <b>Pay-as-you-go:</b> <code>{per_req}</code> credits / request\n",
        "plans_passes_title": "<b>Unlimited Passes</b> <i>(extends remaining time if already active)</i>:",
        "plans_item": "• <b>{label}:</b> <code>{cost}</code> credits",
        "plans_footer": "\nTap a plan below to purchase using your credit balance:",
        "plan_not_found": "❌ Plan not found.",
        "plan_confirm_head": "⚡ <b>Confirm Plan Purchase</b>\n\n<b>Plan:</b> {label}\n<b>Cost:</b> <code>{cost}</code> credits\n",
        "plan_confirm_bal": "<b>Your Balance:</b> <code>{balance}</code> credits\n",
        "plan_confirm_after": "<b>After Purchase:</b> <code>{after}</code> credits\n",
        "plan_confirm_short": "⚠️ <i>Need {diff} more credits (tap Back or Top Up).</i>\n",
        "plan_activated": "activated",
        "plan_extended": "extended",
        "plan_purchased": (
            "✅ <b>Unlimited {action}!</b>\n\n"
            "<b>Plan:</b> {label}\n"
            "<b>Charged:</b> <code>{price}</code> credits\n"
            "<b>Remaining Balance:</b> <code>{balance}</code> credits\n"
            "<b>Active Until:</b> <code>{until}</code>"
        ),
        # Rotate
        "rotate_ask": (
            "🔄 <b>Confirm Key Rotation</b>\n\n"
            "Your current key will be <b>disabled immediately</b> and replaced with a new one. "
            "Your balance and unlimited pass will stay intact."
        ),
        "rotate_done": "✅ <b>Key Rotated</b>\n\n<b>New Access Key:</b>\n<code>{access_key}</code>",
        "reset_device_confirm": (
            "🖥 <b>Request Bound PC Reset?</b>\n\n"
            "Submitting sends a device-unbind request to an admin for approval. "
            "Once approved, your key will lock to the next PC you launch from."
        ),
        "reset_device_done": "✅ <b>Device Unbound</b>\n\nYour key will automatically lock to the next PC you run the app on.",
        "reset_device_req_submitted": (
            "📨 <b>Reset Request Submitted</b> (<code>{req_id}</code>)\n\n"
            "Admins have been notified and will review your PC unbind request shortly."
        ),
        "reset_device_approved_user": (
            "✅ <b>PC Binding Reset Approved!</b>\n\n"
            "Your key is now unbound and will lock to the next PC you run the app on."
        ),
        "reset_device_rejected_user": (
            "🛑 <b>PC Reset Request Declined</b> (<code>{req_id}</code>)\n\n"
            "If you need help transferring your license, contact /support."
        ),
        "reset_device_admin_notif": (
            "🖥 <b>PC Reset Request</b> <code>{req_id}</code>\n\n"
            "<b>From:</b> {user_tag} (id: <code>{uid}</code>)\n"
            "<b>Device ID:</b> <code>{device_id}</code>"
        ),
        "adm_device_reset_done": "✅ Bound PC cleared for user.",
        # Topup
        "topup_menu": (
            "💳 <b>Request Credit Top-Up</b>\n\n"
            "{bal_line}"
            "<i>{pay_info}</i>\n\n"
            "Select a credit amount below (or tap Custom Amount):"
        ),
        "topup_cur_bal": "💰 <b>Current Balance:</b> <code>{balance}</code> credits\n\n",
        "topup_custom_prompt": "✏️ Send the credit <b>amount</b> (integer) you want to top up:",
        "topup_invalid_int": "❌ Please enter a positive integer amount:",
        "topup_draft": (
            "💳 <b>Top-Up Request: {amount} credits</b>\n"
            "{bal_line}\n"
            "<i>{pay_info}</i>\n\n"
            "📝 <b>Note:</b> {note}\n"
            "🖼 <b>Photo:</b> {photo_status}\n\n"
            "Send a receipt photo or note (both optional), then tap <b>Submit Request</b>:"
        ),
        "topup_bal_short": "💰 <b>Current Balance:</b> <code>{balance}</code> credits\n",
        "word_none": "<i>None</i>",
        "photo_attached": "Attached ✅",
        "photo_optional": "Optional (not attached)",
        "topup_submitted": "✅ <b>Top-up request submitted!</b> (<code>{req_id}</code>)\n\n<b>Amount:</b> <code>{amount}</code> credits\n",
        "topup_submitted_note": "<b>Note:</b> <code>{note}</code>\n",
        "topup_submitted_tail": "\nAdmins have been notified and will review it shortly.",
        "topup_draft_expired": "⚠️ Top-up draft expired. Start again:",
        "topup_usage": "Usage: /topup <amount> [note...]",
        "topup_photo_usage": "Usage (photo caption): /topup <amount> [note...]",
        "amount_int_err": "Amount must be an integer.",
        "topup_approved_user": "✅ <b>Top-Up Approved!</b>\n\n<b>Added:</b> <code>+{amount}</code> credits\n<b>New Balance:</b> <code>{new_balance}</code> credits",
        "topup_rejected_user": "🛑 <b>Top-Up Rejected</b>\n\n<b>Request:</b> <code>{req_id}</code>\n<b>Amount:</b> <code>{amount}</code> credits\nIf this is a mistake, contact /support.",
        # Telegram Stars
        "btn_pay_stars_instant": "⭐ Instant Top-Up (Stars)",
        "btn_buy_plan_stars": "⭐ Buy Instantly ({stars} Stars)",
        "stars_menu": (
            "⭐ <b>Instant Top-Up with Telegram Stars</b>\n\n"
            "<b>Rate:</b> <code>1 ⭐ = {rate} KZT</code>\n"
            "<i>Select a KZT pack below to receive credits immediately without waiting for approval:</i>"
        ),
        "stars_disabled": "⚠️ Telegram Stars payments are currently disabled. Use manual transfer.",
        "stars_topup_paid_user": (
            "⭐ <b>Instant Top-Up Completed!</b>\n\n"
            "<b>Paid:</b> <code>{stars} ⭐</code>\n"
            "<b>Added:</b> <code>+{amount} KZT</code>\n"
            "<b>New Balance:</b> <code>{new_balance} KZT</code>"
        ),
        "stars_plan_paid_user": (
            "⭐ <b>Unlimited Pass {action}!</b>\n\n"
            "<b>Plan:</b> {label}\n"
            "<b>Paid:</b> <code>{stars} ⭐</code>\n"
            "<b>Active Until:</b> <code>{until}</code>"
        ),
        "stars_admin_topup_notif": (
            "⭐ <b>Instant Stars Top-Up</b>\n"
            "<b>User:</b> {user_tag} (<code>{uid}</code>)\n"
            "<b>Paid:</b> <code>{stars} ⭐</code> → <code>+{amount} KZT</code>\n"
            "<b>New Balance:</b> <code>{new_balance} KZT</code>\n"
            "<b>Charge ID:</b> <code>{charge_id}</code>"
        ),
        "stars_admin_plan_notif": (
            "⭐ <b>Instant Stars Plan</b>\n"
            "<b>User:</b> {user_tag} (<code>{uid}</code>)\n"
            "<b>Plan:</b> {label} (<code>{stars} ⭐</code>)\n"
            "<b>Active Until:</b> <code>{until}</code>\n"
            "<b>Charge ID:</b> <code>{charge_id}</code>"
        ),
        "stars_invoice_topup_title": "+{amount} KZT Balance Top-Up",
        "stars_invoice_topup_desc": "Instant balance credit of {amount} KZT for Cheating Mommy.",
        "stars_invoice_plan_title": "{label} Unlimited Pass",
        "stars_invoice_plan_desc": "Instant Cheating Mommy Unlimited activation for {label}.",
        "stars_rate_changed": "Star price updated — please reopen the payment dialog.",
        "stars_refund_done": "✅ Refunded <code>{stars} ⭐</code> for charge <code>{charge_id}</code>.",
        "stars_refund_usage": "Usage: /refund_stars <telegram_payment_charge_id>",
        # Promo
        "promo_prompt": "🎁 <b>Redeem Promo Code</b>\n\nSend your promo code in chat:",
        "promo_applied": (
            "✅ <b>Promo applied!</b>\n\n"
            "<b>Code:</b> <code>{code}</code>\n"
            "<b>Bonus:</b> <code>+{bonus}</code> credits\n"
            "<b>New Balance:</b> <code>{new_balance}</code>"
        ),
        # Support
        "support_prompt": "💬 <b>Contact Support</b>\n\nSend your message or screenshot in chat:",
        "support_sent": "✅ Message sent to support.",
        "support_photo_sent": "✅ Screenshot sent to support.",
        "support_reply_hdr": "💬 <b>Support Reply:</b>\n\n{text}",
        "support_reply_photo": "💬 <b>Support Reply</b>",
        "admin_msg_hdr": "💬 <b>Message from Admin:</b>\n\n{text}",
        "broadcast_user_hdr": "📢 <b>Announcement</b>\n\n{text}",
        # Help
        "help_user": (
            "❓ <b>Cheating Mommy Help</b>\n\n"
            "<b>User Commands:</b>\n"
            "/start — Register or open dashboard\n"
            "/menu — Open interactive dashboard\n"
            "/plans — View prices &amp; buy unlimited pass\n"
            "/topup — Request credit top-up (optional receipt photo)\n"
            "/promo &lt;code&gt; — Redeem a promo code\n"
            "/rotate — Generate a new access key\n"
            "/reset_device — Unbind access key from current PC\n"
            "/support &lt;text&gt; — Contact admins\n"
            "/settings — Language &amp; UI mode (Mini App / Buttons)\n"
            "/mode — Switch Mini App / Classic Buttons mode\n"
            "/lang — Switch language (English / Русский)\n"
            "/cancel — Cancel current action\n\n"
            "<i>Tip: In Cheating Mommy Launcher → Config → Credentials, paste your Access Key and leave SERVER_URL empty (cloud default).</i>"
        ),
        "help_admin": (
            "\n\n<b>Admin Shortcuts:</b>\n"
            "/admin — Open Admin Panel\n"
            "/edit_plans — Add, edit, or remove plans\n"
            "/user &lt;id | @username | key&gt; — Manage a user\n"
            "/promo_gen &lt;amount&gt; [max_uses] [days] [prefix] — Quick promo\n"
            "• Reply directly to any forwarded support message to respond."
        ),
        # Admin views
        "adm_panel": "🛠 <b>Admin Panel</b>\n\nChoose an action below:",
        "adm_prices_panel": (
            "💵 <b>Plan &amp; Price Manager</b>\n\n"
            "<b>Payment info:</b> <i>{pay_info}</i>\n\n"
            "Tap a plan to edit its price, <b>Remove</b> to delete it, or <b>Add Plan</b> to create a new duration."
        ),
        "adm_no_pending": "✅ No pending top-up requests.",
        "adm_pending_hdr": "📋 <b>Pending Top-Ups</b>\n",
        "adm_lookup_prompt": "👥 Send the user's <b>Telegram ID</b>, <b>@username</b>, or <b>access key</b>:",
        "adm_user_not_found": "❌ User not found.",
        "adm_promos_hdr": "🎟 <b>Promo Manager</b>\n\nTap a promo to toggle active/disabled:",
        "adm_promos_updated": "🎟 <b>Promo Manager</b> (updated <code>{code}</code>)",
        "adm_promo_prompt": "🎟 Send: <code>&lt;amount&gt; [max_uses] [days_valid] [prefix]</code>\nExample: <code>200 100 7 LAUNCH</code>",
        "adm_pay_prompt": "💳 Send the new <b>payment instructions</b> message shown to users during top-ups:",
        "adm_add_plan_prompt": (
            "➕ <b>Add New Unlimited Plan</b>\n\n"
            "Send: <code>&lt;duration&gt; &lt;price&gt;</code>\n"
            "Supported formats: <code>12h</code>, <code>24h</code>, <code>7d</code>, <code>2w</code>, <code>1m</code>, <code>trimester</code>\n"
            "Example: <code>7d 2500</code>"
        ),
        "adm_edit_price_prompt": "✏️ Send the new integer credit price for <code>{key}</code>:",
        "adm_del_plan_ask": "🗑 <b>Remove Plan?</b>\n\nAre you sure you want to delete <b>{label}</b> (<code>{key}</code>)?",
        "adm_stats": (
            "📊 <b>Bot &amp; Service Stats</b>\n\n"
            "<b>Registered Users:</b> <code>{total_users}</code>\n"
            "<b>Active Keys:</b> <code>{active_keys}</code>\n"
            "<b>Active Unlimited Passes:</b> <code>{active_unlimited}</code>\n"
            "<b>Pending Top-Ups:</b> <code>{pending_topups}</code>"
        ),
        "adm_bc_prompt": "📢 Send the <b>announcement text</b> to preview before broadcasting to all users:",
        "adm_bc_preview": "📢 <b>Broadcast Preview</b>\n\n{text}",
        "adm_bc_expired": "⚠️ Broadcast draft expired.",
        "adm_bc_done": "✅ Broadcast complete: <code>{sent}</code> sent, <code>{failed}</code> failed.",
        # Errors (Db error codes)
        "err_already_registered": "You are already registered.",
        "err_not_registered": "You are not registered yet. Use /start first.",
        "err_key_not_found": "Access key record was not found.",
        "err_unknown_plan": "Plan was not found.",
        "err_disabled": "Your key is disabled. Contact support.",
        "err_insufficient_balance": "Insufficient balance.",
        "err_invalid_amount": "Amount must be valid.",
        "err_invalid_input": "Invalid input.",
        "err_topup_not_found": "Top-up request was not found.",
        "err_already_resolved": "This request was already resolved.",
        "err_invalid_promo": "Invalid promo code.",
        "err_promo_disabled": "This promo code is disabled.",
        "err_promo_expired": "This promo code has expired.",
        "err_promo_exhausted": "This promo code has reached its max uses.",
        "err_promo_already_used": "You already redeemed this promo code.",
        "err_invalid_prefix": "Prefix must be 1–12 alphanumeric/_/- characters.",
        "err_invalid_plan_key": "Invalid plan duration. Use formats like 12h, 24h, 7d, 2w, 1m, or trimester.",
        "err_protected_key": "'per request' cannot be removed (you can edit or set it to 0).",
        "err_device_reset_cooldown": "You can reset your bound PC once every 24 hours. Contact support if urgent.",
        "err_no_device_bound": "Your access key is not bound to any PC yet.",
        "err_device_reset_pending": "You already have a pending PC reset request awaiting admin approval.",
        # Command descriptions
        "cmd_start": "Register or open dashboard",
        "cmd_menu": "Open interactive menu",
        "cmd_plans": "View prices & buy unlimited pass",
        "cmd_topup": "Request credit top-up",
        "cmd_promo": "Redeem a promo code",
        "cmd_rotate": "Rotate your access key",
        "cmd_reset_device": "Unbind your key from current PC",
        "cmd_support": "Contact admin support",
        "cmd_lang": "Switch language (EN / RU)",
        "cmd_cancel": "Cancel current action",
        "cmd_admin": "Open Admin Panel",
        "cmd_edit_plans": "Add, edit, or remove plans & prices",
        "cmd_user": "Look up and manage a user",
        "cmd_promo_gen": "Generate a promo code",
    },
    "ru": {
        # Buttons
        "btn_balance": "💰 Баланс и ключ",
        "btn_plans": "⚡ Тарифы",
        "btn_topup": "💳 Пополнить",
        "btn_promo": "🎁 Промокод",
        "btn_support": "💬 Поддержка",
        "btn_help": "❓ Помощь",
        "btn_lang": "🌐 Язык: RU",
        "btn_settings": "⚙️ Настройки (Язык и режим)",
        "btn_open_app": "Открыть Cheating Mommy",
        "menu_btn_app": "Приложение",
        "btn_mode_app": "✨ Мини-приложение",
        "btn_mode_buttons": "🔘 Обычные кнопки",
        "btn_admin": "🛠 Админ-панель",
        "btn_copy_key": "📋 Скопировать ключ",
        "btn_rotate_key": "🔄 Сменить ключ",
        "btn_reset_device": "🖥 Сбросить привязку ПК",
        "btn_confirm_reset_device": "✅ Отправить запрос",
        "btn_main_menu": "⬅️ Главное меню",
        "btn_confirm_rotate": "✅ Подтвердить смену",
        "btn_cancel": "❌ Отмена",
        "btn_confirm_purchase": "✅ Подтвердить покупку",
        "btn_back_plans": "⬅️ Назад к тарифам",
        "btn_custom_amount": "✏️ Своя сумма",
        "btn_submit_request": "✅ Отправить заявку",
        "btn_remove_photo": "🗑 Удалить фото",
        "btn_approve": "✅ Одобрить",
        "btn_reject": "❌ Отклонить",
        "btn_pending_topups": "📋 Заявки на пополнение",
        "btn_user_lookup": "👥 Поиск юзера",
        "btn_promos": "🎟 Промокоды",
        "btn_prices_pay": "💵 Тарифы и оплата",
        "btn_broadcast": "📢 Рассылка",
        "btn_stats": "📊 Статистика",
        "btn_refresh": "🔄 Обновить",
        "btn_back_admin": "⬅️ Админ-панель",
        "btn_add_balance": "➕ Начислить",
        "btn_deduct": "➖ Списать",
        "btn_disable_key": "🚫 Отключить ключ",
        "btn_enable_key": "✅ Включить ключ",
        "btn_message": "✉️ Написать",
        "btn_create_promo": "➕ Создать промо",
        "btn_add_plan": "➕ Добавить тариф",
        "btn_payment_info": "💳 Реквизиты оплаты",
        "btn_remove": "🗑 Удалить",
        "btn_confirm_remove": "✅ Подтвердить удаление",
        "btn_send_broadcast": "📢 Отправить рассылку",
        "btn_plan_row": "⚡ {label} — {cost} кр.",
        "btn_per_req_row": "✏️ per request: {cost} кр.",
        # Language & Display Settings
        "lang_title": "🌐 <b>Выберите язык</b>\n\nТекущий язык: <b>Русский</b>",
        "lang_updated": "✅ Язык переключён на <b>Русский</b>.\n\n",
        "mode_app": "✨ Мини-приложение",
        "mode_buttons": "🔘 Обычные кнопки",
        "settings_title": (
            "⚙️ <b>Настройки</b>\n\n"
            "<b>Язык:</b> <code>Русский</code>\n"
            "<b>Режим интерфейса:</b> <code>{mode_label}</code>\n\n"
            "<i>• Мини-приложение открывает интерактивную панель в цветах вашей темы.\n"
            "• Обычные кнопки используют стандартные inline-кнопки Telegram.</i>"
        ),
        "mode_switched_app": "✅ Интерфейс переключён на <b>✨ Мини-приложение</b>.\n\n",
        "mode_switched_buttons": "✅ Интерфейс переключён на <b>🔘 Обычные кнопки</b>.\n\n",
        "cmd_settings": "Язык и режим интерфейса",
        "cmd_mode": "Переключить Мини-приложение / Кнопки",
        # General & dashboard
        "not_registered": "❌ Аккаунт не найден. Нажмите /start для регистрации.",
        "start_first": "❌ Вы ещё не зарегистрированы. Введите /start.",
        "unauthorized": "Нет доступа.",
        "canceled": "✖️ Действие отменено.\n\n",
        "status_active": "🟢 Активен",
        "status_disabled": "🔴 Отключён",
        "status_enabled": "🟢 Включён",
        "inactive": "Не активен",
        "unlimited_until_line": "♾️ <b>Безлимит до:</b> <code>{until}</code>\n",
        "dashboard": (
            "🌿 <b>Панель Cheating Mommy</b>\n\n"
            "<b>Статус:</b> {status}\n"
            "<b>Баланс:</b> <code>{balance}</code> кр.\n"
            "{unl_line}"
            "<b>Аккаунт:</b> @{username} (<code>{uid}</code>)\n\n"
            "Используйте кнопки ниже для управления ключом, тарифами, пополнением и промокодами."
        ),
        "welcome_registered": (
            "✅ <b>Добро пожаловать в Cheating Mommy!</b>\n\n"
            "Аккаунт зарегистрирован. Стартовый баланс: <code>{balance}</code> кр.\n\n"
            "<b>Ваш ключ доступа (нажмите кнопку ниже, чтобы скопировать):</b>\n"
            "<code>{access_key}</code>"
        ),
        "balance_view": (
            "💰 <b>Баланс и ключ доступа</b>\n\n"
            "<b>Статус:</b> {status}\n"
            "<b>Баланс:</b> <code>{balance}</code> кр.\n"
            "<b>Безлимит:</b> {unl_text}\n"
            "<b>Устройство:</b> {device_text}\n\n"
            "<b>Ключ доступа:</b>\n<code>{access_key}</code>"
        ),
        "device_unbound": "Не привязано",
        "device_bound_fmt": "Привязано ({prefix}…)",
        # Plans
        "plans_header": "⚡ <b>Безлимитные тарифы и цены</b>\n",
        "plans_your_balance": "💰 <b>Ваш баланс:</b> <code>{balance}</code> кр.",
        "plans_unlimited_until": "♾️ <b>Безлимит до:</b> <code>{until}</code>",
        "plans_payg": "• <b>Поштучно:</b> <code>{per_req}</code> кр. / запрос\n",
        "plans_passes_title": "<b>Безлимитные пакеты</b> <i>(продлевают оставшееся время, если уже активен)</i>:",
        "plans_item": "• <b>{label}:</b> <code>{cost}</code> кр.",
        "plans_footer": "\nНажмите на тариф ниже, чтобы оплатить с баланса:",
        "plan_not_found": "❌ Тариф не найден.",
        "plan_confirm_head": "⚡ <b>Подтверждение покупки</b>\n\n<b>Тариф:</b> {label}\n<b>Стоимость:</b> <code>{cost}</code> кр.\n",
        "plan_confirm_bal": "<b>Ваш баланс:</b> <code>{balance}</code> кр.\n",
        "plan_confirm_after": "<b>После покупки:</b> <code>{after}</code> кр.\n",
        "plan_confirm_short": "⚠️ <i>Не хватает {diff} кр. (нажмите «Назад» или «Пополнить»).</i>\n",
        "plan_activated": "активирован",
        "plan_extended": "продлён",
        "plan_purchased": (
            "✅ <b>Безлимит {action}!</b>\n\n"
            "<b>Тариф:</b> {label}\n"
            "<b>Списано:</b> <code>{price}</code> кр.\n"
            "<b>Остаток баланса:</b> <code>{balance}</code> кр.\n"
            "<b>Активен до:</b> <code>{until}</code>"
        ),
        # Rotate
        "rotate_ask": (
            "🔄 <b>Сменить ключ доступа?</b>\n\n"
            "Текущий ключ будет <b>немедленно отключён</b> и заменён на новый. "
            "Баланс и безлимитный доступ сохранятся."
        ),
        "rotate_done": "✅ <b>Ключ обновлён</b>\n\n<b>Новый ключ доступа:</b>\n<code>{access_key}</code>",
        "reset_device_confirm": (
            "🖥 <b>Запросить сброс привязки ПК?</b>\n\n"
            "Запрос будет отправлен администратору на проверку. "
            "После одобрения ключ привяжется к следующему компьютеру при запуске."
        ),
        "reset_device_done": "✅ <b>Привязка сброшена</b>\n\nКлюч автоматически привяжется к следующему ПК при запуске приложения.",
        "reset_device_req_submitted": (
            "📨 <b>Запрос отправлен</b> (<code>{req_id}</code>)\n\n"
            "Администраторы получили заявку на сброс привязки ПК и скоро её рассмотрят."
        ),
        "reset_device_approved_user": (
            "✅ <b>Сброс привязки ПК одобрен!</b>\n\n"
            "Ваш ключ отвязан и привяжется к следующему ПК при запуске приложения."
        ),
        "reset_device_rejected_user": (
            "🛑 <b>Запрос на сброс ПК отклонён</b> (<code>{req_id}</code>)\n\n"
            "Если нужно перенести ключ, напишите в /support."
        ),
        "reset_device_admin_notif": (
            "🖥 <b>Запрос на сброс ПК</b> <code>{req_id}</code>\n\n"
            "<b>От:</b> {user_tag} (id: <code>{uid}</code>)\n"
            "<b>Device ID:</b> <code>{device_id}</code>"
        ),
        "adm_device_reset_done": "✅ Привязка ПК очищена для пользователя.",
        # Topup
        "topup_menu": (
            "💳 <b>Заявка на пополнение</b>\n\n"
            "{bal_line}"
            "<i>{pay_info}</i>\n\n"
            "Выберите сумму ниже (или нажмите «Своя сумма»):"
        ),
        "topup_cur_bal": "💰 <b>Текущий баланс:</b> <code>{balance}</code> кр.\n\n",
        "topup_custom_prompt": "✏️ Отправьте <b>сумму</b> кредитов (целое число):",
        "topup_invalid_int": "❌ Введите положительное целое число:",
        "topup_draft": (
            "💳 <b>Заявка на пополнение: {amount} кр.</b>\n"
            "{bal_line}\n"
            "<i>{pay_info}</i>\n\n"
            "📝 <b>Комментарий:</b> {note}\n"
            "🖼 <b>Фото чека:</b> {photo_status}\n\n"
            "Отправьте фото чека или текст (необязательно), затем нажмите <b>Отправить заявку</b>:"
        ),
        "topup_bal_short": "💰 <b>Текущий баланс:</b> <code>{balance}</code> кр.\n",
        "word_none": "<i>Нет</i>",
        "photo_attached": "Прикреплено ✅",
        "photo_optional": "Необязательно (нет)",
        "topup_submitted": "✅ <b>Заявка отправлена!</b> (<code>{req_id}</code>)\n\n<b>Сумма:</b> <code>{amount}</code> кр.\n",
        "topup_submitted_note": "<b>Комментарий:</b> <code>{note}</code>\n",
        "topup_submitted_tail": "\nАдминистраторы получили заявку и скоро её проверят.",
        "topup_draft_expired": "⚠️ Черновик заявки устарел. Начните заново:",
        "topup_usage": "Использование: /topup <сумма> [комментарий...]",
        "topup_photo_usage": "Использование (подпись к фото): /topup <сумма> [комментарий...]",
        "amount_int_err": "Сумма должна быть целым числом.",
        "topup_approved_user": "✅ <b>Пополнение одобрено!</b>\n\n<b>Начислено:</b> <code>+{amount}</code> кр.\n<b>Новый баланс:</b> <code>{new_balance}</code> кр.",
        "topup_rejected_user": "🛑 <b>Пополнение отклонено</b>\n\n<b>Заявка:</b> <code>{req_id}</code>\n<b>Сумма:</b> <code>{amount}</code> кр.\nЕсли это ошибка, напишите в /support.",
        # Telegram Stars
        "btn_pay_stars_instant": "⭐ Мгновенно (Telegram Stars)",
        "btn_buy_plan_stars": "⭐ Купить мгновенно ({stars} Stars)",
        "stars_menu": (
            "⭐ <b>Мгновенное пополнение через Telegram Stars</b>\n\n"
            "<b>Курс:</b> <code>1 ⭐ = {rate} KZT</code>\n"
            "<i>Выберите сумму KZT — баланс начислится сразу без ожидания проверки:</i>"
        ),
        "stars_disabled": "⚠️ Оплата через Telegram Stars сейчас отключена. Используйте обычный перевод.",
        "stars_topup_paid_user": (
            "⭐ <b>Мгновенное пополнение зачислено!</b>\n\n"
            "<b>Оплачено:</b> <code>{stars} ⭐</code>\n"
            "<b>Начислено:</b> <code>+{amount} KZT</code>\n"
            "<b>Новый баланс:</b> <code>{new_balance} KZT</code>"
        ),
        "stars_plan_paid_user": (
            "⭐ <b>Безлимит {action}!</b>\n\n"
            "<b>Тариф:</b> {label}\n"
            "<b>Оплачено:</b> <code>{stars} ⭐</code>\n"
            "<b>Активен до:</b> <code>{until}</code>"
        ),
        "stars_admin_topup_notif": (
            "⭐ <b>Мгновенная оплата (Stars)</b>\n"
            "<b>Пользователь:</b> {user_tag} (<code>{uid}</code>)\n"
            "<b>Оплачено:</b> <code>{stars} ⭐</code> → <code>+{amount} KZT</code>\n"
            "<b>Новый баланс:</b> <code>{new_balance} KZT</code>\n"
            "<b>Charge ID:</b> <code>{charge_id}</code>"
        ),
        "stars_admin_plan_notif": (
            "⭐ <b>Мгновенный тариф (Stars)</b>\n"
            "<b>Пользователь:</b> {user_tag} (<code>{uid}</code>)\n"
            "<b>Тариф:</b> {label} (<code>{stars} ⭐</code>)\n"
            "<b>Активен до:</b> <code>{until}</code>\n"
            "<b>Charge ID:</b> <code>{charge_id}</code>"
        ),
        "stars_invoice_topup_title": "Пополнение на {amount} KZT",
        "stars_invoice_topup_desc": "Мгновенное зачисление {amount} KZT на баланс Cheating Mommy.",
        "stars_invoice_plan_title": "Безлимит: {label}",
        "stars_invoice_plan_desc": "Мгновенная активация безлимита Cheating Mommy ({label}).",
        "stars_rate_changed": "Курс Stars изменился — откройте окно оплаты заново.",
        "stars_refund_done": "✅ Возвращено <code>{stars} ⭐</code> по платежу <code>{charge_id}</code>.",
        "stars_refund_usage": "Использование: /refund_stars <telegram_payment_charge_id>",
        # Promo
        "promo_prompt": "🎁 <b>Активация промокода</b>\n\nОтправьте промокод в чат:",
        "promo_applied": (
            "✅ <b>Промокод активирован!</b>\n\n"
            "<b>Код:</b> <code>{code}</code>\n"
            "<b>Бонус:</b> <code>+{bonus}</code> кр.\n"
            "<b>Новый баланс:</b> <code>{new_balance}</code>"
        ),
        # Support
        "support_prompt": "💬 <b>Поддержка</b>\n\nОтправьте сообщение или скриншот в чат:",
        "support_sent": "✅ Сообщение отправлено в поддержку.",
        "support_photo_sent": "✅ Скриншот отправлен в поддержку.",
        "support_reply_hdr": "💬 <b>Ответ поддержки:</b>\n\n{text}",
        "support_reply_photo": "💬 <b>Ответ поддержки</b>",
        "admin_msg_hdr": "💬 <b>Сообщение от администратора:</b>\n\n{text}",
        "broadcast_user_hdr": "📢 <b>Объявление</b>\n\n{text}",
        # Help
        "help_user": (
            "❓ <b>Справка Cheating Mommy</b>\n\n"
            "<b>Команды:</b>\n"
            "/start — Регистрация или главное меню\n"
            "/menu — Открыть интерактивное меню\n"
            "/plans — Тарифы и покупка безлимита\n"
            "/topup — Заявка на пополнение (чек по желанию)\n"
            "/promo &lt;код&gt; — Активировать промокод\n"
            "/rotate — Сменить ключ доступа\n"
            "/reset_device — Отвязать ключ от текущего ПК\n"
            "/support &lt;текст&gt; — Написать в поддержку\n"
            "/settings — Язык и режим (Приложение / Кнопки)\n"
            "/mode — Переключить Мини-приложение / Кнопки\n"
            "/lang — Сменить язык (EN / RU)\n"
            "/cancel — Отменить текущее действие\n\n"
            "<i>Подсказка: в Cheating Mommy Launcher → Config → Credentials вставьте ваш Access Key, а SERVER_URL оставьте пустым.</i>"
        ),
        "help_admin": (
            "\n\n<b>Команды администратора:</b>\n"
            "/admin — Админ-панель\n"
            "/edit_plans — Добавить, изменить или удалить тарифы\n"
            "/user &lt;id | @username | ключ&gt; — Управление пользователем\n"
            "/promo_gen &lt;сумма&gt; [лимит] [дней] [префикс] — Создать промокод\n"
            "• Отвечайте (Reply) прямо на пересланное обращение пользователя."
        ),
        # Admin views
        "adm_panel": "🛠 <b>Админ-панель</b>\n\nВыберите действие:",
        "adm_prices_panel": (
            "💵 <b>Управление тарифами и ценами</b>\n\n"
            "<b>Реквизиты оплаты:</b> <i>{pay_info}</i>\n\n"
            "Нажмите на тариф для изменения цены, <b>Удалить</b> для удаления или <b>Добавить тариф</b>."
        ),
        "adm_no_pending": "✅ Нет активных заявок на пополнение.",
        "adm_pending_hdr": "📋 <b>Ожидающие заявки</b>\n",
        "adm_lookup_prompt": "👥 Отправьте <b>Telegram ID</b>, <b>@username</b> или <b>ключ доступа</b>:",
        "adm_user_not_found": "❌ Пользователь не найден.",
        "adm_promos_hdr": "🎟 <b>Управление промокодами</b>\n\nНажмите на промокод, чтобы вкл/выкл:",
        "adm_promos_updated": "🎟 <b>Промокоды</b> (обновлён <code>{code}</code>)",
        "adm_promo_prompt": "🎟 Отправьте: <code>&lt;сумма&gt; [лимит_использований] [дней] [префикс]</code>\nПример: <code>200 100 7 LAUNCH</code>",
        "adm_pay_prompt": "💳 Отправьте новый текст <b>реквизитов/инструкции оплаты</b> для пользователей:",
        "adm_add_plan_prompt": (
            "➕ <b>Добавить безлимитный тариф</b>\n\n"
            "Отправьте: <code>&lt;длительность&gt; &lt;цена&gt;</code>\n"
            "Форматы: <code>12h</code>, <code>24h</code>, <code>7d</code>, <code>2w</code>, <code>1m</code>, <code>trimester</code>\n"
            "Пример: <code>7d 2500</code>"
        ),
        "adm_edit_price_prompt": "✏️ Введите новую цену (целое число) для <code>{key}</code>:",
        "adm_del_plan_ask": "🗑 <b>Удалить тариф?</b>\n\nВы уверены, что хотите удалить <b>{label}</b> (<code>{key}</code>)?",
        "adm_stats": (
            "📊 <b>Статистика сервиса</b>\n\n"
            "<b>Пользователей:</b> <code>{total_users}</code>\n"
            "<b>Активных ключей:</b> <code>{active_keys}</code>\n"
            "<b>Активных безлимитов:</b> <code>{active_unlimited}</code>\n"
            "<b>Ожидающих пополнений:</b> <code>{pending_topups}</code>"
        ),
        "adm_bc_prompt": "📢 Отправьте <b>текст объявления</b> для предпросмотра перед рассылкой:",
        "adm_bc_preview": "📢 <b>Предпросмотр рассылки</b>\n\n{text}",
        "adm_bc_expired": "⚠️ Черновик рассылки устарел.",
        "adm_bc_done": "✅ Рассылка завершена: отправлено <code>{sent}</code>, ошибок <code>{failed}</code>.",
        # Errors (Db error codes)
        "err_already_registered": "Вы уже зарегистрированы.",
        "err_not_registered": "Вы ещё не зарегистрированы. Сначала нажмите /start.",
        "err_key_not_found": "Ключ доступа не найден.",
        "err_unknown_plan": "Тариф не найден.",
        "err_disabled": "Ваш ключ отключён. Обратитесь в поддержку.",
        "err_insufficient_balance": "Недостаточно средств на балансе.",
        "err_invalid_amount": "Некорректная сумма.",
        "err_invalid_input": "Некорректные данные.",
        "err_topup_not_found": "Заявка на пополнение не найдена.",
        "err_already_resolved": "Эта заявка уже обработана.",
        "err_invalid_promo": "Неверный промокод.",
        "err_promo_disabled": "Этот промокод отключён.",
        "err_promo_expired": "Срок действия промокода истёк.",
        "err_promo_exhausted": "Лимит использований промокода исчерпан.",
        "err_promo_already_used": "Вы уже активировали этот промокод.",
        "err_invalid_prefix": "Префикс: от 1 до 12 букв/цифр/_/-.",
        "err_invalid_plan_key": "Неверный формат длительности. Используйте 12h, 24h, 7d, 2w, 1m или trimester.",
        "err_protected_key": "'per request' нельзя удалить (можно изменить цену или поставить 0).",
        "err_device_reset_cooldown": "Сбрасывать привязку ПК можно раз в 24 часа. Если нужно срочно — напишите в поддержку.",
        "err_no_device_bound": "Ваш ключ пока не привязан ни к одному ПК.",
        "err_device_reset_pending": "У вас уже есть активный запрос на сброс ПК. Ожидайте решения администратора.",
        # Command descriptions
        "cmd_start": "Регистрация или главное меню",
        "cmd_menu": "Открыть интерактивное меню",
        "cmd_plans": "Тарифы и покупка безлимита",
        "cmd_topup": "Заявка на пополнение баланса",
        "cmd_promo": "Активировать промокод",
        "cmd_rotate": "Сменить ключ доступа",
        "cmd_reset_device": "Сбросить привязку к ПК",
        "cmd_support": "Написать в поддержку",
        "cmd_lang": "Сменить язык (EN / RU)",
        "cmd_cancel": "Отменить текущее действие",
        "cmd_admin": "Админ-панель",
        "cmd_edit_plans": "Добавить, изменить или удалить тарифы",
        "cmd_user": "Поиск и управление пользователем",
        "cmd_promo_gen": "Создать промокод",
    },
}


def t(lang: str, key: str, **kwargs: Any) -> str:
    norm = normalize_lang(lang)
    template = TRANSLATIONS.get(norm, TRANSLATIONS["en"]).get(key)
    if template is None:
        template = TRANSLATIONS["en"].get(key, key)
    if kwargs:
        return template.format(**kwargs)
    return template


def err_text(lang: str, exc: Any) -> str:
    code = getattr(exc, "code", "")
    key = f"err_{code}" if code else ""
    if key and key in TRANSLATIONS.get(normalize_lang(lang), {}):
        if code == "insufficient_balance" and getattr(exc, "message", ""):
            return f"{t(lang, key)} ({exc.message})" if normalize_lang(lang) == "en" else t(lang, key)
        return t(lang, key)
    return str(getattr(exc, "message", exc))
