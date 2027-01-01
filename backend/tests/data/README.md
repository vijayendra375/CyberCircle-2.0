# Synthetic detection datasets (Phase 2)

Labelled fixture samples for the deterministic message/URL detection engines.
**All content is fictional and synthetic** — invented people, reserved-style
domains (`.example`), and made-up messages. No real personal data, phone
numbers, emails or credentials appear.

**English-only (D-024).** The product is English-only; the Hindi message
dataset was removed with the Hindi detection cues. Historical Hindi rows in
the seeded database (lessons) are retained but no longer surfaced by search.

## Files

| File | Kind | Buckets |
| --- | --- | --- |
| `messages_en.json` | message (English) | 22 legitimate / 23 suspicious / 7 ambiguous |
| `urls.json` | url (strings, language-neutral) | 6 legitimate / 13 suspicious / 9 ambiguous |

## Sample schema

```jsonc
{
  "id": "en-susp-05",          // stable id, used in test output
  "bucket": "suspicious",      // legitimate | suspicious | ambiguous
  "text": "...",               // message sample (messages_en.json)
  "url": "...",                // URL sample (urls.json)
  "expected_categories": ["credential_request", "urgency"],
  "note": "why this sample exists / what it exercises"
}
```

## Label semantics (important)

- **Category-level labels.** Tests assert `expected_categories ⊆ detected`.
  Since the Phase 2B engine rewrite (D-025) each rule owns its own cue
  patterns, so one weak cue fires only its own rule; scores accumulate
  across rules and categories.
- `legitimate` → expected: **no medium-or-higher severity findings**, low
  risk score, score < 25. Security-warning samples (legit-13/14) mention
  OTP/password/CVV inside explicit negation context; the safety-context
  guard (feature 9) downgrades those matches to **info-severity
  contradictory evidence with weight 0** — disclosed, never scored, and
  never counted as a false positive by the metrics below.
- `suspicious` → expected: every listed category detected **and** risk score
  ≥ 25 (at least medium). `"other"` is the obfuscation category (feature 12:
  zero-width characters, digit/symbol substitution, character-splitting
  spacing).
- `ambiguous` → expected: **never high/critical**, confidence < 1.0
  (URL confidence is always capped at 0.76 in Phase 2 because the reputation
  lookup is unconfigured — feature 19-A2).

## Metrics

`tests/unit/test_detection_message.py` and `test_detection_url.py` compute
per-set recall and scored false-positive rate and assert regression guards
(any-indicator recall ≥ 0.99, medium-or-higher recall ≥ 0.99, scored FPR ≤ 0.10). The evaluation command
(`python -m app.evaluation`, M3) additionally prints a confusion matrix.
Because the set is small and hand-crafted to exercise each rule, these
numbers are **regression indicators, not real-world estimates**. They detect
behaviour changes, not population accuracy. The AGENTS.md target (≥60
samples per bucket-language) is not yet reached for messages — recorded as
a limitation in `docs/BUILD_STATUS.md`.

## Known limitations

1. **Small hand-crafted set** (52 message samples, 28 URLs). Not a
   statistical benchmark; expand before any accuracy claims.
2. **Bare credential nouns fire by design.** Any mention of "password"/"OTP"
   fires the credential rules; the safety-context guard covers
   warning-style negations within ±90 characters, not every benign context
   (e.g. first-person "my password expires" still fires — documented).
3. **Substitution recovery is heuristic.** Digit substitution is recovered
   when adjacent to letters; symbols only mid-word. Exotic encodings
   (homoglyph Cyrillic in messages, homoglyphs mixed with leet, base64) are
   out of scope for Phase 2.
4. **Character-splitting spacing is detected, not decoded.** Split text is
   flagged via the SPACING rule; cues are not recovered from fully split
   words (documented in the ambiguous bucket).
5. **URL brand list is local and finite** (28 educational brands); lookalikes
   of brands outside the list are not detected.
6. Ambiguous buckets encode *current* engine behaviour; if rules change, the
   bucket expectations must be re-reviewed (that is the regression guard).