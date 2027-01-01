"""Unit tests: AI reliability guards (H2) â€” circuit breaker + quota caps.

All timing is injectable, so these tests are instant and deterministic.
"""

from datetime import UTC, datetime, timedelta

import pytest

from app.ai.reliability import (
    CircuitBreaker,
    RequestCaps,
    get_breaker,
    get_caps,
    reset_guards_for_tests,
)


class FakeMonotonic:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class FakeWallClock:
    def __init__(self) -> None:
        self.now = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **kwargs) -> None:
        self.now += timedelta(**kwargs)


@pytest.fixture(autouse=True)
def _reset_singletons():
    reset_guards_for_tests()
    yield
    reset_guards_for_tests()


# --------------------------------------------------------------------------- #
# Circuit breaker
# --------------------------------------------------------------------------- #

def test_breaker_opens_after_three_consecutive_failures():
    clock = FakeMonotonic()
    breaker = CircuitBreaker(clock=clock)
    breaker.record_failure()
    breaker.record_failure()
    assert not breaker.is_open
    breaker.record_failure()
    assert breaker.is_open


def test_breaker_stays_open_during_cooldown_and_closes_after():
    clock = FakeMonotonic()
    ¶»§q«^