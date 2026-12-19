"""Password hashing, session-token generation and password policy."""

import hashlib
import secrets

import bcrypt

MIN_PASSWORD_LENGTH = 10
_BCRYPT_ROUNDS = 12

# Small offline list; real deployments should check a breach-corpus service.
_COMMON_PASSWORDS = {
    "password",
    "password1",
    "password123",
    "1234567890",
    "qwerty12345",
    "letmein123",
    "admin12345",
    "welcome123",
    "iloveyou123",
}


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=_BCRYPT_ROUNDS)).decode(
        "utf-8"
    )


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def password_problems(password: str) -> list[str]:
    """Return a list of human-readable policy violations (empty = acceptable)."""
    problems: list[str] = []
    if len(password) < MIN_PASSWORD_LENGTH:
        problems.append(f"Password must be at least {MIN_PASSWORD_LENGTH} characters long.")
    if not any(char.isalpha() for char in password):
        problems.append("Password must contain at least one letter.")
    if not any(char.isdigit() for char in password):
        problems.append("Password must contain at least one number.")
    if password.strip().lower() in _COMMON_PASSWORDS:
        problems.append("Password is too common; choose something less predictable.")
    return problems


def new_session_token() -> str:
    """256 bits of entropy for the session cookie value."""
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    """Only token hashes are stored server-side."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def new_csrf_token() -> str:
    return secrets.token_urlsafe(24)


def hash_identifier(value: str) -> str:
    """Stable, non-reversible identifier for audit logs (e.g. email)."""
    return hashlib.sha256(value.strip().lower().encode("utf-8")).hexdigest()[:16]
