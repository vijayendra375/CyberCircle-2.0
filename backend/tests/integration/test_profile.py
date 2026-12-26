"""Integration tests: Personal Safety Profile (feature 3)."""

from app.models.user import AuditLog
from sqlalchemy import func, select

from conftest import API, STUDENT_EMAIL


def test_profile_requires_authentication(anon):
    assert anon.get(f"{API}/profile").status_code == 401
    assert anon.patch(f"{API}/profile", json={"display_name": "X"}).status_code == 401


def test_profile_returns_user_privacy_and_learning_summary(student):
    response = student.get(f"{API}/profile")
    assert response.status_code == 200
    body = response.json()

    assert body["user"]["email"] == STUDENT_EMAIL
    assert body["user"]["role"] == "student"
    assert body["user"]["preferred_language"] == "en"
    assert "password" not in str(body["user"]).lower()

    privacy = body["privacy"]
    assert privacy["ai_explanations_enabled"] is True
    assert privacy["community_sharing"] is False
    assert privacy["retention_months"] == 12
    assert privacy["updated_at"].endswith("Z") or privacy["updated_at"].endswith("+00:00")

    # 2 completed / 1 in progress out of 7 English lessons; 2 of 3 quiz answers correct.
    learning = body["learning"]
    assert learning["completed"] == 2
    assert learning["in_progress"] == 1
    assert learning["total"] == 7
    assert learning["percent"] == 29
    assert learning["quiz_accuracy"] == 66.7


def test_patch_profile_updates_display_name_and_audits(student, app):
    response = student.patch(f"{API}/profile", json={"display_name": "  Aarav Updated  "})
    assert response.status_code == 200
    body = response.json()
    assert body["user"]["display_name"] == "Aarav Updated"

    # Persisted: a fresh GET returns the new value.
    assert student.get(f"{API}/profile").json()["user"]["display_name"] == "Aarav Updated"
    # And reflected in the auth identity.
    assert student.get(f"{API}/auth/me").json()["user"]["display_name"] == "Aarav Updated"

    with app.state.db.session() as db:
        audit = db.scalar(
            select(AuditLog).where(AuditLog.action == "profile.update")
        )
        assert audit is not None
        assert audit.detail == {"fields": ["display_name"]}
        assert audit.user_id == body["user"]["id"]


def test_patch_preferred_language_is_ignored_english_only(student):
    """D-024: the product is English-only. preferred_language is retained in
    the database for historical records but is no longer editable; clients
    sending it get a 200 with the value untouched (extra fields are ignored,
    consistent with privilege-field handling)."""
    before = student.get(f"{API}/profile").json()

    response = student.patch(f"{API}/profile", json={"preferred_language": "hi"})
    assert response.status_code == 200
    body = response.json()
    assert body["user"]["preferred_language"] == before["user"]["preferred_language"] == "en"

    # The learning summary counts the English library regardless.
    assert body["learning"]["total"] == 7
    assert body["learning"]["completed"] == 2
    assert body["learning"]["in_progress"] == 1
    assert body["learning"]["percent"] == 29
    # Quiz attempts are language-independent.
    assert body["learning"]["quiz_accuracy"] == 66.7

    # Dashboard learning summary is consistent with the profile.
    dashboard = student.get(f"{API}/dashboard/summary").json()
    assert dashboard["learning"] == {"completed": 2, "total": 7, "percent": 29}


def test_patch_profile_validates_inputs(student):
    blank = student.patch(f"{API}/profile", json={"display_name": "   "})
    assert blank.status_code == 422
    assert blank.json()["error"]["code"] == "validation.failed"
    assert blank.json()["error"]["details"][0]["field"] == "display_name"

    too_long = student.patch(f"{API}/profile", json={"display_name": "x" * 61})
    assert too_long.status_code == 422

    # D-024: preferred_language is no longer a schema field — an attempt to
    # set it is ignored (200), never applied.
    language_attempt = student.patch(f"{API}/profile", json={"preferred_language": "fr"})
    assert language_attempt.status_code == 200

    # Nothing was changed by the rejected request.
    profile = student.get(f"{API}/profile").json()
    assert profile["user"]["display_name"] == "Aarav Demo"
    assert profile["user"]["preferred_language"] == "en"


def test_patch_profile_ignores_privilege_fields(student, app):
    response = student.patch(
        f"{API}/profile",
        json={
            "display_name": "Still A Student",
            "role": "admin",
            "is_active": False,
            "email": "attacker@example.org",
            "password_hash": "x",
        },
    )
    assert response.status_code == 200
    user = response.json()["user"]
    assert user["role"] == "student"
    assert user["email"] == STUDENT_EMAIL
    assert student.get(f"{API}/auth/me").status_code == 200


def test_patch_profile_requires_csrf(student, app):
    missing = student.patch(f"{API}/profile", json={"display_name": "No CSRF"}, csrf=False)
    assert missing.status_code == 403
    assert missing.json()["error"]["code"] == "csrf.invalid"

    wrong = student.patch(
        f"{API}/profile",
        json={"display_name": "Wrong CSRF"},
        headers={"X-CSRF-Token": "definitely-wrong"},
    )
    assert wrong.status_code == 403

    assert student.get(f"{API}/profile").json()["user"]["display_name"] == "Aarav Demo"
    with app.state.db.session() as db:
        assert db.scalar(select(func.count(AuditLog.id)).where(AuditLog.action == "profile.update")) == 0


def test_empty_patch_is_a_noop_without_audit(student, app):
    with app.state.db.session() as db:
        before = db.scalar(select(func.count(AuditLog.id)))
    response = student.patch(f"{API}/profile", json={})
    assert response.status_code == 200
    assert response.json()["user"]["display_name"] == "Aarav Demo"
    with app.state.db.session() as db:
        after = db.scalar(select(func.count(AuditLog.id)))
    assert after == before
