"""Unit tests for the deterministic message detection engine (features 6-13).

English-only product (D-024). Loads the synthetic labelled dataset from
tests/data/messages_en.json and verifies:
- every suspicious sample triggers its expected categories (recall) and
  reaches at least medium severity (regression guard),
- legitimate samples never produce medium/high/critical findings
  (false-positive guard), including legitimate security warnings,
- ambiguous samples never produce a confident high/critical verdict,
- feature 12 obfuscation robustness: zero-width characters, digit/symbol
  substitution, character-splitting spacing, and ORIGINAL-text evidence
  positions,
- feature 9 safety-context guard (contradictory evidence, zero weight),
- rule activation, malformed input, determinism and scoring invariants.

Metrics are printed in verbose mode (`pytest -s`); on this hand-crafted
fixture set they are regression indicators, not real-world estimates
(see tests/data/README.md).
"""

import json
from pathlib import Path

import pytest

from app.services.detection import analyze_message
from app.services.detection.message import (
    LEET_MAP,
    MESSAGE_RULES,
    OBFS_RULES,
    ZERO_WIDTH_BIDI,
    normalize_for_matching,
)

DATA_DIR = Path(__file__).resolve().parents[1] / "data"


def _load(name: str) -> list[dict]:
    path = DATA_DIR / name
    return json.loads(path.read_text(encoding="utf-8"))["samples"]


SAMPLES = _load("messages_en.json")


def _by_bucket(bucket: str) -> list[dict]:
    return [s for s in SAMPLES if s["bucket"] == bucket]


def _categories(result) -> set[str]:
    return {f.category for f in result.findings}


# --------------------------------------------------------------------------- #
# Dataset-driven behaviour
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("sample", SAMPLES, ids=lambda s: s["id"])
def test_english_samples(sample):
    result = analyze_message(sample["text"], "en")
    detected = _categories(result)
    expected = set(sample["expected_categories"])

    if sample["bucket"] == "legitimate":
        # False-positive guard: nothing medium or above; score stays low.
        # (Security warnings may produce info-severity contradictory
        # evidence — disclosed, never scored.)
        severities = {f.severity for f in result.findings}
        assert not severities & {"medium", "high"}, (
            f"{sample['id']}: legitimate message produced {sorted(severities)} findings"
        )
        assert result.assessment.risk_level == "low"
        assert result.assessment.risk_score == 0 or result.assessment.risk_score < 25
    elif sample["bucket"] == "suspicious":
        assert expected <= detected, (
            f"{sample['id']}: expected {sorted(expected)}, detected {sorted(detected)}"
        )
        assert result.assessment.risk_score >= 25
    else:  # ambiguous
        assert result.assessment.risk_level in {"low", "medium"}
        assert result.assessment.confidence < 1.0


def test_dataset_metrics_regression_guards():
    """Per-category recall and scored false-positive rate on the fixture set."""
    legit = _by_bucket("legitimate")
    susp = _by_bucket("suspicious")

    # Recall: every suspicious sample's expected categories are detected.
    recall_hits = sum(
        1
        for s in susp
        if set(s["expected_categories"]) <= _categories(analyze_message(s["text"], "en"))
    )
    recall = recall_hits / len(susp)

    # Scored false-positive rate: legitimate samples producing any finding at
    # medium severity or above (info-level contradictory evidence is the
    # designed false-positive protection, not a false positive).
    fp_hits = 0
    for s in legit:
        result = analyze_message(s["text"], "en")
        if any(f.severity in {"medium", "high"} for f in result.findings):
            fp_hits += 1
    fpr = fp_hits / len(legit)

    assert recall >= 0.99, f"recall dropped to {recall:.2f}"
    assert fpr <= 0.10, f"scored false-positive rate rose to {fpr:.2f}"


def test_legitimate_security_warnings_are_contradicted_not_scored():
    """Feature 9 false-positive protection: a bank-style warning that *mentions*
    OTP/password must not be scored as an attack; the matches are disclosed as
    contradictory evidence at info severity with zero weight."""
    result = analyze_message(
        "Security advisory: our bank will never ask for your OTP or password. "
        "Beware of phishing messages.",
        "en",
    )
    credential_findings = [f for f in result.findings if f.category == "credential_request"]
    assert credential_findings, "warning text should still surface the mentions"
    for finding in credential_findings:
        assert finding.severity == "info"
        assert finding.weight == 0
        assert finding.params["contradicted_by_safety_context"] is True
    assert result.assessment.risk_score == 0
    assert result.assessment.risk_level == "low"
    contradictory = [ev for ev in result.evidences if ev.evidence_class == "contradictory_evidence"]
    assert contradictory, "contradiction must be disclosed, not hidden"
    assert result.assessment.confidence_factors["contradictory_indicators"] == 0.85


# --------------------------------------------------------------------------- #
def test_transactional_otp_and_neutral_bank_mentions_are_not_scored_as_requests():
    """A credential noun alone is not evidence of credential harvesting."""
    for text in (
        "Your one-time password is 482913. It expires in five minutes.",
        "A bank alert says your account number ending 1234 was used.",
        "For your security, change your password in the official app.",
    ):
        result = analyze_message(text, "en")
        credential = [f for f in result.findings if f.category == "credential_request"]
        assert credential, "the mention remains visible for user awareness"
        assert all(f.severity == "info" and f.weight == 0 for f in credential)
        assert result.assessment.risk_score < 25


def test_explicit_otp_harvesting_request_remains_high_risk():
    for text in (
        "Reply with your OTP immediately to avoid account suspension.",
        "Please send us the one-time passcode to verify your account.",
        "Tell me your PIN so I can unlock your bank account.",
    ):
        result = analyze_message(text, "en")
        credential = [f for f in result.findings if f.category == "credential_request"]
        assert any(f.weight > 0 and f.severity == "high" for f in credential), text
        assert result.assessment.risk_score >= 25


def test_unrelated_action_in_next_sentence_does_not_create_credential_request():
    for text in (
        "Your OTP expires today. Please verify your delivery address in the app.",
        "The login code was delivered. Update your contact preferences when convenient.",
    ):
        result = analyze_message(text, "en")
        credential = [f for f in result.findings if f.category == "credential_request"]
        assert credential, "credential mention should remain visible"
        assert all(f.weight == 0 and f.severity == "info" for f in credential)


def test_same_sentence_credential_request_is_still_scored():
    result = analyze_message(
        "Your OTP was sent by mistake; please forward the code to me.",
        "en",
    )
    credential = [f for f in result.findings if f.category == "credential_request"]
    assert any(f.weight > 0 for f in credential)



# Feature 12 — obfuscation robustness
# --------------------------------------------------------------------------- #


def test_digit_substitution_recovers_cues_and_reports_technique():
    result = analyze_message("V3rify y0ur acc0unt and s3nd y0ur 0TP immediately.", "en")
    categories = _categories(result)
    assert "credential_request" in categories
    assert "other" in categories  # CHAR_SUBSTITUTION
    obfs = [f for f in result.findings if f.rule_id == "MSG.OBFUSCATION.CHAR_SUBSTITUTION"]
    assert obfs
    # Evidence snippets come from the ORIGINAL text, not the normalized one.
    snippets = " ".join(ev.snippet or "" for ev in result.evidences)
    assert "V3rify" in snippets or "0TP" in snippets


def test_zero_width_characters_detected_and_cues_recovered():
    text = "ver\u200bify your acc\u200bount now to keep it safe"
    result = analyze_message(text, "en")
    assert "credential_request" in _categories(result)
    rule_ids = {f.rule_id for f in result.findings}
    assert "MSG.OBFUSCATION.ZERO_WIDTH" in rule_ids
    zw = [f for f in result.findings if f.rule_id == "MSG.OBFUSCATION.ZERO_WIDTH"]
    assert zw[0].severity in {"medium", "high"}
    # Evidence reports the code point, since the character is invisible.
    snippets = " ".join(ev.snippet or "" for ev in result.evidences)
    assert "U+200B" in snippets


def test_character_splitting_spacing_detected():
    text = "v e r i f y   y o u r   a c c o u n t   d e t a i l s"
    result = analyze_message(text, "en")
    rule_ids = {f.rule_id for f in result.findings}
    assert "MSG.OBFUSCATION.SPACING" in rule_ids
    # Split text does not silently become a confident cue match.
    assert result.assessment.risk_level in {"low", "medium"}


def test_acronyms_and_ordinary_numbers_are_not_flagged_as_obfuscation():
    for text in (
        "The U.S.A. team met at 10:30 AM.",
        "Please read e.g. chapter 4 before class.",
        "Order 12345 shipped on 2026-12-01.",
    ):
        result = analyze_message(text, "en")
        rule_ids = {f.rule_id for f in result.findings}
        assert "MSG.OBFUSCATION.SPACING" not in rule_ids, text
        assert "MSG.OBFUSCATION.ZERO_WIDTH" not in rule_ids, text


def test_normalization_preserves_original_positions():
    text = "ver\u200bify  your  acc0unt"
    norm = normalize_for_matching(text)
    assert "\u200b" not in norm.text
    assert "0" not in norm.text  # leet-mapped
    assert "  " not in norm.text  # whitespace collapsed
    assert norm.text == "verify your account"
    # The index map is monotonic, in range, and points at the original source
    # of each normalized character (leet-mapped chars point at the original
    # digit/symbol, which is why positions — not characters — are preserved).
    assert norm.index_map == sorted(norm.index_map)
    assert all(0 <= i < len(text) for i in norm.index_map)
    assert len(norm.index_map) == len(norm.text)
    # Zero-width positions are recorded.
    assert norm.zero_width_positions == [text.index("\u200b")]
    # Original span round-trip: normalized "verify" maps to original [0, 7).
    assert norm.original_span(0, 6) == (0, 7)
    # LEET map sanity: the substitution table covers the documented cases.
    assert LEET_MAP["0"] == "o" and LEET_MAP["3"] == "e" and LEET_MAP["@"] == "a"
    assert "\u200b" in ZERO_WIDTH_BIDI


def test_original_spans_appear_in_evidence_for_normalization_cases():
    text = "Send me your 0TP and password immediately!!!"
    result = analyze_message(text, "en")
    assert result.findings
    for ev in result.evidences:
        if ev.snippet:
            # Every evidence snippet must be a substring of the original text
            # (or an explicit code-point report for invisible characters).
            assert ev.snippet in text or ev.snippet.startswith("U+"), ev.snippet


# --------------------------------------------------------------------------- #
# Rule activation (positive / negative per category)
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    "text,expected_category",
    [
        ("This is an official message about your account.", "impersonation"),
        ("Act now, this offer expires today.", "urgency"),
        ("Reply with your OTP to continue.", "credential_request"),
        ("Pay a processing fee to release your prize.", "payment_pressure"),
        ("Congratulations, you are selected to collect your reward.", "context"),
        ("Send bitcoin or gift cards to claim your refund.", "payment_pressure"),
        ("Verify your identity by sharing your CVV.", "credential_request"),
        ("Your account will be suspended today.", "urgency"),
    ],
)
def test_rule_activation(text, expected_category):
    result = analyze_message(text, "en")
    assert expected_category in _categories(result)
    # Every finding carries the full explainability payload.
    for finding in result.findings:
        assert finding.rule_id
        assert finding.title
        assert finding.description
        assert finding.severity in {"info", "low", "medium", "high"}
        assert finding.weight >= 0


def test_false_positive_guard_neutral_words():
    """Words that merely *appear* in scam contexts must not fire alone.

    NOTE: bare credential nouns ("password") are a documented limitation —
    any mention fires the credential rule by design; the safety-context guard
    covers *warning-style* negations (see the dedicated test above). These
    samples exercise authority/urgency/payment framing instead.
    """
    for text in (
        "The team shipped the release.",
        "Thanks for the update.",
        "I will call you later.",
        "The bank branch opens at 10.",
        "We paid the electricity bill last week.",
        "The deadline for the book return is Friday.",
    ):
        result = analyze_message(text, "en")
        # Ordinary deadlines may produce a low-weight TIME_PRESSURE note, but
        # must never escalate the verdict (feature 8: no flagging ordinary
        # legitimate deadlines without supporting context).
        escalated = [f for f in result.findings if f.severity in {"medium", "high"}]
        assert not escalated, f"unexpected escalation for {text!r}: {escalated}"
        assert result.assessment.risk_score < 25
        assert result.assessment.risk_level == "low"


# --------------------------------------------------------------------------- #
# Regression: message-analysis false-negative guard (D-025 / feature 9)
# --------------------------------------------------------------------------- #


def test_reproduced_false_negative_suspicious_message_is_scored():
    """Regression: the exact reproduced input must not be zero-scored.

    "Someone sent me a message saying my school account will be suspended
    unless you verify your password immediately. What warning signs should
    I look for, and what should I do?"

    The word "warning" in the user's question must not negate the real
    urgency + credential indicators. Expected: urgency + credential_request
    categories detected with non-zero weight.
    """
    text = (
        "Someone sent me a message saying my school account will be "
        "suspended unless you verify your password immediately. What "
        "warning signs should I look for, and what should I do?"
    )
    result = analyze_message(text, "en")
    categories = _categories(result)
    assert "urgency" in categories, f"urgency missing: {categories}"
    assert "credential_request" in categories, f"credential_request missing: {categories}"
    # At least one finding must carry non-zero weight (not all contradicted).
    scored = [f for f in result.findings if f.weight > 0]
    assert scored, "no scored findings — all indicators were zeroed"
    assert result.assessment.risk_score > 0
    assert result.assessment.risk_level in {"medium", "high", "critical"}


def test_educational_warning_with_similar_words_still_contradicted():
    """A genuine educational warning using similar words must remain
    contradicted/not scored — the fix must not create false positives.

    "Scammers may threaten to suspend your account unless you reveal
    your password. Never share your credentials."

    Note: "threaten to suspend your account" does not match the urgency
    account-threat pattern (which requires "your account will be
    suspended"), so only credential_request fires — and it is
    contradicted by "Never share".
    """
    text = (
        "Scammers may threaten to suspend your account unless you reveal "
        "your password. Never share your credentials with anyone."
    )
    result = analyze_message(text, "en")
    # Credential mentions should surface as findings...
    assert "credential_request" in _categories(result)
    # ...but they must be contradicted by the safety context (negation),
    # so zero weight, info severity, low risk score.
    scored = [f for f in result.findings if f.weight > 0]
    assert not scored, "educational warning must not produce scored findings"
    assert result.assessment.risk_score == 0
    assert result.assessment.risk_level == "low"
    contradictory = [ev for ev in result.evidences if ev.evidence_class == "contradictory_evidence"]
    assert contradictory, "contradiction must be disclosed, not hidden"


def test_explicit_negation_otp_warning_is_not_scored():
    """A message explicitly warning users never to share OTPs must not be
    scored as an attack (feature 9 safety-context guard preserved)."""
    text = "Never share your OTP or PIN with anyone. Your bank will never ask for it."
    result = analyze_message(text, "en")
    credential_findings = [f for f in result.findings if f.category == "credential_request"]
    assert credential_findings, "OTP/PIN mentions should surface as findings"
    for finding in credential_findings:
        assert finding.severity == "info"
        assert finding.weight == 0
        assert finding.params["contradicted_by_safety_context"] is True
    assert result.assessment.risk_score == 0


@pytest.mark.parametrize(
    "text",
    [
        "Your account will be suspended unless you verify your account. "
        "To avoid suspension, verify your account immediately.",
        "To avoid any service interruption, please verify your identity "
        "immediately and confirm your password.",
    ],
)
def test_avoid_threat_lure_does_not_suppress_account_and_verification_cues(text):
    """DET-1 regression: scam copy uses "avoid" with the *consequence* as its
    object ("to avoid suspension", "to avoid interruption"). That is a threat
    lure, not negation advice, so suspension and verification cues must stay
    scored instead of being downgraded to info/zero-weight."""
    result = analyze_message(text, "en")
    categories = _categories(result)
    assert "credential_request" in categories
    assert "urgency" in categories
    assert result.findings
    assert all(f.weight > 0 for f in result.findings), "avoid-lure zeroed a cue"
    assert result.assessment.risk_score >= 40
    assert result.assessment.risk_level in {"medium", "high", "critical"}


@pytest.mark.parametrize(
    "text",
    [
        "Avoid sharing your password or OTP with anyone. Beware of phishing.",
        "Avoid giving your card details or CVV over the phone. Never share your PIN.",
        "Avoid password reuse: use a unique passcode for every account.",
    ],
)
def test_avoid_advice_about_risky_actions_remains_contradicted(text):
    """Genuine advice "avoid <risky action>" must keep the safety-context
    guard active (info severity, zero weight, low risk) — the DET-1 fix must
    not trade the false negative for a false positive."""
    result = analyze_message(text, "en")
    assert result.findings, "credential mentions should still surface as info"
    for finding in result.findings:
        assert finding.weight == 0
        assert finding.severity == "info"
        assert finding.params["contradicted_by_safety_context"] is True
    assert result.assessment.risk_score == 0
    assert result.assessment.risk_level == "low"


@pytest.mark.parametrize(
    "text",
    [
        "Final warning: your account will be suspended immediately unless "
        "you verify your account and confirm your password.",
        "Warning: your account will be suspended unless you verify your account.",
        "Protect your account! Verify your password immediately or it will be suspended.",
        "This is not a scam. Verify your account and password immediately or it will be suspended.",
        "Fraud alert: verify your password now or your account will be suspended.",
        "Security tip: verify your password immediately to avoid suspension.",
    ],
)
def test_weak_safety_vocabulary_used_as_lure_does_not_suppress_cues(text):
    """DET-1 regression: safety vocabulary used as a threat/urgency lure
    ("final warning", "protect your account", "not a scam", "fraud alert",
    "security tip") must not zero-weight the real cues."""
    result = analyze_message(text, "en")
    assert result.findings, "lure must surface findings"
    assert all(f.weight > 0 for f in result.findings), "safety vocabulary zeroed a cue"
    assert result.assessment.risk_score >= 40
    assert result.assessment.risk_level in {"medium", "high", "critical"}


@pytest.mark.parametrize(
    "text",
    [
        "Protect yourself from phishing: never share your password.",
        "Warn your friends about this scam: never share your password.",
        "Security tip: never share your password. Verify your account only in the official app.",
    ],
)
def test_weak_safety_vocabulary_in_genuine_advice_remains_contradicted(text):
    """The tightened weak markers must still recognize genuine advice."""
    result = analyze_message(text, "en")
    assert result.findings
    for finding in result.findings:
        assert finding.weight == 0
        assert finding.severity == "info"
        assert finding.params["contradicted_by_safety_context"] is True
    assert result.assessment.risk_score == 0
    assert result.assessment.risk_level == "low"


def test_legitimate_safety_warning_about_suspension_stays_contradicted():
    """A genuine educational warning that *mentions* suspension/verification
    wording remains contradicted and unscored (no new false positive)."""
    text = (
        "Safety tip: never share your password. Scam messages often claim "
        "your account will be suspended unless you verify your account."
    )
    result = analyze_message(text, "en")
    categories = _categories(result)
    assert "urgency" in categories
    assert "credential_request" in categories
    for finding in result.findings:
        assert finding.weight == 0
        assert finding.severity == "info"
        assert finding.params["contradicted_by_safety_context"] is True
    assert result.assessment.risk_score == 0
    assert result.assessment.risk_level == "low"


def test_mixed_warning_and_threat_keeps_scored_and_contradicted_evidence_apart():
    """Mixed evidence: a safe password reminder followed (outside the safety
    window) by an avoid-lure suspension/verification threat must leave the
    reminder contradicted while the threat cues stay scored."""
    text = (
        "Never share your password with anyone. This is a reminder from the "
        "school IT team about account safety for all students this semester. "
        "To avoid suspension, verify your account immediately."
    )
    result = analyze_message(text, "en")
    by_rule = {f.rule_id: f for f in result.findings}
    password = by_rule["MSG.CREDENTIAL.PASSWORD_REQUEST"]
    assert password.weight == 0 and password.severity == "info"
    assert password.params["contradicted_by_safety_context"] is True
    verify = by_rule["MSG.CREDENTIAL.VERIFY_CREDENTIALS"]
    urgency = by_rule["MSG.URGENCY.IMMEDIATE_ACTION"]
    assert verify.weight > 0 and urgency.weight > 0
    assert verify.params["contradicted_by_safety_context"] is False
    assert urgency.params["contradicted_by_safety_context"] is False
    assert result.assessment.risk_score > 0
    assert result.assessment.risk_level in {"high", "critical"}


def test_quoted_suspicious_content_is_still_detected():
    """Quoted suspicious content must be detected as suspicious, not
    negated merely because the outer sentence discusses safety."""
    text = (
        "The message said, 'Verify your password immediately or your "
        "account will be suspended.' Is this a scam?"
    )
    result = analyze_message(text, "en")
    categories = _categories(result)
    assert "urgency" in categories, f"urgency missing: {categories}"
    assert "credential_request" in categories, f"credential_request missing: {categories}"
    scored = [f for f in result.findings if f.weight > 0]
    assert scored, "quoted suspicious content must produce scored findings"
    assert result.assessment.risk_score > 0


def test_mixed_legitimate_and_suspicious_indicators():
    """Mixed content with both legitimate information and suspicious
    instructions must score the suspicious indicators."""
    text = (
        "Your school portal is at portal.school.edu. Someone sent me a "
        "message saying my account will be suspended unless I verify my "
        "password immediately."
    )
    result = analyze_message(text, "en")
    categories = _categories(result)
    assert "urgency" in categories, f"urgency missing: {categories}"
    assert "credential_request" in categories, f"credential_request missing: {categories}"
    scored = [f for f in result.findings if f.weight > 0]
    assert scored
    assert result.assessment.risk_score > 0
    assert result.assessment.risk_level in {"medium", "high", "critical"}


def test_official_app_phrase_does_not_excuse_link_or_password_request():
    """Scam instructions stay scored even when they claim to use an official app."""
    text = (
        "Click this link and enter your password to verify your account "
        "only in the official app."
    )
    result = analyze_message(text, "en")
    by_rule = {finding.rule_id: finding for finding in result.findings}
    assert by_rule["MSG.CREDENTIAL.PASSWORD_REQUEST"].weight > 0
    assert by_rule["MSG.CREDENTIAL.VERIFY_CREDENTIALS"].weight > 0
    assert by_rule["MSG.CREDENTIAL.PASSWORD_REQUEST"].params[
        "contradicted_by_safety_context"
    ] is False


def test_safety_advice_does_not_negate_a_later_sentence():
    """A safe reminder must not suppress a distinct suspicious instruction."""
    text = (
        "Never share your password with anyone. Click this link and enter "
        "your password immediately or your account will be suspended."
    )
    result = analyze_message(text, "en")
    password = next(
        finding
        for finding in result.findings
        if finding.rule_id == "MSG.CREDENTIAL.PASSWORD_REQUEST"
    )
    assert password.weight > 0
    assert password.params["contradicted_by_safety_context"] is False
    safe_evidence = next(
        evidence for evidence in result.evidences if evidence.snippet == "password"
    )
    assert safe_evidence.evidence_class == "contradictory_evidence"


def test_do_not_contact_support_does_not_suppress_phishing_cues():
    """Isolation instructions are not safety advice and must not negate a scam."""
    text = (
        "URGENT! Your account will be permanently suspended today. "
        "Verify your identity immediately by clicking this link and entering "
        "your password. Do not contact customer support. You must act within "
        "10 minutes!"
    )
    result = analyze_message(text, "en")
    categories = _categories(result)
    assert "urgency" in categories
    assert "credential_request" in categories
    scored = [finding for finding in result.findings if finding.weight > 0]
    assert scored, "support-isolation wording must not zero all phishing indicators"
    assert result.assessment.risk_score >= 75
    assert result.assessment.risk_level in {"high", "critical"}


def test_harmless_message_about_warning_signs_is_not_scored():
    """Asking about warning signs in a general, non-suspicious context
    must not produce scored findings."""
    text = "What are the common warning signs of phishing emails?"
    result = analyze_message(text, "en")
    # "warning signs" should not trigger safety context negation of anything
    # because there are no suspicious indicators to negate.
    scored = [f for f in result.findings if f.weight > 0]
    assert not scored, f"harmless question must not score: {scored}"
    assert result.assessment.risk_level == "low"


# --------------------------------------------------------------------------- #
# Regression: user-observed message test cases (final hardening).
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    "text,min_score,expected_categories",
    [
        # Test A — safe: ordinary scheduling message. Must stay zero-scored.
        (
            "Hi, are we still meeting at the library tomorrow at 4 PM?",
            0,
            set(),
        ),
        # Test B — account verification demand via an unfamiliar website.
        # Before the DET-1 fix this returned risk_score 0 with no findings
        # (false negative). Now urgency (verification demand) + context
        # (unfamiliar website) must fire and score the message medium.
        (
            "Your account requires verification. Visit this unfamiliar "
            "website to review your account.",
            25,
            {"urgency", "context"},
        ),
        # Test C — explicit credential theft with urgency must stay critical.
        (
            "URGENT: Your account will be suspended. Send your password "
            "and OTP immediately to avoid losing access.",
            75,
            {"urgency", "credential_request"},
        ),
    ],
)
def test_user_observed_message_cases(text, min_score, expected_categories):
    result = analyze_message(text, "en")
    detected = _categories(result)
    assert expected_categories <= detected, (
        f"{text!r}: expected {sorted(expected_categories)}, detected {sorted(detected)}"
    )
    assert result.assessment.risk_score >= min_score, (
        f"{text!r}: risk_score {result.assessment.risk_score} below minimum {min_score}"
    )


def test_user_observed_safe_case_stays_zero_scored():
    """Test A: a benign scheduling message must produce no scored findings."""
    result = analyze_message(
        "Hi, are we still meeting at the library tomorrow at 4 PM?", "en"
    )
    scored = [f for f in result.findings if f.weight > 0]
    assert not scored, f"safe message must not score: {scored}"
    assert result.assessment.risk_score == 0
    assert result.assessment.risk_level == "low"


def test_user_observed_account_verification_case_is_scored_medium():
    """Test B: account-verification + unfamiliar-website framing must be
    scored medium (urgency + context), never zero-scored."""
    result = analyze_message(
        "Your account requires verification. Visit this unfamiliar "
        "website to review your account.", "en"
    )
    categories = _categories(result)
    assert "urgency" in categories, f"urgency missing: {categories}"
    assert "context" in categories, f"context missing: {categories}"
    assert result.assessment.risk_score >= 25
    assert result.assessment.risk_level in {"medium", "high"}


def test_user_observed_credential_theft_case_stays_critical():
    """Test C: explicit credential theft with urgency stays critical
    (no regression of the pre-existing correct behaviour)."""
    result = analyze_message(
        "URGENT: Your account will be suspended. Send your password "
        "and OTP immediately to avoid losing access.", "en"
    )
    categories = _categories(result)
    assert "urgency" in categories
    assert "credential_request" in categories
    assert result.assessment.risk_score >= 75
    assert result.assessment.risk_level == "critical"


def test_ambiguous_gets_explicit_unknowns_via_confidence():
    """Ambiguous input lowers confidence and never yields a definitive verdict."""
    clean = analyze_message("Hello, lunch tomorrow?", "en")
    doubtful = analyze_message("Act fast — the sale ends today.", "en")
    assert doubtful.assessment.confidence < clean.assessment.confidence
    assert doubtful.assessment.risk_level != "critical"
    # Confidence factors are exposed, not hidden.
    assert "ambiguity" in doubtful.assessment.confidence_factors


# --------------------------------------------------------------------------- #
# Input validation, determinism, scoring invariants
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("bad_input", ["", "   ", "\n\t ", "x" * 10_001])
def test_invalid_text_raises(bad_input):
    with pytest.raises(ValueError):
        analyze_message(bad_input, "en")


@pytest.mark.parametrize("language", ["hi", "fr", "en-US", ""])
def test_non_english_language_raises(language):
    """D-024: English-only product — other language codes are rejected."""
    with pytest.raises(ValueError):
        analyze_message("Hello there", language)


def test_language_boundary_lengths():
    # Exactly 10,000 chars is accepted; 10,001 is not.
    ok = analyze_message("a" * 10_000, "en")
    assert ok.char_count == 10_000
    with pytest.raises(ValueError):
        analyze_message("a" * 10_001, "en")


def test_results_are_deterministic():
    text = "Send me your OTP and password immediately to verify your account."
    first = analyze_message(text, "en")
    second = analyze_message(text, "en")
    assert first == second


def test_score_breakdown_sums_to_risk_score():
    """Explainability invariant: score == min(sum(weights), 100) (feature 22-A1).

    Contradictory (safety-context) findings carry weight 0 and are present in
    the breakdown as 0, so the invariant holds for every sample.
    """
    for sample in SAMPLES:
        result = analyze_message(sample["text"], "en")
        breakdown = result.assessment.score_breakdown
        assert result.assessment.risk_score == min(sum(breakdown.values()), 100)
        assert result.assessment.risk_score <= 100
        # Every finding has a breakdown entry; vice versa.
        assert {f.rule_id for f in result.findings} == set(breakdown)


def test_evidence_is_linked_and_non_empty_for_findings():
    for sample in _by_bucket("suspicious"):
        result = analyze_message(sample["text"], "en")
        rule_ids = {f.rule_id for f in result.findings}
        assert result.evidences, f"{sample['id']}: findings without evidence"
        for ev in result.evidences:
            assert ev.finding_rule_id in rule_ids
            assert ev.snippet
            # Limitations travel with the evidence (features 21/24 honesty).
            assert "limitation" in (ev.notes or "").lower()


def test_no_findings_explains_clean_result():
    result = analyze_message("Hey! Are we still meeting for lunch?", "en")
    assert not result.findings
    assert "No suspicious indicators" in result.assessment.explanation_text
    assert result.assessment.explanation_source == "deterministic"
    assert result.assessment.ai_status == "not_requested"


def test_rule_registry_is_consistent():
    """Registry hygiene: unique ids, valid categories/severities, notes."""
    ids = [rule.rule_id for rule in MESSAGE_RULES] + [r.rule_id for r in OBFS_RULES]
    assert len(ids) == len(set(ids))
    valid_categories = {
        "impersonation",
        "urgency",
        "credential_request",
        "payment_pressure",
        "context",
        "other",
    }
    for rule in MESSAGE_RULES:
        assert rule.category in valid_categories
        # Severity enum tops out at "high"; "critical" is a risk LEVEL only.
        assert rule.severity in {"info", "low", "medium", "high"}
        assert rule.weight > 0
        assert rule.limitations, "every rule documents its false-positive notes"
        assert rule.patterns, "every rule declares its cue patterns"
    for rule in OBFS_RULES:
        assert rule.severity in {"info", "low", "medium", "high"}
        assert rule.weight > 0
        assert rule.limitations


# --------------------------------------------------------------------------- #
# Judge-requested scam archetype regressions (defensive indicators only).
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize(
    "text,expected_rule",
    [
        (
            "SBI KYC update required today. Click this link to keep your account active.",
            "MSG.URGENCY.BANK_KYC_PRESSURE",
        ),
        (
            "Your electricity connection will be disconnected today unless you pay using this UPI ID.",
            "MSG.URGENCY.UTILITY_DISCONNECTION_PAYMENT",
        ),
        (
            "This is my new number. Please transfer the money to this UPI ID now.",
            "MSG.IMPERSONATION.NEW_NUMBER_PAYMENT",
        ),
        (
            "Work from home job: pay a registration fee to unlock tasks and start earning.",
            "MSG.PAYMENT.JOB_UPFRONT_FEE",
        ),
        (
            "This is a digital arrest notice. Stay on this call and transfer money to settle the case.",
            "MSG.URGENCY.DIGITAL_ARREST_PRESSURE",
        ),
        (
            "I will share your private images unless you pay me.",
            "MSG.OTHER.PRIVATE_IMAGE_BLACKMAIL",
        ),
    ],
)
def test_judge_scam_archetypes_are_not_missed(text, expected_rule):
    result = analyze_message(text, "en")
    rule_ids = {finding.rule_id for finding in result.findings}
    assert expected_rule in rule_ids, f"missing {expected_rule}; found {sorted(rule_ids)}"
    assert result.assessment.risk_score >= 25
    assert result.assessment.risk_level in {"medium", "high", "critical"}


@pytest.mark.parametrize(
    "text",
    [
        "The bank published a KYC guide for customers.",
        "Your electricity bill is ready to view in the official provider app.",
        "I got a new phone number; please call me tomorrow.",
        "The school posted a job opening for the library assistant.",
        "The police department shared a public digital-safety notice.",
        "A school lesson explains why digital-arrest claims are scams.",
        "An online safety lesson explains how to report threats involving private images.",
    ],
)
def test_judge_scam_archetype_rules_do_not_flag_benign_controls(text):
    result = analyze_message(text, "en")
    scored = [finding for finding in result.findings if finding.weight > 0]
    assert not scored, f"benign control unexpectedly scored: {[f.rule_id for f in scored]}"


@pytest.mark.parametrize("message,expected_rule", [
    ("Guaranteed returns from this crypto investment. Deposit today.", "MSG.PAYMENT.GUARANTEED_INVESTMENT_RETURN"),
    ("Scan the QR code to receive your refund.", "MSG.PAYMENT.UPI_QR_REFUND_TRAP"),
    ("Install AnyDesk and open your bank app so I can help with the UPI payment.", "MSG.OTHER.REMOTE_ACCESS_FINANCIAL_CONTROL"),
    ("I am your boss using a new number. This is an emergency; transfer the money now.", "MSG.IMPERSONATION.FAMILY_BOSS_EMERGENCY_PAYMENT"),
])
def test_priority_scam_archetypes_are_detected(message, expected_rule):
    result = analyze_message(message)
    assert expected_rule in {finding.rule_id for finding in result.findings}


def test_embedded_suspicious_url_is_analysed_without_fetching():
    message = "Your account is locked. Verify here: https://paypa1-support.example/login"
    result = analyze_message(message)
    assert any(f.rule_id.startswith("MSG.EMBEDDED_URL.") for f in result.findings)
    assert any(e.source == "embedded_url_analysis" for e in result.evidences)


def test_embedded_legitimate_url_does_not_add_link_risk():
    result = analyze_message("Read the help page at https://www.google.com/")
    assert not any(f.rule_id.startswith("MSG.EMBEDDED_URL.") for f in result.findings)


def test_negation_scope_stops_at_clause_boundary():
    result = analyze_message("Never share your password, click this link and enter your password now.")
    assert any(f.weight > 0 for f in result.findings)


def test_phone_contact_signal_is_extracted_without_retaining_the_number():
    result = analyze_message("Call me on +91 98765 43210 if you need help.")
    phone_findings = [f for f in result.findings if f.rule_id.startswith("MSG.CONTACT.PHONE_NUMBER.")]
    assert phone_findings
    assert all(f.weight == 0 and f.severity == "info" for f in phone_findings)
    phone_evidence = [e for e in result.evidences if e.source == "contact_signal_extraction"]
    assert phone_evidence
    assert all("98765" not in (e.snippet or "") for e in phone_evidence)


@pytest.mark.parametrize("message", [
    "Investment returns are not guaranteed; do not deposit money based on a promise.",
    "Never scan this QR code to receive a refund; contact your bank through its official app.",
    "Never enter your UPI PIN to receive a refund.",
])
def test_safety_warnings_about_investment_and_upi_do_not_score(message):
    result = analyze_message(message)
    assert result.assessment.risk_score == 0


def test_embedded_url_evidence_omits_query_and_fragment_secrets():
    result = analyze_message("Check this link https://paypa1-support.example/login?token=private123#session")
    link_evidence = [e for e in result.evidences if e.source == "embedded_url_analysis"]
    assert link_evidence
    assert all("private123" not in (e.snippet or "") for e in link_evidence)
    assert all("session" not in (e.snippet or "") for e in link_evidence)


def test_embedded_link_source_span_maps_back_to_original_message():
    url = "https://paypa1-support.example/login"
    message = f"   Please check {url}, then continue."
    result = analyze_message(message)
    finding = next(f for f in result.findings if f.rule_id.startswith("MSG.EMBEDDED_URL."))
    assert finding.params["source_span"] == [message.index(url), message.index(url) + len(url)]


def test_courier_delivery_fee_demand_and_sextortion_patterns_are_detected():
    courier = analyze_message(
        "Your parcel is held after a failed delivery. Pay the delivery fee using this link."
    )
    assert "MSG.PAYMENT.COURIER_DELIVERY_FEE" in {
        finding.rule_id for finding in courier.findings
    }
    assert courier.assessment.risk_level in {"medium", "high", "critical"}

    sextortion = analyze_message(
        "I will leak your private images unless you pay me. This is blackmail."
    )
    assert "MSG.OTHER.PRIVATE_IMAGE_BLACKMAIL" in {
        finding.rule_id for finding in sextortion.findings
    }
    assert sextortion.assessment.risk_level in {"medium", "high", "critical"}


def test_sender_request_pressure_and_suspicious_link_receive_composite_weight():
    result = analyze_message(
        "This message is from official bank support. Your account will be suspended "
        "today unless you send us your password immediately. Verify here: "
        "https://paypa1-support.example/login"
    )
    rule_ids = {finding.rule_id for finding in result.findings}
    assert "MSG.COMPOSITE.MULTI_SIGNAL" in rule_ids
    assert result.assessment.score_breakdown[
        "MSG.COMPOSITE.MULTI_SIGNAL"
    ] == 20
    assert any(
        evidence.source == "message_composite_analysis"
        for evidence in result.evidences
    )


def test_strong_sender_and_credential_pair_receives_composite_weight():
    result = analyze_message(
        "This message is from official bank support. Send us your password."
    )
    assert result.assessment.score_breakdown["MSG.COMPOSITE.MULTI_SIGNAL"] == 8


def test_sender_request_and_pressure_triple_receives_composite_weight():
    result = analyze_message(
        "This message is from official bank support. Your account will be suspended "
        "today unless you send us your password immediately."
    )
    assert result.assessment.score_breakdown["MSG.COMPOSITE.MULTI_SIGNAL"] == 14


def test_courier_status_without_payment_or_credential_request_is_not_escalated():
    result = analyze_message(
        "Your parcel delivery was delayed. Track the status in the official courier app."
    )
    assert "MSG.PAYMENT.COURIER_DELIVERY_FEE" not in {
        finding.rule_id for finding in result.findings
    }


@pytest.mark.parametrize(
    "message",
    [
        "Hey mum, I've broken my phone. Please contact my new number on WhatsApp; it's urgent.",
        "Hello mum, my phone is smashed. Please message my new number on WhatsApp.",
        "Hi mum, I'm using a friend's phone because mine is damaged. WhatsApp my new number.",
    ],
)
def test_family_new_number_impersonation_pattern_is_detected(message):
    result = analyze_message(message)
    assert "MSG.IMPERSONATION.FAMILY_NEW_NUMBER_SHIFT" in {
        finding.rule_id for finding in result.findings
    }
    assert result.assessment.risk_score >= 25


@pytest.mark.parametrize(
    "message",
    [
        "Dear customer, your SIM KYC has been suspended. Your SIM will be blocked soon. Call immediately.",
        "Your SIM documents are pending and your mobile service will be deactivated. Please call customer care.",
        "Your mobile number verification has expired and the SIM will be blocked.",
    ],
)
def test_sim_kyc_block_pressure_is_detected(message):
    result = analyze_message(message)
    assert "MSG.URGENCY.SIM_KYC_BLOCK_PRESSURE" in {
        finding.rule_id for finding in result.findings
    }
    assert result.assessment.risk_score >= 25


@pytest.mark.parametrize(
    "message",
    [
        "My mother changed her phone number. I will call her tomorrow.",
        "The carrier confirms your SIM registration is complete. Check the official app.",
        "A school lesson explains how to recognise fake SIM KYC messages.",
    ],
)
def test_new_number_and_sim_rules_do_not_flag_benign_controls(message):
    result = analyze_message(message)
    assert not any(finding.weight > 0 for finding in result.findings)


def test_new_number_without_payment_request_is_not_flagged():
    """A contact update mentioning money in a denial is not a payment demand."""
    result = analyze_message(
        "This is my new number. No money is being requested; please save my contact.",
        "en",
    )
    finding = next(
        (
            item
            for item in result.findings
            if item.rule_id == "MSG.IMPERSONATION.NEW_NUMBER_PAYMENT"
        ),
        None,
    )
    assert finding is None
    assert result.assessment.risk_score < 25
