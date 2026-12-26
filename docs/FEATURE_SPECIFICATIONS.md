# FEATURE SPECIFICATIONS — CyberCircle 2.0

Acceptance criteria and planned tests for all 39 features. Requirements of record
are in `AGENTS.md` §5; this file defines *done* per feature.

**Status vocabulary:** `planned` → `in-progress` → `complete | partial | blocked`.
A feature is `complete` only when it satisfies `AGENTS.md` §11 (Definition of Done).

**Global acceptance criteria (apply to every feature unless overridden):**

- G1. Server-side validation of all inputs; malformed input returns the standard
  error envelope with field-level details.
- G2. Loading, empty, error and success states exist in the UI.
- G3. Mobile (≤480 px) and desktop layouts verified.
- G4. Automated tests exist and pass (unit at minimum; integration/e2e where the
  feature has a workflow).
- G5. Security review against `SECURITY_STANDARD.md` recorded.
- G6. Limitations documented here and in `BUILD_STATUS.md`.
- G7. No fabricated data, no invented evidence or sources, no claim of
  real-time/omniscient visibility.

---

## Module A — Dashboard and user experience

### 1. Smart Dashboard
**Purpose:** Single overview of the user's scans, alerts and learning progress.
**Acceptance:**
- A1. Shows counts + recent items: scans (last 7/30 days), open community alerts
  visible to the user, lesson progress percentage, latest risk levels.
- A2. Data comes from `GET /dashboard/summary`; no client-side aggregation of raw
  lists.
- A3. Empty state for new users with links to first actions (scan a message,
  start a lesson).
- A4. Charts (if shown) use Recharts and degrade to numbers if data is sparse.
**Tests:** unit (summary builder), integration (endpoint auth + shape), e2e (render
with seeded demo account), Vitest component (empty vs populated).
**Status:** complete (Phase 1, 2026-12-19). Evidence: backend
`tests/integration/test_dashboard.py`; frontend `tests/dashboard.test.tsx`;
Playwright smoke (see `docs/BUILD_STATUS.md`). Counts, alerts, learning progress
and empty states come from `GET /dashboard/summary`; charts are Recharts with
empty-data fallbacks. Limitations: seeded scans only until Phase 2; UI strings
translated (en/hi) while lesson content is seeded bilingual.

### 2. Unified Security Workspace
**Purpose:** Central navigation shell linking every module.
**Acceptance:**
- A1. Persistent sidebar/topbar with all modules: Dashboard, Scan Message, Scan
  URL, Compare, Academy, Community, Threats, Privacy, Profile, Activity, Search.
- A2. Role-gated items hidden for unauthorized roles *and* enforced server-side
  (moderation link only for moderator/admin; server rejects direct access).
- A3. Responsive: collapses to a menu on mobile.
- A4. Active-route highlighting; keyboard navigable.
**Tests:** Vitest (nav rendering per role), Playwright (navigate all routes,
mobile viewport), integration (moderation route 403 for student).
**Status:** partial (Phase 1, 2026-12-19). Done: sidebar/topbar shell, all module
links, mobile drawer, skip link, active-route highlighting, EN/हिं toggle, sign
out; the Moderation link is hidden for non-moderators and `/moderation` renders a
denial state. Superseded (Phase 5, 2026-12-20): the moderation API now exists;
server-side role enforcement is implemented and tested
(`test_community_moderation.py`). Future module routes are labelled placeholder pages.
Evidence: frontend `tests/login.test.tsx`, `tests/dashboard.test.tsx`, Playwright
smoke (mobile + desktop projects).

### 3. Personal Safety Profile
**Purpose:** User preferences (language, privacy, AI explanations) + learning
progress summary.
**Acceptance:**
- A1. Editable: display name, preferred language (en/hi), AI explanations toggle,
  community sharing opt-in, retention preference.
- A2. Persisted via `PATCH /profile` / `PUT /privacy`; validated server-side.
- A3. Shows learning progress summary (completed lessons, quiz accuracy) sourced
  from progress tables.
- A4. Changes take effect immediately in the UI (e.g. language toggle).
**Tests:** integration (patch validation, authz: only own profile), Vitest
(form states), e2e (change language → UI switches).
**Status:** partial (Phase 1, 2026-12-19). Done: `PATCH /profile` validates and
persists display name + preferred language (owner-only), learning summary
(completed/in-progress/total/percent/quiz accuracy by language); language change
takes effect in the UI immediately; profile shows a privacy summary. Deviation:
AI-explanation toggle, community-sharing opt-in and retention preference are
edited on the Privacy Centre page (feature 38), linked from the profile, rather
than duplicated on the profile form. Evidence: backend
`tests/integration/test_profile.py`; frontend `tests/profile.test.tsx`.

### 4. Activity Timeline
**Purpose:** Chronological history of the user's scans and outcomes.
**Acceptance:**
- A1. Lists scans (message/URL) with date, kind, risk level, status; cursor
  paginated.
- A2. Clicking an item opens the full scan result (findings/evidence).
- A3. Empty state; error state if API fails; no other users' data ever returned.
- A4. Deleted-scan behavior defined by privacy settings (retention).
**Tests:** integration (pagination, ownership isolation), e2e (timeline → detail).
**Status:** complete (Phase 1, 2026-12-19). Cursor pagination (opaque base64
keyset over `(created_at, id)`), ownership isolation (only caller's scans),
"Load more" with de-duplication, empty/error/loading states, item links to
`/scan/[id]`. Retention deletion is defined by feature 38's settings and applied
by the manual cleanup CLI. Evidence: backend `tests/integration/test_activity.py`,
`tests/unit/test_activity_cursor.py`; frontend `tests/activity.test.tsx`.

### 5. Global Search
**Purpose:** Search across the user's saved reports, lessons and scan history.
**Acceptance:**
- A1. `GET /search?q=` matches lesson titles/content, user's scan history,
  community reports they can see; results typed and linked.
- A2. Short/empty/whitespace queries handled (min length 2, informative empty
  state); SQL is parameterized/ORM (no injection surface).
- A3. Results respect role permissions (only approved alerts + own data).
- A4. Debounced input; loading state; result count shown.
**Tests:** unit (query normalization), integration (matching + isolation),
Vitest (debounce/results), e2e (search → open result).
**Status:** partial (Phase 1, 2026-12-19). Done: `GET /search?q=&type=` over
lessons, the caller's own scans and published unexpired alerts; min 2 / max 100
chars after whitespace normalization, escaped LIKE, typed sections, debounced UI
with abort, idle/loading/empty/error states. Deviation/limitation: raw community
reports are not searchable yet (alerts are); they join in Phase 5. Evidence:
backend `tests/integration/test_search.py`, `tests/unit/test_search_query.py`;
frontend (debounce/results covered in Playwright smoke; API client in
`tests/api.test.ts`).

---

## Module B — Message safety intelligence

### 6. Message Safety Scanner
**Purpose:** Analyze a pasted message for suspicious indicators.
**Acceptance:**
- A1. `POST /scans/message {text, language}` validates: non-empty, ≤ 10 000 chars,
  language ∈ {en, hi}; violations → 422 with field details.
- A2. Deterministic engine returns findings + evidence + risk_score + confidence
  + breakdown; every finding carries rule_id, category, severity, evidence
  snippet, limitations.
- A3. Result page shows: verdict level, score vs confidence (visually separate),
  finding cards, safe recommendations.
- A4. Very long messages processed without timeout (chunked rules); malformed
  input never crashes the engine.
- A5. Scan persisted to DB; appears in Activity Timeline; request_id idempotency.
**Tests:** unit (engine on labelled dataset), integration (endpoint validation +
persistence), security (oversized input, control chars), e2e (submit → result).
**Status:** complete (Phase 2, 2026-12-20). `POST /scans/message` with
server-side validation (1–10,000 chars; English-only — D-024), deterministic engine,
persisted findings/evidence/assessment, scanner page with loading/validation/error
states. Evidence: `tests/unit/test_detection_message.py`,
`tests/integration/test_scan_create.py`, Playwright message workflow.

### 7. Impersonation Detection
**Acceptance:**
- A1. Rule(s) `MSG.IMPERSONATION.*` detect brand/authority impersonation cues
  (claimed sender identities, "official" framing, authority pressure) with
  evidence snippets.
- A2. False-positive notes shown (legitimate senders may use similar language).
- A3. English + Hindi cue sets covered by dataset tests.
**Tests:** unit per rule (positive/negative/ambiguous samples), dataset metrics.
**Status:** complete (Phase 2). Authority-claim vs brand-spoofing rules with evidence
snippets and false-positive notes; findings say “claims” — identity is never
verified from wording (A1/A2). Evidence: rule-activation + dataset tests (EN).

### 8. Urgency Detection
**Acceptance:**
- A1. Detects urgency cues (deadlines, "act now", countdowns, account-suspension
  threats) in en/hi; evidence = matched phrase + offset.
- A2. Weighted separately from other categories; breakdown shows contribution.
**Tests:** unit per rule; dataset metrics; ambiguous-case handling.
**Status:** complete (Phase 2). Per-rule urgency cues (immediate action / account
threat / time pressure) so an ordinary deadline stays low-weight (A2); ambiguous
samples never escalate to high/critical. Evidence: dataset + ambiguous-bucket tests.

### 9. Credential Request Detection
**Acceptance:**
- A1. Detects requests for passwords/OTPs/PINs/card details, including paraphrase
  and Hindi variants; evidence snippets shown.
- A2. High-severity classification documented; recommendation always includes
  "never share OTPs/passwords" guidance.
**Tests:** unit per rule (incl. obfuscation attempts like "0TP"), dataset metrics.
**Status:** complete (Phase 2). Password/OTP/PIN/financial/verification rules; the
safety-context guard downgrades legitimate security warnings to contradictory
evidence (info severity, weight 0, disclosed never hidden) — strong false-positive
protection (A2). Evidence: dataset tests incl. en-legit-13/14 + integration test.

### 10. Payment Pressure Detection
**Acceptance:**
- A1. Detects payment demands, fee-before-prize, UPI/bank-transfer pressure,
  refund-scam framing; en/hi.
- A2. Recommendations include verifying through official channels; no payment
  links are ever fetched.
**Tests:** unit per rule; dataset metrics.
**Status:** complete (Phase 2). Demand/fee/refund/gift-card-crypto rules require
pressure context (ordinary payment mentions stay clean, A2); guidance always says
to verify via official channels; no payment link is ever fetched. Evidence:
rule-activation + dataset tests.

### 11. Contextual Message Analysis
**Acceptance:**
- A1. Beyond keyword rules: sender/relationship framing, unexpected-context
  signals (e.g. "stranger + opportunity"), contradictory-evidence detection
  (class `contradictory_evidence`).
- A2. Ambiguous messages produce medium/low confidence + explicit unknowns
  section — never a confident false verdict.
- A3. Context rules documented with weights in the rule registry.
**Tests:** unit (context rules), dataset (ambiguous bucket), e2e (ambiguous
sample shows unknowns).
**Status:** complete (Phase 2). Context rules combine indicators actually present
(unexpected offers, congratulate-and-claim, secret deals, trust pressure); no
invented context (A2); ambiguous samples yield lowered confidence via documented
factors. Evidence: dataset ambiguous bucket + confidence-factor tests.

### 12. English Message Analysis Robustness (redefined by D-024)

> Originally "English and Hindi Message Analysis". The product is now
> English-only (D-024): Hindi cues/dataset were removed and this feature became
> robustness of the English analysis, including obfuscation handling.

**Acceptance:**
- A1. Zero-width/bidi control characters are stripped for matching and
  reported as evidence with code points (`MSG.OBFUSCATION.ZERO_WIDTH`).
- A2. Common digit/symbol substitutions are recovered for matching
  (adjacency-aware: "0TP" → "otp", "p@ssw0rd" → "password") and reported
  (`MSG.OBFUSCATION.CHAR_SUBSTITUTION`) only when a substitution actually
  altered a cue match — ordinary numbers/dates/times never fire it.
- A3. Unusual whitespace runs collapse for matching; character-splitting runs
  ("v e r i f y", "v.e.r.i.f.y") are flagged (`MSG.OBFUSCATION.SPACING`);
  cues are not decoded from fully split text (documented limitation).
- A4. Evidence snippets and offsets always refer to the ORIGINAL text
  (index-map round trip), so users see exactly what they submitted.
- A5. Mixed-language/mojibake input is handled without crashing; Devanagari
  content is analyzed with the English rule set and recorded as-is.
**Tests:** unit (normalization + obfuscation detection + original-span
assertions), dataset (en-susp-13/14, en-ambig-07 fixtures), integration
(language field validation: only "en" accepted).
**Status:** complete (Phase 2, 2026-12-20). Historical Hindi rows in the
database are retained but inert (D-024). Evidence: normalization unit tests,
obfuscation fixtures, original-span assertions, English-only 422 integration
test.

---

### 13. Message Comparison
**Acceptance:**
- A1. `POST /compare/messages {a, b}` → side-by-side findings, shared indicators,
  differing indicators, per-side scores.
- A2. Comparison never mutates stored scans; both inputs validated like feature 6.
- A3. UI shows diff-style comparison on mobile (stacked) and desktop (side-by-side).
**Tests:** unit (comparison logic), integration, Playwright (layout).
**Status:** complete (Phase 2). `POST /scans/compare/messages` returns per-side
findings/evidence/assessments plus shared/only-in-A/only-in-B indicators (A1); never
mutates stored scans (A2); comparison page is side-by-side (stacked on mobile) with
loading/validation/error states (A3). Evidence: integration tests + Playwright
comparison workflow.

---

## Module C — URL intelligence

**Module rule (all C features):** URLs are analyzed as strings. The system never
fetches, opens, resolves-for-content, or probes a submitted URL. DNS/reputation
lookups are metadata-only and optional; unavailability is an explicit state.

### 14. URL Risk Analyzer
**Acceptance:**
- A1. `POST /scans/url {url}` validates scheme (http/https), length, charset;
  rejects javascript:/data:/file: etc. with clear errors.
- A2. Returns structural findings + score + confidence + evidence graph data.
- A3. Normalization is deterministic and documented (punycode, case, query
  ordering); original string preserved for display only, clearly labeled.
**Tests:** unit (parser/normalizer), integration, security (scheme smuggling,
oversized URLs), e2e.
**Status:** complete (Phase 2). Scheme/length validation (javascript:/data:/file:
flagged as findings — analyzed as strings, never executed, A1); deterministic
normalization documented in `docs/SCORING.md` §2.4 (A3); original string preserved
(`url_raw`) and rendered as data. Evidence: parser/normalizer + validation unit
tests, integration, Playwright URL workflow.

### 15. Domain Structure Analysis
**Acceptance:**
- A1. Parses scheme/host/port/path/query/fragment; reports registrable domain vs
  subdomain depth, suspicious TLDs, excessive subdomains, IP-literal hosts,
  userinfo tricks (`user@host`), long paths, hex/decimal IP encodings.
- A2. Each structural signal is a rule with weight + evidence + limitations.
**Tests:** unit (parser table tests incl. weird URLs), dataset metrics.
**Status:** complete (Phase 2). IP literals, userinfo tricks, suspicious TLDs,
excessive subdomains, long paths, decimal/hex IP encodings and IDN/punycode —
each a rule with weight + evidence + limitations (A1/A2). Evidence: structural rule
tests + dataset.

### 16. Lookalike Domain Detection
**Acceptance:**
- A1. Detects typosquatting/lookalike patterns of well-known brands using a
  documented, locally-stored brand list (no external brand API required):
  edit-distance-1/2 variants, homophones, extra/missing hyphens, SLD swaps.
- A2. Evidence shows the comparison ("looks like X but is Y"); brand list is
  fictional-safe (major brands for education) and documented.
- A3. False-positive guidance (legitimate similar domains exist).
**Tests:** unit (variant generation + matching), dataset.
**Status:** complete (Phase 2). Local curated brand list (28 educational brands,
fictional-safe, A2); SLD edit-distance-1 + brand-prefix/suffix impersonation (A1);
legitimate brand domains/subdomains excluded; evidence shows the comparison; false-
positive guidance documented (A3). See D-023 for the SLD-comparison fix. Evidence:
lookalike detection/FP tests + dataset.

### 17. Unicode and Homograph Detection
**Acceptance:**
- A1. IDN/punycode handling: decode → detect mixed-script confusables (e.g.
  Cyrillic/Greek lookalikes) via Unicode confusables mapping (local data file).
- A2. Evidence shows the exact confusable characters; UI renders both unicode and
  punycode forms; never renders the URL as a clickable link to the suspicious
  domain.
- A3. Handles RTL overrides and zero-width characters as suspicious signals.
**Tests:** unit (confusable table, IDNA cases), dataset (unicode bucket), security
tests (RTL/zero-width payloads).
**Status:** complete (Phase 2). Mixed-script confusables (Cyrillic/Greek/
full-width), bidi overrides and zero-width characters detected with code-point
evidence (A1); IDN/punycode decoded with both forms shown; URLs rendered as text,
never clickable (A2); RTL/zero-width payloads handled (A3). Evidence: homograph
unit tests + dataset + security payloads.

### 18. URL Shortener Detection
**Acceptance:**
- A1. Local, documented list of known shortener domains → finding with category
  `shortener`; explanation that the destination is unknown **because the app does
  not expand/fetch it**.
- A2. List is data-driven and extensible; unknown shorteners fall back to
  generic "shortened-link risk" heuristic only when structure matches.
**Tests:** unit (list matching), dataset.
**Status:** complete (Phase 2). Local data-driven shortener list (A2); the finding
states the destination is UNKNOWN because the app never expands links (A1);
generic structure heuristics only. Evidence: shortener tests + dataset.

### 19. Reputation Intelligence
**Acceptance:**
- A1. If `REPUTATION_API_KEY` configured and the service's terms permit: metadata
  lookup (domain age/category/flag) with source + retrieved-at timestamp shown.
- A2. If not configured or lookup fails: explicit "reputation data unavailable"
  state; confidence capped and flagged; scoring unaffected by absence (documented).
- A3. Stale cache (> TTL) labeled stale; no fabricated reputation values ever.
- A4. The lookup never retrieves the URL's page content.
**Tests:** unit (provider contract + no-I/O source check), integration (scan
confidence factors).
**Status:** partial by design (Phase 2). `services/reputation.py` provider
interface (`ReputationOk | ReputationUnavailable`), honest unconfigured default,
metadata-only contract (never fetches page content, A4), confidence cap with
exposed `reputation_unavailable` factor (A2), explicit UI “reputation data
unavailable” state; scoring unaffected by absence. NOT live: no approved provider
is configured yet (terms/quota/pricing verification pending operator input) — a
stub is never presented as a live lookup (D-008). Evidence:
`tests/unit/test_reputation.py`.

### 20. URL Comparison
**Acceptance:**
- A1. `POST /compare/urls {a, b}` → side-by-side structural breakdown, shared vs
  differing indicators, per-side scores.
- A2. Same validation/safety rules as feature 14.
**Tests:** unit, integration, Playwright.
**Status:** complete (Phase 2). `POST /scans/compare/urls` with the same
validation/safety rules as feature 14 (A2); side-by-side structural breakdown plus
shared/differing indicators and per-side scores (A1). Evidence: integration tests +
Playwright URL comparison.

---

## Module D — Evidence and explainable intelligence

**Module rule:** every finding displays: finding · supporting evidence · evidence
category · source (if applicable) · confidence · limitations/unknowns ·
explanation · safe recommendation. Risk and confidence are separate values,
separately stored and rendered. Evidence and sources are never invented.

### 21. Evidence Graph
**Acceptance:**
- A1. `GET /scans/{id}/graph` returns nodes (scan, findings, evidence, score) and
  edges; React Flow renders it interactively (pan/zoom, node click → detail panel).
- A2. Graph is keyboard/AT-accessible at minimum via an equivalent list view
  (accessibility fallback), and mobile-scrollable.
- A3. Renders for message scans, URL scans, and scans with zero findings (honest
  "no indicators found" graph, not an error).
**Tests:** Vitest (graph data → nodes/edges mapping), Playwright (render +
interact), unit (graph builder).
**Status:** planned (Phase 3).

### 22. Explainable Risk Scoring
**Acceptance:**
- A1. Score breakdown API returns each rule's contributed weight; UI shows
  "why this score" table matching `risk_score` exactly (sum verified by test).
- A2. Formula versioned (`scoring_version`); changes require DECISIONS entry.
- A3. Compound/context adjustments documented and individually visible.
**Tests:** unit (score = sum of weights property test), integration, Vitest.
**Status:** planned (Phase 3).

### 23. Confidence Assessment
**Acceptance:**
- A1. Confidence computed from documented factors (language coverage, parse
  success, data completeness, ambiguity); factors exposed via API.
- A2. UI shows risk and confidence as distinct meters with plain-language
  explanation of each factor.
- A3. Low-confidence results never display as definitive verdicts.
**Tests:** unit (factor math, caps), dataset (ambiguous bucket confidence),
Vitest.
**Status:** planned (Phase 3).

### 24. Evidence Classification
**Acceptance:**
- A1. Every evidence row carries one of: `verified_intelligence`,
  `direct_observation`, `heuristic_indicator`, `unverified_information`,
  `contradictory_evidence`.
- A2. Classification is assigned by the producing code path (rule engine, feed
  ingestion, moderation), never by AI; UI badges colors/labels consistent.
- A3. Contradictory evidence is displayed, not hidden (e.g. "brand spelling is
  legitimate" vs "domain differs by one letter").
**Tests:** unit (classification invariants), integration, Vitest.
**Status:** planned (Phase 3).

### 25. Risk Explanation Generator
**Acceptance:**
- A1. Deterministic explanation always available (template-composed from
  findings + breakdown).
- A2. Optional AI explanation (`POST /scans/{id}/explain`): Groq-only, strict
  schema validation, labeled "AI-generated", rejected on invalid output with
  deterministic fallback; timeout/retry/unconfigured/failed states all surfaced
  (`ai_status`).
- A3. AI prompt includes only redacted finding data; prompt-injection test
  payloads in message text cannot alter explanation behavior or leak data.
- A4. Explanations cached per scan (quota-friendly).
**Tests:** unit (template generator), integration with mocked Groq (success,
429, 500, timeout, malformed JSON, injection payload), e2e (fallback visible).
**Status:** planned (Phase 3).

### 26. Safety Recommendations
**Acceptance:**
- A1. Every scan result ends with concrete safe recommendations derived
  deterministically from triggered categories (e.g. credential-request →
  "never share OTP; verify via official app/number").
- A2. Recommendations never instruct the user to visit/click the suspicious
  URL, and never recommend retaliatory or probing actions.
- A3. Linked to relevant Academy lessons (scan-to-learning, feature 28).
**Tests:** unit (category → recommendation mapping), Vitest, e2e.
**Status:** planned (Phase 3).

---

## Module E — Adaptive Cyber Academy

### 27. Interactive Cyber Academy
**Acceptance:**
- A1. Landing page lists structured modules with lessons readable in-browser
  (markdown-rendered, fictional examples only).
- A2. Lessons understandable to school students (reading level reviewed); each
  lesson states objectives and duration.
- A3. Bilingual: every lesson exists in en and hi (or explicitly marked
  "Hindi version coming" — never a silent gap).
**Tests:** integration (lesson CRUD/seed), Vitest (render), e2e (browse → read).
**Status:** planned (Phase 4).

### 28. Scan-to-Learning
**Acceptance:**
- A1. After a scan, `GET /academy/recommendations` returns lessons mapped from
  triggered categories (documented mapping table).
- A2. Recommendation card appears on scan result page and dashboard.
- A3. No scan content is required for recommendations (category-level only).
**Tests:** unit (mapping), integration, e2e (scan → recommendation → lesson).
**Status:** planned (Phase 4).

### 29. Adaptive Quizzes
**Acceptance:**
- A1. Quiz generation selects questions by topic/difficulty using user progress
  (wrong answers → easier/more practice on that topic; documented algorithm).
- A2. Every answer gets an explanation (right or wrong); score + per-topic
  feedback shown.
- A3. Attempts persisted; anti-spam rate limit on submissions.
**Tests:** unit (adaptive selection), integration (submit/validate), e2e.
**Status:** planned (Phase 4).

### 30. English and Hindi Academy
**Acceptance:**
- A1. Language preference from profile respected; per-page language toggle.
- A2. Hindi content reviewed for accuracy; UI strings (nav, buttons, feedback)
  bilingual via `lib/i18n.ts`.
**Tests:** Vitest (i18n coverage), e2e (toggle → content switches).
**Status:** planned (Phase 4).

### 31. Learning Progress Tracker
**Acceptance:**
- A1. Progress persisted per user×lesson (status, best score); dashboard +
  profile show completion %.
- A2. Progress survives logout/login; visible only to the owner (and never to
  other students).
**Tests:** integration (persistence, isolation), e2e (complete lesson → % rises).
**Status:** planned (Phase 4).

### 32. Fictional Scenario-Based Challenges
**Acceptance:**
- A1. Scenario challenges use clearly fictional characters/situations; user picks
  the safe action; feedback explains why each option is safe/unsafe.
- A2. No challenge encourages real-world experimentation (e.g. "try visiting the
  link" is forbidden content; enforced by review checklist in lesson YAML).
- A3. Sample scenarios cover: suspicious messages, impersonation, password
  safety, payment pressure, suspicious links, digital privacy, responsible
  reporting.
**Tests:** unit (challenge schema validation), integration, e2e.
**Status:** planned (Phase 4).

---

## Module F — Community Threat Radar

**Module rule:** synthetic reports for the initial demo; redaction before storage
of summaries; moderation gate before publication; unverified ≠ verified always
visible in UI.

### 33. Community Report Submission
**Acceptance:**
- A1. `POST /community/reports` accepts category + description; submitter uses an
  alias (no real identity collected); rate-limited; duplicate `content_hash`
  rejected as duplicate with clear message.
- A2. Redaction pipeline strips emails/phones/account numbers/names before
  storing `content_redacted`; original is never stored.
- A3. New reports enter `pending` status — invisible publicly until approved.
**Tests:** unit (redaction, dedupe), integration (rate limit, authz), security
(PII in submission), e2e (submit → pending).
**Status:** complete (Phase 5 backend, 2026-12-20). Opt-in-gated submission
(403 when community sharing is off), closed 6-value category list, validation
(422 envelope), redaction-before-storage (the original is never persisted),
content-hash dedupe (409; PII-different duplicates collide), deterministic
clustering, audit without content. Evidence:
`tests/integration/test_community_reports.py`. Browser e2e: OpenCode B
(frontend scope); not built in backend scope.

### 34. Similarity Clustering
**Acceptance:**
- A1. New pending reports are compared against existing clusters (normalized
  text similarity, documented threshold); matched → joined cluster, else new
  cluster.
- A2. Clustering runs server-side, deterministically, within request time
  budget; algorithm + threshold documented in code and docs.
- A3. Cluster view shows size + representative summary; prevents duplicate spam
  flooding the interface.
**Tests:** unit (similarity function, clustering decisions), integration
(seed duplicates → one cluster), property-ish tests (order independence).
**Status:** complete (Phase 5 backend, 2026-12-20). Deterministic
stopword-filtered token Jaccard clustering; threshold 0.45 calibrated and
documented (`services/clustering.py`; D-029); tie-break to the lowest cluster
id makes results order-independent (tested). Limitation (documented): genuinely
reworded reports of the same scam form separate clusters - clustering targets
duplicate/near-duplicate spam, not semantic dedupe. Evidence:
`tests/unit/test_clustering.py`, `tests/integration/test_community_reports.py`.

### 35. Privacy-Preserving Reports
**Acceptance:**
- A1. Public cluster/alert summaries contain no personal information (verified by
  redaction tests + a manual review checklist for demo data).
- A2. Submitter alias is pseudonymous; no IP/account linkage exposed in any
  response.
- A3. Users can delete their own submissions (privacy centre action) and the
  deletion is reflected (or anonymized) publicly.
**Tests:** unit (redaction completeness on PII corpus), integration (delete
flow), security tests (leak attempts).
**Status:** complete (Phase 5 backend, 2026-12-20). Redaction tokens tested on
a fictional PII corpus; public shapes carry no submitter linkage, aliases or
moderation notes (leak-attempt tests); owner-only deletion (404 for
non-owners) with alert cascade + cluster recomputation; account deletion now
recomputes cluster aggregates (cross-phase fix in `services/privacy.py`).
Evidence: `tests/unit/test_redaction.py`,
`tests/integration/test_community_reports.py`, `test_community_alerts.py`.

### 36. Moderation Dashboard
**Acceptance:**
- A1. Moderator/admin-only: list pending reports with cluster context, redacted
  content, submit time; approve/reject with note.
- A2. Server enforces role on every moderation endpoint (student token → 403,
  audit-logged); decisions are idempotent and audited.
- A3. Rejected reports are never publicly visible; approve → creates
  `community_alerts` row with published timestamp.
**Tests:** integration (authz matrix, decision flow, audit rows), e2e (moderator
login → approve → alert appears).
**Status:** complete (Phase 5 backend, 2026-12-20). Moderator/admin role gate
(403 + `authz.denied` audit on denial), pending queue with filters and
pagination bounds, redacted-content-only items, approve/reject with validated
notes, idempotent repeats, 409 on conflicting decisions, exactly-one alert per
report (unique constraint backstop), audit rows exclude notes/content.
**Hardening (D-030):** approve is now fail-closed behind deterministic
content-safety screening — screening unavailable → 503 and approval blocked;
content flagged → 422 and approval blocked; report stays pending, no alert
created, audit block logged without content or note. Benign synthetic scam
descriptions pass screening. Evidence: `tests/unit/test_content_safety.py`,
`tests/integration/test_community_moderation.py` (fail-closed cases).
Browser e2e: OpenCode B.

### 37. Verified Community Alerts
**Acceptance:**
- A1. Public alerts list shows only approved items, each labeled "verified by
  moderator" with date; unverified pending items never leak into this list or
  search.
- A2. Alerts show cluster size and category; expiry handling (stale alerts
  labeled, not silently shown as current).
- A3. Dashboard surfaces active alerts to users.
**Tests:** integration (visibility rules), e2e (alert lifecycle), Vitest.
**Status:** complete (Phase 5 backend, 2026-12-20). Approved-only public list
(pending/rejected structurally excluded), server-computed `stale` label
(expired alerts labelled, never silently current), category filter, escaped
search, bounded pagination, dashboard + search join tested (37-A3, feature 5).
**Hardening (D-030):** alerts can only be created after fail-closed
content-safety screening passes on `approve`; unavailable/error screening
blocks alert creation (503), flagged content blocks it (422). Audit blocks
logged without content or note. Evidence: `tests/unit/test_content_safety.py`,
`tests/integration/test_community_moderation.py`. Browser e2e: OpenCode B.

---

## Module G — Privacy and security

### 38. Privacy and Security Centre
**Acceptance:**
- A1. Plain-language privacy page: what is collected, why, where stored (local
  SQLite in demo), retention settings (months), AI-explanation toggle, community
  sharing opt-in, export my data, delete my data.
- A2. Controls actually work: toggles persist and change behavior (e.g. AI off ⇒
  explanation endpoint returns deterministic-only); delete removes user data
  (with confirmation modal) and is audit-logged.
- A3. Account security guidance appropriate to the demo environment (password
  hygiene, session logout, why HTTPS matters in production) — honest that this
  is a demonstration, not a certified service.
- A4. Accessible (readable font sizes, keyboard navigation, contrast).
**Tests:** integration (settings CRUD, delete flow, audit), e2e (toggle →
behavior change), Vitest (modal/confirmation), a11y checks in Playwright.
**Status:** partial (Phase 1, 2026-12-19). Done: plain-language page with what
is stored (scan/report counts, active sessions, retention note), AI-explanation
and community-sharing toggles, retention months (1–60), JSON export
(`GET /privacy/export`, no password/session material), full account + data
deletion (`POST /privacy/delete {confirm:true}` after a focus-managed modal),
audit entry `privacy.delete` using a hashed email with `user_id=NULL`, and
account-security guidance (unique passphrase, sign out, HTTPS in production,
"this is a demonstration"). Settings persist via `PUT /privacy` and the UI
shows saved/field errors. Evidence: backend `tests/integration/test_privacy.py`,
`tests/integration/test_cleanup.py`, `tests/integration/test_auth.py` (deleted
account tests); frontend `tests/privacy-delete.test.tsx`, `tests/api.test.ts`;
Playwright smoke reachability. Open items: (1) the AI-explanation toggle's
behavioral effect cannot be exercised until the explanation endpoint exists
(Phase 2/3); (2) retention cleanup is a manual CLI, not scheduled; (3) export
and delete are covered by component + integration tests, not yet by a browser
e2e (deletion is destructive against the seeded demo database); (4) no automated
axe/accessibility audit yet — keyboard handling and labels are implemented but
not independently audited.

---

## Module H — Live cyber threat intelligence

### 39. Live Cyber Threat Intelligence Monitor
**Acceptance:**
- A1. Ingestion service fetches only configured public feeds/advisories whose
  terms permit it (config: `THREAT_FEED_URLS`); cached with TTL
  (`THREAT_INTEL_CACHE_TTL_MINUTES`); quota/respectful refresh (manual refresh
  admin-gated + auto-refresh throttled).
- A2. Each item displays: source + publication time; category; affected
  product/service **only when confirmed by the source**; freshness label
  (fresh/stale/unknown); confidence + limitations; educational explanation;
  link to the authoritative advisory.
- A3. Wording discipline: items are "published reports", never "observed
  attacks"; no claim that any website is under attack because it appears in a
  feed; no unauthorized probing anywhere in the code path.
- A4. Feed unavailable/empty ⇒ clear "source unavailable" state per source;
  seeded **clearly-labeled sample** items may demonstrate the UI but are marked
  `source: sample` and never presented as live.
- A5. Trend dashboard (Recharts) shows counts by category/time from ingested
  items only; no invented trends.
**Tests:** unit (parser per feed format, freshness calc), integration with
mocked feeds (success, 403, timeout, malformed, empty), e2e (dashboard states),
security (no outbound call to user-supplied URLs from this module).
**Status:** partial (Phase 5 backend, 2026-12-20). IMPLEMENTED + tested with
mocked providers: honest source states (live/cached/sample/unavailable),
clearly-labelled seeded samples (never presented as live), config-only feed
URLs (never user-submitted), redirects disabled, 10 s timeout, 1 MB streaming
cap, item-count cap, defensive parsing, http(s)-only advisory URLs,
role-gated audited throttled refresh, no-network-when-unconfigured proof.
NOT DONE: no external source is connected - terms/quota verification is
pending operator input (AGENTS.md Module H rules; no free permitted source was
verifiable in this environment, so per the mission the interface + honest
unavailable state is the deliverable); live ingestion NOT VERIFIED; the trends
endpoint (39-A5) is not built (no trends surface in the frontend contract);
browser e2e: OpenCode B. Evidence: `tests/integration/test_threats.py`,
`tests/unit/test_threat_feeds_units.py`.

---

## Cross-cutting: synthetic dataset specification

> **Update (D-024, 2026-12-20):** the product is English-only. The message dataset is
> `tests/data/messages_en.json` (the Hindi message fixture set was removed with the
> Hindi detection cues); `urls.json` is language-neutral. Historical Hindi lesson rows
> in the seeded database are retained but not surfaced. Fixture metrics are regression
> indicators, not real-world accuracy claims (see `tests/data/README.md`).

Used by Modules B/C tests and Phase 2 metrics (lives in `backend/tests/data/`):

- Buckets: `legitimate`, `suspicious`, `ambiguous` × languages `en`, `hi`.
- Targets (initial, to be expanded in Phase 2): ≥ 60 messages and ≥ 60 URLs per
  bucket-language where feasible; every sample has expected category labels and
  an `ambiguity_note`.
- All content fictional; no real phone numbers, emails, URLs or brand credentials
  (brands referenced for lookalike education use official domain spellings only).
- Metrics reported per language: precision, recall, false-positive rate;
  ambiguous bucket evaluated for confidence behavior, not binary correctness.
