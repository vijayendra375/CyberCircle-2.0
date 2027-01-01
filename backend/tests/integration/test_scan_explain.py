"""Integration tests: POST /scans/{id}/explain (feature 25).

Provider HTTP is mocked (httpx.MockTransport injected via a patched
``build_explainer``); these tests verify the ENDPOINT contract — auth,
owner-only access, privacy gating, caching, honest failure statuses, and the
data-integrity guarantees (deterministic explanation, score, level and
confidence are never altered by AI). Live provider behaviour is intentionally
NOT verified here.
"""

import json

from sqlalchemy import select
import httpx
import pytest

from app.models.scan import Finding
from app.models.user import AuditLog, PrivacySettings
from app.services.ai.groq import GroqExplainer

from conftest import API

SUSPICIOUS = "Send me your OTP and password immediately to verify your account."
CLEAN = "Hey! Are we still meeting for lunch at 1pm tomorrow?"
AI_TEXT = "This message pressures you to share one-time codes and passwords."


@pytest.fixture(autouse=True)
def _fresh_reliability_guards():
    """The breaker/caps are process-lifetime singletons (H2); reset them so
    tests cannot leak guard state into each other."""
    from app.ai.reliability import reset_guards_for_tests

    reset_guards_for_tests()
    yield
    reset_guards_for_tests()


def _create_message(student, text=SUSPICIOUS):
    response = student.post(f"{API}/scans/message", json={"text": text})
    assert response.status_code == 201, response.text
    return response.json()["scan_id"]


def _mocked_explainer_factory(handler, calls, *, max_retries=0):
    """A build_explainer stand-in producing a MockTransport-backed client."""

    def factory(**kwargs):
        def counting(request):
            calls.append(request)
            return handler(request)

        return GroqExplainer(
            api_key=kwargs.get("api_key") or "test-key",
            base_url=kwargs.get("base_url", "https://provider.invalid/v1"),
            model=kwargs.get("model") or "test-model",
            timeout_s=1.0,
            max_retries=max_retries,
            transport=httpx.MockTransport(counting),
            sleep=lambda _seconds: None,
        )

    return factory


def _success_handler(rule_id: str):
    def handler(request):
        content = json.dumps({"explanation": AI_TEXT, "cited_rule_ids": [rule_id]})
        return httpx.Response(
            200, json={"choices": [{"message": {"content": content}}]}
        )

    return handler


def _rule_id_for(app, scan_id):
    with app.state.db.session() as session:
        finding = session.scalar(
            select(Finding).where(Finding.scan_id == scan_id)
        )
        assert finding is not None
        return finding.rule_id


# --------------------------------------------------------------------------- #
# Authorization
# --------------------------------------------------------------------------- #

def test_explain_requires_authentication(anon):
    assert anon.post(f"{API}/scans/1/explain").status_code == 401


def test_explain_is_owner_only(student, parent):
    scan_id = _create_message(student)
    # 404 (never 403): no existence oracle, consistent with detail/graph.
    assert parent.post(f"{API}/scans/{scan_id}/explain").status_code == 404
    assert parent.post(f"{API}/scans/999999/explain").status_code == 404


# --------------------------------------------------------------------------- #
# Honest states without a provider call
# --------------------------------------------------------------------------- #

def test_explain_unconfigured_is_honest(student):
    """Default test settings have no Groq key: no call, honest status."""
    scan_id = _create_message(student)
    before = student.get(f"{API}/scans/{scan_id}").json()
    response = student.post(f"{API}/scans/{scan_id}/explain")
    assert response.status_code == 200
    body = response.json()
    assert body["ai_status"] == "unconfigured"
    assert body["ai_explanation"] is None
    # The deterministic explanation is always present and untouched.
    assert body["explanation"] == before["assessment"]["explanation_text"]
    assert "deterministic" in body["message"].lower()


def test_explain_privacy_disabled_never_calls_provider(student, app, monkeypatch):
    scan_id = _create_message(student)
    calls: list = []
    monkeypatch.setattr(
        "app.api.v1.scans.build_explainer",
        _mocked_explainer_factory(_success_handler("UNUSED"), calls),
    )
    with app.state.db.session() as session:
        privacy = session.scalar(
            select(PrivacySettings).where(
                PrivacySettings.user_id == student.user["id"]
            )
        )
        assert privacy is not None
        privacy.ai_explanations_enabled = False
        session.commit()

    response = student.post(f"{API}/scans/{scan_id}/explain")
    assert response.status_code == 200
    body = response.json()
    assert body["ai_status"] == "not_requested"
    assert body["ai_explanation"] is None
    assert calls == []  # provider untouched while the toggle is off


# --------------------------------------------------------------------------- #
# Success, caching, and data integrity (mocked provider)
# --------------------------------------------------------------------------- #

def test_explain_success_persists_separately_and_preserves_the_record(
    student, app, monkeypatch
):
    scan_id = _create_message(student)
    rule_id = _rule_id_for(app, scan_id)
    before = student.get(f"{API}/scans/{scan_id}").json()["assessment"]
    calls: list = []
    monkeypatch.setattr(
        "app.api.v1.scans.build_explainer",
        _mocked_explainer_factory(_success_handler(rule_id), calls),
    )

    response = student.post(f"{API}/scans/{scan_id}/explain")
    assert response.status_code == 200
    body = response.json()
    assert body["ai_status"] == "succeeded"
    assert body["ai_explanation"] == AI_TEXT
    assert len(calls) == 1

    # Data integrity: the deterministic explanation, score, level and
    # confidence are byte-identical before and after the AI call.
    after = student.get(f"{API}/scans/{scan_id}").json()["assessment"]
    assert after["explanation_text"] == before["explanation_text"]
    assert after["risk_score"] == before["risk_score"]
    assert after["risk_level"] == before["risk_level"]
    assert after["confidence"] == before["confidence"]
    assert after["ai_explanation_text"] == AI_TEXT  # stored separately
    assert after["ai_status"] == "succeeded"

    # The AI wording is audit-logged without user content.
    with app.state.db.session() as session:
        entry = session.scalar(
            select(AuditLog)
            .where(AuditLog.action == "scan.explain")
            .order_by(AuditLog.id.desc())
        )
        assert entry is not None
        assert entry.outcome == "success"
        assert AI_TEXT not in json.dumps(entry.detail or {})


def test_explain_cached_response_skips_the_provider(student, app, monkeypatch):
    scan_id = _create_message(student)
    rule_id = _rule_id_for(app, scan_id)
    calls: list = []
    monkeypatch.setattr(
        "app.api.v1.scans.build_explainer",
        _mocked_explainer_factory(_success_handler(rule_id), calls),
    )
    first = student.post(f"{API}/scans/{scan_id}/explain").json()
    second = student.post(f"{API}/scans/{scan_id}/explain").json()
    assert first["ai_explanation"] == second["ai_explanation"] == AI_TEXT
    assert second["ai_status"] == "succeeded"
    assert len(calls) == 1  # quota-friendly cache: provider called once


# --------------------------------------------------------------------------- #
# Failure handling — deterministic text always stands
# --------------------------------------------------------------------------- #

def test_explain_provider_failure_falls_back_honestly(student, app, monkeypatch):
    scan_id = _create_message(student)
    before = student.get(f"{API}/scans/{scan_id}").json()["assessment"]
    calls: list = []
    monkeypatch.setattr(
        "app.api.v1.scans.build_explainer",
        _mocked_explainer_factory(
            lambda request: httpx.Response(503), calls, max_retries=0
        ),
    )
    response = student.post(f"{API}/scans/{scan_id}/explain")
    assert response.status_code == 200
    body = response.json()
    assert body["ai_status"] == "failed"
    assert body["ai_explanation"] is None  # never a fabricated fallback
    assert body["explanation"] == before["explanation_text"]

    after = student.get(f"{API}/scans/{scan_id}").json()["assessment"]
    assert after["ai_explanation_text"] is None  # nothing bogus persisted
    assert after["ai_status"] == "failed"
    # Scanning-related data is untouched.
    assert after["risk_score"] == before["risk_score"]


def test_explain_retries_then_succeeds_within_bound(student, app, monkeypatch):
    scan_id = _create_message(student)
    rule_id = _rule_id_for(app, scan_id)
    responses = [httpx.Response(500)]
    calls: list = []

    def handler(request):
        if responses:
            return responses.pop(0)
        return _success_handler(rule_id)(request)

    monkeypatch.setattr(
        "app.api.v1.scans.build_explainer",
        _mocked_explainer_factory(handler, calls, max_retries=1),
    )
    body = student.post(f"{API}/scans/{scan_id}/explain").json()
    assert body["ai_status"] == "succeeded"
    assert len(calls) == 2


def test_explain_invented_rule_ids_are_rejected_not_persisted(student, app, monkeypatch):
    scan_id = _create_message(student)

    def handler(request):
        content = json.dumps(
            {"explanation": AI_TEXT, "cited_rule_ids": ["MSG.FAKE.RULE"]}
        )
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    calls: list = []
    monkeypatch.setattr(
        "app.api.v1.scans.build_explainer",
        _mocked_explainer_factory(handler, calls),
    )
    body = student.post(f"{API}/scans/{scan_id}/explain").json()
    assert body["ai_status"] == "failed"
    assert body["ai_explanation"] is None
    after = student.get(f"{API}/scans/{scan_id}").json()["assessment"]
    assert after["ai_explanation_text"] is None


# --------------------------------------------------------------------------- #
# Reliability guards (H2): breaker + caps skip the provider honestly
# --------------------------------------------------------------------------- #

def test_explain_breaker_open_makes_no_provider_call(student, app, monkeypatch):
    from app.ai.reliability import CircuitBreaker

    scan_id = _create_message(student)
    rule_id = _rule_id_for(app, scan_id)
    calls: list = []
    monkeypatch.setattr(
        "app.api.v1.scans.build_explainer",
        _mocked_explainer_factory(_success_handler(rule_id), calls),
    )
    breaker = CircuitBreaker()
    for _ in range(3):
        breaker.record_failure()
    monkeypatch.setattr("app.ai.reliability.get_breaker", lambda: breaker)

    body = student.post(f"{API}/scans/{scan_id}/explain").json()
    assert body["ai_status"] == "failed"
    assert body["ai_explanation"] is None
    assert "circuit breaker" in body["message"].lower()
    assert calls == []  # provider untouched while open
    # Deterministic record intact.
    after = student.get(f"{API}/scans/{scan_id}").json()["assessment"]
    assert after["explanation_text"]


def test_explain_daily_cap_reached_falls_back(student, app, monkeypatch):
    from app.ai.reliability import RequestCaps

    scan_id = _create_message(student)
    rule_id = _rule_id_for(app, scan_id)
    calls: list = []
    monkeypatch.setattr(
        "app.api.v1.scans.build_explainer",
        _mocked_explainer_factory(_success_handler(rule_id), calls),
    )
    monkeypatch.setattr(
        "app.ai.reliability.get_caps",
        lambda **kwargs: RequestCaps(daily_limit=0, user_hourly_limit=0),
    )

    body = student.post(f"{API}/scans/{scan_id}/explain").json()
    assert body["ai_status"] == "failed"
    assert body["ai_explanation"] is None
    assert "limit" in body["message"].lower()
    assert calls == []


def test_explain_clean_scan_still_works(student, app, monkeypatch):
    """A zero-finding scan explains honestly (empty findings context)."""
    scan_id = _create_message(student, CLEAN)
    calls: list = []

    def handler(request):
        content = json.dumps(
            {
                "explanation": "No warning signs were detected in this message.",
                "cited_rule_ids": [],
            }
        )
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    monkeypatch.setattr(
        "app.api.v1.scans.build_explainer",
        _mocked_explainer_factory(handler, calls),
    )
    body = student.post(f"{API}/scans/{scan_id}/explain").json()
    assert body["ai_status"] == "succeeded"
    assert body["explanation"]  # deterministic explanation still present