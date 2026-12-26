"""Unit tests for the operator provider check (app.ai.check_provider).

Only the UNCONFIGURED path is exercised here: the configured path performs a
real network request, which tests must never do (mocked contract tests cover
the client logic instead).
"""

from app.ai.check_provider import main


def test_unconfigured_env_reports_not_verified_and_makes_no_request(monkeypatch, capsys):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_MODEL", raising=False)
    assert main() == 0
    out = capsys.readouterr().out
    assert "NOT VERIFIED" in out
    assert "No request was made" in out


def test_key_without_model_still_reports_not_verified(monkeypatch, capsys):
    monkeypatch.setenv("GROQ_API_KEY", "whatever")
    monkeypatch.delenv("GROQ_MODEL", raising=False)
    assert main() == 0
    out = capsys.readouterr().out
    assert "NOT VERIFIED" in out
