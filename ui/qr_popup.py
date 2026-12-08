from __future__ import annotations

import tkinter as tk
from typing import Any

import segno

from ui.stealth import set_capture_exclusion, set_taskbar_visibility


class DirectQRPopup:
    """Capture-isolated borderless QR popup that auto-closes when a phone connects."""

    def __init__(
        self,
        root: tk.Tk,
        url: str,
        *,
        display_url: str | None = None,
        auto_close: bool = True,
    ) -> None:
        self.root = root
        self.url = url
        self.display_url = display_url or url
        self.auto_close = bool(auto_close)
        self._closed = False

        self.win = tk.Toplevel(root)
        self.win.title("Direct Remote QR")
        self.win.configure(bg="#0f1011")
        try:
            self.win.overrideredirect(True)
            self.win.attributes("-topmost", True)
        except tk.TclError:
            pass

        outer = tk.Frame(self.win, bg="#23252a", bd=0, highlightthickness=0)
        outer.pack(fill=tk.BOTH, expand=True, padx=1, pady=1)

        card = tk.Frame(outer, bg="#0f1011", bd=0, highlightthickness=0)
        card.pack(fill=tk.BOTH, expand=True, padx=16, pady=16)

        tk.Label(
            card,
            text="Direct Remote Trigger",
            font=("Segoe UI", 11, "bold"),
            bg="#0f1011",
            fg="#ffffff",
        ).pack(anchor="center")

        self.status_label = tk.Label(
            card,
            text="Scan with phone camera (same Wi-Fi)",
            font=("Segoe UI", 9),
            bg="#0f1011",
            fg="#8a8f98",
        )
        self.status_label.pack(anchor="center", pady=(2, 10))

        qr = segno.make(self.url, error="m")
        matrix = qr.matrix
        mod_count = len(matrix)
        cell = max(3, min(6, 176 // max(mod_count, 1)))
        quiet = 3
        canvas_px = (mod_count + quiet * 2) * cell

        qr_wrap = tk.Frame(card, bg="#ffffff", padx=4, pady=4)
        qr_wrap.pack(anchor="center")
        canvas = tk.Canvas(
            qr_wrap,
            width=canvas_px,
            height=canvas_px,
            bg="#ffffff",
            highlightthickness=0,
            bd=0,
        )
        canvas.pack()
        for r_idx, row in enumerate(matrix):
            y0 = (r_idx + quiet) * cell
            for c_idx, val in enumerate(row):
                if val:
                    x0 = (c_idx + quiet) * cell
                    canvas.create_rectangle(
                        x0, y0, x0 + cell, y0 + cell, fill="#08090a", outline=""
                    )

        tk.Label(
            card,
            text=self.display_url,
            font=("Consolas", 9),
            bg="#0f1011",
            fg="#6c7ee1",
        ).pack(anchor="center", pady=(10, 8))

        tk.Button(
            card,
            text="Hide (Esc)",
            font=("Segoe UI", 9),
            bg="#161718",
            fg="#d0d6e0",
            activebackground="#23252a",
            activeforeground="#ffffff",
            relief=tk.FLAT,
            bd=0,
            padx=12,
            pady=4,
            cursor="hand2",
            command=self.close,
        ).pack(anchor="center")

        self.win.bind("<Escape>", lambda _e: self.close())

        self.win.update_idletasks()
        w = self.win.winfo_reqwidth()
        h = self.win.winfo_reqheight()
        sw = self.win.winfo_screenwidth()
        sh = self.win.winfo_screenheight()
        x = max(0, (sw - w) // 2)
        y = max(0, (sh - h) // 2)
        self.win.geometry(f"{w}x{h}+{x}+{y}")

        try:
            self.win.deiconify()
            self.win.lift()
            self.win.attributes("-topmost", True)
        except tk.TclError:
            pass

        self.win.update()
        try:
            set_capture_exclusion(self.win.winfo_id(), hide=True)
            set_taskbar_visibility(self.win.winfo_id(), hide=True)
        except Exception:
            pass

    def mark_connected(self) -> None:
        """Schedules connected-state update and optional auto-close on the Tk thread."""
        def _apply() -> None:
            if self._closed:
                return
            try:
                self.status_label.config(text="Phone connected!", fg="#27a644")
            except Exception:
                pass
            if self.auto_close:
                try:
                    self.root.after(550, self.close)
                except Exception:
                    self.close()

        try:
            self.root.after(0, _apply)
        except Exception:
            pass

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            self.win.destroy()
        except Exception:
            pass
