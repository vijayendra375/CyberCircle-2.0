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
