from __future__ import annotations

import re
import tkinter as tk
from typing import Any, Callable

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


class ContextWindow:
    def __init__(self, parent: tk.Tk, ui_cfg: dict[str, Any]):
        self.parent = parent
        self.ui_cfg = ui_cfg
        self.top: tk.Toplevel | None = None
        self.text_widget: tk.Text | None = None
        self.on_apply: Callable[[str], None] | None = None
        self.on_reset: Callable[[], None] | None = None
        self._is_visible: bool = False

    def is_visible(self) -> bool:
        if self.top is None or not self._is_visible:
            return False
        try:
            return bool(self.top.winfo_exists() and self.top.winfo_viewable())
        except Exception:
            return False

    def show(
        self,
        current_text: str = "",
        *,
        on_apply: Callable[[str], None] | None = None,
        on_reset: Callable[[], None] | None = None,
    ) -> None:
        self.on_apply = on_apply
        self.on_reset = on_reset

        if self.top is None or not self.top.winfo_exists():
            self._build_window()

        self._is_visible = True
        self.apply_window_pos(self.ui_cfg.get("window_pos", "mouse"))
        show_window(self.top)

        if self.text_widget:
            self.text_widget.delete("1.0", tk.END)
            if current_text:
                self.text_widget.insert("1.0", current_text)
                self.text_widget.tag_add("sel", "1.0", "end")
            self.text_widget.focus_set()

        try:
            self.top.lift()
            self.top.attributes("-topmost", True)
            set_capture_exclusion(self.top.winfo_id(), hide=True)
            set_taskbar_visibility(self.top.winfo_id(), hide=True)
        except Exception:
            pass

    def hide(self) -> None:
        self._is_visible = False
        if self.top and self.top.winfo_exists():
            try:
                hide_window(self.top)
            except Exception:
                pass

    def apply_and_close(self) -> None:
        self._on_apply_clicked()

    def _build_window(self) -> None:
        self.top = tk.Toplevel(self.parent)
        self.top.title("AI Context")

        win_size = self.ui_cfg.get("window_size", DEFAULT_WINDOW_SIZE)
        if isinstance(win_size, (list, tuple)) and len(win_size) == 2:
            try:
                w = max(int(win_size[0]), 200)
                h = max(int(win_size[1]), 120)
                self.top.geometry(f"{w}x{h}")
            except (TypeError, ValueError):
                self.top.geometry(f"{DEFAULT_WINDOW_SIZE[0]}x{DEFAULT_WINDOW_SIZE[1]}")
        else:
            self.top.geometry(f"{DEFAULT_WINDOW_SIZE[0]}x{DEFAULT_WINDOW_SIZE[1]}")

        bg_color = str(self.ui_cfg.get("background_color", DEFAULT_BG_COLOR))
        self.top.configure(bg=bg_color)

        if not self.ui_cfg.get("header_visible", False):
            try:
                self.top.overrideredirect(True)
            except tk.TclError:
                pass

        try:
            trans = float(self.ui_cfg.get("transparency", DEFAULT_TRANSPARENCY))
            self.top.attributes("-alpha", max(0.1, min(trans, 1.0)))
        except (tk.TclError, ValueError, TypeError):
            pass

        self.top.withdraw()

        border_color = str(self.ui_cfg.get("border_color", DEFAULT_BORDER_COLOR))
        border_thickness = max(int(self.ui_cfg.get("border_thickness", DEFAULT_BORDER_THICKNESS)), 0)

        # Outer border frame identical to list_frame in OverlayWindow
        input_frame = tk.Frame(self.top, bg=border_color, highlightthickness=0, bd=0)
        input_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=8)

        logs_cfg = self.ui_cfg.get("logs", {})
        logs_size = int(logs_cfg.get("size", DEFAULT_LOG_SIZE))
        logs_text_color = str(logs_cfg.get("text_color", DEFAULT_LOG_TEXT_COLOR))

        # Main text editing area (matches listbox styling and padding)
        self.text_widget = tk.Text(
            input_frame,
            font=("Segoe UI", max(logs_size, 8)),
            bg=bg_color,
            fg=logs_text_color,
            insertbackground=logs_text_color,
            highlightthickness=0,
            bd=0,
            selectbackground=border_color,
            wrap="word",
        )
        self.text_widget.pack(fill=tk.BOTH, expand=True, padx=border_thickness, pady=border_thickness)

        # Bottom hint bar with reset, apply, and shortcuts
        hint_cfg = self.ui_cfg.get("hint", {})
        hint_color = str(hint_cfg.get("color", DEFAULT_HINT_COLOR))
        hint_size = int(hint_cfg.get("size", DEFAULT_HINT_SIZE))

        hint_frame = tk.Frame(self.top, bg=bg_color)
        hint_frame.pack(fill=tk.X, padx=10, pady=(0, 6))

        # Left buttons: reset and apply
        btn_reset = tk.Button(
            hint_frame,
            text="reset",
            font=("Segoe UI", max(hint_size, 7)),
            bg=bg_color,
            fg=hint_color,
            activebackground=bg_color,
            activeforeground=logs_text_color,
            relief="flat",
            bd=0,
            padx=2,
            pady=0,
            cursor="hand2",
            command=self._on_reset_clicked,
        )
        btn_reset.pack(side=tk.LEFT, padx=(0, 10))

        btn_apply = tk.Button(
            hint_frame,
            text="apply",
            font=("Segoe UI", max(hint_size, 7), "bold"),
            bg=bg_color,
            fg=logs_text_color,
            activebackground=bg_color,
            activeforeground=hint_color,
            relief="flat",
            bd=0,
            padx=2,
            pady=0,
            cursor="hand2",
            command=self._on_apply_clicked,
        )
        btn_apply.pack(side=tk.LEFT)

        # Right hint text matching log window
        hint_label = tk.Label(
            hint_frame,
            text=";: toggle/save | enter: apply | esc: cancel",
            font=("Segoe UI", max(hint_size, 7)),
            bg=bg_color,
            fg=hint_color,
            anchor="e",
            justify="right",
        )
        hint_label.pack(side=tk.RIGHT, fill=tk.X, expand=True)

        self.top.update()
        set_capture_exclusion(self.top.winfo_id(), hide=True)
        set_taskbar_visibility(self.top.winfo_id(), hide=True)

        self.top.protocol("WM_DELETE_WINDOW", self.hide)
        self.top.bind("<Escape>", lambda e: self.hide())
        self.top.bind("<Control-Return>", lambda e: self._on_apply_clicked())

    def _on_apply_clicked(self) -> None:
        val = ""
        if self.text_widget:
            val = self.text_widget.get("1.0", "end-1c").strip()
        self.hide()
        if self.on_apply:
            self.on_apply(val)

    def _on_reset_clicked(self) -> None:
        if self.text_widget:
            self.text_widget.delete("1.0", tk.END)
        self.hide()
        if self.on_reset:
            self.on_reset()

    def move_to_cursor(self, offset_x: int = 0, offset_y: int = 0) -> None:
        if not self.top:
            return
        try:
            x = self.top.winfo_pointerx()
            y = self.top.winfo_pointery()
            width = self.top.winfo_width()
            height = self.top.winfo_height()
            left = max(0, x - (width // 2) + int(offset_x))
            top = max(0, y - (height // 2) + int(offset_y))
            self.top.geometry(f"+{left}+{top}")
        except tk.TclError:
            pass

    def apply_window_pos(self, value: object) -> None:
        if not self.top:
            return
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
                self.top.geometry(f"+{x}+{y}")
            except (TypeError, ValueError, tk.TclError):
                pass
