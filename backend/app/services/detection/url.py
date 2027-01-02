"""URL safety detection engine.

Deterministic rule-based analysis for suspicious URL indicators.
Analyzes URL strings only — never fetches, resolves, or probes URLs.
Pure functions, no I/O, no external deps.

Every rule check receives the same argument tuple
``(url, domain, normalized, is_punycode, scheme)`` so checks can never be
wired to the wrong component (see D-023 in docs/DECISIONS.md).
"""

from __future__ import annotations

import contextlib
import ipaddress
import re
import urllib.parse
from dataclasses import dataclass

import tldextract

from app.services.detection.models import DetectionResult, Evidence, Finding, RiskAssessment

# --------------------------------------------------------------------------- #
# Constants and data
# --------------------------------------------------------------------------- #

# Known URL shortener domains (educational examples, not exhaustive)
URL_SHORTENERS = frozenset({
    "bit.ly", "tinyurl.com", "t.co", "goo.gl", "ow.ly", "is.gd",
    "buff.ly", "adf.ly", "bc.vc", "cutt.ly", "short.io", "rb.gy",
    "v.gd", "tr.im", "url.ie", "tiny.cc", "shorturl.at", "clck.ru",
})

# Suspicious TLDs (commonly abused)
SUSPICIOUS_TLDS = frozenset({
    "tk", "ml", "ga", "cf", "gq", "xyz", "top", "club", "work",
    "date", "racing", "download", "stream", "science", "party",
    "review", "bid", "loan", "win", "accountant", "faith", "cricket",
})

# Known brands for lookalike detection (educational, fictional-safe).
# Brands are second-level labels (SLDs) without TLDs.
KNOWN_BRANDS = {
    "google", "facebook", "amazon", "microsoft", "apple", "paypal",
    "netflix", "instagram", "whatsapp", "linkedin", "twitter",
    "github", "dropbox", "adobe", "salesforce", "bankofamerica",
    "chase", "wellsfargo", "citibank", "hsbc", "barclays",
    "santander", "icici", "hdfc", "sbi", "axis", "kotak",
    # Indian banks, payment rails, government identity/services and widely used
    # consumer platforms. These are brand tokens, not a list of malicious URLs.
    "paytm", "phonepe", "npci", "irctc", "uidai", "aadhaar", "digilocker",
    "indiapost", "rbi", "epfo", "incometax", "gst", "mygov", "jio", "airtel",
    "flipkart", "swiggy", "zomato", "cred", "parivahan", "passportindia",
}

OFFICIAL_BRAND_DOMAINS = {
    "google": {"google.com", "google.co.in", "google.co.uk", "google.com.br"},
    "facebook": {"facebook.com"}, "amazon": {"amazon.com", "amazon.in", "amazon.co.in", "amazon.co.uk"},
    "microsoft": {"microsoft.com"}, "apple": {"apple.com"}, "paypal": {"paypal.com"},
    "netflix": {"netflix.com"}, "instagram": {"instagram.com"}, "whatsapp": {"whatsapp.com"},
    "linkedin": {"linkedin.com"}, "twitter": {"twitter.com", "x.com"},
    "github": {"github.com"}, "dropbox": {"dropbox.com"}, "adobe": {"adobe.com"},
    "salesforce": {"salesforce.com"}, "bankofamerica": {"bankofamerica.com"},
    "chase": {"chase.com"}, "wellsfargo": {"wellsfargo.com"},
    "citibank": {"citi.com", "citibank.com"}, "hsbc": {"hsbc.com", "hsbc.co.in"},
    "barclays": {"barclays.co.uk", "barclays.com"}, "santander": {"santander.com"},
    "icici": {"icicibank.com", "icici.com"}, "hdfc": {"hdfcbank.com"},
    "sbi": {"sbi.co.in", "onlinesbi.sbi"}, "axis": {"axisbank.com"},
    "kotak": {"kotak.com", "kotak.bank.in"},
    "paytm": {"paytm.com"},
    "phonepe": {"phonepe.com"},
    "npci": {"npci.org.in"},
    "irctc": {"irctc.co.in"},
    "uidai": {"uidai.gov.in"},
    "aadhaar": {"uidai.gov.in"},
    "digilocker": {"digilocker.gov.in"},
    "indiapost": {"indiapost.gov.in"},
    "rbi": {"rbi.org.in"},
    "epfo": {"epfindia.gov.in"},
    "incometax": {"incometax.gov.in"},
    "gst": {"gst.gov.in"},
    "mygov": {"mygov.in"},
    "jio": {"jio.com"},
    "airtel": {"airtel.in"},
    "flipkart": {"flipkart.com"},
    "swiggy": {"swiggy.com"},
    "zomato": {"zomato.com"},
    "cred": {"cred.club"},
    "parivahan": {"parivahan.gov.in"},
    "passportindia": {"passportindia.gov.in"},
}

# Empty suffix_list_urls disables network refresh; tldextract uses its bundled PSL snapshot.
_PSL_EXTRACT = tldextract.TLDExtract(suffix_list_urls=())

def _normalize_brand_lookalikes(value: str) -> str:
    return value.casefold().replace("rn", "m").translate(str.maketrans({"0": "o", "1": "l"}))

# Unicode confusable mapping (simplified, educational subset).
# Maps confusable characters to their ASCII lookalikes (or "" for invisible
# control characters). The non-ASCII keys are the whole point of this table.
CONFUSABLE_MAP = {
    # Cyrillic
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "у": "y", "х": "x",  # noqa: RUF001
    "А": "A", "Е": "E", "О": "O", "Р": "P", "С": "C", "У": "Y", "Х": "X",  # noqa: RUF001
    # Greek
    "α": "a", "β": "b", "ε": "e", "η": "n", "ι": "i", "ο": "o", "ρ": "p",  # noqa: RUF001
    "τ": "t", "υ": "y", "χ": "x", "ω": "w",  # noqa: RUF001
    "Α": "A", "Β": "B", "Ε": "E", "Η": "H", "Ι": "I", "Ο": "O",  # noqa: RUF001
    "Ρ": "P", "Τ": "T", "Υ": "Y", "Χ": "X", "Ω": "W",  # noqa: RUF001
    # Full-width
    "ａ": "a", "ｂ": "b", "ｃ": "c", "ｄ": "d", "ｅ": "e", "ｆ": "f",  # noqa: RUF001
    "ｇ": "g", "ｈ": "h", "ｉ": "i", "ｊ": "j", "ｋ": "k", "ｌ": "l",  # noqa: RUF001
    "ｍ": "m", "ｎ": "n", "ｏ": "o", "ｐ": "p", "ｑ": "q", "ｒ": "r",  # noqa: RUF001
    "ｓ": "s", "ｔ": "t", "ｕ": "u", "ｖ": "v", "ｗ": "w", "ｘ": "x",  # noqa: RUF001
    "ｙ": "y", "ｚ": "z", "Ａ": "A", "Ｂ": "B", "Ｃ": "C", "Ｄ": "D",  # noqa: RUF001
    "Ｅ": "E", "Ｆ": "F", "Ｇ": "G", "Ｈ": "H", "Ｉ": "I", "Ｊ": "J",  # noqa: RUF001
    "Ｋ": "K", "Ｌ": "L", "Ｍ": "M", "Ｎ": "N", "Ｏ": "O", "Ｐ": "P",  # noqa: RUF001
    "Ｑ": "Q", "Ｒ": "R", "Ｓ": "S", "Ｔ": "T", "Ｕ": "U", "Ｖ": "V",  # noqa: RUF001
    "Ｗ": "W", "Ｘ": "X", "Ｙ": "Y", "Ｚ": "Z",  # noqa: RUF001
    # Digits
    "０": "0", "１": "1", "２": "2", "３": "3", "４": "4",  # noqa: RUF001
    "５": "5", "６": "6", "７": "7", "８": "8", "９": "9",  # noqa: RUF001
    # Zero-width / bidi control characters (invisible; mapped to "")
    "\u200b": "", "\u200c": "", "\u200d": "", "\u200e": "", "\u200f": "",
    "\u202a": "", "\u202b": "", "\u202c": "", "\u202d": "", "\u202e": "",
}

# RTL override characters
RTL_OVERRIDES = frozenset(["\u202a", "\u202b", "\u202c", "\u202d", "\u202e"])

# Zero-width characters
ZERO_WIDTH_CHARS = frozenset(["\u200b", "\u200c", "\u200d"])

_IPV4_RE = re.compile(r"^\d{1,3}(?:\.\d{1,3}){3}$")
_IPV6_RE = re.compile(r"^\[?[0-9a-fA-F:]+\]?$")


# --------------------------------------------------------------------------- #
# Rule definitions
# --------------------------------------------------------------------------- #

@dataclass(frozen=True, slots=True)
class UrlRule:
    """A single URL detection rule."""

    rule_id: str
    category: str  # FindingCategory value
    title: str
    description: str
    severity: str  # Severity value
    weight: int
    # Check callable with the fixed signature
    # (url, domain, normalized, is_punycode, scheme) -> list[Evidence]
    check: callable
    limitations: str = ""


# --------------------------------------------------------------------------- #
# URL parsing and normalization
# --------------------------------------------------------------------------- #

def _normalize_url(url: str) -> tuple[str, str, str, bool, str]:
    """Normalize URL and extract components deterministically.

    Normalization rules (documented, feature 14-A3):
    - scheme is lowercased;
    - the host (netloc without userinfo/port) is lowercased in the normalized
      URL; the original string is always preserved separately for display;
    - userinfo and port are stripped from the extracted domain;
    - punycode/IDN detection: a non-ASCII host is flagged and its ``xn--``
      form recorded;
    - path, query and fragment are preserved verbatim (query parameters are
      NOT reordered — reordering can change semantics for some servers).

    Returns: (normalized_url, domain, domain_punycode, is_punycode, scheme)
    """
    candidate = url.strip()
    if any(ord(character) < 0x20 or ord(character) == 0x7F for character in candidate):
        raise ValueError("URL contains control characters")

    parsed = urllib.parse.urlparse(candidate)
    scheme = parsed.scheme.lower()

    # Browsers and URL parsers can interpret backslashes differently in
    # special-scheme authorities. Reject this ambiguous form rather than
    # deriving a potentially misleading host. Validate the authority and port
    # before extracting any security signals.
    if scheme in ("http", "https"):
        if not parsed.netloc or not parsed.hostname:
            raise ValueError("HTTP(S) URL must contain a valid host")
        if "\\\\" in parsed.netloc or any(ch.isspace() for ch in parsed.netloc):
            raise ValueError("URL contains an ambiguous authority")
        try:
            _ = parsed.port
        except ValueError as exc:
            raise ValueError("URL contains an invalid port") from exc

    netloc = parsed.netloc
    # Remove userinfo (everything before the last "@")
    if "@" in netloc:
        netloc = netloc.split("@")[-1]
    # Remove port — but never inside IPv6 brackets ([2001:db8::1]:443)
    if "]" in netloc:
        head, _, tail = netloc.rpartition("]")
        if ":" in tail:
            netloc = head + "]"
    elif ":" in netloc:
        netloc = netloc.split(":")[0]

    domain = netloc.lower()
    is_punycode = False
    domain_punycode: str | None = None

    if domain.startswith("xn--"):
        is_punycode = True
        domain_punycode = domain
        with contextlib.suppress(Exception):
            domain = domain.encode("ascii").decode("idna")
    else:
        # Try to encode to punycode for comparison
        with contextlib.suppress(Exception):
            punycode_form = domain.encode("idna").decode("ascii")
            if punycode_form != domain:
                is_punycode = True
                domain_punycode = punycode_form

    # Rebuild the normalized URL with a lowercased host.
    normalized_netloc = netloc.lower()
    normalized = urllib.parse.urlunparse((
        scheme, normalized_netloc, parsed.path, parsed.params,
        parsed.query, parsed.fragment,
    ))

    return normalized, domain, domain_punycode, is_punycode, scheme


def _extract_registrable_domain(domain: str) -> str:
    """Extract eTLD+1 with the bundled PSL and no network access."""
    candidate = domain.strip().strip("[]").rstrip(".").casefold()
    if not candidate:
        return candidate
    try:
        ipaddress.ip_address(candidate)
    except ValueError:
        extracted = _PSL_EXTRACT(candidate)
        if extracted.top_domain_under_public_suffix:
            return extracted.top_domain_under_public_suffix
    else:
        return candidate
    parts = candidate.split(".")
    return ".".join(parts[-2:]) if len(parts) >= 2 else candidate


def _edit_distance(s1: str, s2: str) -> int:
    """Levenshtein edit distance (early-exit above 2)."""
    if abs(len(s1) - len(s2)) > 2:
        return 3
    dp = list(range(len(s2) + 1))
    for i, c1 in enumerate(s1):
        prev = dp[0]
        dp[0] = i + 1
        for j, c2 in enumerate(s2):
            cur = dp[j + 1]
            if c1 == c2:
                dp[j + 1] = prev
            else:
                dp[j + 1] = min(prev, dp[j], dp[j + 1]) + 1
            prev = cur
    return dp[-1]


# --------------------------------------------------------------------------- #
# Rule check functions
#
# Fixed signature for every check: (url, domain, normalized, is_punycode,
# scheme). Each check uses only the components it needs.
# --------------------------------------------------------------------------- #

def _check_scheme(
    url: str, domain: str, normalized: str, is_punycode: bool, scheme: str
) -> list[Evidence]:
    """Check for suspicious schemes (javascript:, data:, file:, ...)."""
    evidences = []
    if scheme not in ("http", "https"):
        evidences.append(Evidence(
            evidence_class="direct_observation",
            source="url_structure_analysis",
            snippet=f"Scheme: {scheme or '(none)'}",
            notes=f"Non-standard scheme '{scheme or '(none)'}' used. Only http/https "
                  "are expected for web links; other schemes can execute code or read local files.",
            finding_rule_id="URL.STRUCTURE.NON_STANDARD_SCHEME",
        ))
    return evidences


def _check_ip_literal(
    url: str, domain: str, normalized: str, is_punycode: bool, scheme: str
) -> list[Evidence]:
    """Check for an IP address used as the host instead of a domain name."""
    evidences = []
    if _IPV4_RE.match(domain) or (domain.startswith("[") and _IPV6_RE.match(domain)):
        evidences.append(Evidence(
            evidence_class="direct_observation",
            source="url_structure_analysis",
            snippet=f"Host: {domain}",
            notes="IP literal used as host instead of domain name. Often used to obscure destination.",
            finding_rule_id="URL.STRUCTURE.IP_LITERAL_HOST",
        ))
    return evidences


def _check_ip_login_path(
    url: str, domain: str, normalized: str, is_punycode: bool, scheme: str
) -> list[Evidence]:
    """Detect an IP-literal host paired with an account or authentication path."""
    parsed = urllib.parse.urlparse(url)
    try:
        ipaddress.ip_address((parsed.hostname or "").strip("[]"))
    except ValueError:
        return []
    if not re.search(r"(?:^|/)(?:login|log-in|signin|sign-in|auth|verify|account)(?:/|$)", parsed.path, re.I):
        return []
    return [Evidence(
        evidence_class="heuristic_indicator", source="url_structure_analysis",
        snippet=f"IP host with authentication path: {domain}{parsed.path[:100]}",
        notes="An IP-literal host is paired with an authentication or account path. Verify through the service's official app or known domain.",
        finding_rule_id="URL.STRUCTURE.IP_LOGIN_PATH",
    )]


def _check_excessive_subdomains(
    url: str, domain: str, normalized: str, is_punycode: bool, scheme: str
) -> list[Evidence]:
    """Check for excessive subdomain depth (5+ labels)."""
    evidences = []
    parts = domain.split(".")
    if len(parts) >= 5:
        evidences.append(Evidence(
            evidence_class="heuristic_indicator",
            source="url_structure_analysis",
            snippet=f"Domain labels: {len(parts)}",
            notes=f"Excessive subdomain depth ({len(parts) - 2} levels). Deep nesting can hide the true registrable domain.",
            finding_rule_id="URL.STRUCTURE.EXCESSIVE_SUBDOMAINS",
        ))
    return evidences


def _check_suspicious_tld(
    url: str, domain: str, normalized: str, is_punycode: bool, scheme: str
) -> list[Evidence]:
    """Check for a TLD commonly associated with abuse."""
    evidences = []
    tld = domain.rsplit(".", 1)[-1].lower() if "." in domain else ""
    if tld and tld in SUSPICIOUS_TLDS:
        evidences.append(Evidence(
            evidence_class="heuristic_indicator",
            source="url_structure_analysis",
            snippet=f"TLD: .{tld}",
            notes=f"TLD '.{tld}' is commonly abused for phishing/spam. Legitimate sites may also use it.",
            finding_rule_id="URL.STRUCTURE.SUSPICIOUS_TLD",
        ))
    return evidences


def _check_userinfo_trick(
    url: str, domain: str, normalized: str, is_punycode: bool, scheme: str
) -> list[Evidence]:
    """Check for userinfo in the URL (user@host spoofing)."""
    evidences = []
    if "://" in url:
        authority = url.split("://", 1)[1].split("/", 1)[0]
        if "@" in authority:
            evidences.append(Evidence(
                evidence_class="direct_observation",
                source="url_structure_analysis",
                snippet="user@host pattern detected",
                notes="URL contains userinfo (username@host). Browsers display the part after '@', "
                      "which can spoof a trusted domain.",
                finding_rule_id="URL.STRUCTURE.USERINFO_TRICK",
            ))
    return evidences


def _check_long_path(
    url: str, domain: str, normalized: str, is_punycode: bool, scheme: str
) -> list[Evidence]:
    """Check for an excessively long path (> 200 chars)."""
    evidences = []
    parsed = urllib.parse.urlparse(url)
    if len(parsed.path) > 200:
        evidences.append(Evidence(
            evidence_class="heuristic_indicator",
            source="url_structure_analysis",
            snippet=f"Path length: {len(parsed.path)} chars",
            notes="Excessively long URL path can obscure malicious parameters or mimic legitimate paths.",
            finding_rule_id="URL.STRUCTURE.LONG_PATH",
        ))
    return evidences


def _check_downloadable_package(
    url: str, domain: str, normalized: str, is_punycode: bool, scheme: str
) -> list[Evidence]:
    """Flag direct links to installable packages/executables as a caution signal.

    This does not assert malware. A legitimate publisher may host installers;
    users should prefer verified app stores and the publisher's official site.
    """
    parsed = urllib.parse.urlparse(url)
    path = urllib.parse.unquote(parsed.path).lower()
    risky_suffixes = (
        ".apk", ".xapk", ".apks", ".exe", ".msi", ".dmg", ".pkg",
        ".scr", ".jar", ".bat", ".cmd", ".ps1", ".deb", ".rpm",
    )
    if path.endswith(risky_suffixes):
        return [Evidence(
            evidence_class="heuristic_indicator",
            source="url_structure_analysis",
            snippet=f"Download path ends with {path.rsplit('.', 1)[-1]}",
            notes=(
                "Direct installable-package or executable download detected. "
                "This is a caution indicator, not a malware verdict. Prefer "
                "official app stores or a publisher-verified download page."
            ),
            finding_rule_id="URL.DOWNLOAD.INSTALLABLE_PACKAGE",
        )]
    return []


def _check_hex_decimal_ip(
    url: str, domain: str, normalized: str, is_punycode: bool, scheme: str
) -> list[Evidence]:
    """Check for decimal/hexadecimal encoded IP addresses in the host.

    Shared by the DECIMAL_IP and HEX_IP rules; each evidence item is tagged
    with its own rule id so the analyze loop attributes it correctly.
    """
    evidences = []
    # Decimal IP (e.g., 3232235777 for 192.168.1.1)
    if domain.isdigit() and len(domain) > 8:
        ip_int = int(domain)
        if 0 <= ip_int <= 0xFFFFFFFF:
            evidences.append(Evidence(
                evidence_class="direct_observation",
                source="url_structure_analysis",
                snippet=f"Host: {domain}",
                notes="Hostname is a large decimal number, possibly an encoded IP address.",
                finding_rule_id="URL.STRUCTURE.DECIMAL_IP",
            ))
    # Hex IP (e.g., 0xC0A80101)
    if domain.lower().startswith("0x") and len(domain) > 4:
        with contextlib.suppress(ValueError):
            ip_int = int(domain, 16)
            if 0 <= ip_int <= 0xFFFFFFFF:
                evidences.append(Evidence(
                    evidence_class="direct_observation",
                    source="url_structure_analysis",
                    snippet=f"Host: {domain}",
                    notes="Hostname is a hexadecimal number, possibly an encoded IP address.",
                    finding_rule_id="URL.STRUCTURE.HEX_IP",
                ))
    return evidences


def _check_lookalike_domain(
    url: str, domain: str, normalized: str, is_punycode: bool, scheme: str
) -> list[Evidence]:
    """Detect brand tokens in hostile host labels and conservative lookalikes."""
    evidences = []
    registrable = _extract_registrable_domain(domain)
    # A domain that is explicitly allow-listed for any known brand must not be
    # treated as a one-edit lookalike of a different, similarly named brand
    # (for example, official sbi.co.in is one edit from the token "rbi").
    if any(
        registrable in official_domains
        for official_domains in OFFICIAL_BRAND_DOMAINS.values()
    ):
        return evidences
    sld = registrable.split(".")[0]
    labels = domain.casefold().split(".")
    reg_labels = registrable.split(".")
    subdomain_labels = labels[:-len(reg_labels)] if len(labels) > len(reg_labels) else []
    subdomain_tokens = {
        _normalize_brand_lookalikes(token)
        for label in subdomain_labels
        for token in re.split(r"[^a-z0-9]+", label)
        if token
    }
    for brand in sorted(KNOWN_BRANDS):
        official = registrable in OFFICIAL_BRAND_DOMAINS.get(brand, set())
        if not official and brand in subdomain_tokens:
            evidences.append(Evidence(
                evidence_class="heuristic_indicator", source="lookalike_detection",
                snippet=f"Domain: {domain}",
                notes=f"Known brand token '{brand}' appears in a subdomain of unrelated registrable domain '{registrable}'. Verify the true owner.",
                finding_rule_id="URL.LOOKALIKE.BRAND_IN_SUBDOMAIN",
            ))
            continue
        if official:
            continue
        if _normalize_brand_lookalikes(sld) == brand or _edit_distance(sld, brand) == 1:
            evidences.append(Evidence(
                evidence_class="heuristic_indicator", source="lookalike_detection",
                snippet=f"Domain label: {sld}",
                notes=f"Domain label '{sld}' resembles known brand '{brand}' after lookalike normalisation or one-character edit. This is not proof of ownership.",
                finding_rule_id="URL.LOOKALIKE.EDIT_DISTANCE_1",
            ))
    return evidences


def _check_brand_token_in_suspicious_label(
    url: str, domain: str, normalized: str, is_punycode: bool, scheme: str
) -> list[Evidence]:
    """Detect a known brand token combined with a lure term in the true host label.

    This catches domains such as sbi-kyc-update.example without treating an
    ordinary official domain such as sbi.co.in as a lookalike.
    """
    registrable = _extract_registrable_domain(domain)
    label = registrable.split(".")[0].lower()
    tokens = {
        _normalize_brand_lookalikes(token)
        for token in re.split(r"[^a-z0-9]+", label)
        if token
    }
    lure_terms = {
        "kyc", "verify", "verification", "update", "login", "secure",
        "account", "support", "otp", "payment", "refund", "claim", "wallet",
        "benefit", "subsidy", "challan", "fine", "traffic", "delivery", "pension",
        "recharge", "electricity", "disconnection", "customs", "reward",
    }
    matched_brands = sorted(tokens.intersection(KNOWN_BRANDS))
    matched_lures = sorted(tokens.intersection(lure_terms))
    if not matched_brands or not matched_lures:
        return []
    brand = matched_brands[0]
    lure = matched_lures[0]
    return [Evidence(
        evidence_class="heuristic_indicator",
        source="lookalike_detection",
        snippet=f"Registrable domain label: {label}",
        notes=(
            f"Registrable domain label '{label}' contains known brand token "
            f"'{brand}' alongside lure term '{lure}'. This may be brand impersonation; "
            "verify the domain through the organization's official app or website."
        ),
        finding_rule_id="URL.LOOKALIKE.BRAND_TOKEN_WITH_LURE",
    )]



def _check_homograph(
    url: str, domain: str, normalized: str, is_punycode: bool, scheme: str
) -> list[Evidence]:
    """Check for Unicode homograph/confusable/invisible characters.

    Shared by the CONFUSABLE_CHARS, RTL_OVERRIDE and ZERO_WIDTH rules; each
    evidence item is tagged with its own rule id so a rule only fires (and
    only displays evidence) for the signal it actually represents.
    """
    evidences = []
    confusables_found = [(char, CONFUSABLE_MAP[char]) for char in domain if char in CONFUSABLE_MAP]

    if confusables_found:
        snippet = ", ".join(f"U+{ord(c):04X}→'{m}'" for c, m in confusables_found[:5])
        evidences.append(Evidence(
            evidence_class="direct_observation",
            source="homograph_detection",
            snippet=f"Confusable characters: {snippet}",
            notes="Domain contains Unicode characters visually similar to ASCII (homographs) or "
                  "invisible control characters. The domain may appear identical to a legitimate one "
                  "but resolves differently.",
            finding_rule_id="URL.HOMOGRAPH.CONFUSABLE_CHARS",
        ))

    # RTL override detection
    if any(c in RTL_OVERRIDES for c in domain):
        evidences.append(Evidence(
            evidence_class="direct_observation",
            source="homograph_detection",
            snippet="Bidi override character detected",
            notes="Domain contains Right-to-Left override characters that can visually reorder the domain name.",
            finding_rule_id="URL.HOMOGRAPH.RTL_OVERRIDE",
        ))

    # Zero-width characters
    zw_chars = [c for c in domain if c in ZERO_WIDTH_CHARS]
    if zw_chars:
        evidences.append(Evidence(
            evidence_class="direct_observation",
            source="homograph_detection",
            snippet=f"Zero-width chars: {len(zw_chars)}",
            notes="Domain contains zero-width characters that are invisible but change the actual domain.",
            finding_rule_id="URL.HOMOGRAPH.ZERO_WIDTH",
        ))

    return evidences


def _check_shortener(
    url: str, domain: str, normalized: str, is_punycode: bool, scheme: str
) -> list[Evidence]:
    """Check for known URL shortener domains."""
    evidences = []
    registrable = _extract_registrable_domain(domain)
    if registrable in URL_SHORTENERS:
        evidences.append(Evidence(
            evidence_class="direct_observation",
            source="shortener_detection",
            snippet=f"Shortener: {registrable}",
            notes=f"URL uses known shortener '{registrable}'. The true destination is unknown because "
                  "this application does not expand/follow shortened links.",
            finding_rule_id="URL.SHORTENER.KNOWN_SHORTENER",
        ))
    return evidences


def _check_punycode(
    url: str, domain: str, normalized: str, is_punycode: bool, scheme: str
) -> list[Evidence]:
    """Check for punycode/IDN usage."""
    evidences = []
    if is_punycode:
        with contextlib.suppress(Exception):
            punycode_form = domain.encode("idna").decode("ascii")
            evidences.append(Evidence(
                evidence_class="direct_observation",
                source="url_structure_analysis",
                snippet=f"Unicode host: {domain} (punycode: {punycode_form})",
                notes="Domain uses an Internationalized Domain Name (IDN). Verify the decoded form "
                      "matches the expected domain; mixed scripts are a phishing technique.",
                finding_rule_id="URL.STRUCTURE.PUNYCODE_DOMAIN",
            ))
    return evidences


# URL rules registry
URL_RULES: list[UrlRule] = [
    # Structure
    UrlRule(
        rule_id="URL.STRUCTURE.NON_STANDARD_SCHEME",
        category="url_structure",
        title="Non-standard URL scheme",
        description="URL uses a scheme other than http/https (e.g., javascript:, data:, file:)",
        severity="high",
        weight=25,
        check=_check_scheme,
        limitations="Some legitimate apps use custom schemes; context matters.",
    ),
    UrlRule(
        rule_id="URL.STRUCTURE.IP_LITERAL_HOST",
        category="url_structure",
        title="IP literal as host",
        description="URL uses an IP address instead of a domain name",
        severity="medium",
        weight=15,
        check=_check_ip_literal,
        limitations="Some legitimate services use IP addresses (internal tools, APIs).",
    ),
    UrlRule(
        rule_id="URL.STRUCTURE.IP_LOGIN_PATH",
        category="url_structure",
        title="IP address used for an account login path",
        description="An IP-literal host is paired with a login, sign-in, authentication or account path.",
        severity="high",
        weight=25,
        check=_check_ip_login_path,
        limitations="Some internal systems use IP-based administration pages; this is a caution signal, not proof of maliciousness.",
    ),
    UrlRule(
        rule_id="URL.STRUCTURE.EXCESSIVE_SUBDOMAINS",
        category="url_structure",
        title="Excessive subdomain depth",
        description="URL has 5+ domain labels, potentially hiding the true registrable domain",
        severity="low",
        weight=10,
        check=_check_excessive_subdomains,
        limitations="Large organizations may have deep subdomain structures.",
    ),
    UrlRule(
        rule_id="URL.STRUCTURE.SUSPICIOUS_TLD",
        category="url_structure",
        title="Suspicious TLD",
        description="URL uses a TLD commonly associated with abuse",
        severity="low",
        weight=10,
        check=_check_suspicious_tld,
        limitations="Many legitimate sites use these TLDs; not definitive alone.",
    ),
    UrlRule(
        rule_id="URL.STRUCTURE.USERINFO_TRICK",
        category="url_structure",
        title="Userinfo trick (user@host)",
        description="URL contains userinfo that can visually spoof the domain",
        severity="high",
        weight=25,
        check=_check_userinfo_trick,
        limitations="Rare in modern legitimate URLs; mostly legacy or malicious.",
    ),
    UrlRule(
        rule_id="URL.STRUCTURE.LONG_PATH",
        category="url_structure",
        title="Excessively long path",
        description="URL path exceeds 200 characters, potentially obscuring parameters",
        severity="low",
        weight=5,
        check=_check_long_path,
        limitations="Complex applications can have long paths.",
    ),
    UrlRule(
        rule_id="URL.STRUCTURE.DECIMAL_IP",
        category="url_structure",
        title="Decimal-encoded IP address",
        description="Hostname is a large decimal number representing an IP address",
        severity="medium",
        weight=15,
        check=_check_hex_decimal_ip,
        limitations="Uncommon but possible in obfuscation.",
    ),
    UrlRule(
        rule_id="URL.STRUCTURE.HEX_IP",
        category="url_structure",
        title="Hexadecimal-encoded IP address",
        description="Hostname is a hexadecimal number representing an IP address",
        severity="medium",
        weight=15,
        check=_check_hex_decimal_ip,
        limitations="Uncommon but possible in obfuscation.",
    ),
    UrlRule(
        rule_id="URL.STRUCTURE.PUNYCODE_DOMAIN",
        category="url_structure",
        title="Punycode/IDN domain",
        description="Domain uses an Internationalized Domain Name (possibly mixed-script)",
        severity="info",
        weight=5,
        check=_check_punycode,
        limitations="Legitimate international domains use punycode; verify the decoded form.",
    ),
    # Direct executable / app-package downloads
    UrlRule(
        rule_id="URL.DOWNLOAD.INSTALLABLE_PACKAGE",
        category="download_link",
        title="Direct app or executable download",
        description="URL path points directly to an installable package or executable file.",
        severity="medium",
        weight=15,
        check=_check_downloadable_package,
        limitations="Legitimate publishers distribute installers too; this is a caution signal, not a malware determination.",
    ),
    # Lookalike
    UrlRule(
        rule_id="URL.LOOKALIKE.EDIT_DISTANCE_1",
        category="lookalike_domain",
        title="Typosquatting (edit distance 1)",
        description="Domain label is one character edit away from a known brand",
        severity="high",
        weight=30,
        check=_check_lookalike_domain,
        limitations="Coincidental similarities exist; the brand list is local and finite.",
    ),
    UrlRule(
        rule_id="URL.LOOKALIKE.BRAND_IN_SUBDOMAIN",
        category="lookalike_domain",
        title="Brand name in subdomain",
        description="Known brand appears as a leading/trailing label of a different registrable domain",
        severity="medium",
        weight=25,
        check=_check_lookalike_domain,
        limitations="Legitimate brand subdomains (mail.google.com) and brand domains "
                    "(google.com, google.co.uk) are excluded; novel brand-like domains "
                    "not in the local list are not detected.",
    ),
    UrlRule(
        rule_id="URL.LOOKALIKE.BRAND_TOKEN_WITH_LURE",
        category="lookalike_domain",
        title="Brand token combined with account lure",
        description="A known brand token appears in the registrable domain alongside a KYC, login, verification or payment lure term.",
        severity="high",
        weight=50,
        check=_check_brand_token_in_suspicious_label,
        limitations="This local token heuristic can flag unrelated domains that happen to use the same words. It does not verify ownership or reputation.",
    ),
    # Homograph
    UrlRule(
        rule_id="URL.HOMOGRAPH.CONFUSABLE_CHARS",
        category="homograph",
        title="Unicode confusable characters",
        description="Domain contains characters visually identical to ASCII (Cyrillic, Greek, full-width)",
        severity="high",
        weight=30,
        check=_check_homograph,
        limitations="Some legitimate IDNs use non-ASCII scripts; verify the punycode form.",
    ),
    UrlRule(
        rule_id="URL.HOMOGRAPH.RTL_OVERRIDE",
        category="homograph",
        title="Bidi override character",
        description="Domain contains Right-to-Left override characters that reorder display",
        # Severity enum tops out at "high"; criticality is expressed by the
        # assessment's risk_level, not by finding severity (D-023).
        severity="high",
        weight=35,
        check=_check_homograph,
        limitations="Extremely rare in legitimate domains; strong malicious indicator.",
    ),
    UrlRule(
        rule_id="URL.HOMOGRAPH.ZERO_WIDTH",
        category="homograph",
        title="Zero-width characters",
        description="Domain contains invisible zero-width characters",
        severity="high",
        weight=25,
        check=_check_homograph,
        limitations="Can be used in obfuscation; rare in legitimate domains.",
    ),
    # Shortener
    UrlRule(
        rule_id="URL.SHORTENER.KNOWN_SHORTENER",
        category="shortener",
        title="Known URL shortener",
        description="URL uses a known shortening service; true destination unknown",
        severity="medium",
        weight=15,
        check=_check_shortener,
        limitations="Shorteners are widely used legitimately; destination cannot be verified without expanding.",
    ),
]


# --------------------------------------------------------------------------- #
# Public API
# --------------------------------------------------------------------------- #

def analyze_url(url: str) -> DetectionResult:
    """Analyze a URL for safety indicators.

    The URL is treated strictly as an untrusted string: it is parsed with
    ``urllib.parse`` only. Nothing in this module opens, fetches, resolves or
    probes the URL (feature 14 module rule).

    Args:
        url: The URL to analyze (max 2048 characters).

    Returns:
        DetectionResult with findings, evidence, and risk assessment.
    """
    # Input validation
    if not url or not url.strip():
        raise ValueError("URL cannot be empty")
    if len(url) > 2048:
        raise ValueError("URL exceeds maximum length of 2048 characters")

    # Normalize and parse
    normalized, domain, domain_punycode, is_punycode, scheme = _normalize_url(url.strip())

    # Run detection rules — every check gets the same fixed argument tuple.
    findings: list[Finding] = []
    evidences: list[Evidence] = []
    score_breakdown: dict[str, int] = {}

    for rule in URL_RULES:
        # Checks tag each evidence item with its own rule id, so shared check
        # functions (homograph, lookalike, hex/decimal IP) only fire — and
        # only display evidence — for the signal the rule represents.
        rule_evidences = [
            ev
            for ev in rule.check(url, domain, normalized, is_punycode, scheme)
            if ev.finding_rule_id == rule.rule_id
        ]
        if rule_evidences:
            finding = Finding(
                rule_id=rule.rule_id,
                category=rule.category,
                title=rule.title,
                description=rule.description,
                severity=rule.severity,
                weight=rule.weight,
                params={"domain": domain},
            )
            findings.append(finding)
            score_breakdown[rule.rule_id] = rule.weight
            evidences.extend(rule_evidences)

    # Calculate risk score (capped at 100)
    risk_score = min(sum(score_breakdown.values()), 100)

    # Determine risk level
    if risk_score >= 75:
        risk_level = "critical"
    elif risk_score >= 50:
        risk_level = "high"
    elif risk_score >= 25:
        risk_level = "medium"
    else:
        risk_level = "low"

    # Confidence factors (reputation lookup is not configured in Phase 2, so
    # confidence is capped and the cap is exposed — feature 19-A2).
    confidence_factors = {
        "parse_success": 1.0,
        "data_completeness": 1.0,
        "ambiguity": 0.9 if findings else 1.0,
        "reputation_unavailable": 0.8,
    }

    confidence = round(min(confidence_factors.values()) * 0.95, 2)

    # Build explanation
    if not findings:
        explanation = (
            "No structural suspicious indicators were detected by the current rules. "
            "A well-formed URL can still be malicious. Reputation data is unavailable, "
            "so verify the domain independently before opening it."
        )
    else:
        categories = sorted(set(f.category for f in findings))
        explanation = (
            f"Analysis detected {len(findings)} suspicious indicator(s) across "
            f"{len(categories)} category(ies): {', '.join(categories)}. "
            f"Risk score: {risk_score}/100 ({risk_level}). "
            "Reputation data is unavailable in this demonstration. "
            "Verify the domain independently before visiting."
        )

    assessment = RiskAssessment(
        risk_score=risk_score,
        risk_level=risk_level,
        confidence=confidence,
        confidence_factors=confidence_factors,
        score_breakdown=score_breakdown,
        explanation_text=explanation,
    )

    return DetectionResult(
        kind="url",
        findings=findings,
        evidences=evidences,
        assessment=assessment,
        url_raw=url.strip(),
        url_normalized=normalized,
        domain=domain,
        domain_punycode=domain_punycode,
        is_punycode=is_punycode,
    )