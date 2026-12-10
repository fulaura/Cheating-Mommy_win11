from __future__ import annotations

import hashlib
import json
import os
import random
import re
import sys
from typing import Any

try:
    from defaults import (
        DEFAULT_API_KEY,
        DEFAULT_APP_NAME,
        DEFAULT_APP_VERSION,
        DEFAULT_DEEPSEEK_MODEL,
        DEFAULT_GEMINI_MODEL,
        DEFAULT_GEMINI_SEARCH_MODEL,
        DEFAULT_LLM,
        DEFAULT_SERVER_URL,
    )
except ImportError:
    DEFAULT_SERVER_URL = ""
    DEFAULT_API_KEY = ""
    DEFAULT_APP_NAME = "Cheating Mommy"
    DEFAULT_APP_VERSION = "2.1.0"
    DEFAULT_LLM = ""
    DEFAULT_DEEPSEEK_MODEL = ""
    DEFAULT_GEMINI_MODEL = ""
    DEFAULT_GEMINI_SEARCH_MODEL = ""

BAKED_DEV_KEY_HASH: str = ""


def get_base_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


CONFIG_PATH = os.path.join(get_base_dir(), "config.json")
DATA_DIR_HINT_PATH = os.path.join(get_base_dir(), "data_dir.txt")
APP_META_PATH = os.path.join(get_base_dir(), "app.txt")


def default_config() -> dict[str, Any]:
    return {
        "mouse": {
            "smooth": True,
            "duration": 0.18,
            "steps": 20,
            "curve_strength": 0.0,
            "speed": 0.0,
            "path_mode": "direct",
            "jitter": 0.0,
        },
        "ocr": {
            "lang": "rus+eng",
            "config": "",
            "mode": "chunk",
            "x_thresh": 20,
            "y_thresh": 4,
            "group_y_thresh": 35,
            "crop_bbox": [],
            "crop_clamp": True,
        },
        "hotkeys": {
            "toggle_commands": "l",
            "window_visibility": "k",
            "turned_on_by_default": True,
            "visible_by_default": True,
            "answer_key": "p",
            "copy_key": "o",
            "info_key": "i",
            "context_key": ";",
            "type_key": "t",
        },
        "typing": {
            "wpm": [120, 200],
            "dwell_ms": [40, 85],
            "typo_rate": 0.015,
            "word_mistake_rate": 0.06,
            "punctuation_pause_ms": [120, 280],
            "word_pause_ms": [35, 110],
            "guided_typing": False,
            "save_to_clipboard": False,
        },
        "ui": {
            "window_pos": "mouse",
            "window_size": [420, 260],
            "transparency": 1.0,
            "background_color": "#111111",
            "border_color": "#2a2a2a",
            "border_thickness": 2,
            "header_visible": True,
            "logs": {
                "history_max": 10,
                "size": 11,
                "text_color": "#ffffff",
                "action_log": True,
                "input": True,
            },
            "hint": {
                "visible": True,
                "color": "#888888",
                "size": 9,
            },
            "context_window": {
                "rectangle_opacity": 0.35,
                "rectangle_thickness": 1,
                "button_size": 9,
                "button_opacity": 0.8,
            },
        },
        "device": {
            "active": True,
            "save_photo": True,
            "save_dir": "device/captures",
            "save_session_log": "device/logs",
            "device_context": "",
        },
    }


def merge_dict(base: dict, overlay: dict) -> dict:
    for k, v in overlay.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            merge_dict(base[k], v)
        else:
            base[k] = v
    return base


def load_config() -> dict[str, Any]:
    cfg = default_config()
    if os.path.isfile(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                merge_dict(cfg, loaded)
        except (OSError, json.JSONDecodeError) as exc:
            print(f"Warning: invalid config.json, using defaults ({exc})", file=sys.stderr)
        return cfg

    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)
    except OSError as exc:
        print(f"Warning: could not write config.json ({exc})", file=sys.stderr)
    return cfg


def load_app_metadata() -> tuple[str, str]:
    app_name = DEFAULT_APP_NAME
    app_version = DEFAULT_APP_VERSION
    candidates = [APP_META_PATH]
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        candidates.append(os.path.join(sys._MEIPASS, "app.txt"))

    for path in candidates:
        if os.path.isfile(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    for line in f:
                        raw = line.strip()
                        if not raw or raw.startswith("#") or "=" not in raw:
                            continue
                        key, value = raw.split("=", 1)
                        if key.strip().upper() == "APP_NAME" and value.strip():
                            app_name = value.strip()
                        elif key.strip().upper() == "APP_VERSION" and value.strip():
                            app_version = value.strip()
                break
            except OSError:
                pass
    return app_name, app_version


def resolve_range(value: object, default: float) -> float:
    if isinstance(value, list) and len(value) in (1, 2):
        try:
            if len(value) == 1:
                return float(value[0])
            low = float(value[0])
            high = float(value[1])
            if low > high:
                low, high = high, low
            return random.uniform(low, high)
        except (TypeError, ValueError):
            return float(default)
    try:
        return float(value)
    except (TypeError, ValueError):
        return float(default)


def resolve_int_range(value: object, default: int) -> int:
    if isinstance(value, list) and len(value) in (1, 2):
        try:
            if len(value) == 1:
                return int(value[0])
            low = int(value[0])
            high = int(value[1])
            if low > high:
                low, high = high, low
            return random.randint(low, high)
        except (TypeError, ValueError):
            return int(default)
    try:
        return int(value)
    except (TypeError, ValueError):
        return int(default)


def normalize_crop_bbox(value: object) -> tuple[int, int, int, int] | None:
    if not isinstance(value, list) or len(value) != 4:
        return None
    try:
        x, y, w, h = (int(value[0]), int(value[1]), int(value[2]), int(value[3]))
        if w <= 0 or h <= 0:
            return None
        return (x, y, w, h)
    except (TypeError, ValueError):
        return None


def parse_dev_keys_text(raw_text: str) -> dict[str, str]:
    """Parses developer key definitions from JSON (or fallback {version, key} blocks)."""
    text = (raw_text or "").strip()
    if text:
        try:
            data = json.loads(text)
            out: dict[str, str] = {}
            if isinstance(data, list):
                for item in data:
                    if isinstance(item, dict):
                        ver = str(item.get("version", "")).strip()
                        key = str(item.get("key", "")).strip()
                        if ver and key:
                            out[ver] = key
                return out
            if isinstance(data, dict):
                if "version" in data and "key" in data:
                    ver = str(data.get("version", "")).strip()
                    key = str(data.get("key", "")).strip()
                    if ver and key:
                        out[ver] = key
                    return out
                for k, v in data.items():
                    ver = str(k).strip()
                    key = str(v).strip()
                    if ver and key:
                        out[ver] = key
                return out
        except json.JSONDecodeError:
            pass

    pattern = re.compile(
        r"\{\s*['\"]?version['\"]?\s*:\s*(?:\{([^}]*)\}|['\"]([^'\"]*)['\"]|([^,\r\n}]+))\s*,\s*"
        r"['\"]?key['\"]?\s*:\s*(?:\{([^}]*)\}|['\"]([^'\"]*)['\"]|([^,\r\n}]+))\s*,?\s*\}",
        re.IGNORECASE | re.DOTALL,
    )
    out = {}
    for match in pattern.finditer(text):
        ver = (match.group(1) or match.group(2) or match.group(3) or "").strip()
        key = (match.group(4) or match.group(5) or match.group(6) or "").strip()
        if ver and key:
            out[ver] = key
    return out


def get_active_dev_key_hash() -> str:
    """Returns the active SHA-256 hex digest required to unlock local AI mode."""
    if BAKED_DEV_KEY_HASH:
        return BAKED_DEV_KEY_HASH.strip().lower()

    base_dir = get_base_dir()
    mapping: dict[str, str] = {}
    for filename in ("dev_keys.json", "dev_keys.txt"):
        dev_keys_path = os.path.join(base_dir, filename)
        if os.path.isfile(dev_keys_path):
            try:
                with open(dev_keys_path, "r", encoding="utf-8") as f:
                    mapping = parse_dev_keys_text(f.read())
                break
            except OSError:
                continue

    if not mapping:
        return ""

    _, app_version = load_app_metadata()
    base_version = app_version.split(" - ")[0].strip()
    key = mapping.get(app_version) or mapping.get(base_version) or ""
    if not key:
        return ""
    return hashlib.sha256(key.encode("utf-8")).hexdigest().lower()


def is_valid_local_dev_key(access_key: str) -> bool:
    """Returns True if access_key matches the active version's developer unlock key hash."""
    if not access_key or not str(access_key).strip():
        return False
    target_hash = get_active_dev_key_hash()
    if not target_hash:
        return False
    candidate_hash = hashlib.sha256(str(access_key).strip().encode("utf-8")).hexdigest().lower()
    return candidate_hash == target_hash
