"""Unit tests: deterministic similarity clustering (feature 34).

Pure-function tests: normalization, stopword filtering, Jaccard math,
threshold behaviour (calibrated bands), tie-breaking determinism, order
independence and label derivation. All phrases are fictional.
"""

import app.services.clustering as clustering
from app.services.clustering import (
    LABEL_MAX_CHARS,
    SIMILARITY_THRESHOLD,
    best_cluster_match,
    derive_label,
    jaccard,
    normalize_for_similarity,
    tokenize,
)

# Fictional scam phrasings (synthetic, no real entities).
SCHOLARSHIP_A = (
    "A message claimed I won a scholarship and asked for a Rs 500 "
    "processing fee via UPI."
)
SCHOLARSHIP_B = (
    "I was told to pay a processing charge before a scholarship amount "
    "could be released."
)
OTP_SCAM = (
    "Someone pretended to be bank support and asked me to read out a "
    "one-time code."
)
OTP_SCAM_CALLER = (
    "A caller claimed to be from my bank and asked for a code sent to my "
    "phone."
)
EXAM_LINK = (
    "I received an exam-result link with a strange domain. I did not open "
    "it and wanted to check."
)


def test_normalization_lowercases_and_hashes_digit_runs():
    assert normalize_for_similarity("Pay Rs 500 Now!!") == "pay rs # now"


def test_tokenize_drops_stopwords_and_single_chars():
    # "A", "from", "me", "on", "the" are stopwords or single chars.
    assert tokenize("A message from me on the prize") == {"message", "prize"}
    assert tokenize("") == set()
    assert tokenize("   ") == set()


def test_jaccard_basics():
    assert jaccard({"a", "b"}, {"a", "b", "c", "d"}) == 0.5
    assert jaccard({"a", "b", "c"}, {"a", "b", "x", "y"}) == 0.4
    assert jaccard({"a", "b"}, {"c"}) == 0.0
    assert jaccard(set(), {"a"}) == 0.0


def test_trivial_variants_join():
    tokens_a = tokenize(SCHOLARSHIP_A)
    # Number variant: digit runs normalize to the same token.
    assert jaccard(tokens_a, tokenize(SCHOLARSHIP_A.replace("Rs 500", "Rs 700"))) == 1.0
    # Extra suffix variant: measured 0.769, above the 0.45 threshold.
    suffix_sim = jaccard(tokens_a, tokenize(SCHOLARSHIP_A + " Please help me urgently."))
    assert suffix_sim >= SIMILARITY_THRESHOLD
    assert best_cluster_match(tokenize(SCHOLARSHIP_A + " Please help me urgently."), [(7, tokens_a)]) == 7
    # Case/punctuation variant: 1.0.
    assert jaccard(tokens_a, tokenize(SCHOLARSHIP_A.lower().replace(".", ""))) == 1.0


def test_different_scams_stay_separate():
    tokens_a = tokenize(SCHOLARSHIP_A)
    for other in (
        tokenize(SCHOLARSHIP_B),   # rephrased same scam: 0.125 (documented limitation)
        tokenize(OTP_SCAM),        # 0.053
        tokenize(OTP_SCAM_CALLER), # 0.133
        tokenize(EXAM_LINK),       # 0.0
    ):
        assert jaccard(tokens_a, other) < SIMILARITY_THRESHOLD
        assert best_cluster_match(tokens_a, [(7, other)]) is None


def test_otp_rephrasing_stays_below_threshold():
    # Measured 0.214 — different wording, separate clusters (limitation).
    sim = jaccard(tokenize(OTP_SCAM), tokenize(OTP_SCAM_CALLER))
    assert sim < SIMILARITY_THRESHOLD


def test_threshold_boundary_is_inclusive(monkeypatch):
    # intersection 2, union 5 => exactly 0.40.
    a = {"alpha", "beta", "gamma"}
    b = {"alpha", "beta", "delta", "eps"}
    exact = jaccard(a, b)
    assert exact == 0.4
    monkeypatch.setattr(clustering, "SIMILARITY_THRESHOLD", exact)
    assert best_cluster_match(a, [(3, b)]) == 3  # inclusive: score >= threshold
    monkeypatch.setattr(clustering, "SIMILARITY_THRESHOLD", exact + 0.01)
    assert best_cluster_match(a, [(3, b)]) is None


def test_ties_resolve_to_lowest_cluster_id():
    tokens = {"pay", "fee", "scholarship", "release", "message"}
    candidates = [
        (9, {"pay", "fee", "scholarship", "release", "message"}),
        (2, {"pay", "fee", "scholarship", "release", "message"}),
        (5, {"pay", "fee", "scholarship", "release", "message"}),
    ]
    assert best_cluster_match(tokens, candidates) == 2


def test_order_independence():
    tokens_a = tokenize(SCHOLARSHIP_A)
    tokens_variant = tokenize(SCHOLARSHIP_A + " Please help me urgently.")
    other = tokenize(OTP_SCAM)
    forward = [(1, other), (7, tokens_a)]
    backward = [(7, tokens_a), (1, other)]
    assert best_cluster_match(tokens_variant, forward) == 7
    assert best_cluster_match(tokens_variant, backward) == 7


def test_digit_runs_make_amount_variants_identical():
    a = tokenize("pay a fee of Rs 500 to release the prize")
    b = tokenize("pay a fee of Rs 700 to release the prize")
    assert best_cluster_match(b, [(4, a)]) == 4


def test_calibration_bands_still_hold():
    # The 0.45 threshold must sit between the measured non-join max (0.214)
    # and the trivial-variant min join (0.769). Regression-locks the rationale.
    non_join_max = max(
        jaccard(tokenize(SCHOLARSHIP_A), tokenize(other))
        for other in (SCHOLARSHIP_B, OTP_SCAM, OTP_SCAM_CALLER, EXAM_LINK)
    )
    min_join = jaccard(
        tokenize(SCHOLARSHIP_A),
        tokenize(SCHOLARSHIP_A + " Please help me urgently."),
    )
    assert SIMILARITY_THRESHOLD == 0.45
    assert non_join_max < SIMILARITY_THRESHOLD <= min_join


def test_derive_label_truncates_and_collapses_whitespace():
    long_text = "  " + ("word " * 60).strip() + "  "
    label = derive_label(long_text)
    assert len(label) <= LABEL_MAX_CHARS + 3  # +3 for the ellipsis
    assert label.endswith("...")
    assert "  " not in label
    short = derive_label("Simple scam report about a fee.")
    assert short == "Simple scam report about a fee."


def test_clustering_is_deterministic_across_runs():
    tokens_variant = tokenize(SCHOLARSHIP_A + " Please help me urgently.")
    tokens_a = tokenize(SCHOLARSHIP_A)
    candidates = [(1, tokenize(OTP_SCAM)), (7, tokens_a)]
    first = best_cluster_match(tokens_variant, candidates)
    for _ in range(5):
        assert best_cluster_match(tokens_variant, candidates) == first
