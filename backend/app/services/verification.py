"""Email verification token generation and validation.

Verification tokens are cryptographically secure, single-use, time-bound
secrets used to prove email ownership during registration. Only the SHA-256
hash of a token is ever stored; the raw token exists transiently in memory
and (optionally) in an out-of-band email message that the application never
sees.
"""

from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from app.core.time import as_aware, utcnow

# Verification tokens expire after 24 hours.
VERIFICATION_TOKEN_TTL_HOURS = 24

# Tokens are 32 random bytes (256 bits of entropy), URL-safe base64 encoded.
_VERIFICATION_TOKEN_BYTES = 32


@dataclass(slots=True, frozen=True)
class VerificationToken:
    """A generated verification token and its stored representation."""

    raw: str
    """The raw token, sent to the user out of band (never logged)."""

    token_hash: str
    """SHA-256 hash of the raw token, stored in the database."""

    expires_at: datetime
    """UTC instant after which the token is no longer valid."""


def generate_verification_token(ttl_hours: int = VERIFICATION_TOKEN_TTL_HOURS) -> VerificationToken:
    """Generate a single-use, time-bound verification token.

    Returns the raw token (to be delivered to the user) and its hash
    (to be stored). The caller is responsible for storing the hash and
    expiry and for invalidating the token after first use.
    """
    raw = secrets.token_urlsafe(_VERIFICATION_TOKEN_BYTES)
    token_hash = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    expires_at = utcnow() + timedelta(hours=ttl_hours)
    return VerificationToken(raw=raw, token_hash=token_hash, expires_at=expires_at)


def hash_verification_token(raw_token: str) -> str:
    """Return the SHA-256 hash of a raw verification token."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def is_token_expired(expires_at: datetime | None) -> bool:
    """Return True when ``expires_at`` is None or in the past.

    SQLite stores datetimes without timezone info, so ``as_aware`` normalises
    the loaded value before comparing against the UTC ``now``.
    """
    if expires_at is None:
        return True
    return as_aware(expires_at) <= utcnow()
