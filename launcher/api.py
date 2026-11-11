from __future__ import annotations

import ctypes
import ctypes.wintypes
import json
import os
import subprocess
import sys
import threading
from typing import Any

# Ensure project root is in sys.path
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from core.config import (
    CONFIG_PATH,
    get_base_dir,
    load_app_metadata,
    load_config,
)
from core.credentials import get_credentials_path, load_credentials


class LauncherApi:
    """Python bridge for pywebview to communicate with Cheating Mommy Launcher."""

    def __init__(self, window=None):
        self._window = window
        self.is_maximized = False
        self._normal_bounds: tuple[int, int, int, int] | None = None
        self._processes: dict[str, subprocess.Popen] = {}

    def set_window(self, window):
        self._window = window

    # =========================================================================
    # Native Window Handle (HWND)
    # =========================================================================
    def _get_hwnd(self) -> int | None:
        """Finds the native Win32 HWND for the pywebview window."""
        if not self._window or os.name != "nt":
            return None

        # Try pywebview internal handle
        try:
            if hasattr(self._window, "gui") and hasattr(self._window.gui, "handle"):
                return int(self._window.gui.handle)
        except Exception:
            pass

        # Find by window title
        user32 = ctypes.windll.user32
        title = getattr(self._window, "title", "Cheating Mommy Launcher")
        hwnd = user32.FindWindowW(None, title)
        if hwnd:
            return hwnd

        # Fallback enum windows
        found_hwnd = None
        def enum_cb(h, _):
            nonlocal found_hwnd
            length = user32.GetWindowTextLengthW(h)
            if length > 0:
                buf = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(h, buf, length + 1)
                if "Cheating Mommy Launcher" in buf.value:
                    found_hwnd = h
                    return False
            return True

        WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.wintypes.HWND, ctypes.wintypes.LPARAM)
        user32.EnumWindows(WNDENUMPROC(enum_cb), 0)
        return found_hwnd

    # =========================================================================
    # Window Controls (Minimize, Maximize / Restore, Close)
    # =========================================================================
    def minimize_window(self):
        """Minimizes the launcher window."""
        if self._window:
            self._window.minimize()

    def toggle_maximize(self) -> bool:
        """Maximizes window to the monitor work area (never covering the taskbar) or restores."""
        hwnd = self._get_hwnd()
        if not hwnd or os.name != "nt":
            if self._window:
                if self.is_maximized:
                    self._window.restore()
                    self.is_maximized = False
                else:
                    self._window.maximize()
                    self.is_maximized = True
            return self.is_maximized

        user32 = ctypes.windll.user32

        if self.is_maximized:
            # Restore to previous normal bounds
            if self._normal_bounds:
                x, y, w, h = self._normal_bounds
                user32.SetWindowPos(hwnd, 0, int(x), int(y), int(w), int(h), 0x0004 | 0x0010)
            else:
                user32.SetWindowPos(hwnd, 0, 100, 100, 1220, 740, 0x0004 | 0x0010)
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

    def close_window(self):
        """Closes the launcher."""
        if self._window:
            self._window.destroy()

    def start_resize(self, direction: str) -> bool:
        """Initiates native OS window resizing in the given direction."""
        hwnd = self._get_hwnd()
        if not hwnd or os.name != "nt":
            return False

        # Win32 SC_SIZE command constants (Universal on all Windows versions)
        # SC_SIZE (0xF000) + direction: 1=Left, 2=Right, 3=Top, 4=TopLeft, 5=TopRight, 6=Bottom, 7=BottomLeft, 8=BottomRight
        SC_MAP = {
            "left": 0xF001,
            "right": 0xF002,
            "top": 0xF003,
            "top-left": 0xF004,
            "top-right": 0xF005,
            "bottom": 0xF006,
            "bottom-left": 0xF007,
            "bottom-right": 0xF008,
        }

        sc_code = SC_MAP.get(direction.lower())
        if not sc_code:
            return False

        user32 = ctypes.windll.user32
        user32.ReleaseCapture()
        user32.SendMessageW(hwnd, 0x0112, sc_code, 0)  # WM_SYSCOMMAND, SC_SIZE + direction
        return True

    def start_drag(self) -> bool:
        """Initiates native OS window dragging."""
        hwnd = self._get_hwnd()
        if not hwnd or os.name != "nt":
            return False
        user32 = ctypes.windll.user32
        user32.ReleaseCapture()
        user32.SendMessageW(hwnd, 0x00A1, 2, 0)  # WM_NCLBUTTONDOWN, HTCAPTION
        return True

    # =========================================================================
    # Application Launching & Process Management
    # =========================================================================
    def launch_app(self, app_id: str) -> dict[str, Any]:
        """
        Launches one of the 3 applications:
          - 'cheating-mommy'        -> GUI overlay
          - 'cheating-mommy-console'-> Console overlay
          - 'mommy-tool'            -> Standalone ESP32 device server
        """
        base_dir = get_base_dir()
        dist_dir = os.path.join(base_dir, "dist")
        app_name, _ = load_app_metadata()

        cmd = []
        creationflags = 0

        if app_id == "cheating-mommy":
            exe_dist = os.path.join(dist_dir, f"{app_name}.exe")
            exe_base = os.path.join(base_dir, f"{app_name}.exe")
            script_main = os.path.join(base_dir, "main.py")

            if os.path.isfile(exe_dist):
                cmd = [exe_dist]
                creationflags = subprocess.DETACHED_PROCESS if os.name == "nt" else 0
            elif os.path.isfile(exe_base):
                cmd = [exe_base]
                creationflags = subprocess.DETACHED_PROCESS if os.name == "nt" else 0
            elif os.path.isfile(script_main):
                py_bin = sys.executable
                pyw = os.path.join(os.path.dirname(py_bin), "pythonw.exe")
                if os.path.isfile(pyw):
                    py_bin = pyw
                cmd = [py_bin, script_main]
                creationflags = subprocess.DETACHED_PROCESS if os.name == "nt" else 0

        elif app_id == "cheating-mommy-console":
            exe_dist = os.path.join(dist_dir, f"{app_name}_console.exe")
            exe_base = os.path.join(base_dir, f"{app_name}_console.exe")
            script_main = os.path.join(base_dir, "main.py")

            if os.path.isfile(exe_dist):
                cmd = [exe_dist]
                creationflags = subprocess.CREATE_NEW_CONSOLE
            elif os.path.isfile(exe_base):
                cmd = [exe_base]
                creationflags = subprocess.CREATE_NEW_CONSOLE
            elif os.path.isfile(script_main):
                cmd = [sys.executable, script_main]
                creationflags = subprocess.CREATE_NEW_CONSOLE

        elif app_id == "mommy-tool":
            exe_dist = os.path.join(dist_dir, "Mommy Tool.exe")
            exe_base = os.path.join(base_dir, "Mommy Tool.exe")
            script_mommy = os.path.join(base_dir, "mommy_tool.py")

            if os.path.isfile(exe_dist):
                cmd = [exe_dist]
                creationflags = subprocess.CREATE_NEW_CONSOLE
            elif os.path.isfile(exe_base):
                cmd = [exe_base]
                creationflags = subprocess.CREATE_NEW_CONSOLE
            elif os.path.isfile(script_mommy):
                cmd = [sys.executable, script_mommy]
                creationflags = subprocess.CREATE_NEW_CONSOLE

        if not cmd:
            return {"success": False, "message": f"Could not find executable or script for '{app_id}'"}

        try:
            proc = subprocess.Popen(
                cmd,
                cwd=base_dir,
                creationflags=creationflags,
                close_fds=True if os.name != "nt" else False,
            )
            self._processes[app_id] = proc
            return {"success": True, "app": app_id, "pid": proc.pid, "message": f"Launched {app_id}"}
        except Exception as exc:
            return {"success": False, "message": f"Failed to launch {app_id}: {exc}"}

    def get_running_apps(self) -> dict[str, bool]:
        """Checks which applications are currently running."""
        status = {
            "cheating-mommy": False,
            "cheating-mommy-console": False,
            "mommy-tool": False,
        }

        # Check tracked subprocesses first
        for app_id, proc in list(self._processes.items()):
            if proc.poll() is None:
                status[app_id] = True
            else:
                self._processes.pop(app_id, None)

        # Check system process list if on Windows
        if os.name == "nt":
            try:
                out = subprocess.check_output(
                    ["tasklist", "/FO", "CSV", "/NH"],
                    creationflags=subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0,
                    text=True,
                    errors="ignore"
                ).lower()

                if "cheating mommy.exe" in out:
                    status["cheating-mommy"] = True
                if "cheating mommy_console.exe" in out:
                    status["cheating-mommy-console"] = True
                if "mommy tool.exe" in out:
                    status["mommy-tool"] = True
            except Exception:
                pass

        return status

    # =========================================================================
    # Data Loading & Synchronization
    # =========================================================================
    def load_all_data(self) -> dict[str, Any]:
        """Loads configuration, credentials, app metadata, and launcher preferences."""
        creds = load_credentials()
        cfg = load_config()
        _, version = load_app_metadata()

        prefs = {}
        pref_file = os.path.join(get_base_dir(), "launcher_config.json")
        if os.path.isfile(pref_file):
            try:
                with open(pref_file, "r", encoding="utf-8") as f:
                    prefs = json.load(f)
            except Exception:
                pass

        return {
            "config": cfg,
            "credentials": creds,
            "preferences": prefs,
            "version": version or "2.0.0",
        }

    def save_config(self, data: dict[str, Any]) -> dict[str, Any]:
        """Saves configuration changes back to config.json (and dist/config.json if exists)."""
        try:
            cfg = load_config()

            for key in ["mouse", "ocr", "hotkeys", "ui", "hint", "context_window", "device"]:
                if key in data and isinstance(data[key], dict):
                    cfg.setdefault(key, {})
                    cfg[key].update(data[key])
                elif key in data:
                    cfg[key] = data[key]

            # Save root config.json
            with open(CONFIG_PATH, "w", encoding="utf-8") as f:
                json.dump(cfg, f, indent=2)

            # Also sync to dist/config.json if it exists
            dist_cfg = os.path.join(get_base_dir(), "dist", "config.json")
            if os.path.isfile(dist_cfg):
                try:
                    with open(dist_cfg, "w", encoding="utf-8") as f:
                        json.dump(cfg, f, indent=2)
                except Exception:
                    pass

            return {"success": True, "message": "Configuration saved successfully."}
        except Exception as exc:
            return {"success": False, "message": f"Error saving configuration: {exc}"}

    def save_credentials(self, data: dict[str, str]) -> dict[str, Any]:
        """Saves credentials directly to %APPDATA%/Cheating Mommy/credentials.txt."""
        creds_path = get_credentials_path()
        try:
            os.makedirs(os.path.dirname(creds_path), exist_ok=True)
            with open(creds_path, "w", encoding="utf-8") as f:
                for k, v in data.items():
                    if v is not None:
                        f.write(f"{k}={v}\n")
            return {"success": True, "message": "Credentials saved successfully."}
        except Exception as exc:
            return {"success": False, "message": f"Error saving credentials: {exc}"}

    def save_preferences(self, prefs: dict[str, Any]) -> dict[str, Any]:
        """Saves launcher preferences (loadingMenu, closeLauncherOnRun, etc.) to launcher_config.json."""
        try:
            pref_file = os.path.join(get_base_dir(), "launcher_config.json")
            with open(pref_file, "w", encoding="utf-8") as f:
                json.dump(prefs, f, indent=2)
            return {"success": True, "message": "Launcher preferences saved."}
        except Exception as exc:
            return {"success": False, "message": str(exc)}

