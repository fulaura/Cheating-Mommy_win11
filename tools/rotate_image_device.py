#!/usr/bin/env python3
"""
Rotate Image Device - ESP32 Hardware Calibration Tool for Cheating Mommy.

Runs the exact same UDP Discovery and HTTP upload server as Mommy Tool,
but instead of calling an LLM, it displays the captured camera frame in an
interactive viewport with rotation presets (0°, 90°, 180°, 270°) and a custom angle slider.
Saves the calibrated rotation directly into config.json ("device.image_rotation").
"""
from __future__ import annotations

import io
import json
import os
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
import tkinter as tk
from tkinter import filedialog, ttk, messagebox
from PIL import Image, ImageTk

# DPI Awareness for Windows
if os.name == "nt":
    import ctypes
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from core.config import CONFIG_PATH, load_config

DISCOVERY_PORT = 4210
HTTP_PORT = 8000


def get_local_ip() -> str:
    """Gets local subnet IPv4 address."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        pass
    finally:
        try:
            s.close()
        except Exception:
            pass
    try:
        hostname = socket.gethostname()
        for ip in socket.gethostbyname_ex(hostname)[2]:
            if not ip.startswith("127."):
                return ip
    except Exception:
        pass
    return "127.0.0.1"


class DeviceHttpHandler(BaseHTTPRequestHandler):
    """Handles POST /upload from ESP32 camera without calling AI."""
    server_app: RotateDeviceApp | None = None

    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        res = json.dumps({
            "status": "online",
            "service": "Cheating Mommy - Device Camera Rotation Tool",
            "listening_port": HTTP_PORT,
        })
        self.wfile.write(res.encode("utf-8"))

    def do_POST(self):
        if self.path == "/upload":
            content_length = int(self.headers.get("Content-Length", 0))
            if content_length <= 0:
                self.send_response(400)
                self.end_headers()
                return

            image_bytes = self.rfile.read(content_length)
            if self.server_app:
                self.server_app.on_frame_received(image_bytes)

            # Return dummy response so ESP32 acknowledges without delay
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            ack = json.dumps({"status": "preview_received", "number": 0, "option": 0})
            self.wfile.write(ack.encode("utf-8"))
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, format, *args):
        # Silence standard HTTP server access logs
        return


class RotateDeviceApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Cheating Mommy - Device Camera Rotation Tool")
        self.root.geometry("980x740")
        self.root.minsize(800, 600)
        self.root.configure(bg="#0c0d0f")

        icon_path = os.path.join(PROJECT_ROOT, "icon.ico")
        if os.path.isfile(icon_path):
            try:
                self.root.iconbitmap(icon_path)
            except Exception:
                pass

        self.original_image: Image.Image | None = None
        self.current_tk_img: ImageTk.PhotoImage | None = None
        self.current_rotation = 0
        self.server_status_text = "Starting servers..."

        # Load currently saved rotation from config.json
        cfg = load_config()
        saved_rot = cfg.get("device", {}).get("image_rotation", 0)
        try:
            self.current_rotation = int(saved_rot) % 360
        except Exception:
            self.current_rotation = 0

        self._build_ui()

        # Start networking threads (UDP Discovery + HTTP Server)
        DeviceHttpHandler.server_app = self
        self._start_udp_discovery()
        self._start_http_server()

        # Automatically load latest capture from device/captures if available
        self.root.after(300, self.load_latest_capture)

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def _build_ui(self):
        # Top Header Bar
        header = tk.Frame(self.root, bg="#14161a", padx=16, pady=12)
        header.pack(fill=tk.X, side=tk.TOP)

        title_lbl = tk.Label(
            header,
            text="ESP32 Camera Viewport & Rotation Calibrator",
            font=("Segoe UI", 13, "bold"),
            fg="#ffffff",
            bg="#14161a",
        )
        title_lbl.pack(anchor="w")

        local_ip = get_local_ip()
        self.status_lbl = tk.Label(
            header,
            text=f"Server: {local_ip}:{HTTP_PORT} (UDP: {DISCOVERY_PORT})  |  Waiting for ESP32 capture...",
            font=("Segoe UI", 10),
            fg="#38bdf8",
            bg="#14161a",
        )
        self.status_lbl.pack(anchor="w", pady=(3, 0))

        # Bottom Controls Panel
        bottom_panel = tk.Frame(self.root, bg="#14161a", padx=18, pady=14)
        bottom_panel.pack(fill=tk.X, side=tk.BOTTOM)

        # Row 1: Rotation Presets & Manual Slider
        rot_frame = tk.Frame(bottom_panel, bg="#14161a")
        rot_frame.pack(fill=tk.X, pady=(0, 10))

        lbl_presets = tk.Label(rot_frame, text="Presets:", font=("Segoe UI", 10, "bold"), fg="#e2e8f0", bg="#14161a")
        lbl_presets.pack(side=tk.LEFT, padx=(0, 8))

        presets = [("0° (Normal)", 0), ("90° (Clockwise)", 90), ("180° (Invert)", 180), ("270° (Counter-CW)", 270)]
        for text, deg in presets:
            btn = tk.Button(
                rot_frame,
                text=text,
                font=("Segoe UI", 9),
                bg="#23252a",
                fg="#ffffff",
                activebackground="#383b3f",
                activeforeground="#ffffff",
                relief=tk.FLAT,
                padx=10,
                pady=4,
                cursor="hand2",
                command=lambda d=deg: self.set_rotation(d),
            )
            btn.pack(side=tk.LEFT, padx=3)

        # Separator
        sep = tk.Frame(rot_frame, width=1, height=26, bg="#383b3f")
        sep.pack(side=tk.LEFT, padx=14)

        # Direct Entry & Slider
        lbl_angle = tk.Label(rot_frame, text="Angle:", font=("Segoe UI", 10, "bold"), fg="#e2e8f0", bg="#14161a")
        lbl_angle.pack(side=tk.LEFT, padx=(0, 6))

        self.angle_var = tk.IntVar(value=self.current_rotation)
        self.angle_entry = tk.Entry(
            rot_frame,
            textvariable=self.angle_var,
            width=5,
            font=("Segoe UI", 10, "bold"),
            bg="#0c0d0f",
            fg="#38bdf8",
            insertbackground="#ffffff",
            justify="center",
            relief=tk.SOLID,
            bd=1,
        )
        self.angle_entry.pack(side=tk.LEFT, padx=(0, 8))
        self.angle_entry.bind("<Return>", self._on_entry_commit)
        self.angle_entry.bind("<FocusOut>", self._on_entry_commit)

        lbl_deg = tk.Label(rot_frame, text="°", font=("Segoe UI", 11), fg="#94a3b8", bg="#14161a")
        lbl_deg.pack(side=tk.LEFT, padx=(0, 8))

        self.slider = tk.Scale(
            rot_frame,
            from_=0,
            to=359,
            orient=tk.HORIZONTAL,
            variable=self.angle_var,
            command=self._on_slider_change,
            bg="#14161a",
            fg="#94a3b8",
            activebackground="#38bdf8",
            highlightthickness=0,
            troughcolor="#23252a",
            length=220,
            showvalue=False,
            cursor="hand2",
        )
        self.slider.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=6)

        # Row 2: Action Buttons (Save, Reset, Load Photo, Info)
        actions_frame = tk.Frame(bottom_panel, bg="#14161a")
        actions_frame.pack(fill=tk.X)

        self.btn_save = tk.Button(
            actions_frame,
            text="💾 Save Rotation to Config",
            font=("Segoe UI", 10, "bold"),
            bg="#10b981",
            fg="#ffffff",
            activebackground="#059669",
            activeforeground="#ffffff",
            relief=tk.FLAT,
            padx=14,
            pady=6,
            cursor="hand2",
            command=self.save_to_config,
        )
        self.btn_save.pack(side=tk.LEFT, padx=(0, 6))

        self.btn_reset = tk.Button(
            actions_frame,
            text="↺ Reset (0°)",
            font=("Segoe UI", 10),
            bg="#ef4444",
            fg="#ffffff",
            activebackground="#dc2626",
            activeforeground="#ffffff",
            relief=tk.FLAT,
            padx=12,
            pady=6,
            cursor="hand2",
            command=self.reset_rotation,
        )
        self.btn_reset.pack(side=tk.LEFT, padx=6)

        self.btn_load_latest = tk.Button(
            actions_frame,
            text="📁 Load Latest Capture",
            font=("Segoe UI", 10),
            bg="#23252a",
            fg="#ffffff",
            activebackground="#383b3f",
            activeforeground="#ffffff",
            relief=tk.FLAT,
            padx=10,
            pady=6,
            cursor="hand2",
            command=self.load_latest_capture,
        )
        self.btn_load_latest.pack(side=tk.LEFT, padx=6)

        self.btn_browse = tk.Button(
            actions_frame,
            text="📂 Browse File...",
            font=("Segoe UI", 10),
            bg="#23252a",
            fg="#ffffff",
            activebackground="#383b3f",
            activeforeground="#ffffff",
            relief=tk.FLAT,
            padx=10,
            pady=6,
            cursor="hand2",
            command=self.browse_file,
        )
        self.btn_browse.pack(side=tk.LEFT, padx=6)

        self.msg_lbl = tk.Label(
            actions_frame,
            text=f"Loaded saved config: image_rotation = {self.current_rotation}°",
            font=("Segoe UI", 9),
            fg="#94a3b8",
            bg="#14161a",
        )
        self.msg_lbl.pack(side=tk.RIGHT, padx=4)

        # Center Viewport Canvas
        self.canvas_frame = tk.Frame(self.root, bg="#08090a", padx=10, pady=10)
        self.canvas_frame.pack(fill=tk.BOTH, expand=True)

        self.canvas = tk.Canvas(self.canvas_frame, bg="#08090a", highlightthickness=0)
        self.canvas.pack(fill=tk.BOTH, expand=True)
        self.canvas.bind("<Configure>", lambda e: self.update_preview())

    # =========================================================================
    # Server Threading: UDP Discovery + HTTP Server
    # =========================================================================
    def _start_udp_discovery(self):
        def _udp_loop():
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind(("", DISCOVERY_PORT))
            except Exception as e:
                print(f"[!] UDP bind failed on {DISCOVERY_PORT}: {e}")
                return

            local_ip = get_local_ip()
            while True:
                try:
                    data, addr = sock.recvfrom(1024)
                    msg = data.decode("utf-8", errors="ignore").strip()
                    if msg == "DISCOVER_SERVER":
                        resp = f"SERVER_IP:{local_ip}:{HTTP_PORT}"
                        sock.sendto(resp.encode("utf-8"), addr)
                except Exception:
                    time.sleep(1)

        t = threading.Thread(target=_udp_loop, daemon=True)
        t.start()

    def _start_http_server(self):
        def _http_loop():
            try:
                server = ThreadingHTTPServer(("0.0.0.0", HTTP_PORT), DeviceHttpHandler)
                server.serve_forever()
            except Exception as e:
                err_text = f"HTTP Port {HTTP_PORT} error: {e}"
                print(f"[!] {err_text}")
                self.root.after(0, lambda: self.status_lbl.configure(text=f"⚠️ {err_text} (Is Mommy Tool running?)", fg="#ef4444"))

        t = threading.Thread(target=_http_loop, daemon=True)
        t.start()

    # =========================================================================
    # Frame Reception & Loading
    # =========================================================================
    def on_frame_received(self, image_bytes: bytes):
        """Called from HTTP server thread when ESP32 uploads a photo."""
        try:
            pil_img = Image.open(io.BytesIO(image_bytes))
            self.root.after(0, lambda: self.set_image(pil_img, "ESP32 Camera Capture"))
        except Exception as e:
            print(f"[!] Failed to decode image from ESP32: {e}")

    def set_image(self, img: Image.Image, source_name: str = "Image"):
        self.original_image = img
        w, h = img.size
        self.status_lbl.configure(
            text=f"✓ Received: {source_name} ({w}×{h})  |  Adjust rotation below and click 'Save to Config'",
            fg="#10b981",
        )
        self.update_preview()

    def load_latest_capture(self):
        captures_dir = os.path.join(PROJECT_ROOT, "device", "captures")
        if not os.path.isdir(captures_dir):
            self.msg_lbl.configure(text="No device/captures folder yet", fg="#94a3b8")
            return

        files = [
            os.path.join(captures_dir, f)
            for f in os.listdir(captures_dir)
            if f.lower().endswith((".jpg", ".jpeg", ".png"))
        ]
        if not files:
            self.msg_lbl.configure(text="No photo captures found in device/captures", fg="#94a3b8")
            return

        latest = max(files, key=os.path.getmtime)
        try:
            img = Image.open(latest)
            self.set_image(img, os.path.basename(latest))
            self.msg_lbl.configure(text=f"Loaded: {os.path.basename(latest)}", fg="#38bdf8")
        except Exception as e:
            self.msg_lbl.configure(text=f"Could not load: {e}", fg="#ef4444")

    def browse_file(self):
        file_path = filedialog.askopenfilename(
            title="Select test camera capture",
            filetypes=[("Image files", "*.jpg;*.jpeg;*.png;*.webp;*.bmp"), ("All files", "*.*")],
            initialdir=os.path.join(PROJECT_ROOT, "device", "captures"),
        )
        if file_path and os.path.isfile(file_path):
            try:
                img = Image.open(file_path)
                self.set_image(img, os.path.basename(file_path))
                self.msg_lbl.configure(text=f"Loaded: {os.path.basename(file_path)}", fg="#38bdf8")
            except Exception as e:
                messagebox.showerror("Image Error", f"Could not open image: {e}")

    # =========================================================================
    # Rotation & Preview Logic
    # =========================================================================
    def set_rotation(self, deg: int):
        self.current_rotation = int(deg) % 360
        self.angle_var.set(self.current_rotation)
        self.update_preview()

    def _on_slider_change(self, val):
        try:
            self.current_rotation = int(float(val)) % 360
            self.update_preview()
        except Exception:
            pass

    def _on_entry_commit(self, event=None):
        try:
            val = int(self.angle_var.get()) % 360
            self.current_rotation = val
            self.angle_var.set(val)
            self.update_preview()
        except Exception:
            self.angle_var.set(self.current_rotation)

    def update_preview(self):
        self.canvas.delete("all")
        cw = self.canvas.winfo_width()
        ch = self.canvas.winfo_height()

        if cw <= 1 or ch <= 1:
            cw, ch = 740, 500

        if self.original_image is None:
            # Draw empty placeholder guide
            self.canvas.create_text(
                cw // 2,
                ch // 2 - 20,
                text="No photo loaded in viewport",
                font=("Segoe UI", 14, "bold"),
                fill="#475569",
            )
            self.canvas.create_text(
                cw // 2,
                ch // 2 + 15,
                text="Trigger your ESP32 camera button to send a photo\nor click 'Load Latest Capture' / 'Browse File...'",
                font=("Segoe UI", 10),
                fill="#334155",
                justify="center",
            )
            return

        # Rotate image clockwise (PIL rotate is counter-clockwise by default, so pass -angle)
        rot_angle = -self.current_rotation
        rotated = self.original_image.rotate(rot_angle, expand=True)

        rw, rh = rotated.size
        # Fit image within canvas preserving aspect ratio
        pad = 20
        max_w = max(10, cw - pad * 2)
        max_h = max(10, ch - pad * 2)

        scale = min(max_w / rw, max_h / rh)
        disp_w = max(1, int(rw * scale))
        disp_h = max(1, int(rh * scale))

        resized = rotated.resize((disp_w, disp_h), Image.Resampling.LANCZOS)
        self.current_tk_img = ImageTk.PhotoImage(resized)

        # Center in canvas
        x = cw // 2
        y = ch // 2
        self.canvas.create_image(x, y, image=self.current_tk_img, anchor="center")

        # Corner watermark badge showing dimensions & angle
        badge_text = f"Rotation: {self.current_rotation}°  |  Display: {disp_w}×{disp_h}  |  Source: {rw}×{rh}"
        self.canvas.create_rectangle(12, ch - 34, 16 + len(badge_text) * 7, ch - 12, fill="#14161a", outline="#23252a")
        self.canvas.create_text(18, ch - 23, text=badge_text, font=("Segoe UI", 9), fill="#94a3b8", anchor="w")

    # =========================================================================
    # Config Save & Reset
    # =========================================================================
    def save_to_config(self):
        try:
            cfg = load_config()
            if not isinstance(cfg.get("device"), dict):
                cfg["device"] = {}
            cfg["device"]["image_rotation"] = int(self.current_rotation)

            with open(CONFIG_PATH, "w", encoding="utf-8") as f:
                json.dump(cfg, f, indent=2)

            self.msg_lbl.configure(
                text=f"✓ Saved image_rotation = {self.current_rotation}° to config.json!",
                fg="#10b981",
            )
        except Exception as e:
            messagebox.showerror("Save Error", f"Failed to save to config.json:\n{e}")
            self.msg_lbl.configure(text=f"Error saving config: {e}", fg="#ef4444")

    def reset_rotation(self):
        self.set_rotation(0)
        self.save_to_config()
        self.msg_lbl.configure(text="✓ Reset image_rotation to 0° in config.json!", fg="#38bdf8")

    def on_close(self):
        self.root.destroy()
        sys.exit(0)


def main():
    root = tk.Tk()
    app = RotateDeviceApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()

