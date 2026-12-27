"""Unit tests: trusted-proxy client identity (H3) + limiter key pruning."""

from app.core.middleware import client_identifier
from app.core.ratelimit import SlidingWindowLimiter


class FakeHeaders(dict):
    """Minimal case-insensitive-enough header mapping (lowercase keys)."""


# --------------------------------------------------------------------------- #
# X-Forwarded-For handling
# --------------------------------------------------------------------------- #

def test_xff_ignored_when_direct_peer_is_not_in_trusted_cidrs():
    headers = FakeHeaders({"x-forwarded-for": "203.0.113.99"})
    assert client_identifier(headers, "10.0.0.9", "192.0.2.0/24") == "10.0.0.9"


def test_xff_chain_walks_right_to_left_through_trusted_proxies():
    headers = FakeHeaders({"x-forwarded-for": "203.0.113.99, 198.51.100.7"})
    trusted = "10.0.0.0/8,198.51.100.0/24"
    assert client_identifier(headers, "10.0.0.9", trusted) == "203.0.113.99"


def test_xff_does_not_accept_client_prepended_spoofed_address():
    headers = FakeHeaders({"x-forwarded-for": "192.0.2.123, 203.0.113.44"})
    assert client_identifier(headers, "10.0.0.9", "10.0.0.0/8") == "203.0.113.44"


def test_xff_malformed_chain_falls_back_to_direct_peer():
    headers = FakeHeaders({"x-forwarded-for": "spoofed, 203.0.113.44"})
    assert client_identifier(headers, "10.0.0.9", "10.0.0.0/8") == "10.0.0.9"


def test_xff_empty_or_missing_peer_is_safe():
    assert client_identifier(FakeHeaders({"x-forwarded-for": "  "}), "10.0.0.9", "10.0.0.0/8") == "10.0.0.9"
    assert client_identifier(FakeHeaders(), None, "10.0.0.0/8") == "unknown"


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