"""Academy (Phase 4) response/request schemas.

English-only product (D-024): every academy query filters ``language == en``.
Historical Hindi rows stay in the database but are never returned.
"""

from pydantic import BaseModel, ConfigDict

from app.models.enums import LessonStatus


class LessonOut(BaseModel):
    """A lesson in list form (no full content)."""

    model_config = ConfigDict(from_attributes=True)

    slug: str
    title: str
    module: str
    difficulty: int
    duration_min: int
    objectives: list[str] | None = None
    status: LessonStatus = LessonStatus.not_started


class LessonDetailOut(LessonOut):
    content: str


class QuizQuestionOut(BaseModel):
    """A quiz question WITHOUT the answer or explanation.

    ``correct_option`` and ``explanation`` are only ever returned by
    POST /academy/quiz/answer AFTER the attempt is stored — they never
    appear in any GET response.
    """

    id: int
    topic: str
    difficulty: int
    prompt: str
    options: list[str]


class QuizAnswerRequest(BaseModel):
    question_id: int
    chosen_option: int


class QuizAnswerOut(BaseModel):
    """Revealed ONLY after a stored attempt (server-side grading)."""

    question_id: int
    chosen_option: int
    correct: bool
    correct_option: int
    explanation: str


class TopicAccuracy(BaseModel):
    topic: str
    attempts: int
    correct: int
    accuracy: float


class AcademyProgressOut(BaseModel):
    lessons_completed: int
    lessons_in_progress: int
    lessons_total: int
    percent: int
    topics: list[TopicAccuracy]
    quiz_attempts: int
    scenarios_completed: int
    # A6: topics with weak accuracy (>=2 attempts, <60%) — revision areas,
    # computed from stored attempts only, worst first.
    areas_to_review: list[str] = []


class ScenarioOut(BaseModel):
    slug: str
    title: str
    kind: str  # suspicious | genuine
    situation: str


class ScenarioDetailOut(ScenarioOut):
    channel: str
    text: str
    marking_prompt: str
    decision: dict
    safe_next_steps: list[str]


class ScenarioCheckIn(BaseModel):
    marked_phrases: list[str]
    decision_choice: int | None = None


class ScenarioFindingOut(BaseModel):
    rule_id: str
    title: str
    category: str
    severity: str
    weight: int


class ScenarioDecisionOut(BaseModel):
    chosen: int
    correct: bool
    rationale: str


class ScenarioCheckOut(BaseModel):
    slug: str
    title: str
    kind: str
    risk_level: str
    risk_score: int
    findings: list[ScenarioFindingOut]
    caught: list[str]
    missed: list[dict]
    wrong_flags: list[str]
    decision: ScenarioDecisionOut | None = None
    safe_next_steps: list[str]
    teaching_text: str


class LearnMappingOut(BaseModel):
    """Scan-to-Learning (feature 28): categories → lessons + quiz topics."""

    scan_id: int
    categories: list[str]
    lessons: list[LessonOut]
    quiz_topics: list[str]
    general: bool  # True when the scan had no findings (general-safety path)