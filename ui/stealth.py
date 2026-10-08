from __future__ import annotations

import ctypes
import ctypes.wintypes
import os
import tkinter as tk

if os.name == "nt":
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass

user32 = ctypes.WinDLL("user32", use_last_error=True) if os.name == "nt" else None
GA_ROOT = 2
WDA_NONE = 0x00000000
WDA_EXCLUDEFROMCAPTURE = 0x00000011
GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_APPWINDOW = 0x00040000
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020
SW_HIDE = 0
SW_SHOW = 5

if user32:
    user32.SetWindowDisplayAffinity.argtypes = (ctypes.wintypes.HWND, ctypes.wintypes.DWORD)
    user32.SetWindowDisplayAffinity.restype = ctypes.wintypes.BOOL
    user32.GetAncestor.argtypes = (ctypes.wintypes.HWND, ctypes.wintypes.UINT)
    user32.GetAncestor.restype = ctypes.wintypes.HWND
    user32.IsWindow.argtypes = (ctypes.wintypes.HWND,)
    user32.IsWindow.restype = ctypes.wintypes.BOOL
    _get_long_ptr = getattr(user32, "GetWindowLongPtrW", user32.GetWindowLongW)
    _set_long_ptr = getattr(user32, "SetWindowLongPtrW", user32.SetWindowLongW)
    _get_long_ptr.argtypes = (ctypes.wintypes.HWND, ctypes.wintypes.INT)
    _get_long_ptr.restype = ctypes.c_longlong
    _set_long_ptr.argtypes = (ctypes.wintypes.HWND, ctypes.wintypes.INT, ctypes.c_longlong)
    _set_long_ptr.restype = ctypes.c_longlong
    user32.SetWindowPos.argtypes = (
        ctypes.wintypes.HWND,
        ctypes.wintypes.HWND,
        ctypes.wintypes.INT,
        ctypes.wintypes.INT,
        ctypes.wintypes.INT,
        ctypes.wintypes.INT,
        ctypes.wintypes.UINT,
    )
    user32.SetWindowPos.restype = ctypes.wintypes.BOOL
    user32.ShowWindow.argtypes = (ctypes.wintypes.HWND, ctypes.wintypes.INT)
    user32.ShowWindow.restype = ctypes.wintypes.BOOL
    user32.SetForegroundWindow.argtypes = (ctypes.wintypes.HWND,)
    user32.SetForegroundWindow.restype = ctypes.wintypes.BOOL
else:
    _get_long_ptr = None
    _set_long_ptr = None


def set_capture_exclusion(hwnd: int, hide: bool = True) -> None:
    if not user32:
        return
    hwnd_root = user32.GetAncestor(hwnd, GA_ROOT)
    if not user32.IsWindow(hwnd_root):
        return
    affinity = WDA_EXCLUDEFROMCAPTURE if hide else WDA_NONE
    user32.SetWindowDisplayAffinity(hwnd_root, affinity)


def set_taskbar_visibility(hwnd: int, hide: bool = True) -> None:
    if not user32 or _get_long_ptr is None or _set_long_ptr is None:
        return
    hwnd_root = user32.GetAncestor(hwnd, GA_ROOT)
    if not user32.IsWindow(hwnd_root):
        return
    style = _get_long_ptr(hwnd_root, GWL_EXSTYLE)
    if hide:
        style |= WS_EX_TOOLWINDOW
        style &= ~WS_EX_APPWINDOW
    else:
        style |= WS_EX_APPWINDOW
        style &= ~WS_EX_TOOLWINDOW
    _set_long_ptr(hwnd_root, GWL_EXSTYLE, style)
    user32.SetWindowPos(
        hwnd_root,
        None,
        0,
        0,
        0,
        0,
        SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED,
    )


def show_window(root: tk.Tk) -> None:
    root.deiconify()
    try:
        root.attributes("-topmost", True)
    except tk.TclError:
        pass
    root.lift()
    root.focus_force()
    if user32:
        user32.ShowWindow(root.winfo_id(), SW_SHOW)
        user32.SetForegroundWindow(root.winfo_id())
    try:
        root.attributes("-topmost", False)
    except tk.TclError:
        pass


def hide_window(root: tk.Tk) -> None:
    if user32:
        user32.ShowWindow(root.winfo_id(), SW_HIDE)
    root.withdraw()
