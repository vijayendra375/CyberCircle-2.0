# Independent held-out detection benchmark

The existing messages_en.json and urls.json fixtures are synthetic, hand-authored
regression tests. They are useful for regression detection, but they are **not**
independent evidence of real-world accuracy. Do not quote their results as
precision, recall, or false-positive rates for actual users.

## Required held-out data

Create labels.jsonl from a legally usable, independently sourced dataset. Do not
collect private messages, credentials, real student conversations, or personal URLs.
Use public, licensed, privacy-safe examples or independently authored test cases.
Do not fetch or visit any submitted URL; the CyberCircle engine must continue to
analyze URL strings only.

Each JSONL record must contain:

{
  "id": "unique-case-id",
  "kind": "message",
  "label": "suspicious",
  "input": "A privacy-safe example message",
  "source_reference": "dataset name, version, licence, record id or provenance",
  "labeler_id": "reviewer-identifier",
  "independently_labelled": true,
  "adjudicated": true,
  "split": "held_out"
}

For URL records, set kind to url and put the URL string in input.
Labels are binary: legitimate or suspicious. Exclude ambiguous records from
this binary benchmark rather than forcing uncertain labels.

## Anti-leakage and review protocol

1. A reviewer who did not write or tune the detection rules labels the examples.
2. A second reviewer adjudicates disagreements; retain provenance and label decisions.
3. Keep held-out IDs and inputs out of rule development and tuning.
4. Freeze a dataset version and SHA-256 hash before evaluating a release.
5. Report message and URL results separately, including TP/FP/TN/FN, precision,
   recall, specificity, false-positive rate and F1.
6. Investigate errors; never tune on this held-out set and then report it as held-out.
7. Repeat on a new untouched sample after any tuning.

The evaluator defaults to at least 100 examples per modality, at least 30 in each
class, recall >= 0.90, and false-positive rate <= 0.05. These are project release
gates, not a claim that the thresholds are industry standards. Adjust them only
through a documented maintainer decision.

## Run

From backend/:

    python scripts/detection_benchmark.py

The script deliberately fails while the independent dataset is absent or does not
meet provenance, sample-size, or performance requirements. This repository does
not currently contain the required independent labels, so the benchmark remains
a release gate rather than a completed accuracy claim.
