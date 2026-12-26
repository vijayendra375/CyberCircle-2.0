# SPRINT 2 REPORT — OpenCode A (Core Engineering)

**Date:** 2026-12-19 · **Folder:** `C:\Users\Admin\Documents\cybercircle-2.0`
**Branch:** `phase-1-integration` @ `cb98ed5` (2026-12-19 12:48:14 +0530 — last commit found at start)
**COMMITS: NO** — this session performed zero git write operations (no add/commit/push/branch/reset/clean/rebase/tag).
**Session window:** 19:17–20:45 (state recovery from 19:17; core verification work 20:00–20:45).

Every claim below is tagged **OBSERVED** (I ran/read it this session) or **ASSUMED** /
**ATTRIBUTED** (another session's work or document, not independently re-run by me).

---

## 0. Session context and integrity notes

1. **Concurrent sessions.** At session start the maintainer reported a prior session
   interrupted mid-H2. Inspection found an ACTIVE writer: repo files written
   19:34–19:48 by another session (H1 corpus/runner, H2/H3 completion, D-027/D-028,
   BACKUP_RESTORE.md). After maintainer coordination, roles were split: **B = Academy
   (Part 2), OpenCode A (me) = core engineering verification**, plus a further
   "Agent A — Core Engineering verification" session that wrote a checkpoint into
   `docs/PROGRESS.md` (20:23:28) and was still writing at 20:37. I claim **only** work
   I directly performed; everything else is ATTRIBUTED.
2. **Retracted exit codes.** My early background runs echoed `%ERRORLEVEL%` inside a
   `cmd /c "... & echo ..."` string; cmd expands it at PARSE time, so those "exit=0"
   echoes were unreliable. Retracted. All exit codes cited below use
   `$LASTEXITCODE` after `cmd /c` or direct harness capture.
3. **pytest final-line anomaly (OBSERVED, unexplained).** The final pytest summary
   line ("N passed, … in Xs") is missing from ALL FOUR capture methods tried
   (PowerShell `Out-File`, cmd `>` redirection ×2, direct harness capture). Progress
   dots, warnings summary and FAILED sections are captured normally. Exact test count
   therefore recovered from progress characters (446, all `.`, `[100%]`) + exit code 0
   + zero FAILED/ERROR entries. Mechanism NOT diagnosed; not chased further per rules.
4. **Skills discovery (OBSERVED).** No CyberCircle skills exist: no `.opencode/` in the
   repo; `C:\Users\Admin\.config\opencode\` contains only `service.json`. OpenCode C
   has not delivered skills. Nothing invented; audit proceeded without them.
5. **Moving-target caveat.** B wrote repo files continuously 19:34–20:37+ (Academy).
   Gate results are timestamped snapshots; a transient ruff failure (4 errors, 20:21)
   appeared and cleared (20:23) consistent with B's mid-write state.

---

## 1. Initial findings (state recovery)

- 100 dirty git entries at 20:03 (106 at 20:28); all Phase 2/3 + Sprint 2 work
  uncommitted and preserved (OBSERVED).
- H1–H7 were substantially implemented by the earlier (interrupted) session before my
  intervention; my mandate became **independent verification + gap closure**, not
  rebuild (OBSERVED: SPRINT_REPORT.md, PROGRESS.md checkpoints, file inspection).
- The 429-test edit referenced by the maintainer lives in untracked
  `backend/tests/unit/test_ai_explainer.py` — no git baseline exists (see §5).

## 2. Files changed by THIS session (matched against git status)

| File | Change | git status |
| --- | --- | --- |
| `docs/DECISIONS.md` | One-line truthfulness fix in D-028 Consequences: test-singleton reset lives in `tests/unit/test_ai_reliability.py` + `tests/integration/test_scan_explain.py` autouse fixtures, NOT in conftest (verified: conftest.py has no reset hook) | ` M` |
| `frontend/tests/security-headers.test.ts` | NEW — 3 tests locking the H3/D-027 header contract (nosniff, frame DENY, referrer policy, permissions policy; CSP REPORT-ONLY never enforcing; no powered-by header) | `??` |

No other file was written by this session. `PROGRESS.md`, `BUILD_STATUS.md`, README,
BUILD/SECURITY docs and all Academy files were written by OTHER sessions (ATTRIBUTED).

## 3. H1–H7 status

| Item | Status | Evidence (all OBSERVED this session unless noted) |
| --- | --- | --- |
| **H1 Detection evidence corpus** | **PASS** | `tests/fixtures/{message,url}_corpus.json` (32+32 fictional; 14 benign each incl. required traps — OTP-never-share, school notice, delivery, bank alert; IP host, port, punycode; 18 suspicious each). `app/eval/run_corpus.py` prints the required "NOT an accuracy measurement" heading, High-threshold confusion matrix, honest FP/FN lists, hard rules, exit codes. **I ran it: exit 0**; messages 14 TN / 0 FP / 12 FN; URLs 14 TN / 0 FP / 18 FN; "hard rules: PASS". FN lists match `docs/SCORING.md` §5 exactly. `test_corpus_runner.py` present (3 tests) and green in suite runs. |
| **H2 AI reliability** | **PASS** | `app/ai/reliability.py`: CircuitBreaker (3 consecutive failures → open; 60 s cooldown; half-open trial; failure reopens) + RequestCaps (rolling 24 h global + rolling 1 h per-user; defaults 200/20; injectable clocks); singletons + `reset_guards_for_tests()`. Wiring: `services/ai/service.py` L125–167 (breaker/caps → `ai_status=failed` + deterministic fallback; `record_call` before attempt; success/failure recording). `services/ai/groq.py` L146–159: jittered exponential backoff on 429/5xx/timeout — `base=0.5·2^attempt`, delay `base·(0.5+rng())`, bounded by `max_retries` (default 2). Config: `config.py` L63–64 (`AI_DAILY_REQUEST_LIMIT`/`AI_USER_HOURLY_LIMIT`). Docs: `.env.example` L58–64 LIMITATION note (in-process memory, resets on restart, NOT multi-worker, "not durable accounting"); D-028 incl. non-durability clause L396–399. Tests: `test_ai_reliability.py` (**9** test functions, my count — B's checkpoint claims 14; discrepancy flagged, not reconciled by me), `test_ai_explainer.py` (20 tests incl. 429 retry/recover/jitter-delays `[0.5, 1.0]`), `test_scan_explain.py` (12 tests incl. endpoint-level breaker-open-no-call, daily-cap fallback, privacy-off-no-call, cache, deterministic-record integrity). Autouse reset fixtures in both guard test files. All green in suite runs (exit 0). |
| **H3 Security hardening** | **PASS (with notes)** | Frontend headers: `next.config.ts` (nosniff, X-Frame-Options DENY, Referrer-Policy, Permissions-Policy, CSP **Report-Only**, D-027) — now locked by MY new `security-headers.test.ts` (3 passed). Backend headers: `middleware.py` SecurityHeadersMiddleware (+HSTS when secure cookie). Proxy trust: `client_identifier` (middleware.py L106–122) honours X-Forwarded-For only when `TRUSTED_PROXY=true` (config L68) + `test_ratelimit_h3.py` (5 tests). Limiter pruning: `ratelimit.py` `_PRUNE_EVERY=256` + injectable clock + 2 tests. Deletion password: `api/v1/privacy.py` L86–94 `verify_password` → 422 "requires your current password" + `test_deletion_requires_the_current_password` (+ confirmation/CSRF, cross-user isolation, re-registration tests). Purge: `app/maintenance/purge.py` (CLI + honest "run by the maintainer, no scheduler" docstring) + login hook (`auth.py` L132–134) + `test_purge.py` (3 tests). Production secret guard: `config.py` `_reject_insecure_production_secret` (L100; refuses default/weak/empty <32 chars in production; key never echoed) + 4 tests. Secure cookie forced in production: `config.py` L96 + `test_production_forces_the_secure_cookie_flag`. Demo credentials: `lib/demo.ts` L41–42 `NEXT_PUBLIC_DEMO_MODE === "true"` gating + login page conditional render + `login.test.tsx` (ATTRIBUTED coverage claim). Seed refuses production: `seed.py` L1463–1467 + `test_seed_guard.py` (2 tests). `docs/DEPLOYMENT.md`: TESTED/NOT VERIFIED markers throughout; SameSite=Lax cross-domain consequence documented (L37–48, marked "assessed by code review, NOT VERIFIED"). **Notes:** DEPLOYMENT.md "TESTED" claims are from the earlier session (ATTRIBUTED, not re-run by me); no production-security certification is claimed or implied. |
| **H4 Adversarial robustness** | **PASS** | `test_scan_timing.py` (3 tests): 10,000-char repeated phrases, single-char runs, zero-width runs, URL-like token runs, long paths, pathological IPv6 — all message/URL scans < 250 ms + correctness persistence check. Green in suite runs (exit 0). Maintainer condition (keep 10,000-char cap only with passing timing test): timing tests exist and pass. No slow regex found (ATTRIBUTED: earlier session's finding; my suite runs agree). |
| **H5 Dependency & secret hygiene** | **PASS** | **I ran:** `pip-audit` → "No known vulnerabilities found", exit 0 (only skip: local `cybercircle-backend` 0.1.0, not on PyPI — expected); `npm audit --omit=dev` → "found 0 vulnerabilities". Secret search (git grep, tracked+untracked, ignored dirs excluded): `nvapi-`/`BEGIN…PRIVATE KEY`/`sk-…` → **no matches**; assignment-like pattern → 1 benign hit (`url_corpus.json:38` — fictional `*.example` URL with dummy `aaaa…` token; not a secret). pip-audit already installed in venv (maintainer-approved dev-only dep). **Gap:** pip-audit not pinned in any requirements/pyproject file (docs hygiene; no action taken — dependency file is shared). No patch upgrades needed (zero vulnerabilities). |
| **H6 Backup & restore** | **PASS (drill ATTRIBUTED; artifacts verified by me)** | Backup exists: `backend/backups/cybercircle_pre_sprint2_20261219_163837.db`, 311,296 bytes (OBSERVED file inspection). `docs/BACKUP_RESTORE.md` records the drill with real output (head `a1b2c3d4e5f6`; users 4 / scans 19 / findings 43 / evidences 46 / lessons 14 / risk_assessments 19; `ai_explanation_text` present; temp copy deleted; live DB untouched) + honest limitations (no cross-machine restore test; no WAL strategy). I did NOT re-run the drill; the other "Agent A verification" session independently re-inspected the backup ~20:00 (ATTRIBUTED, its PROGRESS.md checkpoint). |
| **H7 Truthfulness & English-only** | **PASS (one correction, already known)** | Feature 19 = "partial by design … no live provider configured" in `BUILD_STATUS.md` L52 (OBSERVED). Devanagari scan (`frontend/src` + `backend/app`): only `seed.py` (132 lines — intentionally retained inert Hindi seed definitions per D-024); runtime/UI/detection code clean. No language toggles (retention comments only: profile page L85, i18n L517, types L43/L141). Lesson queries filter `Lesson.language == Language.en` (`services/profile.py` L29, L38). `i18n.test.ts` contains a Devanagari guard test. **Correction:** the earlier "no Devanagari in app code" phrasing is imprecise re: seed.py — the other Agent A checkpoint already flags this; my independent scan confirms the same picture. README/BUILD_STATUS/SECURITY_STANDARD updates were performed by other sessions (ATTRIBUTED; BUILD_STATUS was being written at 20:36:30 — mid-flight, not mine). |

## 4. A1–A8 (Part 2, Academy) — Agent B's scope; NOT STARTED by me

Observed in-progress state (OBSERVED, B-owned files — I modified none):
`backend/app/api/v1/academy.py`, `backend/app/services/academy.py`,
`backend/app/schemas/academy.py`, `backend/app/academy/{__init__,content}.py`,
`tests/integration/test_academy.py`, `tests/integration/test_academy_phase4.py`,
frontend academy pages/lib/tests (`academy-api.ts`, `academy-view.ts`,
`ScanLearnPanel.tsx`, quiz page, `academy-*.test.ts`).

- At 20:21 the backend suite showed **1 failure** — `test_academy_phase4.py::test_adaptive_serves_unseen_first`
  (B's A4 test; gate1 output). By 20:24–20:27 runs the suite was clean (exit 0): B fixed it.
- At 20:39 `npm run typecheck` failed with **9 errors, ALL in B's in-progress files**:
  `src/app/(workspace)/academy/quiz/page.tsx` (5 × TS18048 'question' possibly undefined),
  `src/lib/academy-api.ts` (TS2345 `details` type mismatch vs `ApiErrorPayload`),
  `src/lib/academy-view.ts` (2 × TS2532), `tests/academy-view.test.ts` (TS2532).
  B is mid-iteration; per coordination rules I did not touch these.

## 5. The 429 test — OLD vs NEW (required by the resumption instruction)

File: `backend/tests/unit/test_ai_explainer.py` — **untracked** (created during this
sprint cycle), so **no git baseline exists**; the OLD text is unrecoverable from git.

- **OLD (RECONSTRUCTED — ASSUMED):** per `docs/SPRINT_REPORT.md` §5C ("bounded retries
  (2, timeout/5xx only; **429/4xx fail fast**)"), the prior 429 test asserted
  fail-fast: typed failure, `status == "failed"`, exactly **1** HTTP call, no retry.
- **NEW (OBSERVED — read this session):**
  - `test_http_429_is_retried_within_bound_then_fails`: `isinstance(outcome, AiExplanationFailed)`,
    `status == "failed"`, `message == "http_429_rate_limited"`, `len(calls) == 3` (1 attempt + 2 bounded retries).
  - `test_http_429_then_success_recovers`: 429 → success yields `AiExplanationOk`, 2 calls.
  - `test_backoff_delays_are_jittered_exponential_and_injected_rng`: delays `== [0.5, 1.0]`
    with rng stub 0.5 (base 0.5·2^attempt × (0.5+0.5)).
- **Verdict: NOT loosened — strengthened.** The new test still asserts the FINAL OUTCOME
  (typed failure + correct `ai_status` + bounded call count), adds the recovery path and
  exact jitter delays, and endpoint-level tests (`test_scan_explain.py`) additionally
  assert the deterministic explanation stands and nothing bogus persists. The change
  implements the maintainer-approved H2c spec (429 retried like 5xx, bounded). No
  strictness was restored because none was lost.

## 6. Security findings (this session)

- **Audits:** pip-audit clean (0 known vulns); npm audit --omit=dev clean (0 vulns);
  secret-pattern search clean (1 benign fictional-corpus hit). No secrets exposed in
  this report; no `.env` read at any point.
- **Header inventory (OBSERVED):** backend — nosniff, X-Frame-Options DENY,
  Referrer-Policy no-referrer, Permissions-Policy, COOP same-origin, HSTS only when
  secure cookie; frontend — nosniff, DENY, strict-origin-when-cross-origin,
  Permissions-Policy, CSP **Report-Only** (D-027). Frontend contract now test-locked (mine).
- **Honest limitations:** demonstration app; no production certification; CSP
  report-only until nonce-based policy; breaker/caps/rate-limits are in-process
  (single worker); purge is manual (no scheduler); seeded demo DB.

## 7. Test results — exact commands and result lines

| When | Command | Result |
| --- | --- | --- |
| ~19:33–19:40 | `pytest -q` (baseline, PowerShell capture) | exit 0 (trustworthy `$LASTEXITCODE`); summary line lost to capture quirk; **moving target** (B writing) — superseded |
| ~20:21 | `pytest -q > pytest_gate1.txt` | exit echo UNRELIABLE (parse-time `%ERRORLEVEL%`); file shows 1 FAILED: `test_academy_phase4.py::test_adaptive_serves_unseen_first` (B's file); output truncated at 62 lines |
| ~20:24–20:27 | `pytest -q > pytest_gate2.txt` | **exit 0** (`$LASTEXITCODE`); 446 progress chars, all `.`; no FAILED/ERROR |
| ~20:35 | `pytest -q --tb=line > pytest_gate3.txt` | **exit 0**; no FAILED/ERROR entries |
| ~20:41 | `pytest -q --tb=no` (direct harness capture) | 446 progress chars, all `.` `[100%]`; no FAILED/ERROR; final count line missing (anomaly §0.3) |
| ~20:21 | `ruff check .` | transiently 4 errors (B mid-write); **20:23: "All checks passed!"** (exit 0) |
| ~20:24 | `npm run typecheck` (tsc --noEmit) | **clean** (after my test-file fix; first run at ~20:20 had 3 errors in MY file — fixed via optional chaining) |
| ~20:25 | `npm run lint` (eslint .) | **clean** (exit 0, no output) |
| 20:26:17 | `npm run test` (vitest run) | **Test Files 10 passed (10) · Tests 44 passed (44)** — includes my 3 new header tests (41→44; consistent with the other session's 41 @ ~20:00) |
| ~20:39 | `npm run typecheck` re-check | **FAILED — 9 errors, ALL in B's in-progress Academy files** (listed §4); vitest not re-run (`&&` chain halted) |
| ~20:33 | `python -m app.eval.run_corpus` | **exit 0**; hard rules PASS; 0 FP; FN lists match SCORING.md §5 |
| ~20:43 | `python -m app.ai.check_provider` | "LIVE: NOT VERIFIED — GROQ_API_KEY/GROQ_MODEL not set. No request was made." exit 0 |
| ~20:12 | `pip-audit` | "No known vulnerabilities found" exit 0 (local package skipped) |
| ~20:12 | `npm audit --omit=dev` | "found 0 vulnerabilities" |

**Playwright: NOT RUN this session** (B actively editing frontend; dev-server/port
contention risk; 8 GB machine with ~1.6 GB free RAM). Last recorded results:
11 passed ~16:53 (previous sprint, ATTRIBUTED) and B's 19:50 checkpoint "Playwright 11
passed" (ATTRIBUTED).

**Suite-size trajectory (all passing runs):** 385 (B checkpoint 19:50, ATTRIBUTED) →
407 (other Agent A ~20:00, JUnit XML, ATTRIBUTED) → 446 progress chars (my gate2/
gate3/direct runs 20:24–20:43, OBSERVED). The exact "N passed" line is unrecoverable
in this environment (§0.3); 446 is the progress-character count.

## 8. Remaining defects / open items

1. **9 typecheck errors in B's in-progress Academy files** (§4) — B must fix before
   handoff; frontend gate cannot be declared green until then.
2. **Doc ownership collision:** `docs/PROGRESS.md` (assigned to me in the Agent A spec)
   was written by the other Agent A session (20:23:28) and again ~20:37; `BUILD_STATUS.md`
   (shared/coordinate) written by B at 20:36:30. Maintainer decision needed on writers.
3. **pytest final-line capture anomaly** (§0.3) — cosmetic; costs exact counts.
4. **pip-audit not pinned** in requirements/pyproject (shared file — no action by me).
5. **Test-count discrepancy:** B's checkpoint claims `test_ai_reliability.py` has 14
   tests; current file has 9 `def test_` functions (OBSERVED). Reconcile or correct the
   checkpoint.
6. **LIVE Groq: NOT VERIFIED** (no key; check_provider makes no request — correct).
7. Gate1's single failure (B's A4 test) was resolved by B (gate2+ exit 0) — recorded,
   not hidden.

## 9. Integration requirements for Agent B

1. Fix the 9 typecheck errors (§4) and re-run `typecheck` + `lint` + `test` after the
   i18n changes (B edited `i18n.tsx` at 20:27:54, after my 20:26 vitest gate).
2. Academy lesson/quiz queries must filter `Language.en` (historical Hindi rows are
   retained but must NEVER be returned) — same pattern as `services/profile.py` L29/L38.
3. Any test touching AI guards must keep the autouse singleton-reset fixture pattern
   (`test_ai_reliability.py` L40–44 / `test_scan_explain.py` L27–35); do not remove.
4. Announce before writing shared docs (`PROGRESS.md`, `BUILD_STATUS.md`, README) —
   concurrent writers observed.
5. The scan-result "Learn from this scan" panel (A7) may need `scans.py`/`dashboard.py`
   coordination — those files are shared; ping the maintainer before editing.

## 10. Exact next steps

1. Maintainer confirms B finished → run the FINAL gate chain once: backend
   `ruff check .` + `pytest -q`; frontend `typecheck` + `lint` + `test`; Playwright if
   RAM/B allow (else record NOT RUN).
2. Reconcile PROGRESS.md/BUILD_STATUS.md writer ownership (§8.2).
3. Optionally pin pip-audit in a dev-requirements file (docs-only change; shared file —
   needs coordination).
4. Correct the 14-vs-9 test-count claim in the Sprint 2 Part 1 checkpoint (§8.5).
5. Commits remain **NO** until the maintainer explicitly authorizes.

## 11. Feature table (current, honest)

| Features | Status | Basis |
| --- | --- | --- |
| 1–5 Dashboard/workspace/profile/activity/search | IMPLEMENTED (prior sprints; suite runs this session green; not independently re-audited by me) | suite exit-0 runs |
| 6–13 Message intelligence | IMPLEMENTED (detection tests + corpus green) | my corpus run + suite |
| 14–20 URL intelligence | IMPLEMENTED; **19 PARTIAL** (no live reputation provider — honest Unavailable state) | BUILD_STATUS L52 + suite |
| 21–26 Evidence/explainability | IMPLEMENTED; **25 AI explanation: core mock-verified + H2 guards complete; LIVE NOT VERIFIED** | my reads + suite + check_provider |
| 27–32 Academy (Part 2) | **IN PROGRESS (Agent B)** — backend core + frontend mid-build; typecheck failures pending | §4 observations |
| 33–37 Community/moderation | PLACEHOLDER (Phase 5 — out of scope) | prior reports |
| 38 Privacy & Security Centre | IMPLEMENTED (incl. deletion-password tests) | test_privacy.py |
| 39 Live threat intel | NOT STARTED (Phase 5 — out of scope) | prior reports |

---

*Report by OpenCode A (Core Engineering). No commits made. No secrets read or exposed.
No Academy file modified. No destructive operation performed. Stopping here as
instructed — awaiting maintainer direction.*
