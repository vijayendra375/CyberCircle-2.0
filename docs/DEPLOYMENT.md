# DEPLOYMENT — CyberCircle 2.0

Honest deployment guide. Every step marked **TESTED** was actually executed
in the local environment on 2026-12-19 (see the smoke-test notes at the
bottom). Steps marked **NOT VERIFIED** have not been exercised here and
must be validated by the operator before any real deployment.

The product is a demonstration application (SQLite, in-memory rate limiting
and quota guards). It is not designed for multi-node deployment as shipped.

---

## 1. Prerequisites

- Python 3.15+ (developed on 3.15.3) with the backend venv
  (`backend/.venv`), Node.js 20+ (developed on the repo's pinned toolchain).
- A strong, unique `SECRET_KEY` (64+ random characters). The application
  **refuses to start** with `ENVIRONMENT=production` when `SECRET_KEY` is
  the shipped development default, empty, or shorter than 32 characters
  (tested: the refusal message never contains the key value).

## 2. Configuration

Copy `.env.example` to `backend/.env` and fill in real values. Never commit
`.env`. Key variables:

| Variable | Notes |
| --- | --- |
| `DATABASE_URL` | SQLite file for local/demo; absolute path in deployments |
| `SECRET_KEY` | Required strong value in production (guard enforced) |
| `CORS_ORIGINS` | Comma-separated browser origins |
| `SESSION_COOKIE_SECURE` | Forced to `true` when `ENVIRONMENT=production` (config validator) |
| `TRUSTED_PROXY` | `true` ONLY behind a trusted proxy; then `X-Forwarded-For` is honoured for rate limiting |
| `GROQ_API_KEY` / `GROQ_MODEL` | Optional; empty ⇒ deterministic fallbacks, `ai_status=unconfigured` |
| `AI_DAILY_REQUEST_LIMIT` / `AI_USER_HOURLY_LIMIT` | Optional AI quota caps; **in-memory only** — they reset on restart and do not work across workers (D-028) |

### SameSite=Lax session cookie — consequence

Sessions use `HttpOnly`, `SameSite=Lax`, `Secure` (in production). **If the
API is served from a different registrable domain than the frontend**
(e.g. frontend `app.example.com`, API `api.example.org`), the browser will
not send the session cookie on cross-site fetches: login, CSRF and every
authenticated call will fail. Deploy the frontend and API on the **same
registrable domain** (e.g. `example.com` + `api.example.com` is still
cross-site for cookies under Lax unless they share `example.com`; the safe
pattern is same-origin serving or a shared parent domain with careful
testing), or change the authentication design. This was assessed by code
review, **NOT VERIFIED** against a live cross-domain setup.

## 3. Database migrations

```
cd backend
.venv\Scripts\python.exe -m alembic upgrade head
```

TESTED: against a fresh empty SQLite file this applies `d172a79bf6a0`
(initial schema) then `a1b2c3d4e5f6` (ai_explanation_text) and reports
`a1b2c3d4e5f6 (head)`. The dev database has never been downgraded; never
run `alembic downgrade` without a backup and maintainer approval.

Seeding (`python -m app.db.seed`) is **development/demo only**: it refuses
to run with `ENVIRONMENT=production` (tested in `tests/unit/test_seed_guard.py`).

## 4. Backend startup

```
cd backend
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

TESTED (production-mode smoke test, 2026-12-19, throwaway DB in a temp
directory, since removed):

- `ENVIRONMENT=production` + default/weak/empty `SECRET_KEY` → the app
  refuses to start with a clear error; the key value is never printed.
- `ENVIRONMENT=production` + strong key → uvicorn starts;
  `GET /api/v1/health` → `200 {"status":"ok",...}`;
  `GET /docs` → `404` (interactive docs are disabled in production by
  `main.py`; this is intended).

NOT VERIFIED: running behind a reverse proxy (nginx/Caddy/Traefik), TLS
termination, `--workers` > 1 (rate limiting, breaker and AI caps are
in-memory per process — D-005/D-028), process managers (systemd/PM2/
Docker), container images.

## 5. Frontend

```
cd frontend
cmd /c npm ci
cmd /c npm run build
cmd /c npm start
```

TESTED: `npm run build` succeeds (re-run as part of this sprint's gate).
NOT VERIFIED: `npm start` under production load, behind a proxy, with
`NEXT_PUBLIC_API_BASE_URL` pointing at a same-origin API path.

Environment at build time:

- `NEXT_PUBLIC_DEMO_MODE` must be **unset or not "true"** in real
  deployments; only then are the demo credentials hidden from the login
  page (tested in `tests/login.test.tsx`).
- `NEXT_PUBLIC_API_BASE_URL` should point at the API. The report-only CSP
  in `next.config.ts` allows `connect-src 'self'` plus the localhost dev
  API origins; a same-origin production API needs no CSP change.

## 6. Security headers

Set by `next.config.ts` (frontend) and `SecurityHeadersMiddleware`
(backend): `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`,
`Referrer-Policy: strict-origin-when-cross-origin`, a restrictive
`Permissions-Policy`, and a `Content-Security-Policy-Report-Only` (D-027:
report-only until a nonce-based policy exists). Flip to enforcing CSP only
after a clean violation report.

## 7. Retention and maintenance

- Session purge and retention cleanup run via
  `python -m app.maintenance.purge` (deletes expired sessions and scans
  older than each user's `retention_months`). It is **run by the
  maintainer** — there is no scheduler in this build. The UI/docs therefore
  state retention is enforced only when this command is invoked.
- Backup: copy the SQLite file (see `docs/BACKUP_RESTORE.md` for the
  restore drill). Never delete the live `.db`.

## 8. AI provider (optional)

The app is fully functional without an Groq key (deterministic
explanations, `ai_status=unconfigured`). With a key: quota caps
(`AI_DAILY_REQUEST_LIMIT`, `AI_USER_HOURLY_LIMIT`), a circuit breaker
(3 consecutive failures ⇒ 60 s pause) and jittered backoff apply. All
guard state is in-memory (D-028). A live provider call has **NOT BEEN
VERIFIED** in this repository's sessions (no key configured; the
`python -m app.ai.check_provider` helper prints NOT VERIFIED without a
key and makes no request in that case).

## 9. Release gates (honest status)

| Gate | Status |
| --- | --- |
| HTTPS in production | NOT VERIFIED (no deployment performed) |
| Multi-worker correctness | NOT VERIFIED (known in-memory limitations) |
| Monitoring/alerting | NOT VERIFIED (request logs exist; no metrics) |
| Rollback procedure | NOT VERIFIED (migrations are additive; no tested downgrade path) |
| Moderation/safeguarding (Phase 5) | NOT STARTED |