# Backup file format, version 1

How a `.milesbackup` file is encrypted, so that it can be opened years later, or when MILES itself doesn't run. All you need is the passphrase, Python and the [`cryptography`](https://pypi.org/project/cryptography/) package. The code is `src/miles/backup/encryption.py`.

A backup is called `miles-<set id>-<UTC time, YYYYMMDDTHHMMSSZ>.milesbackup`. The set id is eight hex characters that say which MILES installation made it. The name isn't needed to open the file. The same name with `.partial` added is an unfinished backup that hasn't been checked; the next run deletes it.

This page covers the encrypted container first, then [the archive](#archive) that the decrypted bytes hold, how MILES [checks a backup](#checking-a-backup) and how to [get your data back without MILES](#unpacking-without-miles).

**Without the passphrase a backup can't be opened.** There is no recovery and no second key.

## Layout

A file is a 51-byte header followed by one or more sealed chunks. Numbers are unsigned and big-endian.

| Offset | Size | Field | Value |
|---|---|---|---|
| 0 | 8 | magic | the ASCII bytes `MILESBAK` |
| 8 | 1 | format version | 1 |
| 9 | 1 | scrypt `log2 N` | 17 in files MILES writes today |
| 10 | 1 | scrypt `r` | 8 today |
| 11 | 1 | scrypt `p` | 1 today |
| 12 | 16 | salt | random for each file |
| 28 | 7 | nonce prefix | random for each file |
| 35 | 16 | key-check tag | see below |
| 51 | to the end | chunks | see below |

## Key

`scrypt(passphrase encoded as UTF-8, salt, N = 2 ** log2 N, r, p)`, 32 bytes long. The passphrase is used exactly as typed, with no trimming or Unicode normalisation. MILES refuses an empty one.

Always read the three parameters from the header. A reader accepts them only if `1 <= r <= 16`, `1 <= p <= 4`, `1 <= log2 N < 16 * r` and `128 * r * N` is at most 256 MiB, so that a crafted header can't demand unlimited memory.

## Nonces

Every seal is AES-256-GCM with a 16-byte tag. Its 12-byte nonce is:

```text
nonce prefix (7 bytes) | counter (4 bytes) | last-chunk flag (1 byte: 1 or 0)
```

## Key-check tag

The AES-GCM tag over empty content, with counter 0, flag 0 and the first 35 bytes of the header as associated data. It tells a wrong passphrase apart from a damaged file.

## Chunks

The content is cut into pieces of 1 MiB (1,048,576 bytes). Every piece but the last is exactly that long. The last is 1 byte to 1 MiB long, or empty when the whole content is empty. Each is stored as its ciphertext followed by its tag, so a full chunk takes 1 MiB + 16 bytes, with nothing between chunks.

- The counter is 1 for the first chunk and goes up by 1 for each.
- The flag is 1 for the last chunk and 0 for all others.
- The associated data is the whole 51-byte header.

To decrypt, read 1 MiB + 16 bytes at a time. A chunk is the last one when nothing follows it in the file. If its tag doesn't pass under that rule, the file was changed, reordered, added to or cut off. Don't use any output until the last chunk has passed.

## Results

| Result | When |
|---|---|
| `not_a_backup` | the magic is wrong, or the file is shorter than the header (unless its version byte is there and unknown, which gives `unsupported_version`) |
| `unsupported_version` | the magic is right and the version isn't one the reader knows |
| `wrong_passphrase` | the key-check tag fails |
| `damaged` | the key check passes and a chunk fails, or no last chunk is found. Also scrypt parameters outside the bounds above |

The key check is the only check of the header before the chunks. So a changed byte in the salt, the nonce prefix, the tag or a parameter that is still within bounds also shows as `wrong_passphrase`.

## Decrypting without MILES

Save this as `decrypt.py`, then run `python decrypt.py backup.milesbackup content.bin`. It asks for the passphrase. If it stops with an error, delete the output file: it is incomplete.

```python
import sys
from getpass import getpass

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

with open(sys.argv[1], "rb") as source, open(sys.argv[2], "xb") as target:
    header = source.read(51)
    assert header[:9] == b"MILESBAK\x01", "not a version 1 MILES backup"
    log2_n, r, p = header[9:12]
    assert r <= 16 and p <= 4 and 128 * r * 2**log2_n <= 256 * 1024**2, "damaged header"
    salt, prefix = header[12:28], header[28:35]
    passphrase = getpass("Passphrase: ").encode("utf-8")
    key = Scrypt(salt=salt, length=32, n=2**log2_n, r=r, p=p).derive(passphrase)
    aes = AESGCM(key)

    def nonce(counter, last):
        return prefix + counter.to_bytes(4, "big") + bytes([last])

    # Raises InvalidTag if the passphrase is wrong.
    aes.decrypt(nonce(0, False), header[35:], header[:35])
    counter = 1
    chunk = source.read(1048576 + 16)
    while True:
        following = source.read(1048576 + 16)
        last = not following
        # Raises InvalidTag if the file is damaged.
        target.write(aes.decrypt(nonce(counter, last), chunk, header))
        if last:
            break
        counter, chunk = counter + 1, following
```

## Archive

The decrypted content is a gzip-compressed tar in the POSIX.1-2001 (pax) format, so `tar -xzf content.bin` unpacks it. The code is `src/miles/backup/archive.py`.

| Entry, in this order | What it is |
|---|---|
| `database/miles.db` | a snapshot of the database, always under this name |
| `private/<relative path>` | each file and folder of the private folder, empty folders included, a folder before what it holds |
| `manifest.json` | always last |

Left out: the live database and its `-journal`, `-wal` and `-shm` files, upgrade copies and their `.partial.db` files, the `webview/` and `backup-work/` folders, files ending `.tmp`, and links, junctions and anything else that isn't a regular file or a folder (these last are counted in `skipped`).

- `webview/` and `backup-work/` are left out only at the top of the private folder. A deeper folder with one of those names is ordinary data.
- Upgrade copies are matched by the database's current file name, anywhere in the private folder. Copies made under an earlier `MILES_DB_PATH` name are included as ordinary files.
- `.tmp` files are left out anywhere and are not counted, so don't keep anything that matters under that ending.
- A private file whose size changes while it is read fails the backup. One rewritten in that moment at the same size is not noticed, so its copy could mix old and new content.

`manifest.json` is one JSON object:

| Field | Value |
|---|---|
| `format_version` | 1, the version of the archive (the container has its own) |
| `created_at` | when the archive was written, UTC, ISO 8601 |
| `set_id` | the backup set it belongs to |
| `database_revision` | the database's Alembic revision, or `null` if unstamped |
| `database_size`, `database_sha256` | of the snapshot |
| `skipped` | how many entries were passed over |
| `files` | for each private file: `path` (relative to the private folder, with `/`), `size` and `sha256` |

Folders are not listed in `files`. Hashes are lowercase hex, of the bytes that went into the archive.

## Checking a backup

MILES reads a backup with one routine, `src/miles/backup/restore.py`, for every purpose. It unpacks into an empty staging folder and accepts the backup only if all of the following holds. It first meets the [container's results](#results), then these:

| Result | When |
|---|---|
| `damaged` | the gzip or tar layer is broken: a wrong gzip sum, a cut-off stream, a bad or missing tar header, no end-of-archive block |
| `archive_unsafe` | an entry is refused, see below. Nothing is written for it |
| `contents_mismatch` | `manifest.json` is missing, not last or unreadable; a file is missing, extra, twice, resized or altered; or the database fails `PRAGMA integrity_check` or `PRAGMA foreign_key_check` |
| `unsupported_version` | the manifest's `format_version` is a number other than 1 |
| `newer_than_code` | the database is stamped with an Alembic revision this code doesn't have. An older one passes, and so does an unstamped database |
| `destination_unreadable` | the backup file itself can't be opened or read |

An entry is refused, on every system, when:

- it is not a regular file or a folder (links, devices, pipes and sparse files are refused);
- its name isn't `database/...` or `private/...`;
- its name has a colon (so no drive letter), a backslash or a control character;
- a part of its name is empty (so no absolute path), is `.` or `..`, or ends with a dot or a space;
- a part of its name is a device name Windows reserves, with or without an ending (`CON`, `PRN`, `AUX`, `NUL`, `CONIN$`, `CONOUT$`, `COM0` to `COM9`, `LPT0` to `LPT9`, and the superscript digit forms);
- two names differ only by case, or one name is both a file and a folder.

A file with such a name in the private folder goes into the archive, so that backup fails its check until the file is renamed. This is possible on Linux, and Windows 11 may also allow a device name with an ending, such as `con.txt`.

Folders aren't listed in the manifest, so a missing or added empty folder isn't noticed. The database is checked through a connection that refuses writes. A read-only connection would not do: SQLite's `integrity_check` then passes over broken `CHECK` constraints.

## Unpacking without MILES

First [decrypt](#decrypting-without-miles) the backup to `content.bin`. Then save this as `unpack.py` and run `python unpack.py content.bin restored`, with `restored` a folder that doesn't exist yet. It needs Python 3.12 or later and nothing else. It unpacks, compares every file the manifest lists and runs SQLite's checks. Unlike MILES, it doesn't notice a file that the manifest doesn't list.

```python
import hashlib
import json
import sqlite3
import sys
import tarfile
from pathlib import Path

out = Path(sys.argv[2])
out.mkdir()
with tarfile.open(sys.argv[1], "r:gz") as tar:
    tar.extractall(out, filter="data")  # Refuses names that leave the folder.

manifest = json.loads((out / "manifest.json").read_bytes())
expected = {"private/" + f["path"]: f["sha256"] for f in manifest["files"]}
expected["database/miles.db"] = manifest["database_sha256"]
for name, sha256 in expected.items():
    with (out / name).open("rb") as handle:
        assert hashlib.file_digest(handle, "sha256").hexdigest() == sha256, name

database = sqlite3.connect(out / "database" / "miles.db")
assert database.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
assert database.execute("PRAGMA foreign_key_check").fetchall() == []
database.close()
print("All", len(expected), "files match the manifest.")
```

To put the data back by hand, with MILES closed:

1. Copy everything inside `restored/private/` into the private folder (`MILES_PRIVATE_DIR`, by default `private/` in the repo).
2. Copy `restored/database/miles.db` to the database path (`MILES_DB_PATH`, by default `private/miles.db`). Move away any `-journal`, `-wal` or `-shm` file beside it first, because SQLite would apply it to the restored database.
3. Set `.env` up again: it is not in a backup.
4. Delete `content.bin` and `restored/`, which are unencrypted copies of everything.
