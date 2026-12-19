"""Live cyber threat intelligence items (Phase 5 ingestion; sample rows seeded now)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Enum, Float, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.time import utcnow
from app.db.base import Base
from app.models.enums import Freshness


class ThreatItem(Base):
    __tablename__ = "threat_items"
    __table_args__ = (UniqueConstraint("source", "source_id", name="uq_threat_source_item"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    source_id: Mapped[str] = mapped_column(String(160), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    category: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    advisory_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    freshness: Mapped[Freshness] = mapped_column(
        Enum(Freshness, native_enum=False, length=16), default=Freshness.unknown, nullable=False
    )
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.5)
    limitations: Mapped[str | None] = mapped_column(Text, nullable=True)
    educational_note: Mapped[str | None] = mapped_column(Text, nullable=True)
