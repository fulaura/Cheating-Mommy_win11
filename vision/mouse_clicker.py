from __future__ import annotations

import os
import random
import subprocess
from pynput import mouse

if os.name == "nt":
    import ctypes
    import ctypes.wintypes

from vision.matcher import BBox
from vision.mousemovement import move_cursor_smooth

_MOUSE = mouse.Controller()


def pick_point_in_bbox(bbox: BBox, *, rule: str = "random", margin: int = 2) -> tuple[int, int]:
    b = bbox.normalized()
    if b.w <= 0 or b.h <= 0:
        raise ValueError(f"bbox is empty: {bbox}")

    margin = max(int(margin), 0)
    inner_left = b.x + min(margin, max(b.w - 1, 0))
    inner_top = b.y + min(margin, max(b.h - 1, 0))
    inner_right = b.x + max(b.w - 1 - margin, 0)
    inner_bottom = b.y + max(b.h - 1 - margin, 0)

    if inner_right < inner_left:
        inner_left = inner_right = b.x + max(b.w // 2, 0)
    if inner_bottom < inner_top:
        inner_top = inner_bottom = b.y + max(b.h // 2, 0)

    rule_norm = (rule or "").strip().lower().replace("_", "-")
    if rule_norm in ("random", "rand"):
        x = random.randint(inner_left, inner_right)
        y = random.randint(inner_top, inner_bottom)
        return b.clamp_point(x, y)
    if rule_norm in ("left-middle", "leftmid", "left-mid", "left-middle-side"):
        x = inner_left
        y = b.y + max(b.h // 2, 0)
        return b.clamp_point(x, y)

    raise ValueError(f"Unknown rule: {rule!r}")


def click_bbox(
    bbox: tuple[int, int, int, int] | list[int] | BBox,
    *,
    rule: str = "random",
    margin: int = 2,
    smooth: bool = True,
    move_duration: float = 0.08,
    move_steps: int = 10,
    move_speed: float = 0.0,
    curve_strength: float = 0.0,
    path_mode: str = "direct",
    jitter: float = 0.0,
) -> tuple[int, int]:
    if not isinstance(bbox, BBox):
        bbox = BBox(int(bbox[0]), int(bbox[1]), int(bbox[2]), int(bbox[3]))
    x, y = pick_point_in_bbox(bbox, rule=rule, margin=margin)
    if smooth:
        move_cursor_smooth(
            x=x,
            y=y,
            duration=move_duration,
            steps=move_steps,
            speed=move_speed,
            curve_strength=curve_strength,
            path_mode=path_mode,
            jitter=jitter,
        )
        if tuple(map(int, _MOUSE.position)) != (int(x), int(y)):
            _MOUSE.position = (x, y)
    else:
        _MOUSE.position = (x, y)
    _MOUSE.click(mouse.Button.left, 1)
    return (x, y)


def _set_clipboard_win32(text: str) -> bool:
    """Writes Unicode text directly to the Win32 clipboard without spawning clip.exe."""
    if os.name != "nt":
        return False

    CF_UNICODETEXT = 13
    GMEM_MOVEABLE = 0x0002

    kernel32 = ctypes.windll.kernel32
    user32 = ctypes.windll.user32

    kernel32.GlobalAlloc.argtypes = [ctypes.wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalUnlock.restype = ctypes.wintypes.BOOL
    kernel32.GlobalFree.argtypes = [ctypes.c_void_p]
    kernel32.GlobalFree.restype = ctypes.c_void_p

    user32.OpenClipboard.argtypes = [ctypes.wintypes.HWND]
    user32.OpenClipboard.restype = ctypes.wintypes.BOOL
    user32.EmptyClipboard.argtypes = []
    user32.EmptyClipboard.restype = ctypes.wintypes.BOOL
    user32.SetClipboardData.argtypes = [ctypes.wintypes.UINT, ctypes.c_void_p]
    user32.SetClipboardData.restype = ctypes.c_void_p
    user32.CloseClipboard.argtypes = []
    user32.CloseClipboard.restype = ctypes.wintypes.BOOL

    raw = (text + "\0").encode("utf-16le")
    h_mem = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(raw))
    if not h_mem:
        return False

    ptr = kernel32.GlobalLock(h_mem)
    if not ptr:
        kernel32.GlobalFree(h_mem)
        return False

    try:
        ctypes.memmove(ptr, raw, len(raw))
    finally:
        kernel32.GlobalUnlock(h_mem)

    if not user32.OpenClipboard(None):
        kernel32.GlobalFree(h_mem)
        return False

    try:
        user32.EmptyClipboard()
        if not user32.SetClipboardData(CF_UNICODETEXT, h_mem):
            kernel32.GlobalFree(h_mem)
            return False
        # Ownership of h_mem transfers to Windows once SetClipboardData succeeds
        return True
    finally:
        user32.CloseClipboard()


def copy_to_clipboard(text: str) -> None:
    if _set_clipboard_win32(text):
        return
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    subprocess.run(
        ["clip"],
        input=b"\xff\xfe" + text.encode("utf-16le"),
        creationflags=creationflags,
        check=True,
    )
