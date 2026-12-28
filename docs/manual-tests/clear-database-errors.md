# Manual Database Error Message Testing (dev/test-only)

Covers what MILES says when it can't open its database (PR #354, issue #314). Older rows for a folder, or a file that isn't a database, are in [section 14](../TESTING_AND_EVALUATION.md#14-manual-miles-serve-testing-devtest-only). The real message box on Windows is row 9 of [`one-click-launch.md`](one-click-launch.md).

Run in Git Bash from the worktree root, after `npm run setup`. Run this block once per terminal; it must end with `ready`. Each run uses a new made-up database in a temporary `miles-issue314` folder and port 8793, so no row can touch a real database.

```bash
W="$(uv run python -c 'import pathlib, tempfile; print(pathlib.Path(tempfile.gettempdir()).as_posix())')/miles-issue314"
rm -rf "$W" && mkdir -p "$W"
cat > "$W/tool.py" <<'EOF'
# python tool.py CASE [serve]: makes a made-up database file, then runs the real
# "miles" (or "miles serve") on it and prints its output and exit code.
import os, sqlite3, subprocess, sys, tempfile
from contextlib import closing
from pathlib import Path

case, *args = sys.argv[1:]
folder = Path(tempfile.mkdtemp(dir=Path(__file__).parent))
db = folder / "miles.db"
os.environ.update(MILES_DB_PATH=str(db), MILES_PRIVATE_DIR=str(folder / "private"), MILES_PORT="8793")

def run():
    code = f"from miles.cli import main; raise SystemExit(main({args!r}))"
    try:
        done = subprocess.run([sys.executable, "-c", code], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=90)
    except subprocess.TimeoutExpired:
        sys.exit("STILL RUNNING: it started after all")
    print(done.stdout.replace(str(db), "<db>").strip())
    print("exit", done.returncode, "| tracebacks:", done.stdout.count("Traceback"), "| links:", done.stdout.count("sqlalche.me"))

if case == "text":
    db.write_text("made-up text, not a database\n" * 50)
    before = db.read_bytes()
    run()
    print("file unchanged:", db.read_bytes() == before)
else:
    from miles.config import load_settings
    from miles.db.migrate import migrate_to_head
    migrate_to_head(load_settings())
    with closing(sqlite3.connect(db, isolation_level=None)) as other:
        other.execute({"held": "BEGIN EXCLUSIVE", "writing": "BEGIN IMMEDIATE"}[case])
        run()
EOF
echo ready
```

- **`<db>`** is printed in place of the made-up file's path. Lines from `uv` that start with `warning:` don't matter.
- **`STILL RUNNING`** means MILES started after all, and the row fails.
- **When finished:** `rm -rf "$W"`.

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | A file that isn't a database gives one sentence and is left alone, with and without the window | `uv run python "$W/tool.py" text serve; uv run python "$W/tool.py" text` | Twice the same four lines: `MILES database: <db>`, `MILES could not start: The file at <db> is not a database, so set MILES_DB_PATH to your MILES database or move that file away.`, `exit 1 | tracebacks: 0 | links: 0` and `file unchanged: True`. No window opens | cli |
| 2 | A database that another program has locked completely says to close that program, with and without the window | `uv run python "$W/tool.py" held serve; uv run python "$W/tool.py" held` | Twice the same three lines: `MILES database: <db>`, `MILES could not start: The MILES database at <db> is locked, so close the other program that is using it, or the other copy of MILES, and start MILES again.` and `exit 1 | tracebacks: 0 | links: 0`. No window opens | cli |
| 3 | With `miles serve`, a database that another program is writing to fails inside the server with the same sentence | `uv run python "$W/tool.py" writing serve` | `MILES database: <db>`, `MILES is starting at http://127.0.0.1:8793 (press Ctrl+C to stop)`, uvicorn's short lines, the last being `ERROR:    Application startup failed. Exiting.`, then `MILES could not start: The MILES database at <db> is locked, so close the other program that is using it, or the other copy of MILES, and start MILES again.` and `exit 1 | tracebacks: 0 | links: 0` | cli |
| 4 | The same with the window | `uv run python "$W/tool.py" writing` | As row 3, except that the second line starts `MILES is opening its window at http://127.0.0.1:8793`. No window opens | cli |
| 5 | An unexpected error inside the server shows only its type, with and without the window | `uv run pytest -q tests/test_cli.py -k unexpected_error_inside` | `2 passed`, and none fail | cli |
| 6 | Started from a shortcut, a database that another program is writing to gives the same sentence in the message box | `uv run pytest -q tests/test_one_click.py -k locked_database_inside` (the test replaces the message box and reads the text sent to it) | `1 passed`, and none fail | cli |
