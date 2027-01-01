"""Integrity and crash-safety checks for the development-only message corpus."""
import json
from pathlib import Path

from app.services.detection import analyze_message

DATASET = Path(__file__).resolve().parents[1] / "data/development/message_development.jsonl"


def test_development_corpus_has_balanced_source_and_control_examples():
    records = [json.loads(line) for line in DATASET.read_text(encoding="utf-8").splitlines()]
    assert len(records) == 240
    assert len({r["id"] for r in records}) == 240
    source = [r for r in records if r["source_quality"] == "public_user_report_not_independently_verified"]
    benign = [r for r in records if r["source_quality"] == "developer_authored_synthetic_control"]
    assert len(source) == 120
    assert len(benign) == 120
    assert all(r["split"] == "development" for r in records)
    assert all(not r["independently_labelled"] and not r["adjudicated"] for r in records)


def test_development_corpus_messages_are_nonempty_and_detector_does_not_crash():
    records = [json.loads(line) for line in DATASET.read_text(encoding="utf-8").splitlines()]
    for record in records:
        assert record["input"].strip()
        result = analyze_message(record["input"], "en")
        assert 0 <= result.assessment.risk_score <= 100
