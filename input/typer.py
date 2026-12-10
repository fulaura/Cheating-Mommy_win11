from __future__ import annotations

import ctypes
import math
import os
import queue
import random
import threading
import time
from typing import Any, Callable

if os.name == "nt":
    import ctypes.wintypes

from core.config import resolve_range

INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004
MAPVK_VK_TO_VSC = 0

VK_BACK = 0x08
VK_TAB = 0x09
VK_RETURN = 0x0D
VK_SHIFT = 0x10
VK_CONTROL = 0x11
VK_MENU = 0x12
VK_CAPITAL = 0x14
VK_ESCAPE = 0x1B
VK_LWIN = 0x5B
VK_RWIN = 0x5C
VK_LSHIFT = 0xA0

WH_KEYBOARD_LL = 13
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_SYSKEYDOWN = 0x0104
WM_SYSKEYUP = 0x0105
WM_QUIT = 0x0012

SCAN_BACK = 0x0E
SCAN_TAB = 0x0F
SCAN_RETURN = 0x1C
SCAN_LSHIFT = 0x2A

SYNTHETIC_EXTRA_INFO = 0x434D5459

_PASSTHROUGH_VKS: frozenset[int] = frozenset(
    {
        VK_SHIFT,
        VK_CONTROL,
        VK_MENU,
        VK_CAPITAL,
        VK_LWIN,
        VK_RWIN,
        0x5D,  # VK_APPS
        0x90,  # VK_NUMLOCK
        0x91,  # VK_SCROLL
        0xA0,  # VK_LSHIFT
        0xA1,  # VK_RSHIFT
        0xA2,  # VK_LCONTROL
        0xA3,  # VK_RCONTROL
        0xA4,  # VK_LMENU
        0xA5,  # VK_RMENU
        0x2D,  # VK_INSERT
        0x2E,  # VK_DELETE
        *range(0x21, 0x29),  # PageUp, PageDown, End, Home, Arrows
        *range(0x70, 0x88),  # F1-F24
    }
)

_QWERTY_NEIGHBORS: dict[str, str] = {
    "a": "qwsz",
    "b": "vghn",
    "c": "xdfv",
    "d": "serfcx",
    "e": "wsdr",
    "f": "drtgvc",
    "g": "ftyhbv",
    "h": "gyujnb",
    "i": "ujko",
    "j": "huikmn",
    "k": "jiolm",
    "l": "kop",
    "m": "njk",
    "n": "bhjm",
    "o": "iklp",
    "p": "ol",
    "q": "wa",
    "r": "edft",
    "s": "awedxz",
    "t": "rfgy",
    "u": "yhji",
    "v": "cfgb",
    "w": "qase",
    "x": "zsdc",
    "y": "tghu",
    "z": "asx",
}

_RU_NEIGHBORS: dict[str, str] = {
    "а": "фпыв",
    "б": "июь",
    "в": "уапы",
    "г": "ншро",
    "д": "лжюб",
    "е": "кнпи",
    "ж": "дэл",
    "з": "хщш",
    "и": "тмса",
    "й": "цф",
    "к": "уем",
    "л": "одб",
    "м": "ист",
    "н": "егт",
    "о": "рлд",
    "п": "аро",
    "р": "огт",
    "с": "мив",
    "т": "ьим",
    "у": "цкв",
    "ф": "йыа",
    "х": "зъ",
    "ц": "йуф",
    "ч": "ясы",
    "ш": "гщл",
    "щ": "шзд",
    "ъ": "х",
    "ы": "фвач",
    "ь": "тб",
    "э": "ж",
    "ю": "бд",
    "я": "фыч",
}


if os.name == "nt":
    ULONG_PTR = ctypes.c_uint64 if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_uint32

    class _MOUSEINPUT(ctypes.Structure):
        _fields_ = [
            ("dx", ctypes.wintypes.LONG),
            ("dy", ctypes.wintypes.LONG),
            ("mouseData", ctypes.wintypes.DWORD),
            ("dwFlags", ctypes.wintypes.DWORD),
            ("time", ctypes.wintypes.DWORD),
            ("dwExtraInfo", ULONG_PTR),
        ]

    class _KEYBDINPUT(ctypes.Structure):
        _fields_ = [
            ("wVk", ctypes.wintypes.WORD),
            ("wScan", ctypes.wintypes.WORD),
            ("dwFlags", ctypes.wintypes.DWORD),
            ("time", ctypes.wintypes.DWORD),
            ("dwExtraInfo", ULONG_PTR),
        ]

    class _HARDWAREINPUT(ctypes.Structure):
        _fields_ = [
            ("uMsg", ctypes.wintypes.DWORD),
            ("wParamL", ctypes.wintypes.WORD),
            ("wParamH", ctypes.wintypes.WORD),
        ]

    class _INPUT_UNION(ctypes.Union):
        _fields_ = [
            ("mi", _MOUSEINPUT),
            ("ki", _KEYBDINPUT),
            ("hi", _HARDWAREINPUT),
        ]

    class _INPUT(ctypes.Structure):
        _anonymous_ = ("union",)
        _fields_ = [
            ("type", ctypes.wintypes.DWORD),
            ("union", _INPUT_UNION),
        ]

    class _KBDLLHOOKSTRUCT(ctypes.Structure):
        _fields_ = [
            ("vkCode", ctypes.wintypes.DWORD),
            ("scanCode", ctypes.wintypes.DWORD),
            ("flags", ctypes.wintypes.DWORD),
            ("time", ctypes.wintypes.DWORD),
            ("dwExtraInfo", ULONG_PTR),
        ]

    _LRESULT = ctypes.c_ssize_t
    _LOWLEVEL_KB_PROC = ctypes.WINFUNCTYPE(
        _LRESULT,
        ctypes.c_int,
        ctypes.wintypes.WPARAM,
        ctypes.wintypes.LPARAM,
    )
else:
    class _INPUT(ctypes.Structure):  # pragma: no cover - non-Windows placeholder
        _fields_ = [("type", ctypes.c_uint32)]

    class _KBDLLHOOKSTRUCT(ctypes.Structure):  # pragma: no cover - non-Windows placeholder
        _fields_ = [("vkCode", ctypes.c_uint32)]


_USER32: Any = None


def _get_user32() -> Any:
    """Lazily binds Win32 user32 input functions with explicit signatures."""
    global _USER32
    if _USER32 is not None or os.name != "nt":
        return _USER32

    u32 = ctypes.WinDLL("user32", use_last_error=True)
    u32.SendInput.argtypes = [
        ctypes.wintypes.UINT,
        ctypes.POINTER(_INPUT),
        ctypes.c_int,
    ]
    u32.SendInput.restype = ctypes.wintypes.UINT

    u32.GetForegroundWindow.argtypes = []
    u32.GetForegroundWindow.restype = ctypes.wintypes.HWND

    u32.GetWindowThreadProcessId.argtypes = [
        ctypes.wintypes.HWND,
        ctypes.POINTER(ctypes.wintypes.DWORD),
    ]
    u32.GetWindowThreadProcessId.restype = ctypes.wintypes.DWORD

    u32.GetKeyboardLayout.argtypes = [ctypes.wintypes.DWORD]
    u32.GetKeyboardLayout.restype = ctypes.wintypes.HKL

    u32.VkKeyScanExW.argtypes = [ctypes.wintypes.WCHAR, ctypes.wintypes.HKL]
    u32.VkKeyScanExW.restype = ctypes.c_short

    u32.MapVirtualKeyExW.argtypes = [
        ctypes.wintypes.UINT,
        ctypes.wintypes.UINT,
        ctypes.wintypes.HKL,
    ]
    u32.MapVirtualKeyExW.restype = ctypes.wintypes.UINT

    u32.GetAsyncKeyState.argtypes = [ctypes.c_int]
    u32.GetAsyncKeyState.restype = ctypes.c_short

    u32.GetKeyState.argtypes = [ctypes.c_int]
    u32.GetKeyState.restype = ctypes.c_short

    u32.SetWindowsHookExW.argtypes = [
        ctypes.c_int,
        _LOWLEVEL_KB_PROC,
        ctypes.wintypes.HINSTANCE,
        ctypes.wintypes.DWORD,
    ]
    u32.SetWindowsHookExW.restype = ctypes.wintypes.HANDLE

    u32.UnhookWindowsHookEx.argtypes = [ctypes.wintypes.HANDLE]
    u32.UnhookWindowsHookEx.restype = ctypes.wintypes.BOOL

    u32.CallNextHookEx.argtypes = [
        ctypes.wintypes.HANDLE,
        ctypes.c_int,
        ctypes.wintypes.WPARAM,
        ctypes.wintypes.LPARAM,
    ]
    u32.CallNextHookEx.restype = _LRESULT

    u32.GetMessageW.argtypes = [
        ctypes.POINTER(ctypes.wintypes.MSG),
        ctypes.wintypes.HWND,
        ctypes.wintypes.UINT,
        ctypes.wintypes.UINT,
    ]
    u32.GetMessageW.restype = ctypes.wintypes.BOOL

    u32.PostThreadMessageW.argtypes = [
        ctypes.wintypes.DWORD,
        ctypes.wintypes.UINT,
        ctypes.wintypes.WPARAM,
        ctypes.wintypes.LPARAM,
    ]
    u32.PostThreadMessageW.restype = ctypes.wintypes.BOOL

    u32.SetTimer.argtypes = [
        ctypes.wintypes.HWND,
        ctypes.c_size_t,
        ctypes.wintypes.UINT,
        ctypes.c_void_p,
    ]
    u32.SetTimer.restype = ctypes.c_size_t

    u32.KillTimer.argtypes = [ctypes.wintypes.HWND, ctypes.c_size_t]
    u32.KillTimer.restype = ctypes.wintypes.BOOL

    _USER32 = u32
    return _USER32


def _sleep_cancelable(seconds: float, cancel_event: threading.Event | None) -> bool:
    """Sleeps for `seconds`; returns True immediately if `cancel_event` is set."""
    if seconds <= 0:
        return bool(cancel_event and cancel_event.is_set())
    if cancel_event is not None:
        return cancel_event.wait(seconds)
    time.sleep(seconds)
    return False


def _make_key_input(vk: int, scan: int, flags: int) -> _INPUT:
    inp = _INPUT()
    inp.type = INPUT_KEYBOARD
    inp.ki.wVk = int(vk) & 0xFFFF
    inp.ki.wScan = int(scan) & 0xFFFF
    inp.ki.dwFlags = int(flags)
    inp.ki.time = 0
    inp.ki.dwExtraInfo = SYNTHETIC_EXTRA_INFO
    return inp


def _send_inputs(items: list[_INPUT]) -> int:
    if os.name != "nt" or not items:
        return 0
    u32 = _get_user32()
    arr = (_INPUT * len(items))(*items)
    return int(u32.SendInput(len(items), arr, ctypes.sizeof(_INPUT)))


def _get_foreground_hkl() -> int | None:
    if os.name != "nt":
        return None
    u32 = _get_user32()
    hwnd = u32.GetForegroundWindow()
    tid = u32.GetWindowThreadProcessId(hwnd, None) if hwnd else 0
    return u32.GetKeyboardLayout(tid)


def _tap_vk(
    vk: int,
    scan: int,
    dwell_s: float,
    cancel_event: threading.Event | None,
) -> bool:
    """Presses and releases a virtual key cleanly; returns False if cancelled."""
    _send_inputs([_make_key_input(vk, scan, 0)])
    cancelled = _sleep_cancelable(dwell_s, cancel_event)
    _send_inputs([_make_key_input(vk, scan, KEYEVENTF_KEYUP)])
    return not cancelled


def _send_unicode_char(
    ch: str,
    dwell_s: float,
    cancel_event: threading.Event | None,
) -> bool:
    """Sends any Unicode character (including Cyrillic/Kazakh/symbols) via KEYEVENTF_UNICODE."""
    raw = ch.encode("utf-16-le")
    units = [int.from_bytes(raw[i : i + 2], "little") for i in range(0, len(raw), 2)]
    downs = [_make_key_input(0, unit, KEYEVENTF_UNICODE) for unit in units]
    ups = [_make_key_input(0, unit, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP) for unit in reversed(units)]
    _send_inputs(downs)
    cancelled = _sleep_cancelable(dwell_s, cancel_event)
    _send_inputs(ups)
    return not cancelled


def _send_char(
    ch: str,
    hkl: int | None,
    dwell_s: float,
    cancel_event: threading.Event | None,
) -> bool:
    """Sends one character using the active layout scan code when possible, else Unicode."""
    if ch == "\b":
        return _tap_vk(VK_BACK, SCAN_BACK, dwell_s, cancel_event)
    if ch == "\n":
        return _tap_vk(VK_RETURN, SCAN_RETURN, dwell_s, cancel_event)
    if ch == "\t":
        return _tap_vk(VK_TAB, SCAN_TAB, dwell_s, cancel_event)

    if os.name == "nt" and hkl is not None and len(ch) == 1 and ord(ch) <= 0xFFFF:
        u32 = _get_user32()
        phys_shift = bool(int(u32.GetAsyncKeyState(VK_SHIFT)) & 0x8000)
        caps_on = ch.isalpha() and bool(int(u32.GetKeyState(VK_CAPITAL)) & 1)
        if not phys_shift and not caps_on:
            res = int(u32.VkKeyScanExW(ch, hkl))
            if res != -1:
                vk = res & 0xFF
                shift_state = (res >> 8) & 0xFF
                if shift_state in (0, 1):
                    scan = int(u32.MapVirtualKeyExW(vk, MAPVK_VK_TO_VSC, hkl))
                    if scan > 0:
                        if shift_state == 0:
                            return _tap_vk(vk, scan, dwell_s, cancel_event)

                        _send_inputs([_make_key_input(VK_LSHIFT, SCAN_LSHIFT, 0)])
                        try:
                            if _sleep_cancelable(random.uniform(0.012, 0.030), cancel_event):
                                return False
                            ok = _tap_vk(vk, scan, dwell_s, cancel_event)
                            if not ok:
                                return False
                            _sleep_cancelable(random.uniform(0.008, 0.020), cancel_event)
                            return True
                        finally:
                            _send_inputs([_make_key_input(VK_LSHIFT, SCAN_LSHIFT, KEYEVENTF_KEYUP)])

    return _send_unicode_char(ch, dwell_s, cancel_event)


def _pick_neighbor_typo(ch: str) -> str | None:
    pool = _QWERTY_NEIGHBORS.get(ch) or _RU_NEIGHBORS.get(ch)
    if not pool:
        return None
    return random.choice(pool)


def _parse_bounds(
    value: object,
    default_low: float,
    default_high: float,
    min_v: float,
    max_v: float,
) -> tuple[float, float]:
    """Parses a scalar or [min, max] range into clamped (low, high) swing bounds."""
    if isinstance(value, (list, tuple)) and len(value) >= 2:
        try:
            low = float(value[0])
            high = float(value[1])
            if low > high:
                low, high = high, low
            return (
                max(min_v, min(max_v, low)),
                max(min_v, min(max_v, high)),
            )
        except (TypeError, ValueError):
            return (default_low, default_high)

    scalar_val = value[0] if (isinstance(value, (list, tuple)) and len(value) == 1) else value
    try:
        mid = max(min_v, min(max_v, float(scalar_val)))
        return (
            max(min_v, mid * 0.85),
            min(max_v, mid * 1.15),
        )
    except (TypeError, ValueError):
        return (default_low, default_high)


def _plan_word_mistakes(
    text: str,
    word_mistake_rate: float,
) -> dict[int, tuple[str, int, str]]:
    """Plans realistic word-level mistakes (wrong slice, span length, correct slice) keyed by start index."""
    if word_mistake_rate <= 0.0 or len(text) < 4:
        return {}

    plans: dict[int, tuple[str, int, str]] = {}
    i = 0
    n = len(text)
    just_planned = False

    while i < n:
        if text[i].islower() and (text[i] in _QWERTY_NEIGHBORS or text[i] in _RU_NEIGHBORS):
            w_start = i
            while i < n and text[i].islower() and (text[i] in _QWERTY_NEIGHBORS or text[i] in _RU_NEIGHBORS):
                i += 1
            w_len = i - w_start
            if w_len >= 4 and not just_planned and random.random() < word_mistake_rate:
                word = text[w_start:i]
                m = random.randint(1, w_len - 2)
                use_transpose = (
                    random.random() < 0.45
                    and m + 1 < w_len
                    and word[m] != word[m + 1]
                )
                if use_transpose:
                    overshoot = random.randint(0, min(2, max(0, w_len - m - 2)))
                    span_len = min(2 + overshoot, w_len - m)
                    wrong_slice = word[m + 1] + word[m] + word[m + 2 : m + span_len]
                    correct_slice = word[m : m + span_len]
                    plans[w_start + m] = (wrong_slice, span_len, correct_slice)
                    just_planned = True
                else:
                    wch = _pick_neighbor_typo(word[m])
                    if wch is not None:
                        overshoot = random.randint(1, max(1, min(3, w_len - m - 1)))
                        span_len = min(1 + overshoot, w_len - m)
                        wrong_slice = wch + word[m + 1 : m + span_len]
                        correct_slice = word[m : m + span_len]
                        plans[w_start + m] = (wrong_slice, span_len, correct_slice)
                        just_planned = True
                    else:
                        just_planned = False
            else:
                just_planned = False
        else:
            i += 1

    return plans


def type_text_natural(
    text: str,
    *,
    typing_cfg: dict[str, Any] | None = None,
    cancel_event: threading.Event | None = None,
    _send_char_fn: Callable[[str, int | None, float, threading.Event | None], bool] | None = None,
    _on_wpm_sample: Callable[[float], None] | None = None,
) -> bool:
    """
    Types `text` naturally using dynamically swinging WPM, humanized dwell/flight timing,
    layout scan codes + Unicode fallback, single-key typos and word-level mistake corrections,
    and immediate cancellation support. Returns True if finished normally, False if cancelled.
    """
    normalized = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    if not normalized:
        return True

    cfg = typing_cfg if isinstance(typing_cfg, dict) else {}
    wpm_min, wpm_max = _parse_bounds(cfg.get("wpm", [55, 80]), 55.0, 80.0, 15.0, 250.0)

    try:
        typo_rate = max(0.0, min(0.2, float(cfg.get("typo_rate", 0.015))))
    except (TypeError, ValueError):
        typo_rate = 0.015

    try:
        word_mistake_rate = max(0.0, min(0.5, float(cfg.get("word_mistake_rate", 0.06))))
    except (TypeError, ValueError):
        word_mistake_rate = 0.06

    try:
        start_delay = max(0.0, min(2.0, float(cfg.get("start_delay", 0.15))))
    except (TypeError, ValueError):
        start_delay = 0.15

    if _sleep_cancelable(start_delay, cancel_event):
        return False

    send_fn = _send_char_fn or _send_char
    hkl = None if _send_char_fn is not None else _get_foreground_hkl()

    wave_phase = random.uniform(0.0, math.tau)
    wave_freq = random.uniform(0.20, 0.38)
    drift_norm = random.uniform(0.2, 0.8)
    current_wpm = random.uniform(wpm_min, wpm_max)

    def _next_interval(prev_ch: str) -> float:
        nonlocal wave_phase, drift_norm, current_wpm
        wave_phase += wave_freq + random.uniform(-0.04, 0.05)
        drift_step = 0.24 if prev_ch in " \n.,!?;:" else 0.12
        drift_norm = max(0.0, min(1.0, drift_norm + random.uniform(-drift_step, drift_step)))
        wave_norm = 0.5 + 0.5 * math.sin(wave_phase)
        target_norm = max(0.0, min(1.0, 0.55 * wave_norm + 0.45 * drift_norm))
        target_wpm = wpm_min + (wpm_max - wpm_min) * target_norm
        current_wpm += (target_wpm - current_wpm) * 0.34
        current_wpm = max(wpm_min, min(wpm_max, current_wpm))
        if _on_wpm_sample is not None:
            _on_wpm_sample(current_wpm)
        return 60.0 / (current_wpm * 5.0)

    def _sample_dwell(interval_s: float) -> float:
        dwell_ms = max(8.0, resolve_range(cfg.get("dwell_ms", [40, 85]), 60.0))
        return min(dwell_ms / 1000.0, interval_s * 0.55)

    def _flight_after(ch: str, next_ch: str | None, interval_s: float, dwell_s: float) -> float:
        base_flight = max(0.012, interval_s - dwell_s)
        variance = max(0.45, min(2.1, random.lognormvariate(0.0, 0.25)))
        flight_s = base_flight * variance
        if next_ch is not None and next_ch == ch:
            flight_s *= 0.8
        if ch == " ":
            word_ms = max(0.0, resolve_range(cfg.get("word_pause_ms", [35, 110]), 65.0))
            flight_s += word_ms / 1000.0
            if random.random() < 0.04:
                flight_s += random.uniform(0.16, 0.36)
        elif ch in ".,!?;:\n":
            punct_ms = max(0.0, resolve_range(cfg.get("punctuation_pause_ms", [120, 280]), 180.0))
            flight_s += punct_ms / 1000.0
        return flight_s

    word_plans = _plan_word_mistakes(normalized, word_mistake_rate)
    length = len(normalized)
    just_made_typo = False
    idx = 0

    while idx < length:
        if cancel_event is not None and cancel_event.is_set():
            return False

        ch = normalized[idx]

        # Word-level mistake + overshoot + backspace fix
        if idx in word_plans:
            wrong_slice, span_len, correct_slice = word_plans[idx]
            just_made_typo = True

            for w_idx, wch in enumerate(wrong_slice):
                if cancel_event is not None and cancel_event.is_set():
                    return False
                interval_s = _next_interval(wch)
                dwell_s = _sample_dwell(interval_s)
                if not send_fn(wch, hkl, dwell_s, cancel_event):
                    return False
                if w_idx + 1 < len(wrong_slice):
                    next_w = wrong_slice[w_idx + 1]
                    if _sleep_cancelable(_flight_after(wch, next_w, interval_s, dwell_s), cancel_event):
                        return False

            if _sleep_cancelable(random.uniform(0.15, 0.30), cancel_event):
                return False

            for _ in range(len(wrong_slice)):
                if cancel_event is not None and cancel_event.is_set():
                    return False
                if not send_fn("\b", hkl, random.uniform(0.025, 0.045), cancel_event):
                    return False
                if _sleep_cancelable(random.uniform(0.055, 0.105), cancel_event):
                    return False

            if _sleep_cancelable(random.uniform(0.07, 0.14), cancel_event):
                return False

            for c_idx, cch in enumerate(correct_slice):
                if cancel_event is not None and cancel_event.is_set():
                    return False
                interval_s = _next_interval(cch)
                dwell_s = _sample_dwell(interval_s)
                if not send_fn(cch, hkl, dwell_s, cancel_event):
                    return False
                global_pos = idx + c_idx
                if global_pos < length - 1:
                    next_ch = normalized[global_pos + 1]
                    if _sleep_cancelable(_flight_after(cch, next_ch, interval_s, dwell_s), cancel_event):
                        return False

            idx += span_len
            continue

        # Normal single character (+ occasional single-char immediate typo)
        interval_s = _next_interval(ch)
        dwell_s = _sample_dwell(interval_s)

        can_typo = (
            typo_rate > 0.0
            and not just_made_typo
            and length >= 4
            and 0 < idx < length - 1
            and ch.islower()
        )
        typo_ch = _pick_neighbor_typo(ch) if (can_typo and random.random() < typo_rate) else None

        if typo_ch is not None:
            just_made_typo = True
            if not send_fn(typo_ch, hkl, dwell_s, cancel_event):
                return False
            if _sleep_cancelable(random.uniform(0.11, 0.23), cancel_event):
                return False
            if not send_fn("\b", hkl, dwell_s * 0.85, cancel_event):
                return False
            if _sleep_cancelable(random.uniform(0.06, 0.13), cancel_event):
                return False
        else:
            just_made_typo = False

        if not send_fn(ch, hkl, dwell_s, cancel_event):
            return False

        if idx >= length - 1:
            break

        flight_s = _flight_after(ch, normalized[idx + 1], interval_s, dwell_s)
        if _sleep_cancelable(flight_s, cancel_event):
            return False
        idx += 1

    return True


class GuidedTypingSession:
    """Tracks character progress and physical key suppression during guided typing."""

    def __init__(self, text: str) -> None:
        normalized = (text or "").replace("\r\n", "\n").replace("\r", "\n")
        self.chars: list[str] = list(normalized)
        self.idx: int = 0
        self.cancelled: bool = False
        self.suppressed_vks: set[int] = set()

    def is_complete(self) -> bool:
        return self.idx >= len(self.chars)

    def pop_next_char(self) -> str | None:
        if self.idx >= len(self.chars):
            return None
        ch = self.chars[self.idx]
        self.idx += 1
        return ch

    def step_back(self) -> None:
        if self.idx > 0:
            self.idx -= 1

    def classify_key_event(
        self,
        msg: int,
        vk: int,
        extra_info: int,
        ctrl_alt_win_held: bool,
    ) -> tuple[bool, str | None]:
        """Returns (should_suppress, action) for a low-level keyboard event."""
        if extra_info == SYNTHETIC_EXTRA_INFO:
            return (False, None)

        if msg in (WM_KEYUP, WM_SYSKEYUP):
            if vk in self.suppressed_vks:
                self.suppressed_vks.discard(vk)
                return (True, None)
            return (False, None)

        if msg not in (WM_KEYDOWN, WM_SYSKEYDOWN):
            return (False, None)

        if vk == VK_ESCAPE:
            self.suppressed_vks.add(vk)
            self.cancelled = True
            return (True, "cancel")

        if ctrl_alt_win_held or vk in _PASSTHROUGH_VKS:
            return (False, None)

        if vk == VK_BACK:
            return (False, "back")

        self.suppressed_vks.add(vk)
        return (True, "step")


def type_text_guided(
    text: str,
    *,
    typing_cfg: dict[str, Any] | None = None,
    cancel_event: threading.Event | None = None,
    _send_char_fn: Callable[[str, int | None, float, threading.Event | None], bool] | None = None,
) -> bool:
    """
    Ignores physical key presses (except Esc to cancel, Backspace to step back,
    and modifier/navigation shortcuts) and emits the next correct character on
    each keypress until complete. Returns True if finished, False if cancelled.
    """
    session = GuidedTypingSession(text)
    if session.is_complete():
        return True

    if os.name != "nt":
        return False

    u32 = _get_user32()
    kernel32 = ctypes.windll.kernel32
    kernel32.GetCurrentThreadId.argtypes = []
    kernel32.GetCurrentThreadId.restype = ctypes.wintypes.DWORD

    action_q: queue.Queue[str] = queue.Queue()
    ready_ev = threading.Event()
    stop_ev = threading.Event()
    hook_state: dict[str, Any] = {"tid": 0, "ok": False}

    def _hook_thread() -> None:
        hook_state["tid"] = int(kernel32.GetCurrentThreadId())

        def _proc(n_code: int, w_param: int, l_param: int) -> int:
            if n_code >= 0 and l_param:
                info = ctypes.cast(l_param, ctypes.POINTER(_KBDLLHOOKSTRUCT)).contents
                msg = int(w_param)
                vk = int(info.vkCode)
                extra = int(info.dwExtraInfo)
                mod_held = bool(
                    (int(u32.GetAsyncKeyState(VK_CONTROL)) & 0x8000)
                    or (int(u32.GetAsyncKeyState(VK_MENU)) & 0x8000)
                    or (int(u32.GetAsyncKeyState(VK_LWIN)) & 0x8000)
                    or (int(u32.GetAsyncKeyState(VK_RWIN)) & 0x8000)
                )
                suppress, act = session.classify_key_event(msg, vk, extra, mod_held)
                if act is not None:
                    action_q.put(act)
                if suppress:
                    return 1
            return int(u32.CallNextHookEx(None, n_code, w_param, l_param))

        cb_ref = _LOWLEVEL_KB_PROC(_proc)
        hhook = u32.SetWindowsHookExW(WH_KEYBOARD_LL, cb_ref, None, 0)
        timer_id = u32.SetTimer(None, 0, 80, None) if hhook else 0
        hook_state["ok"] = bool(hhook)
        ready_ev.set()

        if not hhook:
            return

        msg_buf = ctypes.wintypes.MSG()
        try:
            while not stop_ev.is_set() and not (cancel_event and cancel_event.is_set()):
                ret = int(u32.GetMessageW(ctypes.byref(msg_buf), None, 0, 0))
                if ret <= 0:
                    break
        finally:
            if timer_id:
                u32.KillTimer(None, timer_id)
            u32.UnhookWindowsHookEx(hhook)
            del cb_ref

    worker = threading.Thread(target=_hook_thread, name="cm_guided_kb", daemon=True)
    worker.start()
    ready_ev.wait(timeout=2.0)

    if not hook_state["ok"]:
        stop_ev.set()
        return False

    send_fn = _send_char_fn or _send_char
    completed = False

    try:
        while not (cancel_event and cancel_event.is_set()):
            try:
                act = action_q.get(timeout=0.1)
            except queue.Empty:
                continue

            if act == "cancel":
                completed = False
                break
            if act == "back":
                session.step_back()
                continue
            if act == "step":
                ch = session.pop_next_char()
                if ch is None:
                    completed = True
                    break
                hkl = None if _send_char_fn is not None else _get_foreground_hkl()
                dwell_s = random.uniform(0.015, 0.032)
                if not send_fn(ch, hkl, dwell_s, cancel_event):
                    completed = False
                    break
                if session.is_complete():
                    completed = True
                    break
    finally:
        stop_ev.set()
        tid = int(hook_state.get("tid") or 0)
        if tid:
            try:
                u32.PostThreadMessageW(tid, WM_QUIT, 0, 0)
            except Exception:
                pass
        worker.join(timeout=1.0)

    return completed
