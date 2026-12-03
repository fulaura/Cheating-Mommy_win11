from __future__ import annotations

import base64
import time
import requests
from PIL import Image

from server.prompts import AI_SYS_INSTRUCTION, DEFAULT_USER_PROMPT
from server.schemas import parse_json_response

try:
    from defaults import DEFAULT_DEEPSEEK_MODEL
except ImportError:
    DEFAULT_DEEPSEEK_MODEL = "deepseek-flash"

_DEEPSEEK_SESSION: requests.Session | None = None


def get_deepseek_session() -> requests.Session:
    global _DEEPSEEK_SESSION
    if _DEEPSEEK_SESSION is None:
        _DEEPSEEK_SESSION = requests.Session()
    return _DEEPSEEK_SESSION


def image_to_png_bytes(image: Image.Image) -> bytes:
    import io
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


def image_to_jpeg_bytes(
    image: Image.Image,
    *,
    max_dim: int = 1920,
    quality: int = 85,
) -> bytes:
    """Converts and optionally downscales an image to optimized JPEG bytes."""
    import io

    target = image.convert("RGB") if image.mode != "RGB" else image
    longest = max(target.width, target.height)
    if max_dim > 0 and longest > max_dim:
        scale = max_dim / float(longest)
        new_size = (
            max(1, int(round(target.width * scale))),
            max(1, int(round(target.height * scale))),
        )
        resampling = Image.Resampling.LANCZOS if hasattr(Image, "Resampling") else Image.LANCZOS
        target = target.resize(new_size, resampling)

    buf = io.BytesIO()
    target.save(buf, format="JPEG", quality=quality, optimize=True)
    return buf.getvalue()


def call_local_deepseek(
    image: Image.Image | None,
    prompt: str = "",
    *,
    api_key: str,
    model: str = "",
    temperature: float = 0.1,
    system_instruction: str = "",
    max_tokens: int = 16384,
    timeout: int = 90,
) -> dict:
    if not api_key:
        raise ValueError(
            "Missing DeepSeek API key. Set DEEPSEEK_API_KEY in credentials.mommyfile or environment variable."
        )

    if not model:
        model = DEFAULT_DEEPSEEK_MODEL

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    user_content: list[dict] = []
    effective_prompt = prompt if prompt else DEFAULT_USER_PROMPT
    user_content.append({"type": "text", "text": effective_prompt})

    if image is not None:
        img_b64 = base64.b64encode(image_to_jpeg_bytes(image)).decode("utf-8")
        user_content.append({
            "type": "image_url",
            "image_url": {
                "url": f"data:image/jpeg;base64,{img_b64}"
            }
        })

    speed_guard = (
        "\nIMPORTANT: Be fast, concise, and direct. Do not engage in lengthy internal speculation. "
        "Immediately output the solution in the required JSON format."
    )

    if system_instruction:
        deepseek_sys_prompt = system_instruction.strip() + speed_guard
    else:
        deepseek_sys_prompt = (
            AI_SYS_INSTRUCTION.strip()
            + "\nYou must respond strictly in JSON format with key 'Correct option' containing a list of strings of the correct option(s). Example: {\"Correct option\": [\"option text\"]}"
            + speed_guard
        )

    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": deepseek_sys_prompt},
            {"role": "user", "content": user_content},
        ],
        "temperature": temperature,
        "max_tokens": max_tokens,
        "response_format": {"type": "json_object"},
    }

    session = get_deepseek_session()
    resp = None
    for attempt in range(1, 4):
        try:
            resp = session.post(
                "https://api.deepseek.com/chat/completions",
                headers=headers,
                json=payload,
                timeout=(15, timeout),
            )
            break
        except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as exc:
            if attempt < 3:
                print(f"DeepSeek connection timeout/drop (attempt {attempt}/3). Retrying...", flush=True)
                time.sleep(1.0)
            else:
                raise RuntimeError(f"DeepSeek connection failed after 3 attempts: {exc}") from exc

    if resp is None:
        raise RuntimeError("No response received from DeepSeek.")

    if resp.status_code != 200:
        err_msg = resp.text
        try:
            err_json = resp.json()
            if "error" in err_json:
                err_msg = err_json["error"].get("message", err_msg)
        except Exception:
            pass
        raise RuntimeError(f"DeepSeek API error ({resp.status_code}): {err_msg}")

    data = resp.json()
    choices = data.get("choices") or []
    if not choices:
        raise RuntimeError("No choices returned from DeepSeek.")

    content = choices[0].get("message", {}).get("content", "")
    return parse_json_response(content)
