from __future__ import annotations

import hashlib
import os
import time
from PIL import Image, ImageGrab


def take_screenshot() -> Image.Image:
    return ImageGrab.grab(all_screens=True)


def crop_image(
    image: Image.Image,
    bbox: tuple[int, int, int, int],
    *,
    clamp: bool = True,
) -> Image.Image:
    x, y, w, h = bbox
    left, top, right, bottom = x, y, x + w, y + h
    if clamp:
        img_w, img_h = image.size
        left = max(0, min(left, img_w))
        right = max(0, min(right, img_w))
        top = max(0, min(top, img_h))
        bottom = max(0, min(bottom, img_h))
    if right <= left or bottom <= top:
        raise ValueError(f"Invalid crop bounds: {bbox!r}")
    return image.crop((left, top, right, bottom))


def maybe_save_screenshot(image: Image.Image, *, enabled: bool) -> str | None:
    if not enabled:
        return None
    os.makedirs("img", exist_ok=True)
    filename = f"screenshot_{time.strftime('%Y%m%d_%H%M%S')}.png"
    filepath = os.path.join("img", filename)
    image.save(filepath)
    return filepath


def maybe_ocr_visualize_path(*, enabled: bool) -> str | None:
    if not enabled:
        return None
    os.makedirs("img", exist_ok=True)
    filename = f"ocr_{time.strftime('%Y%m%d_%H%M%S')}.png"
    return os.path.join("img", filename)


def compute_perceptual_hash(image: Image.Image) -> str:
    """Fast downsampled thumbnail hash for screen deduplication."""
    try:
        thumb = image.resize((16, 16), Image.Resampling.LANCZOS).convert("L")
        pixels = list(thumb.getdata())
        avg = sum(pixels) / len(pixels)
        bits = "".join("1" if p > avg else "0" for p in pixels)
        return hex(int(bits, 2))[2:]
    except Exception:
        return ""
