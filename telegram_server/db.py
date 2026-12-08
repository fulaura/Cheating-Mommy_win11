from __future__ import annotations

import hashlib
import math
import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

DEFAULT_PRICES: dict[str, int] = {
    "per request": 15,
    "24h": 800,
    "48h": 1300,
    "trimester": 5500,
}

DEFAULT_STARS_CONFIG: dict[str, Any] = {
    "enabled": True,
    "kzt_per_star": 5.5,
    "min_kzt": 100,
    "notify_admins": True,
    "plan_star_overrides": {},
}

DEFAULT_PAYMENT_INSTRUCTIONS = (
    "Contact an admin or send a payment receipt photo after choosing your top-up amount."
)

COLLECTION_KEYS = "access_keys"
COLLECTION_USERS = "user_list"
COLLECTION_CONFIG = "config"
COLLECTION_PROMOS = "promo_codes"
COLLECTION_REDEEMS = "promo_redemptions"
COLLECTION_TOPUPS = "pending_topups"
COLLECTION_DEVICE_RESETS = "pending_device_resets"
COLLECTION_STAR_PAYMENTS = "star_payments"
COLLECTION_SESSIONS = "bot_sessions"
COLLECTION_SUPPORT_LINKS = "support_links"

SESSION_TTL_MINUTES = 30
DEVICE_RESET_COOLDOWN_HOURS = 24
PLAN_ALIASES = {"24": "24h", "48": "48h", "trim": "trimester"}

_DB_CLIENT: Any = None


class BotDbError(Exception):
    """Domain error carrying a short machine code and user-friendly message."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def get_db(db_override: Any = None) -> Any:
    """Returns the lazy-initialized Firestore client for `FIRESTORE_DB`."""
    global _DB_CLIENT
    if db_override is not None:
        return db_override
    if _DB_CLIENT is None:
        from google.cloud import firestore  # type: ignore[import-not-found]

        db_name = os.getenv("FIRESTORE_DB", "user-access-keys").strip() or "user-access-keys"
        _DB_CLIENT = firestore.Client(database=db_name)
    return _DB_CLIENT


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_utc(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    if not isinstance(value, datetime):
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def hash_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def canonical_plan_key(plan_key: str) -> str:
    return PLAN_ALIASES.get(plan_key.strip().lower(), plan_key.strip().lower())


def parse_plan_delta(plan_key: str) -> timedelta | None:
    canonical = canonical_plan_key(plan_key)
    if canonical == "trimester":
        return timedelta(weeks=10)
    match = re.fullmatch(r"(\d+)(mo|[hdwm])", canonical)
    if not match:
        return None
    val = int(match.group(1))
    unit = match.group(2)
    if val <= 0:
        return None
    if unit == "h":
        return timedelta(hours=val)
    if unit == "d":
        return timedelta(days=val)
    if unit == "w":
        return timedelta(weeks=val)
    return timedelta(days=30 * val)


def sorted_plan_keys(prices: dict[str, int]) -> list[str]:
    """Returns configured unlimited plan keys ordered by ascending duration."""
    plans = [k for k in prices.keys() if k != "per request"]
    return sorted(
        plans,
        key=lambda k: (
            (parse_plan_delta(k) or timedelta(days=99999)).total_seconds(),
            k,
        ),
    )


def _run_txn(db_client: Any, fn: Callable[[Any], Any]) -> Any:
    if hasattr(db_client, "_run_mock_transaction"):
        return db_client._run_mock_transaction(fn)
    from google.cloud import firestore  # type: ignore[import-not-found]

    @firestore.transactional
    def _wrapped(txn: Any) -> Any:
        return fn(txn)

    return _wrapped(db_client.transaction())


def normalize_ui_mode(mode: str | None) -> str:
    val = str(mode or "").strip().lower()
    if val in ("buttons", "button", "classic"):
        return "buttons"
    return "app"


def _format_user_view(tg_user_id: str, user_data: dict[str, Any], key_data: dict[str, Any]) -> dict[str, Any]:
    now = _now()
    until = _ensure_utc(key_data.get("unlimited_until"))
    is_unl = bool(until and until > now)
    return {
        "tg_user_id": tg_user_id,
        "tg_username": user_data.get("tg_username") or key_data.get("tg_username") or "",
        "lang": str(user_data.get("lang") or "en").lower(),
        "ui_mode": normalize_ui_mode(user_data.get("ui_mode")),
        "access_key": key_data.get("rk", ""),
        "key_hash": user_data.get("key_hash", ""),
        "balance": int(key_data.get("balance", 0) or 0),
        "enabled": bool(key_data.get("enabled", True)),
        "device_id": str(key_data.get("device_id") or ""),
        "device_reset_at": _ensure_utc(key_data.get("device_reset_at")),
        "unlimited_until": until,
        "is_unlimited": is_unl,
        "created_at": _ensure_utc(key_data.get("created_at")),
    }


def register_user(
    tg_user_id: int | str,
    tg_username: str,
    default_balance: int = 50,
    note: str = "",
    lang: str = "en",
    db_client: Any = None,
) -> dict[str, Any]:
    """Registers a Telegram user atomically, or raises `already_registered`."""
    db = get_db(db_client)
    uid = str(tg_user_id)
    user_ref = db.collection(COLLECTION_USERS).document(uid)
    clean_lang = "ru" if str(lang).strip().lower().startswith("ru") else "en"

    def _op(txn: Any) -> dict[str, Any]:
        snap = user_ref.get(transaction=txn)
        if snap.exists:
            raise BotDbError("already_registered", "You are already registered.")

        raw_key = secrets.token_urlsafe(32)
        doc_id = hash_key(raw_key)
        now = _now()

        key_ref = db.collection(COLLECTION_KEYS).document(doc_id)
        txn.set(
            key_ref,
            {
                "enabled": True,
                "balance": int(default_balance),
                "note": note,
                "tg_username": tg_username,
                "user_id": uid,
                "created_at": now,
                "updated_at": now,
                "rk": raw_key,
            },
        )
        txn.set(
            user_ref,
            {
                "tg_user_id": uid,
                "tg_username": tg_username,
                "lang": clean_lang,
                "ui_mode": "app",
                "key_hash": doc_id,
                "created_at": now,
                "updated_at": now,
            },
        )
        return {
            "tg_user_id": uid,
            "tg_username": tg_username,
            "lang": clean_lang,
            "ui_mode": "app",
            "access_key": raw_key,
            "key_hash": doc_id,
            "balance": int(default_balance),
            "enabled": True,
            "unlimited_until": None,
            "is_unlimited": False,
        }

    return _run_txn(db, _op)


def get_user_lang(
    tg_user_id: int | str,
    fallback: str = "en",
    db_client: Any = None,
) -> str:
    """Returns persisted language (`en` or `ru`) from `user_list`, falling back if unset."""
    db = get_db(db_client)
    snap = db.collection(COLLECTION_USERS).document(str(tg_user_id)).get()
    if snap.exists:
        raw = str((snap.to_dict() or {}).get("lang") or "").strip().lower()
        if raw in ("en", "ru"):
            return raw
    return "ru" if str(fallback).strip().lower().startswith("ru") else "en"


def set_user_lang(
    tg_user_id: int | str,
    lang: str,
    db_client: Any = None,
) -> str:
    """Persists language preference on an existing `user_list` document."""
    clean_lang = "ru" if str(lang).strip().lower().startswith("ru") else "en"
    db = get_db(db_client)
    ref = db.collection(COLLECTION_USERS).document(str(tg_user_id))
    if ref.get().exists:
        ref.update({"lang": clean_lang, "updated_at": _now()})
    return clean_lang


def get_user_ui_mode(
    tg_user_id: int | str,
    default: str = "app",
    db_client: Any = None,
) -> str:
    """Returns persisted UI mode (`app` or `buttons`) from `user_list`, falling back if unset."""
    db = get_db(db_client)
    snap = db.collection(COLLECTION_USERS).document(str(tg_user_id)).get()
    if snap.exists:
        raw = (snap.to_dict() or {}).get("ui_mode")
        if raw is not None and str(raw).strip():
            return normalize_ui_mode(str(raw))
    return normalize_ui_mode(default)


def set_user_ui_mode(
    tg_user_id: int | str,
    ui_mode: str,
    db_client: Any = None,
) -> str:
    """Persists UI mode (`app` or `buttons`) on an existing `user_list` document."""
    clean_mode = normalize_ui_mode(ui_mode)
    db = get_db(db_client)
    ref = db.collection(COLLECTION_USERS).document(str(tg_user_id))
    if ref.get().exists:
        ref.update({"ui_mode": clean_mode, "updated_at": _now()})
    return clean_mode


def get_user_summary(tg_user_id: int | str, db_client: Any = None) -> dict[str, Any] | None:
    """Returns merged `user_list` + `access_keys` status for a Telegram user, or None."""
    db = get_db(db_client)
    uid = str(tg_user_id)
    user_snap = db.collection(COLLECTION_USERS).document(uid).get()
    if not user_snap.exists:
        return None
    user_data = user_snap.to_dict() or {}
    key_hash = user_data.get("key_hash")
    if not key_hash:
        return None
    key_snap = db.collection(COLLECTION_KEYS).document(key_hash).get()
    if not key_snap.exists:
        return None
    key_data = key_snap.to_dict() or {}
    return _format_user_view(uid, user_data, key_data)


def rotate_user_key(tg_user_id: int | str, tg_username: str | None = None, db_client: Any = None) -> dict[str, Any]:
    """Atomically creates a new key, disables the old key, and updates `user_list.key_hash`."""
    db = get_db(db_client)
    uid = str(tg_user_id)
    user_ref = db.collection(COLLECTION_USERS).document(uid)

    def _op(txn: Any) -> dict[str, Any]:
        u_snap = user_ref.get(transaction=txn)
        if not u_snap.exists:
            raise BotDbError("not_registered", "Please run /start first to register.")
        u_data = u_snap.to_dict() or {}
        old_hash = u_data.get("key_hash")
        if not old_hash:
            raise BotDbError("key_not_found", "Access key record is missing.")

        old_ref = db.collection(COLLECTION_KEYS).document(old_hash)
        old_snap = old_ref.get(transaction=txn)
        if not old_snap.exists:
            raise BotDbError("key_not_found", "Access key record is missing.")
        old_data = old_snap.to_dict() or {}

        new_key = secrets.token_urlsafe(32)
        new_hash = hash_key(new_key)
        now = _now()
        eff_username = tg_username if tg_username is not None else u_data.get("tg_username", "")

        new_doc = {
            **old_data,
            "rk": new_key,
            "tg_username": eff_username,
            "rotated_from": old_hash,
            "created_at": old_data.get("created_at") or now,
            "updated_at": now,
        }
        new_ref = db.collection(COLLECTION_KEYS).document(new_hash)
        txn.set(new_ref, new_doc)
        txn.update(old_ref, {"enabled": False, "rotated_at": now, "updated_at": now})
        txn.update(user_ref, {"key_hash": new_hash, "tg_username": eff_username, "updated_at": now})
        return {
            "access_key": new_key,
            "balance": int(old_data.get("balance", 0) or 0),
            "enabled": bool(old_data.get("enabled", True)),
        }

    return _run_txn(db, _op)


def get_prices(db_client: Any = None) -> dict[str, int]:
    """Reads `config/prices`, falling back to defaults for missing keys."""
    db = get_db(db_client)
    snap = db.collection(COLLECTION_CONFIG).document("prices").get()
    if not snap.exists:
        return dict(DEFAULT_PRICES)
    raw = snap.to_dict() or {}
    out: dict[str, int] = {}
    for k, v in raw.items():
        try:
            out[str(k)] = int(v)
        except (TypeError, ValueError):
            continue
    return out or dict(DEFAULT_PRICES)


def set_price(price_key: str, value: int, db_client: Any = None) -> dict[str, int]:
    """Updates a single price entry in `config/prices` and returns the full map."""
    return add_or_update_plan(price_key, value, db_client=db_client)


def add_or_update_plan(plan_key: str, price: int, db_client: Any = None) -> dict[str, int]:
    """Adds or updates `per request` or a duration plan (`12h`, `7d`, `2w`, `1m`, `trimester`)."""
    if price < 0:
        raise BotDbError("invalid_amount", "Price cannot be negative.")
    raw_clean = plan_key.strip().lower()
    if raw_clean == "per request":
        target_key = "per request"
    else:
        target_key = canonical_plan_key(raw_clean)
        if parse_plan_delta(target_key) is None:
            raise BotDbError(
                "invalid_plan_key",
                "Invalid plan duration. Use formats like 12h, 24h, 7d, 2w, 1m, or trimester.",
            )
    db = get_db(db_client)
    ref = db.collection(COLLECTION_CONFIG).document("prices")
    current = get_prices(db)
    current[target_key] = int(price)
    ref.set(current)
    return current


def delete_plan(plan_key: str, db_client: Any = None) -> dict[str, int]:
    """Removes a plan from `config/prices` (protects `per request`)."""
    raw_clean = plan_key.strip().lower()
    if raw_clean == "per request":
        raise BotDbError("protected_key", "'per request' cannot be removed (you can set it to 0 or edit it).")
    target_key = canonical_plan_key(raw_clean)
    db = get_db(db_client)
    ref = db.collection(COLLECTION_CONFIG).document("prices")
    current = get_prices(db)
    if target_key not in current:
        raise BotDbError("unknown_plan", f"Plan '{plan_key}' does not exist.")
    current.pop(target_key, None)
    ref.set(current)
    return current


def get_payment_instructions(db_client: Any = None) -> str:
    db = get_db(db_client)
    snap = db.collection(COLLECTION_CONFIG).document("payment").get()
    if not snap.exists:
        return DEFAULT_PAYMENT_INSTRUCTIONS
    text = str((snap.to_dict() or {}).get("instructions", "")).strip()
    return text or DEFAULT_PAYMENT_INSTRUCTIONS


def set_payment_instructions(instructions: str, db_client: Any = None) -> str:
    db = get_db(db_client)
    cleaned = instructions.strip()
    if not cleaned:
        raise BotDbError("invalid_input", "Payment instructions cannot be empty.")
    db.collection(COLLECTION_CONFIG).document("payment").set(
        {"instructions": cleaned, "updated_at": _now()}
    )
    return cleaned


def buy_unlimited_plan(tg_user_id: int | str, plan_key: str, db_client: Any = None) -> dict[str, Any]:
    """Purchases an unlimited plan transactionally, stacking onto active unlimited time."""
    db = get_db(db_client)
    uid = str(tg_user_id)
    canonical = canonical_plan_key(plan_key)
    delta = parse_plan_delta(canonical)
    if delta is None:
        raise BotDbError("unknown_plan", f"Unknown plan '{plan_key}'.")

    user_ref = db.collection(COLLECTION_USERS).document(uid)
    prices_ref = db.collection(COLLECTION_CONFIG).document("prices")

    def _op(txn: Any) -> dict[str, Any]:
        u_snap = user_ref.get(transaction=txn)
        if not u_snap.exists:
            raise BotDbError("not_registered", "Please run /start first to register.")
        key_hash = (u_snap.to_dict() or {}).get("key_hash")
        if not key_hash:
            raise BotDbError("key_not_found", "Access key not found.")

        p_snap = prices_ref.get(transaction=txn)
        prices = dict(DEFAULT_PRICES)
        if p_snap.exists:
            for k, v in (p_snap.to_dict() or {}).items():
                try:
                    prices[str(k)] = int(v)
                except (TypeError, ValueError):
                    pass
        if canonical not in prices:
            raise BotDbError("unknown_plan", f"Plan '{canonical}' is not configured.")
        price = int(prices[canonical])

        key_ref = db.collection(COLLECTION_KEYS).document(key_hash)
        k_snap = key_ref.get(transaction=txn)
        if not k_snap.exists:
            raise BotDbError("key_not_found", "Access key not found.")
        k_data = k_snap.to_dict() or {}
        if not k_data.get("enabled", True):
            raise BotDbError("disabled", "Your key is disabled. Contact support.")

        balance = int(k_data.get("balance", 0) or 0)
        if balance < price:
            raise BotDbError(
                "insufficient_balance",
                f"Insufficient balance (need {price}, have {balance}).",
            )

        now = _now()
        current_until = _ensure_utc(k_data.get("unlimited_until"))
        base = current_until if (current_until and current_until > now) else now
        new_until = base + delta
        new_balance = balance - price

        txn.update(
            key_ref,
            {
                "balance": new_balance,
                "unlimited_until": new_until,
                "updated_at": now,
            },
        )
        return {
            "plan_key": canonical,
            "price": price,
            "balance": new_balance,
            "unlimited_until": new_until,
            "extended": bool(current_until and current_until > now),
        }

    return _run_txn(db, _op)


def create_pending_topup(
    *,
    chat_id: int,
    tg_user_id: int | str,
    tg_username: str,
    access_key: str,
    amount: int,
    note: str = "",
    photo_file_id: str = "",
    db_client: Any = None,
) -> dict[str, Any]:
    if amount <= 0:
        raise BotDbError("invalid_amount", "Amount must be a positive integer.")
    db = get_db(db_client)
    uid = str(tg_user_id)
    req_id = f"TP-{secrets.token_hex(4).upper()}"
    now = _now()
    doc = {
        "id": req_id,
        "status": "pending",
        "chat_id": int(chat_id),
        "tg_user_id": uid,
        "tg_username": tg_username or "",
        "access_key": access_key,
        "key_hash": hash_key(access_key) if access_key else "",
        "amount": int(amount),
        "note": note,
        "photo_file_id": photo_file_id,
        "created_at": now,
    }
    db.collection(COLLECTION_TOPUPS).document(req_id).set(doc)
    return doc


def get_pending_topup(req_id: str, db_client: Any = None) -> dict[str, Any] | None:
    db = get_db(db_client)
    snap = db.collection(COLLECTION_TOPUPS).document(req_id).get()
    if not snap.exists:
        return None
    data = snap.to_dict() or {}
    data.setdefault("id", snap.id)
    return data


def list_pending_topups(limit: int = 20, db_client: Any = None) -> list[dict[str, Any]]:
    db = get_db(db_client)
    items: list[dict[str, Any]] = []
    for snap in db.collection(COLLECTION_TOPUPS).stream():
        data = snap.to_dict() or {}
        if data.get("status") == "pending":
            data.setdefault("id", snap.id)
            items.append(data)
    items.sort(key=lambda d: _ensure_utc(d.get("created_at")) or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
    return items[:limit]


def resolve_pending_topup(
    req_id: str,
    *,
    approve: bool,
    admin_id: int | str,
    db_client: Any = None,
) -> dict[str, Any]:
    """Atomically approves or rejects a pending top-up request (prevents double-approval)."""
    db = get_db(db_client)
    topup_ref = db.collection(COLLECTION_TOPUPS).document(req_id)

    def _op(txn: Any) -> dict[str, Any]:
        t_snap = topup_ref.get(transaction=txn)
        if not t_snap.exists:
            raise BotDbError("topup_not_found", f"Top-up request '{req_id}' was not found.")
        t_data = t_snap.to_dict() or {}
        if t_data.get("status") != "pending":
            raise BotDbError("already_resolved", f"Request {req_id} was already {t_data.get('status')}.")

        now = _now()
        if not approve:
            txn.update(
                topup_ref,
                {
                    "status": "rejected",
                    "resolved_at": now,
                    "resolved_by": str(admin_id),
                },
            )
            return {**t_data, "id": req_id, "status": "rejected", "new_balance": None}

        amount = int(t_data.get("amount", 0) or 0)
        key_hash = t_data.get("key_hash") or (hash_key(t_data["access_key"]) if t_data.get("access_key") else "")
        key_ref = db.collection(COLLECTION_KEYS).document(key_hash)
        k_snap = key_ref.get(transaction=txn)
        if not k_snap.exists and t_data.get("tg_user_id"):
            u_snap = db.collection(COLLECTION_USERS).document(str(t_data["tg_user_id"])).get(transaction=txn)
            if u_snap.exists:
                latest_hash = (u_snap.to_dict() or {}).get("key_hash", "")
                if latest_hash:
                    key_ref = db.collection(COLLECTION_KEYS).document(latest_hash)
                    k_snap = key_ref.get(transaction=txn)
        if not k_snap.exists:
            raise BotDbError("key_not_found", "Target access key was not found.")

        k_data = k_snap.to_dict() or {}
        new_bal = int(k_data.get("balance", 0) or 0) + amount
        txn.update(key_ref, {"balance": new_bal, "updated_at": now})
        txn.update(
            topup_ref,
            {
                "status": "approved",
                "resolved_at": now,
                "resolved_by": str(admin_id),
            },
        )
        return {**t_data, "id": req_id, "status": "approved", "new_balance": new_bal}

    return _run_txn(db, _op)


def find_pending_topup_by_key_amount(
    access_key: str,
    amount: int,
    db_client: Any = None,
) -> dict[str, Any] | None:
    """Compatibility helper for `/topup_control <key> <amount> <true|false>`."""
    for item in list_pending_topups(limit=50, db_client=db_client):
        if item.get("access_key") == access_key and int(item.get("amount", 0) or 0) == int(amount):
            return item
    return None


def redeem_promo(
    tg_user_id: int | str,
    tg_username: str,
    promo_code: str,
    db_client: Any = None,
) -> dict[str, Any]:
    """Transactionally validates and redeems a promo code once per user."""
    code = promo_code.strip().upper()
    if not code:
        raise BotDbError("invalid_promo", "Promo code cannot be empty.")

    db = get_db(db_client)
    uid = str(tg_user_id)
    user_ref = db.collection(COLLECTION_USERS).document(uid)
    promo_ref = db.collection(COLLECTION_PROMOS).document(code)
    redeem_ref = db.collection(COLLECTION_REDEEMS).document(f"{uid}_{code}")

    def _op(txn: Any) -> dict[str, Any]:
        u_snap = user_ref.get(transaction=txn)
        if not u_snap.exists:
            raise BotDbError("not_registered", "You are not registered yet. Use /start first.")
        key_hash = (u_snap.to_dict() or {}).get("key_hash")
        if not key_hash:
            raise BotDbError("key_not_found", "Access key record missing.")

        p_snap = promo_ref.get(transaction=txn)
        if not p_snap.exists:
            raise BotDbError("invalid_promo", "Invalid promo code.")
        p_data = p_snap.to_dict() or {}

        if not p_data.get("enabled", True):
            raise BotDbError("promo_disabled", "This promo code is disabled.")

        now = _now()
        exp = _ensure_utc(p_data.get("expires_at"))
        if exp and exp < now:
            raise BotDbError("promo_expired", "This promo code has expired.")

        max_uses = int(p_data.get("max_uses", 0) or 0)
        uses = int(p_data.get("uses", 0) or 0)
        if max_uses > 0 and uses >= max_uses:
            raise BotDbError("promo_exhausted", "This promo code has reached its max uses.")

        amount = int(p_data.get("amount", 0) or 0)
        if amount <= 0:
            raise BotDbError("invalid_promo", "Promo code has an invalid bonus amount.")

        r_snap = redeem_ref.get(transaction=txn)
        if r_snap.exists:
            raise BotDbError("promo_already_used", "You already redeemed this promo code.")

        key_ref = db.collection(COLLECTION_KEYS).document(key_hash)
        k_snap = key_ref.get(transaction=txn)
        if not k_snap.exists:
            raise BotDbError("key_not_found", "Access key record missing.")
        k_data = k_snap.to_dict() or {}
        new_balance = int(k_data.get("balance", 0) or 0) + amount

        txn.update(
            key_ref,
            {
                "balance": new_balance,
                "updated_at": now,
                "last_promo_code": code,
                "last_promo_bonus": amount,
            },
        )
        txn.set(
            redeem_ref,
            {
                "tg_user_id": uid,
                "tg_username": tg_username,
                "code": code,
                "amount": amount,
                "created_at": now,
            },
        )
        txn.update(promo_ref, {"uses": uses + 1, "updated_at": now})
        return {"promo_code": code, "bonus": amount, "new_balance": new_balance}

    return _run_txn(db, _op)


def generate_promo(
    *,
    amount: int,
    max_uses: int = 0,
    days_valid: int = 0,
    prefix: str = "",
    note: str = "",
    db_client: Any = None,
) -> dict[str, Any]:
    if amount <= 0:
        raise BotDbError("invalid_amount", "Bonus amount must be > 0.")
    if max_uses < 0 or days_valid < 0:
        raise BotDbError("invalid_input", "max_uses and days_valid must be >= 0.")
    clean_prefix = prefix.strip().upper()
    if clean_prefix and not re.fullmatch(r"[A-Z0-9_-]{1,12}", clean_prefix):
        raise BotDbError("invalid_prefix", "Prefix must be 1–12 alphanumeric/_/- characters.")

    db = get_db(db_client)
    now = _now()
    expires_at = (now + timedelta(days=days_valid)) if days_valid > 0 else None

    code = ""
    for _ in range(6):
        raw = re.sub(r"[^A-Z0-9]", "", secrets.token_urlsafe(8).upper())[:8]
        candidate = f"{clean_prefix}{raw}" if clean_prefix else raw
        if not db.collection(COLLECTION_PROMOS).document(candidate).get().exists:
            code = candidate
            break
    if not code:
        raise BotDbError("code_collision", "Failed to generate unique promo code.")

    doc = {
        "code": code,
        "enabled": True,
        "amount": int(amount),
        "max_uses": int(max_uses),
        "uses": 0,
        "expires_at": expires_at,
        "note": note.strip(),
        "created_at": now,
        "updated_at": now,
    }
    db.collection(COLLECTION_PROMOS).document(code).set(doc)
    return doc


def list_promos(limit: int = 15, db_client: Any = None) -> list[dict[str, Any]]:
    db = get_db(db_client)
    items: list[dict[str, Any]] = []
    for snap in db.collection(COLLECTION_PROMOS).stream():
        data = snap.to_dict() or {}
        data.setdefault("code", snap.id)
        items.append(data)
    items.sort(key=lambda d: _ensure_utc(d.get("created_at")) or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
    return items[:limit]


def toggle_promo(code: str, db_client: Any = None) -> dict[str, Any]:
    db = get_db(db_client)
    ref = db.collection(COLLECTION_PROMOS).document(code.strip().upper())
    snap = ref.get()
    if not snap.exists:
        raise BotDbError("invalid_promo", "Promo code not found.")
    data = snap.to_dict() or {}
    new_enabled = not bool(data.get("enabled", True))
    ref.update({"enabled": new_enabled, "updated_at": _now()})
    return {**data, "code": ref.id, "enabled": new_enabled}


def lookup_user(query: str, db_client: Any = None) -> dict[str, Any] | None:
    """Finds a user by numeric Telegram ID, @username, or raw access key."""
    q = query.strip()
    if not q:
        return None
    db = get_db(db_client)

    # 1. Numeric Telegram ID
    if q.isdigit():
        summary = get_user_summary(q, db)
        if summary:
            return summary

    # 2. Raw access key -> SHA-256 doc lookup
    key_snap = db.collection(COLLECTION_KEYS).document(hash_key(q)).get()
    if key_snap.exists:
        k_data = key_snap.to_dict() or {}
        uid = str(k_data.get("user_id") or "")
        if uid:
            summary = get_user_summary(uid, db)
            if summary:
                return summary
        return _format_user_view(uid or "unknown", {"tg_username": k_data.get("tg_username", ""), "key_hash": key_snap.id}, k_data)

    # 3. @username match across user_list
    uname_target = q.lstrip("@").lower()
    for snap in db.collection(COLLECTION_USERS).stream():
        u_data = snap.to_dict() or {}
        if str(u_data.get("tg_username", "")).lstrip("@").lower() == uname_target:
            return get_user_summary(snap.id, db)

    return None


def admin_adjust_balance(tg_user_id: int | str, delta: int, db_client: Any = None) -> dict[str, Any]:
    db = get_db(db_client)
    uid = str(tg_user_id)
    user_ref = db.collection(COLLECTION_USERS).document(uid)

    def _op(txn: Any) -> dict[str, Any]:
        u_snap = user_ref.get(transaction=txn)
        if not u_snap.exists:
            raise BotDbError("not_registered", "User not found.")
        key_hash = (u_snap.to_dict() or {}).get("key_hash", "")
        key_ref = db.collection(COLLECTION_KEYS).document(key_hash)
        k_snap = key_ref.get(transaction=txn)
        if not k_snap.exists:
            raise BotDbError("key_not_found", "Key not found.")
        k_data = k_snap.to_dict() or {}
        old_bal = int(k_data.get("balance", 0) or 0)
        new_bal = max(0, old_bal + int(delta))
        txn.update(key_ref, {"balance": new_bal, "updated_at": _now()})
        return {"tg_user_id": uid, "old_balance": old_bal, "balance": new_bal}

    return _run_txn(db, _op)


def admin_toggle_user(
    tg_user_id: int | str | None = None,
    *,
    access_key: str | None = None,
    enabled: bool | None = None,
    db_client: Any = None,
) -> dict[str, Any]:
    """Toggles or explicitly sets `enabled` on a user's key (by Telegram ID or raw access key)."""
    db = get_db(db_client)
    key_ref = None
    if access_key:
        key_ref = db.collection(COLLECTION_KEYS).document(hash_key(access_key))
    elif tg_user_id is not None:
        u_snap = db.collection(COLLECTION_USERS).document(str(tg_user_id)).get()
        if not u_snap.exists:
            raise BotDbError("not_registered", "User not found.")
        key_hash = (u_snap.to_dict() or {}).get("key_hash", "")
        key_ref = db.collection(COLLECTION_KEYS).document(key_hash)
    else:
        raise BotDbError("invalid_input", "Missing user id or access key.")

    snap = key_ref.get()
    if not snap.exists:
        raise BotDbError("key_not_found", "Access key not found.")
    data = snap.to_dict() or {}
    target_state = (not bool(data.get("enabled", True))) if enabled is None else bool(enabled)
    key_ref.update({"enabled": target_state, "updated_at": _now()})
    return {"enabled": target_state, "user_id": data.get("user_id", "")}


def admin_grant_unlimited(tg_user_id: int | str, plan_key: str, db_client: Any = None) -> dict[str, Any]:
    db = get_db(db_client)
    uid = str(tg_user_id)
    canonical = canonical_plan_key(plan_key)
    delta = parse_plan_delta(canonical)
    if delta is None:
        raise BotDbError("unknown_plan", f"Invalid plan '{plan_key}'.")

    user_ref = db.collection(COLLECTION_USERS).document(uid)

    def _op(txn: Any) -> dict[str, Any]:
        u_snap = user_ref.get(transaction=txn)
        if not u_snap.exists:
            raise BotDbError("not_registered", "User not found.")
        key_hash = (u_snap.to_dict() or {}).get("key_hash", "")
        key_ref = db.collection(COLLECTION_KEYS).document(key_hash)
        k_snap = key_ref.get(transaction=txn)
        if not k_snap.exists:
            raise BotDbError("key_not_found", "Key not found.")
        k_data = k_snap.to_dict() or {}
        now = _now()
        current_until = _ensure_utc(k_data.get("unlimited_until"))
        base = current_until if (current_until and current_until > now) else now
        new_until = base + delta
        txn.update(
            key_ref,
            {"unlimited_until": new_until, "updated_at": now},
        )
        return {"tg_user_id": uid, "plan_key": canonical, "unlimited_until": new_until}

    return _run_txn(db, _op)


def reset_user_device(
    tg_user_id: int | str,
    *,
    admin_override: bool = False,
    cooldown_hours: int = DEVICE_RESET_COOLDOWN_HOURS,
    db_client: Any = None,
) -> dict[str, Any]:
    """Unbinds the saved hardware device ID from a user's access key."""
    db = get_db(db_client)
    uid = str(tg_user_id)
    user_ref = db.collection(COLLECTION_USERS).document(uid)

    def _op(txn: Any) -> dict[str, Any]:
        u_snap = user_ref.get(transaction=txn)
        if not u_snap.exists:
            raise BotDbError("not_registered", "Please run /start first to register.")
        key_hash = (u_snap.to_dict() or {}).get("key_hash", "")
        if not key_hash:
            raise BotDbError("key_not_found", "Access key record is missing.")

        key_ref = db.collection(COLLECTION_KEYS).document(key_hash)
        k_snap = key_ref.get(transaction=txn)
        if not k_snap.exists:
            raise BotDbError("key_not_found", "Access key record is missing.")
        k_data = k_snap.to_dict() or {}
        prev_device_id = str(k_data.get("device_id") or "")
        now = _now()

        if not admin_override and cooldown_hours > 0:
            last_reset = _ensure_utc(k_data.get("device_reset_at"))
            if last_reset is not None and (now - last_reset) < timedelta(hours=cooldown_hours):
                raise BotDbError(
                    "device_reset_cooldown",
                    f"Device reset can only be used once every {cooldown_hours}h.",
                )

        updates: dict[str, Any] = {
            "device_id": "",
            "device_bound_at": None,
            "updated_at": now,
        }
        if not admin_override:
            updates["device_reset_at"] = now

        txn.update(key_ref, updates)
        return {
            "tg_user_id": uid,
            "previous_device_id": prev_device_id,
        }

    return _run_txn(db, _op)


def get_stats(db_client: Any = None) -> dict[str, int]:
    db = get_db(db_client)
    now = _now()
    users_count = 0
    for _ in db.collection(COLLECTION_USERS).stream():
        users_count += 1

    active_keys = 0
    active_unlimited = 0
    for snap in db.collection(COLLECTION_KEYS).stream():
        d = snap.to_dict() or {}
        if d.get("enabled", True):
            active_keys += 1
        until = _ensure_utc(d.get("unlimited_until"))
        if until and until > now and d.get("enabled", True):
            active_unlimited += 1

    pending_count = len(list_pending_topups(limit=200, db_client=db))
    return {
        "total_users": users_count,
        "active_keys": active_keys,
        "active_unlimited": active_unlimited,
        "pending_topups": pending_count,
    }


def list_all_user_ids(db_client: Any = None) -> list[int]:
    db = get_db(db_client)
    ids: list[int] = []
    for snap in db.collection(COLLECTION_USERS).stream():
        if snap.id.isdigit():
            ids.append(int(snap.id))
    return ids


def set_session(
    tg_user_id: int | str,
    state: str,
    data: dict[str, Any] | None = None,
    db_client: Any = None,
) -> None:
    db = get_db(db_client)
    now = _now()
    db.collection(COLLECTION_SESSIONS).document(str(tg_user_id)).set(
        {
            "state": state,
            "data": dict(data or {}),
            "updated_at": now,
            "expires_at": now + timedelta(minutes=SESSION_TTL_MINUTES),
        }
    )


def get_session(tg_user_id: int | str, db_client: Any = None) -> dict[str, Any] | None:
    db = get_db(db_client)
    ref = db.collection(COLLECTION_SESSIONS).document(str(tg_user_id))
    snap = ref.get()
    if not snap.exists:
        return None
    doc = snap.to_dict() or {}
    exp = _ensure_utc(doc.get("expires_at"))
    if exp and exp < _now():
        try:
            ref.delete()
        except Exception:
            pass
        return None
    return doc


def clear_session(tg_user_id: int | str, db_client: Any = None) -> None:
    db = get_db(db_client)
    try:
        db.collection(COLLECTION_SESSIONS).document(str(tg_user_id)).delete()
    except Exception:
        pass


def save_support_link(
    admin_chat_id: int,
    admin_msg_id: int,
    user_chat_id: int,
    user_id: int,
    username: str,
    db_client: Any = None,
) -> None:
    db = get_db(db_client)
    doc_id = f"{admin_chat_id}_{admin_msg_id}"
    db.collection(COLLECTION_SUPPORT_LINKS).document(doc_id).set(
        {
            "admin_chat_id": int(admin_chat_id),
            "admin_msg_id": int(admin_msg_id),
            "user_chat_id": int(user_chat_id),
            "user_id": int(user_id),
            "username": username or "",
            "created_at": _now(),
        }
    )


def get_support_link(admin_chat_id: int, admin_msg_id: int, db_client: Any = None) -> dict[str, Any] | None:
    db = get_db(db_client)
    snap = db.collection(COLLECTION_SUPPORT_LINKS).document(f"{admin_chat_id}_{admin_msg_id}").get()
    if not snap.exists:
        return None
    return snap.to_dict() or None


def _normalize_stars_config(raw: dict[str, Any] | None) -> dict[str, Any]:
    data = dict(raw or {})
    enabled = bool(data.get("enabled", DEFAULT_STARS_CONFIG["enabled"]))
    notify_admins = bool(data.get("notify_admins", DEFAULT_STARS_CONFIG["notify_admins"]))
    try:
        kzt_per_star = round(float(data.get("kzt_per_star", DEFAULT_STARS_CONFIG["kzt_per_star"])), 4)
    except (TypeError, ValueError):
        kzt_per_star = float(DEFAULT_STARS_CONFIG["kzt_per_star"])
    if kzt_per_star <= 0:
        kzt_per_star = float(DEFAULT_STARS_CONFIG["kzt_per_star"])

    try:
        min_kzt = int(data.get("min_kzt", DEFAULT_STARS_CONFIG["min_kzt"]))
    except (TypeError, ValueError):
        min_kzt = int(DEFAULT_STARS_CONFIG["min_kzt"])
    if min_kzt < 1:
        min_kzt = int(DEFAULT_STARS_CONFIG["min_kzt"])

    overrides_raw = data.get("plan_star_overrides")
    overrides: dict[str, int] = {}
    if isinstance(overrides_raw, dict):
        for k, v in overrides_raw.items():
            ck = canonical_plan_key(str(k))
            if not ck or ck == "per request":
                continue
            try:
                iv = int(v)
            except (TypeError, ValueError):
                continue
            if iv > 0:
                overrides[ck] = iv

    return {
        "enabled": enabled,
        "kzt_per_star": kzt_per_star,
        "min_kzt": min_kzt,
        "notify_admins": notify_admins,
        "plan_star_overrides": overrides,
    }


def get_stars_config(db_client: Any = None) -> dict[str, Any]:
    """Returns persisted Telegram Stars pricing and alert settings merged with defaults."""
    db = get_db(db_client)
    snap = db.collection(COLLECTION_CONFIG).document("stars").get()
    if not snap.exists:
        return _normalize_stars_config({})
    return _normalize_stars_config(snap.to_dict() or {})


def update_stars_config(
    *,
    enabled: bool | None = None,
    kzt_per_star: float | None = None,
    min_kzt: int | None = None,
    notify_admins: bool | None = None,
    plan_star_overrides: dict[str, Any] | None = None,
    db_client: Any = None,
) -> dict[str, Any]:
    """Updates Telegram Stars configuration in `config/stars` and returns merged config."""
    db = get_db(db_client)
    cur = get_stars_config(db)

    if enabled is not None:
        cur["enabled"] = bool(enabled)
    if notify_admins is not None:
        cur["notify_admins"] = bool(notify_admins)
    if kzt_per_star is not None:
        try:
            rate = round(float(kzt_per_star), 4)
        except (TypeError, ValueError) as exc:
            raise BotDbError("invalid_input", "kzt_per_star must be a positive number.") from exc
        if rate <= 0:
            raise BotDbError("invalid_input", "kzt_per_star must be > 0.")
        cur["kzt_per_star"] = rate
    if min_kzt is not None:
        try:
            mk = int(min_kzt)
        except (TypeError, ValueError) as exc:
            raise BotDbError("invalid_input", "min_kzt must be an integer >= 1.") from exc
        if mk < 1:
            raise BotDbError("invalid_input", "min_kzt must be >= 1.")
        cur["min_kzt"] = mk
    if plan_star_overrides is not None:
        if not isinstance(plan_star_overrides, dict):
            raise BotDbError("invalid_input", "plan_star_overrides must be a mapping.")
        cleaned: dict[str, int] = {}
        for k, v in plan_star_overrides.items():
            ck = canonical_plan_key(str(k))
            if not ck or ck == "per request":
                continue
            if v is None or str(v).strip() == "":
                continue
            try:
                iv = int(v)
            except (TypeError, ValueError) as exc:
                raise BotDbError("invalid_input", f"Invalid star override for '{k}'.") from exc
            if iv > 0:
                cleaned[ck] = iv
        cur["plan_star_overrides"] = cleaned

    payload = {
        "enabled": cur["enabled"],
        "kzt_per_star": cur["kzt_per_star"],
        "min_kzt": cur["min_kzt"],
        "notify_admins": cur["notify_admins"],
        "plan_star_overrides": cur["plan_star_overrides"],
        "updated_at": _now(),
    }
    db.collection(COLLECTION_CONFIG).document("stars").set(payload)
    return _normalize_stars_config(payload)


def calc_stars_for_kzt(kzt_amount: int, kzt_per_star: float) -> int:
    """Computes integer Telegram Stars required for a given KZT top-up amount."""
    amt = int(kzt_amount)
    rate = float(kzt_per_star)
    if amt <= 0 or rate <= 0:
        raise BotDbError("invalid_amount", "Amount and rate must be positive.")
    return max(1, math.ceil(amt / rate))


def calc_plan_stars(plan_key: str, prices: dict[str, int], stars_cfg: dict[str, Any]) -> int:
    """Returns Star cost for an unlimited plan (explicit override if set, else rate-derived)."""
    canonical = canonical_plan_key(plan_key)
    overrides = stars_cfg.get("plan_star_overrides") or {}
    if canonical in overrides:
        try:
            ov = int(overrides[canonical])
            if ov > 0:
                return ov
        except (TypeError, ValueError):
            pass
    if canonical not in prices:
        raise BotDbError("unknown_plan", f"Plan '{plan_key}' is not configured.")
    price = int(prices[canonical])
    if price <= 0:
        raise BotDbError("invalid_amount", f"Plan '{canonical}' price must be > 0.")
    return calc_stars_for_kzt(price, float(stars_cfg["kzt_per_star"]))


def fulfill_star_topup(
    *,
    tg_user_id: int | str,
    tg_username: str,
    charge_id: str,
    stars_amount: int,
    kzt_amount: int,
    payload: str = "",
    db_client: Any = None,
) -> dict[str, Any]:
    """Atomically credits KZT for a paid Telegram Stars top-up, idempotent by `charge_id`."""
    cid = str(charge_id or "").strip()
    if not cid:
        raise BotDbError("invalid_input", "Missing charge_id.")
    amt = int(kzt_amount)
    stars = int(stars_amount)
    if amt <= 0 or stars <= 0:
        raise BotDbError("invalid_amount", "Top-up amounts must be positive.")

    db = get_db(db_client)
    uid = str(tg_user_id)
    pay_ref = db.collection(COLLECTION_STAR_PAYMENTS).document(cid)
    user_ref = db.collection(COLLECTION_USERS).document(uid)

    def _op(txn: Any) -> dict[str, Any]:
        p_snap = pay_ref.get(transaction=txn)
        if p_snap.exists:
            return {"already_processed": True, "charge_id": cid, **(p_snap.to_dict() or {})}

        u_snap = user_ref.get(transaction=txn)
        if not u_snap.exists:
            raise BotDbError("not_registered", "Please run /start first to register.")
        key_hash = (u_snap.to_dict() or {}).get("key_hash", "")
        if not key_hash:
            raise BotDbError("key_not_found", "Access key record is missing.")

        key_ref = db.collection(COLLECTION_KEYS).document(key_hash)
        k_snap = key_ref.get(transaction=txn)
        if not k_snap.exists:
            raise BotDbError("key_not_found", "Access key record is missing.")

        k_data = k_snap.to_dict() or {}
        new_bal = int(k_data.get("balance", 0) or 0) + amt
        now = _now()

        txn.update(key_ref, {"balance": new_bal, "updated_at": now})
        rec = {
            "charge_id": cid,
            "kind": "topup",
            "status": "paid",
            "tg_user_id": uid,
            "tg_username": tg_username or "",
            "stars_amount": stars,
            "kzt_amount": amt,
            "payload": payload,
            "created_at": now,
        }
        txn.set(pay_ref, rec)
        return {"already_processed": False, "new_balance": new_bal, **rec}

    return _run_txn(db, _op)


def fulfill_star_plan(
    *,
    tg_user_id: int | str,
    tg_username: str,
    charge_id: str,
    stars_amount: int,
    plan_key: str,
    payload: str = "",
    db_client: Any = None,
) -> dict[str, Any]:
    """Atomically activates/extends an unlimited pass paid with Telegram Stars, idempotent by `charge_id`."""
    cid = str(charge_id or "").strip()
    if not cid:
        raise BotDbError("invalid_input", "Missing charge_id.")
    stars = int(stars_amount)
    if stars <= 0:
        raise BotDbError("invalid_amount", "Stars amount must be positive.")

    canonical = canonical_plan_key(plan_key)
    delta = parse_plan_delta(canonical)
    if delta is None:
        raise BotDbError("unknown_plan", f"Unknown plan '{plan_key}'.")

    db = get_db(db_client)
    uid = str(tg_user_id)
    pay_ref = db.collection(COLLECTION_STAR_PAYMENTS).document(cid)
    user_ref = db.collection(COLLECTION_USERS).document(uid)

    def _op(txn: Any) -> dict[str, Any]:
        p_snap = pay_ref.get(transaction=txn)
        if p_snap.exists:
            return {"already_processed": True, "charge_id": cid, **(p_snap.to_dict() or {})}

        u_snap = user_ref.get(transaction=txn)
        if not u_snap.exists:
            raise BotDbError("not_registered", "Please run /start first to register.")
        key_hash = (u_snap.to_dict() or {}).get("key_hash", "")
        if not key_hash:
            raise BotDbError("key_not_found", "Access key record is missing.")

        key_ref = db.collection(COLLECTION_KEYS).document(key_hash)
        k_snap = key_ref.get(transaction=txn)
        if not k_snap.exists:
            raise BotDbError("key_not_found", "Access key record is missing.")

        k_data = k_snap.to_dict() or {}
        now = _now()
        current_until = _ensure_utc(k_data.get("unlimited_until"))
        extended = bool(current_until and current_until > now)
        base = current_until if extended else now
        new_until = base + delta
        cur_bal = int(k_data.get("balance", 0) or 0)

        txn.update(key_ref, {"unlimited_until": new_until, "updated_at": now})
        rec = {
            "charge_id": cid,
            "kind": "plan",
            "plan_key": canonical,
            "status": "paid",
            "tg_user_id": uid,
            "tg_username": tg_username or "",
            "stars_amount": stars,
            "kzt_amount": 0,
            "unlimited_until": new_until,
            "payload": payload,
            "created_at": now,
        }
        txn.set(pay_ref, rec)
        return {
            "already_processed": False,
            "extended": extended,
            "balance": cur_bal,
            **rec,
        }

    return _run_txn(db, _op)


def list_recent_star_payments(limit: int = 15, db_client: Any = None) -> list[dict[str, Any]]:
    db = get_db(db_client)
    items: list[dict[str, Any]] = []
    for snap in db.collection(COLLECTION_STAR_PAYMENTS).stream():
        data = snap.to_dict() or {}
        data.setdefault("charge_id", snap.id)
        items.append(data)
    items.sort(
        key=lambda d: _ensure_utc(d.get("created_at")) or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )
    return items[:limit]


def get_star_payment(charge_id: str, db_client: Any = None) -> dict[str, Any] | None:
    db = get_db(db_client)
    cid = str(charge_id or "").strip()
    if not cid:
        return None
    snap = db.collection(COLLECTION_STAR_PAYMENTS).document(cid).get()
    if not snap.exists:
        return None
    data = snap.to_dict() or {}
    data.setdefault("charge_id", snap.id)
    return data


def mark_star_payment_refunded(
    charge_id: str,
    *,
    admin_id: int | str,
    deduct_kzt: bool = True,
    db_client: Any = None,
) -> dict[str, Any]:
    """Marks a paid Star transaction refunded and optionally deducts credited KZT from the user."""
    cid = str(charge_id or "").strip()
    if not cid:
        raise BotDbError("invalid_input", "Missing charge_id.")
    db = get_db(db_client)
    pay_ref = db.collection(COLLECTION_STAR_PAYMENTS).document(cid)

    def _op(txn: Any) -> dict[str, Any]:
        p_snap = pay_ref.get(transaction=txn)
        if not p_snap.exists:
            raise BotDbError("topup_not_found", f"Star payment '{cid}' not found.")
        p_data = p_snap.to_dict() or {}
        if p_data.get("status") != "paid":
            raise BotDbError("already_resolved", f"Star payment '{cid}' already {p_data.get('status')}.")

        uid = str(p_data.get("tg_user_id") or "")
        kind = str(p_data.get("kind") or "")
        kzt_amt = int(p_data.get("kzt_amount", 0) or 0)

        key_ref = None
        k_data: dict[str, Any] = {}
        if deduct_kzt and kind == "topup" and kzt_amt > 0 and uid:
            u_snap = db.collection(COLLECTION_USERS).document(uid).get(transaction=txn)
            if u_snap.exists:
                key_hash = (u_snap.to_dict() or {}).get("key_hash", "")
                if key_hash:
                    cand_ref = db.collection(COLLECTION_KEYS).document(key_hash)
                    k_snap = cand_ref.get(transaction=txn)
                    if k_snap.exists:
                        key_ref = cand_ref
                        k_data = k_snap.to_dict() or {}

        now = _now()
        new_bal: int | None = None
        if key_ref is not None:
            new_bal = max(0, int(k_data.get("balance", 0) or 0) - kzt_amt)
            txn.update(key_ref, {"balance": new_bal, "updated_at": now})

        txn.update(
            pay_ref,
            {
                "status": "refunded",
                "refunded_at": now,
                "refunded_by": str(admin_id),
            },
        )
        return {**p_data, "charge_id": cid, "status": "refunded", "new_balance": new_bal}

    return _run_txn(db, _op)


def create_device_reset_request(
    *,
    chat_id: int,
    tg_user_id: int | str,
    tg_username: str,
    reason: str = "",
    db_client: Any = None,
) -> dict[str, Any]:
    """Creates an admin-reviewed PC unbind request for a bound access key."""
    db = get_db(db_client)
    uid = str(tg_user_id)
    summary = get_user_summary(uid, db)
    if not summary:
        raise BotDbError("not_registered", "Please run /start first to register.")
    device_id = str(summary.get("device_id") or "").strip()
    if not device_id:
        raise BotDbError("no_device_bound", "Your access key is not bound to any PC yet.")

    for snap in db.collection(COLLECTION_DEVICE_RESETS).stream():
        existing = snap.to_dict() or {}
        if str(existing.get("tg_user_id") or "") == uid and existing.get("status") == "pending":
            raise BotDbError(
                "device_reset_pending",
                "You already have a pending PC reset request awaiting admin approval.",
            )

    req_id = f"DR-{secrets.token_hex(4).upper()}"
    now = _now()
    doc = {
        "id": req_id,
        "status": "pending",
        "chat_id": int(chat_id),
        "tg_user_id": uid,
        "tg_username": tg_username or "",
        "device_id": device_id,
        "key_hash": str(summary.get("key_hash") or ""),
        "reason": str(reason or "").strip()[:300],
        "created_at": now,
    }
    db.collection(COLLECTION_DEVICE_RESETS).document(req_id).set(doc)
    return doc


def list_pending_device_resets(limit: int = 20, db_client: Any = None) -> list[dict[str, Any]]:
    db = get_db(db_client)
    items: list[dict[str, Any]] = []
    for snap in db.collection(COLLECTION_DEVICE_RESETS).stream():
        data = snap.to_dict() or {}
        if data.get("status") == "pending":
            data.setdefault("id", snap.id)
            items.append(data)
    items.sort(
        key=lambda d: _ensure_utc(d.get("created_at")) or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )
    return items[:limit]


def resolve_device_reset_request(
    req_id: str,
    *,
    approve: bool,
    admin_id: int | str,
    db_client: Any = None,
) -> dict[str, Any]:
    """Atomically approves (clears bound PC) or rejects a pending PC reset request."""
    db = get_db(db_client)
    req_ref = db.collection(COLLECTION_DEVICE_RESETS).document(req_id)

    def _op(txn: Any) -> dict[str, Any]:
        r_snap = req_ref.get(transaction=txn)
        if not r_snap.exists:
            raise BotDbError("topup_not_found", f"Device reset request '{req_id}' was not found.")
        r_data = r_snap.to_dict() or {}
        if r_data.get("status") != "pending":
            raise BotDbError("already_resolved", f"Request {req_id} was already {r_data.get('status')}.")

        now = _now()
        if not approve:
            txn.update(
                req_ref,
                {
                    "status": "rejected",
                    "resolved_at": now,
                    "resolved_by": str(admin_id),
                },
            )
            return {**r_data, "id": req_id, "status": "rejected"}

        key_hash = str(r_data.get("key_hash") or "")
        uid = str(r_data.get("tg_user_id") or "")
        key_ref = db.collection(COLLECTION_KEYS).document(key_hash) if key_hash else None
        k_snap = key_ref.get(transaction=txn) if key_ref is not None else None
        if (k_snap is None or not k_snap.exists) and uid:
            u_snap = db.collection(COLLECTION_USERS).document(uid).get(transaction=txn)
            if u_snap.exists:
                latest_hash = str((u_snap.to_dict() or {}).get("key_hash") or "")
                if latest_hash:
                    key_ref = db.collection(COLLECTION_KEYS).document(latest_hash)
                    k_snap = key_ref.get(transaction=txn)
        if key_ref is None or k_snap is None or not k_snap.exists:
            raise BotDbError("key_not_found", "Target access key was not found.")

        txn.update(
            key_ref,
            {
                "device_id": "",
                "device_bound_at": None,
                "updated_at": now,
            },
        )
        txn.update(
            req_ref,
            {
                "status": "approved",
                "resolved_at": now,
                "resolved_by": str(admin_id),
            },
        )
        return {**r_data, "id": req_id, "status": "approved"}

    return _run_txn(db, _op)
