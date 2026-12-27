# Release hardening checklist

Branch: `gate1/release-hardening-2026-12-26`
Baseline: `c8252f2e982be93d2c21932050e3539307ff5668`
Policy: one persistent production database only; CI databases must be disposable. No production migration, backup job, environment change, merge, or deployment without explicit approval. Never fetch submitted URLs or use the maintainer's held-out detection set during development.

Status values: VERIFIED means evidence exists on the stated commit; NOT VERIFIED means incomplete evidence; BLOCKED means a prerequisite or provider limitation prevents safe completion.

## Current checklist

| Area | Status | Evidence / remaining gate |
|---|---|---|
| CI / whole-backend Ruff | VERIFIED | Run #174 passed on baseline commit; backend tests, migration/restore CI drill, Ruff, frontend checks/build and Playwright smoke passed. |
| Password reset backend | VERIFIED (CI only) | Single-use SHA-256 token hash, one-hour expiry, generic accepted response, session revocation; integration tests run in CI. |
| Password reset UI | IN PROGRESS | Forgot/reset screens and API client are being added; must pass frontend tests and Playwright. |
| NIST password policy | NOT VERIFIED | Current bcrypt design caps UTF-8 input at 72 bytes, requires composition, and minimum is below 15; preserve existing hashes while migrating safely. |
| Shared limits / lockouts / AI quotas | PARTIAL | Durable DB-backed counters exist in production code; cross-instance concurrency tests and breaker persistence remain to verify. |
| Proxy trust | NOT VERIFIED | Boolean trust of first X-Forwarded-For element is insufficient; use explicit trusted proxy ranges / verified platform semantics. |
| AuthZ / IDOR / CSRF / cookies / body limits | PARTIAL | Existing route-level tests and middleware; endpoint-by-endpoint authorization matrix and missing tests remain. |
| Enforced nonce CSP / headers | PARTIAL | Release branch has nonce CSP work but must verify production-safe behavior and browser coverage. |
| AI redaction / injection / schema / timeout / fallback | PARTIAL | Redaction and deterministic-first fallback exist; expand adversarial prompt-injection and schema validation tests. |
| Least-privilege DB role / RLS / Data API | BLOCKED | Requires read-only inspection and owner-side Supabase dashboard configuration; no production role or policy changes without approval. |
| Dependency advisories / secrets / history / workflow permissions | NOT VERIFIED | Re-run current dependency audit, secret scan and history scan; inspect every workflow's permissions. |
| Detection signal combinations / held-out evaluation | PARTIAL | Heuristic corpus is a regression set only; do not use held-out set; no real-world accuracy claim without independent adjudication. |
| Scam Rescue / no-login demo / mobile / accessibility | NOT VERIFIED | Must implement and verify 360px, keyboard and axe/browser checks. |
| Health SHA / logging / monitoring / rollback | PARTIAL | Health and request logs exist; deployed SHA, alerting and tested rollback remain unverified. |
| README / AI-use / pre-19-Dec disclosure / demo script | NOT VERIFIED | Documentation must match tested branch and clearly date historical implementation and AI assistance. |
| Production backup + restore | BLOCKED | Fresh production `pg_dump` and successful isolated restore required before any production migration. User approval required before migration. |
| Live signup/email/login/reset/scan/logout | NOT VERIFIED | Must run on one deployed commit after user-approved deployment; no deployment is authorized now. |

## Standards mapping

Track controls against OWASP ASVS 5.0.0 (notably V2 Authentication, V3 Session Management, V4 Access Control, V5 Validation/Encoding, V8 Data Protection, V9 Communications, V13 API and V14 Configuration), OWASP Authentication / Forgot Password / Session Management / CSRF / CSP / Logging cheat sheets, NIST SP 800-63B-4, and OWASP Top 10 for LLM Applications. Record exact requirement IDs against each implemented control in the security verification report; do not claim certification.

## Release decision

Production Ready: NO until production backup/restore, approved migration/deployment, live user journeys, independent held-out detection evaluation, and critical/high security gates are verified.
Demo Ready: NO until the public demo path and unauthenticated scan behavior are exercised on the intended build with no production data exposure.
