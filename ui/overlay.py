from __future__ import annotations

import re
import tkinter as tk
from typing import Any, Callable

from ui.context_window import ContextWindow
from ui.stealth import (
    hide_window,
    set_capture_exclusion,
    set_taskbar_visibility,
    show_window,
)
from ui.styles import (
    DEFAULT_BG_COLOR,
    DEFAULT_BORDER_COLOR,
    DEFAULT_BORDER_THICKNESS,
    DEFAULT_HINT_COLOR,
    DEFAULT_HINT_SIZE,
    DEFAULT_LOG_SIZE,
    DEFAULT_LOG_TEXT_COLOR,
    DEFAULT_TRANSPARENCY,
    DEFAULT_WINDOW_SIZE,
)


class OverlayWindow:
    def __init__(
        self,
        ui_cfg: dict[str, Any],
        *,
        start_hidden: bool = True,
        on_close: Callable[[], None] | None = None,
    ):
        self.ui_cfg = ui_cfg
        self.on_close = on_close
        self.history: list[str] = []
        logs_cfg = ui_cfg.get("logs", {})
        self.history_max = max(int(logs_cfg.get("history_max", 10)), 1)
        self.action_log = bool(logs_cfg.get("action_log", True))
        self.input_log = bool(logs_cfg.get("input", True))
        self.is_visible = not start_hidden

        self.root = tk.Tk()
        self.root.title("AI window")
        self.context_window = ContextWindow(self.root, ui_cfg)

        win_size = ui_cfg.get("window_size", DEFAULT_WINDOW_SIZE)
        if isinstance(win_size, (list, tuple)) and len(win_size) == 2:
            try:
                w = max(int(win_size[0]), 200)
                h = max(int(win_size[1]), 120)
                self.root.geometry(f"{w}x{h}")
            except (TypeError, ValueError):
                self.root.geometry(f"{DEFAULT_WINDOW_SIZE[0]}x{DEFAULT_WINDOW_SIZE[1]}")
        else:
            self.root.geometry(f"{DEFAULT_WINDOW_SIZE[0]}x{DEFAULT_WINDOW_SIZE[1]}")

        bg_color = str(ui_cfg.get("background_color", DEFAULT_BG_COLOR))
        self.root.configure(bg=bg_color)

        if not ui_cfg.get("header_visible", False):
            try:
                self.root.overrideredirect(True)
            except tk.TclError:
                pass

        try:
            trans = float(ui_cfg.get("transparency", DEFAULT_TRANSPARENCY))
            self.root.attributes("-alpha", max(0.1, min(trans, 1.0)))
        except (tk.TclError, ValueError, TypeError):
            pass

        if start_hidden:
            self.root.withdraw()

        border_color = str(ui_cfg.get("border_color", DEFAULT_BORDER_COLOR))
        border_thickness = max(int(ui_cfg.get("border_thickness", DEFAULT_BORDER_THICKNESS)), 0)

        list_frame = tk.Frame(self.root, bg=border_color, highlightthickness=0, bd=0)
        list_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=8)

        logs_size = int(logs_cfg.get("size", DEFAULT_LOG_SIZE))
        logs_text_color = str(logs_cfg.get("text_color", DEFAULT_LOG_TEXT_COLOR))

        self.listbox = tk.Listbox(
            list_frame,
            font=("Segoe UI", max(logs_size, 8)),
            bg=bg_color,
            fg=logs_text_color,
            highlightthickness=0,
            bd=0,
            selectbackground=border_color,
            activestyle="none",
        )
        self.listbox.pack(fill=tk.BOTH, expand=True, padx=border_thickness, pady=border_thickness)

        hint_cfg = ui_cfg.get("hint", {})
        if hint_cfg.get("visible", True):
            hint_frame = tk.Frame(self.root, bg=bg_color)
            hint_frame.pack(fill=tk.X, padx=10, pady=(0, 6))
            hint_color = str(hint_cfg.get("color", DEFAULT_HINT_COLOR))
            hint_size = int(hint_cfg.get("size", DEFAULT_HINT_SIZE))
            self.hint_label = tk.Label(
                hint_frame,
                text="k: hide/unhide | l: lock | p: ai clicks | o: ai copies | i: ai log | ;: context",
                font=("Segoe UI", max(hint_size, 7)),
                bg=bg_color,
                fg=hint_color,
                anchor="e",
                justify="right",
            )
            self.hint_label.pack(fill=tk.X)

        self.root.update()
        set_capture_exclusion(self.root.winfo_id(), hide=True)
        set_taskbar_visibility(self.root.winfo_id(), hide=True)

    def show(self) -> None:
        self.is_visible = True
        self.apply_window_pos(self.ui_cfg.get("window_pos", "mouse"))
        show_window(self.root)
        try:
            set_capture_exclusion(self.root.winfo_id(), hide=True)
            set_taskbar_visibility(self.root.winfo_id(), hide=True)
        except Exception:
            pass

    def hide(self) -> None:
        self.is_visible = False
        hide_window(self.root)

    def set_visible(self, visible: bool) -> None:
        if visible:
            self.show()
        else:
            self.hide()

    def toggle(self) -> None:
        self.set_visible(not self.is_visible)

    def on_commands_toggle(self, enabled: bool) -> None:
        pass

    def move_to_cursor(self, offset_x: int = 0, offset_y: int = 0) -> None:
        try:
            x = self.root.winfo_pointerx()
            y = self.root.winfo_pointery()
            width = self.root.winfo_width()
            height = self.root.winfo_height()
            left = max(0, x - (width // 2) + int(offset_x))
            top = max(0, y - (height // 2) + int(offset_y))
            self.root.geometry(f"+{left}+{top}")
        except tk.TclError:
            pass

    def apply_window_pos(self, value: object) -> None:
        if isinstance(value, str):
            mode = value.strip().lower()
            if mode == "mouse":
                self.move_to_cursor()
                return
            match = re.match(r"^mouse\s*([+-])\s*\(\s*(-?\d+)\s*,\s*(-?\d+)\s*\)$", mode)
            if match:
                sign, raw_x, raw_y = match.groups()
                ox = int(raw_x)
                oy = int(raw_y)
                if sign == "-":
                    ox = -ox
                    oy = -oy
                self.move_to_cursor(offset_x=ox, offset_y=oy)
            return

        if isinstance(value, (list, tuple)) and len(value) == 2:
            try:
                x = int(value[0])
                y = int(value[1])
                self.root.geometry(f"+{x}+{y}")
            except (TypeError, ValueError, tk.TclError):
                pass

    def log(self, message: str) -> None:
        def _do_log():
            try:
                self.history.append(message)
                if len(self.history) > self.history_max:
                    self.history = self.history[-self.history_max:]
                self.listbox.delete(0, tk.END)
                for item in self.history:
                    self.listbox.insert(tk.END, item)
                self.listbox.see(tk.END)
            except Exception:
                pass

        try:
            self.root.after_idle(_do_log)
        except Exception:
            pass

    def is_context_window_open(self) -> bool:
        return bool(self.context_window and self.context_window.is_open())

    def open_context_dialog(
        self,
        current_text: str = "",
        *,
        on_apply: Callable[[str], None] | None = None,
        on_reset: Callable[[], None] | None = None,
    ) -> None:
        if self.context_window:
            self.context_window._is_visible = True

        def _do_open():
            if self.context_window:
                self.context_window.show(current_text, on_apply=on_apply, on_reset=on_reset)

        try:
            self.root.after(0, _do_open)
        except Exception:
            pass

    def toggle_context_dialog(
        self,
        current_text: str = "",
        *,
        on_apply: Callable[[str], None] | None = None,
        on_reset: Callable[[], None] | None = None,
    ) -> bool:
        if self.is_context_window_open():
            def _do_close():
                if self.context_window:
                    self.context_window.apply_and_close()

            try:
                self.root.after(0, _do_close)
            except Exception:
                pass
            return False
        else:
            self.open_context_dialog(current_text, on_apply=on_apply, on_reset=on_reset)
            return True

    def close(self) -> None:
        try:
            if self.context_window:
                self.context_window.hide()
        except Exception:
            pass
        try:
            self.root.destroy()
        except Exception:
            pass
        if self.on_close:
            self.on_close()

    def mainloop(self) -> None:
        self.root.mainloop()
