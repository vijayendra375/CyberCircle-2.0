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
    assert [item["risk_level"] for item in items] == [
        "critical",
        "medium",
        "medium",
        "high",
        "low",
        "high",
    ]
    assert [item["risk_score"] for item in items] == [85, 26, 37, 70, 0, 58]
    assert [item["kind"] for item in items] == [
        "url",
        "message",
        "message",
        "message",
        "url",
        "url",
    ]
    # Only summary fields are exposed in the timeline (no findings or full content).
    assert "assessment" not in items[0]
    assert "findings" not in items[0]


def test_activity_cursor_pagination_covers_every_item_once(student):
    first = student.get(f"{API}/activity", params={"limit": 2})
    assert first.status_code == 200
    page = first.json()
    assert len(page["items"]) == 2
    assert page["next_cursor"]

    collected = [item["id"] for item in page["items"]]
    cursors = [page["next_cursor"]]
    while page["next_cursor"]:
        response = student.get(
            f"{API}/activity", params={"limit": 2, "cursor": page["next_cursor"]}
        )
        assert response.status_code == 200
        page = response.json()
        assert len(page["items"]) <= 2
        collected.extend(item["id"] for item in page["items"])
        if page["next_cursor"]:
            cursors.append(page["next_cursor"])

    # Three pages of two -> all six items, no duplicates, in the same order as the
    # unpaginated listing.
    full = [item["id"] for item in student.get(f"{API}/activity").json()["items"]]
    assert collected == full
    assert len(set(collected)) == 6
    assert len(cursors) == 2  # page 1 and page 2 had a next cursor; page 3 did not


def test_activity_limit_bounds_and_large_limit(student):
    assert student.get(f"{API}/activity", params={"limit": 0}).status_code == 422
    assert student.get(f"{API}/activity", params={"limit": 101}).status_code == 422
    assert student.get(f"{API}/activity", params={"limit": -5}).status_code == 422

    response = student.get(f"{API}/activity", params={"limit": 100})
    assert response.status_code == 200
    assert len(response.json()["items"]) == 6
    assert response.json()["next_cursor"] is None


def test_activity_rejects_malformed_cursor(student):
    for bad in ("not-a-cursor", "!!!", "YWJj"):
        response = student.get(f"{API}/activity", params={"cursor": bad})
        assert response.status_code == 422, bad
        error = response.json()["error"]
        assert error["code"] == "validation.failed"
        assert error["details"] == [{"field": "cursor", "issue": "The cursor is malformed."}]


def test_activity_is_isolated_between_users(parent, student):
    parent_page = parent.get(f"{API}/activity").json()
    assert parent_page == {"items": [], "next_cursor": None}
    # The student's timeline is unaffected.
    assert len(student.get(f"{API}/activity").json()["items"]) == 6


def test_activity_cursor_tie_breaker_handles_identical_timestamps(parent, app):
    same_time = datetime(2026, 12, 1, 9, 0, 0, tzinfo=UTC)
    with app.state.db.session() as db:
        user = db.scalar(select(User).where(User.email == PARENT_EMAIL))
        db.add_all(
            [
                Scan(
                    user_id=user.id,
                    kind=ScanKind.message,
                    status=ScanStatus.completed,
                    created_at=same_time,
                )
                for _ in range(3)
            ]
        )
        db.commit()
        expected_ids = db.scalars(
            select(Scan.id)
            .where(Scan.user_id == user.id)
            .order_by(Scan.created_at.desc(), Scan.id.desc())
        ).all()

    collected: list[int] = []
    cursor = None
    for _ in range(3):
        params = {"limit": 1}
        if cursor:
            params["cursor"] = cursor
        page = parent.get(f"{API}/activity", params=params).json()
        assert len(page["items"]) == 1
        collected.extend(item["id"] for item in page["items"])
        cursor = page["next_cursor"]

    assert collected == expected_ids
    assert len(set(collected)) == 3
    assert cursor is None
