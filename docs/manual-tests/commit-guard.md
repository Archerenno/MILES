# Manual Commit Guard Testing (dev/test-only)

Covers what happens when a save fails because something else is reading the database. Rows 1 to 4 cover `guarded_commit` in `miles.api.commit`, the commit helper of some routes (PR #302, issue #287). Rows 5 and 6 cover the engine's own rollback in `miles.db.engine`, which protects every save (PR #339, issue #308). The guard's effect in the running app is row 15 of [`activity-reason.md`](activity-reason.md); row 2 here covers the lapse and reason routes, and `tests/test_api_timer.py` the timer routes. The days-off routes have their own check, row 9 of [`days-off-routes.md`](days-off-routes.md).

Run in Git Bash from the worktree root, after `npm run setup`. The tests use their own temporary databases and invented data. One pytest warning is normal.

For row 5, first create the script. It starts the real `miles serve` on a new throwaway database and a free port, and stops it again:

```bash
mkdir -p "$TEMP/miles-pr339"
cat > "$TEMP/miles-pr339/probe.py" <<'EOF'
# Runs the real "miles serve" on a new throwaway database, makes one save fail
# by reading the database meanwhile, then saves again.
import os, socket, sqlite3, subprocess, sys, tempfile, time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

folder = Path(tempfile.mkdtemp(dir=Path(__file__).parent))
db = folder / "miles.db"
with socket.socket() as s:
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
base = f"http://127.0.0.1:{port}"
env = {**os.environ, "MILES_DB_PATH": str(db), "MILES_PORT": str(port),
       "MILES_PRIVATE_DIR": str(folder / "private")}


def open_section(name):
    request = Request(f"{base}/api/activity/section-opens",
                      b'{"section": "%s"}' % name.encode(),
                      {"Content-Type": "application/json"})
    began = time.monotonic()
    try:
        status = urlopen(request, timeout=60).status
    except HTTPError as error:
        status = error.code
    return status, "slow" if time.monotonic() - began > 3 else "fast"


with open(folder / "log.txt", "w") as log:
    app = subprocess.Popen([str(Path(sys.executable).with_name("miles")), "serve"], env=env,
                           stdout=log, stderr=log)
    try:
        for _ in range(120):
            try:
                urlopen(f"{base}/api/health")
                break
            except OSError:
                time.sleep(0.5)
        reader = sqlite3.connect(db, isolation_level=None)
        reader.execute("BEGIN")
        reader.execute("SELECT * FROM activity_entry").fetchall()
        print("while someone reads:", *open_section("failed"))
        reader.close()
        other = sqlite3.connect(db, timeout=0, isolation_level=None)
        try:
            other.execute("BEGIN IMMEDIATE")
            other.execute("ROLLBACK")
            print("another writer can start: True")
        except sqlite3.OperationalError:
            print("another writer can start: False")
        print("afterwards:", *open_section("afterwards"))
        rows = other.execute("SELECT item_id FROM activity_entry").fetchall()
        print("stored:", *[row[0] for row in rows])
        other.close()
    finally:
        app.terminate()
        app.wait()
EOF
```

When finished: `rm -rf "$TEMP/miles-pr339"`.

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | The guard stores a good commit. After a failed one, nothing is stored and another connection can write | `uv run pytest -q tests/test_api_commit.py` | `6 passed`, and none fail | cli |
| 2 | A lapse or a reason answer that got a 500 because something was reading the database is never stored later | `uv run pytest -q tests/test_api_activity_lapses.py tests/test_api_activity_reason.py -k never_stored` | `2 passed`, and none fail | cli |
| 3 | The API has one copy of the guard | `git grep -nE "\b_commit\(\|driver\.rollback\(\)" -- src/miles/api` | One line only, in `src/miles/api/commit.py` | cli |
| 4 | The docs name the shared helper | `git grep -c guarded_commit -- docs/TODO.md docs/conventions/backend.md docs/architecture.md` | `docs/TODO.md:1`, `docs/architecture.md:2` and `docs/conventions/backend.md:1` | cli |
| 5 | In the running app, a save that fails because something is reading the database leaves no lock and is never stored, and the next save works at once | `uv run python "$TEMP/miles-pr339/probe.py"` | After about 5 seconds, exactly four lines: `while someone reads: 500 slow`, `another writer can start: True`, `afterwards: 201 fast`, `stored: afterwards` | cli |
| 6 | The same holds for each kind of caller that saves, for a rollback that fails too, for an interrupted save and for a migration | `uv run pytest -q tests/test_db_failed_commit.py` | `21 passed`, and none fail | cli |
