"""Threat intelligence ingestion and honest state (feature 39).

Hard rules (AGENTS.md Module H; mission security requirements):

- Only operator-configured feed URLs (``THREAT_FEED_URLS``) are ever
  fetched. User-submitted URLs are never fetched and no user input reaches
  this module's network path (SSRF guard).
- Bounded requests: hard timeout, redirects are NOT followed, response size
  cap, item-count cap, defensive JSON parsing with per-item field
  validation.
- Honesty: seeded rows are labelled ``sample`` (source ``sample-advisory``)
  and are never presented as live intelligence; a missing or failed provider
  yields an ``unavailable`` state — never fabricated items. Items are
  described as published reports, never as observed attacks (39-A3).
- Refresh is role-gated at the router (moderator/admin) and throttled
  server-side (minimum interval + DB-derived floor) to respect provider
  quotas. The in-memory throttle floor is per process (documented like
  D-028); ingested items' ``fetched_at`` acts as a restart-resilient floor.

State vocabulary (matches the frontend contract): live | cached | sample |
unavailable.
"""

from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timedelta
from urllib.parse import urlsplit

import httpx
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import ValidationFailed
from app.core.time import as_aware, utcnow
from app.models.enums import Freshness
from app.models.threat import ThreatItem
from app.schemas.threat import (
    ThreatItemData,
    ThreatItemPage,
    ThreatRefreshResult,
    ThreatState,
    ThreatStatus,
)
from app.services.search import escape_like

logger = logging.getLogger("cybercircle.threats")

SAMPLE_SOURCE = "sample-advisory"

FEED_TIMEOUT_S = 10.0
MAX_RESPONSE_BYTES = 1_000_000  # 1 MB — oversized bodies are discarded
MAX_ITEMS_PER_FEED = 200  # bounded parsing per refresh
MIN_REFRESH_INTERVAL_S = 900.0  # 15 minutes between refreshes (quota respect)
FRESH_WINDOW = timedelta(hours=72)  # published within 72 h => fresh (39-A2)

PAGE_SIZE = 20
PAGE_MAX = 1000
QUERY_MIN_LENGTH = 2
QUERY_MAX_LENGTH = 100

TITLE_MAX_CHARS = 300
SUMMARY_MAX_CHARS = 5000
CATEGORY_MAX_CHARS = 80
ADVISORY_URL_MAX_CHARS = 500
SOURCE_ID_MAX_CHARS = 160
SOURCE_MAX_CHARS = 120

# Per-process throttle floor (single-process demo; the DB fetched_at of
# ingested items is the restart-resilient floor — see module docstring).
_last_refresh_monotonic: float | None = None


def _provider_urls(settings: Settings) -> list[str]:
    """Configured feed URLs; https-only in the production profile.

    Malformed entries (no host) are skipped. URLs are operator configuration,
    never user input; they may carry query tokens, so logs reference the
    host only.
    """
    raw = (settings.threat_feed_urls or "").strip()
    if not raw:
        return []
    urls: list[str] = []
    for part in raw.split(","):
        candidate = part.strip()
        if not candidate:
            continue
        split = urlsplit(candidate)
        if not split.netloc:
            logger.warning("threat_feed_skipped reason=malformed_url")
            continue
        if settings.is_production and split.scheme != "https":
            logger.warning(
                "threat_feed_skipped reason=non_https_in_production host=%s",
                split.netloc,
            )
            continue
        urls.append(candidate)
    return urls


def compute_freshness(published_at: datetime | None, now: datetime) -> Freshness:
    """fresh: published within 72 h; stale: older; unknown: no timestamp."""
    if published_at is None:
        return Freshness.unknown
    published = as_aware(published_at)
    if now - published <= FRESH_WINDOW:
        return Freshness.fresh
    return Freshness.stale


def _parse_feed_datetime(raw: object) -> datetime | None:
    """Parse an ISO-8601 feed timestamp; naive values are treated as UTC."""
    if not isinstance(raw, str) or not raw.strip():
        return None
    text = raw.strip()
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    return as_aware(parsed)


def _sanitize_advisory_url(raw: object) -> str | None:
    """Only http(s) advisory links survive; anything else becomes None.

    The frontend renders advisory links as text, but the backend never
    persists javascript:/data:/file: style URLs (defence in depth).
    """
    if not isinstance(raw, str):
        return None
    candidate = raw.strip()
    if not candidate or len(candidate) > ADVISORY_URL_MAX_CHARS:
        return None
    split = urlsplit(candidate)
    if split.scheme not in ("http", "https") or not split.netloc:
        return None
    return candidate


def _validate_items(payload: object) -> list[dict[str, object]]:
    """Defensively validate a parsed feed payload (bounded, safe parsing).

    Expected shape: a JSON array of objects with at least ``id``, ``title``
    and ``summary``; ``category``, ``published_at`` and ``url`` are
    optional. Invalid items are skipped (count is logged, never fabricated
    into valid ones). At most ``MAX_ITEMS_PER_FEED`` items are accepted.
    """
    if not isinstance(payload, list):
        return []
    validated: list[dict[str, object]] = []
    skipped = 0
    for entry in payload[:MAX_ITEMS_PER_FEED]:
        if not isinstance(entry, dict):
            skipped += 1
            continue
        raw_id = entry.get("id")
        title = entry.get("title")
        summary = entry.get("summary")
        if raw_id is None or not isinstance(title, str) or not title.strip():
            skipped += 1
            continue
        if not isinstance(summary, str) or not summary.strip():
            skipped += 1
            continue
        source_id = str(raw_id).strip()[:SOURCE_ID_MAX_CHARS]
        if not source_id:
            skipped += 1
            continue
        category = entry.get("category")
        validated.append(
            {
                "source_id": source_id,
                "title": title.strip()[:TITLE_MAX_CHARS],
                "summary": summary.strip()[:SUMMARY_MAX_CHARS],
                "category": (
                    str(category).strip()[:CATEGORY_MAX_CHARS]
                    if isinstance(category, str) and str(category).strip()
                    else "other"
                ),
                "published_at": _parse_feed_datetime(entry.get("published_at")),
                "advisory_url": _sanitize_advisory_url(entry.get("url")),
            }
        )
    if skipped:
        logger.warning("threat_feed_items_skipped count=%d", skipped)
    return validated


def _fetch_source(
    client: httpx.Client, url: str
) -> tuple[bool, str, list[dict[str, object]]]:
    """Fetch + parse ONE configured feed. Never raises; honest result.

    Streaming read with a hard size cap (bounded memory), redirects are NOT
    followed (SSRF guard), and the JSON payload is defensively validated.
    """
    try:
        with client.stream("GET", url) as response:
            if response.status_code != 200:
                return False, f"http_{response.status_code}", []
            chunks: list[bytes] = []
            size = 0
            for chunk in response.iter_bytes():
                size += len(chunk)
                if size > MAX_RESPONSE_BYTES:
                    return False, "response_too_large", []
                chunks.append(chunk)
            body = b"".join(chunks)
    except httpx.TimeoutException:
        return False, "timeout", []
    except httpx.HTTPError:
        return False, "network_error", []
    try:
        payload = json.loads(body)
    except ValueError:
        return False, "malformed_json", []
    if not isinstance(payload, list):
        return False, "unexpected_shape", []
    return True, "ok", _validate_items(payload)


def _last_success(db: Session) -> datetime | None:
    """Most recent successful ingest of a configured-feed item (DB floor)."""
    latest = db.scalar(
        select(func.max(ThreatItem.fetched_at)).where(
            ThreatItem.source != SAMPLE_SOURCE
        )
    )
    return as_aware(latest) if latest is not None else None


def _counts(db: Session) -> tuple[int, int]:
    total = db.scalar(select(func.count(ThreatItem.id))) or 0
    ingested = (
        db.scalar(
            select(func.count(ThreatItem.id)).where(
                ThreatItem.source != SAMPLE_SOURCE
            )
        )
        or 0
    )
    return total, ingested


def _throttled(db: Session, now_mono: float, now_utc: datetime) -> bool:
    if (
        _last_refresh_monotonic is not None
        and now_mono - _last_refresh_monotonic < MIN_REFRESH_INTERVAL_S
    ):
        return True
    db_floor = _last_success(db)
    return (
        db_floor is not None
        and now_utc - db_floor < timedelta(seconds=MIN_REFRESH_INTERVAL_S)
    )


def _upsert_items(
    db: Session, source: str, items: list[dict[str, object]], now: datetime
) -> int:
    """Insert/update ingested items by (source, source_id). Returns count.

    Updates refresh title/summary/category/published_at/fetched_at/freshness
    only; confidence, limitations and educational_note are preserved (never
    overwritten with invented values).
    """
    source = source[:SOURCE_MAX_CHARS]
    affected = 0
    for item in items:
        row = db.scalar(
            select(ThreatItem).where(
                ThreatItem.source == source,
                ThreatItem.source_id == item["source_id"],
            )
        )
        published_at = item["published_at"]
        if row is None:
            db.add(
                ThreatItem(
                    source=source,
                    source_id=item["source_id"],
                    title=item["title"],
                    category=item["category"],
                    summary=item["summary"],
                    advisory_url=item["advisory_url"],
                    published_at=published_at,
                    fetched_at=now,
                    freshness=compute_freshness(published_at, now),
                )
            )
        else:
            row.title = item["title"]
            row.category = item["category"]
            row.summary = item["summary"]
            row.advisory_url = item["advisory_url"]
            row.published_at = published_at
            row.fetched_at = now
            row.freshness = compute_freshness(published_at, now)
        affected += 1
    return affected


def refresh_feeds(
    db: Session,
    *,
    settings: Settings | None = None,
    transport: httpx.BaseTransport | None = None,
) -> ThreatRefreshResult:
    """Refresh all configured feeds (role-gated at the router; throttled).

    ``transport`` is injectable for tests (httpx.MockTransport). With no
    configured provider the result is the honest ``no_provider`` state — no
    request is made. Failures per source are logged (host only, never full
    URLs) and surfaced through ``get_status``; they never fabricate items.
    """
    settings = settings if settings is not None else get_settings()
    urls = _provider_urls(settings)
    total, _ = _counts(db)
    last_success = _last_success(db)

    if not urls:
        return ThreatRefreshResult(
            status="no_provider", items_count=total, refreshed_at=last_success
        )

    now_mono = time.monotonic()
    now_utc = utcnow()
    # Manual refreshes are ALSO throttled (quota respect during a demo with
    # multiple moderators); the router's rate limit is the abuse backstop.
    if _throttled(db, now_mono, now_utc):
        return ThreatRefreshResult(
            status="throttled", items_count=total, refreshed_at=last_success
        )

    any_ok = False
    with httpx.Client(
        timeout=FEED_TIMEOUT_S, follow_redirects=False, transport=transport
    ) as client:
        for url in urls:
            ok, detail, items = _fetch_source(client, url)
            host = urlsplit(url).netloc
            if ok:
                any_ok = True
                count = _upsert_items(db, url, items, now_utc)
                logger.info(
                    "threat_feed_refresh host=%s result=ok items=%d", host, count
                )
            else:
                logger.warning(
                    "threat_feed_refresh host=%s result=%s", host, detail
                )

    global _last_refresh_monotonic
    _last_refresh_monotonic = now_mono
    db.commit()
    total_after, _ = _counts(db)
    return ThreatRefreshResult(
        status="ok" if any_ok else "error",
        items_count=total_after,
        refreshed_at=utcnow() if any_ok else None,
    )


def get_status(db: Session, *, settings: Settings | None = None) -> ThreatStatus:
    """Honest source state (feature 39-A4). Never claims a live feed that
    is not configured and successfully refreshed."""
    settings = settings if settings is not None else get_settings()
    urls = _provider_urls(settings)
    total, ingested = _counts(db)
    last_success = _last_success(db)
    ttl = timedelta(minutes=settings.threat_intel_cache_ttl_minutes)
    now = utcnow()

    if not urls:
        mode: ThreatState = "sample" if total > 0 else "unavailable"
    elif ingested > 0 and last_success is not None and now - last_success <= ttl:
        mode = "live"
    elif ingested > 0:
        mode = "cached"
    else:
        mode = "unavailable"

    return ThreatStatus(
        provider_configured=bool(urls),
        mode=mode,
        last_refreshed_at=last_success,
        ttl_minutes=settings.threat_intel_cache_ttl_minutes,
        items_count=total,
    )


def list_items(
    db: Session,
    *,
    page: int,
    category: str | None,
    freshness: Freshness | None,
    query: str | None,
    settings: Settings | None = None,
) -> ThreatItemPage:
    """Stored items with filters + server-computed honest per-item state."""
    if page < 1 or page > PAGE_MAX:
        raise ValidationFailed(
            f"Page must be between 1 and {PAGE_MAX}.",
            details=[
                {
                    "field": "page",
                    "issue": f"Page must be between 1 and {PAGE_MAX}.",
                }
            ],
        )
    settings = settings if settings is not None else get_settings()
    urls = _provider_urls(settings)
    provider_configured = bool(urls)
    last_success = _last_success(db)
    ttl = timedelta(minutes=settings.threat_intel_cache_ttl_minutes)
    now = utcnow()
    live_window = (
        provider_configured
        and last_success is not None
        and now - last_success <= ttl
    )

    pattern: str | None = None
    if query is not None:
        normalized = " ".join(query.split())
        if len(normalized) < QUERY_MIN_LENGTH:
            raise ValidationFailed(
                f"Search needs at least {QUERY_MIN_LENGTH} characters.",
                details=[{"field": "q", "issue": "Query is too short."}],
            )
        if len(normalized) > QUERY_MAX_LENGTH:
            raise ValidationFailed(
                f"Search is limited to {QUERY_MAX_LENGTH} characters.",
                details=[{"field": "q", "issue": "Query is too long."}],
            )
        pattern = f"%{escape_like(normalized)}%"

    stmt = select(ThreatItem)
    if category is not None:
        stmt = stmt.where(ThreatItem.category == category.strip()[:CATEGORY_MAX_CHARS])
    if freshness is not None:
        stmt = stmt.where(ThreatItem.freshness == freshness)
    if pattern is not None:
        stmt = stmt.where(
            or_(
                ThreatItem.title.ilike(pattern, escape="\\"),
                ThreatItem.summary.ilike(pattern, escape="\\"),
            )
        )
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(
            ThreatItem.published_at.is_(None),
            ThreatItem.published_at.desc(),
            ThreatItem.fetched_at.desc(),
            ThreatItem.id.desc(),
        )
        .offset((page - 1) * PAGE_SIZE)
        .limit(PAGE_SIZE)
    ).all()

    items = [
        ThreatItemData(
            id=row.id,
            source=row.source,
            source_id=row.source_id,
            title=row.title,
            category=row.category,
            summary=row.summary,
            advisory_url=row.advisory_url,
            published_at=row.published_at,
            fetched_at=row.fetched_at,
            freshness=row.freshness,
            confidence=row.confidence,
            limitations=row.limitations,
            educational_note=row.educational_note,
            state=(
                "sample"
                if row.source == SAMPLE_SOURCE
                else ("live" if live_window else "cached")
            ),
        )
        for row in rows
    ]
    return ThreatItemPage(items=items, total=total, page=page)
