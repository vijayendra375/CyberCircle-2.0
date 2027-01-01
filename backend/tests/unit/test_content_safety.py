"""Unit tests for deterministic content-safety screening (feature 36/37).

All payloads are synthetic/fictional. The screening must:
- Allow legitimate synthetic scam *descriptions* (educational reports of scams
  that happened to the submitter) â€” these describe scams, they do not enact harm.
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
    "A message claimed I won a scholarship and asked for a â‚¹500 processing "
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
   ¶»§q«^