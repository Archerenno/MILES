# T9: `miles backup verify`

## Source

Issue #371 (epic #40, task T9). [Scope](epics/issue-40-encrypted-backups-restore/scope.md) §2.9, §3.7, §4 and risks 8, 10 to 12, 37, 42, 43. [Tasks](epics/issue-40-encrypted-backups-restore/tasks.md) T6, T7 and T10 for what they rely on.

## Acceptance criteria

1. `miles backup verify` checks the newest backup of this install's set; `miles backup verify <file>` checks that file.
2. It uses `MILES_BACKUP_PASSPHRASE` when set, otherwise asks with hidden input. `--ask-passphrase` always asks. The passphrase is never an argument and never echoed.
3. Success and every failure code have fixed wording, with different advice for a wrong passphrase and a damaged file. Failure exits 1.
4. No message shows a setting's value or an exception's text.
5. It creates no set id, database or destination folder, and leaves no plain data behind, also after Ctrl+C.
6. It works while MILES is running, including during a backup run, and neither disturbs the other.
7. `miles` and `miles serve` behave as before.

Added from constraints: `check_private_dir` applies before anything is written; failures don't say "MILES could not start"; `docs/setup/backups.md` gets this as its last setup step.

## Approach

- `miles.backup.workfolder` (new) settles the sharing of `backup-work/`. A command gets its own `command-<random>/` subfolder and holds a shared lock on `backup-work/commands.lock` while it lives. The lock is an SQLite transaction, so it works on every system and ends when the process dies. A clean-up takes the lock exclusively; only then are command folders abandoned and removed. `clear_work_folder` is what the app's start and each run (T6, T7) call: it removes everything else too, never follows a link, and keeps command folders that are in use.
- A `backup-work` that is a link or junction elsewhere is refused.
- `miles.backup.restore` writes staged private files through an extended-length path on Windows, because staging makes paths longer (`docs/TODO.md`, from PR #407). The same is used to remove them.
- `miles.cli`: `backup verify [file] [--ask-passphrase]`. All wording lives there, one entry for each `Failure`. The file is found before the passphrase is asked for.
- Argument errors under `backup` get a fixed message, because argparse would echo a passphrase typed as an argument.
- `Failure.DESTINATION_UNSAFE` is added for a relative `MILES_BACKUP_DIR`.

## Assumptions

- ASSUMED: without a file, a missing set id is reported with advice to give the file, never by guessing among other sets' files (because another set belongs to another install).
- ASSUMED: a successful check with the passphrase from settings says that this didn't prove the password manager's copy, and the guide's step uses `--ask-passphrase` (because that proof is the point of the command).
- ASSUMED: if the plain files can't be removed, the command says so and exits 1, also after a good check (because plain data must not linger).
- ASSUMED: Ctrl+C exits 1 (because a stopped check proved nothing).
- ASSUMED: with no terminal that can hide the input, the command refuses instead of reading the passphrase visibly.
- ASSUMED: an abandoned command folder is removed by the next `verify`, or by the app's clean-up once T6 and T7 call it (because nothing on `main` runs at start yet).
