"""Dashboard summary schemas (feature 1)."""

from pydantic import BaseModel

from app.models.enums import RiskLevel, ScanKind, Severity
from app.schemas.common import UtcDateTime


class ScanListItem(BaseModel):
    id: int
    kind: ScanKind
    risk_level: RiskLevel | None = None
    risk_score: int | None = None
    excerpt: str
    created_at: UtcDateTime


class AlertItem(BaseModel):
    id: int
    title: str
    category: str
    severity: Severity
    published_at: UtcDateTime


class WeeklyPoint(BaseModel):
    date: str
    count: int


class RiskDistribution(BaseModel):
    low: int = 0
    medium: int = 0
    high: int = 0
    critical: int = 0


class LearningSummary(BaseModel):
    completed: int
    total: int
    percent: int


class DashboardSummary(BaseModel):
    scans_7d: int
    scans_30d: int
    avg_risk_score: float | None
    recent_scans: list[ScanListItem]
    weekly_activity: list[WeeklyPoint]
    risk_distribution: RiskDistribution
    learning: LearningSummary
    active_alerts: list[AlertItem]
