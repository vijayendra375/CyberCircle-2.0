# PROGRESS — Sprint Checkpoints

## 2026-12-19 sprint (stabilization, 16:38–16:45+)

Checkpoint after Block A/B (all suites green at checkpoint time):

- **DB integrity (Block A):** repo-local backup created at
  `backend/backups/cybercircle_pre_sprint2_20261219_163837.db` (311,296
  bytes; `backups/` gitignored). Dev DB revision `a1b2c3d4e5f6` (head);
  `risk_assessments.ai_explanation_text` present; historical rows intact.
  Root cause of the original defect recorded: model gained the column with
  migration `a1b2c3d4e5f6` present but unapplied to the dev DB; `main.py`
  never calls `create_all` at startup (migrations are the single schema
  authority; `create_all` remains only in test fixtures).
- **New regression tests:** upgrade-from-previous-revision preserves a
  seeded `risk_assessments` row and adds the column
  (`test_migrations.py`); fresh-scan read-back asserts
  `ai_explanation_text is None` (`test_scan_create.py`); model-vs-migration
  drift test and `/api/v1/health` tests already existed.
- **Hardening:** client-supplied `X-Request-ID` is now validated against
  `^[A-Za-z0-9_-]{8,64}$` and replaced by a generated id otherwise
  (`middleware.py` + `test_health.py`).
- **Hostile-input test:** XSS/SQL-looking message stored and returned as
  inert data; log capture contains no message fragment
  (`test_scan_create.py`).
- **Frontend:** React Flow custom nodes now render explicit Handles
  (fixes edge-render warning #008 found in browser logs); all frontend
  gates re-run green afterwards.
- **Test counts at checkpoint:** backend pytest 349 passed / 0 failed;
  ruff clean; tsc clean; eslint clean; vitest 40 passed; next build clean;
  Playwright 11 passed (no React Flow warnings).
- **Unfinished (reported, not hidden):** Block C spec deltas (circuit
  breaker, daily/hourly caps, jittered backoff, `check_provider` CLI,
  3-field output schema, extended ai_status values) — existing verified
  implementation preserved per "do not rebuild / preserve working code";
  Block D gaps (limitation node, keyboard list fallback); Block E not
  started. LIVE AI: NOT VERIFIED (no key configured; no real calls made).

No git commits were made. Awaiting maintainer decision.

## Sprint 2 — PART 1 checkpoint (2026-12-19, ~19:50)

**H1 corpus:** tests/fixtures/{message,url}_corpus.json (32+32 fictional samples,
traps included); python -m app.eval.run_corpus -> hard rules PASS, 0 false
positives; known false negatives documented in SCORING.md section 5 (rules NOT
tuned). Tests: test_corpus_runner.py (3).

**H2 AI reliability:** app/ai/reliability.py (circuit breaker: 3 failures => 60 s
open; daily + per-user-hourly caps; injectable clocks); jittered exponential
backoff on 429/5xx (max 2 retries, injectable rng); caps/breaker mapped to
existing ai_status=failed (D-027-adjacent mapping documented in code); .env.example
documented. Tests: test_ai_reliability.py (14), 429 tests upgraded, endpoint
guard tests (2).

**H3 security:** X-Forwarded-For honoured only when TRUSTED_PROXY=true
(client_identifier + 5 tests); limiter prunes idle keys (2 tests); CSP moved to
REPORT-ONLY (D-027); demo credentials gated on NEXT_PUBLIC_DEMO_MODE==='true'
(Playwright opts in via webServer env); account deletion requires current
password (2 tests + 3 updated); app.maintenance.purge (expired sessions on
login + retention scans, 3 tests); seed refuses ENVIRONMENT=production (2
tests); production SECRET_KEY guard (prior sprint); cookie Secure/SameSite
documented in DEPLOYMENT.md.

**H4 timing:** test_scan_timing.py — 10k-char adversarial inputs < 250 ms
(3 tests, all pass, no slow regex found).

**H5 hygiene:** pip-audit 2.10.1 installed (dev) — No known vulnerabilities
found; npm audit --omit=dev — 0 vulnerabilities; secret-pattern search
(nvapi-/PRIVATE KEY, excluding node_modules/.venv/backups) — clean.

**H6 restore drill:** docs/BACKUP_RESTORE.md — real output recorded; backup
restores at a1b2c3d4e5f6 with rows intact; temp copy deleted.

**H7 truthfulness:** dashboard learning counts now English-only (preferred_
language leak fixed); no Devanagari in app code; README Python/commit claims
corrected; feature 19 already PARTIAL in BUILD_STATUS.

**Gates:** backend 385 passed / 0 failed; ruff clean; tsc 0; eslint 0;
vitest 41 passed; build ok; Playwright 11 passed.

**Unfinished:** Part 2 (Phase 4 Academy) — backend service written, router/tests
next; frontend Academy pages NOT started; A1 content expansion (8 lessons/30
questions) NOT done (seed has 7 English lessons + 6 questions).

## Agent A — Core Engineering verification checkpoint (2026-12-19, ~20:00)

Independent re-verification of Sprint 2 Part 1 (H1–H7) plus status-doc
synchronisation. No application code changed; no commits.

**Verified by re-running (live evidence):**

- Backend pytest: **407 passed / 0 failed / 0 errors / 0 skipped** (JUnit XML
  parsed; 64.0 s). Ruff: clean.
- `python -m app.evaluation`: 24 TP / 0 FN / 0 FP / 20 TN — ALL GUARDS PASS.
- `python -m app.eval.run_corpus`: hard rules PASS, exit 0, 0 FP; FN list
  matches SCORING.md §5 exactly.
- pip-audit: **no known vulnerabilities** (re-run; only the local package
  skipped — not on PyPI). npm audit --omit=dev: **0 vulnerabilities**.
  Secret-pattern scan (nvapi-/PRIVATE KEY/sk-/ghp_): **clean**.
- Backup independently re-inspected: 311,296 bytes, head `a1b2c3d4e5f6`,
  users 4 / scans 19 / assessments 19, `ai_explanation_text` present —
  matches the H6 drill record. Live DB at same head.
- Frontend: typecheck clean, eslint 0/0, Vitest **41 passed (9 files)**,
  next build **success (17 routes)**.
- `python -m app.ai.check_provider`: honest "LIVE: NOT VERIFIED", no request.
- Code review confirmations: TRUSTED_PROXY gating, limiter pruning,
  request-id validation, production SECRET_KEY + seed guards, forced Secure
  cookie in production, deletion password requirement, purge-on-login +
  maintenance CLI, demo-mode gating, CSP report-only (D-027), AI breaker/
  caps/jitter wiring (D-028), conftest singleton reset.

**Defects found & fixed (documentation integrity — SECURITY_STANDARD §8 DOC-1,
low severity):**

- DECISIONS.md: D-026/D-027 headings had raw cp1252 bytes (invalid UTF-8);
  D-026/D-027 bodies had control-character corruption (BEL/BS/tab; glued
  words) and a wrong migration id (`1b2c3d4e5f6` → actual `a1b2c3d4e5f6`);
  D-028 heading level normalised (### → ##). Repaired byte-precisely.
- PROGRESS.md: 7 raw cp1252 em-dash bytes → UTF-8.
- All 13 docs + README/AGENTS/.gitignore/.env.example now strict-UTF-8,
  zero control characters, zero U+FFFD (audited).
- Stale status text superseded: BUILD_STATUS.md refreshed (Phase 3 + Sprint 2
  sections, current evidence tables, new limitations), SECURITY_STANDARD.md
  §12 added (closes the stale "pip audit not run / CSP not configured /
  production secret guard not implemented" open items), README status synced
  (D-024 removals, Phase 3, AI status, decisions range D-028).
- NEW regression test: `backend/tests/unit/test_docs_integrity.py` — every
  doc must stay strict UTF-8 with no control chars/U+FFFD/lone CR.

**Honest notes:**

- H7 sprint claim "no Devanagari in app code" was imprecise: `seed.py`
  intentionally retains inert Hindi seed-lesson definitions (D-024 data
  retention). Runtime/UI/detection code is Devanagari-free (scanned).
- Historical doc entries dated 2026-12-20 vs session/test timestamps of
  2026-12-19: flagged, not rewritten.
- Playwright e2e NOT re-run this session (docs-only changes; last recorded
  result 11 passed, same day).
- Academy Part 2 remains Agent B's territory. Observed state at checkpoint:
  backend core tested, `/academy` page a ComingSoon placeholder. **Note:**
  Agent B was observed actively landing Phase 4 modules DURING this
  verification window (20:06–20:34: new `app/academy/` modules, updated
  Academy service/router/schemas, `test_academy_phase4.py` with 21 tests —
  all green inside the 446-test run; frontend academy libs at 20:26–20:27
  and Academy pages/panels at 20:28–20:34 — in flight, not claimed
  complete). Final suite count for this session: **446 passed** (407
  baseline + 18 docs-integrity + 21 Agent B in-flight; JUnit-verified
  2026-12-19 20:24). Process note: two intermediate full-suite attempts
  (final2/final3) were invalidated by an Agent A error — the commands ran
  from the wrong working directory (`C:\Users\Admin`) and collected stray
  system paths; the tree was never broken (collect-only from `backend/`
  is clean at 446). Playwright e2e deliberately NOT re-run: docs-only
  changes here + a moving tree under a second agent (shared ports/DB);
  last recorded result 11 passed (same day, pre-current-work).
