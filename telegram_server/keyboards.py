from __future__ import annotations

from typing import Any

import telegram
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo

import db
import i18n

CopyTextButton = getattr(telegram, "CopyTextButton", None)


def format_plan_label(plan_key: str, lang: str = "en") -> str:
    return i18n.format_plan_label(plan_key, lang)


def main_menu_keyboard(is_admin: bool = False, lang: str = "en") -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(i18n.t(lang, "btn_balance"), callback_data="menu:balance"),
            InlineKeyboardButton(i18n.t(lang, "btn_plans"), callback_data="menu:plans"),
        ],
        [
            InlineKeyboardButton(i18n.t(lang, "btn_topup"), callback_data="menu:topup"),
            InlineKeyboardButton(i18n.t(lang, "btn_promo"), callback_data="menu:promo"),
        ],
        [
            InlineKeyboardButton(i18n.t(lang, "btn_support"), callback_data="menu:support"),
            InlineKeyboardButton(i18n.t(lang, "btn_help"), callback_data="menu:help"),
        ],
        [InlineKeyboardButton(i18n.t(lang, "btn_settings"), callback_data="menu:settings")],
    ]
    if is_admin:
        rows.append([InlineKeyboardButton(i18n.t(lang, "btn_admin"), callback_data="adm:home")])
    return InlineKeyboardMarkup(rows)


def language_keyboard(lang: str = "en") -> InlineKeyboardMarkup:
    en_mark = " ✅" if i18n.normalize_lang(lang) == "en" else ""
    ru_mark = " ✅" if i18n.normalize_lang(lang) == "ru" else ""
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(f"🇬🇧 English{en_mark}", callback_data="lang:set:en"),
                InlineKeyboardButton(f"🇷🇺 Русский{ru_mark}", callback_data="lang:set:ru"),
            ],
            [InlineKeyboardButton(i18n.t(lang, "btn_main_menu"), callback_data="menu:home")],
        ]
    )


def settings_keyboard(lang: str = "en", ui_mode: str = "app") -> InlineKeyboardMarkup:
    en_mark = " ✅" if i18n.normalize_lang(lang) == "en" else ""
    ru_mark = " ✅" if i18n.normalize_lang(lang) == "ru" else ""
    norm_mode = db.normalize_ui_mode(ui_mode)
    a_mark = " ✅" if norm_mode == "app" else ""
    b_mark = " ✅" if norm_mode == "buttons" else ""
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(f"🇬🇧 English{en_mark}", callback_data="lang:set:en"),
                InlineKeyboardButton(f"🇷🇺 Русский{ru_mark}", callback_data="lang:set:ru"),
            ],
            [
                InlineKeyboardButton(f"{i18n.t(lang, 'btn_mode_app')}{a_mark}", callback_data="mode:set:app"),
                InlineKeyboardButton(f"{i18n.t(lang, 'btn_mode_buttons')}{b_mark}", callback_data="mode:set:buttons"),
            ],
            [InlineKeyboardButton(i18n.t(lang, "btn_main_menu"), callback_data="menu:home")],
        ]
    )


def app_launcher_keyboard(app_url: str, lang: str = "en", *, tab: str = "home") -> InlineKeyboardMarkup:
    sep = "&" if "?" in app_url else "?"
    target_url = f"{app_url}{sep}tab={tab}"
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton(i18n.t(lang, "btn_open_app"), web_app=WebAppInfo(url=target_url))],
            [
                InlineKeyboardButton(i18n.t(lang, "btn_settings"), callback_data="menu:settings"),
                InlineKeyboardButton(i18n.t(lang, "btn_mode_buttons"), callback_data="mode:set:buttons"),
            ],
        ]
    )


def balance_key_keyboard(access_key: str, lang: str = "en") -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    if access_key and CopyTextButton is not None:
        rows.append(
            [InlineKeyboardButton(i18n.t(lang, "btn_copy_key"), copy_text=CopyTextButton(text=access_key))]
        )
    rows.extend(
        [
            [
                InlineKeyboardButton(i18n.t(lang, "btn_rotate_key"), callback_data="rotate:ask"),
                InlineKeyboardButton(i18n.t(lang, "btn_reset_device"), callback_data="dev_reset:ask"),
            ],
            [
                InlineKeyboardButton(i18n.t(lang, "btn_plans"), callback_data="menu:plans"),
                InlineKeyboardButton(i18n.t(lang, "btn_topup"), callback_data="menu:topup"),
            ],
            [InlineKeyboardButton(i18n.t(lang, "btn_main_menu"), callback_data="menu:home")],
        ]
    )
    return InlineKeyboardMarkup(rows)


def device_reset_confirm_keyboard(lang: str = "en") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(i18n.t(lang, "btn_confirm_reset_device"), callback_data="dev_reset:confirm"),
                InlineKeyboardButton(i18n.t(lang, "btn_cancel"), callback_data="menu:balance"),
            ]
        ]
    )


def rotate_confirm_keyboard(lang: str = "en") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(i18n.t(lang, "btn_confirm_rotate"), callback_data="rotate:confirm"),
                InlineKeyboardButton(i18n.t(lang, "btn_cancel"), callback_data="menu:balance"),
            ]
        ]
    )


def plans_keyboard(prices: dict[str, int], lang: str = "en") -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for plan_key in db.sorted_plan_keys(prices):
        cost = prices[plan_key]
        label = format_plan_label(plan_key, lang)
        rows.append(
            [
                InlineKeyboardButton(
                    i18n.t(lang, "btn_plan_row", label=label, cost=cost),
                    callback_data=f"plan:ask:{plan_key}",
                )
            ]
        )
    rows.append(
        [
            InlineKeyboardButton(i18n.t(lang, "btn_topup"), callback_data="menu:topup"),
            InlineKeyboardButton(i18n.t(lang, "btn_main_menu"), callback_data="menu:home"),
        ]
    )
    return InlineKeyboardMarkup(rows)


def plan_confirm_keyboard(
    plan_key: str,
    lang: str = "en",
    stars_cost: int | None = None,
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton(i18n.t(lang, "btn_confirm_purchase"), callback_data=f"plan:buy:{plan_key}"),
            InlineKeyboardButton(i18n.t(lang, "btn_back_plans"), callback_data="menu:plans"),
        ]
    ]
    if stars_cost is not None and stars_cost > 0:
        rows.insert(
            1,
            [
                InlineKeyboardButton(
                    i18n.t(lang, "btn_buy_plan_stars", stars=stars_cost),
                    callback_data=f"stars:plan:{plan_key}",
                )
            ],
        )
    return InlineKeyboardMarkup(rows)


def topup_amounts_keyboard(lang: str = "en", stars_enabled: bool = False) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    if stars_enabled:
        rows.append(
            [InlineKeyboardButton(i18n.t(lang, "btn_pay_stars_instant"), callback_data="stars:menu")]
        )
    rows.extend(
        [
            [
                InlineKeyboardButton("500", callback_data="topup:amt:500"),
                InlineKeyboardButton("1000", callback_data="topup:amt:1000"),
            ],
            [
                InlineKeyboardButton("2000", callback_data="topup:amt:2000"),
                InlineKeyboardButton("5500", callback_data="topup:amt:5500"),
            ],
            [InlineKeyboardButton(i18n.t(lang, "btn_custom_amount"), callback_data="topup:custom")],
            [InlineKeyboardButton(i18n.t(lang, "btn_main_menu"), callback_data="menu:home")],
        ]
    )
    return InlineKeyboardMarkup(rows)


def stars_topup_keyboard(stars_cfg: dict[str, Any], lang: str = "en") -> InlineKeyboardMarkup:
    rate = float(stars_cfg.get("kzt_per_star", 5.5) or 5.5)
    min_kzt = int(stars_cfg.get("min_kzt", 100) or 100)
    presets = [amt for amt in (500, 1000, 2000, 5000) if amt >= min_kzt] or [max(min_kzt, 500)]
    rows: list[list[InlineKeyboardButton]] = []
    pair: list[InlineKeyboardButton] = []
    for amt in presets:
        stars = db.calc_stars_for_kzt(amt, rate)
        pair.append(InlineKeyboardButton(f"{amt} KZT · {stars} ⭐", callback_data=f"stars:topup:{amt}"))
        if len(pair) == 2:
            rows.append(pair)
            pair = []
    if pair:
        rows.append(pair)
    rows.append([InlineKeyboardButton(i18n.t(lang, "btn_cancel"), callback_data="menu:topup")])
    return InlineKeyboardMarkup(rows)


def topup_confirm_keyboard(has_photo: bool = False, lang: str = "en") -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = [
        [InlineKeyboardButton(i18n.t(lang, "btn_submit_request"), callback_data="topup:submit")]
    ]
    if has_photo:
        rows.append([InlineKeyboardButton(i18n.t(lang, "btn_remove_photo"), callback_data="topup:rm_photo")])
    rows.append([InlineKeyboardButton(i18n.t(lang, "btn_cancel"), callback_data="menu:topup")])
    return InlineKeyboardMarkup(rows)


def topup_admin_review_keyboard(req_id: str, lang: str = "en") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(i18n.t(lang, "btn_approve"), callback_data=f"topup_adm:app:{req_id}"),
                InlineKeyboardButton(i18n.t(lang, "btn_reject"), callback_data=f"topup_adm:rej:{req_id}"),
            ]
        ]
    )


def device_reset_admin_review_keyboard(req_id: str, lang: str = "en") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(i18n.t(lang, "btn_approve"), callback_data=f"dev_adm:app:{req_id}"),
                InlineKeyboardButton(i18n.t(lang, "btn_reject"), callback_data=f"dev_adm:rej:{req_id}"),
            ]
        ]
    )


def cancel_keyboard(back_cb: str = "menu:home", lang: str = "en") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton(i18n.t(lang, "btn_cancel"), callback_data=back_cb)]]
    )


def back_home_keyboard(lang: str = "en") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton(i18n.t(lang, "btn_main_menu"), callback_data="menu:home")]]
    )


def admin_menu_keyboard(lang: str = "en") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(i18n.t(lang, "btn_pending_topups"), callback_data="adm:pending"),
                InlineKeyboardButton(i18n.t(lang, "btn_user_lookup"), callback_data="adm:lookup"),
            ],
            [
                InlineKeyboardButton(i18n.t(lang, "btn_promos"), callback_data="adm:promos"),
                InlineKeyboardButton(i18n.t(lang, "btn_prices_pay"), callback_data="adm:prices"),
            ],
            [
                InlineKeyboardButton(i18n.t(lang, "btn_broadcast"), callback_data="adm:broadcast"),
                InlineKeyboardButton(i18n.t(lang, "btn_stats"), callback_data="adm:stats"),
            ],
            [InlineKeyboardButton(i18n.t(lang, "btn_main_menu"), callback_data="menu:home")],
        ]
    )


def admin_pending_list_keyboard(items: list[dict[str, Any]], lang: str = "en") -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for item in items[:10]:
        req_id = item["id"]
        amt = item.get("amount", 0)
        uname = item.get("tg_username") or item.get("tg_user_id", "")
        tag = f"@{uname}" if uname and not str(uname).isdigit() else str(uname)
        rows.append(
            [
                InlineKeyboardButton(f"✅ {amt} ({tag})", callback_data=f"topup_adm:app:{req_id}"),
                InlineKeyboardButton(i18n.t(lang, "btn_reject"), callback_data=f"topup_adm:rej:{req_id}"),
            ]
        )
    rows.append(
        [
            InlineKeyboardButton(i18n.t(lang, "btn_refresh"), callback_data="adm:pending"),
            InlineKeyboardButton(i18n.t(lang, "btn_back_admin"), callback_data="adm:home"),
        ]
    )
    return InlineKeyboardMarkup(rows)


def admin_user_actions_keyboard(tg_user_id: str, enabled: bool, lang: str = "en") -> InlineKeyboardMarkup:
    toggle_label = i18n.t(lang, "btn_disable_key") if enabled else i18n.t(lang, "btn_enable_key")
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(i18n.t(lang, "btn_add_balance"), callback_data=f"adm_u:add:{tg_user_id}"),
                InlineKeyboardButton(i18n.t(lang, "btn_deduct"), callback_data=f"adm_u:sub:{tg_user_id}"),
            ],
            [
                InlineKeyboardButton(toggle_label, callback_data=f"adm_u:tog:{tg_user_id}"),
                InlineKeyboardButton(i18n.t(lang, "btn_message"), callback_data=f"adm_u:msg:{tg_user_id}"),
            ],
            [
                InlineKeyboardButton("⏳ +24h", callback_data=f"adm_u:unl:{tg_user_id}:24h"),
                InlineKeyboardButton("⏳ +48h", callback_data=f"adm_u:unl:{tg_user_id}:48h"),
                InlineKeyboardButton("⏳ +10w", callback_data=f"adm_u:unl:{tg_user_id}:trimester"),
            ],
            [InlineKeyboardButton(i18n.t(lang, "btn_reset_device"), callback_data=f"adm_u:dev:{tg_user_id}")],
            [InlineKeyboardButton(i18n.t(lang, "btn_back_admin"), callback_data="adm:home")],
        ]
    )


def admin_promos_keyboard(promos: list[dict[str, Any]], lang: str = "en") -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = [
        [InlineKeyboardButton(i18n.t(lang, "btn_create_promo"), callback_data="adm_p:new")]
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
    rows.append([InlineKeyboardButton(i18n.t(lang, "btn_back_admin"), callback_data="adm:home")])
    return InlineKeyboardMarkup(rows)


def admin_prices_keyboard(prices: dict[str, int], lang: str = "en") -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    if "per request" in prices:
        rows.append(
            [
                InlineKeyboardButton(
                    i18n.t(lang, "btn_per_req_row", cost=prices["per request"]),
                    callback_data="adm_pr:edit:per request",
                )
            ]
        )
    for key in db.sorted_plan_keys(prices):
        rows.append(
            [
                InlineKeyboardButton(
                    f"✏️ {key}: {prices[key]}",
                    callback_data=f"adm_pr:edit:{key}",
                ),
                InlineKeyboardButton(
                    i18n.t(lang, "btn_remove"),
                    callback_data=f"adm_pr:del_ask:{key}",
                ),
            ]
        )
    rows.append(
        [
            InlineKeyboardButton(i18n.t(lang, "btn_add_plan"), callback_data="adm_pr:add"),
            InlineKeyboardButton(i18n.t(lang, "btn_payment_info"), callback_data="adm:payment"),
        ]
    )
    rows.append([InlineKeyboardButton(i18n.t(lang, "btn_back_admin"), callback_data="adm:home")])
    return InlineKeyboardMarkup(rows)


def admin_plan_delete_confirm_keyboard(plan_key: str, lang: str = "en") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(i18n.t(lang, "btn_confirm_remove"), callback_data=f"adm_pr:del_ok:{plan_key}"),
                InlineKeyboardButton(i18n.t(lang, "btn_cancel"), callback_data="adm:prices"),
            ]
        ]
    )


def broadcast_confirm_keyboard(lang: str = "en") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(i18n.t(lang, "btn_send_broadcast"), callback_data="adm_bc:send"),
                InlineKeyboardButton(i18n.t(lang, "btn_cancel"), callback_data="adm:home"),
            ]
        ]
    )
