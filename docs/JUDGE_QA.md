# CyberCircle 2.0 — Judge Q&A

## What problem does it solve?

Students can receive convincing messages that impersonate banks, government services, employers, couriers, or people they know. CyberCircle teaches them to inspect the sender's claim, the requested action, pressure tactics, and suspicious URL structure before responding.

## What is technically different from a keyword checker?

The detection pipeline combines deterministic message rules, URL parsing, domain/brand similarity checks, obfuscation indicators, and explainable findings. Submitted URLs are treated as untrusted strings and are not fetched. The system returns rule IDs and evidence so a reviewer can understand why an indicator fired.

## Does AI decide whether something is a scam?

No. Deterministic detection is authoritative for the risk score and findings. The optional Groq integration is downstream and can help explain existing evidence; it must not lower or replace deterministic findings. If Groq is unavailable, deterministic analysis remains available.

## Does CyberCircle open or visit the URL?

No. The scanner analyses the submitted URL string. It does not resolve DNS, visit the page, crawl it, or submit requests to the destination.

## Can it guarantee that a low-risk result is safe?

No. A low score means the current rules found few indicators. New scam campaigns, unfamiliar brands, and context not represented in the rules can be missed. Users should verify through official channels.

## How was detection accuracy measured?

Unit tests and synthetic regression fixtures verify known behaviours; they are not independent evidence of real-world accuracy. A separate held-out dataset with provenance, independent labels, adjudication, and benign controls is required. The release gate is at least 90% recall and under 5% false-positive rate separately for message and URL samples. Those thresholds must not be claimed until the unseen dataset passes.

## What happens if a student already interacted with a scam?

Scam Rescue provides separate guided steps for clicking a suspicious link, sending money, sharing credentials, or installing an unfamiliar app. It includes India's 1930 cyber-fraud helpline and cybercrime.gov.in, plus a redacted incident-summary preview. The page does not automatically submit the summary.

## How are passwords handled?

The backend uses a modern password-hashing configuration and supports legacy account verification during migration. The release must retain login compatibility for existing users while enforcing the current password policy for new or changed passwords. Do not claim NIST conformance until the exact policy and test evidence have been reviewed.

## Is the live production service ready?

Do not claim production readiness from CI alone. The exact release commit must be deployed to both apps, production migrations must be applied only after a verified encrypted backup and restore into an empty database, and the live signup, email, login, scan, reset, and logout journey must pass.

## What are the main limitations?

- Heuristic detection can miss novel or carefully worded scams.
- External domain reputation is not a substitute for local URL analysis and is not assumed to be configured.
- A brand name in a message does not prove the sender's identity.
- Independent holdout accuracy, independent penetration testing, and live production verification are separate release gates.

## What is the AI-use disclosure?

CyberCircle uses optional Groq-powered explanations downstream of deterministic detection. The AI is not the source of the risk score and is not an authentication or authorization authority. Do not claim that an external AI provider never retains data unless the provider's current terms and the application's configuration have been independently verified.
