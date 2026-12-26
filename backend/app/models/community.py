"""Community Threat Radar persistence.

Workflows (submission, moderation, alerts) land in Phase 5; the schema and
synthetic seed rows exist from Phase 1 so the dashboard can show verified
community alerts (feature 1).
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.time import utcnow
from app.db.base import Base
from app.models.enums import ReportStatus, Severity


class ReportCluster(Base):
    __tablename__ = "report_clusters"

    id: Mapped[int] = mapped_column(primary_key=True)
    label: Mapped[str] = mapped_column(String(160), nullable=False)
    size: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    # Intentionally not an FK (avoids a circular dependency with community_reports).
    representative_report_id: Mapped[int | None] = mapped_column(Integer, nullable=True)


class CommunityReport(Base):
    __tablename__ = "community_reports"

    id: Mapped[int] = mapped_column(primary_key=True)
    alias: Mapped[str] = mapped_column(String(60), nullable=False)
    # Owner of the submission, if submitted through the platform (Phase 5).
    reporter_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    category: Mapped[str] = mapped_column(String(60), nullable=False)
    content_redacted: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    status: Mapped[ReportStatus] = mapped_column(
        Enum(ReportStatus, native_enum=False, length=16),
        default=ReportStatus.pending,
        nullable=False,
        index=True,
    )
    cluster_id: Mapped[int | None] = mapped_column(
        ForeignKey("report_clusters.id", ondelete="SET NULL"), nullable=True, index=True
    )
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    moderated_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    moderation_note: Mapped[str | None] = mapped_column(Text, nullable=True)

    alert: Mapped[CommunityAlert | None] = relationship(
        back_populates="report", uselist=False, cascade="all, delete-orphan"
    )
    cluster: Mapped[ReportCluster | None] = relationship()


class CommunityAlert(Base):
    __tablename__ = "community_alerts"

    id: Mapped[int] = mapped_column(primary_key=True)
    report_id: Mapped[int] = mapped_column(
        ForeignKey("community_reports.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[Severity] = mapped_column(
        Enum(Severity, native_enum=False, length=16), nullable=False
    )
    published_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    report: Mapped[CommunityReport] = relationship(back_populates="alert")
