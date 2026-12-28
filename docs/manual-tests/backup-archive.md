# Manual Backup Archive Testing (dev/test-only)

Covers what goes inside a backup (#365, PR #398): the database snapshot in `src/miles/backup/snapshot.py` and the archive in `src/miles/backup/archive.py`, with the format in [`backup-format.md`](../backup-format.md#archive). Nothing in the app uses them yet, so these rows call the real code from a script. No backend or network is needed, and all data is made up.

Run this once in Git Bash (or any bash shell) from the worktree root, after `npm run setup`. It should print `ready`. Run the rows from the worktree root in the same window. A `warning:` line from uv can be ignored.

```bash
W="${TEMP:-/tmp}/miles-pr398"; rm -rf "$W"; mkdir -p "$W"
cat > "$W/check.py" <<'EOF'
import hashlib
import io
import json
import os
import random
import shutil
import sqlite3
import sys
import tarfile
import tracemalloc
from pathlib import Path

from pydantic import SecretStr

from miles.backup.archive import write_archive
from miles.backup.encryption import DecryptingReader, EncryptingWriter
from miles.backup.errors import BackupError
from miles.backup.snapshot import take_snapshot

MIB = 1024 * 1024
WORDS = SecretStr("invented marker passphrase")
HERE = Path(__file__).resolve().parent / "run"
shutil.rmtree(HERE, ignore_errors=True)
PRIVATE, WORK, REPO = HERE / "private", HERE / "work", HERE / "repo"
for folder in (PRIVATE, WORK, REPO):
    folder.mkdir(parents=True)
DB = PRIVATE / "miles.db"


def put(name, data=b"made up"):
    path = PRIVATE / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def database():
    connection = sqlite3.connect(DB, isolation_level=None)
    connection.execute("CREATE TABLE note (body TEXT)")
    connection.execute("INSERT INTO note VALUES ('alpha'), ('beta')")
    return connection


def write(target):
    snapshot = take_snapshot(DB, WORK / "snapshot.db")
    return write_archive(target, snapshot=snapshot, private_dir=PRIVATE,
                         db_path=DB, repo_root=REPO, set_id="0a1b2c3d")


def show(data):
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        names = tar.getnames()
        manifest = json.load(tar.extractfile("manifest.json"))
        good = all(
            hashlib.sha256(tar.extractfile("private/" + f["path"]).read()).hexdigest()
            == f["sha256"] for f in manifest["files"]
        )
        (WORK / "out.db").write_bytes(tar.extractfile("database/miles.db").read())
    print(*names, sep="\n")
    return manifest, good


def code(action):
    try:
        action()
    except BackupError as error:
        return str(error)
    return "no failure"


what = sys.argv[1]
if what == "missing":
    print(code(lambda: write(io.BytesIO())))
    print("files:", len(list(HERE.rglob("*.db"))))
    sys.exit()
live = database()
if what == "contents":
    put("goals.txt")
    put("secrets/token.json")
    (PRIVATE / "empty").mkdir()
    target = io.BytesIO()
    write(target)
    manifest, good = show(target.getvalue())
    print(*manifest)
    print("skipped", manifest["skipped"], "hashes match", good)
    copy = sqlite3.connect(WORK / "out.db")
    print(copy.execute("SELECT body FROM note").fetchall())
    copy.close()
elif what == "left-out":
    stamp = "miles.db.before-upgrade-20310603T000000000000Z"
    for name in ("old.tmp", stamp + ".db", stamp + ".partial.db", "webview/x",
                 "backup-work/x", "kept/webview/x"):
        put(name)
    snapshot = take_snapshot(DB, WORK / "snapshot.db")
    for suffix in ("-journal", "-wal", "-shm"):
        put("miles.db" + suffix)
    target = io.BytesIO()
    write_archive(target, snapshot=snapshot, private_dir=PRIVATE,
                  db_path=DB, repo_root=REPO, set_id="0a1b2c3d")
    print("skipped", show(target.getvalue())[0]["skipped"])
elif what == "link":
    outside = HERE / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text("must not be archived")
    if os.name == "nt":
        import _winapi
        _winapi.CreateJunction(str(outside), str(PRIVATE / "link"))
    else:
        (PRIVATE / "link").symlink_to(outside)
    target = io.BytesIO()
    write(target)
    print("skipped", show(target.getvalue())[0]["skipped"])
elif what == "locked":
    live.execute("BEGIN EXCLUSIVE")
    print(code(lambda: write(io.BytesIO())))
    print("copy left:", (WORK / "snapshot.db").exists())
elif what == "changed":
    growing = put("growing.txt", random.Random(1).randbytes(4 * MIB))

    class Target(io.BytesIO):
        def write(self, data):
            with growing.open("ab") as more:
                more.write(b"x")
            return super().write(data)

    print(code(lambda: write(Target())))
elif what == "memory":
    with (PRIVATE / "big.bin").open("wb") as big:
        source = random.Random(2)
        for _ in range(100):
            big.write(source.randbytes(MIB))
    with (WORK / "big.tar.gz").open("wb") as target:
        tracemalloc.start()
        write(target)
        peak = tracemalloc.get_traced_memory()[1]
    print((WORK / "big.tar.gz").stat().st_size > 100 * MIB, peak < 6 * MIB)
elif what == "encrypted":
    put("goals.txt")
    target = io.BytesIO()
    with EncryptingWriter(target, WORDS) as writer:
        write(writer)
    reader = DecryptingReader(io.BytesIO(target.getvalue()), WORDS)
    with (HERE.parent / "content.bin").open("wb") as content:
        while data := reader.read(65536):
            content.write(data)
    print("decrypted")
live.close()
EOF
echo ready
```

When finished, run `rm -rf "$W"`.

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | The archive holds the database, the private folder and a manifest, in that order | `uv run python "$W/check.py" contents` | `database/miles.db`, `private/empty`, `private/goals.txt`, `private/secrets`, `private/secrets/token.json`, `manifest.json`, one a line. Then `format_version created_at set_id database_revision database_size database_sha256 skipped files`, `skipped 0 hashes match True` and `[('alpha',), ('beta',)]` | cli |
| 2 | Database working files, upgrade copies, `.tmp` files, `webview/` and `backup-work/` are left out. A deeper folder called `webview` is kept | `uv run python "$W/check.py" left-out` | `database/miles.db`, `private/kept`, `private/kept/webview`, `private/kept/webview/x`, `manifest.json`, one a line, then `skipped 0` | cli |
| 3 | A link out of the private folder (a real junction on Windows) is counted and not followed | `uv run python "$W/check.py" link` | `database/miles.db`, `manifest.json`, then `skipped 1`. No line contains `secret.txt` | cli |
| 4 | A missing database fails and no empty one is created | `uv run python "$W/check.py" missing` | `database_missing`, then `files: 0` | cli |
| 5 | A database that stays locked fails and leaves no copy | `uv run python "$W/check.py" locked` | After 5 to 30 seconds, `database_busy`, then `copy left: False` | cli |
| 6 | A private file that grows while it is read fails the backup | `uv run python "$W/check.py" changed` | `source_changed` | cli |
| 7 | A large file isn't held in memory | `uv run python "$W/check.py" memory` | `True True` (over 100 MiB written, with a peak under 6 MiB of Python memory) | cli |
| 8 | The archive goes through encryption, and ordinary `tar` lists the decrypted content | `uv run python "$W/check.py" encrypted && (cd "$W" && tar -tzf content.bin)` | `decrypted`, then `database/miles.db`, `private/goals.txt`, `manifest.json` | cli |
| 9 | The automated cases pass, including unreadable files, an unsafe private folder and unchanged upgrade copies | `uv run pytest -q tests/test_backup_archive.py tests/test_db_upgrade_copy.py tests/test_backup_imports.py` | Every test passes. Tests that need links or named pipes may be skipped on Windows | cli |
