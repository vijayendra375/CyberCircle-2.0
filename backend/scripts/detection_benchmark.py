"""Evaluate CyberCircle against an independently labelled, held-out JSONL dataset.

The dataset is intentionally not fabricated here. The evaluator refuses synthetic
fixtures and requires provenance/adjudication metadata for every held-out record.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from app.services.detection import analyze_message, analyze_url

REQUIRED = {
    "id", "kind", "label", "input", "source_reference", "labeler_id",
    "independently_labelled", "adjudicated", "split",
}


def load_records(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        raise SystemExit(
            f"Missing independent held-out dataset: {path}. See "
            "tests/data/held_out/README.md; synthetic regression fixtures are not a substitute."
        )
    records = []
    seen: set[str] = set()
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError as exc:
            raise SystemExit(f"Invalid JSON on line {line_number}: {exc}") from exc
        missing = REQUIRED - item.keys()
        if missing:
            raise SystemExit(f"Line {line_number} missing fields: {sorted(missing)}")
        if item["id"] in seen:
            raise SystemExit(f"Duplicate benchmark id: {item['id']}")
        seen.add(item["id"])
        if item["kind"] not in {"message", "url"}:
            raise SystemExit(f"Unsupported kind on line {line_number}")
        if item["label"] not in {"legitimate", "suspicious"}:
            raise SystemExit(f"Label must be legitimate or suspicious on line {line_number}")
        if item["split"] != "held_out":
            raise SystemExit(f"Every record must be held_out (line {line_number})")
        if item["independently_labelled"] is not True or item["adjudicated"] is not True:
            raise SystemExit(f"Line {line_number} is not independently labelled and adjudicated")
        if not str(item["source_reference"]).strip() or not str(item["labeler_id"]).strip():
            raise SystemExit(f"Line {line_number} needs source and labeler provenance")
        if not str(item["input"]).strip():
            raise SystemExit(f"Empty input on line {line_number}")
        records.append(item)
    return records


def confusion(records: list[dict[str, Any]]) -> dict[str, int | float]:
    counts = Counter({"tp": 0, "fp": 0, "tn": 0, "fn": 0})
    for record in records:
        if record["kind"] == "message":
            result = analyze_message(record["input"], "en")
        else:
            result = analyze_url(record["input"])
        predicted = result.assessment.risk_score >= 25
        actual = record["label"] == "suspicious"
        if actual and predicted:
            counts["tp"] += 1
        elif not actual and predicted:
            counts["fp"] += 1
        elif not actual and not predicted:
            counts["tn"] += 1
        else:
            counts["fn"] += 1
    tp, fp, tn, fn = (counts[k] for k in ("tp", "fp", "tn", "fn"))
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    specificity = tn / (tn + fp) if tn + fp else 0.0
    fpr = fp / (fp + tn) if fp + tn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        **counts,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "specificity": round(specificity, 4),
        "false_positive_rate": round(fpr, 4),
        "f1": round(f1, 4),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--dataset",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "tests/data/held_out/labels.jsonl",
    )
    parser.add_argument("--minimum-total-per-kind", type=int, default=100)
    parser.add_argument("--minimum-per-class", type=int, default=30)
    parser.add_argument("--minimum-recall", type=float, default=0.90)
    parser.add_argument("--maximum-false-positive-rate", type=float, default=0.05)
    args = parser.parse_args()

    records = load_records(args.dataset)
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        grouped[record["kind"]].append(record)

    failed = False
    for kind in ("message", "url"):
        subset = grouped[kind]
        labels = Counter(item["label"] for item in subset)
        if len(subset) < args.minimum_total_per_kind:
            print(f"{kind}: FAIL — {len(subset)} records; need {args.minimum_total_per_kind}")
            failed = True
            continue
        if any(labels[label] < args.minimum_per_class for label in ("legitimate", "suspicious")):
            print(f"{kind}: FAIL — class counts {dict(labels)}; need {args.minimum_per_class} each")
            failed = True
            continue
        metrics = confusion(subset)
        print(f"{kind}: {json.dumps(metrics, sort_keys=True)}")
        if (
            metrics["recall"] < args.minimum_recall
            or metrics["false_positive_rate"] > args.maximum_false_positive_rate
        ):
            failed = True

    if failed:
        print("HELD-OUT BENCHMARK: FAIL — do not use this result to claim detection accuracy.")
        return 1
    print("HELD-OUT BENCHMARK: PASS — thresholds met on the supplied labelled sample only.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
