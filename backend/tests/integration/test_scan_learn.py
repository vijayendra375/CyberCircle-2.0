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
        assert slug in en_slugs, f"mapped lesson '{slug}' is not an English lesson"
    assert GENERAL_LESSON_SLUG in en_slugs


def test_learn_mapping_dedup_and_cap():
    """Iterating all categories in order yields <= MAX_LEARN lessons/topics."""
    slugs: list[str] = []
    topics: list[str] = []
    for category in FindingCategory:
        slug, topic = CATEGORY_LESSON_MAP[category]
        if slug not in slugs and len(slugs) < MAX_LEARN_LESSONS:
            slugs.append(slug)
        if topic not in topics and len(topics) < MAX_LEARN_LESSONS:
            topics.append(topic)
    assert 1 <= len(slugs) <= MAX_LEARN_LESSONS
    assert 1 <= len(topics) <= MAX_LEARN_LESSONS


# --------------------------------------------------------------------------- #
# Endpoint behaviour
# --------------------------------------------------------------------------- #

def test_learn_requires_authentication(anon):
    assert anon.get(f"{API}/scans/1/learn").status_code == 401


def test_learn_is_owner_only(student, parent):
    scan_id = _create_message(student, SUSPICIOUS)
    assert parent.get(f"{API}/scans/{scan_id}/learn").status_code == 404
    assert parent.get(f"{API}/scans/999999/learn").status_code == 404


def test_learn_for_suspicious_scan(student):
    scan_id = _create_message(student, SUSPICIOUS)
    body = student.get(f"{API}/scans/{scan_id}/learn").json()
    assert body["scan_id"] == scan_id
    assert body["general"] is False
    assert body["categories"], "suspicious scan must have categories"
    assert 1 <= len(body["lessons"]) <= MAX_LEARN_LESSONS
    assert len(body["quiz_topics"]) <= MAX_LEARN_LESSONS
    for lesson in body["lessons"]:
        assert lesson["slug"].endswith("-en")
        assert lesson["title"]
        assert lesson["status"] in {"not_started", "in_progress", "completed"}


def test_learn_for_clean_scan_is_general(student):
    scan_id = _create_message(student, CLEAN)
    body = student.get(f"{API}/scans/{scan_id}/learn").json()
    assert body["general"] is True
    assert body["categories"] == []
    assert [lesson["slug"] for lesson in body["lessons"]] == [GENERAL_LESSON_SLUG]


def test_learn_is_deterministic(student):
    scan_id = _create_message(student, SUSPICIOUS)
    first = student.get(f"{API}/scans/{scan_id}/learn").json()
    second = student.get(f"{API}/scans/{scan_id}/learn").json()
    assert first == second