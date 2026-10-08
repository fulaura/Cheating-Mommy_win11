from __future__ import annotations

import sys
import time
from contextlib import contextmanager
from typing import Callable

_UI_LOG_CALLBACK: Callable[[str], None] | None = None
_DEBUG_ENABLED: bool = False


def set_ui_log_callback(cb: Callable[[str], None] | None) -> None:
    global _UI_LOG_CALLBACK
    _UI_LOG_CALLBACK = cb


def set_debug_enabled(enabled: bool) -> None:
    global _DEBUG_ENABLED
    _DEBUG_ENABLED = enabled


def is_debug_enabled() -> bool:
    return _DEBUG_ENABLED


def log_ui(message: str) -> None:
    if _UI_LOG_CALLBACK:
        try:
            _UI_LOG_CALLBACK(message)
        except Exception:
            pass


def log_info(message: str) -> None:
    print(message, flush=True)


def log_debug(message: str) -> None:
    if _DEBUG_ENABLED:
        print(f"[Debug] {message}", flush=True)


def log_error(message: str) -> None:
    print(f"Error: {message}", file=sys.stderr, flush=True)


class PerfTimer:
    def __init__(self, name: str = ""):
        self.name = name
        self.start_time: float = 0.0
        self.elapsed_ms: float = 0.0

    def __enter__(self) -> PerfTimer:
        self.start_time = time.perf_counter()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.elapsed_ms = (time.perf_counter() - self.start_time) * 1000.0
        if _DEBUG_ENABLED:
            print(f"[Perf] {self.name}: {self.elapsed_ms:.1f}ms", flush=True)
