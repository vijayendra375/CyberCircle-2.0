"""Regression tests for conservative detection of common phishing message families."""

import pytest

from app.services.detection import analyze_message

NEW_RULE_IDS = {
    "MSG.URGENCY.BANK_PAN_ACCOUNT_CLOSURE",
    "MSG.PHISHING.BANK_SECURITY_RESTORE_LINK",
    "MSG.PHISHING.COURIER_ADDRESS_VERIFICATION",
    "MSG.PHISHING.GOVERNMENT_REFUND_IDENTITY_LINK",
    "MSG.URGENCY.TELECOM_ACCOUNT_SUSPENSION_LINK",
}


@pytest.mark.parametrize(
    ("message", "rule_id"),
    [
        (
            "SBI YONO account will be closed. Click the link to update your PAN card number.",
            "MSG.URGENCY.BANK_PAN_ACCOUNT_CLOSURE",
        ),
        (
            "Paytm KYC has been suspended; your account will be blocked within 24 hours.",
            "MSG.URGENCY.BANK_PAN_ACCOUNT_CLOSURE",
        ),
        (
            "ONLINE CHASE security update requested. Please log in to restore your account.",
            "MSG.PHISHING.BANK_SECURITY_RESTORE_LINK",
        ),
        (
            "USPS package could not be delivered because the address is incomplete. Confirm your address using this link.",
            "MSG.PHISHING.COURIER_ADDRESS_VERIFICATION",
        ),
        (
            "IRS tax refund cannot be processed because identity information is incomplete. Verify details using this link.",
            "MSG.PHISHING.GOVERNMENT_REFUND_IDENTITY_LINK",
        ),
        (
            "Important upgrade on your mobile account. Follow this link or service may be suspended.",
            "MSG.URGENCY.TELECOM_ACCOUNT_SUSPENSION_LINK",
        ),
    ],
)
def test_detects_additional_phishing_families(message: str, rule_id: str) -> None:
    result = analyze_message(message, "en")
    assert rule_id in {finding.rule_id for finding in result.findings}


@pytest.mark.parametrize(
    "message",
    [
        "SBI branch notice: bring your PAN card to the branch for a routine KYC update.",
        "Chase security alert: a transaction was declined. Open the official app directly.",
        "Your USPS package was delivered. Track it in the official app.",
        "Your IRS tax refund was processed. Check status through the official site you type yourself.",
        "Your mobile plan upgrade is complete. Service remains active; view details in the app.",
    ],
)
def test_benign_notifications_do_not_trigger_new_phishing_rules(message: str) -> None:
    result = analyze_message(message, "en")
    assert not (NEW_RULE_IDS & {finding.rule_id for finding in result.findings})
