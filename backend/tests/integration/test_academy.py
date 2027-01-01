"""Integration tests: Academy API (Phase 4, features 27-32 backend core).

Security-critical invariants under test:
- correct_option / explanation NEVER appear in any GET response;
- grading is server-side and attempts are owner-scoped;
- English-only: Hindi rows are never returned (D-024);
- auth (401), CSRF (403), validation (422), unknown ids (404 envelope).
"""

import pytest
from sqlalchemy import select

from app.models.enums import Language
from app.models.learning import Lesson, QuizAttempt, QuizQuestion
from conftest import API


def _walk_keys(obj):
    """Yield every key in a JSON-like structure (for leak walking)."""
    if isinstance(obj, dict):
        for key, value in obj.items():
            yield key
            yield from _walk_keys(value)
    elif isinstance(obj, list):
        for item in obj:
            yield from _walk_keys(item)


@pytest.fixture
def english_question(app):
    with app.state.db.session() as db:
        return db.scalar(
            select(QuizQuestion)
            .where(QuizQuestion.language == Language.en)
            .order_by(QuizQuestion.id)
        )


# --------------------------------------------------------------------------- #
# Auth / CSRF
# --------------------------------------------------------------------------- #

def test_academy_requires_authentication(anon):
    assert anon.get(f"{API}/academy/lessons").status_code == 401
    assert anon.get(f"{API}/academy/quiz").status_code == 401
    assert anon.get(f"{API}/acade¶»§q«^