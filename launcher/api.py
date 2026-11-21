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
    get_active_dev_key_hash,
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
            if hasattr(self._window, "native") and hasattr(self._window.native, "Handle"):
                return int(self._window.native.Handle)
        except Exception:
            pass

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

    def get_window_bounds(self) -> dict[str, int]:
        """Returns the current window bounds in screen coordinates."""
        hwnd = self._get_hwnd()
        if not hwnd or os.name != "nt":
            if self._window:
                return {
                    "x": int(getattr(self._window, "x", 100)),
                    "y": int(getattr(self._window, "y", 100)),
                    "w": int(getattr(self._window, "width", 1220)),
                    "h": int(getattr(self._window, "height", 740)),
                }
            return {"x": 100, "y": 100, "w": 1220, "h": 740}
        rect = ctypes.wintypes.RECT()
        ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(rect))
        return {
            "x": int(rect.left),
            "y": int(rect.top),
            "w": int(rect.right - rect.left),
            "h": int(rect.bottom - rect.top),
        }

    def set_window_bounds(self, x: int, y: int, w: int, h: int) -> bool:
        """Sets the window position and size in screen coordinates."""
        hwnd = self._get_hwnd()
        if not hwnd or os.name != "nt":
            if self._window:
                try:
                    self._window.move(int(x), int(y))
                    self._window.resize(int(w), int(h))
                    return True
                except Exception:
                    pass
            return False

        SWP_NOZORDER = 0x0004
        SWP_NOACTIVATE = 0x0010
        ctypes.windll.user32.SetWindowPos(
            hwnd,
            0,
            int(x),
            int(y),
            int(w),
            int(h),
            SWP_NOZORDER | SWP_NOACTIVATE,
        )
        return True

    def start_resize(self, direction: str) -> bool:
        """Initiates native OS window resizing in the given direction."""
        hwnd = self._get_hwnd()
        if not hwnd or os.name != "nt":
            return False

        # Non-client hit test codes for WM_NCLBUTTONDOWN (0x00A1)
        HT_MAP = {
            "left": 10,
            "right": 11,
            "top": 12,
            "top-left": 13,
            "top-right": 14,
            "bottom": 15,
            "bottom-left": 16,
            "bottom-right": 17,
        }

        ht_code = HT_MAP.get(direction.lower())
        if not ht_code:
            return False

        user32 = ctypes.windll.user32
        pt = ctypes.wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        lparam = (pt.y << 16) | (pt.x & 0xFFFF)
        user32.ReleaseCapture()
        user32.SendMessageW(hwnd, 0x00A1, ht_code, lparam)
        return True

    def apply_launcher_settings(self, settings: dict[str, Any]) -> dict[str, Any]:
        """Applies live stealth and taskbar settings to the launcher window."""
        hwnd = self._get_hwnd()
        hide_tray = bool(settings.get("hideTray", False))
        hide_capture = bool(settings.get("hideCapture", False))

        if hwnd and os.name == "nt":
            user32 = ctypes.windll.user32
            # 1. Taskbar visibility (Hide from Taskbar / Tray)
            _get_long = getattr(user32, "GetWindowLongPtrW", user32.GetWindowLongW)
            _set_long = getattr(user32, "SetWindowLongPtrW", user32.SetWindowLongW)
            GWL_EXSTYLE = -20
            WS_EX_TOOLWINDOW = 0x00000080
            WS_EX_APPWINDOW = 0x00040000
            SWP_FRAMECHANGED = 0x0020
            SWP_NOMOVE = 0x0002
            SWP_NOSIZE = 0x0001
            SWP_NOZORDER = 0x0004
            SW_HIDE = 0
            SW_SHOW = 5

            try:
                style = _get_long(hwnd, GWL_EXSTYLE)
                if hide_tray:
                    style |= WS_EX_TOOLWINDOW
                    style &= ~WS_EX_APPWINDOW
                else:
                    style |= WS_EX_APPWINDOW
                    style &= ~WS_EX_TOOLWINDOW
                user32.ShowWindow(hwnd, SW_HIDE)
                _set_long(hwnd, GWL_EXSTYLE, style)
                user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_FRAMECHANGED)
                user32.ShowWindow(hwnd, SW_SHOW)
            except Exception as e:
                print(f"[Launcher] Error updating taskbar visibility: {e}")

            # 2. Capture exclusion (Hide from Screen Capture)
            try:
                WDA_NONE = 0x00000000
                WDA_EXCLUDEFROMCAPTURE = 0x00000011
                affinity = WDA_EXCLUDEFROMCAPTURE if hide_capture else WDA_NONE
                user32.SetWindowDisplayAffinity(hwnd, affinity)
            except Exception as e:
                print(f"[Launcher] Error updating capture affinity: {e}")

        # Persist settings
        self.save_settings(settings)
        return {"success": True}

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
            "dev_key_hash": get_active_dev_key_hash(),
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
        """Saves encrypted credentials directly to %APPDATA%/Cheating Mommy/credentials.mommyfile."""
        try:
            from core.credentials import save_credentials as core_save_creds
            if core_save_creds(data):
                return {"success": True, "message": "Credentials saved successfully."}
            return {"success": False, "message": "Could not write credentials file."}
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

