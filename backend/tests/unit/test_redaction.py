"""Unit tests: PII redaction for community submissions (feature 33-A2).

All test payloads are fictional (.example/.test domains, reserved 555
numbers, invented names). These tests pin the redaction tokens, the
conservative digit handling and the documented heuristic limitations.
"""

from app.services.redaction import redact


def test_email_is_redacted():
    text = "Contact me at clever.student@example.test about the scam."
    result = redact(text)
    assert "[REDACTED:EMAIL]" in result
    assert "clever.student@example.test" not in result


def test_upi_style_handle_is_redacted():
    # Handle-style identifiers without a dotted TLD are caught too.
    text = "Send money to scammer.handle@ybl and it will be returned."
    result = redact(text)
    assert "[REDACTED:EMAIL]" in result
    assert "scammer.handle@ybl" not in result


def test_phone_with_separators_is_redacted():
    text = "Call me on +1 555 010 1234 anytime tonight."
    result = redact(text)
    assert "[REDACTED:PHONE]" in result
    assert "555 010 1234" not in result


def test_bare_eight_digit_run_is_phone():
    text = "My number is 55501012, use it."
    result = redact(text)
    assert "[REDACTED:PHONE]" in result


def test_bare_ten_digit_run_is_labelled_account():
    # Documented heuristic: 9+ consecutive digits are treated as
    # account-number-like (the value is redacted either way).
    text = "My number is 5550101234, use it."
    result = redact(text)
    assert "[REDACTED:ACCOUNT]" in result


def test_short_ordinary_number_survives():
    # "Rs 500 processing fee" must NOT be redacted (false-positive guard).
    text = "They asked for a Rs 500 processing fee to release the prize."
    assert redact(text) == text


def test_long_digit_run_becomes_account():
    text = "Verify with account number 123456789012 immediately."
    result = redact(text)
    assert "[REDACTED:ACCOUNT]" in result
    assert "123456789012" not in result


def test_url_is_reduced_to_scheme_and_host():
    text = (
        "Open http://secure@bank.example.login-verify.example/account"
        "?token=abc123 now."
    )
    result = redact(text)
    assert "[LINK: http://bank.example.login-verify.example]" in result
    assert "token=abc123" not in result
    assert "secure@" not in result


def test_url_port_is_kept_and_survives_later_rules():
    # The phone rule must not eat the digits inside an emitted LINK token
    # (dot-separated IP fragments are not phone candidates).
    text = "Look at http://198.51.100.7:8080/login for details."
    result = redact(text)
    assert "[LINK: http://198.51.100.7:8080]" in result


def test_name_cue_is_redacted():
    text = "The caller said my name is Rahul Sharma and he knew my school."
    result = redact(text)
    assert "[REDACTED:NAME]" in result
    assert "Rahul Sharma" not in result


def test_named_cue_is_redacted():
    text = "A message named Priya Verma asked for my code."
    result = redact(text)
    assert "[REDACTED:NAME]" in result
    assert "Priya Verma" not in result


def test_no_false_name_redaction_on_ordinary_sentences():
    text = "This is urgent. The school notice was clear and calm."
    assert redact(text) == text


def test_combined_scam_payload_is_fully_redacted():
    text = (
        "Hi, my name is Rahul Sharma. This is the bank team. Verify at "
        "http://secure@bank.example.verify/account?token=abc123 or call "
        "+1 555 010 1234 or email help@bank.example.verify. Account "
        "123456789012 must be confirmed within the hour."
    )
    result = redact(text)
    # The LINK token keeps the scheme+host; every other fragment is gone.
    assert "[LINK: http://bank.example.verify]" in result
    for fragment in (
        "Rahul Sharma",
        "token=abc123",
        "555 010 1234",
        "help@bank.example.verify",
        "123456789012",
        "secure@",
    ):
        assert fragment not in result, fragment
    assert "[REDACTED:EMAIL]" in result
    assert "[REDACTED:PHONE]" in result
    assert "[REDACTED:ACCOUNT]" in result
    assert "[REDACTED:NAME]" in result


def test_redaction_is_deterministic_and_idempotent():
    text = "Email me at a.b@example.test, phone +1 555 010 9999, name Ravi Kumar."
    first = redact(text)
    assert redact(text) == first
    assert redact(first) == first


def test_empty_and_whitespace_pass_through():
    assert redact("") == ""
    assert redact("   ") == "   "


def test_unicode_text_does_not_crash():
    text = "سلام — check this http://example.test/path?x=1 and a.b@example.test"
    result = redact(text)
    assert "[LINK: http://example.test]" in result
    assert "[REDACTED:EMAIL]" in result
