"""Unit tests for the synthetic detection evaluation harness (M3).

The harness itself is tested like any other module: it must run over the
fixture datasets, produce a coherent confusion matrix, and its guards must
hold on the current engine. The printed numbers are regression indicators on
a small hand-crafted set — never real-world accuracy claims (the module
docstring and report text say so explicitly).
"""

from app.evaluation import (
    FPR_GUARD,
    RECALL_GUARD,
    build_report,
    format_report,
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
    assert report.recall >= RECALL_GUARD, f"recall {report.recall:.3f}"
    assert report.fpr <= FPR_GUARD, f"FPR {report.fpr:.3f}"
    assert report.guards_pass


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
    assert "Guards:" in text
    assert "ALL GUARDS PASS" in text