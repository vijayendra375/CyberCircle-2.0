"""Unit tests: trusted-proxy client identity (H3) + limiter key pruning."""

from app.core.middleware import client_identifier
from app.core.ratelimit import SlidingWindowLimiter


class FakeHeaders(dict):
    """Minimal case-insensitive-enough header mapping (lowercase keys)."""


# --------------------------------------------------------------------------- #
# X-Forwarded-For handling
# --------------------------------------------------------------------------- #

def test_xff_ignored_when_proxy_not_trusted():
    headers = FakeHeaders({"x-forwarded-for": "1.2.3.4"})
    assert client_identifier(headers, "10.0.0.9", trust_proxy=False) == "10.0.0.9"


def test_xff_used_first_hop_when_trusted():
    headers = FakeHeaders({"x-forwarded-for": "1.2.3.4, 5.6.7.8"})
    assert client_identifier(headers, "10.0.0.9", trust_proxy=True) == "1.2.3.4"


def test_xff_whitespace_trimmed_when_trusted():
    headers = FakeHeaders({"x-forwarded-for": "  1.2.3.4  , 5.6.7.8 "})
    assert client_identifier(headers, "10.0.0.9", trust_proxy=True) == "1.2.3.4"


def test_xff_empty_falls_back_to_peer():
    headers = FakeHeaders({"x-forwarded-for": "   "})
    assert client_identifier(headers, "10.0.0.9", trust_proxy=True) == "10.0.0.9"


def test_missing_peer_and_header_is_unknown():
    assert client_identifier(FakeHeaders(), None, trust_proxy=True) == "unknown"
    assert client_identifier(FakeHeaders(), None, trust_proxy=False) == "unknown"


# --------------------------------------------------------------------------- #
# Limiter key pruning
# --------------------------------------------------------------------------- #

class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def test_idle_keys_are_pruned():
    clock = FakeClock()
    limiter = SlidingWindowLimiter(clock=clock)
    limiter.hit("old-client", 10)
    assert limiter.key_count() == 1

    clock.advance(61.0)  # "old-client" is now outside any window
    # Cross the prune threshold (every 256 recorded hits).
    for i in range(SlidingWindowLimiter._PRUNE_EVERY):
        limiter.hit(f"client-{i}", 10)

    assert limiter.key_count() == SlidingWindowLimiter._PRUNE_EVERY
    # The stale key is gone; a hit from it starts a fresh window.
    allowed, _ = limiter.hit("old-client", 10)
    assert allowed


def test_recent_keys_survive_pruning():
    clock = FakeClock()
    limiter = SlidingWindowLimiter(clock=clock)
    limiter.hit("recent", 10)
    for i in range(SlidingWindowLimiter._PRUNE_EVERY - 1):
        limiter.hit(f"client-{i}", 10)  # triggers prune on this hit
    assert limiter.key_count() == SlidingWindowLimiter._PRUNE_EVERY