from __future__ import annotations

import tkinter as tk
from typing import Any, Callable

from ui.stealth import set_capture_exclusion, set_taskbar_visibility


class ContextWindow:
    def __init__(self, parent: tk.Tk, ui_cfg: dict[str, Any]):
        self.parent = parent
        self.ui_cfg = ui_cfg
        self.top: tk.Toplevel | None = None
        self.text_widget: tk.Text | None = None
        self.on_apply: Callable[[str], None] | None = None
        self.on_reset: Callable[[], None] | None = None
        self._is_visible: bool = False
        self._drag_data = {"x": 0, "y": 0}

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
        else:
            self.top.deiconify()

        self._is_visible = True
        self._position_near_pointer()

        if self.text_widget:
            self.text_widget.delete("1.0", tk.END)
            if current_text:
                self.text_widget.insert("1.0", current_text)
                self.text_widget.tag_add("sel", "1.0", "end")
            self.text_widget.focus_set()

        try:
            self.top.lift()
            self.top.attributes("-topmost", True)
            self.top.focus_force()
            set_capture_exclusion(self.top.winfo_id(), hide=True)
            set_taskbar_visibility(self.top.winfo_id(), hide=True)
        except Exception:
            pass

    def hide(self) -> None:
        self._is_visible = False
        if self.top and self.top.winfo_exists():
            try:
                self.top.withdraw()
            except Exception:
                pass

    def _build_window(self) -> None:
        self.top = tk.Toplevel(self.parent)
        self.top.title("Prompt Context")

        # Headerless when header_visible is false (same as log overlay window)
        if not self.ui_cfg.get("header_visible", False):
            try:
                self.top.overrideredirect(True)
            except tk.TclError:
                pass

        # Transparency matching ui configuration
        try:
            trans = float(self.ui_cfg.get("transparency", 1.0))
            self.top.attributes("-alpha", max(0.1, min(trans, 1.0)))
        except (tk.TclError, ValueError, TypeError):
            pass

        bg_color = str(self.ui_cfg.get("background_color", "#111111"))
        border_color = str(self.ui_cfg.get("border_color", "#2a2a2a"))
        border_thickness = max(int(self.ui_cfg.get("border_thickness", 2)), 0)

        logs_cfg = self.ui_cfg.get("logs", {})
        text_color = str(logs_cfg.get("text_color", "#ffffff"))
        hint_cfg = self.ui_cfg.get("hint", {})
        hint_color = str(hint_cfg.get("color", "#888888"))

        is_dark = True
        try:
            if bg_color.startswith("#") and len(bg_color) == 7:
                r = int(bg_color[1:3], 16)
                g = int(bg_color[3:5], 16)
                b = int(bg_color[5:7], 16)
                is_dark = (r * 0.299 + g * 0.587 + b * 0.114) < 128
        except Exception:
            pass

        input_bg = "#1e1e1e" if is_dark else "#f4f4f4"
        btn_bg = "#2b2b2b" if is_dark else "#e0e0e0"
        btn_fg = text_color
        apply_btn_bg = "#0078d4"
        apply_btn_fg = "#ffffff"

        self.top.configure(bg=border_color)

        outer_frame = tk.Frame(self.top, bg=border_color, highlightthickness=0, bd=0)
        outer_frame.pack(fill=tk.BOTH, expand=True)

        container = tk.Frame(outer_frame, bg=bg_color, padx=12, pady=10)
        container.pack(fill=tk.BOTH, expand=True, padx=border_thickness, pady=border_thickness)

        # Top bar with title and close button
        top_bar = tk.Frame(container, bg=bg_color)
        top_bar.pack(fill=tk.X)

        header_lbl = tk.Label(
            top_bar,
            text="AI Prompt Context",
            font=("Segoe UI", 10, "bold"),
            bg=bg_color,
            fg=text_color,
            anchor="w",
        )
        header_lbl.pack(side=tk.LEFT, fill=tk.X, expand=True)

        close_btn = tk.Label(
            top_bar,
            text="✕",
            font=("Segoe UI", 9),
            bg=bg_color,
            fg=hint_color,
            cursor="hand2",
            padx=2,
        )
        close_btn.pack(side=tk.RIGHT)
        close_btn.bind("<Button-1>", lambda e: self.hide())
        close_btn.bind("<Enter>", lambda e: close_btn.configure(fg=text_color))
        close_btn.bind("<Leave>", lambda e: close_btn.configure(fg=hint_color))

        sub_lbl = tk.Label(
            container,
            text="Appended to requests (Ctrl+Enter to Apply, Esc to close)",
            font=("Segoe UI", 8),
            bg=bg_color,
            fg=hint_color,
            anchor="w",
        )
        sub_lbl.pack(fill=tk.X, pady=(2, 6))

        text_frame = tk.Frame(container, bg=border_color, bd=1)
        text_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 10))

        self.text_widget = tk.Text(
            text_frame,
            font=("Segoe UI", 10),
            bg=input_bg,
            fg=text_color,
            insertbackground=text_color,
            height=4,
            width=38,
            wrap="word",
            relief="flat",
            padx=6,
            pady=6,
        )
        self.text_widget.pack(fill=tk.BOTH, expand=True)
        self.text_widget.bind("<Button-1>", lambda e: self.text_widget.focus_set())

        btn_row = tk.Frame(container, bg=bg_color)
        btn_row.pack(fill=tk.X)

        reset_btn = tk.Button(
            btn_row,
            text="Reset",
            font=("Segoe UI", 9),
            bg=btn_bg,
            fg=btn_fg,
            activebackground=btn_bg,
            activeforeground=btn_fg,
            relief="groove",
            bd=1,
            padx=12,
            pady=2,
            command=self._on_reset_clicked,
            cursor="hand2",
        )
        reset_btn.pack(side=tk.LEFT)

        apply_btn = tk.Button(
            btn_row,
            text="Apply",
            font=("Segoe UI", 9, "bold"),
            bg=apply_btn_bg,
            fg=apply_btn_fg,
            activebackground=apply_btn_bg,
            activeforeground=apply_btn_fg,
            relief="groove",
            bd=1,
            padx=14,
            pady=2,
            command=self._on_apply_clicked,
            cursor="hand2",
        )
        apply_btn.pack(side=tk.RIGHT)

        # Allow dragging the headerless window by the header bar or container
        def _on_drag_start(event):
            self._drag_data["x"] = event.x
            self._drag_data["y"] = event.y

        def _on_drag_motion(event):
            if not self.top:
                return
            deltax = event.x - self._drag_data["x"]
            deltay = event.y - self._drag_data["y"]
            x = self.top.winfo_x() + deltax
            y = self.top.winfo_y() + deltay
            self.top.geometry(f"+{x}+{y}")

        container.bind("<Button-1>", _on_drag_start)
        container.bind("<B1-Motion>", _on_drag_motion)
        top_bar.bind("<Button-1>", _on_drag_start)
        top_bar.bind("<B1-Motion>", _on_drag_motion)
        header_lbl.bind("<Button-1>", _on_drag_start)
        header_lbl.bind("<B1-Motion>", _on_drag_motion)
        sub_lbl.bind("<Button-1>", _on_drag_start)
        sub_lbl.bind("<B1-Motion>", _on_drag_motion)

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

    def _position_near_pointer(self) -> None:
        if not self.top:
            return
        self.top.update_idletasks()
        w = max(self.top.winfo_reqwidth(), 360)
        h = max(self.top.winfo_reqheight(), 180)

        try:
            px = self.parent.winfo_pointerx()
            py = self.parent.winfo_pointery()
            sw = self.parent.winfo_screenwidth()
            sh = self.parent.winfo_screenheight()

            x = max(10, min(px - w // 2, sw - w - 20))
            y = max(10, min(py - h // 2, sh - h - 40))
            self.top.geometry(f"{w}x{h}+{x}+{y}")
        except Exception:
            self.top.geometry(f"{w}x{h}")
