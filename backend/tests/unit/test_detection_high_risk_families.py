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
    "The university invited a bank representative to explain account servic¶»§q«^