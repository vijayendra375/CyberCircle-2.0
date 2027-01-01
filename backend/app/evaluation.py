"""Synthetic detection evaluation harness (Phase 2, M3).

Runs the deterministic message/URL engines over the labelled SYNTHETIC
fixture sets in ``tests/data/`` and reports:

- total samples and bucket counts,
- expected vs observed labels,
- binary confusion matrix (suspicious vs clean), precision, recall, FPR,
- per-category recall for suspicious samples,
- ambiguous-bucket behaviour (levels/confidence — never a confident verdict),
- regression guard results (recall >= 0.99, scored FPR <= 0.10).

Run it with:  ``.venv\\Scripts\\python.exe -m app.evaluation``

HONESTY RULE (AGENTS.md §11, TESTING_STRATEGY §5): the dataset is small and
hand-crafted to exercise each rule. These numbers are REGRESSION INDICATORS
for the engine — they are NOT real-world detection accuracy and must never be
presented as such. See ``tests/data/README.md`` for dataset limitations.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.services.detection import analyze_message, analyze_url

DATA_DIR = Path(__file__).resolve().parents[1] / "tests" / "data"

RECALL_GUARD = 0.99
MEDIUM_RECALL_GUARD = 0.99
FPR_GUARD = 0.10
DETECTION_THRESHOLD = 25  # medium-or-higher; matches the documented product threshold


def wilson_interval(successes: int, total: int, z: float = 1.96) -> tuple[float, float]:
    """Return a two-sided Wilson score interval for a binomial proportion."""
    if total < 0 or successes < 0 or successes > total:
        raise ValueError("Require 0 <= successes <= total")
    if total == 0:
        return (0.0, 1.0)
    proportion = successes / total
    z2 = z * z
    denominator = 1 + z2 / total
    centre = (proportion + z2 / (2 * total)) / denominator
    margin = z * ((proportion * (1 - proportion) / total + z2 / (4 * total * total)) ** 0.5) / denominator
    return (max(0.0, centre - margin), min(1.0, centre + margin))


@dataclass(slots=True)
class SampleOutcome:
    """One fixture sample evaluated against the engine."""

    sample_id: str
    kind: str  # "message" | "url"
    bucket: str  # legitimate | suspicious | ambiguous
    expected: set[str]
    observed: set[str]
    risk_score: int
    risk_level: str
    confidence: float


@dataclass(slots=True)
class EvaluationReport:
    """Aggregated evaluation results."""

    outcomes: list[SampleOutcome] = field(default_factory=list)

    # Medium-or-higher confusion matrix (risk_score >= 25).
    true_positive: int = 0
    false_positive: int = 0
    true_negative: int = 0
    false_negative: int = 0

    # Any-indicator confusion counts independently of score escalation.
    indicator_true_positive: int = 0
    indicator_false_positive: int = 0
    indicator_true_negative: int = 0
    indicator_false_negative: int = 0

    # category -> [detected among expected, expected total]
    category_recall: dict[str, list[int]] = field(default_factory=dict)

    def add(self, outcome: SampleOutcome) -> None:
        self.outcomes.append(outcome)
        expected_positive = outcome.bucket == "suspicious"
        observed_positive = outcome.risk_score >= DETECTION_THRESHOLD
        any_indicator = bool(outcome.observed)

        if expected_positive and observed_positive:
            self.true_positive += 1
        elif not expected_positive and outcome.bucket == "legitimate" and observed_positive:
            self.false_positive += 1
        elif outcome.bucket == "legitimate" and not observed_positive:
            self.true_negative += 1
        elif expected_positive and not observed_positive:
            self.false_negative += 1

        if expected_positive and any_indicator:
            self.indicator_true_positive += 1
        elif expected_positive and not any_indicator:
            self.indicator_false_negative += 1
        elif outcome.bucket == "legitimate" and any_indicator:
            self.indicator_false_positive += 1
        elif outcome.bucket == "legitimate" and not any_indicator:
            self.indicator_true_negative += 1
        # Ambiguous samples are excluded from both binary matrices.

        if outcome.bucket == "suspicious":
            for category in outcome.expected:
                hit, total = self.category_recall.get(category, [0, 0])
                self.category_recall[category] = [
                    hit + (1 if category in outcome.observed else 0),
                    total + 1,
                ]

    @property
    def any_indicator_recall(self) -> float:
        positives = self.indicator_true_positive + self.indicator_false_negative
        return self.indicator_true_positive / positives if positives else 1.0

    @property
    def any_indicator_fpr(self) -> float:
        negatives = self.indicator_false_positive + self.indicator_true_negative
        return self.indicator_false_positive / negatives if negatives else 0.0

    @property
    def recall(self) -> float:
        """Medium-or-higher recall (risk_score >= DETECTION_THRESHOLD)."""
        positives = self.true_positive + self.false_negative
        return self.true_positive / positives if positives else 1.0

    @property
    def medium_or_higher_recall(self) -> float:
        return self.recall

    @property
    def precision(self) -> float:
        predicted = self.true_positive + self.false_positive
        return self.true_positive / predicted if predicted else 1.0

    @property
    def fpr(self) -> float:
        """Medium-or-higher false-positive rate (risk_score >= threshold)."""
        negatives = self.false_positive + self.true_negative
        return self.false_positive / negatives if negatives else 0.0

    @property
    def medium_or_higher_fpr(self) -> float:
        return self.fpr

    @property
    def recall_interval(self) -> tuple[float, float]:
        return wilson_interval(self.true_positive, self.true_positive + self.false_negative)

    @property
    def precision_interval(self) -> tuple[float, float]:
        return wilson_interval(self.true_positive, self.true_positive + self.false_positive)

    @property
    def fpr_interval(self) -> tuple[float, float]:
        return wilson_interval(self.false_positive, self.false_positive + self.true_negative)

    @property
    def guards_pass(self) -> bool:
        # Detection and escalation are separate: every suspicious fixture must
        # produce an indicator, while medium-or-higher escalation stays bounded.
        return (
            self.any_indicator_recall >= RECALL_GUARD
            and self.medium_or_higher_recall >= MEDIUM_RECALL_GUARD
            and self.fpr <= FPR_GUARD
        )


def _load_samples(filename: str) -> list[dict[str, Any]]:
    path = DATA_DIR / filename
    return json.loads(path.read_text(encoding="utf-8"))["samples"]


def _categorize(findings: list[Any]) -> set[str]:
    return {f.category for f in findings}


def evaluate_messages(samples: list[dict[str, Any]]) -> list[SampleOutcome]:
    outcomes = []
    for sample in samples:
        result = analyze_message(sample["text"], "en")
        outcomes.append(SampleOutcome(
            sample_id=sample["id"],
            kind="message",
            bucket=sample["bucket"],
            expected=set(sample.get("expected_categories", [])),
            observed=_categorize(result.findings),
            risk_score=result.assessment.risk_score,
            risk_level=result.assessment.risk_level,
            confidence=result.assessment.confidence,
        ))
    return outcomes


def evaluate_urls(samples: list[dict[str, Any]]) -> list[SampleOutcome]:
    outcomes = []
    for sample in samples:
        result = analyze_url(sample["url"])
        outcomes.append(SampleOutcome(
            sample_id=sample["id"],
            kind="url",
            bucket=sample["bucket"],
            expected=set(sample.get("expected_categories", [])),
            observed=_categorize(result.findings),
            risk_score=result.assessment.risk_score,
            risk_level=result.assessment.risk_level,
            confidence=result.assessment.confidence,
        ))
    return outcomes


def build_report() -> EvaluationReport:
    """Run both fixture datasets through the engines and aggregate."""
    report = EvaluationReport()
    for outcome in evaluate_messages(_load_samples("messages_en.json")):
        report.add(outcome)
    for outcome in evaluate_urls(_load_samples("urls.json")):
        report.add(outcome)
    return report


def _bucket_counts(outcomes: list[SampleOutcome]) -> dict[str, int]:
    counts = {"legitimate": 0, "suspicious": 0, "ambiguous": 0}
    for outcome in outcomes:
        counts[outcome.bucket] = counts.get(outcome.bucket, 0) + 1
    return counts


def format_report(report: EvaluationReport) -> str:
    """Human-readable report text (also used by the unit test)."""
    messages = [o for o in report.outcomes if o.kind == "message"]
    urls = [o for o in report.outcomes if o.kind == "url"]
    m_counts = _bucket_counts(messages)
    u_counts = _bucket_counts(urls)

    lines: list[str] = []
    lines.append("CYBERCIRCLE 2.0 - SYNTHETIC DETECTION EVALUATION")
    lines.append("=" * 52)
    lines.append("Dataset: SYNTHETIC, hand-crafted fixtures (backend/tests/data).")
    lines.append("Decision threshold: risk_score >= 25 (medium-or-higher).")
    lines.append("Numbers are REGRESSION INDICATORS for the rule engine —")
    lines.append("NOT real-world detection accuracy (AGENTS.md section 11).")
    lines.append("")
    lines.append(
        f"Messages (en): {len(messages)} samples "
        f"({m_counts['legitimate']} legitimate / {m_counts['suspicious']} suspicious / "
        f"{m_counts['ambiguous']} ambiguous)"
    )
    lines.append(
        f"URLs:          {len(urls)} samples "
        f"({u_counts['legitimate']} legitimate / {u_counts['suspicious']} suspicious / "
        f"{u_counts['ambiguous']} ambiguous)"
    )
    lines.append("")
    lines.append("Medium-or-higher confusion matrix (suspicious=+, legitimate=-;")
    lines.append("ambiguous excluded; observed + means risk_score >= 25):")
    lines.append("")
    lines.append("                 Predicted +   Predicted -")
    lines.append(f"Expected +        {report.true_positive:<12} {report.false_negative:<12}")
    lines.append(f"Expected -        {report.false_positive:<12} {report.true_negative:<12}")
    lines.append("")
    lines.append(f"Any-indicator recall:       {report.any_indicator_recall:.3f}  (guard >= {RECALL_GUARD})")
    lines.append(f"Medium-or-higher recall:    {report.medium_or_higher_recall:.3f}  (guard >= {MEDIUM_RECALL_GUARD})")
    lines.append(f"Any-indicator FPR:          {report.any_indicator_fpr:.3f}  (diagnostic)")
    lines.append(f"Medium-or-higher FPR:       {report.medium_or_higher_fpr:.3f}  (guard <= {FPR_GUARD})")
    lines.append(f"Medium-or-higher precision: {report.precision:.3f}")
    lines.append(f"95% Wilson CI - medium recall: {report.recall_interval[0]:.3f}-{report.recall_interval[1]:.3f}")
    lines.append(f"95% Wilson CI - medium precision: {report.precision_interval[0]:.3f}-{report.precision_interval[1]:.3f}")
    lines.append(f"95% Wilson CI - medium FPR: {report.fpr_interval[0]:.3f}-{report.fpr_interval[1]:.3f}")
    lines.append("")
    lines.append("Per-category recall (suspicious samples):")
    for category in sorted(report.category_recall):
        hit, total = report.category_recall[category]
        lines.append(f"  {category:<22} {hit}/{total} ({hit / total:.2f})")
    lines.append("")

    ambiguous = [o for o in report.outcomes if o.bucket == "ambiguous"]
    if ambiguous:
        levels = sorted({o.risk_level for o in ambiguous})
        max_score = max(o.risk_score for o in ambiguous)
        min_conf = min(o.confidence for o in ambiguous)
        lines.append("Ambiguous bucket behaviour (never a confident verdict):")
        lines.append(f"  levels seen: {', '.join(levels)}")
        lines.append(f"  max risk score: {max_score}  (must stay < 75)")
        lines.append(f"  min confidence: {min_conf:.2f}  (must stay < 1.0)")
        lines.append("")

    misses = [
        o for o in report.outcomes
        if o.bucket == "suspicious" and not o.expected <= o.observed
    ]
    if misses:
        lines.append("Samples with missed expected categories:")
        for o in misses:
            lines.append(
                f"  {o.sample_id}: expected {sorted(o.expected)}, observed {sorted(o.observed)}"
            )
        lines.append("")

    threshold_misses = [
        o for o in report.outcomes
        if o.bucket == "suspicious" and o.risk_score < DETECTION_THRESHOLD
    ]
    if threshold_misses:
        lines.append("Suspicious samples below the medium-or-higher threshold:")
        for o in threshold_misses:
            lines.append(
                f"  {o.sample_id} ({o.kind}): score={o.risk_score}, level={o.risk_level}, "
                f"expected={sorted(o.expected)}, observed={sorted(o.observed)}"
            )
        lines.append("")

    lines.append(
        f"Guards: any-indicator recall "
        f"{'PASS' if report.any_indicator_recall >= RECALL_GUARD else 'FAIL'}, "
        f"medium-or-higher recall {'PASS' if report.medium_or_higher_recall >= MEDIUM_RECALL_GUARD else 'FAIL'}, "
        f"medium-or-higher FPR {'PASS' if report.fpr <= FPR_GUARD else 'FAIL'}"
        f" -> {'ALL GUARDS PASS' if report.guards_pass else 'GUARD FAILURE'}"
    )
    return "\n".join(lines)


def main() -> int:
    report = build_report()
    print(format_report(report))
    return 0 if report.guards_pass else 1


if __name__ == "__main__":
    sys.exit(main())