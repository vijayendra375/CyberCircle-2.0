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
threshold, so 500 collective failures block all users behind that IP for the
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

import base64
import hashlib
import hmac
import ipaddress
import secrets
import threading
import time
import unicodedata
from collections import defaultdict, deque

import bcrypt

MIN_PASSWORD_LENGTH = 15
MAX_PASSWORD_LENGTH = 128
_SCRYPT_N = 2**14
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_DKLEN = 32
_BCRYPT_ROUNDS = 12
_COMMON_PASSWORDS = {
    "password", "password1", "password123", "123456", "123456789", "1234567890",
    "qwerty", "qwerty123", "letmein", "letmein123", "admin", "admin123",
    "welcome", "welcome123", "iloveyou", "abc123", "monkey", "dragon",
    "football", "baseball", "master", "sunshine", "princess", "login",
    "passw0rd", "trustno1", "654321", "000000", "111111", "qazwsx",
    "1q2w3e4r", "zaq12wsx", "whatever", "freedom", "shadow", "superman",
    "michael", "ashley", "jessica", "charlie", "donald", "starwars",
    "password!", "password123!", "changeme", "changeme123", "iloveyou1",
}

# Valid cost-12 bcrypt hash of a discarded random secret (never a real
# account password), used for constant-time verification when an account does
# not exist. It MUST remain parseable: nonexistent accounts perform a real legacy hash
# verification rather than failing immediately (CC-002).
_DUMMY_PASSWORD_HASH = "$2b$12$vQyqYj/8icvHmBrMVNMOrOpRqo9JEkxGms6El82wGlhEqU53KYi/O"

# --------------------------------------------------------------------------- #
# Thresholds (all time-based sliding windows)
# --------------------------------------------------------------------------- #

_LOGIN_FAILURE_WINDOW_S = 300  # failures within this window count together

# Per (account, client): N failures lock that client out of that account.
_ACCOUNT_CLIENT_FAILURE_THRESHOLD = 3
_ACCOUNT_CLIENT_LOCKOUT_S = 60

# Per client globally: M failures across all accounts block that client.
_CLIENT_GLOBAL_FAILURE_THRESHOLD = 500
_CLIENT_GLOBAL_BLOCK_S = 60


def _normalized_password(password: str) -> bytes:
    """NFC-normalize Unicode passwords consistently before hashing."""
    return unicodedata.normalize("NFC", password).encode("utf-8")


def hash_password(password: str) -> str:
    """Hash the complete password with scrypt; no bcrypt 72-byte truncation."""
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        _normalized_password(password), salt=salt, n=_SCRYPT_N, r=_SCRYPT_R,
        p=_SCRYPT_P, dklen=_SCRYPT_DKLEN, maxmem=64 * 1024 * 1024,
    )
    parts = [str(_SCRYPT_N), str(_SCRYPT_R), str(_SCRYPT_P),
             base64.urlsafe_b64encode(salt).decode("ascii").rstrip("="),
             base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")]
    return "scrypt$" + "$".join(parts)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify current scrypt hashes and legacy bcrypt hashes during migration."""
    try:
        if password_hash.startswith("scrypt$"):
            # The encoded hash is stored in the database. Validate its complete
            # shape and fixed work factors BEFORE invoking scrypt, so a corrupt
            # or tampered row cannot request attacker-chosen CPU/memory costs.
            parts = password_hash.split("$")
            if len(parts) != 6 or parts[0] != "scrypt":
                return False
            _, n_text, r_text, p_text, salt_b64, digest_b64 = parts
            if (n_text, r_text, p_text) != (
                str(_SCRYPT_N), str(_SCRYPT_R), str(_SCRYPT_P)
            ):
                return False
            # Canonical unpadded base64url lengths for a 16-byte salt and
            # 32-byte derived key. Bound parsing work and reject alternate forms.
            if len(salt_b64) != 22 or len(digest_b64) != 43:
                return False
            salt = base64.b64decode(
                salt_b64 + "=" * (-len(salt_b64) % 4), altchars=b"-_", validate=True
            )
            expected = base64.b64decode(
                digest_b64 + "=" * (-len(digest_b64) % 4), altchars=b"-_", validate=True
            )
            if len(salt) != 16 or len(expected) != _SCRYPT_DKLEN:
                return False
            actual = hashlib.scrypt(
                _normalized_password(password), salt=salt, n=_SCRYPT_N,
                r=_SCRYPT_R, p=_SCRYPT_P, dklen=_SCRYPT_DKLEN,
                maxmem=64 * 1024 * 1024,
            )
            return hmac.compare_digest(actual, expected)
        if password_hash.startswith(("$2a$", "$2b$", "$2y$")):
            # Legacy bcrypt hashes were created with bcrypt's historical
            # 72-byte input semantics. Preserve that verification path for
            # existing accounts, then rehash the full passphrase with scrypt
            # after a successful login. New hashes have no bcrypt byte limit.
            legacy_bytes = password.encode("utf-8")[:72]
            return bcrypt.checkpw(legacy_bytes, password_hash.encode("utf-8"))
        return False
    except (ValueError, TypeError, UnicodeError, OverflowError):
        return False


def needs_password_rehash(password_hash: str) -> bool:
    """True for legacy bcrypt or unknown formats; false for current scrypt."""
    return not password_hash.startswith("scrypt$")


def password_problems(password: str) -> list[str]:
    """NIST-aligned length and blocklist policy; deliberately no composition rules."""
    problems: list[str] = []
    if len(password) < MIN_PASSWORD_LENGTH:
        problems.append(f"Password must be at least {MIN_PASSWORD_LENGTH} characters long.")
    if len(password) > MAX_PASSWORD_LENGTH:
        problems.append(f"Password must be no more than {MAX_PASSWORD_LENGTH} characters long.")
    normalized = unicodedata.normalize('NFC', password).casefold()
    if normalized in _COMMON_PASSWORDS:
        problems.append("Password is too common or compromised; choose a different passphrase.")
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


def client_ip_from_request(
    headers, remote_host: str | None, trusted_proxy_cidrs: str = ""
) -> str:
    """Resolve the client IP using only explicitly trusted proxy hops.

    The forwarded chain is walked right-to-left and stops at the first
    untrusted hop, ignoring client-supplied values prepended to X-Forwarded-For.
    Invalid proxy configuration or headers fail closed to the direct peer.
    """
    if not remote_host:
        return "unknown"
    try:
        peer = ipaddress.ip_address(remote_host)
    except ValueError:
        return remote_host
    try:
        networks = [
            ipaddress.ip_network(value.strip(), strict=False)
            for value in (trusted_proxy_cidrs or "").split(",")
            if value.strip()
        ]
    except ValueError:
        return peer.compressed
    if not networks or not any(peer in network for network in networks):
        return peer.compressed
    forwarded = headers.get("x-forwarded-for", "")
    if not forwarded or len(forwarded) > 512:
        return peer.compressed
    try:
        hops = [ipaddress.ip_address(value.strip()) for value in forwarded.split(",")]
    except ValueError:
        return peer.compressed
    current = peer
    for hop in reversed(hops):
        if not any(current in network for network in networks):
            break
        current = hop
    return current.compressed


def client_key_from_request(
    headers, remote_host: str | None, trusted_proxy_cidrs: str = ""
) -> str:
    """Resolve the client identifier used by login-attempt tracking."""
    return client_ip_from_request(headers, remote_host, trusted_proxy_cidrs)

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
