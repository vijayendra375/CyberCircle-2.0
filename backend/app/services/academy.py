"""Academy service (Phase 4, features 27-32 backend core).

English-only (D-024): every query filters ``language == en``; historical
Hindi rows remain in the database but are never returned.

Security invariants:
- ``correct_option`` / ``explanation`` are returned ONLY from
  ``answer_question`` AFTER the attempt row is stored — never by list
  endpoints.
- All progress/attempts are owner-scoped by ``user_id``.
- Grading is server-side; the client never sends a correctness verdict.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError, ValidationFailed
from app.models.enums import FindingCategory, Language, LessonStatus
from app.models.learning import Lesson, LessonProgress, QuizAttempt, QuizQuestion
from app.models.user import User

# --- Scan-to-Learning mapping (feature 28) -------------------------------- #
# ONE mapping table in code: finding category -> (lesson slug, quiz topic).
# It must cover EVERY FindingCategory (enforced by a test).
CATEGORY_LESSON_MAP: dict[FindingCategory, tuple[str, str]] = {
    FindingCategory.impersonation: ("impersonation-en", "impersonation"),
    FindingCategory.urgency: ("suspicious-messages-en", "suspicious_messages"),
    FindingCategory.credential_request: ("password-safety-en", "password_safety"),
    FindingCategory.payment_pressure: ("payment-pressure-en", "payment_pressure"),
    FindingCategory.context: ("suspicious-messages-en", "suspicious_messages"),
    FindingCategory.url_structure: ("suspicious-links-en", "suspicious_links"),
    # Dedicated lessons (Academy content module) for the domain-scam topics.
    FindingCategory.lookalike_domain: (
        "lookalike-homograph-domains-en",
        "lookalike_domains",
    ),
    FindingCategory.homograph: ("lookalike-homograph-domains-en", "lookalike_domains"),
    FindingCategory.shortener: ("shortened-links-en", "shortened_links"),
    FindingCategory.reputation: ("suspicious-links-en", "suspicious_links"),
    FindingCategory.other: ("responsible-reporting-en", "suspicious_messages"),
}

# Returned when a scan has no findings (general-safety path).
GENERAL_LESSON_SLUG = "suspicious-messages-en"
MAX_LEARN_LESSONS = 3


def _english_lesson(db: Session, slug: str) -> Lesson:
    lesson = db.scalar(
        select(Lesson).where(Lesson.slug == slug, Lesson.language == Language.en)
    )
    if lesson is None:
        raise NotFoundError("Lesson not found.")
    return lesson


def _progress_map(db: Session, user: User) -> dict[int, LessonStatus]:
    rows = db.execute(
        select(LessonProgress.lesson_id, LessonProgress.status).where(
            LessonProgress.user_id == user.id
        )
    ).all()
    return {lesson_id: status for lesson_id, status in rows}


def _to_out(lesson: Lesson, status: LessonStatus) -> dict:
    return {
        "slug": lesson.slug,
        "title": lesson.title,
        "module": lesson.module,
        "difficulty": lesson.difficulty,
        "duration_min": lesson.duration_min,
        "objectives": lesson.objectives,
        "status": status,
    }


# --- Lessons ---------------------------------------------------------------- #

def list_lessons(db: Session, user: User) -> list[dict]:
    """English lessons with the caller's progress, deterministic order."""
    lessons = db.scalars(
        select(Lesson)
        .where(Lesson.language == Language.en)
        .order_by(Lesson.module, Lesson.slug)
    ).all()
    progress = _progress_map(db, user)
    return [
        _to_out(lesson, progress.get(lesson.id, LessonStatus.not_started))
        for lesson in lessons
    ]


def get_lesson(db: Session, user: User, slug: str) -> dict:
    lesson = _english_lesson(db, slug)
    progress = _progress_map(db, user)
    out = _to_out(lesson, progress.get(lesson.id, LessonStatus.not_started))
    out["content"] = lesson.content
    return out


def update_progress(db: Session, user: User, slug: str, status: str) -> dict:
    if status not in (LessonStatus.in_progress.value, LessonStatus.completed.value):
        raise ValidationFailed(
            "Invalid status.",
            details=[
                {
                    "field": "status",
                    "issue": "Use 'in_progress' or 'completed'.",
                }
            ],
        )
    lesson = _english_lesson(db, slug)
    row = db.scalar(
        select(LessonProgress).where(
            LessonProgress.user_id == user.id,
            LessonProgress.lesson_id == lesson.id,
        )
    )
    if row is None:
        row = LessonProgress(
            user_id=user.id, lesson_id=lesson.id, status=LessonStatus(status)
        )
        db.add(row)
    else:
        row.status = LessonStatus(status)
    db.commit()
    return _to_out(lesson, LessonStatus(status))


# --- Quiz ------------------------------------------------------------------- #

def quiz_questions(
    db: Session, *, topic: str | None = None, count: int = 5
) -> list[QuizQuestion]:
    """English questions WITHOUT answers (safe for any GET response)."""
    if not 1 <= count <= 20:
        raise ValidationFailed(
            "Invalid count.",
            details=[{"field": "count", "issue": "count must be between 1 and 20."}],
        )
    stmt = select(QuizQuestion).where(QuizQuestion.language == Language.en)
    if topic:
        stmt = stmt.where(QuizQuestion.topic == topic)
    stmt = stmt.order_by(QuizQuestion.id).limit(count)
    return list(db.scalars(stmt).all())


@dataclass
class AnswerResult:
    question_id: int
    chosen_option: int
    correct: bool
    correct_option: int
    explanation: str


def answer_question(
    db: Session, user: User, question_id: int, chosen_option: int
) -> AnswerResult:
    """Server-side grading; the attempt is stored BEFORE the answer reveals."""
    question = db.scalar(
        select(QuizQuestion).where(
            QuizQuestion.id == question_id,
            QuizQuestion.language == Language.en,
        )
    )
    if question is None:
        raise NotFoundError("Question not found.")
    options = question.options or []
    if not 0 <= chosen_option < len(options):
        raise ValidationFailed(
            "Invalid option.",
            details=[
                {
                    "field": "chosen_option",
                    "issue": f"Choose an option between 0 and {len(options) - 1}.",
                }
            ],
        )
    correct = chosen_option == question.correct_option
    db.add(
        QuizAttempt(
            user_id=user.id,
            question_id=question.id,
            chosen_option=chosen_option,
            correct=correct,
        )
    )
    db.commit()
    return AnswerResult(
        question_id=question.id,
        chosen_option=chosen_option,
        correct=correct,
        correct_option=question.correct_option,
        explanation=question.explanation,
    )


# --- Progress (single source of truth; the dashboard reuses this) ---------- #

def progress_summary(db: Session, user: User) -> dict:
    total_lessons = (
        db.scalar(
            select(func.count(Lesson.id)).where(Lesson.language == Language.en)
        )
        or 0
    )
    completed = (
        db.scalar(
            select(func.count(LessonProgress.id))
            .join(Lesson, LessonProgress.lesson_id == Lesson.id)
            .where(
                LessonProgress.user_id == user.id,
                Lesson.language == Language.en,
                LessonProgress.status == LessonStatus.completed,
            )
        )
        or 0
    )
    in_progress = (
        db.scalar(
            select(func.count(LessonProgress.id))
            .join(Lesson, LessonProgress.lesson_id == Lesson.id)
            .where(
                LessonProgress.user_id == user.id,
                Lesson.language == Language.en,
                LessonProgress.status == LessonStatus.in_progress,
            )
        )
        or 0
    )
    percent = round(completed / total_lessons * 100) if total_lessons else 0

    attempt_rows = db.execute(
        select(QuizQuestion.topic, QuizAttempt.correct, func.count(QuizAttempt.id))
        .join(QuizQuestion, QuizAttempt.question_id == QuizQuestion.id)
        .where(QuizAttempt.user_id == user.id)
        .group_by(QuizQuestion.topic, QuizAttempt.correct)
    ).all()
    topics: dict[str, dict[str, int]] = {}
    for topic, correct, n in attempt_rows:
        bucket = topics.setdefault(topic, {"attempts": 0, "correct": 0})
        bucket["attempts"] += n
        if correct:
            bucket["correct"] += n
    total_attempts = sum(b["attempts"] for b in topics.values())
    topic_list = [
        {
            "topic": topic,
            "attempts": bucket["attempts"],
            "correct": bucket["correct"],
            "accuracy": round(bucket["correct"] / bucket["attempts"], 2)
            if bucket["attempts"]
            else 0.0,
        }
        for topic, bucket in sorted(topics.items())
    ]

    # Scenario content (A5) is not built yet; the count is honestly 0 until
    # scenario lessons exist (module "scenario").
    scenarios_completed = (
        db.scalar(
            select(func.count(LessonProgress.id))
            .join(Lesson, LessonProgress.lesson_id == Lesson.id)
            .where(
                LessonProgress.user_id == user.id,
                Lesson.module == "scenario",
                LessonProgress.status == LessonStatus.completed,
            )
        )
        or 0
    )

    # A6: areas needing revision — topics with a weak accuracy over at
    # least two attempts, worst first. Never fabricated: computed only from
    # stored attempts.
    areas_to_review = sorted(
        (
            entry["topic"]
            for entry in topic_list
            if entry["attempts"] >= 2 and entry["accuracy"] < 0.6
        ),
        key=lambda topic: next(
            e["accuracy"] for e in topic_list if e["topic"] == topic
        ),
    )

    return {
        "lessons_completed": completed,
        "lessons_in_progress": in_progress,
        "lessons_total": total_lessons,
        "percent": percent,
        "topics": topic_list,
        "quiz_attempts": total_attempts,
        "scenarios_completed": scenarios_completed,
        "areas_to_review": areas_to_review,
    }


# --- Adaptive quiz selection (A4) ------------------------------------------- #

ADAPTIVE_RECENT_SCANS = 10
ADAPTIVE_DIFFICULTY_WINDOW = 5
ADAPTIVE_RAISE_AT = 0.8  # last-5 accuracy >= 80% -> raise difficulty
ADAPTIVE_LOWER_AT = 0.4  # last-5 accuracy <= 40% -> lower difficulty


def _recent_scan_topics(db: Session, user: User) -> list[str]:
    """Topics mapped from the categories of the user's most recent scans."""
    from app.models.scan import Finding, Scan

    scan_ids = list(
        db.scalars(
            select(Scan.id)
            .where(Scan.user_id == user.id)
            .order_by(Scan.created_at.desc(), Scan.id.desc())
            .limit(ADAPTIVE_RECENT_SCANS)
        ).all()
    )
    if not scan_ids:
        return []
    categories = list(
        db.scalars(
            select(Finding.category).where(Finding.scan_id.in_(scan_ids))
        ).all()
    )
    topics: list[str] = []
    for category in categories:
        value = category.value if hasattr(category, "value") else str(category)
        try:
            key = FindingCategory(value)
        except ValueError:
            continue
        topic = CATEGORY_LESSON_MAP[key][1]
        if topic not in topics:
            topics.append(topic)
    return topics


def _topic_stats(db: Session, user: User) -> dict[str, dict]:
    """Per-topic attempt stats for the adaptive rules (deterministic)."""
    rows = db.execute(
        select(
            QuizQuestion.topic,
            QuizAttempt.correct,
            QuizQuestion.difficulty,
            QuizAttempt.created_at,
        )
        .join(QuizQuestion, QuizAttempt.question_id == QuizQuestion.id)
        .where(QuizAttempt.user_id == user.id)
        .order_by(QuizAttempt.created_at, QuizAttempt.id)
    ).all()
    stats: dict[str, dict] = {}
    for topic, correct, difficulty, created_at in rows:
        bucket = stats.setdefault(
            topic, {"attempts": 0, "correct": 0, "recent": [], "last_difficulty": 1, "last_at": None}
        )
        bucket["attempts"] += 1
        if correct:
            bucket["correct"] += 1
        bucket["recent"].append(correct)
        bucket["last_difficulty"] = difficulty
        bucket["last_at"] = created_at
    return stats


def adaptive_quiz_plan(db: Session, user: User, *, count: int = 5) -> dict:
    """Transparent, deterministic adaptive selection (A4).

    Rules (all testable, no randomness, no personal data beyond attempts):
    1. Topic priority: topics matching the user's recent scan categories
       (via the scan-to-learning map) come first; then topics with the
       higher recent incorrect rate; then least-recently-answered topics.
    2. Difficulty target per topic from the LAST 5 answers in that topic:
       >= 80% correct raises one level (max 3); <= 40% lowers one level
       (min 1); otherwise the last answered difficulty is kept.
    3. Unseen questions come first, ordered by id (deterministic).
    """
    if not 1 <= count <= 20:
        raise ValidationFailed(
            "Invalid count.",
            details=[{"field": "count", "issue": "count must be between 1 and 20."}],
        )

    recent_topics = _recent_scan_topics(db, user)
    stats = _topic_stats(db, user)

    all_topics = [
        row[0]
        for row in db.execute(
            select(QuizQuestion.topic)
            .where(QuizQuestion.language == Language.en)
            .distinct()
        ).all()
    ]

    def priority(topic: str) -> tuple:
        in_recent = 0 if topic in recent_topics else 1
        bucket = stats.get(topic)
        incorrect_rate = (
            1 - (bucket["correct"] / bucket["attempts"]) if bucket and bucket["attempts"] else 0.0
        )
        last_at = bucket["last_at"] if bucket else None
        # Least recently answered first: None (never) sorts before datetimes.
        return (in_recent, -incorrect_rate, last_at is not None, last_at)

    ordered_topics = sorted(all_topics, key=priority)

    difficulty_targets: dict[str, int] = {}
    for topic, bucket in stats.items():
        recent = bucket["recent"][-ADAPTIVE_DIFFICULTY_WINDOW:]
        if len(recent) >= 3:
            accuracy = sum(recent) / len(recent)
            if accuracy >= ADAPTIVE_RAISE_AT:
                difficulty_targets[topic] = min(3, bucket["last_difficulty"] + 1)
            elif accuracy <= ADAPTIVE_LOWER_AT:
                difficulty_targets[topic] = max(1, bucket["last_difficulty"] - 1)
            else:
                difficulty_targets[topic] = bucket["last_difficulty"]
        else:
            difficulty_targets[topic] = bucket["last_difficulty"] if bucket else 1

    answered_ids = set(
        db.scalars(
            select(QuizAttempt.question_id).where(QuizAttempt.user_id == user.id)
        ).all()
    )

    selected: list[QuizQuestion] = []
    for topic in ordered_topics:
        if len(selected) >= count:
            break
        target = difficulty_targets.get(topic, 1)
        candidates = list(
            db.scalars(
                select(QuizQuestion).where(
                    QuizQuestion.language == Language.en,
                    QuizQuestion.topic == topic,
                )
            ).all()
        )
        # Prefer the target difficulty; fall back to the closest level.
        exact = [q for q in candidates if q.difficulty == target]
        pool = exact or sorted(candidates, key=lambda q: abs(q.difficulty - target))
        unseen = [q for q in pool if q.id not in answered_ids]
        seen = [q for q in pool if q.id in answered_ids]
        for question in unseen + seen:
            if len(selected) >= count:
                break
            if question not in selected:
                selected.append(question)

    rationale_parts = []
    if recent_topics:
        rationale_parts.append(
            "prioritising topics from your recent scans: " + ", ".join(recent_topics)
        )
    for topic in ordered_topics[:count]:
        if topic in difficulty_targets:
            rationale_parts.append(f"{topic}: difficulty {difficulty_targets[topic]}")
    rationale_parts.append("unseen questions first; deterministic ordering by id")

    return {
        "questions": selected,
        "selection": {
            "adaptive": True,
            "recent_scan_topics": recent_topics,
            "topic_order": ordered_topics,
            "difficulty_targets": difficulty_targets,
            "rationale": "; ".join(rationale_parts),
        },
    }


# --- Scan-to-Learning (feature 28) ----------------------------------------- #

def learn_mapping(db: Session, user: User, categories: list[str]) -> dict:
    """Map finding categories to at most 3 lessons + quiz topics.

    Order follows first-occurrence in the scan's categories (deterministic).
    No categories => the general-safety lesson.
    """
    ordered_categories: list[str] = []
    for category in categories:
        if category not in ordered_categories:
            ordered_categories.append(category)

    general = not ordered_categories
    if general:
        slugs = [GENERAL_LESSON_SLUG]
        topics = ["suspicious_messages"]
    else:
        slugs: list[str] = []
        topics: list[str] = []
        for category in ordered_categories:
            try:
                key = FindingCategory(category)
            except ValueError:
                continue  # unknown category: never invent a mapping
            slug, topic = CATEGORY_LESSON_MAP[key]
            if slug not in slugs and len(slugs) < MAX_LEARN_LESSONS:
                slugs.append(slug)
            if topic not in topics and len(topics) < MAX_LEARN_LESSONS:
                topics.append(topic)

    lessons = []
    progress = _progress_map(db, user)
    for slug in slugs:
        lesson = _english_lesson(db, slug)
        lessons.append(_to_out(lesson, progress.get(lesson.id, LessonStatus.not_started)))

    return {
        "categories": ordered_categories,
        "lessons": lessons,
        "quiz_topics": topics,
        "general": general,
    }