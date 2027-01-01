"""Regression tests for task, internship-deposit and OTP-return scam families.

All examples are fictional and synthetic. They are regression cases, not a
claim of real-world accuracy. Benign controls deliberately include similar
vocabulary to guard against broad keyword-only matching.
"""

import pytest

from app.services.detection import analyze_message


TASK_SCAMS = [
    "Earn 2,000 rupees daily by liking products. Join our Telegram task group to start.",
    "Get paid for five-star reviews; move to WhatsApp for the daily task list.",
    "Easy daily income for rating products. Continue on Telegram to receive tasks.",
    "Like and review items for guaranteed earnings; our recruiter will add you to WhatsApp.",
    "Complete simple product-rating tasks for money. Message our Telegram coordinator.",
    "Earn per review with no experience. Join the WhatsApp task channel for assignments.",
    "We pay daily for liking posts and reviewing products. Switch to Telegram now.",
    "Make money completing online tasks and ratings; continue with our WhatsApp admin.",
    "Daily earnings are available for product likes. Telegram is where tasks are assigned.",
    "Get paid to review products from home; join our Telegram group for the next steps.",
]

TASK_BENIGN = [
    "Our class uses a Telegram group to share homework reminders.",
    "Please review the product design in the team document; no payment is involved.",
    "The school media club posts daily tasks in WhatsApp.",
    "I liked your review of the science project.",
    "The teacher assigned product research as today's homework.",
    "Our volunteer group shares community tasks on Telegram without offering paid work.",
    "The internship coordinator uses WhatsApp only to announce interview schedules.",
    "Please rate the workshop after attending; this is optional feedback.",
    "The project team will review daily progress in the class group.",
    "A friend sent me a product review to read; there is no job or earning offer.",
]

INTERNSHIP_SCAMS = [
    "Your internship is confirmed. Pay a refundable security deposit before joining.",
    "Selected interns must submit a refundable training deposit to receive the offer letter.",
    "Pay the internship registration fee today; it will be refunded after your first month.",
    "A refundable seat-blocking deposit is required to secure this internship.",
    "Send the internship processing fee to activate your placement.",
    "Your remote internship starts after you pay the refundable equipment deposit.",
    "The recruiter requires a security deposit before releasing your internship agreement.",
    "Pay a refundable verification charge to confirm your internship position.",
    "Internship candidates must recharge their account before tasks can be assigned.",
    "Your internship offer is ready; transfer the refundable onboarding deposit to proceed.",
]

INTERNSHIP_BENIGN = [
    "The university internship application is free and closes next Friday.",
    "Your internship interview is confirmed for Monday; no payment is required.",
    "The internship office will verify your documents through the university portal.",
    "Congratulations on your internship selection. Please read the attached unpaid offer details.",
    "The company provides a refundable laptop deposit only through its documented employee policy after joining.",
    "Our career centre shared an internship registration form; it does not request money.",
    "Please bring your ID to the internship orientation.",
    "The internship stipend will be paid monthly after you start.",
    "The school is hosting an internship information session on Thursday.",
    "Your internship application has been received; check the official portal for updates.",
]

OTP_RETURN_SCAMS = [
    "I sent you an OTP by mistake. Forward the code back to me.",
    "A verification code came to your phone accidentally; send it back please.",
    "Wrong number, I triggered a login code. Read the OTP to me so I can cancel it.",
    "The code was sent to you by mistake. Reply with the numbers.",
    "Please forward the one-time password that just arrived; it was meant for my phone.",
    "I accidentally used your number. Send me the verification code to reverse it.",
    "Can you tell me the OTP you received? It was sent by mistake.",
    "I entered your number accidentally; share the code so I can finish signing in.",
    "The login code went to you instead of me. Forward it immediately.",
    "Sorry, the OTP was sent to your phone by mistake. Send it here.",
]

OTP_BENIGN = [
    "Your OTP is 123456. Do not share it with anyone.",
    "A sign-in code was sent to your phone. If you did not request it, ignore this message.",
    "Never forward a verification code, even if someone says it was sent by mistake.",
    "Your one-time password expires in five minutes; use it only in the app you opened.",
    "I received a login code I did not request, so I will ignore it.",
    "The bank will never ask you to read out or forward an OTP.",
    "Please do not send me the code; I did not request a login.",
    "Your verification code is ready. Enter it only on the official website you opened.",
    "If an OTP arrives unexpectedly, do not share it with anyone.",
    "I got an OTP notification; I will not forward it.",
]


@pytest.mark.parametrize("message", TASK_SCAMS)
def test_paid_task_and_messaging_migration_scam_is_medium_or_higher(message):
    result = analyze_message(message, "en")
    assert result.assessment.risk_score >= 25, message
    assert result.assessment.risk_level in {"medium", "high", "critical"}, message


@pytest.mark.parametrize("message", TASK_BENIGN)
def test_task_or_messaging_mentions_alone_stay_low(message):
    result = analyze_message(message, "en")
    assert result.assessment.risk_score < 25, message
    assert result.assessment.risk_level == "low", message


@pytest.mark.parametrize("message", INTERNSHIP_SCAMS)
def test_internship_refundable_deposit_scam_is_medium_or_higher(message):
    result = analyze_message(message, "en")
    assert result.assessment.risk_score >= 25, message
    assert result.assessment.risk_level in {"medium", "high", "critical"}, message


@pytest.mark.parametrize("message", INTERNSHIP_BENIGN)
def test_legitimate_internship_information_stays_low(message):
    result = analyze_message(message, "en")
    assert result.assessment.risk_score < 25, message
    assert result.assessment.risk_level == "low", message


@pytest.mark.parametrize("message", OTP_RETURN_SCAMS)
def test_accidental_otp_return_request_is_medium_or_higher(message):
    result = analyze_message(message, "en")
    assert result.assessment.risk_score >= 25, message
    assert result.assessment.risk_level in {"medium", "high", "critical"}, message


@pytest.mark.parametrize("message", OTP_BENIGN)
def test_genuine_otp_notice_and_safety_warning_stay_low(message):
    result = analyze_message(message, "en")
    assert result.assessment.risk_score < 25, message
    assert result.assessment.risk_level == "low", message
