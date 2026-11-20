from __future__ import annotations

import os
import sys
import threading
import time

if os.name == "nt":
    import ctypes
    import ctypes.wintypes

_WATCHDOG_STARTED = False
_WATCHDOG_LOCK = threading.Lock()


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
