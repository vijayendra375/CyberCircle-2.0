"""Global search schemas (feature 5)."""

from pydantic import BaseModel

from app.models.enums import Language, RiskLevel, ScanKind, Severity
from app.schemas.common import UtcDateTime


class LessonHit(BaseModel):
    slug: str
    title: str
    module: str
    language: Language
    difficulty: int


class ScanHit(BaseModel):
    id: int
    kind: ScanKind
    risk_level: RiskLevel | None = None
    created_at: UtcDateTime
    excerpt: str


class AlertHit(BaseModel):
    id: int
    title: str
    summary: str
    severity: Severity
    published_at: UtcDateTime


class SearchResponse(BaseModel):
    query: str
    lessons: list[LessonHit]
    scans: list[ScanHit]
    alerts: list[AlertHit]
    total: int
