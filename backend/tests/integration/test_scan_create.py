"""Integration tests: scan creation (features 6, 14) and comparison (13, 20).

Covers authentication, CSRF, server-side validation (including the
whitespace-only gap that Pydantic min_length cannot catch), persistence,
ownership isolation, and the compare endpoints (which never persist).
"""

import pytest

from conftest import API

SUSPICIOUS_MESSAGE = "Send me your OTP to verify your account."
SUSPICIOUS_URL = "https://paypa1.com/secure-login"
CLEAN_MESSAGE = "Hey! Are we still meeting for lunch at 1pm tomorrow?"


def _create_message(client, text=SUSPICIOUS_MESSAGE, language="en", **kwargs):
    return client.post(f"{API}/scans/message", json={"text": text, "language": language}, **kwargs)


def _create_url(client, url=SUSPICIOUS_URL, **kwargs):
    return client.post(f"{API}/scans/url", json={"url": url}, **kwargs)


# --------------------------------------------------------------------------- #
# Authentication and CSRF
# --------------------------------------------------------------------------- #

def test_scan_creation_requires_authentication(anon):
    assert _create_message(anon).status_code == 401
    assert _create_url(anon).status_code == 401
    response = anon.post(f"{API}/scans/compare/messages", json={"a": "x y", "b": "z w"})
    assert response.status_code == 401


def test_scan_creation_requires_csrf(student):
    response = _create_message(student, csrf=False)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "csrf.invalid"


# --------------------------------------------------------------------------- #
# Server-side validation
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize(
    "payload",
    [
        {"text": ""},
        {"text": "   "},          # whitespace-only: Pydantic passes, engine rejects
        {"text": "\n\t "},
        {"text": "ok", "language": "fr"},
        {"text": "ok", "extra_field": 1},
    ],
)
def test_message_validation_rejects_bad_input(student, payload):
    response = student.post(f"{API}/scans/message", json=payload)
    assert response.status_code == 422, payload
    body = response.json()["error"]
    assert body["code"] == "validation.failed"
    assert body["request_id"]


def test_message_length_cap(student):
    response = student.post(f"{API}/scans/message", json={"text": "a" * 10_001})
    assert response.status_code == 422


def test_url_validation_rejects_bad_input(student):
    for payload in ({"url": ""}, {"url": "   "}, {"url": "h" * 2049}):
        response = student.post(f"{API}/scans/url", json=payload)
        assert response.status_code == 422, payload
        assert response.json()["error"]["code"] == "validation.failed"


def test_whitespace_only_message_returns_field_detail(student):
    response = student.post(f"{API}/scans/message", json={"text": "   ", "language": "en"})
    assert response.status_code == 422
    details = response.json()["error"]["details"]
    assert any(detail["field"] == "text" for detail in details)


# --------------------------------------------------------------------------- #
# Message scan happy path + persistence
# --------------------------------------------------------------------------- #

def test_message_scan_persists_findings_and_assessment(student):
    response = _create_message(student)
    assert response.status_code == 201
    body = response.json()
    assert body["kind"] == "message"
    assert body["risk_score"] >= 25
    assert body["risk_level"] in {"medium", "high", "critical"}
    assert 0 < body["confidence"] <= 0.95

    scan_id = body["scan_id"]
    detail = student.get(f"{API}/scans/{scan_id}").json()
    assert detail["message_scan"]["content"] == SUSPICIOUS_MESSAGE
    assert detail["message_scan"]["language"] == "en"
    assert detail["url_scan"] is None
    assert detail["findings"], "suspicious message must produce findings"
    assert detail["evidences"]
    for finding in detail["findings"]:
        assert finding["rule_id"].startswith("MSG.")
    assessment = detail["assessment"]
    assert assessment["explanation_source"] == "deterministic"
    assert assessment["ai_status"] == "not_requested"
    # A fresh scan has no AI wording; the column exists and is null (D-026).
    assert assessment["ai_explanation_text"] is None
    assert assessment["scoring_version"] == "1.0"
    assert assessment["score_breakdown"]
    assert assessment["risk_score"] == min(
        sum(assessment["score_breakdown"].values()), 100
    )


def test_message_scan_appears_in_activity(student):
    before = student.get(f"{API}/activity").json()
    before_ids = {item["id"] for item in before["items"]}

    response = _create_message(student, CLEAN_MESSAGE)
    assert response.status_code == 201
    scan_id = response.json()["scan_id"]

    after = student.get(f"{API}/activity", params={"limit": 50}).json()
    after_ids = {item["id"] for item in after["items"]}
    assert scan_id in after_ids
    assert scan_id not in before_ids
    item = next(i for i in after["items"] if i["id"] == scan_id)
    assert item["kind"] == "message"
    assert item["excerpt"] == CLEAN_MESSAGE[:60] or CLEAN_MESSAGE.startswith(item["excerpt"])


def test_hindi_scan_request_is_rejected_english_only(student):
    """D-024: the product is English-only — a non-English language request
    is rejected with the standard validation envelope (field-level detail)."""
    response = student.post(
        f"{API}/scans/message",
        json={"text": "अपना पासवर्ड और ओटीपी भेजें।", "language": "hi"},
    )
    assert response.status_code == 422
    body = response.json()["error"]
    assert body["code"] == "validation.failed"
    assert any(detail["field"] == "language" for detail in body["details"])
    # Nothing was persisted.
    assert len(student.get(f"{API}/activity", params={"limit": 50}).json()["items"]) == 6


def test_obfuscated_message_scan_is_analyzed_and_persisted(student):
    """Feature 12 end-to-end: leet substitution is normalized for detection,
    the technique itself is reported, and original text is preserved."""
    text = "V3rify y0ur acc0unt and s3nd y0ur 0TP immediately."
    response = student.post(f"{API}/scans/message", json={"text": text})
    assert response.status_code == 201
    assert response.json()["risk_score"] >= 25

    detail = student.get(f"{API}/scans/{response.json()['scan_id']}").json()
    assert detail["message_scan"]["content"] == text  # original preserved verbatim
    rule_ids = {f["rule_id"] for f in detail["findings"]}
    assert "MSG.OBFUSCATION.CHAR_SUBSTITUTION" in rule_ids
    assert "MSG.CREDENTIAL.OTP_REQUEST" in rule_ids or "MSG.CREDENTIAL.VERIFY_CREDENTIALS" in rule_ids
    # Evidence snippets reference the original (obfuscated) text.
    snippets = " ".join(ev["snippet"] or "" for ev in detail["evidences"])
    assert "V3rify" in snippets or "0TP" in snippets


def test_security_warning_scan_is_disclosed_not_scored(student):
    """Feature 9 end-to-end: a legitimate security warning mentioning OTP /
    password is persisted as info-severity contradictory evidence with zero
    weight, and scores low."""
    text = ("Security advisory: our bank will never ask for your OTP or "
            "password. Beware of phishing messages.")
    response = student.post(f"{API}/scans/message", json={"text": text})
    assert response.status_code == 201
    assert response.json()["risk_score"] == 0
    assert response.json()["risk_level"] == "low"

    detail = student.get(f"{API}/scans/{response.json()['scan_id']}").json()
    credential = [f for f in detail["findings"] if f["category"] == "credential_request"]
    assert credential
    for finding in credential:
        assert finding["severity"] == "info"
        assert finding["weight"] == 0
    classes = {ev["evidence_class"] for ev in detail["evidences"]}
    assert "contradictory_evidence" in classes


def test_clean_message_scores_low(student):
    response = _create_message(student, CLEAN_MESSAGE)
    assert response.status_code == 201
    assert response.json()["risk_score"] == 0
    assert response.json()["risk_level"] == "low"


# --------------------------------------------------------------------------- #
# URL scan happy path + persistence + string-only safety
# --------------------------------------------------------------------------- #

def test_url_scan_persists_raw_and_normalized(student):
    response = _create_url(student)
    assert response.status_code == 201
    body = response.json()
    assert body["kind"] == "url"
    assert body["risk_score"] >= 25

    detail = student.get(f"{API}/scans/{body['scan_id']}").json()
    url_scan = detail["url_scan"]
    assert url_scan["url_raw"] == SUSPICIOUS_URL  # original preserved for display
    assert url_scan["domain"] == "paypa1.com"
    assert url_scan["url_normalized"].startswith("https://paypa1.com/")
    rule_ids = {f["rule_id"] for f in detail["findings"]}
    assert "URL.LOOKALIKE.EDIT_DISTANCE_1" in rule_ids
    assert detail["url_scan"] is not None and detail["message_scan"] is None


def test_url_scan_stores_string_without_fetching(student):
    """The submitted URL is stored and analyzed as a string; nothing is fetched."""
    response = _create_url(student, "https://example.invalid/never-fetched")
    assert response.status_code == 201
    detail = student.get(f"{API}/scans/{response.json()['scan_id']}").json()
    assert detail["url_scan"]["url_raw"] == "https://example.invalid/never-fetched"
    # The engine module surface stays I/O-free (also asserted at unit level).
    import app.services.detection.url as url_module

    assert not hasattr(url_module, "httpx")
    assert not hasattr(url_module, "urlopen")


def test_url_scan_with_javascript_scheme_is_flagged_not_executed(student):
    """Non-http schemes are analyzed (string) and flagged, not executed."""
    response = student.post(f"{API}/scans/url", json={"url": "javascript:alert(1)"})
    assert response.status_code == 201
    detail = student.get(f"{API}/scans/{response.json()['scan_id']}").json()
    rule_ids = {f["rule_id"] for f in detail["findings"]}
    assert "URL.STRUCTURE.NON_STANDARD_SCHEME" in rule_ids


# --------------------------------------------------------------------------- #
# Ownership isolation
# --------------------------------------------------------------------------- #

def test_new_scans_are_isolated_between_users(student, parent):
    scan_id = _create_message(student).json()["scan_id"]
    assert student.get(f"{API}/scans/{scan_id}").status_code == 200
    assert parent.get(f"{API}/scans/{scan_id}").status_code == 404

    url_scan_id = _create_url(student).json()["scan_id"]
    assert parent.get(f"{API}/scans/{url_scan_id}").status_code == 404


# --------------------------------------------------------------------------- #
# Comparison endpoints (never persist)
# --------------------------------------------------------------------------- #

def test_compare_messages_shared_and_differing_indicators(student):
    response = student.post(
        f"{API}/scans/compare/messages",
        json={
            "a": "Send me your OTP to verify your account.",
            "b": "Congratulations! You are selected to collect your reward before the deadline.",
            "language": "en",
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["a"]["kind"] == "message"
    assert body["b"]["kind"] == "message"
    assert body["a"]["content"] == "Send me your OTP to verify your account."
    assert body["a"]["risk_score"] >= 25
    assert body["b"]["risk_score"] >= 25
    assert 0 < body["a"]["confidence"] <= 0.95
    # Side A is a credential archetype, side B a context archetype: the
    # indicator sets differ and share nothing.
    comparison = body["comparison"]
    only_a_rules = {i["rule_id"] for i in comparison["only_in_a"]}
    only_b_rules = {i["rule_id"] for i in comparison["only_in_b"]}
    assert any(r.startswith("MSG.CREDENTIAL") for r in only_a_rules)
    assert any(r.startswith("MSG.CONTEXT") for r in only_b_rules)
    assert comparison["shared_indicators"] == []
    assert comparison["score_a"] == body["a"]["risk_score"]
    assert comparison["score_b"] == body["b"]["risk_score"]
    # Evidence snippets travel with each side.
    assert body["a"]["evidences"]
    assert all(ev["evidence_class"] for ev in body["a"]["evidences"])


def test_compare_messages_identical_texts_all_shared(student):
    text = "Act now to claim your prize within 24 hours."
    response = student.post(
        f"{API}/scans/compare/messages", json={"a": text, "b": text, "language": "en"}
    )
    assert response.status_code == 200
    comparison = response.json()["comparison"]
    assert comparison["only_in_a"] == []
    assert comparison["only_in_b"] == []
    assert comparison["shared_indicators"]
    assert comparison["score_a"] == comparison["score_b"]


def test_compare_messages_validation(student):
    assert student.post(
        f"{API}/scans/compare/messages", json={"a": "", "b": "x"}
    ).status_code == 422
    assert student.post(
        f"{API}/scans/compare/messages", json={"a": "  ", "b": "x"}
    ).status_code == 422
    assert student.post(
        f"{API}/scans/compare/messages", json={"a": "x", "b": "y", "language": "de"}
    ).status_code == 422
    assert student.post(
        f"{API}/scans/compare/messages", json={"a": "x" * 10_001, "b": "y"}
    ).status_code == 422


def test_compare_messages_does_not_persist(student):
    before = student.get(f"{API}/activity", params={"limit": 50}).json()["items"]
    student.post(
        f"{API}/scans/compare/messages",
        json={"a": SUSPICIOUS_MESSAGE, "b": CLEAN_MESSAGE, "language": "en"},
    )
    after = student.get(f"{API}/activity", params={"limit": 50}).json()["items"]
    assert len(before) == len(after)


def test_compare_urls(student):
    response = student.post(
        f"{API}/scans/compare/urls",
        json={"a": "https://paypa1.com/", "b": "https://www.google.com/"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["a"]["domain"] == "paypa1.com"
    assert body["b"]["domain"] == "www.google.com"
    assert body["a"]["risk_score"] >= 25
    assert body["b"]["risk_score"] == 0
    rule_ids_a = {i["rule_id"] for i in body["comparison"]["only_in_a"]}
    assert "URL.LOOKALIKE.EDIT_DISTANCE_1" in rule_ids_a
    assert body["comparison"]["only_in_b"] == []


def test_compare_urls_validation(student):
    assert student.post(
        f"{API}/scans/compare/urls", json={"a": "", "b": "https://x.example/"}
    ).status_code == 422
    assert student.post(
        f"{API}/scans/compare/urls", json={"a": "h" * 2049, "b": "https://x.example/"}
    ).status_code == 422


def test_compare_requires_csrf(student):
    response = student.post(
        f"{API}/scans/compare/urls",
        json={"a": "https://a.example/", "b": "https://b.example/"},
        csrf=False,
    )
    assert response.status_code == 403


# --------------------------------------------------------------------------- #
# Rate limiting still applies to the new scan routes
# --------------------------------------------------------------------------- #

def test_hostile_strings_are_stored_and_returned_inert(student, caplog):
    """XSS/SQL-looking input is stored and returned as plain data (the API
    never renders HTML), and the message text never reaches the logs."""
    hostile = (
        "<script>alert('xss')</script>' OR 1=1; DROP TABLE users;-- "
        "Send me your OTP now"
    )
    response = _create_message(student, hostile)
    assert response.status_code == 201, response.text
    scan_id = response.json()["scan_id"]

    detail = student.get(f"{API}/scans/{scan_id}").json()
    # Exact round-trip: the string is data, character for character.
    assert detail["message_scan"]["content"] == hostile

    # Log capture must not contain any fragment of the submitted content.
    logs = caplog.text
    assert "alert(" not in logs
    assert "DROP TABLE" not in logs
    assert "OTP" not in logs


def test_scan_routes_use_the_scan_rate_limit_class(settings):
    """The scan route class covers /scans/message, /scans/url and compares."""
    from app.core.middleware import _route_class

    assert _route_class(f"{settings.api_prefix}/scans/message") == "scan"
    assert _route_class(f"{settings.api_prefix}/scans/url") == "scan"
    assert _route_class(f"{settings.api_prefix}/scans/compare/messages") == "scan"
    assert _route_class(f"{settings.api_prefix}/scans/compare/urls") == "scan"
    # The existing detail route keeps its class too.
    assert _route_class(f"{settings.api_prefix}/scans/7") == "scan"