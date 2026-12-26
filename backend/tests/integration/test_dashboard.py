"""Integration tests: Smart Dashboard summary (feature 1)."""

from conftest import API


def test_dashboard_requires_authentication(anon):
    response = anon.get(f"{API}/dashboard/summary")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "auth.required"


def test_dashboard_summary_shape_and_seeded_values(student):
    response = student.get(f"{API}/dashboard/summary")
    assert response.status_code == 200
    body = response.json()

    assert set(body) == {
        "scans_7d",
        "scans_30d",
        "avg_risk_score",
        "recent_scans",
        "weekly_activity",
        "risk_distribution",
        "learning",
        "active_alerts",
    }

    # Seed data: 6 scans within 30 days, 5 of them within the last 7 days.
    assert body["scans_30d"] == 6
    assert body["scans_7d"] == 5
    # Scores 70, 37, 58, 0, 26, 85 -> mean 46.0
    assert body["avg_risk_score"] == 46.0

    # Recent scans: at most 5, newest first, summary fields only (no full content).
    recent = body["recent_scans"]
    assert len(recent) == 5
    timestamps = [item["created_at"] for item in recent]
    assert timestamps == sorted(timestamps, reverse=True)
    for item in recent:
        assert set(item) == {
            "id",
            "kind",
            "risk_level",
            "risk_score",
            "excerpt",
            "created_at",
        }
        assert item["created_at"].endswith("Z")
        assert item["kind"] in {"message", "url"}
        assert isinstance(item["excerpt"], str) and 0 < len(item["excerpt"]) <= 90

    # Weekly activity: exactly 7 ascending daily buckets, counts add up to scans_7d.
    weekly = body["weekly_activity"]
    assert len(weekly) == 7
    dates = [point["date"] for point in weekly]
    assert dates == sorted(dates)
    assert all(point["count"] >= 0 for point in weekly)
    assert sum(point["count"] for point in weekly) == body["scans_7d"]

    # Risk distribution covers the 6 seeded scans: 1 low, 2 medium, 2 high, 1 critical.
    assert body["risk_distribution"] == {
        "low": 1,
        "medium": 2,
        "high": 2,
        "critical": 1,
    }

    # Learning progress is computed in the user's preferred language (English).
    assert body["learning"] == {"completed": 2, "total": 7, "percent": 29}

    # Visible community alerts: 2 published, unexpired seeded alerts.
    alerts = body["active_alerts"]
    assert len(alerts) == 2
    assert [alert["title"] for alert in alerts] == [
        "Fake scholarship payment requests",
        "OTP phishing impersonating bank support",
    ]
    for alert in alerts:
        assert set(alert) == {"id", "title", "category", "severity", "published_at"}
        assert alert["published_at"].endswith("Z")


def test_dashboard_is_scoped_to_the_authenticated_user(parent, student):
    parent_body = parent.get(f"{API}/dashboard/summary").json()
    assert parent_body["scans_7d"] == 0
    assert parent_body["scans_30d"] == 0
    assert parent_body["avg_risk_score"] is None
    assert parent_body["recent_scans"] == []
    assert sum(point["count"] for point in parent_body["weekly_activity"]) == 0
    assert parent_body["risk_distribution"] == {
        "low": 0,
        "medium": 0,
        "high": 0,
        "critical": 0,
    }
    # A new user still sees lessons to start and public alerts.
    assert parent_body["learning"] == {"completed": 0, "total": 7, "percent": 0}
    assert len(parent_body["active_alerts"]) == 2

    # And the student's data was not affected by the parent's request.
    student_body = student.get(f"{API}/dashboard/summary").json()
    assert student_body["scans_30d"] == 6


def test_dashboard_rejects_unsafe_methods(student):
    # The summary is read-only; there is no mutating endpoint behind this path.
    response = student.post(f"{API}/dashboard/summary", json={})
    assert response.status_code == 405
    assert response.json()["error"]["code"] == "http.error"
