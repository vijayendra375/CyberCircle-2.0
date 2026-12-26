# TESTING STRATEGY — CyberCircle 2.0

Status: **plan of record (Prompt 1), executed through Phase 2 (M0–M3).**
Current suites: backend pytest (unit + integration), frontend Vitest,
Playwright (desktop + mobile), Ruff/ESLint/tsc, and the synthetic evaluation
harness (`python -m app.evaluation`). This document defines what is tested,
how, with what data, and what "passing" means. **English-only (D-024):** the
Hindi dataset/language rows below are historical; the active product and
fixtures are English.

---

## 1. Test pyramid

| Layer | Tool | Location | Scope |
| --- | --- | --- | --- |
| Unit (backend) | Pytest | `backend/tests/unit/` | Detection rules, scoring math, redaction, clustering, schema validation, template explanations — pure functions, no I/O |
| Integration (backend) | Pytest + FastAPI TestClient/httpx ASGI + temp SQLite | `backend/tests/integration/` | Every endpoint: validation, authz, persistence, error envelope, rate limits |
| Security tests | Pytest | `backend/tests/security/` | Authz matrix, CSRF, injection payloads, oversize inputs, audit-log expectations, no-URL-fetch invariant |
| Unit/component (frontend) | Vitest + Testing Library | `frontend/tests/` | Components: states (loading/empty/error/success), i18n, graph data mapping, forms |
| Browser/E2E | Playwright | `frontend/e2e/` | Primary workflows per phase + responsive viewports (mobile 390 px, desktop 1280 px) |
| Lint/static | Ruff (Python), ESLint + tsc (frontend) | CI-local commands | Style, types, banned patterns (raw SQL, `any`, `dangerouslySetInnerHTML` outside allowlist) |

Regression rule: every bug fix adds a regression test reproducing the bug first
(red → green), recorded in the bug register.

## 2. Test data strategy (synthetic only)

- **Location:** `backend/tests/data/` (labelled dataset) and
  `backend/app/db/seed.py` (demo seeds). All fictional.
- **Labelled detection dataset (Phase 2 actual):**
  `messages_en.json` (14 legitimate / 14 suspicious / 7 ambiguous, incl.
  security-warning and obfuscation cases) and `urls.json` (6 / 10 / 4).
  Each sample: `{id, bucket, text|url, expected_categories[], note}`.
  The original ≥60-per-bucket-language target is **not yet met** and is
  recorded as a limitation in `BUILD_STATUS.md`; metrics from this set are
  regression indicators, never accuracy claims (`tests/data/README.md`).
  The Hindi message fixture set was removed with the English-only directive
  (D-024); historical Hindi seed rows remain in the database, inert.
- **Privacy invariant:** dataset contains no real phone numbers, emails, domains
  in use, or account identifiers. Brands appear only as official spellings for
  lookalike education. A test scans the dataset for PII patterns and fails on
  violations.
- **Fixtures:** `conftest.py` provides app+temp-DB factory, authenticated client
  fixtures per role (student/parent/teacher/moderator/admin), and seeded demo
  scans/lessons/reports factories.

## 3. Scenario matrix (must be covered by the time each phase closes)

From the master reliability requirements — each row maps to at least one named
test:

| Scenario | Layer | Phase |
| --- | --- | --- |
| Empty input (message/URL/search) | integration | 1–2 |
| Malformed input (bad JSON, wrong types, wrong enums) | integration | 1 |
| Very long message (10 000 chars boundary + over) | integration/unit | 2 |
| English samples | unit/dataset | 2 ✅ |
| ~~Hindi samples (Devanagari, mixed script)~~ | — | superseded by D-024 (English-only); historical rows retained inert |
| Ambiguous messages (confidence behavior, unknowns shown) | unit/e2e | 2 ✅ |
| False positives / false negatives measured (precision, recall, FPR) | `python -m app.evaluation` report | 2 ✅ |
| Legitimate security warnings (safety-context guard, contradictory evidence) | unit/integration | 2 ✅ |
| Obfuscation: zero-width, digit substitution, character splitting; original-span evidence | unit | 2 ✅ |
| Malformed/unusual URLs (no scheme, ports, userinfo, IP literals, huge paths) | unit | 2 |
| Unicode/IDN/homograph URLs, RTL overrides, zero-width chars | unit/security | 2 |
| Missing reputation data (unconfigured, timeout, 429) | integration (mocked httpx) | 2 |
| Groq outage/timeout/malformed output/injection payload | integration (mocked) + e2e fallback | 3 |
| Database failure (locked/corrupt → graceful 5xx, no stack trace leak) | integration | 1, 8 |
| Unauthorized access (wrong role, other user's resource, no session) | integration/security | 1 |
| CSRF missing/wrong token | integration | 1 |
| Rate limit exceeded → 429 + Retry-After, recovery | integration | 1 |
| Mobile (390 px) and desktop (1280 px) layouts for every page | Playwright | every phase |
| Duplicate/spam community reports → clustering | unit/integration | 5 |
| PII in community submission → redacted before storage | unit/security | 5 |
| Moderation authz (student tries moderator endpoint) | integration | 5 |
| Threat feed unavailable/403/timeout/malformed → unavailable state | integration (mocked) | 5 |
| Feed freshness labeling (fresh/stale/unknown) | unit | 5 |
| Score breakdown sums to risk_score (property test) | unit | 3 |
| Evidence graph renders for zero-finding scans | Vitest/Playwright | 3 |
| Quiz adaptive selection + progress persistence | unit/integration | 4 |
| Search injection attempts (`' OR 1--`, `%` wildcards) | security | 1 |

## 4. Commands (local; CI wiring optional in Phase 7)

```powershell
# Backend (from backend/, venv python)
.\.venv\Scripts\python.exe -m pytest -q                 # all backend tests
.\.venv\Scripts\python.exe -m pytest tests/unit -q      # layer subset
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m app.evaluation            # synthetic detection eval (M3)
cmd /c pip audit                                         # dependency vulns (Phase gates)

# Frontend (from frontend/)
cmd /c npm run lint          # eslint + tsc --noEmit
cmd /c npm run test          # vitest run
cmd /c npx playwright test   # e2e (needs: cmd /c npx playwright install)
cmd /c npm audit             # dependency vulns (Phase gates)
```

## 5. Metrics and honesty rules

- **Phase 2 detection metrics (actual):** `python -m app.evaluation` reports
  totals, expected-vs-observed labels, the binary confusion matrix,
  precision/recall/FPR, per-category recall and ambiguous-bucket behaviour,
  with hard regression guards (recall ≥ 0.99, scored FPR ≤ 0.10 — the command
  exits non-zero on guard failure). The ambiguous bucket is evaluated on
  confidence/level behaviour, not binary correctness. Latest run is recorded
  in `BUILD_STATUS.md`. Numbers come from a small hand-crafted SYNTHETIC set
  and are reported as regression indicators — never as real-world accuracy —
  even when unflattering.
- **Coverage:** aspirational targets — detection/rules engine ≥ 90% line
  coverage, API layer ≥ 80%, overall reported honestly per phase (never used as
  a completeness claim by itself).
- **E2E scope:** Playwright covers primary workflows only (not exhaustive UI
  exploration); flaky tests are fixed or quarantined with a bug-register entry,
  never silently deleted.
- **No fake greens:** tests may not be skipped/xfailed to "pass" a phase; any
  skip requires a reason in the bug register.

## 6. Environments

- **Dev/test:** local Windows; SQLite temp files per test session (no shared DB
  state); mocked external HTTP (httpx MockTransport / respx-style fixtures) —
  the test suite never calls Groq, reputation services or real feeds.
- **Demo seed:** `backend/app/db/seed.py` creates clearly-labeled synthetic demo
  accounts (student, moderator), demo scans, lessons and community reports;
  seeding is idempotent and reversible (`--reset` flag).
