"""Integration tests: Personal Safety Profile (feature 3)."""

from sqlalchemy import func, select

from app.models.user import AuditLog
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
    response = student.patch(f"{API}/profile", json={"display_name": "  Aarav Update¶»§q«^