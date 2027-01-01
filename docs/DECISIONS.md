# DECISIONS — CyberCircle 2.0

Architecture Decision Record (ADR) log. Every significant technical choice is
recorded here with context, decision and consequences. Newest entries appended;
superseded decisions are marked, never deleted.

Format: **D-NNN — Title** · Status · Date · Context · Decision · Consequences.

---

### D-001 — Project location
**Status:** accepted · 2026-12-19
**Context:** The session working directory was `C:\Windows\System32` (protected
system folder, not a repo). No existing CyberCircle repository was found on the
machine.
**Decision:** Create the project at `C:\Users\Admin\Documents\cybercircle-2.0`
(user choice), initialize a local Git repository. No commits or pushes without
explicit user authorization.
**Consequences:** Clean slate; no legacy work to preserve; git history starts
with the documentation scaffold.

### D-002 — Modular monolith with documented REST API
**Status:** accepted · 2026-12-19
**Context:** Master spec mandates modular monolith; 39 features across 8 modules.
**Decision:** Single FastAPI app with internal module boundaries
(`core/db/models/schemas/api/services/data`), single Next.js app, REST `/api/v1`.
**Consequences:** Simplest deployment and testing story; module boundaries
enforced by folder conventions and review checklist, not by tooling. Revisit
only if a hard scaling/ isolation need appears (none anticipated for a demo).

### D-003 — SQLite + SQLAlchemy 2.x + Alembic
**Status:** accepted · 2026-12-19
**Context:** Master spec fixes SQLite for local dev; ORM/migrations mandated.
**Decision:** SQLAlchemy 2.1 typed style, Alembic 1.20 migrations, sync driver
for simplicity; `DATABASE_URL`-driven so PostgreSQL is a config change later.
**Consequences:** Single-writer concurrency limitation (documented); async stack
deliberately avoided to reduce moving parts.

### D-004 — Authentication: bcrypt + server-side sessions + CSRF double-submit
**Status:** accepted · 2026-12-19
**Context:** Demo-appropriate auth required; must support RBAC and CSRF
protection; passlib is unmaintained.
**Decision:** bcrypt 5.x directly (work factor 12); random 256-bit session token
in `HttpOnly SameSite=Lax` cookie, only its SHA-256 hash stored server-side;
double-submit CSRF token enforced by middleware; roles
student/parent/teacher/moderator/admin via FastAPI dependencies.
**Consequences:** No JWT statelessness (fine for monolith); sessions table adds
a write per request window (mitigated by sliding `last_seen_at` update throttle).
Production IdP/HTTPS/MFA explicitly out of scope and recorded as limitation.

### D-005 — Custom rate limiter instead of `slowapi`
**Status:** accepted · revised 2026-12-26
**Context:** `slowapi` latest is 0.1.10 (stale, pulls `limits`); the application
needs per-route request limits and progressive login lockout.
**Decision:** Production uses atomic PostgreSQL upserts in `rate_limit_buckets`
for shared fixed-window route counters and durable account+client / client-global
login lockouts, and global-daily / per-user-hourly AI quota reservations. Keys
are SHA-256 hashed before storage. Development and tests retain the in-memory
sliding-window implementation for deterministic isolation.
**Consequences:** Production requires migration `c3d4e5f6a7b8`; if the shared
database control cannot be reached, unsafe requests fail closed with HTTP 503.
The production counter is fixed-window (not sliding-window), and database
availability/connection capacity are now part of the request security path.

### D-006 — Deterministic-first detection and scoring
**Status:** accepted · 2026-12-19
**Context:** Master spec: AI must not invent evidence or own the authoritative
score; findings must be explainable and traceable.
**Decision:** Rule engine (declared rules: predicate + weight + evidence
template + limitations note) produces findings/evidence/score; score formula and
separate confidence function documented and versioned; AI only explains
validated findings.
**Consequences:** Weights need empirical tuning in Phase 2 against the labelled
dataset; every rule change is a documented, testable change.

### D-007 — Groq integration via httpx, strict schemas, mandatory fallback
**Status:** accepted · 2026-12-19
**Context:** Groq-only provider rule; quota/availability unknown; prompt
injection risk from user content.
**Decision:** Plain-HTTPS `httpx` client (no vendor SDK), operator-supplied
`GROQ_MODEL` (never hardcoded/invented), 20 s timeout, ≤2 retries, per-scan
result caching, strict Pydantic response validation with rule-id cross-check,
deterministic template fallback always available; feature works fully with no
API key (`ai_status=unconfigured`).
**Consequences:** Slightly more client code than an SDK; full control over
validation/quota behavior and zero OpenAI-SDK entanglement.

### D-008 — Reputation service optional with explicit unavailable states
**Status:** accepted · 2026-12-19
**Context:** No approved reputation provider is configured yet; spec forbids
assuming services are free/available.
**Decision:** `services/reputation.py` returns a typed result
(`Ok(data) | Unavailable(reason)`); unconfigured/failed ⇒ UI shows "reputation
data unavailable", confidence capped and flagged, scoring unaffected. Provider
selection (with terms/quota check) deferred to Phase 2 with user input.
**Consequences:** Demo never blocks on reputation; honest states instead of
fabricated data.

### D-009 — Never fetch user-submitted URLs (code-level invariant)
**Status:** accepted · 2026-12-19
**Context:** Master spec + safety requirement; phishing URLs are dangerous.
**Decision:** No HTTP client is ever pointed at submitted URLs; enforced by
architecture (only configured hosts allowed outbound), review checklist, and a
test asserting mocked httpx sees no request with a submitted host during
scan/compare/graph flows. Suspicious URLs rendered as non-clickable text.
**Consequences:** Reputation lookups are metadata-only; destination of shortened
links is explicitly reported as unknown.

### D-010 — Synthetic data only for demonstrations
**Status:** accepted · 2026-12-19
**Context:** Students are minors; master spec forbids real student reports.
**Decision:** All demo messages/reports/lessons fictional; dataset PII-pattern
test fails the build on real-looking PII; community submissions use aliases and
redaction before storage.
**Consequences:** Demo realism limited to fictional scenarios (accepted);
redaction pipeline becomes a security-tested component.

### D-011 — TypeScript pinned to ~5.9.3 (not 7.x)
**Status:** accepted · 2026-12-19
**Context:** npm `latest` for typescript is 7.1.2 (native-compiler rewrite);
latest 5.x is 5.9.3. Next.js 16.5 / ESLint 10 / typescript-eslint support for
TS 7 not yet confirmed in this ecosystem snapshot.
**Decision:** Pin `typescript@~5.9.3` for maximum toolchain compatibility;
revisit TS 7 when Next.js and typescript-eslint officially support it.
**Consequences:** No access to TS 7 native-compiler speed (acceptable at this
project size); upgrade path recorded, low risk.

### D-012 — Tailwind CSS v4, CSS-first configuration
**Status:** accepted · 2026-12-19
**Context:** Latest Tailwind is 4.3.5; v4 moves config into CSS (`@theme`) and
uses `@tailwindcss/postcss`.
**Decision:** Use v4 CSS-first setup; design tokens in
`frontend/src/styles/globals.css`; no `tailwind.config.js`.
**Consequences:** Docs/tutorials for v3 config must not be followed blindly;
team/agent must use v4 idioms.

### D-013 — ESLint 10 flat config only
**Status:** accepted · 2026-12-19
**Context:** ESLint 10 dropped eslintrc; Next.js 16 supports flat config.
**Decision:** `eslint.config.mjs` with `eslint-config-next` flat preset + strict
TS rules; custom rules to ban `any`, raw SQL `text(`, and
`dangerouslySetInnerHTML` outside the allowlisted markdown renderer.
**Consequences:** Older eslintrc-based examples are not applicable.

### D-014 — Threat feeds: configured-only, cached, labeled-sample fallback
**Status:** accepted · 2026-12-19
**Context:** Feed terms/quotas unverified; spec forbids fabricated data and
real-time-surveillance claims.
**Decision:** Ingestion only from `THREAT_FEED_URLS` (operator-configured after
terms check); TTL cache (`THREAT_INTEL_CACHE_TTL_MINUTES`); admin-gated manual
refresh; per-source unavailable states; UI demo samples must carry
`source: sample` labels.
**Consequences:** Phase 5 demo may show unavailable states until feeds are
approved — this is by design, not a bug.

### D-015 — Windows toolchain workarounds documented
**Status:** accepted · 2026-12-19
**Context:** This machine's PowerShell execution policy blocks `*.ps1` shims
(`npm.ps1` fails); venv activation scripts are `.ps1`.
**Decision:** All documented commands use `cmd /c npm …` / `npm.cmd` and
`.\.venv\Scripts\python.exe -m …` instead of activation; noted in README and
ARCHITECTURE §12.
**Consequences:** Commands are copy-paste safe on this machine; no policy
changes made (changing system policy would require user approval).

### D-016 — No commits/pushes without authorization; no deployment
**Status:** accepted · 2026-12-19
**Context:** Master instructions 14–15.
**Decision:** Git repo initialized locally only; commits, pushes, deployments,
publishing and account changes all require explicit user review/approval.
**Consequences:** Work accumulates in the working tree until authorized; phase
reports include `git status` summaries so the user can review before authorizing.

### D-017 — Privacy deletion removes the whole account, audit-logged by hashed email
**Status:** accepted · 2026-12-19
**Context:** Feature 38 requires an export and a confirmed delete. A partial data
wipe would leave a loginable account with no scans, which is confusing and weaker
than the user's stated intent ("delete my data").
**Decision:** `POST /privacy/delete {confirm: true}` deletes the user's scans,
lesson progress, quiz attempts, own community reports and sessions, then the user
row (privacy settings cascade). The response includes `account_deleted: true`.
Before deletion the email is hashed; an audit entry `privacy.delete` is written
with `user_id = NULL` and the hash, so the action is traceable without retaining
plaintext identity. The endpoint is CSRF-protected and rate-limited.
**Consequences:** Old credentials fail; the same email can register again as a new
account; exports contain no password/session material. Users see an explicit
"account and data" warning in the UI.

### D-018 — Search scope, expiry filtering and escaped LIKE
**Status:** accepted · 2026-12-19
**Context:** Feature 5 searches lessons, the user's scans and community alerts.
Unescaped `%`/`_` in user input would widen matches; expired alerts should not
appear in results.
**Decision:** `GET /search?q=` requires 2–100 characters after whitespace
normalization, accepts `type=all|lessons|scans|alerts`, searches only published
lessons, the caller's scans and published alerts whose `expires_at` is null or in
the future. Wildcards are escaped (`\`, `%`, `_`) and matched with
`ilike(..., escape="\\")`. Raw community reports are out of scope until Phase 5.
**Consequences:** No SQL-injection surface through the ORM; result sets stay
relevant and permission-safe; community-report search is a documented gap.

### D-019 — Retention cleanup is a manual, documented CLI
**Status:** accepted · 2026-12-19
**Context:** Retention preferences exist in Phase 1, but adding a background
scheduler would expand operational scope (locks, restarts, observability) before
the scan pipeline exists.
**Decision:** `python -m app.db.cleanup` deletes scans older than each user's
`retention_months` (cutoff `now - 30 × months` days). It is idempotent, prints a
count, and is documented as manual in the UI, README and BUILD_STATUS.
**Consequences:** Demo data does not silently disappear; production would replace
this with a scheduled job and a durable audit trail. The limitation is explicit.

### D-020 — Intentional-sign-out flag prevents a redirect race
**Status:** accepted · 2026-12-19
**Context:** The workspace shell redirects unauthenticated visitors to `/login`.
During deliberate logout or account deletion, clearing the user triggered that
guard before the router could navigate to `/login?deleted=1`, producing a plain
`/login` URL (losing the deletion banner) or a hard reload.
**Decision:** `lib/session.ts` holds a module-level intent flag.
`AuthProvider.logout()` and `clearSession()` set it before clearing user state;
the shell consumes it and skips its fallback redirect. A successful sign-in clears
any stale flag.
**Consequences:** Deliberate navigation wins over the guard; direct unauthenticated
visits still redirect. The flag is in-memory only, so it cannot leak across tabs.

### D-021 — Derived loading/view state instead of setState-in-effect
**Status:** accepted · 2026-12-19
**Context:** ESLint 10 with the React Compiler rules
(`react-hooks/set-state-in-effect`) rejects synchronous `setState` in effect
bodies. The first implementation set `status = "loading"` at the top of every
fetch effect.
**Decision:** Pages derive loading/empty/error views from request-keyed state
(e.g. search results are tagged with the query/type they belong to; scan detail
stores the id alongside the result). Retry handlers set loading state in the event
handler before bumping a reload key. `AuthProvider` bootstraps via an async
`.then/.catch` chain with a cancellation flag. The i18n hydration effect is the
only justified exception and carries a documented lint suppression.
**Consequences:** Fewer cascading renders, no stale data flashing after query
changes, and the lint suite passes with zero warnings. New pages should follow the
same pattern.

### D-022 — Phase 1 schema/API deviations from the design of record
**Status:** accepted · 2026-12-19
**Context:** Implementation clarified a few contracts that were underspecified in
Prompt 1.
**Decision:** Keep the design of record in sync rather than silently diverging:
`users.preferred_language`; `url_scans.url_raw` (needed to show the submitted
string without re-fetching); `risk_assessments.scoring_version` and
`confidence_factors`; `community_reports.reporter_user_id`; privacy preferences
stored in `privacy_settings`; registration always assigns `student`;
`/workspace` redirects to `/` with the shell as a route group; scan detail is
`GET /scans/{id}` (owner-only, 404 otherwise); rate limiting applies to unsafe
methods by route class.
**Consequences:** `ARCHITECTURE.md` and the frontend types match reality; future
phases must preserve owner-only access and the "never fetch submitted URLs"
invariant when adding scan creation.

### D-023 — Phase 2B detection-engine defect remediation (pre-release)
**Status:** accepted · 2026-12-20
**Context:** M0 audit of the uncommitted Phase 2A/2B engine found genuine
defects before any release or stored engine-computed scores existed:
(1) URL rule checks were invoked as `rule.check(url, domain, ...)` while most
check signatures expected `(domain, ...)` — structural rules received the raw
URL and could not fire; (2) shared check functions (homograph ×3, lookalike ×2,
hex/decimal IP ×2) returned all evidence for every rule, so every rule of a
shared check fired with misattributed evidence; (3) lookalike brands (SLDs)
were compared against full FQDNs, so `EDIT_DISTANCE_1` could never fire for
real domains ("paypa1.com" vs "paypal" ≥ 4 edits); (4) IPv6 literals lost
their brackets to naive port stripping; (5) three rules declared
`severity="critical"`, which is not in the `Severity` enum
(info|low|medium|high) — persisting such a finding raised `ValueError` (500);
(6) the dead `URL.LOOKALIKE.SLD_SWAP` rule could never fire (brands contain no
dots); (7) whitespace-only message inputs passed Pydantic `min_length=1` and
then raised an unhandled `ValueError` (500).
**Decision:** Fix all seven: every URL check now takes one explicit
argument tuple `(url, domain, normalized, is_punycode, scheme)`; evidence is
tagged with its own rule id and filtered per rule; brands compare against the
registrable-domain SLD (legitimate brand domains/subdomains excluded via
`sld == brand`); port stripping respects IPv6 brackets; finding severity is
capped at "high" (criticality is expressed by `risk_level`, which keeps
"critical"); the dead rule was removed; the service layer maps engine
`ValueError` → `ValidationFailed` (422 envelope with field details).
**Consequences:** No stored scores change (weights/thresholds untouched;
seeded assessments are static rows). The dead-rule removal and severity cap
are recorded here so the rule registry history is complete. Detection tests
in `tests/unit/test_detection_*.py` lock the fixed behaviour in.

### D-024 — English-only product conversion
**Status:** accepted · 2026-12-20 (supersedes bilingual UI plans for Phases 2–5)
**Context:** Master directive §2: the entire product must be English-only —
interface, messages, detection rules, datasets, explanations. Hindi UI
controls, language selection and active translation are to be removed safely;
database columns and historical records must not be destroyed.
**Decision:**
- Frontend: the `hi` dictionary, `LANGUAGES`, language state/`setLanguage`,
  localStorage persistence and the topbar EN/हिं toggle are removed;
  `i18n.tsx` keeps the `en` dictionary as the single source
  (`translate(key, vars)`); the root layout already sets `<html lang="en">`.
  Profile no longer offers language selection; search no longer badges lesson
  language; the message scanner no longer offers a language input.
- Backend: scan/compare inputs accept `language: Literal["en"]` only (422
  otherwise); `PATCH /profile` no longer accepts `preferred_language`
  (ignored, like other extra fields); search restricts lesson results to
  `Language.en`; the learning summary counts the English library; the message
  engine's Hindi cue sets are removed and non-"en" input raises.
- Data: `users.preferred_language`, `message_scans.language` columns, the
  `Language` enum, seeded Hindi lesson rows and any stored scan rows are
  RETAINED (no migration, no data loss). Historical rows are inert: they are
  not surfaced by search/UI, but scan detail still shows the recorded language
  code of an existing scan as data transparency. The Phase 2B Hindi fixture
  dataset was removed with the Hindi rules (it tested removed behaviour).
- Feature 12 is redefined per the directive as **English message-analysis
  robustness**: zero-width/bidi stripping, adjacency-aware digit/symbol
  substitution, whitespace collapsing, character-splitting detection — with
  evidence snippets and offsets always referring to the ORIGINAL text.
**Consequences:** `TranslationKey` is derived from `en`; t() call sites are
typechecked. Vitest count changed 37 → 35 (bilingual parity/fallback tests
removed, English-only tests added). A stored `preferred_language: "hi"` value
has no UI effect. Any future localization would be a new decision.

### D-025 — Per-rule cue patterns, safety-context guard, scoring refinements
**Status:** accepted · 2026-12-20 · scoring remains version "1.0" (pre-release)
**Context:** The Phase 2A engine gave every rule of a category the same
pattern tuple, so one weak cue fired every rule of its category (a single
"password" mention scored 120 → always critical) and ordinary deadlines or
security warnings escalated. The directive (features 8–11) requires ordinary
deadlines not to be flagged without context and strong false-positive
protection for security warnings.
**Decision:**
- Each message rule now owns distinct cue patterns (per-rule firing); scores
  accumulate across rules/categories. `MSG.URGENCY.ACCOUNT_THREAT` weight
  20 → 25 so an account threat alone reaches medium.
- **Safety-context guard (feature 9):** a cue match whose ±90-character window
  contains genuine negation/education language is treated as a legitimate
  warning ABOUT scams: if all of a rule's matches are contradicted, the finding
  is info-severity with weight 0, its evidence is classified
  `contradictory_evidence` (disclosed, never hidden), and a
  `contradictory_indicators` confidence factor (0.85) lowers confidence. The
  risk score is unchanged by design; nothing is silently re-scored. Weak
  markers are validated (2026-12-24 DET-1 fix): `avoid` only counts when it
  governs a risky action/credential object, `warn*`/`protect*` only in
  people/protective advice context, and topic words (`scam*`, `fraud*`,
  `phishing`, `advisory`, `security tip*`) do not count when negated ("not a
  scam") or used as a lure header ("Fraud alert: ..."); every marker in the
  window is checked, not only the first.
- **Feature 12 normalization:** zero-width/bidi characters are stripped
  (recorded as `MSG.OBFUSCATION.ZERO_WIDTH` evidence with code points);
  adjacency-aware leet substitution recovers cues ("0TP" → "otp") and reports
  `MSG.OBFUSCATION.CHAR_SUBSTITUTION` only when a substitution actually
  altered a cue match (ordinary numbers/dates/times stay intact — a blanket
  map broke "Act fast!" into "Act fasti"); whitespace runs collapse;
  character-splitting runs are flagged by `MSG.OBFUSCATION.SPACING` (cues are
  not decoded from fully split text — documented limitation). Evidence
  snippets/offsets always refer to the original text.
- Obfuscation rules use `FindingCategory.other`; weights: ZERO_WIDTH 15,
  SPACING 25, CHAR_SUBSTITUTION 15.
**Consequences:** Single-cue messages score lower than before (a lone
"congratulations" is low, not high) — intentional: risk accumulates with
evidence. The fixture dataset was rewritten accordingly (35 English message
samples incl. security-warning and obfuscation cases; recall ≥ 0.99 and
scored-FPR ≤ 0.10 regression guards). `scoring_version` stays "1.0" because
no released engine output exists yet; `docs/SCORING.md` (M4) documents the
formula, weights and thresholds of record.

## D-026 — AI explanations are cached in a separate column

**Context:** Feature 25 adds an optional Groq-generated plain-language
explanation. Overwriting `explanation_text` would destroy the deterministic
record of authority and make score/findings provenance unauditable.

**Decision:** Add an additive, reversible migration (a1b2c3d4e5f6) creating `risk_assessments.ai_explanation_text` (NULL until an AI explanation succeeds). `explanation_text`, `risk_score`, `risk_level` and `confidence` are never modified by the AI path. `explanation_source`/`ai_status` label the provenance; the UI always labels AI wording as AI-generated.

**Consequences:** The deterministic explanation is always available even when the provider is unconfigured, rate-limited, timed out, or returns invalid output. A per-scan cache avoids repeated provider calls. No destructive migration; historical rows are untouched.

## D-027 — CSP delivered report-only (H3)

**Context:** The app ships a CSP covering its real requirements (self-only resources plus the documented loopback API origins). Next.js App Router and React Flow require 'unsafe-inline' scripts/styles until a nonce middleware exists, so an enforcing policy adds little protection while risking breakage.

**Decision:** Deliver the policy as `Content-Security-Policy-Report-Only` (next.config.ts). Other headers (nosniff, frame DENY, referrer policy, permissions policy) stay enforcing. Flip to enforcing only with a nonce-based policy or after a clean violation report.

**Consequences:** No CSP breakage risk for dev/prod; violations remain observable. Nonce-based CSP is listed as follow-up work.


## D-028 — AI reliability guards: breaker + quota caps mapped to existing ai_status (H2)

**Status:** accepted · 2026-12-19
**Context:** Feature 25's Groq explainer could be retried without bound
against a failing provider and had no quota protection. The maintainer
approved a circuit breaker, daily/per-user caps and jittered backoff.
Renaming the applied `AiStatus` enum (`not_requested|succeeded|failed|
unconfigured|timeout`) would require a migration touching the applied
schema and rewriting verified tests.
**Decision:**
- `backend/app/ai/reliability.py`: `CircuitBreaker` (3 consecutive
  failures open; 60 s cooldown; half-open trial; failure reopens
  immediately) and `RequestCaps` (rolling 24 h global cap + rolling 1 h
  per-user cap; defaults 200/20; env `AI_DAILY_REQUEST_LIMIT` /
  `AI_USER_HOURLY_LIMIT`).
- **Status mapping (enum NOT renamed):** breaker open -> `ai_status=failed`
  with a message naming the breaker; daily/user cap reached ->
  `ai_status=failed` with a quota message. The deterministic explanation
  is returned unchanged in every guard path.
- Backoff: 429 and 5xx are retried with jittered exponential backoff
  (base 0.5 s x 2^attempt x (0.5 + rng)), bounded by
  `GROQ_MAX_RETRIES` (default 2).
- **Limits (never described as durable):** breaker state and cap counters
  are in-process memory. They reset on restart and do NOT work across
  multiple workers/instances. Durable quotas would need a new table +
  migration and are follow-up work.
**Consequences:** A failing provider pauses AI explanations for 60 s
instead of burning retries; quota exhaustion degrades to the deterministic
record; every test resets the singletons (autouse fixture in
tests/conftest.py; test_ai_reliability.py additionally keeps a file-local fixture).

---

## D-029 - Phase 5 community & threat-intelligence backend (features 33-37, 39)

**Status:** accepted - 2026-12-20
**Context:** Phase 5 backend (OpenCode A) implements the Community Threat
Radar and the Live Threat Intelligence Monitor on the Phase 1 schema (tables
`report_clusters`, `community_reports`, `community_alerts`, `threat_items`
already exist in migration `d172a79bf6a0` - NO new migration). Response
shapes follow the frontend contract owned by OpenCode B
(`frontend/src/lib/community-api.ts`).
**Decision:**
- **Contract:** offset pagination `{items, total, page}` (page size 20,
  page <= 1000); `id` field names; alerts carry a server-computed `stale`
  flag; decision body `{action, note}` (no severity input); submission
  category is a closed 6-value list (impersonation, payment_pressure,
  suspicious_links, credential_request, urgency, other - matches B's
  `REPORT_CATEGORIES` and the seed data).
- **Privacy:** community sharing is opt-in (`privacy_settings.community_sharing`,
  default false -> 403 when off); descriptions are redacted before storage
  (the original is never persisted); `content_hash` = SHA-256 of the
  normalized REDACTED text, so identical scams carrying different PII dedupe
  to 409; public shapes never carry submitter linkage or moderation notes.
- **Moderation:** moderator/admin only (403 + `authz.denied` audit on
  denial); a repeated identical decision is idempotent (no duplicate alert;
  the unique `report_id` constraint is the database backstop); conflicting
  decisions are 409; notes are internal and excluded from audit details and
  all public responses; approval creates exactly one alert (30-day validity,
  then labelled stale - never silently current).
- **Alert severity** is derived from the report category (credential_request /
  payment_pressure / impersonation -> high; urgency / suspicious_links ->
  medium; other -> low): a documented heuristic, not a calibrated model.
- **Owner deletion (35-A3):** `DELETE /community/reports/{id}` with
  `{confirm:true}` + CSRF; 404 for non-owners (no existence oracle); deleting
  an approved report cascades to its public alert; cluster size/representative
  are recomputed on owner delete AND on account deletion (cross-phase defect
  fixed in `services/privacy.py`).
- **Threat feeds:** only operator-configured `THREAT_FEED_URLS` are ever
  fetched (never user-submitted URLs); redirects disabled; 10 s timeout; 1 MB
  streaming size cap; <= 200 items per feed; defensive parsing; advisory URLs
  sanitised to http(s). Refresh is moderator/admin-gated, audited and
  throttled (>= 15 min between refreshes; in-process floor + DB `fetched_at`
  floor - in-memory like D-028, never described as durable). State vocabulary
  `live | cached | sample | unavailable`; seeded samples keep
  `source="sample-advisory"` and are never presented as live; with no provider
  configured the API returns honest `no_provider` / `unavailable` states.
  NO external source is connected until its terms/quotas are verified
  (AGENTS.md Module H rules).
- **Rate limiting:** unsafe methods on `/community/**` and `/threats/**` map
  to the community class (10/min) - `middleware._route_class` extended and
  unit-tested.
**Consequences:** B's client works unmodified (tests assert the exact response
key sets). One ADDITIVE endpoint (`DELETE /community/reports/{id}`, required
by 35-A3) is not yet wired into B's client - reported for later integration.
The trends endpoint (39-A5) is NOT built (no trends surface in the frontend
contract) - recorded as not-built. Full backend suite: 533 passed / 0 failed /
0 errors / 0 skipped (JUnit-verified 2026-12-20).

---

## D-030 - Fail-closed content-safety screening for community approve (features 36/37)

**Status:** accepted - 2026-12-20
**Context:** `services/community.py::moderate_report` approved reports with NO
content-safety screening — a fail-open gap: a moderator could approve and
publish unsafe content (hate/harassment, sexual/minor-safety, doxxing
remnants, predatory solicitation) as a verified public alert. Phase 5's
fail-closed principle requires screening to block approval when unavailable or
when content is flagged.
**Decision:**
- **Module:** new deterministic, offline, rule-based screener at
  `app/services/content_safety.py` (no network, no external provider, pure
  standard library). Rules target content that is ITSELF unsafe to publish:
  hate/harassment, sexual/minor-safety, doxxing remnants, predatory
  solicitation. Legitimate synthetic scam *descriptions* (educational reports
  of scams that happened to the submitter) are NOT flagged — the rules look
  for active harmful behavior, not reports describing scams.
- **Fail-closed:** screening runs in `moderate_report` BEFORE any status
  mutation or alert creation, only for `action == "approve"`. If screening
  raises (unavailable/error) → `UpstreamUnavailableError` (503), rollback,
  report stays pending, no alert. If screening flags → `ValidationFailed`
  (422), rollback, report stays pending, no alert.
- **Audit:** each block is audit-logged with `action="moderation.content_safety.blocked"`,
  `outcome="blocked"`, and detail containing only `decision` and
  `reason`/`reasons` — NEVER report content or moderation notes.
- **Typed errors:** 503 for unavailable (`upstream.unavailable`), 422 for
  flagged content (`validation.failed` with `content_flagged` issue +
  `reasons` list). No config kill-switch — disabling screening would be a
  bypass.
- **Tests:** `tests/unit/test_content_safety.py` (24 tests: benign scam text
  allowed, each category flagged, non-string input fails closed); integration
  in `tests/integration/test_community_moderation.py` (5 tests: unavailable→503,
  flagged→422, benign seed report still approves, reject unaffected, audit
  block without content).
**Consequences:** No frontend contract change (screening is server-side;
503/422 use the existing error envelope). Seed pending reports
(student-demo-03/05/06) are benign scam descriptions and pass screening, so
existing approve flows continue to work. Reject path is unaffected (no
screening).


### D-025 — Registration is a pending state until email ownership is verified
**Status:** proposed · 2026-12-25
**Context:** The backend creates unverified accounts and intentionally returns a
pending-verification response without a session. The frontend previously typed
that response as an authenticated session and navigated to the dashboard.
**Decision:** Keep registration and authentication as separate API states.
Registration returns an explicit delivery status; verification alone creates a
session. Resend responses remain generic so they do not disclose whether an
address belongs to a verified or unverified account. SMTP failures and incomplete
configuration are surfaced as unavailable/failed states without exposing
credentials or raw transport errors.
**Consequences:** The registration UI must show pending verification and provide
a resend path. A successful SMTP handoff means provider acceptance, not guaranteed
inbox delivery. This change requires backend/frontend regression tests and a
deployed end-to-end verification before release.

---

## D-031 — Offline public-suffix parsing and embedded-link analysis

**Status:** accepted — 2026-12-26

**Context:** URL registrable-domain extraction used a simplified suffix-length
heuristic, and message scans did not aggregate structural indicators from
embedded links.

**Decision:** Use `tldextract` with `suffix_list_urls=()` so its bundled Public
Suffix List is used without network refresh. Submitted URLs remain strings:
no DNS lookup, HTTP request, redirect following, browser opening or execution.
Message analysis inspects at most ten HTTP(S)/`www.` links and adds URL findings
to deterministic message results. Contact-number detection is informational
only and redacts the number from evidence. AI cannot change scores.

**Consequences:** Add tests for multi-label suffixes, lookalikes, IP login paths,
embedded URLs and privacy-preserving phone-number signals. The curated official
domain map is finite; it is not a reputation or ownership service.

## D-032 — Fail-closed Vercel preview configuration

**Status:** accepted — 2026-12-26

**Context:** Vercel metadata showed production database, signing, SMTP and Groq
variables assigned to preview. The frontend preview API base also had a
production-target fallback.

**Decision:** Preview backend runtime selects dedicated database, signing
secret and CORS origins, and never inherits production SMTP or Groq credentials.
Frontend preview builds require an explicit preview API proxy and reject the
production backend hostname. Missing preview database, secret or CORS settings
fail closed.

**Consequences:** Vercel preview requires `PREVIEW_DATABASE_URL`,
`PREVIEW_SECRET_KEY`, `PREVIEW_CORS_ORIGINS`, and a matching frontend
`NEXT_PUBLIC_API_BASE_URL`. Preview SMTP/Groq integrations are disabled unless
preview-only credentials are configured. This code change does not alter Vercel
settings or provision a preview database.


## D-033 — Zero-cost isolated preview strategy (2026-12-26)

**Decision:** Do not create a Supabase development branch or enable any paid compute for preview. Use a separate free-tier Supabase project for isolated preview data, and keep preview configuration fail-closed until its own database URL, signing secret, and CORS origins are securely configured. Never point preview at production data or reuse production secrets.

**Constraints:** Free-tier projects may pause under inactivity and have quotas; this is a hackathon/demo constraint, not an always-on production guarantee. Do not claim zero-cost indefinitely without checking current provider limits and usage.

**Status:** A separate free-tier preview project is provisioned. Credential handoff to Vercel and live preview validation remain pending.


## D-034 — Enforced nonce-based Content Security Policy

**Status:** implemented in release branch; browser verification pending — 2026-12-27

**Context:** The previous static CSP was report-only and allowed unsafe inline
scripts. That did not provide meaningful script-injection protection.

**Decision:** Generate a fresh cryptographic nonce in the Next.js 16 Proxy for
each HTML request. Send the enforcing Content-Security-Policy header on both
the forwarded request and response so Next.js can attach the nonce to its
rendered scripts. Production script execution is nonce-based with
strict-dynamic and does not allow unsafe-inline. Development alone permits
unsafe-eval for the dev runtime. React Flow style attributes are allowed
separately through style-src-attr; style elements still require the nonce.
The policy denies objects, framing, and untrusted base/form destinations.

**Verification:** Playwright checks that the enforcing header is present,
report-only is absent, inline scripts carry the request nonce, and a reload
receives a different nonce. The full browser suite and production build must
pass before this policy is considered verified. CSP reports/violations must
still be reviewed after a real deployment.

## D-035 - Separate indicator detection from risk escalation metrics

**Status:** accepted - 2027-01-01

**Context:** The synthetic URL fixture set contains single-signal cases such as
known shorteners, IP-literal hosts, suspicious TLDs, hexadecimal IP hosts and
deep subdomains. These correctly produce deterministic findings but their
individual weights are below the product's Medium threshold of 25. Treating
every such case as a detector miss conflated finding generation with risk
escalation and encouraged unsafe weight inflation.

**Decision:** Report **any-indicator recall** separately from
**medium-or-higher recall**. Keep the 0.99 recall guard on any-indicator
detection, and keep the 0.10 false-positive guard on medium-or-higher
escalation. Also report any-indicator FPR as an ungated diagnostic, preserve
per-category coverage assertions, and list every suspicious fixture below the
Medium threshold with its score and observed categories. Do not increase
single-signal URL weights solely to satisfy medium-or-higher recall.

**Consequences:** The evaluator distinguishes whether the engine found an
indicator from whether the evidence justified a Medium risk level. No runtime
scoring weights, threshold, score formula, or persisted scoring version changes
under this decision. Synthetic results remain regression indicators, not
real-world accuracy claims.


## D-036 — Expand task, internship and OTP-return scam detection

**Status:** accepted — 2027-01-01

**Context:** The detector needed explicit coverage for paid task offers that
move users to private messaging platforms, internship offers that demand
refundable deposits or onboarding fees, and requests to return verification
codes allegedly sent by mistake. Broad keyword matching would also flag
legitimate school groups, internship notices and genuine OTP notifications.

**Decision:** Add a bounded multi-cue task-platform rule requiring earning,
task/review and Telegram/WhatsApp signals together. Extend the existing job
upfront-fee rule to internship and intern terminology plus deposit/fee
language. Recognize generic verification/login/security codes and accidental
delivery/return wording, while preserving the existing credential-request
context gate and safety-context contradiction guard. Add ten synthetic
positive and ten benign controls for each family.

**Consequences:** The new task-platform rule uses the existing high-severity
30-point weight and the scoring version advances to 1.2. These are
deterministic indicators, not proof of fraud. Synthetic tests are regression
checks only; they do not establish real-world precision or recall. Submitted
URLs remain string-only and are never fetched or resolved.


## D-037 — Keep bare one-time-code notices below Medium risk

**Status:** accepted — 2027-01-01

**Context:** Exact-head CI exposed false positives where genuine one-time-code
notices and explicit warnings were assigned Medium risk solely because they
mentioned an OTP or verification code. At the same time, direct requests to
share or forward a code must remain detectable.

**Decision:** Treat a bare OTP/one-time-code/PIN mention as an informational
low-severity indicator (8 points). Keep direct disclosure requests in the
separate credential-request rule at Medium-or-higher weight, and explicitly
cover requests to share a code after an accidental-number pretext. Broaden
task-platform matching only to common inflections of earning, payment, liking
and review language while still requiring a messaging-platform cue.

**Consequences:** Scoring version remains 1.2, whose pre-release rules now
include this false-positive correction. Synthetic regression cases verify
both the suspicious request and benign notice paths. No real-world accuracy
claim is implied.


### D-037 — Conservative phishing-family coverage expansion
- **Status:** Accepted
- **Date:** 2027-01-01
- **Decision:** Add narrowly scoped message indicators for bank PAN/KYC account pressure, bank security-restore login requests, courier address-verification links, government refund identity-verification links, and telecom suspension-link pressure. Keep each new rule medium-weight and require combinations of context terms rather than isolated keywords.
- **Rationale:** Development diagnostics exposed coverage gaps in several message families, but the source-reported corpus contains ambiguous and potentially legitimate notifications. Broad keyword matching or lowering global risk thresholds would increase false positives. Add bounded patterns with benign regression controls instead.
- **Guardrails:** Rules are indicators only; verify through official channels; do not fetch submitted URLs; Groq remains explanatory and cannot alter deterministic risk.
