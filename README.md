# CyberCircle 2.0

**Spot the warning signs. Understand the risk. Stay safer online.**

CyberCircle 2.0 is a defensive, educational student digital-safety application. It helps users examine suspicious messages and URL strings, understand deterministic warning indicators, learn cybersecurity fundamentals, and access educational safety guidance.

> **Release status (2026-12-24):** Phases 1–5 and Feature 40 have been implemented. Agent A's latest integration report records 707 backend tests passing and a live Groq Safety Assistant request returning HTTP 200 with a real answer. These are agent-reported test results, not an independent security certification or proof of production readiness. See [docs/RELEASE_VERIFICATION_2026-12-24.md](docs/RELEASE_VERIFICATION_2026-12-24.md) for the dated release evidence, [docs/BUILD_STATUS.md](docs/BUILD_STATUS.md) for historical phase detail, and [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for deployment requirements.

## Safety and architecture

- Defensive and educational only; not an offensive security tool.
- Message and URL analysis uses deterministic rules. Submitted URLs are never automatically visited, fetched, resolved, or executed.
- Groq is the configured optional AI provider. AI explains evidence or provides educational guidance; it must not change deterministic scores, findings, permissions, or authorization decisions.
- Context is redacted before external AI requests; strict response validation and deterministic fallback are used.
- English-only interface.
- Demo examples and reserved `.example` domains are synthetic. Do not enter real passwords, OTPs, private messages, or sensitive student information.

## Main capabilities

- Account sessions, dashboard, activity timeline, profile, search and privacy controls.
- Deterministic message scanning and URL-string analysis, comparisons, evidence and explainable risk scoring.
- Optional Groq-backed explanations and the Safety Assistant (Feature 40).
- Cyber Academy lessons, quizzes and scenario challenges.
- Community reports, verified-alert feed, role-enforced moderation and threat-intelligence status.

Feature availability and known limitations are recorded in [docs/BUILD_STATUS.md](docs/BUILD_STATUS.md). External reputation lookup is not configured; threat-feed content may be synthetic/sample; SMTP delivery has not been live-verified; rate limiting and AI quotas are in-memory/single-process; no independent penetration test has been performed.

## Tech stack

- Frontend: Next.js 16 App Router, React 19, TypeScript, Tailwind CSS v4.
- Backend: FastAPI, Pydantic, SQLAlchemy, Alembic.
- Database: SQLite in the current demonstration configuration.
- AI: optional Groq API, server-side only.
- Tests: Pytest, Vitest, Playwright, Ruff and ESLint.

## Run locally (Windows PowerShell)

Prerequisites: Python version supported by the backend dependencies, Node.js 20+, and Git. From the repository root:

### Backend

```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
Copy-Item ..\.env.example .env
# Set a unique SECRET_KEY and optional GROQ_API_KEY / GROQ_MODEL in backend\.env.
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m app.db.seed
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### Frontend (new PowerShell window)

```powershell
cd frontend
npm.cmd ci
npm.cmd run dev
```

Open http://localhost:3000. The backend API defaults to http://127.0.0.1:8000/api/v1. Configure `CORS_ORIGINS` and `NEXT_PUBLIC_API_BASE_URL` as needed for local development.

Never commit `.env`, API keys, private credentials, local database files, backups, or real user data. `.env.example` is a template only; verify it contains placeholders before publishing.

## Tests

Backend (from `backend/`):

```powershell
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m pytest
```

Frontend (from `frontend/`):

```powershell
npm.cmd run typecheck
npm.cmd run lint
npm.cmd run test
npm.cmd run build
```

See [docs/TESTING_STRATEGY.md](docs/TESTING_STRATEGY.md) for the wider test approach.

## Deployment

Read [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) before deploying. Important: the current backend uses SQLite and in-memory rate-limit/AI-quota state. A host must provide persistent storage mounted at the configured database path, and the app should run as a single backend process unless those state mechanisms are redesigned. Cross-origin session-cookie behaviour must be tested with the actual production domains; prefer same-origin routing or a carefully verified same-site arrangement.

Production requires a strong unique `SECRET_KEY`, HTTPS, correct CORS/API origins, secure cookies, server-side Groq credentials (if enabled), database migrations and backups. Never expose provider keys through `NEXT_PUBLIC_*` variables.

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Feature specifications](docs/FEATURE_SPECIFICATIONS.md)
- [Security standard](docs/SECURITY_STANDARD.md)
- [Build status and evidence](docs/BUILD_STATUS.md)
- [Scoring methodology](docs/SCORING.md)
- [Deployment guide](docs/DEPLOYMENT.md)
- [Backup and restore](docs/BACKUP_RESTORE.md)
- [Cyber Academy](docs/ACADEMY.md)
