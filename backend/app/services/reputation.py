"""Reputation service interface (feature 19, D-008).

A reputation lookup is a METADATA-ONLY query about a domain (age/category/
flags). It never retrieves the URL's page content, never resolves the
submitted URL for content, and never probes the host.

No live provider is configured in this demonstration: the default
``UnconfiguredReputationProvider`` returns an explicit ``Unavailable``
result, the URL scan confidence is capped and flagged accordingly, and the
UI shows an honest "reputation data unavailable" state. A real provider can
be added later behind the same protocol after its terms, quota and pricing
are verified — a stub is never presented as a live lookup.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol, runtime_checkable


def _now_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


@dataclass(frozen=True, slots=True)
class ReputationOk:
    """A successful metadata lookup from a real, traceable source."""

    domain: str
    source: str
    retrieved_at: str
    # Provider-defined metadata; kept as plain data so no invented fields.
    data: dict[str, object]


@dataclass(frozen=True, slots=True)
class ReputationUnavailable:
    """An explicit, honest unavailable state (never fabricated data)."""

    reason: str
    retrieved_at: str


ReputationResult = ReputationOk | ReputationUnavailable


@runtime_checkable
class ReputationProvider(Protocol):
    """Metadata-only reputation lookup contract."""

    name: str

    def lookup(self, domain: str) -> ReputationResult:
        """Return ReputationOk(data) or ReputationUnavailable(reason).

        Implementations must not fetch the URL's page content and must not
        raise on unknown domains (return Unavailable instead).
        """
        ...


class UnconfiguredReputationProvider:
    """Default provider: nothing configured → always explicitly unavailable.

    This is the Phase 2 state. It exists so callers exercise the same code
    path a configured provider would, and the unavailable reason is surfaced
    verbatim in scan results (confidence cap + UI note).
    """

    name = "none"

    def __init__(self, reason: str = "no reputation provider is configured for this demonstration") -> None:
        self._reason = reason

    def lookup(self, domain: str) -> ReputationResult:
        return ReputationUnavailable(reason=self._reason, retrieved_at=_now_iso())


def get_reputation_provider() -> ReputationProvider:
    """Return the configured provider (unconfigured until an operator adds one).

    Wiring point for a future approved provider: construct it here from
    settings (e.g. REPUTATION_API_KEY / REPUTATION_API_BASE) after verifying
    terms, quota, pricing and data handling. Until then the honest
    unavailable state is returned.
    """
    return UnconfiguredReputationProvider()