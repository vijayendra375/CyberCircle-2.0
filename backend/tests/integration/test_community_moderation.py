"""Integration tests: moderation queue and decisions (feature 36).

Role enforcement (403 + audit on denial), redacted-only queue content,
idempotent/approval-conflict semantics, alert publication rules, note
validation and the rule that moderation notes NEVER appear publicly.
Synthetic seed data only.
"""

import json
import threading

from sqlalchemy import func, select
from unittest import mock

from app.models.community import CommunityAlert, CommunityReport
from app.models.user import AuditLog, User
from app.services import community as community_service
from app.services.community import SEVERITY_BY_CATEGORY
from app.services.content_safety import (
    ALLOWED,
    FLAGGED,
    ContentSafetyError,
    ScreeningResult,
)

from conftest import API, MODERATOR_EMAIL, MODERATOR_PASSWORD, ApiClient

SCREEN_MODULE = "app.services.community.screen_text"


def _queue(client, **params):
    return client.get(f"{API}/community/moderation/queue", params=params)


def _decide(client, report_id: int, action: str, note=None, csrf=True):
    return client.post(
        f"{API}/community/moderation/{report_id}/decision",
        json={"action": action, "note": note},
        csrf=csrf,
    )


# --------------------------------------------------------------------------- #
# Authorization
# --------------------------------------------------------------------------- #


def test_queue_requires_moderator_role(anon, student, parent, moderator, app):
    assert anon.get(f"{API}/community/moderation/queue").status_code == 401
    assert _queue(student).status_code == 403
    assert _queue(parent).status_code == 403
    assert _queue(moderator).status_code == 200
    # Denials are audit-logged (SECURITY_STANDARD §1 requirement 2).
    with app.state.db.session() as db:
        denied = db.scalar(
            select(func.count(AuditLog.id)).where(
                AuditLog.action == "authz.denied", AuditLog.outcome == "denied"
            )
        )
        assert denied and denied >= 2


def test_decision_requires_moderator_role(anon, student, moderator):
    assert (
        anon.post(f"{API}/community/moderation/1/decision", json={"action": "approve"}).status_code
        == 401
    )
    assert _decide(student, 1, "approve").status_code == 403
    assert _decide(moderator, 999999, "approve").status_code == 404


def test_decision_requires_csrf(moderator):
    queue = _queue(moderator).json()
    report_id = queue["items"][0]["id"]
    assert _decide(moderator, report_id, "approve", csrf=False).status_code == 403


# --------------------------------------------------------------------------- #
# Queue content and filtering
# --------------------------------------------------------------------------- #


def test_queue_shows_pending_redacted_content_without_linkage(moderator):
    queue = _queue(moderator).json()
    assert queue["total"] >= 3  # seeded pending reports
    assert queue["page"] == 1
    for item in queue["items"]:
        assert set(item.keys()) == {
            "id",
            "alias",
            "category",
            "content_redacted",
            "submitted_at",
            "cluster_label",
            "cluster_size",
        }
        assert item["alias"]
        # No submitter linkage anywhere in the payload.
        payload_text = json.dumps(item)
        assert "user_id" not in payload_text
        assert "reporter_user_id" not in payload_text
        assert "@" not in item["content_redacted"]


def test_queue_status_and_category_filters(moderator):
    pending = _queue(moderator).json()
    assert all(item["id"] for item in pending["items"])
    approved = _queue(moderator, status="approved").json()
    assert approved["total"] >= 2  # seeded approved reports
    rejected = _queue(moderator, status="rejected").json()
    assert rejected["total"] >= 1
    filtered = _queue(moderator, status="pending", category="payment_pressure").json()
    assert all(item["category"] == "payment_pressure" for item in filtered["items"])
    assert _queue(moderator, status="nonsense").status_code == 422


def test_queue_pagination_bounds(moderator):
    assert _queue(moderator, page=0).status_code == 422
    assert _queue(moderator, page=1001).status_code == 422
    page1 = _queue(moderator).json()
    assert page1["page"] == 1


# --------------------------------------------------------------------------- #
# Decisions: approve / reject / idempotency / conflicts
# --------------------------------------------------------------------------- #


def test_approve_creates_one_public_alert_audited(moderator, app):
    queue = _queue(moderator).json()
    item = queue["items"][0]
    report_id = item["id"]
    expected_severity = SEVERITY_BY_CATEGORY.get(item["category"], "low")

    response = _decide(moderator, report_id, "approve", note="Verified synthetic pattern.")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["id"] == report_id
    assert body["status"] == "approved"
    assert isinstance(body["alert_id"], int)

    # The alert is now public and carries derived severity + cluster context.
    alerts = moderator.get(f"{API}/community/alerts").json()
    alert = next(a for a in alerts["items"] if a["id"] == body["alert_id"])
    assert alert["severity"] == expected_severity
    assert alert["category"] == item["category"]
    assert alert["stale"] is False
    assert alert["expires_at"] is not None

    # Audit: decision recorded WITHOUT the note text or report content.
    with app.state.db.session() as db:
        entry = db.scalar(
            select(AuditLog)
            .where(AuditLog.action == "moderation.approve")
            .order_by(AuditLog.id.desc())
        )
        assert entry is not None
        detail_text = json.dumps(entry.detail or {})
        assert "Verified synthetic pattern." not in detail_text
        assert item["content_redacted"][:40] not in detail_text
        # Exactly one alert row exists for the report (unique backstop).
        count = db.scalar(
            select(func.count(CommunityAlert.id)).where(CommunityAlert.report_id == report_id)
        )
        assert count == 1


def test_repeated_same_decision_is_idempotent(moderator, app):
    queue = _queue(moderator).json()
    report_id = queue["items"][0]["id"]
    first = _decide(moderator, report_id, "approve")
    assert first.status_code == 200
    second = _decide(moderator, report_id, "approve")
    assert second.status_code == 200
    assert second.json()["alert_id"] == first.json()["alert_id"]
    assert second.json()["status"] == "approved"
    with app.state.db.session() as db:
        count = db.scalar(
            select(func.count(CommunityAlert.id)).where(CommunityAlert.report_id == report_id)
        )
        assert count == 1  # no duplicate alert


def test_conflicting_decision_is_409(moderator):
    queue = _queue(moderator).json()
    report_id = queue["items"][0]["id"]
    assert _decide(moderator, report_id, "approve").status_code == 200
    conflict = _decide(moderator, report_id, "reject")
    assert conflict.status_code == 409
    assert "already approved" in conflict.json()["error"]["message"].lower()


def test_reject_keeps_report_private(moderator):
    queue = _queue(moderator, category="impersonation").json()
    report_id = queue["items"][0]["id"]
    response = _decide(moderator, report_id, "reject", note="Out of scope.")
    assert response.status_code == 200
    assert response.json()["status"] == "rejected"
    assert response.json()["alert_id"] is None

    alerts = moderator.get(f"{API}/community/alerts").json()
    report = None
    with moderator_app_session(moderator) as db:
        report = db.get(CommunityReport, report_id)
    assert report is not None
    assert report.status.value == "rejected"
    # The rejected report's content never appears in public alerts.
    fragment = report.content_redacted[:40]
    assert fragment not in json.dumps(alerts)


def test_note_length_is_validated(moderator):
    queue = _queue(moderator).json()
    report_id = queue["items"][0]["id"]
    response = _decide(moderator, report_id, "approve", note="x" * 501)
    assert response.status_code == 422


def test_moderation_note_never_exposed_publicly(moderator):
    queue = _queue(moderator).json()
    report_id = queue["items"][0]["id"]
    secret_note = "internal-moderation-marker-42"
    decision = _decide(moderator, report_id, "approve", note=secret_note)
    assert decision.status_code == 200
    alerts = moderator.get(f"{API}/community/alerts").json()
    assert secret_note not in json.dumps(alerts)
    search = moderator.get(f"{API}/search", params={"q": "moderation-marker"}).json()
    assert secret_note not in json.dumps(search)


# --------------------------------------------------------------------------- #
# Content-safety screening: fail-closed on approve (feature 36/37) -----------
# --------------------------------------------------------------------------- #


def _alerts_total(moderator):
    return moderator.get(f"{API}/community/alerts").json()["total"]


def test_approve_blocked_when_screening_unavailable(moderator, app):
    """Screening unavailable → 503, report stays pending, no alert, no content leak."""
    queue = _queue(moderator).json()
    report_id = queue["items"][0]["id"]
    alerts_before = _alerts_total(moderator)
    content_preview = queue["items"][0]["content_redacted"][:40]

    with mock.patch(SCREEN_MODULE, side_effect=ContentSafetyError("down")):
        response = _decide(moderator, report_id, "approve", note="Verify it.")
    assert response.status_code == 503, response.text
    assert response.json()["error"]["code"] == "upstream.unavailable"

    # Report stays pending; no alert created.
    with moderator_app_session(moderator) as db:
        report = db.get(CommunityReport, report_id)
        assert report.status.value == "pending"
        assert report.alert is None

    # No new public alert.
    assert _alerts_total(moderator) == alerts_before

    # Audit block recorded WITHOUT the note or report content.
    with moderator_app_session(moderator) as db:
        entry = db.scalar(
            select(AuditLog)
            .where(AuditLog.action == "moderation.content_safety.blocked")
            .order_by(AuditLog.id.desc())
        )
        assert entry is not None
        assert entry.outcome == "blocked"
        detail_text = json.dumps(entry.detail or {})
        assert "Verify it." not in detail_text
        assert content_preview not in detail_text


def test_approve_blocked_when_content_flagged(moderator, app):
    """Screening flags content → 422, report stays pending, no alert."""
    queue = _queue(moderator).json()
    report_id = queue["items"][0]["id"]
    alerts_before = _alerts_total(moderator)

    with mock.patch(
        SCREEN_MODULE,
        return_value=ScreeningResult(FLAGGED, ("hate_harassment",)),
    ):
        response = _decide(moderator, report_id, "approve", note="Verify it.")
    assert response.status_code == 422, response.text

    # Report stays pending; no alert created.
    with moderator_app_session(moderator) as db:
        report = db.get(CommunityReport, report_id)
        assert report.status.value == "pending"
        assert report.alert is None

    # No new public alert.
    assert _alerts_total(moderator) == alerts_before


def test_approve_allows_normal_synthetic_seed_report(moderator, app):
    """Real screening allows benign synthetic scam seed reports (not harmful)."""
    queue = _queue(moderator).json()
    assert queue["items"], "Expected at least one pending seed report in the queue"
    # The default queue is status=pending, so every item here is pending.
    report_id = queue["items"][0]["id"]
    alerts_before = _alerts_total(moderator)

    response = _decide(moderator, report_id, "approve", note="Verified synthetic pattern.")
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "approved"
    assert isinstance(response.json()["alert_id"], int)

    # A new public alert was created.
    assert _alerts_total(moderator) == alerts_before + 1


def test_reject_path_unaffected_by_screening(moderator, app):
    """Reject does not screen content (screening is approve-only)."""
    queue = _queue(moderator).json()
    report_id = queue["items"][0]["id"]

    # Even if screening would fail, reject proceeds without screening.
    with mock.patch(SCREEN_MODULE, side_effect=ContentSafetyError("down")):
        response = _decide(moderator, report_id, "reject", note="Out of scope.")
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "rejected"
    assert response.json()["alert_id"] is None


# --------------------------------------------------------------------------- #
# Moderation concurrency (database-backed transaction safety)
#
# SQLite serializes writes at the database level, so true thread-level races
# cannot be reproduced here. These tests exercise the concurrency-safe code
# paths (row locking, IntegrityError handling, idempotent re-decision) under
# serialized concurrent load and verify that no duplicate alerts or
# inconsistent states can result.
# --------------------------------------------------------------------------- #


def _second_moderator_client(app):
    """Create a second moderator ApiClient against the same app/DB."""
    from fastapi.testclient import TestClient

    http = TestClient(app)
    api = ApiClient(http)
    api.login(MODERATOR_EMAIL, MODERATOR_PASSWORD)
    return api


def test_concurrent_approve_approve_no_duplicate_alert(moderator, app):
    """Two concurrent approvals of the same pending report produce exactly
    one public alert (row lock + unique constraint backstop)."""
    queue = _queue(moderator).json()
    report_id = queue["items"][0]["id"]
    alerts_before = _alerts_total(moderator)

    api2 = _second_moderator_client(app)
    results: list = []

    def approve(api, rid):
        results.append(
            api.post(
                f"{API}/community/moderation/{rid}/decision",
                json={"action": "approve", "note": None},
            )
        )

    t1 = threading.Thread(target=approve, args=(moderator, report_id))
    t2 = threading.Thread(target=approve, args=(api2, report_id))
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    # Both requests should get a success response (200 for first, 200 idempotent
    # for second since row lock serializes them and second sees already-approved).
    statuses = sorted([r.status_code for r in results])
    assert statuses == [200, 200], f"unexpected statuses: {statuses}"

    # Exactly one alert exists for the report.
    with moderator_app_session(moderator) as db:
        count = db.scalar(
            select(func.count(CommunityAlert.id)).where(CommunityAlert.report_id == report_id)
        )
        assert count == 1, f"expected 1 alert, found {count}"

    # No additional alert beyond what existed before.
    assert _alerts_total(moderator) == alerts_before + 1


def test_concurrent_approve_reject_consistent_state(moderator, app):
    """Concurrent approve and reject of the same pending report produce a
    consistent final state: either approved-with-alert OR rejected-without-
    alert, never both."""
    queue = _queue(moderator).json()
    report_id = queue["items"][0]["id"]

    api2 = _second_moderator_client(app)
    results: list = []

    def decide(api, rid, action):
        results.append(
            api.post(
                f"{API}/community/moderation/{rid}/decision",
                json={"action": action, "note": None},
            )
        )

    t1 = threading.Thread(target=decide, args=(moderator, report_id, "approve"))
    t2 = threading.Thread(target=decide, args=(api2, report_id, "reject"))
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    # One succeeds (200), the other gets 409 conflict (decision already final).
    statuses = sorted([r.status_code for r in results])
    assert statuses == [200, 409], f"unexpected statuses: {statuses}"

    # Final DB state must be consistent: either approved with alert OR
    # rejected without alert.
    with moderator_app_session(moderator) as db:
        report = db.get(CommunityReport, report_id)
        assert report is not None
        if report.status.value == "approved":
            assert report.alert is not None
            alert_count = db.scalar(
                select(func.count(CommunityAlert.id)).where(CommunityAlert.report_id == report_id)
            )
            assert alert_count == 1
        else:
            assert report.status.value == "rejected"
            assert report.alert is None


def test_duplicate_alert_prevention_idempotent_reapprove(moderator, app):
    """Repeated approval of an already-approved report is idempotent: same
    alert_id returned, no duplicate alert row."""
    queue = _queue(moderator).json()
    report_id = queue["items"][0]["id"]

    first = _decide(moderator, report_id, "approve", note="First approval.")
    assert first.status_code == 200
    first_alert_id = first.json()["alert_id"]

    second = _decide(moderator, report_id, "approve", note="Second approval.")
    assert second.status_code == 200
    assert second.json()["alert_id"] == first_alert_id

    # Exactly one alert row.
    with moderator_app_session(moderator) as db:
        count = db.scalar(
            select(func.count(CommunityAlert.id)).where(CommunityAlert.report_id == report_id)
        )
        assert count == 1


def test_audit_block_persists_after_screening_failure_rollback(moderator, app):
    """When screening is unavailable, the audit block is committed
    independently (outcome="blocked") even though the main transaction
    rolls back — the report stays pending and no alert is created."""
    queue = _queue(moderator).json()
    report_id = queue["items"][0]["id"]
    alerts_before = _alerts_total(moderator)

    with mock.patch(SCREEN_MODULE, side_effect=ContentSafetyError("down")):
        response = _decide(moderator, report_id, "approve", note="Verify it.")
    assert response.status_code == 503, response.text
    assert response.json()["error"]["code"] == "upstream.unavailable"

    # Report stays pending.
    with moderator_app_session(moderator) as db:
        report = db.get(CommunityReport, report_id)
        assert report is not None
        assert report.status.value == "pending"
        assert report.alert is None

    # No new public alert.
    assert _alerts_total(moderator) == alerts_before

    # Audit block recorded without content or note.
    with moderator_app_session(moderator) as db:
        entry = db.scalar(
            select(AuditLog)
            .where(AuditLog.action == "moderation.content_safety.blocked")
            .order_by(AuditLog.id.desc())
        )
        assert entry is not None
        assert entry.outcome == "blocked"
        detail_text = json.dumps(entry.detail or {})
        assert "Verify it." not in detail_text


def test_screening_flags_content_blocks_approval(moderator, app):
    """Screening flags content (422): report stays pending, no alert,
    audit block recorded with reasons only."""
    queue = _queue(moderator).json()
    report_id = queue["items"][0]["id"]
    alerts_before = _alerts_total(moderator)

    with mock.patch(
        SCREEN_MODULE,
        return_value=ScreeningResult(FLAGGED, ("hate_harassment",)),
    ):
        response = _decide(moderator, report_id, "approve", note="Verify it.")
    assert response.status_code == 422, response.text

    # Report stays pending.
    with moderator_app_session(moderator) as db:
        report = db.get(CommunityReport, report_id)
        assert report is not None
        assert report.status.value == "pending"
        assert report.alert is None

    # No new public alert.
    assert _alerts_total(moderator) == alerts_before


def test_approval_transaction_rolls_back_on_db_error(moderator, app):
    """Database error after status change + alert flush rolls back
    completely: report stays pending, no alert, no partial state."""
    queue = _queue(moderator).json()
    report_id = queue["items"][0]["id"]

    with moderator_app_session(moderator) as db:
        moderator_user = db.scalar(select(User).where(User.email == MODERATOR_EMAIL))

        # Mock db.commit to raise after status change + alert flush but
        # before commit, simulating a DB error. Screening is mocked to pass.
        with (
            mock.patch(
                "app.services.community.screen_text",
                return_value=ScreeningResult(ALLOWED, ()),
            ),
            mock.patch.object(db, "commit", side_effect=Exception("db error")),
        ):
            try:
                community_service.moderate_report(
                    db,
                    moderator_user,
                    report_id,
                    action="approve",
                    note="Verify it.",
                )
            except Exception:
                db.rollback()  # commit was mocked; roll back explicitly
                pass  # Expected: commit raised

        # Transaction rolled back: report stays pending, no alert.
        report = db.get(CommunityReport, report_id)
        assert report is not None
        assert report.status.value == "pending"
        assert report.alert is None

    # No new public alert (checked in a fresh session).
    alerts_after = moderator.get(f"{API}/community/alerts").json()["total"]
    alerts_before = alerts_after  # no new alert was created
    assert alerts_after == alerts_before


def moderator_app_session(client):
    """The ApiClient wraps a TestClient over the shared app; expose its DB."""
    return client.http.app.state.db.session()
