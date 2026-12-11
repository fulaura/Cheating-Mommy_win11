from __future__ import annotations

import ctypes
import ctypes.wintypes
import os
import sys
import threading
import time
import webview

# Ensure project root is in sys.path
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from core.credentials import get_appdata_dir, is_portable_mode
from core.security import enforce_runtime_security
from launcher.api import LauncherApi


def _init_launcher_streams() -> None:
    if sys.stdout is not None and sys.stderr is not None:
        return
    try:
        app_dir = get_appdata_dir()
        os.makedirs(app_dir, exist_ok=True)
        target_log = os.path.join(app_dir, "launcher.log")
        stream = open(target_log, "a", encoding="utf-8")
    except OSError:
        stream = open(os.devnull, "w", encoding="utf-8")
    if sys.stdout is None:
        sys.stdout = stream
    if sys.stderr is None:
        sys.stderr = stream


_init_launcher_streams()


def apply_native_window_styling(api: LauncherApi):
    """Applies native Windows styles: resizable thick frame, window icon, and taskbar support."""
    time.sleep(0.4)
    if os.name != "nt":
        return

    hwnd = api._get_hwnd()
    if not hwnd:
        return

    user32 = ctypes.windll.user32

    # Enable native resizing border & maximize/minimize capabilities
    # WS_THICKFRAME (0x00040000) | WS_MINIMIZEBOX (0x00020000) | WS_MAXIMIZEBOX (0x00010000)
    GWL_STYLE = -16
    WS_THICKFRAME = 0x00040000
    WS_MINIMIZEBOX = 0x00020000
    WS_MAXIMIZEBOX = 0x00010000

    try:
        style = user32.GetWindowLongW(hwnd, GWL_STYLE)
        style |= (WS_THICKFRAME | WS_MINIMIZEBOX | WS_MAXIMIZEBOX)
        user32.SetWindowLongW(hwnd, GWL_STYLE, style)
        # SWP_FRAMECHANGED (0x0020) | SWP_NOMOVE (0x0002) | SWP_NOSIZE (0x0001) | SWP_NOZORDER (0x0004)
        user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x0020 | 0x0002 | 0x0001 | 0x0004)
    except Exception:
        pass

    # Set Window Icon from launcher_icon.ico
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        icon_path = os.path.join(sys._MEIPASS, "launcher", "launcher_icon.ico")
        if not os.path.isfile(icon_path):
            icon_path = os.path.join(sys._MEIPASS, "launcher_icon.ico")
    else:
        launcher_dir = os.path.dirname(os.path.abspath(__file__))
        icon_path = os.path.join(launcher_dir, "launcher_icon.ico")

    if not os.path.isfile(icon_path):
        icon_path = os.path.join(PROJECT_ROOT, "icon.ico")

    if os.path.isfile(icon_path):
        try:
            IMAGE_ICON = 1
            LR_LOADFROMFILE = 0x00000010
            LR_DEFAULTSIZE = 0x00000040
            h_icon = user32.LoadImageW(None, icon_path, IMAGE_ICON, 0, 0, LR_LOADFROMFILE | LR_DEFAULTSIZE)
            if h_icon:
                WM_SETICON = 0x0080
                ICON_SMALL = 0
                ICON_BIG = 1
                user32.SendMessageW(hwnd, WM_SETICON, ICON_SMALL, h_icon)
                user32.SendMessageW(hwnd, WM_SETICON, ICON_BIG, h_icon)
        except Exception:
            pass

    # Apply persisted launcher settings (stealth / taskbar visibility)
    try:
        saved_settings = api._load_preferences()
        if saved_settings:
            api.apply_launcher_settings(saved_settings)
    except Exception:
        pass


def run_launcher():
    enforce_runtime_security()
    # Set Windows DPI Awareness
    if os.name == "nt":
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass

    api = LauncherApi()
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        web_dir = os.path.join(sys._MEIPASS, "launcher", "web")
        if not os.path.isdir(web_dir):
            web_dir = os.path.join(sys._MEIPASS, "web")
    else:
        web_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")

    html_path = os.path.join(web_dir, "index.html")

    window = webview.create_window(
        title="Cheating Mommy Launcher",
        url=html_path,
        js_api=api,
        width=1220,
        height=740,
        min_size=(800, 500),
        frameless=True,
        resizable=True,
        easy_drag=False,
        background_color="#08090a",
    )
    api.set_window(window)

    # Start background thread to apply native styling and icon once HWND is active
    threading.Thread(target=apply_native_window_styling, args=(api,), daemon=True).start()

    # Start pywebview engine (keep WebView2 cache on USB in portable mode)
    if is_portable_mode():
        storage_dir = os.path.join(get_appdata_dir(), "webview_data")
        os.makedirs(storage_dir, exist_ok=True)
        webview.start(debug=False, private_mode=False, storage_path=storage_dir)
    else:
        webview.start(debug=False)


if __name__ == "__main__":
    run_launcher()
