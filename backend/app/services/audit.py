"""Audit-log helper. Details must never contain secrets or full user content."""

from sqlalchemy.orm import Session

from app.models.user import AuditLog


def record_audit(
    db: Session,
    action: str,
    *,
    user_id: int | None = None,
    target_type: str | None = None,
    target_id: str | int | None = None,
    outcome: str = "success",
    detail: dict | None = None,
    commit: bool = False,
) -> None:
    db.add(
        AuditLog(
            user_id=user_id,
            action=action,
            target_type=target_type,
            target_id=str(target_id) if target_id is not None else None,
            outcome=outcome,
            detail=detail,
        )
    )
    if commit:
        db.commit()
