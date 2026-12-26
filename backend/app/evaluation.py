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
FPR_GUARD = 0.10
POSITIVE_SCORE_THRESHOLD = 25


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

    # Binary confusion over suspicious (expected +) vs legitimate (expected -).
    true_positive: int = 0
    false_positive: int = 0
    true_negative: int = 0
    false_negative: int = 0

    # category -> [detected among expected, expected total]
    category_recall: dict[str, list[int]] = field(default_factory=dict)

    def add(self, outcome: SampleOutcome) -> None:
        self.outcomes.append(outcome)
        expected_positive = outcome.bucket == "suspicious"
        observed_positive = outcome.risk_score >= POSITIVE_SCORE_THRESHOLD
        if expected_positive and observed_positive:
            self.true_positive += 1
        elif not expected_positive and outcome.bucket == "legitimate" and observed_positive:
            self.false_positive += 1
        elif outcome.bucket == "legitimate" and not observed_positive:
            self.true_negative += 1
        elif expected_positive and not observed_positive:
            self.false_negative += 1
        # Ambiguous samples are excluded from the binary matrix by design.

        if outcome.bucket == "suspicious":
            for category in outcome.expected:
                hit, total = self.category_recall.get(category, [0, 0])
                self.category_recall[category] = [
                    hit + (1 if category in outcome.observed else 0),
                    total + 1,
                ]

    @property
    def recall(self) -> float:
        positives = self.true_positive + self.false_negative
        return self.true_positive / positives if positives else 1.0

    @property
    def precision(self) -> float:
        predicted = self.true_positive + self.false_positive
        return self.true_positive / predicted if predicted else 1.0

    @property
    def fpr(self) -> float:
        negatives = self.false_positive + self.true_negative
        return self.false_positive / negatives if negatives else 0.0

    @property
    def f1(self) -> float:
        denominator = 2 * self.true_positive + self.false_positive + self.false_negative
        return 2 * self.true_positive / denominator if denominator else 1.0

    def confusion_for(self, kind: str) -> dict[str, int]:
        tp = fp = tn = fn = 0
        for item in self.outcomes:
            if item.kind != kind or item.bucket == "ambiguous":
                continue
            expected_positive = item.bucket == "suspicious"
            observed_positive = item.risk_score >= POSITIVE_SCORE_THRESHOLD
            if expected_positive and observed_positive:
                tp += 1
            elif expected_positive:
                fn += 1
            elif observed_positive:
                fp += 1
            else:
                tn += 1
        return {"tp": tp, "fp": fp, "tn": tn, "fn": fn}

    @property
    def guards_pass(self) -> bool:
        return self.recall >= RECALL_GUARD and self.fpr <= FPR_GUARD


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
    lines.append("CYBERCIRCLE 2.0 — SYNTHETIC DETECTION EVALUATION")
    lines.append("=" * 52)
    lines.append("Dataset: SYNTHETIC, hand-crafted fixtures (backend/tests/data).")
    lines.append("Numbers are REGRESSION INDICATORS for the rule engine —")
    lines.append("NOT real-world detection accuracy (AGENTS.md §11).")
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
    lines.append("Binary confusion matrix (suspicious=+, legitimate=-;")
    lines.append(f"ambiguous excluded; observed + means risk_score >= {POSITIVE_SCORE_THRESHOLD}):")
    lines.append("")
    lines.append("                 Predicted +   Predicted -")
    lines.append(f"Expected +        {report.true_positive:<12} {report.false_negative:<12}")
    lines.append(f"Expected -        {report.false_positive:<12} {report.true_negative:<12}")
    lines.append("")
    lines.append(f"Recall:    {report.recall:.3f}  (guard >= {RECALL_GUARD})")
    lines.append(f"Precision: {report.precision:.3f}")
    lines.append(f"F1:        {report.f1:.3f}")
    lines.append(f"FPR:       {report.fpr:.3f}  (guard <= {FPR_GUARD})")
    lines.append("")
    lines.append("Per-kind confusion matrices (ambiguous excluded):")
    for kind, label in (("message", "Messages"), ("url", "URLs")):
        matrix = report.confusion_for(kind)
        lines.append(f"  {label:<8} TP={matrix['tp']} FP={matrix['fp']} TN={matrix['tn']} FN={matrix['fn']}")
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

    lines.append(
        f"Guards: recall {'PASS' if report.recall >= RECALL_GUARD else 'FAIL'}, "
        f"scored FPR {'PASS' if report.fpr <= FPR_GUARD else 'FAIL'}"
        f" -> {'ALL GUARDS PASS' if report.guards_pass else 'GUARD FAILURE'}"
    )
    return "\n".join(lines)


def main() -> int:
    report = build_report()
    print(format_report(report))
    return 0 if report.guards_pass else 1


if __name__ == "__main__":
    sys.exit(main())