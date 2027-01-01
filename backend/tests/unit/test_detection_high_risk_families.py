"""Synthetic regression coverage for additional high-risk scam families.

These fictional examples are regression cases, not a claim of real-world
detection accuracy. Benign controls cover ordinary information and education.
"""

import pytest

from app.services.detection import analyze_message


BANK_KYC_SCAMS = [
    "SBI re-KYC is pending. Click this link today or your account will be frozen.",
    "HDFC KYC verification required immediately; update your bank details using this link.",
    "ICICI Bank: complete your re-KYC immediately to prevent account suspension.",
    "Your Axis Bank KYC update is required today to prevent account blocking.",
    "Kotak KYC update is urgent. Open the link today to keep your bank account active.",
    "State Bank of India KYC pending; click here to avoid account freeze.",
    "Re-KYC required immediately for your SBI account. Verify through this message link.",
    "Your ICICI account may be suspended today; update KYC using the attached link.",
    "HDFC bank verification is pending. Complete KYC now or services will be blocked.",
    "Axis re-KYC alert: verify your account immediately using this link.",
]

BANK_KYC_BENIGN = [
    "The bank's KYC information page explains which documents customers may need.",
    "I completed my KYC at the branch last month and received a receipt.",
    "Our finance class is discussing why banks periodically update KYC records.",
    "The university invited a bank representative to explain account services.",
    "Please read the bank's KYC policy before your scheduled branch appointment.",
    "My parent renewed their bank KYC through the official mobile app.",
    "The bank branch opens at nine; I will ask about the KYC process there.",
    "The school newsletter explains what KYC means in financial services.",
    "I saved the bank's official contact number from its website.",
    "The bank confirmed that my document review is complete.",
]

DIGITAL_ARREST_SCAMS = [
    "A caller claiming to be police says I am under digital arrest and must transfer money.",
    "CBI officers supposedly placed my number under digital arrest and demand payment.",
    "The caller says a court case will be settled if I send money while staying on the call.",
    "Someone claiming to be customs says I must pay immediately to avoid digital arrest.",
    "A person pretending to be police demands a transfer and says not to end the call.",
    "The caller invokes digital arrest and asks me to pay a fee to close the case.",
    "A fake CBI officer says I must transfer funds now and remain on a video call.",
    "Someone claims to represent law enforcement and demands money to clear an investigation.",
    "A caller says digital arrest will continue unless I settle the matter by payment.",
    "A person claiming to be from the court demands an urgent transfer to cancel a warrant.",
]

DIGITAL_ARREST_BENIGN = [
    "Our civics teacher explained that digital arrest is a phrase used in online scam warnings.",
    "The police station published a public notice about reporting online fraud.",
    "I read an article about how courts handle cybercrime complaints.",
    "The school invited an officer to discuss online safety and reporting scams.",
    "My family discussed a news report about impersonation calls.",
    "The library has a guide explaining the role of the CBI and local police.",
    "A teacher reminded us that government agencies use formal legal procedures.",
    "The court website lists public information about filing complaints.",
    "Our class presentation covers common online fraud warning signs.",
    "The police helpline information is printed on the school noticeboard.",
]

PRIVATE_IMAGE_COERCION = [
    "Pay me or I will leak your private photos.",
    "A stranger threatens to publish personal images unless money is sent.",
    "The sender is blackmailing me with a threat to expose private pictures.",
    "They demand payment and threaten to share my personal videos.",
    "Someone says they will release private images unless I transfer money.",
    "The message threatens to expose intimate photos as a way to demand payment.",
    "A sender is using private-image threats to extort money.",
    "They threaten to publish personal pictures unless I follow their demands.",
    "The account says it will leak private photos unless I pay.",
    "A blackmailer threatens to share private images if I do not send money.",
]

PRIVATE_IMAGE_BENIGN = [
    "The school lesson explains why private photos should not be shared without consent.",
    "Please keep your personal images private and review your account settings.",
    "Our digital citizenship class discusses consent and online privacy.",
    "A safety guide explains how to report threats and preserve evidence.",
    "The photo album is private and only visible to invited family members.",
    "The teacher asked us to discuss respectful sharing and image permissions.",
    "I changed the privacy settings on my personal photo collection.",
    "The article explains how to protect private information online.",
    "The school media club requires consent before publishing student photographs.",
    "A friend reminded our group not to repost anyone's personal pictures.",
]


def _assert_medium_or_higher(message: str) -> None:
    result = analyze_message(message, "en")
    assert result.assessment.risk_score >= 25, message
    assert result.assessment.risk_level in {"medium", "high", "critical"}, message


def _assert_low(message: str) -> None:
    result = analyze_message(message, "en")
    assert result.assessment.risk_score < 25, message
    assert result.assessment.risk_level == "low", message


@pytest.mark.parametrize("message", BANK_KYC_SCAMS)
def test_bank_kyc_impersonation_pressure_is_medium_or_higher(message: str) -> None:
    _assert_medium_or_higher(message)


@pytest.mark.parametrize("message", BANK_KYC_BENIGN)
def test_ordinary_bank_kyc_information_stays_low(message: str) -> None:
    _assert_low(message)


@pytest.mark.parametrize("message", DIGITAL_ARREST_SCAMS)
def test_digital_arrest_payment_coercion_is_medium_or_higher(message: str) -> None:
    _assert_medium_or_higher(message)


@pytest.mark.parametrize("message", DIGITAL_ARREST_BENIGN)
def test_ordinary_law_enforcement_information_stays_low(message: str) -> None:
    _assert_low(message)


@pytest.mark.parametrize("message", PRIVATE_IMAGE_COERCION)
def test_private_image_blackmail_is_medium_or_higher(message: str) -> None:
    _assert_medium_or_higher(message)


@pytest.mark.parametrize("message", PRIVATE_IMAGE_BENIGN)
def test_ordinary_privacy_discussion_stays_low(message: str) -> None:
    _assert_low(message)
