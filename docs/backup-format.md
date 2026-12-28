# Backup file format, version 1

How a `.milesbackup` file is encrypted, so that it can be opened years later, or when MILES itself doesn't run. All you need is the passphrase, Python and the [`cryptography`](https://pypi.org/project/cryptography/) package. The code is `src/miles/backup/encryption.py`.

A backup is called `miles-<set id>-<UTC time, YYYYMMDDTHHMMSSZ>.milesbackup`. The set id is eight hex characters that say which MILES installation made it. The name isn't needed to open the file.

This page covers the encrypted container first, then [the archive](#archive) that the decrypted bytes hold.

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
