from __future__ import annotations

import sys
from typing import Callable
from pynput import keyboard, mouse

from input.bindings import HotkeyBinding, get_active_modifiers, normalize_key
from input.click_tracker import ClickTracker


class CompositeListener:
    def __init__(self, kb_listener: keyboard.Listener, mouse_listener: mouse.Listener):
        self.kb_listener = kb_listener
        self.mouse_listener = mouse_listener

    def stop(self) -> None:
        try:
            self.kb_listener.stop()
        except Exception:
            pass
        try:
            self.mouse_listener.stop()
        except Exception:
            pass


def start_global_listener(
    hotkeys_cfg: dict,
    *,
    on_toggle: Callable[[], None],
    on_window_toggle: Callable[[], None],
    on_answer: Callable[[str], None] | Callable[[], None],
    on_copy: Callable[[str], None] | Callable[[], None],
    on_info: Callable[[str], None] | Callable[[], None],
    on_context: Callable[[str], None] | Callable[[], None] | None = None,
    on_type: Callable[[str], None] | Callable[[], None] | None = None,
    on_exit: Callable[[], None],
    commands_enabled_getter: Callable[[], bool],
    is_typing_getter: Callable[[], bool] | None = None,
    is_context_open_getter: Callable[[], bool] | None = None,
    on_cancel_typing: Callable[[], bool] | None = None,
    debug: bool = False,
) -> CompositeListener:
    b_toggle = HotkeyBinding(hotkeys_cfg.get("toggle_commands"), "l")
    b_window = HotkeyBinding(hotkeys_cfg.get("window_visibility"), "k")
    b_answer = HotkeyBinding(hotkeys_cfg.get("answer_key"), "p")
    b_copy = HotkeyBinding(hotkeys_cfg.get("copy_key"), "o")
    b_info = HotkeyBinding(hotkeys_cfg.get("info_key"), "i")
    b_context = HotkeyBinding(hotkeys_cfg.get("context_key"), ";")
    b_type = HotkeyBinding(hotkeys_cfg.get("type_key"), "t")

    click_tracker = ClickTracker(max_interval=0.45)

    def _invoke(cb: Callable[..., None], key_str: str) -> None:
        try:
            cb(key_str)
        except TypeError:
            cb()

    def _handle_trigger(trigger: str) -> None:
        if is_context_open_getter and is_context_open_getter():
            return

        mods = get_active_modifiers()
        if debug:
            print(f"[hotkey debug] trigger='{trigger}', mods={mods}", flush=True)

        if b_toggle.matches(trigger, mods):
            on_toggle()
            return

        if b_window.matches(trigger, mods):
            if not commands_enabled_getter():
                return
            on_window_toggle()
            return

        if not commands_enabled_getter():
            return

        if b_answer.matches(trigger, mods):
            print(f"{b_answer} is pressed", flush=True)
            _invoke(on_answer, str(b_answer))
        elif b_copy.matches(trigger, mods):
            print(f"{b_copy} is pressed", flush=True)
            _invoke(on_copy, str(b_copy))
        elif b_info.matches(trigger, mods):
            print(f"{b_info} is pressed", flush=True)
            _invoke(on_info, str(b_info))
        elif b_context.matches(trigger, mods):
            print(f"{b_context} is pressed", flush=True)
            if on_context:
                _invoke(on_context, str(b_context))
        elif b_type.matches(trigger, mods):
            print(f"{b_type} is pressed", flush=True)
            if on_type:
                _invoke(on_type, str(b_type))

    def on_key_press(key: keyboard.Key | keyboard.KeyCode) -> bool | None:
        char = getattr(key, "char", None)
        vk = getattr(key, "vk", None)
        if char == "\x11" or ((vk == 0x51 or (char and char.lower() == "q")) and "ctrl" in get_active_modifiers()):
            print("Ctrl+Q pressed, exiting...", flush=True)
            on_exit()
            return False

        if is_typing_getter and is_typing_getter():
            if key == keyboard.Key.esc and on_cancel_typing:
                on_cancel_typing()
            return

        norm = normalize_key(key)
        if norm:
            _handle_trigger(norm)

    def on_mouse_click(x, y, button, pressed) -> None:
        if not pressed:
            return
        btn_name = getattr(button, "name", str(button)).lower()
        mods = get_active_modifiers()
        triggers = click_tracker.register_click(btn_name, mods)
        for trig in triggers:
            _handle_trigger(trig)

    def on_mouse_scroll(x, y, dx, dy) -> None:
        if dy > 0:
            _handle_trigger("wheel_up")
        elif dy < 0:
            _handle_trigger("wheel_down")

    kb_listener = keyboard.Listener(on_press=on_key_press)
    kb_listener.start()

    mouse_listener = mouse.Listener(on_click=on_mouse_click, on_scroll=on_mouse_scroll)
    mouse_listener.start()

    print(
        f"Hotkeys loaded: answer={b_answer} | copy={b_copy} | type={b_type} | info={b_info} | context={b_context} | toggle={b_toggle} | window={b_window}",
        flush=True,
    )
    print(f"Listening globally for toggle '{b_toggle}' (Ctrl+C or Ctrl+Q to exit)...", flush=True)
    return CompositeListener(kb_listener, mouse_listener)
