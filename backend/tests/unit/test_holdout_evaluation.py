from __future__ import annotations

import json

import pytest

from app.holdout_evaluation import load_adjudicated_holdout


def _record(kind: str, label: str, sample_id: str) -> dict[str, object]:
    return {
        "id": sample_id,
        "kind": kind,
        "input": f"synthetic {kind} sample {sample_id}",
        "label": label,
        "category": "test_family",
        "rationale": "Test-only record for validator behaviour.",
        "source_name": "test source",
        "source_reference": "https://example.invalid/dataset-card",
        "source_record": sample_id,
        "license": "CC0-1.0 test fixture",
        "split": "holdout",
        "independently_labelled": True,
        "adjudicated": True,
        "adjudicator_count": 2,
        "duplicate_group": sample_id,
    }


def _write(tmp_path, rows: list[dict[str, object]]):
    path = tmp_path / "holdout.jsonl"
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    return path


def test_holdout_accepts_both_modalities_and_binary_classes(tmp_path):
    rows = [
        _record("message", "suspicious", "m1"),
        _record("message", "legitimate", "m2"),
        _record("url", "suspicious", "u1"),
        _record("url", "legitimate", "u2"),
    ]
    records, digest = load_adjudicated_holdout(_write(tmp_path, rows))
    assert len(records) == 4
    assert len(digest) == 64


def test_holdout_rejects_missing_modality(tmp_path):
    rows = [
        _record("message", "suspicious", "m1"),
        _record("message", "legitimate", "m2"),
    ]
    with pytest.raises(ValueError, match="both message and url"):
        load_adjudicated_holdout(_write(tmp_path, rows))


def test_holdout_rejects_missing_binary_class_per_modality(tmp_path):
    rows = [
        _record("message", "suspicious", "m1"),
        _record("url", "suspicious", "u1"),
        _record("url", "legitimate", "u2"),
    ]
    with pytest.raises(ValueError, match="message holdout must include both"):
        load_adjudicated_holdout(_write(tmp_path, rows))


@pytest.mark.parametrize("field,value", [
    ("independently_labelled", "true"),
    ("adjudicated", 1),
    ("adjudicator_count", True),
])
def test_holdout_rejects_non_strict_adjudication_metadata(tmp_path, field, value):
    rows = [
        _record("message", "suspicious", "m1"),
        _record("message", "legitimate", "m2"),
        _record("url", "suspicious", "u1"),
        _record("url", "legitimate", "u2"),
    ]
    rows[0][field] = value
    with pytest.raises(ValueError):
        load_adjudicated_holdout(_write(tmp_path, rows))


def test_holdout_rejects_duplicate_normalized_input(tmp_path):
    rows = [
        _record("message", "suspicious", "m1"),
        _record("message", "legitimate", "m2"),
        _record("url", "suspicious", "u1"),
        _record("url", "legitimate", "u2"),
    ]
    rows[1]["input"] = rows[0]["input"].upper()
    with pytest.raises(ValueError, match="duplicate normalized input"):
        load_adjudicated_holdout(_write(tmp_path, rows))


def test_holdout_rejects_oversized_input(tmp_path):
    rows = [
        _record("message", "suspicious", "m1"),
        _record("message", "legitimate", "m2"),
        _record("url", "suspicious", "u1"),
        _record("url", "legitimate", "u2"),
    ]
    rows[0]["input"] = "x" * 20_001
    with pytest.raises(ValueError, match="exceeds"):
        load_adjudicated_holdout(_write(tmp_path, rows))
