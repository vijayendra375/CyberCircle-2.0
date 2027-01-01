"""Integration tests: threat intelligence endpoints + ingestion (feature 39).

Honesty invariants: with no configured provider the API reports the
sample/unavailable state and makes NO network call; seeded rows are labelled
``sample``; refresh is role-gated, throttled and audited; provider failures
(surface as error states) never fabricate items. Feed behaviour is tested
with httpx.MockTransport — the suite never calls a real feed.
"""

from datetime import timedelta

from sqlalchemy import func, select
import httpx
import pytest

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
        "url": f"https://advisory.example.test/{item_id}",
    }
    payload.update(overrides)
    return payload


def _transport(payloads: list, *, status: int = 200, raw: bytes | None = None,
               raises: Exception | None = None):
    def handler(request: httpx.Request) -> httpx.Response:
        if raises is not None:
            raise raises
        if raw is not None:
            return httpx.Response(status, content=raw)
        return httpx.Response(status, json=payloads)

    return httpx.MockTransport(handler)


# --------------------------------------------------------------------------- #
# Endpoint contract (seeded sample data, no provider configured)
# --------------------------------------------------------------------------- #

def test_items_requires_authentication(anon):
    assert anon.get(f"{API}/threats/items").status_code == 401
    assert anon.get(f"{API}/threats/status").status_code == 401


def test_status_is_honest_without_provider(student):
    response = student.get(f"{API}/threats/status")
    assert response.status_code == 200
    body = response.json()
    assert body == {
        "provider_configured": False,
        "mode": "sample",
        "last_refreshed_at": None,
        "ttl_minutes": 360,
        "items_count": 3,  # the clearly-labelled seeded samples
    }


def test_items_list_seeded_samples_with_labels(student):
    response = student.get(f"{API}/threats/items")
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 3
    assert body["page"] == 1
    for item in body["items"]:
        assert item["source"] == "sample-advisory"
        assert item["state"] == "sample"
        assert item["freshness"] in ("fresh", "stale", "unknown")
        assert item["limitations"]  # labelled, never presented as live
        assert set(item.keys()) == {
            "id", "source", "source_id", "title", "category", "summary",
            "advisory_url", "published_at", "fetched_at", "freshness",
            "confidence", "limitations", "educational_note", "state",
        }


def test_items_filters_and_search(student):
    phishing = student.get(f"{API}/threats/items", params={"category": "phishing"}).json()
    assert phishing["total"] == 2
    stale = student.get(f"{API}/threats/items", params={"freshness": "stale"}).json()
    assert stale["total"] == 1
    found = student.get(f"{API}/threats/items", params={"q": "credential"}).json()
    assert found["total"] >= 1
    assert student.get(f"{API}/threats/items", params={"q": "a"}).status_code == 422
    assert student.get(f"{API}/threats/items", params={"page": 0}).status_code == 422
    assert student.get(f"{API}/threats/items", params={"page": 1001}).status_code == 422
    assert student.get(
        f"{API}/threats/items", params={"freshness": "nonsense"}
    ).status_code == 422


def test_refresh_is_role_gated_and_audited(student, moderator, app):
    assert student.post(f"{API}/threats/refresh").status_code == 403
    response = moderator.post(f"{API}/threats/refresh")
    assert response.status_code == 200
    assert response.json() == {
        "status": "no_provider",
        "items_count": 3,
        "refreshed_at": None,
    }
    from app.models.user import AuditLog

    with app.state.db.session() as db:
        entry = db.scalar(
            select(AuditLog)
            .where(AuditLog.action == "threats.refresh")
            .order_by(AuditLog.id.desc())
        )
        assert entry is not None
        assert entry.outcome == "success"
        denied = db.scalar(
            select(func.count(AuditLog.id)).where(
                AuditLog.action == "authz.denied"
            )
        )
        assert denied and denied >= 1


# --------------------------------------------------------------------------- #
# Ingestion with a mocked provider (never a real network call)
# --------------------------------------------------------------------------- #

def test_refresh_success_upserts_and_status_goes_live(app):
    settings = _feed_settings(app)
    payloads = [_feed_item("adv-1"), _feed_item("adv-2", url="javascript:alert(1)")]
    with app.state.db.session() as db:
        result = threat_feeds.refresh_feeds(
            db, settings=settings, transport=_transport(payloads)
        )
        assert result.status == "ok"
        assert result.items_count == 5  # 3 samples + 2 ingested
        assert result.refreshed_at is not None
        ingested = db.scalars(
            select(ThreatItem).where(ThreatItem.source == FEED_URL)
        ).all()
        assert len(ingested) == 2
        by_id = {item.source_id: item for item in ingested}
        assert by_id["adv-1"].advisory_url == "https://advisory.example.test/adv-1"
        # Dangerous advisory URLs are never persisted (defence in depth).
        assert by_id["adv-2"].advisory_url is None
        assert by_id["adv-1"].freshness == Freshness.fresh
        status = threat_feeds.get_status(db, settings=settings)
        assert status.provider_configured is True
        assert status.mode == "live"
        assert status.items_count == 5


def test_refresh_second_call_is_throttled(app):
    settings = _feed_settings(app)
    with app.state.db.session() as db:
        first = threat_feeds.refresh_feeds(
            db, settings=settings, transport=_transport([_feed_item("adv-1")])
        )
        assert first.status == "ok"
        second = threat_feeds.refresh_feeds(
            db, settings=settings, transport=_transport([_feed_item("adv-1")])
        )
        assert second.status == "throttled"


def test_refresh_upserts_not_duplicates_after_throttle_window(app, monkeypatch):
    settings = _feed_settings(app)
    with app.state.db.session() as db:
        threat_feeds.refresh_feeds(
            db, settings=settings, transport=_transport([_feed_item("adv-1")])
        )
        # Age the ingested item past the throttle window and reset the floor.
        monkeypatch.setattr(threat_feeds, "_last_refresh_monotonic", None)
        for item in db.scalars(
            select(ThreatItem).where(ThreatItem.source == FEED_URL)
        ).all():
            item.fetched_at = utcnow() - timedelta(hours=2)
        db.commit()
        second = threat_feeds.refresh_feeds(
            db, settings=settings, transport=_transport([_feed_item("adv-1")])
        )
        assert second.status == "ok"
        assert second.items_count == 4  # 3 samples + 1 ingested (updated)
        count = db.scalar(
            select(func.count(ThreatItem.id)).where(ThreatItem.source == FEED_URL)
        )
        assert count == 1


def test_provider_failures_are_honest_and_never_fabricate(app):
    cases = [
        ("http_403", _transport([], status=403)),
        ("timeout", _transport([], raises=httpx.ConnectTimeout("slow"))),
        ("malformed_json", httpx.MockTransport(
            lambda request: httpx.Response(200, text="<html>nope</html>")
        )),
        ("unexpected_shape", _transport({"not": "a list"})),
        (
            "response_too_large",
            _transport([], raw=b"x" * (threat_feeds.MAX_RESPONSE_BYTES + 1)),
        ),
    ]
    for expected_detail, transport in cases:
        # Each case starts from a clean throttle floor (a failed refresh
        # still sets the in-process floor).
        threat_feeds._last_refresh_monotonic = None
        settings = _feed_settings(app)
        with app.state.db.session() as db:
            result = threat_feeds.refresh_feeds(
                db, settings=settings, transport=transport
            )
            assert result.status == "error", expected_detail
            assert result.items_count == 3  # samples untouched
            assert result.refreshed_at is None
            status = threat_feeds.get_status(db, settings=settings)
            assert status.mode == "unavailable"
            assert status.items_count == 3


def test_empty_feed_is_ok_with_no_new_items(app):
    settings = _feed_settings(app)
    with app.state.db.session() as db:
        result = threat_feeds.refresh_feeds(
            db, settings=settings, transport=_transport([])
        )
        assert result.status == "ok"
        assert result.items_count == 3


def test_no_network_call_when_provider_unconfigured(app):
    def exploding(request: httpx.Request) -> httpx.Response:
        raise AssertionError("network call attempted with no provider configured")

    settings = _feed_settings(app, urls="")
    with app.state.db.session() as db:
        result = threat_feeds.refresh_feeds(
            db, settings=settings, transport=httpx.MockTransport(exploding)
        )
        assert result.status == "no_provider"


def test_status_modes_cached_and_unavailable(app):
    settings = _feed_settings(app)
    with app.state.db.session() as db:
        # Configured provider, no successful refresh yet -> unavailable.
        status = threat_feeds.get_status(db, settings=settings)
        assert status.provider_configured is True
        assert status.mode == "unavailable"

        threat_feeds.refresh_feeds(
            db, settings=settings, transport=_transport([_feed_item("adv-1")])
        )
        assert threat_feeds.get_status(db, settings=settings).mode == "live"

        # Age the ingest beyond the TTL -> cached (honest staleness).
        import app.services.threat_feeds as tf

        tf._last_refresh_monotonic = None
        for item in db.scalars(
            select(ThreatItem).where(ThreatItem.source == FEED_URL)
        ).all():
            item.fetched_at = utcnow() - timedelta(hours=8)
        db.commit()
        aged = threat_feeds.get_status(db, settings=settings)
        assert aged.mode == "cached"
        assert aged.last_refreshed_at is not None
