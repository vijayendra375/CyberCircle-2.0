"""Unit tests for the deterministic URL detection engine (features 14-18).

Loads the synthetic fixture set from tests/data/urls.json and verifies:
- structural rules (scheme, IP, TLD, userinfo, subdomains, IP encodings),
- lookalike/typosquatting and its false-positive exclusions,
- Unicode/IDN/punycode and invisible-character handling,
- shortener detection,
- deterministic normalization, malformed input, determinism,
- the module rule: URLs are strings only â€” the engine performs no I/O.
"""

import json
import re
from pathlib import Path

import pytest

from app.services.detection import analyze_message, analyze_url
from app.services.detection.url import (
    URL_RULES,
    _edit_distance,
    _extract_registrable_domain,
    _normalize_url,
)

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
URL_SAMPLES = json.loads((DATA_DIR / "urls.json").read_text(encoding="utf-8"))["samples"]


def _by_bucket(bucket: str) -> list[dict]:
    return [s for s in URL_SAMPLES if s["bucket"] == bucket]


def _categories(result) -> set[str]:
    return {f.category for f in result.findings}


# --------------------------------------------------------------------------- #
# Dataset-driven behaviour
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("sample", URL_SAMPLES, ids=lambda s: s["id"])
def test_url_samples(sample):
    result = analyze_url(sample["url"])
    detected = _categories(result)
    expected = set(sample["expect¶»§q«^