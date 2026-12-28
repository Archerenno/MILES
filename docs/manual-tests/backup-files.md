# Manual Backup Files Testing (dev/test-only)

Covers which files in the backup folder belong to this installation, and which old ones are deleted (#367, PR #399): `names.py`, `files.py` and `retention.py` in `src/miles/backup/`. Nothing in the app uses them yet, so these rows call the real code from a script. No backend, database or network is needed. The script only touches a temporary folder of its own, with invented files.

Run this once in Git Bash (or any bash shell) from the worktree root, after `npm run setup`. It should print `ready`. Run the rows from the worktree root in the same window. A `warning:` line from uv can be ignored.

```bash
W="${TEMP:-/tmp}/miles-pr399"; rm -rf "$W"; mkdir -p "$W"
cat > "$W/check.py" <<'EOF'
import sys
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

from miles.backup import files
from miles.backup.errors import BackupError
from miles.backup.names import backup_name, parse_name

SET, OTHER = "0a1b2c3d", "ffffffff"
HERE = Path(tempfile.mkdtemp(dir=Path(__file__).parent))


def make(when, set_id=SET, suffix=""):
    path = HERE / (backup_name(set_id, when) + suffix)
    path.write_bytes(b"invented")
    return path


def day(year, month, number):
    return datetime(year, month, number, 3, tzinfo=UTC)


def code(action, *args):
    try:
        action(*args)
    except BackupError as error:
        return str(error.code.value)
    return "no error"


def names():
    name = backup_name(SET, datetime(2030, 1, 2, 3, 4, 5, tzinfo=UTC))
    print(name)
    print(parse_name(name).made_at.isoformat())
    for other in (name + ".partial", "Copy of " + name, name.replace("0102T", "1302T")):
        print(parse_name(other))


def setid():
    print(files.read_set_id(HERE), (HERE / "backup-set-id").exists())
    first = files.ensure_set_id(HERE)
    print(len(first), files.ensure_set_id(HERE) == first)
    (HERE / "backup-set-id").write_text("not an id")
    print(code(files.ensure_set_id, HERE), (HERE / "backup-set-id").read_text())


def listing():
    print(files.list_backups(HERE, SET), code(files.list_backups, HERE / "missing", SET))
    for number in (2, 3, 1):
        make(day(2030, 5, number))
    make(day(2030, 5, 4), OTHER)
    make(day(2030, 5, 5), suffix=".partial")
    print([path.name[15:23] for path in files.list_backups(HERE, SET)])


def prune():
    for number in range(120):
        newest = make(day(2030, 1, 1) + timedelta(days=number))
    others = [make(day(2029, 1, 1), OTHER), make(day(2029, 1, 1), suffix=".partial")]
    others.append(HERE / "notes.txt")
    others[-1].write_text("invented")
    files.prune_backups(newest, SET, keep_daily=7, keep_weekly=4, keep_monthly=6)
    print(*(path.name[15:23] for path in files.list_backups(HERE, SET)))
    print(all(path.exists() for path in others))


def clock():
    later = [make(day(2030, 5, number)) for number in (1, 2, 3)]
    written = make(day(2029, 1, 1))
    files.prune_backups(written, SET, keep_daily=2, keep_weekly=0, keep_monthly=0)
    print(written.exists(), [path.exists() for path in later])


def same():
    final = make(day(2030, 5, 1))
    partial = make(day(2030, 5, 1), suffix=".partial")
    partial.write_bytes(b"second")
    print(code(files.give_final_name, partial, final), final.read_bytes(), partial.exists())


globals()[sys.argv[1]]()
EOF
echo ready
```

When finished, run `rm -rf "$W"`.

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | A name round-trips, and near misses are not a match | `uv run python "$W/check.py" names` | `miles-0a1b2c3d-20300102T030405Z.milesbackup`, `2030-01-02T03:04:05+00:00`, then `None` three times | cli |
| 2 | The set id is made only when asked for, reused, and a malformed file is refused and left alone | `uv run python "$W/check.py" setid` | `None False`, `8 True`, `set_id_invalid not an id` | cli |
| 3 | Listing gives this set's finished backups, newest first, and tells an empty folder from one it can't list | `uv run python "$W/check.py" listing` | `[] destination_unreadable`, then `['20300503', '20300502', '20300501']` | cli |
| 4 | Pruning 120 daily backups with counts 7, 4 and 6 keeps the right ones and spares every other file | `uv run python "$W/check.py" prune` | `20300430 20300429 20300428 20300427 20300426 20300425 20300424 20300421 20300414 20300331 20300228 20300131`, then `True` | cli |
| 5 | The backup just made is kept when the clock went back | `uv run python "$W/check.py" clock` | `True [False, True, True]` | cli |
| 6 | A second backup in the same second never overwrites the first | `uv run python "$W/check.py" same` | `name_taken b'invented' True` | cli |
| 7 | The automated cases pass, including links, a file that can't be deleted, week and year edges and opening no file | `uv run pytest -q tests/test_backup_files.py tests/test_backup_retention.py` | Every test passes | cli |
