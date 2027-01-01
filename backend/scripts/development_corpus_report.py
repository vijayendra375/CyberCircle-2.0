"""Report development-only detection diagnostics; never call these holdout accuracy."""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any
from collections.abc import Callable

from app.services.detection import analyze_message

DATASET = Path(__file__).resolve().parents[1] / "tests/data/development/message_development.jsonl"
_METRIC_KEYS = ("any_indicator", "medium_plus", "high", "critical")


def _result_metrics(result: Any) -> dict[str, bool]:
    """Separate the presence of actionable evidence from risk escalation."""
    actionable = any(
        finding.severity != "info" and finding.weight > 0
        for finding in result.findings
    )
    level = result.assessment.risk_level
    return {
        "any_indicator": actionable,
        "medium_plus": level in {"medium", "high", "critical"},
        "high": level in {"high", "critical"},
        "critical": level == "critical",
    }


def _summarize(
    records: list[dict[str, Any]],
    analyzer: Callable[[str, str], Any] = analyze_message,
) -> dict[str, Any]:
    source = [
        record
        for record in records
        if record["source_quality"] == "public_user_report_not_independently_verified"
    ]
    benign = [
        record
        for record in records
        if record["source_quality"] == "developer_authored_synthetic_control"
    ]
    source_counts = dict.fromkeys(_METRIC_KEYS, 0)
    benign_counts = dict.fromkeys(_METRIC_KEYS, 0)
    by_category: dict[str, dict[str, int]] = defaultdict(
        lambda: {"total": 0, **dict.fromkeys(_METRIC_KEYS, 0)}
    )
    crashes: list[dict[str, str]] = []

    for record in records:
        try:
            result = analyzer(record["input"], "en")
            metrics = _result_metrics(result)
        except Exception as exc:  # report exact failing sample, not a fake pass
            crashes.append({"id": record["id"], "error": type(exc).__name__})
            continue

        if record["source_quality"] == "public_user_report_not_independently_verified":
            counts = source_counts
            category = by_category[record["source_category"]]
            category["total"] += 1
        else:
            counts = benign_counts
            category = None

        for key, detected in metrics.items():
            counts[key] += int(detected)
            if category is not None:
                category[key] += int(detected)

    def rates(counts: dict[str, int], denominator: int, suffix: str) -> dict[str, float]:
        return {
            f"{key}_{suffix}": round(counts[key] / denominator, 4) if denominator else 0.0
            for key in _METRIC_KEYS
        }

    return {
        "corpus": "development-only",
        "total": len(records),
        "source_reported_positive": len(source),
        "synthetic_benign_controls": len(benign),
        "source_reported_positive_rates": rates(source_counts, len(source), "rate"),
        "synthetic_benign_control_false_alarm_rates": rates(
            benign_counts, len(benign), "false_alarm_rate"
        ),
        "source_categories": {
            category: dict(counts) for category, counts in sorted(by_category.items())
        },
        "crashes": crashes,
        "interpretation": (
            "Development diagnostics only. any_indicator counts non-info, positive-weight "
            "findings; medium_plus, high and critical are separate risk-escalation rates. "
            "Source reports are not independently verified and synthetic controls are not "
            "real-world negatives."
        ),
    }


def main() -> int:
    records = [
        json.loads(line)
        for line in DATASET.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if len(records) < 200:
        raise SystemExit(f"Development corpus too small: {len(records)}")
    ids = [record["id"] for record in records]
    if len(ids) != len(set(ids)):
        raise SystemExit("Duplicate development record IDs")
    source = [
        record
        for record in records
        if record["source_quality"] == "public_user_report_not_independently_verified"
    ]
    benign = [
        record
        for record in records
        if record["source_quality"] == "developer_authored_synthetic_control"
    ]
    if len(source) < 100 or len(benign) < 100:
        raise SystemExit("Expected at least 100 source-reported positives and 100 synthetic benign controls")
    if any(record["split"] != "development" for record in records):
        raise SystemExit("Development corpus contains a non-development split")
    if any(record["independently_labelled"] or record["adjudicated"] for record in source + benign):
        raise SystemExit("Development data must not claim independent adjudication")

    report = _summarize(records)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 1 if report["crashes"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
