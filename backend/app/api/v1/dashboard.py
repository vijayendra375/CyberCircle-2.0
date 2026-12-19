"""Dashboard summary endpoint (feature 1)."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth, get_db
from app.schemas.dashboard import DashboardSummary
from app.services.dashboard import build_dashboard

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/summary", response_model=DashboardSummary)
def summary(
    ctx: AuthContext = Depends(get_auth), db: Session = Depends(get_db)
) -> DashboardSummary:
    return build_dashboard(db, ctx.user)
