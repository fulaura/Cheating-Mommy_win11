from __future__ import annotations

import base64
import requests
from PIL import Image

from server.client_deepseek import image_to_jpeg_bytes

_CLOUD_SESSION: requests.Session | None = None


def get_cloud_session() -> requests.Session:
    global _CLOUD_SESSION
    if _CLOUD_SESSION is None:
        _CLOUD_SESSION = requests.Session()
    return _CLOUD_SESSION


def call_remote_cloud_server(
    server_url: str,
    *,
    api_key: str,
    access_key: str,
    app_version: str,
    image: Image.Image | None,
    prompt: str = "",
    enable_google_search: bool = False,
) -> dict:
    session = get_cloud_session()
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

    headers = {
        "Content-Type": "application/json",
        "x-api-key": api_key,
        "x-access-key": access_key,
        "x-version": app_version,
    }

    r = session.post(server_url, headers=headers, json=payload, timeout=35)
    r.raise_for_status()
    return r.json()
