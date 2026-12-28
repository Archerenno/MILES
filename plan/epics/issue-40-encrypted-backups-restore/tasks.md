# Encrypted Backups & Restore (ML-21): Tasks

Scope: plan/epics/issue-40-encrypted-backups-restore/scope.md

## T1: Encrypted container for backups: passphrase to authenticated byte stream
- Depends on: none
- Risk: med
- Issue: #363

### Description
Creates the service package `src/miles/backup/` with its first part: the one module that encrypts and decrypts a byte stream with a passphrase. Everything else in the epic sits on this format, which is a long-term promise.

Touches: `pyproject.toml` and `uv.lock` (declares `cryptography`), the import guard tests, `docs/architecture.md`, new `docs/backup-format.md`.

Acceptance criteria:
- A stream round-trips at sizes 0, 1 byte, exactly 1 MiB, 1 MiB + 1 byte and several chunks, without the content being held whole in memory.
- The layout is that of scope §3.4 layer 1: header, key-check tag, 1 MiB AES-256-GCM chunks, STREAM-style nonces, header as associated data.
- Distinct results: `not_a_backup`, `unsupported_version`, `wrong_passphrase`, `damaged`.
- Tamper tests: flipped byte in header and data, cut-off file (also at a chunk boundary), reordered, dropped and appended chunks.
- A fixed test vector pins version 1.
- A planted marker passphrase never appears in errors, `repr`, logs or output.
- Only this module imports `cryptography`, pinned by a test. The package has its own import guard and an entry in `tests/test_api_imports.py`.
- `docs/backup-format.md` documents the container so that a short script using only `cryptography` could decrypt it.

### Start prompt
Build the encryption module of the new `miles.backup` service package. Read scope §2.8, §2.11, §3.1, §3.4, §3.11, §4 and risks 7, 10, 11, 13, 14, 41.

Key files: `tests/test_ai_imports.py` (copy for the guard), `tests/test_calendar_imports.py` (pinning a library to one module), `tests/test_api_imports.py`, `tests/test_ai_client_secrets.py` (marker pattern), `docs/architecture.md` (Service packages, Design decisions).

Constraints:
- scrypt parameters are read from the header, so tests can use small ones. Bound the accepted parameters, so a crafted header can't demand unlimited memory.
- Never release a chunk's plain text before its tag has passed. A caller must be able to tell a complete stream from one that failed late.
- Record `cryptography` (licence, reason, `pyrage` alternative) in "Design decisions" and as `ASSUMED:` for owner review. Change `uv.lock` only for this and keep the `[tool.uv]` entries.
- Put failure codes in one fixed list in the package that later tasks extend.

NOT here: tar, manifest or unpacking (T3, T4), settings (T2), file names and retention (T5), any wiring.

## T2: Backup settings: destination, passphrase and keep counts
- Depends on: none
- Risk: low
- Issue: #364

### Description
Adds the five backup settings of scope §3.2 and one way to ask whether backups are on, off or incomplete.

Touches: `src/miles/config.py`, `.env.example`, `tests/fake_claude_server.py` (`fake_settings`), `docs/architecture.md` "Settings", `docs/setup/local-setup.md`.

Acceptance criteria:
- `MILES_BACKUP_DIR` is unset by default; blank counts as unset. It is never guessed from the `OneDrive` variable.
- `MILES_BACKUP_PASSPHRASE` is a `SecretStr`; blank counts as unset, otherwise kept exactly as typed.
- `MILES_BACKUP_KEEP_DAILY`, `_WEEKLY`, `_MONTHLY` default to 7, 4 and 6, with minimums 1, 0 and 0.
- On when folder and passphrase are both set, off when neither is, incomplete when only one is.
- `fake_settings` sets the two optional fields to unset.
- `.env.example` says plainly that a backup can't be restored without the passphrase, with invented example values.
- Existing settings behave as before.

### Start prompt
Add the backup settings. Read scope §2.6, §3.2, §4 and risks 21, 23, 39, 42, 43.

Key files: `src/miles/config.py`, `tests/fake_claude_server.py`, `.env.example` and its drift test, the settings lists in the two docs.

Constraints:
- Path validators name the fields they cover, so a new path field gets nothing by itself. Unlike other paths, a relative `backup_dir` must not be resolved against the repo root.
- Scope §3.2 says a bad backup setting never stops MILES, except a value pydantic can't parse. So a relative folder can't be a start failure: keep it visible to the code that uses it, which will report `destination_unsafe` (T6). Out-of-range counts are refused like other settings today.
- The passphrase never appears in a `repr` or an error.
- `.env.example` notes that quotes, `#` and spaces at the ends can change the value.

NOT here: checking that the folder exists or is safe (T6), using the settings, the setup guide (T7), any settings UI.

## T3: Archive writer: consistent database snapshot and private folder as one tar stream
- Depends on: T1
- Risk: med
- Issue: #365

### Description
Produces what goes inside a backup: a consistent database snapshot plus every private file, as a streamed gzip tar ending in a manifest. T1 is needed for the package it lives in.

Touches: `src/miles/db/upgrade_copy.py` (copy routine made callable with a target), `src/miles/privatefiles.py` (used), `docs/backup-format.md`.

Acceptance criteria:
- The snapshot uses SQLite's online backup with the existing busy limit. Upgrade-copy behaviour and its tests are unchanged.
- A missing source database gives `database_missing` and creates no file. A locked one gives `database_busy`.
- Entries are `database/miles.db`, `private/<relative path>` (empty folders and `secrets/` included) and, last, `manifest.json` with the fields in scope §3.4.
- Everything in the "Left out, always" list of §3.3 is absent, including when `db_path` is outside the folder or has another name. Links and junctions are not followed, and are counted.
- A file that can't be opened fails with `source_unreadable`; one that changes size while read fails with `source_changed`.
- Nothing is held whole in memory.

### Start prompt
Build the snapshot and the archive writer in `miles.backup`. They write to any binary stream; encryption is applied by the caller. Read scope §2.2, §2.3, §2.5, §3.3, §3.4, §3.5 (steps 2 and 3) and risks 1 to 7.

Key files: `src/miles/db/upgrade_copy.py` and `tests/test_db_upgrade_copy.py`, `src/miles/db/migrate.py` (`current_revision`), `src/miles/privatefiles.py`, `src/miles/desktop.py` (`STORAGE_DIR_NAME`, `_is_real_dir`).

Constraints:
- The package can't import `miles.desktop`. Avoid a silent second copy of the `webview` name: pin the two with a test, or move the constant somewhere both may import.
- Run `check_private_dir` before the walk. Each file's resolved path must stay inside the resolved private folder.
- Open each file once; hash the bytes that go into the archive.
- Match upgrade copies with the same name pattern `upgrade_copy` uses, including `.partial.db`.
- The set id is a parameter here; T5 creates it.
- Synthetic data only. `.gitignore` drops `*.db`, so make databases in tests.

NOT here: reading an archive back (T4), work-folder lifecycle and destination (T6), set id and file names (T5).

## T4: Restore check: decrypt, unpack safely and prove a backup is whole
- Depends on: T1, T3
- Risk: med
- Issue: #366

### Description
The one routine that opens a backup file, unpacks it into a staging folder and proves it is complete. The automatic check, `miles backup verify` and `miles backup restore` all use it (scope §3.7, steps 1 to 4).

Acceptance criteria:
- A backup made with T1 and T3 unpacks to a private folder with the same relative paths and bytes, and a database byte-identical to the snapshot.
- Each result of scope §3.4 is reported with its own code: `not_a_backup`, `unsupported_version`, `wrong_passphrase`, `damaged`, `archive_unsafe`, `contents_mismatch`; plus `newer_than_code` for a database revision this code doesn't know.
- Unsafe entries are refused before anything is written for them: absolute, drive letter, backslash tricks, `..`, Windows reserved names, links, and anything outside `database/` and `private/`. Nothing is ever written outside staging.
- Missing, extra, resized or altered files, and a database failing `integrity_check` or `foreign_key_check`, give `contents_mismatch`.
- An older known revision passes.
- Nothing is held whole in memory. `docs/backup-format.md` covers reading a backup without MILES.

### Start prompt
Build the read side of `miles.backup`: file and passphrase in, checked staging folder and manifest out, or a fixed failure code. Read scope §2.4, §3.4, §3.7, §4 and risks 11, 13, 26 to 29, 32, 41.

Key files: the T1 and T3 modules in `src/miles/backup/`, `src/miles/db/migrate.py` (`alembic_config`), `tests/conftest.py` (`write_revision`, `head_revision`).

Constraints:
- The staging folder is a parameter. The caller owns its creation and removal; a failure must leave nothing outside it.
- Check names by code of our own on every platform, so CI on Linux covers the Windows cases. Two names that differ only by case would collide on Windows: refuse them.
- Opening the staged database must not leave journal files or change its bytes.
- Expose the restored database's hash, so T6 can compare it with the snapshot.
- Codes only: no path or exception text in errors or logs.

NOT here: moving files into place (T10), CLI and prompts (T9, T10), the backup run (T6).

## T5: Backup file names, set id and the retention rule
- Depends on: T1
- Risk: med
- Issue: #367

### Description
Decides which files in the destination belong to this installation and which old ones to delete. Kept apart from the run because a mistake here deletes real backups. T1 is needed for the package it lives in.

Acceptance criteria:
- Names are `miles-<set id>-<YYYYMMDDTHHMMSSZ>.milesbackup`; making and parsing them round-trips, and anything else is not a match.
- The set id is eight random hex characters in `<private_dir>/backup-set-id`, created only when asked for and reused afterwards. A malformed file gives a defined result, never another set's id.
- Listing returns only this set's final-named regular files, newest first, and never opens them.
- The retention rule is pure and follows scope §3.6: newest file of each of the latest N UTC days, ISO weeks and months that have a backup. The file just written is always kept.
- Tests cover gaps, several backups a day, year and ISO-week edges, zero weekly or monthly counts, and a clock set back.
- Pruning deletes only full-name matches of this set, no links, and carries on past a file it can't delete. Files of another set, `.partial` files and unrelated files survive.

### Start prompt
Build the naming, set id, listing, retention and prune parts of `miles.backup`. Read scope §3.4 (file name), §3.6, §4 (reliability) and risks 16, 19, 21, 47, 48.

Key files: `src/miles/db/upgrade_copy.py` (`prune_copies` pattern), `src/miles/privatefiles.py` (`write_bytes_atomic`, `check_private_dir`), `miles.db.base.utc_now`.

Constraints:
- Keep the rule (names and counts in, names to delete out) separate from the code that deletes.
- Reading the set id must be possible without creating it, because T9 must not write one.
- "The folder can't be listed" must be distinguishable from "no backups".
- Two backups in the same second would share a name: make that impossible or a defined failure, never a silent overwrite.
- Reading names must not download online-only files.

NOT here: running a backup or cleaning `.partial` files (T6), the due rule (T8), settings (T2; take the three counts as parameters).

## T6: One full backup run: snapshot, encrypt, copy, test-restore, accept, prune
- Depends on: T2, T4, T5
- Risk: med
- Issue: #368

### Description
Joins the parts into one function that makes one verified backup, following scope §3.5 step by step. Nothing in the app calls it yet, so no real data moves when this merges.

Acceptance criteria:
- A run on synthetic data puts exactly one final-named file in the destination; a planted marker string and private file names are not found in it.
- Invariant: a final name exists only if the file passed the restore check and the restored database hash equals the snapshot's.
- Checks come first and change nothing: `incomplete_settings`, `private_dir_unsafe`, `database_missing`, `destination_missing`, `destination_unsafe`. The destination is never created. It is unsafe if relative, inside the repo, inside the private folder, or containing the database.
- A failed copy, a damaged copy or a differing snapshot removes the `.partial` file and prunes nothing. Codes include `write_failed` and `verify_failed`.
- Pruning runs only after acceptance; a failed delete doesn't fail the backup.
- `<private_dir>/backup-work/` is emptied at the start and end of each run, on success and failure. `.partial` files of this set left by a killed run are deleted at the next run.
- Every failure ends as a fixed code; logs hold the code and class name only.

### Start prompt
Build the backup run in `miles.backup`. Read scope §3.3, §3.5, §3.6, §3.9 (codes), §4 and risks 2 to 5, 10, 15 to 19, 22, 36, 45, 46, 51.

Key files: the T1 to T5 modules in `src/miles/backup/`, `src/miles/config.py`, `src/miles/privatefiles.py`.

Constraints:
- Plain data only ever exists in the work folder: never the system temp folder, never the destination.
- Emptying the work folder must not follow links or touch anything beside it, and must expose a function that T7 can call at start. T9 will run `miles backup verify` from a second process while MILES runs, so give this run its own subfolder and don't assume it owns every future subfolder.
- Compare resolved paths for the safety checks; an `OSError` while checking never counts as safe.
- Check for a stop request between steps, so T7 can end a run early.
- Return a result (accepted name, or code), not an exception.
- Tests inject failures at each step.

NOT here: threads, status, API or app wiring (T7), scheduling (T8), CLI (T9, T10), notifications (T11).

## T7: Back up on demand: background run, status and the backup API
- Depends on: T6
- Risk: high
- Issue: #369

### Description
The first point where MILES makes real backups end to end: the app builds the backup service, `POST /api/backup/run` starts a run and `GET /api/backup/status` reports it. HIGH because, once configured, it writes the owner's (encrypted) data to a synced folder and prunes there. It stays off until both settings are set.

Touches: `src/miles/api/app.py`, `deps.py`, `router.py`, new `src/miles/api/backup.py`, `docs/architecture.md`, `docs/TODO.md`, new `docs/setup/backups.md` and `docs/manual-tests/backups.md`.

Acceptance criteria:
- One run at a time on one daemon thread. Stopping waits at most 1 s, and a cut-off run leaves only what the next start or run cleans up.
- Status has the shape of scope §3.9, with codes, counts and times only. `last_success_at` comes from the destination listing, read at start and after each run. `next_due_at` is null until T8.
- An unlistable destination is reported as a failure, never as "no backup yet".
- `POST /run` takes an empty JSON object only and answers 202 with `started`; it is false while a run is under way or backups aren't on.
- No backup problem can stop the app from starting. Leftover plain data in the work folder is cleared at start, even with backups off.
- The marker passphrase and the destination path appear in no answer or log.

### Start prompt
Wire the backup run into the app. Read scope §2.7, §2.8, §3.5, §3.8 (last two points), §3.9, §4 and risks 10, 20 to 24, 36, 47.

Key files: `src/miles/calendar/coordinator.py`, `src/miles/calendar/service.py`, `src/miles/api/calendar.py`, `src/miles/api/app.py`, `tests/test_calendar_service.py`.

Constraints:
- No table and no migration. The last attempt and its code are kept in memory.
- Check the private folder before clearing the work folder.
- The guide covers setup (folder, generated passphrase, two `.env` lines, restart), how to check that the cloud client uploaded a file, passphrase changes, and that a backup can't be restored without the passphrase. Use invented paths only. Describe only what works after this task.
- Update the stale "no backup" statements in `docs/architecture.md` and the 3-copies entry in `docs/TODO.md` (scope §2.13); the upgrade copies themselves don't change.

NOT here: the nightly schedule (T8), `miles backup` commands (T9, T10), notifications (T11), UI (T12, T13).

## T8: Nightly backup with catch-up after sleep or a late start
- Depends on: T7
- Risk: med
- Issue: #370

### Description
Makes backups happen without the owner: a pure due rule and an asyncio task that checks each minute (scope §3.8).

Acceptance criteria:
- With a patched clock, a backup is made after the 03:00 local slot passes, and only one per slot.
- If MILES or the PC was off at 03:00, one is made about 2 minutes after the next start or wake.
- A failed attempt is retried no sooner than 15 minutes later.
- A stored time later than now is ignored.
- Daylight-saving days where 03:00 is skipped or repeated give exactly one slot.
- A "Back up now" success after the slot satisfies that slot.
- The task starts only when backups are on, can't fail the start, and carries on after an error in one check.
- `next_due_at` in the status is filled in.
- With a small retention and many simulated days, only the files the rule names remain.

### Start prompt
Add the schedule to the backup service. Read scope §2.7, §3.8, §3.9 and risks 20 to 23, 33, 50.

Key files: `src/miles/calendar/due.py`, `src/miles/calendar/scheduler.py`, `tests/test_calendar_scheduler.py`, `src/miles/api/app.py`, the T7 service.

Constraints:
- The rule is a pure function of now, last success, last attempt and start time. Compare wall-clock times; never count sleeps. Decide what the 2-minute wait means after a wake, when MILES never stopped: the scope's outcome is "about two minutes after the next start or wake", while its rule only measures running time. Take the simplest reading that meets the rule and state it as `ASSUMED:`.
- Services can't import each other, so don't import `miles.calendar`.
- `create_app` gets a test-only switch, like `calendar_auto_pull`. Existing tests must not start real runs.
- On exit, cancel the task before the service stops and the engine is disposed.
- Update the "scheduler or background jobs" paragraph in `docs/architecture.md`, "Staging has no backup" in `docs/setup/data-export.md`, the setup guide and the manual test.

NOT here: a time-of-day setting, a Windows scheduled task, notifications (T11), UI (T12, T13).

## T9: `miles backup verify`: prove the passphrase opens a real backup
- Depends on: T2, T4, T5
- Risk: med
- Issue: #371

### Description
A command that test-restores a backup without touching live data, so the owner can prove the passphrase in their password manager works. It also adds the `miles backup` command group and the passphrase prompt that T10 reuses.

Acceptance criteria:
- `miles backup verify` checks the newest backup of this install's set; `miles backup verify <file>` checks that file.
- It uses `MILES_BACKUP_PASSPHRASE` when set, otherwise asks with hidden input. `--ask-passphrase` always asks. The passphrase is never an argument and never echoed.
- Success and every failure code have fixed wording, with different advice for a wrong passphrase and a damaged file. Failure exits 1.
- No message shows a setting's value or an exception's text.
- It creates no set id, database or destination folder, and leaves no plain data behind, also after Ctrl+C.
- It works while MILES is running, including during a backup run, and neither disturbs the other.
- `miles` and `miles serve` behave as before.

### Start prompt
Add the `backup` command group with `verify` to `src/miles/cli.py`. Read scope §2.9, §3.7, §4 and risks 8, 10 to 12, 37, 42, 43.

Key files: `src/miles/cli.py` and its tests, the T4 check, the T5 listing, `src/miles/config.py`.

Constraints:
- The scope puts all staging in `<private_dir>/backup-work/`, which the app empties at start and at each run. The owner runs this command while MILES is open, so the two must not collide. Use a staging subfolder of its own and settle how the app's clean-up treats one in use and one left by a killed command. Plain data must stay inside `backup-work/` and must not linger.
- `check_private_dir` applies before anything is written.
- Failures here aren't start failures: don't print "MILES could not start".
- PR #349 changes `cli.py`. Build on whatever is on `main`.
- If `docs/setup/backups.md` exists (T7), add this as its last setup step; otherwise create the file with this section.

NOT here: restoring into place (T10), a command-line "back up now" (out of scope).

## T10: `miles backup restore`: rebuild a fresh install from one backup file
- Depends on: T9
- Risk: high
- Issue: #372

### Description
The command that puts a backup back (scope §3.7). HIGH because it writes the owner's real database and private folder into place, and must never overwrite existing data.

Acceptance criteria:
- `miles backup restore <file>` into an empty location gives a private folder with the same relative paths and bytes, and a database byte-identical to the snapshot. MILES then starts on it.
- It refuses, before decrypting, when the database or its `-journal`, `-wal` or `-shm` file exists, or the private folder holds anything except `webview/` and `backup-work/`. The message says what to move away. There is no overwrite flag.
- Nothing in the target changes unless the whole backup passed its checks. Files are moved from staging, the database last.
- It works when `db_path` is outside the private folder, has another name, or is on another disk.
- With no file given and `MILES_BACKUP_DIR` set, it takes the newest backup there.
- An older database is upgraded at the next start; a newer one is refused with `newer_than_code`.
- It ends by listing what isn't restored (`.env` contents, a possibly expired Google sign-in) and naming the guide.

### Start prompt
Add `restore` to the `miles backup` command group. Read scope §2.4, §2.5, §3.7, §4 and risks 25 to 31.

Key files: the command group and passphrase prompt from T9 in `src/miles/cli.py`, the T4 check, the T5 listing, "Going back to a copy" in `docs/architecture.md`.

Constraints:
- Staging is `<private_dir>/backup-work/restore/`. Run `check_private_dir` first.
- A fresh install has no set id, so "newest" can't mean "this set's". If the folder holds more than one set, refuse and ask for a file instead of guessing. Record as `ASSUMED:`.
- Settle what a failure part-way through the final moves leaves behind. It must never look like a finished install, and the message must say what to do.
- Check the empty rule again right before the moves.
- The restored `backup-set-id` continues the old set.
- Add the recovery section to `docs/setup/backups.md` (from new PC to working MILES, including checkout and `uv`), and a restore into a second empty folder to `docs/manual-tests/backups.md`. Create either file if it is missing.

NOT here: a restore screen, overwriting, merging, single-file restore, restoring `.env`.

## T11: Desktop notification when a backup fails
- Depends on: T7
- Risk: med
- Issue: #373

### Description
Adds the small notifier and raises one notification when a backup attempt fails (scope §3.10), so a failure is noticed when the MILES window isn't in view.

Acceptance criteria:
- `notify(title, body) -> bool` in `src/miles/notify.py` never raises and says whether it was shown. On Windows it shows a toast through Windows PowerShell; elsewhere it does nothing and returns `False`.
- The notifier is called once when an attempt fails after a success, after none, or with a different code. It is not called again while the same code repeats, and not for a success.
- After a success, the next failure notifies again.
- A notifier that fails or hangs changes neither the backup result nor the status, and can't hold up closing MILES.
- Titles and bodies are fixed strings with no path or exception text. Nothing is interpolated into a command.
- `miles.backup` doesn't import `miles.notify`; the app passes it in. No test shows a real toast.

### Start prompt
Build `miles.notify` and connect it to the backup service. Read scope §2.9, §2.10, §3.1, §3.10, §4 and risks 33 to 35, 37, 44.

Key files: the T7 service, `src/miles/api/app.py` (test-only parameter for a fake notifier), `tests/test_api_imports.py`, `docs/architecture.md`.

Constraints:
- Module imports nothing from MILES. #73 will extend it, but build only this function now.
- Check whether #73 has already landed a notifier on `main`; if so, use it.
- PR #349 has a helper for starting Windows PowerShell and learned not to pass `PSModulePath` on to it. If it is merged, reuse or follow it.
- No console window may flash. Give the process a time limit.
- Tests must not be able to reach the real notifier by default.
- Record the PowerShell toast as `ASSUMED:` for owner review.
- Add a forced failure with a real toast to `docs/manual-tests/backups.md`.

NOT here: the shell strip (T13), sounds, click actions or questions (#73).

## T12: Backups panel on Home and a "Back up now" action
- Depends on: T7
- Risk: low
- Issue: #374

### Description
Shows the state of backups on Home and lets the owner start one from a button or the command palette (scope §3.10).

Touches: new `frontend/src/backup/`, `frontend/src/sections/Home.tsx`, `frontend/src/actions/registry.ts`.

Acceptance criteria:
- The panel always shows the state in words with an attention colour, the last good backup, the next one when known, and how many are kept.
- Every failure code of scope §3.9 has plain wording that says what to do. An unknown code gets a general sentence.
- When the destination can't be read, the panel says the last backup is unknown, not "never".
- When off, it says so and points to `docs/setup/backups.md`. When on with no success yet, it says that a backup can't be restored without the passphrase.
- "Back up now" works from the button and the palette, without the mouse. It shows progress, and says so if a run is already under way or backups aren't on.
- A failed status request keeps the last answer.

### Start prompt
Build the Home panel and the action. Read scope §2.10, §3.9, §3.10 and §4 (manual steps), then `docs/design.md` and `docs/conventions/frontend.md`.

Key files: `frontend/src/calendar/status.ts` (codes to words), `frontend/src/timer/useReloaded.ts`, `frontend/src/sections/Home.tsx` and `Home.test.tsx`, `frontend/src/actions/registry.ts`, `frontend/src/forms/`, `src/miles/api/backup.py`.

Constraints:
- Put the status types, wording and loading in `frontend/src/backup/` so that T13 can reuse them.
- `next_due_at` is null until T8 lands: leave the line out then.
- While a run is under way, the panel should notice the end without waiting a full minute.
- The action has no shortcut key of its own.
- Visual polish matters. Check the look in the running app on temporary data.
- Extend `docs/manual-tests/backups.md`.

NOT here: the strip on every screen (T13), any settings screen, a list of backups, a restore screen.

## T13: Backup problem strip on every screen
- Depends on: T12
- Risk: low
- Issue: #375

### Description
Shows a strip across every screen while backups are failing or half set up, so a problem can't go unseen for days. This is the channel that must work; the desktop notification is an extra (scope §3.10, risks 33 and 35).

Acceptance criteria:
- The strip shows only while `state` is `failed` or `incomplete`, in every section, and goes away by itself after a good backup.
- It names the problem in a few words and leads to the Home panel, by keyboard as well as mouse.
- It doesn't show while backups are off or fine, or before the first status answer.
- During a retry after a failure it doesn't flicker in a distracting way.
- A failed status request neither raises the strip nor breaks the shell.
- It is announced to assistive technology once, not at each poll.
- It fits with the reason prompt strip and the timer line when all are shown.

### Start prompt
Add the strip to the shell. Read scope §2.10, §3.9, §3.10 and risk 49, then `docs/design.md` and "Polling in the shell" in `docs/conventions/frontend.md`.

Key files: `frontend/src/shell/Shell.tsx`, the reason prompt strip (nearest pattern), `frontend/src/backup/` from T12 (types, wording, loading), `frontend/src/timer/useReloaded.ts`, the `stubFetchBesideTimer` test helper.

Constraints:
- Every test that renders `App` now loads the status, so extend the shared stub once instead of patching each test.
- Reuse T12's wording; don't write a second set. Home and the strip shouldn't poll twice if that is easy to avoid.
- Status reports `running` during a retry: keep the state steady without adding a field to the API unless it is needed.
- Extend `docs/manual-tests/backups.md` with a forced failure seen from another section.

NOT here: a general notice area for other features, dismissing or snoozing, desktop notifications (T11), backend changes beyond a small status fix.

