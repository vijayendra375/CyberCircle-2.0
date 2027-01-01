"""Evaluation runner for a frozen, independently adjudicated holdout JSONL.

This tool evaluates the deterministic production pipeline on a supplied holdout.
It does not establish that the dataset is representative or that declared human
adjudication is genuine. Never use the holdout to tune rules or thresholds.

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
MAX_INPUT_CHARS = 20_000


def _normalised_digest(kind: str, value: str) -> str:
    normalised = unicodedata.normalize("NFKC", value).casefold().strip()
    return hashlib.sha256(f"{kind}\\0{normalised}".encode()).hexdigest()


def load_adjudicated_holdout(path: Path) -> tuple[list[dict[str, Any]], str]:
    """Load a strict, frozen holdout and return records plus its raw-file hash."""
    raw = path.read_bytes()
    try:
        decoded = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("holdout must be UTF-8 JSONL") from exc

    records: list[dict[str, Any]] = []
    ids: set[str] = set()
    digests: set[str] = set()
    seen_kinds: set[str] = set()
    labels_by_kind: dict[str, set[str]] = defaultdict(set)

    for line_number, line in enumerate(decoded.splitlines(), start=1):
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
        if type(record["adjudicator_count"]) is not int or record["adjudicator_count"] < 2:
            raise ValueError(f"line {line_number}: at least two human adjudicators are required")
        for field in ("id", "input", "category", "rationale", "source_name",
                      "source_reference", "source_record", "license", "duplicate_group"):
            if not isinstance(record[field], str) or not record[field].strip():
                raise ValueError(f"line {line_number}: {field} must be a non-empty string")
        if len(record["input"]) > MAX_INPUT_CHARS:
            raise ValueError(f"line {line_number}: input exceeds {MAX_INPUT_CHARS} characters")
        if record["id"] in ids:
            raise ValueError(f"line {line_number}: duplicate id {record['id']!r}")
        ids.add(record["id"])
        digest = _normalised_digest(record["kind"], record["input"])
        if digest in digests:
            raise ValueError(f"line {line_number}: duplicate normalized input")
        digests.add(digest)
        seen_kinds.add(record["kind"])
        labels_by_kind[record["kind"]].add(record["label"])
        records.append(record)

    if not records:
        raise ValueError("holdout dataset is empty")
    missing_kinds = sorted(KINDS - seen_kinds)
    if missing_kinds:
        raise ValueError(f"holdout must include both message and url records; missing: {', '.join(missing_kinds)}")
    for kind in sorted(KINDS):
        binary_labels = labels_by_kind[kind] & {"suspicious", "legitimate"}
        if binary_labels != {"suspicious", "legitimate"}:
            raise ValueError(f"{kind} holdout must include both suspicious and legitimate examples")
    return records, hashlib.sha256(raw).hexdigest()


def _wilson(successes: int, total: int) -> list[float] | None:
    if total == 0:
        return None
    low, high = wilson_interval(successes, total)
    return [round(low, 4), round(high, 4)]


def _rate(successes: int, total: int) -> float | None:
    return round(successes / total, 4) if total else None


def evaluate_holdout(records: list[dict[str, Any]], dataset_sha256: str) -> dict[str, Any]:
    """Evaluate each modality separately; ambiguous records are not binary labels."""
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        result = (
            analyze_message(record["input"], "en")
            if record["kind"] == "message"
            else analyze_url(record["input"])
        )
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
        category_report = {}
        for category, (detected, total) in sorted(categories.items()):
            category_report[category] = {
                "detected": detected,
                "total": total,
                "recall": _rate(detected, total),
                "recall_95_wilson": _wilson(detected, total),
            }
        reports[kind] = {
            "n_total": len(rows),
            "n_suspicious": positives,
            "n_legitimate": negatives,
            "n_ambiguous": sum(row["label"] == "ambiguous" for row in rows),
            "confusion_matrix": {"tp": tp, "fp": fp, "tn": tn, "fn": fn},
            "recall": _rate(tp, positives),
            "recall_95_wilson": _wilson(tp, positives),
            "precision": _rate(tp, predicted_positive),
            "precision_95_wilson": _wilson(tp, predicted_positive),
            "specificity": _rate(tn, negatives),
            "fpr": _rate(fp, negatives),
            "fpr_95_wilson": _wilson(fp, negatives),
            "category_recall": category_report,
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
            "Messages and URLs are reported separately; ambiguous examples are excluded from binary metrics.",
            "Confidence intervals do not correct for sampling, source, temporal, or domain-family bias.",
            "The runner validates declared adjudication metadata; it cannot prove reviewer independence, source provenance, or licence validity.",
            "A caller must verify domain-family separation, temporal separation, and the holdout lock before running this report.",
            "This runner evaluates the deterministic detection pipeline; it does not evaluate optional Groq explanations as authoritative detection.",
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
