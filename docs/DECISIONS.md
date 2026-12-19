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
**Status:** accepted · 2026-12-19
**Context:** `slowapi` latest is 0.1.10 (stale, pulls `limits`); FastAPI 0.168
compatibility unverified; requirement is modest (per-route sliding window).
**Decision:** ~60-line in-memory sliding-window middleware in `core/ratelimit.py`,
keyed by (route class, hashed IP), audit-logged denials, `Retry-After` header.
**Consequences:** Per-process only — documented limitation for multi-instance
deployment; trivially unit-testable; no stale dependency risk.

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

### D-007 — NVIDIA integration via httpx, strict schemas, mandatory fallback
**Status:** accepted · 2026-12-19
**Context:** NVIDIA-only provider rule; quota/availability unknown; prompt
injection risk from user content.
**Decision:** Plain-HTTPS `httpx` client (no vendor SDK), operator-supplied
`NVIDIA_MODEL` (never hardcoded/invented), 20 s timeout, ≤2 retries, per-scan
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
