# Plan: archive writer (issue #365, task T3 of epic #40)

## Source

Issue #365. [Scope](epics/issue-40-encrypted-backups-restore/scope.md) §2.2, §2.3, §2.5, §3.3, §3.4, §3.5 (steps 2 and 3) and risks 1 to 7.

## Acceptance criteria

1. The snapshot uses SQLite's online backup with the existing busy limit. Upgrade-copy behaviour and its tests are unchanged.
2. A missing source database gives `database_missing` and creates no file. A locked one gives `database_busy`.
3. Entries are `database/miles.db`, `private/<relative path>` (empty folders and `secrets/` included) and, last, `manifest.json` with the fields in scope §3.4.
4. Everything in the "Left out, always" list of §3.3 is absent, including when `db_path` is outside the folder or has another name. Links and junctions are not followed, and are counted.
5. A file that can't be opened fails with `source_unreadable`; one that changes size while read fails with `source_changed`.
6. Nothing is held whole in memory.

## Approach

- `miles.db.upgrade_copy`: `_back_up` becomes `back_up`, and raises a subclass of `sqlite3.OperationalError` when it gives up, so a locked database can be told apart. The copy name pattern becomes a function both sides use. One test's patched name changes with the rename.
- `miles.backup.snapshot`: check the source is a file before SQLite sees it, copy, read the revision, then hash. A failure removes the target.
- `miles.backup.archive`: walk and write a `w|gz` tar to any binary stream. Tar headers are built by hand, so no user or group names and no hard-link entries get in.
- The live database is matched by path and by file identity, without opening it: closing a second handle on it would drop this process's SQLite locks on POSIX.
- `STORAGE_DIR_NAME` moves to `miles.privatefiles`, which `miles.desktop` and `miles.backup` may both import.
- `docs/backup-format.md` gains the archive layer.

## Assumptions

- ASSUMED: A missing private folder fails with `source_unreadable` (because a backup that quietly holds no private file is worse than a failed one).
- ASSUMED: A database that can't be read for any reason but a lock or a full or read-only disk gives `source_unreadable`, and those two disk errors give `write_failed` (because the fixed code list has no closer code).
- ASSUMED: `webview/` and `backup-work/` are left out only as folders at the top of the private folder; files of those names, and folders deeper down, are ordinary data (because that is where MILES puts them).
- ASSUMED: Upgrade copies are left out by name wherever they are in the private folder (because each is a plain copy of the database).
- ASSUMED: An entry whose resolved path leaves the private folder is skipped and counted, like a link (because it must not be read, and it is not a file of this folder).
- ASSUMED: "Changes size while read" is the test for a changed file; a rewrite of the same size is not detected (because that is the stated criterion).
