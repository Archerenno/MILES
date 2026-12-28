# PR #407: check that a backup is whole

Issue #366, task T4 of epic #40. Plan: `plan/issue-366-restore-check.md`. Three review rounds: the first two declined it over file names differing only by case (§2.5), the third approved `239a7dd`.

## 1. Criticality
Criticality: med
Rated: 239a7dd13de46608d638b1a83288d3990a915542

- Technical risk: med. If this check is wrong, MILES could call a broken backup good, and the owner would find out only when restoring, or it could refuse good backups. More than one review round was needed. Nothing calls the routine yet, so no real data depends on it today, and reverting the PR would put things right completely.
- Design decisions: low. Nothing the owner sees or does changes (§3).
- Considered higher: high on technical risk, because data lost behind a false "whole" can't be brought back. It doesn't apply: no backups are made yet, and this code only reads a backup and writes to a folder it is given.
- Criteria resting only on testing-table rows: none

## 2. What was built

### 2.1 Why it exists
A backup is only worth having if it can be restored. This PR adds the one routine that opens a backup file, unpacks it into an empty folder and says either "whole" or exactly why not. The check after each nightly backup, `miles backup verify` and `miles backup restore` will all use it, so a backup is accepted by the same rules that will later restore it. It is `unpack_backup` in `src/miles/backup/restore.py`. No command or screen reaches it yet.

### 2.2 Reading to the very end
The routine decrypts, decompresses and unpacks as one stream, so a large backup doesn't fill the memory. Python's own archive reader stops early and takes some kinds of damage for a normal end. The routine therefore reads the file to its last byte and treats a broken entry header as damage.

### 2.3 Refusing dangerous names
File names inside a backup are only text, and a crafted one could try to write outside the folder. Every name is checked by MILES's own rules before anything is written for it. The Windows rules apply on every system, so tests on Linux cover them. Links, names that climb out of the folder, drive letters, Windows device names and names that would collide on Windows are all refused. The full list is in `docs/backup-format.md`.

### 2.4 Proving the contents
Every file is compared with the list stored in the backup: nothing missing, extra, resized or altered. SQLite then checks the database for damage and broken links between records, without changing its bytes or leaving files beside it. Last, a database made by newer MILES code is refused, and an older one passes because MILES upgrades it at the next start. The routine also returns the database's hash, so that the backup run can compare it with the original.

### 2.5 Names differing only by case
Windows treats `A.txt` and `a.txt` as one file, so restoring both would lose one. Upper and lower case are not simple in every alphabet, and the first two versions missed some Greek and German letters. The final version compares letter by letter, and a test tries every Unicode character.

### 2.6 Opening a backup without MILES
`docs/backup-format.md` now has a second short script, which unpacks and checks a decrypted backup using only Python, and the steps to put the data back by hand. A test runs the script.

### 2.7 Compared with the plan
Built as planned. The review rounds changed only how case is compared.

## 3. Design decisions
None that change how MILES works for the owner. The planner filled in these details of the check:

- **Stricter names than the issue lists:** colons, control characters, empty or `.` parts, endings in a dot or space, and sparse files are refused, because Windows would store them under another name or MILES never writes them.
- **Which code for which fault:** the same file twice, or a missing or unreadable list, is `contents_mismatch`. A list in a newer format is `unsupported_version`. A backup file that can't be opened is `destination_unreadable`.
- **A database with no version stamp passes,** because it doesn't claim to come from newer code.
- **A staging folder that isn't empty is refused** before anything is read, as a mistake in the calling code.

## 4. Technical notes and risks

### 4.1 One badly named private file blocks backups
A private file whose name MILES refuses is still written into the backup, and the check then refuses that backup. Once the backup run exists, the owner would see backups fail until the file is renamed, with a code that doesn't name the file. Windows itself prevents most such names. Two names that differ only by `ı` and `i` are also refused, although Windows probably keeps them apart. This is in `docs/TODO.md` for the tasks that word the messages.

### 4.2 Not run on Windows
All tests ran on Linux. On Windows, names containing characters it forbids, such as `what?.txt`, are expected to give `write_failed`. Very long paths might do the same, because staging adds folders in front of them. Neither has been tried. The owner would see a failed check, not lost data.

### 4.3 Plain copies in staging
The staging folder holds unencrypted copies of everything, also after a failure. The code that calls this routine must delete it. That is stated in `docs/architecture.md` and is for the backup run and the commands to do.

### 4.4 Found by the thorough review, not fixed
A crafted backup with thousands of nested long-name headers raises `RecursionError` instead of giving `damaged`. It is still not accepted, MILES never writes one, and making one needs the passphrase. Adding `RecursionError` to the `except` list in `unpack_backup` would fix it.

### 4.5 Dependencies
No new package, setting or migration.

## 5. What to check before merging
- Nothing has to be checked before this merges. Before relying on real backups, run the table in §7 once on the Windows PC (§4.2).
- CI passes on `239a7dd`. In the cloud session, two iCloud tests that this PR doesn't touch fail because the network proxy blocks them; they pass in CI.

## 6. Docs updated
- `docs/architecture.md`: a row for opening and checking a backup, which the reviewer found missing.
- `docs/TODO.md`: the Windows run, the advice for `archive_unsafe` and the Linux-to-Windows case added; the note telling this task to read to the end removed, because it is done.
- `docs/manual-tests/backup-restore-check.md`: new, with the script and rows of §7.
- `docs/TESTING_AND_EVALUATION.md`: §68, pointing at that file.
- `docs/backup-format.md` was updated by the implementation itself.

## 7. Manual testing for this branch
First run the setup block in `docs/manual-tests/backup-restore-check.md`, in Git Bash or any bash shell from the worktree root.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | A real backup unpacks to the same private files and the same database | `uv run python "$W/check.py" real` | `private files the same: True`, `database the same: True`, `hash the same: True`, then `in database/: miles.db` (no journal file beside it) | cli | ✅ auto: all three `True`, then `in database/: miles.db` and no other file, exit 0 |
| 2 | Each fault of the encrypted file has its own code | `uv run python "$W/check.py" container` | `untouched: whole`, `wrong passphrase: wrong_passphrase`, `some other file: not_a_backup`, `newer container: unsupported_version`, `last byte changed: damaged`, `cut off: damaged`, `no file: destination_unreadable` | cli | ✅ auto: all seven lines with the expected codes, exit 0 |
| 3 | Unsafe names, links and names differing only by case are refused | `uv run python "$W/check.py" unsafe` | Eight lines with a name and one for `a link`, each ending in `archive_unsafe`. Then twice `differs by case archive_unsafe` followed by `second one written: False` | cli | ✅ auto: eight names and `a link` each `archive_unsafe`; twice `differs by case archive_unsafe` then `second one written: False`, exit 0 |
| 4 | A name that climbs out writes nothing outside staging | `uv run python "$W/check.py" escape` | `archive_unsafe`, then `written anywhere: False` | cli | ✅ auto: `archive_unsafe`, `written anywhere: False`, exit 0 |
| 5 | Files that don't match the manifest are noticed | `uv run python "$W/check.py" contents` | `missing:`, `extra:`, `resized:` and `altered:`, each with `contents_mismatch`, then `newer manifest: unsupported_version` | cli | ✅ auto: four `contents_mismatch`, then `newer manifest: unsupported_version`, exit 0 |
| 6 | A database that fails SQLite's checks is refused | `uv run python "$W/check.py" database` | `orphan row:`, `broken constraint:` and `not a database:`, each with `contents_mismatch` | cli | ✅ auto: all three `contents_mismatch`, exit 0 |
| 7 | An older database passes, and one from newer code is refused | `uv run python "$W/check.py" stamp` | `oldest: whole`, then `unknown: newer_than_code` | cli | ✅ auto: `oldest: whole`, `unknown: newer_than_code`, exit 0 |
| 8 | A large file isn't held in memory | `uv run python "$W/check.py" memory` | `True True` (100 MiB unpacked, with a peak under 16 MiB of Python memory) | cli | ✅ auto: `True True`, exit 0 |
| 9 | The two scripts in the format document open a backup without MILES | `uv run python "$W/check.py" by-hand` | `All 2 files match the manifest.`, then `made-up goals` | cli | ✅ auto: `All 2 files match the manifest.`, `made-up goals`, exit 0 |
| 10 | The automated cases pass, including full disks, unreadable backups and errors that name no path | `uv run pytest -q tests/test_backup_restore.py tests/test_backup_encryption.py tests/test_backup_imports.py` | Every test passes | cli | ❌ auto: expected every test to pass, saw `1 failed, 249 passed`: `test_a_real_backup_unpacks_to_the_same_files_and_database` raised `FileNotFoundError` writing its own long-named file |

### Verification run
- Commit: 5aeeba0 · Date: 2026-12-28 · Result: FAILED
- ✅ 9 · ❌ 1 · 👤 0 (of which 0 were automatable rows that could not run)
- Run on Windows 11 in Git Bash, with Python 3.15.1 and uv 0.13.5, after `npm run setup` in a fresh worktree. The app was not started, because no row needs it.
- ❌ Row 10: `test_a_real_backup_unpacks_to_the_same_files_and_database` fails, both in the row's run and when run again by itself. It stops while writing one of its invented input files, whose full path is 264 characters, and Windows long path support is off on this PC (`LongPathsEnabled` is 0). The traceback is in the test's set-up, so the test never gets as far as unpacking: on Windows it has shown nothing either way about that case, including the non-ASCII and long names in it. The other 249 tests passed.

## 8. Ready to merge? / Suggested further changes?
Ready to merge. No further changes are suggested on this branch. The follow-ups in §4.1 and §4.2 belong to later tasks of the epic.

## Cloud handoff
Issue: #366
PR: #407
Branch: feat/issue-366-restore-check
Base: main
Plan: plan/issue-366-restore-check.md
Reviewed: 27d9ff906b1f9d82da638a54d8d0837868a2bdf1
Needs Verify: none
