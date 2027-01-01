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
    "I¶»§q«^