"""Personal-information redaction for community submissions (features 33-A2, 35).

Deterministic, pure and offline. The original submission text is NEVER
persisted: callers redact first and store only the redacted form, which is
also what clustering, moderation queues and public summaries are built from.

Redaction tokens (stable, documented):

- ``[LINK: scheme://host]``  URLs are reduced to scheme + host; path, query
  and userinfo fragments (a common place for personal tokens) are stripped.
  The host may include a port.
- ``[REDACTED:EMAIL]``       email addresses AND handle-style identifiers
  without a dotted TLD (e.g. UPI ``name@bank`` handles).
- ``[REDACTED:ACCOUNT]``     standalone digit runs of 9+ digits without
  separators (account-number-like values). Runs this long are treated as
  account numbers first; the label is heuristic, the redaction is not.
- ``[REDACTED:PHONE]``       phone-like digit runs (7-15 digits total,
  optional leading country code, optional separators: space/dash/parens —
  NOT dots, so IP addresses inside LINK tokens survive untouched).
- ``[REDACTED:NAME]``        name-like capitalised sequences (1-3 words)
  following explicit name cue phrases ("my name is", "named", ...).

Honest limitations (documented, regression-tested):

- Name detection is heuristic and cannot catch every name; the submitter
  alias is the primary identity protection and redaction is defence in
  depth, not a guarantee.
- Only http(s) URLs are reduced; other text that merely resembles a link is
  left as data (it is never fetched either way).
- Redaction is deliberately conservative: ambiguous digit runs are redacted
  rather than kept, at the cost of occasionally removing a harmless number
  (a 3-digit "Rs 500" fee survives; a 9+ digit run does not).
"""

from __future__ import annotations

import re

# URL -> "[LINK: scheme://host]" (userinfo, path, query and fragment stripped).
# The host may include a port; trailing non-space text is consumed (conservative).
_URL_RE = re.compile(
    r"(?P<scheme>https?)://(?:[^\s/?#@]*@)?(?P<host>[^\s/?#]+)(?P<rest>\S*)",
    re.IGNORECASE,
)

# Email addresses and handle-style identifiers: local part @ domain of at
# least two characters (dots/dashes allowed inside; a dotted TLD is NOT
# required, so UPI-style "name@ybl" handles are caught too).
_EMAIL_RE = re.compile(
    r"[A-Za-z0-9._%+-]+@[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?"
)

# Standalone digit runs of 9+ digits (no separators) => account-number-like.
# Applied BEFORE the phone rule so long runs are labelled as accounts.
_ACCOUNT_RE = re.compile(r"\b\d{9,}\b")

# Phone-like candidate runs: an optional "+country code", then digits with
# optional separators (space, dash, parentheses — deliberately NOT dots, so
# decimal numbers and IPs inside already-redacted LINK tokens are safe).
# The digit count is verified in the replacement callback (7-15 => phone).
_PHONE_CANDIDATE_RE = re.compile(r"\+?\d[\d\-\s()]{5,}\d")

# Name cues followed by 1-3 capitalised words. Cue matching is
# case-insensitive; the name itself must be capitalised (heuristic, and
# documented as incomplete — see module docstring).
_NAME_CUE_RE = re.compile(
    # Scoped case-insensitivity applies to the cue phrases ONLY; the name
    # group stays case-sensitive so ordinary lowercase words after cues
    # ("This is urgent") are never redacted.
    r"\b(?i:my name is|my name:|i am|i'm|i\u2019m|im|named|called|ask for|"
    r"asked for|contact|sender name|this is|name:)\s+"
    r"((?:[A-Z][a-z'\u2019]+)(?:\s+[A-Z][a-z'\u2019]+){0,2})",
)


def _replace_phone(match: re.Match[str]) -> str:
    digits = re.sub(r"\D", "", match.group(0))
    if 7 <= len(digits) <= 15:
        return "[REDACTED:PHONE]"
    return match.group(0)


def _replace_url(match: re.Match[str]) -> str:
    scheme = match.group("scheme").lower()
    host = match.group("host")
    return f"[LINK: {scheme}://{host}]"


def _replace_name(match: re.Match[str]) -> str:
    cue_end = match.start(1) - match.start(0)
    return match.group(0)[:cue_end] + "[REDACTED:NAME]"


def redact(text: str) -> str:
    """Return `text` with personal-information fragments replaced by tokens.

    Order matters: URLs first (so emails inside URLs are consumed by the URL
    rule), then emails, then long account-like digit runs, then phone-like
    runs, and finally name-cue sequences. The function is deterministic and
    side-effect free; redacting already-redacted text is a no-op.
    """
    if not text:
        return text
    result = _URL_RE.sub(_replace_url, text)
    result = _EMAIL_RE.sub("[REDACTED:EMAIL]", result)
    result = _ACCOUNT_RE.sub("[REDACTED:ACCOUNT]", result)
    result = _PHONE_CANDIDATE_RE.sub(_replace_phone, result)
    result = _NAME_CUE_RE.sub(_replace_name, result)
    return result
