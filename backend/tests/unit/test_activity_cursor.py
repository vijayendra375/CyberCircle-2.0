"""Unit tests for the activity keyset-pagination cursor."""

import base64
from datetime import UTC, datetime, timedelta

import pytest

from app.core.errors import ValidationFailed
from app.services.activity import decode_cursor, encode_cursor


def test_cursor_roundtrip_preserves_timestamp_and_id():
    created_at = datetime(2026, 12, 19, 8, 30, 15, 123456, tzinfo=UTC)
    cursor = encode_cursor(created_at, 42)
    decoded_at, decoded_id = decode_cursor(cursor)
    assert decoded_at == created_at
    assert decoded_at.tzinfo is not None
    assert decoded_id == 42


def test_cursor_is_urlsafe_base64_without_padding_issues():
    cursor = encode_cursor(datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC), 7)
    assert cursor.isascii()
    assert "+" not in cursor and "/" not in cursor
    base64.urlsafe_b64decode(cursor.encode("ascii"))  # decodes cleanly


def test_cursor_treats_naive_timestamps_as_utc():
    naive = datetime(2026, 6, 1, 12, 0, 0)
    decoded_at, _ = decode_cursor(encode_cursor(naive, 1))
    assert decoded_at == naive.replace(tzinfo=UTC)


def test_cursor_ordering_is_chronological_then_by_id():
    base = datetime(2026, 12, 1, 10, 0, 0, tzinfo=UTC)
    first = decode_cursor(encode_cursor(base, 5))
    second = decode_cursor(encode_cursor(base, 4))
    later = decode_cursor(encode_cursor(base + timedelta(seconds=1), 1))
    assert second < first < later


@pytest.mark.parametrize(
    "bad_cursor",
    [
        "",
        "not base64 at all!!",
        base64.urlsafe_b64encode(b"no-separator").decode("ascii"),
        base64.urlsafe_b64encode(b"2026-12-01T10:00:00+00:00|abc").decode("ascii"),
        base64.urlsafe_b64encode(b"not-a-date|5").decode("ascii"),
        base64.urlsafe_b64encode(b"|5").decode("ascii"),
        base64.urlsafe_b64encode(b"\xff\xfe\xfd").decode("ascii"),
    ],
)
def test_malformed_cursor_raises_validation_failed(bad_cursor):
    with pytest.raises(ValidationFailed) as excinfo:
        decode_cursor(bad_cursor)
    assert excinfo.value.status_code == 422
    assert excinfo.value.details == [{"field": "cursor", "issue": "The cursor is malformed."}]
