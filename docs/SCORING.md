# SCORING — CyberCircle 2.0 deterministic risk scoring

The scoring of record for the Phase 2 detection engines. Scoring is
**deterministic, documented and versioned** (`scoring_version` is stored on
every assessment; current version **"1.3"** — pre-release, never published as
a calibrated model). AI never computes or alters scores (AGENTS.md §6,
D-006/D-007).

**Honesty rule:** weights are hand-set heuristic values for an educational
demonstration. They are *not* statistically validated, *not* calibrated
against real-world phishing corpora, and must never be described as such
(AGENTS.md §11, TESTING_STRATEGY §5).

---

## 1. Message scoring (features 6–12)

### 1.1 Formula

```
risk_score = min( sum(weight of every fired rule), 100 )        # integer 0–100
```

A rule fires when any of its cue patterns matches the **normalized** message
(see §1.4). Each rule fires at most once per scan; evidence snippets are
capped at 3 per rule. The invariant `risk_score == min(sum(breakdown), 100)`
is regression-tested for every fixture sample
(`tests/unit/test_detection_message.py`).

### 1.2 Risk level bands

| risk_score | risk_level |
| --- | --- |
| ≥ 75 | critical |
| ≥ 50 | high |
| ≥ 25 | medium |
| < 25 | low |

Finding **severity** (info/low/medium/high) describes one indicator; the
**risk level** describes the whole scan. They are separate concepts and are
never merged in the UI. ("critical" is a risk *level* only — findings never
carry it; D-023.)

### 1.3 Rule weights (current v1.3; historical baselines noted below)

| Rule | Category | Severity | Weight |
| --- | --- | --- | --- |
| MSG.IMPERSONATION.AUTHORITY_CLAIM | impersonation | high | 25 |
| MSG.IMPERSONATION.BRAND_SPOOFING | impersonation | high | 20 |
| MSG.URGENCY.IMMEDIATE_ACTION | urgency | medium | 15 |
| MSG.URGENCY.ACCOUNT_THREAT | urgency | high | 25 |
| MSG.URGENCY.TIME_PRESSURE | urgency | low | 10 |
| MSG.CREDENTIAL.PASSWORD_REQUEST | credential_request | high | 30 |
| MSG.CREDENTIAL.OTP_REQUEST | credential_request | low | 8 |
| MSG.CREDENTIAL.FINANCIAL_DETAILS | credential_request | high | 35 |
| MSG.CREDENTIAL.VERIFY_CREDENTIALS | credential_request | high | 25 |
| MSG.PAYMENT.IMMEDIATE_PAYMENT | payment_pressure | high | 25 |
| MSG.PAYMENT.FEE_BEFORE_RECEIVE | payment_pressure | high | 30 |
| MSG.PAYMENT.REFUND_OVERPAYMENT | payment_pressure | high | 25 |
| MSG.PAYMENT.GIFT_CARD_CRYPTO | payment_pressure | high | 35 |
| MSG.PAYMENT.COURIER_DELIVERY_FEE | payment_pressure | high | 30 |
| MSG.PAYMENT.JOB_UPFRONT_FEE | payment_pressure | high | 30 |
| MSG.PAYMENT.TASK_PLATFORM_MIGRATION | payment_pressure | high | 30 |
| MSG.URGENCY.DIGITAL_ARREST_PRESSURE | urgency | high | 35 |
| MSG.OTHER.PRIVATE_IMAGE_BLACKMAIL | other | high | 35 |
| MSG.COMPOSITE.MULTI_SIGNAL | other | medium/high | 8 (2 signals), 14 (3), 20 (4) |
| MSG.CONTEXT.UNEXPECTED_OFFER | context | medium | 15 |
| MSG.CONTEXT.CONGRATULATIONS_CLAIM | context | medium | 15 |
| MSG.CONTEXT.SECRET_DEAL | context | low | 10 |
| MSG.CONTEXT.TRUST_PRESSURE | context | low | 10 |
| MSG.OBFUSCATION.ZERO_WIDTH | other | medium | 15 |
| MSG.OBFUSCATION.SPACING | other | medium | 25 |
| MSG.OBFUSCATION.CHAR_SUBSTITUTION | other | medium | 15 |

Design notes:

- **Per-rule cues (D-025).** Each rule owns distinct patterns; one weak cue
  fires one rule, not a whole category. Direct credential-disclosure requests
  score at Medium-or-higher; a bare OTP/one-time-code mention is informational
  at 8 points (low) so genuine notices are not escalated on vocabulary alone.
  Stacked archetypes accumulate to high/critical. This replaced the Phase 2A
  shared-pattern design where any cue fired every rule of its category.
- **ACCOUNT_THREAT = 25** so an explicit account-closure threat alone reaches
  medium (raised from 20 in D-025).
- **Obfuscation weights** reward detecting the technique even when cues are
  recovered: ZERO_WIDTH 15, SPACING 25 (splitting is a strong intent signal),
  CHAR_SUBSTITUTION 15 (only when a substitution actually altered a cue
  match — ordinary numbers/dates never fire it).

- **Task-platform migration (v1.2)** requires an earning/payment cue, a
  liking/review/rating/task cue, and Telegram/WhatsApp migration in a bounded
  context. Messaging-app use or task discussion alone is not enough.
- **Internship upfront fees (v1.2)** extend the existing job-fee rule to
  internship/intern wording and deposits or registration/onboarding fees.
  These are warning indicators, not proof of fraud; verify the organization
  independently before paying.
- **OTP-return requests (v1.2)** recognize generic verification/login/security
  codes when the message explicitly asks the recipient to disclose them,
  including accidental-number pretexts. A bare OTP mention is informational
  (8 points, low severity); a direct disclosure request is independently
  detected at medium-or-higher. This avoids escalating genuine one-time-code
  notices merely because they contain the word OTP.
- **Courier delivery fees** require a delivery/parcel status problem together
  with a payment, OTP or link instruction; ordinary tracking notices do not
  trigger the rule.
- **Private-image coercion** includes explicit intimate-image threats and
  sextortion/blackmail wording. The rule detects coercive text only; it does
  not assess or reproduce any private material.
- **Cross-signal interaction (v1.1)** adds a tiered bonus when at least two
  independent dimensions are present: sender/authority claim, credential or
  payment request, urgency/pressure, and a scored suspicious embedded URL.
  Two dimensions add 8 points, three add 14, and all four add 20. The URL is
  analyzed as a string and is never fetched. This is a hand-set heuristic,
  not a statistically calibrated interaction model.

### 1.4 Normalization before matching (feature 12)

1. Zero-width/bidi control characters (U+200B–U+200D, U+2060, U+FEFF,
   U+202A–U+202E, U+2066–U+2069) are **stripped**; their positions are
   recorded and reported as `MSG.OBFUSCATION.ZERO_WIDTH` evidence with code
   points (the characters are invisible).
2. **Adjacency-aware leet substitution**: digits (0,1,3,4,5,7) map to letters
   when adjacent to a letter on at least one side ("0TP"→"otp", "n0w"→"now");
   symbols (@,$,!,|) map only when surrounded by letters on both sides
   ("p@ssw0rd"). A blanket map would corrupt "Act fast!" → "Act fasti" and
   ordinary numbers/dates/times (D-025).
3. Whitespace runs collapse to one space.
4. **Evidence always refers to the original text**: an index map translates
   every normalized match span back to original offsets; snippets are
   original-text substrings (regression-tested).
5. Character-splitting runs ("v e r i f y", "v.e.r.i.f.y") are flagged by
   `MSG.OBFUSCATION.SPACING`; cues are **not** decoded from fully split text
   (documented limitation).

### 1.5 Safety-context guard (feature 9 false-positive protection)

A cue match whose ±90-character window contains genuine negated/education
language is treated as a legitimate warning ABOUT scams. The window is
scanned for every marker occurrence (`never`, `will not`, `won't`, `do not`,
`don't`, `not ask`, `never share`, `do not share`, `avoid`, `beware`,
`protect*`, `warn*`, `phishing`, `scam*`, `fraud*`, `criminal*`, `advisory`,
`security tip*`). Weak safety vocabulary only counts in genuine advice
context, so scam copy cannot suppress its own cues:

- `avoid` counts only when it governs a risky action or credential/link
  object ("avoid sharing your password", "avoid password reuse"); threat
  lures such as "to avoid suspension, verify your account" do not count.
- `warn*` counts only when warning people ("warn your friends about scams");
  urgency bait such as "Final warning: verify your account" does not count.
- `protect*` counts only when protecting people, privacy or credentials
  ("protect yourself from phishing"); "Protect your account! Verify your
  password" does not count.
- topic words (`scam*`, `fraud*`, `phishing`, `advisory`, `security tip*`) do
  not count when negated ("this is not a scam") or used as a lure header
  ("Fraud alert: ...", "Security tip: ...").
- question-form markers ("Is this a scam?") are not safety context.

When **all** of a rule's matches are contradicted:

- the finding is **info** severity with **weight 0** (present in the score
  breakdown as 0 — disclosed, never hidden, never scored);
- its evidence is classified **`contradictory_evidence`** (feature 24);
- a `contradictory_indicators` confidence factor (0.85) lowers confidence.

Limitation: the guard covers explicit negation/education language, not every
benign context (first-person "my password expires" still fires - documented in
`tests/data/README.md`). The weak-marker context checks are deterministic
English heuristics (not semantic understanding), limited to the ±90-character
window around a cue.

### 1.6 Message confidence factors (feature 23)

Confidence measures **completeness/strength of checks**, never the
probability that a message is malicious.

| Factor | Value | Meaning |
| --- | --- | --- |
| parse_success | 1.0 | text was analyzed (normalization succeeded) |
| data_completeness | 1.0 | full message was available (no truncation in Phase 2) |
| ambiguity | 0.9 if any finding else 1.0 | findings present → verdict is interpretive |
| contradictory_indicators | 0.85 if any contradicted finding else 1.0 | safety-context guard fired |
| input_obfuscation | 0.9 if any obfuscation finding else 1.0 | text was deliberately obscured |

```
confidence = round( min(factors) * 0.95, 2 )     # never 1.0; 0.95 = demo ceiling
```

Low-confidence results are labeled as such in the UI and never presented as
definitive verdicts.

---

## 2. URL scoring (features 14–19)

### 2.1 Formula

Identical to §1.1 (`min(sum(weights), 100)`), with per-rule checks that
receive one fixed argument tuple `(url, domain, normalized, is_punycode,
scheme)` (D-023). The submitted URL is a string: **no network I/O ever**
(runtime socket booby-trap test; D-009).

### 2.2 Risk level bands

Same as §1.2.

### 2.3 Rule weights (v1.0)

| Rule | Category | Severity | Weight |
| --- | --- | --- | --- |
| URL.STRUCTURE.NON_STANDARD_SCHEME | url_structure | high | 25 |
| URL.STRUCTURE.IP_LITERAL_HOST | url_structure | medium | 15 |
| URL.STRUCTURE.EXCESSIVE_SUBDOMAINS | url_structure | low | 10 |
| URL.STRUCTURE.SUSPICIOUS_TLD | url_structure | low | 10 |
| URL.STRUCTURE.USERINFO_TRICK | url_structure | high | 25 |
| URL.STRUCTURE.LONG_PATH | url_structure | low | 5 |
| URL.STRUCTURE.DECIMAL_IP | url_structure | medium | 15 |
| URL.STRUCTURE.HEX_IP | url_structure | medium | 15 |
| URL.STRUCTURE.PUNYCODE_DOMAIN | url_structure | info | 5 |
| URL.LOOKALIKE.EDIT_DISTANCE_1 | lookalike_domain | high | 30 |
| URL.LOOKALIKE.BRAND_IN_SUBDOMAIN | lookalike_domain | medium | 20 |
| URL.HOMOGRAPH.CONFUSABLE_CHARS | homograph | high | 30 |
| URL.HOMOGRAPH.RTL_OVERRIDE | homograph | high | 35 |
| URL.HOMOGRAPH.ZERO_WIDTH | homograph | high | 25 |
| URL.SHORTENER.KNOWN_SHORTENER | shortener | medium | 15 |

Notes:

- **Lookalike (D-023):** brands are SLDs; comparison is against the
  registrable domain's SLD (edit distance 1 = one insertion/deletion/
  substitution: "paypa1", "g0ogle", "micrsoft"). Legitimate brand domains
  (`google.com`, `google.co.uk`) and brand subdomains (`mail.google.com`)
  are excluded via `sld == brand`. The dead SLD_SWAP rule was removed
  (brands contain no dots; it could never fire).
- **PUNYCODE_DOMAIN is info/5**: IDNs are legitimate; the signal is
  "verify the decoded form", mixed-script confusables are caught separately
  by the homograph rules.
- **RTL_OVERRIDE / ZERO_WIDTH** are high severity: these are rare in
  legitimate domains and strong obfuscation indicators.

### 2.4 URL normalization (feature 14-A3)

Deterministic and documented: scheme lowercased; host lowercased in the
normalized URL (userinfo/port stripped from the extracted domain); IPv6
brackets respected; punycode/IDN detected (`is_punycode`, `domain_punycode`);
path/query/fragment preserved verbatim. **Query parameters are NOT
reordered** (reordering can change semantics for some servers). The original
string is always preserved separately (`url_raw`) and shown as data, never as
a clickable link.

### 2.5 URL confidence factors (feature 19-A2)

| Factor | Value | Meaning |
| --- | --- | --- |
| parse_success | 1.0 | URL parsed as a string |
| data_completeness | 1.0 | full URL analyzed |
| ambiguity | 0.9 if findings else 1.0 | findings present → interpretive |
| reputation_unavailable | 0.8 | **no reputation provider configured** |

```
confidence = round( min(factors) * 0.95, 2 )   # ≤ 0.76 while reputation is unconfigured
```

The reputation cap is **exposed** in the API (`confidence_factors`) and the
UI shows an explicit "reputation data unavailable" state. Scoring is
**unaffected** by the missing reputation data (feature 19-A2): absence caps
confidence, it never changes findings or scores. No fabricated reputation
values are ever produced; `services/reputation.py` returns
`ReputationUnavailable` until an operator configures an approved provider
(D-008). Stale-cache labeling applies once a real provider exists.

---

## 3. Versioning and change control

- `risk_assessments.scoring_version` stores the version used ("1.2" for the current scorer).
- Any weight, threshold, pattern-family or formula change requires:
  1. a DECISIONS.md entry,
  2. an update to this document,
  3. updated fixture labels/expectations where behaviour intentionally
     changes,
  4. regression tests proving the invariant `score == min(sum(breakdown),100)`
     and the level bands.
- "1.0" is the pre-release baseline: no released engine output exists, so
  the D-023/D-025 refinements did not retro-change any published score.
  Seeded demo assessments are static fixture rows, not engine output.

### 3.1 Synthetic evaluation metrics (not scoring rules)

The hand-crafted fixture evaluator reports two distinct concepts:

- **Any-indicator recall:** proportion of suspicious fixtures that produce at
  least one deterministic finding, regardless of whether the accumulated score
  reaches Medium. The regression guard remains >= 0.99.
- **Medium-or-higher recall:** proportion of suspicious fixtures whose
  deterministic risk score is >= 25. This measures escalation, not whether
  the detector found any indicator.
- **Any-indicator FPR:** proportion of legitimate fixtures that produce any
  finding. It is reported as a diagnostic because low-severity caution signals
  can be legitimate in isolation.
- **Medium-or-higher FPR:** proportion of legitimate fixtures scoring >= 25.
  The existing <= 0.10 regression guard applies here.

Ambiguous fixtures are excluded from both binary matrices and reported
separately. Per-category expected-indicator coverage is tested independently.
The evaluation output lists suspicious fixtures below the Medium threshold
with their score and observed categories. These small synthetic counts are
regression evidence only; they are not real-world accuracy estimates.

This reporting distinction does not change runtime scores, rule weights,
thresholds, or the persisted scoring version. In particular, weak URL signals
such as shorteners, IP-literal hosts, suspicious TLDs and deep subdomains are
not raised to Medium solely to make the medium-or-higher recall metric look
better.

## 4. What scoring is NOT

- Not a probability of malice. Confidence is check-completeness (§1.6/§2.5).
- Not statistically validated. The H1 regression corpus (section 5) is a
  developer-written sample for regression guards only — no calibration, no
  accuracy claims.
- Not AI-generated. Explanations may be AI-worded (Phase 3, feature 25) but
  scores, findings and evidence are always deterministic; AI output that
  contradicts them is rejected and falls back.

## 5. Regression corpus (H1, 2026-12-19)

Command: `.venv\Scripts\python.exe -m app.eval.run_corpus`
Corpora: `backend/tests/fixtures/{message,url}_corpus.json` (32 + 32 fictional
samples; benign 14 each incl. traps, suspicious 18 each).

**Regression corpus: fictional samples written by the developers. This is NOT
an accuracy measurement.**

Hard rules: PASS — no crashes; all benign traps stay below High; 0 false
positives. Weights/thresholds remain uncalibrated initial priors (section 4).

### Known false negatives at the High threshold (honest list)

Single-cue suspicious items intentionally stay below High — risk accumulates
with evidence (D-025). They are still flagged as findings at low/medium:

- Messages (12): msg-s02, msg-s07, msg-s08, msg-s09, msg-s10, msg-s11,
  msg-s13, msg-s14, msg-s17 (low); msg-s15, msg-s16, msg-s18 (medium).
- URLs (18): url-s02, url-s05, url-s06, url-s08, url-s09, url-s10, url-s11,
  url-s12, url-s16, url-s17, url-s18 (low); url-s01, url-s03, url-s04,
  url-s07, url-s13, url-s14, url-s15 (medium).

Rules were NOT tuned to force these to High: doing so would weaken the
false-positive guards (traps) that are the corpus's primary purpose. Any
future weight calibration must be a documented, tested decision.

### Known false positives: none observed in this corpus run.

Category expectations are informational; mismatches are printed as warnings
(the engine's rule set does not map 1:1 onto corpus categories, e.g. a
lookalike domain may also trigger structure rules).


## Scoring version 1.3 — conservative message-family coverage

Version 1.3 adds bounded, medium-weight indicators for:
- bank or wallet account closure paired with PAN/KYC language;
- bank security-update messages that ask the recipient to log in to restore access;
- parcel address-verification links paired with a delivery problem;
- tax/government refund messages paired with identity verification through a link;
- telecom account-upgrade messages paired with a suspension or deactivation threat.

These rules are indicators, not proof of sender identity. A single match remains below the medium-risk escalation threshold where the score permits; multiple independent signals may increase the risk level. Legitimate provider notices remain possible, so the UI must continue to recommend checking the official app or a known contact channel. Submitted URLs are never fetched or visited, and Groq does not override deterministic findings.

The development corpus is source-reported and not independently adjudicated. Its observed rates are diagnostic only and must not be presented as real-world precision or recall.
