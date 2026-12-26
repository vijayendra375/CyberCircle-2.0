"""In-memory sliding-window rate limiter.

Single-process by design for the demo (documented limitation, DECISIONS D-005).

Idle keys are pruned periodically (H3): every ``_PRUNE_EVERY`` recorded hits,
keys whose newest event is older than the window are dropped so long-running
processes do not accumulate one deque per historical client. The clock is
injectable for deterministic tests.
"""

import threading
import time
from collections import deque
from collections.abc import Callable


class SlidingWindowLimiter:
    _PRUNE_EVERY = 256
    _PRUNE_WINDOW_S = 60.0  # max configured window; conservative for all classes

    def __init__(self, clock: Callable[[], float] | None = None) -> None:
        self._events: dict[str, deque[float]] = {}
        self._lock = threading.Lock()
        self._clock = clock
        self._hits_since_prune = 0

    def hit(self, key: str, limit: int, window_seconds: float = 60.0) -> tuple[bool, float]:
        """Record a hit. Returns (allowed, retry_after_seconds)."""
        # Resolved at call time so tests may monkeypatch the module clock.
        now = self._clock() if self._clock is not None else time.monotonic()
        with self._lock:
            queue = self._events.setdefault(key, deque())
            while queue and now - queue[0] >= window_seconds:
                queue.popleft()
            if len(queue) >= limit:
                retry_after = window_seconds - (now - queue[0])
                return False, max(retry_after, 0.1)
            queue.append(now)
            self._hits_since_prune += 1
            if self._hits_since_prune >= self._PRUNE_EVERY:
                self._hits_since_prune = 0
                self._prune_locked(now)
            return True, 0.0

    def _prune_locked(self, now: float) -> None:
        stale = [
            key
            for key, queue in self._events.items()
            if not queue or now - queue[-1] >= self._PRUNE_WINDOW_S
        ]
        for key in stale:
            del self._events[key]

    def key_count(self) -> int:
        """Number of tracked keys (test/observability hook)."""
        with self._lock:
            return len(self._events)

    def reset(self) -> None:
        with self._lock:
            self._events.clear()
            self._hits_since_prune = 0
