"""Unit tests for the in-memory sliding-window rate limiter."""

import pytest
from app.core.ratelimit import SlidingWindowLimiter


@pytest.fixture
def clock(monkeypatch):
    state = {"now": 1000.0}
    monkeypatch.setattr("app.core.ratelimit.time.monotonic", lambda: state["now"])
    return state


def test_allows_requests_up_to_the_limit_then_blocks(clock):
    limiter = SlidingWindowLimiter()
    assert [limiter.hit("auth:client", 3)[0] for _ in range(3)] == [True, True, True]

    allowed, retry_after = limiter.hit("auth:client", 3)
    assert allowed is False
    assert retry_after > 0


def test_blocked_requests_do_not_extend_the_window(clock):
    limiter = SlidingWindowLimiter()
    for _ in range(3):
        limiter.hit("k", 3)
    clock["now"] += 10
    allowed, retry_after = limiter.hit("k", 3)
    assert allowed is False
    assert retry_after == pytest.approx(50.0)


def test_window_slides_and_allows_again_after_oldest_event_expires(clock):
    limiter = SlidingWindowLimiter()
    for _ in range(3):
        assert limiter.hit("k", 3)[0] is True
    clock["now"] += 61
    allowed, retry_after = limiter.hit("k", 3)
    assert allowed is True
    assert retry_after == 0.0


def test_partial_window_expiry_frees_one_slot_per_old_event(clock):
    limiter = SlidingWindowLimiter()
    for _ in range(3):
        assert limiter.hit("k", 3)[0] is True
    clock["now"] += 61
    assert limiter.hit("k", 3)[0] is True
    assert limiter.hit("k", 3)[0] is True
    assert limiter.hit("k", 3)[0] is True
    assert limiter.hit("k", 3)[0] is False


def test_keys_are_isolated(clock):
    limiter = SlidingWindowLimiter()
    for _ in range(2):
        limiter.hit("auth:alice", 2)
    assert limiter.hit("auth:alice", 2)[0] is False
    assert limiter.hit("auth:bob", 2)[0] is True
    assert limiter.hit("scan:alice", 2)[0] is True


def test_reset_clears_state(clock):
    limiter = SlidingWindowLimiter()
    for _ in range(2):
        limiter.hit("k", 2)
    assert limiter.hit("k", 2)[0] is False
    limiter.reset()
    assert limiter.hit("k", 2)[0] is True
