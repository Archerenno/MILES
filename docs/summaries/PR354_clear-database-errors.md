# PR #354: Clearer messages when MILES can't open its database (issue #314)

## 1. Criticality
Criticality: med

- Technical risk: med. The change touches the shared startup code that every start of MILES runs through, across the server, the command and the database code, and it needed further review rounds after `main` was merged in. If it were wrong, MILES could fail to start, or fail with a misleading message. It changes no stored data or upgrade steps, so reverting the PR would put everything right.
- Design decisions: low. Only error wording and log noise change (§3).
- Considered higher: high, because this runs next to the owner's real database. It didn't apply because nothing new is written to that file and no damage would remain after a revert.
- Criteria resting only on testing-table rows: none

## 2. What was built

### 2.1 One sentence that says what to do

When MILES couldn't open its database, it blamed the wrong thing or buried the answer. A file that isn't a database gave three lines and a link to a library's website. A locked database said to check the path, though the path was right. Now each gives one sentence. A locked database says to close the other program or the other copy of MILES. A file that isn't a database says to point `MILES_DB_PATH` at the right file or move the wrong one away.

MILES tells the cases apart by SQLite's error code, not by matching its text (`describe_database_error` in `src/miles/db/migrate.py`). The copy made before an upgrade can hit the lock too, and gives the same sentence.

### 2.2 The same answer when the failure is inside the server

A program that is part way through writing still lets others read. MILES's first database check therefore passes, and the start fails a moment later, inside the server, when MILES tries to write. That used to print a long traceback. The app now remembers the error that stopped it (`src/miles/api/app.py`), a small filter keeps the traceback out of the log (`src/miles/api/startup.py`), and the command turns the error into the same sentence (`src/miles/cli.py`). This works for `miles serve` and for the window.

### 2.3 The same answer when MILES is started from a shortcut

While this PR was open, `main` gained one-click start (#280). A shortcut has no terminal, so a failed start appears in a message box. For a failure inside the server, that box could only say to run `uv run miles serve` to see the error. It now gives the reason itself, such as the locked-database sentence. The old advice remains only for a failure that left no recorded error. Both versions go through `_server_failure` in `src/miles/cli.py`.

### 2.4 Compared with the plan

The original work matches the plan. The shortcut wording (§2.3) was added when `main` was merged in, and the plan now records it as an assumption. The issue lists showing errors in a message box as out of scope: the box itself came from #280, and this PR changes only the text passed to it. There were three review rounds, all approved: one before the first merge from `main`, a full one after it, and one after a later merge that changed only one docs table by hand. A separate thorough review also approved it.

## 3. Design decisions

None that change how MILES works. The issue asked for the new wording. The planner chose these details, each an `ASSUMED:`:

- Any error during the server's own start prints no traceback, and an unexpected one shows only its type, because a traceback includes the error's text.
- The server's ordinary short log lines stay, including `Application startup failed. Exiting.`
- A start from a shortcut shows the recorded reason in its message box, and says to run `uv run miles serve` only when no error was recorded (§2.3). The reason is already one short, safe sentence, and there is no terminal to read it in.
- Other database errors keep SQLite's own one-line message and `Check MILES_DB_PATH.`
- Keyboard use and manual steps are unaffected.

## 4. Technical notes

- **Less detail for unexpected errors.** With the traceback gone, an unexpected failure inside the server shows only a type, such as `(ValueError)`. That follows the privacy rule, but makes a rare fault harder to diagnose.
- **An unusable proxy setting is described less well.** It now ends with `(ClientBuildFailed)`, and the underlying `(ValueError)` is no longer shown. It also still prints a traceback from the Claude SDK's own clean-up. It isn't a database case, and `docs/TODO.md` tracks both.
- **Only startup errors are recorded.** An error while stopping is not reported as a failed start, and a test covers this.
- **One existing test was changed, not only added to.** The shortcut's fallback message used to be tested with a bad database path, which now gives a real reason. The test now uses a server that fails with nothing recorded. A new test covers the locked database in the message box (`tests/test_one_click.py`).
- **The terminal's fallback has no direct test.** `the server failed during startup. The error is above.` appears only when no error was recorded. If it were wrong, that rare failure would have a poor message. It is in `docs/TODO.md`.
- **One comment is out of date.** `_upgrade_database` in `src/miles/cli.py` still says uvicorn would hide the error behind a traceback. It has no effect on behaviour and is in `docs/TODO.md`.

## 5. Check before merging

Nothing here has to hold up the merge.

- **Nothing has been run on Windows, where the owner uses MILES.** At the reviewed commit, the reviewer ran the §7 script on Linux for all three cases, with and without the window. Each gave one message, exit code 1, no traceback and no link. Rows 1 to 4 repeat this on Windows.
- **The real message box hasn't been seen.** The tests replace it and check only the text. Row 7 of §7 shows it.

## 6. Docs updated

- `docs/TESTING_AND_EVALUATION.md`: the reviewer's five corrections, one more row that expected text no longer shown (`SQL parameters hidden`), and a link to the new page.
- `docs/manual-tests/clear-database-errors.md`: new page with rows 1 to 6 of §7.
- `docs/manual-tests/one-click-launch.md`: row 9 now gives the exact message the box shows.
- `docs/conventions/backend.md`: how a failed start is recorded and worded, also for a start from a shortcut.
- `docs/TODO.md`: the outdated comment, the untested fallback, and the proxy message's lost detail. The build already removed the two entries this closes.

## 7. Manual testing for this branch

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

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | A file that isn't a database gives one sentence and is left alone, with and without the window | `uv run python "$W/tool.py" text serve; uv run python "$W/tool.py" text` | Twice the same four lines: `MILES database: <db>`, `MILES could not start: The file at <db> is not a database, so set MILES_DB_PATH to your MILES database or move that file away.`, `exit 1 | tracebacks: 0 | links: 0` and `file unchanged: True`. No window opens | cli | ✅ auto: both runs gave the four lines, exit 1, 0 tracebacks, 0 links, file unchanged |
| 2 | A database that another program has locked completely says to close that program, with and without the window | `uv run python "$W/tool.py" held serve; uv run python "$W/tool.py" held` | Twice the same three lines: `MILES database: <db>`, `MILES could not start: The MILES database at <db> is locked, so close the other program that is using it, or the other copy of MILES, and start MILES again.` and `exit 1 | tracebacks: 0 | links: 0`. No window opens | cli | ✅ auto: both runs gave the locked sentence, exit 1, 0 tracebacks, 0 links |
| 3 | With `miles serve`, a database that another program is writing to fails inside the server with the same sentence | `uv run python "$W/tool.py" writing serve` | `MILES database: <db>`, `MILES is starting at http://127.0.0.1:8793 (press Ctrl+C to stop)`, uvicorn's short lines, the last being `ERROR:    Application startup failed. Exiting.`, then `MILES could not start: The MILES database at <db> is locked, so close the other program that is using it, or the other copy of MILES, and start MILES again.` and `exit 1 | tracebacks: 0 | links: 0` | cli | ✅ auto: short uvicorn lines then the locked sentence, exit 1, 0 tracebacks, 0 links |
| 4 | The same with the window | `uv run python "$W/tool.py" writing` | As row 3, except that the second line starts `MILES is opening its window at http://127.0.0.1:8793`. No window opens | cli | ✅ auto: as row 3 with the window line, exit 1, 0 tracebacks, 0 links |
| 5 | An unexpected error inside the server shows only its type, with and without the window | `uv run pytest -q tests/test_cli.py -k unexpected_error_inside` | `2 passed`, and none fail | cli | ✅ auto: 2 passed, 0 failed |
| 6 | Started from a shortcut, a database that another program is writing to gives the same sentence in the message box | `uv run pytest -q tests/test_one_click.py -k locked_database_inside` (the test replaces the message box and reads the text sent to it) | `1 passed`, and none fail | cli | ✅ auto: 1 passed, 0 failed |
| 7 | On Windows, a failed start from the Start menu shows the reason in a real message box | Row 9 of `docs/manual-tests/one-click-launch.md`. It needs the shortcuts from row 1 there, and signing out and in twice | A message box that says `MILES could not start: The file at <temp>\miles-broken.db is not a database, so set MILES_DB_PATH to your MILES database or move that file away.` No terminal | human | 👤 human |

### Verification run
- Commit: d666b56 · Date: 2026-12-27 · Result: PASS
- ✅ 6 · ❌ 0 · 👤 1 (of which 0 were automatable rows that could not run)
- Run on Windows in Git Bash. Row 7 is left for the owner.

## 8. Ready to merge?

Yes. No further changes are needed. The outdated comment and the untested fallback (§4) can be fixed any time.

## Cloud handoff
Issue: #314
PR: #354
Branch: feat/issue-314-clear-database-errors
Base: main
Plan: plan/issue-314-clear-database-errors.md
Reviewed: e886a9457321dfb0d1d1f179a4422843759d105f
Needs Verify: none
