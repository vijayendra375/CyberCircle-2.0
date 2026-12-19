"""Auth request/response schemas."""

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.enums import Language, Role
from app.schemas.common import UtcDateTime


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    display_name: str = Field(min_length=1, max_length=60)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    display_name: str
    role: Role
    preferred_language: Language
    created_at: UtcDateTime


class AuthMeOut(BaseModel):
    user: UserOut
    csrf_token: str
    session_expires_at: UtcDateTime
