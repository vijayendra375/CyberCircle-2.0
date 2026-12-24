"""Integration tests: read-only scan detail with ownership isolation."""

from conftest import API


def _scan_ids(student) -> list[int]:
    return [item["id"] for item in student.get(f"{API}/activity").json()["items"]]


def test_scan_detail_requires_authentication(anon):
    response = anon.get(f"{API}/scans/1")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "auth.required"


def test_scan_detail_returns_full_message_scan_for_owner(student):
    scan_ids = _scan_ids(student)
    assert len(scan_ids) == 6

    details = []
    for scan_id in scan_ids:
        response = student.get(f"{API}/scans/{scan_id}")
        assert response.status_code == 200
        details.append(response.json())

    kinds = {detail["kind"] for detail in details}
    assert kinds == {"message", "url"}

    for detail in details:
        # "recommendations" was added additively in Phase 2 (feature 26).
        assert set(detail) == {
            "id",
            "kind",
            "status",
            "created_at",
            "message_scan",
            "url_scan",
            "findings",
            "evidences",
            "assessment",
            "recommendations",
        }
        assert isinstance(detail["recommendations"], list)
        assert all(rec["text"] for rec in detail["recommendations"])
        assert detail["status"] == "completed"
        assert detail["created_at"].endswith("Z")
        assert detail["assessment"] is not None
        assert 0 <= detail["assessment"]["risk_score"] <= 100
        assert detail["assessment"]["explanation_source"] == "deterministic"
        assert detail["assessment"]["ai_status"] == "not_requested"
        assert detail["assessment"]["scoring_version"] == "1.0"
        if detail["kind"] == "message":
            assert detail["message_scan"] is not None
            assert detail["url_scan"] is None
            assert detail["message_scan"]["content"]
            assert detail["message_scan"]["char_count"] == len(
                detail["message_scan"]["content"]
            )
        else:
            assert detail["url_scan"] is not None
            assert detail["message_scan"] is None
            assert detail["url_scan"]["url_raw"].startswith("https://")
            assert detail["url_scan"]["domain"]
        for finding in detail["findings"]:
            assert finding["rule_id"]
            assert finding["severity"] in {"low", "medium", "high", "critical"}
            assert finding["weight"] >= 0
        for evidence in detail["evidences"]:
            assert evidence["evidence_class"]
            assert evidence["id"]

    # The credential-phishing seed scan carries the full text and explanation.
    phishing = next(
        detail
        for detail in details
        if detail["message_scan"] and "password" in detail["message_scan"]["content"]
    )
    assert phishing["assessment"]["risk_level"] == "high"
    assert phishing["assessment"]["risk_score"] == 70
    assert any(f["rule_id"] == "MSG.CREDENTIAL.PASSWORD" for f in phishing["findings"])
    assert "IT" in phishing["assessment"]["explanation_text"]

    # The ambiguous seed scan records contradicting evidence and a lower confidence.
    ambiguous = next(d for d in details if d["assessment"]["risk_score"] == 26)
    assert ambiguous["assessment"]["risk_level"] == "medium"
    assert ambiguous["assessment"]["confidence"] == 0.42
    assert any(
        evidence["evidence_class"] == "contradictory_evidence"
        for evidence in ambiguous["evidences"]
    )
    assert ambiguous["assessment"]["confidence_factors"] is not None

    # A URL scan records mixed-script/homograph details where relevant.
    homograph = next(
        detail
        for detail in details
        if detail["url_scan"] and not detail["url_scan"]["domain"].isascii()
    )
    assert homograph["url_scan"]["is_punycode"] is True
    assert homograph["url_scan"]["domain_punycode"].startswith("xn--")
    assert homograph["assessment"]["risk_level"] == "critical"


def test_scan_detail_hides_other_users_scans_as_not_found(student, parent, moderator):
    scan_id = _scan_ids(student)[0]

    for other in (parent, moderator):
        response = other.get(f"{API}/scans/{scan_id}")
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "not_found"

    # Identical response whether the scan exists or not: no existence oracle.
    missing = parent.get(f"{API}/scans/999999")
    hidden = parent.get(f"{API}/scans/{scan_id}")
    assert missing.status_code == hidden.status_code == 404
    assert missing.json()["error"]["message"] == hidden.json()["error"]["message"]


def test_scan_detail_invalid_id_is_rejected(student):
    response = student.get(f"{API}/scans/not-a-number")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation.failed"
    assert response.json()["error"]["details"][0]["field"] == "scan_id"

    response = student.get(f"{API}/scans/999999")
    assert response.status_code == 404
