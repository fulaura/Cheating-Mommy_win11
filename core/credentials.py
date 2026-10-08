from __future__ import annotations

import getpass
import os
import sys
from core.config import (
    DEFAULT_API_KEY,
    DEFAULT_SERVER_URL,
    DATA_DIR_HINT_PATH,
    load_app_metadata,
)

APPDATA_BASE = os.environ.get("APPDATA") or os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")


def get_appdata_dir() -> str:
    app_name, _ = load_app_metadata()
    data_dir = os.path.join(APPDATA_BASE, app_name)
    if os.path.isfile(DATA_DIR_HINT_PATH):
        try:
            with open(DATA_DIR_HINT_PATH, "r", encoding="utf-8") as f:
                hinted = f.read().strip()
            if hinted:
                data_dir = hinted
        except OSError:
            pass
    return data_dir


def get_credentials_path() -> str:
    return os.path.join(get_appdata_dir(), "credentials.txt")


def load_credentials() -> dict[str, str]:
    creds = {
        "SERVER_URL": DEFAULT_SERVER_URL,
        "API_KEY": DEFAULT_API_KEY,
        "ACCESS_KEY": "",
    }
    creds_path = get_credentials_path()
    if os.path.isfile(creds_path):
        with open(creds_path, "r", encoding="utf-8") as f:
            for line in f:
                raw = line.strip()
                if not raw or raw.startswith("#") or "=" not in raw:
                    continue
                key, value = raw.split("=", 1)
                k = key.strip()
                v = value.strip()
                creds[k] = v
                creds[k.upper()] = v
                creds[k.lower()] = v
        return creds

    app_dir = get_appdata_dir()
    os.makedirs(app_dir, exist_ok=True)
    if sys.stdin and hasattr(sys.stdin, "isatty") and sys.stdin.isatty():
        try:
            creds["ACCESS_KEY"] = getpass.getpass("Access key: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nCanceled credential entry.", file=sys.stderr)
    try:
        with open(creds_path, "w", encoding="utf-8") as f:
            for key, value in creds.items():
                f.write(f"{key}={value}\n")
    except OSError as exc:
        print(f"Warning: could not write credentials.txt ({exc})", file=sys.stderr)
    return creds
