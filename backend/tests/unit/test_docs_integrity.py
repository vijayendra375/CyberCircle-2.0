"""Documentation integrity regression test (bug DOC-1, fixed 2026-12-19).

Every project document must stay strict UTF-8 with no control characters
(tabs included — no document in this repo uses them), no lone CR bytes and
no U+FFFD replacement characters. This guards against a recurrence of the
encoding corruption found during the Agent A verification pass: raw cp1252
bytes breaking UTF-8, BEL/BS/tab artifacts, and a corrupted migration id in
DECISIONS.md (SECURITY_STANDARD.md §8, bug DOC-1).

Scope: docs/*.md plus the root README/AGENTS/.gitignore/.env.example.
frontend/AGENTS.md is intentionally excluded (auto-managed by the Next.js
tooling).
"""

import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]

DOC_FILES = [
    *sorted((REPO_ROOT / "docs").glob("*.md")),
    REPO_ROOT / "README.md",
    REPO_ROOT / "AGENTS.md",
    REPO_ROOT / ".gitignore",
    REPO_ROOT / ".env.example",
]

# Control characters forbidden anywhere in documentation (includes tab).
_CONTROL_CHARS = re.compile(rb"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_LONE_CR = re.compile(rb"\r(?!\n)")


def test_doc_file_list_is_not_empty():
    # Guard against a silently empty scan (e.g. moved docs directory).
    assert len(DOC_FILES) >= 15, f"expected the full doc set, found {len(DOC_FILES)}"
    missing = [str(p) for p in DOC_FILES if not p.is_file()]
    assert not missing, f"missing documentation files: {missing}"


@pytest.mark.parametrize("doc", DOC_FILES, ids=lambda p: p.name)
def test_doc_is_strict_utf8_without_corruption(doc: Path):
    raw = doc.read_bytes()

    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        pytest.fail(
            f"{doc.name} is not valid UTF-8 (invalid byte at offset {exc.start}): "
            f"{raw[max(0, exc.start - 20) : exc.start + 20]!r}"
        )

    control_hits = [f"0x{b:02x}" for b in _CONTROL_CHARS.findall(raw)]
    assert not control_hits, f"{doc.name} contains control characters {control_hits[:8]}"

    lone_cr = len(_LONE_CR.findall(raw))
    assert lone_cr == 0, f"{doc.name} contains {lone_cr} lone CR byte(s) (use CRLF or LF)"

    fffd = text.count("\ufffd")
    assert fffd == 0, f"{doc.name} contains {fffd} U+FFFD replacement character(s)"
