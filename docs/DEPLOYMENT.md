# DEPLOYMENT — CyberCircle 2.0

This guide describes a cautious first public demonstration deployment. A successful build is not proof of production readiness. Record each operator check as PASS, FAIL, or NOT VERIFIED.

## 0. Important constraints before choosing a host

The committed application currently uses:

- FastAPI backend and Next.js 16 frontend.
- SQLite by default (`sqlite:///./cybercircle.db`).
- PostgreSQL-backed shared rate-limit and login-lockout counters in production; AI reliability guards are separate controls.
- Session cookies configured as HttpOnly and SameSite=Lax; Secure is forced in production.
- Optional Groq API calls from the backend only.
- Optional SMTP delivery; no live SMTP delivery has been verified.

Consequences:

1. **Persistent disk is mandatory for SQLite.** An ephemeral filesystem can erase the database on restart or redeploy. Attach a persistent volume and set an absolute `DATABASE_URL` path inside it.
2. **Keep one backend replica for the initial release.** Production HTTP rate limits, login lockouts and AI quota reservations use atomic PostgreSQL-backed counters shared across instances. A single replica remains the conservative starting point until all remaining process-local state, connection pooling and serverless lifecycle behavior are verified.
3. **Do not put frontend and API on unrelated sites.** SameSite=Lax cookies generally do not accompany cross-site fetches. Prefer same-origin routing (frontend reverse-proxies `/api/*` to the backend) or a verified same-site subdomain arrangement. Test login, CSRF and authenticated requests in a real browser.
4. **SQLite is suitable only for a small demonstration workload here.** Do not claim horizontally scalable or multi-tenant production infrastructure.
5. **Age and account eligibility matter.** Some hosting providers require account holders to be at least 16 or 18, and some require a payment method even on a free tier. Do not enter a false birth date or bypass eligibility. A parent/guardian must own and supervise any account where the provider requires an adult or older account holder, and must approve any payment method.

## 1. Hosting options to evaluate

These are options, not a guarantee of zero cost or eligibility. Recheck the provider's current terms, pricing, region availability and age requirements before creating an account.

- **Frontend:** Vercel has first-class Next.js deployment and Git-based builds. Its published terms require the account holder to be at least 16. Do not create an account if you do not meet that requirement; use a parent/guardian-managed account if they agree and the terms permit it. See https://vercel.com/docs/frameworks/full-stack/nextjs and https://vercel.com/legal/terms.
- **Backend:** Northflank currently advertises a free Sandbox with up to two services and one database, up to $20/month of included resource usage; its pricing page says a valid payment method is required. Confirm age eligibility and card requirements before proceeding. See https://northflank.com/pricing and its FastAPI guide at https://northflank.com/guides/how-to-deploy-a-fastapi-app.
- **Alternative backend platform:** Railway currently advertises a $0 Free plan with $5 monthly usage credit and no credit card, but services may sleep and resource limits are small. Confirm eligibility, persistence/volume support and whether the app fits within the limits. See https://docs.railway.com/pricing/free-plan.
- **Database alternative:** Supabase Free currently includes a small Postgres database but pauses inactive projects after one week. The application is currently SQLite/SQLAlchemy; moving to hosted Postgres requires verifying the installed database driver, SQLAlchemy URL support, migrations and all SQLite-specific assumptions. Do not simply paste a Supabase URL and assume compatibility. See https://supabase.com/pricing.

For the least risky first deployment, keep the backend on a host with a persistent volume and a single replica. A split frontend/backend deployment is only acceptable after the session-cookie/CORS behaviour has been verified. A same-origin reverse proxy is preferable.

## 2. Prepare the GitHub branch

Repository: https://github.com/vijayendra375/CyberCircle-2.0
Deployment branch currently used: `phase-1-integration`.

Before connecting a host:

- Confirm the intended branch and latest commit.
- Confirm `.env`, `backend/.env`, `frontend/.env`, all database files (`*.db`, `*.sqlite*`), backups, logs, Playwright auth state and private exports are not tracked.
- Review the complete Git diff and GitHub file list for credentials, tokens, personal data and accidental local artifacts.
- Ensure `.env.example` contains placeholders only.
- Do not deploy from an unreviewed pull request or an unknown branch.

## 3. Backend service configuration

Set the backend service root directory to `backend` (or configure the build commands with that working directory).

Typical build/install command (confirm against the repository's actual dependency files and host runtime):

```sh
python -m pip install --upgrade pip
python -m pip install -e .
```

Start command:

```sh
uvicorn app.main:app --host 0.0.0.0 --port $PORT
```

Use the platform's provided port variable. Do not hardcode port 8000 in production. Configure exactly one replica/worker for this release.

Set these server-side environment variables in the host dashboard's secret/configuration panel:

| Variable | Required / purpose |
| --- | --- |
| `ENVIRONMENT` | `production` |
| `SECRET_KEY` | Required; unique random secret, at least 32 characters (use 64+ random characters) |
| `DATABASE_URL` | Absolute SQLite path on the mounted persistent volume, e.g. `sqlite:////data/cybercircle.db` if the volume is mounted at `/data` |
| `CORS_ORIGINS` | Exact trusted browser origin(s); no wildcard |
| `SESSION_COOKIE_SECURE` | Production config forces secure cookies; set true explicitly too |
| `GROQ_API_KEY` | Optional secret; only if enabling live AI |
| `GROQ_MODEL` | Optional model identifier approved for the account |
| `GROQ_BASE_URL` | Usually the configured Groq OpenAI-compatible endpoint |
| `AI_DAILY_REQUEST_LIMIT` | Optional daily AI quota cap; reserved in shared PostgreSQL storage |
| `AI_USER_HOURLY_LIMIT` | Optional per-user hourly AI quota cap; reserved in shared PostgreSQL storage |
| `SMTP_HOST/PORT/USER/PASSWORD/FROM/USE_TLS` | Only if a real SMTP provider is configured and tested |
| `TRUSTED_PROXY_CIDRS` | Optional comma-separated CIDRs for verified reverse-proxy hops only; leave empty to ignore X-Forwarded-For |

Never put `GROQ_API_KEY`, `SECRET_KEY`, SMTP passwords or database credentials in `NEXT_PUBLIC_*`, frontend build arguments, source files, logs or screenshots. Do not paste secrets into chat.

### Supabase PostgreSQL role separation

For the Supabase deployment, use the dedicated `cybercircle_runtime` login for
`DATABASE_URL`. It inherits only the `cybercircle_app` group role's application
DML privileges and RLS policies; it must not own tables or bypass RLS.

`MIGRATION_DATABASE_URL` is the separate schema-owner connection used only by
Alembic during an explicitly approved migration. Keep it in the operator's
private migration environment, not in the running Vercel backend environment.
Production Alembic commands refuse to run when this separate URL is absent.
The operator sets the runtime login password privately; never store it in the
repository or this document.

### Persistent volume and SQLite

1. Create and attach a persistent volume to the backend service.
2. Mount it at a fixed path such as `/data`.
3. Set `DATABASE_URL=sqlite:////data/cybercircle.db` (four slashes after `sqlite:` represent an absolute POSIX path).
4. Ensure the service user can read/write the mounted directory.
5. Keep one backend replica.
6. Configure a backup process before storing real user data. Verify a restore into a separate test database; never test restore over the live database.

If the platform does not provide persistent disk suitable for SQLite, stop and select a compatible persistent database strategy. Do not use an ephemeral local filesystem.

## 4. Database migration

Run migrations once, against the production database, before sending users to the app:

```sh
python -m alembic upgrade head
```

The working directory must be the backend root so the Alembic configuration and environment load correctly. Verify the reported revision is the repository's current head. Do not run seed/reset commands in production. Do not run `alembic downgrade` as a deployment troubleshooting shortcut.

Take a backup before schema changes. The existing local SQLite database is not automatically uploaded by Git (and should not be committed). Decide explicitly whether the public demo starts with an empty database or uses newly generated synthetic seed data in a separate approved process.

## 5. Frontend service configuration

Set the frontend root directory to `frontend`.

Build command:

```sh
npm ci
npm run build
```

Start command for a Node-hosted Next.js service:

```sh
npm start
```

Set:

- `NEXT_PUBLIC_API_BASE_URL`: the public API base URL/path expected by the frontend, including the `/api/v1` prefix if required by the app's API client.
- `NEXT_PUBLIC_DEMO_MODE`: unset or not `true` for a real deployment, so demo credentials are not shown.

Important: `NEXT_PUBLIC_*` values are public and may be embedded in browser assets. Only put public URLs or non-secret feature flags there.

For split hosting, configure backend `CORS_ORIGINS` to the exact frontend origin and test cookies in a browser. With the current SameSite=Lax session design, unrelated frontend/API domains may break authentication even if CORS is configured. Do not declare deployment successful until login, CSRF-protected requests, refresh and logout work from the deployed frontend.

## 6. Health checks and smoke tests

After deployment, test these in order:

1. Backend `GET /api/v1/health` returns HTTP 200.
2. Backend `GET /api/v1/health/deep` reports database healthy.
3. Frontend homepage loads over HTTPS.
4. Register a test account using a dedicated test email, or use an approved synthetic demo account. Do not use a personal password.
5. Login succeeds; refresh the page and confirm the session remains valid.
6. Dashboard and activity load.
7. Submit synthetic safe and suspicious message examples; verify deterministic findings.
8. Submit a reserved `.example` URL for structural analysis; do not visit submitted URLs.
9. Test Safety Assistant with a harmless educational question. Confirm whether the response is genuinely AI-assisted or clearly labelled deterministic fallback.
10. Academy lessons/quiz load and save progress.
11. Privacy controls and data export behave as expected. Do not test destructive account deletion against a real account.
12. Logout invalidates the session; a protected request then requires authentication.
13. Check logs for tracebacks, secret leakage, CORS errors, cookie errors and repeated provider failures.

Record results and timestamps. A health endpoint alone does not prove the whole application works.

## 7. Security and privacy release checklist

- HTTPS enabled; HTTP redirects to HTTPS.
- Strong unique production `SECRET_KEY`; never reuse the development default.
- Secure, HttpOnly, SameSite cookie behaviour verified in the real browser.
- Exact CORS allowlist; no wildcard with credentials.
- Groq/SMTP credentials stored only as server-side secrets.
- Demo mode disabled; demo account credentials reviewed/disabled/rotated as appropriate.
- No real student data in screenshots, logs, sample content or demo recordings.
- Database stored on persistent disk and backed up.
- Start with one backend replica; validate remaining process-local controls and database connection limits before scaling.
- Rate limits, AI quotas, moderation, email verification and account recovery behaviour reviewed.
- No claim of independent penetration testing or production certification.

## 8. Known limitations to disclose

- Production HTTP rate limits, login lockouts and AI quota reservations use shared PostgreSQL counters. Review any remaining process-local circuit-breaker or cache state separately.
- Live SMTP email delivery has not been verified; with no SMTP host the no-op sender does not deliver messages.
- Feature 19 reputation lookup is not configured.
- Threat intelligence may be synthetic/sample depending on source configuration.
- Academy live seed data may be smaller than the full content target; check the actual deployed database.
- No independent penetration test has been performed.
- Cross-machine backup restoration and real production deployment are not yet verified by the supplied release reports.

## 9. Rollback and incident response

- Keep the previous known-good deployment available until smoke tests pass.
- If the new release fails, roll back the application deployment to the previous image/commit.
- Do not automatically downgrade the database. Restore only from a verified backup into a controlled recovery procedure.
- If a credential is exposed, revoke/rotate it immediately and review logs.
- If user data may have been exposed, take the service offline if needed, preserve relevant logs safely, notify the responsible adult/operator and follow applicable legal/provider procedures.

## 10. Release record

Fill this in after the actual deployment:

| Check | Result | Evidence / timestamp |
| --- | --- | --- |
| Git commit and branch | NOT VERIFIED | |
| Secret/file review | NOT VERIFIED | |
| Backend build/start | NOT VERIFIED | |
| Persistent volume | NOT VERIFIED | |
| Migration head | NOT VERIFIED | |
| Frontend build/start | NOT VERIFIED | |
| HTTPS and cookies | NOT VERIFIED | |
| Login/CSRF/logout | NOT VERIFIED | |
| Scan workflows | NOT VERIFIED | |
| Safety Assistant live/fallback | NOT VERIFIED | |
| Backup/restore plan | NOT VERIFIED | |
| Public release approval | NOT VERIFIED | |

## Vercel preview/production isolation (required)

For `VERCEL_ENV=preview`, the backend fails closed unless it has a separate
`PREVIEW_DATABASE_URL`, `PREVIEW_SECRET_KEY` (at least 32 characters), and
`PREVIEW_CORS_ORIGINS`. The preview database must be separately provisioned
and isolated, not merely a different alias for the production database.

Preview uses only `PREVIEW_DATABASE_URL`, `PREVIEW_SECRET_KEY`, and
`PREVIEW_CORS_ORIGINS`, even if the legacy shared `ENVIRONMENT=production`
variable remains. Preview SMTP and Groq credentials are selected from
`PREVIEW_SMTP_*` and `PREVIEW_GROQ_API_KEY`; if they are unset, those
integrations are disabled rather than falling back to production credentials.
Preview cookies remain Secure.

For `VERCEL_ENV=preview`, frontend builds require
`NEXT_PUBLIC_API_PROXY=true` and a `NEXT_PUBLIC_API_BASE_URL` pointing to the
matching preview backend. A preview build pointing to
`cybercircle-backend.vercel.app` is rejected. Production continues to use its
production backend URL.

These code checks prevent accidental cross-environment fallback; they do not
provision a preview database or prove data isolation. Before using preview:

1. Provision a separate preview database and preview-only SMTP credentials if
   inbox verification is required there.
2. Assign preview variables to the preview target only; keep production values
   on production only.
3. Verify preview backend `/api/v1/health` and `/api/v1/health/deep`.
4. Register a synthetic preview account and verify it cannot appear in
   production. Never copy real user data between environments.
5. Confirm preview mail and Groq usage use preview-only credentials.
