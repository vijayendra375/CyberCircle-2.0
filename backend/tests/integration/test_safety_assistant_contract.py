"""HTTP contract tests for the Safety Assistant endpoint (feature 40).

Regression net for two Step-2 integration defects:

1. ROUTER CONTRACT: the endpoint must return the documented 200
   ``{answer, topic, status, message}`` shape for ALL service statuses
   (ok | unavailable | error). Mapping unavailable/error to 503 error
   envelopes discarded the deterministic guidance and broke the agreed
   schema the frontend integrates against.
2. PROVIDER PATH: the service must call an assistant-specific provider
   client (``answer_question`` over the redacted dict context). The
   feature-25 ``GroqExplainer.explain`` is typed for scan-findings
   contexts and does not fit the assistant's redacted dict context,
   making the "ok" path unreachable without the separate client.

All provider interaction here is faked at the module boundary; no real
provider call is made (no key is configured in this repository).
"""

from app.services.ai.groq import AiExplanationFailed, AiExplanationOk

from conftest import API


class FakeExplainer:
    """Records the context it receives; returns a canned outcome."""

    def __init__(self, outcome):
        self._outcome = outcome
        self.is_configured = True
        self.calls: list[dict] = []

    def answer_question(self, context):
        self.calls.append(context)
        return self._outcome


def ask(api, question="How do I keep my account safe?", topic="account_security", **kwargs):
    return api.post(
        f"{API}/safety-assistant/ask",
        json={"question": question, "topic": topic},
        **kwargs,
    )


# --------------------------------------------------------------------------- #
# Authentication / CSRF (unchanged controls)
# --------------------------------------------------------------------------- #

def test_unauthenticated_request_is_rejected(anon):
    response = anon.post(f"{API}/safety-assistant/ask", json={"question": "x"}, csrf=False)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "auth.required"


def test_missing_csrf_is_rejected(student):
    response = ask(student, csrf=False)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "csrf.invalid"


def test_invalid_csrf_is_rejected(student):
    response = student.post(
        f"{API}/safety-assistant/ask",
        json={"question": "x", "topic": None},
        headers={"X-CSRF-Token": "not-the-real-token"},
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "csrf.invalid"


# --------------------------------------------------------------------------- #
# Documented 200 contract for every status
# --------------------------------------------------------------------------- #

def test_unavailable_without_provider_is_200_with_guidance(student):
    """No Groq key configured (test settings): honest unavailable state
    carrying the deterministic guidance in `answer` — never discarded."""
    response = ask(student)
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "unavailable"
    assert body["topic"] == "account_security"
    assert body["answer"], "deterministic guidance must be returned"
    assert "trusted adult" in body["answer"].lower()
    assert body["message"]


def test_ok_path_renders_provider_answer(student, monkeypatch):
    fake = FakeExplainer(AiExplanationOk(text="Pause and check with a trusted adult."))
    monkeypatch.setattr(
        "app.api.v1.safety_assistant._get_explainer", lambda request: fake
    )
    response = ask(student, question="Is it safe to share my school name?")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["answer"].startswith("Pause and check with a trusted adult.")
    # The service appends the trusted-adult note to ok answers.
    assert "trusted adult" in body["answer"].lower()
    assert len(fake.calls) == 1


def test_provider_failure_is_200_error_with_fallback_guidance(student, monkeypatch):
    fake = FakeExplainer(AiExplanationFailed(status="failed", message="http_500"))
    monkeypatch.setattr(
        "app.api.v1.safety_assistant._get_explainer", lambda request: fake
    )
    response = ask(student)
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "error"
    assert body["answer"], "fallback guidance must be returned on provider failure"
    assert "trusted adult" in body["answer"].lower()
    assert body["message"]


def test_unknown_topic_is_normalised_to_null(student):
    response = ask(student, question="Is this safe?", topic="banana")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "unavailable"
    assert body["topic"] is None


# --------------------------------------------------------------------------- #
# Validation: safe rejection, no input echo
# --------------------------------------------------------------------------- #

def test_empty_question_is_422(student):
    response = ask(student, question="")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation.failed"


def test_oversized_question_is_422_without_echoing_input(student):
    canary = "oversize-canary-99"
    response = ask(student, question=canary + "x" * 1000)
    assert response.status_code == 422
    assert canary not in response.text


def test_schema_valid_long_question_is_accepted(student):
    """Step-2 fix regression: the contract allows 1-1000 characters, so a
    700-char question must NOT be rejected as 'too long' by the service
    (the provider context is truncated to 500 chars inside the context
    builder — that is an internal input-minimisation detail)."""
    response = ask(student, question="z" * 700)
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "unavailable"
    assert body["answer"], "guidance must still be returned"


def test_extra_fields_are_rejected(student):
    response = student.post(
        f"{API}/safety-assistant/ask",
        json={"question": "x", "topic": None, "evil": True},
    )
    assert response.status_code == 422


# --------------------------------------------------------------------------- #
# Privacy boundary + quota + isolation
# --------------------------------------------------------------------------- #

def test_provider_receives_only_redacted_context(student, monkeypatch):
    fake = FakeExplainer(AiExplanationOk(text="Guidance."))
    monkeypatch.setattr(
        "app.api.v1.safety_assistant._get_explainer", lambda request: fake
    )
    ask(
        student,
        question=(
            "My password is hunter2 and my email is user@example.org, "
            "see https://canary-link.invalid/x"
        ),
        topic=None,
    )
    context = fake.calls[0]
    rendered = str(context)
    assert "hunter2" not in rendered
    assert "user@example.org" not in rendered
    assert "canary-link.invalid" not in rendered
    assert "[CREDENTIAL]" in context["question"]
    assert "[EMAIL]" in context["question"]
    assert "[LINK]" in context["question"]
    assert context["source"] == "safety_assistant"


def test_daily_quota_enforced_without_reaching_provider(student, app, monkeypatch):
    from app.ai.reliability import reset_guards_for_tests

    reset_guards_for_tests()
    try:
        fake = FakeExplainer(AiExplanationOk(text="Guidance."))
        monkeypatch.setattr(
            "app.api.v1.safety_assistant._get_explainer", lambda request: fake
        )
        monkeypatch.setattr(app.state.settings, "ai_daily_request_limit", 1)

        first = ask(student, question="First question.")
        assert first.json()["status"] == "ok"

        second = ask(student, question="Second question.")
        assert second.status_code == 200
        body = second.json()
        assert body["status"] == "error"
        assert "limit" in body["message"].lower()
        # The quota check happens BEFORE the provider call — no bypass.
        assert len(fake.calls) == 1
    finally:
        reset_guards_for_tests()


def test_no_cross_user_data_leakage(student, parent):
    response = ask(parent, question="What is privacy?", topic="privacy")
    assert response.status_code == 200
    assert "student@demo.cybercircle.example" not in response.text