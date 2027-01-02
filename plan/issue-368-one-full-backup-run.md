# Plan: one full backup run (#368, ML-21 T6)

**Source:** issue #368, part of epic #40. [Scope](epics/issue-40-encrypted-backups-restore/scope.md) §3.3, §3.5, §3.6, §3.9 (codes), §4, risks 2 to 5, 10, 15 to 19, 22, 36, 45, 46, 51. Also the two `docs/TODO.md` notes from PR #407 and #399 that name T6.

## Acceptance criteria

1. A run on synthetic data puts exactly one final-named file in the destination; a planted marker string and private file names are not found in it.
2. Invariant: a final name exists only if the file passed the restore check and the restored database hash equals the snapshot's.
3. Checks come first and change nothing: `incomplete_settings`, `private_dir_unsafe`, `database_missing`, `destination_missing`, `destination_unsafe`. The destination is never created. It is unsafe if relative, inside the repo, inside the private folder, or containing the database.
4. A failed copy, a damaged copy or a differing snapshot removes the `.partial` file and prunes nothing. Codes include `write_failed` and `verify_failed`.
5. Pruning runs only after acceptance; a failed delete doesn't fail the backup.
6. `<private_dir>/backup-work/` is emptied at the start and end of each run, on success and failure. `.partial` files of this set left by a killed run are deleted at the next run.
7. Every failure ends as a fixed code; logs hold the code and class name only.

From the start prompt's constraints:

8. Plain data only ever exists in the work folder. Emptying it follows no link, touches nothing beside it, and is a function T7 can call at start. The run uses its own subfolder.
9. Safety checks compare resolved paths; an `OSError` while checking never counts as safe.
10. A stop request is checked between steps. The run returns a result, not an exception.

## Approach

- `miles/backup/run.py`: `run_backup(settings, repo_root, *, stop, params)` returning a `BackupResult` (accepted name, or code). It follows scope §3.5 step by step with the T1 to T5 modules. `params` lets tests use a cheap scrypt cost.
- `miles/backup/workfolder.py`: `clear_work_folder` and the run's subfolder `backup-work/run/`. The verify staging is `backup-work/run/verify/`.
- `miles/backup/files.py`: `remove_partials`, next to the other code that deletes in the destination.
- `miles/backup/errors.py`: `incomplete_settings`, `destination_missing`, `destination_unsafe`, `verify_failed`, `unexpected`, `stopped`.
- Accept uses `give_final_name`, not `os.replace` as scope §3.5 says, because T5 made it the rule that a backup is never replaced.
- The staging folder and clean-up use `\\?\` paths on Windows, where long path support is off and staging adds to each private file's path.

Nothing calls `run_backup` yet. No threads, API, scheduling, CLI or notifications.

## Assumptions

- ASSUMED: Emptying removes the run's own subfolder, loose files and links in `backup-work/`, and leaves other real folders there (because a second process will stage in one while a run is under way; #371 settles its clean-up, and #372 its own).
- ASSUMED: A run whose checks fail empties nothing (because checks change nothing; T7 also clears at start).
- ASSUMED: A missing private folder fails the checks with `source_unreadable` and is not created (because a backup without the private files would look good; `docs/TODO.md` records that it fails today).
- ASSUMED: A `backup-work` that is a link, junction or file gives `private_dir_unsafe` (because plain data would land outside the private folder).
- ASSUMED: A stop request ends the run with the new code `stopped`; one that arrives after acceptance only skips pruning (because the backup is already good).
- ASSUMED: Backups that are off, not only half set up, also give `incomplete_settings` (because the run needs both values and no other code fits).
- ASSUMED: If the work folder can't be emptied at the start, the run fails with `write_failed`; at the end it is logged and the result stands (because an accepted backup is still good).
- ASSUMED: A destination that is the private folder or any parent of it gives `destination_unsafe`, wherever the database is (because the work folder would be inside the destination, and plain data must never be there).
- ASSUMED: One MILES per private folder runs backups, one at a time (T7 enforces the second), so `backup-work/run/` needs no lock.
