"""Guardrails between the feed and the model."""
from __future__ import annotations

import threading
import time
import unicodedata
from collections import deque
from typing import Any, Callable


class RateLimiter:
    """Sliding one-minute window for this server process."""

    def __init__(self, per_minute: int, clock: Callable[[], float] = time.monotonic) -> None:
        self.per_minute = per_minute
        self._clock = clock
        self._calls: deque[float] = deque()
        self._lock = threading.Lock()

    def allow(self) -> bool:
        with self._lock:
            now = self._clock()
            while self._calls and now - self._calls[0] >= 60:
                self._calls.popleft()
            if len(self._calls) >= self.per_minute:
                return False
            self._calls.append(now)
            return True


def clean(value: Any, *, max_text: int = 200, max_items: int = 50, depth: int = 6) -> Any:
    """Bound size and strip control characters from untrusted feed values."""
    if isinstance(value, str):
        text = "".join(c for c in value if not unicodedata.category(c).startswith("C"))
        return text[:max_text]
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if depth <= 0:
        return None
    if isinstance(value, list):
        return [clean(v, max_text=max_text, max_items=max_items, depth=depth - 1)
                for v in value[:max_items]]
    if isinstance(value, dict):
        return {clean(str(k), max_text=60): clean(v, max_text=max_text, max_items=max_items,
                                                  depth=depth - 1)
                for k, v in list(value.items())[:max_items]}
    return None
