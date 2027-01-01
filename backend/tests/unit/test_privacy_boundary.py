"""Privacy-boundary tests for Feature 40 safety assistant.

Verifies that synthetic canary data (emails, credentials, OTPs, raw URLs,
domains, phone numbers, PII) is redacted before reaching the AI provider.
No real user data is used â€” all inputs are fictional synthetic data.
"""

import json

import httpx

from app.services.ai.assistant import (
    AssistantExplainer,
    build_assistant_explainer,
)
from app.services.safety_assistant.utils import build_redacted_context

BASE_URL = "https://provider.invalid/v1"

REDACTED_CONTEXT = {
    "question": "Someone asked for my login code. Is that safe?",
    "topic": "account_security",
    "source": "safety_assistant",
}


def chat_envelope(content) -> httpx.Response:
    """A chat-completions envelope whose message content is `content`."""
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


def good_answer_payload(**overrides) -> str:
    payload = {"answer": "Never share your OTP with anyone."}
    payload.update(overrides)
    return json.dumps(payload)


def make_explainer(handler, *, api_key="test-key", model="test-model", max_retries=0):
    calls: list[httpx.Request] = []

    def counting_handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return handler(request)

    explainer = AssistantExplainer(
        api_key=api_key,
        base_url=BASE_URL,
        model=model,
        timeout_s=1.0,
        max_retries=max_retries,
        transport=http¶»§q«^