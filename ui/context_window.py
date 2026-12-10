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


def hex_to_rgb(hex_str: str, default: tuple[int, int, int] = (255, 255, 255)) -> tuple[int, int, int]:
    h = str(hex_str).strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) == 6:
        try:
            return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        except ValueError:
            pass
    return default


def blend_colors(bg_hex: str, fg_hex: str, opacity: float) -> str:
    alpha = max(0.0, min(float(opacity), 1.0))
    bg_r, bg_g, bg_b = hex_to_rgb(bg_hex, (255, 255, 255))
    fg_r, fg_g, fg_b = hex_to_rgb(fg_hex, (0, 0, 0))
    r = int(bg_r * (1.0 - alpha) + fg_r * alpha)
    g = int(bg_g * (1.0 - alpha) + fg_g * alpha)
    b = int(bg_b * (1.0 - alpha) + fg_b * alpha)
    return f"#{r:02x}{g:02x}{b:02x}"


class ContextWindow:
    def __init__(self, parent: tk.Tk, ui_cfg: dict[str, Any]):
        self.parent = parent
        self.ui_cfg = ui_cfg
        self.top: tk.Toplevel | None = None
        self.text_widget: tk.Text | None = None
        self.on_apply: Callable[[str], None] | None = None
        self.on_reset: Callable[[], None] | None = None
        self._is_visible: bool = False

    def is_open(self) -> bool:
        """Thread-safe visibility check safe to call from input listener threads."""
        return bool(self._is_visible)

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

        # 1. Overall window geometry and position identical to OverlayWindow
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

        # 2. Parse context_window configuration
        cw_cfg = self.ui_cfg.get("context_window")
        if not isinstance(cw_cfg, dict):
            cw_cfg = {}

        rect_opacity = float(cw_cfg.get("rectangle_opacity", cw_cfg.get("rectangle", {}).get("opacity", 0.35)))
        rect_thickness = max(int(cw_cfg.get("rectangle_thickness", cw_cfg.get("rectangle", {}).get("thickness", 1))), 1)
        btn_size = max(int(cw_cfg.get("button_size", cw_cfg.get("button", {}).get("size", 9))), 6)
        btn_opacity = float(cw_cfg.get("button_opacity", cw_cfg.get("button", {}).get("opacity", 0.8)))

        logs_cfg = self.ui_cfg.get("logs", {})
        logs_size = int(logs_cfg.get("size", DEFAULT_LOG_SIZE))
        logs_text_color = str(logs_cfg.get("text_color", DEFAULT_LOG_TEXT_COLOR))

        hint_cfg = self.ui_cfg.get("hint", {})
        hint_color = str(hint_cfg.get("color", DEFAULT_HINT_COLOR))
        hint_size = int(hint_cfg.get("size", DEFAULT_HINT_SIZE))

        # Determine outline color blended with background
        explicit_rect_color = cw_cfg.get("rectangle_color")
        if explicit_rect_color:
            rect_base = str(explicit_rect_color)
        elif border_color.lower() != bg_color.lower():
            rect_base = border_color
        else:
            rect_base = logs_text_color

        rect_outline_color = blend_colors(bg_color, rect_base, rect_opacity)

        # 3. Outer container frame (same padding as list_frame in OverlayWindow)
        outer_container = tk.Frame(self.top, bg=border_color, highlightthickness=0, bd=0)
        outer_container.pack(fill=tk.BOTH, expand=True, padx=10, pady=8)

        inner_container = tk.Frame(outer_container, bg=bg_color, highlightthickness=0, bd=0)
        inner_container.pack(fill=tk.BOTH, expand=True, padx=border_thickness, pady=border_thickness)

        # 4. Buttons row docked to the bottom FIRST so it is always fully visible
        btn_bar = tk.Frame(inner_container, bg=bg_color)
        btn_bar.pack(side=tk.BOTTOM, fill=tk.X, pady=(8, 0))

        # Blended button colors based on button_opacity
        btn_fg = blend_colors(bg_color, logs_text_color, btn_opacity)
        btn_border = blend_colors(bg_color, logs_text_color, max(btn_opacity * 0.5, 0.2))

        btn_reset = tk.Button(
            btn_bar,
            text="Reset",
            font=("Segoe UI", btn_size),
            bg=bg_color,
            fg=btn_fg,
            activebackground=bg_color,
            activeforeground=logs_text_color,
            highlightbackground=btn_border,
            highlightcolor=logs_text_color,
            highlightthickness=1,
            relief="flat",
            bd=0,
            padx=12,
            pady=2,
            cursor="hand2",
            command=self._on_reset_clicked,
        )
        btn_reset.pack(side=tk.LEFT, padx=(0, 8))

        btn_apply = tk.Button(
            btn_bar,
            text="Apply",
            font=("Segoe UI", btn_size, "bold"),
            bg=bg_color,
            fg=btn_fg,
            activebackground=bg_color,
            activeforeground=logs_text_color,
            highlightbackground=btn_border,
            highlightcolor=logs_text_color,
            highlightthickness=1,
            relief="flat",
            bd=0,
            padx=14,
            pady=2,
            cursor="hand2",
            command=self._on_apply_clicked,
        )
        btn_apply.pack(side=tk.LEFT)

        # Button hover transitions
        def _on_hover(btn: tk.Button, enter: bool):
            if enter:
                btn.configure(fg=logs_text_color, highlightbackground=logs_text_color)
            else:
                btn.configure(fg=btn_fg, highlightbackground=btn_border)

        btn_reset.bind("<Enter>", lambda e: _on_hover(btn_reset, True))
        btn_reset.bind("<Leave>", lambda e: _on_hover(btn_reset, False))
        btn_apply.bind("<Enter>", lambda e: _on_hover(btn_apply, True))
        btn_apply.bind("<Leave>", lambda e: _on_hover(btn_apply, False))

        # Right-aligned hint label
        hint_label = tk.Label(
            btn_bar,
            text=";: toggle/save | enter: apply | esc: cancel",
            font=("Segoe UI", max(hint_size, 7)),
            bg=bg_color,
            fg=hint_color,
            anchor="e",
            justify="right",
        )
        hint_label.pack(side=tk.RIGHT, fill=tk.X, expand=True)

        # 5. Text Area with rectangle outline occupying remaining space above buttons
        outline_frame = tk.Frame(
            inner_container,
            bg=bg_color,
            highlightbackground=rect_outline_color,
            highlightcolor=rect_outline_color,
            highlightthickness=rect_thickness,
            bd=0,
        )
        outline_frame.pack(side=tk.TOP, fill=tk.BOTH, expand=True)

        self.text_widget = tk.Text(
            outline_frame,
            font=("Segoe UI", max(logs_size, 8)),
            bg=bg_color,
            fg=logs_text_color,
            insertbackground=logs_text_color,
            highlightthickness=0,
            bd=0,
            selectbackground=rect_outline_color,
            wrap="word",
            padx=6,
            pady=6,
        )
        self.text_widget.pack(fill=tk.BOTH, expand=True)

        self.top.update()
        set_capture_exclusion(self.top.winfo_id(), hide=True)
        set_taskbar_visibility(self.top.winfo_id(), hide=True)

        self.top.protocol("WM_DELETE_WINDOW", self.hide)
        self.top.bind("<Escape>", lambda e: self.hide())
        self.top.bind("<Control-Return>", lambda e: self._on_apply_clicked())
        self.top.bind("<Destroy>", lambda e: setattr(self, "_is_visible", False) if e.widget is self.top else None)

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
