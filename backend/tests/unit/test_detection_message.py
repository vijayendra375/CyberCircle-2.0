"""Unit tests for the deterministic message detection engine (features 6-13).

English-only product (D-024). Loads the synthetic labelled dataset from
tests/data/messages_en.json and verifies:
- every suspicious sample triggers its expected categories (recall) and
  reaches at least medium severity (regression guard),
- legitimate samples never produce medium/high/critical findings
  (false-positive guard), including legitimate security warnings,
- ambiguous samples never produce a confident high/critical verdict,
- feature 12 obfuscation robustness: zero-width characters, digit/symbol
  substitution, character-splitting spacing, and ORIGINAL-text evidence
  positions,
- feature 9 safety-context guard (contradictory evidence, zero weight),
- rule activation, malformed input, determinism and scoring invariants.

Metrics are printed in verbose mode (`pytest -s`); on this hand-crafted
fixture set they are regression indicators, not real-world estimates
(see tests/data/README.md).
"""

import json
from pathlib import Path

import pytest

from app.services.detection import analyze_message
from app.services.detection.message import (
    LEET_MAP,
    MESSAGE_RULES,
    OBFS_RULES,
    ZERO_WIDTH_BIDI,
    normalize_for_matching,
)

DATA_DIR = Path(__file__).resolve().parents[1] / "data"


def _load(name: str) -> list[dict]:
    path = DATA_DIR / name
    return json.loads(path.read_text(encoding="utf-8"))["samples"]


SAMPLES = _load("messages_en.json")


def _by_bucket(bucket: st¶»§q«^