"""Rate limiting for local tests and shared production deployments."""

import hashlib
import threading
import time
from collections import deque
from collections.abc import Callable
from datetime import timedelta

from sqlalchemy import case
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.core.time import as_aware, utcnow
from app.models.security import RateLimitBucket


class SlidingWindowLimiter:
    """Process-local sliding window retained for isolated development/tests."""

    _PRUNE_EVERY = 256
    _PRUNE_WINDOW_S = 60.0

    def __init__(self, clock: Callable[[], float] | None = None) -> None:
        self._events: dict[str, deque[float]] = {}
        self._lock = threading.Lock()
        self._clock = clock
        self._hits_since_prune = 0

    def hit(self, key: str, limit: int, window_seconds: float = 60.0) -> tuple[bool, float]:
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
            key for key, queue in self._events.items()
            if not queue or now - queue[-1] >= self._PRUNE_WINDOW_S
        ]
        for key in stale:
            del self._events[key]

    def key_count(self) -> int:
        with self._lock:
            return len(self._events)

    def reset(self) -> None:
        with self._lock:
            self._events.clear()
            self._hits_since_prune = 0


def persistent_hit(session, key: str, limit: int, window_seconds: float = 60.0) -> tuple[bool, float]:
    """Atomically record a fixed-window hit in PostgreSQL/SQLite shared storage.

    A single upsert prevents independent Vercel instances from admitting
    requests using isolated process memory. Only a one-way key hash is stored.
    """
    if limit < 1 or window_seconds <= 0:
        raise ValueError("Rate-limit bounds must be positive")
    dialect = session.get_bind().dialect.name
    insert = pg_insert if dialect == "postgresql" else sqlite_insert if dialect == "sqlite" else None
    if insert is None:
        raise RuntimeError(f"Unsupported rate-limit database dialect: {dialect}")

    now = utcnow()
    cutoff = now - timedelta(seconds=window_seconds)
    table = RateLimitBucket.__table__
    key_hash = hashlib.sha256(key.encode("utf-8")).hexdigest()
    reset_window = table.c.window_started_at <= cutoff
    statement = insert(table).values(
        key_hash=key_hash,
        window_started_at=now,
        hit_count=1,
    )
    statement = statement.on_conflict_do_update(
        index_elements=[table.c.key_hash],
        set_={
            "window_started_at": case((reset_window, now), else_=table.c.window_started_at),
            "hit_count": case((reset_window, 1), else_=table.c.hit_count + 1),
        },
    ).returning(table.c.window_started_at, table.c.hit_count)

    window_started_at, hit_count = session.execute(statement).one()
    if hit_count <= limit:
        return True, 0.0
    started = as_aware(window_started_at)
    retry_after = window_seconds - (now - started).total_seconds()
    return False, max(retry_after, 0.1)
