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
                "password": "FreshLearner!2026",
                "display_name": "Fresh Learner",
            },
        )
        assert response.status_code == 202, response.text
        # Simulate completed email verification so the account can log in.
        with self.app.state.db.session() as db:
            user = db.scalar(select(User).where(User.email == email))
            assert user is not None
            user.is_verified = True
            db.commit()
        login = self.api.http.post(
            f"{API}/auth/login",
            json={"email": email, "password": "FreshLearner!2026"},
        )
        assert login.status_code == 200, login.text
        self.api._remember(login.json())


def _insert_attempts(app, user_id: int, topic: str, correct_flags: list[bool]) -> int:
    """Insert attempts directly (newest last) and return the question's difficulty."""
    with app.state.db.session() as db:
        question = db.scalars(
            select(QuizQuestion).where(
                QuizQuestion.topic == topic, QuizQuestion.language == Language.en
            )
        ).all()[0]
        difficulty = question.difficulty
        for correct in correct_flags:
            chosen = question.correct_option if correct else (
                question.correct_option + 1
            ) % len(question.options)
            db.add(
                QuizAttempt(
                    user_id=user_id,
                    question_id=question.id,
                    chosen_option=chosen,
                    correct=correct,
                )
            )
        db.commit()
    return difficulty


# --------------------------------------------------------------------------- #
# A1 — content quality
# --------------------------------------------------------------------------- #

def test_lessons_are_substantial_english_and_fictional():
    assert len(ACADEMY_LESSONS) >= 2  # the two new dedicated lessons
    for lesson in ACADEMY_LESSONS:
        words = len(lesson["content"].split())
        assert 250 <= words <= 450, f"{lesson['slug']}: {words} words"
        assert lesson["objectives"], "lesson must state objectives"
        assert not DEVANAGARI.search(lesson["content"]), "English-only lesson"
        assert lesson["language"] == "en"
        # Fictional examples only: any domain-like token uses reserved TLDs,
        # except the two real shortener BRAND references (category examples;
        # every path shown for them is fictional).
        allowed_brand_refs = {"bit.ly", "tinyurl.com"}
        for domain in re.findall(r"[a-z0-9.-]+\.(?:com|net|org|example|test)", lesson["content"]):
            assert domain.endswith((".example", ".test")) or domain in allowed_brand_refs, domain


def test_questions_are_well_formed_english():
    assert len(ACADEMY_QUESTIONS) >= 24
    for question in ACADEMY_QUESTIONS:
        assert len(question["options"]) >= 3
        assert 0 <= question["correct_option"] < len(question["options"])
        assert question["explanation"].strip()
        assert question["difficulty"] in (1, 2, 3)
        assert not DEVANAGARI.search(question["prompt"])
        assert not DEVANAGARI.search(" ".join(question["options"]))


def test_seeding_is_idempotent_and_reaches_library_targets(app):
    with app.state.db.session() as db:
        before_lessons = db.scalar(
            select(func.count(Lesson.id)).where(Lesson.language == Language.en)
        )
        before_questions = db.scalar(
            select(func.count(QuizQuestion.id)).where(
                QuizQuestion.language == Language.en
            )
        )
        ensure_all(db)  # first run seeds the missing content
        second = ensure_all(db)
        # Re-running must create nothing new (idempotent).
        assert second["lessons"][0] == 0
        assert second["questions"][0] == 0
        assert second["scenario_lessons"][0] == 0

        after_lessons = db.scalar(
            select(func.count(Lesson.id)).where(Lesson.language == Language.en)
        )
        after_questions = db.scalar(
            select(func.count(QuizQuestion.id)).where(
                QuizQuestion.language == Language.en
            )
        )
        # Targets: >= 8 English lessons, >= 30 questions (seed 7+6 + 2+24).
        assert after_lessons >= 8
        assert after_questions >= 30
        # The first run actually added the Academy content.
        assert after_lessons - before_lessons >= 2
        assert after_questions - before_questions >= 24
        # Scenario lessons exist with module "scenario".
        scenario_count = db.scalar(
            select(func.count(Lesson.id)).where(Lesson.module == "scenario")
        )
        assert scenario_count == 6


# --------------------------------------------------------------------------- #
# A4 — adaptive selection (deterministic branches)
# --------------------------------------------------------------------------- #

def test_adaptive_default_is_unseen_first_and_deterministic(client, app):
    fresh = FreshUser(client, app)
    fresh.register()
    first = fresh.api.get(f"{API}/academy/quiz?count=5").json()
    assert first["adaptive"] is True
    assert first["selection"]["rationale"]
    ids = [q["id"] for q in first["questions"]]
    assert len(ids) == 5
    # Deterministic: an identical call yields the identical sequence.
    second = fresh.api.get(f"{API}/academy/quiz?count=5").json()
    assert [q["id"] for q in second["questions"]] == ids


def test_adaptive_prioritises_recent_scan_topic(client, app):
    fresh = FreshUser(client, app)
    fresh.register()
    scan_response = fresh.api.post(f"{API}/scans/message", json={"text": PAYMENT_SCAM})
    assert scan_response.status_code == 201
    body = fresh.api.get(f"{API}/academy/quiz?count=3").json()
    selection = body["selection"]
    assert "payment_pressure" in selection["recent_scan_topics"]
    # The first selected question comes from a recent-scan topic.
    assert body["questions"][0]["topic"] in selection["recent_scan_topics"]


def test_adaptive_prioritises_weak_topic(client, app):
    fresh = FreshUser(client, app)
    fresh.register()
    user_id = fresh.api.user["id"]
    _insert_attempts(app, user_id, "impersonation", [False] * 5)
    body = fresh.api.get(f"{API}/academy/quiz?count=3").json()
    # Only touched topic with a 100% incorrect rate sorts first.
    assert body["questions"][0]["topic"] == "impersonation"


def test_adaptive_raises_difficulty_after_strong_streak(client, app):
    fresh = FreshUser(client, app)
    fresh.register()
    user_id = fresh.api.user["id"]
    difficulty = _insert_attempts(app, user_id, "payment_pressure", [True] * 5)
    body = fresh.api.get(f"{API}/academy/quiz?count=3").json()
    target = body["selection"]["difficulty_targets"]["payment_pressure"]
    assert target == min(3, difficulty + 1)


def test_adaptive_lowers_difficulty_after_weak_streak(client, app):
    fresh = FreshUser(client, app)
    fresh.register()
    user_id = fresh.api.user["id"]
    difficulty = _insert_attempts(app, user_id, "suspicious_messages", [False] * 5)
    body = fresh.api.get(f"{API}/academy/quiz?count=3").json()
    target = body["selection"]["difficulty_targets"]["suspicious_messages"]
    assert target == max(1, difficulty - 1)


def test_adaptive_serves_unseen_first(client, app):
    fresh = FreshUser(client, app)
    fresh.register()
    # Answer ONE question CORRECTLY through the real endpoint (a correct
    # answer keeps the topic's incorrect-rate at 0, so the topic is neither
    # strengthened nor weakened beyond recency).
    with app.state.db.session() as db:
        question = db.scalars(
            select(QuizQuestion).where(
                QuizQuestion.topic == "impersonation",
                QuizQuestion.language == Language.en,
            )
        ).all()[0]
        question_id, correct_option = question.id, question.correct_option
    answer = fresh.api.post(
        f"{API}/academy/quiz/answer",
        json={"question_id": question_id, "chosen_option": correct_option},
    )
    assert answer.status_code == 200
    assert answer.json()["correct"] is True

    # The adaptive selection prioritises unseen questions: an answered
    # question must not appear while unseen ones exist. (Within a topic,
    # a seen question is only re-served if that topic's pool is exhausted —
    # a documented fallback, not exercised here.)
    adaptive = fresh.api.get(f"{API}/academy/quiz?count=3").json()
    selected_ids = [q["id"] for q in adaptive["questions"]]
    assert question_id not in selected_ids
    # Transparency: the answered topic ranks behind never-answered topics.
    order = adaptive["selection"]["topic_order"]
    assert order[0] != "impersonation"


# --------------------------------------------------------------------------- #
# A5 — scenario challenges (real engine, bounded input, nothing stored)
# --------------------------------------------------------------------------- #

def _check(client, slug, phrases, decision=None):
    payload = {"marked_phrases": phrases}
    if decision is not None:
        payload["decision_choice"] = decision
    return client.post(f"{API}/academy/scenarios/{slug}/check", json=payload)


def test_scenario_list_counts_and_auth(anon, student):
    assert anon.get(f"{API}/academy/scenarios").status_code == 401
    body = student.get(f"{API}/academy/scenarios").json()
    scenarios = body["scenarios"]
    assert len(scenarios) == 6
    kinds = [s["kind"] for s in scenarios]
    assert kinds.count("suspicious") == 4
    assert kinds.count("genuine") == 2


def test_scenario_detail_unknown_slug_uses_envelope(student):
    response = student.get(f"{API}/academy/scenarios/no-such-scenario")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_every_suspicious_scenario_produces_engine_findings(student):
    for scenario in load_scenarios():
        if scenario["kind"] != "suspicious":
            continue
        response = _check(student, scenario["slug"], [scenario["text"]])
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["findings"], f"{scenario['slug']}: engine found nothing"
        assert body["caught"], f"{scenario['slug']}: marking the text caught nothing"
        assert body["missed"] == []  # whole-text marking backs every finding


def test_genuine_scenarios_never_reach_high(student):
    for scenario in load_scenarios():
        if scenario["kind"] != "genuine":
            continue
        response = _check(student, scenario["slug"], [scenario["text"]])
        assert response.status_code == 200
        body = response.json()
        assert body["risk_level"] not in ("high", "critical")


def test_genuine_scenario_flagging_without_evidence_is_explained(student):
    scenario = next(s for s in load_scenarios() if s["kind"] == "genuine")
    response = _check(student, scenario["slug"], ["totally not a warning sign zzz"])
    assert response.status_code == 200
    body = response.json()
    assert "totally not a warning sign zzz" in body["wrong_flags"]
    assert "genuine" in body["teaching_text"].lower()


def test_suspicious_scenario_wrong_flag_reported(student):
    scenario = next(s for s in load_scenarios() if s["kind"] == "suspicious")
    response = _check(student, scenario["slug"], ["a phrase with no evidence at all"])
    assert response.status_code == 200
    assert "a phrase with no evidence at all" in response.json()["wrong_flags"]


def test_scenario_decision_grading(student):
    scenario = load_scenarios()[0]
    correct_index = scenario["decision"]["correct_index"]
    response = _check(student, scenario["slug"], [scenario["text"]], decision=correct_index)
    assert response.status_code == 200
    decision = response.json()["decision"]
    assert decision["correct"] is True
    assert decision["rationale"]

    wrong = _check(student, scenario["slug"], [scenario["text"]], decision=99)
    assert wrong.status_code == 422


def test_scenario_input_bounds(student):
    scenario = load_scenarios()[0]
    empty = student.post(
        f"{API}/academy/scenarios/{scenario['slug']}/check", json={"marked_phrases": []}
    )
    assert empty.status_code == 422
    too_many = student.post(
        f"{API}/academy/scenarios/{scenario['slug']}/check",
        json={"marked_phrases": ["phrase"] * 11},
    )
    assert too_many.status_code == 422
    too_long = student.post(
        f"{API}/academy/scenarios/{scenario['slug']}/check",
        json={"marked_phrases": ["x" * 201]},
    )
    assert too_long.status_code == 422
    unknown = student.post(
        f"{API}/academy/scenarios/ghost/check", json={"marked_phrases": ["x"]}
    )
    assert unknown.status_code == 404


def test_scenario_check_requires_csrf_and_auth(anon, student):
    scenario = load_scenarios()[0]
    no_csrf = student.post(
        f"{API}/academy/scenarios/{scenario['slug']}/check",
        json={"marked_phrases": ["x"]},
        csrf=False,
    )
    assert no_csrf.status_code == 403
    assert anon.post(
        f"{API}/academy/scenarios/{scenario['slug']}/check", json={"marked_phrases": ["x"]}
    ).status_code == 401


def test_scenario_progress_and_no_content_storage(student, app):
    scenario = load_scenarios()[0]
    with app.state.db.session() as db:
        scans_before = db.scalar(select(func.count(Scan.id)))
        attempts_before = db.scalar(select(func.count(QuizAttempt.id)))

    response = _check(student, scenario["slug"], [scenario["text"]])
    assert response.status_code == 200

    with app.state.db.session() as db:
        # Only lesson progress is stored — never the marked phrases.
        assert db.scalar(select(func.count(Scan.id))) == scans_before
        assert db.scalar(select(func.count(QuizAttempt.id))) == attempts_before
        lesson = db.scalar(
            select(Lesson).where(Lesson.slug == f"scenario-{scenario['slug']}")
        )
        assert lesson is not None and lesson.module == "scenario"

    progress = student.get(f"{API}/academy/progress").json()
    assert progress["scenarios_completed"] >= 1


# --------------------------------------------------------------------------- #
# A6 — areas to review
# --------------------------------------------------------------------------- #

def test_progress_reports_weak_topics_for_revision(client, app):
    fresh = FreshUser(client, app)
    fresh.register()
    user_id = fresh.api.user["id"]
    _insert_attempts(app, user_id, "impersonation", [False, False, True])
    progress = fresh.api.get(f"{API}/academy/progress").json()
    assert "impersonation" in progress["areas_to_review"]
    # A strong topic is not listed.
    assert "payment_pressure" not in progress["areas_to_review"]


def test_adaptive_quiz_never_leaks_answers(student):
    body = student.get(f"{API}/academy/quiz?count=5").json()
    for question in body["questions"]:
        assert "correct_option" not in question
        assert "explanation" not in question