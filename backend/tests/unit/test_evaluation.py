"""Unit tests for the synthetic detection evaluation harness (M3).

The harness itself is tested like any other module: it must run over the
fixture datasets, produce a coherent confusion matrix, and its guards must
hold on the current engine. The printed numbers are regression indicators on
a small hand-crafted set — never real-world accuracy claims (the module
docstring and report text say so explicitly).
"""

from app.evaluation import (
    DETECTION_THRESHOLD,
    EvaluationReport,
    FPR_GUARD,
    RECALL_GUARD,
    SampleOutcome,
    build_report,
    format_report,
    wilson_interval,
)


def test_report_covers_both_datasets():
    report = build_report()
    kinds = {o.kind for o in report.outcomes}
    assert kinds == {"message", "url"}
    assert len(report.outcomes) >= 50  # 35 messages + 20 URLs at the time of writing


def test_confusion_matrix_is_coherent():
    report = build_report()
    # Matrix counts must be consistent with the aggregate rates.
    positives = report.true_positive + report.false_negative
    negatives = report.false_positive + report.true_negative
    assert positives > 0 and negatives > 0
    if positives:
        assert abs(report.recall - report.true_positive / positives) < 1e-9
    if negatives:
        assert abs(report.fpr - report.false_positive / negatives) < 1e-9
    predicted = report.true_positive + report.false_positive
    if predicted:
        assert abs(report.precision - report.true_positive / predicted) < 1e-9


def test_guards_hold_on_current_engine():
    report = build_report()
    assert report.any_indicator_recall >= RECALL_GUARD, (
        f"any-indicator recall {report.any_indicator_recall:.3f}"
    )
    assert report.medium_or_higher_fpr <= FPR_GUARD, (
        f"medium-or-higher FPR {report.medium_or_higher_fpr:.3f}"
    )
    assert report.guards_pass


def test_report_lists_suspicious_samples_below_medium_threshold():
    report = build_report()
    text = format_report(report)
    below_threshold = [
        outcome for outcome in report.outcomes
        if outcome.bucket == "suspicious" and outcome.risk_score < DETECTION_THRESHOLD
    ]
    if below_threshold:
        assert "Suspicious samples below the medium-or-higher threshold:" in text
        for outcome in below_threshold:
            assert outcome.sample_id in text


def test_no_suspicious_sample_misses_its_expected_categories():
    report = build_report()
    for outcome in report.outcomes:
        if outcome.bucket == "suspicious":
            assert outcome.expected <= outcome.observed, (
                f"{outcome.sample_id}: expected {sorted(outcome.expected)}, "
                f"observed {sorted(outcome.observed)}"
            )


def test_ambiguous_samples_never_escalate():
    report = build_report()
    ambiguous = [o for o in report.outcomes if o.bucket == "ambiguous"]
    assert ambiguous
    for outcome in ambiguous:
        assert outcome.risk_level in {"low", "medium"}
        assert outcome.risk_score < 75
        assert outcome.confidence < 1.0


def test_report_text_is_honest_and_complete():
    report = build_report()
    text = format_report(report)
    assert "SYNTHETIC" in text
    assert "NOT real-world detection accuracy" in text
    assert "Predicted +" in text and "Predicted -" in text
    assert "Per-category recall" in text
    assert "Any-indicator recall" in text
    assert "Medium-or-higher recall" in text
    assert "Medium-or-higher FPR" in text
    assert "Guards:" in text
    assert "ALL GUARDS PASS" in text or "GUARD FAILURE" in text

def test_binary_confusion_uses_medium_or_higher_threshold():
    report = EvaluationReport()
    report.add(SampleOutcome("below", "message", "suspicious", set(), set(), 24, "low", 0.5))
    report.add(SampleOutcome("at", "message", "suspicious", set(), set(), 25, "medium", 0.5))
    report.add(SampleOutcome("benign", "message", "legitimate", set(), set(), 24, "low", 0.5))
    report.add(SampleOutcome("false-alarm", "message", "legitimate", set(), set(), 25, "medium", 0.5))
    assert DETECTION_THRESHOLD == 25
    assert (report.true_positive, report.false_negative) == (1, 1)
    assert (report.false_positive, report.true_negative) == (1, 1)


def test_wilson_interval_is_bounded_and_handles_empty_samples():
    low, high = wilson_interval(8, 10)
    assert 0 <= low < 0.8 < high <= 1
    assert wilson_interval(0, 0) == (0.0, 1.0)


def test_wilson_interval_rejects_invalid_counts():
    import pytest
    with pytest.raises(ValueError):
        wilson_interval(3, 2)
