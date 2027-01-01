> **Release status (1 January 2027):** PR #10 is merged at `96408f74a4b733beb860e27c92fdda99abe67f28`. Exact-head CI passed: 1,016 backend tests passed (1 skipped), PostgreSQL migration test passed, Ruff passed, 166 frontend tests passed, 12 Playwright smoke tests passed, and Gitleaks passed. The frontend and backend production deployments were built from this commit; frontend routes returned HTTP 200 and backend deep health returned HTTP 200 with database status `ok`. This is verified deployment/CI evidence, not a security certification or proof of real-world detection accuracy. Remaining gates include an independent held-out detection benchmark, independent penetration testing, a production backup/restore drill, complete live user-journey verification, and dependency-warning remediation.

# CyberCircle 2.0

**Spot the warning signs. Understand the risk. Stay safer online.**

CyberCircle 2.0 is an educational digital-safety application that helps students examine suspicious messages and URL strings, understand the warning signs, and learn safer online habits.

<sub><a href="https://cybercircle-frontend.vercel.app">Open the live application</a> · <a href="https://cybercircle-backend.vercel.app">Backend service</a> · <a href="https://github.com/vijayendra375/CyberCircle-2.0">Source repository</a></sub>

## Project status — 1 January 2027

**Release status: deployed, with assurance work still open.** The current `main` commit is `96408f74a4b733beb860e27c92fdda99abe67f28`. PR #10 merged after all four exact-head CI jobs passed. Vercel built the frontend and backend from this same commit. The frontend root, demo and scan routes returned HTTP 200 in deployment smoke checks; backend `/api/v1/health/deep` returned HTTP 200 with `database: ok` and the matching commit SHA.

### Verified evidence
- Backend: **1,016 passed, 1 skipped**; PostgreSQL migration integration test passed; Ruff passed; Python dependency audit reported no known vulnerabilities.
- Frontend: **166 tests passed**; ESLint, TypeScript and production build passed.
- Browser smoke: **12/12 Playwright tests passed**.
- Secret scanning: Gitleaks passed.
- Production database Alembic revision: `f5a6b7c8d9e0`.
- Current production frontend and backend deployment source commit: `96408f74a4b733beb860e27c92fdda99abe67f28`.

### Remaining assurance work
- No independently labelled, adjudicated holdout dataset exists. Real-world precision, recall, false-positive rate and 90%+ accuracy are therefore **not established**.
- No independent penetration test or external security certification has been completed.
- CI backup/restore tests use disposable PostgreSQL. A separately documented production backup-and-isolated-restore drill remains unverified.
- The current audit did not complete the full live signup → verification → login → scan → logout journey against the new deployment. The user previously reported Gmail SMTP and verification/reset working; this is user-reported evidence, not a fresh independent end-to-end run.
- Frontend npm audit reports **two moderate transitive minimatch-related advisories**. CI is configured with `--audit-level=high`, so the job passes while these moderate findings remain. The install also reports ESLint 10 peer-range warnings from plugins that declare support only through ESLint 9. These dependency warnings need a lockfile-safe remediation and a fresh CI run.
- No reputation provider is configured. URL detection parses strings only and never fetches, resolves, visits or probes submitted URLs.

### Release interpretation
The exact-head code CI and deployment health checks are green. This does **not** justify a 90+ detection or security score. Scores must be based on independent evaluation and explicit denominators. Do not claim independent security certification or complete production assurance until the remaining gates above are closed.

## What it does

- **Message analysis:** deterministic rules identify wording patterns such as urgency, authority impersonation, credential requests, payment pressure and selected scam archetypes.
- **URL analysis:** parses URL strings for suspicious structure, brand lookalikes, Unicode homographs and known shorteners. The detector never visits, fetches, resolves or probes submitted URLs.
- **Explainable results:** findings expose rule IDs, evidence and limitations. Optional AI explains existing evidence; it does not set scores or make authentication/authorization decisions.
- **Learning:** Cyber Academy lessons, quizzes and scenario challenges teach practical digital-safety concepts.
- **Student safety tools:** account sessions, privacy controls, activity history, community reports and moderation features.

## Important safety and accuracy limits

- A **low risk score is not proof that a message or URL is safe or legitimate**. It means the current rules found few indicators.
- Heuristic findings are warning signs, not a verified attribution of a sender, bank, website or person.
- External domain-reputation lookup is not configured. A well-formed URL can still be malicious.
- The optional AI provider is **Groq only**. It provides a secondary explanation; deterministic findings remain authoritative and Groq cannot lower the risk result. NVIDIA and OpenAI are not configured as app providers. If no valid Groq key/model is configured, deterministic explanations remain available.
- The product is English-only.
- Demo examples and reserved `.example` domains are synthetic. Do not submit real passwords, OTPs, private messages or sensitive student information.
- SMTP delivery, the complete live signup → verification → login → scan journey, and independent penetration testing have not been independently verified in this review.
- Production HTTP rate limits, login lockouts and AI quota reservations use atomic PostgreSQL-backed counters shared across application instances. This does not establish that every other process-local control is horizontally shared; keep deployment topology conservative until the remaining runtime state is audited.

## Architecture

```text
Browser
  └── Next.js 16 / React 19 / TypeScript
        └── FastAPI backend
              ├── Deterministic message and URL detection
              ├── Session, CSRF and authorization controls
              ├── SQLAlchemy + Alembic persistence
              └── Optional Groq explanations / Safety Assistant
```

The AI layer is downstream of deterministic detection. Submitted URLs are treated as untrusted strings and are never fetched by the detection engine.

## Technology

| Layer | Technology |
|---|---|
| Frontend | Next.js 16 App Router, React 19, TypeScript, Tailwind CSS v4 |
| Backend | FastAPI, Pydantic, SQLAlchemy, Alembic |
| Database | SQLAlchemy/Alembic; local default is SQLite |
| Optional AI | Groq API, server-side only |
| Quality | Pytest, Vitest, Playwright, Ruff, ESLint, TypeScript |

**Deployment note:** the local default database is SQLite. Before claiming production persistence, verify that the deployed `DATABASE_URL` points to a persistent managed database and that migrations, backups and access controls are configured. Do not assume that the local default is suitable for a multi-instance serverless deployment.

## Run locally (Windows PowerShell)

Prerequisites: Git, Node.js 24.x (pinned by `frontend/package.json`), and Python 3.12 or newer as supported by the backend dependencies. From the repository root:

### Backend

```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
Copy-Item ..\.env.example .env
# Set a unique SECRET_KEY. GROQ_API_KEY and GROQ_MODEL are optional.
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m app.db.seed
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### Frontend (open a second PowerShell window)

```powershell
cd frontend
npm.cmd ci
npm.cmd run dev
```

Open http://localhost:3000. The backend API defaults to http://127.0.0.1:8000/api/v1. Configure `CORS_ORIGINS` and `NEXT_PUBLIC_API_BASE_URL` as needed for local development.

Never commit `.env`, API keys, private credentials, local database files, backups or real user data. `.env.example` must contain placeholders only.

## Tests and release evidence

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

- [Testing strategy](docs/TESTING_STRATEGY.md)
- [Detection evaluation protocol](docs/DETECTION_EVALUATION_PROTOCOL.md)
- [Scoring methodology](docs/SCORING.md)
- [Demo script](docs/DEMO_SCRIPT.md)
- [Judge Q&A](docs/JUDGE_QA.md)
- [Independent review brief](docs/CLAUDE_RATING_BRIEF.md)
- [Release verification](docs/RELEASE_VERIFICATION_2026-12-24.md)

The evaluation protocol requires a separate holdout set, benign controls, per-archetype precision/recall and disclosed sample counts. A passing unit-test suite is not a real-world accuracy benchmark.

## Deployment and security

Read [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) before deploying. Production requires HTTPS, a strong unique server-side `SECRET_KEY`, correct CORS/API origins, secure session cookies, verified email configuration, database migrations and backups. Never expose provider keys through `NEXT_PUBLIC_*` variables.

Production HTTP rate limits, login lockouts and AI quota reservations use shared PostgreSQL-backed atomic counters. Other process-local state and serverless lifecycle behavior still require review before horizontal scaling. Test the real production signup, email verification, login, scanning and mobile flows in an isolated test account before describing the deployment as end-to-end verified.

## Further documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Feature specifications](docs/FEATURE_SPECIFICATIONS.md)
- [Security standard](docs/SECURITY_STANDARD.md)
- [Build status](docs/BUILD_STATUS.md)
- [Deployment guide](docs/DEPLOYMENT.md)
- [Backup and restore](docs/BACKUP_RESTORE.md)
- [Cyber Academy](docs/ACADEMY.md)
