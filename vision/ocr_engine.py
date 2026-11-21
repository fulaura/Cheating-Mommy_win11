from __future__ import annotations

import os
import sys
from collections import defaultdict, deque
from typing import TypedDict
import pytesseract
from PIL import Image, ImageDraw

from core.credentials import get_appdata_dir


def _configure_tesseract() -> None:
    data_dir = get_appdata_dir()
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        base_dir = sys._MEIPASS

    candidates = [
        os.path.join(data_dir, "tesseract"),
        os.path.join(base_dir, "tesseract"),
    ]

    for app_tess in candidates:
        app_exe = os.path.join(app_tess, "tesseract.exe")
        if os.path.isfile(app_exe):
            pytesseract.pytesseract.tesseract_cmd = app_exe
            tessdata = os.path.join(app_tess, "tessdata")
            if os.path.isdir(tessdata):
                os.environ.setdefault("TESSDATA_PREFIX", tessdata)
            return


_configure_tesseract()


def warmup_tesseract() -> None:
    """Trigger a one-time Tesseract call to avoid first-use popup during OCR."""
    try:
        _ = pytesseract.get_tesseract_version()
    except Exception:
        pass


class OCRItem(TypedDict):
    text: str
    bbox: tuple[int, int, int, int]
    group_id: int


def run_ocr(
    image: Image.Image,
    *,
    config: str | None = None,
    lang: str = "rus+eng",
    crop_bbox: tuple[int, int, int, int] | None = None,
    crop_clamp: bool = True,
    mode: str = "chunk",
    visualize: bool = False,
    visualize_path: str = "./img/ocr_bboxes.png",
    x_thresh: float = 20,
    y_thresh: float = 4,
    group_y_thresh: float = 35,
) -> list[OCRItem]:
    offset_x = 0
    offset_y = 0
    target_img = image

    if crop_bbox is not None:
        x, y, w, h = crop_bbox
        left, top, right, bottom = x, y, x + w, y + h
        if crop_clamp:
            img_w, img_h = image.size
            left = max(0, min(left, img_w))
            right = max(0, min(right, img_w))
            top = max(0, min(top, img_h))
            bottom = max(0, min(bottom, img_h))
        if right <= left or bottom <= top:
            raise ValueError(f"Invalid crop_bbox after clamping: {crop_bbox!r}")
        offset_x = left
        offset_y = top
        target_img = image.crop((left, top, right, bottom))

    ocr_img = target_img.convert("L") if target_img.mode != "L" else target_img

    extra_kwargs: dict = {"output_type": pytesseract.Output.DICT}
    if lang:
        extra_kwargs["lang"] = lang
    if config:
        extra_kwargs["config"] = config

    try:
        data = pytesseract.image_to_data(ocr_img, **extra_kwargs)
    except Exception:
        if lang and lang != "eng":
            extra_kwargs["lang"] = "eng"
            try:
                data = pytesseract.image_to_data(ocr_img, **extra_kwargs)
            except Exception:
                extra_kwargs.pop("lang", None)
                data = pytesseract.image_to_data(ocr_img, **extra_kwargs)
        else:
            raise

    results: list[OCRItem] = []

    # ---- LINE MODE ----
    if mode == "line":
        lines = defaultdict(list)
        for i, text in enumerate(data["text"]):
            if text.strip():
                line_num = data["line_num"][i]
                lines[line_num].append(
                    (
                        text,
                        data["left"][i],
                        data["top"][i],
                        data["width"][i],
                        data["height"][i],
                    )
                )

        raw_lines = []
        for words in lines.values():
            line_text = " ".join(w[0] for w in words)
            x_min = min(w[1] for w in words)
            y_min = min(w[2] for w in words)
            x_max = max(w[1] + w[3] for w in words)
            y_max = max(w[2] + w[4] for w in words)
            raw_lines.append(
                (
                    line_text,
                    (
                        x_min + offset_x,
                        y_min + offset_y,
                        x_max - x_min,
                        y_max - y_min,
                    ),
                )
            )

        raw_lines.sort(key=lambda item: item[1][1])
        current_group = 1
        for i, (text, bbox) in enumerate(raw_lines):
            if i > 0:
                prev_bbox = raw_lines[i - 1][1]
                gap = bbox[1] - (prev_bbox[1] + prev_bbox[3])
                if gap > group_y_thresh:
                    current_group += 1
            results.append({"text": text, "bbox": bbox, "group_id": current_group})

    # ---- CHUNK MODE ----
    elif mode == "chunk":
        boxes = []
        for i, text in enumerate(data["text"]):
            t = text.strip()
            if t:
                boxes.append(
                    {
                        "text": t,
                        "x": data["left"][i],
                        "y": data["top"][i],
                        "w": data["width"][i],
                        "h": data["height"][i],
                    }
                )

        n = len(boxes)
        adj = defaultdict(list)
        for i in range(n):
            for j in range(i + 1, n):
                b1, b2 = boxes[i], boxes[j]
                h_gap = max(0, max(b1["x"], b2["x"]) - min(b1["x"] + b1["w"], b2["x"] + b2["w"]))
                v_gap = max(0, max(b1["y"], b2["y"]) - min(b1["y"] + b1["h"], b2["y"] + b2["h"]))
                if h_gap <= x_thresh and v_gap <= y_thresh:
                    adj[i].append(j)
                    adj[j].append(i)

        visited = [False] * n
        chunks = []
        for i in range(n):
            if not visited[i]:
                component = []
                queue = deque([i])
                visited[i] = True
                while queue:
                    curr = queue.popleft()
                    component.append(curr)
                    for neighbor in adj[curr]:
                        if not visited[neighbor]:
                            visited[neighbor] = True
                            queue.append(neighbor)

                c_boxes = [boxes[idx] for idx in component]
                c_boxes.sort(key=lambda b: (b["y"], b["x"]))
                chunk_text = " ".join(b["text"] for b in c_boxes)
                x_min = min(b["x"] for b in c_boxes)
                y_min = min(b["y"] for b in c_boxes)
                x_max = max(b["x"] + b["w"] for b in c_boxes)
                y_max = max(b["y"] + b["h"] for b in c_boxes)
                chunks.append(
                    (
                        chunk_text,
                        (
                            x_min + offset_x,
                            y_min + offset_y,
                            x_max - x_min,
                            y_max - y_min,
                        ),
                    )
                )

        chunks.sort(key=lambda item: item[1][1])
        current_group = 1
        for i, (text, bbox) in enumerate(chunks):
            if i > 0:
                prev_bbox = chunks[i - 1][1]
                gap = bbox[1] - (prev_bbox[1] + prev_bbox[3])
                if gap > group_y_thresh:
                    current_group += 1
            results.append({"text": text, "bbox": bbox, "group_id": current_group})

    if visualize:
        draw_img = image.copy()
        draw = ImageDraw.Draw(draw_img)
        for item in results:
            bx, by, bw, bh = item["bbox"]
            draw.rectangle([bx, by, bx + bw, by + bh], outline="red", width=2)
        os.makedirs(os.path.dirname(os.path.abspath(visualize_path)), exist_ok=True)
        draw_img.save(visualize_path)

    return results
