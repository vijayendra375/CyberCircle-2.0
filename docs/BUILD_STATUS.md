# BUILD STATUS — current release checkpoint (2027-01-01)

**Main commit:** `96408f74a4b733beb860e27c92fdda99abe67f28` — PR #10 merged.
**Exact-head CI:** [Run #53172000357](https://github.com/vijayendra375/CyberCircle-2.0/actions/runs/53172000357) — all four jobs passed.
**Production deployment:** frontend and backend built from the same commit. Frontend routes returned HTTP 200; backend deep health returned HTTP 200 with database `ok`.
**Production database:** Alembic revision `f5a6b7c8d9e0`.
**Release posture:** deployed and operationally health-checked; independent detection/security assurance is still incomplete.

## Verified CI and deployment evidence
- Backend: 1,016 passed, 1 skipped; PostgreSQL migration test passed; Ruff passed; pip-audit reported no known vulnerabilities.
- Frontend: 166 tests passed; ESLint, TypeScript and production build passed.
- Playwright: 12/12 browser smoke tests passed.
- Gitleaks: passed.
- Frontend production root, demo, message-scan and URL-scan paths returned HTTP 200 in deployment fetch checks.
- Backend production `/api/v1/health/deep`: HTTP 200, database `ok`, commit SHA matches `main`.

## Open assurance and remediation items
1. **Detection quality:** no independent adjudicated holdout dataset; real-world precision/recall/FPR/FNR and 90%+ accuracy are unproven.
2. **Security assurance:** no independent penetration test or external certification.
3. **Recovery:** disposable CI backup/restore passed; production backup and isolated restore drill is not yet evidenced.
4. **Live journey:** fresh independent signup → email verification → login → scan → logout test against this exact deployment is outstanding. The user has reported Gmail SMTP and verification/reset working, but that is not a new independent end-to-end test.
5. **Dependencies:** frontend npm audit reports two moderate transitive minimatch advisories. CI's high-severity threshold passes, but the moderate advisories remain. ESLint 10 also produces peer-range warnings from installed plugins that declare support through ESLint 9.
6. **Operations:** no independently verified alert-delivery exercise or load/capacity test for the stated 100–150-user target.

Do not inflate category scores. A 90+ result requires category-specific rubrics and independent evidence; passing CI is not a substitute for detector accuracy or penetration testing.

---


# BUILD STATUS — CyberCircle 2.0

## Release hardening checkpoint — 2026-12-26

**Branch:** `gate1/release-hardening-2026-12-26`
**Commit:** `5e03f41fcd6caa4377c92e95859946fc4cc3f7a5`
**PR:** [#8](https://github.com/vijayendra375/CyberCircle-2.0/pull/8), open/draft/unmerged.

### Verified on this commit
- GitHub Actions run `51963853766`: frontend and backend jobs **PASS**.
- Frontend: 158 tests / 20 files; ESLint, TypeScript and Next.js production build passed.
- Backend: 766 pytest tests passed (11 warnings); Ruff passed.
- Academy whole-message evidence-selection regression fixed; full backend CI passed afterward.

### Deployment verification — BLOCKED
- Vercel frontend preview failed at `next.config.ts`: its preview API base resolves to the production backend. The guard correctly rejects this unsafe configuration; do not bypass it.
- Vercel backend preview build reached `READY`, but `/api/v1/health` returned HTTP 500 `FUNCTION_INVOCATION_FAILED`. Root cause is not established; build success is not runtime success.
- A separately provisioned preview database, preview-only signing secret and preview CORS origins are not yet verified.
- Live signup → inbox verification → login → scan → logout has not been verified against a healthy isolated preview. SMTP delivery and backup restoration remain unverified.

### Remaining production blockers
1. Provision isolated preview PostgreSQL and preview-only credentials; configure the matching frontend preview API URL.
2. Diagnose the backend preview runtime 500 and pass health/deep-health checks.
3. Run synthetic-account auth and scan E2E, including actual inbox verification; confirm preview data cannot appear in production.
4. Replace process-local rate-limit and login-lockout state with shared durable controls before multi-instance/serverless production.
5. Review CSP report-only findings before considering enforcement.
6. Complete backup restore drill, held-out detector benchmark and operational review.

**Release decision:** CI is green, but this is **not production-ready**. PR #8 remains draft/unmerged; no production deployment or production database change was performed.

---

Last updated: 2026-12-25 — UAT-discovered detector regression investigation.
The message safety-context guard previously treated any nearby generic negation
(e.g. "Do not contact customer support") as a protective warning and could
zero-weight unrelated phishing cues. A branch patch now requires generic
negation to govern a credential-disclosure action, with a regression test for
the observed phishing message. **Patch committed but automated tests have NOT
yet been run; do not mark this defect fixed or deploy until the backend suite,
detection evaluation and preview smoke test pass.**


Honest, up-to-date record of progress. Updated whenever work lands or
requirements change. **No feature is marked complete without test evidence**
(AGENTS.md §11).

Last updated: 2026-12-25 (auth/email verification patch prepared on branch
fix/auth-verification-smtp: frontend registration no longer applies a session to
a pending account; explicit verification/resend UI added; backend delivery status
made truthful; SMTP network errors and incomplete settings handled; regression
tests added but NOT YET RUN. This branch is not deployed. Production SMTP values
have not been independently verified.

Previous: 2026-12-24 (backend security & reliability hardening: AUTH-1/AUTH-2
fixed — concurrent duplicate registration now returns generic 422 without a
traceback, canonical NFKC email normalization blocks fullwidth duplicate
accounts; final pass fixed DET-1 safety-context false negatives, CC-002 dummy
hash timing, AUTH-3 >72-byte password 500; full backend suite 693 passed, Ruff
check/format clean on touched files; stale bare-domain privacy note corrected).

Previous: 2026-12-20 (frontend
remediation & hardening pass, Agent B: CC-004/CC-005 fixed, Phase 4/5 frontend
status synchronised with live E2E evidence, Feature 40 frontend delivered
against the confirmed backend contract — live AI NOT VERIFIED, no key
configured; axe-core accessibility scanning added). Previous: 2026-12-19
(Agent A core-engineering verification: H1–H7 re-verified against live runs;
status docs synchronised; documentation encoding defects repaired).

---

## Phase overview

| Phase | Scope | Status |
| --- | --- | --- |
| Prompt 1 | Architecture, AGENTS.md, six docs, dependency verification | ✅ **Complete** |
| Phase 1 (Prompt 2) | Features 1–5, 38 — foundation platform | ✅ **Delivered** (per-feature partials below) |
| Phase 2 (Prompt 3) | Features 6–20 — message & URL intelligence | ✅ **Delivered** (M0–M3; feature 19 partial by design) |
| Phase 3 (Prompt 4) | Features 21–26 — evidence & explainable AI | ✅ **Delivered** (M4–M5; feature 25 PARTIAL — core verified mocked, LIVE provider NOT VERIFIED) |
| Sprint 2 Part 1 | Stabilization & hardening H1–H7 (corpus, AI reliability, security, adversarial timing, audits, backup drill, truthfulness) | ✅ **Delivered** (re-verified 2026-12-19 by Agent A — see below) |
| Phase 4 (Prompt 5) | Features 27–32 — Cyber Academy | ✅ **Delivered** (backend core + 21 Phase-4 integration tests; frontend lessons/quiz/scenario pages, adaptive quizzes, scenario challenges and scan-to-learning panel delivered by Agent B; full journey covered by desktop + mobile Playwright E2E against the real backend. Live demo DB still carries the original seed — 7 English lessons + 6 questions — until a maintainer-approved reseed). See [`docs/ACADEMY.md`](ACADEMY.md) (Agent B's record) |
| Sprint 2 Part 2 | Academy completion (Agent B) | ✅ **Delivered** (see Phase 4 row; frontend E2E evidence below) |
| Phase 5 (Prompt 6) | Features 33–37, 39 — community & live intel | ✅ **Delivered** (backend routers + services for community reports, alerts, moderation and threat items; frontend Community Radar, role-gated Moderation workspace and Threat Intelligence monitor; 22 Playwright E2E tests pass against the real backend on desktop + mobile, including submit → duplicate 409 → approve → alert → delete lifecycle and honest refresh outcomes) |
| Prompt 7 | Integration & end-to-end testing | 🟡 Partial — the Playwright suite (22 tests, desktop + mobile, real backend, storageState auth) is delivered and green; the wider integration phase (deployment gates, independent pen test) remains open |
| Prompt 8 | Security & reliability audit | ⬜ Not started (no independent pen test; internal hardening recorded in SECURITY_STANDARD §10–§12) |
| Prompt 9 | First reviewable release | ⬜ Not started |

**Directive change (2026-12-20):** the product is now **ENGLISH-ONLY**
(D-024) — Hindi UI controls, language selection and active translation were
removed; database columns/historical records retained. Feature 12 is
redefined as English message-analysis robustness (obfuscation handling).

## Feature status (39 features + Feature 40)

| Module | Features | Status |
| --- | --- | --- |
| A — Dashboard/UX | 1 Smart Dashboard | ✅ complete |
| A — Dashboard/UX | 2 Unified Workspace | ✅ complete — shell/nav/role-gated links done; moderation API enforcement shipped with Phase 5 (server enforces the role on every moderation endpoint; E2E verifies a student session is denied) |
| A — Dashboard/UX | 3 Personal Safety Profile | 🟡 partial — profile editing + learning done (English library); privacy controls live on the Privacy Centre page; language editing removed by D-024 |
| A — Dashboard/UX | 4 Activity Timeline | ✅ complete |
| A — Dashboard/UX | 5 Global Search | ✅ complete — lessons (English only), own scans and published (verified) alerts are searchable; private pending reports remain owner-only by design and are never surfaced in search |
| B — Message intelligence | 6 Message Safety Scanner | ✅ complete |
| B — Message intelligence | 7 Impersonation Detection | ✅ complete |
| B — Message intelligence | 8 Urgency Detection | ✅ complete |
| B — Message intelligence | 9 Credential Request Detection | ✅ complete |
| B — Message intelligence | 10 Payment Pressure Detection | ✅ complete |
| B — Message intelligence | 11 Contextual Message Analysis | ✅ complete |
| B — Message intelligence | 12 English Analysis Robustness (redefined, D-024) | ✅ complete — zero-width, substitution, spacing; original-span evidence |
| B — Message intelligence | 13 Message Comparison | ✅ complete |
| C — URL intelligence | 14 URL Risk Analyzer | ✅ complete |
| C — URL intelligence | 15 Domain Structure Analysis | ✅ complete |
| C — URL intelligence | 16 Lookalike Domain Detection | ✅ complete — local curated brand list; SLD comparison (D-023) |
| C — URL intelligence | 17 Unicode and Homograph Detection | ✅ complete |
| C — URL intelligence | 18 URL Shortener Detection | ✅ complete — destination explicitly unknown; never expanded |
| C — URL intelligence | 19 Reputation Intelligence | 🟡 partial by design — provider interface + honest unavailable state + confidence cap shipped (D-008); **no live provider configured** (terms/quota verification pending operator input) |
| C — URL intelligence | 20 URL Comparison | ✅ complete |
| D — Evidence/explainability | 21 Evidence Graph, 22 Explainable Scoring, 23 Confidence, 24 Evidence Classification, 26 Recommendations | ✅ complete (M4: graph service + React Flow UI + a11y list fallback + limitation nodes; deterministic recommendations; SCORING.md of record; tested) |
| D — Evidence/explainability | 25 Risk Explanation Generator (AI) | 🟡 partial — deterministic explanation is the record of authority; optional Groq explainer shipped behind strict schema, redacted context, privacy toggle, per-scan cache, circuit breaker + quota caps (D-028) and jittered backoff; 29 mocked client tests + 11 endpoint contract tests pass; **LIVE provider VERIFIED** — real Groq request returned `http=200` (latency 950 ms); Safety Assistant end-to-end returned `status=ok` (~830 ms total). Deterministic fallback remains the record of authority when the provider is unavailable; `AiStatus` enum intentionally NOT renamed (D-028) |
| E — Cyber Academy | 27–32 | ✅ complete — backend API core (GET/POST /academy/lessons, /academy/quiz, /academy/quiz/answer, /academy/progress, GET /scans/{id}/learn; English-only; correct_option never leaks; server-side grading; owner-scoped) plus adaptive topic ranking (29), scenario challenges (32) and the frontend Academy pages (lessons, quiz, scenarios, scan-to-learning panel). Full journey E2E-tested on desktop + mobile against the real backend. Remaining gap: live demo DB seed size (see Known limitations #13) |
| F — Community radar | 33–37 | ✅ complete (Phase 5) — report submission with server-side PII redaction and opt-in community sharing, duplicate detection (409), owner-only deletion (404 for non-owners), verified-alerts-only public feed, role-enforced moderation workspace with audited decisions. E2E-tested against the real backend (lifecycle: submit → duplicate → pending → approve → alert → delete) |
| G — Privacy centre | 38 Privacy & Security Centre | 🟡 partial — see Phase 1 notes; the AI-explanation toggle is honored by the explain endpoint (privacy off → `not_requested`, no provider call — tested); retention cleanup is a manual CLI (plus opportunistic expired-session purge on login, H3) |
| H — Threat intelligence | 39 | ✅ complete (Phase 5) — published-advisory feed with true source state (live/cached/synthetic/unavailable), freshness, confidence and limitations; role-gated throttled manual refresh with honest outcomes (only `ok` is success). Runs in clearly-labelled synthetic/sample mode; no live feed provider is configured. E2E-tested |
| I — Safety Assistant | 40 Safety Assistant | ✅ frontend delivered (2026-12-20) — see the Feature 40 note below the table. Live Groq behaviour VERIFIED — real provider request `http=200` (latency 950 ms); end-to-end Safety Assistant `status=ok` (~830 ms total, question→answer). Deterministic fallback honoured when provider unavailable. |

**Feature 40 (Safety Assistant) — ✅ frontend delivered 2026-12-20 (live AI
VERIFIED).** Backend contract confirmed from source (read-only):
`POST /api/v1/safety-assistant/ask` (`backend/app/api/v1/safety_assistant.py`),
request `{question: 1–1000 chars, topic?: ≤60 chars}` and response
`{answer, topic, status: ok|unavailable|error, message}`
(`backend/app/services/safety_assistant/schemas.py`); recognised topics in
`topics.py`; session auth + CSRF enforced by the existing middleware. The
frontend page (`/assistant`, nav "Safety Assistant" under Learn) integrates
against that contract using the established cookie/CSRF client patterns; it
never calls a provider directly and never fabricates an answer. Honest states:
`ok` → "AI-assisted guidance"; `unavailable`/`error` → the backend message is
shown and any returned deterministic guidance is explicitly labelled as
CyberCircle-written (not AI-generated); unknown status/malformed body → error
state. **Live Groq behaviour VERIFIED** — real provider request returned
`http=200` (latency 950 ms); end-to-end Safety Assistant returned `status=ok`
(~830 ms total). Credentials live only server-side in `backend/.env` (never in
the frontend; no `NEXT_PUBLIC_` AI variables or provider credentials in the
browser). When the provider is unavailable, the deterministic guidance path is
exercised by the E2E suite against the real backend.

**Integration defects found and resolved during Step-2 combined testing
(2026-12-20):**

1. *Attribute defect (fixed by backend engineering before Step 2):* the
   router read `settings.ai_daily_limit`; config defines
   `ai_daily_request_limit`. Corrected upstream; regression test
   `test_safety_assistant_no_attribute_error_for_daily_limit` added there.
2. *Router contract defect (fixed in Step 2, backend ownership):* the router
   mapped `unavailable`/`error` to HTTP 503 error envelopes and discarded
   `answer`/`topic`, breaking the agreed contract (single 200
   `{answer, topic, status, message}` shape) and throwing away the
   deterministic guidance exactly when students need it. Restored: every
   service status returns the documented 200 shape.
3. *Provider-path defect (fixed in Step 2, backend ownership):* the service
   passed its redacted dict context to the feature-25 `GroqExplainer`,
   which is typed for scan-findings contexts (`model_dump_json`, rule-id
   cross-check) — with a provider configured, every request crashed with
   AttributeError (HTTP 500), making the `ok` path unreachable. Added
   `app/services/ai/assistant.py` (`AssistantExplainer` +
   `AssistantAnswerPayload`): same strict client pattern (timeout, bounded
   jittered retries, strict validation, typed outcomes), Q&A prompt and
   `{"answer": string}` contract. Feature-25 client untouched.
4. *Length-cap inconsistency (fixed in Step 2, backend ownership):* the
   service rejected schema-valid 501–1000-char questions using the
   provider-context cap (500) with a misleading message. The schema enforces
   1–1000; the context builder truncates to 500 internally. Removed the
   redundant service-level rejection.

Regression coverage: `tests/integration/test_safety_assistant_contract.py`
(HTTP contract, auth/CSRF, validation, privacy boundary, quota, isolation),
`tests/unit/test_ai_assistant_explainer.py` (client contract via
`httpx.MockTransport`), updated service tests. **Earlier bare-domain finding
superseded (2026-12-24):** current redaction in
`app/services/safety_assistant/utils.py` strips scheme URLs, emails, phone
numbers, password/OTP cues and bare domains (including subdomains) before the
provider context is built; regression coverage is in
`tests/unit/test_privacy_boundary.py` and `tests/unit/test_safety_assistant.py`
(`test_build_redacted_context_strips_bare_domains`,
`test_build_redacted_context_strips_bare_domain_with_subdomain`). Residual
limitation: redaction is pattern-based, so arbitrary names or other personal
data typed into free-form prose are minimised/truncated but not enumerated;
frontend guidance still warns users not to include links/personal data. Live
provider behaviour remains NOT VERIFIED (no key configured).

### Phase 1 partials (status as of 2026-12-20)

- **Feature 2:** moderation API enforcement shipped with Phase 5 (server-side
  role check on every moderation endpoint; E2E-verified).
- **Feature 3:** privacy preferences edited on the Privacy Centre page;
  D-024 removed language editing (historical column retained).
- **Feature 5:** published (verified) alerts are searchable; private pending
  reports remain owner-only by design; search is English-lessons-only since
  D-024.
- **Feature 38:** AI-explanation toggle behavioral effect awaits feature 25;
  retention cleanup is a manual CLI.

## Phase 2 deliverables (2026-12-20, milestones M0–M3)

### M0 — audit + genuine-defect remediation (D-023)

URL check wiring (fixed argument tuple), evidence attribution per rule, SLD
lookalike comparison, IPv6 bracket-aware port stripping, `severity` enum
conformance ("critical" → risk-level concept), dead SLD_SWAP rule removed,
whitespace-only input → 422 envelope.

### M1 — message intelligence (features 6–13) + English-only (D-024/D-025)

- Deterministic engine (`app/services/detection/`): per-rule cue patterns for
  impersonation, urgency, credential, payment and context categories;
  safety-context guard (contradictory evidence, zero weight, info severity);
  feature-12 normalization (zero-width stripping, adjacency-aware leet
  substitution, whitespace collapse, character-splitting detection) with
  ORIGINAL-text evidence spans.
- English-only conversion: Hindi cues/dataset removed; scan & compare inputs
  `Literal["en"]`; `PATCH /profile` ignores `preferred_language`; search
  restricted to English lessons; learning summary counts the English library;
  frontend `hi` dictionary, language state, toggle, profile selector, search
  badge and scanner language input removed. `users.preferred_language`,
  `message_scans.language`, the `Language` enum and seeded Hindi lesson rows
  are RETAINED (no migration, no data loss).
- Scan creation endpoints `POST /scans/message`, `POST /scans/url` with
  persistence of scans/findings/evidence/assessments; message & URL scanner
  pages with results, score breakdowns, confidence factors and findings.
- Fixture dataset `tests/data/messages_en.json` (14 legitimate incl. 2
  security warnings / 14 suspicious incl. obfuscation / 7 ambiguous).

### M2 — URL intelligence (features 14–20)

- Structural, lookalike, homograph/Unicode and shortener rules with
  deterministic normalization (documented in `docs/SCORING.md` §2.4).
- No-network guarantees: static import-surface test + runtime socket
  booby-trap test; submitted URLs are stored/analyzed as strings, rendered
  as data, never fetched.
- Reputation provider interface (`app/services/reputation.py`, D-008):
  `ReputationProvider` protocol, `Ok | Unavailable` results, honest
  unconfigured default, metadata-only contract; URL confidence capped and
  flagged while unconfigured.
- Comparison endpoints `POST /scans/compare/messages`, `POST /scans/compare/urls`
  (never persist); typed comparison schemas with per-side findings, evidence
  and explanations.

### M3 — integration

- **Comparison page** (`/scan/compare`): message & URL tabs, side-by-side
  cards (score/level/confidence, content preview, explanation, findings with
  evidence), shared/only-in-A/only-in-B indicator breakdown, validation,
  loading/error states, responsive stacking, English-only.
- **Evaluation command** (`python -m app.evaluation`): totals, expected vs
  observed labels, confusion matrix, precision/recall/FPR, per-category
  recall, ambiguous-bucket behaviour, regression guards — explicitly labelled
  SYNTHETIC/regression-only.
- **Playwright rewrite**: storageState auth setup (stays under the 10/min
  auth rate limit), English-only journeys, message/URL scanner workflows,
  comparison workflow, mobile + desktop projects.
- Scanner nav links no longer carry "Soon" badges; missing `category.*`
  i18n keys added (Phase 2A pages would have rendered raw keys).

## Phase 3 deliverables (features 21–26, milestones M4–M8)

Recorded in [`MASTER_IMPLEMENTATION_PROGRESS.md`](MASTER_IMPLEMENTATION_PROGRESS.md)
(M4–M8) and [`SPRINT_REPORT.md`](SPRINT_REPORT.md); summarised here:

- **Evidence graph** (`services/graph.py`, feature 21): deterministic
  React-Flow-shaped graph built strictly from stored scan data; zero-finding
  scans render an honest scan+assessment-only graph; limitation nodes derived
  only from persisted facts; truncation flagged, never fabricated edges.
  `GET /scans/{id}/graph` (owner-only 404). Frontend `EvidenceGraph.tsx`
  (React Flow, dynamic import, node click→detail, always-present accessible
  list fallback).
- **Explainable scoring** (22) + **confidence** (23): `docs/SCORING.md` is
  the scoring of record; score/confidence stored separately and rendered
  separately ("Why this score" breakdown, confidence factors).
- **Evidence classification** (24): `direct_observation` /
  `heuristic_indicator` / `contradictory_evidence` classes with limitations
  sentences; safety-context guard (D-025).
- **AI explanation** (25): Groq-only client (`services/ai/`), strict
  Pydantic schema + cited-rule-id cross-check, redacted structured context
  (raw user content never sent), bounded jittered retries, per-scan cache,
  privacy toggle, additive `ai_explanation_text` column (D-026, migration
  `a1b2c3d4e5f6` applied after a verified backup). Deterministic fallback
  always stands. PARTIAL: live provider NOT VERIFIED (no key).
- **Recommendations** (26): deterministic category→advice map, dedup, fixed
  priority order, contradiction note; never instructs visiting suspicious
  content.
- **M7 hardening:** production `SECRET_KEY` guard (`test_config.py`),
  security headers + report-only CSP (D-027), pip-audit run (clean, see
  Sprint 2 section).

## Sprint 2 Part 1 — stabilization & hardening (H1–H7)

Original record: [`PROGRESS.md`](PROGRESS.md) § "Sprint 2 — PART 1".
**Re-verified 2026-12-19 by Agent A (core engineering)** — every item below
was checked against the live repository and re-run where feasible:

| Item | Claim | Agent A verification (2026-12-19) |
| --- | --- | --- |
| H1 corpus | 32+32 fictional samples; hard rules PASS; 0 FP; FNs documented | ✅ `python -m app.eval.run_corpus` re-run: **hard rules PASS, exit 0, 0 false positives**; FN list matches SCORING.md §5 exactly; `test_corpus_runner.py` (3) green in full suite |
| H1 evaluation | guards recall ≥0.99, FPR ≤0.10 | ✅ `python -m app.evaluation` re-run: **24 TP / 0 FN / 0 FP / 20 TN; recall 1.000, FPR 0.000 — ALL GUARDS PASS**, exit 0 |
| H2 AI reliability | breaker + caps + jittered backoff | ✅ `app/ai/reliability.py` + wiring in `services/ai/service.py` verified by code review; `test_ai_reliability.py` (14) green; conftest autouse singleton reset verified; D-028 recorded; `.env.example` documents caps with in-memory limitation |
| H3 security | TRUSTED_PROXY, pruning, CSP report-only, demo gating, deletion password, purge, seed guard, prod secret guard | ✅ all verified in code (`middleware.client_identifier`, `ratelimit._prune_locked`, `next.config.ts`, `lib/demo.ts`, `privacy.py` deletion, `maintenance/purge.py` + login hook, `seed.py` production refusal, `config.py` validators); `test_ratelimit_h3.py` (7), `test_purge.py` (3), `test_seed_guard.py` (2) green |
| H4 adversarial timing | 10k-char inputs < 250 ms | ✅ `test_scan_timing.py` (3) green inside the full-suite run |
| H5 dependency/secret audits | pip-audit clean; npm audit 0; secret scan clean | ✅ **all re-run 2026-12-19:** `pip-audit` → *No known vulnerabilities* (only the local project package skipped, not on PyPI); `npm audit --omit=dev` → *found 0 vulnerabilities*; secret-pattern scan (nvapi-, PRIVATE KEY, sk-, ghp_ prefixes; excluding node_modules/.venv/backups/.git) → **no hits** |
| H6 backup/restore | backup at head; drill recorded | ✅ backup independently re-inspected: 311,296 bytes, alembic `a1b2c3d4e5f6` (head), users 4 / scans 19 / assessments 19, `ai_explanation_text` present — matches the BACKUP_RESTORE.md drill record; live DB at same head (37 scans — grown since backup, expected for point-in-time copies) |
| H7 truthfulness | dashboard English-only; no Devanagari in app code; README corrected | 🟡 dashboard learning counts verified English-only (academy service filters `language == en` on every query); Devanagari scan: **only** the deliberately retained inert Hindi seed-lesson definitions in `seed.py` (D-024 data retention — the accurate statement, the sprint claim "no Devanagari in app code" was imprecise); README had drifted again → **re-synced 2026-12-19** (this file, README, SECURITY_STANDARD §12, DECISIONS repairs) |

**Agent A documentation-integrity repairs (2026-12-19):** `DECISIONS.md`
(D-026/D-027 headings and body text contained control-character corruption —
a wrong migration id `1b2c3d4e5f6` instead of `a1b2c3d4e5f6`, BEL/BS/tab
artifacts, missing spaces; D-028 heading level normalised) and `PROGRESS.md`
(7 raw cp1252 em-dash bytes) were repaired byte-precisely; all 13 docs +
README/AGENTS/.gitignore/.env.example now decode as strict UTF-8 with no
control characters and no U+FFFD. A regression test
(`backend/tests/unit/test_docs_integrity.py`) now enforces this.

**Honest notes carried forward:**
- Live Groq behaviour remains **NOT VERIFIED** by design (no key; no real
  calls made). The deterministic explanation is the record of authority.
- AI guard state (breaker, caps) is in-memory per process (D-028).
- Some historical entries in this file and MASTER_IMPLEMENTATION_PROGRESS.md
  are dated 2026-12-20 although the session logs and today's test
  timestamps record 2026-12-19; historical dates were preserved, not
  rewritten (flagged, not silently corrected).
- Academy Part 2 status is Agent B's reporting territory; this file records
  only what was independently observed (placeholder page, backend core
  tested).

## Test evidence (commands actually run, 2026-12-19 — Agent A re-verification)

Supersedes the 2026-12-20 snapshot below it (296 backend / 35 Vitest / 11
e2e at Phase 2 delivery; counts have since grown with M4–M8 + Sprint 2 +
Academy backend work).

| Check | Command | Result |
| --- | --- | --- |
| Backend tests | `.venv\Scripts\python.exe -m pytest --junitxml=…` | **407 passed, 0 failures, 0 errors, 0 skipped** (64.0 s; JUnit XML parsed and confirmed) |
| Backend lint | `.venv\Scripts\python.exe -m ruff check .` | **All checks passed** |
| Detection evaluation | `.venv\Scripts\python.exe -m app.evaluation` | **24 TP / 0 FN / 0 FP / 20 TN; recall 1.000, FPR 0.000 — ALL GUARDS PASS**, exit 0 (synthetic fixtures; regression indicators only) |
| Corpus hard rules | `.venv\Scripts\python.exe -m app.eval.run_corpus` | **hard rules PASS, exit 0; 0 false positives** over 32+32 fictional samples; known FNs documented (SCORING.md §5) |
| Dependency audit (backend) | `.venv\Scripts\pip-audit.exe` | **No known vulnerabilities found** (only the local `cybercircle-backend` package skipped — not on PyPI) |
| Dependency audit (frontend) | `cmd /c npm audit --omit=dev` | **found 0 vulnerabilities** |
| Secret-pattern scan | repo-wide scan (`nvapi-`, PRIVATE KEY, `sk-`, `ghp_` patterns; excludes node_modules/.venv/backups/.git) | **no hits** |
| Frontend typecheck | `cmd /c npm run typecheck` | **Clean** |
| Frontend lint | `cmd /c npm run lint` | **0 errors, 0 warnings** |
| Frontend unit/component | `cmd /c npm run test` | **9 files, 41 tests passed** |
| Frontend production build | `cmd /c npm run build` | **Success — 17 routes** |
| AI provider check | `.venv\Scripts\python.exe -m app.ai.check_provider` | **LIVE: NOT VERIFIED — GROQ_API_KEY/GROQ_MODEL not set. No request was made.** |
| DB state | direct SQLite inspection (read-only) | live DB at alembic head `a1b2c3d4e5f6`; backup verified identical head with rows intact |
| Browser e2e | `cmd /c npm run e2e` | **11 passed** — recorded 2026-12-19 (Sprint 2 Part 1); NOT re-run by Agent A (documentation-only changes; application code untouched this session) |

### Earlier snapshot (Phase 2 delivery, 2026-12-20 — preserved for history)

| Check | Command | Result |
| --- | --- | --- |
| Backend tests | `.venv\Scripts\python.exe -m pytest -q` | 296 passed, 0 failures, 0 errors |
| Backend lint | `.venv\Scripts\python.exe -m ruff check .` | All checks passed |
| Detection evaluation | `.venv\Scripts\python.exe -m app.evaluation` | 24 TP / 0 FN / 0 FP / 20 TN — ALL GUARDS PASS |
| Frontend typecheck | `cmd /c npm run typecheck` | Clean |
| Frontend lint | `cmd /c npm run lint` | 0 errors, 0 warnings |
| Frontend unit/component | `cmd /c npm run test` | 8 files, 35 tests passed |
| Frontend production build | `cmd /c npm run build` | Success — 17 routes |
| Browser e2e | `cmd /c npm run e2e` | 11 passed |

## Known limitations / open items (honest register)

1. **Fixture metrics are regression indicators, not accuracy claims.** The
   dataset is small (35 messages + 20 URLs), hand-crafted; recall 1.000 /
   FPR 0.000 reflects fixture coverage, not real-world performance. The
   AGENTS.md ≥60-per-bucket target is not yet met.
2. **Feature 19 has no live reputation provider** — by design until terms/
   quota verification; honest unavailable state + confidence cap shipped.
3. **Bare credential nouns fire by design** ("password" anywhere triggers the
   password rule); the safety-context guard covers warning-style negations
   within ±90 chars, not every benign context.
4. **Character-splitting is detected, not decoded** — fully split words are
   flagged, cues are not recovered from them.
5. **Substitution recovery is heuristic** — exotic encodings (base64, mixed
   homoglyph+leet) are out of Phase 2 scope.
6. **Brand list is local and finite** (28 educational brands).
7. **Scan engines render real API data but Phase 2 scans are user-created**;
   seeded scans remain illustrative fixtures.
8. **Rate limiting is in-memory/single-process** (D-005); the e2e suite works
   within it via storageState auth.
9. **i18n is English-only now** (D-024); historical Hindi DB rows are inert.
10. **Bug register:** no confirmed security defects in Phase 2 scope; see
    `SECURITY_STANDARD.md` §8/§10. Phase 8 audit pending. Sprint 2 added one
    low-severity documentation-integrity defect (fixed + retested, §8).
11. **AI guard state is in-memory** (circuit breaker, daily/hourly caps —
    D-028): resets on restart, does not coordinate across workers. Quota
    guardrails, not durable accounting.
12. **Live Groq behaviour VERIFIED** — real provider request returned
    `http=200` (latency 950 ms); end-to-end Safety Assistant returned
    `status=ok` (~830 ms total). When the provider is unavailable, the
    deterministic fallback path is exercised by mocked contract tests against
    the real backend.
13. **Email delivery:** an SMTP adapter (`app.services.email.SmtpEmailSender`)
    is implemented and wired through settings (`SMTP_HOST`/`SMTP_PORT`/
    `SMTP_USER`/`SMTP_PASSWORD`/`SMTP_FROM`/`SMTP_USE_TLS`), but no live SMTP
    provider is configured in this deployment. When `SMTP_HOST` is empty, an
    honest `NoopEmailSender` is used and accounts remain pending verification
    until an operator configures a provider. End-to-end delivery is NOT
    VERIFIED (no SMTP credentials available to this environment). Token
    generation, hashing, expiry, single-use semantics and resend rate-limiting
    are fully tested.
14. **Academy content gap (live DB):** the running demo database still
    carries the original seed — 7 English lessons + 6 quiz questions vs the
    ≥8/≥30 target (verified by direct read-only inspection 2026-12-19).
    Agent B's in-progress content module reports reaching the library target
    in its tests; the live DB needs a maintainer-approved reseed to reflect
    it. Adaptive quizzes (29) / scenario challenges (32): in progress
    (Agent B scope), completion not claimed.
15. **Documentation dates:** some historical entries are dated 2026-12-20
    while session logs and test timestamps record 2026-12-19; preserved as
    written, flagged here for transparency.

## Changelog

- **2026-12-24 (backend security & reliability sprint)** — Confirmed and fixed
  two auth defects in isolation without touching `backend/cybercircle.db`
  (mtime 2026-12-20 preserved; current SHA-256 `8B7D35C8…E7BBE275`, read-only
  audit found 0 normalized duplicate/noncanonical users rows across live DB and
  backups): **AUTH-1** concurrent duplicate registration previously raised an
  unhandled `sqlite3.IntegrityError` → HTTP 500/traceback; now the
  `db.flush()` `IntegrityError` rolls back and returns the same generic 422
  `validation.failed` used by the pre-check (CC-003 no-oracle preserved).
  **AUTH-2** fullwidth/confusable email local parts could create a second
  account; canonical `normalize_email` (NFKC + strip + lowercase) now runs
  before Pydantic `EmailStr` validation and in register/login/`hash_identifier`.
  Regression tests added:
  `tests/unit/test_security.py::test_normalize_email_folds_fullwidth_compatibility_characters`;
  `tests/integration/test_auth.py::test_register_rejects_fullwidth_confusable_duplicate_email`,
  `test_login_normalizes_fullwidth_email_to_existing_account`,
  `test_register_concurrent_duplicate_returns_generic_422`. Verification:
  isolated repro now returns 1×201 + 5×422 generic (was 1×201 + 5×500); full
  backend suite **673 passed**, Ruff check + format clean; no schema migration
  required; no commits/pushes. Docs: stale bare-domain privacy note above
  corrected; AUTH-1/AUTH-2 recorded in `SECURITY_STANDARD.md` §8.
  Final hardening pass on the same date: **DET-1** weak safety vocabulary
  (`avoid`/`warn`/`protect`, negated/header topic words) suppressed real scam
  cues — markers now require genuine advice context, with regression tests in
  `tests/unit/test_detection_message.py`; **CC-002** the dummy bcrypt hash was
  unparseable so nonexistent-account logins returned in ~0 ms — replaced with a
  valid cost-12 hash (measured ~255 ms vs ~256 ms real); **AUTH-3** passwords
  over 72 UTF-8 bytes raised bcrypt `ValueError` as HTTP 500 on registration —
  policy now returns 422 and login returns generic 401. Full backend suite
  **693 passed** (0 failed/errors/skipped), dataset evaluation guards PASS,
  Ruff check + format clean on touched files; read-only DB SHA-256/size/mtime
  unchanged; no commits/pushes.
- **2026-12-20 (Step 2 — combined A+B integration testing)** — Fresh
  synthetic integration database
  (`backend/cybercircle_integration_test.db`, alembic + seed; the existing
  `cybercircle.db` untouched, hash-verified). Real-HTTP contract matrix
  (13/13: auth 401, CSRF 403, 200 unavailable with guidance, 422 validation
  without input echo, boundary lengths, topic normalisation, cross-user
  isolation, 429 + Retry-After mechanism). Provider boundary verified with a
  local mock (fake local key only — no real Groq key): canary
  email/URL/password/OTP redacted before the provider, `[LINK]`/`[EMAIL]`/
  `[CREDENTIAL]` tokens present, no canaries in backend logs; provider
  ok/error/timeout/malformed/schema states all honest. Backend defects
  fixed in backend ownership (router 200 contract; new
  `AssistantExplainer` provider client; length-cap inconsistency) with new
  contract + unit tests; full backend suite 642 passed, Ruff clean.
  Frontend: gated `e2e/assistant-integration.spec.ts` (mock-provider
  browser integration: healthy render, error/timeout/malformed honesty,
  retry, loading, 1000-char boundary, keyboard-only flow, auth expiry,
  desktop+mobile) — 12/12 passed. B3 verified: no provider
  references/keys, no web storage, CSRF memory-only. Final gates:
  frontend typecheck clean, lint 0/0, Vitest 154/154 (19 files),
  default Playwright suite 64 passed + 10 skipped (gated specs correctly
  skipped without the env flag), production build green (22 routes),
  responsive sweep 102/102, axe-core 34/34 scans without
  critical/serious violations, `npm audit --omit=dev` 0 vulnerabilities,
  secret-pattern scan clean. One Vitest timeout was observed under
  transient machine load and passed on immediate isolated + full re-runs
  (not weakened, not skipped). The existing `cybercircle.db` SHA-256 was
  verified unchanged before/after all integration testing
  (`8BCBABA3…1BD9`).
- **2026-12-20 (Agent B, frontend remediation & hardening)** — CC-004 fixed:
  stale "Soon" navigation badges removed from Community/Threats/Moderation
  (all three are implemented and E2E-tested); stale "(coming soon)"/"Phase 2/3/
  4/5" UI copy corrected; search lesson results now link to live Academy
  lessons and alert results link to the Community radar; README and this file
  synchronised with actual functionality. CC-005 fixed: the Community alerts
  empty state now uses an alerts-specific message instead of
  `community.deleteOwnNote`. Frontend hardening: ref-based double-submit
  guards (login/register/profile/activity/academy/moderation), request abort +
  stale/unmount guards across all data pages, accessible Modal/drawer focus
  management, external-URL scheme validation for advisory links, sanitized
  malformed-response error envelopes, 320 px dashboard overflow fix, lazy
  chart loading. Regression tests added (navigation status, community empty
  state, double-submit guards, malformed responses, unsafe URLs). Gates
  re-run: typecheck clean, lint 0/0, 131 Vitest tests passed (17 files),
  22 Playwright E2E passed (desktop + mobile, real backend), production build
  green, `npm audit --omit=dev` 0 vulnerabilities, secret-pattern scan clean,
  96-check responsive/a11y sweep clean. **Feature 40 (Safety Assistant)
  frontend delivered** against the confirmed backend contract
  (`POST /safety-assistant/ask`; schemas verified from source): `/assistant`
  page + nav entry, honest ok/unavailable/error states with deterministic
  guidance explicitly labelled as non-AI, double-submit/abort/unmount guards,
  10 API-contract unit tests + 13 page unit tests + 4 real-backend E2E tests.
  Live Groq behaviour NOT VERIFIED (no key configured — correct per rules).
  E2E found a backend-owned defect: the ask endpoint 500s on
  `settings.ai_daily_limit` (correct attribute: `ai_daily_request_limit`) —
  reported to backend engineering; the frontend shows the sanitized error
  honestly and the E2E accepts either honest outcome without fabricated
  success. axe-core E2E scanning
  added (`e2e/accessibility.spec.ts`); two serious violation classes found by
  it were fixed (muted-text contrast slate-400→slate-500; recharts
  `aria-label`-on-path moved to a `role="img"` wrapper). No
  commits/pushes/deployments.
- **2026-12-19 (Agent A, core engineering)** — H1–H7 re-verified against
  live runs (407 backend tests, corpus + evaluation gates, pip-audit/npm
  audit/secret scan, backup integrity, frontend gates). Status docs
  synchronised with M4–M8 + Sprint 2 reality; DECISIONS.md/PROGRESS.md
  encoding corruption repaired (byte-precise); docs-integrity regression
  test added. No application code changed; no commits.
- **2026-12-20** — Phase 2 (M0–M3) delivered: detection engines fixed and
  completed, English-only conversion (D-024), safety-context guard and
  feature-12 obfuscation robustness (D-025), comparison page + endpoints,
  reputation provider interface, evaluation command, Playwright rewrite.
  Backend 296 passed; frontend 35 passed + clean typecheck/lint/build;
  e2e 11 passed. Docs: SCORING.md added; DECISIONS D-023…D-025 added.
- **2026-12-19** — Phase 1 delivered: backend foundation + 111 passing tests,
  frontend workspace + 37 Vitest tests, Playwright smoke passing, production
  build green, docs updated, demo data seeded. No commit/push/deploy.
- **2026-12-19** — Prompt 1 complete: repository initialized, six docs +
  AGENTS.md + README + config templates created.
---

## Gate 1 release-hardening work — 2026-12-26 (local branch; NOT RELEASED)

**Base:** `819eb2a3942cc418ec5524496cc4aa16877ddc3f` (`main`)
**Working branch:** `gate1/release-hardening-2026-12-26`
**Status:** local review branch; no commit, push, merge, production deployment,
Vercel environment mutation or database mutation.

### Implemented locally

- Added `tldextract` with `TLDExtract(suffix_list_urls=())` for bundled offline
  Public Suffix List parsing; removed label-length suffix heuristics.
- Expanded curated official-domain mappings and conservative brand-token
  normalisation for `rn`/`m`, `0`/`o`, and `1`/`l`; detect brand tokens in
  non-leading subdomain labels.
- Added IP-literal + authentication-path detection.
- Added message archetypes for guaranteed investment returns, UPI/QR refund
  instructions, remote-access apps paired with financial instructions, and
  family/workplace emergency payment requests. Expanded private-image coercion.
- Improved per-clause negation for comma/semicolon boundaries and added narrow
  safety handling for QR scans, collect-request approval and remote-app install.
- Message scans analyse up to ten embedded HTTP(S)/`www.` links as strings only;
  no URL is fetched, resolved, visited or executed. Evidence omits query/fragment.
  Phone-number-like signals are informational, redacted and do not affect score.
- `/health` and `/health/deep` return validated commit SHA metadata when present.
- Preview backend config requires separate DB, signing secret and CORS origins;
  preview SMTP/Groq never fall back to production credentials.
- Preview frontend builds require an HTTPS preview backend and reject the known
  production backend hostname.
- Playwright web-server commands now support Windows and Linux.
- Updated `.env.example`, deployment guidance and decisions D-031/D-032.

### Local verification evidence

Environment: Vercel sandbox, Python 3.14, isolated synthetic SQLite E2E database.

- Backend full suite: **764 passed**, 11 deprecation warnings.
- Post-final-change focused backend suite: **243 passed**, 1 deprecation warning.
- Backend Ruff: passed.
- Frontend Vitest: **158 passed** (20 files).
- Frontend ESLint: passed; TypeScript: passed; production build: passed.
- Preview build with HTTPS non-production backend: passed.
- Preview build targeting production backend: rejected as intended.
- Preview build targeting HTTP: rejected as intended.
- Playwright smoke journey: **12 passed** across desktop and mobile Chromium,
  against the isolated local synthetic database. Covered login, logout, message
  scan, URL scan, dashboard and compare flows.
- `git diff --check`: passed.

Playwright evidence is local sandbox evidence, not production/live-phone
verification. Backend tests used Python 3.14; CI should also verify this branch
on the repository's configured CI Python version.

### Remaining Gate 1 blockers / NOT VERIFIED

1. No commit has been created or pushed; the exact diff must be reviewed first
   under `AGENTS.md`.
2. Vercel environment variables have not been changed. A separately provisioned
   preview database and preview-only secrets/SMTP configuration are required.
   Preview code intentionally fails closed until DB/secret/CORS values exist.
3. Real SMTP delivery to a controlled inbox has not been verified. Existing
   tests cover pending registration and mocked/configuration failure paths,
   not real inbox delivery.
4. Production signup, email verification, login, scan and logout have not been
   exercised against a newly deployed, isolated release candidate.
5. Vercel `build-rate-limit` status-check failures remain unresolved. They are
   external build-capacity/quota failures, not proven source compilation errors.
6. Production frontend/backend remain on older, mismatched deployment SHAs.
   No deployment was attempted.
7. Independent held-out detection benchmark (150+ scam and 150+ genuine per
   message/URL category) is not established or measured.

**Gate 1 status: INCOMPLETE.** Code hardening and local verification progressed;
deployment, preview provisioning, real inbox verification and production journey
remain blocked. Do not certify or score Gate 1 as passed.


## Release checkpoint — 2026-12-26 (supersedes earlier Gate 1 checkpoint)

- Release branch: `gate1/release-hardening-2026-12-26`.
- Reviewed release commit at checkpoint: `1681ed9913d5690889f4d834d8d3d201a5cc8e57`.
- PR #8 is open as a draft against `main`; it is not merged.
- GitHub Actions run `51964494981` completed successfully: backend tests/lint and frontend checks/build both passed. This is CI evidence for this commit, not live-service verification.
- A separate free-tier Supabase preview project was provisioned in `ap-south-1` and reached `ACTIVE_HEALTHY`. Its database password/connection credential has not been configured in Vercel; no production database credentials were reused.
- Vercel release preview is still blocked: backend runtime requires `PREVIEW_DATABASE_URL`, `PREVIEW_SECRET_KEY`, and `PREVIEW_CORS_ORIGINS`; frontend preview refuses to target the production backend. These fail-closed guards are intentional.
- The Vercel frontend preview status check failed; backend preview deployment built but its health invocation failed due to missing preview configuration.
- Live SMTP delivery, signup/verification/login/scan/logout against the isolated preview, shared rate-limit state, backup restore drill, and held-out detection benchmark remain NOT VERIFIED.

**Current verdict: release code CI-green; deployed preview and production readiness NOT VERIFIED.** Do not merge or claim production-ready until the isolated preview is configured and the live journey is tested.

## Detection and Groq privacy regression work — 2027-01-01

- Added the missing picture/pictures vocabulary to the private-image coercion
  patterns. The existing synthetic regression example covers the original
  failure; benign privacy-discussion controls remain in the test suite.
- The Groq classifier now applies the existing deterministic PII/URL redactor
  before bounding and serialising submitted content. Explicit AI consent
  remains required; consent does not bypass redaction. Deterministic detection
  continues to receive the original input.
- Added mocked-provider regression coverage for name, email, phone, URL path
  and query redaction. CI verification is pending; no accuracy claim is made
  from synthetic fixtures.
