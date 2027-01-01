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
        f"{API}/safety-assistant¶»§q«^