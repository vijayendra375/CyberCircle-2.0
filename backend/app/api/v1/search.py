"""Global search endpoint (feature 5)."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth, get_db
from app.schemas.search import SearchResponse
from app.services.search import search

router = APIRouter(prefix="/search", tags=["search"])


@router.get("", response_model=SearchResponse)
def search_endpoint(
    q: str = Query(min_length=2, max_length=100),
    result_type: str = Query(
        default="all", alias="type", pattern="^(all|lessons|scans|alerts)$"
    ),
    ctx: AuthContext = Depends(get_auth),
    db: Session = Depends(get_db),
) -> SearchResponse:
    return search(db, ctx.user, query=q, result_type=result_type)
