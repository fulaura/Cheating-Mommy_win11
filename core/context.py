from __future__ import annotations

import os
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any, Callable

from core.config import CONFIG_PATH, load_app_metadata, load_config
from core.credentials import get_credentials_path, load_credentials
from core.logger import log_ui, set_debug_enabled, set_ui_log_callback


def _safe_mtime(path: str) -> float:
    """Returns file modification timestamp or 0.0 if unavailable."""
    try:
        return os.path.getmtime(path) if os.path.isfile(path) else 0.0
    except OSError:
        return 0.0


@dataclass
class AppContext:
    config: dict[str, Any] = field(default_factory=load_config)
    credentials: dict[str, str] = field(default_factory=load_credentials)
    app_name: str = "Cheating Mommy"
    app_version: str = "1.3.1"
    commands_enabled: bool = True
    window_visible: bool = False
    debug: bool = False
    save_screenshot: bool = False
    custom_context: str = ""
    device_context: str = ""

    ui: Any = None
    busy_lock: threading.Lock = field(default_factory=threading.Lock)
    busy: bool = False
    typing_active: threading.Event = field(default_factory=threading.Event)
    typing_cancel: threading.Event = field(default_factory=threading.Event)
    last_screen_hash: str | None = None
    last_ocr_results: list[Any] | None = None
    last_crop_bbox: tuple[int, int, int, int] | None = None
    _config_mtime: float = 0.0
    _creds_mtime: float = 0.0
    executor: ThreadPoolExecutor = field(default_factory=lambda: ThreadPoolExecutor(max_workers=4, thread_name_prefix="cm_worker"))

    def __post_init__(self) -> None:
        self.app_name, self.app_version = load_app_metadata()
        self._config_mtime = _safe_mtime(CONFIG_PATH)
        self._creds_mtime = _safe_mtime(get_credentials_path())
        hotkeys_cfg = self.config.get("hotkeys", {})
        self.commands_enabled = bool(hotkeys_cfg.get("turned_on_by_default", True))
        self.window_visible = bool(hotkeys_cfg.get("visible_by_default", False))
        device_cfg = self.config.get("device", {})
        if "device_context" in device_cfg and not self.device_context:
            self.device_context = str(device_cfg.get("device_context", "") or "")
        if self.debug:
            set_debug_enabled(True)

    def refresh_if_modified(self) -> None:
        """Hot-reloads config.json or credentials.mommyfile if modified on disk."""
        cfg_mtime = _safe_mtime(CONFIG_PATH)
        if cfg_mtime > 0.0 and cfg_mtime != self._config_mtime:
            self.config = load_config()
            self._config_mtime = cfg_mtime
            self.last_ocr_results = None
            self.last_screen_hash = None
            print("[HotReload] Reloaded updated config.json", flush=True)

        cred_mtime = _safe_mtime(get_credentials_path())
        if cred_mtime > 0.0 and cred_mtime != self._creds_mtime:
            self.credentials = load_credentials()
            self._creds_mtime = cred_mtime
            print("[HotReload] Reloaded updated credentials.mommyfile", flush=True)

    def attach_ui(self, ui: Any) -> None:
        self.ui = ui
        if hasattr(ui, "log"):
            set_ui_log_callback(ui.log)

    def log(self, message: str) -> None:
        log_ui(message)

    def try_run_task(self, func: Callable[[], None]) -> bool:
        with self.busy_lock:
            if self.busy:
                return False
            self.busy = True

        def _runner() -> None:
            try:
                func()
            finally:
                with self.busy_lock:
                    self.busy = False

        self.executor.submit(_runner)
        return True

    def cancel_typing(self) -> bool:
        """Signals active natural typing to stop immediately."""
        if self.typing_active.is_set():
            self.typing_cancel.set()
            return True
        return False

    def toggle_commands(self) -> bool:
        self.commands_enabled = not self.commands_enabled
        if not self.commands_enabled:
            self.cancel_typing()
        state = "enabled" if self.commands_enabled else "disabled"
        print(f"commands {state}", flush=True)
        if self.ui and hasattr(self.ui, "on_commands_toggle"):
            self.ui.on_commands_toggle(self.commands_enabled)
        return self.commands_enabled

    def toggle_window(self) -> bool:
        if not self.commands_enabled:
            return self.window_visible
        self.window_visible = not self.window_visible
        if self.ui and hasattr(self.ui, "set_visible"):
            self.ui.set_visible(self.window_visible)
        return self.window_visible

    def set_custom_context(self, text: str) -> None:
        self.custom_context = text.strip()

    def clear_custom_context(self) -> None:
        self.custom_context = ""

    def set_device_context(self, text: str) -> None:
        self.device_context = text.strip()

    def clear_device_context(self) -> None:
        self.device_context = ""
