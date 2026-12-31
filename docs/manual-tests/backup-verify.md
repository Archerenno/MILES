# Manual Backup Verify Testing (dev/test-only)

Covers `miles backup verify` (#371, PR #447): the command in `src/miles/cli.py` and the shared work folder in `src/miles/backup/workfolder.py`. The owner's guide is [`setup/backups.md`](../setup/backups.md). Nothing in the app makes backups yet, so a script makes invented ones. No network is needed, and all data is made up.

Run this once in Git Bash (or any bash shell) from the worktree root, after `npm run setup`. It should end with `ready`. Run the rows in order, from the worktree root in the same window. A `warning:` line from uv can be ignored.

```bash
W="${TEMP:-/tmp}/miles-pr447"; rm -rf "$W"; mkdir -p "$W"
export MILES_DB_PATH="$W/private/miles.db" MILES_PRIVATE_DIR="$W/private"
export MILES_BACKUP_DIR="$W/cloud" MILES_BACKUP_PASSPHRASE="invented-marker-words"
cat > "$W/check.py" <<'EOF'
import os
import random
import shutil
import signal
import subprocess
import sys
import time
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

from miles.backup.archive import write_archive
from miles.backup.encryption import EncryptingWriter
from miles.backup.names import backup_name
from miles.backup.snapshot import take_snapshot
from miles.backup.workfolder import clear_work_folder
from miles.config import find_repo_root, load_settings
from miles.db.migrate import migrate_to_head

HERE = Path(__file__).resolve().parent
SETTINGS, REPO = load_settings(), find_repo_root()
PRIVATE, CLOUD = SETTINGS.private_dir, SETTINGS.backup_dir
WORK, SET_ID = PRIVATE / "backup-work", "0a1b2c3d"
WINDOWS = sys.platform == "win32"
HOLDER = """
import sys
from pathlib import Path
from miles.backup.workfolder import command_folder
with command_folder(Path(sys.argv[1]), Path(sys.argv[2])) as folder:
    (folder.path / "plain.txt").write_text("made up")
    print(folder.path, flush=True)
    sys.stdin.readline()
"""


def backup(day):
    path = CLOUD / backup_name(SET_ID, datetime(2031, 6, day, 3, tzinfo=UTC))
    snapshot = take_snapshot(SETTINGS.db_path, HERE / "snapshot.db")
    with path.open("wb") as out, EncryptingWriter(out, SETTINGS.backup_passphrase) as w:
        write_archive(w, snapshot=snapshot, private_dir=PRIVATE,
                      db_path=SETTINGS.db_path, repo_root=REPO, set_id=SET_ID)
    (HERE / "snapshot.db").unlink()
    return path


def start(*arguments):
    code = "import sys; from miles.cli import main; sys.exit(main(sys.argv[1:]))"
    return subprocess.Popen(
        [sys.executable, "-c", code, *arguments], text=True,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if WINDOWS else 0)


def interrupt(process):
    process.send_signal(signal.CTRL_BREAK_EVENT if WINDOWS else signal.SIGINT)


def finish(process):
    output = process.communicate(timeout=300)[0]
    return process.returncode, output


def big_check():
    """A check of a large backup, caught while its plain files are on disk."""
    process = start("backup", "verify", str(HERE / "big.milesbackup"))
    until = time.monotonic() + 60
    while not list(WORK.glob("command-*/private/big.bin")):
        if process.poll() is not None or time.monotonic() > until:
            sys.exit("the check could not be caught while it ran")
        time.sleep(0.01)
    return process


def left():
    return sorted(p.name for p in WORK.iterdir())


what = sys.argv[1]
if what == "make":
    CLOUD.mkdir()
    PRIVATE.mkdir()
    (PRIVATE / "backup-set-id").write_text(SET_ID)
    (PRIVATE / "goals.txt").write_text("made-up goals")
    migrate_to_head(SETTINGS)
    old = backup(1).read_bytes()
    backup(3)
    (HERE / "damaged.milesbackup").write_bytes(old[:-1] + bytes([old[-1] ^ 1]))
    (HERE / "other.txt").write_bytes(b"nothing like a backup " * 9)
    source = random.Random(2)
    with (PRIVATE / "big.bin").open("wb") as big:
        for _ in range(300):
            big.write(source.randbytes(1024 * 1024))
    backup(2).rename(HERE / "big.milesbackup")
    (PRIVATE / "big.bin").unlink()
elif what == "left":
    print("work folder:", *left())
elif what == "stop":
    process = big_check()
    interrupt(process)
    code, output = finish(process)
    print(output.strip().splitlines()[-1])
    print("exit code:", code)
    print("work folder:", *left())
elif what == "beside":
    # Holds a command's folder for as long as the test needs, unlike a real check.
    holder = subprocess.Popen(
        [sys.executable, "-c", HOLDER, str(PRIVATE), str(REPO)],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    held = Path(holder.stdout.readline().strip()) / "plain.txt"
    (WORK / "run").mkdir()
    (WORK / "run" / "plain.txt").write_text("a backup run's own file")
    print("check:", finish(start("backup", "verify"))[0])
    print("both kept:", held.exists() and (WORK / "run" / "plain.txt").exists())
    clear_work_folder(PRIVATE, REPO)
    print("run's folder cleared:", not (WORK / "run").exists())
    print("command's folder kept:", held.exists())
    holder.communicate("\n", timeout=60)
    print("work folder:", *left())
elif what == "killed":
    process = big_check()
    process.kill()
    finish(process)
    print("left by the killed check:", len(list(WORK.glob("command-*"))))
    print("next check:", finish(start("backup", "verify"))[0])
    print("work folder:", *left())
elif what == "serving":
    os.environ["MILES_PORT"] = "8797"
    server = start("serve")

    def healthy():
        try:
            with urllib.request.urlopen("http://127.0.0.1:8797/api/health") as answer:
                return answer.status == 200
        except OSError:
            return False

    until = time.monotonic() + 60
    while not healthy() and time.monotonic() < until:
        time.sleep(0.2)
    print("before:", healthy())
    print("check:", finish(start("backup", "verify"))[0])
    print("after:", healthy())
    interrupt(server)
    finish(server)
elif what == "link":
    elsewhere = HERE / "elsewhere"
    elsewhere.mkdir(exist_ok=True)
    (elsewhere / "kept.txt").write_text("made up")
    WORK.mkdir(exist_ok=True)
    if WINDOWS:
        import _winapi
        _winapi.CreateJunction(str(elsewhere), str(WORK / "link"))
    else:
        (WORK / "link").symlink_to(elsewhere, target_is_directory=True)
    clear_work_folder(PRIVATE, REPO)
    print("work folder:", *left())
    print("target kept:", (elsewhere / "kept.txt").exists())
elif what == "long":
    folder = PRIVATE / "long"
    while len(str(folder)) < 170:
        folder = folder / "made-up-folder"
    folder.mkdir(parents=True)
    note = folder / ("n" * (249 - len(str(folder))))
    note.write_text("made up")
    print("length:", len(str(note)))
    path = backup(4)
    code, output = finish(start("backup", "verify"))
    print(output.strip().splitlines()[1])
    print("exit code:", code)
    print("work folder:", *left())
    path.unlink()
    shutil.rmtree(PRIVATE / "long")
EOF
uv run python "$W/check.py" make && echo ready
```

When finished, run `rm -rf "$W"; unset MILES_DB_PATH MILES_PRIVATE_DIR MILES_BACKUP_DIR MILES_BACKUP_PASSPHRASE`.

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | The newest backup is checked with the passphrase from the setting, and no plain files stay | `uv run miles backup verify; echo "exit $?"; uv run python "$W/check.py" left` | `Checking the backup. A large one takes a while.`, then `The backup is good: ` with a file name and `made 2031-06-03 03:00 UTC.`, a line ending in `Your data was not touched.`, a line starting `This used MILES_BACKUP_PASSPHRASE.`, `exit 0`, and `work folder: commands.lock` | cli |
| 2 | A wrong passphrase and a damaged file get different advice | `MILES_BACKUP_PASSPHRASE=other-invented uv run miles backup verify; echo "exit $?"; uv run miles backup verify "$W/damaged.milesbackup"; echo "exit $?"` | First `MILES could not check the backup: the passphrase doesn't open this backup.` with advice to compare it with the password manager, and a line naming `--ask-passphrase`. Then `MILES could not check the backup: the file is damaged or cut off` and `Another passphrase won't help.` `exit 1` both times. Neither `other-invented` nor `invented-marker-words` is shown | cli |
| 3 | Files that aren't usable are refused in plain words | `uv run miles backup verify "$W/other.txt"; echo "exit $?"; uv run miles backup verify "$W/absent.milesbackup"; echo "exit $?"` | `this file is not a MILES backup.`, then `the backup file or folder is missing or can't be read.` with advice. Each starts with `MILES could not check the backup:` and ends with `exit 1` | cli |
| 4 | A missing set id or an unusable backup folder is reported, and nothing is created | `mv "$W/private/backup-set-id" "$W/id"; uv run miles backup verify; ls "$W/private/backup-set-id"; mv "$W/id" "$W/private/backup-set-id"; MILES_BACKUP_DIR=relative-pr447 uv run miles backup verify; ls relative-pr447` | `this install has made no backup yet (it has no backup-set-id).` with advice to give the file's path, and `ls` finds no such file. Then `MILES_BACKUP_DIR must be a full path.`, without `relative-pr447` in that message, and `ls` finds no such folder | cli |
| 5 | A passphrase typed as an argument is refused and not repeated, and other commands still name a bad argument | `uv run miles backup verify --passphrase SECRETMARK; echo "exit $?"; uv run miles serve extra; echo "exit $?"` | First `invalid arguments. The passphrase is never one: MILES asks for it.` and `exit 2`, without `SECRETMARK`. Then `unrecognized arguments: extra` and `exit 2` | cli |
| 6 | A stopped check leaves no plain files | `uv run python "$W/check.py" stop` | `MILES could not check the backup: it was stopped, so nothing is proved.`, `exit code: 1`, `work folder: commands.lock` | cli |
| 7 | A check, another running command, a backup run's files and a clean-up don't disturb each other | `uv run python "$W/check.py" beside` | `check: 0`, `both kept: True`, `run's folder cleared: True`, `command's folder kept: True`, `work folder: commands.lock` | cli |
| 8 | What a killed check leaves is removed by the next one | `uv run python "$W/check.py" killed` | `left by the killed check: 1`, `next check: 0`, `work folder: commands.lock` | cli |
| 9 | The command works while MILES is running | `uv run python "$W/check.py" serving` | `before: True`, `check: 0`, `after: True` | cli |
| 10 | The clean-up removes a link (on Windows a junction) and not what it leads to | `uv run python "$W/check.py" link` | `work folder: commands.lock`, `target kept: True` | cli |
| 11 | A private file with a long path is restored and removed. Only a run on Windows proves anything | `uv run python "$W/check.py" long` | `length: 250`, a line starting `The backup is good:`, `exit code: 0`, `work folder: commands.lock` | cli |
| 12 | The automated cases pass | `uv run pytest -q tests/test_backup_verify.py tests/test_backup_workfolder.py tests/test_backup_restore.py tests/test_cli.py tests/test_one_click.py` | Every test passes. A few may be skipped | cli |
| 13 | On the Windows PC, the prompt hides what is typed, and Ctrl+C at the prompt stops it | In Git Bash, after the setup block, run `cygpath -w "$W"` to get the folder. Open PowerShell in the worktree root and set the four variables from the block, for example `$env:MILES_BACKUP_DIR = "<folder>\cloud"`. Set `MILES_BACKUP_PASSPHRASE` to `wrong-on-purpose`. Run `uv run miles backup verify --ask-passphrase`, paste `invented-marker-words` and press Enter. Run it again and press Ctrl+C at the prompt, then `echo $LASTEXITCODE` | Nothing shows while pasting. The first run ends with `The backup is good` and without the `This used MILES_BACKUP_PASSPHRASE.` line. The second says `it was stopped, so nothing is proved.`, and the exit code is `1` | human |
