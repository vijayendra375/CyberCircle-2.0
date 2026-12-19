# BUILD STATUS — CyberCircle 2.0

Honest, up-to-date record of progress. Updated whenever work lands or
requirements change. **No feature is marked complete without test evidence**
(AGENTS.md §11).

Last updated: 2026-12-19 (Phase 1 — Prompt 2).

---

## Phase overview

| Phase | Scope | Status |
| --- | --- | --- |
| Prompt 1 | Architecture, AGENTS.md, six docs, dependency verification | ✅ **Complete** |
| Phase 1 (Prompt 2) | Features 1–5, 38 — foundation platform | ✅ **Delivered** (see per-feature partials below) |
| Phase 2 (Prompt 3) | Features 6–20 — message & URL intelligence | ⬜ Not started |
| Phase 3 (Prompt 4) | Features 21–26 — evidence & explainable AI | ⬜ Not started |
| Phase 4 (Prompt 5) | Features 27–32 — Cyber Academy | ⬜ Not started |
| Phase 5 (Prompt 6) | Features 33–37, 39 — community & live intel | ⬜ Not started |
| Prompt 7 | Integration & end-to-end testing | ⬜ Not started |
| Prompt 8 | Security & reliability audit | ⬜ Not started |
| Prompt 9 | First reviewable release | ⬜ Not started |

## Feature status (39 features)

Statuses for the Phase 1 scope are evidence-backed. Features outside Phase 1 are
still `planned`; the frontend shows clearly labelled "Not built yet" pages for
their future routes.

| Module | Features | Status |
| --- | --- | --- |
| A — Dashboard/UX | 1 Smart Dashboard | ✅ complete |
| A — Dashboard/UX | 2 Unified Workspace | 🟡 partial — shell/nav/role-gated links done; moderation API enforcement lands with Phase 5 |
| A — Dashboard/UX | 3 Personal Safety Profile | 🟡 partial — profile editing + learning done; privacy controls editable on the Privacy Centre page, linked from the profile |
| A — Dashboard/UX | 4 Activity Timeline | ✅ complete |
| A — Dashboard/UX | 5 Global Search | 🟡 partial — lessons, own scans and published alerts; raw community reports join in Phase 5 |
| B — Message intelligence | 6–13 | ⬜ planned (Phase 2) |
| C — URL intelligence | 14–20 | ⬜ planned (Phase 2) |
| D — Evidence/explainability | 21–26 | ⬜ planned (Phase 3) |
| E — Cyber Academy | 27–32 | ⬜ planned (Phase 4) |
| F — Community radar | 33–37 | ⬜ planned (Phase 5) |
| G — Privacy centre | 38 Privacy & Security Centre | 🟡 partial — settings/export/delete/security guidance done; AI toggle's behavioral effect awaits the Phase 2 explain endpoint; retention cleanup is a manual CLI |
| H — Threat intelligence | 39 | ⬜ planned (Phase 5) |

### Why the partials are partial

- **Feature 2:** every module link exists (Dashboard, Scan Message, Scan URL,
  Compare, Academy, Community, Threats, Privacy, Profile, Activity, Search,
  Moderation). The Moderation link is hidden for non-moderators and the page
  refuses non-moderators, but there is no moderation API yet, so the "server
  rejects direct access" criterion is deferred to the Community/Moderation phase.
- **Feature 3:** display name and preferred language are editable with validation
  and take effect immediately; learning progress is shown. AI-explanation,
  community-sharing and retention preferences are editable in the Privacy Centre
  (linked from the profile), not duplicated on the profile form.
- **Feature 5:** search covers lesson titles/content, the user's own scans and
  published/unexpired alerts. Raw community reports are not searchable until the
  community module exists.
- **Feature 38:** preferences persist via `PUT /privacy`; export and full account
  deletion work and are audit-logged; account-security guidance is present. The
  AI-explanation toggle cannot yet change an explanation response because scan
  explanations are Phase 3. Retention cleanup is manual, not scheduled.

## Phase 1 deliverables (2026-12-19)

### Backend (`backend/`)

- FastAPI app factory, structured JSON logging with request IDs, error envelope,
  CORS, security headers, in-memory sliding-window rate limiter.
- SQLAlchemy models for users/sessions/audit logs, scans/message/URL/findings/
  evidence/risk assessments, lessons/quiz/progress, community reports/clusters/
  alerts, threat items, privacy settings.
- Alembic initial migration; idempotent synthetic seed (3 users, 14 lessons in
  English + Hindi, 6 quiz questions, 6 student scans, 7 reports / 2 clusters /
  2 verified alerts, 3 labelled threat samples).
- Endpoints: health, auth (register/login/logout/me), dashboard summary, profile
  (get/patch), activity (cursor pagination), search, scan detail (owner-only),
  privacy (get/put/export/delete).
- Retention cleanup CLI (`python -m app.db.cleanup`).
- Pytest suite: 111 tests (unit + integration), fresh seeded template database per
  test.

### Frontend (`frontend/`)

- Next.js App Router with `(auth)` and `(workspace)` route groups; shared
  `WorkspaceShell` with sidebar, topbar, mobile drawer, skip link, active-route
  highlighting, EN/हिं toggle and sign-out.
- Pages: dashboard `/`, login, register, activity, search, profile, privacy,
  scan detail `/scan/[id]`; clearly labelled placeholders for future modules.
- Typed API client with in-memory CSRF token, consistent error mapping, network
  error handling and abort support.
- Recharts weekly-activity and risk-mix charts with accessible legends and empty
  states.
- Vitest + Testing Library suite: 37 tests across API client, formatting, i18n
  parity, login, dashboard, activity pagination, profile editing and privacy
  deletion. Playwright smoke spec for desktop and mobile.

### Documentation

- `README.md` — Phase 1 setup, demo accounts, endpoints, tests, limitations.
- `docs/ARCHITECTURE.md` — synced with the implemented schema, endpoints and
  routes (see "Implementation deviations" below).
- `docs/FEATURE_SPECIFICATIONS.md` — Phase 1 feature statuses updated.
- `docs/DECISIONS.md` — D-017…D-022 record Phase 1 decisions.
- `.gitignore` — Python/Node/database/test-artifact/secret exclusions.

## Test evidence (commands actually run)

| Check | Command | Result |
| --- | --- | --- |
| Backend tests | `backend\.venv\Scripts\python.exe -m pytest` | **111 passed, 1 warning** (~30 s; warning: Starlette `httpx` deprecation) |
| Backend lint | `backend\.venv\Scripts\python.exe -m ruff check .` | **All checks passed** |
| Frontend typecheck | `cmd /c npm run typecheck` | **Clean** (`tsc --noEmit`) |
| Frontend lint | `cmd /c npx eslint .` | **0 errors, 0 warnings** (54 files) |
| Frontend unit/component | `cmd /c npm run test` | **8 files, 37 tests passed** |
| Frontend production build | `cmd /c npm run build` | **Success** — 17 routes compiled (Next.js 16.5.3, Turbopack) |
| Browser smoke (Playwright) | `cmd /c npm run e2e` | **4 passed** (46.6 s) — 2 tests × desktop Chromium + mobile-chromium (Pixel 7); Playwright starts backend + Next.js dev server automatically |

Playwright verification covers: sign-in (including the seeded student's Hindi
language preference being applied, then switching to English), dashboard stats
(`scans-30d = 6`), opening scan `#6` and seeing score `85` + findings, all 6
activity items, debounced search for "password" returning 1 scan and opening it,
Privacy Centre reachability and action buttons, sign-out, bad-credential error
alert, demo-account fill, the clearly labelled `Scan Message` placeholder, and
the EN/हिं toggle. Destructive account deletion is covered by backend integration
tests and a Vitest component test (confirm/cancel with mocked fetch), not by the
browser smoke test, to avoid deleting the seeded demo account.

## Implementation deviations from the Prompt 1 design

Recorded in `docs/DECISIONS.md` (D-017…D-022) and synced into
`docs/ARCHITECTURE.md`:

- Privacy endpoints are `GET /privacy`, `PUT /privacy`, `GET /privacy/export`
  and `POST /privacy/delete {confirm: true}` (not `DELETE /privacy/data`).
  Deletion removes the **whole account** plus data, and the audit entry stores a
  hashed email with `user_id = NULL`.
- Scan detail is `GET /scans/{id}` (owner-only; 404 for other users).
- Added columns: `users.preferred_language`, `url_scans.url_raw`,
  `risk_assessments.scoring_version` and `confidence_factors`,
  `community_reports.reporter_user_id`.
- Registration always assigns the `student` role; role changes are not exposed.
- Rate limiting applies to unsafe methods for auth/scan/community/quiz classes.
- Search excludes expired alerts and uses escaped `LIKE` matching.
- `/workspace` redirects to `/`; the shell is the `(workspace)` route group.
- Profile privacy preferences live in `privacy_settings` and are edited on the
  Privacy Centre page.

## Known limitations / open items (honest register)

1. **Scan engines are Phase 2.** The dashboard, activity, search and scan detail
   render real API responses, but scans themselves are synthetic seed rows. No
   message/URL analysis, comparison or evidence graph exists yet.
2. **Future modules are placeholders.** Academy, Community, Moderation and
   Threats show "Not built yet" pages; no API exists for them yet.
3. **i18n covers UI strings only** (English/Hindi). Seeded lessons exist in both
   languages; broader content/localization work is Phase 4.
4. **Retention cleanup is manual** (`python -m app.db.cleanup`), with no
   scheduler; cutoff uses 30-day months.
5. **Rate limiting is in-memory, single-process.** It resets on restart and does
   not coordinate across workers.
6. **NVIDIA, reputation and threat feeds are unconfigured.** Deterministic
   fallbacks are the demo path; no model ID or feed is invented.
7. **SQLite is single-writer.** PostgreSQL migration is documented via
   `DATABASE_URL` but not exercised.
8. **No commits, pushes or deployments.** The repository holds uncommitted
   working-tree changes awaiting user review/authorization.
9. **Bug register:** no confirmed defects in Phase 1 scope; any found during
   later phases will be recorded in `SECURITY_STANDARD.md`.

## Changelog

- **2026-12-19** — Phase 1 delivered: backend foundation + 111 passing tests,
  frontend workspace + 37 passing Vitest tests, Playwright smoke 4/4 passing
  (desktop + mobile), production build green (17 routes), typecheck/ESLint clean
  (54 files, 0 messages), `npm audit --omit=dev` 0 vulnerabilities, docs updated,
  demo data seeded. Features 1 and 4 complete; 2, 3, 5 and 38 partial with
  reasons above. No commit/push/deploy performed.
- **2026-12-19** — Prompt 1 complete: repository initialized at
  `C:\Users\Admin\Documents\cybercircle-2.0`, six docs + AGENTS.md + README +
  config templates created, dependency compatibility verified.
