"""Privacy and Security Centre endpoints (feature 38)."""

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth, get_db
from app.core.errors import ValidationFailed
from app.core.security import hash_identifier, verify_password
from app.schemas.privacy import DeleteDataRequest, DeleteDataResult, PrivacyOverview, PrivacyUpdate
from app.schemas.profile import PrivacyOut
from app.services.audit import record_audit
from app.services.privacy import delete_user_data, export_data, overview
from app.services.profile import ensure_privacy

router = APIRouter(prefix="/privacy", tags=["privacy"])


@router.get("", response_model=PrivacyOverview)
def get_privacy(
    ctx: AuthContext = Depends(get_auth), db: Session = Depends(get_db)
) -> PrivacyOverview:
    return overview(db, ctx.user)


@router.put("", response_model=PrivacyOut)
def update_privacy(
    payload: PrivacyUpdate,
    ctx: AuthContext = Depends(get_auth),
    db: Session = Depends(get_db),
) -> PrivacyOut:
    privacy = ensure_privacy(db, ctx.user)
    privacy.ai_explanations_enabled = payload.ai_explanations_enabled
    privacy.community_sharing = payload.community_sharing
    privacy.retention_months = payload.retention_months
    record_audit(
        db,
        "privacy.update",
        user_id=ctx.user.id,
        detail={
            "ai_explanations_enabled": payload.ai_explanations_enabled,
            "community_sharing": payload.community_sharing,
            "retention_months": payload.retention_months,
        },
    )
    db.commit()
    return PrivacyOut(
        ai_explanations_enabled=privacy.ai_explanations_enabled,
        community_sharing=privacy.community_sharing,
        retention_months=privacy.retention_months,
        updated_at=privacy.updated_at,
    )


@router.get("/export")
def export_my_data(
    ctx: AuthContext = Depends(get_auth), db: Session = Depends(get_db)
) -> JSONResponse:
    payload = export_data(db, ctx.user)
    record_audit(db, "privacy.export", user_id=ctx.user.id)
    db.commit()
    return JSONResponse(
        content=payload,
        headers={
            "Content-Disposition": 'attachment; filename="cybercircle-export.json"',
            "Cache-Control": "no-store",
        },
    )


@router.post("/delete", response_model=DeleteDataResult)
def delete_my_data(
    payload: DeleteDataRequest,
    request: Request,
    response: Response,
    ctx: AuthContext = Depends(get_auth),
    db: Session = Depends(get_db),
) -> DeleteDataResult:
    if not payload.confirm:
        raise ValidationFailed(
            "Deletion requires explicit confirmation.",
            details=[{"field": "confirm", "issue": "Set confirm=true to proceed."}],
        )
    # Destructive account deletion re-authenticates with the current
    # password (H3). The password is never logged or echoed.
    if not payload.password or not verify_password(
        payload.password, ctx.user.password_hash
    ):
        raise ValidationFailed(
            "Deletion requires your current password.",
            details=[
                {
                    "field": "password",
                    "issue": "Enter your current password to confirm deletion.",
                }
            ],
        )
    account_hash = hash_identifier(ctx.user.email)
    result = delete_user_data(db, ctx.user)
    # The account row is gone, so the deletion audit entry is not linked to a user
    # (the FK is ON DELETE SET NULL) and identifies the account only by hash.
    record_audit(
        db,
        "privacy.delete",
        user_id=None,
        detail={
            "deleted_scans": result.deleted_scans,
            "deleted_reports": result.deleted_reports,
            "revoked_sessions": result.revoked_sessions,
            "account_deleted": True,
            "account_hash": account_hash,
        },
    )
    db.commit()
    settings = request.app.state.settings
    response.delete_cookie(settings.session_cookie_name, path="/")
    return result
