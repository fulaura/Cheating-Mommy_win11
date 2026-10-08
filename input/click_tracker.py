from __future__ import annotations

import threading
import time


class ClickTracker:
    def __init__(self, max_interval: float = 0.45):
        self.max_interval = max_interval
        self.history: dict[tuple[str, tuple[str, ...]], list[float]] = {}
        self.lock = threading.Lock()

    def register_click(self, btn: str, active_mods: set[str]) -> list[str]:
        now = time.time()
        mods_key = tuple(sorted(list(active_mods)))
        key = (btn, mods_key)

        with self.lock:
            prev = self.history.get(key, [])
            chain: list[float] = []
            for t in reversed(prev):
                if not chain:
                    if (now - t) <= self.max_interval:
                        chain.append(t)
                else:
                    if (chain[-1] - t) <= self.max_interval:
                        chain.append(t)
                    else:
                        break
            chain.reverse()
            chain.append(now)
            self.history[key] = chain

            count = len(chain)
            events: list[str] = []
            if count >= 3:
                events.append(f"triple_{btn}")
                self.history[key] = []
            elif count == 2:
                events.append(f"double_{btn}")

            events.append(btn)
            return events
