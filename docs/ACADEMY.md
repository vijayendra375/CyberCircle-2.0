# ACADEMY — Phase 4 (features 27–32)

English-only product (D-024). All Academy content is fictional and
educational; no real student data, no real malicious links, no Hindi
content. Owned by the Academy workstream; shared-file integration
requirements are listed in section 8.

## 1. Content (A1)

Library after seeding (core seed + `app.academy.seed_content`):

- **9 English lessons** (7 seeded by core + 2 Academy lessons):
  - Seeded: suspicious messages (urgency), passwords/credentials, payment
    pressure, impersonation, suspicious links, digital privacy,
    responsible reporting.
  - Academy: **lookalike & homograph domains**, **URL shorteners** — the
    two remaining required topics.
  - All eight required topics are covered; each Academy lesson is
    250–450 words, age-appropriate (11–17), calm, with objectives and
    takeaways; examples use `.example`/`.test` domains only (the two real
    shortener brand names appear solely as category references).
- **30 English quiz questions** (6 seeded + 24 Academy), 3 per topic,
  difficulties 1–3, every question carries an explanation that teaches why.
- Seeding is **idempotent** (`python -m app.academy.seed_content`): lessons
  match by slug, questions by (topic, prompt); existing rows are never
  modified; re-running creates nothing (tested).
- Content tests enforce: word-count band, objectives present, ≥3 options,
  correct_option in range, non-empty explanations, English-only (no
  Devanagari), fictional domains.

## 2. API (A2) — all authenticated, owner-scoped

| Endpoint | Notes |
|---|---|
| `GET /api/v1/academy/lessons` | English lessons + caller progress |
| `GET /api/v1/academy/lessons/{slug}` | Detail; Hindi slugs 404 |
| `POST /api/v1/academy/lessons/{slug}/progress` | in_progress/completed upsert |
| `GET /api/v1/academy/quiz?topic=&count=` | Questions WITHOUT `correct_option`/`explanation` (response-model enforced; leak-walk test). No topic ⇒ adaptive (A4) |
| `POST /api/v1/academy/quiz/answer` | Server-side grading; attempt stored before reveal; 404/422 validation |
| `GET /api/v1/academy/progress` | Lessons, per-topic accuracy, attempts, scenarios, areas_to_review |
| `GET /api/v1/academy/scenarios` / `/{slug}` | Scenario index/detail (A5) |
| `POST /api/v1/academy/scenarios/{slug}/check` | Engine check (A5); bounded input |
| `GET /api/v1/scans/{id}/learn` | Scan-to-Learning (A3; handler lives in scans.py — see §8) |

CSRF on all writes (global middleware); the whole `/academy` prefix uses
the quiz rate-limit class (60/min); unknown ids use the standard 404
envelope. 401/403/422/404 paths are tested, including ownership isolation.

## 3. Scan-to-Learning (A3)

One mapping table in code (`app/services/academy.py`
`CATEGORY_LESSON_MAP`) covers **every** `FindingCategory` (11/11, tested).
At most 3 lessons, ordered by first appearance in the scan; no findings ⇒
the general-safety lesson. `lookalike_domain`/`homograph` map to the
dedicated lookalike lesson; `shortener` to the shortener lesson. Determinism
tested (identical responses across calls).

## 4. Adaptive quizzes (A4) — deterministic, transparent

`GET /academy/quiz` without a topic:
1. **Topic priority**: topics matching the user's recent scan categories
   (via the mapping table) first; then higher recent incorrect rate; then
   least-recently-answered.
2. **Difficulty stepping** per topic from the last 5 answers: ≥80% correct
   raises one level (max 3); ≤40% lowers one (min 1); otherwise kept.
3. **Unseen questions first**, ordered by id.
The response includes a `selection` meta (recent topics, topic order,
difficulty targets, rationale) so the choice is auditable. No randomness,
no extra personal data. Every branch has a fixed-fixture test.

## 5. Scenario challenges (A5)

`backend/app/academy/data/scenarios.json`: **6 fictional scenarios**
(4 suspicious, 2 genuine). The check endpoint runs the REAL deterministic
engine (`analyze_message`/`analyze_url`) over the scenario's own text and
reports: engine findings, phrases the learner **caught** (evidence-backed),
**missed** findings, and flags **without evidence** (expected on genuine
scenarios and explained, not punished). A decision question is graded
server-side with rationale. Input bounds: 1–10 phrases, ≤200 chars each.
**Nothing the learner types is stored** — only the scenario lesson's
`LessonProgress` (module "scenario") is marked completed; tested that no
scan/attempt rows are created. Tests prove every suspicious scenario
produces ≥1 finding and no genuine scenario reaches High.

## 6. Progress (A6)

`GET /academy/progress` (and the dashboard's learning numbers — same
`progress_summary` service, single source of truth, verified by test):
lessons completed/in-progress/total, per-topic accuracy, quiz attempts,
scenarios completed, and **areas_to_review** (topics with ≥2 attempts and
<60% accuracy, worst first). Values are computed from stored rows only.

## 7. Frontend (A7)

- `/academy` — lessons grouped by module, progress card, review areas,
  quiz/scenario links.
- `/academy/lessons/[slug]` — objectives, content as plain-text
  heading/paragraph blocks (no `dangerouslySetInnerHTML`), real progress
  buttons with state changes.
- `/academy/quiz` — one question at a time; server-graded; aria-live
  feedback; explanation revealed only after answering; session summary.
- `/academy/scenarios` + `/{slug}` — sentence-level marking chips
  (`aria-pressed`), decision radios, engine results, safe next steps.
- Scan result page: **"Learn from this scan"** panel (feature 28) —
  failures degrade silently without breaking the page.
- Dashboard: learning card + Academy CTA (pre-existing; numbers come from
  the shared service).
- Nav: Academy "Soon" badge removed (pages are live).
- Accessibility: semantic headings/fieldsets/legends, visible focus
  outlines, colour never the only cue (✓/✗ text), loading/empty/error
  states on every page, mobile-first responsive grids.
- Tests: Vitest (pure view helpers + API client, 18 tests) and a Playwright
  spec covering lesson → quiz → scenario → scan-learning end to end.

## 8. Integration requirements for OpenCode A (shared files)

These touch shared files; they are already integrated and green, listed
for review/approval — do NOT re-edit without coordination:

1. `backend/app/api/v1/__init__.py` — academy router registered.
2. `backend/app/api/v1/scans.py` — `GET /scans/{id}/learn` handler added
   (owner-only; imports the Academy service). Suggested follow-up: move
   the handler into the Academy router if preferred.
3. `backend/app/services/dashboard.py` — learning numbers now delegate to
   `academy.progress_summary` (single source of truth).
4. `backend/app/core/middleware.py` — `/academy` prefix mapped to the quiz
   rate-limit class.
5. `frontend/src/components/layout/WorkspaceShell.tsx` — Academy "Soon"
   badge removed.
6. `frontend/src/lib/i18n.tsx` — additive `academy.*` English keys.

## 9. Database

No new tables, no migrations. Academy content reuses `lessons`,
`quiz_questions`, `quiz_attempts`, `lesson_progress`. Scenario lessons use
`module="scenario"`. Historical Hindi rows remain in the database and are
never returned (every Academy query filters `language == en`).

## 10. Known limitations (honest)

- Question bank is small (30); adaptive difficulty has limited headroom.
- No learning-outcome study; progress metrics are engagement counters.
- Scenario phrase matching is evidence-overlap based (substring in either
  direction) — deliberately simple and deterministic, not NLP.
- SQLite single-writer; progress is per-installation demo data.
- Scenario content is static JSON; adding scenarios requires a data file
  change (idempotent seeding handles lessons automatically).