"""Profile schemas (feature 3)."""

from pydantic import BaseModel, Field

from app.models.enums import Language
from app.schemas.auth import UserOut
from app.schemas.common import UtcDateTime


class PrivacyOut(BaseModel):
    ai_explanations_enabled: bool
    community_sharing: bool
    retention_months: int
    updated_at: UtcDateTime


class LearningDetail(BaseModel):
    completed: int
    in_progress: int
    total: int
    percent: int
    quiz_accuracy: float | None


class ProfileOut(BaseModel):
    user: UserOut
    privacy: PrivacyOut
    learning: LearningDetail


class ProfileUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=60)
    preferred_language: Language | None = None
