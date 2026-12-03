from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
import requests
from PIL import Image

from server.client_deepseek import image_to_jpeg_bytes

_CLOUD_SESSION: requests.Session | None = None


def get_cloud_session() -> requests.Session:
    global _CLOUD_SESSION
    if _CLOUD_SESSION is None:
        session = requests.Session()
        # Ignore system/env proxy variables and custom CA bundle overrides to block local MITM proxies
        session.trust_env = False
        _CLOUD_SESSION = session
    return _CLOUD_SESSION


def sign_cloud_request(
    api_key: str,
    raw_body: bytes,
    access_key: str,
    device_id: str,
    timestamp: str,
) -> str:
    """Computes HMAC-SHA256 signature binding timestamp, payload hash, access key, and device ID."""
    body_hash = hashlib.sha256(raw_body).hexdigest()
    canonical = f"{timestamp}.{body_hash}.{access_key}.{device_id}".encode("utf-8")
    return hmac.new(api_key.encode("utf-8"), canonical, hashlib.sha256).hexdigest()


def call_remote_cloud_server(
    server_url: str,
    *,
    api_key: str,
    access_key: str,
    app_version: str,
    image: Image.Image | None,
    prompt: str = "",
    enable_google_search: bool = False,
    device_id: str = "",
) -> dict:
    session = get_cloud_session()
    if not device_id:
        from core.security import get_device_id

        device_id = get_device_id()

    img_b64 = ""
    if image is not None:
        img_b64 = base64.b64encode(image_to_jpeg_bytes(image)).decode("utf-8")

    payload = {
        "prompt": prompt,
        "image": {
            "data": img_b64,
            "mime_type": "image/jpeg",
        },
        "enable_google_search": "True" if enable_google_search else "False",
    }
    raw_body = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ts = str(int(time.time()))
    sig = sign_cloud_request(api_key, raw_body, access_key, device_id, ts)

    headers = {
        "Content-Type": "application/json",
        "x-access-key": access_key,
        "x-version": app_version,
        "x-device-id": device_id,
        "x-timestamp": ts,
        "x-signature": sig,
    }

    r = session.post(server_url, headers=headers, data=raw_body, verify=True, timeout=35)
    if r.status_code >= 400:
        msg = ""
        try:
            err_json = r.json()
            if isinstance(err_json, dict):
                msg = str(err_json.get("detail") or err_json.get("error") or "").strip()
        except Exception:
            pass
        if not msg:
            msg = (r.text or "").strip()[:200] or f"HTTP {r.status_code}"
        raise RuntimeError(f"Server error ({r.status_code}): {msg}")
    return r.json()
