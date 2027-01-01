"""Integration tests: Activity Timeline with keyset pagination (feature 4)."""

from datetime import UTC, datetime

from sqlalchemy import select

from app.models.enums import ScanKind, ScanStatus
from app.models.scan import Scan
from app.models.user import User
from conftest import API, PARENT_EMAIL

ITEM_KEYS = {
    "id",
    "kind",
    "status",
    "risk_level",
    "risk_score",
    "confidence",
    "ai_status",
    "excerpt",
    "created_at",
}


def test_activity_requires_authentication(anon):
    response = anon.get(f"{API}/activity")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "auth.required"


def test_activity_returns_all_owned_scans_newest_first(student):
    response = student.get(f"{API}/activity")
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"items", "next_cursor"}
    assert body["next_cursor"] is None

    items = body["items"]
    assert len(items) == 6
    for item in items:
        assert set(item) == ITEM_KEYS
        assert item["status"] == "completed"
        assert item["created_at"].endswith("Z")
        assert 0 < len(item["excerpt"]) <= 90
        assert item["ai_status"] == "not_requested"

    created = [item["created_at"] for item in items]
    assert created == sorted(created, reverse=True)

    # Seeded scan order (newest first): critical URL, medium message, medium message,
    # high message, low URL, high URL.
    assert [item["risk_level"] for item ¶»§q«^