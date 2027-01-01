# Message development corpus

This is a **development-only** corpus of 240 English message examples. It is not a sealed test set, not a production model training set, and not evidence of real-world accuracy.

## Composition

- 120 source-derived positive examples from the IMC 2025 Smishing Dataset, stratified across banking, government, delivery, telecom, wrong-number impersonation, other and spam categories.
- 120 developer-authored synthetic legitimate controls covering school, banking notices, completed payments, utilities, delivery, employment, government notices, health appointments, subscriptions, family coordination, security education and appointments.
- All source-derived examples use the paper's English-language text field only. Sender IDs, phone metadata, network metadata and raw URL fields are not imported. Placeholders and detected contact details are redacted.
- Source records are public user reports and are **not independently verified ground truth**. Their labels are retained as reported-positive development labels only. Do not describe recall on this subset as real-world recall.
- Synthetic benign controls are designed to probe false-positive behaviour; they are not genuine user messages.

## Source and attribution

Agarwal, Sharad; Papasavva, Antonis; Suarez-Tangil, Guillermo; Vasek, Marie. “Fishing for Smishing: Understanding SMS Phishing Infrastructure and Strategies by Mining Public User Reports.” ACM Internet Measurement Conference 2025. DOI: https://doi.org/10.1145/3730567.3764431.

Dataset repository: https://github.com/reportsmishing/Smishing-Dataset-IMC25
Dataset file: `dataset/final_dataset_output.csv`
Source Git blob SHA-1: `c16a7d40c19624ffa8c63ad4872fbb0c62d6faa6`
Licence: Creative Commons Attribution 4.0 International (CC BY 4.0), as stated in the source repository's LICENSE.txt and README.

The paper documents that forum reports can include non-smishing posts or imperfect labels. Therefore, these examples are suitable for development and error discovery only. Do not use this corpus as the independent held-out benchmark.

## Reproducibility

The source record line for every source-derived example is retained in its JSONL metadata. The corpus has no user-submitted CyberCircle data. No submitted URL is visited, resolved or fetched by the detection engine.

## Evaluation

Run from `backend/`:

    python scripts/development_corpus_report.py

The report distinguishes the observed detection rate on source-reported positives from the false-alarm rate on synthetic controls. These are development diagnostics, not an accuracy claim. Keep the separately adjudicated held-out benchmark in `tests/data/held_out/` untouched.
