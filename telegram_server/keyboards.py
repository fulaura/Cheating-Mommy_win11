from __future__ import annotations

from typing import Any

import telegram
from telegram import InlineKeyboardButton, InlineKeyboardMarkup

CopyTextButton = getattr(telegram, "CopyTextButton", None)

PLAN_LABELS: dict[str, str] = {
    "24h": "24 Hours",
    "48h": "48 Hours",
    "trimester": "10 Weeks (Trimester)",
}


def format_plan_label(plan_key: str) -> str:
    return PLAN_LABELS.get(plan_key, plan_key)


def main_menu_keyboard(is_admin: bool = False) -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton("💰 Balance & Key", callback_data="menu:balance"),
            InlineKeyboardButton("⚡ Plans", callback_data="menu:plans"),
        ],
        [
            InlineKeyboardButton("💳 Top Up", callback_data="menu:topup"),
            InlineKeyboardButton("🎁 Promo Code", callback_data="menu:promo"),
        ],
        [
            InlineKeyboardButton("💬 Support", callback_data="menu:support"),
            InlineKeyboardButton("❓ Help", callback_data="menu:help"),
        ],
    ]
    if is_admin:
        rows.append([InlineKeyboardButton("🛠 Admin Panel", callback_data="adm:home")])
    return InlineKeyboardMarkup(rows)


def balance_key_keyboard(access_key: str) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    if access_key and CopyTextButton is not None:
        rows.append(
            [InlineKeyboardButton("📋 Copy Access Key", copy_text=CopyTextButton(text=access_key))]
        )
    rows.extend(
        [
            [
                InlineKeyboardButton("🔄 Rotate Key", callback_data="rotate:ask"),
                InlineKeyboardButton("⚡ Plans", callback_data="menu:plans"),
            ],
            [
                InlineKeyboardButton("💳 Top Up", callback_data="menu:topup"),
                InlineKeyboardButton("⬅️ Main Menu", callback_data="menu:home"),
            ],
        ]
    )
    return InlineKeyboardMarkup(rows)


def rotate_confirm_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("✅ Confirm Rotate", callback_data="rotate:confirm"),
                InlineKeyboardButton("❌ Cancel", callback_data="menu:balance"),
            ]
        ]
    )


def plans_keyboard(prices: dict[str, int]) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    ordered_keys = [k for k in ("24h", "48h", "trimester") if k in prices]
    extra_keys = [
        k for k in sorted(prices.keys())
        if k not in ("per request", "24h", "48h", "trimester")
    ]
    for plan_key in ordered_keys + extra_keys:
        cost = prices[plan_key]
        label = format_plan_label(plan_key)
        rows.append(
            [InlineKeyboardButton(f"⚡ {label} — {cost} credits", callback_data=f"plan:ask:{plan_key}")]
        )
    rows.append(
        [
            InlineKeyboardButton("💳 Top Up", callback_data="menu:topup"),
            InlineKeyboardButton("⬅️ Main Menu", callback_data="menu:home"),
        ]
    )
    return InlineKeyboardMarkup(rows)


def plan_confirm_keyboard(plan_key: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("✅ Confirm Purchase", callback_data=f"plan:buy:{plan_key}"),
                InlineKeyboardButton("⬅️ Back to Plans", callback_data="menu:plans"),
            ]
        ]
    )


def topup_amounts_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("500", callback_data="topup:amt:500"),
                InlineKeyboardButton("1000", callback_data="topup:amt:1000"),
            ],
            [
                InlineKeyboardButton("2000", callback_data="topup:amt:2000"),
                InlineKeyboardButton("5500", callback_data="topup:amt:5500"),
            ],
            [InlineKeyboardButton("✏️ Custom Amount", callback_data="topup:custom")],
            [InlineKeyboardButton("⬅️ Main Menu", callback_data="menu:home")],
        ]
    )


def topup_admin_review_keyboard(req_id: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("✅ Approve", callback_data=f"topup_adm:app:{req_id}"),
                InlineKeyboardButton("❌ Reject", callback_data=f"topup_adm:rej:{req_id}"),
            ]
        ]
    )


def cancel_keyboard(back_cb: str = "menu:home") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton("❌ Cancel", callback_data=back_cb)]]
    )


def back_home_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton("⬅️ Main Menu", callback_data="menu:home")]]
    )


def admin_menu_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("📋 Pending Topups", callback_data="adm:pending"),
                InlineKeyboardButton("👥 User Lookup", callback_data="adm:lookup"),
            ],
            [
                InlineKeyboardButton("🎟 Promos", callback_data="adm:promos"),
                InlineKeyboardButton("💵 Prices & Pay", callback_data="adm:prices"),
            ],
            [
                InlineKeyboardButton("📢 Broadcast", callback_data="adm:broadcast"),
                InlineKeyboardButton("📊 Stats", callback_data="adm:stats"),
            ],
            [InlineKeyboardButton("⬅️ Main Menu", callback_data="menu:home")],
        ]
    )


def admin_pending_list_keyboard(items: list[dict[str, Any]]) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for item in items[:10]:
        req_id = item["id"]
        amt = item.get("amount", 0)
        uname = item.get("tg_username") or item.get("tg_user_id", "")
        tag = f"@{uname}" if uname and not str(uname).isdigit() else str(uname)
        rows.append(
            [
                InlineKeyboardButton(f"✅ {amt} ({tag})", callback_data=f"topup_adm:app:{req_id}"),
                InlineKeyboardButton(f"❌ Reject", callback_data=f"topup_adm:rej:{req_id}"),
            ]
        )
    rows.append(
        [
            InlineKeyboardButton("🔄 Refresh", callback_data="adm:pending"),
            InlineKeyboardButton("⬅️ Admin Panel", callback_data="adm:home"),
        ]
    )
    return InlineKeyboardMarkup(rows)


def admin_user_actions_keyboard(tg_user_id: str, enabled: bool) -> InlineKeyboardMarkup:
    toggle_label = "🚫 Disable Key" if enabled else "✅ Enable Key"
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("➕ Add Balance", callback_data=f"adm_u:add:{tg_user_id}"),
                InlineKeyboardButton("➖ Deduct", callback_data=f"adm_u:sub:{tg_user_id}"),
            ],
            [
                InlineKeyboardButton(toggle_label, callback_data=f"adm_u:tog:{tg_user_id}"),
                InlineKeyboardButton("✉️ Message", callback_data=f"adm_u:msg:{tg_user_id}"),
            ],
            [
                InlineKeyboardButton("⏳ +24h", callback_data=f"adm_u:unl:{tg_user_id}:24h"),
                InlineKeyboardButton("⏳ +48h", callback_data=f"adm_u:unl:{tg_user_id}:48h"),
                InlineKeyboardButton("⏳ +10w", callback_data=f"adm_u:unl:{tg_user_id}:trimester"),
            ],
            [InlineKeyboardButton("⬅️ Admin Panel", callback_data="adm:home")],
        ]
    )


def admin_promos_keyboard(promos: list[dict[str, Any]]) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = [
        [InlineKeyboardButton("➕ Create Promo", callback_data="adm_p:new")]
    ]
    for p in promos[:8]:
        code = p["code"]
        state = "🟢" if p.get("enabled", True) else "🔴"
        uses = p.get("uses", 0)
        max_u = p.get("max_uses", 0)
        uses_str = f"{uses}/{max_u}" if max_u else f"{uses}/∞"
        rows.append(
            [
                InlineKeyboardButton(
                    f"{state} {code} (+{p.get('amount', 0)}, {uses_str})",
                    callback_data=f"adm_p:tog:{code}",
                )
            ]
        )
    rows.append([InlineKeyboardButton("⬅️ Admin Panel", callback_data="adm:home")])
    return InlineKeyboardMarkup(rows)


def admin_prices_keyboard(prices: dict[str, int]) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for key in sorted(prices.keys()):
        rows.append(
            [InlineKeyboardButton(f"✏️ {key}: {prices[key]}", callback_data=f"adm_pr:edit:{key}")]
        )
    rows.append([InlineKeyboardButton("💳 Edit Payment Info", callback_data="adm:payment")])
    rows.append([InlineKeyboardButton("⬅️ Admin Panel", callback_data="adm:home")])
    return InlineKeyboardMarkup(rows)


def broadcast_confirm_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("📢 Send Broadcast", callback_data="adm_bc:send"),
                InlineKeyboardButton("❌ Cancel", callback_data="adm:home"),
            ]
        ]
    )
