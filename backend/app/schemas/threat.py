"""Pydantic contracts for the threat intelligence monitor (feature 39).

Shapes follow the agreed frontend contract in
``frontend/src/lib/community-api.ts`` (OpenCode B). `state`/`mode` use the
client's vocabulary live | cached | sample | unavailable:

- ``sample``   clearly-labelled seeded demonstration rows (source
               ``sample-advisory``); never presented as live intelligence;
- ``live``     ingested from a configured provider, most recent successful
               refresh within the cache TTL;
- ``cached``   served from the local store, older than the TTL (awaiting a
               permitted refresh);
- ``unavailable`` no provider configured or the last refresh failed and no
               items could be served.

Nothing else is ever presented as live (AGENTS.md Module H rules; feature
39-A4). No external source is fetched unless its URL is operator-configured
in ``THREAT_FEED_URLS``; user-submitted URLs are never fetched.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

from app.models.enums import Freshness
from app.schemas.common import UtcDateTime

ThreatState = Literal["live", "cached", "sample", "unavailable"]


class ThreatItemData(BaseModel):
    id: int
    source: str
    source_id: str
    title: str
    category: str
    summary: str
    advisory_url: str | None = None
    published_at: UtcDateTime | None = None
    fetched_at: UtcDateTime
    freshness: Freshness
    confidence: float
    limitations: str | None = None
    educational_note: str | None = None
    state: ThreatState


class ThreatItemPage(BaseModel):
    items: list[ThreatItemData]
    total: int
    page: int


class ThreatStatus(BaseModel):
    """Honest source state (feature 39-A4): never a fabricated live feed."""

    provider_configured: bool
    mode: ThreatState
    last_refreshed_at: UtcDateTime | None = None
    ttl_minutes: int | None = None
    items_count: int


class ThreatRefreshResult(BaseModel):
    """POST /threats/refresh outcome (role-gated, throttled).

    `status` is an honest machine-readable token: ok | no_provider |
    throttled | error. Per-source detail is logged server-side without
    secrets.
    """

    status: str
    items_count: int
    refreshed_at: UtcDateTime | None = None
