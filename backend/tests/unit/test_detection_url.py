"""Unit tests for the deterministic URL detection engine (features 14-18).

Loads the synthetic fixture set from tests/data/urls.json and verifies:
- structural rules (scheme, IP, TLD, userinfo, subdomains, IP encodings),
- lookalike/typosquatting and its false-positive exclusions,
- Unicode/IDN/punycode and invisible-character handling,
- shortener detection,
- deterministic normalization, malformed input, determinism,
- the module rule: URLs are strings only — the engine performs no I/O.
"""

import json
import re
from pathlib import Path

import pytest

from app.services.detection import analyze_message, analyze_url
from app.services.detection.url import (
    URL_RULES,
    _edit_distance,
    _extract_registrable_domain,
    _normalize_url,
)

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
URL_SAMPLES = json.loads((DATA_DIR / "urls.json").read_text(encoding="utf-8"))["samples"]


def _by_bucket(bucket: str) -> list[dict]:
    return [s for s in URL_SAMPLES if s["bucket"] == bucket]


def _categories(result) -> set[str]:
    return {f.category for f in result.findings}


# --------------------------------------------------------------------------- #
# Dataset-driven behaviour
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("sample", URL_SAMPLES, ids=lambda s: s["id"])
def test_url_samples(sample):
    result = analyze_url(sample["url"])
    detected = _categories(result)
    expected = set(sample["expected_categories"])

    if sample["bucket"] == "legitimate":
        assert not result.findings, (
            f"{sample['id']}: legitimate URL produced findings "
            f"{[f.rule_id for f in result.findings]}"
        )
        assert result.assessment.risk_level == "low"
    elif sample["bucket"] == "suspicious":
        assert expected <= detected, (
            f"{sample['id']}: expected {expected}, detected {detected}"
        )
    else:  # ambiguous
        assert result.assessment.risk_level in {"low", "medium"}
        # Reputation lookup is unconfigured in Phase 2 → confidence capped.
        assert result.assessment.confidence < 0.9


def test_legitimate_url_false_positive_rate():
    legit = _by_bucket("legitimate")
    fp = sum(1 for s in legit if analyze_url(s["url"]).findings)
    assert fp == 0, f"{fp}/{len(legit)} legitimate URLs produced findings"


def test_suspicious_url_recall():
    susp = _by_bucket("suspicious")
    hits = sum(
        1
        for s in susp
        if set(s["expected_categories"]) <= _categories(analyze_url(s["url"]))
    )
    assert hits == len(susp), f"recall {hits}/{len(susp)}"


# --------------------------------------------------------------------------- #
# Structural rules
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize(
    "url,expected_rule",
    [
        ("javascript:alert(1)", "URL.STRUCTURE.NON_STANDARD_SCHEME"),
        ("data:text/html,<b>hi</b>", "URL.STRUCTURE.NON_STANDARD_SCHEME"),
        ("file:///etc/passwd", "URL.STRUCTURE.NON_STANDARD_SCHEME"),
        ("ftp://example.com/pub", "URL.STRUCTURE.NON_STANDARD_SCHEME"),
        ("http://93.184.216.34/", "URL.STRUCTURE.IP_LITERAL_HOST"),
        ("http://[2001:db8::1]/", "URL.STRUCTURE.IP_LITERAL_HOST"),
        ("https://free-prize.xyz/", "URL.STRUCTURE.SUSPICIOUS_TLD"),
        ("https://abuse.tk/login", "URL.STRUCTURE.SUSPICIOUS_TLD"),
        ("https://user@google.com@evil.example/", "URL.STRUCTURE.USERINFO_TRICK"),
        ("https://a.b.c.d.e.example.com/", "URL.STRUCTURE.EXCESSIVE_SUBDOMAINS"),
        ("http://3232235777/", "URL.STRUCTURE.DECIMAL_IP"),
        ("http://0xC0A80101/", "URL.STRUCTURE.HEX_IP"),
        ("http://bit.ly/abc123", "URL.SHORTENER.KNOWN_SHORTENER"),
        ("https://tinyurl.com/example", "URL.SHORTENER.KNOWN_SHORTENER"),
    ],
)
def test_structural_rule_activation(url, expected_rule):
    result = analyze_url(url)
    rule_ids = {f.rule_id for f in result.findings}
    assert expected_rule in rule_ids, f"{url}: {rule_ids}"
    # Evidence exists for the fired rule and is attributed to it.
    evidence_rules = {ev.finding_rule_id for ev in result.evidences}
    assert expected_rule in evidence_rules


def test_long_path_rule():
    url = "https://example.com/" + ("a" * 250)
    result = analyze_url(url)
    assert "URL.STRUCTURE.LONG_PATH" in {f.rule_id for f in result.findings}
    short = analyze_url("https://example.com/page")
    assert "URL.STRUCTURE.LONG_PATH" not in {f.rule_id for f in short.findings}


def test_scheme_check_uses_scheme_not_domain():
    """Regression: the scheme rule must inspect the scheme, not the host."""
    result = analyze_url("https://example.com/")
    assert "URL.STRUCTURE.NON_STANDARD_SCHEME" not in {f.rule_id for f in result.findings}


def test_ip_check_uses_domain_not_url():
    """Regression: IP-literal detection must inspect the parsed host."""
    # A URL whose *path* looks like an IP must not fire; a URL whose *host*
    # is an IP must fire.
    path_ip = analyze_url("https://example.com/93.184.216.34")
    assert "URL.STRUCTURE.IP_LITERAL_HOST" not in {f.rule_id for f in path_ip.findings}
    host_ip = analyze_url("http://93.184.216.34/x")
    assert "URL.STRUCTURE.IP_LITERAL_HOST" in {f.rule_id for f in host_ip.findings}


# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "url",
    [
        "https://downloads.example/app-release.apk",
        "https://cdn.example/tools/setup.exe",
        "https://example.org/packages/client.dmg",
    ],
)
def test_installable_download_links_are_cautioned_not_declared_malware(url):
    result = analyze_url(url)
    findings = [f for f in result.findings if f.rule_id == "URL.DOWNLOAD.INSTALLABLE_PACKAGE"]
    assert findings
    assert findings[0].severity == "medium"
    assert findings[0].weight == 15
    evidence = next(
        ev for ev in result.evidences
        if ev.finding_rule_id == "URL.DOWNLOAD.INSTALLABLE_PACKAGE"
    )
    assert "not a malware" in evidence.notes.lower()


def test_ordinary_web_pages_are_not_installable_downloads():
    result = analyze_url("https://example.org/downloads/mobile-app")
    assert "URL.DOWNLOAD.INSTALLABLE_PACKAGE" not in {f.rule_id for f in result.findings}


# Lookalike / typosquatting
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize(
    "url",
    [
        "https://paypa1.com/",
        "https://g0ogle.com/",
        "https://amaz0n.com/",
        "https://micrsoft.com/",
    ],
)
def test_lookalike_edit_distance(url):
    result = analyze_url(url)
    assert "URL.LOOKALIKE.EDIT_DISTANCE_1" in {f.rule_id for f in result.findings}


@pytest.mark.parametrize(
    "url",
    [
        "https://www.google.com/",
        "https://google.com/",
        "https://google.co.uk/",
        "https://mail.google.com/",
        "https://docs.google.com/",
        "https://google.com.br/",
        "https://example.com/",
        "https://wikipedia.org/",
    ],
)
def test_lookalike_false_positives(url):
    """Legitimate brand domains/subdomains and unrelated domains stay clean."""
    result = analyze_url(url)
    lookalike = {f.rule_id for f in result.findings} & {
        "URL.LOOKALIKE.EDIT_DISTANCE_1",
        "URL.LOOKALIKE.BRAND_IN_SUBDOMAIN",
    }
    assert not lookalike, f"{url} fired {lookalike}"


@pytest.mark.parametrize(
    "url",
    [
        "https://google.com.verify-account.example/login",
        "https://apple.secure-update.example/",
        "https://paypal.com.refund-verify.example/",
    ],
)
def test_brand_prefix_impersonation(url):
    result = analyze_url(url)
    assert "URL.LOOKALIKE.BRAND_IN_SUBDOMAIN" in {f.rule_id for f in result.findings}


def test_edit_distance_helper():
    assert _edit_distance("paypa1", "paypal") == 1
    assert _edit_distance("google", "google") == 0
    assert _edit_distance("abc", "xyz") == 3  # early exit caps at 3
    assert _edit_distance("", "a") == 1


# --------------------------------------------------------------------------- #
# Unicode / IDN / homograph
# --------------------------------------------------------------------------- #

def test_cyrillic_homograph_detected():
    # Host uses a Cyrillic "a" (U+0430) in place of the Latin "a".
    result = analyze_url("https://\u0430pple.com/secure")
    rule_ids = {f.rule_id for f in result.findings}
    assert "URL.HOMOGRAPH.CONFUSABLE_CHARS" in rule_ids
    assert result.is_punycode is True
    assert result.domain_punycode and result.domain_punycode.startswith("xn--")
    assert result.assessment.risk_level in {"medium", "high", "critical"}


def test_greek_homograph_detected():
    # Host uses a Greek omicron (U+03BF) in place of the first Latin "o".
    result = analyze_url("https://g\u03bfogle.com/")
    rule_ids = {f.rule_id for f in result.findings}
    assert "URL.HOMOGRAPH.CONFUSABLE_CHARS" in rule_ids


def test_rtl_override_detected():
    result = analyze_url("https://go\u202dogle.com/")
    rule_ids = {f.rule_id for f in result.findings}
    assert "URL.HOMOGRAPH.RTL_OVERRIDE" in rule_ids
    assert "URL.HOMOGRAPH.CONFUSABLE_CHARS" in rule_ids


def test_zero_width_detected():
    result = analyze_url("https://g\u200boogle.com/")
    rule_ids = {f.rule_id for f in result.findings}
    assert "URL.HOMOGRAPH.ZERO_WIDTH" in rule_ids
    assert "URL.HOMOGRAPH.CONFUSABLE_CHARS" in rule_ids


def test_zero_width_rule_does_not_fire_without_zero_width():
    """Regression: shared homograph check must not fire all three rules at once."""
    result = analyze_url("https://\u0430pple.com/")  # confusable only, no ZW/RTL
    rule_ids = {f.rule_id for f in result.findings}
    assert "URL.HOMOGRAPH.CONFUSABLE_CHARS" in rule_ids
    assert "URL.HOMOGRAPH.ZERO_WIDTH" not in rule_ids
    assert "URL.HOMOGRAPH.RTL_OVERRIDE" not in rule_ids


def test_punycode_domain_shows_both_forms():
    result = analyze_url("https://xn--pple-43d.com/")
    rule_ids = {f.rule_id for f in result.findings}
    assert "URL.STRUCTURE.PUNYCODE_DOMAIN" in rule_ids
    assert result.is_punycode is True
    snippet = " ".join(ev.snippet or "" for ev in result.evidences)
    assert "xn--pple-43d.com" in snippet


def test_unicode_url_never_rendered_as_clickable_by_engine():
    """The engine returns strings only; it performs no rendering or fetching."""
    result = analyze_url("https://\u0430pple.com/")
    assert isinstance(result.url_raw, str)
    assert isinstance(result.url_normalized, str)


# --------------------------------------------------------------------------- #
# Normalization
# --------------------------------------------------------------------------- #

def test_normalization_lowercases_scheme_and_host():
    normalized, domain, _punycode, _is_punycode, scheme = _normalize_url(
        "HTTPS://WWW.Example.COM/Path?Q=1#Frag"
    )
    assert scheme == "https"
    assert domain == "www.example.com"
    assert normalized.startswith("https://www.example.com/")
    # Path/query/fragment preserved verbatim.
    assert "/Path" in normalized
    assert "Q=1" in normalized
    assert "#Frag" in normalized


def test_normalization_strips_userinfo_and_port():
    normalized, domain, _, _, _ = _normalize_url("https://user:pass@example.com:8443/x")
    assert domain == "example.com"
    assert "user" not in normalized.split("//", 1)[1].split("/")[0]


def test_original_string_preserved_for_display():
    raw = "HTTPS://Example.COM/Path"
    result = analyze_url(raw)
    assert result.url_raw == raw  # original preserved, clearly labeled
    assert result.url_normalized.startswith("https://example.com/")


def test_query_order_not_reordered():
    """Documented behaviour: query parameters are preserved in order."""
    result = analyze_url("https://example.com/?b=2&a=1")
    assert "b=2&a=1" in result.url_normalized


def test_registrable_domain_extraction():
    assert _extract_registrable_domain("mail.google.com") == "google.com"
    assert _extract_registrable_domain("google.co.uk") == "google.co.uk"
    assert _extract_registrable_domain("a.b.c.example.com") == "example.com"
    assert _extract_registrable_domain("localhost") == "localhost"


# --------------------------------------------------------------------------- #
# Input validation, determinism, scoring invariants, module rule
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("bad_input", ["", "   ", "\t\n", "h" * 2049])
def test_invalid_url_raises(bad_input):
    with pytest.raises(ValueError):
        analyze_url(bad_input)

@pytest.mark.parametrize(
    "ambiguous_url",
    [
        "https:///missing-host",
        "https://example.com:bad/",
        "https://example.com:99999/",
        "https://trusted.example\\\\@attacker.example/login",
        "https://example.com\\n.evil.example/",
    ],
)
def test_ambiguous_or_malformed_authority_is_rejected(ambiguous_url):
    with pytest.raises(ValueError):
        analyze_url(ambiguous_url)



def test_url_boundary_length():
    url = "https://example.com/" + "a" * (2048 - len("https://example.com/"))
    assert len(url) == 2048
    result = analyze_url(url)
    assert isinstance(result.assessment.risk_score, int)


def test_results_are_deterministic():
    url = "https://google.com.verify-account.xyz/login"
    assert analyze_url(url) == analyze_url(url)


def test_score_breakdown_sums_to_risk_score():
    for sample in URL_SAMPLES:
        result = analyze_url(sample["url"])
        breakdown = result.assessment.score_breakdown
        assert result.assessment.risk_score == min(sum(breakdown.values()), 100)
        assert {f.rule_id for f in result.findings} == set(breakdown)


def test_evidence_linked_to_findings():
    for sample in URL_SAMPLES:
        result = analyze_url(sample["url"])
        rule_ids = {f.rule_id for f in result.findings}
        for ev in result.evidences:
            assert ev.finding_rule_id in rule_ids
            assert ev.snippet or ev.notes


def test_risk_and_confidence_are_separate():
    """Feature 22/23 invariant: score and confidence never collapse into one."""
    result = analyze_url("https://paypa1.com/")
    assessment = result.assessment
    assert isinstance(assessment.risk_score, int)
    assert isinstance(assessment.confidence, float)
    assert assessment.confidence <= 0.95
    assert assessment.confidence_factors  # factors exposed


def test_reputation_unavailable_is_explicit():
    """Feature 19-A2: unconfigured reputation → explicit unavailable state."""
    result = analyze_url("https://example.com/")
    factors = result.assessment.confidence_factors
    assert factors["reputation_unavailable"] == 0.8
    assert "reputation" in result.assessment.explanation_text.lower()


def test_engine_performs_no_network_io():
    """Module rule: the detection package must not import network clients."""
    package_dir = Path(__file__).resolve().parents[2] / "app" / "services" / "detection"
    forbidden = re.compile(
        r"\b(?:import|from)\s+(?:httpx|requests|aiohttp|socket|urllib\.request|ftplib|smtplib)\b"
    )
    for py_file in package_dir.glob("*.py"):
        source = py_file.read_text(encoding="utf-8")
        assert not forbidden.search(source), (
            f"{py_file.name}: detection modules must never perform network I/O"
        )
    # urllib.parse (string parsing) is allowed and expected.
    assert "urllib.parse" in (package_dir / "url.py").read_text(encoding="utf-8")


def test_any_network_attempt_during_analysis_fails_loudly(monkeypatch):
    """Runtime guarantee: if any code path tried to open a socket during
    analysis, this test fails — sockets are booby-trapped for the run."""
    import socket

    class _BlockedSocket(socket.socket):
        def __init__(self, *args, **kwargs):
            raise AssertionError(
                "detection engine attempted a network connection — forbidden"
            )

    monkeypatch.setattr(socket, "socket", _BlockedSocket)
    monkeypatch.setattr(socket, "create_connection", lambda *a, **k: (_ for _ in ()).throw(
        AssertionError("detection engine attempted create_connection — forbidden")
    ))

    # A full analysis run over suspicious inputs must complete without I/O.
    for url in (
        "https://paypa1.com/secure-login",
        "https://\u0430pple.com/secure",
        "http://bit.ly/3xYz",
        "javascript:alert(1)",
    ):
        result = analyze_url(url)
        assert result.assessment.risk_score >= 0
    for text in (
        "Send me your OTP to verify your account.",
        "V3rify y0ur acc0unt s3nd y0ur 0TP immediately.",
    ):
        result = analyze_message(text, "en")
        assert result.assessment.risk_score >= 0


def test_rule_registry_is_consistent():
    ids = [rule.rule_id for rule in URL_RULES]
    assert len(ids) == len(set(ids))
    valid_categories = {
        "url_structure", "lookalike_domain", "homograph", "shortener", "download_link",
    }
    for rule in URL_RULES:
        assert rule.category in valid_categories
        assert rule.severity in {"info", "low", "medium", "high"}
        assert rule.weight > 0
        assert rule.limitations, "every rule documents its false-positive notes"

# --------------------------------------------------------------------------- #
# Judge-requested brand-token URL regressions.
# --------------------------------------------------------------------------- #

def test_bank_brand_kyc_lure_domain_is_detected():
    result = analyze_url("https://sbi-kyc-update.xyz/login")
    rule_ids = {finding.rule_id for finding in result.findings}
    assert "URL.LOOKALIKE.BRAND_TOKEN_WITH_LURE" in rule_ids
    assert result.assessment.risk_score >= 30
    assert result.assessment.risk_level in {"medium", "high", "critical"}


def test_brand_prefix_host_is_at_least_medium_risk():
    result = analyze_url("https://google.com.secure-login.ru")
    rule_ids = {finding.rule_id for finding in result.findings}
    assert "URL.LOOKALIKE.BRAND_IN_SUBDOMAIN" in rule_ids
    assert result.assessment.risk_score >= 25
    assert result.assessment.risk_level in {"medium", "high", "critical"}


@pytest.mark.parametrize(
    "url",
    [
        "https://sbi.co.in/",
        "https://mail.google.com/",
        "https://google.co.uk/",
    ],
)
def test_official_brand_domains_are_not_flagged_by_brand_token_rule(url):
    result = analyze_url(url)
    assert "URL.LOOKALIKE.BRAND_TOKEN_WITH_LURE" not in {
        finding.rule_id for finding in result.findings
    }


def test_public_suffix_list_handles_multi_label_suffixes_offline():
    assert _extract_registrable_domain("login.example.co.uk") == "example.co.uk"
    assert _extract_registrable_domain("secure.example.com.au") == "example.com.au"
    assert _extract_registrable_domain("portal.example.co.in") == "example.co.in"


@pytest.mark.parametrize("url", [
    "https://paypa1-support.example/login",
    "https://g00gle-account.example/verify",
    "https://rnicrosoft-support.example/login",
])
def test_brand_lookalike_normalisation_detects_common_ascii_substitutions(url):
    result = analyze_url(url)
    rule_ids = {finding.rule_id for finding in result.findings}
    assert "URL.LOOKALIKE.EDIT_DISTANCE_1" in rule_ids or "URL.LOOKALIKE.BRAND_TOKEN_WITH_LURE" in rule_ids


def test_brand_token_inside_nonleading_subdomain_is_detected():
    result = analyze_url("https://login.paypal.evil.example/account")
    assert "URL.LOOKALIKE.BRAND_IN_SUBDOMAIN" in {f.rule_id for f in result.findings}


def test_ip_literal_with_login_path_has_combined_indicator():
    result = analyze_url("http://192.0.2.10/login")
    rule_ids = {f.rule_id for f in result.findings}
    assert "URL.STRUCTURE.IP_LITERAL_HOST" in rule_ids
    assert "URL.STRUCTURE.IP_LOGIN_PATH" in rule_ids


def test_known_official_domains_are_not_brand_lookalikes():
    for url in ("https://google.co.uk/", "https://sbi.co.in/", "https://hdfcbank.com/"):
        result = analyze_url(url)
        assert "lookalike_domain" not in _categories(result), url


@pytest.mark.parametrize(
    "url",
    [
        "https://paytm-kyc-update.xyz/login",
        "https://phonepe-refund.xyz/claim",
        "https://irctc-refund.xyz/claim",
        "https://uidai-kyc.xyz/update",
        "https://aadhaar-kyc.xyz/verify",
        "https://digilocker-update.xyz/login",
        "https://indiapost-delivery.xyz/track",
        "https://rbi-kyc.xyz/update",
        "https://epfo-pension.xyz/claim",
        "https://incometax-refund.xyz/claim",
        "https://gst-refund.xyz/claim",
        "https://mygov-subsidy.xyz/claim",
        "https://jio-sim-update.xyz/verify",
        "https://airtel-kyc.xyz/verify",
        "https://flipkart-refund.xyz/claim",
        "https://swiggy-refund.xyz/claim",
        "https://zomato-refund.xyz/claim",
        "https://cred-reward.xyz/claim",
        "https://parivahan-challan.xyz/pay",
        "https://passportindia-update.xyz/verify",
    ],
)
def test_indian_brand_plus_scam_lure_domains_are_high_risk(url):
    result = analyze_url(url)
    findings = {
        finding.rule_id: finding
        for finding in result.findings
    }
    finding = findings["URL.LOOKALIKE.BRAND_TOKEN_WITH_LURE"]
    assert finding.severity == "high"
    assert finding.weight >= 50
    assert result.assessment.risk_level in {"high", "critical"}


@pytest.mark.parametrize(
    "url",
    [
        "https://paytm.com/",
        "https://phonepe.com/",
        "https://irctc.co.in/",
        "https://uidai.gov.in/",
        "https://digilocker.gov.in/",
        "https://indiapost.gov.in/",
        "https://rbi.org.in/",
        "https://epfindia.gov.in/",
        "https://incometax.gov.in/",
        "https://gst.gov.in/",
        "https://mygov.in/",
        "https://jio.com/",
        "https://airtel.in/",
        "https://flipkart.com/",
        "https://swiggy.com/",
        "https://zomato.com/",
        "https://cred.club/",
        "https://parivahan.gov.in/",
        "https://passportindia.gov.in/",
    ],
)
def test_official_indian_brand_domains_are_not_flagged_as_lookalikes(url):
    result = analyze_url(url)
    assert "lookalike_domain" not in _categories(result)
