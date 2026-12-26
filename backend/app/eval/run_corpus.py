"""Regression corpus runner (H1).

Run:  .venv\\Scripts\\python.exe -m app.eval.run_corpus

Loads the developer-written fictional corpora
(``backend/tests/fixtures/{message,url}_corpus.json``), runs the REAL
deterministic engines over every item, and prints per-label counts plus a
confusion matrix at the High threshold (predicted positive = risk level
high or critical).

HARD RULES (exit code 1 on violation):
- No item may crash the engine.
- Every benign TRAP must stay BELOW High (levels high/critical are
  forbidden for trap items).

False positives/negatives are reported honestly but do NOT fail the run —
the corpora are small developer-written samples, not accuracy measurements.
Engines are deterministic and perform no network I/O (enforced separately
by the detection no-network tests).
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.services.detection import analyze_message, analyze_url

FIXTURES_DIR = Path(__file__).resolve().parents[2] / "tests" / "fixtures"
HIGH_LEVELS = {"high", "critical"}

HEADING = (
    "Regression corpus: fictional samples written by the developers. "
    "This is NOT an accuracy measurement."
)


@dataclass
class ItemResult:
    item_id: str
    label: str
    trap: bool
    predicted_positive: bool
    observed_level: str
    expected_levels: list[str]
    expected_categories: list[str]
    observed_categories: list[str]
    crash: str | None = None


def _as_value(value: Any) -> str:
    """Engines may return enums or plain strings depending on the path."""
    return value.value if hasattr(value, "value") else str(value)


def _run_message(item: dict[str, Any]) -> tuple[str, list[str]]:
    result = analyze_message(item["text"], "en")
    return _as_value(result.assessment.risk_level), [_as_value(f.category) for f in result.findings]


def _run_url(item: dict[str, Any]) -> tuple[str, list[str]]:
    result = analyze_url(item["url"])
    return _as_value(result.assessment.risk_level), [_as_value(f.category) for f in result.findings]


def evaluate_corpus(samples: list[dict[str, Any]], runner) -> list[ItemResult]:
    results: list[ItemResult] = []
    for item in samples:
        try:
            level, categories = runner(item)
        except Exception as exc:
            results.append(
                ItemResult(
                    item_id=item["id"],
                    label=item["label"],
                    trap=bool(item.get("trap", False)),
                    predicted_positive=True,
                    observed_level="crash",
                    expected_levels=item.get("expected_levels", []),
                    expected_categories=item.get("categories", []),
                    observed_categories=[],
                    crash=f"{type(exc).__name__}: {exc}",
                )
            )
            continue
        results.append(
            ItemResult(
                item_id=item["id"],
                label=item["label"],
                trap=bool(item.get("trap", False)),
                predicted_positive=level in HIGH_LEVELS,
                observed_level=level,
                expected_levels=item.get("expected_levels", []),
                expected_categories=item.get("categories", []),
                observed_categories=categories,
            )
        )
    return results


def _confusion(results: list[ItemResult]) -> dict[str, dict[str, int]]:
    matrix = {
        "benign": {"predicted_negative": 0, "predicted_positive": 0},
        "suspicious": {"predicted_negative": 0, "predicted_positive": 0},
    }
    for result in results:
        column = "predicted_positive" if result.predicted_positive else "predicted_negative"
        if result.label in matrix:
            matrix[result.label][column] += 1
    return matrix


def _report(name: str, results: list[ItemResult]) -> list[str]:
    lines = [f"== {name} =="]
    counts = {"benign": 0, "suspicious": 0}
    for result in results:
        counts[result.label] = counts.get(result.label, 0) + 1
    lines.append(f"items: {len(results)} (benign={counts['benign']}, suspicious={counts['suspicious']})")

    matrix = _confusion(results)
    lines.append("confusion matrix at the High threshold (positive = high/critical):")
    lines.append("                    predicted-negative  predicted-positive")
    for label in ("benign", "suspicious"):
        lines.append(
            f"  {label:<10}      {matrix[label]['predicted_negative']:>8}"
            f"                {matrix[label]['predicted_positive']:>8}"
        )

    # False positives: benign predicted positive. False negatives: the reverse.
    false_positives = [r for r in results if r.label == "benign" and r.predicted_positive]
    false_negatives = [r for r in results if r.label == "suspicious" and not r.predicted_positive]
    lines.append(f"false positives ({len(false_positives)}):")
    for r in false_positives:
        lines.append(f"  - {r.item_id} observed={r.observed_level} trap={r.trap}")
    lines.append(f"false negatives ({len(false_negatives)}):")
    for r in false_negatives:
        lines.append(f"  - {r.item_id} observed={r.observed_level}")

    # Category mismatches are warnings, not failures (categories are
    # informational in the corpus schema).
    mismatches = [
        r
        for r in results
        if r.expected_categories
        and not set(r.expected_categories) <= set(r.observed_categories)
    ]
    if mismatches:
        lines.append(
            f"category-mismatch warnings ({len(mismatches)}): "
            + ", ".join(r.item_id for r in mismatches)
        )
    return lines


def main() -> int:
    print(HEADING)
    print()

    message_corpus = json.loads(
        (FIXTURES_DIR / "message_corpus.json").read_text(encoding="utf-8")
    )
    url_corpus = json.loads(
        (FIXTURES_DIR / "url_corpus.json").read_text(encoding="utf-8")
    )

    message_results = evaluate_corpus(message_corpus["samples"], _run_message)
    url_results = evaluate_corpus(url_corpus["samples"], _run_url)
    all_results = message_results + url_results

    for line in _report("messages", message_results):
        print(line)
    print()
    for line in _report("urls", url_results):
        print(line)

    # --- Hard rules (mission H1): no crashes; benign traps below High ----- #
    violations: list[str] = []
    band_warnings: list[str] = []
    for result in all_results:
        if result.crash:
            violations.append(f"CRASH {result.item_id}: {result.crash}")
        elif result.trap and result.predicted_positive:
            violations.append(
                f"TRAP-VIOLATION {result.item_id}: benign trap observed at "
                f"{result.observed_level} (must stay below High)"
            )
        if not result.crash and result.observed_level not in set(result.expected_levels):
            band_warnings.append(
                f"{result.item_id}: observed {result.observed_level} "
                f"outside expected {result.expected_levels}"
            )

    print()
    if band_warnings:
        print(f"level-band warnings ({len(band_warnings)}):")
        for warning in band_warnings:
            print(f"  - {warning}")
    if violations:
        print(f"RULE VIOLATIONS ({len(violations)}):")
        for violation in violations:
            print(f"  - {violation}")
        return 1
    print("hard rules: PASS (no crashes; all benign traps below High)")
    return 0


if __name__ == "__main__":
    sys.exit(main())