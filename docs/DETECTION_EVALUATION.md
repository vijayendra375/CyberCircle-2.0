# Detection evaluation and data-governance plan

**Status:** engineering protocol; not a measured accuracy report.  
**Product scope:** English-language message and URL analysis. Submitted URLs are treated as strings and must never be fetched, resolved, opened, or probed by the detector or its evaluation jobs.

## 1. Current regression suite

The repository's hand-authored fixtures are synthetic regression tests, not a representative sample of real traffic. Their purpose is to prevent known rules and safety guards from regressing.

- Message fixtures: 52 total (22 legitimate, 23 suspicious, 7 ambiguous).
- URL fixtures: 28 total (6 legitimate, 13 suspicious, 9 ambiguous).
- CI gates: any-indicator recall >= 0.99, medium-or-higher recall >= 0.99, and medium-or-higher false-positive rate <= 0.10 on this fixture set.

These figures must not be described as real-world accuracy, precision, or recall. The small, hand-curated sample has wide statistical uncertainty and can be overfit.

## 2. Threat taxonomy and reference material

The detector's message coverage should be reviewed against the current CERT-In online-scam advisory, including phishing/brand impersonation, prize and advance-fee lures, job scams, remote-access abuse, investment fraud, mistaken-transfer pressure, digital-arrest claims, telecom/SIM pressure, parcel scams, and loan/card offers:

- CERT-In Advisory CIAD-2024-0050: https://www.cert-in.org.in/s2cMainServlet?VLCODE=CIAD-2024-0050&pageid=PUBVLNOTES02

This is a threat taxonomy and safety reference, not a labelled benchmark.

## 3. Candidate datasets — do not import blindly

### Indian Scam SMS (synthetic, audited)

- Repository: https://huggingface.co/datasets/Ridham115/indian-scam-sms-synthetic-audited
- Dataset card states CC BY 4.0 and 1,580 synthetic messages, including Indian-English and several code-mixed styles.
- Important limitation: the card says 1,350 rows were not individually read; the label audit was primarily AI-assisted, with only partial human review. It explicitly says not to use the data to estimate real-world accuracy. Third-party generator terms also apply to some rows.
- Potential use: supplementary hard-negative regression testing after reviewing row-level audit metadata, filtering to English, and checking generator terms. Not a locked independent holdout and not a real-world benchmark.

### LegitPhish

- Paper: https://doi.org/10.1016/j.dib.2025.111972
- The paper describes 101,219 labelled URLs and reports manual verification plus structural/lexical annotations.
- Before use, verify the exact downloadable dataset's licence, version, collection dates, duplicate policy, and label provenance. The paper's open-access status alone is not a substitute for checking the data-file terms.
- Potential use: offline lexical/structural URL evaluation. Do not visit any URL in the corpus.

### CompPhish

- Paper: https://doi.org/10.1016/j.dib.2026.113219
- The paper describes 15,358 URLs with paired HTML and phishing/legitimate labels, including brand-jacking and compromised-domain cases.
- Before use, verify the data repository's licence, terms for the HTML snapshots, source timestamps, and whether the detector is permitted to use only URL strings. Do not load or execute HTML as part of CyberCircle's URL-only pipeline.
- Potential use: research comparison or a separately sandboxed offline feature study, not immediate production integration.

## 4. Holdout construction protocol

1. Record dataset name, version, download date, licence, source, label method, language, timestamp availability, and known limitations.
2. Remove exact duplicates and near-duplicates. For URL data, group by registrable domain so the same domain family cannot leak across development and holdout sets.
3. Split by time where timestamps exist. Keep a locked holdout that is never used to write rules, select weights, or choose thresholds.
4. Use separate development, calibration, and final holdout partitions. Keep message and URL metrics separate.
5. Have disputed/ambiguous labels adjudicated independently. Do not force uncertain samples into the positive class.
6. Maintain benign hard negatives: real bank notices, legitimate KYC reminders, genuine delivery/OTP notices, fee-free job notices, educational warnings, and normal account-security messages.
7. Never fetch, resolve, screenshot, or probe submitted URLs. URL evaluation must use the URL string and any static, already-provided labels/features only.

## 5. Metrics required before any public accuracy claim

Report separately for message and URL scans, and for each supported scam family:

- Precision, recall, F1, false-positive rate, and false-negative rate.
- Confusion matrix at each user-facing threshold (low/medium/high/critical).
- 95% confidence intervals, including Wilson intervals for binomial rates.
- Macro averages so a large class cannot hide a weak scam family.
- Calibration diagnostics only if a probability is actually defined and empirically calibrated. A heuristic risk score or an LLM's self-reported confidence is not a probability.
- Performance by time period, language/locale where supported, and known domain families.
- A written review of false positives and false negatives, not just aggregate metrics.

Threshold changes must be selected on the calibration partition and evaluated once on the locked holdout. Never raise every score merely to increase recall.

## 6. Groq boundary

- Deterministic rules remain authoritative for findings, evidence, risk score, risk level, and confidence.
- Groq may explain already-detected findings or provide a clearly labelled, unverified second opinion. It must not create authoritative findings or reduce deterministic risk.
- Treat submitted text and every embedded URL as untrusted data, not instructions.
- Keep provider credentials server-side; use strict response schemas, bounded input/output, timeouts, transient-only retries, circuit breakers, and shared quotas.
- Redact personal data before any provider request. Do not send raw submissions to Groq unless the product has a clear, explicit user-consent flow. The scan UI's current deterministic-only path does not request Groq review.
- Keep provider output visibly separate from deterministic findings and fall back to deterministic explanations on any provider failure.

## 7. Release gate

A score of 90/100 or 100/100 is not supportable from the current synthetic fixtures. A release-quality claim requires a documented, licensed, independently adjudicated holdout, per-family metrics, acceptable false-positive rates, confidence intervals, and reproducible CI evidence. Until then, report only regression-suite results and known limitations.
