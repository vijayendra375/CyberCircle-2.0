"""Unit tests for password hashing, token generation and password policy."""

import threading
import time
from unittest import mock

from app.core.security import (
    _ACCOUNT_CLIENT_LOCKOUT_S,
    _DUMMY_PASSWORD_HASH,
    MIN_PASSWORD_LENGTH,
    check_login_lockout,
    client_key_from_request,
    hash_identifier,
    hash_password,
    hash_token,
    new_csrf_token,
    new_session_token,
    normalize_email,
    password_problems,
    record_login_failure,
    record_login_success,
    reset_login_tracker_for_tests,
    verify_password,
)


def test_password_hash_uses_scrypt_and_verifies_full_password():
    hashed = hash_password("Correct-Horse-7")
    assert hashed.startswith("scrypt$")
    assert "Correct-Horse-7" not in hashed
    assert verify_password("Correct-Horse-7", hashed) is True
    assert verify_password("Correct-Horse-8", hashed) is False


def test_password_hash_is_salted():
    first = hash_password("Correct-Horse-7")
    second = hash_password("Correct-Horse-7")
    assert first != second
    assert verify_password("Correct-Horse-7", first)
    assert verify_password("Correct-Horse-7", second)



def test_scrypt_verifier_rejects_untrusted_cost_parameters_before_hashing():
    from app.core import security

    valid = hash_password("Correct-Horse-7")
    parts = valid.split("$")
    malformed = []
    for index, value in ((1, "2"), (2, "999"), (3, "2")):
        changed = parts.copy()
        changed[index] = value
        malformed.append("$".join(changed))
    for index, value in ((4, "AA"), (5, "AA")):
        changed = parts.copy()
        changed[index] = value
        malformed.append("$".join(changed))
    changed = parts.copy()
    changed[4] = "!" * 22
    malformed.append("$".join(changed))
    malformed.append(valid + "$extra")

    with mock.patch.object(security.hashlib, "scrypt", wraps=security.hashlib.scrypt) as scrypt:
        for password_hash in malformed:
            assert verify_password("Correct-Horse-7", password_hash) is False
        scrypt.assert_not_called()


def test_scrypt_verifier_accepts_only_current_canonical_hash_shape():
    password = "Correct-Horse-7"
    encoded = hash_password(password)
    assert verify_password(password, encoded) is True
    assert verify_password(password, encoded + "$") is False


def test_legacy_bcrypt_hashes_remain_verifiable_for_opportunistic_upgrade():
    import bcrypt

    legacy = bcrypt.hashpw(b"correct horse battery staple", bcrypt.gensalt(rounds=12)).decode()
    assert verify_password("correct horse battery staple", legacy) is True
    assert verify_password("wrong passphrase entirely", legacy) is False


def test_verify_password_handles_malformed_hashes_without_raising():
    assert verify_password("anything", "not-a-bcrypt-hash") is False
    assert verify_password("anything", "") is False


def test_dummy_password_hash_is_a_valid_cost_12_bcrypt_hash():
    """CC-002 regression: the dummy hash must be parseable so a nonexistent
    account runs a real cost-12 bcrypt check (constant-time), instead of
    checkpw raising ValueError and returning in ~0ms."""
    import bcrypt

    assert _DUMMY_PASSWORD_HASH.startswith("$2b$12$")
    assert len(_DUMMY_PASSWORD_HASH) == 60
    # Parsing/verifying must not raise and must return False.
    assert bcrypt.checkpw(b"any-password", _DUMMY_PASSWORD_HASH.encode()) is False
    assert verify_password("any-password", _DUMMY_PASSWORD_HASH) is False


def test_password_policy_accepts_long_passwords_without_bcrypt_truncation():
    long_ascii = "correct horse battery staple " + "x" * 90
    long_unicode = "correct horse battery staple " + "é" * 40
    assert password_problems(long_ascii) == []
    assert password_problems(long_unicode) == []
    assert verify_password(long_ascii, hash_password(long_ascii))
    assert verify_password(long_unicode, hash_password(long_unicode))


def test_password_policy_accepts_long_passphrase_without_composition_rules():
    assert password_problems("correct horse battery staple") == []
    assert password_problems("abcdefghijklmnop") == []


def test_password_policy_reports_each_problem():
    short = password_problems("Ab1")
    assert any(str(MIN_PASSWORD_LENGTH) in problem for problem in short)

    common = password_problems("password123")
    assert any("common" in problem.lower() for problem in common)
    assert password_problems("correct horse battery staple") == []


def test_session_tokens_have_high_entropy_and_are_unique():
    tokens = {new_session_token() for _ in range(50)}
    assert len(tokens) == 50
    assert all(len(token) >= 43 for token in tokens)
    assert all(token.isascii() for token in tokens)


def test_csrf_tokens_are_unique():
    tokens = {new_csrf_token() for _ in range(50)}
    assert len(tokens) == 50


def test_hash_token_is_sha256_hex_and_hides_the_token():
    token = new_session_token()
    digest = hash_token(token)
    assert len(digest) == 64
    assert int(digest, 16) >= 0
    assert token not in digest
    assert hash_token(token) == digest


def test_hash_identifier_is_stable_and_normalizes_email():
    first = hash_identifier("  Student@Example.org ")
    second = hash_identifier("student@example.org")
    assert first == second
    assert len(first) == 16
    assert "student" not in first


def test_normalize_email_folds_fullwidth_compatibility_characters():
    fullwidth = "".join(
        chr(ord(ch) + 0xFEE0) if "!" <= ch <= "~" else ch
        for ch in "Student@Demo.CyberCircle.Example"
    )
    assert normalize_email(f"  {fullwidth} ") == "student@demo.cybercircle.example"
    assert hash_identifier(fullwidth) == hash_identifier("student@demo.cybercircle.example")


# --------------------------------------------------------------------------- #
# Login-attempt tracker (two-dimensional progressive lockout)
#
# Two dimensions are evaluated together:
#   1. Per (account_hash, client_key): 3 failures lock that client out of
#      that account only (other clients can still attempt).
#   2. Per client_key globally: 500 failures across all accounts block that
#      client from all login attempts.
#
# Account-wide lockout based solely on unauthenticated failures is
# intentionally NOT implemented: it would allow a small group of attackers
# to deny service to any account (account-DoS).
#
# Shared-IP limitation: clients behind a school NAT or corporate proxy share
# one client_key. Their failures accumulate together against the client-global
# threshold, so 500 collective failures block all users behind that IP for the
# lockout window. This is an inherent trade-off of IP-based controls in NAT
# environments; per-account lockout (dimension 1) still protects individual
# accounts from being locked out by a single malicious client.
# --------------------------------------------------------------------------- #

_CLIENT_KEY_A = "client-a"
_CLIENT_KEY_B = "client-b"
_CLIENT_KEY_C = "client-c"


def _hash(email: str) -> str:
    return hash_identifier(email)


def test_login_tracker_starts_unlocked():
    reset_login_tracker_for_tests()
    assert check_login_lockout(_hash("user@example.org"), _CLIENT_KEY_A) is None


def test_login_tracker_same_account_client_locks_out_after_threshold():
    """3 failures from the same client against the same account lock that
    (account, client) pair."""
    reset_login_tracker_for_tests()
    acct = _hash("victim@example.org")

    # Two failures: still unlocked for this (account, client).
    record_login_failure(acct, _CLIENT_KEY_A)
    record_login_failure(acct, _CLIENT_KEY_A)
    assert check_login_lockout(acct, _CLIENT_KEY_A) is None

    # Third failure: this (account, client) pair is locked.
    record_login_failure(acct, _CLIENT_KEY_A)
    remaining = check_login_lockout(acct, _CLIENT_KEY_A)
    assert remaining is not None
    assert 0 < remaining <= 60


def test_login_tracker_other_client_can_still_attempt_same_account():
    """Account-DoS mitigation: one client locking an (account, client) pair
    does NOT prevent a different client from attempting the same account."""
    reset_login_tracker_for_tests()
    acct = _hash("victim@example.org")

    # Client A triggers lockout of (acct, client-a).
    for _ in range(3):
        record_login_failure(acct, _CLIENT_KEY_A)
    assert check_login_lockout(acct, _CLIENT_KEY_A) is not None

    # Client B can still attempt the same account (not locked for client B).
    assert check_login_lockout(acct, _CLIENT_KEY_B) is None
    record_login_failure(acct, _CLIENT_KEY_B)
    record_login_failure(acct, _CLIENT_KEY_B)
    assert check_login_lockout(acct, _CLIENT_KEY_B) is None


def test_login_tracker_client_global_block_after_many_accounts():
    """One client failing many accounts is globally blocked (client-global
    dimension), preventing IP-based enumeration/brute-force across accounts."""
    reset_login_tracker_for_tests()
    client = _CLIENT_KEY_A

    # 499 failures across distinct accounts remain below the shared-NAT cap.
    for i in range(499):
        record_login_failure(_hash(f"account{i}@example.org"), client)
    assert check_login_lockout(_hash("account499@example.org"), client) is None

    # The 500th failure reaches the abuse ceiling.
    record_login_failure(_hash("account500@example.org"), client)
    remaining = check_login_lockout(_hash("any@example.org"), client)
    assert remaining is not None
    assert 0 < remaining <= 60


def test_login_tracker_success_clears_all_dimensions():
    reset_login_tracker_for_tests()
    acct = _hash("user@example.org")
    client = _CLIENT_KEY_A

    # Build up failures across dimensions.
    record_login_failure(acct, client)
    record_login_failure(acct, client)
    record_login_failure(acct, client)
    assert check_login_lockout(acct, client) is not None

    # A successful login clears all failure state for this (account, client).
    record_login_success(acct, client)
    assert check_login_lockout(acct, client) is None


def test_login_tracker_tracks_emails_independently():
    reset_login_tracker_for_tests()
    record_login_failure(_hash("a@example.org"), _CLIENT_KEY_A)
    record_login_failure(_hash("a@example.org"), _CLIENT_KEY_A)
    record_login_failure(_hash("a@example.org"), _CLIENT_KEY_A)

    assert check_login_lockout(_hash("a@example.org"), _CLIENT_KEY_A) is not None
    # Different account from same client is not affected by account lockout.
    assert check_login_lockout(_hash("b@example.org"), _CLIENT_KEY_A) is None


def test_login_tracker_uses_hashed_email_not_raw():
    reset_login_tracker_for_tests()
    record_login_failure(_hash("User@Example.org"), _CLIENT_KEY_A)
    record_login_failure(_hash("user@example.org"), _CLIENT_KEY_A)
    record_login_failure(_hash("USER@example.org"), _CLIENT_KEY_A)

    # Same email, different casing => same hashed key => same tracker state.
    assert check_login_lockout(_hash("user@example.org"), _CLIENT_KEY_A) is not None


def test_login_tracker_different_clients_independent():
    reset_login_tracker_for_tests()
    acct = _hash("victim@example.org")

    # Client A fails 3 times against the account.
    for _ in range(3):
        record_login_failure(acct, _CLIENT_KEY_A)
    assert check_login_lockout(acct, _CLIENT_KEY_A) is not None

    # Client B is unaffected (different (account, client) pair).
    assert check_login_lockout(acct, _CLIENT_KEY_B) is None
    record_login_failure(acct, _CLIENT_KEY_B)
    assert check_login_lockout(acct, _CLIENT_KEY_B) is None


# --------------------------------------------------------------------------- #
# Shared-IP / NAT considerations
# --------------------------------------------------------------------------- #


def test_login_tracker_shared_ip_clients_accumulate_failures():
    """Clients behind the same NAT share a client_key: their failures
    accumulate against the client-global threshold. The high ceiling is intended to tolerate shared school networks while retaining
    an aggregate abuse backstop; per-account lockout (dimension 1) still
    limits repeated failures against one account from that client."""
    reset_login_tracker_for_tests()
    shared_ip = "school-nat.example.org"
    # 200 distinct users each fail once from the shared IP; this must not
    # block the entire school network.
    for index in range(200):
        record_login_failure(_hash(f"student-{index}@example.org"), shared_ip)
    assert check_login_lockout(_hash("new-student@example.org"), shared_ip) is None

    # The global abuse ceiling still activates after 500 distinct failures.
    for index in range(200, 500):
        record_login_failure(_hash(f"student-{index}@example.org"), shared_ip)
    assert check_login_lockout(_hash("new-student@example.org"), shared_ip) is not None


def test_login_tracker_shared_ip_does_not_lock_other_accounts():
    """Account-DoS mitigation: one client locking (account_a, client) does
    not prevent client_b from accessing account_a. Per-account lockout
    (dimension 1) protects individual accounts from single-client lockout."""
    reset_login_tracker_for_tests()
    acct = _hash("victim@example.org")

    # Client A triggers lockout of (acct, client-a).
    for _ in range(3):
        record_login_failure(acct, _CLIENT_KEY_A)
    assert check_login_lockout(acct, _CLIENT_KEY_A) is not None

    # Client B can still attempt the same account.
    assert check_login_lockout(acct, _CLIENT_KEY_B) is None


def test_login_tracker_ignores_forwarded_header_without_trusted_proxy_cidr():
    headers = {"x-forwarded-for": "203.0.113.99"}
    assert client_key_from_request(headers, "198.51.100.42") == "198.51.100.42"


def test_login_tracker_uses_forwarded_chain_only_from_trusted_peer():
    headers = {"x-forwarded-for": "203.0.113.99, 198.51.100.7"}
    trusted = "10.0.0.0/8,198.51.100.0/24"
    assert client_key_from_request(headers, "10.0.0.9", trusted) == "203.0.113.99"


def test_login_tracker_stops_at_first_untrusted_forwarded_hop():
    headers = {"x-forwarded-for": "192.0.2.123, 203.0.113.44"}
    assert client_key_from_request(headers, "10.0.0.9", "10.0.0.0/8") == "203.0.113.44"


def test_login_tracker_rejects_malformed_forwarded_chain():
    headers = {"x-forwarded-for": "spoofed, 203.0.113.44"}
    assert client_key_from_request(headers, "10.0.0.9", "10.0.0.0/8") == "10.0.0.9"

# --------------------------------------------------------------------------- #
# Lockout expiry and concurrency
# --------------------------------------------------------------------------- #


def test_login_tracker_lockout_expires_after_window():
    """A lockout expires after the configured window and the account/client
    can attempt again."""
    reset_login_tracker_for_tests()
    acct = _hash("victim@example.org")
    client = _CLIENT_KEY_A

    # Trigger lockout.
    for _ in range(3):
        record_login_failure(acct, client)
    assert check_login_lockout(acct, client) is not None

    # Advance the monotonic clock past the lockout duration.
    future = time.monotonic() + _ACCOUNT_CLIENT_LOCKOUT_S + 1
    with mock.patch("app.core.security.time.monotonic", return_value=future):
        assert check_login_lockout(acct, client) is None


def test_login_tracker_concurrent_failures_same_account_client():
    """Concurrent failures from the same client against the same account are
    tracked safely (thread-safe counter, no lost updates)."""
    reset_login_tracker_for_tests()
    acct = _hash("victim@example.org")
    client = _CLIENT_KEY_A
    errors: list[Exception] = []

    def worker() -> None:
        try:
            for _ in range(5):
                record_login_failure(acct, client)
        except Exception as exc:  # pragma: no cover - defensive
            errors.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert not errors, f"concurrent failures raised: {errors}"
    # 25 failures from one client against one account -> pair is locked.
    assert check_login_lockout(acct, client) is not None


def test_login_tracker_concurrent_failures_different_clients_same_account():
    """Concurrent failures from different clients against the same account
    trigger cross-client lockout (distributed brute-force detection)."""
    reset_login_tracker_for_tests()
    acct = _hash("victim@example.org")
    clients = [_CLIENT_KEY_A, _CLIENT_KEY_B, _CLIENT_KEY_C]
    errors: list[Exception] = []

    def worker(client_key: str) -> None:
        try:
            for _ in range(3):
                record_login_failure(acct, client_key)
        except Exception as exc:  # pragma: no cover - defensive
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(c,)) for c in clients]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert not errors, f"concurrent failures raised: {errors}"
    # 3 distinct clients failed against the same account -> account locked.
    assert check_login_lockout(acct, _CLIENT_KEY_A) is not None
    assert check_login_lockout(acct, _CLIENT_KEY_B) is not None
    assert check_login_lockout(acct, _CLIENT_KEY_C) is not None


def test_legacy_bcrypt_accepts_historical_72_byte_prefix_for_upgrade():
    """Old bcrypt accounts must remain usable after moving new hashes to scrypt."""
    import bcrypt

    legacy_password = "A" * 72 + "legacy suffix"
    legacy_hash = bcrypt.hashpw(
        legacy_password.encode("utf-8")[:72],
        bcrypt.gensalt(rounds=12),
    ).decode()
    assert verify_password(legacy_password, legacy_hash) is True
    assert verify_password("A" * 72 + "different suffix", legacy_hash) is True
    # New hashes use scrypt and distinguish the complete passphrase.
    upgraded = hash_password(legacy_password)
    assert verify_password(legacy_password, upgraded) is True
    assert verify_password("A" * 72 + "different suffix", upgraded) is False
