"""FastAPI dependencies: DB session and authentication/authorization."""

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import timedelta

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AuthError, ForbiddenError
from app.core.security import hash_token
from app.core.time import as_aware, utcnow
from app.models.enums import Role
from app.models.user import User, UserSession
from app.services.audit import record_audit


def get_db(request: Request) -> Iterator[Session]:
    database = request.app.state.db
    with database.session() as session:
        yield session


@dataclass
class AuthContext:
    user: User
    session_row: UserSession


def get_auth(request: Request, db: Session = Depends(get_db)) -> AuthContext:
    settings = request.app.state.settings
    token = request.cookies.get(settings.session_cookie_name)
    if not token:
        raise AuthError("Please sign in to continue.")

    row = db.scalar(
        select(UserSession).where(UserSession.token_hash == hash_token(token))
    )
    if row is None:
        raise AuthError("Your session is no longer valid. Please sign in again.")

    now = utcnow()
    idle_deadline = as_aware(row.last_seen_at) + timedelta(
        minutes=settings.session_idle_minutes
    )
    if as_aware(row.expires_at) <= now or idle_deadline <= now:
        db.delete(row)
        db.commit()
        raise AuthError("Your session has expired. Please sign in again.")

    user = db.get(User, row.user_id)
    if user is None or not user.is_active:
        db.delete(row)
        db.commit()
        raise AuthError("This account is not available.")

    if not user.is_verified:
        # Unverified accounts cannot access protected functionality.
        db.delete(row)
        db.commit()
        raise AuthError("Please verify your email address before signing in.")

    if now - as_aware(row.last_seen_at) > timedelta(minutes=5):
        row.last_seen_at = now
        db.commit()

    request.state.user_id = user.id
    return AuthContext(user=user, session_row=row)


def require_role(*roles: Role):
    """Dependency factory enforcing role-based access control server-side."""

    def dependency(
        request: Request,
        ctx: AuthContext = Depends(get_auth),
        db: Session = Depends(get_db),
    ) -> AuthContext:
        if ctx.user.role not in roles:
            record_audit(
                db,
                "authz.denied",
                user_id=ctx.user.id,
                outcome="denied",
                detail={
                    "path": request.url.path,
                    "required_roles": [role.value for role in roles],
                },
                commit=True,
            )
            raise ForbiddenError("You do not have permission to perform this action.")
        return ctx

    return dependency
