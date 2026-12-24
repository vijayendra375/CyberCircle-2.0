"""Validated topic categories for the safety assistant.

Topics guide the assistant's guidance without restricting the user's question.
Each topic maps to a short, safe fallback response used when the AI provider is
unavailable.
"""

from __future__ import annotations

from typing import Final

# Recognised topic keys. Keep this list small and stable.
TOPICS: Final[frozenset[str]] = frozenset(
    {
        "suspicious_messages",
        "suspicious_links",
        "account_security",
        "privacy",
        "cyberbullying",
        "safe_reporting",
        "general",
    }
)


def validate_topic(topic: str | None) -> str | None:
    """Normalise and validate a topic key.

    Returns the validated topic key, or ``None`` if the topic is missing or
    unrecognised (the assistant falls back to general guidance).
    """
    if topic is None:
        return None
    key = topic.strip().lower()
    if key in TOPICS:
        return key
    return None


__all__ = ["TOPICS", "validate_topic"]
