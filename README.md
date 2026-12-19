# CyberCircle 2.0

**Spot the warning signs. Understand the risk. Stay safer online.**

An AI-assisted student digital safety intelligence platform. CyberCircle 2.0 helps
students, parents, teachers and school communities recognize suspicious messages and
links, understand the evidence behind a risk assessment, learn cybersecurity
fundamentals, and benefit from responsibly moderated community intelligence.

> **Status: Phase 1 (Prompt 2) complete.** Features 1–5 and 38 are implemented:
> authentication, dashboard, workspace navigation, profile, activity timeline,
> global search and the Privacy & Security Centre. Scan analysis itself (message/URL
> engines), the Academy, Community Radar and Threat Intelligence are Phase 2–5 and
> currently appear as clearly labelled "not built yet" pages. See
> [`docs/BUILD_STATUS.md`](docs/BUILD_STATUS.md) for per-feature status and test
> evidence.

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
| [`docs/DECISIONS.md`](docs/DECISIONS.md) | Architecture decision records (D-001…D-022) |

## Tech stack (non-negotiable)

- **Frontend:** Next.js 16 (App Router), React 19, TypeScript, Tailwind CSS v4,
  Recharts, React Flow
- **Backend:** Python 3.15, FastAPI, Pydantic v2, SQLAlchemy 2.x, Alembic, SQLite (dev)
- **AI:** NVIDIA API only (optional; deterministic fallback when unavailable)
- **Quality:** Ruff (Python), ESLint (frontend), Pytest, Vitest, Playwright

## Running locally

Prerequisites: Python 3.15 (`C:\Python315` on this machine), Node ≥ 20.9,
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

## What Phase 1 includes

- **Auth** — register/login/logout, server-side sessions (`HttpOnly` cookie),
  CSRF double-submit header, rate limiting, role-based access control.
- **Dashboard** (`/`) — 7/30-day scan counts, average risk, recent scans, active
  alerts, weekly activity and risk-mix charts, learning progress.
- **Workspace shell** — persistent sidebar/topbar, mobile drawer, active-route
  highlighting, keyboard/skip-link support, EN/हिं language toggle.
- **Profile** (`/profile`) — display name and preferred language editing with
  server-side validation, learning summary, account and privacy overview.
- **Activity timeline** (`/activity`) — cursor-paginated scan history, load-more,
  empty/error states, links to scan results.
- **Global search** (`/search`) — debounced, typed results across lessons, the
  user's scans and published alerts; safe LIKE escaping.
- **Scan result** (`/scan/[id]`) — owner-only detail view with risk assessment,
  findings and evidence. Scans are seeded; the scan engines arrive in Phase 2.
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
database.

## Known limitations (honest register)

- **Scan engines are not implemented yet.** Phase 1 renders seeded scan results and
  evidence only; message/URL scanning, comparison and AI explanations are Phase 2–3.
- **Academy, Community Radar, Moderation and Threat Intelligence are placeholders**
  ("Not built yet") until Phases 4–5. The moderation page is role-gated in the UI;
  the API will enforce it when the module lands.
- **i18n covers UI strings only** (English and Hindi). Lesson content is seeded in
  both languages; broader content translation is Phase 4.
- **Retention cleanup is a manual CLI**, not a scheduler.
- **Rate limiting is in-memory and single-process**; it resets on restart and does
  not coordinate across workers. Adequate for the demo, documented for production.
- **NVIDIA, reputation and threat feeds are not active.** No API keys are
  configured; deterministic fallbacks are the demo path. No model ID is invented.
- **SQLite single-writer** database; PostgreSQL migration is a documented future
  step via `DATABASE_URL`.
- **No commits, pushes or deployments have been made.** The local Git repository
  contains only uncommitted working-tree changes awaiting review.
