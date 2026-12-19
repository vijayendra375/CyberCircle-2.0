"""Personal Safety Profile endpoints (feature 3)."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth, get_db
from app.core.errors import ValidationFailed
from app.schemas.profile import ProfileOut, ProfileUpdate
from app.services.audit import record_audit
from app.services.profile import get_profile

router = APIRouter(prefix="/profile", tags=["profile"])


@router.get("", response_model=ProfileOut)
def read_profile(
    ctx: AuthContext = Depends(get_auth), db: Session = Depends(get_db)
) -> ProfileOut:
    return get_profile(db, ctx.user)


@router.patch("", response_model=ProfileOut)
def update_profile(
    payload: ProfileUpdate,
    ctx: AuthContext = Depends(get_auth),
    db: Session = Depends(get_db),
) -> ProfileOut:
    changed: list[str] = []

    if payload.display_name is not None:
        display_name = payload.display_name.strip()
        if not display_name:
            raise ValidationFailed(
                "Display name must not be blank.",
                details=[{"field": "display_name", "issue": "Must not be blank."}],
            )
        ctx.user.display_name = display_name
        changed.append("display_name")

    if payload.preferred_language is not None:
        ctx.user.preferred_language = payload.preferred_language
        changed.append("preferred_language")

    if changed:
        record_audit(
            db, "profile.update", user_id=ctx.user.id, detail={"fields": changed}
        )
        db.commit()
    return get_profile(db, ctx.user)
