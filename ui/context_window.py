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
        self.top.resizable(False, False)

        bg_color = str(self.ui_cfg.get("background_color", "#111111"))
        border_color = str(self.ui_cfg.get("border_color", "#2a2a2a"))
        logs_cfg = self.ui_cfg.get("logs", {})
        text_color = str(logs_cfg.get("text_color", "#ffffff"))
        hint_cfg = self.ui_cfg.get("hint", {})
        hint_color = str(hint_cfg.get("color", "#888888"))

        # Determine dark/light contrast for text box background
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

        self.top.configure(bg=bg_color)

        container = tk.Frame(self.top, bg=bg_color, padx=12, pady=10)
        container.pack(fill=tk.BOTH, expand=True)

        header_lbl = tk.Label(
            container,
            text="AI Prompt Context",
            font=("Segoe UI", 10, "bold"),
            bg=bg_color,
            fg=text_color,
            anchor="w",
        )
        header_lbl.pack(fill=tk.X)

        sub_lbl = tk.Label(
            container,
            text="Appended to requests (Ctrl+Enter to Apply, Esc to close)",
            font=("Segoe UI", 8),
            bg=bg_color,
            fg=hint_color,
            anchor="w",
        )
        sub_lbl.pack(fill=tk.X, pady=(0, 6))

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
