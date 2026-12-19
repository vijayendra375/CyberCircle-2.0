"""Auth endpoints: register, login, logout, me."""

from datetime import timedelta

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth, get_db
from app.core.errors import AuthError, ConflictError, ValidationFailed
from app.core.security import (
    hash_identifier,
    hash_password,
    hash_token,
    new_csrf_token,
    new_session_token,
    password_problems,
    verify_password,
)
from app.core.time import utcnow
from app.models.enums import Role
from app.models.user import PrivacySettings, User, UserSession
from app.schemas.auth import AuthMeOut, LoginRequest, RegisterRequest, UserOut
from app.services.audit import record_audit

router = APIRouter(prefix="/auth", tags=["auth"])


def _issue_session(
    db: Session, user: User, request: Request
) -> tuple[UserSession, str]:
    settings = request.app.state.settings
    token = new_session_token()
    row = UserSession(
        user_id=user.id,
        token_hash=hash_token(token),
        csrf_token=new_csrf_token(),
        expires_at=utcnow() + timedelta(days=settings.session_absolute_days),
        user_agent=(request.headers.get("user-agent") or "")[:255],
    )
    db.add(row)
    db.flush()
    return row, token


def _set_session_cookie(response: Response, token: str, settings) -> None:
    response.set_cookie(
        key=settings.session_cookie_name,
        value=token,
        httponly=True,
        samesite="lax",
        secure=settings.session_cookie_secure,
        max_age=settings.session_absolute_days * 86400,
        path="/",
    )


@router.post("/register", response_model=AuthMeOut, status_code=201)
def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthMeOut:
    settings = request.app.state.settings
    email = str(payload.email).strip().lower()
    display_name = payload.display_name.strip()

    problems = password_problems(payload.password)
    if problems:
        raise ValidationFailed(
            "Password does not meet the requirements.",
            details=[{"field": "password", "issue": problem} for problem in problems],
        )
    if not display_name:
        raise ValidationFailed(
            "Display name is required.",
            details=[{"field": "display_name", "issue": "Must not be blank."}],
        )
    if db.scalar(select(User).where(User.email == email)) is not None:
        raise ConflictError("An account with this email already exists.")

    user = User(
        email=email,
        display_name=display_name,
        password_hash=hash_password(payload.password),
        role=Role.student,
    )
    db.add(user)
    db.flush()
    db.add(PrivacySettings(user_id=user.id))

    row, token = _issue_session(db, user, request)
    record_audit(db, "auth.register", user_id=user.id)
    db.commit()
    _set_session_cookie(response, token, settings)
    return AuthMeOut(
        user=UserOut.model_validate(user),
        csrf_token=row.csrf_token,
        session_expires_at=row.expires_at,
    )


@router.post("/login", response_model=AuthMeOut)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthMeOut:
    settings = request.app.state.settings
    email = str(payload.email).strip().lower()
    user = db.scalar(select(User).where(User.email == email))

    if (
        user is None
        or not user.is_active
        or not verify_password(payload.password, user.password_hash)
    ):
        record_audit(
            db,
            "auth.login",
            outcome="denied",
            detail={"email_hash": hash_identifier(email)},
            commit=True,
        )
        # Generic message: never reveal whether the account exists.
        raise AuthError("Email or password is incorrect.")

    row, token = _issue_session(db, user, request)
    record_audit(db, "auth.login", user_id=user.id)
    db.commit()
    _set_session_cookie(response, token, settings)
    return AuthMeOut(
        user=UserOut.model_validate(user),
        csrf_token=row.csrf_token,
        session_expires_at=row.expires_at,
    )


@router.post("/logout", status_code=204)
def logout(
    request: Request,
    ctx: AuthContext = Depends(get_auth),
    db: Session = Depends(get_db),
) -> Response:
    settings = request.app.state.settings
    db.delete(ctx.session_row)
    record_audit(db, "auth.logout", user_id=ctx.user.id)
    db.commit()
    response = Response(status_code=204)
    response.delete_cookie(settings.session_cookie_name, path="/")
    return response


@router.get("/me", response_model=AuthMeOut)
def me(ctx: AuthContext = Depends(get_auth)) -> AuthMeOut:
    return AuthMeOut(
        user=UserOut.model_validate(ctx.user),
        csrf_token=ctx.session_row.csrf_token,
        session_expires_at=ctx.session_row.expires_at,
    )
