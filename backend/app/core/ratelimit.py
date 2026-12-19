"""In-memory sliding-window rate limiter.

Single-process by design for the demo (documented limitation, DECISIONS D-005).
"""

import threading
import time
from collections import deque


class SlidingWindowLimiter:
    def __init__(self) -> None:
        self._events: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def hit(self, key: str, limit: int, window_seconds: float = 60.0) -> tuple[bool, float]:
        """Record a hit. Returns (allowed, retry_after_seconds)."""
        now = time.monotonic()
        with self._lock:
            queue = self._events.setdefault(key, deque())
            while queue and now - queue[0] >= window_seconds:
                queue.popleft()
            if len(queue) >= limit:
                retry_after = window_seconds - (now - queue[0])
                return False, max(retry_after, 0.1)
            queue.append(now)
            return True, 0.0

    def reset(self) -> None:
        with self._lock:
            self._events.clear()
