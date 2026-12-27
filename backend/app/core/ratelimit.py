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

PERSISTENT_CLIENT_GLOBAL_FAILURE_THRESHOLD = 500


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



_CLEANUP_LOCK = threading.Lock()
_CLEANUP_HITS = 0


def _maybe_prune_persistent_buckets(session, now) -> None:
    """Bound stale key growth without running a delete on every request."""
    global _CLEANUP_HITS
    should_prune = False
    with _CLEANUP_LOCK:
        _CLEANUP_HITS += 1
        if _CLEANUP_HITS >= 256:
            _CLEANUP_HITS = 0
            should_prune = True
    if should_prune:
        from sqlalchemy import delete

        session.execute(
            delete(RateLimitBucket).where(
                RateLimitBucket.window_started_at < now - timedelta(days=2)
            )
        )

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
    _maybe_prune_persistent_buckets(session, now)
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



def _persistent_key_hash(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def _persistent_login_key_pair(account_hash: str, client_key: str) -> str:
    return f"login:account-client:{account_hash}:{client_key}"


def _persistent_login_key_client(client_key: str) -> str:
    return f"login:client-global:{client_key}"


def _login_blocked(session, key: str) -> bool:
    from app.models.security import RateLimitBucket

    row = session.get(RateLimitBucket, _persistent_key_hash(key))
    if row is None or row.blocked_until is None:
        return False
    return as_aware(row.blocked_until) > utcnow()


def persistent_login_is_blocked(database, account_hash: str, client_key: str) -> bool:
    """Check durable account+client and client-global lockouts."""
    with database.session() as session:
        return (
            _login_blocked(session, _persistent_login_key_client(client_key))
            or _login_blocked(session, _persistent_login_key_pair(account_hash, client_key))
        )


def _record_persistent_login_failure(
    session, key: str, threshold: int, window_seconds: float, lockout_seconds: float
) -> None:
    dialect = session.get_bind().dialect.name
    insert = pg_insert if dialect == "postgresql" else sqlite_insert if dialect == "sqlite" else None
    if insert is None:
        raise RuntimeError(f"Unsupported login-lockout database dialect: {dialect}")

    now = utcnow()
    cutoff = now - timedelta(seconds=window_seconds)
    table = RateLimitBucket.__table__
    key_hash = _persistent_key_hash(key)
    reset_window = table.c.window_started_at <= cutoff
    statement = insert(table).values(
        key_hash=key_hash,
        window_started_at=now,
        hit_count=1,
        blocked_until=None,
    )
    statement = statement.on_conflict_do_update(
        index_elements=[table.c.key_hash],
        set_={
            "window_started_at": case((reset_window, now), else_=table.c.window_started_at),
            "hit_count": case((reset_window, 1), else_=table.c.hit_count + 1),
            "blocked_until": case(
                (reset_window, None),
                (table.c.hit_count + 1 >= threshold, now + timedelta(seconds=lockout_seconds)),
                else_=table.c.blocked_until,
            ),
        },
    )
    session.execute(statement)


def persistent_login_failure(database, account_hash: str, client_key: str) -> None:
    """Atomically record both dimensions of the durable login lockout."""
    with database.session() as session:
        _record_persistent_login_failure(
            session,
            _persistent_login_key_pair(account_hash, client_key),
            threshold=3,
            window_seconds=300,
            lockout_seconds=60,
        )
        _record_persistent_login_failure(
            session,
            _persistent_login_key_client(client_key),
            threshold=PERSISTENT_CLIENT_GLOBAL_FAILURE_THRESHOLD,
            window_seconds=300,
            lockout_seconds=60,
        )


def persistent_login_success(database, account_hash: str, client_key: str) -> None:
    """Clear both durable login-failure dimensions after successful auth."""
    with database.session() as session:
        session.query(RateLimitBucket).filter(
            RateLimitBucket.key_hash.in_(
                [
                    _persistent_key_hash(_persistent_login_key_pair(account_hash, client_key)),
                    _persistent_key_hash(_persistent_login_key_client(client_key)),
                ]
            )
        ).delete(synchronize_session=False)



def persistent_ai_quota_check(
    session, user_id: int, daily_limit: int, user_hourly_limit: int
) -> tuple[bool, bool]:
    """Atomically reserve global-daily and per-user-hourly AI call slots.

    A savepoint ensures a denied request consumes neither quota. PostgreSQL
    serializes concurrent upserts across all application instances.
    """
    savepoint = session.begin_nested()
    try:
        daily_allowed, _ = persistent_hit(
            session, "ai:daily", daily_limit, window_seconds=86400
        )
        user_allowed, _ = persistent_hit(
            session, f"ai:user:{user_id}", user_hourly_limit, window_seconds=3600
        )
        if daily_allowed and user_allowed:
            savepoint.commit()
            return True, True
        savepoint.rollback()
        return daily_allowed, user_allowed
    except Exception:
        savepoint.rollback()
        raise
