"""Unit tests: AI reliability guards (H2) — circuit breaker + quota caps.

All timing is injectable, so these tests are instant and deterministic.
"""

from datetime import UTC, datetime, timedelta

import pytest

from app.ai.reliability import (
    CircuitBreaker,
    RequestCaps,
    get_breaker,
    get_caps,
    get_classifier_breaker,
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
    breaker = CircuitBreaker(clock=clock, cooldown_s=60.0)
    for _ in range(3):
        breaker.record_failure()
    assert breaker.is_open
    clock.advance(59.0)
    assert breaker.is_open  # still cooling down
    clock.advance(2.0)
    assert not breaker.is_open  # cooldown elapsed -> one half-open trial
    assert breaker.is_open  # concurrent callers are blocked during that trial
    breaker.record_success()
    assert not breaker.is_open  # successful trial closes the breaker


def test_breaker_half_open_failure_reopens_immediately():
    clock = FakeMonotonic()
    breaker = CircuitBreaker(clock=clock, cooldown_s=60.0)
    for _ in range(3):
        breaker.record_failure()
    clock.advance(61.0)
    assert not breaker.is_open  # half-open trial allowed
    breaker.record_failure()  # trial failed
    assert breaker.is_open  # reopened without waiting a full window


def test_breaker_success_resets_the_streak():
    clock = FakeMonotonic()
    breaker = CircuitBreaker(clock=clock)
    breaker.record_failure()
    breaker.record_failure()
    breaker.record_success()
    breaker.record_failure()
    assert not breaker.is_open  # streak restarted at 1


def test_singleton_breaker_is_shared_and_resettable():
    first = get_breaker()
    assert get_breaker() is first
    reset_guards_for_tests()
    assert get_breaker() is not first


def test_classifier_breaker_is_isolated_from_assistant_breaker():
    assistant_breaker = get_breaker()
    classifier_breaker = get_classifier_breaker()
    assert classifier_breaker is get_classifier_breaker()
    assert classifier_breaker is not assistant_breaker

    for _ in range(3):
        classifier_breaker.record_failure()

    # Failed scan classification must not pause the separate Safety Assistant
    # or the AI explanation path, which use the general breaker.
    assert classifier_breaker.is_open
    assert not assistant_breaker.is_open

    reset_guards_for_tests()
    assert get_classifier_breaker() is not classifier_breaker
    assert get_breaker() is not assistant_breaker


# --------------------------------------------------------------------------- #
# Request caps
# --------------------------------------------------------------------------- #

def test_daily_cap_enforced_and_resets_with_window():
    clock = FakeWallClock()
    caps = RequestCaps(daily_limit=2, user_hourly_limit=100, clock=clock)
    caps.record_call(1)
    caps.record_call(1)
    assert caps.daily_exceeded
    clock.advance(hours=25)  # rolling 24 h window clears
    assert not caps.daily_exceeded


def test_per_user_hourly_cap_is_isolated_per_user():
    clock = FakeWallClock()
    caps = RequestCaps(daily_limit=100, user_hourly_limit=1, clock=clock)
    exceeded = caps.user_hourly_exceeded_map
    caps.record_call(7)
    assert exceeded(7)
    assert not exceeded(8)  # other user unaffected
    clock.advance(minutes=61)
    assert not exceeded(7)


def test_caps_record_call_counts_attempts():
    clock = FakeWallClock()
    caps = RequestCaps(daily_limit=1, user_hourly_limit=1, clock=clock)
    caps.record_call(3)
    assert caps.daily_exceeded
    assert caps.user_hourly_exceeded_map(3)


def test_singleton_caps_are_shared_and_resettable():
    first = get_caps(daily_limit=5, user_hourly_limit=5)
    assert get_caps() is first
    reset_guards_for_tests()
    assert get_caps() is not first