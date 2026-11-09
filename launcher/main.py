from __future__ import annotations

import ctypes
import os
import sys
import threading
import time
import webview

# Ensure project root is in sys.path
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

log_file = os.path.join(PROJECT_ROOT, "launcher.log")
if sys.stdout is None:
    sys.stdout = open(log_file, "a", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(log_file, "a", encoding="utf-8")

from launcher.api import LauncherApi


def run_launcher():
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
    web_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
    html_path = os.path.join(web_dir, "index.html")

    window = webview.create_window(
        title="Cheating Mommy Launcher",
        url=html_path,
        js_api=api,
        width=1000,
        height=620,
        min_size=(800, 500),
        frameless=True,
        resizable=True,
        easy_drag=False,
        background_color="#08090a",
    )
    api.set_window(window)

    # Start pywebview engine
    webview.start(debug=False)


if __name__ == "__main__":
    run_launcher()
