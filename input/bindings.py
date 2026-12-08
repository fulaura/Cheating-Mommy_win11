from __future__ import annotations

import ctypes
import os
from pynput import keyboard


def get_active_modifiers() -> set[str]:
    mods = set()
    if os.name == "nt":
        user32 = ctypes.windll.user32
        if user32.GetAsyncKeyState(0x11) & 0x8000:  # VK_CONTROL
            mods.add("ctrl")
        if user32.GetAsyncKeyState(0x12) & 0x8000:  # VK_MENU (Alt)
            mods.add("alt")
        if user32.GetAsyncKeyState(0x10) & 0x8000:  # VK_SHIFT
            mods.add("shift")
        if (user32.GetAsyncKeyState(0x5B) & 0x8000) or (user32.GetAsyncKeyState(0x5C) & 0x8000):  # VK_LWIN / VK_RWIN
            mods.add("win")
    return mods


def normalize_key(key: keyboard.Key | keyboard.KeyCode) -> str | None:
    if isinstance(key, keyboard.KeyCode):
        if key.vk is not None:
            if 0x41 <= key.vk <= 0x5A:
                return chr(key.vk).lower()
            if 0x30 <= key.vk <= 0x39:
                return chr(key.vk)
            if 0x70 <= key.vk <= 0x87:
                return f"f{key.vk - 0x70 + 1}"
            if 0x60 <= key.vk <= 0x69:
                return f"num{key.vk - 0x60}"
            vk_map = {
                0x20: "space",
                0x09: "tab",
                0x0D: "enter",
                0x08: "backspace",
                0x2E: "delete",
                0x2D: "insert",
                0x24: "home",
                0x23: "end",
                0x21: "pageup",
                0x22: "pagedown",
                0x26: "up",
                0x28: "down",
                0x25: "left",
                0x27: "right",
                0xBA: ";",
                0xBB: "=",
                0xBC: ",",
                0xBD: "-",
                0xBE: ".",
                0xBF: "/",
                0xC0: "`",
                0xDB: "[",
                0xDC: "\\",
                0xDD: "]",
                0xDE: "'",
            }
            if key.vk in vk_map:
                return vk_map[key.vk]

        if key.char and ord(key.char) >= 32:
            return key.char.lower()
        return None

    elif isinstance(key, keyboard.Key):
        name = key.name.lower()
        if name in (
            "ctrl", "ctrl_l", "ctrl_r",
            "alt", "alt_l", "alt_r", "alt_gr",
            "shift", "shift_l", "shift_r",
            "cmd", "cmd_l", "cmd_r"
        ):
            return None
        if name.startswith("page_"):
            return name.replace("page_", "page")
        return name

    return None


_MOUSE_ALIASES = {
    "mouse 1": "left",
    "mouse1": "left",
    "m1": "left",
    "mouse 2": "right",
    "mouse2": "right",
    "m2": "right",
    "mouse 3": "middle",
    "mouse3": "middle",
    "m3": "middle",
    "mouse 4": "x1",
    "mouse4": "x1",
    "m4": "x1",
    "mouse 5": "x2",
    "mouse5": "x2",
    "m5": "x2",
}


def _normalize_trigger(token: str) -> str:
    """Normalize mouse button aliases while preserving double_/triple_ prefixes."""
    t = token.strip().lower()
    prefix = ""
    for p in ("double_", "double ", "triple_", "triple "):
        if t.startswith(p):
            prefix = f"{p.strip().rstrip('_')}_"
            t = t[len(p):].strip()
            break
    t = _MOUSE_ALIASES.get(t, t)
    return f"{prefix}{t}" if t else token.strip().lower()


class HotkeyBinding:
    def __init__(self, raw: str | None, default: str):
        if raw is None:
            val = str(default or "").strip().lower()
        else:
            val = str(raw).strip().lower()

        if val in ("", "none", "off", "disabled", "null"):
            self.raw = ""
            self.modifiers: set[str] = set()
            self.trigger = ""
            self.disabled = True
            return

        self.disabled = False
        self.raw = val
        parts = [p.strip().lower() for p in self.raw.split("+") if p.strip()]
        self.modifiers = set()
        self.trigger = ""
        for p in parts:
            if p in ("ctrl", "control"):
                self.modifiers.add("ctrl")
            elif p in ("alt", "menu"):
                self.modifiers.add("alt")
            elif p in ("shift",):
                self.modifiers.add("shift")
            elif p in ("win", "cmd", "super"):
                self.modifiers.add("win")
            else:
                self.trigger = _normalize_trigger(p)

    def matches(self, event_trigger: str, active_mods: set[str]) -> bool:
        if self.disabled or not self.trigger:
            return False
        if self.trigger != event_trigger:
            return False
        return self.modifiers == active_mods

    def __str__(self) -> str:
        return self.raw or "none"
