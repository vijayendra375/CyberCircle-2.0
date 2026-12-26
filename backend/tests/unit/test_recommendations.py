"""Unit tests for the deterministic recommendation mapping (feature 26)."""

from app.services.recommendations import recommendations_for


def test_category_mapping_is_deterministic_and_ordered():
    recs = recommendations_for(
        ["context", "credential_request", "impersonation"],
    )
    # Fixed priority order: credential, impersonation, ... context last.
    categories = [r.category for r in recs]
    assert categories == ["credential_request", "impersonation", "context"]


def test_categories_are_deduplicated():
    recs = recommendations_for(["urgency", "urgency", "urgency"])
    assert len(recs) == 1
    assert recs[0].category == "urgency"


def test_empty_findings_gives_honest_general_note():
    recs = recommendations_for([])
    assert len(recs) == 1
    assert recs[0].category is None
    assert "not a guarantee" in recs[0].text.lower()


def test_contradicted_note_appended_once():
    recs = recommendations_for(["credential_request"], any_contradicted=True)
    notes = [r for r in recs if r.category is None]
    assert len(notes) == 1
    assert "safety or negation context" in notes[0].text.lower()
    # The scored category recommendation is still present.
    assert any(r.category == "credential_request" for r in recs)


def test_unknown_category_is_skipped_not_invented():
    recs = recommendations_for(["nonexistent_category"])
    # No mapping → falls back to the honest general note, never invented advice.
    assert len(recs) == 1
    assert recs[0].category is None


def test_recommendations_never_instruct_visiting_the_suspicious_content():
    for category in (
        "url_structure", "lookalike_domain", "homograph", "shortener",
        "credential_request", "payment_pressure", "impersonation", "urgency",
        "context", "reputation", "other",
    ):
        for rec in recommendations_for([category]):
            lowered = rec.text.lower()
            assert "visit the link" not in lowered
            assert "click the link" not in lowered
            assert "open the url" not in lowered