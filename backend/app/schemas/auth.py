"""Auth request/response schemas."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.core.security import normalize_email
from app.models.enums import Language, Role
from app.schemas.common import UtcDateTime


class _EmailPayload(BaseModel):
    """Shared canonical email handling for auth requests.

    ``normalize_email`` runs BEFORE ``EmailStr`` validation so fullwidth or
    compatibility characters are folded to ASCII and the canonical form is
    what gets validated, stored and looked up.
    """

    email: EmailStr

    @field_validator("email", mode="before")
    @classmethod
    def _canonical_email(cls, value: object) -> object:
        if isinstance(value, str):
            return normalize_email(value)
        return value


class RegisterRequest(_EmailPayload):
    password: str = Field(min_length=1, max_length=128)
    display_name: str = Field(min_length=1, max_length=60)


class LoginRequest(_EmailPayload):
    password: str = Field(min_length=1, max_length=128)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    display_name: str
    role: Role
    preferred_language: Language
    is_verified: bool
    created_at: UtcDateTime


class AuthMeOut(BaseModel):
    user: UserOut
    csrf_token: str
    session_expires_at: UtcDateTime


class VerifyEmailRequest(BaseModel):
    """Single-use verification token submitted by the user."""

    token: str = Field(min_length=1, max_length=128)


class ResendVerificationRequest(BaseModel):
    """Resend verification email for an unverified account.

    The email field is accepted but the response is intentionally generic
    (no account-existence oracle).
    """

    email: str


class VerificationPending(BaseModel):
    """Generic registration response that does not reveal account existence."""

    email: str
    is_verified: bool = False
    delivery_status: Literal["sent", "unavailable", "failed", "unknown"] = "unknown"
    message: str = "Account created. Verify your email before signing in."


class PasswordResetRequest(_EmailPayload):
    """Request a password-reset email without revealing account existence."""


class PasswordResetComplete(BaseModel):
    token: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=1, max_length=128)


class PasswordResetAccepted(BaseModel):
    message: str
