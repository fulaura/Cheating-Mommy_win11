from __future__ import annotations

import base64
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
ENTROPY_SALT = b"CheatingMommy::Credentials::v2"
MAGIC_HEADER = "ENC:v1:"

if os.name == "nt":
    import ctypes
    import ctypes.wintypes

    class DATA_BLOB(ctypes.Structure):
        _fields_ = [
            ("cbData", ctypes.wintypes.DWORD),
            ("pbData", ctypes.POINTER(ctypes.c_char)),
        ]

    def _protect_bytes(data: bytes) -> bytes | None:
        try:
            blob_in = DATA_BLOB(len(data), ctypes.cast(data, ctypes.POINTER(ctypes.c_char)))
            salt_blob = DATA_BLOB(len(ENTROPY_SALT), ctypes.cast(ENTROPY_SALT, ctypes.POINTER(ctypes.c_char)))
            blob_out = DATA_BLOB()
            # CRYPTPROTECT_UI_FORBIDDEN = 0x01
            if ctypes.windll.crypt32.CryptProtectData(
                ctypes.byref(blob_in),
                "cm_creds",
                ctypes.byref(salt_blob),
                None,
                None,
                0x01,
                ctypes.byref(blob_out)
            ):
                result = ctypes.string_at(blob_out.pbData, blob_out.cbData)
                ctypes.windll.kernel32.LocalFree(blob_out.pbData)
                return result
        except Exception:
            pass
        return None

    def _unprotect_bytes(data: bytes) -> bytes | None:
        try:
            blob_in = DATA_BLOB(len(data), ctypes.cast(data, ctypes.POINTER(ctypes.c_char)))
            salt_blob = DATA_BLOB(len(ENTROPY_SALT), ctypes.cast(ENTROPY_SALT, ctypes.POINTER(ctypes.c_char)))
            blob_out = DATA_BLOB()
            if ctypes.windll.crypt32.CryptUnprotectData(
                ctypes.byref(blob_in),
                None,
                ctypes.byref(salt_blob),
                None,
                None,
                0x01,
                ctypes.byref(blob_out)
            ):
                result = ctypes.string_at(blob_out.pbData, blob_out.cbData)
                ctypes.windll.kernel32.LocalFree(blob_out.pbData)
                return result
        except Exception:
            pass
        return None
else:
    def _protect_bytes(data: bytes) -> bytes | None:
        return None

    def _unprotect_bytes(data: bytes) -> bytes | None:
        return None


def encrypt_text(plaintext: str) -> str:
    """Encrypts plaintext string into DPAPI base64 with magic header."""
    raw = plaintext.encode("utf-8")
    enc = _protect_bytes(raw)
    if enc is not None:
        return MAGIC_HEADER + base64.b64encode(enc).decode("ascii")
    # Safe base64 fallback if crypt32 is unavailable
    return MAGIC_HEADER + base64.b64encode(raw).decode("ascii")


def decrypt_text(ciphertext: str) -> str:
    """Decrypts ciphertext string. Handles MAGIC_HEADER or returns raw text if plaintext."""
    if not ciphertext.startswith(MAGIC_HEADER):
        return ciphertext  # Plaintext legacy fallback
    encoded = ciphertext[len(MAGIC_HEADER):].strip()
    try:
        raw = base64.b64decode(encoded)
        dec = _unprotect_bytes(raw)
        if dec is not None:
            return dec.decode("utf-8", errors="replace")
        return raw.decode("utf-8", errors="replace")
    except Exception:
        return ""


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
    """Returns the primary credentials file path (%APPDATA%/Cheating Mommy/credentials.mommyfile)."""
    return os.path.join(get_appdata_dir(), "credentials.mommyfile")


def get_legacy_credentials_path() -> str:
    """Returns the legacy credentials file path (%APPDATA%/Cheating Mommy/credentials.txt)."""
    return os.path.join(get_appdata_dir(), "credentials.txt")


def save_credentials(creds: dict[str, str], path: str | None = None) -> bool:
    """Encrypts and saves credentials to credentials.mommyfile."""
    creds_path = path or get_credentials_path()
    os.makedirs(os.path.dirname(creds_path), exist_ok=True)
    seen = set()
    clean_lines = []
    for k, v in creds.items():
        ukey = k.upper()
        if ukey not in seen and v is not None:
            seen.add(ukey)
            clean_lines.append(f"{ukey}={v}")
    payload = "\n".join(clean_lines) + "\n"
    encrypted_payload = encrypt_text(payload)
    try:
        with open(creds_path, "w", encoding="utf-8") as f:
            f.write(encrypted_payload)
        return True
    except OSError as exc:
        print(f"Warning: could not write {os.path.basename(creds_path)} ({exc})", file=sys.stderr)
        return False


def load_credentials() -> dict[str, str]:
    """Loads credentials from credentials.mommyfile (with automatic migration from credentials.txt)."""
    creds = {
        "SERVER_URL": DEFAULT_SERVER_URL,
        "API_KEY": DEFAULT_API_KEY,
        "ACCESS_KEY": "",
    }
    creds_path = get_credentials_path()
    legacy_path = get_legacy_credentials_path()
    source_path = None

    if os.path.isfile(creds_path):
        source_path = creds_path
    elif os.path.isfile(legacy_path):
        source_path = legacy_path

    if source_path:
        try:
            with open(source_path, "r", encoding="utf-8") as f:
                content = f.read()
            decrypted = decrypt_text(content)
            for line in decrypted.splitlines():
                raw = line.strip()
                if not raw or raw.startswith("#") or "=" not in raw:
                    continue
                key, value = raw.split("=", 1)
                k = key.strip()
                v = value.strip()
                creds[k] = v
                creds[k.upper()] = v
                creds[k.lower()] = v

            # If read from legacy .txt or unencrypted format, automatically upgrade to encrypted credentials.mommyfile
            if source_path == legacy_path or not content.startswith(MAGIC_HEADER):
                save_credentials(creds, creds_path)
                if source_path == legacy_path and os.path.isfile(legacy_path):
                    try:
                        os.remove(legacy_path)
                    except OSError:
                        pass
            return creds
        except Exception as exc:
            print(f"Warning: failed reading {source_path}: {exc}", file=sys.stderr)

    app_dir = get_appdata_dir()
    os.makedirs(app_dir, exist_ok=True)
    if sys.stdin and hasattr(sys.stdin, "isatty") and sys.stdin.isatty():
        try:
            creds["ACCESS_KEY"] = getpass.getpass("Access key: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nCanceled credential entry.", file=sys.stderr)
    save_credentials(creds, creds_path)
    return creds
