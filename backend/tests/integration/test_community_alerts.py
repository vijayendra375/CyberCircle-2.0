"""Integration tests: public verified alerts (feature 37) + Phase 1 joins.

Approved-only visibility, the server-computed stale label (stale alerts are
labelled, never silently current), category/search filtering, pagination,
and the guarantee that private content (pending/rejected reports, aliases,
moderation notes, submitter linkage) never reaches the public payload. Also
verifies feature 5 / 37-A3: the SAME public table feeds search and the
dashboard.
"""

import json
from datetime import timedelta

from app.core.time import utcnow
from app.models.community import CommunityAlert
from sqlalchemy import select

from conftest import API


def test_alerts_requires_authentication(anon):
    assert anon.get(f"{API}/community/alerts").status_code == 401


def test_alerts_contract_shape_and_approved_only(moderator):
    response = moderator.get(f"{API}/community/alerts")
    assert response.status_code == 200
    body = response.json()
    assert set(body.keys()) == {"items", "total", "page"}
    assert body["total"] == 2  # the two seeded approved alerts
    for item in body["items"]:
        # Exact frontend contract keys (community-api.ts CommunityAlertItem).
        assert set(item.keys()) == {
            "id",
            "title",
            "summary",
            "severity",
            "category",
            "cluster_size",
            "published_at",
            "expires_at",
            "stale",
        }
        assert item["stale"] is False
        assert item["expires_at"] is not None
    payload = json.dumps(body)
    # Pending/rejected seed content and aliases never appear.
    assert "prize would expire" not in payload  # pending demo-03
    assert "cheap game credits" not in payload  # rejected demo-07
    assert "student-demo" not in payload  # no submitter aliases


def test_no_private_content_or_notes_in_public_payload(moderator):
    payload = json.dumps(moderator.get(f"{API}/community/alerts").json())
    # Seeded moderation notes must never leak (feature 36 / mission privacy).
    assert "Matches a synthetic advance-fee pattern." not in payload
    assert "Classic OTP-phishing pattern" not in payload
    assert "Advertisement, not a safety report." not in payload
    assert "@" not in payload  # no emails / handles anywhere


def test_stale_alerts_are_labelled_not_hidden(moderator, app):
    with app.state.db.session() as db:
        alert = db.scalars(
            select(CommunityAlert).order_by(CommunityAlert.id)
        ).first()
        original_expiry = alert.expires_at
        alert.expires_at = utcnow() - timedelta(days=1)
        db.commit()

    body = moderator.get(f"{API}/community/alerts").json()
    flagged = [item for item in body["items"] if item["stale"]]
    assert len(flagged) == 1  # still listed, explicitly labelled
    assert flagged[0]["expires_at"] is not None
    assert body["total"] == 2

    with app.state.db.session() as db:
        alert = db.scalars(
            select(CommunityAlert).order_by(CommunityAlert.id)
        ).first()
        alert.expires_at = original_expiry
        db.commit()


def test_alerts_category_filter_and_search(moderator):
    impersonation = moderator.get(
        f"{API}/community/alerts", params={"category": "impersonation"}
    ).json()
    assert impersonation["total"] == 1
    assert "OTP" in impersonation["items"][0]["title"]

    found = moderator.get(
        f"{API}/community/alerts", params={"q": "scholarship"}
    ).json()
    assert found["total"] == 1

    # LIKE wildcards are escaped: a literal % query matches nothing.
    wildcard = moderator.get(f"{API}/community/alerts", params={"q": "%%"}).json()
    assert wildcard["total"] == 0

    assert moderator.get(f"{API}/community/alerts", params={"q": "a"}).status_code == 422


def test_alerts_pagination(moderator):
    page1 = moderator.get(f"{API}/community/alerts", params={"page": 1}).json()
    assert page1["total"] == 2
    assert len(page1["items"]) == 2
    page2 = moderator.get(f"{API}/community/alerts", params={"page": 2}).json()
    assert page2["total"] == 2
    assert page2["items"] == []
    assert moderator.get(f"{API}/community/alerts", params={"page": 0}).status_code == 422


def test_newly_approved_alert_joins_search_and_dashboard(moderator, student):
    # Feature 5 join + 37-A3: the SAME public table feeds search/dashboard.
    queue = moderator.get(f"{API}/community/moderation/queue").json()
    item = queue["items"][0]
    label_word = (item["cluster_label"] or item["content_redacted"]).split()[0]

    dashboard_before = student.get(f"{API}/dashboard/summary").json()
    decision = moderator.post(
        f"{API}/community/moderation/{item['id']}/decision",
        json={"action": "approve", "note": None},
    )
    assert decision.status_code == 200
    alert_id = decision.json()["alert_id"]
    assert alert_id is not None

    dashboard_after = student.get(f"{API}/dashboard/summary").json()
    assert len(dashboard_after["active_alerts"]) == len(
        dashboard_before["active_alerts"]
    ) + 1

    search_after = student.get(
        f"{API}/search", params={"q": label_word, "type": "alerts"}
    ).json()
    assert any(hit["title"] for hit in search_after["alerts"])
