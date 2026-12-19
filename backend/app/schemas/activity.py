"""Activity timeline schemas (feature 4)."""

from pydantic import BaseModel

from app.models.enums import AiStatus, RiskLevel, ScanKind, ScanStatus
from app.schemas.common import UtcDateTime


class ActivityItem(BaseModel):
    id: int
    kind: ScanKind
    status: ScanStatus
    risk_level: RiskLevel | None = None
    risk_score: int | None = None
    confidence: float | None = None
    ai_status: AiStatus | None = None
    excerpt: str
    created_at: UtcDateTime


class ActivityPage(BaseModel):
    items: list[ActivityItem]
    next_cursor: str | None
