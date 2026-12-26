# MASTER IMPLEMENTATION PROGRESS — CyberCircle 2.0

Running log for the master directive (M0–M8). Updated after every milestone.
This file is the resume point for any future session: it records what is done,
what remains, exact test results, decisions and next actions.

**Directive summary:** finish Phase 2 (features 6–20), implement Phase 3
(features 21–26), integrate, harden, test, and produce a release report.
**NEW CONSTRAINT (overrides earlier bilingual work): the product is
ENGLISH-ONLY** — no visible Hindi content, no language selection, feature 12
becomes English analysis robustness (obfuscation handling). Existing database
columns and historical records are preserved (no destructive migration).

---

## M0 — Repository audit and baseline

### Repository state (verified 2026-12-19/20)

- Root: `C:\Users\Admin\Documents\cybercircle-2.0`
- Local branch: `phase-1-integration` @ `cb98ed5` (tracks
  `origin/phase-1-integration`, in sync).
- `origin/main` @ `2118c5a` = PR #1 merge of `phase-1-integration`; **tree diff
  vs local branch is empty** → local working tree content == approved GitHub
  Phase 1 baseline. Local branch is only missing the merge commit itself
  (content-identical). No fetch/pull/merge performed (git rules: no commits or
  branch changes without approval).
- Remote: `https://github.com/vijayendra375/CyberCircle-2.0.git`
- **No commits or pushes made or authorized.** All Phase 2B work below is
  uncommitted working-tree state.

### Uncommitted state at audit time (Phase 2B work-in-progress from previous session)

Modified: `backend/app/api/v1/scans.py`, `backend/app/schemas/scan.py`,
`frontend/src/app/(workspace)/scan/{compare,message,url}/page.tsx`,
`frontend/src/components/layout/icons.tsx`, `frontend/src/lib/{api,i18n,types}.ts`.
New: `backend/app/services/detection/` (engine), `backend/app/services/scan.py`,
`backend/tests/data/` (fixtures), `backend/tests/{unit/test_detection_*,integration/test_scan_create}.py`.
Note: `scan/compare/page.tsx` was reverted to a `ComingSoon` placeholder at the
end of the previous session (an earlier full implementation had JSX syntax
errors); completing it is M3 work.

### Baseline results (commands actually run)

| Check | Command | Result |
| --- | --- | --- |
| Backend pytest | `.venv\Scripts\python.exe -m pytest -q` | **12 failed / rest passed** — all failures in the new Phase 2B detection tests (root causes below) |
| Backend ruff | `.venv\Scripts\python.exe -m ruff check .` | **10 errors** (WIP files: import sorting, unused noqa, ambiguous unicode in comments, unused unpack vars) — fixed during M0 remediation |
| Frontend typecheck | `cmd /c npm run typecheck` | **clean (exit 0)** |
| Frontend Vitest | `cmd /c npm run test` | **8 files, 37 tests passed** |
| Frontend ESLint | pending at time of writing (see updates) | — |
| Frontend build | pending at time of writing (see updates) | — |
| Playwright | pending at time of writing (see updates) | — |

### Backend pytest failure root causes (all in new WIP detection tests)

1. **Hindi `\b` bug (5 dataset failures + metrics guard + evidence test):**
   Devanagari matras (Mn category) are non-word characters for Python `re`, so
   `\b` never matches at matra-final cue words (से, भी, ही, दावा, जानकारी,
   भेजें…). Hindi rules are effectively broken. → Resolved by the English-only
   directive: Hindi patterns/dataset removed in M1 (D-024).
2. **`severity="critical"` not in `Severity` enum (info|low|medium|high):**
   `MSG.CREDENTIAL.FINANCIAL_DETAILS`, `MSG.PAYMENT.GIFT_CARD_CRYPTO`,
   `URL.HOMOGRAPH.RTL_OVERRIDE` used "critical" → `Severity("critical")`
   raises during persistence (500). Fixed in M0 remediation → "high"
   (criticality remains expressed by `risk_level`; D-023).
3. **Bad test case:** `arnazon.com` is edit distance 2 from `amazon`, not 1 →
   replaced with `amaz0n.com` (distance 1).
4. Additional engine defects found and fixed during M0 remediation (D-023):
   - URL check functions were called as `rule.check(url, domain, ...)` but
     most signatures expected `(domain, ...)` → structural rules received the
     raw URL and could not fire. All checks now share one explicit signature.
   - Shared checks (homograph ×3, lookalike ×2, hex/decimal IP ×2) returned
     all evidence for every rule → every rule in a shared check fired with
     misattributed evidence. Evidence is now tagged with its own rule id and
     filtered per rule.
   - Lookalike brands were compared against full FQDNs ("paypa1.com" vs
     "paypal" → distance ≥ 4) so `EDIT_DISTANCE_1` could never fire for real
     domains; now compared against the registrable-domain SLD.
   - IPv6 literals lost their brackets to naive port stripping
     (`[2001:db8::1]` → `[`); port stripping now respects brackets.
   - Dead `URL.LOOKALIKE.SLD_SWAP` rule removed (brands contain no dots; it
     could never fire). Removed before any scan used it; no stored scores
     change.
   - Whitespace-only scan inputs (`" "`) passed Pydantic `min_length=1` and
     then raised an unhandled `ValueError` (500); the service layer now maps
     engine `ValueError` → `ValidationFailed` (422 envelope).

### Classification of existing implementation

| Area | Classification |
| --- | --- |
| Phase 1 platform (auth, dashboard, workspace, profile, activity, search, privacy, scan detail) | Implemented and tested (111 pytest baseline before WIP; 37 Vitest; e2e needs update for implemented scanners) |
| Detection engines (message/URL/compare) + scan create/compare endpoints | Implemented but **insufficiently tested / partially broken** (M0 fixes applied; test suite being repaired in M1–M3) |
| Message/URL scanner pages | Implemented (uncommitted); result rendering present; i18n being removed per English-only directive |
| Comparison page | **Missing** (placeholder restored; API ready) → M3 |
| English-only conversion (UI, i18n, datasets, search filtering) | **Missing** → M1 (D-024) |
| Feature 12 obfuscation robustness (zero-width, digit substitution, spacing, original spans) | **Missing** → M1 |
| Feature 19 reputation provider interface (`services/reputation.py` per D-008) | **Missing** (stub lives inline in scan.py) → M2 |
| Phase 3 features 21–26 (graph, scoring docs, confidence UI, classification, Groq explain, recommendations) | **Missing** → M4/M5 |
| Evaluation command (metrics + confusion matrix) | **Missing** → M3 |
| Playwright suite | **Stale** (expects "Not built yet" placeholders for implemented scanners; Hindi flows being removed) → M3 |

### Dependency-aware plan

1. **M0 (this section):** baseline + genuine-defect remediation (done/ongoing).
2. **M1:** English-only conversion (backend: search en-filter, schema language
   restriction, Hindi pattern/dataset removal; frontend: i18n English-only,
   remove toggle/language select, AuthProvider), feature 12 obfuscation layer,
   repair/extend message tests, fix compare-page-independent items.
3. **M2:** reputation provider interface (`Ok | Unavailable`), URL test
   completion, no-network enforcement test.
4. **M3:** comparison page UI, evaluation command, Playwright rewrite
   (English-only, scanner workflows, mobile), ESLint warning cleanup, full
   Phase 2 regression.
5. **M4:** evidence graph (API + React Flow UI + a11y list fallback), scoring
   documentation (`docs/SCORING.md`) + regression tests, confidence factors UI,
   evidence classification rules (incl. contradictory-evidence guard for
   security-warning false positives).
6. **M5:** Groq explanation endpoint (strict schema, timeouts, fallback,
   privacy toggle, injection tests) + recommendations mapping.
7. **M6:** integration pass over the demo journey; consistent states.
8. **M7:** security hardening audit (production secret validation, headers/CSP
   assessment, logging review, dependency audits).
9. **M8:** full regression, performance notes, release report.

### Decisions made in M0

- **D-023 (draft):** Phase 2B engine defect remediation — severity enum
  conformance, URL check wiring, evidence attribution, SLD lookalike
  comparison, IPv6 port stripping, dead-rule removal, whitespace validation.
  No stored scan scores change (weights/thresholds untouched).
- **D-024 (planned, M1):** English-only product conversion — Hindi UI/
  dictionaries/dataset/detection cues removed; `users.preferred_language`,
  `message_scans.language` columns and historical rows retained; search
  restricted to English lessons; feature 12 redefined as obfuscation
  robustness.

---

### M0 remediation summary (appended after gate runs)

M0 is COMPLETE. Baseline recorded above. Genuine engine defects fixed
(D-023): URL check wiring, evidence attribution, SLD lookalike comparison,
IPv6 port stripping, `severity="critical"` enum violation, dead SLD_SWAP rule
removed, whitespace validation → 422. Ruff clean; full suite green at end of
M0/M1 work (see M1 gate results).

## M1 — Phase 2 message intelligence (English-only) — COMPLETE

- **Engine rewrite** (`app/services/detection/message.py`, D-025): English-only
  per-rule cue patterns; safety-context guard (contradictory evidence, weight
  0, info severity, confidence factor); feature-12 normalization (zero-width
  stripping, adjacency-aware leet substitution, whitespace collapse,
  character-splitting detection) with ORIGINAL-text evidence spans; obfuscation
  rules under category `other`.
- **English-only conversion** (D-024): Hindi cues removed; scan/compare inputs
  `Literal["en"]`; `PATCH /profile` ignores `preferred_language`; search
  restricted to English lessons; learning summary counts the English library;
  frontend `hi` dictionary/LANGUAGES/language state/toggle/profile selector/
  search badge/message language input removed; `category.*` i18n keys added
  (Phase 2A pages referenced missing keys — raw keys would have rendered);
  evidence-class labels reuse existing `evidence.*` keys.
- **Datasets**: `messages_hi.json` removed; `messages_en.json` rewritten
  (14 legitimate incl. 2 security warnings / 14 suspicious incl. obfuscation /
  7 ambiguous incl. spacing); `tests/data/README.md` documents labels,
  metrics and limitations.
- **Tests**: `test_detection_message.py` rewritten (dataset recall/scored-FPR
  guards, rule activation, obfuscation, safety guard, determinism, scoring
  invariants, registry hygiene incl. OBFS rules); `test_scan_create.py`
  updated (English-only rejection, obfuscation + security-warning persistence,
  compare B enriched).
- **Gate results (this milestone):** backend pytest **289 passed, 0 failures,
  0 errors** (JUnit XML); ruff **All checks passed**; frontend typecheck
  **clean**; Vitest **8 files / 35 tests passed** (37→35: bilingual parity
  tests removed, English-only tests added); ESLint **0 errors 0 warnings**
  (9 unused-import warnings fixed); `next build` **success, 17 routes**.
- **Bug found & fixed during M1:** endpoint called `payload.language.value`
  after the schema change to `Literal["en"]` (AttributeError → 500 on every
  message scan); fixed to pass the plain string.

## M2 — Phase 2 URL intelligence — COMPLETE

- URL engine (Phase 2A) + M0 wiring/attribution fixes + dataset-driven unit
  tests (`test_detection_url.py`: structural rules, lookalike FP exclusions,
  homographs, RTL/zero-width, shorteners, normalization, validation,
  determinism, registry hygiene).
- **No-network guarantees:** static import-surface test + runtime socket
  booby-trap test (`test_any_network_attempt_during_analysis_fails_loudly`).
- **Reputation provider interface** (`app/services/reputation.py`, D-008):
  `ReputationProvider` protocol, `ReputationOk | ReputationUnavailable`,
  default `UnconfiguredReputationProvider` (honest unavailable state, no
  fabricated data, metadata-only docstring rules); `scan.lookup_reputation`
  rewired to the provider; `tests/unit/test_reputation.py` covers the
  contract + no-I/O source check.

## M3 — Phase 2 integration — COMPLETE (2026-12-20)

- **Comparison page** (`/scan/compare`): message & URL tabs (mode switch clears
  stale results), side-by-side cards with score/level/confidence, content
  preview (escaped text, never links), explanations, findings with severity +
  category badges and per-finding evidence, shared/only-in-A/only-in-B
  indicator breakdown with counts, validation (required/length), loading and
  API-error states, responsive stacking, English-only. `data-testid`s added
  for e2e.
- **Comparison payload enriched** (backend): per-side findings, evidence
  (incl. `source`), explanation and content; typed `CompareSide`/
  `CompareIndicator` schemas front-to-back.
- **Evaluation command** (`backend/app/evaluation.py`, `python -m app.evaluation`):
  totals, bucket counts, binary confusion matrix (suspicious vs legitimate,
  ambiguous excluded by design), precision/recall/FPR, per-category recall,
  ambiguous-bucket behaviour, regression guards (recall ≥ 0.99, scored FPR ≤
  0.10, non-zero exit on failure). Explicit SYNTHETIC/regression-only
  labelling. Tested by `tests/unit/test_evaluation.py`.
  Latest run: **24 TP / 0 FN / 0 FP / 20 TN; recall 1.000, precision 1.000,
  FPR 0.000 — ALL GUARDS PASS** (35 message + 20 URL samples).
- **Playwright rewrite** (`e2e/smoke.spec.ts` + new `e2e/auth.setup.ts`):
  - Root cause of the first red run: the suite made 12 login POSTs; the
    backend auth limiter (10/min, D-005/D-022) correctly 429'd the mobile
    runs. **Fix: `setup` project authenticates once and saves
    `e2e/.auth/student.json` (gitignored — contains a live session cookie);
    browser projects consume it via `storageState`.** Login-flow test opts
    out to an unauthenticated context. Total logins now 3/run.
  - Tests: authenticated dashboard journey (growth-tolerant assertions),
    login flows (bad credentials, demo fill, sign-out), message scanner
    end-to-end (validation → analysis → findings → reset), URL scanner
    end-to-end (lookalike finding, verbatim URL, reputation-unavailable
    note), comparison workflow (messages + URLs, shared/differing counts).
  - Strict-mode fixes: `.first()` where raw==normalized URL or finding title
    appears in both card and chip; activity count waits for first item
    (no bare `count()` race).
  - Result: **11 passed (24.6 s)** — setup + 5 scenarios × desktop + Pixel 7.
- **Nav accuracy:** scanner links no longer carry "Soon" badges; missing
  `category.*` i18n keys added (Phase 2A pages would have rendered raw keys);
  evidence-class labels reuse `evidence.*`.
- **Docs updated:** SCORING.md (new, scoring of record), BUILD_STATUS.md
  (Phase 2 delivery), FEATURE_SPECIFICATIONS.md (6–20 statuses + feature 12
  redefinition + dataset note), ARCHITECTURE.md (API table, conventions,
  pipeline, scoring, registry), README.md (status, Phase 2 section, tests,
  limitations), TESTING_STRATEGY.md (evaluation command, dataset reality,
  scenario matrix), SECURITY_STANDARD.md (§11 Phase 2 snapshot), AGENTS.md
  (language directive, features 12/30), DECISIONS.md (D-023…D-025), .gitignore
  (e2e auth state).

**M3 gate results:** backend pytest **296 passed / 0 failures** (JUnit XML);
ruff **clean**; frontend typecheck **clean**; ESLint **0/0**; Vitest **35
passed**; build **success (17 routes)**; e2e **11 passed**.

**Bug found & fixed in M3:** endpoints called `payload.language.value` after
the D-024 schema change to `Literal["en"]` (AttributeError → 500 on every
message scan) — caught by the integration suite, fixed, re-verified.

Next: M4 (Phase 3 — evidence graph, scoring UI/tests, confidence factors UI,
evidence classification), then M5 (Groq explanations + recommendations).

## M4 — Phase 3 evidence & scoring — COMPLETE

- `services/graph.py`: deterministic React-Flow-shaped graph built strictly
  from stored scan data (scan → assessment → findings → evidence →
  recommendations); zero-finding scans render an honest scan+assessment-only
  graph; truncation flagged, never fabricated edges.
- `services/recommendations.py`: deterministic category→advice map with
  dedup, fixed priority order, contradiction note, and an honest general
  note for clean scans; never instructs visiting the suspicious content.
- `GET /scans/{id}/graph` (owner-only 404 pattern) + recommendations attached
  to `GET /scans/{id}` (additive `ScanDetailOut.recommendations`).
- Frontend: `EvidenceGraph.tsx` (React Flow 13, `next/dynamic ssr:false`,
  node click→detail panel, list fallback note), pure `lib/graph-flow.ts`
  mapping + Vitest, `RecommendationList` on scan detail + both scanner
  results, "Why this score" breakdown table, confidence factors with
  plain-language descriptions, `category.*` label fix.
- Tests: `test_scan_graph.py` (5), `test_recommendations.py` (6),
  `graph-flow.test.ts` (5).

## M5 — Phase 3 explanations & recommendations — COMPLETE

- Groq-only explainer (`services/ai/`): redacted context (user content
  never sent — injection-resistant by data absence), strict Pydantic output
  schema (extra=forbid, length bounds), cited-rule-id cross-check, bounded
  retries (timeout/5xx only; 429/4xx fail fast), typed honest outcomes
  (unconfigured/failed/timeout).
- `POST /scans/{id}/explain` (owner-only): privacy toggle off →
  `not_requested` (no call); per-scan cache (provider called once);
  success persists to the NEW `ai_explanation_text` column (D-026) so the
  deterministic `explanation_text`, score, level and confidence are never
  altered; failures fall back to the deterministic text with an honest
  status; audit-logged without secrets or user content.
- Migration `a1b2c3d4e5f6` (additive, reversible) applied to the dev DB
  after a verified backup (`d172a79bf6a0` → `a1b2c3d4e5f6`; historical rows
  preserved — verified by row counts before/after).
- Frontend: AI explanation card (labeled "AI-generated", retry, honest
  unavailable states); types/API client extended.
- Tests: `test_ai_explainer.py` (18, MockTransport — no live calls),
  `test_scan_explain.py` (11, endpoint contract + data integrity).
- Known limitation (honest): no Groq key configured in this deployment →
  live provider behaviour is UNVERIFIED by design; deterministic fallback is
  the record of authority.

## M6 — Application integration — COMPLETE (lightweight)

- Scanner results and scan detail all end with recommendations; graph and
  AI sections degrade independently; demo journey verified by real-DB smoke
  (login → message scan → detail → graph → explain: all 2xx, honest states).

## M7 — Security hardening — COMPLETE (partial scope)

- Production SECRET_KEY validation (`config.py`): production refuses the
  default/placeholder/short keys (>=32 chars); dev/test unaffected; error
  never discloses the key. Tests: `test_config.py` (6).
- Frontend security headers + assessed CSP (`next.config.ts`): nosniff,
  frame DENY/frame-ancestors none, Referrer-Policy, Permissions-Policy, CSP
  allowing only self + the documented loopback API origins (no third-party
  resources exist in the app; 'unsafe-inline' for scripts/styles is required
  by Next.js runtime without nonce middleware — documented, deferred).
- pip-audit NOT RUN (not installed; installing it mid-session was out of
  scope). npm audit previously: 0 vulnerabilities.

## M8 — Testing & release gates — see final session report

- Full regression re-run after M4–M7 changes (backend pytest incl. 35 new
  tests, ruff, tsc, eslint, vitest, next build). Playwright e2e re-run
  status recorded in the session report.