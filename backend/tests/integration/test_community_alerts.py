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

from sqlalchemy import select

from app.core.time import utcnow
from app.models.community import CommunityAlert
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
        assert item["expir¶»§q«^