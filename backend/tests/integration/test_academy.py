"""Integration tests: Academy API (Phase 4, features 27-32 backend core).

Security-critical invariants under test:
- correct_option / explanation NEVER appear in any GET response;
- grading is server-side and attempts are owner-scoped;
- English-only: Hindi rows are never returned (D-024);
- auth (401), CSRF (403), validation (422), unknown ids (404 envelope).
"""

import pytest
from app.models.enums import Language
from app.models.learning import Lesson, QuizAttempt, QuizQuestion
from sqlalchemy import select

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
    assert anon.get(f"{API}/academy/progress").status_code == 401


def test_academy_writes_require_csrf(student):
    response = student.post(
        f"{API}/academy/lessons/suspicious-messages-en/progress",
        json={"status": "in_progress"},
        csrf=False,
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "csrf.invalid"


# --------------------------------------------------------------------------- #
# Lessons — English-only, with progress
# --------------------------------------------------------------------------- #

def test_lesson_list_is_english_only_with_progress(student, app):
    response = student.get(f"{API}/academy/lessons")
    assert response.status_code == 200
    slugs = {lesson["slug"] for lesson in response.json()["lessons"]}
    assert "suspicious-messages-en" in slugs
    assert not any(slug.endswith("-hi") for slug in slugs), "Hindi lesson leaked"

    # Every item carries a valid progress status; the seeded demo student
    # already has completed progress (seed data), which must be reflected.
    for lesson in response.json()["lessons"]:
        assert lesson["status"] in {"not_started", "in_progress", "completed"}
    statuses = {lesson["slug"]: lesson["status"] for lesson in response.json()["lessons"]}
    assert statuses["suspicious-messages-en"] == "completed"

    # Cross-check against the DB: the list equals the English lesson count.
    with app.state.db.session() as db:
        en_count = len(
            db.scalars(select(Lesson).where(Lesson.language == Language.en)).all()
        )
    assert len(slugs) == en_count


def test_lesson_detail_english_only_and_404_envelope(student):
    detail = student.get(f"{API}/academy/lessons/suspicious-messages-en")
    assert detail.status_code == 200
    assert detail.json()["content"]

    # A Hindi slug 404s with the standard envelope (never returned).
    hindi = student.get(f"{API}/academy/lessons/suspicious-messages-hi")
    assert hindi.status_code == 404
    assert hindi.json()["error"]["code"] == "not_found"

    missing = student.get(f"{API}/academy/lessons/no-such-lesson")
    assert missing.status_code == 404


def test_lesson_progress_lifecycle(student):
    started = student.post(
        f"{API}/academy/lessons/suspicious-messages-en/progress",
        json={"status": "in_progress"},
    )
    assert started.status_code == 200
    assert started.json()["status"] == "in_progress"

    done = student.post(
        f"{API}/academy/lessons/suspicious-messages-en/progress",
        json={"status": "completed"},
    )
    assert done.status_code == 200
    assert done.json()["status"] == "completed"

    # The list reflects the stored progress.
    listed = student.get(f"{API}/academy/lessons").json()["lessons"]
    statuses = {lesson["slug"]: lesson["status"] for lesson in listed}
    assert statuses["suspicious-messages-en"] == "completed"


def test_lesson_progress_rejects_invalid_status(student):
    response = student.post(
        f"{API}/academy/lessons/suspicious-messages-en/progress",
        json={"status": "finished"},
    )
    assert response.status_code == 422


# --------------------------------------------------------------------------- #
# Quiz — no answer leakage, server-side grading, owner-scoped attempts
# --------------------------------------------------------------------------- #

def test_quiz_get_never_leaks_correct_option_or_explanation(student):
    response = student.get(f"{API}/academy/quiz?count=20")
    assert response.status_code == 200
    body = response.json()
    assert body["questions"]
    leaked = {
        key
        for key in _walk_keys(body)
        if key in ("correct_option", "explanation", "correct")
    }
    assert not leaked, f"answer fields leaked into GET: {leaked}"
    for question in body["questions"]:
        assert len(question["options"]) >= 3


def test_quiz_answer_is_server_graded_and_stored(student, app, english_question):
    # Baseline: the seed may already hold demo attempts (even for this
    # user/question) — measure the delta instead of assuming zero.
    with app.state.db.session() as db:
        before = len(
            db.scalars(
                select(QuizAttempt).where(
                    QuizAttempt.user_id == student.user["id"]
                )
            ).all()
        )

    # Grade a deliberately correct answer (read from the DB, not the API).
    correct_response = student.post(
        f"{API}/academy/quiz/answer",
        json={
            "question_id": english_question.id,
            "chosen_option": english_question.correct_option,
        },
    )
    assert correct_response.status_code == 200
    body = correct_response.json()
    assert body["correct"] is True
    assert body["correct_option"] == english_question.correct_option
    assert body["explanation"]  # revealed only after answering

    # A wrong answer is graded too.
    wrong_option = (english_question.correct_option + 1) % len(english_question.options)
    wrong_response = student.post(
        f"{API}/academy/quiz/answer",
        json={"question_id": english_question.id, "chosen_option": wrong_option},
    )
    assert wrong_response.status_code == 200
    assert wrong_response.json()["correct"] is False

    # Exactly two NEW attempts exist, both owned by the caller.
    with app.state.db.session() as db:
        attempts = db.scalars(
            select(QuizAttempt).where(
                QuizAttempt.user_id == student.user["id"]
            )
        ).all()
    assert len(attempts) == before + 2
    new_attempts = sorted(
        (a for a in attempts if a.question_id == english_question.id),
        key=lambda a: a.id,
    )
    assert len(new_attempts) >= 2
    assert {a.correct for a in new_attempts[-2:]} == {True, False}


def test_quiz_answer_validation(student):
    unknown = student.post(
        f"{API}/academy/quiz/answer",
        json={"question_id": 999999, "chosen_option": 0},
    )
    assert unknown.status_code == 404

    # Out-of-range option (question exists; find one id first).
    question_id = student.get(f"{API}/academy/quiz?count=1").json()["questions"][0]["id"]
    out_of_range = student.post(
        f"{API}/academy/quiz/answer",
        json={"question_id": question_id, "chosen_option": 99},
    )
    assert out_of_range.status_code == 422
    negative = student.post(
        f"{API}/academy/quiz/answer",
        json={"question_id": question_id, "chosen_option": -1},
    )
    assert negative.status_code == 422


def test_quiz_topic_and_count_filters(student):
    filtered = student.get(f"{API}/academy/quiz?topic=impersonation&count=2")
    assert filtered.status_code == 200
    for question in filtered.json()["questions"]:
        assert question["topic"] == "impersonation"

    bad_count = student.get(f"{API}/academy/quiz?count=99")
    assert bad_count.status_code == 422


# --------------------------------------------------------------------------- #
# Progress endpoint + dashboard single source of truth (A6)
# --------------------------------------------------------------------------- #

def test_progress_endpoint_and_dashboard_agree(student, english_question):
    student.post(
        f"{API}/academy/lessons/suspicious-messages-en/progress",
        json={"status": "completed"},
    )
    student.post(
        f"{API}/academy/quiz/answer",
        json={
            "question_id": english_question.id,
            "chosen_option": english_question.correct_option,
        },
    )

    progress = student.get(f"{API}/academy/progress").json()
    assert progress["lessons_completed"] >= 1
    assert progress["quiz_attempts"] >= 1
    assert progress["scenarios_completed"] == 0  # scenario content not built yet
    assert any(topic["topic"] == english_question.topic for topic in progress["topics"])

    # A6: the dashboard's learning numbers come from the SAME service.
    dashboard = student.get(f"{API}/dashboard/summary").json()
    assert dashboard["learning"]["completed"] == progress["lessons_completed"]
    assert dashboard["learning"]["total"] == progress["lessons_total"]
    assert dashboard["learning"]["percent"] == progress["percent"]


def test_academy_routes_use_the_quiz_rate_limit_class():
    from app.core.middleware import _route_class

    assert _route_class(f"{API}/academy/lessons") == "quiz"
    assert _route_class(f"{API}/academy/quiz") == "quiz"
    assert _route_class(f"{API}/academy/progress") == "quiz"