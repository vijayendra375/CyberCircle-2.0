"""Interactive scenario challenges (A5).

Six fictional scenarios (4 suspicious, 2 genuine). The check endpoint runs
the REAL deterministic detection engine over the scenario's own text — no
AI, no network, no fabrication — and compares the engine's evidence against
the phrases the learner marked:

- caught:   marked phrases backed by at least one engine finding;
- missed:   engine findings the learner did not mark;
- wrong_flags: marked phrases with no engine finding (on genuine scenarios
  these are expected and explained, not punished).

Input bounds: 1-10 phrases, 1-200 characters each. Nothing the learner
types is stored — only a completed LessonProgress row for the scenario
lesson (module "scenario"), which A6's progress reports count.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError, ValidationFailed
from app.models.enums import LessonStatus
from app.models.learning import Lesson, LessonProgress
from app.models.user import User
from app.services.detection import analyze_message, analyze_url

DATA_FILE = Path(__file__).resolve().parent / "data" / "scenarios.json"

MAX_MARKED_PHRASES = 10
MAX_PHRASE_CHARS = 200


@dataclass(slots=True)
class ScenarioCheckResult:
    slug: str
    title: str
    kind: str
    risk_level: str
    risk_score: int
    findings: list[dict] = field(default_factory=list)
    caught: list[str] = field(default_factory=list)
    missed: list[dict] = field(default_factory=list)
    wrong_flags: list[str] = field(default_factory=list)
    decision: dict | None = None
    safe_next_steps: list[str] = field(default_factory=list)
    teaching_text: str = ""


def load_scenarios() -> list[dict[str, Any]]:
    data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    return data["scenarios"]


def get_scenario(slug: str) -> dict[str, Any]:
    for scenario in load_scenarios():
        if scenario["slug"] == slug:
            return scenario
    raise NotFoundError("Scenario not found.")


def scenario_list() -> list[dict[str, Any]]:
    """List metadata only (no full text) for the index page."""
    return [
        {
            "slug": s["slug"],
            "title": s["title"],
            "kind": s["kind"],
            "situation": s["situation"],
        }
        for s in load_scenarios()
    ]


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text).casefold().strip()


def _overlaps(phrase: str, snippet: str | None) -> bool:
    if not snippet:
        return False
    p, s = _normalize(phrase), _normalize(snippet)
    if not p or not s:
        return False
    return p in s or s in p


def _validate_phrases(marked: list[str]) -> list[str]:
    if not isinstance(marked, list) or not 1 <= len(marked) <= MAX_MARKED_PHRASES:
        raise ValidationFailed(
            "Invalid marked phrases.",
            details=[
                {
                    "field": "marked_phrases",
                    "issue": f"Mark between 1 and {MAX_MARKED_PHRASES} phrases.",
                }
            ],
        )
    cleaned: list[str] = []
    for phrase in marked:
        if not isinstance(phrase, str) or not 1 <= len(phrase.strip()) <= MAX_PHRASE_CHARS:
            raise ValidationFailed(
                "Invalid marked phrase.",
                details=[
                    {
                        "field": "marked_phrases",
                        "issue": f"Each phrase must be 1-{MAX_PHRASE_CHARS} characters.",
                    }
                ],
            )
        cleaned.append(phrase.strip())
    return cleaned


def _ensure_scenario_progress(db: Session, user: User, slug: str) -> None:
    """Mark the scenario lesson completed (idempotent). Only progress is
    stored — never the learner's submitted phrases."""
    lesson_slug = f"scenario-{slug}"
    lesson = db.scalar(select(Lesson).where(Lesson.slug == lesson_slug))
    if lesson is None:
        # Content not seeded yet: run the idempotent ensure for scenarios.
        from app.academy.seed_content import ensure_scenario_lessons

        ensure_scenario_lessons(db)
        lesson = db.scalar(select(Lesson).where(Lesson.slug == lesson_slug))
    if lesson is None:  # pragma: no cover — defensive
        return
    row = db.scalar(
        select(LessonProgress).where(
            LessonProgress.user_id == user.id,
            LessonProgress.lesson_id == lesson.id,
        )
    )
    if row is None:
        db.add(
            LessonProgress(
                user_id=user.id,
                lesson_id=lesson.id,
                status=LessonStatus.completed,
            )
        )
    else:
        row.status = LessonStatus.completed
    db.commit()


def check_scenario(
    db: Session,
    user: User,
    slug: str,
    marked_phrases: list[str],
    decision_choice: int | None = None,
) -> ScenarioCheckResult:
    scenario = get_scenario(slug)
    phrases = _validate_phrases(marked_phrases)

    text = scenario["text"]
    result = (
        analyze_url(text)
        if scenario.get("channel") == "url"
        else analyze_message(text, "en")
    )

    # Link engine evidence to findings via finding_rule_id.
    evidence_by_rule: dict[str, list[str]] = {}
    for evidence in result.evidences:
        if evidence.finding_rule_id and evidence.snippet:
            evidence_by_rule.setdefault(evidence.finding_rule_id, []).append(
                evidence.snippet
            )

    # Selecting the complete scenario text is an explicit "whole message" mark.
    # It must cover every engine finding, including embedded-URL findings whose
    # evidence snippet is a normalized hostname rather than a contiguous slice
    # of the original message. Partial selections still require evidence overlap.
    whole_text_marked = any(_normalize(phrase) == _normalize(text) for phrase in phrases)

    caught: list[str] = []
    wrong_flags: list[str] = []
    for phrase in phrases:
        matched = whole_text_marked or any(
            _overlaps(phrase, snippet)
            for rule_id, snippets in evidence_by_rule.items()
            for snippet in snippets
        )
        (caught if matched else wrong_flags).append(phrase)

    marked_rule_ids = (
        {finding.rule_id for finding in result.findings}
        if whole_text_marked
        else {
            rule_id
            for rule_id, snippets in evidence_by_rule.items()
            if any(_overlaps(phrase, snippet) for phrase in phrases for snippet in snippets)
        }
    )
    missed = [
        {
            "rule_id": finding.rule_id,
            "title": finding.title,
            "description": finding.description,
        }
        for finding in result.findings
        if finding.rule_id not in marked_rule_ids
    ]

    decision: dict | None = None
    if decision_choice is not None:
        options = scenario["decision"]["options"]
        if not isinstance(decision_choice, int) or not 0 <= decision_choice < len(options):
            raise ValidationFailed(
                "Invalid decision.",
                details=[
                    {
                        "field": "decision_choice",
                        "issue": f"Choose an option between 0 and {len(options) - 1}.",
                    }
                ],
            )
        correct = decision_choice == scenario["decision"]["correct_index"]
        decision = {
            "chosen": decision_choice,
            "correct": correct,
            "rationale": scenario["decision"]["rationale"],
        }

    if scenario["kind"] == "genuine":
        teaching = (
            "This scenario was genuine. The engine found "
            f"{len(result.findings)} warning sign(s) and rated it "
            f"'{result.assessment.risk_level}'. Any phrase you marked "
            "without engine backing is listed under 'flagged without "
            "evidence' — noticing false alarms is part of learning too. "
            "Genuine messages inform without pressure, links or personal "
            "data requests."
        )
    else:
        teaching = (
            f"The deterministic engine found {len(result.findings)} finding(s) "
            f"(risk '{result.assessment.risk_level}'). You caught "
            f"{len(caught)} marked phrase(s) with evidence; "
            f"{len(missed)} finding(s) were not marked. Review the missed "
            "evidence below, then follow the safe next steps."
        )

    _ensure_scenario_progress(db, user, slug)

    return ScenarioCheckResult(
        slug=scenario["slug"],
        title=scenario["title"],
        kind=scenario["kind"],
        risk_level=result.assessment.risk_level,
        risk_score=result.assessment.risk_score,
        findings=[
            {
                "rule_id": f.rule_id,
                "title": f.title,
                "category": f.category,
                "severity": f.severity,
                "weight": f.weight,
            }
            for f in result.findings
        ],
        caught=caught,
        missed=missed,
        wrong_flags=wrong_flags,
        decision=decision,
        safe_next_steps=scenario["safe_next_steps"],
        teaching_text=teaching,
    )