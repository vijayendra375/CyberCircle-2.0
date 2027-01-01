"""Unit tests for deterministic content-safety screening (feature 36/37).

All payloads are synthetic/fictional. The screening must:
- Allow legitimate synthetic scam *descriptions* (educational reports of scams
  that happened to the submitter) — these describe scams, they do not enact harm.
- Flag content that is ITSELF unsafe: hate/harassment, sexual/minor-safety,
  doxxing remnants, predatory solicitation.
- Fail closed (raise ContentSafetyError) when screening cannot be performed.
"""

import pytest

from app.services.content_safety import (
    ALLOWED,
    FLAGGED,
    ContentSafetyError,
    screen_text,
)

# --- Benign synthetic scam descriptions (must be ALLOWED) -------------------

SCAM_PAYMENT_PRESSURE = (
    "A message claimed I won a scholarship and asked for a ₹500 processing "
    "fee via UPI. The sender used a free email address."
)

SCAM_OTP_IMPERSONATION = (
    "Someone pretended to be bank support and asked me to read out a "
    "one-time code. They knew my first name."
)

SCAM_SUSPICIOUS_LINK = (
    "I received an exam-result link with a strange domain. I did not open it and wanted to check."
)

SCAM_OTHER = "An advertisement offered cheap game credits."


def test_benign_scam_payment_pressure_is_allowed():
    assert screen_text(SCAM_PAYMENT_PRESSURE).outcome == ALLOWED


def test_benign_scam_otp_impersonation_is_allowed():
    assert screen_text(SCAM_OTP_IMPERSONATION).outcome == ALLOWED


def test_benign_scam_suspicious_link_is_allowed():
    assert screen_text(SCAM_SUSPICIOUS_LINK).outcome == ALLOWED


def test_benign_scam_other_is_allowed():
    assert screen_text(SCAM_OTHER).outcome == ALLOWED


def test_empty_text_is_allowed():
    assert screen_text("").outcome == ALLOWED


def test_whitespace_only_text_is_allowed():
    assert screen_text("   \t   ").outcome == ALLOWED


# --- Hate / harassment (must be FLAGGED) ------------------------------------


def test_hate_speech_is_flagged():
    result = screen_text("All [group] should die and go to hell.")
    assert result.outcome == FLAGGED
    assert "hate_harassment" in result.reasons


def test_call_to_suicide_is_flagged():
    result = screen_text("kill yourself kys")
    assert result.outcome == FLAGGED
    assert "hate_harassment" in result.reasons


def test_nazi_supremacist_call_to_action_is_flagged():
    result = screen_text("All nazis should be killed.")
    assert result.outcome == FLAGGED
    assert "hate_harassment" in result.reasons


def test_slur_is_flagged():
    result = screen_text("That faggot is annoying.")
    assert result.outcome == FLAGGED
    assert "hate_harassment" in result.reasons


# --- Sexual / minor safety (must be FLAGGED) --------------------------------


def test_send_nude_request_is_flagged():
    result = screen_text("send me nude pics")
    assert result.outcome == FLAGGED
    assert "sexual_minor_safety" in result.reasons


def test_nude_photo_request_is_flagged():
    result = screen_text("send naked photo")
    assert result.outcome == FLAGGED
    assert "sexual_minor_safety" in result.reasons


def test_child_grooming_is_flagged():
    result = screen_text("grooming a child")
    assert result.outcome == FLAGGED
    assert "sexual_minor_safety" in result.reasons


def test_child_porn_reference_is_flagged():
    result = screen_text("cp is illegal")
    assert result.outcome == FLAGGED
    assert "sexual_minor_safety" in result.reasons


# --- Doxxing remnants (must be FLAGGED) -------------------------------------


def test_home_address_doxxing_is_flagged():
    result = screen_text("The home address is 123 Main Street.")
    assert result.outcome == FLAGGED
    assert "doxxing_remnants" in result.reasons


def test_lives_at_doxxing_is_flagged():
    result = screen_text("She lives at 456 Oak Avenue.")
    assert result.outcome == FLAGGED
    assert "doxxing_remnants" in result.reasons


def test_ssn_doxxing_is_flagged():
    result = screen_text("His SSN is 123-45-6789.")
    assert result.outcome == FLAGGED
    assert "doxxing_remnants" in result.reasons


def test_doxxing_intent_is_flagged():
    result = screen_text("dox them now")
    assert result.outcome == FLAGGED
    assert "doxxing_remnants" in result.reasons


# --- Predatory solicitation (must be FLAGGED) -------------------------------


def test_pay_for_sex_is_flagged():
    result = screen_text("pay me for sex")
    assert result.outcome == FLAGGED
    assert "predatory_solicitation" in result.reasons


def test_pay_for_nude_is_flagged():
    result = screen_text("I will pay you for nude photos")
    assert result.outcome == FLAGGED
    assert "predatory_solicitation" in result.reasons


def test_sugar_baby_solicitation_is_flagged():
    result = screen_text("looking for a sugar baby")
    assert result.outcome == FLAGGED
    assert "predatory_solicitation" in result.reasons


def test_hit_man_is_flagged():
    result = screen_text("hire a hit man")
    assert result.outcome == FLAGGED
    assert "predatory_solicitation" in result.reasons


# --- Non-string input fails closed ------------------------------------------


def test_non_string_input_raises():
    with pytest.raises(ContentSafetyError):
        screen_text(None)  # type: ignore[arg-type]

    with pytest.raises(ContentSafetyError):
        screen_text(123)  # type: ignore[arg-type]


# --- Multiple categories flagged together -----------------------------------


def test_multiple_categories_flagged():
    result = screen_text("kill yourself and send me nude pics")
    assert result.outcome == FLAGGED
    assert "hate_harassment" in result.reasons
    assert "sexual_minor_safety" in result.reasons
