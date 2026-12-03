from __future__ import annotations

import hashlib
import os
import platform
import sys
import threading
import time
import uuid
from typing import Any

if os.name == "nt":
    import ctypes
    import ctypes.wintypes
    import winreg

_WATCHDOG_STARTED = False
_WATCHDOG_LOCK = threading.Lock()
_DEVICE_ID_CACHE: str | None = None


def _read_win_reg_str(hive: Any, subkey: str, value_name: str) -> str:
    if os.name != "nt":
        return ""
    try:
        access = winreg.KEY_READ | getattr(winreg, "KEY_WOW64_64KEY", 0)
        with winreg.OpenKey(hive, subkey, 0, access) as key:
            val, _ = winreg.QueryValueEx(key, value_name)
            return str(val or "").strip()
    except OSError:
        return ""


def get_device_id() -> str:
    """Returns a stable SHA-256 hardware identifier for the current machine."""
    global _DEVICE_ID_CACHE
    if _DEVICE_ID_CACHE:
        return _DEVICE_ID_CACHE

    parts: list[str] = []
    if os.name == "nt":
        machine_guid = _read_win_reg_str(
            winreg.HKEY_LOCAL_MACHINE,
            r"SOFTWARE\Microsoft\Cryptography",
            "MachineGuid",
        )
        if machine_guid:
            parts.append(machine_guid)
        for name in ("SystemProductName", "BaseBoardProduct"):
            bios_val = _read_win_reg_str(
                winreg.HKEY_LOCAL_MACHINE,
                r"HARDWARE\DESCRIPTION\System\BIOS",
                name,
            )
            if bios_val:
                parts.append(bios_val)
        proc = os.environ.get("PROCESSOR_IDENTIFIER", "").strip()
        if proc:
            parts.append(proc)
        arch = platform.machine().strip()
        if arch:
            parts.append(arch)

    if not parts:
        parts = [str(uuid.getnode()), platform.node().strip() or "unknown", platform.machine().strip() or "unknown"]

    raw_fp = "CheatingMommy::HWID::v1:" + "|".join(parts)
    _DEVICE_ID_CACHE = hashlib.sha256(raw_fp.encode("utf-8")).hexdigest()
    return _DEVICE_ID_CACHE


def is_debugger_detected() -> bool:
    """Checks for active Python tracers or native Windows debuggers."""
    if sys.gettrace() is not None:
        return True

    if os.name != "nt":
        return False

    try:
        kernel32 = ctypes.windll.kernel32
        kernel32.GetCurrentProcess.restype = ctypes.wintypes.HANDLE
        kernel32.IsDebuggerPresent.restype = ctypes.wintypes.BOOL
        if kernel32.IsDebuggerPresent() != 0:
            return True

        h_proc = kernel32.GetCurrentProcess()
        pb_debugger = ctypes.wintypes.BOOL(0)
        kernel32.CheckRemoteDebuggerPresent.argtypes = [
            ctypes.wintypes.HANDLE,
            ctypes.POINTER(ctypes.wintypes.BOOL),
        ]
        kernel32.CheckRemoteDebuggerPresent.restype = ctypes.wintypes.BOOL
        if kernel32.CheckRemoteDebuggerPresent(h_proc, ctypes.byref(pb_debugger)):
            if pb_debugger.value != 0:
                return True

        ntdll = ctypes.windll.ntdll
        ntdll.NtQueryInformationProcess.argtypes = [
            ctypes.wintypes.HANDLE,
            ctypes.wintypes.ULONG,
            ctypes.c_void_p,
            ctypes.wintypes.ULONG,
            ctypes.POINTER(ctypes.wintypes.ULONG),
        ]
        ntdll.NtQueryInformationProcess.restype = ctypes.c_long
        debug_port = ctypes.c_size_t(0)
        status = ntdll.NtQueryInformationProcess(
            h_proc,
            7,  # ProcessDebugPort
            ctypes.byref(debug_port),
            ctypes.sizeof(debug_port),
            None,
        )
        if status == 0 and debug_port.value != 0:
            return True
    except Exception:
        pass

    return False


def _security_watchdog() -> None:
    """Periodically verifies runtime integrity in the background."""
    while True:
        time.sleep(2.5)
        if is_debugger_detected():
            os._exit(1)


def enforce_runtime_security() -> None:
    """Activates anti-debug and anti-trace protections in frozen/forced builds."""
    global _WATCHDOG_STARTED

    is_frozen = getattr(sys, "frozen", False)
    force_sec = os.environ.get("CM_FORCE_SECURITY") == "1"
    if not (is_frozen or force_sec):
        return

    try:
        sys.settrace(None)
        sys.setprofile(None)
        sys.settrace = lambda *args, **kwargs: None  # type: ignore[assignment]
        sys.setprofile = lambda *args, **kwargs: None  # type: ignore[assignment]
    except Exception:
        pass

    if is_debugger_detected():
        os._exit(1)

    with _WATCHDOG_LOCK:
        if not _WATCHDOG_STARTED:
            _WATCHDOG_STARTED = True
            t = threading.Thread(target=_security_watchdog, daemon=True)
            t.start()
