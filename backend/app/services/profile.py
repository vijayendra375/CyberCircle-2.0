"""Profile and learning-progress summaries (feature 3).

English-only product (D-024): the learning summary counts the English lesson
library. The historical ``preferred_language`` column is retained but no
longer selects content.
"""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.enums import Language, LessonStatus
from app.models.learning import Lesson, LessonProgress, QuizAttempt
from app.models.user import PrivacySettings, User
from app.schemas.profile import LearningDetail, PrivacyOut, ProfileOut


def ensure_privacy(db: Session, user: User) -> PrivacySettings:
    if user.privacy is None:
        privacy = PrivacySettings(user_id=user.id)
        db.add(privacy)
        db.flush()
        user.privacy = privacy
    return user.privacy


def learning_detail(db: Session, user: User) -> LearningDetail:
    total = (
        db.scalar(
            select(func.count(Lesson.id)).where(Lesson.language == Language.en)
        )
        or 0
    )
    rows = db.execute(
        select(LessonProgress.status, func.count(LessonProgress.id))
        .join(Lesson, LessonProgress.lesson_id == Lesson.id)
        .where(
            LessonProgress.user_id == user.id,
            Lesson.language == Language.en,
        )
        .group_by(LessonProgress.status)
    ).all()
    by_status = {status: count for status, count in rows}
    completed = by_status.get(LessonStatus.completed, 0)
    in_progress = by_status.get(LessonStatus.in_progress, 0)
    percent = round(completed / total * 100) if total else 0

    attempts = (
        db.scalar(select(func.count(QuizAttempt.id)).where(QuizAttempt.user_id == user.id))
        or 0
    )
    correct = (
        db.scalar(
            select(func.count(QuizAttempt.id)).where(
                QuizAttempt.user_id == user.id, QuizAttempt.correct.is_(True)
            )
        )
        or 0
    )
    accuracy = round(correct / attempts * 100, 1) if attempts else None

    return LearningDetail(
        completed=completed,
        in_progress=in_progress,
        total=total,
        percent=percent,
        quiz_accuracy=accuracy,
    )


def get_profile(db: Session, user: User) -> ProfileOut:
    privacy = ensure_privacy(db, user)
    return ProfileOut(
        user=user,
        privacy=PrivacyOut(
            ai_explanations_enabled=privacy.ai_explanations_enabled,
            community_sharing=privacy.community_sharing,
            retention_months=privacy.retention_months,
            updated_at=privacy.updated_at,
        ),
        learning=learning_detail(db, user),
    )
