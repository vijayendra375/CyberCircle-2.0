"""Robustness (H4): adversarial inputs must stay fast (< 250 ms per call).

10,000-char repeated phrases, long single-character runs and deeply
repeated URL-like tokens exercise the detection regexes for pathological
backtracking. These are timing guards, not accuracy tests.
"""

import time

from conftest import API

# Fictional, benign-shaped adversarial payloads (no real domains/people).
REPEATED_PHRASE = ("urgent verify account " * 400)[:10_000]
ONE_CHAR_RUN = "a" * 10_000
WEIRD_CHARS = (" OTP " + "​" * 5000 + " password")[:10_000]
URL_LIKE_TOKENS = "https://paypa1.example/" + "a" * 1700  # < 2048 total
LONG_PATH_URL = "https://example.example/" + "seg/" * 320  # < 2048 total
IPV6_URL = "https://[2001:db8::" + "1" * 30 + "]/x"  # pathological IPv6-ish

LIMIT_S = 0.25


def _elapsed_ms(func) -> float:
    started = time.perf_counter()
    func()
    return (time.perf_counter() - started) * 1000


def test_adversarial_messages_finish_under_budget(student):
    for label, text in (
        ("repeated-phrase", REPEATED_PHRASE),
        ("one-char-run", ONE_CHAR_RUN),
        ("zero-width-run", WEIRD_CHARS),
    ):
        elapsed = _elapsed_ms(
            lambda t=text: student.post(f"{API}/scans/message", json={"text": t})
        )
        assert elapsed < LIMIT_S * 1000, f"{label} took {elapsed:.0f} ms"


def test_adversarial_urls_finish_under_budget(student):
    for label, url in (
        ("repeated-token", URL_LIKE_TOKENS),
        ("long-path", LONG_PATH_URL),
        ("ipv6-ish", IPV6_URL),
    ):
        elapsed = _elapsed_ms(
            lambda u=url: student.post(f"{API}/scans/url", json={"url": u})
        )
        assert elapsed < LIMIT_S * 1000, f"{label} took {elapsed:.0f} ms"


def test_adversarial_inputs_still_produce_results(student):
    """Speed must not come at the cost of correctness: the scan persists."""
    response = student.post(
        f"{API}/scans/message", json={"text": REPEATED_PHRASE}
    )
    assert response.status_code == 201, response.text
    detail = student.get(f"{API}/scans/{response.json()['scan_id']}").json()
    assert detail["assessment"] is not None