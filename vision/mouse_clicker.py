from __future__ import annotations

import random
import subprocess
from pynput import mouse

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


def copy_to_clipboard(text: str) -> None:
    subprocess.run(["clip"], input=text.encode("utf-8"), check=True)
