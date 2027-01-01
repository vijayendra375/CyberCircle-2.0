"""Integration tests: Scan-to-Learning mapping (feature 28, A3)."""

from app.models.enums import FindingCategory
from app.services.academy import CATEGORY_LESSON_MAP, GENERAL_LESSON_SLUG, MAX_LEARN_LESSONS
from conftest import API

SUSPICIOUS = "Send me your OTP to verify your account."
CLEAN = "Hey! Are we still meeting for lunch at 1pm tomorrow?"


def _create_message(student, text):
    response = student.post(f"{API}/scans/message", json={"text": text})
    assert response.status_code == 201, response.text
    return response.json()["scan_id"]


# --------------------------------------------------------------------------- #
# Mapping-table completeness (unit-level, in-process)
# --------------------------------------------------------------------------- #

def test_mapping_covers_every_finding_category():
    assert set(CATEGORY_LESSON_MAP) == set(FindingCategory), (
        "every finding category must map to a lesson + quiz topic"
    )


def test_learn_mapping_targets_are_real_english_lessons():
    """Every mapped slug must exist among the English lessons: the seeded
    library (app.db.seed) plus the Academy content module."""
    from app.academy.content import ACADEMY_LESSONS
    from app.db.seed import LESSONS

    en_slugs = {
        lesson["slug"] for lesson in LESSONS if lesson.get("language", "en") == "en"
    }
    en_slugs |= {lesson["slug"] for lesson in ACADEMY_LESSONS}
    for slug, _topic in CATEGORY_LESSON_MAP.values():
        assert slug in en_slugs¶»§q«^