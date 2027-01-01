"""Evaluation runner for a frozen, independently adjudicated holdout JSONL.

This runner refuses development or AI-only-labelled data. It never tunes rules.
Run: python scripts/independent_holdout_report.py PATH_TO_FROZEN_JSONL
"""
from __future__ import annotations

import hashlib
import json
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from app.evaluation import DETECTION_THRESHOLD, wilson_interval
from app.services.detection import analyze_message, analyze_url

REQUIRED = {
    "id", "kind", "input", "label", "category", "rationale",
    "source_name", "source_reference", "source_record", "license",
    "split", "independently_labelled", "adjudicated",
    "adjudicator_count", "duplicate_group",
}
LABELS = {"suspicious", "legitimate", "ambiguous"}
KINDS = {"message", "url"}


def _normalised_digest(kind: str, value: str) -> str:
    normalised = unicodedata.normalize("NFKC", value).casefold().strip()
    return hashlib.sha256(f"{kind}\\0{normalised}".encode("utf-8")).hexdigest()


def load_adjudicated_holdout(path: Path) -> tuple[list[dict[str, Any]], str]:
    raw = path.read_bytes()
    records: list[dict[str, Any]] = []
    ids: set[str] = set()
    digests: set[str] = set()
    for line_number, line in enumerate(raw.decode("utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"line {line_number}: invalid JSON: {exc.msg}") from exc
        if not isinstance(record, dict):
            raise ValueError(f"line {line_number}: each record must be an object")
        missing = sorted(REQUIRED - record.keys())
        if missing:
            raise ValueError(f"line {line_number}: missing fields: {', '.join(missing)}")
        if record["kind"] not in KINDS or record["label"] not in LABELS:
            raise ValueError(f"line {line_number}: unsupported kind or label")
        if record["split"] != "holdout":
            raise ValueError(f"line {line_number}: only split='holdout' is accepted")
        if record["independently_labelled"] is not True or record["adjudicated"] is not True:
            raise ValueError(f"line {line_number}: independent labelling and adjudication are required")
        if not isinstance(record["adjudicator_count"], int) or record["adjudicator_count"] < 2:
            raise ValueError(f"line {line_number}: at least two human adjudicators are required")
        for field in ("id", "input", "category", "rationale", "source_name",
                      "source_reference", "source_record", "license", "duplicate_group"):
            if not isinstance(record[field], str) or not record[field].strip():
                raise ValueError(f"line {line_number}: {field} must be a non-empty string")
        if record["id"] in ids:
            raise ValueError(f"line {line_number}: duplicate id {record['id']!r}")
        ids.add(record["id"])
        digest = _normalised_digest(record["kind"], record["input"])
        if digest in digests:
            raise ValueError(f"line {line_number}: duplicate normalized input")
        digests.add(digest)
        records.append(record)
    if not records:
        raise ValueError("holdout dataset is empty")
    return records, hashlib.sha256(raw).hexdigest()


def _wilson(successes: int, total: int) -> list[float]:
    low, high = wilson_interval(successes, total)
    return [round(low, 4), round(high, 4)]


def evaluate_holdout(records: list[dict[str, Any]], dataset_sha256: str) -> dict[str, Any]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        if record["kind"] == "message":
            result = analyze_message(record["input"], "en")
        else:
            result = analyze_url(record["input"])
        grouped[record["kind"]].append({
            **record,
            "risk_score": result.assessment.risk_score,
            "risk_level": result.assessment.risk_level,
            "detected_categories": sorted({finding.category for finding in result.findings}),
        })

    reports: dict[str, Any] = {}
    for kind in sorted(KINDS):
        rows = grouped[kind]
        tp = fp = tn = fn = 0
        categories: dict[str, list[int]] = defaultdict(lambda: [0, 0])
        ambiguous_levels: Counter[str] = Counter()
        for row in rows:
            predicted = row["risk_score"] >= DETECTION_THRESHOLD
            if row["label"] == "suspicious":
                tp += int(predicted)
                fn += int(not predicted)
                bucket = categories[row["category"]]
                bucket[0] += int(row["category"] in row["detected_categories"])
                bucket[1] += 1
            elif row["label"] == "legitimate":
                fp += int(predicted)
                tn += int(not predicted)
            else:
                ambiguous_levels[row["risk_level"]] += 1
        positives, negatives = tp + fn, fp + tn
        predicted_positive = tp + fp
        reports[kind] = {
            "n_total": len(rows),
            "n_suspicious": positives,
            "n_legitimate": negatives,
            "n_ambiguous": sum(1 for row in rows if row["label"] == "ambiguous"),
            "confusion_matrix": {"tp": tp, "fp": fp, "tn": tn, "fn": fn},
            "recall": round(tp / positives, 4) if positives else None,
            "recall_95_wilson": _wilson(tp, positives),
            "precision": round(tp / predicted_positive, 4) if predicted_positive else None,
            "precision_95_wilson": _wilson(tp, predicted_positive),
            "specificity": round(tn / negatives, 4) if negatives else None,
            "fpr": round(fp / negatives, 4) if negatives else None,
            "fpr_95_wilson": _wilson(fp, negatives),
            "category_recall": {
                category: {
                    "detected": values[0],
                    "total": values[1],
                    "recall": round(values[0] / values[1], 4),
                }
                for category, values in sorted(categories.items())
            },
            "ambiguous_risk_levels": dict(sorted(ambiguous_levels.items())),
            "sample_adequacy": (
                "at_least_60_per_binary_class"
                if positives >= 60 and negatives >= 60
                else "exploratory_below_60_per_binary_class"
            ),
        }
    return {
        "dataset_sha256": dataset_sha256,
        "dataset_version": "caller-managed-frozen-holdout",
        "decision_threshold": DETECTION_THRESHOLD,
        "independent_adjudication_required": True,
        "kind_results": reports,
        "limitations": [
            "Metrics describe this frozen sample, not population-level accuracy.",
            "Messages and URLs are reported separately.",
            "Ambiguous examples are excluded from the binary confusion matrix.",
            "Confidence intervals do not correct for sampling or source bias.",
            "The runner validates declared adjudication metadata; it cannot prove reviewer independence or source licence validity.",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("Usage: python scripts/independent_holdout_report.py PATH_TO_FROZEN_JSONL", file=sys.stderr)
        return 2
    try:
        records, digest = load_adjudicated_holdout(Path(args[0]))
        report = evaluate_holdout(records, digest)
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        print(f"HOLDOUT NOT RUN: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
