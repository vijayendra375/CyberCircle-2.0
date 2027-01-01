"""Unit tests for the Safety Assistant provider client (feature 40).

All HTTP is mocked via ``httpx.MockTransport`` â€” these tests verify the
client's contract (configuration gate, request shape, strict response
validation, bounded retries, honest failure statuses). They deliberately
do NOT claim to verify live provider behaviour; a real provider call
requires an operator-configured key and is out of scope here (Step 3/4).

Regression context: the feature-25 ``GroqExplainer.explain`` is typed for
scan-findings contexts (``AiExplanationContext``) and does not fit the
assistant's dict context. These tests exercise the assistant-specific
client that replaces that call.
"""

import json

import httpx

from app.services.ai.assistant import (
    MAX_ASSISTANT_ANSWER_CHARS,
    AssistantExplainer,
    build_assistant_explainer,
)
from app.services.ai.groq import AiExplanationFailed, AiExplanationOk

BASE_URL = "https://provider.invalid/v1"


def chat_envelope(content) -> httpx.Response:
    """A chat-completions envelope whose message content is `content`."""
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


def good_answer_payload(**overrides) -> str:
    payload = {"answer": "Never share your OTP with anyone. Talk to a trusted adult."}
    payload.update(overrides)
    return json.dumps(payload)


def make_explainer(handler, *, api_key="test-key", model="test-model", max_retries=2):
    calls: list[httpx.Request] = []

    def counting_hand¶»§q«^