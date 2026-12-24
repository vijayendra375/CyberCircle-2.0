# CyberCircle 2.0

**Spot the warning signs. Understand the risk. Stay safer online.**

An AI-assisted student digital safety intelligence platform. CyberCircle 2.0 helps
students, parents, teachers and school communities recognize suspicious messages and
links, understand the evidence behind a risk assessment, learn cybersecurity
fundamentals, and benefit from responsibly moderated community intelligence.

> **Status: Phases 1–5 delivered; stabilization sprint (H1–H7) verified;
> frontend remediation & hardening pass completed (2026-12-20).**
> Phase 1 (features 1–5, 38): authentication, dashboard, workspace navigation,
> profile, activity timeline, global search, Privacy & Security Centre.
> Phase 2 (features 6–20): deterministic message & URL safety scanners with
> findings, evidence, explainable scores and side-by-side comparison.
> Phase 3 (features 21–26): evidence graph, explainable scoring and
> confidence, evidence classification, optional NVIDIA explanations (strict
> guards; deterministic fallback is always the record of authority) and
> safety recommendations. Sprint 2 (H1–H7): regression corpus, AI
> reliability guards (circuit breaker + quota caps), security hardening,
> adversarial timing tests, dependency/secret audits, backup/restore drill.
> Phase 4 (features 27–32): Cyber Academy — lessons, server-graded adaptive
> quizzes, scenario challenges and scan-to-learning, frontend delivered and
> covered by desktop + mobile E2E. Phase 5 (features 33–37, 39): Community
> Threat Radar, moderation workspace (role-enforced server-side) and Threat
> Intelligence monitor — frontend + backend delivered and covered by E2E
> against the real API. **The product is English-only** (D-024) — Hindi UI
> controls and language selection were removed; historical database rows are
> retained but inert. Feature 40 (Safety Assistant): frontend delivered
> against the confirmed backend contract (`POST /safety-assistant/ask`);
> **live NVIDIA behaviour is NOT VERIFIED** (no API key configured — correct
> per project rules); the UI shows honest unavailable/error states and never
> fabricates an answer (see
> [`docs/BUILD_STATUS.md`](docs/BUILD_STATUS.md) for per-feature status and
> test evidence, and [`docs/SCORING.md`](docs/SCORING.md) for the scoring of
> record).

## What this is (and is not)

- A **defensive, educational** application. It analyzes message and URL *strings*
  locally, explains evidence, and teaches.
- It is **not** an offensive tool, malware, an exploit framework, or a scanner that
  probes websites. Submitted URLs are **never** automatically visited, fetched or
  executed.
- Risk scores come from **deterministic, documented rules**. AI (NVIDIA API, when
  configured) only *explains* validated findings and can never change scores,
  permissions, or trigger external actions.
- All demo data is **synthetic and fictional** (reserved `.example` domains,
  invented people and messages). No real student data is stored or processed.

## Documentation map

| File | Purpose |
| --- | --- |
| [`AGENTS.md`](AGENTS.md) | Project rules, all 39 feature requirements, security/testing standards |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | System design, folder structure, data model, API boundaries, dev commands |
| [`docs/FEATURE_SPECIFICATIONS.md`](docs/FEATURE_SPECIFICATIONS.md) | Acceptance criteria and tests for all 39 features |
| [`docs/SECURITY_STANDARD.md`](docs/SECURITY_STANDARD.md) | Security requirements, AI protections, bug register format |
| [`docs/TESTING_STRATEGY.md`](docs/TESTING_STRATEGY.md) | Test pyramid, synthetic datasets, scenario matrix |
| [`docs/BUILD_STATUS.md`](docs/BUILD_STATUS.md) | Phase-by-phase progress with test evidence (updated as work lands) |
| [`docs/DECISIONS.md`](docs/DECISIONS.md) | Architecture decision records (D-001…D-028) |
| [`docs/SCORING.md`](docs/SCORING.md) | Scoring of record: formulas, weights, thresholds, regression corpus |
| [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) | Honest deployment guide (TESTED vs NOT VERIFIED per step) |
| [`docs/BACKUP_RESTORE.md`](docs/BACKUP_RESTORE.md) | Backup policy and restore-drill record |
| [`docs/ACADEMY.md`](docs/ACADEMY.md) | Academy (Phase 4) honest status — Agent B territory |

## Tech stack (non-negotiable)

- **Frontend:** Next.js 16 (App Router), React 19, TypeScript, Tailwind CSS v4,
  Recharts, React Flow
- **Backend:** Python ≥ 3.12 (developed/tested on 3.15), FastAPI, Pydantic v2,
  SQLAlchemy 2.x, Alembic, SQLite (dev)
- **AI:** NVIDIA API only (optional; deterministic fallback when unavailable)
- **Quality:** Ruff (Python), ESLint (frontend), Pytest, Vitest, Playwright

## Running locally

Prerequisites: Python ≥ 3.12 (3.15 on this machine), Node ≥ 20.9,
Git. **Windows note:** this machine's PowerShell execution policy blocks `*.ps1`
shims, so use `cmd /c npm …` and invoke venv Python as
`.\.venv\Scripts\python.exe -m …` instead of activating.

### 1. Backend

```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
Copy-Item ..\.env.example .env
# Edit .env and set a real SECRET_KEY:
#   py -c "import secrets; print(secrets.token_urlsafe(48))"
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m app.db.seed          # idempotent synthetic demo data
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

API: `http://localhost:8000/api/v1` · OpenAPI docs: `http://localhost:8000/docs`.
Health: `/api/v1/health` (liveness) and `/api/v1/health/deep` (DB ping).

### 2. Frontend

```powershell
cd frontend
cmd /c npm install
cmd /c npm run dev        # http://localhost:3000
```

The frontend expects the API at `http://localhost:8000/api/v1` by default
(`NEXT_PUBLIC_API_BASE_URL` overrides it). The backend allows
`http://localhost:3000` via `CORS_ORIGINS`.

### Demo accounts (synthetic)

| Role | Email | Password |
| --- | --- | --- |
| Student | `student@demo.cybercircle.example` | `DemoStudent!2026` |
| Moderator | `moderator@demo.cybercircle.example` | `DemoModerator!2026` |
| Parent | `parent@demo.cybercircle.example` | `DemoParent!2026` |

The seeded student account has 6 synthetic scans, 7 community reports (2 clusters,
2 verified alerts), lesson progress and quiz attempts. Rebuild the demo data with
`.\.venv\Scripts\python.exe -m app.db.seed --reset`.

## What Phase 2 includes

- **Message scanner** (`/scan/message`) — paste a message (≤10,000 chars,
  English); deterministic rules detect impersonation claims, urgency pressure,
  credential requests, payment pressure and contextual scam framing, with
  obfuscation robustness (zero-width characters, digit/symbol substitution,
  character-splitting). Evidence snippets always quote the ORIGINAL text.
- **URL scanner** (`/scan/url`) — paste a link (≤2,048 chars); structural
  analysis (schemes, IP literals, userinfo tricks, suspicious TLDs, deep
  subdomains, encoded IPs, IDN/punycode), lookalike/typosquatting against a
  local brand list, homographs, and known shorteners. **Submitted URLs are
  never visited, fetched, resolved or expanded** — string analysis only.
- **Comparison** (`/scan/compare`) — side-by-side message/URL comparison with
  shared and differing indicators, per-side scores, findings and evidence.
  Comparisons are never persisted.
- **Explainable scoring** — every scan stores a versioned score breakdown
  (`docs/SCORING.md`) and separate confidence factors; risk and confidence
  are never merged. A safety-context guard turns legitimate security warnings
  ("we will never ask for your OTP") into disclosed contradictory evidence
  instead of false verdicts.
- **Reputation interface** — metadata-only provider contract with an honest
  "unavailable" state and a confidence cap until an approved provider is
  configured (none is; no fabricated data).
- **Evaluation harness** — `python -m app.evaluation` reports totals, expected
  vs observed labels, confusion matrix, precision/recall/FPR and regression
  guards over the SYNTHETIC fixture datasets (regression indicators only —
  never real-world accuracy claims).

## What Phase 3 includes

- **Evidence graph** (`GET /scans/{id}/graph`) — deterministic React Flow
  graph built strictly from stored scan data (scan → assessment → findings →
  evidence → recommendations), with limitation nodes derived only from
  persisted facts and an always-present accessible list fallback.
- **Explainable scoring & confidence** — documented formula, weights and
  bands (`docs/SCORING.md`); risk and confidence stored and rendered
  separately; confidence factors explained in plain language.
- **Evidence classification** — every finding carries its evidence class
  (`direct_observation` / `heuristic_indicator` / `contradictory_evidence`)
  and limitations notes.
- **AI explanation (optional, NVIDIA-only)** — `POST /scans/{id}/explain`
  explains already-detected findings with a redacted context (raw user
  content is never sent), strict schema validation and a cited-rule-id
  cross-check; the AI can never change scores, findings or permissions.
  Privacy toggle off → no call. Circuit breaker + daily/per-user quota caps +
  jittered backoff protect the quota (all in-memory; D-028). Failures fall
  back to the deterministic explanation, which is always the record of
  authority. **Live provider behaviour is NOT VERIFIED** (no key configured;
  no real calls made — correct per project rules).
- **Safety recommendations** — deterministic category→advice mapping with
  dedup and a contradiction note; never instructs visiting suspicious
  content.

## What Phase 4 includes (Cyber Academy)

- **Lessons** (`/academy`) — English-only library grouped by module with the
  learner's progress; content renders as plain-text blocks, never HTML.
- **Adaptive practice quiz** (`/academy/quiz`) — questions selected
  deterministically (recent-scan topics first, weak topics prioritised);
  answers are graded **server-side**; the explanation is revealed only after
  submitting; feedback is announced via an aria-live region.
- **Scenario challenges** (`/academy/scenarios`) — learners mark warning-sign
  phrases in a fictional scenario; the **server** runs the deterministic
  detection engine and reports caught/missed/unfounded flags. Marked phrases
  are sent once for checking and never stored.
- **Scan-to-learning** — each scan result links to Academy lessons matched to
  its finding categories via a deterministic mapping.

## What Phase 5 includes (Community, Moderation, Threats)

- **Community Threat Radar** (`/community`) — report a suspicious message
  (opt-in community sharing, PII redacted server-side, alias-based); your own
  submissions with honest pending/verified/rejected statuses; owner-only
  deletion; public feed shows **verified alerts only**.
- **Moderation workspace** (`/moderation`, moderator/admin) — pending queue
  with redacted content only; approve/reject with confirmation and optional
  audit note; decisions are idempotent and audited; **the API enforces the
  role on every endpoint** (the UI gate is a convenience, not authorization).
- **Threat intelligence monitor** (`/threats`) — published advisories with
  true source state (live/cached/synthetic/unavailable), freshness,
  confidence and limitations; wording discipline ("published report", never
  "observed attack"); manual refresh is role-gated, throttled and reports
  honest outcomes (only `ok` is success).
- **Frontend hardening pass (2026-12-20)** — stale "Soon" navigation badges
  removed (CC-004), Community alerts empty-state copy corrected (CC-005),
  ref-based double-submit guards, request abort/stale-response guards,
  accessible modal/drawer focus management, external-URL scheme validation,
  sanitized error envelopes, a 320 px dashboard overflow fix, and 131 Vitest
  tests + 22 Playwright E2E tests (desktop + mobile) against the real backend.

## What Feature 40 includes (Safety Assistant)

- **`/assistant`** — a user-initiated educational Q&A surface for everyday
  digital-safety questions (suspicious messages, links, account security,
  privacy, cyberbullying, safe reporting, general). Nav entry under "Learn".
- **Backend-only AI boundary** — the page calls `POST /api/v1/safety-assistant/ask`
  (session cookie + CSRF) and never talks to an AI provider directly; no
  provider credentials or `NEXT_PUBLIC_` AI variables exist in the frontend.
- **Honest states only** — `ok` renders as "AI-assisted guidance";
  `unavailable`/`error` show the backend's message and label any returned
  deterministic guidance as CyberCircle-written (not AI-generated); unknown
  statuses and malformed responses are errors, never fake successes.
- **Privacy by default** — a visible explanation of how questions are handled,
  input limited to 1,000 characters, conversations held only in page state
  (never persisted; cleared on leave/reload), and an explicit note that the
  assistant cannot see accounts/messages and never contacts anyone on your
  behalf.
- **Live AI NOT VERIFIED** — no NVIDIA key is configured in this repository,
  so no real provider call has ever been made from this deployment; the E2E
  suite verifies the honest unavailable path against the real backend.

## Sprint 2 hardening (H1–H7)

- Regression corpus runner (`python -m app.eval.run_corpus`): 32+32
  fictional samples incl. benign traps; hard rules (no crashes, traps below
  High) PASS with 0 false positives; known false negatives documented, rules
  deliberately not tuned to force them.
- Security hardening: `X-Forwarded-For` only behind `TRUSTED_PROXY`,
  rate-limiter key pruning, request-ID validation, production `SECRET_KEY`
  guard, production seeding refusal, account deletion requires the current
  password, demo credentials gated on `NEXT_PUBLIC_DEMO_MODE`, expired-session
  purge on login + maintenance CLI, report-only CSP (D-027).
- Adversarial timing tests: 10,000-char hostile inputs stay under 250 ms.
- Audits: pip-audit clean, npm audit 0 vulnerabilities, secret-pattern scan
  clean (all re-run 2026-12-19); backup/restore drill recorded
  (`docs/BACKUP_RESTORE.md`).

## What Phase 1 includes

- **Auth** — register/login/logout, server-side sessions (`HttpOnly` cookie),
  CSRF double-submit header, rate limiting, role-based access control.
- **Dashboard** (`/`) — 7/30-day scan counts, average risk, recent scans, active
  alerts, weekly activity and risk-mix charts, learning progress.
- **Workspace shell** — persistent sidebar/topbar, mobile drawer, active-route
  highlighting, keyboard/skip-link support (English-only since D-024).
- **Profile** (`/profile`) — display name editing with server-side validation,
  learning summary, account and privacy overview (preferred-language editing
  removed by D-024; the historical column is retained but inert).
- **Activity timeline** (`/activity`) — cursor-paginated scan history, load-more,
  empty/error states, links to scan results.
- **Global search** (`/search`) — debounced, typed results across lessons, the
  user's scans and published alerts; safe LIKE escaping.
- **Scan result** (`/scan/[id]`) — owner-only detail view with risk assessment,
  findings and evidence, "Why this score" breakdown, confidence factors,
  evidence graph, recommendations and the (optional) AI explanation card.
  Scans are user-created via the Phase 2 engines; seeded scans remain
  illustrative fixtures.
- **Privacy & Security Centre** (`/privacy`) — AI-explanation and community-sharing
  toggles, retention months, JSON data export, and full account + data deletion
  with confirmation. Deletion removes scans, lesson progress, quiz attempts, the
  user's reports and sessions, then the account row; it is audit-logged with a
  hashed email (no plaintext identity).
- **Retention cleanup** — manual CLI: `.\.venv\Scripts\python.exe -m app.db.cleanup`
  deletes scans older than each user's `retention_months` (no background scheduler
  in this demonstration).

## Tests and quality checks

```powershell
# Backend (from backend/)
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m app.evaluation   # synthetic detection evaluation report

# Frontend (from frontend/)
cmd /c npm run typecheck
cmd /c npm run lint
cmd /c npm run test
cmd /c npm run build
cmd /c npx playwright install chromium   # first time only
cmd /c npm run e2e
```

Playwright starts the backend and frontend automatically (see
`frontend/playwright.config.ts`) and runs the smoke suite against the seeded demo
database. The suite authenticates once via a `setup` project (Playwright
`storageState`, saved to gitignored `frontend/e2e/.auth/`) so it stays within
the backend auth rate limit (10 login POSTs/minute).

## Known limitations (honest register)

- **AI explanations are optional and UNVERIFIED live.** The NVIDIA explainer
  is implemented behind strict guards (schema validation, redacted context,
  privacy toggle, circuit breaker, quota caps, jittered backoff) and is
  covered by mocked tests only — no API key is configured in this repository,
  so no real provider call has ever been made. The deterministic explanation
  is always the record of authority; AI guard state is in-memory (D-028).
- **Fixture metrics are regression indicators, not accuracy claims.** The
  synthetic dataset (35 messages + 20 URLs) is small and hand-crafted;
  recall/FPR numbers measure rule-engine regressions, never real-world
  performance. No statistically validated accuracy exists.
- **Bare credential nouns fire by design** — any mention of "password"/"OTP"
  triggers the credential rules; the safety-context guard covers
  warning-style negations, not every benign context.
- **Character-splitting is detected, not decoded**; substitution recovery is
  heuristic (exotic encodings out of scope). The lookalike brand list is
  local and finite (28 educational brands).
- **Reputation lookup is not live.** No approved provider is configured; the
  interface, honest unavailable state and confidence cap are shipped, and a
  stub is never presented as a live lookup.
- **Academy content gap (live demo database):** the running demo database
  still carries the original small seed (7 English lessons + 6 quiz questions)
  until a maintainer-approved reseed. The Academy frontend, adaptive quizzes
  and scenario challenges are implemented and E2E-tested (see
  [`docs/ACADEMY.md`](docs/ACADEMY.md)).
- **Feature 40 (Safety Assistant): live AI behaviour NOT VERIFIED.** The
  frontend and backend were integration-tested together (Step 2) against a
  fresh synthetic database and a local mock provider boundary — no real
  NVIDIA key is configured, so no real provider call has ever been made;
  the deterministic fallback guidance is the exercised answer path. Several
  backend integration defects found in Step 2 were fixed in backend
  ownership (router status contract, provider client, length cap) — see
  [`docs/BUILD_STATUS.md`](docs/BUILD_STATUS.md). One documented
  non-blocking finding remains: the provider-boundary redaction covers
  URLs/emails/credential cues but not bare domains mentioned in prose. The
  UI labels every state honestly and never fabricates an AI answer.
- **Community Radar, Moderation and Threat Intelligence are implemented and
  E2E-tested against the real backend** (Phase 5). Moderation role enforcement
  is server-side (a student session receives 403 from every moderation
  endpoint — verified in the E2E suite). Threat feeds run in clearly-labelled
  synthetic/sample mode; no live feed provider is configured.
- **The product is English-only** (D-024). Historical Hindi rows
  (`preferred_language`, seeded Hindi lessons) are retained in the database
  but inert — not surfaced by search or UI.
- **Retention cleanup is a manual CLI**, not a scheduler.
- **Rate limiting is in-memory and single-process**; it resets on restart and
  does not coordinate across workers. Adequate for the demo, documented for
  production.
- **NVIDIA, reputation and threat feeds are not active.** No API keys are
  configured; deterministic fallbacks are the demo path. No model ID is
  invented.
- **SQLite single-writer** database; PostgreSQL migration is a documented
  future step via `DATABASE_URL`.
- **Phase 1 is committed** (latest: `cb98ed5`, branch `phase-1-integration`);
  the Phase 2/3/4/5 and frontend-hardening working-tree changes are
  uncommitted and await the maintainer's explicit approval before any commit,
  push or deployment.
