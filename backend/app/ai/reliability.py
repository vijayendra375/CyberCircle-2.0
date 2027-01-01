"""Process-lifetime reliability guards for the optional AI explainer.

Two guards, both honest and quota-protective (feature 25 / H2):

- ``CircuitBreaker``: 3 consecutive provider failures open the breaker;
  while open, NO external AI call is made and the deterministic
  explanation stands. After a 60 s cooldown the breaker half-opens (one
  trial call; one further failure reopens it immediately).
- ``RequestCaps``: a global daily call cap and a per-user hourly cap
  (rolling windows), configured from settings
  (``AI_DAILY_REQUEST_LIMIT`` / ``AI_USER_HOURLY_LIMIT``).

The circuit breaker is process-lifetime and in-memory. RequestCaps is the
in-memory quota implementation used by development/tests; production
PostgreSQL deployments reserve daily and per-user quota slots atomically in
the shared rate_limit_buckets table (migration c3d4e5f6a7b8).

Status mapping (the existing ``AiStatus`` enum is NOT renamed, per
maintainer decision; see docs/DECISIONS.md):
- breaker open            -> ``failed`` (message explains the breaker)
- daily/user cap reached  -> ``failed`` (message explains the quota)

The clock is injectable so tests are instant and deterministic.
"""

from __future__ import annotations

import time
from threading import Lock
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

BREAKER_FAILURE_THRESHOLD = 3
BREAKER_COOLDOWN_S = 60.0

# Safe defaults; override via AI_DAILY_REQUEST_LIMIT / AI_USER_HOURLY_LIMIT.
DEFAULT_DAILY_REQUEST_LIMIT = 200
DEFAULT_USER_HOURLY_LIMIT = 20


class CircuitBreaker:
    """Consecutive-failure breaker with a cooldown half-open trial."""

    def __init__(
        self,
        failure_threshold: int = BREAKER_FAILURE_THRESHOLD,
        cooldown_s: float = BREAKER_COOLDOWN_S,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._threshold = failure_threshold
        self._cooldown_s = cooldown_s
        self._clock = clock
        self._consecutive_failures = 0
        self._opened_at: float | None = None
        self._trial_in_progress = False
        self._lock = Lock()

    @property
    def is_open(self) -> bool:
        with self._lock:
            if self._opened_at is None:
                # While a half-open trial is in flight, keep concurrent
                # requests out until that one trial succeeds or fails.
                return self._trial_in_progress
            if self._clock() - self._opened_at >= self._cooldown_s:
                self._opened_at = None
                self._consecutive_failures = self._threshold - 1
                self._trial_in_progress = True
                return False
            return True

    def record_success(self) -> None:
        with self._lock:
            self._consecutive_failures = 0
            self._opened_at = None
            self._trial_in_progress = False

    def record_failure(self) -> None:
        with self._lock:
            self._trial_in_progress = False
            self._consecutive_failures += 1
            if self._consecutive_failures >= self._threshold:
                self._opened_at = self._clock()

    @property
    def consecutive_failures(self) -> int:
        with self._lock:
            return self._consecutive_failures


class RequestCaps:
    """Rolling-window call caps: global daily + per-user hourly."""

    def __init__(
        self,
        daily_limit: int = DEFAULT_DAILY_REQUEST_LIMIT,
        user_hourly_limit: int = DEFAULT_USER_HOURLY_LIMIT,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._daily_limit = daily_limit
        self._user_hourly_limit = user_hourly_limit
        self._clock = clock
        self._daily_calls: list[datetime] = []
        self._user_calls: dict[int, list[datetime]] = {}

    def _prune(self, now: datetime) -> None:
        day_ago = now - timedelta(hours=24)
        hour_ago = now - timedelta(hours=1)
        self._daily_calls = [t for t in self._daily_calls if t > day_ago]
        for user_id in list(self._user_calls):
            kept = [t for t in self._user_calls[user_id] if t > hour_ago]
            if kept:
                self._user_calls[user_id] = kept
            else:
                del self._user_calls[user_id]

    @property
    def daily_exceeded(self) -> bool:
        self._prune(self._clock())
        return len(self._daily_calls) >= self._daily_limit

    @property
    def user_hourly_exceeded_map(self) -> Callable[[int], bool]:
        def exceeded(user_id: int) -> bool:
            self._prune(self._clock())
            return len(self._user_calls.get(user_id, ())) >= self._user_hourly_limit

        return exceeded

    def record_call(self, user_id: int) -> None:
        now = self._clock()
        self._daily_calls.append(now)
        self._user_calls.setdefault(user_id, []).append(now)


# --- Process-lifetime singletons (tests reset them) ------------------------ #

_breaker: CircuitBreaker | None = None
_classifier_breaker: CircuitBreaker | None = None
_caps: RequestCaps | None = None


def get_breaker(clock: Callable[[], float] = time.monotonic) -> CircuitBreaker:
    global _breaker
    if _breaker is None:
        _breaker = CircuitBreaker(clock=clock)
    return _breaker


def get_classifier_breaker(clock: Callable[[], float] = time.monotonic) -> CircuitBreaker:
    """Return the independent breaker for optional scan classification.

    Classifier failures must not pause the Safety Assistant or scan
    explanations; those are separate user-facing AI workloads.
    """
    global _classifier_breaker
    if _classifier_breaker is None:
        _classifier_breaker = CircuitBreaker(clock=clock)
    return _classifier_breaker


def get_caps(
    daily_limit: int = DEFAULT_DAILY_REQUEST_LIMIT,
    user_hourly_limit: int = DEFAULT_USER_HOURLY_LIMIT,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> RequestCaps:
    global _caps
    if _caps is None:
        _caps = RequestCaps(daily_limit, user_hourly_limit, clock)
    return _caps


def reset_guards_for_tests() -> None:
    """Test hook: drop the singletons so each test starts fresh."""
    global _breaker, _classifier_breaker, _caps
    _breaker = None
    _classifier_breaker = None
    _caps = None