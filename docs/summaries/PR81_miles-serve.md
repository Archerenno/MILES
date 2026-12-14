# PR #81: One command starts MILES

Issue #26, task T7 of epic #19. Plan: `plan/issue-26-miles-serve.md`. Review: approved in round 2. Round 1 found that a `.env` file that isn't UTF-8 text crashed the command with an error trace.

## 1. Criticality
Criticality: med

- Technical risk: med. This is the first code that opens the owner's real database, and it upgrades it with no backup. Today that upgrade only writes a version mark. MILES has no tables yet, so it holds no records that a mistake could damage, and a failed upgrade changes nothing. Reverting the PR would put things right and leave at most an empty database file. The review took two rounds, and the PR also adds a rule to the settings that every part of MILES uses.
- Design decisions: med. The owner can start MILES for the first time, with one command (§3.1). It's a contained addition that the epic's scope already described.
- Considered higher: high for real data, because the command changes the real database without a backup. It didn't apply, because no damage would remain after a revert. That changes once MILES stores real records, so §6.2 keeps the missing backup on the list. High for design didn't apply either: the everyday way to open MILES is the desktop window (T8, #27), and this is the part underneath it.
- Criteria resting only on testing-table rows: 1 to 16, because one criterion is that these rows pass on Windows. Automated tests also cover most of what they check. Only rows 14 (Home in a real browser) and 15 (the full check on Windows) have no automated equivalent.

## 2. What was built

### 2.1 A command that starts MILES

Until now the backend existed, but nothing started it. Testing it needed a throwaway script. Now `uv run miles serve` starts it, and it runs in that terminal until Ctrl+C. There are no options to remember, and it works with no `.env` file.

It prints two lines of its own: which database it is about to open, and the address it runs at. The database line comes first, so the owner can see which file is used.

Typing only `miles` shows how to use the command. T8 (#27) will make that open the desktop window.

### 2.2 A failed start says what to change

Before, a failed start printed a long error trace. Now the command prints one message that starts with `MILES could not start:` and says what to fix. It covers:

- a port setting that isn't a number from 1 to 65535
- a `.env` file that isn't UTF-8 text or can't be opened
- a port that another program is using
- a database path that can't be used
- any other error during the database upgrade

A rejected setting is named, but its value isn't shown. An unexpected upgrade error shows only its type. Either could contain something personal.

### 2.3 A second copy can't touch the database

MILES takes its port before it opens the database. If MILES is already running, a second start stops there with a message, and the database is never opened twice.

Windows has an option that lets two programs share a port by accident. MILES asks for the port exclusively, so that can't happen on its own address. §4.2 has the one case this misses.

### 2.4 Only this computer can reach it

The server listens on `127.0.0.1`, which other devices can't reach. There is no setting to change that.

### 2.5 A part the desktop window will reuse

Taking the port and building the server live in `src/miles/server.py`, apart from the command in `src/miles/cli.py`. T8 can run the same server behind a window without copying code.

### 2.6 Compared with the plan

Built as planned, with one addition from review: the message for an unreadable `.env` file. The app and database code, the dependencies and the lockfile didn't change.

Still open: the permanent docs are drafted in §6 and applied at the merge stage.

## 3. Design decisions

### 3.1 MILES can be started

- **Component:** how MILES runs. It's the base for everything else, but the owner will mostly use the desktop window (T8).
- **Before:** no way to start MILES, apart from the interface with no backend behind it.
- **After:** `uv run miles serve` starts the backend. PR #80 merges first, so the same address also shows the interface once it's built.
- **Who chose:** the epic's scope and the issue.

### 3.2 Starting MILES upgrades the database, with no backup

- **Component:** the owner's data, which is core. There is none in it yet.
- **Before:** the database was created or upgraded only by a developer command.
- **After:** every start does it. The path is shown first, but nothing asks for confirmation.
- **Who chose:** upgrading at startup was decided in the scope. The planner left out a backup because the issue didn't ask for one.

## 4. Technical notes

### 4.1 Choices the planner made

Each of these is marked ASSUMED in the plan.

- **Exit codes:** 2 for a wrong command, 1 for a failed start, 0 after Ctrl+C.
- **MILES takes the port itself** and hands it to the web server (uvicorn). Otherwise the web server would open the database first, and report every failure with the same code.
- **The command upgrades the database, then the app does it again.** The second run changes nothing. Without the first, the web server would hide the error behind a trace.
- **Ctrl+Break works like Ctrl+C on Windows.** Without this, a clean stop would report an error code. It's also how a script can stop MILES.
- **The port range is checked in the settings,** so every part of MILES gets the same rule.
- **Nothing extra was added:** no options, no second way to start it, no backup.

### 4.2 Known gaps

All three go to `docs/TODO.md` (§6.2).

- **A program that listens on all addresses isn't noticed on Windows.** If it uses the same port, MILES starts anyway and takes the traffic for `127.0.0.1`. The owner would see MILES, but the other program would stop answering on that address.
- **A failure inside the web server still prints a trace** before the MILES message. It can only happen if the command's own upgrade worked and the app's upgrade then failed.
- **The message for a file that isn't a database has three lines,** because it includes text from the database library. It's readable, but longer than the others.

### 4.3 Together with PR #80

PR #80 changes how the app is built and doesn't touch the files of the command. The two were combined in a temporary copy for this summary. All automated Python tests passed, and `miles serve` answered with the built interface at `/` and the health check at `/api/health`.

Until PR #80 is in, opening the printed address in a browser shows `{"detail":"Not Found"}`. That is expected.

## 5. What the human should check

Nothing blocks the merge.

- **Ctrl+C typed by a person** (row 17). Row 13 sends a real Ctrl+C to a hidden terminal. That worked, also with `uv run` and from PowerShell. Nobody has pressed the keys yet.
- **The first start on the real database.** Nobody has done this, on purpose. The steps are in §6.2, for after the merge.
- **Two choices to confirm, if wanted:** exit code 0 after Ctrl+C, and showing the database path at every start.

## 6. Proposed doc changes

For the merge stage. PR #80 merges first and changes the same files, so bring `main` into this branch before applying these. The edits below don't overlap with the ones PR #80 proposes, except where §6.4 says so. If a quoted text is no longer there, keep what `main` has and apply only the meaning of the edit.

### 6.1 `README.md`, "Backend conventions"

Insert a new bullet directly before the bullet that starts with `- **Import pywebview lazily.**`:

```markdown
- **Starting MILES.** `uv run miles serve` (`miles.cli`) runs the server in the foreground on `127.0.0.1:<MILES_PORT>` until Ctrl+C. It checks the settings, then the port, then the database, so a second copy never opens the database. **It creates or upgrades the configured database with no backup. In the main checkout that is the real `private/miles.db`, so set `MILES_DB_PATH` to another file first when you only want to try something.** A failed start prints `MILES could not start: ...` and exits with 1, a wrong command exits with 2, and Ctrl+C exits with 0. Report a new kind of failure by raising `StartupError`, and never show a rejected setting or an unexpected error's text, because either could be personal. `miles.server` holds the parts that other ways of running MILES share (`bind_socket`, `build_server`), and it never prints or exits. Always bind with `bind_socket` and pass the socket to uvicorn: the option uvicorn sets itself lets two programs share a port on Windows.
```

### 6.2 `docs/TODO.md`, "Core platform (ML-01)"

Remove these three items, which this PR completes:

```markdown
- **Friendly errors for bad settings in T7 (#26).** An invalid value (`MILES_PORT=abc`, or an empty `MILES_PORT=`) makes `load_settings()` raise a raw pydantic `ValidationError`, and there is no port range check. `miles serve` should turn these into a clear message. (From PR #35.)
```

```markdown
- **T7 (#26): friendly startup errors.** A failed migration stops the app with a full traceback and, under `uvicorn.run`, exit code 3. Turn `DatabaseSetupError` into a short message and keep a non-zero exit code. `create_app` passes the original error through on purpose, because the command owns the wording. (From PR #79.)
```

```markdown
- **T7 (#26): add the backend's start command** to "Local verification setup" in `docs/TESTING_AND_EVALUATION.md`, and use it in section 12 in place of the throwaway script. (From PR #79.)
```

In the item that starts with "**Empty `MILES_DB_PATH=`", replace

```markdown
For the database, `migrate_to_head` now stops with a clear error ("the path is a directory, not a file"), but the settings still accept the value.
```

with

```markdown
For the database, `miles serve` stops with a clear message ("the path is a directory, not a file"), but the settings still accept the value.
```

and replace

```markdown
Reject both in the `Settings` validator, or handle them with T7's startup errors (#26). The import command (#59) must handle `MILES_PRIVATE_DIR` before it writes any staging file. (From PR #35, PR #62 and PR #77.)
```

with

```markdown
`miles serve` doesn't use that folder, so it doesn't check it. Reject both in the `Settings` validator, or have the import command (#59) handle `MILES_PRIVATE_DIR` before it writes any staging file. (From PR #35, PR #62, PR #77 and PR #81.)
```

In the item that starts with "**T12 (#31) migration docs:**", replace

```markdown
at startup with no backup (once T7, #26, adds the start command), that
```

with

```markdown
at every `miles serve` with no backup, that
```

In the item that starts with "**Home checks the backend only when it opens.**", replace

```markdown
Decide whether it needs any of these once T7 (#26) starts the backend.
```

with

```markdown
Decide whether it needs any of these, now that `miles serve` starts the backend.
```

Replace the item

```markdown
- **T7 (#26) is the first time MILES opens the owner's real database.** Starting the app upgrades whatever `MILES_DB_PATH` points at, with no backup. PR #79 tried it only on temporary databases, so check the first real start by hand. (From PR #79.)
```

with the block below. Its first item is the owner's step after the merge.

````markdown
- **Owner: do the first real start of MILES by hand.** `miles serve` creates or upgrades the real database, `private/miles.db`, with no backup. It has only been tried on temporary databases. In PowerShell, in the main MILES folder, with `main` checked out and up to date:

  1. Install the command, then clear settings left over from testing:

     ```powershell
     npm run setup
     Remove-Item Env:MILES_DB_PATH, Env:MILES_PRIVATE_DIR, Env:MILES_PORT -ErrorAction SilentlyContinue
     ```

  2. Copy the database if there is one:

     ```powershell
     if (Test-Path private\miles.db) { Copy-Item private\miles.db "private\miles-backup-$(Get-Date -Format yyyyMMdd-HHmmss).db"; Get-ChildItem private\miles*.db } else { "No database yet, nothing to copy." }
     ```

  3. Start MILES:

     ```powershell
     uv run miles serve
     ```

  4. Check that `MILES database:` shows `private\miles.db` in this folder, that `MILES is starting at http://127.0.0.1:8765` follows, and that `Application startup complete.` appears. If `.env` sets another path or port, those are shown instead. If the path isn't the file you copied, press Ctrl+C.
  5. In a second PowerShell window, run `Invoke-RestMethod http://127.0.0.1:8765/api/health`. It shows `status` `ok`, `name` `MILES`, a `version` and a `db_revision`.
  6. Press Ctrl+C in the first window. The last line from MILES is `Finished server process`, with no `Traceback`.

  If something looks wrong, stop MILES and copy the backup back over `private\miles.db`. (From PR #79 and PR #81.)
- **Decide on a backup before MILES holds real data (ML-02, #3).** Every start upgrades the database with no copy first. That is harmless while there are no tables. Once there is data, a wrong upgrade that succeeds can't be undone. (From PR #81.)
- **Windows: a program listening on all addresses on the same port isn't detected.** If it listens on `0.0.0.0` or `[::]`, `miles serve` starts anyway and takes the `127.0.0.1` traffic. Trying a connection first would catch it, but adds about two seconds to every start and leaves a gap between the check and the bind. (From PR #81.)
- **A startup failure inside uvicorn still shows a traceback** before the `MILES could not start:` message. It needs the command's own upgrade to pass and the app's to fail, so it's rare. Fixing it means changing the app's startup in `src/miles/api/app.py`. (From PR #81.)
- **The "not a database" message is three lines long.** `migrate_to_head` in `src/miles/db/migrate.py` puts SQLAlchemy's whole text in `DatabaseSetupError`, including a "Background on this error" link. Use only the database's own message (`error.orig`) for a `DBAPIError`. (From PR #81.)
- **T8 (#27): reuse the server code from `miles serve`.**
  - `_prepared_server()` in `src/miles/cli.py` does every check and gives the server and its bound socket. Use it for desktop mode too, so `main` reports failures the same way. Pass both to `miles.desktop` as arguments: if `miles.desktop` imported `miles.cli`, the two would import each other.
  - Run `server.run(sockets=[sock])` on the thread, inside the `with` block. The window must stay on the main thread.
  - The server is ready when `server.started` is true. If its startup fails, it raises `SystemExit` inside the thread, which ends silently. So wait for `server.started` or the end of the thread, whichever comes first.
  - To stop, set `server.should_exit = True` and join the thread before leaving the `with` block. The port is then free at once.
  - uvicorn handles Ctrl+C only on the main thread, so desktop mode must handle it itself. `_ctrl_break_as_ctrl_c()` also works only there.
  - Bare `miles` now exits with code 2, and `test_no_command_or_an_unknown_one_is_a_usage_error` checks that. Change both when it opens the window. (From PR #81.)
- **T12 (#31) docs:** cover `miles serve`, its exit codes and the "Starting MILES" bullet in the README's "Backend conventions". (From PR #81.)
````

PR #80 adds an item that starts with "**Once T7 (#26) adds a start command, decide what Verify should test.**" If it's there, change that bold text to `**Decide what Verify should test, now that `miles serve` exists.**` and keep the rest.

### 6.3 `docs/TESTING_AND_EVALUATION.md`, "Local verification setup"

The `Start` line stays as it is, because sections 3, 9 and 11 need the UI without a real backend. Replace this paragraph:

```markdown
This starts only the UI dev server. The backend app exists (`miles.api`), but no command starts it until T7 (#26), so `/api/...` requests return 502. Home then shows its error state, and the console logs one failed `/api/health` request each time it opens. That is expected. Section 12 has a throwaway script that runs the real backend, and section 11 has a stub that stands in for it. T7 must add the backend's start command here.
```

with

````markdown
This starts only the UI dev server, so `/api/...` requests return 502 unless a backend runs on port 8765. Home then shows its error state, and the console logs one failed `/api/health` request each time it opens. That is expected. Sections that need a backend say how to start it.

To start the real backend for the UI dev server, run this in Git Bash from the worktree root:

```bash
MILES_DB_PATH="$TEMP/miles-verify/miles.db" MILES_PRIVATE_DIR="$TEMP/miles-verify/private" MILES_PORT=8765 uv run miles serve
```

It's ready when `http://127.0.0.1:8765/api/health` returns 200. Ctrl+C stops it. **Never run `miles serve` without `MILES_DB_PATH` and `MILES_PRIVATE_DIR` set to a temporary folder.** Without them it creates or upgrades the checkout's own database, which is the owner's real one in the main checkout.
````

### 6.4 `docs/TESTING_AND_EVALUATION.md`, section 12

Section 12 runs the app with a throwaway script. These edits make it use the real command. They were tried on a copy of the document, and every changed row passed.

Replace

```markdown
 The expected version and database revision are today's; update them when either changes. T7 (#26) adds the real start command. Replace the throwaway script with it then.
```

with

```markdown
 The expected version and database revision are today's; update them when either changes.
```

Replace

```markdown
Run everything in Git Bash on Windows from the worktree root, after `npm run setup`. No command starts the backend until T7 (#26), so a small throwaway script runs it, on a temporary database in `$TEMP/miles-pr79`.
```

with

```markdown
Run everything in Git Bash on Windows from the worktree root, after `npm run setup`. The rows run `miles serve` on a temporary database in `$TEMP/miles-pr79`. **Never run `miles serve` without loading `env.sh` first.** Without it, the command creates or upgrades the checkout's own database.
```

Replace

```bash
unset VIRTUAL_ENV MILES_PORT
export MILES_DB_PATH="\$W/data/miles.db"
export MILES_PRIVATE_DIR="\$W/private"
EOF

cat >> "$W/env.sh" <<'EOF'
serve() { uv run python "$W/serve.py"; }
```

with

```bash
unset VIRTUAL_ENV
export MILES_DB_PATH="\$W/data/miles.db"
export MILES_PRIVATE_DIR="\$W/private"
export MILES_PORT=8765
EOF

cat >> "$W/env.sh" <<'EOF'
serve() { uv run miles serve; }
```

Replace

```bash
  serve > "$W/server.log" 2>&1 &
```

with

```bash
  uv run python "$W/run.py" > "$W/server.log" 2>&1 &
```

Replace

```bash
cat > "$W/serve.py" <<'EOF'
# Runs the real MILES app. Settings come from MILES_* variables only, never from .env.
# Creating a file named "stop" next to this script does the same as pressing Ctrl+C.
import signal
import threading
import time
from pathlib import Path

import uvicorn

from miles.api import create_app
from miles.config import Settings

STOP = Path(__file__).with_name("stop")
STOP.unlink(missing_ok=True)


def wait_for_stop():
    while not STOP.exists():
        time.sleep(0.2)
    signal.raise_signal(signal.SIGINT)


threading.Thread(target=wait_for_stop, daemon=True).start()
uvicorn.run(create_app(Settings()), host="127.0.0.1", port=8765)
EOF
```

with

```bash
cat > "$W/run.py" <<'EOF'
# Runs the real "miles serve". When a file named "stop" appears next to this
# script, it sends the server Ctrl+Break, which stops it the way Ctrl+C does.
import signal, subprocess, time
from pathlib import Path

stop = Path(__file__).with_name("stop")
stop.unlink(missing_ok=True)
server = subprocess.Popen(
    [str(Path(".venv/Scripts/miles.exe").resolve()), "serve"],
    creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
)
while server.poll() is None and not stop.exists():
    time.sleep(0.2)
if server.poll() is None:
    server.send_signal(signal.CTRL_BREAK_EVENT)
print(f"miles serve exited with {server.wait()}", flush=True)
EOF
```

In the row "The first start creates the missing folder and database, then serves", replace

```markdown
The log contains `Application startup complete.` and `Uvicorn running on http://127.0.0.1:8765`
```

with

```markdown
The log contains `MILES is starting at http://127.0.0.1:8765 (press Ctrl+C to stop)` and `Application startup complete.`
```

In the row "A database that can't be set up stops the app from starting", replace

```markdown
`port free`, then a long error trace that contains `DatabaseSetupError: Could not set up the MILES database at`, the folder's path and `the path is a directory, not a file. Check MILES_DB_PATH.`. Then `Application startup failed. Exiting.`, `exit 3`, `curl exit 7` (nothing is listening) and `port free`. `Uvicorn running` doesn't appear
```

with

```markdown
`port free`, then `MILES database:` and the folder's path, then `MILES could not start: Could not set up the MILES database at`, the same path and `the path is a directory, not a file. Check MILES_DB_PATH.` No `Traceback`. Then `exit 1`, `curl exit 7` (nothing is listening) and `port free`
```

PR #80's new section runs the app with its own copy of the throwaway script. It still works, so leave it.

### 6.5 `docs/TESTING_AND_EVALUATION.md`, new section

**Contents.** Add this line after the last entry. PR #80 takes 13, so this is 14. If 14 isn't the next free number at the merge, use the one that is, here, in the link and in the section heading.

```markdown
14. [Manual `miles serve` Testing (dev/test-only)](#14-manual-miles-serve-testing-devtest-only)
```

**New section at the end of the file.** Use this heading and introduction:

```markdown
## 14. Manual `miles serve` Testing (dev/test-only)

Covers the start command: what it prints, each way a start can fail, stopping it, and Home on the real backend (PR #81, issue #26). The automated tests cover most of this. These rows use the installed command on Windows, while CI runs on Linux only. The expected version and database revision are today's; update them when either changes.
```

Then copy §7.1 and the table in §7.2 from this summary, without their headings and without the `#` and `Verified` columns. In §7.1, change "When rows 1 to 16 are finished" to "When finished". In the row "All automated checks pass on Windows, and the lockfile is unchanged", leave out the lockfile: end the command after `echo "exit $?"`, end the expected output after `exit 0`, and shorten the name to "All automated checks pass on Windows".

PR #80 will be in by then, so also add this row directly before "All automated checks pass on Windows":

```markdown
| The address it prints opens the built UI | `. "$TEMP/miles-issue26/env.sh"; npm run build; start; curl -s -o /dev/null -w "%{http_code} %{content_type}\n" http://127.0.0.1:8791/; stop` | The build ends with `built in` and a time. Then `started`, `200 text/html; charset=utf-8` and `port free` | cli |
```

## 7. Manual testing for this branch

### 7.1 Before the rows

**Never run `miles serve` without `MILES_DB_PATH` and `MILES_PRIVATE_DIR` set to a temporary folder.** Without them, the command creates or upgrades the checkout's own database. In the main checkout, that is the owner's real one.

Run everything in Git Bash on Windows from the worktree root, after `npm run setup`, which installs the `miles` command. The rows use a temporary database in `$TEMP/miles-issue26` and port 8791. Only the `browser` row uses port 8765, because the UI dev server looks for the backend there.

Run this block once. It must end with `ready`. To repeat any row, run `stop`, run the block again, then run every row in order.

```bash
W="$(cygpath -m "$TEMP")/miles-issue26"
rm -rf "$W" && mkdir -p "$W"

cat > "$W/env.sh" <<EOF
cd "$(cygpath -m "$PWD")"
W="$W"
unset VIRTUAL_ENV
export MILES_DB_PATH="\$W/data/miles.db"
export MILES_PRIVATE_DIR="\$W/private"
export MILES_PORT=8791
EOF

cat >> "$W/env.sh" <<'EOF'
port() { netstat -ano | grep -E "127\.0\.0\.1:$MILES_PORT .*LISTENING" || echo "port free"; }
# Every line that listens on the port, on any address.
listeners() { netstat -ano | grep -E ":$MILES_PORT .*LISTENING"; }
start() {
  [ "$(port)" = "port free" ] || { echo "port $MILES_PORT is in use"; return 1; }
  uv run python "$W/run.py" > "$W/server.log" 2>&1 &
  for _ in $(seq 60); do
    curl -s -o /dev/null "http://127.0.0.1:$MILES_PORT/api/health" && { echo started; return; }
    sleep 0.5
  done
  echo "did not start"; cat "$W/server.log"; return 1
}
stop() {
  touch "$W/stop"
  for _ in $(seq 20); do [ "$(port)" = "port free" ] && break; sleep 0.5; done
  port
}
# Runs MILES with a made-up .env saved as UTF-16, then removes that file.
bad_env() {
  [ ! -e .env ] || { echo "STOP: a .env file already exists"; return 1; }
  printf 'MILES_PORT=8791\nOTHER=made-up-secret\n' | iconv -f UTF-8 -t UTF-16 > .env
  uv run miles serve; echo "exit $?"
  rm -f .env
}
EOF

cat > "$W/run.py" <<'EOF'
# Runs the real "miles serve". When a file named "stop" appears next to this
# script, it sends the server Ctrl+Break, which stops it the way Ctrl+C does.
import signal, subprocess, time
from pathlib import Path

stop = Path(__file__).with_name("stop")
stop.unlink(missing_ok=True)
server = subprocess.Popen(
    [str(Path(".venv/Scripts/miles.exe").resolve()), "serve"],
    creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
)
while server.poll() is None and not stop.exists():
    time.sleep(0.2)
if server.poll() is None:
    server.send_signal(signal.CTRL_BREAK_EVENT)
print(f"miles serve exited with {server.wait()}", flush=True)
EOF

cat > "$W/ctrl_c.py" <<'EOF'
# Runs a command in a hidden terminal of its own, waits until MILES answers,
# sends Ctrl+C to that terminal, then prints the output and the exit code.
import ctypes, os, subprocess, sys, time, urllib.request
from pathlib import Path

LOG = Path(__file__).with_name("ctrl_c.log")

if sys.argv[1] != "inside":
    args = [sys.executable, __file__, "inside", *sys.argv[1:]]
    subprocess.run(args, creationflags=subprocess.CREATE_NO_WINDOW)
    print(LOG.read_text(encoding="utf-8"), end="")
    sys.exit()

url = f"http://127.0.0.1:{os.environ['MILES_PORT']}/api/health"
console = ctypes.windll.kernel32
with LOG.open("w", encoding="utf-8") as log:
    console.SetConsoleCtrlHandler(None, False)  # the calling shell may ignore Ctrl+C
    server = subprocess.Popen(sys.argv[2:], stdout=log, stderr=log)
    for _ in range(60):
        try:
            urllib.request.urlopen(url)
            break
        except OSError:
            time.sleep(0.5)
    console.SetConsoleCtrlHandler(None, True)  # only the server should stop
    console.GenerateConsoleCtrlEvent(0, 0)
    try:
        code = server.wait(timeout=30)
    except subprocess.TimeoutExpired:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(server.pid)], stdout=log)
        code = "nothing: it ignored Ctrl+C"
    print(f"exited with {code}", file=log)
EOF

echo ready
```

- **Every `cli` row starts by loading `env.sh`.** It goes to the worktree and points MILES at the temporary folder, so no row can touch a real database.
- **`start`** runs `miles serve` in the background and prints `started` when it answers. Its output goes to `server.log` in the temporary folder. If it prints `port 8791 is in use`, something else has the port. Report it, and don't end that process.
- **`stop`** interrupts it, then prints `port free`.
- **`port`** prints `port free`, or the line of whatever is using the port.
- **Paths:** `<temp>` stands for the temporary folder's full path, which ends in `miles-issue26`.
- **When rows 1 to 16 are finished**, run `. "$TEMP/miles-issue26/env.sh"; stop; rm -rf "$W"`. It must print `port free`.

### 7.2 Rows

Run the rows in order.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Bare `miles` shows how to use it and starts nothing | `. "$TEMP/miles-issue26/env.sh"; uv run miles; echo "exit $?"; uv run miles serve --help; echo "exit $?"; ls "$W/data"; port` | A line that starts with `usage: miles` and contains `serve`, then an error line, then `exit 2`. Then a line that starts with `usage: miles serve`, a help text and `exit 0`. `ls` says `No such file or directory`. Then `port free` | cli | ✅ auto: usage with `{serve}`, error line, exit 2; serve help, exit 0; no data folder, port free |
| 2 | The first start creates the missing folder and database, then serves | `. "$TEMP/miles-issue26/env.sh"; start; ls "$W/data"; cat "$W/server.log"` | `started`, then `miles.db`. The log contains, in this order: `MILES database: <temp>\data\miles.db`, `MILES is starting at http://127.0.0.1:8791 (press Ctrl+C to stop)` and `Application startup complete.` | cli | ✅ auto: `started`, `miles.db` created, the three log lines in the expected order |
| 3 | The health check answers on the configured port | `. "$TEMP/miles-issue26/env.sh"; curl -s -i http://127.0.0.1:8791/api/health` | `HTTP/1.1 200 OK` and the body `{"status":"ok","name":"MILES","version":"0.1.0","db_revision":"0ce10d6767db"}` | cli | ✅ auto: 200 OK with exactly the expected body |
| 4 | Only this computer can reach it | `. "$TEMP/miles-issue26/env.sh"; listeners` | Exactly one line. Its first address is `127.0.0.1:8791` (not `0.0.0.0:8791` or `[::]:8791`) | cli | ✅ auto: one listener, on `127.0.0.1:8791` |
| 5 | A second copy is refused and leaves the first one running | `. "$TEMP/miles-issue26/env.sh"; uv run miles serve; echo "exit $?"; curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8791/api/health` | `MILES could not start: port 8791 on 127.0.0.1 is not available.` and advice that mentions `MILES_PORT`. No `Traceback` and no `MILES database:`. Then `exit 1` and `200` | cli | ✅ auto: "not available" message with the `MILES_PORT` advice, exit 1, first copy still answers 200 |
| 6 | An interrupt stops it cleanly and lets go of the port and the database file | `. "$TEMP/miles-issue26/env.sh"; stop; sleep 1; tail -n 4 "$W/server.log"; mv "$W/data/miles.db" "$W/data/moved.db" && mv "$W/data/moved.db" "$W/data/miles.db" && echo released` | `port free`, then log lines that include `Application shutdown complete.` and end with `miles serve exited with 0`. No `Traceback`. Then `released` (Windows refuses to move a file that is still open) | cli | ✅ auto: port free, clean shutdown lines, `exited with 0`, no Traceback, `released` |
| 7 | Starting again at once works and changes nothing in the database | `. "$TEMP/miles-issue26/env.sh"; cp "$MILES_DB_PATH" "$W/copy.db"; start; cmp "$MILES_DB_PATH" "$W/copy.db" && echo identical; stop` | `started`, `identical`, `port free` | cli | ✅ auto: `started`, `identical`, `port free` |
| 8 | A port used by another program is reported, and no database is created | `. "$TEMP/miles-issue26/env.sh"; export MILES_DB_PATH="$W/other/miles.db"; .venv/Scripts/python.exe -m http.server 8791 --bind 127.0.0.1 > /dev/null 2>&1 & sleep 3; uv run miles serve; echo "exit $?"; kill $!; sleep 1; port; ls "$W/other"` | `MILES could not start: port 8791 on 127.0.0.1 is not available.` and the same advice as in the row "A second copy is refused". Then `exit 1` and `port free`. `ls` says `No such file or directory` | cli | ✅ auto: same message and advice as row 5, exit 1, port free, no `other` folder created |
| 9 | A bad port setting gives a short message without the value | `. "$TEMP/miles-issue26/env.sh"; for v in abc "" 0 70000; do MILES_PORT="$v" uv run miles serve; echo "exit $?"; done` | Four times the same three lines: `MILES could not start: MILES_PORT must be a whole number from 1 to 65535.`, `Fix it in .env or in the environment.` and `exit 1`. `abc`, `70000` and `Traceback` don't appear | cli | ✅ auto: the same three lines four times, no value shown, no Traceback |
| 10 | A `.env` file that isn't UTF-8 gives a short message without its content | `. "$TEMP/miles-issue26/env.sh"; bad_env; ls .env` | `MILES could not start: the .env file is not valid UTF-8 text. Save it again as UTF-8.`, then `exit 1`. No `Traceback`, no `made-up-secret` and no `MILES database:`. `ls` says `No such file or directory`, because the helper removed its file | cli | ✅ auto: "not valid UTF-8 text" message only, exit 1, no content shown, `.env` gone |
| 11 | A database path that is a folder gives a short message | `. "$TEMP/miles-issue26/env.sh"; mkdir -p "$W/folder"; MILES_DB_PATH="$W/folder" uv run miles serve; echo "exit $?"; port; ls -A "$W/folder"; echo done` | `MILES database: <temp>\folder`, then `MILES could not start: Could not set up the MILES database at <temp>\folder: the path is a directory, not a file. Check MILES_DB_PATH.` No `Traceback`. Then `exit 1`, `port free` and `done`, with nothing listed before `done` | cli | ✅ auto: both expected lines, no Traceback, exit 1, port free, folder still empty |
| 12 | A file that isn't a database gives a short message and is left alone | `. "$TEMP/miles-issue26/env.sh"; echo "made-up text, not a database, long enough to be read as one" > "$W/notes.txt"; MILES_DB_PATH="$W/notes.txt" uv run miles serve; echo "exit $?"; cat "$W/notes.txt"` | `MILES database: <temp>\notes.txt`, then a message of about three lines that starts with `MILES could not start: Could not set up the MILES database at <temp>\notes.txt`, contains `file is not a database` and ends with `Check MILES_DB_PATH.` No `Traceback`. Then `exit 1` and the made-up text, unchanged | cli | ✅ auto: three-line message with `file is not a database`, no Traceback, exit 1, file unchanged |
| 13 | Ctrl+C stops it cleanly, also when it was started with `uv run` | `. "$TEMP/miles-issue26/env.sh"; uv run python "$W/ctrl_c.py" "$PWD/.venv/Scripts/miles.exe" serve; echo ---; uv run python "$W/ctrl_c.py" uv run miles serve; port` | Two logs with `---` between them. Each contains `Application startup complete.`, then `Application shutdown complete.`, then `Finished server process` with a number, and ends with `exited with 0`. No `Traceback`. Then `port free` | cli | ✅ auto: both logs show a clean startup and shutdown and `exited with 0`, no Traceback, port free |
| 14 | Home shows the real backend, started by the real command | With the UI dev server from `Local verification setup` running, run `. "$TEMP/miles-issue26/env.sh"; export MILES_PORT=8765; start` in Git Bash. Open `/` (reload it if it's already open). Afterwards, run `. "$TEMP/miles-issue26/env.sh"; export MILES_PORT=8765; stop` | `started`. Under `Home`: `Connected` in green, then `Name` `MILES`, `Version` `0.1.0` and `Database revision` `0ce10d6767db`. No orange text. Afterwards `port free` | browser | ✅ auto: green `Connected` and the three expected values, no orange, `/api/health` 200, 0 console errors, port free afterwards, gif 81-row14-home-real-backend.gif |
| 15 | All automated checks pass on Windows, and the lockfile is unchanged | `. "$TEMP/miles-issue26/env.sh"; npm run check; echo "exit $?"; git diff --stat origin/main...HEAD -- uv.lock; echo "lock done"` | Ruff prints `All checks passed!`, pytest and vitest each report passed tests and no failures, then `exit 0`. Skipped tests and deprecation warnings are fine. Then `lock done` with nothing between it and `exit 0` | cli | ✅ auto: ruff passed, pytest 459 passed, vitest 19 passed, exit 0, no lockfile change |
| 16 | No real data or repo file was touched | `. "$TEMP/miles-issue26/env.sh"; ls -d private .env; git status --short; echo done` | `ls` says `No such file or directory` for both `private` and `.env`. `git status` lists nothing, except a PR summary file that Verify has edited. Then `done` | cli | ✅ auto: no `private` or `.env`, `git status` empty |
| 17 | Ctrl+C typed in a real terminal | Open PowerShell in the worktree folder and paste this line: `$env:MILES_DB_PATH="$env:TEMP\miles-issue26-human\miles.db"; $env:MILES_PRIVATE_DIR="$env:TEMP\miles-issue26-human\private"; $env:MILES_PORT="8791"; uv run miles serve`. Check that the `MILES database:` line ends in `miles-issue26-human\miles.db`. Wait for `Application startup complete.`, press Ctrl+C, then run `$LASTEXITCODE`. Close the window afterwards, so the settings are gone | The last lines from MILES include `Application shutdown complete.` and `Finished server process`. No `Traceback`. The prompt comes back, and `$LASTEXITCODE` shows `0` | human | 👤 human |

### Verification run
- Commit: fa34543 · Date: 2026-12-14 · Result: PASS
- ✅ 16 · ❌ 0 · 👤 1 (of which 0 were automatable rows that could not run)

## 8. Recommendation

**Ready to merge** after PR #80, once rows 1 to 16 have passed. No further changes suggested. After the merge, the owner does the first real start with the steps in §6.2.
