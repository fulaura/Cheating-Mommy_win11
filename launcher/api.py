from __future__ import annotations

import json
import os
import subprocess
import sys
from typing import Any

from core.config import (
    CONFIG_PATH,
    get_base_dir,
    load_app_metadata,
    load_config,
)
from core.credentials import get_credentials_path, load_credentials


class LauncherApi:
    def __init__(self, window=None):
        self._window = window
        self.is_maximized = False

    def set_window(self, window):
        self._window = window

    # =========================================================================
    # Application Launching
    # =========================================================================
    def launch_app(self, mode: str = "gui") -> dict[str, Any]:
        """Launches Cheating Mommy in GUI or Console mode, then exits launcher."""
        base_dir = get_base_dir()
        app_name, _ = load_app_metadata()

        exe_gui = os.path.join(base_dir, f"{app_name}.exe")
        exe_console = os.path.join(base_dir, f"{app_name}_console.exe")
        script_main = os.path.join(base_dir, "main.py")

        cmd = []
        creationflags = 0

        if mode == "console":
            if os.path.isfile(exe_console):
                cmd = [exe_console]
                creationflags = subprocess.CREATE_NEW_CONSOLE
            elif os.path.isfile(script_main):
                cmd = [sys.executable, script_main]
                creationflags = subprocess.CREATE_NEW_CONSOLE
            elif os.path.isfile(exe_gui):
                cmd = [exe_gui]
                creationflags = subprocess.CREATE_NEW_CONSOLE
        else:
            # GUI mode
            if os.path.isfile(exe_gui):
                cmd = [exe_gui]
                creationflags = subprocess.DETACHED_PROCESS if os.name == "nt" else 0
            elif os.path.isfile(script_main):
                # Use pythonw if available, else python
                py_bin = sys.executable
                pyw = os.path.join(os.path.dirname(py_bin), "pythonw.exe")
                if os.path.isfile(pyw):
                    py_bin = pyw
                cmd = [py_bin, script_main]
                creationflags = subprocess.DETACHED_PROCESS if os.name == "nt" else 0

        if not cmd:
            return {"success": False, "message": "Could not find application executable or main.py"}

        try:
            subprocess.Popen(
                cmd,
                cwd=base_dir,
                creationflags=creationflags,
                close_fds=True if os.name != "nt" else False,
            )
            # Auto-close launcher after launching application
            if self._window:
                # Slight delay to ensure detached process initializes
                import threading
                threading.Timer(0.4, self._window.destroy).start()

            return {"success": True, "message": f"Started {mode.upper()} mode"}
        except Exception as exc:
            return {"success": False, "message": f"Failed to launch: {exc}"}

    # =========================================================================
    # Data Loading & Saving
    # =========================================================================
    def load_all_data(self) -> dict[str, Any]:
        """Loads live credentials, config, and version for the UI."""
        creds = load_credentials()
        cfg = load_config()
        _, version = load_app_metadata()

        prefs = {}
        cfg_file = os.path.join(get_base_dir(), "launcher_config.json")
        if os.path.isfile(cfg_file):
            try:
                with open(cfg_file, "r", encoding="utf-8") as f:
                    prefs = json.load(f)
            except Exception:
                pass

        return {
            "credentials": creds,
            "config": cfg,
            "version": version,
            "preferences": prefs,
        }

    def save_credentials(self, data: dict[str, str]) -> dict[str, Any]:
        """Saves credentials directly to %APPDATA%/Cheating Mommy/credentials.txt"""
        creds_path = get_credentials_path()
        try:
            os.makedirs(os.path.dirname(creds_path), exist_ok=True)
            with open(creds_path, "w", encoding="utf-8") as f:
                for k, v in data.items():
                    f.write(f"{k}={v}\n")
            return {"success": True, "message": "Credentials saved successfully!"}
        except Exception as exc:
            return {"success": False, "message": f"Error saving credentials: {exc}"}

    def save_config(self, data: dict[str, Any]) -> dict[str, Any]:
        """Saves configuration changes back to config.json."""
        try:
            cfg = load_config()
            # Update hotkeys
            if "hotkeys" in data and isinstance(data["hotkeys"], dict):
                cfg.setdefault("hotkeys", {})
                cfg["hotkeys"].update(data["hotkeys"])

            # Update UI preferences
            if "transparency" in data:
                cfg.setdefault("ui", {})["transparency"] = float(data["transparency"])
            if "hint_size" in data:
                cfg.setdefault("ui", {}).setdefault("hint", {})["size"] = int(data["hint_size"])

            # Update mouse & OCR
            if "mouse_mode" in data:
                cfg.setdefault("mouse", {})["path_mode"] = str(data["mouse_mode"])
            if "ocr_lang" in data:
                cfg.setdefault("ocr", {})["lang"] = str(data["ocr_lang"])

            with open(CONFIG_PATH, "w", encoding="utf-8") as f:
                json.dump(cfg, f, indent=2)

            return {"success": True, "message": "Configuration saved successfully!"}
        except Exception as exc:
            return {"success": False, "message": f"Error saving config: {exc}"}

    def fix_config(self) -> dict[str, Any]:
        """Executes tools/fix_config.exe or Python fallback to inject missing keys."""
        base_dir = get_base_dir()
        fix_exe = os.path.join(base_dir, "tools", "fix_config.exe")

        if os.path.isfile(fix_exe):
            try:
                res = subprocess.run([fix_exe, CONFIG_PATH, "-q"], capture_output=True, text=True)
                return {"success": True, "message": "Configuration checked & defaults verified!"}
            except Exception as exc:
                return {"success": False, "message": f"fix_config failed: {exc}"}

        # Python fallback
        try:
            load_config()
            return {"success": True, "message": "Default parameters verified."}
        except Exception as exc:
            return {"success": False, "message": str(exc)}

    def _get_hwnd(self) -> int:
        if hasattr(self, "_hwnd") and self._hwnd:
            return self._hwnd

        if self._window and hasattr(self._window, "native") and self._window.native:
            try:
                self._hwnd = int(self._window.native.Handle.ToInt64())
                return self._hwnd
            except Exception:
                pass

        if os.name == "nt":
            import ctypes
            hwnd = ctypes.windll.user32.FindWindowW(None, "Cheating Mommy Launcher")
            if hwnd:
                self._hwnd = hwnd
                return self._hwnd
        return 0

    get_hwnd = _get_hwnd

    def save_preferences(self, prefs: dict[str, Any]) -> dict[str, Any]:
        """Saves launcher preferences to launcher_config.json."""
        try:
            cfg_file = os.path.join(get_base_dir(), "launcher_config.json")
            with open(cfg_file, "w", encoding="utf-8") as f:
                json.dump(prefs, f, indent=2)
            return {"success": True, "message": "Launcher preferences saved."}
        except Exception as exc:
            return {"success": False, "message": str(exc)}

    def start_drag(self):
        """Native dragging handled by pywebview-drag-region."""
        pass

    # =========================================================================
    # Window Management (Frameless Titlebar & Sizing)
    # =========================================================================
    def minimize_window(self):
        if self._window:
            self._window.minimize()

    def toggle_maximize(self) -> bool:
        """Maximizes window to desktop work area (never covers the Windows taskbar) or restores."""
        print("[LauncherApi] toggle_maximize called!")
        hwnd = self._get_hwnd()
        print(f"[LauncherApi] hwnd: {hwnd}")
        if not hwnd or os.name != "nt":
            if self._window:
                if self.is_maximized:
                    self._window.restore()
                    self.is_maximized = False
                else:
                    self._window.maximize()
                    self.is_maximized = True
            return self.is_maximized

        import ctypes
        import ctypes.wintypes
        user32 = ctypes.windll.user32

        if self.is_maximized:
            # Restore to previous normal bounds
            if hasattr(self, "_normal_bounds") and self._normal_bounds:
                x, y, w, h = self._normal_bounds
                user32.SetWindowPos(hwnd, 0, int(x), int(y), int(w), int(h), 0x0004 | 0x0010)
            else:
                user32.SetWindowPos(hwnd, 0, 100, 100, 1000, 620, 0x0004 | 0x0010)
            self.is_maximized = False
        else:
            # Save normal bounds before maximizing
            rect = ctypes.wintypes.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(rect))
            self._normal_bounds = (rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top)

            class MONITORINFO(ctypes.Structure):
                _fields_ = [
                    ('cbSize', ctypes.wintypes.DWORD),
                    ('rcMonitor', ctypes.wintypes.RECT),
                    ('rcWork', ctypes.wintypes.RECT),
                    ('dwFlags', ctypes.wintypes.DWORD)
                ]

            mi = MONITORINFO()
            mi.cbSize = ctypes.sizeof(MONITORINFO)
            hmon = user32.MonitorFromWindow(hwnd, 2)  # MONITOR_DEFAULTTONEAREST
            if hmon and user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
                rc = mi.rcWork
                x = rc.left
                y = rc.top
                w = rc.right - rc.left
                h = rc.bottom - rc.top
            else:
                rc = ctypes.wintypes.RECT()
                user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rc), 0)
                x = rc.left
                y = rc.top
                w = rc.right - rc.left
                h = rc.bottom - rc.top

            user32.SetWindowPos(hwnd, 0, int(x), int(y), int(w), int(h), 0x0004 | 0x0010)
            self.is_maximized = True

        return self.is_maximized

    def get_window_geometry(self) -> dict[str, int]:
        """Returns current window screen coordinates and dimensions."""
        hwnd = self._get_hwnd()
        if hwnd and os.name == "nt":
            import ctypes
            import ctypes.wintypes
            rect = ctypes.wintypes.RECT()
            ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(rect))
            return {
                "x": rect.left,
                "y": rect.top,
                "width": rect.right - rect.left,
                "height": rect.bottom - rect.top
            }
        if self._window:
            return {
                "x": self._window.x,
                "y": self._window.y,
                "width": self._window.width,
                "height": self._window.height
            }
        return {"x": 100, "y": 100, "width": 1000, "height": 620}

    def set_window_geometry(self, x: int, y: int, width: int, height: int) -> bool:
        """Sets window position and size smoothly via native Win32 API."""
        hwnd = self._get_hwnd()
        if hwnd and os.name == "nt":
            import ctypes
            # SWP_NOZORDER (0x0004) | SWP_NOACTIVATE (0x0010)
            ctypes.windll.user32.SetWindowPos(hwnd, 0, int(x), int(y), int(width), int(height), 0x0004 | 0x0010)
            return True
        if self._window:
            self._window.move(int(x), int(y))
            self._window.resize(int(width), int(height))
            return True
        return False

    def close_window(self):
        if self._window:
            self._window.destroy()

