"""Integration tests: Global Search (feature 5)."""

from datetime import timedelta

from sqlalchemy import select

from app.core.time import utcnow
from app.models.community import CommunityAlert, CommunityReport
from app.models.enums import ReportStatus, Severity
from app.models.user import User
from conftest import API

LESSON_KEYS = {"slug", "title", "module", "language", "difficulty"}
SCAN_KEYS = {"id", "kind", "risk_level", "created_at", "excerpt"}
ALERT_KEYS = {"id", "title", "summary", "severity", "published_at"}


def _search(api, q, **params):
    return api.get(f"{API}/search", params={"q": q, **params})


def test_search_requires_authentication(anon):
    response = _search(anon, "password")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "auth.required"


def test_search_query_validation(student):
    # Missing query parameters are rejected with the standard validation envelope.
    assert student.get(f"{API}/search").status_code == 422
    assert _search(student, "a").status_code == 422
    assert _search(student, "x" * 101).status_code == 422

    assert _search(student, "x" * 100).status_code == 200

    whitespace = _search(student, "  a  ")
    assert whitespace.status_code == 422
    error = whitespace.json()["error"]
    assert error["code"] == "validation.failed"
    assert error["details"] == [{"field": "q", "issue": "Query is too short."}]

    too_long = _search(student, "x" * 101)
    assert too_long.status_code =¶»§q«^