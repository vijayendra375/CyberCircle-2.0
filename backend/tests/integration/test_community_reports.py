"""Integration tests: community report submission and ownership (features 33, 35).

All payloads are synthetic/fictional (reserved domains, reserved 555 numbers,
invented names). Key invariants under test: the original description is never
persisted (only the redacted form), duplicates are rejected, pending reports
are invisible publicly, ownership is enforced (404 for non-owners), and
cluster aggregates stay truthful across deletions.
"""

from sqlalchemy import func, select

from app.models.community import CommunityAlert, CommunityReport, ReportCluster
from app.models.user import AuditLog

from conftest import API, STUDENT_PASSWORD

SCAM_TEXT = (
    "You won a school scholarship! Pay a processing fee of Rs 500 via UPI to "
    "release the prize today. Contact me at clever.student@example.test or "
    "call +1 555 010 1234. My name is Rahul Sharma."
)
SCAM_TEXT_VARIANT = (
    "You won a school scholarship! Pay a processing fee of Rs 700 via UPI to "
    "release the prize today. Contact me at clever.student@example.test or "
    "call +1 555 010 1234. My name is Rahul Sharma."
)
DIFFERENT_SCAM = (
    "Bank support called and asked me to read out a one-time code to keep my "
    "account active today."
)


def _enable_sharing(client) -> None:
    response = client.put(
        f"{API}/privacy",
        json={
            "ai_explanations_enabled": True,
            "community_sharing": True,
            "retention_months": 12,
        },
    )
    assert response.status_code == 200, response.text


def _submit(client, text=SCAM_TEXT, **overrides):
    payload = {"category": "payment_pressure", "description": text}
    payload.update(overrides)
    return client.post(f"{API}/community/reports", json=payload)


def _delete(client, report_id: int, *, confirm=True, csrf=True):
    headers = {"X-CSRF-Token": client.csrf} if csrf and client.csrf else {}
    # TestClient.delete() has no json= kwarg in this starlette version;
    # request("DELETE", ...) carries the confirmation body.
    return client.http.request(
        "DELETE",
        f"{API}/community/reports/{report_id}",
        json={"confirm": confirm},
        headers=headers,
    )


# --------------------------------------------------------------------------- #
# Authentication, opt-in, validation
# --------------------------------------------------------------------------- #

def test_submit_requires_authentication(anon):
    assert anon.post(f"{API}/community/reports", json={"category": "other", "description": "x"}).status_code == 401


def test_submit_requires_community_sharing_optin(student):
    # Default privacy settings: community_sharing = False.
    response = _submit(student)
    assert response.status_code == 403
    assert "privacy settings" in response.json()["error"]["message"].lower()


def test_submit_validation_errors(student):
    _enable_sharing(student)
    # Invalid category.
    assert _submit(student, category="not_a_category").status_code == 422
    # Whitespace-only description.
    assert _submit(student, description="   ").status_code == 422
    # Oversized description.
    assert _submit(student, description="x" * 2001).status_code == 422
    # Invalid alias charset / too short.
    assert _submit(student, alias="a!b").status_code == 422
    assert _submit(student, alias="ab").status_code == 422


# --------------------------------------------------------------------------- #
# Submission: redaction, dedupe, clustering, audit
# --------------------------------------------------------------------------- #

def test_submit_success_redacts_persists_pending_and_audits(student, app):
    _enable_sharing(student)
    response = _submit(student)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "pending"
    assert isinstance(body["report_id"], int)
    assert isinstance(body["cluster_id"], int)
    assert "moderator" in body["message"].lower()

    with app.state.db.session() as db:
        report = db.get(CommunityReport, body["report_id"])
        assert report is not None
        # Redaction: PII tokens present, raw fragments absent, safe numbers kept.
        assert "[REDACTED:EMAIL]" in report.content_redacted
        assert "[REDACTED:PHONE]" in report.content_redacted
        assert "[REDACTED:NAME]" in report.content_redacted
        assert "clever.student@example.test" not in report.content_redacted
        assert "555 010 1234" not in report.content_redacted
        assert "Rahul Sharma" not in report.content_redacted
        assert "Rs 500" in report.content_redacted  # ordinary numbers survive
        # Pseudonymous generated alias (not derived from the account).
        assert report.alias.startswith("reporter-")
        assert report.reporter_user_id == student.user["id"]
        assert report.status.value == "pending"
        # Audit row exists and carries no submission content.
        entry = db.scalar(
            select(AuditLog).where(AuditLog.action == "community.report.submit")
        )
        assert entry is not None
        detail_text = str(entry.detail or {})
        assert "scholarship" not in detail_text
        assert "clever.student" not in detail_text


def test_submit_with_provided_alias_is_stored(student, app):
    _enable_sharing(student)
    response = _submit(student, alias="watchful-parent")
    assert response.status_code == 201
    with app.state.db.session() as db:
        report = db.get(CommunityReport, response.json()["report_id"])
        assert report.alias == "watchful-parent"


def test_duplicate_submission_rejected_409(student):
    _enable_sharing(student)
    first = _submit(student)
    assert first.status_code == 201
    second = _submit(student)
    assert second.status_code == 409
    assert "already" in second.json()["error"]["message"].lower()


def test_duplicate_with_different_pii_still_rejected(student):
    # Same scam text with different PII redacts identically -> same hash -> 409.
    _enable_sharing(student)
    text_a = (
        "Pay a processing fee of Rs 500 to release the scholarship prize. "
        "Email me at first.person@example.test."
    )
    text_b = (
        "Pay a processing fee of Rs 500 to release the scholarship prize. "
        "Email me at second.person@example.test."
    )
    assert _submit(student, text=text_a).status_code == 201
    assert _submit(student, text=text_b).status_code == 409


def test_similar_variants_join_cluster_different_scams_do_not(student, app):
    _enable_sharing(student)
    first = _submit(student, text=SCAM_TEXT)
    variant = _submit(student, text=SCAM_TEXT_VARIANT)
    different = _submit(
        student,
        text=DIFFERENT_SCAM,
        category="credential_request",
    )
    assert first.status_code == 201
    assert variant.status_code == 201
    assert different.status_code == 201
    assert variant.json()["cluster_id"] == first.json()["cluster_id"]
    assert different.json()["cluster_id"] != first.json()["cluster_id"]
    with app.state.db.session() as db:
        joined = db.get(ReportCluster, first.json()["cluster_id"])
        assert joined is not None
        assert joined.size == 2


def test_pending_report_is_not_publicly_visible(student):
    _enable_sharing(student)
    before = student.get(f"{API}/community/alerts").json()
    submitted = _submit(student)
    assert submitted.status_code == 201
    after = student.get(f"{API}/community/alerts").json()
    assert after["total"] == before["total"]
    assert after["items"] == before["items"]


# --------------------------------------------------------------------------- #
# Own reports (feature 35)
# --------------------------------------------------------------------------- #

def test_my_reports_is_owner_scoped_and_contract_shaped(student, parent):
    _enable_sharing(student)
    submitted = _submit(student)
    assert submitted.status_code == 201

    mine = student.get(f"{API}/community/reports/mine").json()
    assert isinstance(mine["reports"], list)
    assert len(mine["reports"]) == 1
    item = mine["reports"][0]
    # Exact frontend contract keys (community-api.ts MyCommunityReport).
    assert set(item.keys()) == {
        "id",
        "category",
        "status",
        "submitted_at",
        "cluster_label",
        "cluster_size",
    }
    assert item["id"] == submitted.json()["report_id"]
    assert item["status"] == "pending"

    others = parent.get(f"{API}/community/reports/mine").json()
    assert others["reports"] == []


def test_delete_requires_confirmation_and_csrf(student):
    _enable_sharing(student)
    report_id = _submit(student).json()["report_id"]
    assert _delete(student, report_id, confirm=False).status_code == 422
    assert _delete(student, report_id, csrf=False).status_code == 403


def test_delete_is_owner_only_404_for_non_owner(student, parent):
    _enable_sharing(student)
    report_id = _submit(student).json()["report_id"]
    assert _delete(parent, report_id).status_code == 404
    assert _delete(student, 999999).status_code == 404
    # Still present for the owner afterwards.
    assert _delete(student, report_id).status_code == 200


def test_delete_approved_report_removes_public_alert(student, moderator, app):
    _enable_sharing(student)
    report_id = _submit(student).json()["report_id"]
    decision = moderator.post(
        f"{API}/community/moderation/{report_id}/decision",
        json={"action": "approve", "note": "Verified synthetic pattern."},
    )
    assert decision.status_code == 200
    alert_id = decision.json()["alert_id"]
    assert alert_id is not None

    alerts_before = student.get(f"{API}/community/alerts").json()
    assert any(item["id"] == alert_id for item in alerts_before["items"])

    assert _delete(student, report_id).status_code == 200
    alerts_after = student.get(f"{API}/community/alerts").json()
    assert all(item["id"] != alert_id for item in alerts_after["items"])
    with app.state.db.session() as db:
        remaining = db.scalar(
            select(func.count(CommunityAlert.id)).where(
                CommunityAlert.report_id == report_id
            )
        )
        assert remaining == 0


def test_account_deletion_recomputes_cluster_aggregates(student, app):
    # Cross-phase regression: deleting an account must leave cluster
    # size/representative truthful (previously left stale).
    _enable_sharing(student)
    submitted = _submit(student)
    assert submitted.status_code == 201
    cluster_id = submitted.json()["cluster_id"]

    deletion = student.post(
        f"{API}/privacy/delete",
        json={"confirm": True, "password": STUDENT_PASSWORD},
    )
    assert deletion.status_code == 200, deletion.text

    with app.state.db.session() as db:
        assert (
            db.scalar(
                select(func.count(CommunityReport.id)).where(
                    CommunityReport.reporter_user_id == student.user["id"]
                )
            )
            == 0
        )
        cluster = db.get(ReportCluster, cluster_id)
        assert cluster is not None
        assert cluster.size == 0
        assert cluster.representative_report_id is None


def test_cluster_size_and_representative_maintained_on_owner_delete(student, app):
    _enable_sharing(student)
    first = _submit(student, text=SCAM_TEXT)
    variant = _submit(student, text=SCAM_TEXT_VARIANT)
    cluster_id = first.json()["cluster_id"]
    assert variant.json()["cluster_id"] == cluster_id

    assert _delete(student, first.json()["report_id"]).status_code == 200
    with app.state.db.session() as db:
        cluster = db.get(ReportCluster, cluster_id)
        assert cluster is not None
        assert cluster.size == 1
        assert cluster.representative_report_id == variant.json()["report_id"]
