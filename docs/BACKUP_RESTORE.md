# BACKUP / RESTORE — CyberCircle 2.0

## Policy

- Before ANY database change: copy `backend/cybercircle.db` into
  `backend/backups/` (gitignored). Copy only — the original is never moved,
  replaced or deleted.
- Restore drills happen on a TEMPORARY copy, never over the live database.
- `alembic downgrade`, table drops and `.db` deletion are STOP-and-ask
  operations for the maintainer.

## Restore drill — 2026-12-19 (H6, real output)

Source backup: `backend/backups/cybercircle_pre_sprint2_20261219_163837.db`
(311,296 bytes). Restored into a temporary copy
(`%TEMP%\opencode\restore_drill.db`), inspected, then deleted.

```
backup=cybercircle_pre_sprint2_20261219_163837.db bytes=311296
a1b2c3d4e5f6 (head)
alembic: [('a1b2c3d4e5f6',)]
users 4
scans 19
findings 43
evidences 46
lessons 14
risk_assessments 19
ai_explanation_text present: True
temp copy deleted: True
```

Result: **PASS** — the backup restores at the expected Alembic head, the
`ai_explanation_text` column is present, and all key tables carry their rows.
The live `backend/cybercircle.db` was not touched. The temporary copy was
removed after inspection.

## Limitations (honest)

- The drill was run on the same machine; a cross-machine restore is NOT
  VERIFIED.
- Backups are point-in-time file copies; there is no WAL/continuous
  backup strategy (documented limitation for a demo SQLite setup).