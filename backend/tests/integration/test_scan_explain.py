"""Integration tests: POST /scans/{id}/explain (feature 25).

Provider HTTP is mocked (httpx.MockTransport injected via a patched
``build_explainer``); these tests verify the ENDPOINT contract â€” auth,
owner-only access, privacy gating, caching, honest failure statuses, and the
data-integrity guarantees (deterministic explanation, score, level and
confidence are never altered by AI). Live provider behaviour is intentionally
NOT verified here.
"""

import json

import httpx
import pytest
from sqlalchemy import select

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


def _mocked_explainer_factory(handler, calls, *, max_¶»§q«^