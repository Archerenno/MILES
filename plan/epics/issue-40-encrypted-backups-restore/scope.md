# ML-21 Encrypted backups & restore: Scope

Source: GitHub issue #40 "ML-21: Encrypted backups & restore" (`Depends on: #2`, closed as completed). Milestone M2. It must land before real data is migrated (#10, which lists #40 as a dependency).

> This file is public. It holds no owner paths, names or data, and nobody opened the contents of any private file or `.env` to write it.

Code facts were read from `origin/main` at `2364e7b` on 2026-12-26. **They were not read from the checked-out branch:** the working tree was on `feat/issue-280-one-click-launch`, 136 commits behind `origin/main`, so files there can differ. Points marked **(unmerged)** come from open PRs. Points marked **(probed)** were checked on 2026-12-26 on the owner's PC (Windows, Python 3.15.1, SQLite 3.53.1) with invented data. Points marked **(general)** are known platform behaviour that wasn't tested here. Paths are relative to the repo root.

> **Changed by the owner on 2026-12-31: nothing about backups on Home.** Wherever this document says "Home panel", or that something shows on Home, read the backups dialog of #374. It is opened by the "Back up now" action and by the strip.

## 1. Problem and outcome

### 1.1 Problem

Everything MILES holds is on one disk: one SQLite file and one private folder. The only copies are the upgrade copies beside the database (§2.3), which are plain, on the same disk and made only before a migration. Some of the data can't be rebuilt once lost (activity history, focus-timer hours, conversations), and ML-04 (#10) is about to move the owner's real systems and tasks in. A dead disk, a stolen PC or a bad write would end all of it. That is why #40 must land before #10.

### 1.2 Outcome

When this epic is done, the owner can do the following, none of which is possible today.

1. **Switch backups on in a few minutes.** They create a folder inside their cloud-synced folder, generate a passphrase in their password manager, and add two lines to `.env`. A setup guide gives the steps. The guide, `.env.example` and the app all say plainly that a backup can't be restored without the passphrase.
2. **Get a backup every night without doing anything.** While MILES runs, one backup is made after 03:00 local time each day. If MILES or the PC was off then, it is made about two minutes after the next start or wake.
3. **Back up now.** One action, from the command palette or a button on Home, starts a backup at once.
4. **Trust each backup.** Every backup is one encrypted file holding a consistent snapshot of the database and the private folder. Before it counts, MILES restores it into a local work folder and checks it: every file against its recorded hash, and the database with SQLite's own checks. A backup that fails this never gets a final name and is removed.
5. **Have old backups thinned out.** After each good backup, MILES keeps the newest of each of the last 7 days, 4 weeks and 6 months that have one, and deletes the rest of its own files. The three numbers are settings.
6. **See at once when something is wrong.** A failed backup or a failed check raises one desktop notification, shows a strip on every screen, and is explained on Home. Home also always shows when the last good backup was made.
7. **Restore into a fresh install with one command.** `miles backup restore <file>` asks for the passphrase and rebuilds the database and private folder exactly. It refuses to write over existing data.
8. **Prove the passphrase in the password manager works.** `miles backup verify` asks for the passphrase and test-restores the newest backup without touching live data. The setup guide ends with this step.

### 1.3 How anyone can observe that it works

These match the issue's "done when".

- **Nightly, encrypted, pruned.** With backups configured and a patched clock, a file appears in the destination after the 03:00 slot passes. It contains no readable byte of the source data (a planted marker string is not found in it). After more runs than the retention allows, only the files the retention rule names remain.
- **Exact restore.** A backup of synthetic data, restored into an empty location, gives a private folder whose files have the same relative paths and bytes, and a database that is byte-identical to the snapshot that was taken and has the same schema and rows as the source at that moment.
- **Broken backup detected and surfaced.** A backup with one flipped byte, a cut-off backup, and a backup made with another passphrase each fail the check with their own code. The status answer reports the failure, the notifier is called once, and the UI shows the strip and the reason.
- **On the owner's PC** (manual test, `docs/manual-tests/`): a real toast appears on a forced failure, the file reaches the synced folder, and a restore into a second empty folder starts as a working MILES.

## 2. Codebase context and integration points

### 2.1 What exists today

MILES is one Python process: FastAPI on `127.0.0.1`, one SQLite file, a React UI, shown in a pywebview window (`uv run miles`) or a browser (`uv run miles serve`). Nothing runs while it is closed.

There is **no** backup, archive, encryption, restore, passphrase handling, retention of dated files other than §2.3, desktop notification, or settings screen. No code under `src/` imports `cryptography`. The one background task belongs to the calendar.

Read first: `docs/architecture.md` (Dependency rule, Where code goes, Migrations, Settings, Test isolation, Service packages, Hazards) and `docs/conventions/backend.md`.

### 2.2 What has to be backed up, and where it lives

| Data | Location | Notes |
|---|---|---|
| Database | `Settings.db_path`, default `private/miles.db` | Has its own setting and doesn't follow `private_dir`. By default it is **inside** the private folder, but it can be anywhere. Tables are registered in `src/miles/db/models.py`: systems, AI call log, calendar, conversations, activity history, questions, focus timer. Task tables arrive with ML-05 |
| Active system document | `<private_dir>/systems/active-system.md` | Read by `src/miles/ai/documents.py`. Other hand-written documents sit beside it. Exports to `systems/exports/` are planned (#138) |
| One-off exports | `<private_dir>/notes`, `reminders`, `sheets`, and `old-exports-<date>/` (from the export guide) | Input of `miles.extract`, see `docs/extract-package.md`. `onenote/` is planned (#10) |
| Staging | `<private_dir>/staging/*.json` | Written by `miles.extract`. `docs/setup/data-export.md` tells the owner that staging has no backup |
| Google credentials | `<private_dir>/secrets/google_oauth_client.json`, `google_token.json` | Paths in `src/miles/calendar/sources.py`. Credentials, not only personal data. The code that writes the token (#170) is on hold |
| Other hand-written files | the root of `<private_dir>` | Such as goals and inventories; the plan names `private/goals.txt` |

In or beside those places, but not owner data:

| Item | Why it matters |
|---|---|
| `<private_dir>/webview/` | WebView2's live data. Files are locked while the window is open, and the whole folder is deleted when the window closes (`STORAGE_DIR_NAME` in `src/miles/privatefiles.py`). MILES refuses to open its window if that folder holds anything but `EBWebView`, so restoring into it would stop MILES from opening |
| `<db>.before-upgrade-<time>.db`, `*.partial.db` | Full plain copies of the database, up to 3 or more (§2.3) |
| `<db>-journal`, `-wal`, `-shm` | SQLite working files. They must never be mixed with another copy of the database |
| `*.tmp` beside a target | Leftovers of `write_bytes_atomic` after a kill |

**Outside the private folder:** the repo root's `.env` holds the Claude key, the iCloud username and app password, and any changed settings. The issue's backup covers the database and the private folder, so `.env` isn't in it as written.

### 2.3 Copying a live database: `src/miles/db/upgrade_copy.py`

- `copy_database(db_path) -> Path` copies the database **beside itself** as `<name>.before-upgrade-<UTC>.db`, through a `.partial.db` file and `os.replace`. It then deletes any older copy with the same bytes. It takes no target, so it can't be called as is for a backup.
- `_back_up(source_path, target_path)` is the reusable part, and it is private to the module. It opens its own plain `sqlite3` connections (not the app's engine) and calls `source.backup(target, progress=...)` in one step for the whole file. The progress callback gives up after `MAX_BUSY_STEPS = 20` busy results (about 13 s); without it, `backup()` retries a locked database forever.
- `prune_copies(db_path, newest)` keeps `KEPT_COPIES = 3`. Useful patterns: it only deletes names that fully match a regex, skips symlinks, always keeps the newest even if the clock went back, and carries on past a file it can't delete.
- Errors are `OSError` or `sqlite3.Error`. The caller, `_copy_before_upgrade` in `src/miles/db/migrate.py`, turns them into `DatabaseSetupError`.
- Tests: `tests/test_db_upgrade_copy.py`. The owner still has to confirm that 3 copies are enough (`docs/TODO.md`).

The issue says these copies stay on this PC and are never the backup.

### 2.4 Database engine, migrations and revisions

- `create_db_engine(settings)` in `src/miles/db/engine.py` is the app's one engine, held on `app.state.engine`. Foreign keys are on, `hide_parameters=True`, and a failed commit is rolled back by the connection. There is no WAL mode, so a reader blocks a commit; Python's default 5-second lock wait applies.
- `migrate_to_head(settings)` runs at every start, once in the CLI and once in the app's lifespan. `current_revision(engine)` reads the stamp. `alembic_config(settings)` builds the config from which the code's head revision is read.
- An older database is upgraded at the next start, after an upgrade copy. A database at a revision this code **doesn't know** stops the start ("Can't locate revision").
- A new table needs a model on `MilesModel`, an import in `miles.db.models`, and an autogenerated revision that is read by hand. Column conventions (UTC datetimes, text with a named `CheckConstraint` for fixed values, `AUTOINCREMENT`) are in `docs/conventions/backend.md`. `docs/architecture.md` "Going back to a copy" is the existing manual restore text.

### 2.5 Private folder rules: `src/miles/privatefiles.py`

- `check_private_dir(private_dir, repo_root) -> str | None` returns why a folder is unsafe: it's inside this public repo and not under a folder named `private`. The path must already be resolved. It can raise `OSError`, which must not count as safe. Every reader or writer of the private folder must call it first. Callers also check the resolved **file** path, to catch links: see `is_safe_path` in `miles.calendar.sources` and `load_system_document` in `miles.ai.documents`.
- `write_bytes_atomic(path, data)` writes a temporary file in the same folder, `fsync`s it and swaps it in. It takes the whole content in memory.
- `miles.privatefiles` may import at most `miles.config` (`tests/test_privatefiles_imports.py`).
- There is no shared helper for walking or archiving a folder. `is_file` and `is_symlink` checks appear in `upgrade_copy.py`, and a junction check in `desktop.py` (`_is_real_dir`).

### 2.6 Settings: `src/miles/config.py`

- Nine fields today, each `MILES_*`, from the environment, then `.env`, then the default. A new one also changes: `.env.example` (a test fails on drift), `fake_settings` in `tests/fake_claude_server.py` (reused by the fake calendar server; a missed one is read from the real environment), the count and list in `docs/architecture.md` "Settings", and the list in `docs/setup/local-setup.md`.
- Paths: a blank value is refused, a relative one resolves against the repo root, and `~` is not expanded. Validators name the fields they cover, so a new path field gets none of this by itself.
- Secrets are `SecretStr | None`, with a validator that turns blank into `None`. A non-blank value is kept exactly as typed.
- Only entry points call `load_settings()`. Settings are read once at start, and nothing in MILES writes `.env`, so there is no in-app way to change a setting.
- Unknown keys are ignored silently, so a typo in a new setting's name gives no error.

### 2.7 Running something on a schedule

- **`src/miles/calendar/scheduler.py`**: `run(service, engine)` is an asyncio task that checks at once, then every 60 s. Each check runs in a worker thread (`asyncio.to_thread`). It compares wall-clock times, so a PC that slept catches up. Errors are logged by class name and the next check still runs.
- **`src/miles/calendar/due.py`**: pure `is_due(now, last_attempt_at, last_success_at)`: success age, a minimum gap between attempts, and a stored time later than now is ignored.
- **`src/miles/calendar/coordinator.py`**: the long work runs on one daemon thread. `start` returns at once and says whether a run began, only one run is under way at a time, last attempts are also remembered in memory in case the database can't be written, and `stop` waits at most 1 s.
- **Lifespan in `src/miles/api/app.py`**: migrate, open the engine, sweep cut-off work, build the services, start the calendar task **only if a calendar source is configured**, and on exit cancel the task, stop the service, dispose the engine. Any error during start stops MILES. `create_app` has test-only parameters, such as `calendar_auto_pull`, to swap in fakes or switch the task off.
- `docs/architecture.md` ("Design decisions", last paragraph) lists both "a scheduler or background jobs other than the calendar's" and "database backup (ML-21, #40)" as things only an epic that needs them may add. That text needs updating here.
- Time: `miles.db.base.utc_now` is the patchable clock that tests use. Five service packages each have their own local-time helper, because services can't import each other (`docs/TODO.md`).

### 2.8 Service package, API routes and errors

- Logic that is neither storage nor HTTP goes in its own package under `src/miles/`. It may import `miles.config`, `miles.privatefiles`, `miles.db`, `miles.activity` and itself, and never `fastapi`, `starlette`, `webview`, `miles.api`, `miles.server`, `miles.cli` or `miles.desktop`. A new package needs a guard test copied from `tests/test_ai_imports.py`, an entry in `tests/test_api_imports.py` (the allow-list and its cases) and rows in the architecture tables.
- `tests/test_calendar_imports.py` shows how the use of a third-party library is pinned to one module.
- A route module goes in `src/miles/api/`, is registered in `router.py`, and gets its service through a dependency in `deps.py`. Closest example: `src/miles/api/calendar.py`, with `GET /status` (codes, fixed names and times only) and `POST /refresh`, which starts work in the background and answers 202 with `started`. A `POST` with nothing to send takes an empty JSON object with `extra="forbid"`, which keeps out cross-site form posts.
- Errors use `{detail, code, errors?}` from `src/miles/api/errors.py`. No answer repeats a value the client sent. uvicorn's access log prints every URL, so nothing private goes in one.
- The API has no login. The Host check (`src/miles/api/host_check.py`) stops websites, but not other programs on the PC.
- Activity history kinds are a fixed list, `KINDS` in `src/miles/activity/entries.py`. The history is for what the owner did or decided.

### 2.9 Command line and process lifetime

- `src/miles/cli.py` is the one console script; "a new command belongs as another mode of `miles`". It has `serve` as its only subcommand on `main`, owns all wording, and reports failures as `StartupError` ("MILES could not start: ...", exit 1). No message shows a rejected setting's value or an unexpected error's text.
- Start order: settings, private folder check (window only), port, database, server. `bind_socket` in `src/miles/server.py` is what stops a second copy from opening the same database, but only if both use the same port. `miles serve` still starts with an unsafe private folder.
- **(unmerged)** PR #349 (#280) refactors `cli.py` (`_prepared_server` and `_desktop` change shape) and adds a `shortcuts add|remove` subcommand, `src/miles/instance.py` (one window for each private folder, through a named Windows event), `src/miles/win32.py` (`ctypes` calls, including a message box) and `src/miles/windowed.py` (start with no terminal: output goes nowhere). MILES then starts minimised with Windows.
- Stopping: the server allows 2 s (`SHUTDOWN_TIMEOUT`), the calendar stop allows 1 s, and `desktop.run` waits at most 15 s for the server thread.

### 2.10 Telling the owner

- **Desktop notifications don't exist.** #73 (ML-35, open, not started) also plans them, for questions, and doesn't depend on #40. Whichever lands first builds the first one. `pywebview` brings `pythonnet` on Windows. PR #349's message box is modal, meant for a failed start.
- **UI today:** the shell (`frontend/src/shell/Shell.tsx`) has the wordmark, sections, "Log a lapse", the reason prompt strip, the timer line and the command line. It has no general notice or banner area. Sections are Home, Chat, Calendar and Hours. There is no Settings section, and Home shows only the health check.
- Reusable parts: `useReloaded` (`frontend/src/timer/useReloaded.ts`: load, reload each minute while visible, keep the last answer on failure), `StatusMessage`, `Button` and the fields in `frontend/src/forms/`, `ErrorBoundary`, `apiFetch` and `apiWrite`. `frontend/src/calendar/status.ts` is the example of turning API codes into words and an attention colour.
- Actions and shortcuts go in `frontend/src/actions/registry.ts` (hard rule 7: every action works from the keyboard). A new section goes in `frontend/src/sections/registry.ts`, and its `id` is stored data that can never be renamed.
- Something shown on every screen is loaded in every test that renders `App`: see "Polling in the shell" in `docs/conventions/frontend.md` and `stubFetchBesideTimer`.
- UI work follows `docs/design.md`.

### 2.11 Encryption: what is available

- `cryptography` 51.0.1 is already in `uv.lock` and installed, but only because `google-auth` depends on it. It isn't declared in `pyproject.toml`. It is Apache-2.0 or BSD-3-Clause, has wheels for Windows and Linux on 3.15, and imports on the owner's Python, including AES-GCM and scrypt **(probed)**.
- `pyrage` 1.4.0 (bindings for the `age` file format, last released 2026-08-23) has Windows and Linux wheels for Python 3.10 and later, according to PyPI. It isn't installed and wasn't tested.
- The standard library has `hashlib.scrypt`, `zipfile` and `tarfile`, but no authenticated encryption.
- A dependency outside the stack in `CLAUDE.md` must be recorded as `ASSUMED:` for the owner to review. The project checks that it installs on Python 3.15 on both systems, and records the reason and licence in "Design decisions" (as for the ML-07 packages). `uv.lock` changes only on purpose, and the `[tool.uv]` entries for `urllib3-future` stay.

### 2.12 Destination

- The owner confirmed a folder in their OneDrive, and keeps the passphrase in their password manager. Only encrypted backups go there. The code has no idea of OneDrive today.
- The OneDrive client sets an `OneDrive` environment variable, and it is set on the owner's PC **(probed, value not recorded)**. That path normally contains the Windows user name, so it can't appear in the repo, docs or fixtures.

### 2.13 Tests, CI and docs

- `tests/conftest.py` isolates every test: it clears `MILES_*` and several other prefixes (**not** `OneDrive`), points the database and private folder into `tmp_path`, disables `.env`, blocks outside connections and makes `import webview` fail. Fixtures: `settings`, `engine`, `app`, `client`, `migrations_copy`; helpers `head_revision` and `write_revision`.
- `tests/test_calendar_scheduler.py` tests due times and the task with a patched clock and a short interval.
- CI (`.github/workflows/ci.yml`) runs on Linux only, in the `Pacific/Auckland` zone, with a 10-minute limit for each job. Windows behaviour (locked files, notifications, OneDrive) is checked by hand.
- Manual tests: one file per feature in `docs/manual-tests/`. How to start the app on temporary data: "Local verification setup" in `docs/TESTING_AND_EVALUATION.md`.
- Docs that mention the missing backup and will need changing: `docs/architecture.md` (Activity history, the "Not part of the core platform" paragraph, Hazards), `docs/TODO.md` (the 3-copies entry), `docs/setup/data-export.md` ("Staging has no backup"), and the docstring of `KEPT_COPIES` if its role changes. Setup guides live in `docs/setup/`.

### 2.14 Work that depends on this or touches the same files

| Issue or PR | Relation |
|---|---|
| #10 (ML-04 migration) | Blocked by #40. It fills the private folder and database with the data these backups protect |
| #280 / PR #349 (open) | Changes `cli.py`, `desktop.py` and the "start-on-login" docs. MILES then runs far more of the day |
| #73 (ML-35) | Also adds desktop notifications |
| #170 (on hold) | Will write `secrets/google_token.json` |
| #6 (ML-05), #3 (ML-02) | Add tables, migrations and private exports while this epic is built |
| #16 (always-on box) | Out of scope, but core logic must not depend on the window or on Windows |

## 3. Technical concept

This section says what the finished feature is made of. It doesn't order the work. Names of modules, codes and files are proposals that the task plans may adjust; the contracts and invariants are not.

### 3.1 Components

| Part | Where | Job |
|---|---|---|
| Backup service package | `src/miles/backup/` (a service package under the rule in §2.8, with its own import guard test) | Everything below except HTTP, CLI wording and the notification itself |
| Snapshot | in the package, using the copy routine of `miles.db.upgrade_copy` made callable with a target | A consistent copy of the live database in the work folder |
| Archive | in the package | Walks the private folder, streams a tar with a manifest, and reads one back safely |
| Encryption | **one** module in the package; the only place that imports `cryptography` (pinned by a test, as in `tests/test_calendar_imports.py`) | Encrypts and decrypts a byte stream with a passphrase |
| Retention | pure function | Given file names and the three keep counts, says which to delete |
| Due rule | pure function, like `miles.calendar.due` | Given now, the last success and the last attempt, says whether a backup is due |
| Restore | in the package | Decrypt, unpack into a staging folder, check, then (for a real restore) move into place |
| Coordinator and scheduler | in the package, following `miles.calendar.coordinator` and `miles.calendar.scheduler` | One run at a time on one daemon thread; one asyncio task that checks each minute |
| Notifier | `src/miles/notify.py`, a small top-level module that imports nothing from MILES | Shows a desktop notification, best effort. Passed into the service by the app; the service never imports it |
| API | `src/miles/api/backup.py`, prefix `/api/backup` | `GET /status`, `POST /run` |
| CLI | `miles backup restore` and `miles backup verify`, in `src/miles/cli.py` | Restore into a fresh install; prove a passphrase |
| UI | `frontend/src/backup/` | A panel on Home, a strip in the shell, a "Back up now" action |
| Settings | `src/miles/config.py` | Five new fields (§3.2) |
| Docs | `docs/setup/backups.md`, `docs/backup-format.md`, `docs/manual-tests/backups.md`, and the edits listed in §2.13 | Setup, recovery, the file format, the manual test |

No database table and no migration are added (§3.9).

### 3.2 Settings

| Field | Env name | Type and default | Meaning |
|---|---|---|---|
| `backup_dir` | `MILES_BACKUP_DIR` | path or unset; default unset | The destination folder. Must be absolute. Blank counts as unset. There is no default, and it is never guessed from the `OneDrive` variable (risk 21) |
| `backup_passphrase` | `MILES_BACKUP_PASSPHRASE` | `SecretStr` or unset | Blank counts as unset; otherwise kept exactly as typed, encoded as UTF-8 |
| `backup_keep_daily` | `MILES_BACKUP_KEEP_DAILY` | int, default 7, at least 1 | |
| `backup_keep_weekly` | `MILES_BACKUP_KEEP_WEEKLY` | int, default 4, at least 0 | |
| `backup_keep_monthly` | `MILES_BACKUP_KEEP_MONTHLY` | int, default 6, at least 0 | |

Backups are **on** when both the folder and the passphrase are set, **off** when neither is, and **incomplete** when only one is. A bad backup setting never stops MILES from starting, except a value pydantic can't parse (as for every setting today). All the places in §2.6 change with the new fields; `fake_settings` sets the two optional ones to unset.

### 3.3 What a backup contains

Included: the database snapshot, and every regular file and folder (empty ones too) under `private_dir`, **including `secrets/`**.

Left out, always:

- the live database file and its `-journal`, `-wal` and `-shm` files, wherever `db_path` points;
- upgrade copies and their `.partial.db` files, matched by the same name pattern `upgrade_copy` uses for the configured database name;
- `webview/` (`STORAGE_DIR_NAME`);
- the work folder `backup-work/` (§3.5);
- files ending `.tmp` (leftovers of `write_bytes_atomic`);
- links, junctions and anything that isn't a regular file or a real folder. They are not followed. The manifest records how many were skipped.

`.env` is not in the backup (§7). The file `backup-set-id` (§3.6) is an ordinary private file and is included.

`check_private_dir` runs before the walk, and each file's resolved path must still be inside the resolved private folder.

### 3.4 The backup file

One file per backup, written only by MILES:

```
miles-<set id>-<UTC time, YYYYMMDDTHHMMSSZ>.milesbackup
```

Layers, from the outside in:

1. **Encrypted container.** A fixed header (magic, format version, scrypt parameters, a random 16-byte salt, a random 7-byte nonce prefix, and a key-check tag), then the content in chunks of 1 MiB of plain text, each sealed with AES-256-GCM. The key comes from the passphrase through scrypt. A chunk's nonce is the prefix, a 4-byte counter and a 1-byte "last chunk" flag, and the header is the associated data of every chunk. This is the STREAM construction that `age` and Tink use: chunks can't be reordered, dropped or cut off without the check failing. The key-check tag is an AES-GCM tag over empty content under counter 0; data chunks start at 1.
2. **gzip-compressed tar stream**, written and read as a stream (never held whole in memory).
3. **Tar entries:** `database/miles.db` (always this name, whatever `db_path` is called), `private/<relative path>` for each file and folder, and last `manifest.json`.

The manifest holds: format version, creation time (UTC), the set id, the database's Alembic revision, the snapshot's size and SHA-256, the count of skipped entries, and for every private file its relative POSIX path, size and SHA-256. The hash is of the bytes that went into the archive.

Reading contract, with distinct results:

| Result | When |
|---|---|
| `not_a_backup` | wrong magic or a header too short |
| `unsupported_version` | a format version this code doesn't know |
| `wrong_passphrase` | the key-check tag fails |
| `damaged` | the key check passes but a chunk fails, the stream ends without a last chunk, or the tar or gzip layer is broken |
| `archive_unsafe` | an entry is not a regular file or folder, or its name is absolute, has a drive letter, `..`, a Windows reserved name, or isn't under `database/` or `private/` |
| `contents_mismatch` | the files don't match the manifest (missing, extra, size or hash), or the database fails `PRAGMA integrity_check` or `foreign_key_check` |

The format is documented in full in `docs/backup-format.md`, so a backup can be opened with a short script and the `cryptography` package alone, without a working MILES (risk 13). Code that reads version 1 is never removed.

### 3.5 One backup run

All plain data stays in the **work folder**, `<private_dir>/backup-work/`. It is local, covered by `.gitignore` through the private folder, never the system temp folder, and emptied at the start of every run and when MILES starts.

1. **Check first, touch nothing.** Backups on; `check_private_dir` passes; the database file exists (never let `sqlite3.connect` create it, risk 3); the destination exists and is a folder (it is **never created**, risk 17); the destination is not inside the repo, not inside the private folder, and doesn't contain the database (risk 18). Each failure has its own code.
2. **Snapshot** the database into the work folder with the one-step SQLite online backup and the busy limit from `upgrade_copy`, then hash it and read its revision.
3. **Archive and encrypt** as one stream into a `.partial` file in the work folder. Each private file is opened once. A file that can't be opened, or whose size changes while it is read, fails the run (`source_unreadable`, `source_changed`); the next attempt retries.
4. **Copy** the finished file into the destination under `<final name>.partial`, flushed to disk.
5. **Verify** by running the restore routine (§3.7) on that destination file, with the passphrase from settings, into `backup-work/verify/`. The restored database's hash must equal the snapshot's hash from step 2.
6. **Accept:** rename `.partial` to the final name with `os.replace`. On any failure in steps 4 to 5 the `.partial` file is deleted from the destination.
7. **Prune** (§3.6), only after an accepted backup.
8. **Empty the work folder,** on success and on failure.

Invariant: **a file with a final name passed verification when it was made.** Nothing else ever gets a final name. `.partial` files of MILES's own name pattern left by a killed run are deleted at the next run.

Errors become fixed codes. Logs hold the code and the exception's class name only; never a path, a message, the passphrase or a key (risks 10 and 36).

### 3.6 Sets and retention

- **Set id.** Eight random hex characters in `<private_dir>/backup-set-id`, created at the first backup. It is in every file name. MILES lists, counts and prunes **only its own set**, so a worktree, a test run or a second PC pointed at the same folder can never delete another installation's backups (risks 19 and 21). A restore brings the id back, so the restored install carries on the same set.
- **Retention rule** (pure; input is the set's final-named files and the three counts): a file's time is the UTC time in its name. Keep the newest file of each of the latest `keep_daily` UTC days **that have a file**, the newest of each of the latest `keep_weekly` ISO weeks that have one, and the newest of each of the latest `keep_monthly` months that have one. Always keep the file just written, even if the clock went back. Delete the rest. Days with no backup use no slot.
- Deleting follows `prune_copies`: full-name regex match only, no links, carry on past a file that can't be deleted. A failed delete is not a failed backup.
- Scheduled and on-demand backups are the same kind of file in the same pool.

### 3.7 Restore and verify

One routine serves the automatic check, `miles backup verify` and `miles backup restore`:

1. Read the header; derive the key; check the key-check tag.
2. Decrypt, decompress and unpack into a staging folder, refusing unsafe entries before anything is written for them.
3. Compare the staged files with the manifest; run `integrity_check` and `foreign_key_check` on the staged database.
4. Refuse a database whose revision this code doesn't know (`newer_than_code`, risk 28).

Verification stops there and deletes the staging folder.

`miles backup restore <file>` goes on:

- **Target:** this install's `db_path` and `private_dir` from settings (risk 30). `check_private_dir` applies.
- **Empty check, before decrypting:** the database file and its `-journal`, `-wal`, `-shm` must not exist, and the private folder must hold nothing except `webview/` and `backup-work/`. Otherwise it refuses with a message that says what to move away. There is no flag to overwrite (§7). Because a running MILES always has a database file, this also refuses a restore under a running MILES (risk 25).
- Staging is `<private_dir>/backup-work/restore/`, so the final moves stay on one disk where possible. Only after step 4 passes are the files moved into place, the database last.
- It ends by printing what is **not** restored: `.env` (the Claude key, the iCloud sign-in, the backup settings) and a possibly expired Google sign-in, with the guide to follow.
- An older database is upgraded at the next start as usual, with the usual upgrade copy.

**Passphrase on the command line:** both commands use `MILES_BACKUP_PASSPHRASE` when it is set, and otherwise ask for it with hidden input. `--ask-passphrase` forces asking: that is how the owner proves the password-manager copy, and how a backup made under an older passphrase is opened. It is never an argument (shell history) and never echoed.

`miles backup verify [<file>]` uses the newest file of this install's set in `backup_dir` when no file is given. `restore` takes the newest when no file is given and `backup_dir` is set; a fresh install with no `.env` gives the path.

Messages follow `cli.py`'s rules: fixed wording per code, exit 1 on failure, no setting values and no exception text.

### 3.8 Scheduling

- The task starts in the lifespan only when backups are on, like the calendar's. Starting it can't fail the start (risk 23). `create_app` gets a test parameter to switch it off and to pass a fake notifier.
- **Due rule** (pure): the *slot* is the latest 03:00 local time that is not after now. A backup is due when the last success is before the slot (or there is none), **and** the last attempt is at least 15 minutes old (or there is none), **and** MILES has been running for 2 minutes. A stored time later than now is ignored. This one rule gives the nightly run, the catch-up after sleep, and "soon after the next start" when the last backup is over a day old.
- The check compares wall-clock times each minute, so a PC that slept catches up.
- **Back up now** skips the due rule. If a run is under way it answers `started: false`.
- The run is on the coordinator's single daemon thread. Stopping waits at most 1 s; a run cut off by exit leaves only `.partial` files and work-folder contents, both cleaned at the next start or run (risk 22).

### 3.9 Status, and where it is kept

There is no table. The last **success** is read from the destination: the newest final-named file of this set. That stays true after a restore and when the database is the thing that is broken (risk 24). The listing is read at start and after each run, not on each request. The last **attempt** and its failure code are kept in memory; after a restart a still-broken setup fails again within minutes and shows again.

`GET /api/backup/status` answers with codes, counts and times only:

```
state:           off | incomplete | idle | running | failed
code:            null, or the failure code of the last attempt
last_success_at: UTC time or null
last_attempt_at: UTC time or null
next_due_at:     UTC time or null
kept:            number of backups in this set
```

`POST /api/backup/run` takes an empty JSON object (`extra="forbid"`), answers 202 with `started`, and never waits for the run.

Failure codes (fixed list, shared by API, logs and UI wording): `incomplete_settings`, `private_dir_unsafe`, `database_missing`, `database_busy`, `destination_missing`, `destination_unsafe`, `source_unreadable`, `source_changed`, `write_failed`, the reading results of §3.4, `verify_failed` (the restored snapshot differs), and `unexpected`.

Backups are not written to the activity history: `KINDS` is for what the owner did or decided.

### 3.10 Telling the owner

- **Notifier contract:** `notify(title, body) -> bool`, best effort, never raises, returns whether it was shown. On Windows it shows a toast by running Windows PowerShell (already the tool PR #349 uses for shortcuts; no new package). Elsewhere it does nothing and returns `False`. Title and body are fixed strings chosen by code, passed so that nothing is ever interpolated into a command. #73 can reuse and extend the module.
- **When:** once when an attempt fails and the previous attempt succeeded or failed with a different code. Not again while the same code repeats (risk 34), and not for a success.
- **Shell strip:** shown on every screen only while `state` is `failed` or `incomplete`. It names the problem in a few words and goes to Home. It polls with `useReloaded` and follows "Polling in the shell" in `docs/conventions/frontend.md`. This is the channel that must work; the toast is extra (risk 35).
- **Home panel "Backups":** always shown. State in words with an attention colour (pattern: `frontend/src/calendar/status.ts`), time of the last good backup, time of the next, how many are kept, and a "Back up now" button. When off, it says so and points to `docs/setup/backups.md`. While backups are on and none has succeeded yet, it shows the sentence that a backup can't be restored without the passphrase.
- **Action:** "Back up now" is in `frontend/src/actions/registry.ts`, so it is in the palette. It has no shortcut key of its own.

### 3.11 Key decisions and rejected alternatives

| Decision | Rejected | Why |
|---|---|---|
| `cryptography` with a documented chunked AES-256-GCM container | `pyrage` (the `age` format) | `age` has the advantage of a standard format and stand-alone tools. But `pyrage` is not installed and was never tried on Python 3.15 here, and it would be a second new package, while `cryptography` is already locked, installed and probed (§2.11). The package is approved by the owner (§7) |
| | Fernet from `cryptography` | Holds the whole backup in memory (risk 7) |
| Passphrase in `.env` | Windows Credential Manager or DPAPI | Windows-only and a new package; breaks "runs unchanged on an always-on box". `.env` is where every other secret is, and it is outside the backup |
| | A public key on the PC, private key only with the owner | The check after each backup has to decrypt, so the secret must be on the PC anyway |
| Status from the destination listing plus memory | A table | A table goes back in time on restore, needs a migration while other epics add theirs (risk 38), and can't be written when the database is broken |
| | A status file in the private folder | It would be backed up and restored with stale content |
| Restore in the CLI only | A restore screen | A fresh install has no data to protect but the UI would have to replace the database it has open, and take a passphrase over a local API with no login (§2.8) |
| Refuse a non-empty target | An overwrite flag | The issue asks for a restore into a fresh install; overwriting newer data is the worst outcome (risk 26) |
| Fail the run when a file can't be read | Skip the file and carry on | A backup that quietly lacks a file can't "reproduce the data exactly", and nobody would notice |
| Verify with the real restore routine | Only re-read and compare hashes | The issue asks for a restore test; it also keeps restore code exercised every night |
| Fixed 03:00 slot | A time-of-day setting | Not asked for (hard rule 3). 03:00 catches all of the day before, whether the PC was on overnight or woke in the morning |
| Toast through Windows PowerShell | A WinRT Python package; the browser's Notification API | No new package; pywebview doesn't pass web notifications through |
| Upgrade copies unchanged | Dropping or reducing them | They work with backups off and need no passphrase; a different job (§7) |

## 4. Non-functional requirements

**Security and privacy**

1. Only encrypted files with MILES's name pattern are ever written to the destination. No plain data, snapshot, manifest or file name from the private folder appears there, including in the file's own name.
2. Plain intermediate data exists only in `<private_dir>/backup-work/`, and is removed at the end of every run and at start.
3. The passphrase and derived keys never appear in a log, an error, an API answer, a URL, a `repr`, a file name, the backup or the destination. Tests plant a marker passphrase and search all output and written files for it (pattern: `tests/test_ai_client_secrets.py`).
4. API answers and logs hold codes, counts and times only. No path, because the destination path holds the Windows user name.
5. Each backup has its own random salt and nonce prefix. A changed byte anywhere, or a cut-off file, fails the check.
6. Unpacking never writes outside the staging folder.
7. Tests, fixtures and docs use synthetic data and invented paths only (hard rule 1). No test reads the `OneDrive` variable or writes outside `tmp_path`.

**Reliability**

8. A backup problem never stops MILES from starting and never fails a request other than its own.
9. Pruning never deletes a file that isn't of this set's exact name pattern, never the newest good backup, and never runs after a failed backup.
10. A killed run leaves nothing with a final name and nothing that the next run doesn't clean up.
11. A restore changes nothing in the target unless the whole backup passed its checks.

**Performance**

12. Memory use doesn't grow with data size: everything is streamed in chunks.
13. The snapshot is the only step that can make a save wait. At the probed size (286 MB, 0.7 s) no save fails. This is to be re-checked when the database passes 1 GB (risk 4).
14. The run is off the request path; the UI stays responsive during it. The automated tests for the whole feature stay well inside CI's 10-minute limit by using small scrypt parameters in tests, read from the header.

**Manual steps (hard rule 7)**

15. Setup is: make one folder, generate one passphrase, add two lines to `.env`, restart, run one verify command. The first backup then runs by itself within about two minutes.
16. Restore is one command and one pasted passphrase.
17. "Back up now" works from the keyboard through the command palette. The strip and panel are reachable and operable without the mouse.

**Portability and upkeep**

18. The service package has no Windows-only code and doesn't import the window, so it runs on the always-on box (#16). Only the notifier's Windows branch is platform-specific.
19. One new declared dependency: `cryptography` (already in `uv.lock`). Its use is pinned to one module.
20. UI work follows `docs/design.md`.
21. Docs are updated in the same work: the setup and recovery guide, the format document, the manual test, and the stale statements listed in §2.13 and §2.7.

## 5. Out of scope

- Multi-device sync, cloud hosting, and uploading to any service directly (#16). MILES writes to a local folder; the cloud client does the rest.
- Checking that the cloud client is signed in, has room, or has uploaded a file (risk 15). The guide says how to check by hand.
- Backups while MILES is closed (a Windows scheduled task or service).
- A restore screen in the UI, restoring over existing data, merging, or restoring single files or tables.
- Backing up or restoring `.env`.
- Changing settings from inside the app, or a Settings section.
- Re-encrypting old backups after a passphrase change, storing a passphrase hint, or any passphrase recovery.
- Checking older backups again on a schedule. `miles backup verify <file>` does one by hand.
- More than one destination, incremental or deduplicated backups, and a time-of-day setting.
- A command-line "back up now" (a second process on the same data).
- A general notification system: only the small `notify` function this epic needs. Questions, sounds and click actions belong to #73.
- An activity-history entry for backups.
- Changing how many upgrade copies are kept (#218).
- A Windows CI job. Windows behaviour is covered by the manual test.

## 6. Risks and hazards

### 6.1 Copying the data

1. **The live database is normally inside the private folder.** A plain walk of the folder would also pick up the live file, its journal and every upgrade copy: exactly the raw copy the issue forbids. `db_path` can also be outside the folder, or have another name.
2. **The database and the files are two separate reads.** Nothing makes them one moment in time. Another program (an editor, `miles.extract`) can change a file during the walk, and Windows can refuse to open one that is in use.
3. **`sqlite3.connect` creates a missing file (probed).** Pointed at a wrong path, a backup would succeed on an empty database, and would leave a stray file. `upgrade_copy` avoids this only because its caller checks first.
4. **A copy in progress delays writes.** One-step copying holds a read lock, so commits wait. A 286 MB database took 0.7 s and a commit made meanwhile waited, then succeeded **(probed)**. If a copy ever took over 5 s, the owner's save would fail. Copying in smaller steps avoids that, but starts again each time another connection writes **(probed)**.
5. **The unencrypted intermediate copy.** The snapshot has to exist somewhere before encryption, and a test restore decrypts everything. Neither may land in the destination or a shared temporary folder, and a crash can leave one behind. `docs/conventions/backend.md` keeps even the window's data out of shared temporary folders.
6. **Links and odd entries.** A link or junction in the private folder can lead outside it, into the repo, or in a loop.
7. **Size is unknown and grows.** `write_bytes_atomic` and one-shot encryption hold everything in memory. The exports include whole notes and reminders.

### 6.2 Encryption and the passphrase

8. **A lost passphrase means lost backups,** and nothing can detect that it is lost. The issue wants this said clearly at setup.
9. **An unattended backup needs a key on this PC, while the owner holds the passphrase elsewhere.** Every existing secret is plain text in `.env` or `secrets/`. Anything stored inside the private folder ends up inside the backup too. It can't protect the backup from someone who has the PC, only from someone who has the destination.
10. **The key must not travel with the backup.** This covers logs, errors, file names, API answers, the access log, `repr` and the destination. MILES's rule is that only an exception's class name is logged. Tests for the Claude key (`tests/test_ai_client_secrets.py`) plant marker values and search the output.
11. **Wrong key and damaged file can look the same** to authenticated encryption, yet the owner needs different advice for each.
12. **Changing the passphrase leaves older backups on the old one.** A verification using the current key would call them broken.
13. **The format is a long-term promise.** A backup may be opened years later by newer code, or needed when MILES itself doesn't run. Restore needs a working checkout, `uv` and Python 3.15.
14. **`cryptography` is only transitive today,** so a calendar dependency change could remove it unless it is declared.

### 6.3 Destination and retention

15. **Written isn't uploaded (general).** MILES can only see that a file reached the local folder. If OneDrive is signed out, paused or full, every backup stays on the same disk and still looks fine.
16. **Files On-Demand (general).** OneDrive can turn old backups into online-only placeholders. Reading one downloads it, or fails offline. The sync client can also lock or rename files, and could upload a half-written one unless it is written elsewhere or swapped in.
17. **A missing destination may be recreated as an ordinary folder.** `mkdir(parents=True)` on a moved or unlinked OneDrive path would quietly make a folder that never syncs.
18. **A destination inside the repo or the private folder.** Inside the repo, backup files aren't gitignored unless their extension is. Inside the private folder, each backup would contain the earlier ones.
19. **Pruning deletes from a synced folder,** and the deletion syncs. It must touch only MILES's own files, never the last good backup, and cope with a clock that was set back, failed runs, days with no backup, and local days across daylight saving. Two installations writing to one folder (a second PC, or a worktree) would prune each other's files.

### 6.4 Scheduling and shutdown

20. **"Nightly" depends on MILES being open.** After PR #349 it starts with Windows, but the PC may still sleep at night.
21. **Worktrees and test runs have their own settings.** Each worktree has its own default `private/`. With a shared environment variable, or a copied `.env`, a developer's MILES could write test data into the real destination and prune real backups. Tests also don't clear `OneDrive`, so a default taken from it would point a test at the owner's real folder.
22. **Stopping mid-backup.** The server gets about 2 s. Work in `asyncio.to_thread` runs on a thread that Python waits for at exit, so a long backup there could keep MILES from closing (general). The coordinator's daemon thread is instead cut off at any point, leaving partial files.
23. **An error in the lifespan stops MILES.** A backup problem must not keep the owner out of the app.
24. **Where the last result is kept.** In the database, it goes back in time after a restore, and can't be written when the database is the thing that is broken. In memory only, it is lost at each restart.

### 6.5 Restore

25. **Restoring over a running MILES** would replace a file that the app has open. The port check doesn't cover a MILES on another port, and PR #349's window check doesn't cover `miles serve`.
26. **Overwriting newer data.** The issue only asks for a restore into a fresh install, but nothing in the code marks an install as fresh: the first start creates `miles.db`, and the window creates `webview/`.
27. **Leftover journal files.** A restored database beside an old `miles.db-journal` can be damaged when it is opened. The architecture's manual steps warn about this.
28. **Newer backup, older code.** MILES refuses to start on a revision it doesn't know (§2.4). An older backup is upgraded at the first start, so it stops matching the backup byte for byte.
29. **Unsafe names in an archive.** Restore writes paths read from a file, so `..`, absolute paths, drive letters, Windows reserved names and links need refusing.
30. **The restored `db_path` may differ** from the original, because it is a setting and not part of the data.
31. **`.env` isn't restored** (§2.2), so a fresh install has no Claude key, iCloud password or changed settings. A Google token may have expired.

### 6.6 Verification and surfacing

32. **What verification proves.** It covers the file as written to the local folder, not the cloud copy. `PRAGMA integrity_check` doesn't check foreign keys (that is `foreign_key_check`), and neither notices rows that were already missing.
33. **Failures that never show.** After PR #349 there is no terminal, so log lines go nowhere. A backup that never runs raises no error at all: only its age shows it.
34. **Repeated notifications.** A destination that stays missing could notify at every check.
35. **Notifications can't be tested on CI,** and Windows may hide them (Focus Assist, or no registered app identity) **(general)**.
36. **Codes, not messages.** An `OSError` holds the destination path, which includes the user name. API answers and logs elsewhere hold only codes, fixed names and times.

### 6.7 Coupling and delivery

37. **`cli.py` conflicts** with PR #349, and new subcommands build on whichever version merges first.
38. **Parallel migrations.** Two branches that each add a revision on the same parent leave two heads, and MILES won't start. Other epics are adding tables now.
39. **`fake_settings` misses a new setting** without any test failing, and the fake servers would then use the owner's real value.
40. **Never name a folder `state`,** because `.gitignore` drops it silently. `*.db` and similar files are ignored too, so a fixture with such a name never reaches a commit.

### 6.8 Points the issue leaves open

For the define-done pass to settle as `ASSUMED:` lines in section 7:

- Whether `secrets/` is backed up, and whether `.env` is left out with a warning.
- How the unattended backup gets its key: a passphrase in `.env`, or another place on this PC.
- Which private subfolders are left out, beyond `webview/`, the live database and the upgrade copies.
- The backup's time of day, and how that fits "more than a day old, soon after the next start".
- Whether restore is in the UI, the CLI or both ("CLI/UI" in the issue), and what happens when the target isn't empty.
- What the notification mechanism is, and how it leaves room for #73.
- Where the backup status appears, since there is no Settings section or notice area.
- Whether #218's 3 upgrade copies stay as they are once backups exist.

The define-done pass settled each of these in §7.

### 6.9 Risks the design adds

41. **A container format of our own.** The chunked AES-GCM layout is a known construction, but the code is ours. A mistake in nonce handling or the last-chunk rule would weaken every backup. It needs fixed test vectors, tamper tests (flip, cut, reorder, append) and the format document, and the owner's review of the package choice (§7).
42. **The passphrase is plain text in `.env`.** Anyone who can read the PC's files can open the backups, and an `.env` copied into another worktree takes the passphrase and the destination with it. The set id stops such a copy from pruning the real set, but it would still write test backups into the real folder.
43. **The passphrase passes through `.env` parsing.** Quotes, `#` and spaces at the ends can change the value, so the value MILES uses may differ from the one in the password manager. `miles backup verify --ask-passphrase` is the only thing that catches this, which is why the guide ends with it.
44. **The toast borrows Windows PowerShell.** It appears under PowerShell's name, costs a process start, may be hidden by Focus Assist, and can't be tested on CI. The helper for starting PowerShell is in PR #349, which is unmerged (risk 37). The shell strip is the channel that must work.
45. **One unreadable file fails every backup** until it is fixed. That is deliberate, but a file another program keeps locked would mean no new backups, shown only as a failure the owner has to act on.
46. **A killed run leaves a plain snapshot** in the work folder until the next start. It is local and inside the private folder, no worse than the upgrade copies, but it is a plain copy.
47. **Status depends on reading the destination.** When the folder can't be listed, the last success is unknown, and the UI must say so and not show "never". Listing a folder of online-only placeholders works without downloading them (general).
48. **A lost `backup-set-id` starts a new set.** The old set is then never pruned (the safe direction), and the folder grows until the owner deletes it by hand.
49. **The shell strip polls on every screen,** so every test that renders `App` must stub it (§2.10).
50. **The 03:00 slot is a local time.** In a zone where 03:00 is skipped or repeated at a daylight-saving change, the rule must still give exactly one slot a day.
51. **Verification doubles the work and the disk use** of each run: the private folder is written out once more in the work folder. Fine at today's sizes, and to be watched after #10.
52. **`secrets/` in the backup** puts the Google client file and token in the cloud folder, encrypted. A weak passphrase would expose them along with everything else.

## 7. Assumptions and open questions

No open questions block the work. Each line below is a decision made without the owner, for review.

**Flagged for owner review (outside the approved stack)**

- Approved by the owner (PR #381): The encryption package is `cryptography` (PyCA; Apache-2.0 or BSD-3-Clause), declared in `pyproject.toml`. The approval covers the package; using it for scrypt and AES-256-GCM in a documented chunked container is still ASSUMED (because it is well known and maintained, already locked and installed through `google-auth`, and probed on the owner's Python 3.15; `pyrage`/`age` was the alternative and was not tried on 3.15 here).
- ASSUMED: Desktop notifications are Windows toasts shown by running Windows PowerShell from a small `miles.notify` module, with no new package, and do nothing on other systems (because no notification code exists yet, PR #349 already relies on Windows PowerShell, and #73 can extend the same module).

**What is backed up**

- ASSUMED: `secrets/` is included in the backup (because the issue says the private data directory, the backup is encrypted, and it saves setting up the Google client again after a restore).
- ASSUMED: `.env` is not backed up or restored; the restore command and the guide list what to re-enter (because it is outside the private folder, the issue doesn't name it, and it holds the backup passphrase itself).
- ASSUMED: Left out of every backup: the live database and its `-journal`/`-wal`/`-shm` files, upgrade copies and `.partial.db` files, `webview/`, the work folder `backup-work/`, `*.tmp` files, and links or junctions, which are skipped and counted, never followed (because these are plain database copies, locked or throwaway data, or can lead outside the folder).
- ASSUMED: A private file that can't be opened, or that changes while it is read, fails the whole run, which is retried 15 minutes later (because a backup that quietly lacks a file can't reproduce the data exactly).
- ASSUMED: The archive is a gzip-compressed tar stream inside the encryption (because both are in the standard library, stream without holding the data in memory, and text and SQLite data shrink a lot before 17 copies go to the cloud folder).

**Key and passphrase**

- ASSUMED: The unattended backup reads the passphrase from `MILES_BACKUP_PASSPHRASE` in `.env`, held as a `SecretStr` (because every other secret is there, `.env` is outside the backup, and the check after each backup needs the secret on the PC anyway; this protects against someone who has the cloud folder, not someone who has the PC).
- ASSUMED: The destination is `MILES_BACKUP_DIR`, unset by default, absolute, never created by MILES and never guessed from the `OneDrive` variable; backups are off until both it and the passphrase are set (because a guessed default would send test or worktree data to the real folder, and creating a missing folder would hide an unlinked cloud folder).
- ASSUMED: No minimum passphrase length is enforced; the guide tells the owner to generate it in the password manager (because a refused setting would stop MILES from starting).
- ASSUMED: "At setup" means the setup guide, the comment in `.env.example`, and a sentence in the Home panel until the first backup succeeds; each says a backup can't be restored without the passphrase (because there is no in-app setup screen and nothing in MILES writes `.env`).
- ASSUMED: `miles backup verify`, with `--ask-passphrase`, is added so the owner can prove the passphrase in the password manager opens a real backup (because nothing else can detect a wrong or mistyped passphrase before the day it is needed).
- ASSUMED: After a passphrase change, older backups keep the old passphrase and are not re-encrypted; the guide says to keep the old one until they age out (because re-encryption isn't asked for; the automatic check only ever reads the backup just written).

**Schedule and retention**

- ASSUMED: The nightly backup is due once the fixed time 03:00 local has passed, with no setting for the time; if MILES or the PC was off then, it runs about 2 minutes after the next start or wake, and a failed attempt is retried every 15 minutes (because 03:00 captures the whole day before either way, and a time setting isn't asked for).
- ASSUMED: Retention defaults are 7 daily, 4 weekly and 6 monthly, set by three settings; days, weeks and months are UTC, only those that have a backup count, and scheduled and on-demand backups share one pool (because the issue gives these numbers, and UTC avoids daylight-saving edge cases).
- ASSUMED: Each installation has a random set id (the file `backup-set-id` in the private folder) in its backup file names, and lists and prunes only its own set (because a worktree, test run or second PC pointed at the same folder must never delete the real backups).
- ASSUMED: A backup that fails its check is deleted from the destination and never gets a final name (because a file that can't be restored must not look like a backup or count towards retention).

**Restore**

- ASSUMED: Restore is a CLI command only, `miles backup restore`, with no restore screen (because a fresh install has nothing to show, the UI would have to replace the database it has open, and the local API has no login to take a passphrase over).
- ASSUMED: Restore refuses when the database file exists or the private folder holds anything other than `webview/` and `backup-work/`, with no overwrite flag; the owner moves the data away by hand (because the issue asks only for a fresh install, and overwriting newer data is the worst outcome).
- ASSUMED: Restore writes to this install's own `db_path` and `private_dir`, and refuses a backup whose database revision this code doesn't know (because paths are settings, not data, and MILES can't start on an unknown revision).
- ASSUMED: "Reproduces the data exactly" means every private file has the same relative path and bytes, and the database is byte-identical to the snapshot taken and equal in schema and rows to the live database at that moment; file times aren't part of the claim (because an online snapshot of a live SQLite file needn't match the live file byte for byte).
- ASSUMED: The command-line commands use `MILES_BACKUP_PASSPHRASE` when it is set and otherwise ask with hidden input; the passphrase is never a command argument (because a fresh install has no `.env`, and arguments end up in shell history).

**Status and surfacing**

- ASSUMED: Backup status shows in a "Backups" panel on Home, always, and in a strip across every screen only while a backup has failed or the settings are incomplete (because there is no Settings section or notice area, and a failure shown only on Home could go unseen for days).
- ASSUMED: One notification is raised when a backup fails, and not again while the same failure repeats; success raises none (because a destination that stays missing would otherwise notify every 15 minutes).
- ASSUMED: No table is added: the last success is read from the destination's file names, and the last failure is kept in memory until the next restart (because a table goes back in time after a restore, can't be written when the database is broken, and would add a migration while other epics add theirs).
- ASSUMED: "Back up now" is a palette action and a Home button with no shortcut key of its own, and there is no command-line version (because it is rare, and a second process backing up the same data adds risk for no gain).
- ASSUMED: Backups are not written to the activity history (because its kinds are for what the owner did or decided).

**Existing behaviour**

- ASSUMED: The 3 upgrade copies of #218 stay exactly as they are (because they work with backups off and without a passphrase, and do a different job; whether 3 is enough stays the owner's open question in `docs/TODO.md`).
- ASSUMED: The copy routine in `miles.db.upgrade_copy` is made callable with a target path and reused for the snapshot, with no change to upgrade-copy behaviour (because the issue says to reuse the approach, and today's function is private and takes no target).
