"""Read-only scan detail endpoint (used by the activity timeline in Phase 1)."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth, get_db
from app.core.errors import NotFoundError
from app.models.scan import Scan
from app.schemas.scan import ScanDetailOut

router = APIRouter(prefix="/scans", tags=["scans"])


@router.get("/{scan_id}", response_model=ScanDetailOut)
def scan_detail(
    scan_id: int,
    ctx: AuthContext = Depends(get_auth),
    db: Session = Depends(get_db),
) -> Scan:
    scan = db.get(Scan, scan_id)
    # Least privilege: do not reveal other users' scans (404, not 403).
    if scan is None or scan.user_id != ctx.user.id:
        raise NotFoundError("Scan not found.")
    return scan
