"""Academy endpoints (Phase 4, features 27-32 backend core).

All endpoints are authenticated; writes are CSRF-protected by the global
middleware; the whole /academy prefix is rate limited (quiz class).
English-only: Hindi rows are never returned (D-024).
"""

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.academy import scenarios as scenario_service
from app.api.deps import AuthContext, get_auth, get_db
from app.schemas.academy import (
    AcademyProgressOut,
    LessonDetailOut,
    LessonOut,
    QuizAnswerOut,
    QuizAnswerRequest,
    QuizQuestionOut,
    ScenarioCheckIn,
    ScenarioCheckOut,
    ScenarioDetailOut,
    ScenarioFindingOut,
    ScenarioOut,
)
from app.services import academy

router = APIRouter(prefix="/academy", tags=["academy"])


class LessonListOut(BaseModel):
    lessons: list[LessonOut]


class QuizListOut(BaseModel):
    questions: list[QuizQuestionOut]
    # Present when the selection was adaptive (A4): transparent meta about
    # why these questions were chosen.
    adaptive: bool = False
    selection: dict | None = None


class ProgressIn(BaseModel):
    status: str


@router.get("/lessons", response_model=LessonListOut)
def list_lessons(
    ctx: AuthContext = Depends(get_auth),
    db: Session = Depends(get_db),
) -> LessonListOut:
    return LessonListOut(lessons=academy.list_lessons(db, ctx.user))


@router.get("/lessons/{slug}", response_model=LessonDetailOut)
def lesson_detail(
    slug: str,
    ctx: AuthContext = Depends(get_auth),
    db: Session = Depends(get_db),
) -> LessonDetailOut:
    # English-only lookup: Hindi slugs 404 with the standard envelope.
    return LessonDetailOut(**academy.get_lesson(db, ctx.user, slug))


@router.post("/lessons/{slug}/progress", response_model=LessonOut)
def update_lesson_progress(
    slug: str,
    payload: ProgressIn,
    ctx: AuthContext = Depends(get_auth),
    db: Session = Depends(get_db),
) -> LessonOut:
    return LessonOut(**academy.update_progress(db, ctx.user, slug, payload.status))


@router.get("/quiz", response_model=QuizListOut)
def quiz(
    topic: str | None = None,
    count: int = Query(default=5, ge=1, le=20),
    ctx: AuthContext = Depends(get_auth),
    db: Session = Depends(get_db),
) -> QuizListOut:
    """Questions WITHOUT correct_option/explanation (enforced by the
    response model — the fields cannot leak through this endpoint).

    With a topic: plain deterministic listing. Without a topic: the
    transparent adaptive selection (A4) — recent scan topics, weak-topic
    priority, last-5 difficulty stepping, unseen-first.
    """
    if topic is None:
        plan = academy.adaptive_quiz_plan(db, ctx.user, count=count)
        questions = plan["questions"]
        return QuizListOut(
            questions=[
                QuizQuestionOut(
                    id=q.id, topic=q.topic, difficulty=q.difficulty,
                    prompt=q.prompt, options=q.options,
                )
                for q in questions
            ],
            adaptive=True,
            selection=plan["selection"],
        )
    questions = academy.quiz_questions(db, topic=topic, count=count)
    return QuizListOut(
        questions=[
            QuizQuestionOut(
                id=q.id,
                topic=q.topic,
                difficulty=q.difficulty,
                prompt=q.prompt,
                options=q.options,
            )
            for q in questions
        ]
    )


@router.post("/quiz/answer", response_model=QuizAnswerOut)
def answer_quiz(
    payload: QuizAnswerRequest,
    ctx: AuthContext = Depends(get_auth),
    db: Session = Depends(get_db),
) -> QuizAnswerOut:
    result = academy.answer_question(
        db, ctx.user, payload.question_id, payload.chosen_option
    )
    return QuizAnswerOut(
        question_id=result.question_id,
        chosen_option=result.chosen_option,
        correct=result.correct,
        correct_option=result.correct_option,
        explanation=result.explanation,
    )


@router.get("/progress", response_model=AcademyProgressOut)
def progress(
    ctx: AuthContext = Depends(get_auth),
    db: Session = Depends(get_db),
) -> AcademyProgressOut:
    return AcademyProgressOut(**academy.progress_summary(db, ctx.user))


# --- Scenario challenges (A5) ------------------------------------------------ #
# The check endpoint runs the REAL deterministic engine over the scenario's
# own fictional text. Learner input is bounded and never stored — only the
# scenario lesson's progress is recorded.

class ScenarioListOut(BaseModel):
    scenarios: list[ScenarioOut]


@router.get("/scenarios", response_model=ScenarioListOut)
def list_scenarios(
    ctx: AuthContext = Depends(get_auth),
) -> ScenarioListOut:
    return ScenarioListOut(scenarios=scenario_service.scenario_list())


@router.get("/scenarios/{slug}", response_model=ScenarioDetailOut)
def scenario_detail(
    slug: str,
    ctx: AuthContext = Depends(get_auth),
) -> ScenarioDetailOut:
    return ScenarioDetailOut(**scenario_service.get_scenario(slug))


@router.post("/scenarios/{slug}/check", response_model=ScenarioCheckOut)
def scenario_check(
    slug: str,
    payload: ScenarioCheckIn,
    ctx: AuthContext = Depends(get_auth),
    db: Session = Depends(get_db),
) -> ScenarioCheckOut:
    result = scenario_service.check_scenario(
        db,
        ctx.user,
        slug,
        payload.marked_phrases,
        payload.decision_choice,
    )
    return ScenarioCheckOut(
        slug=result.slug,
        title=result.title,
        kind=result.kind,
        risk_level=result.risk_level,
        risk_score=result.risk_score,
        findings=[ScenarioFindingOut(**finding) for finding in result.findings],
        caught=result.caught,
        missed=result.missed,
        wrong_flags=result.wrong_flags,
        decision=result.decision,
        safe_next_steps=result.safe_next_steps,
        teaching_text=result.teaching_text,
    )