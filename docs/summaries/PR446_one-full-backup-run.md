# PR #446: one full backup run (#368, ML-21 T6)

Issue: #368, part of epic #40. Plan: `plan/issue-368-one-full-backup-run.md`.

## 1. Criticality
Criticality: med
Rated: 7d300394c9e14913dee041ff2ba167a0e04286b1

- Technical risk: med. The code deletes files in the backup folder and handles plain copies of everything private, and it was sent back twice. Review round 1 found that a backup folder containing the private folder was accepted, so a cloud service could have uploaded the plain database copy (fixed in `3e4bb6d`). Then one automated test failed on the owner's Windows laptop. The fault was in the test, not the backup code, and only the test changed (`1ba7baf`, §4.7). Nothing in the app calls the code yet, so it can't touch real data, and reverting the PR would put everything right.
- Design decisions: low. Nothing changes for the owner until #369 connects it (§3).
- Considered higher: high on both axes. Technical: a fault here could delete good backups or expose private data, and a revert wouldn't undo that. It doesn't apply while no part of the app runs this code, but it does apply to #369. Design: backups are a core capability, but this isn't where they first work end to end.
- Criteria resting only on testing-table rows: none

## 2. What was built

### 2.1 The run
The earlier tasks made separate parts: a database snapshot, an encrypted archive, a restore check, and naming and pruning. This PR joins them into one function, `run_backup` in `src/miles/backup/run.py`, that produces one backup proven to open.

1. **Check first, change nothing.** Backups must be set up, the private folder safe, the database present and the backup folder present. The backup folder is refused if its path is relative, or if it is in the repo, is in the private folder, contains the private folder or contains the database. It is never created. An error while checking counts as unsafe.
2. **Clear leftovers** of a killed run: the work folder, and this installation's unfinished files in the backup folder.
3. **Snapshot, pack and encrypt** in the work folder.
4. **Copy** the encrypted file to the backup folder under a `.partial` name.
5. **Open that copy again** with the passphrase, check every file in it, and compare its database with the snapshot.
6. **Give it its final name.** So a file with a final name passed the check when it was made.
7. **Clear the work folder, then prune** old backups by the keep counts. A failed delete doesn't fail the backup.

If anything fails before step 6, the unfinished file is removed and no old backup is touched. The caller gets a fixed code, never an exception, and the log holds only that code and an error class name.

### 2.2 The work folder
A backup needs unencrypted copies for a short time. They exist only in `backup-work/run/` in the private folder. `clear_work_folder` in `src/miles/backup/workfolder.py` removes that subfolder and any loose files. It never follows a link, and it leaves other subfolders, because `miles backup verify` will run from another process. #369 can call it when MILES starts.

### 2.3 Compared with the plan
All ten criteria are met, with no divergence from the plan's final version. The rule against a backup folder that contains the private folder was added to code and plan after review round 1. The plan departs from the epic's scope in one place: the final name is given by `give_final_name` instead of `os.replace`, so an existing backup is never overwritten.

## 3. Design decisions
There are none the owner can experience yet. These planner assumptions take effect with #369:

- **3.1 A backup folder that contains the private folder is refused.** For example, if a cloud folder holds the private folder, backups need a different place. The alternative would let the plain work copies be uploaded.
- **3.2 A missing private folder fails the backup** (`source_unreadable`) instead of making one without the private files, which would look good until a restore.
- **3.3 Backups that are off give the same code as half set up ones** (`incomplete_settings`).
- **3.4 A stop request gives a new code, `stopped`.** One that arrives after the backup is accepted only skips pruning.
- **3.5 A work folder that can't be emptied** stops the run at the start (`write_failed`). At the end it is only logged, because the backup is already good.
- **3.6 A `backup-work` that is a link or a file is refused** (`private_dir_unsafe`), because plain data would land somewhere else.

## 4. Technical notes
- **4.1 Only one run at a time.** The run takes no lock. Two at once would delete each other's working files, and on Linux and macOS could overwrite a backup finished in the same second. #369 must prevent this.
- **4.2 Plain copies after a kill.** If MILES is killed during a run, unencrypted copies stay in the private folder until the next run that passes its checks. #369 should also clear them at start.
- **4.3 A damaged copy reports `damaged`,** or another code of the restore check. `verify_failed` means only that the restored database differs from the snapshot.
- **4.4 Long paths on Windows.** The restore check unpacks through the `\\?\` path form, because long paths are off on the owner's PC. SQLite opens the staged database that way: row 1 made and accepted a backup on that PC.
- **4.5 The check reads the file on this computer.** It can't show that a cloud service finished uploading it.
- **4.6 One weak test.** `test_an_error_while_looking_for_the_private_folder_is_unsafe` would pass without the comparison it names. The behaviour is correct.
- **4.7 The test that failed on Windows.** `test_the_plain_copies_stay_in_the_run_folder` compared the staging folder's path as text, so the `\\?\` form of the right folder counted as a different one. It now asks the file system whether the staging folder's parent is the run folder, and checks that the staging folder is named `verify`. The fixed test has not been run on Windows yet (row 9).
- **4.8 Three tests are skipped on Windows,** because making symbolic links needs a privilege there. Row 7 covers clearing the work folder with real junctions instead. A linked `backup-work` and a backup folder that links into the private folder are tested only on Linux.

## 5. Check before merging
- Run row 9 again on the Windows laptop. It failed there, its test was then fixed (4.7), and it hasn't been run on Windows since. Rows 1 to 8 passed there, and the backup code hasn't changed since.
- `npm run check` stops in the cloud session at two calendar tests that need the network. CI is green on `7d30039`, backend and frontend.
- Confirm 3.1 suits where the backups will go.

## 6. Docs updated
- `docs/architecture.md`: where a backup is made and where its plain copies live.
- `docs/backup-format.md`: what a `.partial` file is.
- `docs/TODO.md`: one finished note removed, three updated, and eight added for #369, #371, #372, the tests skipped on Windows, the weak test and 3.1. After the laptop run, the notes on long paths and on Windows were corrected.
- `docs/TESTING_AND_EVALUATION.md` and `docs/manual-tests/backup-run.md`: new §73. Numbers 71 and 72 were taken on main.

## 7. Manual testing for this branch

Run the setup block in [`manual-tests/backup-run.md`](../manual-tests/backup-run.md) first. It makes the script that rows 1 to 8 use, on invented data.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | A run makes one encrypted backup that opens again, and leaves no plain copy | `uv run python "$W/check.py" whole` | `accepted`, `files in the destination: 1 .milesbackup`, `anything readable in it: False`, `work folder emptied: True`, `opens again: True` | cli | ✅ auto: `accepted`, `1 .milesbackup`, readable `False`, work folder emptied `True`, opens again `True` (Windows) |
| 2 | Unsafe or missing settings and folders are refused, and nothing is changed or created | `uv run python "$W/check.py" checks` | In order: `incomplete_settings`, `private_dir_unsafe`, `database_missing`, `source_unreadable`, `destination_missing`, then `destination_unsafe` four times, each after its label. Last line `nothing changed: True` | cli | ✅ auto: the nine codes in the listed order after their labels, last line `nothing changed: True` |
| 3 | A failed, damaged or differing copy leaves the older backups as they were and nothing else | `uv run python "$W/check.py" failures` | `full disk: write_failed True True`, `damaged copy: damaged True True`, `differs from the snapshot: verify_failed True True` | cli | ✅ auto: `write_failed True True`, `damaged True True`, `verify_failed True True` |
| 4 | What a killed run left is deleted at the next run, but not another set's unfinished file | `uv run python "$W/check.py" leftovers` | `accepted True False True` | cli | ✅ auto: `accepted True False True` |
| 5 | Old backups are deleted by the keep counts after an accepted run, and never another set's | `uv run python "$W/check.py" prune` | `accepted`, then `[False, False, True] True 3` | cli | ✅ auto: `accepted`, then `[False, False, True] True 3` |
| 6 | A stop request ends the run and leaves nothing | `uv run python "$W/check.py" stop` | `stopped True True` | cli | ✅ auto: `stopped True True` |
| 7 | Emptying the work folder follows no link and leaves another process's folder. On Windows this makes real junctions | `uv run python "$W/check.py" link` | `True ['other'] True` | cli | ✅ auto: `True ['other'] True` on Windows with real junctions |
| 8 | A log line holds the code and class name only | `uv run python "$W/check.py" logs` | `ERROR backup: unexpected (RuntimeError)`, then `unexpected`. No path and no passphrase | cli | ✅ auto: `ERROR backup: unexpected (RuntimeError)`, then `unexpected`, no path or passphrase |
| 9 | The automated cases pass, including a failure at every step, a stop at every step and a delete that fails | `uv run pytest -q tests/test_backup_run.py` | Every test passes | cli | pending |

### Verification run
- Skipped (--skip-verify: cloud run; the laptop runs Verify through /autoship-land)
- Rows 1 to 8 keep their results from the laptop run below. Row 9 is pending: it failed in that run, its test was fixed in `1ba7baf`, and it hasn't been run on Windows since.

### Earlier laptop run (Windows), before the fix to row 9's test
- Commit: f14e8ec · Date: 2027-01-02 · Result: FAILED
- ✅ 8 · ❌ 1 · 👤 0 (of which 0 were automatable rows that could not run)
- ❌ Row 9 (1 failed, 52 passed, 3 skipped): `test_the_plain_copies_stay_in_the_run_folder` fails on Windows at `tests/test_backup_run.py:143`, comparing `//?/C:/.../backup-work/run/verify` with the same path without the prefix. The 3 skipped tests say `links need a privilege here`.

## 8. Ready to merge?
Yes, once row 9 passes on the Windows laptop. No further changes are suggested for this PR; the follow-ups are in `docs/TODO.md`.

## Cloud handoff
Issue: #368
PR: #446
Branch: feat/issue-368-one-full-backup-run
Base: main
Plan: plan/issue-368-one-full-backup-run.md
Reviewed: da231efe48fd93b1b40715fceb3ed43e0c900e9a
Needs Verify: none
