# Detection data sources and boundaries

## Included development source

The message development corpus includes 120 English examples from the public IMC 2025 Smishing Dataset and 120 developer-authored synthetic benign controls. Full provenance and limitations are documented in `backend/tests/data/development/README.md`.

Agarwal et al., ACM IMC 2025, DOI: https://doi.org/10.1145/3730567.3764431. Dataset repository: https://github.com/reportsmishing/Smishing-Dataset-IMC25. Licence: CC BY 4.0. The paper notes that user reports are not all verified and may include unrelated awareness posts. Source records are therefore weak positive development labels, not adjudicated ground truth.

## Additional candidate sources (not yet imported)

- UCI SMS Spam Collection, DOI: https://doi.org/10.24432/C5CC84, CC BY 4.0. Historical English spam/ham; useful as a supplementary spam/benign control set, but generic spam must not be equated with fraud or phishing.
- SMS Phishing Dataset for Machine Learning and Pattern Recognition, Mendeley Data (Mishra and Soni, 2022), 5,971 labelled messages, CC BY 4.0 as catalogued by the National Library of Medicine. Labels distinguish ham, spam and smishing; retain the original classes.
- LegitPhish, 101,219 labelled URLs, Data in Brief 63 (2025), DOI: https://doi.org/10.1016/j.dib.2025.111972, CC BY 4.0. Candidate URL development/validation data. Do not merge URL data into message metrics.
- CompPhish, 15,358 URLs, Data in Brief (2026), DOI: https://doi.org/10.1016/j.dib.2026.113219, CC BY 4.0. Candidate URL development source; verify dataset version and exact data terms before import.

## Evaluation discipline

Development, validation and held-out datasets must remain disjoint. Record dataset version, source hash, source record IDs, license, transformations and label quality. Never claim model accuracy from synthetic controls or user-reported positives. Report message and URL metrics separately, including TP/FP/TN/FN, precision, recall, specificity, false-positive rate and F1. Do not fetch, resolve, open or probe submitted URLs during detection.
