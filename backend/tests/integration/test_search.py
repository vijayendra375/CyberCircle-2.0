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
    assert too_long.status_code == 422
    assert too_long.json()["error"]["details"][0]["field"] == "q"

    bad_type = _search(student, "password", type="everything")
    assert bad_type.status_code == 422
    assert bad_type.json()["error"]["details"][0]["field"] == "type"


def test_search_matches_lessons_scans_and_respects_isolation(student, parent):
    response = _search(student, "password")
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"query", "lessons", "scans", "alerts", "total"}
    assert body["query"] == "password"
    assert body["total"] == len(body["lessons"]) + len(body["scans"]) + len(body["alerts"])

    # Lessons: English password-safety lesson and others mentioning passwords match.
    # D-024: the product is English-only — lesson results are English-only.
    lesson_slugs = {lesson["slug"] for lesson in body["lessons"]}
    assert "password-safety-en" in lesson_slugs
    assert all(lesson["language"] == "en" for lesson in body["lessons"])
    for lesson in body["lessons"]:
        assert set(lesson) == LESSON_KEYS
        assert len(body["lessons"]) <= 20

    # Scans: only the student's own credential-phishing message matches, as a summary.
    scans = body["scans"]
    assert len(scans) >= 1
    for scan in scans:
        assert set(scan) == SCAN_KEYS
        assert scan["created_at"].endswith("Z")
        assert len(scan["excerpt"]) <= 90
        assert "findings" not in scan
    assert any(
        scan["kind"] == "message" and scan["risk_level"] == "high" for scan in scans
    )

    # Alerts: no published alert mentions "password".
    assert body["alerts"] == []

    # The parent sees the same public lessons but none of the student's scans.
    parent_body = _search(parent, "password").json()
    assert parent_body["scans"] == []
    assert parent_body["lessons"] == body["lessons"]
    assert parent_body["alerts"] == body["alerts"]


def test_search_type_filters_split_results(student):
    everything = _search(student, "password").json()

    lessons_only = _search(student, "password", type="lessons").json()
    assert lessons_only["lessons"] == everything["lessons"]
    assert lessons_only["scans"] == [] and lessons_only["alerts"] == []

    scans_only = _search(student, "password", type="scans").json()
    assert scans_only["scans"] == everything["scans"]
    assert scans_only["lessons"] == [] and scans_only["alerts"] == []

    alerts_only = _search(student, "password", type="alerts").json()
    assert alerts_only["alerts"] == everything["alerts"]
    assert alerts_only["lessons"] == [] and alerts_only["scans"] == []
    assert alerts_only["total"] == 0


def test_search_is_english_only_for_lessons(student):
    """D-024: historical Hindi lesson rows remain in the database but are no
    longer surfaced by search; scans and alerts are unaffected."""
    devanagari = _search(student, "पासवर्ड").json()
    assert devanagari["lessons"] == []  # no English lesson contains Devanagari
    assert devanagari["scans"] == []
    assert devanagari["alerts"] == []

    # Latin-script terms such as "OTP" match the English lesson, the student's
    # own matching scan and the published OTP alert — but never the Hindi
    # lesson, even though its content also contains "OTP".
    otp = _search(student, "OTP").json()
    otp_slugs = {lesson["slug"] for lesson in otp["lessons"]}
    assert "password-safety-en" in otp_slugs
    assert "password-safety-hi" not in otp_slugs
    assert all(lesson["language"] == "en" for lesson in otp["lessons"])
    assert len(otp["scans"]) == 1
    assert otp["scans"][0]["id"]
    assert [alert["title"] for alert in otp["alerts"]] == [
        "OTP phishing impersonating bank support"
    ]


def test_search_normalizes_whitespace_and_is_case_insensitive(student):
    lower = _search(student, "password").json()
    upper = _search(student, "  PASSWORD  ").json()
    spaced = _search(student, "fake   scholarship").json()

    assert upper["query"] == "PASSWORD"
    assert [lesson["slug"] for lesson in upper["lessons"]] == [
        lesson["slug"] for lesson in lower["lessons"]
    ]
    assert [scan["id"] for scan in upper["scans"]] == [
        scan["id"] for scan in lower["scans"]
    ]
    assert spaced["query"] == "fake scholarship"
    assert any(alert["title"] == "Fake scholarship payment requests" for alert in spaced["alerts"])


def test_search_only_returns_published_unexpired_alerts(student, app):
    response = _search(student, "scholarship")
    assert response.status_code == 200
    alerts = response.json()["alerts"]
    assert any(alert["title"] == "Fake scholarship payment requests" for alert in alerts)
    for alert in alerts:
        assert set(alert) == ALERT_KEYS
        assert alert["published_at"].endswith("Z")
        assert alert["severity"] in {"low", "medium", "high", "critical"}

    now = utcnow()
    with app.state.db.session() as db:
        for index, (title, published_at, expires_at) in enumerate(
            [
                ("zqx future advisory", now + timedelta(days=1), None),
                ("zqx expired advisory", now - timedelta(days=10), now - timedelta(days=1)),
                ("zqx live advisory", now - timedelta(days=1), now + timedelta(days=10)),
            ]
        ):
            report = CommunityReport(
                alias=f"test-alias-{index}",
                category="other",
                content_redacted="Synthetic report inserted by a test.",
                content_hash=f"test-hash-zqx-{index}",
                status=ReportStatus.approved,
            )
            db.add(report)
            db.flush()
            db.add(
                CommunityAlert(
                    report_id=report.id,
                    title=title,
                    summary="Synthetic advisory used to test visibility rules.",
                    severity=Severity.medium,
                    published_at=published_at,
                    expires_at=expires_at,
                )
            )
        db.commit()

    visible = _search(student, "zqx").json()["alerts"]
    assert [alert["title"] for alert in visible] == ["zqx live advisory"]


def test_search_escapes_like_wildcards(student):
    # Without escaping, "%%" or "__" would match every lesson and scan.
    for wildcard_query in ("%%", "__", "%_", "%%%%", "__%__"):
        response = _search(student, wildcard_query)
        assert response.status_code == 200, wildcard_query
        body = response.json()
        assert body["lessons"] == []
        assert body["scans"] == []
        assert body["alerts"] == []
        assert body["total"] == 0

    # A literal underscore or percent only matches content that actually contains it.
    assert _search(student, "100%").json()["total"] == 0


def test_search_is_safe_against_sql_injection_style_input(student, app):
    payloads = [
        "' OR 1=1 --",
        "x'; DROP TABLE users; --",
        "%' OR '1'='1",
        "\" OR \"\"=\"",
        "1; SELECT * FROM users",
        "\\'; SELECT password_hash FROM users; --",
    ]
    for payload in payloads:
        response = _search(student, payload)
        assert response.status_code == 200, payload
        body = response.json()
        assert body["total"] == len(body["lessons"]) + len(body["scans"]) + len(body["alerts"])

    with app.state.db.session() as db:
        # Tables and seed rows are intact and no password material leaked.
        assert len(db.scalars(select(User)).all()) == 3
        assert db.scalar(select(User).where(User.email == "x@example.org")) is None
