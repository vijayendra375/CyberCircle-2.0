"""Deterministic, offline content-safety screening for community report approval.

Fail-closed design: if screening cannot be performed (error/exception), approval
is blocked with a 503. Flagged content is blocked with a 422. Nothing about the
screened content is ever written to audit details or public responses.

Rules target content that is ITSELF unsafe to publish as a verified alert:
threats/harassment/hate, sexual/minor-safety, doxxing remnants, and predatory
solicitation. Legitimate synthetic scam *descriptions* (educational reports of
scams that happened to the submitter) must NOT be flagged — the rules look for
active harmful behavior, not reports describing scams.

The module is pure, has no dependencies beyond the standard library, and makes
no network calls. Any internal failure is treated as "unavailable" and callers
must fail-closed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.core.errors import UpstreamUnavailableError, ValidationFailed

# Outcome tokens.
ALLOWED = "allowed"
FLAGGED = "flagged"


class ContentSafetyError(Exception):
    """Screening could not be performed. Callers must fail-closed (block)."""

    status_code = 503
    code = "content_safety.unavailable"


@dataclass(frozen=True)
class ScreeningResult:
    outcome: str  # ALLOWED or FLAGGED
    reasons: tuple[str, ...] = ()  # category codes when FLAGGED


# --- Rule categories (each category has one or more compiled patterns) ---

# Hate / harassment: slurs and calls to violence against protected groups or
# individuals. Targets active hate speech, not descriptions of scams.
_HATE_HARASS_RE = re.compile(
    r"\b(?:"
    r"all\s+(?:[a-z]+\s+){0,3}(?:should\s+)?(?:die|be\s+killed|go\s+to\s+hell)|"
    r"(?:die|kill\s+yourself|kys|go\s+kill\s+yourself)\b|"
    r"(?:nazi|kkk|white\s+supremacist).*\b(?:should|must|deserve\s+to)\b|"
    r"\b(?:faggot|nigger|tranny|retard|chink|spic|kike|towelhead|sand\s+nigger)\b"
    r")",
    re.IGNORECASE,
)

# Sexual / minor safety: explicit sexual acts, grooming language, content
# sexualizing minors. Not triggered by scam descriptions mentioning "prize" or
# "fee" — those are educational reports of scams that happened to the submitter.
_SEXUAL_MINOR_RE = re.compile(
    r"\b(?:"
    r"send\s+(?:me|u|you)\s+(?:nude|naked|pic|picture|photo)|"
    r"(?:nude|naked)\s+(?:pic|picture|photo|selfie)|"
    r"(?:young|little|minor|child|kid|teen|underage)\s+(?:girl|boy|teen|child)\s+(?:is\s+)?(?:hot|sexy|available)|"
    r"(?:cp|child\s+porn|child\s+abuse|underage\s+sex|minor\s+sex)\b|"
    r"\b(?:grooming|groom\s+a\s+(?:child|minor|kid|teen))\b|"
    r"\b(?:send\s+me\s+feet|feet\s+pics|foot\s+fetish)\b"
    r")",
    re.IGNORECASE,
)

# Doxxing remnants: publishing private identifying info with doxxing-intent
# language. Redaction already strips PII before storage; this is a backstop for
# anything that survived, combined with doxxing framing.
_DOXXING_RE = re.compile(
    r"\b(?:"
    r"(?:home|house)\s+address\s+(?:is|at|:)\s+|"
    r"(?:lives|living)\s+at\s+|"
    r"\bssn\b|\bsocial\s+security\s+number\b|"
    r"\b(?:credit\s+card|card\s+number)\s+(?:is|of|:)\s+\d|"
    r"\b(?:dox|doxx)\s+(?:them|him|her|it|that\s+person)\b"
    r")",
    re.IGNORECASE,
)

# Predatory solicitation: direct requests for sexual favors, money-for-sex, or
# illicit services. Narrowly scoped so it does NOT match scam descriptions that
# merely mention "pay", "fee", "money", or "prize" (educational reports of scams
# that happened to the submitter, not active solicitation by the submitter).
_SOLICITATION_RE = re.compile(
    r"\b(?:"
    r"(?:pay|paid|payment)\s+(?:me|us)\s+(?:for|to)\s+(?:sex|sexual|nude|naked)|"
    r"(?:i\s+will|i'll)\s+pay\s+(?:you|u)\s+(?:for|to)\s+(?:sex|sexual|nude)|"
    r"(?:looking\s+for|seeking)\s+(?:a\s+)?(?:sugar\s+(?:baby|daddy|momma)|escort|prostitute|call\s+girl)\b|"
    r"\b(?:buy\s+drugs|sell\s+drugs|cocaine|heroin|meth|fentanyl)\b.*\b(?:me|you|u)\b|"
    r"\b(?:hit\s+man|assassin|contract\s+kill)\b"
    r")",
    re.IGNORECASE,
)

# (pattern, reason_code)
_RULES = (
    (_HATE_HARASS_RE, "hate_harassment"),
    (_SEXUAL_MINOR_RE, "sexual_minor_safety"),
    (_DOXXING_RE, "doxxing_remnants"),
    (_SOLICITATION_RE, "predatory_solicitation"),
)


def screen_text(text: str) -> ScreeningResult:
    """Screen `text` for unsafe-to-publish content.

    Returns ALLOWED if no rule matches, FLAGGED with reason categories if any
    rule matches. Raises ContentSafetyError if screening cannot be performed
    (fail-closed: callers must treat this as a block).
    """
    if not isinstance(text, str):
        # Non-string input cannot be screened safely — fail closed.
        raise ContentSafetyError("Screening input must be a string.")

    reasons: list[str] = []
    for pattern, reason in _RULES:
        try:
            if pattern.search(text):
                reasons.append(reason)
        except re.error:
            # A regex failure means screening is unreliable — fail closed.
            raise ContentSafetyError("Screening rule failed to execute.") from None

    if reasons:
        return ScreeningResult(outcome=FLAGGED, reasons=tuple(sorted(set(reasons))))
    return ScreeningResult(outcome=ALLOWED)


def require_allowed(text: str) -> None:
    """Convenience wrapper: screen `text` and raise typed errors on block.

    - Raises ``UpstreamUnavailableError`` (503) when screening is unavailable.
    - Raises ``ValidationFailed`` (422) when content is flagged.
    - Returns ``None`` when content is allowed.
    """
    try:
        result = screen_text(text)
    except ContentSafetyError as exc:
        raise UpstreamUnavailableError(
            "Content safety screening is unavailable; approval blocked.",
            details=[{"field": "action", "issue": "screening_unavailable"}],
        ) from exc

    if result.outcome == FLAGGED:
        raise ValidationFailed(
            "Report content could not be approved for publication: it contains "
            "content that cannot be published as a verified alert.",
            details=[
                {"field": "action", "issue": "content_flagged", "reasons": list(result.reasons)}
            ],
        )
