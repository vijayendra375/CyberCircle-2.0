"""Safety recommendations derived deterministically from findings (feature 26).

Rules:
- Recommendations come ONLY from triggered finding categories (and the
  contradiction state) — never invented, never personalized beyond the scan.
- They never instruct the user to visit/click the suspicious URL, and never
  suggest retaliatory or probing actions.
- Tone: practical, proportionate, non-alarmist.
- The mapping is a fixed, documented table; order is deterministic
  (category priority, then insertion).
- Academy lesson links (feature 28) arrive in Phase 4; until then these are
  text recommendations only.
"""

from __future__ import annotations

from dataclasses import dataclass

# Category priority for deterministic ordering.
_CATEGORY_ORDER = [
    "credential_request",
    "payment_pressure",
    "impersonation",
    "homograph",
    "lookalike_domain",
    "url_structure",
    "shortener",
    "urgency",
    "context",
    "reputation",
    "other",
]

# Fixed recommendation text per finding category.
_CATEGORY_RECOMMENDATIONS: dict[str, str] = {
    "credential_request": (
        "Never share passwords, one-time codes (OTPs), PINs or card details in a "
        "message. Legitimate organizations never ask for them. If you are unsure, "
        "contact the provider through their official app or a number you looked up "
        "yourself."
    ),
    "payment_pressure": (
        "Do not pay fees, transfer money, or buy gift cards or cryptocurrency to "
        "claim a prize, refund or release. Verify any payment demand through the "
        "organization's official channel before acting."
    ),
    "impersonation": (
        "A message can claim authority without having it. Verify the sender "
        "through an independently trusted channel (official app or website) before "
        "acting on any request."
    ),
    "homograph": (
        "This domain uses characters from other writing systems that look identical "
        "to Latin letters. Treat it as untrusted and do not enter credentials on "
        "pages reached through it."
    ),
    "lookalike_domain": (
        "The domain resembles a known brand but is not that brand. Check the exact "
        "spelling carefully and use the official site you already know."
    ),
    "url_structure": (
        "This link has structural warning signs. Do not follow it from the message; "
        "if you believe it is legitimate, type the known official address yourself "
        "instead."
    ),
    "shortener": (
        "Shortened links hide their destination, and CyberCircle does not expand "
        "them. If you trust the sender, ask for the full address before deciding."
    ),
    "urgency": (
        "Artificial time pressure is a common scam tactic. Legitimate organizations "
        "rarely demand instant action — pause, and verify through official channels."
    ),
    "context": (
        "Unexpected offers, congratulatory claims and 'secret' deals are common "
        "scam hooks. Verify any opportunity independently before responding."
    ),
    "reputation": (
        "Reputation data for this domain was unavailable or stale. Verify the "
        "domain independently before acting on anything behind it."
    ),
    "other": (
        "The content appears deliberately obscured (hidden characters, substituted "
        "digits or split letters). Obfuscation is a strong warning sign — treat the "
        "content as untrusted and verify through official channels."
    ),
}

# Shown when findings exist but ALL were contradicted by a safety context
# (legitimate security warning), in addition to any scored recommendations.
_CONTRADICTED_NOTE = (
    "Some warning phrases in this message appear inside a safety or negation "
    "context (for example, a bank warning that it will never ask for codes), so "
    "they were not scored. Still, never share codes or passwords in reply to any "
    "message."
)

# Shown when nothing was detected — honest: absence of signals is not proof.
_CLEAN_NOTE = (
    "No warning signs were detected by our rules. This is not a guarantee of "
    "safety: stay cautious and verify unusual requests through official channels."
)


@dataclass(frozen=True, slots=True)
class Recommendation:
    """One deterministic safety recommendation."""

    category: str | None  # finding category, or None for general notes
    text: str


def recommendations_for(
    categories: list[str],
    *,
    any_contradicted: bool = False,
) -> list[Recommendation]:
    """Build the deterministic recommendation list for a scan.

    Args:
        categories: finding categories triggered by the scan (may repeat;
            deduplicated, ordered by the fixed priority table).
        any_contradicted: True when at least one finding was downgraded by the
            safety-context guard (info severity, weight 0).
    """
    unique: list[str] = []
    for category in categories:
        if category and category not in unique:
            unique.append(category)

    ordered = sorted(unique, key=lambda c: (_CATEGORY_ORDER.index(c)
                                             if c in _CATEGORY_ORDER
                                             else len(_CATEGORY_ORDER)))

    recommendations: list[Recommendation] = []
    for category in ordered:
        text = _CATEGORY_RECOMMENDATIONS.get(category)
        if text:
            recommendations.append(Recommendation(category=category, text=text))

    if any_contradicted:
        recommendations.append(Recommendation(category=None, text=_CONTRADICTED_NOTE))

    if not recommendations:
        recommendations.append(Recommendation(category=None, text=_CLEAN_NOTE))

    return recommendations