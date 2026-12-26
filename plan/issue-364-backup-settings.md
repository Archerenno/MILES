# T2 Backup settings: destination, passphrase and keep counts

## Source

Issue #364, part of epic #40. [Epic scope](epics/issue-40-encrypted-backups-restore/scope.md) §2.6, §3.2, §4 and risks 21, 23, 39, 42, 43.

## Acceptance criteria

- `MILES_BACKUP_DIR` is unset by default; blank counts as unset. It is never guessed from the `OneDrive` variable.
- `MILES_BACKUP_PASSPHRASE` is a `SecretStr`; blank counts as unset, otherwise kept exactly as typed.
- `MILES_BACKUP_KEEP_DAILY`, `_WEEKLY`, `_MONTHLY` default to 7, 4 and 6, with minimums 1, 0 and 0.
- On when folder and passphrase are both set, off when neither is, incomplete when only one is.
- `fake_settings` sets the two optional fields to unset.
- `.env.example` says plainly that a backup can't be restored without the passphrase, with invented example values.
- Existing settings behave as before.

## Approach

- `src/miles/config.py`: five fields. The existing blank-to-unset validator also covers `backup_dir` and `backup_passphrase`. `backup_dir` gets no resolving validator, so a relative value stays relative for T6 to report as `destination_unsafe`, and never stops the start.
- One property, `Settings.backup_setup`, returns `BackupSetup.ON`, `OFF` or `INCOMPLETE`, so later tasks don't each repeat the rule. The names match the states in scope §3.9.
- `.env.example`: both optional keys stay blank (the drift test requires the file to equal the defaults); invented examples are in comments. It also warns about `${...}`, which `python-dotenv` expands even inside single quotes.
- `tests/fake_claude_server.py`: `fake_settings` passes both optional fields as `None`.
- `docs/architecture.md` "Settings" and `docs/setup/local-setup.md`: add the five keys to the lists.

## Assumptions

- ASSUMED: The two settings lists are updated in this PR, not left to Summarize (because the issue names both files, and their key counts would be wrong once this merges).
- ASSUMED: The keep counts have no upper limit (because neither the issue nor the scope gives one).
