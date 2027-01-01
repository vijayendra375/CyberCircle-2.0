"""Integration + content tests for Academy Phase 4 (A1, A4, A5, A6).

Covers: content quality/idempotency (A1), the transparent adaptive quiz
rules (A4), scenario challenges running the REAL deterministic engine with
bounded, non-stored learner input (A5), and revision areas in progress
(A6). Test data is fictional (*.test / *.example only).
"""

import re

from sqlalchemy import func, select

from app.academy.content import ACADEMY_LESSONS, ACADEMY_QUESTIONS
from app.academy.scenarios import load_scenarios
from app.academy.seed_content import ensure_all
from app.models.enums import Language
from app.models.learning import Lesson, QuizAttempt, QuizQuestion
from app.models.scan import Scan
from app.models.user import User
from conftest import API, ApiClient

DEVANAGARI = re.compile(r"[\u0900-\u097F]")
PAYMENT_SCAM = "Pay a Rs 50 fee now to unlock your Rs 50,000 prize today only."


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #

class FreshUser:
    """A brand-new account (no scans, no attempts) for adaptive-rule tests."""

    def __init__(self, http, app):
        self.api = ApiClient(http)
        self.app = app

    def register(self, email: str = "fresh.learner@example.org") -> None:
        response = self.api.http.post(
            f"{API}/auth/register",
            json={
                "email": email,
                "password": "FreshLearner!20¶»§q«^