"""Idempotent Academy content seeding (A1, A5).

Run:  .venv\\Scripts\\python.exe -m app.academy.seed_content

Adds the Academy-owned content (extra lessons, quiz questions and scenario
lessons) WITHOUT touching anything seeded by the core seed (app.db.seed):

- lessons are matched by slug; existing rows are NEVER modified or replaced;
- questions are matched by (topic, prompt); duplicates are skipped;
- scenario lessons (module "scenario") are matched by slug.

Re-running creates no duplicates. All content is English-only and fictional.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.academy.content import ACADEMY_LESSONS, ACADEMY_QUESTIONS
from app.academy.scenarios import load_scenarios
from app.core.config import get_settings
from app.db.base import Database
from app.models.enums import Language
from app.models.learning import Lesson, QuizQuestion


def ensure_lessons(db: Session) -> tuple[int, int]:
    """Insert missing Academy lessons. Returns (created, skipped)."""
    created = skipped = 0
    for spec in ACADEMY_LESSONS:
        existing = db.scalar(select(Lesson).where(Lesson.slug == spec["slug"]))
        if existing is not None:
            skipped += 1
            continue
        db.add(
            Lesson(
                slug=spec["slug"],
                title=spec["title"],
                language=Language.en,
                module=spec["module"],
                difficulty=spec["difficulty"],
                duration_min=spec["duration_min"],
                objectives=spec["objectives"],
                content=spec["content"],
                is_synthetic_example=True,
            )
        )
        created += 1
    db.commit()
    return created, skipped


def ensure_questions(db: Session) -> tuple[int, int]:
    """Insert missing Academy questions. Returns (created, skipped)."""
    created = skipped = 0
    for spec in ACADEMY_QUESTIONS:
        existing = db.scalar(
            select(QuizQuestion).where(
                QuizQuestion.topic == spec["topic"],
                QuizQuestion.prompt == spec["prompt"],
            )
        )
        if existing is not None:
            skipped += 1
            continue
        db.add(
            QuizQuestion(
                topic=spec["topic"],
                language=Language.en,
                difficulty=spec["difficulty"],
                prompt=spec["prompt"],
                options=spec["options"],
                correct_option=spec["correct_option"],
                explanation=spec["explanation"],
            )
        )
        created += 1
    db.commit()
    return created, skipped


def ensure_scenario_lessons(db: Session) -> tuple[int, int]:
    """Insert one lesson row per scenario (module 'scenario') so progress
    reuses lesson_progress. Returns (created, skipped)."""
    created = skipped = 0
    for scenario in load_scenarios():
        slug = f"scenario-{scenario['slug']}"
        existing = db.scalar(select(Lesson).where(Lesson.slug == slug))
        if existing is not None:
            skipped += 1
            continue
        db.add(
            Lesson(
                slug=slug,
                title=f"Scenario: {scenario['title']}",
                language=Language.en,
                module="scenario",
                difficulty=2,
                duration_min=5,
                objectives=[
                    "Read the situation calmly.",
                    f"{scenario['marking_prompt']}",
                    "Choose a safe next step and learn from the explanation.",
                ],
                content=(
                    f"{scenario['situation']}\n\n"
                    f"{scenario['text']}\n\n"
                    "Safe next steps:\n"
                    + "\n".join(f"- {step}" for step in scenario["safe_next_steps"])
                ),
                is_synthetic_example=True,
            )
        )
        created += 1
    db.commit()
    return created, skipped


def ensure_all(db: Session) -> dict[str, tuple[int, int]]:
    return {
        "lessons": ensure_lessons(db),
        "questions": ensure_questions(db),
        "scenario_lessons": ensure_scenario_lessons(db),
    }


def main() -> None:
    settings = get_settings()
    database = Database(settings.database_url)
    try:
        # Schema changes are exclusively Alembic's job; this CLI only adds
        # content rows and never alters existing ones. Run
        # `alembic upgrade head` before first use.
        with database.session() as session:
            counts = ensure_all(session)
    finally:
        database.dispose()
    for name, (created, skipped) in counts.items():
        print(f"  {name}: created={created} skipped(existing)={skipped}")
    print("academy content seeding complete (idempotent)")


if __name__ == "__main__":
    main()