"""Health endpoints. The deep check reports DB status without exposing secrets."""

import os
import re

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.core.time import utcnow

router = APIRouter(prefix="/health", tags=["health"])


def _deployment_commit_sha() -> str | None:
    """Return a platform-provided source revision, never secret metadata."""
    value = (os.getenv("VERCEL_GIT_COMMIT_SHA") or os.getenv("GIT_COMMIT_SHA") or os.getenv("SOURCE_VERSION") or "").strip()
    return value if re.fullmatch(r"[0-9a-fA-F]{7,40}", value) else None


@router.get("")
def health(request: Request) -> dict:
    settings = request.app.state.settings
    return {
        "status": "ok",
        "version": settings.version,
        "commit_sha": _deployment_commit_sha(),
        "time": utcnow().isoformat(),
    }


@router.get("/deep")
def health_deep(request: Request, db: Session = Depends(get_db)) -> JSONResponse:
    settings = request.app.state.settings
    database_status = "ok"
    status_code = 200
    try:
        # Constant, parameterless probe; no user input involved.
        db.execute(text("SELECT 1"))
    except Exception:
        database_status = "unavailable"
        status_code = 503
    return JSONResponse(
        status_code=status_code,
        content={
            "status": "ok" if database_status == "ok" else "degraded",
            "database": database_status,
            "version": settings.version,
            "commit_sha": _deployment_commit_sha(),
            "time": utcnow().isoformat(),
        },
    )
