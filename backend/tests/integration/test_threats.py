"""Integration tests: threat intelligence endpoints + ingestion (feature 39).

Honesty invariants: with no configured provider the API reports the
sample/unavailable state and makes NO network call; seeded rows are labelled
``sample``; refresh is role-gated, throttled and audited; provider failures
(surface as error states) never fabricate items. Feed behaviour is tested
with httpx.MockTransport â€” the suite never calls a real feed.
"""

from datetime import timedelta

import httpx
import pytest
from sqlalchemy import func, select

from app.core.time import utcnow
from app.models.enums import Freshness
from app.models.threat import ThreatItem
from app.services import threat_feeds
from conftest import API, make_settings

FEED_URL = "https://feed.example.test/items.json"


@pytest.fixture(autouse=True)
def _reset_throttle_floor(monkeypatch):
    """The throttle floor is process-global; isolate every test."""
    monkeypatch.setattr(threat_feeds, "_last_refresh_monotonic", None)


def _feed_settings(app, urls=FEED_URL):
    return make_settings(
        app.state.settings.database_url, threat_feed_urls=urls
    )


def _feed_item(item_id: str, **overrides) -> dict:
    payload = {
        "id": item_id,
        "title": f"Fictional advisory {item_id}",
        "summary": "Synthetic demonstration advisory content for testing.",
        "category": "phishing",
        "published_at": (utcnow() - timedelta(hours=1)).isoformat(),
        "url": f"https://advisory.example.test/{item¶»§q«^