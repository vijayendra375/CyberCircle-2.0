# CyberCircle Supabase backup and recovery

## Current platform constraint

The connected Supabase organisation is on the Free plan. Supabase states that Free
projects do not receive automatic daily database backups; manual logical exports
are required. Daily managed backups are included on Pro and above. PITR and
restore-to-new-project are paid-plan capabilities. Do not enable PITR or upgrade
without reviewing the cost and obtaining approval.

Supabase database backups do not include Storage API object contents. This runbook
covers the PostgreSQL database used by CyberCircle, not external file/object storage.

## Safe recovery policy

- Never test recovery by restoring over the production project.
- Use a separate, empty disposable PostgreSQL database endpoint as the restore target. It may be a separate host, port, or isolated database instance; it must never be the production database.
- The restore target must have an empty public schema. The script refuses a
  non-empty target; it never drops tables or uses --clean.
- The script exports only the public schema, encrypts the archive with GPG
  AES-256, restores it transactionally to the isolated target, and verifies that
  expected tables and public.users exist.
- Keep the encrypted backup off the source machine and store the passphrase
  separately. Do not commit backups, database URLs, passphrases, or exports.
- A successful restore verifies database recoverability at that backup point;
  it does not restore Supabase Storage objects, Auth configuration, project
  secrets, DNS, or Vercel configuration.

## Manual backup + isolated restore drill

Install PostgreSQL client tools matching the source major version and GnuPG.
Run from a trusted machine with network access to both projects. Do not paste
database URLs or passphrases into chat, issue comments, or source files.

Set these environment variables in a private terminal session:

- SOURCE_DATABASE_URL: source project's PostgreSQL connection URL.
- RESTORE_DATABASE_URL: an empty disposable PostgreSQL database URL, distinct from the source endpoint.
- BACKUP_PASSPHRASE: a strong, unique passphrase of at least 20 characters.
- Optional BACKUP_OUTPUT: destination path for the encrypted .dump.gpg file.

Then run:

    python backend/scripts/backup_restore_check.py

The script will:
1. Validate both PostgreSQL URLs and require different database hosts.
2. Create a custom-format logical dump of public only.
3. Encrypt it using GPG AES-256.
4. Refuse to restore if the target has any public tables.
5. Decrypt only into a private temporary directory and restore in one transaction.
6. Verify the restored public table set and users table, then report aggregate counts.
7. Delete plaintext temporary files when it exits.

If the preview project's public schema is already populated, the script stops safely.
Do not empty it to make the test pass. Provision an approved, empty restore target
first; creating a Supabase project can have plan or billing implications.

## Recovery acceptance evidence

Record, without recording credentials or personal data:
- Source project reference and backup timestamp.
- Encrypted archive SHA-256.
- Restore target project reference.
- PostgreSQL client/server major versions.
- Restore exit status, public table count, users row count, Alembic revision.
- Time to complete and any errors.
- Confirmation that the production project was not modified.

A CI PostgreSQL round-trip test is useful regression coverage, but it is not a
substitute for this real Supabase-source-to-isolated-Supabase-target drill.
Until this drill is run successfully, the real Supabase backup recovery gate is
NOT VERIFIED.
