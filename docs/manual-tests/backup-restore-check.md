# Manual Backup Restore Check Testing (dev/test-only)

Covers opening, unpacking and checking a backup file (#366, PR #407): `unpack_backup` in `src/miles/backup/restore.py`, with the rules in [`backup-format.md`](../backup-format.md#checking-a-backup). These rows call the real code from a script; the command that uses it is covered in [`backup-verify.md`](backup-verify.md). No backend or network is needed, and all data is made up.

Run this once in Git Bash (or any bash shell) from the worktree root, after `npm run setup`. It should print `ready`. Run the rows from the worktree root in the same window. A `warning:` line from uv can be ignored.

```bash
W="${TEMP:-/tmp}/miles-pr407"; rm -rf "$W"; mkdir -p "$W"
cat > "$W/check.py" <<'EOF'
import gzip
import hashlib
import io
import json
import random
import re
import shutil
import sqlite3
import subprocess
import sys
import tarfile
import tracemalloc
from pathlib import Path

from pydantic import SecretStr

from miles.backup.archive import write_archive
from miles.backup.encryption import EncryptingWriter
from miles.backup.errors import BackupError
from miles.backup.restore import unpack_backup
from miles.backup.snapshot import take_snapshot
from miles.config import Settings

MIB = 1024 * 1024
WORDS = SecretStr("invented marker passphrase")
HERE = Path(__file__).resolve().parent / "run"
shutil.rmtree(HERE, ignore_errors=True)
PRIVATE, WORK, REPO = HERE / "private", HERE / "work", HERE / "repo"
OUT = HERE / "deep" / "er" / "staging"
for folder in (PRIVATE, WORK, REPO):
    folder.mkdir(parents=True)
DB, BACKUP = PRIVATE / "miles.db", HERE / "invented.milesbackup"
SETTINGS = Settings(_env_file=None, db_path=DB, private_dir=PRIVATE)
NOTE = b"made-up goals"


def make_database(*statements):
    connection = sqlite3.connect(DB)
    connection.execute("CREATE TABLE note (body TEXT)")
    for statement in statements:
        connection.execute(statement)
    connection.commit()
    connection.close()


def real_backup():
    snapshot = take_snapshot(DB, WORK / "snapshot.db")
    with BACKUP.open("wb") as target, EncryptingWriter(target, WORDS) as writer:
        write_archive(writer, snapshot=snapshot, private_dir=PRIVATE,
                      db_path=DB, repo_root=REPO, set_id="0a1b2c3d")
    return snapshot


def crafted(*extra, note=NOTE, drop=False, version=1):
    """A backup built by hand: the usual entries, with ``extra`` ones added."""
    data = DB.read_bytes()
    listed = [{"path": "goals.txt", "size": len(NOTE),
               "sha256": hashlib.sha256(NOTE).hexdigest()}]
    manifest = {"format_version": version, "created_at": "2031-06-03T04:05:06+00:00",
                "set_id": "0a1b2c3d", "database_revision": None,
                "database_size": len(data),
                "database_sha256": hashlib.sha256(data).hexdigest(),
                "skipped": 0, "files": listed}
    entries = [("database/miles.db", data, tarfile.REGTYPE)]
    if not drop:
        entries.append(("private/goals.txt", note, tarfile.REGTYPE))
    entries += extra
    entries.append(("manifest.json", json.dumps(manifest).encode(), tarfile.REGTYPE))
    plain = io.BytesIO()
    with tarfile.open(fileobj=plain, mode="w") as tar:
        for name, content, kind in entries:
            info = tarfile.TarInfo("placeholder")
            info.pax_headers = {"path": name}
            info.type = kind
            info.linkname = "goals.txt" if kind == tarfile.SYMTYPE else ""
            info.size = len(content)
            tar.addfile(info, io.BytesIO(content))
    with BACKUP.open("wb") as target, EncryptingWriter(target, WORDS) as writer:
        writer.write(gzip.compress(plain.getvalue()))


def result(words=WORDS):
    shutil.rmtree(HERE / "deep", ignore_errors=True)
    OUT.mkdir(parents=True)
    try:
        unpack_backup(BACKUP, words, OUT, SETTINGS)
    except BackupError as error:
        return str(error)
    return "whole"


def plain_files(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes()
            for p in folder.rglob("*") if p.is_file() and p != DB}


what = sys.argv[1]
if what == "real":
    make_database("INSERT INTO note VALUES ('alpha')")
    for name in ("goals.txt", "systems/week.md", "systems/empty.md"):
        (PRIVATE / name).parent.mkdir(exist_ok=True)
        (PRIVATE / name).write_bytes(b"" if "empty" in name else NOTE)
    snapshot = real_backup()
    OUT.mkdir(parents=True)
    unpacked = unpack_backup(BACKUP, WORDS, OUT, SETTINGS)
    print("private files the same:", plain_files(unpacked.private) == plain_files(PRIVATE))
    print("database the same:", unpacked.database.read_bytes() == snapshot.path.read_bytes())
    print("hash the same:", unpacked.database_sha256 == snapshot.sha256)
    print("in database/:", *[p.name for p in unpacked.database.parent.iterdir()])
elif what == "container":
    make_database()
    crafted()
    good = BACKUP.read_bytes()
    print("untouched:", result())
    print("wrong passphrase:", result(SecretStr("another invented one")))
    for label, data in (("some other file", b"nothing like a backup " * 9),
                        ("newer container", good[:8] + b"\x09" + good[9:]),
                        ("last byte changed", good[:-1] + bytes([good[-1] ^ 1])),
                        ("cut off", good[:-1])):
        BACKUP.write_bytes(data)
        print(label + ":", result())
    BACKUP.unlink()
    print("no file:", result())
elif what == "unsafe":
    make_database()
    for name in ("/private/x", "C:/x", "private/C:x", "private\\x", "private/../../x",
                 "private/nul.txt", "private/x.", "other/x"):
        crafted((name, b"UNSAFE", tarfile.REGTYPE))
        print(name, result())
    crafted(("private/link", b"", tarfile.SYMTYPE))
    print("a link", result())
    for first, second in (("A.txt", "a.txt"), ("\u03b1\u03a3", "\u03b1\u03c2")):
        crafted(("private/" + first, b"UNSAFE", tarfile.REGTYPE),
                ("private/" + second, b"SECOND", tarfile.REGTYPE))
        print("differs by case", result())
        print("second one written:", b"SECOND" in plain_files(HERE).values())
elif what == "escape":
    make_database()
    crafted(("private/../../../x", b"UNSAFE", tarfile.REGTYPE))
    print(result())
    print("written anywhere:", b"UNSAFE" in plain_files(HERE).values())
elif what == "contents":
    make_database()
    crafted(drop=True)
    print("missing:", result())
    crafted(("private/more.txt", b"more", tarfile.REGTYPE))
    print("extra:", result())
    crafted(note=b"made-up")
    print("resized:", result())
    crafted(note=b"made-up gaols")
    print("altered:", result())
    crafted(version=2)
    print("newer manifest:", result())
elif what == "database":
    make_database("CREATE TABLE parent (id INTEGER PRIMARY KEY)",
                  "CREATE TABLE child (parent INTEGER REFERENCES parent (id))",
                  "INSERT INTO child VALUES (7)")
    crafted()
    print("orphan row:", result())
    DB.unlink()
    make_database("CREATE TABLE t (n INTEGER CHECK (n > 0))",
                  "PRAGMA ignore_check_constraints=ON", "INSERT INTO t VALUES (-1)")
    crafted()
    print("broken constraint:", result())
    DB.write_bytes(b"not a database, made up " * 100)
    crafted()
    print("not a database:", result())
elif what == "stamp":
    from alembic.script import ScriptDirectory
    from miles.db.migrate import alembic_config
    oldest = ScriptDirectory.from_config(alembic_config(SETTINGS)).get_base()
    for label, stamp in (("oldest", oldest), ("unknown", "ffffffffffff")):
        DB.unlink(missing_ok=True)
        make_database("CREATE TABLE alembic_version (version_num TEXT)",
                      f"INSERT INTO alembic_version VALUES ('{stamp}')")
        crafted()
        print(label + ":", result())
elif what == "memory":
    make_database()
    source = random.Random(2)
    with (PRIVATE / "big.bin").open("wb") as big:
        for _ in range(100):
            big.write(source.randbytes(MIB))
    real_backup()
    OUT.mkdir(parents=True)
    tracemalloc.start()
    unpack_backup(BACKUP, WORDS, OUT, SETTINGS)
    peak = tracemalloc.get_traced_memory()[1]
    print((OUT / "private" / "big.bin").stat().st_size == 100 * MIB, peak < 16 * MIB)
elif what == "by-hand":
    make_database("INSERT INTO note VALUES ('alpha')")
    (PRIVATE / "goals.txt").write_bytes(NOTE)
    real_backup()
    document = Path("docs/backup-format.md").read_text(encoding="utf-8")
    scripts = re.findall(r"```python\n(.*?)```", document, re.DOTALL)
    # Only the passphrase prompt is replaced, so that the row can run by itself.
    decrypt = scripts[0].replace('getpass("Passphrase: ")', repr(WORDS.get_secret_value()))
    for script, *arguments in ((decrypt, BACKUP.name, "content.bin"),
                               (scripts[1], "content.bin", "restored")):
        subprocess.run([sys.executable, "-I", "-c", script, *arguments],
                       cwd=HERE, check=True)
    print((HERE / "restored" / "private" / "goals.txt").read_text())
EOF
echo ready
```

When finished, run `rm -rf "$W"`.

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | A real backup unpacks to the same private files and the same database | `uv run python "$W/check.py" real` | `private files the same: True`, `database the same: True`, `hash the same: True`, then `in database/: miles.db` (no journal file beside it) | cli |
| 2 | Each fault of the encrypted file has its own code | `uv run python "$W/check.py" container` | `untouched: whole`, `wrong passphrase: wrong_passphrase`, `some other file: not_a_backup`, `newer container: unsupported_version`, `last byte changed: damaged`, `cut off: damaged`, `no file: destination_unreadable` | cli |
| 3 | Unsafe names, links and names differing only by case are refused | `uv run python "$W/check.py" unsafe` | Eight lines with a name and one for `a link`, each ending in `archive_unsafe`. Then twice `differs by case archive_unsafe` followed by `second one written: False` | cli |
| 4 | A name that climbs out writes nothing outside staging | `uv run python "$W/check.py" escape` | `archive_unsafe`, then `written anywhere: False` | cli |
| 5 | Files that don't match the manifest are noticed | `uv run python "$W/check.py" contents` | `missing:`, `extra:`, `resized:` and `altered:`, each with `contents_mismatch`, then `newer manifest: unsupported_version` | cli |
| 6 | A database that fails SQLite's checks is refused | `uv run python "$W/check.py" database` | `orphan row:`, `broken constraint:` and `not a database:`, each with `contents_mismatch` | cli |
| 7 | An older database passes, and one from newer code is refused | `uv run python "$W/check.py" stamp` | `oldest: whole`, then `unknown: newer_than_code` | cli |
| 8 | A large file isn't held in memory | `uv run python "$W/check.py" memory` | `True True` (100 MiB unpacked, with a peak under 16 MiB of Python memory) | cli |
| 9 | The two scripts in the format document open a backup without MILES | `uv run python "$W/check.py" by-hand` | `All 2 files match the manifest.`, then `made-up goals` | cli |
| 10 | The automated cases pass, including full disks, unreadable backups and errors that name no path | `uv run pytest -q tests/test_backup_restore.py tests/test_backup_encryption.py tests/test_backup_imports.py` | Every test passes | cli |
