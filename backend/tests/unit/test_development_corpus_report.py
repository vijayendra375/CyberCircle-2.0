"""Tests for development-only detection diagnostic semantics."""
from types import SimpleNamespace

from scripts.development_corpus_report import _summarize


def _record(identifier: str, quality: str, category: str = "banking") -> dict[str, str | bool]:
    return {
        "id": identifier,
        "source_quality": quality,
        "source_category": category,
        "input": f"synthetic {identifier}",
        "split": "development",
        "independently_labelled": False,
        "adjudicated": False,
    }


def _result(severity: str, weight: int, level: str) -> SimpleNamespace:
    return SimpleNamespace(
        findings=[SimpleNamespace(severity=severity, weight=weight)] if weight else [],
        assessment=SimpleNamespace(risk_level=level),
    )


def test_report_separates_any_indicator_from_medium_plus_escalation() -> None:
    records = [
        _record("source-low", "public_user_report_not_independently_verified"),
        _record("source-medium", "public_user_report_not_independently_verified"),
        _record("benign-info", "developer_authored_synthetic_control"),
        _record("benign-low", "developer_authored_synthetic_control"),
    ]
    results = iter(
        [
            _result("low", 5, "low"),
            _result("high", 35, "medium"),
            _result("info", 0, "low"),
            _result("low", 3, "low"),
        ]
    )

    report = _summarize(records, lambda _message, _language: next(results))

    assert report["source_reported_positive_rates"] == {
        "any_indicator_rate": 0.5,
        "medium_plus_rate": 0.5,
        "high_rate": 0.0,
        "critical_rate": 0.0,
    }
    assert report["synthetic_benign_control_false_alarm_rates"] == {
        "any_indicator_false_alarm_rate": 0.5,
        "medium_plus_false_alarm_rate": 0.0,
        "high_false_alarm_rate": 0.0,
        "critical_false_alarm_rate": 0.0,
    }
    assert report["source_categories"]["banking"]["total"] == 2
