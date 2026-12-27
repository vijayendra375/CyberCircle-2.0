> **Release status (27 Dec 2026):** Release code commit `e0a40f21364d09715069d28841440b70765013ed`; latest code CI run [#304 passed](https://github.com/vijayendra375/CyberCircle-2.0/actions/runs/52140018391). The current branch also contains documentation synchronization commits; the newest branch-head CI run is tracked separately. **Production release remains on HOLD:** production schema migration, real backup/restore, live SMTP/auth journey, exact-head Vercel deployment, independent detector benchmark, and independent penetration testing are not verified. PR [#8](https://github.com/vijayendra375/CyberCircle-2.0/pull/8) remains draft and unmerged. CI success is not production readiness.

# CyberCircle 2.0

**Spot the warning signs. Understand the risk. Stay safer online.**

CyberCircle 2.0 is an educational digital-safety application that helps students examine suspicious messages and URL strings, understand the warning signs, and learn safer online habits.

<sub><a href="https://cybercircle-frontend.vercel.app">Open the live application</a> · <a href="https://cybercircle-backend.vercel.app">Backend service</a> · <a href="https://github.com/vijayendra375/CyberCircle-2.0">Source repository</a></sub>

## Project status — 27 December 2026

**Release status: NOT VERIFIED.** The current hardening branch is `gate1/release-hardening-2026-12-26`; its latest verified CI run is recorded separately. The most recently inspected Vercel production frontend and backend deployments reference different commits. The hardening branch has not been merged to `main`, and no production deployment or database migration is authorized by this status. A READY deployment artifact is not proof that the live aliases, database schema, email delivery, authentication, scans and AI integration work end to end.

The latest code CI run [#304](https://github.com/vijayendra375/CyberCircle-2.0/actions/runs/52140018391) passed on code commit `e0a40f2`: **845 backend tests passed, 1 skipped**, PostgreSQL migration and disposable backup/restore checks passed, all frontend checks/build passed, and **12/12 Playwright browser tests passed**. Gitleaks and Python/frontend dependency audits also passed. The current branch head includes a review-brief documentation update; its branch-head CI is being rerun. This is CI evidence, not an independent security certification or production verification. See [build status](docs/BUILD_STATUS.md), [release verification](docs/RELEASE_VERIFICATION_2026-12-24.md), [deployment guide](docs/DEPLOYMENT.md), and [independent review brief](docs/CLAUDE_RATING_BRIEF.md).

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
.\.venv\Scripts\python.exe -m ruff check app tests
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
