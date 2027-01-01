"""Unit tests for search query normalization and LIKE-wildcard escaping."""

import pytest

from app.core.errors import ValidationFailed
from app.services.search import escape_like, search


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("plain", "plain"),
        ('100%_off\\now', "100\\%\\_off\\\\now"),
        ("%%%%", "\\%\\%\\%\\%"),
        ("__", "\\_\\_"),
        ("\\", "\\\\"),
    ],
)
def test_escape_like_escapes_every_wildcard_and_the_escape_character(raw, expected):
    assert escape_like(raw) == expected


def test_search_rejects_query_shorter_than_two_characters_after_normalization():
    with pytest.raises(ValidationFailed) as excinfo:
        search(None, None, query=" a ", result_type="all")  # type: ignore[arg-type]
    assert excinfo.value.status_code == 422


def test_search_rejects_empty_and_whitespace_queries():
    for query in ("", "   ", "\t\n"):
        with pytest.raises(ValidationFailed):
            search(None, None, query=query, result_type="all")  # type: ignore[arg-type]


def test_search_rejects_query_longer_than_100_characters():
    with pytest.raises(ValidationFailed) as excinfo:
        search(None, None, query="x" * 101, result_type="all")  # type: ignore[arg-type]
    assert "100" in excinfo.value.message
