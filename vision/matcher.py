from __future__ import annotations

import difflib
import re
from dataclasses import dataclass

from vision.normalizer import normalize_text_for_match


@dataclass(frozen=True)
class BBox:
    x: int
    y: int
    w: int
    h: int

    def normalized(self) -> BBox:
        x, y, w, h = self.x, self.y, self.w, self.h
        if w < 0:
            x += w
            w = -w
        if h < 0:
            y += h
            h = -h
        return BBox(int(x), int(y), int(w), int(h))

    def clamp_point(self, px: int, py: int) -> tuple[int, int]:
        b = self.normalized()
        min_x = b.x
        min_y = b.y
        max_x = b.x + max(b.w - 1, 0)
        max_y = b.y + max(b.h - 1, 0)
        return (max(min_x, min(px, max_x)), max(min_y, min(py, max_y)))


def merge_bboxes(bboxes: list[tuple[int, int, int, int]]) -> tuple[int, int, int, int]:
    min_x = min(b[0] for b in bboxes)
    min_y = min(b[1] for b in bboxes)
    max_x = max(b[0] + b[2] for b in bboxes)
    max_y = max(b[1] + b[3] for b in bboxes)
    return (min_x, min_y, max_x - min_x, max_y - min_y)


def bbox_for_contains(
    ocr_results: list[dict],
    needle: str,
    strict: bool = False,
) -> tuple[int, int, int, int] | None:
    if not needle or not ocr_results:
        return None

    raw_needle = needle.strip()
    norm_needle = normalize_text_for_match(raw_needle)
    if not norm_needle:
        return None

    # Handle very short needles (e.g. "5", "a", "no", "yes") safely
    if len(norm_needle) <= 3:
        for item in ocr_results:
            raw_t = item.get("text", "").strip()
            norm_t = normalize_text_for_match(raw_t)
            # Prevent matching against long question texts/headers containing numbers
            if len(norm_t) > 12:
                continue
            if norm_needle == norm_t or norm_needle == raw_t.lower():
                return item["bbox"]
            pattern = r'(?<![0-9/])' + re.escape(norm_needle) + r'(?![0-9/])'
            if re.search(pattern, norm_t) or re.search(pattern, raw_t.lower()):
                return item["bbox"]
        return None

    # Pass 1: Check single chunks
    for item in ocr_results:
        raw_t = item.get("text", "").strip()
        norm_t = normalize_text_for_match(raw_t)
        if not norm_t:
            continue
        if norm_needle == norm_t:
            return item["bbox"]
        if norm_needle in norm_t:
            return item["bbox"]
        if len(norm_t) >= 12 and norm_t in norm_needle and (len(norm_t) / len(norm_needle) >= 0.45):
            return item["bbox"]

    # Pass 2: Multi-chunk sliding window (1 to 10 chunks)
    n_items = len(ocr_results)
    best_score = 0.0
    best_bbox = None
    needle_words = set(re.findall(r'\w+', norm_needle))

    for i in range(n_items):
        combined_texts: list[str] = []
        combined_bboxes: list[tuple[int, int, int, int]] = []
        for k in range(1, min(11, n_items - i + 1)):
            chunk = ocr_results[i + k - 1]
            txt = chunk.get("text", "").strip()
            if not txt:
                continue
            combined_texts.append(txt)
            combined_bboxes.append(chunk["bbox"])

            combined_str = " ".join(combined_texts)
            norm_combined = normalize_text_for_match(combined_str)

            # Check exact containment in combined window
            if norm_needle in norm_combined or (len(norm_combined) >= 15 and norm_combined in norm_needle and len(norm_combined) / len(norm_needle) >= 0.7):
                if len(combined_bboxes) > 1 and combined_bboxes[0][2] < 35:
                    return combined_bboxes[1]
                return combined_bboxes[0]

            # Sequence similarity
            sim = difflib.SequenceMatcher(None, norm_needle, norm_combined).ratio()

            if needle_words:
                comb_words = set(re.findall(r'\w+', norm_combined))
                overlap = len(needle_words & comb_words) / len(needle_words)
                score = 0.55 * sim + 0.45 * overlap
            else:
                score = sim

            if score > best_score:
                best_score = score
                if len(combined_bboxes) > 1 and combined_bboxes[0][2] < 35:
                    best_bbox = combined_bboxes[1]
                else:
                    best_bbox = combined_bboxes[0]

    threshold = 0.65 if len(norm_needle) > 25 else 0.72
    if best_score >= threshold and best_bbox is not None:
        return best_bbox

    return None
