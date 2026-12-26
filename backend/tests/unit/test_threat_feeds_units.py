"""Unit tests: threat-feed parsing helpers (feature 39 safe parsing).

Pure-function tests: freshness boundaries, advisory-URL sanitisation,
defensive item validation (skips, defaults, caps, truncation) and ISO
timestamp parsing. All URLs are fictional reserved domains.
"""

from datetime import timedelta

from app.core.time import utcnow
from app.models.enums import Freshness
from app.services.threat_feeds import (
    MAX_ITEMS_PER_FEED,
    _parse_feed_datetime,
    _sanitize_advisory_url,
    _validate_items,
    compute_freshness,
)


def test_freshness_boundaries():
    now = utcnow()
    assert compute_freshness(now - timedelta(hours=71), now) == Freshness.fresh
    assert compute_freshness(now - timedelta(hours=73), now) == Freshness.stale
    assert compute_freshness(None, now) == Freshness.unknown
    # Future timestamps (clock skew) are treated as fresh, never rejected.
    assert compute_freshness(now + timedelta(hours=1), now) == Freshness.fresh


def test_sanitize_advisory_url_keeps_only_http_https():
    assert (
        _sanitize_advisory_url("https://advisory.example.test/a")
        == "https://advisory.example.test/a"
    )
    assert (
        _sanitize_advisory_url("http://advisory.example.test/a")
        == "http://advisory.example.test/a"
    )


def test_sanitize_advisory_url_blocks_dangerous_and_malformed():
    assert _sanitize_advisory_url("javascript:alert(1)") is None
    assert _sanitize_advisory_url("data:text/html,x") is None
    assert _sanitize_advisory_url("file:///etc/passwd") is None
    assert _sanitize_advisory_url("example.test/no-scheme") is None
    assert _sanitize_advisory_url("https://x.test/" + "a" * 600) is None
    assert _sanitize_advisory_url(None) is None
    assert _sanitize_advisory_url(123) is None


def test_parse_feed_datetime():
    now = utcnow()
    parsed = _parse_feed_datetime(now.isoformat())
    assert parsed is not None and parsed.tzinfo is not None

    zulu = _parse_feed_datetime(now.replace(tzinfo=None).isoformat() + "Z")
    assert zulu is not None and zulu.tzinfo is not None

    # Naive timestamps are treated as UTC (never compared naive-vs-aware).
    naive = _parse_feed_datetime("2026-12-20T10:00:00")
    assert naive is not None and naive.tzinfo is not None

    assert _parse_feed_datetime("not-a-date") is None
    assert _parse_feed_datetime("") is None
    assert _parse_feed_datetime(None) is None
    assert _parse_feed_datetime(12345) is None


def test_validate_items_defaults_and_extra_field_ignoring():
    items = _validate_items([{"id": 7, "title": "T", "summary": "S"}])
    assert len(items) == 1
    assert items[0]["source_id"] == "7"  # id coerced to string
    assert items[0]["category"] == "other"  # documented default
    assert items[0]["published_at"] is None
    assert items[0]["advisory_url"] is None

    with_extra = _validate_items(
        [{"id": "1", "title": "T", "summary": "S", "evil": "ignored"}]
    )
    assert len(with_extra) == 1
    assert "evil" not in with_extra[0]  # unknown fields never persist


def test_validate_items_skips_invalid_entries():
    assert _validate_items("not a list") == []
    assert _validate_items([{"id": "1"}, {"title": "x", "summary": "y"}, "junk"]) == []
    assert _validate_items([]) == []


def test_validate_items_caps_count():
    payload = [
        {"id": f"adv-{i}", "title": f"T{i}", "summary": f"S{i}"}
        for i in range(MAX_ITEMS_PER_FEED + 50)
    ]
    assert len(_validate_items(payload)) == MAX_ITEMS_PER_FEED


def test_validate_items_truncates_long_fields():
    items = _validate_items(
        [{"id": "x" * 400, "title": "T" * 500, "summary": "S" * 9000}]
    )
    assert len(items) == 1
    assert len(items[0]["source_id"]) == 160
    assert len(items[0]["title"]) == 300
    assert len(items[0]["summary"]) == 5000
