"""Deterministic similarity clustering for community reports (feature 34).

Algorithm (documented, no randomness, no network):

1. Normalize each redacted report: lowercase, digit runs -> ``#``, every
   non-alphanumeric character -> space, whitespace collapsed.
2. Tokenize into word sets, dropping a small documented English stopword
   list and single-character tokens.
3. Similarity = Jaccard(token A, token B) = |A & B| / |A | B|.
4. A new report joins the existing cluster (same category only) with the
   highest similarity at or above ``SIMILARITY_THRESHOLD`` (0.45). Ties
   resolve to the LOWEST cluster id, so results never depend on candidate
   order (order independence is regression-tested).
5. Otherwise a new cluster is created; its label is the first
   ``LABEL_MAX_CHARS`` characters of the redacted content (single-spaced).

Threshold calibration (measured 2026-12-19 on the fictional phrases pinned
in ``tests/unit/test_clustering.py``; a heuristic prior, NOT a calibrated
model — never described as accuracy):

- trivially rephrased duplicates join: number variant 1.000, extra-suffix
  variant 0.769, case/punctuation variant 1.000  -> minimum join 0.769
- different scams stay separate: 0.000 - 0.214    -> maximum non-join 0.214
- 0.45 sits between the two bands (2.1x above the max non-join, 1.7x below
  the min join).

Honest limitation: reports describing the SAME scam in genuinely different
words (measured 0.125 - 0.214) form separate clusters. Clustering targets
duplicate/near-duplicate spam flooding (34-A3); semantic deduplication
would need an embedding model and is deliberately out of scope (exact
duplicates are already rejected by the content_hash dedupe, feature 33-A1).

Clustering compares against the member reports of existing clusters; a
report without a cluster is never a join candidate (new submissions always
join or create a cluster).
"""

from __future__ import annotations

import re
from collections.abc import Iterable

SIMILARITY_THRESHOLD = 0.45
LABEL_MAX_CHARS = 120

STOPWORDS = frozenset(
    {
        "a", "an", "and", "are", "as", "at", "be", "been", "but", "by",
        "can", "could", "did", "do", "does", "for", "from", "had", "has",
        "have", "he", "her", "him", "his", "i", "if", "in", "into", "is",
        "it", "its", "me", "my", "not", "of", "on", "or", "our", "said",
        "she", "should", "so", "some", "than", "that", "the", "their",
        "them", "then", "there", "these", "they", "this", "those",
        "through", "to", "was", "we", "were", "what", "when", "which",
        "who", "will", "with", "would", "you", "your",
    }
)

_DIGIT_RUN_RE = re.compile(r"\d+")
_NON_ALNUM_RE = re.compile(r"[^a-z0-9#]+")
_WHITESPACE_RE = re.compile(r"\s+")


def normalize_for_similarity(text: str) -> str:
    """Lowercase, digit runs -> '#', non-alphanumerics -> space, collapse."""
    lowered = text.lower()
    with_digits = _DIGIT_RUN_RE.sub("#", lowered)
    spaced = _NON_ALNUM_RE.sub(" ", with_digits)
    return _WHITESPACE_RE.sub(" ", spaced).strip()


def tokenize(text: str) -> set[str]:
    """Word set of the normalized text (stopwords and single chars dropped)."""
    normalized = normalize_for_similarity(text)
    if not normalized:
        return set()
    return {word for word in normalized.split(" ") if word not in STOPWORDS and len(word) > 1}


def jaccard(a: set[str], b: set[str]) -> float:
    """Jaccard similarity; 0.0 when either side is empty."""
    if not a or not b:
        return 0.0
    intersection = len(a & b)
    union = len(a | b)
    if union == 0:
        return 0.0
    return intersection / union


def best_cluster_match(
    tokens: set[str], candidates: Iterable[tuple[int, set[str]]]
) -> int | None:
    """Return the cluster id to join, or None when no candidate qualifies.

    Deterministic: highest Jaccard at or above the threshold wins; ties
    resolve to the lowest cluster id regardless of candidate order.
    """
    best_id: int | None = None
    best_score = 0.0
    for cluster_id, candidate_tokens in candidates:
        score = jaccard(tokens, candidate_tokens)
        if score < SIMILARITY_THRESHOLD:
            continue
        if score > best_score or (
            score == best_score and (best_id is None or cluster_id < best_id)
        ):
            best_id = cluster_id
            best_score = score
    return best_id


def derive_label(redacted_content: str) -> str:
    """Cluster label from redacted content: single-spaced, truncated."""
    collapsed = " ".join(redacted_content.split())
    if len(collapsed) <= LABEL_MAX_CHARS:
        return collapsed
    return collapsed[:LABEL_MAX_CHARS].rstrip() + "..."
