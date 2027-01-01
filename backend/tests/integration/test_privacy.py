"""Integration tests: Privacy and Security Centre (feature 38)."""

from datetime import timedelta

from sqlalchemy import func, select

from app.core.security import hash_token
from app.core.time import utcnow
from app.models.community import CommunityAlert, CommunityReport
from app.models.enums import ReportStatus
from app.models.learning import Lesson, LessonProgress, QuizAttempt
from app.models.scan import Evidence, Finding, MessageScan, RiskAssessment, Scan, UrlScan
from app.models.user import AuditLog, PrivacySettings, User, UserSession

from conftest import (
    API,
    PARENT_EMAIL,
    PARENT_PASSWORD,
    STUDENT_EMAIL,
    STUDENT_PASSWORD,
)

PASSWORD_HASH_MARKER = "$2b$"


def _student(app):
    with app.state.db.session() as db:
        return db.scalar(select(User).where(User.email == STUDENT_EMAIL))


def _count(db, model, *conditions):
    return db.scalar(select(func.count()).select_from(model).where(*conditions))


def test_privacy_endpoints_require_authentication(anon):
    assert anon.get(f"{API}/privacy").status_code == 401
    assert anon.get(f"{API}/privacy/export").status_code == 401
    assert (
        anon.put(
            f"{API}/privacy",
            json={
                "ai_explanations_enabled": False,
                "community_sharing": True,
                "retention_months": 3,
            },
        ).status_code
        == 401
    )
    assert anon.post(f"{API}/privacy/delete", json={"confirm": True}).status_code == 401


def test_privacy_overview_reports_what_is_stored(student):
    response = student.get(f"{API}/privacy")
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {
        "settings",
        "stored_scans",
        "stored_reports",
        "active_sessions",
        "retention_note",
    }
    settings = body["settings"]
    assert settings["ai_explanations_enabled"] is True
    assert settings["community_sharing"] is False
    assert settings["retention_months"] == 12
    assert settings["updated_at"].endswith("Z")
    assert body["stored_scans"] == 6
    assert body["stored_reports"] == 0
    assert body["active_sessions"] == 1
    note = body["retention_note"].lower()
    assert "12 months" in note
    assert "manual" in note
    assert STUDENT_EMAIL not in response.text
    assert PASSWORD_HASH_MARKER not in response.text


def test_privacy_update_requires_csrf(student):
    payload = {
        "ai_explanations_enabled": False,
        "community_sharing": True,
        "retention_months": 3,
    }
    missing = student.put(f"{API}/privacy", json=payload, csrf=False)
    assert missing.status_code == 403
    assert missing.json()["error"]["code"] == "csrf.invalid"

    wrong = student.put(
        f"{API}/privacy", json=payload, headers={"X-CSRF-Token": "nope"}
    )
    assert wrong.status_code == 403

    unchanged = student.get(f"{API}/privacy").json()["settings"]
    assert unchanged["ai_explanations_enabled"] is True
    assert unchanged["community_sharing"] is False
    assert unchanged["retention_months"] == 12


def test_privacy_update_persists_and_is_reflected_everywhere(student, app):
    payload = {
        "ai_explanations_enabled": False,
        "community_sharing": True,
        "retention_months": 3,
    }
    response = student.put(f"{API}/privacy", json=payload)
    assert response.status_code == 200
    body = response.json()
    assert body["ai_explanations_enabled"] is False
    assert body["community_sharing"] is True
    assert body["retention_months"] == 3
    assert body["updated_at"].endswith("Z")

    # Persisted in the privacy overview and in the profile payload.
    overview = student.get(f"{API}/privacy").json()
    assert overview["settings"]["ai_explanations_enabled"] is False
    assert overview["settings"]["community_sharing"] is True
    assert overview["settings"]["retention_months"] == 3
    assert "3 months" in overview["retention_note"]

    profile = student.get(f"{API}/profile").json()
    assert profile["privacy"]["ai_explanations_enabled"] is False
    assert profile["privacy"]["community_sharing"] is True
    assert profile["privacy"]["retention_months"] == 3

    with app.state.db.session() as db:
        audit = db.scalar(select(AuditLog).where(AuditLog.action == "privacy.update"))
        assert audit is not None
        assert audit.user_id == _student(app).id
        assert audit.detail == payload

    # Settings belong to the authenticated user only; extra fields are ignored.
    with app.state.db.session() as db:
        student_row = db.scalar(select(User).where(User.email == STUDENT_EMAIL))
        assert student_row.preferred_language.value == "en"
        assert student_row.display_name == "Aarav Demo"


def test_privacy_update_validation(student):
    valid = {
        "ai_explanations_enabled": True,
        "community_sharing": False,
        "retention_months": 6,
    }
    missing_field = dict(valid)
    missing_field.pop("retention_months")
    assert student.put(f"{API}/privacy", json=missing_field).status_code == 422

    assert student.put(f"{API}/privacy", json={**valid, "retention_months": 0}).status_code == 422
    assert student.put(f"{API}/privacy", json={**valid, "retention_months": 25}).status_code == 422
    assert student.put(f"{API}/privacy", json={**valid, "retention_months": -3}).status_code == 422
    assert (
        student.put(f"{API}/privacy", json={**valid, "ai_explanations_enabled": "maybe"}).status_code
        == 422
    )
    assert (
        student.put(f"{API}/privacy", json={**valid, "retention_months": 6, "user_id": 1, "email": "x@example.org"}).status_code
        == 200
    )
    # Extra fields changed nothing besides the documented settings.
    assert student.get(f"{API}/privacy").json()["settings"]["retention_months"] == 6
    assert student.get(f"{API}/auth/me").json()["user"]["email"] == STUDENT_EMAIL


def test_privacy_export_returns_own_data_without_secrets(student, parent, app):
    response = student.get(f"{API}/privacy/export")
    assert response.status_code == 200
    assert (
        response.headers["content-disposition"]
        == 'attachment; filename="cybercircle-export.json"'
    )
    assert response.headers["cache-control"] == "no-store"

    body = response.json()
    assert set(body) == {
        "exported_at",
        "account",
        "privacy_settings",
        "scans",
        "lesson_progress",
    }
    assert body["exported_at"].endswith("Z")
    assert body["account"]["email"] == STUDENT_EMAIL
    assert body["account"]["role"] == "student"
    assert body["privacy_settings"] == {
        "ai_explanations_enabled": True,
        "community_sharing": False,
        "retention_months": 12,
    }
    assert len(body["scans"]) == 6
    assert len(body["lesson_progress"]) == 3
    assert sum(1 for row in body["lesson_progress"] if row["status"] == "completed") == 2

    message_scans = [scan for scan in body["scans"] if scan["kind"] == "message"]
    url_scans = [scan for scan in body["scans"] if scan["kind"] == "url"]
    assert len(message_scans) == 3 and len(url_scans) == 3
    for scan in body["scans"]:
        assert scan["created_at"].endswith("Z")
        assert scan["assessment"]["risk_level"] in {"low", "medium", "high", "critical"}
        assert isinstance(scan["findings"], list)
        if scan["assessment"]["risk_score"] > 0:
            assert scan["findings"], "scans with risk above zero list their findings"
        else:
            # The seeded clean URL has no findings, only a reassuring assessment.
            assert scan["findings"] == []
            assert scan["assessment"]["risk_level"] == "low"
    phishing = next(
        scan for scan in message_scans if "password and OTP" in scan["message"]["content"]
    )
    assert phishing["assessment"]["risk_score"] == 70
    assert phishing["findings"]
    for finding in phishing["findings"]:
        assert set(finding) == {"rule_id", "category", "title", "severity", "weight"}
        assert finding["rule_id"]
    assert all(scan["url"].startswith("https://") for scan in url_scans)

    # No password or session material anywhere in the export.
    lowered = response.text.lower()
    for forbidden in ("password_hash", PASSWORD_HASH_MARKER, "csrf", "token_hash"):
        assert forbidden not in lowered
    with app.state.db.session() as db:
        student_row = db.scalar(select(User).where(User.email == STUDENT_EMAIL))
        assert student_row.password_hash not in response.text

    # The export is audit-logged.
    with app.state.db.session() as db:
        audit = db.scalar(select(AuditLog).where(AuditLog.action == "privacy.export"))
        assert audit is not None and audit.user_id == _student(app).id

    # Other users export only their own (empty) data.
    parent_export = parent.get(f"{API}/privacy/export").json()
    assert parent_export["account"]["email"] == PARENT_EMAIL
    assert parent_export["scans"] == []
    assert parent_export["lesson_progress"] == []


def test_deletion_requires_explicit_confirmation_and_csrf(student, app):
    no_csrf = student.post(
        f"{API}/privacy/delete", json={"confirm": True}, csrf=False
    )
    assert no_csrf.status_code == 403
    assert no_csrf.json()["error"]["code"] == "csrf.invalid"

    missing_confirm = student.post(f"{API}/privacy/delete", json={})
    assert missing_confirm.status_code == 422
    error = missing_confirm.json()["error"]
    assert error["code"] == "validation.failed"
    assert error["details"] == [
        {"field": "confirm", "issue": "Set confirm=true to proceed."}
    ]

    false_confirm = student.post(f"{API}/privacy/delete", json={"confirm": False})
    assert false_confirm.status_code == 422

    # Nothing was deleted and the session still works.
    assert student.get(f"{API}/privacy").json()["stored_scans"] == 6
    assert student.get(f"{API}/auth/me").status_code == 200
    with app.state.db.session() as db:
        assert _count(db, User) == 3
        assert db.scalar(select(func.count(AuditLog.id)).where(AuditLog.action == "privacy.delete")) == 0


def test_deletion_requires_the_current_password(student):
    """H3: account deletion re-authenticates; wrong/missing password is a
    422 and nothing is deleted."""
    missing = student.post(f"{API}/privacy/delete", json={"confirm": True})
    assert missing.status_code == 422
    details = missing.json()["error"]["details"]
    assert any(d["field"] == "password" for d in details)

    wrong = student.post(
        f"{API}/privacy/delete",
        json={"confirm": True, "password": "Definitely-Wrong!2026"},
    )
    assert wrong.status_code == 422

    # The account and its data are untouched; no delete audit was recorded.
    assert student.get(f"{API}/auth/me").status_code == 200
    assert student.get(f"{API}/privacy").json()["stored_scans"] == 6


def test_delete_removes_account_and_all_user_data(student, app):
    # Fixtures for the deletion counts: a report owned by the student and a second
    # active session.
    with app.state.db.session() as db:
        student_row = db.scalar(select(User).where(User.email == STUDENT_EMAIL))
        student_id = student_row.id
        db.add(
            CommunityReport(
                alias="student-demo-self",
                reporter_user_id=student_id,
                category="other",
                content_redacted="Synthetic report owned by the demo student.",
                content_hash="test-hash-owned-by-student",
                status=ReportStatus.pending,
            )
        )
        db.add(
            UserSession(
                user_id=student_id,
                token_hash=hash_token("second-session-token"),
                csrf_token="second-session-csrf",
                expires_at=utcnow() + timedelta(days=1),
            )
        )
        db.commit()

    token = student.http.cookies.get("cybercircle_session")
    assert token

    response = student.post(
        f"{API}/privacy/delete",
        json={"confirm": True, "password": STUDENT_PASSWORD},
    )
    assert response.status_code == 200
    body = response.json()
    assert body == {
        "deleted_scans": 6,
        "deleted_reports": 1,
        "revoked_sessions": 2,
        "account_deleted": True,
    }
    assert "cybercircle_session" in response.headers.get("set-cookie", "")

    # The old session cookie is now useless.
    replayed = student.http.get(
        f"{API}/auth/me", headers={"Cookie": f"cybercircle_session={token}"}
    )
    assert replayed.status_code == 401

    with app.state.db.session() as db:
        # Account and every user-owned row are gone.
        assert db.scalar(select(User).where(User.id == student_id)) is None
        assert db.scalar(select(User).where(User.email == STUDENT_EMAIL)) is None
        assert db.get(PrivacySettings, student_id) is None
        assert _count(db, UserSession, UserSession.user_id == student_id) == 0
        assert _count(db, Scan, Scan.user_id == student_id) == 0
        assert _count(db, MessageScan) == 0
        assert _count(db, UrlScan) == 0
        assert _count(db, Finding) == 0
        assert _count(db, Evidence) == 0
        assert _count(db, RiskAssessment) == 0
        assert _count(db, LessonProgress, LessonProgress.user_id == student_id) == 0
        assert _count(db, QuizAttempt, QuizAttempt.user_id == student_id) == 0
        assert (
            _count(db, CommunityReport, CommunityReport.reporter_user_id == student_id) == 0
        )

        # Shared content is untouched.
        assert _count(db, User) == 2
        assert _count(db, Lesson) == 14
        assert _count(db, CommunityAlert) == 2

        # Audit history survives, detached from the deleted account.
        assert _count(db, AuditLog, AuditLog.user_id == student_id) == 0
        delete_audit = db.scalar(select(AuditLog).where(AuditLog.action == "privacy.delete"))
        assert delete_audit is not None
        assert delete_audit.user_id is None
        assert delete_audit.outcome == "success"
        detail = delete_audit.detail
        assert detail["deleted_scans"] == 6
        assert detail["deleted_reports"] == 1
        assert detail["revoked_sessions"] == 2
        assert detail["account_deleted"] is True
        assert len(detail["account_hash"]) == 16
        assert STUDENT_EMAIL not in str(detail)
        login_audit = db.scalar(
            select(AuditLog).where(
                AuditLog.action == "auth.login", AuditLog.outcome == "success"
            )
        )
        assert login_audit is not None and login_audit.user_id is None

    # Old credentials no longer work.
    relogin = student.http.post(
        f"{API}/auth/login",
        json={"email": STUDENT_EMAIL, "password": STUDENT_PASSWORD},
    )
    assert relogin.status_code == 401
    assert student.http.get(f"{API}/auth/me").status_code == 401


def test_delete_by_one_user_does_not_touch_another(parent, student, app):
    response = parent.post(
        f"{API}/privacy/delete",
        json={"confirm": True, "password": PARENT_PASSWORD},
    )
    assert response.status_code == 200
    assert response.json() == {
        "deleted_scans": 0,
        "deleted_reports": 0,
        "revoked_sessions": 1,
        "account_deleted": True,
    }

    # The student's account, session and scans remain intact.
    assert student.get(f"{API}/auth/me").status_code == 200
    assert student.get(f"{API}/activity").json()["items"] != []
    assert student.get(f"{API}/privacy").json()["stored_scans"] == 6
    with app.state.db.session() as db:
        assert db.scalar(select(User).where(User.email == PARENT_EMAIL)) is None
        assert db.scalar(select(User).where(User.email == STUDENT_EMAIL)) is not None


def test_email_can_register_again_after_deletion(student, app, client):
    assert (
        student.post(
            f"{API}/privacy/delete",
            json={"confirm": True, "password": STUDENT_PASSWORD},
        ).status_code
        == 200
    )

    from conftest import ApiClient

    fresh = ApiClient(client)
    response = fresh.post(
        f"{API}/auth/register",
        json={
            "email": STUDENT_EMAIL,
            "password": "BrandNewPass!2026",
            "display_name": "Fresh Start",
        },
    )
    assert response.status_code == 202
    assert response.json()["is_verified"] is False

    # Simulate completed email verification, then log in.
    with app.state.db.session() as db:
        user = db.scalar(select(User).where(User.email == STUDENT_EMAIL))
        assert user is not None
        user.is_verified = True
        db.commit()
    login = fresh.post(
        f"{API}/auth/login",
        json={"email": STUDENT_EMAIL, "password": "BrandNewPass!2026"},
    )
    assert login.status_code == 200, login.text
    dashboard = fresh.get(f"{API}/dashboard/summary").json()
    assert dashboard["scans_30d"] == 0
    assert dashboard["recent_scans"] == []
    assert dashboard["learning"] == {"completed": 0, "total": 7, "percent": 0}
    _ = app
