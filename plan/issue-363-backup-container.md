# Issue #363: encrypted container for backups

## Source

GitHub issue #363 (T1 of epic #40). Scope: [`plan/epics/issue-40-encrypted-backups-restore/scope.md`](epics/issue-40-encrypted-backups-restore/scope.md) §2.8, §2.11, §3.1, §3.4, §3.11, §4 and risks 7, 10, 11, 13, 14, 41.

## Acceptance criteria

From the issue, word for word:

1. A stream round-trips at sizes 0, 1 byte, exactly 1 MiB, 1 MiB + 1 byte and several chunks, without the content being held whole in memory.
2. The layout is that of scope §3.4 layer 1: header, key-check tag, 1 MiB AES-256-GCM chunks, STREAM-style nonces, header as associated data.
3. Distinct results: `not_a_backup`, `unsupported_version`, `wrong_passphrase`, `damaged`.
4. Tamper tests: flipped byte in header and data, cut-off file (also at a chunk boundary), reordered, dropped and appended chunks.
5. A fixed test vector pins version 1.
6. A planted marker passphrase never appears in errors, `repr`, logs or output.
7. Only this module imports `cryptography`, pinned by a test. The package has its own import guard and an entry in `tests/test_api_imports.py`.
8. `docs/backup-format.md` documents the container so that a short script using only `cryptography` could decrypt it.

## Approach

- `src/miles/backup/errors.py`: the one fixed list of failure codes (`Failure`) and `BackupError`.
- `src/miles/backup/encryption.py`: a push writer and a pull reader, both file-like, because T3 and T4 will stream a tar through them. The writer seals the last chunk only on a clean close, so a failed run leaves a stream that can't pass as complete. The reader returns `b""` only after the last chunk has passed, raises otherwise, and keeps raising after a failure.
- Header, 51 bytes: magic `MILESBAK` (8), version (1), scrypt log2 N, r, p (1 each), salt (16), nonce prefix (7), key-check tag (16). The key check's associated data is the 35 bytes before the tag; each chunk's is all 51.
- Accepted scrypt parameters are bounded (at most 256 MiB of memory, p at most 4). The default is N = 2^17, r = 8, p = 1.
- `pyproject.toml` and `uv.lock` declare `cryptography` at the locked version.
- Tests: `tests/test_backup_encryption.py` and `tests/test_backup_imports.py`, plus `tests/test_api_imports.py`. One test runs the script in `docs/backup-format.md`, so the document can't drift.
- Docs: `docs/backup-format.md`, and `docs/architecture.md` (dependency rule, where code goes, design decisions).

Not here: tar, manifest, unpacking, settings, file names, retention or wiring.

## Assumptions

- ASSUMED: The encryption package is `cryptography` (PyCA; Apache-2.0 or BSD-3-Clause), declared in `pyproject.toml`, for the owner to review; `pyrage` (the `age` format) was the alternative (because it is already locked and installed through `google-auth`, well maintained and probed on Python 3.15, as scope §7 decided).
- ASSUMED: scrypt parameters outside the accepted bounds are reported as `damaged` (because the magic and version are right but MILES never writes such a header, and the issue names four results only).
- ASSUMED: A changed byte in the salt, nonce prefix, key-check tag or an in-bounds scrypt parameter is reported as `wrong_passphrase` (because the layout of scope §3.4 has no other check of the header, so the two can't be told apart).
- ASSUMED: The default scrypt parameters are N = 2^17, r = 8, p = 1 (because this is a common published minimum for scrypt, about 128 MiB, and it runs a few times a day at most; the header carries them, so they can be raised later).
- ASSUMED: An empty passphrase, or one that isn't valid text, is refused with a `ValueError` that holds no part of it (because settings treat blank as unset, and no failure code is stated for a caller's mistake).
