# PR #398: what goes inside a backup

Issue #365, task T3 of epic #40. Plan: `plan/issue-365-backup-archive-writer.md`.

## 1. Criticality
Criticality: med
Rated: 0c99c85a724e8b742a916260c6534b898ab66c45

- Technical risk: med. The change spans several modules, including the shared upgrade-copy and private-folder code, and took three review rounds. If the archive code were subtly wrong, a later backup could lack a file or hold a bad copy, and the owner would find out at a restore. Nothing calls this code yet, so no real backup exists, and it only reads the owner's files. Reverting the PR puts everything right.
- Design decisions: low. The owner sees no change in MILES. The choices in §3 decide what a future backup holds, but no backup can be made until the later tasks land.
- Considered higher: high, on technical risk, because this fixes a file format that will hold the owner's real data for years. It doesn't apply, because no file with real data exists in it yet and it can still change freely. The task that first writes real backups (#369, or #368 if it is wired up there) should weigh this again.
- Criteria resting only on testing-table rows: none

## 2. What was built

### 2.1 A safe copy of the database

MILES may be writing to its database at the moment a backup starts, so copying the file directly could catch it half written. `take_snapshot` (`src/miles/backup/snapshot.py`) uses SQLite's own online backup, the same routine that already makes the copy before an upgrade. It checks that the database exists first, because SQLite would otherwise create an empty one and back that up. If another program keeps the database locked, it gives up after the existing limit (about 10 to 15 seconds) and says so. A failed attempt deletes its unfinished copy. It also records the copy's size, hash and database version, so a restore can prove it got the same thing back.

### 2.2 One stream with everything in it

`write_archive` (`src/miles/backup/archive.py`) packs that copy, every file and folder of the private folder, and a list of contents into one compressed tar. The list (`manifest.json`) comes last and gives each file's size and hash. The hash is taken from the bytes as they go into the archive, so the list describes what was really stored. Data passes through in small pieces, so a large private folder doesn't use much memory. The output goes to whatever stream the caller supplies. In real use that is the encryption from PR #381.

### 2.3 What is left out

The live database and its working files are left out because the snapshot replaces them. Upgrade copies, the window's own data, the backup work folder and temporary files are left out because they are duplicates or throwaway. Links and Windows junctions are never followed, because they could lead outside the private folder. They are counted, so the backup records that something was passed over. The full list is in `docs/backup-format.md`.

### 2.4 Clear failures

There are six new failure codes, covering an unsafe private folder, a missing or busy database, a file that can't be read or changed while being read, and output that can't be written. They never contain a path or file content, so they are safe to log and show.

### 2.5 Compared with the plan

All six acceptance criteria are met as planned. Review round 1 found that the existing upgrade-copy tests had been edited to fit a rename. That was undone, and those tests are now identical to `main`. Round 2 found only a conflict with `main`, since merged.

## 3. Design decisions

None of these is visible until backups can be made. All belong to the backup feature, which is not yet in use.

### 3.1 A backup fails if any private file can't be read
Before: there were no backups. After: one unreadable or changing file, or a missing private folder, stops the whole backup. The alternative is a backup that leaves the file out, which could go unnoticed until a restore. The epic's scope chose this for files, and the planner extended it to a missing folder (`ASSUMED:`).

### 3.2 Links are skipped and counted
A linked folder's contents won't be in the backup. The issue chose this. The planner added that anything else that resolves outside the private folder is treated the same way (`ASSUMED:`).

### 3.3 Names decide some of what is left out
`webview/` and `backup-work/` are left out only at the top of the private folder, and upgrade copies wherever they are. Both are planner assumptions (`ASSUMED:`). Files ending `.tmp` are left out anywhere without being counted, as the issue asked.

### 3.4 Only a change of size counts as a changed file
A file rewritten at exactly the same size while it is being read is not noticed. The issue set this test, and the planner recorded the gap (`ASSUMED:`).

## 4. Technical notes

- **The live database is never opened as an ordinary file.** On Linux and macOS, closing such a handle would drop SQLite's locks in the same process, and MILES could then corrupt its own database. The code recognises the database by path and file identity instead, including under a second name (a hard link).
- **The snapshot is a plain, unencrypted copy.** The caller must delete it. If #368 forgets, a readable copy of everything stays on the PC.
- **A failed archive must be thrown away.** The error has to leave the encryption's `with` block, so that the partial file can't pass as complete.
- **Database errors with no closer code are reported as `source_unreadable`,** and a full or read-only disk as `write_failed` (planner, `ASSUMED:`). The owner could see "can't be read" for a damaged database.
- **Upgrade copies are matched by the current database name.** After a change of `MILES_DB_PATH`, old copies would be included, which costs space but loses nothing.
- **The `webview` folder name moved** from `miles.desktop` to `miles.privatefiles`, so the window and the backup share one definition. Its value is unchanged. If it were wrong, the window would use a different data folder.
- No new dependency, setting or migration.

## 5. Check before deciding to merge

- **Windows has not been tried.** The automated tests ran on Linux, where junctions are only imitated. Row 3 below makes a real junction on Windows. A file held locked by another program has no row. It is in `docs/TODO.md`, and matters before backups are relied on, not for this merge.
- Confirm §3.1: one unreadable file stops the whole backup.

## 6. Docs updated

- `docs/backup-format.md`: the exact limits of what is left out (the archive section itself came with the code).
- `docs/architecture.md`: where the snapshot and archive code lives, and what its caller must do.
- `docs/TESTING_AND_EVALUATION.md` and `docs/manual-tests/backup-archive.md`: new section 67 and its rows.
- `docs/TODO.md`: the Windows run, and the owner's confirmation of §3.1.
- The plan and the epic's scope: one sentence each, corrected as the reviewer asked.

## 7. Manual testing for this branch

First run the setup block in [`docs/manual-tests/backup-archive.md`](../manual-tests/backup-archive.md), in Git Bash from the worktree root. It sets `$W` and writes the script that the rows use.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | The archive holds the database, the private folder and a manifest, in that order | `uv run python "$W/check.py" contents` | `database/miles.db`, `private/empty`, `private/goals.txt`, `private/secrets`, `private/secrets/token.json`, `manifest.json`, one a line. Then `format_version created_at set_id database_revision database_size database_sha256 skipped files`, `skipped 0 hashes match True` and `[('alpha',), ('beta',)]` | cli | ✅ auto: the six entries in order, the eight manifest keys, `skipped 0 hashes match True`, both rows read back |
| 2 | Database working files, upgrade copies, `.tmp` files, `webview/` and `backup-work/` are left out. A deeper folder called `webview` is kept | `uv run python "$W/check.py" left-out` | `database/miles.db`, `private/kept`, `private/kept/webview`, `private/kept/webview/x`, `manifest.json`, one a line, then `skipped 0` | cli | ✅ auto: only the five listed entries, `skipped 0` |
| 3 | A link out of the private folder (a real junction on Windows) is counted and not followed | `uv run python "$W/check.py" link` | `database/miles.db`, `manifest.json`, then `skipped 1`. No line contains `secret.txt` | cli | ✅ auto: real junction: `database/miles.db`, `manifest.json`, `skipped 1`, no `secret.txt` |
| 4 | A missing database fails and no empty one is created | `uv run python "$W/check.py" missing` | `database_missing`, then `files: 0` | cli | ✅ auto: `database_missing`, `files: 0` |
| 5 | A database that stays locked fails and leaves no copy | `uv run python "$W/check.py" locked` | After 5 to 30 seconds, `database_busy`, then `copy left: False` | cli | ✅ auto: after 14 s, `database_busy`, `copy left: False` |
| 6 | A private file that grows while it is read fails the backup | `uv run python "$W/check.py" changed` | `source_changed` | cli | ✅ auto: `source_changed` |
| 7 | A large file isn't held in memory | `uv run python "$W/check.py" memory` | `True True` (over 100 MiB written, with a peak under 6 MiB of Python memory) | cli | ✅ auto: `True True` |
| 8 | The archive goes through encryption, and ordinary `tar` lists the decrypted content | `uv run python "$W/check.py" encrypted && (cd "$W" && tar -tzf content.bin)` | `decrypted`, then `database/miles.db`, `private/goals.txt`, `manifest.json` | cli | ✅ auto: `decrypted`, then `tar` listed the three entries |
| 9 | The automated cases pass, including unreadable files, an unsafe private folder and unchanged upgrade copies | `uv run pytest -q tests/test_backup_archive.py tests/test_db_upgrade_copy.py tests/test_backup_imports.py` | Every test passes. Tests that need links or named pipes may be skipped on Windows | cli | ✅ auto: 73 passed, 2 skipped (no links here, needs named pipes) |

### Verification run
- Commit: 1f3c39b · Date: 2026-12-27 · Result: PASS
- ✅ 9 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Ready to merge? / Suggested further changes?

Ready to merge once Verify has passed on the laptop. No further changes are suggested for this PR.

## Cloud handoff
Issue: #365
PR: #398
Branch: feat/issue-365-backup-archive-writer
Base: main
Plan: plan/issue-365-backup-archive-writer.md
Reviewed: 300e1717839921c2b700854b26da4a0f16cf4638
Needs Verify: none
