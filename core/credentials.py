from __future__ import annotations

import base64
import getpass
import hashlib
import hmac
import os
import secrets
import sys
from core.config import (
    DATA_DIR_HINT_PATH,
    get_base_dir,
    load_app_metadata,
)

APPDATA_BASE = os.environ.get("APPDATA") or os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
ENTROPY_SALT = b"CheatingMommy::Credentials::v2"
PORTABLE_SALT = b"CheatingMommy::Portable::v2|"
MAGIC_HEADER = "ENC:v1:"
PORTABLE_MAGIC_HEADER = "ENC:v2:"
PORTABLE_FLAG_NAME = "portable.flag"

if os.name == "nt":
    import ctypes
    import ctypes.wintypes

    class DATA_BLOB(ctypes.Structure):
        _fields_ = [
            ("cbData", ctypes.wintypes.DWORD),
            ("pbData", ctypes.POINTER(ctypes.c_char)),
        ]

    def get_drive_root(path: str) -> str:
        drive, _ = os.path.splitdrive(os.path.abspath(path))
        if not drive:
            return ""
        return drive if drive.endswith("\\") else (drive + "\\")

    def is_removable_drive(path: str) -> bool:
        root = get_drive_root(path)
        if not root:
            return False
        try:
            k32 = ctypes.windll.kernel32
            k32.GetDriveTypeW.argtypes = [ctypes.wintypes.LPCWSTR]
            k32.GetDriveTypeW.restype = ctypes.wintypes.UINT
            return int(k32.GetDriveTypeW(root)) == 2  # DRIVE_REMOVABLE
        except Exception:
            return False

    def get_volume_serial_hex(path: str) -> str:
        root = get_drive_root(path)
        if not root:
            return ""
        try:
            k32 = ctypes.windll.kernel32
            k32.GetVolumeInformationW.argtypes = [
                ctypes.wintypes.LPCWSTR,
                ctypes.wintypes.LPWSTR,
                ctypes.wintypes.DWORD,
                ctypes.POINTER(ctypes.wintypes.DWORD),
                ctypes.POINTER(ctypes.wintypes.DWORD),
                ctypes.POINTER(ctypes.wintypes.DWORD),
                ctypes.wintypes.LPWSTR,
                ctypes.wintypes.DWORD,
            ]
            k32.GetVolumeInformationW.restype = ctypes.wintypes.BOOL
            serial = ctypes.wintypes.DWORD(0)
            ok = k32.GetVolumeInformationW(root, None, 0, ctypes.byref(serial), None, None, None, 0)
            if ok and serial.value:
                return f"{int(serial.value):08X}"
        except Exception:
            pass
        return ""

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
    def get_drive_root(path: str) -> str:
        return ""

    def is_removable_drive(path: str) -> bool:
        return False

    def get_volume_serial_hex(path: str) -> str:
        return ""

    def _protect_bytes(data: bytes) -> bytes | None:
        return None

    def _unprotect_bytes(data: bytes) -> bytes | None:
        return None


def _derive_portable_keys(serial_hex: str) -> tuple[bytes, bytes]:
    master = hashlib.sha256(PORTABLE_SALT + serial_hex.strip().upper().encode("ascii")).digest()
    enc_key = hashlib.sha256(master + b"enc").digest()
    mac_key = hashlib.sha256(master + b"mac").digest()
    return enc_key, mac_key


def _xor_keystream(data: bytes, enc_key: bytes, nonce: bytes) -> bytes:
    if not data:
        return b""
    out = bytearray(len(data))
    offset = 0
    counter = 0
    while offset < len(data):
        block = hashlib.sha256(enc_key + nonce + counter.to_bytes(4, "big")).digest()
        chunk_len = min(len(block), len(data) - offset)
        for i in range(chunk_len):
            out[offset + i] = data[offset + i] ^ block[i]
        offset += chunk_len
        counter += 1
    return bytes(out)


def encrypt_portable_text(
    plaintext: str,
    volume_path: str | None = None,
    *,
    _serial_override: str | None = None,
) -> str:
    """Encrypts plaintext bound to the target volume serial number (ENC:v2:)."""
    serial_hex = (_serial_override or get_volume_serial_hex(volume_path or get_base_dir())).strip().upper()
    if not serial_hex:
        return MAGIC_HEADER + base64.b64encode(plaintext.encode("utf-8")).decode("ascii")
    enc_key, mac_key = _derive_portable_keys(serial_hex)
    nonce = secrets.token_bytes(16)
    ct = _xor_keystream(plaintext.encode("utf-8"), enc_key, nonce)
    tag = hmac.new(mac_key, PORTABLE_MAGIC_HEADER.encode("ascii") + nonce + ct, hashlib.sha256).digest()
    return PORTABLE_MAGIC_HEADER + base64.b64encode(nonce + ct + tag).decode("ascii")


def decrypt_portable_text(
    ciphertext: str,
    volume_path: str | None = None,
    *,
    _serial_override: str | None = None,
) -> str:
    """Decrypts an ENC:v2: payload using the volume serial number; returns '' on mismatch."""
    if not ciphertext.startswith(PORTABLE_MAGIC_HEADER):
        return ""
    serial_hex = (_serial_override or get_volume_serial_hex(volume_path or get_base_dir())).strip().upper()
    if not serial_hex:
        return ""
    encoded = ciphertext[len(PORTABLE_MAGIC_HEADER):].strip()
    try:
        raw = base64.b64decode(encoded)
        if len(raw) < 48:
            return ""
        nonce = raw[:16]
        ct = raw[16:-32]
        tag = raw[-32:]
        enc_key, mac_key = _derive_portable_keys(serial_hex)
        expected_tag = hmac.new(
            mac_key,
            PORTABLE_MAGIC_HEADER.encode("ascii") + nonce + ct,
            hashlib.sha256,
        ).digest()
        if not hmac.compare_digest(expected_tag, tag):
            return ""
        return _xor_keystream(ct, enc_key, nonce).decode("utf-8", errors="replace")
    except Exception:
        return ""


def _resolve_hinted_data_dir(hinted: str, base_dir: str) -> str:
    cleaned = hinted.strip().strip('"').strip("'")
    if not cleaned:
        return ""
    if not os.path.isabs(cleaned):
        return os.path.normpath(os.path.join(base_dir, cleaned))

    hint_drive, hint_tail = os.path.splitdrive(cleaned)
    if os.path.isdir(cleaned) or (hint_drive and os.path.isdir(hint_drive + "\\")):
        return cleaned

    base_drive, _ = os.path.splitdrive(os.path.abspath(base_dir))
    if base_drive and hint_tail:
        swapped = base_drive + hint_tail
        if os.path.isdir(swapped) or is_removable_drive(base_dir):
            return swapped
    return cleaned


def is_portable_mode(base_dir: str | None = None) -> bool:
    """Returns True when running in USB/portable mode (relative data_dir, portable.flag, or removable drive)."""
    bdir = base_dir or get_base_dir()
    if os.path.isfile(os.path.join(bdir, PORTABLE_FLAG_NAME)):
        return True
    hint_path = os.path.join(bdir, os.path.basename(DATA_DIR_HINT_PATH))
    if os.path.isfile(hint_path):
        try:
            with open(hint_path, "r", encoding="utf-8") as f:
                hinted = f.read().strip().strip('"').strip("'")
            if hinted and not os.path.isabs(hinted):
                return True
        except OSError:
            pass
    return is_removable_drive(bdir)


def encrypt_text(plaintext: str, *, target_path: str | None = None) -> str:
    """Encrypts plaintext string into ENC:v2: (portable volume-bound) or ENC:v1: (DPAPI)."""
    if is_portable_mode():
        vol_target = target_path or get_appdata_dir()
        if get_volume_serial_hex(vol_target) or get_volume_serial_hex(get_base_dir()):
            return encrypt_portable_text(
                plaintext,
                vol_target if get_volume_serial_hex(vol_target) else get_base_dir(),
            )
    raw = plaintext.encode("utf-8")
    enc = _protect_bytes(raw)
    if enc is not None:
        return MAGIC_HEADER + base64.b64encode(enc).decode("ascii")
    # Safe base64 fallback if crypt32 is unavailable
    return MAGIC_HEADER + base64.b64encode(raw).decode("ascii")


def decrypt_text(ciphertext: str, *, target_path: str | None = None) -> str:
    """Decrypts ciphertext string (ENC:v2:, ENC:v1: DPAPI, or plaintext legacy fallback)."""
    if ciphertext.startswith(PORTABLE_MAGIC_HEADER):
        vol_target = target_path or get_appdata_dir()
        if get_volume_serial_hex(vol_target):
            return decrypt_portable_text(ciphertext, vol_target)
        return decrypt_portable_text(ciphertext, get_base_dir())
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
    base_dir = get_base_dir()
    app_name, _ = load_app_metadata()
    data_dir = os.path.join(base_dir, "data") if is_portable_mode(base_dir) else os.path.join(APPDATA_BASE, app_name)
    hint_path = os.path.join(base_dir, os.path.basename(DATA_DIR_HINT_PATH))
    if os.path.isfile(hint_path):
        try:
            with open(hint_path, "r", encoding="utf-8") as f:
                hinted = f.read().strip()
            resolved = _resolve_hinted_data_dir(hinted, base_dir)
            if resolved:
                data_dir = resolved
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
    encrypted_payload = encrypt_text(payload, target_path=creds_path)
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
        "SERVER_URL": "",
        "API_KEY": "",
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
            decrypted = decrypt_text(content, target_path=source_path)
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
            has_enc_header = content.startswith(MAGIC_HEADER) or content.startswith(PORTABLE_MAGIC_HEADER)
            if source_path == legacy_path or not has_enc_header:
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
