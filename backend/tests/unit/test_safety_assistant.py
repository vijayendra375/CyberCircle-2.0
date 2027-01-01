"""Integration tests: Safety Assistant (feature 40).

Tests the safety-assistant API contract: privacy, schema validation, rate
limits, provider-unavailable behaviour, and input minimisation.

No raw user content (messages, URLs, snippets, domains, passwords, PII) is
sent to the AI provider â€” this is verified by checking the context passed to
the explainer.
"""

from unittest import mock

from app.services.ai.groq import AiExplanationFailed, AiExplanationOk
from app.services.safety_assistant.service import SafetyAssistant
from app.services.safety_assistant.topics import TOPICS, validate_topic
from app.services.safety_assistant.utils import build_redacted_context
from conftest import API, STUDENT_EMAIL, STUDENT_PASSWORD

# --------------------------------------------------------------------------- #
# Topic validation
# --------------------------------------------------------------------------- #


def test_validate_topic_known_topics():
    for topic in sorted(TOPICS):
        assert validate_topic(topic) == topic


def test_validate_topic_case_insensitive():
    assert validate_topic("Suspicious_Links") == "suspicious_links"
    assert validate_topic("  Privacy  ") == "privacy"


def test_validate_topic_unknown():
    assert validate_topic("nonsense") is None
    assert validate_topic("") is None
    assert validate_topic(None) is None


# --------------------------------------------------------------------------- #
# Redacted context building (input minimisation)
# ------¶»§q«^