"""Unit tests for password hashing, token generation and password policy."""

from app.core.security import (
    MIN_PASSWORD_LENGTH,
    hash_identifier,
    hash_password,
    hash_token,
    new_csrf_token,
    new_session_token,
    password_problems,
    verify_password,
)


def test_password_hash_is_bcrypt_and_verifies():
    hashed = hash_password("Correct-Horse-7")
    assert hashed.startswith("$2b$12$")
    assert "Correct-Horse-7" not in hashed
    assert verify_password("Correct-Horse-7", hashed) is True
    assert verify_password("Correct-Horse-8", hashed) is False


def test_password_hash_is_salted():
    first = hash_password("Correct-Horse-7")
    second = hash_password("Correct-Horse-7")
    assert first != second
    assert verify_password("Correct-Horse-7", first)
    assert verify_password("Correct-Horse-7", second)


def test_verify_password_handles_malformed_hashes_without_raising():
    assert verify_password("anything", "not-a-bcrypt-hash") is False
    assert verify_password("anything", "") is False


def test_password_policy_accepts_strong_password():
    assert password_problems("DemoStudent!2026") == []


def test_password_policy_reports_each_problem():
    short = password_problems("Ab1")
    assert any(str(MIN_PASSWORD_LENGTH) in problem for problem in short)

    no_digit = password_problems("onlyletterspassword")
    assert any("number" in problem for problem in no_digit)

    no_letter = password_problems("1234567890123")
    assert any("letter" in problem for problem in no_letter)

    common = password_problems("password123")
    assert any("common" in problem for problem in common)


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
