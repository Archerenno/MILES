# T4: Restore check (#366)

## Source

Issue #366, epic #40. Scope `plan/epics/issue-40-encrypted-backups-restore/scope.md`: §2.4, §3.4, §3.7 (steps 1 to 4), §4 and risks 11, 13, 26 to 29, 32, 41.

## Acceptance criteria

1. A backup made with T1 and T3 unpacks to a private folder with the same relative paths and bytes, and a database byte-identical to the snapshot.
2. Each result of scope §3.4 is reported with its own code: `not_a_backup`, `unsupported_version`, `wrong_passphrase`, `damaged`, `archive_unsafe`, `contents_mismatch`; plus `newer_than_code` for a database revision this code doesn't know.
3. Unsafe entries are refused before anything is written for them: absolute, drive letter, backslash tricks, `..`, Windows reserved names, links, and anything outside `database/` and `private/`. Nothing is ever written outside staging.
4. Missing, extra, resized or altered files, and a database failing `integrity_check` or `foreign_key_check`, give `contents_mismatch`.
5. An older known revision passes.
6. Nothing is held whole in memory. `docs/backup-format.md` covers reading a backup without MILES.

From the issue's constraints:

7. The staging folder is a parameter; a failure leaves nothing outside it.
8. Names are checked by our own code on every platform; two names that differ only by case are refused.
9. Opening the staged database leaves no journal files and doesn't change its bytes.
10. The restored database's hash is exposed.
11. Codes only: no path or exception text in errors or logs.

## Approach

- New `src/miles/backup/restore.py`: `unpack_backup(backup, passphrase, staging, settings)` returns the manifest, the two staged paths and the database's hash, or raises `BackupError`.
- `errors.py`: add `archive_unsafe`, `contents_mismatch`, `newer_than_code`.
- gzip is read by `gzip.GzipFile`, not by tarfile's own `r|gz`, because tarfile never checks the gzip CRC. The stream is read to its end so that the last encrypted chunk is checked.
- tarfile treats a broken header after the first one as the end of the archive. A `TarInfo` subclass turns that into `damaged`, so it isn't reported as a missing manifest.
- Files are created exclusively, so two names that collide on this file system can't overwrite each other.
- The database is opened for writing with `PRAGMA query_only=ON`: on a read-only connection SQLite's `integrity_check` passes over broken `CHECK` constraints. Closing leaves no journal and unchanged bytes. It is opened only after the files match the manifest, so no stray journal can be beside it.
- Order of checks: entries while unpacking, then the manifest, then SQLite's checks, then the revision.
- `docs/backup-format.md`: the unpack rules, the manifest check and the steps to put data back by hand.
- Tests in `tests/test_backup_restore.py`, with synthetic data.

## Assumptions

- ASSUMED: A name with a colon anywhere, a control character, an empty or `.` part, or a part ending in a dot or space is `archive_unsafe`, and so is a sparse entry (because Windows would write each somewhere other than the name says, and MILES writes no sparse entries).
- ASSUMED: The same exact file name twice is `contents_mismatch` (an extra file); names differing only by case, or one name used as both a file and a folder, are `archive_unsafe`.
- ASSUMED: A manifest with a `format_version` other than 1 is `unsupported_version`; a missing, misplaced or unreadable manifest is `contents_mismatch`.
- ASSUMED: A database with no revision stamp passes, because it names no revision this code doesn't know. MILES stamps every database it runs on.
- ASSUMED: A backup file that can't be opened or read gives the existing code `destination_unreadable` (because scope §3.9 lists no other code for it, and the automatic check reads from the destination).
- ASSUMED: Long paths on Windows are left to the tasks that own the staging folder (T6, T9, T10). With long path support off, a private file whose path fits can be too long once staged: scope §3.7's `backup-work/restore/private/` adds 28 characters, and the check then gives `write_failed`. Nothing is lost or written elsewhere. Writing staging through `\\?\` paths here alone would be unsafe, because the caller's removal would also need them, or plain copies would stay behind.
- ASSUMED: A staging folder that isn't empty is a caller's bug and raises `ValueError` before anything is read.
