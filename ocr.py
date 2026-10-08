from __future__ import annotations

"""
Backward compatibility bridge.
Delegates to the modular vision.ocr_engine package.
"""

from vision.ocr_engine import (
    OCRItem,
    run_ocr as ocr,
    warmup_tesseract,
)

__all__ = ["ocr", "warmup_tesseract", "OCRItem"]
