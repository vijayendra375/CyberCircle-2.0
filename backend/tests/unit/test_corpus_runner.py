"""Unit tests: the H1 regression corpus runner.

These tests assert the corpus HARD RULES (no crashes; benign traps stay
below High) and that the runner's exit code is 0. They deliberately do NOT
assert accuracy — the corpora are small developer-written samples
(docs/SCORING.md records the known false negatives).
"""

import json

from app.eval.run_corpus import (
    FIXTURES_DIR,
    _run_message,
    _run_url,
    evaluate_corpus,
    main,
)


def _load(name: str) -> list[dict]:
    return json.loads((FIXTURES_DIR / name).read_text(encoding="utf-8"))["samples"]


def test_message_corpus_meets_hard_rules():
    results = evaluate_corpus(_load("message_corpus.json"), _run_message)
    assert len(results) == 32
    assert not any(r.crash for r in results), "engine crashed on a corpus item"
    traps = [r for r in results if r.trap]
    assert len(traps) >= 4, "corpus must include the required traps"
    assert all(not r.predicted_positive for r in traps), "a trap reached High"
    suspicious = [r for r in results if r.label == "suspicious"]
    assert len(suspicious) >= 18


def test_url_corpus_meets_hard_rules():
    results = evaluate_corpus(_load("url_corpus.json"), _run_url)
    assert len(results) == 32
    assert not any(r.crash for r in results), "engine crashed on a corpus item"
    traps = [r for r in results if r.trap]
    assert traps, "corpus must include traps (IP host, punycode, port)"
    assert all(not r.predicted_positive for r in traps), "a trap reached High"
    suspicious = [r for r in results if r.label == "suspicious"]
    assert len(suspicious) >= 18


def test_runner_exit_code_is_zero():
    assert main() == 0