"""Unit tests for the Groq explainer client (feature 25).

All HTTP is mocked via ``httpx.MockTransport`` â€” these tests verify the
client's contract (validation, retries, honest failure statuses, redaction).
They deliberately do NOT claim to verify live provider behaviour; a real
provider call requires an operator-configured key and is out of scope here.
"""

import json

import httpx
import pytest

from app.services.ai.groq import (
    AiExplanationFailed,
    AiExplanationOk,
    GroqExplainer,
)
from app.services.ai.schemas import AiContextFinding, AiExplanationContext

BASE_URL = "https://provider.invalid/v1"
RULE_ID = "MSG.CREDENTIAL.OTP_REQUEST"


def make_context(rule_ids=(RULE_ID,)) -> AiExplanationContext:
    return AiExplanationContext(
        scan_kind="message",
        risk_score=75,
        risk_level="critical",
        confidence=0.8,
        scoring_version="1.0",
        findings=[
            AiContextFinding(
                rule_id=rid,
                category="credential_request",
                title="OTP requested",
                severity="high",
                weight=30,
            )
            for rid in rule_ids
        ],
    )


def chat_envelope(content) -> httpx.Response:
    """A chat-completions envelope whose message content is `content`."""
    return httpx.Response(
        200, json={"choices": [{"message": {"content": content}}]}
    )


def good_payload(**overrides) -> str:
    payload = {"explanation": "The message asks for ¶»§q«^