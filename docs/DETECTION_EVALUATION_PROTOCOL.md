# CyberCircle Detection Evaluation Protocol

**Status:** evaluation plan; not a claim of benchmark performance.  
**Applies to:** deterministic message and URL rules.  
**Product boundary:** English-only analysis; URLs are parsed as strings and are never fetched, resolved, opened, or probed by the detector.

## 1. Threat classes to cover

Maintain separate labeled examples for:

- Bank impersonation and KYC-update pressure.
- Utility disconnection threats combined with payment instructions.
- New-number identity claims combined with transfer requests.
- Job/task offers that require deposits, recharges, or registration fees.
- Digital-arrest and law-enforcement impersonation pressure.
- Threats to expose private images or use them for blackmail.
- Credential and OTP requests, payment pressure, suspicious links, lookalike domains, and Unicode homographs.

These are indicator classes, not proof that a sender or domain is malicious. Keep the original evidence and rule IDs visible to reviewers.

## 2. Dataset construction

Use a documented mix of:
1. Official public advisories and awareness material.
2. Synthetic examples written from the advisory patterns.
3. Benign controls that resemble scam wording but have legitimate context.
4. Ambiguous examples where the correct output is uncertainty rather than a definitive verdict.

Do not bulk-scrape private messages, personal data, or user-submitted content. Do not copy victim stories verbatim into fixtures. Keep examples synthetic or appropriately de-identified, record provenance, and check source terms before reusing material.

Official reference material:
- I4C / National Cyber Crime Reporting Portal, Digital Arrest advisory (6 March 2025): https://cybercrime.gov.in/Webform/theme/resources/advisories/ADVISORYTAU-ADV-003DigitalArrest06.03.2025.pdf
- RBI Financial Education, KYC Fraud awareness leaflet: https://www.rbi.org.in/FinancialEducation/FLW2026/English/69656_RBI%20FLW%20KYC%20Fraud%20POSM_Leaflet%20A5.pdf
- CERT-In, Digital Safety Compass Handbook, fake job proposals: https://www.cert-in.org.in/PDF/CSH_Booklet25.pdf
- CERT-In, AI-enhanced phishing and social engineering booklet: https://cert-in.org.in/PDF/AI_booklet.pdf

## 3. Split discipline

Keep three disjoint sets:
- **Development:** used to design and tune rules.
- **Validation:** used to compare candidate thresholds and inspect false positives.
- **Holdout:** sealed until a candidate is frozen. Do not tune patterns or weights against holdout failures and then report the same holdout as independent evidence.

Deduplicate exact and near-duplicate messages across all splits. Track the source family and scam archetype so a large cluster of similar examples cannot dominate the reported score.

## 4. Required metrics

Report counts and rates, not just one accuracy percentage:

- Per-archetype recall and false-negative rate.
- Precision and false-positive rate on benign examples.
- Macro-F1 and micro-F1.
- Confusion matrix for low / medium / high / critical.
- Results by message archetype and URL indicator family.
- Number of examples in each bucket, dataset date, rule/scoring version, and known limitations.

A zero false-positive result on a small benign sample is not evidence of a zero real-world false-positive rate. Publish the denominator and avoid claims such as “90% accurate” unless the evaluation set, labels, and calculation are disclosed.

## 5. Safety and wording rules

- A low score means only that the current rules found few indicators; it does not establish that content is safe or legitimate.
- Do not label a message or URL “confirmed phishing” without a trustworthy external confirmation source.
- Never tell users to open a suspicious URL to test it.
- Keep AI explanations downstream of deterministic findings. AI must not override scores, findings, permissions, or authentication decisions.
- For high-risk coercion or threats, show calm, non-graphic advice to stop engaging and seek help from a trusted adult or appropriate official support.
- Keep raw message retention limited and explain it clearly. Never place raw user content or secrets in test fixtures, logs, screenshots, or demo recordings.

## 6. Release gate

Before claiming a material detection improvement:
1. Run the full backend test suite and Ruff.
2. Run the frozen holdout evaluation and publish the per-class results.
3. Review every new false positive and false negative.
4. Test the deployed API with the same versioned cases in a non-production or isolated test environment.
5. Record the exact commit, scoring version, dataset version, date, test counts, and any unverified integrations.

Passing unit tests proves the implemented assertions passed. It does not prove real-world scam detection coverage, email delivery, or production end-to-end reliability.


## 7. Current evidence status and holdout admission

**No independent, adjudicated holdout dataset is currently available.** The
existing hand-crafted message/URL fixtures are regression tests only. The
development message corpus contains public user reports that are not
independently verified and developer-authored synthetic controls. Neither
dataset is a gold-standard holdout and neither may be described as real-world
accuracy evidence.

Every future holdout record must include a stable unique ID, kind
(`message` or `url`), redacted input, label
(`suspicious`, `legitimate`, or `ambiguous`), category, rationale,
source name/reference/record, explicit licence or permission evidence,
collection date, and a duplicate-group identifier. It must also record
`split: holdout`, `independently_labelled: true`,
`adjudicated: true`, and at least two independent annotators. Disagreements
must be resolved by a documented consensus or third-reviewer process.
AI-only labels do not count as independent adjudication.

Reject records with unclear licensing, missing provenance, exposed personal
information, credentials, or unresolved labels. Redact phone numbers, email
addresses, account identifiers, names and live tokens. Deduplicate exact and
near-duplicate messages, URL templates, domains and campaign variants before
splitting. Keep related campaigns in one split and split by source/campaign/time
rather than random rows to reduce leakage.

Freeze the holdout before evaluating a release candidate. Record a dataset
version and SHA-256 digest. Do not tune rules against holdout failures and
then report that same holdout as independent evidence; doing so invalidates it
for subsequent claims.

## 8. Metric definitions

The binary alert threshold is **risk_score >= 25** (medium-or-higher). Report
message and URL results separately, with raw denominators:

- TP, FP, TN, FN; precision, recall, specificity and FPR.
- 95% Wilson score intervals for each reported proportion.
- Per-category recall and false-positive breakdowns.
- Ambiguous-input escalation rate, including high/critical outcomes.
- Crashes, malformed-input handling and unavailable/abstained outcomes.

Do not pool messages and URLs into one headline score. Do not claim calibrated
confidence or population-level accuracy from a convenience sample. State
selection bias, class prevalence, source limitations and small-sample
uncertainty. A zero observed error rate is not proof of zero real-world risk.

## 9. CI policy

CI continues to run the synthetic fixture regression suite and development
corpus diagnostics. These protect known behaviours but are not independent
accuracy evidence. A future holdout evaluation must run only after a licensed,
reviewed, frozen dataset has been admitted. Until then, report its status as
**NOT AVAILABLE**, never silently as PASS.
