"""Scan aggregate: scans, message/url payloads, findings, evidence, risk assessment.

These tables are created in Phase 1 and populated with clearly-labelled
synthetic seed data; the deterministic detection engine that writes them lands
in Phase 2.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    JSON,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.time import utcnow
from app.db.base import Base
from app.models.enums import (
    AiStatus,
    EvidenceClass,
    ExplanationSource,
    FindingCategory,
    Language,
    RiskLevel,
    ScanKind,
    ScanStatus,
    Severity,
)


class Scan(Base):
    __tablename__ = "scans"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    kind: Mapped[ScanKind] = mapped_column(
        Enum(ScanKind, native_enum=False, length=16), nullable=False
    )
    status: Mapped[ScanStatus] = mapped_column(
        Enum(ScanStatus, native_enum=False, length=16), default=ScanStatus.completed, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False, index=True
    )

    message_scan: Mapped[MessageScan | None] = relationship(
        back_populates="scan", uselist=False, cascade="all, delete-orphan"
    )
    url_scan: Mapped[UrlScan | None] = relationship(
        back_populates="scan", uselist=False, cascade="all, delete-orphan"
    )
    findings: Mapped[list[Finding]] = relationship(
        back_populates="scan", cascade="all, delete-orphan", order_by="Finding.id"
    )
    evidences: Mapped[list[Evidence]] = relationship(
        back_populates="scan", cascade="all, delete-orphan", order_by="Evidence.id"
    )
    assessment: Mapped[RiskAssessment | None] = relationship(
        back_populates="scan", uselist=False, cascade="all, delete-orphan"
    )


class MessageScan(Base):
    __tablename__ = "message_scans"

    id: Mapped[int] = mapped_column(primary_key=True)
    scan_id: Mapped[int] = mapped_column(
        ForeignKey("scans.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    language: Mapped[Language] = mapped_column(
        Enum(Language, native_enum=False, length=8), default=Language.en, nullable=False
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    char_count: Mapped[int] = mapped_column(Integer, nullable=False)

    scan: Mapped[Scan] = relationship(back_populates="message_scan")


class UrlScan(Base):
    __tablename__ = "url_scans"

    id: Mapped[int] = mapped_column(primary_key=True)
    scan_id: Mapped[int] = mapped_column(
        ForeignKey("scans.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    url_raw: Mapped[str] = mapped_column(Text, nullable=False)
    url_normalized: Mapped[str] = mapped_column(Text, nullable=False)
    url_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    domain: Mapped[str] = mapped_column(String(255), nullable=False)
    domain_punycode: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_punycode: Mapped[bool] = mapped_column(default=False, nullable=False)

    scan: Mapped[Scan] = relationship(back_populates="url_scan")


class Finding(Base):
    __tablename__ = "findings"
    __table_args__ = (UniqueConstraint("scan_id", "rule_id", name="uq_findings_scan_rule"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    scan_id: Mapped[int] = mapped_column(
        ForeignKey("scans.id", ondelete="CASCADE"), nullable=False, index=True
    )
    rule_id: Mapped[str] = mapped_column(String(80), nullable=False)
    category: Mapped[FindingCategory] = mapped_column(
        Enum(FindingCategory, native_enum=False, length=32), nullable=False
    )
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[Severity] = mapped_column(
        Enum(Severity, native_enum=False, length=16), nullable=False
    )
    weight: Mapped[int] = mapped_column(Integer, nullable=False)
    params: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    scan: Mapped[Scan] = relationship(back_populates="findings")
    evidences: Mapped[list[Evidence]] = relationship(
        back_populates="finding", order_by="Evidence.id"
    )


class Evidence(Base):
    __tablename__ = "evidences"

    id: Mapped[int] = mapped_column(primary_key=True)
    scan_id: Mapped[int] = mapped_column(
        ForeignKey("scans.id", ondelete="CASCADE"), nullable=False, index=True
    )
    finding_id: Mapped[int | None] = mapped_column(
        ForeignKey("findings.id", ondelete="CASCADE"), nullable=True, index=True
    )
    evidence_class: Mapped[EvidenceClass] = mapped_column(
        Enum(EvidenceClass, native_enum=False, length=32), nullable=False
    )
    source: Mapped[str | None] = mapped_column(String(120), nullable=True)
    snippet: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    scan: Mapped[Scan] = relationship(back_populates="evidences")
    finding: Mapped[Finding | None] = relationship(back_populates="evidences")


class RiskAssessment(Base):
    __tablename__ = "risk_assessments"

    id: Mapped[int] = mapped_column(primary_key=True)
    scan_id: Mapped[int] = mapped_column(
        ForeignKey("scans.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    risk_score: Mapped[int] = mapped_column(Integer, nullable=False)
    risk_level: Mapped[RiskLevel] = mapped_column(
        Enum(RiskLevel, native_enum=False, length=16), nullable=False
    )
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    confidence_factors: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    score_breakdown: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    explanation_text: Mapped[str] = mapped_column(Text, nullable=False)
    # AI explanation cache (feature 25, D-026): stored SEPARATELY so the
    # deterministic explanation of record is never overwritten. NULL until a
    # Groq explanation succeeds; `explanation_source`/`ai_status` label it.
    ai_explanation_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    explanation_source: Mapped[ExplanationSource] = mapped_column(
        Enum(ExplanationSource, native_enum=False, length=16),
        default=ExplanationSource.deterministic,
        nullable=False,
    )
    ai_status: Mapped[AiStatus] = mapped_column(
        Enum(AiStatus, native_enum=False, length=16),
        default=AiStatus.not_requested,
        nullable=False,
    )
    scoring_version: Mapped[str] = mapped_column(String(16), default="1.0", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    scan: Mapped[Scan] = relationship(back_populates="assessment")
