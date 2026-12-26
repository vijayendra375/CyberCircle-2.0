"""Unit tests for the reputation provider interface (feature 19, D-008).

The Phase 2 state is an explicitly *unconfigured* provider: lookups return an
honest unavailable result, never fabricated data, and the module performs no
network I/O of its own.
"""

from pathlib import Path

from app.services.reputation import (
    ReputationOk,
    ReputationProvider,
    ReputationUnavailable,
    UnconfiguredReputationProvider,
    get_reputation_provider,
)
from app.services.scan import lookup_reputation


def test_default_provider_is_unconfigured_and_honest():
    provider = get_reputation_provider()
    assert isinstance(provider, UnconfiguredReputationProvider)
    assert isinstance(provider, ReputationProvider)  # protocol conformance
    result = provider.lookup("example.com")
    assert isinstance(result, ReputationUnavailable)
    assert "configured" in result.reason.lower()
    assert result.retrieved_at.endswith("Z")


def test_lookup_reputation_reports_unavailable_without_fabrication():
    result = lookup_reputation("example.com")
    assert result["available"] is False
    assert result["source"] == "none"
    assert result["message"]
    # No invented reputation values anywhere in the payload.
    assert "data" not in result


def test_ok_result_shape_is_metadata_only():
    ok = ReputationOk(
        domain="example.com",
        source="test-fixture",
        retrieved_at="2026-12-20T00:00:00Z",
        data={"category": "education"},
    )
    assert ok.domain == "example.com"
    assert ok.data["category"] == "education"
    assert ok.retrieved_at.endswith("Z")


def test_reputation_module_performs_no_network_io():
    """Feature 19 module rule: metadata-only interface, no HTTP clients."""
    package_file = (
        Path(__file__).resolve().parents[2] / "app" / "services" / "reputation.py"
    )
    source = package_file.read_text(encoding="utf-8")
    for forbidden in ("httpx", "requests", "urlopen", "socket", "aiohttp"):
        assert forbidden not in source, f"reputation module must not import {forbidden}"