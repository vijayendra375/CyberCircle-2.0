"""Live cyber threat intelligence endpoints (feature 39).

Reads require a session; refresh is moderator/admin-gated (SECURITY_STANDARD
§10), CSRF-protected and rate-limited (community route class). Only
operator-configured feeds (``THREAT_FEED_URLS``) are ever fetched; user-
submitted URLs never reach the network path. With no provider configured the
API reports the honest sample/unavailable state — never fabricated items.

Settings are taken from ``app.state.settings`` (the per-application config),
never from the process-global settings cache.
"""

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth, get_db, require_role
from app.models.enums import Freshness, Role
from app.schemas.threat import ThreatItemPage, ThreatRefreshResult, ThreatStatus
from app.services import threat_feeds
from app.services.audit import record_audit

router = APIRouter(prefix="/threats", tags=["threats"])

_refresh_dependency = require_role(Role.moderator, Role.admin)


@router.get("/items", response_model=ThreatItemPage)
def threat_items(
    request: Request,
    page: int = Query(default=1, ge=1),
    category: str | None = Query(default=None, max_length=80),
    freshness: Freshness | None = Query(default=None),
    q: str | None = Query(default=None, min_length=2, max_length=100),
    ctx: AuthContext = Depends(get_auth),
    db: Session = Depends(get_db),
) -> ThreatItemPage:
    """Stored threat items with filters and honest per-item source state."""
    return threat_feeds.list_items(
        db,
        page=page,
        category=category,
        freshness=freshness,
        query=q,
        settings=request.app.state.settings,
    )


@router.get("/status", response_model=ThreatStatus)
def threat_status(
    request: Request,
    ctx: AuthContext = Depends(get_auth),
    db: Session = Depends(get_db),
) -> ThreatStatus:
    """Honest provider/source state (feature 39-A4)."""
    return threat_feeds.get_status(db, settings=request.app.state.settings)


@router.post("/refresh", response_model=ThreatRefreshResult)
def refresh_threats(
    request: Request,
    ctx: AuthContext = Depends(_refresh_dependency),
    db: Session = Depends(get_db),
) -> ThreatRefreshResult:
    """Admin-gated manual refresh (throttled server-side; audited)."""
    result = threat_feeds.refresh_feeds(db, settings=request.app.state.settings)
    outcome = (
        "success"
        if result.status in ("ok", "throttled", "no_provider")
        else "error"
    )
    record_audit(
        db,
        "threats.refresh",
        user_id=ctx.user.id,
        target_type="threat_feed",
        outcome=outcome,
        detail={"status": result.status, "items_count": result.items_count},
    )
    db.commit()
    return result
