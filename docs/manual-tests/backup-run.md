# Manual Backup Run Testing (dev/test-only)

Covers one full backup run (#368, PR #446): `run_backup` in `src/miles/backup/run.py` and `clear_work_folder` in `src/miles/backup/workfolder.py`. Nothing in the app calls them yet, so these rows call the real code from a script. No backend or network is needed, and all data is made up.

Run this once in Git Bash (or any bash shell) from the worktree root, after `npm run setup`. It should print `ready`. Run the rows from the worktree root in the same window. A `warning:` line from uv can be ignored.

```bash
W="${TEMP:-/tmp}/miles-pr446"; rm -rf "$W"; mkdir -p "$W"
cat > "$W/check.py" <<'EOF'
import logging
import os
import shutil
import sqlite3
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

from pydantic import SecretStr

from miles.backup import run, workfolder
from miles.backup.names import backup_name
from miles.backup.restore import unpack_backup
from miles.config import Settings

SECRET = "invented marker passphrase"
MARKER = b"MADE-UP-MARKER"
SET = "0a1b2c3d"
HERE = Path(__file__).resolve().parent / "run"
shutil.rmtree(HERE, ignore_errors=True)
REPO, PRIVATE, CLOUD = HERE / "repo", HERE / "data" / "private", HERE / "cloud"
WORK = PRIVATE / "backup-work"
for folder in (REPO, PRIVATE / "exports", CLOUD):
    folder.mkdir(parents=True)
DB = PRIVATE / "miles.db"
connection = sqlite3.connect(DB)
connection.execute("CREATE TABLE note (body TEXT)")
connection.execute("INSERT INTO note VALUES (?)", (MARKER.decode(),))
connection.commit()
connection.close()
(PRIVATE / "exports" / "PRIVATE-NAME.txt").write_bytes(MARKER)
(PRIVATE / "backup-set-id").write_text(SET)


def settings(**changes):
    values = {"db_path": DB, "private_dir": PRIVATE, "backup_dir": CLOUD,
              "backup_passphrase": SecretStr(SECRET)}
    return Settings(_env_file=None, **(values | changes))


def go(changes=None, **options):
    result = run.run_backup(settings(**(changes or {})), REPO, **options)
    return "accepted" if result.name else str(result.code)


def old(day, set_id=SET, suffix=""):
    path = CLOUD / (backup_name(set_id, datetime(2020, 5, day, tzinfo=UTC)) + suffix)
    path.write_bytes(b"invented")
    return path


def tree(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() if p.is_file() else None
            for p in folder.rglob("*")}


def emptied():
    return not WORK.exists() or not any(WORK.iterdir())


def whole():
    print(go())
    files = list(CLOUD.iterdir())
    data = files[0].read_bytes()
    print("files in the destination:", len(files), files[0].suffix)
    print("anything readable in it:",
          any(s in data for s in (MARKER, b"PRIVATE-NAME", b"miles.db", SECRET.encode())))
    print("work folder emptied:", emptied())
    staging = HERE / "staging"
    staging.mkdir()
    unpacked = unpack_backup(files[0], SecretStr(SECRET), staging, settings())
    print("opens again:", (unpacked.private / "exports" / "PRIVATE-NAME.txt").read_bytes() == MARKER)


def checks():
    (WORK / "run").mkdir(parents=True)
    (WORK / "run" / "left").write_bytes(b"left")
    old(1, suffix=".partial")
    before = tree(HERE)
    for label, changes in (
        ("no passphrase", {"backup_passphrase": None}),
        ("private folder in the repo", {"private_dir": REPO / "data"}),
        ("no database", {"db_path": PRIVATE / "absent.db"}),
        ("no private folder", {"private_dir": HERE / "absent"}),
        ("no destination", {"backup_dir": HERE / "absent"}),
        ("relative destination", {"backup_dir": Path("cloud")}),
        ("destination is the repo", {"backup_dir": REPO}),
        ("destination in the private folder", {"backup_dir": PRIVATE / "exports"}),
        ("destination holds the private folder", {"backup_dir": HERE / "data"}),
    ):
        print(label + ":", go(changes))
    print("nothing changed:", tree(HERE) == before)


def failures():
    for day in range(1, 11):
        old(day)
    before = tree(CLOUD)
    copy, snapshot = run._copy, run.take_snapshot

    def full(source, target):
        target.write_bytes(b"half a file")
        raise run.BackupError(run.Failure.WRITE_FAILED)

    def damaged(source, target):
        copy(source, target)
        target.write_bytes(target.read_bytes()[:-1] + b"x")

    def other(db_path, target):
        made = snapshot(db_path, target)
        return type(made)(made.path, made.size, "0" * 64, made.revision)

    for label, name, fake in (("full disk", "_copy", full), ("damaged copy", "_copy", damaged),
                              ("differs from the snapshot", "take_snapshot", other)):
        real = getattr(run, name)
        setattr(run, name, fake)
        print(label + ":", go(), tree(CLOUD) == before, emptied())
        setattr(run, name, real)


def leftovers():
    (WORK / "run" / "verify").mkdir(parents=True)
    (WORK / "run" / "verify" / "miles.db").write_bytes(MARKER)
    mine, theirs = old(1, suffix=".partial"), old(2, "ffffffff", ".partial")
    print(go(), emptied(), mine.exists(), theirs.exists())


def prune():
    olds, theirs = [old(day) for day in (1, 2, 3)], old(1, "ffffffff")
    print(go({"backup_keep_daily": 2, "backup_keep_weekly": 0, "backup_keep_monthly": 0}))
    print([p.exists() for p in olds], theirs.exists(), len(list(CLOUD.iterdir())))


def stop():
    kept = old(1)
    print(go(stop=lambda: True), [p.name for p in CLOUD.iterdir()] == [kept.name], emptied())


def link():
    outside = HERE / "outside"
    outside.mkdir()
    (outside / "keep.txt").write_bytes(b"keep")
    (WORK / "run").mkdir(parents=True)
    (WORK / "other").mkdir()
    for place in (WORK / "link", WORK / "run" / "link"):
        if os.name == "nt":
            subprocess.run(["cmd", "/c", "mklink", "/J", str(place), str(outside)],
                           check=True, stdout=subprocess.DEVNULL)
        else:
            place.symlink_to(outside, target_is_directory=True)
    print(workfolder.clear_work_folder(PRIVATE, REPO), [p.name for p in WORK.iterdir()],
          (outside / "keep.txt").exists())


def logs():
    logging.basicConfig(format="%(levelname)s %(message)s", stream=sys.stdout)

    def broken(*args):
        raise RuntimeError(f"{SECRET} {PRIVATE}")

    run.unpack_backup = broken
    print(go())


globals()[sys.argv[1]]()
EOF
echo ready
```

Rows 2 and 3 also print a log line such as `backup: incomplete_settings (BackupError)` for each failed run. The expected output leaves those out.

When finished, run `rm -rf "$W"`.

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | A run makes one encrypted backup that opens again, and leaves no plain copy | `uv run python "$W/check.py" whole` | `accepted`, `files in the destination: 1 .milesbackup`, `anything readable in it: False`, `work folder emptied: True`, `opens again: True` | cli |
| 2 | Unsafe or missing settings and folders are refused, and nothing is changed or created | `uv run python "$W/check.py" checks` | In order: `incomplete_settings`, `private_dir_unsafe`, `database_missing`, `source_unreadable`, `destination_missing`, then `destination_unsafe` four times, each after its label. Last line `nothing changed: True` | cli |
| 3 | A failed, damaged or differing copy leaves the older backups as they were and nothing else | `uv run python "$W/check.py" failures` | `full disk: write_failed True True`, `damaged copy: damaged True True`, `differs from the snapshot: verify_failed True True` | cli |
| 4 | What a killed run left is deleted at the next run, but not another set's unfinished file | `uv run python "$W/check.py" leftovers` | `accepted True False True` | cli |
| 5 | Old backups are deleted by the keep counts after an accepted run, and never another set's | `uv run python "$W/check.py" prune` | `accepted`, then `[False, False, True] True 3` | cli |
| 6 | A stop request ends the run and leaves nothing | `uv run python "$W/check.py" stop` | `stopped True True` | cli |
| 7 | Emptying the work folder follows no link and leaves another process's folder. On Windows this makes real junctions | `uv run python "$W/check.py" link` | `True ['other'] True` | cli |
| 8 | A log line holds the code and class name only | `uv run python "$W/check.py" logs` | `ERROR backup: unexpected (RuntimeError)`, then `unexpected`. No path and no passphrase | cli |
| 9 | The automated cases pass, including a failure at every step, a stop at every step and a delete that fails | `uv run pytest -q tests/test_backup_run.py` | Every test passes | cli |
