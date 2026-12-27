"""Auth endpoints: register, login, logout, me, email verification.

Registration creates an unverified account and queues a verification email.
Unverified accounts cannot log in or access protected functionality until
they complete the single-use, time-bound verification challenge.
"""

from datetime import timedelta

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth, get_db
from app.core.errors import AuthError, ValidationFailed
from app.core.ratelimit import (
    persistent_login_failure,
    persistent_login_is_blocked,
    persistent_login_success,
)
from app.core.security import (
    _DUMMY_PASSWORD_HASH,
    check_login_lockout,
    client_key_from_request,
    hash_identifier,
    hash_password,
    hash_token,
    needs_password_rehash,
    new_csrf_token,
    new_session_token,
    normalize_email,
    password_problems,
    record_login_failure,
    record_login_success,
    verify_password,
)
from app.core.time import as_aware, utcnow
from app.models.enums import Role
from app.models.user import AuditLog, PrivacySettings, User, UserSession
from app.schemas.auth import (
    AuthMeOut,
    LoginRequest,
    PasswordResetAccepted,
    PasswordResetComplete,
    PasswordResetRequest,
    RegisterRequest,
    ResendVerificationRequest,
    UserOut,
    VerificationPending,
    VerifyEmailRequest,
)
from app.services.audit import record_audit
from app.services.email import (
    build_email_sender,
    send_password_reset_email,
    send_verification_email,
)
from app.services.verification import (
    generate_verification_token,
    hash_verification_token,
    is_token_expired,
)

router = APIRouter(prefix="/auth", tags=["auth"])

# Durable per-account cooldown prevents repeated verification-email sends across
# process restarts and serverless instances. The audit row is the persisted marker.
_VERIFICATION_RESEND_COOLDOWN_SECONDS = 60


def _get_email_sender(settings) -> object:
    """Build the configured email sender from server-side settings.

    Reads SMTP credentials exclusively from environment variables via
    pydantic-settings. Falls back to an honest no-op when no host is
    configured, so accounts stay pending verification until an operator
    configures a provider.
    """
    return build_email_sender(
        smtp_host=settings.smtp_host,
        smtp_port=settings.smtp_port,
        smtp_user=settings.smtp_user,
        smtp_password=settings.smtp_password,
        smtp_from=settings.smtp_from,
        smtp_use_tls=settings.smtp_use_tls,
    )


def _generic_registration_response(email: str) -> VerificationPending:
    """Same response for new and existing addresses (CC-003: no account oracle)."""
    return VerificationPending(
        email=email,
        is_verified=False,
        delivery_status="unknown",
        message=(
            "If this address is eligible, verification instructions will be sent. "
            "Check your inbox and spam folder. If you already have an account, sign in."
        ),
    )


def _generic_login_error() -> AuthError:
    """Generic 401 that reveals nothing about account existence or
    verification state."""
    return AuthError("Email or password is incorrect.")


def _issue_session(db: Session, user: User, request: Request) -> tuple[UserSession, str]:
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


@router.post("/register", response_model=VerificationPending, status_code=202)
def register(
    payload: RegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> VerificationPending:
    settings = request.app.state.settings
    email = normalize_email(payload.email)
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
        # Spend the same password-hashing cost on duplicates to reduce a
        # straightforward response-time account-enumeration signal.
        hash_password(payload.password)
        return _generic_registration_response(email)

    user = User(
        email=email,
        display_name=display_name,
        password_hash=hash_password(payload.password),
        role=Role.student,
        is_verified=False,
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        # Unique(email) backstop for a concurrent registration that committed
        # between the pre-check above and this INSERT. Roll back the failed
        # flush and return the same generic response: no 500/traceback and no
        # account-existence oracle (CC-003).
        db.rollback()
        return _generic_registration_response(email)

    # Generate a single-use, time-bound verification token. Only the hash
    # is stored; the raw token is delivered out of band (email) and never
    # logged by this application.
    token = generate_verification_token()
    user.verification_token_hash = token.token_hash
    user.verification_token_expires_at = token.expires_at

    db.add(PrivacySettings(user_id=user.id))
    record_audit(db, "auth.register", user_id=user.id)
    db.commit()

    # Attempt delivery. When no provider is configured this is a no-op and
    # the account remains pending verification; the response is honest
    # about delivery status and never contains the raw token.
    send_result = send_verification_email(
        _get_email_sender(settings), email, token.raw
    )
    record_audit(
        db,
        "auth.verification_delivery",
        user_id=user.id,
        detail={"delivery_attempted": send_result.sent, "provider": send_result.provider},
        commit=True,
    )

    # Do not expose whether the address existed or whether SMTP accepted the
    # message. The resend endpoint provides the same generic contract.
    return _generic_registration_response(email)


@router.post("/login", response_model=AuthMeOut)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthMeOut:
    settings = request.app.state.settings
    email = normalize_email(payload.email)
    account_hash = hash_identifier(email)
    client_key = client_key_from_request(
        request.headers,
        request.client.host if request.client else None,
        settings.trusted_proxy_cidrs,
    )

    # Check lockout BEFORE any user lookup or password verification. All
    # lockout dimensions return the same generic error, so we never reveal
    # whether the account exists, whether it is locked, or which dimension
    # triggered the block.
    lockout_remaining = (
        (60.0 if persistent_login_is_blocked(request.app.state.db, account_hash, client_key) else None)
        if settings.is_production
        else check_login_lockout(account_hash, client_key)
    )
    if lockout_remaining is not None:
        record_audit(
            db,
            "auth.login",
            outcome="denied",
            detail={"email_hash": account_hash, "lockout": True},
            commit=True,
        )
        raise _generic_login_error()

    user = db.scalar(select(User).where(User.email == email))

    # Always run the password check so timing is equivalent whether the
    # account exists or not (CC-002: prevents timing-based account
    # enumeration). For nonexistent accounts we verify against a dummy
    # hash so bcrypt does the same amount of work.
    password_hash = user.password_hash if user is not None else _DUMMY_PASSWORD_HASH
    password_valid = verify_password(payload.password, password_hash)

    # A login succeeds only when the account exists, is active, the
    # password is valid, AND the email is verified. Any failure returns the
    # same generic error so no oracle exists for account existence,
    # verification state, or password correctness.
    if user is None or not user.is_active or not password_valid or not user.is_verified:
        # Track the failure across all three lockout dimensions before
        # returning the generic error (never reveal whether the account
        # exists).
        if settings.is_production:
            persistent_login_failure(request.app.state.db, account_hash, client_key)
        else:
            record_login_failure(account_hash, client_key)
        record_audit(
            db,
            "auth.login",
            outcome="denied",
            detail={"email_hash": account_hash},
            commit=True,
        )
        # Generic message: never reveal whether the account exists or
        # whether it is verified.
        raise _generic_login_error()

    # Upgrade legacy bcrypt hashes only after successful verification; existing users remain able to sign in.
    if needs_password_rehash(user.password_hash):
        user.password_hash = hash_password(payload.password)

    # Successful login: clear failure state for this account and client.
    if settings.is_production:
        persistent_login_success(request.app.state.db, account_hash, client_key)
    else:
        record_login_success(account_hash, client_key)

    # Opportunistic housekeeping (H3): one bounded DELETE keeps expired
    # sessions from accumulating while the app is in use.
    from app.maintenance.purge import purge_expired_sessions

    purge_expired_sessions(db)
    row, token = _issue_session(db, user, request)
    record_audit(db, "auth.login", user_id=user.id)
    db.commit()
    _set_session_cookie(response, token, settings)
    return AuthMeOut(
        user=UserOut.model_validate(user),
        csrf_token=row.csrf_token,
        session_expires_at=row.expires_at,
    )


@router.post("/verify-email", response_model=AuthMeOut)
def verify_email(
    payload: VerifyEmailRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthMeOut:
    """Verify a single-use, time-bound email verification token.

    On success the account is marked verified and a session is created.
    The token is invalidated immediately (single-use semantics).
    """
    settings = request.app.state.settings
    token_hash = hash_verification_token(payload.token)

    # Load by hash only; expiry is checked in Python so SQLite's naive
    # datetimes compare safely against UTC now via ``as_aware`` (H3).
    user = db.scalar(select(User).where(User.verification_token_hash == token_hash))

    # Any invalid, expired, or already-used token produces the same generic
    # error: no oracle for whether a token exists or belongs to an account.
    if user is None or not user.is_active or is_token_expired(user.verification_token_expires_at):
        record_audit(
            db,
            "auth.verify_email",
            outcome="denied",
            detail={"reason": "invalid_or_expired_token"},
            commit=True,
        )
        raise AuthError("Invalid or expired verification token.")

    # Mark verified and invalidate the token (single-use).
    user.is_verified = True
    user.verification_token_hash = None
    user.verification_token_expires_at = None

    # Issue a session now that the account is verified.
    row, token = _issue_session(db, user, request)
    record_audit(db, "auth.verify_email", user_id=user.id, outcome="success", commit=True)
    db.commit()
    _set_session_cookie(response, token, settings)
    return AuthMeOut(
        user=UserOut.model_validate(user),
        csrf_token=row.csrf_token,
        session_expires_at=row.expires_at,
    )


@router.post("/resend-verification", status_code=202)
def resend_verification(
    payload: ResendVerificationRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> VerificationPending:
    """Resend a verification email for an unverified account.

    Rate-limited (auth class). The response is identical whether or not
    the account exists: no account-existence oracle.
    """
    settings = request.app.state.settings
    email = normalize_email(payload.email)

    # Lock the account row while checking/updating its resend marker. On
    # PostgreSQL this serializes concurrent requests for the same account;
    # SQLite ignores FOR UPDATE but remains suitable for local tests.
    user = db.scalar(select(User).where(User.email == email).with_for_update())

    # Persisted cooldown: unlike the middleware's process-local IP limiter,
    # this per-account guard survives restarts and applies across instances.
    last_resend_at = None
    if user is not None:
        last_resend_at = db.scalar(
            select(AuditLog.created_at)
            .where(
                AuditLog.user_id == user.id,
                AuditLog.action == "auth.verification_resend",
            )
            .order_by(AuditLog.created_at.desc())
            .limit(1)
        )
    cooldown_active = (
        last_resend_at is not None
        and (utcnow() - as_aware(last_resend_at)).total_seconds()
        < _VERIFICATION_RESEND_COOLDOWN_SECONDS
    )

    # Keep the public response generic for existing, verified and unknown
    # addresses. A cooldown suppresses delivery without revealing account state.
    can_resend = (
        user is not None
        and user.is_active
        and not user.is_verified
        and not cooldown_active
    )

    if can_resend:
        token = generate_verification_token()
        user.verification_token_hash = token.token_hash
        user.verification_token_expires_at = token.expires_at
        record_audit(
            db,
            "auth.verification_resend",
            user_id=user.id,
            commit=True,
        )
        send_result = send_verification_email(
            _get_email_sender(settings), email, token.raw
        )
        record_audit(
            db,
            "auth.verification_delivery",
            user_id=user.id,
            detail={"delivery_attempted": send_result.sent, "provider": send_result.provider},
            commit=True,
        )

    # Generic response: never reveal whether the account exists, is
    # verified, or whether a token was (re)generated.
    return VerificationPending(
        email=email,
        # Keep this response identical for existing, verified and unknown
        # addresses. In particular, never expose account verification state.
        is_verified=False,
        delivery_status="unknown",
        message=(
            "If an unverified account exists for this address, a new verification "
            "message will be sent when email delivery is available."
        ),
    )


@router.post("/password-reset/request", response_model=PasswordResetAccepted, status_code=202)
def request_password_reset(payload: PasswordResetRequest, request: Request, db: Session = Depends(get_db)) -> PasswordResetAccepted:
    """Send a reset token when eligible; always return the same public response."""
    email = normalize_email(payload.email)
    user = db.scalar(select(User).where(User.email == email).with_for_update())
    if user is not None and user.is_active and user.is_verified:
        token = generate_verification_token(ttl_hours=1)
        user.password_reset_token_hash = token.token_hash
        user.password_reset_token_expires_at = token.expires_at
        record_audit(db, "auth.password_reset.request", user_id=user.id)
        db.commit()
        result = send_password_reset_email(_get_email_sender(request.app.state.settings), email, token.raw)
        record_audit(db, "auth.password_reset.delivery", user_id=user.id,
                     detail={"delivery_attempted": result.sent, "provider": result.provider}, commit=True)
    return PasswordResetAccepted(message="If an eligible account exists for this address, password reset instructions will be sent.")


@router.post("/password-reset/complete", response_model=PasswordResetAccepted)
def complete_password_reset(payload: PasswordResetComplete, db: Session = Depends(get_db)) -> PasswordResetAccepted:
    """Consume one unexpired token, change the password and revoke every session."""
    problems = password_problems(payload.password)
    if problems:
        raise ValidationFailed("Password does not meet the requirements.",
            details=[{"field": "password", "issue": item} for item in problems])
    token_hash = hash_verification_token(payload.token)
    user = db.scalar(select(User).where(User.password_reset_token_hash == token_hash).with_for_update())
    if user is None or not user.is_active or is_token_expired(user.password_reset_token_expires_at):
        raise AuthError("Invalid or expired password reset token.")
    user.password_hash = hash_password(payload.password)
    user.password_reset_token_hash = None
    user.password_reset_token_expires_at = None
    db.execute(delete(UserSession).where(UserSession.user_id == user.id))
    record_audit(db, "auth.password_reset.complete", user_id=user.id)
    db.commit()
    return PasswordResetAccepted(message="Password updated. Please sign in again.")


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
