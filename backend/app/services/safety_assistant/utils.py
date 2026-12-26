"""Input-minimisation and redaction helpers for Feature 40.

The safety assistant must never send raw submitted messages, URLs, snippets,
domains, passwords, or PII to the AI provider. This module builds a redacted,
engine-authored context that contains only safe, non-sensitive metadata.
"""

from __future__ import annotations

import re
from typing import Final

# Maximum length of the question included in the context.
MAX_CONTEXT_QUESTION_CHARS: Final[int] = 500

# URL pattern: matches http(s) URLs.
_URL_RE = re.compile(r"https?://[^\s<>\"]+", re.IGNORECASE)

# Bare domain pattern: matches domains like "evil.example.com",
# "sch00l-portal.example", "paypal.com.evil.example" without a scheme.
# Requires at least 2 chars per label and a TLD of at least 2 alpha chars
# to avoid matching single-letter coincidences like "a.b".
_BARE_DOMAIN_RE = re.compile(
    r"\b[a-z0-9][a-z0-9\-]{0,61}[a-z0-9](\.[a-z0-9][a-z0-9\-]*[a-z0-9])?\.[a-z]{2,}\b",
    re.IGNORECASE,
)

# Email pattern: matches email addresses.
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}", re.IGNORECASE)

# Common password-cue pattern: matches "password is X", "password: X", etc.
_PASSWORD_CUE_RE = re.compile(r"\b(?:password|passcode|pin|otp)\s*(?:is|:|=)\s*\S+", re.IGNORECASE)

# Phone number pattern: common international formats (7-15 digits with
# separators). Handles both 3-digit (US: 555-123-4567) and 4-digit
# (UK: 20-7946-0958) exchange blocks. Dates like 2026-12-20 are NOT
# matched because no 3-4 digit group follows the first separator.
_PHONE_RE = re.compile(r"(?:\+?\d{1,3}[\s\-.]?)?\d{2,4}[\s\-.]?\d{3,4}[\s\-.]?\d{4}")


def build_redacted_context(*, question: str, topic: str | None) -> dict:
    """Build a safe, redacted context dict for the AI provider.

    The context contains only:
    - A sanitised version of the user's question (URLs, emails, and password
      cues are replaced with safe tokens; raw message content is minimised).
    - The validated topic key (engine-authored metadata).

    Returns a dict suitable for serialising as JSON to the AI provider.
    """
    question_safe = _sanitise_question(question)

    return {
        "question": question_safe,
        "topic": topic or "general",
        "source": "safety_assistant",
    }


def _sanitise_question(question: str) -> str:
    """Strip potential URLs, emails, and password cues from a user question.

    Returns a minimised, safe version of the question suitable for sending to
    the AI provider. The result is truncated to MAX_CONTEXT_QUESTION_CHARS
    and whitespace is collapsed.
    """
    truncated = question[:MAX_CONTEXT_QUESTION_CHARS]

    result = truncated
    # Replace phone numbers with a safe token (before bare domain redaction,
    # so digit-heavy numbers aren't partially matched by domain patterns).
    result = _PHONE_RE.sub("[PHONE]", result)
    # Replace URLs with a safe token.
    result = _URL_RE.sub("[LINK]", result)
    # Replace email addresses with a safe token (before bare domain redaction,
    # so that user@example.org is fully redacted rather than becoming user@[DOMAIN]).
    result = _EMAIL_RE.sub("[EMAIL]", result)
    # Replace bare domains with a safe token.
    result = _BARE_DOMAIN_RE.sub("[DOMAIN]", result)
    # Replace password cues with a safe token.
    result = _PASSWORD_CUE_RE.sub("[CREDENTIAL]", result)

    # Collapse whitespace.
    collapsed = " ".join(result.split())
    return collapsed


__all__ = ["MAX_CONTEXT_QUESTION_CHARS", "build_redacted_context"]
