"""Report development-only detection diagnostics; never call these holdout accuracy."""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path

from app.services.detection import analyze_message

DATASET = Path(__file__).resolve().parents[1] / "tests/data/development/message_development.jsonl"


def main() -> int:
    records = [json.loads(line) for line in DATASET.read_text(encoding="utf-8").splitlines() if line.strip()]
    if len(records) < 200:
        raise SystemExit(f"Development corpus too small: {len(records)}")
    ids = [record["id"] for record in records]
    if len(ids) != len(set(ids)):
        raise SystemExit("Duplicate development record IDs")
    source = [r for r in records if r["source_quality"] == "public_user_report_not_independently_verified"]
    benign = [r for r in records if r["source_quality"] == "developer_authored_synthetic_control"]
    if len(source) < 100 or len(benign) < 100:
        raise SystemExit("Expected at least 100 source-reported positives and 100 synthetic benign controls")
    if any(r["split"] != "development" for r in records):
        raise SystemExit("Development corpus contains a non-development split")
    if any(r["independently_labelled"] or r["adjudicated"] for r in source + benign):
        raise SystemExit("Development data must not claim independent adjudication")
    detected = 0
    benign_high = 0
    by_category: dict[str, Counter[str]] = defaultdict(Counter)
    crashes = []
    for record in records:
        try:
            result = analyze_message(record["input"], "en")
            high = result.assessment.risk_score >= 25
        except Exception as exc:  # report exact failing sample, not a fake pass
            crashes.append((record["id"], type(exc).__name__))
            continue
        if record in source:
            detected += int(high)
            by_category[record["source_category"]]["total"] += 1
            by_category[record["source_category"]]["detected"] += int(high)
        else:
            benign_high += int(high)
    print(json.dumps({
        "corpus": "development-only",
        "total": len(records),
        "source_reported_positive": len(source),
        "synthetic_benign_controls": len(benign),
        "observed_detection_rate_on_source_reported_positives": round(detected / len(source), 4),
        "high_risk_false_alarm_rate_on_synthetic_controls": round(benign_high / len(benign), 4),
        "source_categories": {k: dict(v) for k, v in sorted(by_category.items())},
        "crashes": crashes,
        "interpretation": "Development diagnostics only; source reports are not independently verified and synthetic controls are not real-world negatives."
    }, indent=2, sort_keys=True))
    return 1 if crashes else 0


if __name__ == "__main__":
    raise SystemExit(main())
