"""Activity timeline endpoint (feature 4)."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth, get_db
from app.schemas.activity import ActivityPage
from app.services.activity import list_activity

router = APIRouter(prefix="/activity", tags=["activity"])


@router.get("", response_model=ActivityPage)
def activity(
    cursor: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=20, ge=1, le=100),
    ctx: AuthContext = Depends(get_auth),
    db: Session = Depends(get_db),
) -> ActivityPage:
    return list_activity(db, ctx.user, cursor=cursor, limit=limit)
