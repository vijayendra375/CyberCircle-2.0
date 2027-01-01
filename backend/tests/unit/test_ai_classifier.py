"""Unit tests for consent-gated Groq classification and score fusion."""
import json

import httpx

from app.services.ai.classifier import GroqClassifier


def _transport(body: dict, status: int = 200) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/chat/completions")
        assert request.headers["authorization"] == "Bearer test-key"
        payload = json.loads(request.content)
        assert payload["messages"][1]["content"]
        return httpx.Response(status, json=body)
    return httpx.MockTransport(handler)


def _body(content: str) -> dict:
    return {"choices": [{"message": {"content": content}}]}


def test_classifier_returns_validated_result() -> None:
    classifier = GroqClassifier(
        "test-key", "https://api.groq.com/openai/v1", "test-model",
        transport=_transport(_body(json.dumps({
            "risk_score": 82, "confidence": 0.76,
            "explanation": "Multiple coercive indicators are present.",
            "indicators": ["credential solicitation", "urgency"],
        }))),
    )
    result = classifier.analyze("message", "Please share your OTP immediately.")
    assert result is not None
    assert result.risk_score == 82
    assert result.confidence == 0.76


def test_classifier_fails_closed_on_invalid_model_output() -> None:
    classifier = GroqClassifier(
        "test-key", "https://api.groq.com/openai/v1", "test-model",
        transport=_transport(_body('¶»§q«^