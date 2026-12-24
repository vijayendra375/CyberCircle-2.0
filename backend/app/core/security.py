"""Password hashing, session-token generation and password policy.

Also provides a multi-dimensional login-attempt tracker used by the auth
endpoints to enforce progressive lockout after repeated failed logins
(preventing brute-force password guessing against the demo authentication).

Tracker design (defence against account-denial-of-service):

An account-only tracker (N failures against victim@example.org locks the
account for everyone) allows a third party to trivially deny service to a
legitimate user by failing their login from any single IP. To mitigate
this, failures are tracked on two dimensions that are evaluated together:

1. Per (account_hash, client_key): N failures from the same client against
   the same account lock *that client* out of *that account* only. Other
   clients can still attempt the account. This prevents a single client
   from brute-forcing one account.
2. Per client_key globally: M failures from one client across *all*
   accounts block that client from all login attempts. This stops one IP
   from hammering many accounts and provides distributed brute-force
   protection (each attacker IP has a limited failure budget).

Lockout checks return the same generic 401 as any other failure, so no
account-existence or lockout state is revealed.

Shared-IP limitation: clients behind a school NAT or corporate proxy share
one client_key. Their failures accumulate together against the client-global
threshold, so 10 collective failures block all users behind that IP for the
lockout window. This is an inherent trade-off of IP-based controls in NAT
environments; per-account lockout (dimension 1) still protects individual
accounts from being locked out by a single malicious client.

State is process-lifetime (single-process demo), consistent with the rate
limiter and AI reliability guards. Keys are hashed so no identifiable
address or email is held in memory. All trackers share one lock. Tracker
state is bounded by unique (account, client) and client keys seen during
the process lifetime; old windowed entries are pruned lazily on read.
Tracker state resets on process restart (no durable lockout).

Account-wide lockout based solely on unauthenticated failures is
intentionally NOT implemented: it would allow a small group of attackers
to deny service to any account (account-DoS).
"""

from __future__ import annotations

import hashlib
import secrets
import threading
import time
import unicodedata
from collections import defaultdict, deque

import bcrypt

MIN_PASSWORD_LENGTH = 10
# bcrypt only accepts up to 72 bytes; a longer input raises ValueError in
# bcrypt 5.x (registration 500) instead of being silently truncated.
_MAX_PASSWORD_BYTES = 72
_BCRYPT_ROUNDS = 12

# Valid cost-12 bcrypt hash of a discarded random secret (never a real
# account password), used for constant-time verification when an account does
# not exist. It MUST be a parseable bcrypt hash: an invalid placeholder made
# checkpw raise ValueError, caught into an instant False, which leaked account
# existence through response timing (CC-002).
_DUMMY_PASSWORD_HASH = "$2b$12$vQyqYj/8icvHmBrMVNMOrOpRqo9JEkxGms6El82wGlhEqU53KYi/O"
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

# --------------------------------------------------------------------------- #
# Thresholds (all time-based sliding windows)
# --------------------------------------------------------------------------- #

_LOGIN_FAILURE_WINDOW_S = 300  # failures within this window count together

# Per (account, client): N failures lock that client out of that account.
_ACCOUNT_CLIENT_FAILURE_THRESHOLD = 3
_ACCOUNT_CLIENT_LOCKOUT_S = 60

# Per client globally: M failures across all accounts block that client.
_CLIENT_GLOBAL_FAILURE_THRESHOLD = 10
_CLIENT_GLOBAL_BLOCK_S = 60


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
    if len(password.encode("utf-8")) > _MAX_PASSWORD_BYTES:
        problems.append(f"Password must be at most {_MAX_PASSWORD_BYTES} bytes long.")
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


def normalize_email(value: str) -> str:
    """Canonical account email: NFKC-fold, strip and lowercase.

    NFKC folds fullwidth/compatibility characters (for example a fullwidth
    Gmail local part) to their ASCII equivalents before case folding, so a
    confusable variant cannot be registered as a second account for the same
    address. Existing lowercase ASCII rows are unchanged.
    """
    return unicodedata.normalize("NFKC", value).strip().lower()


def hash_identifier(value: str) -> str:
    """Stable, non-reversible identifier for audit logs (e.g. email)."""
    return hashlib.sha256(normalize_email(value).encode("utf-8")).hexdigest()[:16]


# --------------------------------------------------------------------------- #
# Client key extraction (mirrors middleware.client_identifier)
# --------------------------------------------------------------------------- #


def client_key_from_request(headers, remote_host: str | None, trust_proxy: bool) -> str:
    """Resolve the client identifier for login-attempt tracking.

    X-Forwarded-For is honoured ONLY when the operator has declared a
    trusted proxy (``TRUSTED_PROXY=true``); otherwise the direct peer
    address is used, so an attacker cannot bypass per-client limits by
    spoofing the header. Never blindly trust forwarded IP headers.
    """
    if trust_proxy:
        forwarded = headers.get("x-forwarded-for", "")
        if forwarded:
            first = forwarded.split(",")[0].strip()
            if first:
                return first
    return remote_host or "unknown"


# --------------------------------------------------------------------------- #
# Multi-dimensional login-attempt tracker (two dimensions)
# --------------------------------------------------------------------------- #


class _WindowedTracker:
    """Base tracker: timed-window failure counts keyed by a string key.

    Thread-safe. Uses a monotonic clock. Lockout expiry is checked lazily
    on read (no background sweeper needed for a single-process demo).
    """

    def __init__(self, threshold: int, lockout_s: float, window_s: float) -> None:
        self._threshold = threshold
        self._lockout_s = lockout_s
        self._window_s = window_s
        self._lock = threading.Lock()
        self._failures: dict[str, deque[float]] = defaultdict(deque)
        self._lockouts: dict[str, float] = {}  # key -> lockout_until_ts

    def _prune(self, key: str, now: float) -> None:
        window_start = now - self._window_s
        q = self._failures[key]
        while q and q[0] < window_start:
            q.popleft()

    def is_blocked(self, key: str) -> float | None:
        """Return seconds remaining if `key` is blocked, else None."""
        now = time.monotonic()
        with self._lock:
            until = self._lockouts.get(key)
            if until is not None and now < until:
                return until - now
            # Lockout expired: clear it and stale failures.
            if until is not None:
                del self._lockouts[key]
                self._failures.pop(key, None)
            return None

    def record(self, key: str) -> None:
        """Record a failure for `key`. Triggers lockout if threshold reached."""
        now = time.monotonic()
        with self._lock:
            self._prune(key, now)
            q = self._failures[key]
            q.append(now)
            if len(q) >= self._threshold:
                self._lockouts[key] = now + self._lockout_s

    def clear(self, key: str) -> None:
        """Clear failure/lockout state for `key`."""
        with self._lock:
            self._failures.pop(key, None)
            self._lockouts.pop(key, None)


class _LoginAttemptTracker:
    """Two-dimensional tracker combining independent lockout dimensions.

    Dimension 1 (per account+client) prevents a single client from
    brute-forcing one account. Dimension 2 (per client globally) prevents
    one IP from hammering many accounts and bounds distributed brute-force
    attempts (each attacker IP has a limited failure budget).

    Account-wide lockout based solely on unauthenticated failures is
    intentionally NOT implemented: it would allow a small group of
    attackers to deny service to any account (account-DoS).
    """

    def __init__(self) -> None:
        self._account_client = _WindowedTracker(
            _ACCOUNT_CLIENT_FAILURE_THRESHOLD, _ACCOUNT_CLIENT_LOCKOUT_S, _LOGIN_FAILURE_WINDOW_S
        )
        self._client_global = _WindowedTracker(
            _CLIENT_GLOBAL_FAILURE_THRESHOLD, _CLIENT_GLOBAL_BLOCK_S, _LOGIN_FAILURE_WINDOW_S
        )
        self._lock = threading.Lock()

    # -- public API ---------------------------------------------------------

    def is_blocked(self, account_hash: str, client_key: str) -> float | None:
        """Return seconds remaining if the login should be blocked, else None.

        Checks (in order): client global block, then (account, client) pair
        lockout. All return the same opaque value so no state is revealed.
        """
        # 1. Client globally blocked (one IP hammering many accounts).
        remaining = self._client_global.is_blocked(client_key)
        if remaining is not None:
            return remaining

        # 2. This (account, client) pair locked (single client brute force).
        remaining = self._account_client.is_blocked(f"{account_hash}:{client_key}")
        if remaining is not None:
            return remaining

        return None

    def record_failure(self, account_hash: str, client_key: str) -> None:
        """Record a failed login attempt across both dimensions."""
        # 1. Per (account, client).
        self._account_client.record(f"{account_hash}:{client_key}")

        # 2. Per client globally.
        self._client_global.record(client_key)

    def record_success(self, account_hash: str, client_key: str) -> None:
        """Clear failure state for this account and client on successful login."""
        self._account_client.clear(f"{account_hash}:{client_key}")
        self._client_global.clear(client_key)


# Process-lifetime singleton (reset by the conftest autouse fixture).
_login_tracker = _LoginAttemptTracker()


def check_login_lockout(account_hash: str, client_key: str) -> float | None:
    """Return lockout seconds remaining, or None if not locked."""
    return _login_tracker.is_blocked(account_hash, client_key)


def record_login_failure(account_hash: str, client_key: str) -> None:
    """Record a failed login attempt."""
    _login_tracker.record_failure(account_hash, client_key)


def record_login_success(account_hash: str, client_key: str) -> None:
    """Clear failure state on successful login."""
    _login_tracker.record_success(account_hash, client_key)


def reset_login_tracker_for_tests() -> None:
    """Test hook: drop all failure/lockout state so tests are isolated."""
    _login_tracker._account_client._failures.clear()
    _login_tracker._account_client._lockouts.clear()
    _login_tracker._client_global._failures.clear()
    _login_tracker._client_global._lockouts.clear()
