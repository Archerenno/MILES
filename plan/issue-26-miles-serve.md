# T7: `miles` console script with headless `miles serve` mode

Issue: #26 (epic #19, ML-01 Core platform). Depends on #24 (merged as PR #79).
Scope: `plan/epics/issue-2-core-platform/scope.md` §3.2, §3.7, §4, §6 hazards 4, 16, 21, 22.

## Problem statement

The MILES backend exists (`create_app(settings)` in `src/miles/api/`), but no command starts it. The only way to run it today is a throwaway script in `docs/TESTING_AND_EVALUATION.md` section 12, and a failed start prints a long traceback.

This task adds the `miles` console script and its headless mode, `uv run miles serve`: the HTTP server runs in the foreground on `127.0.0.1:<MILES_PORT>` until interrupted. Every way a start can fail gives one short message and a non-zero exit code. It also delivers the small server-building piece that T8 (#27, desktop mode) will run on a background thread, and that ML-14/ML-15 reuse.

This is the first command that opens whatever database `MILES_DB_PATH` points at. With no `MILES_DB_PATH` set, that is the owner's real database under `private/`.

## Requirements

### Functional

1. `pyproject.toml` declares a console script `miles` that calls `miles.cli:main`.
2. `miles serve` loads settings with `load_settings()`, builds the app with `create_app(settings)` and runs uvicorn in the foreground, bound to `127.0.0.1` on `settings.port`. It has no options.
3. Bare `miles` prints usage and exits with code 2. So does an unknown command. `miles --help` and `miles serve --help` print help and exit 0. T8 later changes bare `miles` to desktop mode.
4. A start that fails prints one message to stderr that begins `MILES could not start:` and exits with code 1, with no traceback. The cases:
   - **Bad setting.** `load_settings()` raises pydantic's `ValidationError` (for example `MILES_PORT=abc`, an empty `MILES_PORT=`, or a port outside 1 to 65535). The message names each setting by its environment name (`MILES_PORT`) and never shows the rejected value.
   - **Port not available.** The message names the port and suggests stopping the other program or changing `MILES_PORT`. The database is not opened or created in this case.
   - **Database can't be set up.** `migrate_to_head` raises `DatabaseSetupError`. The message is that error's own text, which names the path and ends with `Check MILES_DB_PATH.`
   - **Any other error while upgrading the database.** The message gives only the error's type name and says how to see the full error (`npm run alembic -- upgrade head`).
   - **uvicorn's own startup fails** after those checks passed. uvicorn has already logged why; MILES adds one line and exits 1.
5. `Settings.port` accepts only 1 to 65535.
6. Ctrl+C stops the server cleanly (uvicorn's normal shutdown, engine disposed, port released) and the command exits with code 0 and no traceback. On Windows, Ctrl+Break does the same.
7. Before it opens the database, `miles serve` prints the database path it is about to use. Before it starts serving, it prints the address.
8. A reusable piece in `miles.server` builds the configured uvicorn server and binds its socket, with no printing and no `sys.exit`, so T8 can run the same server on a thread.
9. Importing `miles.cli` or `miles.server` doesn't import `webview`, builds no settings or app, and opens no socket.

### Non-functional

- **Local only.** The server listens on `127.0.0.1` only. No host setting, no option to change it, no fallback to another port.
- **Privacy.** No message MILES writes itself shows a setting's rejected value, SQL parameters or a traceback. Tests and manual steps use temporary folders and synthetic data only. Nothing in the repo, the PR or the docs shows a real path or real data.
- **Safety of the real database.** No automated test and no manual step may run `miles serve` without `MILES_DB_PATH` pointing at a temporary file. A fresh worktree has no `.env`, so the default would be `<worktree>/private/miles.db`; in the main checkout it would be the owner's real database.
- **Robust startup.** Works with no `.env`, no `private/` folder and no `frontend/dist`. Starting twice changes nothing in the database.
- **Decoupling.** `miles.server` and `miles.cli` don't import pywebview. `miles.config`, `miles.db` and `miles.api` don't import them. The app factory is not changed.
- **Platform.** Works on Windows 11 and on Linux (CI). Socket options differ per platform (see "The socket").
- **Performance.** The extra database check adds one no-op migration run (a few tens of milliseconds, measured during planning).
- **Manual steps are fast (hard rule 7).** One command with no arguments starts the backend. Defaults need no `.env`. Each failure says what to change. There is no UI in this task, so there is no keyboard shortcut to register.
- **Dependencies.** No new dependency. `uv.lock` must not change (checked during planning: adding `[project.scripts]` leaves the lockfile identical).

## Proposed implementation

### Files to create

| File | Purpose |
|---|---|
| `src/miles/server.py` | The reusable piece: `HOST`, `PortUnavailableError`, `bind_socket`, `build_server`. |
| `src/miles/cli.py` | `main`, the `serve` command and all wording shown to the owner. |
| `tests/test_server.py` | Tests for the reusable piece, including a real short-lived server on a thread. |
| `tests/test_cli.py` | Tests for the command: usage, each failure, a real run in a subprocess, import guards. |

### Files to change

| File | Change |
|---|---|
| `pyproject.toml` | Add `[project.scripts]` with `miles = "miles.cli:main"`. Nothing else. |
| `src/miles/config.py` | `port: int = Field(default=8765, ge=1, le=65535)`. Keep its docstring. Nothing else. |
| `tests/conftest.py` | Add a `free_port` fixture (bind `127.0.0.1` port 0, read the port, close). |
| `tests/test_config.py` | Add tests that ports 0, -1, 65536 are rejected and 1 and 65535 are accepted. |
| `tests/test_api_imports.py` | In `test_health_works_without_webview_or_a_higher_layer`, add `miles.server` to the modules that must not be loaded. |
| `docs/TESTING_AND_EVALUATION.md`, `docs/TODO.md` | See "Documentation to update". |

Not changed: anything in `src/miles/api/` or `src/miles/db/`, `uv.lock`, `.env.example`, `README.md`, `.claude/`, `frontend/`.

### The reusable piece: `src/miles/server.py`

Within `miles`, it imports only `miles.api` and `miles.config`. It never prints and never exits.

```python
import socket

import uvicorn

from miles.config import Settings

HOST = "127.0.0.1"


class PortUnavailableError(RuntimeError):
    """The port can't be used. ``port`` holds the port number."""

    port: int


def bind_socket(port: int) -> socket.socket:
    """Bind and listen on ``HOST:port``. Raises ``PortUnavailableError``."""


def build_server(settings: Settings) -> uvicorn.Server:
    """Build the uvicorn server for the MILES app. Nothing is opened or started."""
```

- `build_server` returns `uvicorn.Server(uvicorn.Config(create_app(settings), host=HOST, port=settings.port))`. All other uvicorn options keep their defaults (logging, access log, `lifespan="auto"`).
- The caller runs it with `server.run(sockets=[sock])`, where `sock` comes from `bind_socket(settings.port)`, and closes `sock` afterwards in a `finally` (closing twice is harmless; uvicorn closes it only after a successful start).
- `bind_socket` turns any `OSError` from the socket option, `bind` or `listen` into `PortUnavailableError`, and closes the socket first. Windows reports a clash as error 10048 or 10013 depending on the other program's options, so don't match on one error number.

How T8 will use it (nothing is built for this here; these facts were tried during planning with uvicorn 0.55.0):

- Off the main thread, uvicorn installs no signal handlers (`Server.capture_signals` returns early). T8 stops the server by setting `server.should_exit = True` and joining the thread. The port is then free at once.
- If the app's startup fails, uvicorn calls `sys.exit(3)` inside `server.run`. On a thread that ends the thread silently and `server.started` stays `False`.
- Binding on the main thread before starting the thread gives T8 its "port in use" error before any window work.

### The socket

MILES binds the listening socket itself and hands it to uvicorn. The bind is the check, so there is no gap between "is the port free?" and "take the port".

- **Windows:** set `SO_EXCLUSIVEADDRUSE` and never `SO_REUSEADDR`. On Windows, `SO_REUSEADDR` lets two programs listen on the same port at once. `SO_EXCLUSIVEADDRUSE` also stops a later program from doing that to MILES.
- **Elsewhere:** set `SO_REUSEADDR`, as asyncio does by default, so a restart isn't blocked while old connections time out.
- Then `bind((HOST, port))` and `listen()`. Listening straight away matters on Linux: two sockets with `SO_REUSEADDR` can both bind while neither listens, so without it two copies of MILES could both pass the bind. uvicorn calls `listen` again later, which is fine.

Measured on the owner's Windows 11 machine during planning (second socket binds `127.0.0.1:<port>`):

| First socket | Second with `SO_EXCLUSIVEADDRUSE` | Second with no option | Second with `SO_REUSEADDR` |
|---|---|---|---|
| `127.0.0.1`, any option, listening or not | fails (10048) | fails (10048) | succeeds only if the first also set `SO_REUSEADDR`; otherwise fails (10013) |
| `0.0.0.0` or `[::]`, no option or `SO_REUSEADDR` | **succeeds** | **succeeds** | **succeeds** |
| `0.0.0.0` with `SO_EXCLUSIVEADDRUSE` | fails (10013) | fails (10013) | fails (10013) |

Known gap, not fixed here: on Windows, a program listening on all addresses (`0.0.0.0`) on the same port doesn't block MILES. MILES starts and takes the `127.0.0.1` traffic. A connect probe would catch it but adds about two seconds to every start on Windows, and it reintroduces a check-then-bind gap. Record it in `docs/TODO.md`.

Because the socket is passed in, uvicorn doesn't log its usual `Uvicorn running on http://...` line. MILES prints the address itself (requirement 7).

### The command: `src/miles/cli.py`

`main(argv: Sequence[str] | None = None) -> int`. The console script calls `sys.exit(main())`.

- Parsing: `argparse` with `prog="miles"`, a required subcommand, and one subcommand, `serve`, with a one-line help text. argparse gives the usage text, exit code 2 for bare `miles` or an unknown command, and exit code 0 for `--help`. These leave `main` as `SystemExit`; don't catch them.
- `main` runs the command inside one `try`: a `StartupError` (a small exception class in `miles.cli` whose message is written for the owner) prints `MILES could not start: <message>` to stderr and returns 1. `KeyboardInterrupt` returns 0 and prints nothing.

`serve` does these steps in this order. The order is part of the design.

1. **Settings.** `load_settings()`. On `ValidationError`, raise `StartupError`. Build the message from `error.errors()`: one line per error. For `port`: `MILES_PORT must be a whole number from 1 to 65535.` For any other field: `MILES_<FIELD NAME IN CAPITALS>: <pydantic's msg>`. Never include `input` or `str(error)`, which show the rejected value. End with where to fix it: `.env` or the environment.
2. **Socket.** `bind_socket(settings.port)`. On `PortUnavailableError`, raise `StartupError`: the port number, `127.0.0.1`, that another program (maybe another MILES) is using it or it isn't allowed, and that `MILES_PORT` changes it. This comes before the database so that a second copy of MILES never opens the database.
3. **Database.** Print `MILES database: <settings.db_path>` to stdout (flushed), then call `migrate_to_head(settings)`.
   - `DatabaseSetupError`: raise `StartupError(str(error))`.
   - Any other `Exception`: raise `StartupError` giving only `type(error).__name__` and the hint to run `npm run alembic -- upgrade head` with the same settings to see the full error. Don't include `str(error)`: a revision's own exception could carry data.
4. **Server.** `build_server(settings)`.
5. **Run.** Print `MILES is starting at http://127.0.0.1:<port> (press Ctrl+C to stop)` to stdout (flushed). On Windows, set `SIGBREAK` to `signal.default_int_handler` and restore the previous handler afterwards. Call `server.run(sockets=[sock])`.
   - `SystemExit` from uvicorn, or a normal return with `server.started` false: raise `StartupError` saying startup failed and the error is above.
   - A normal return after a start: return 0.
6. **Always** close the socket (`finally` covering steps 3 to 5).

Steps 1 to 4 should sit in one private function that returns what step 5 needs, so T8 can route desktop mode through the same checks and the same `main` error handling. Build nothing else for T8.

Why Ctrl+Break needs a line of code: after a clean shutdown, uvicorn re-raises the signal that stopped it with the handler that was there before. For Ctrl+C that is Python's handler, so `server.run` raises `KeyboardInterrupt` after the shutdown and `main` returns 0. For Ctrl+Break there is no Python handler, and Windows ends the process with exit code 3 (tried during planning). With `default_int_handler` set first, Ctrl+Break behaves like Ctrl+C. Ctrl+Break is also the only interrupt one Windows process can send another, so the subprocess test and the manual rows depend on it.

Why the database is upgraded in the command as well as in the app: `create_app` migrates when the app starts, inside uvicorn. An error there never reaches the command. uvicorn logs the whole traceback and exits with code 3. The app factory must not change in this task (#25 is changing it in parallel), so the command runs `migrate_to_head` first, where it can catch the error and choose the wording. The app's own run is then a no-op.

### Output and exit code for each case

| Case | Output | Exit code |
|---|---|---|
| `miles`, or an unknown command | argparse usage and error, on stderr | 2 |
| `miles --help`, `miles serve --help` | help, on stdout | 0 |
| Bad setting | `MILES could not start:` plus one line per setting, no value shown | 1 |
| Port not available | `MILES could not start:` naming the port. No `MILES database:` line, no database created | 1 |
| Database can't be set up | `MILES database: <path>`, then `MILES could not start:` plus the `DatabaseSetupError` text | 1 |
| Other error while upgrading | `MILES database: <path>`, then `MILES could not start:` plus the error's type name and the alembic hint | 1 |
| uvicorn startup fails after the checks | uvicorn's own log (may include a traceback), then `MILES could not start:` | 1 |
| Ctrl+C, or Ctrl+Break on Windows | uvicorn's shutdown lines, ending `Finished server process` | 0 |
| `SIGTERM` (Linux) | uvicorn's clean shutdown, then the process ends by the signal as uvicorn does by default | by signal |

### Tests to write

All tests rely on the suite's autouse isolation. In-process tests set `MILES_PORT` with `monkeypatch.setenv` to the `free_port` fixture's value. None uses port 8765.

`tests/test_server.py`

1. `build_server(settings)` returns a server whose config has host `127.0.0.1` and port `settings.port`, and creates no database file.
2. `bind_socket(free_port)` returns a socket bound to `("127.0.0.1", free_port)`.
3. With the port held by a plain listening socket made by the test, `bind_socket` raises `PortUnavailableError` whose `port` is that port.
4. With the port held by an earlier `bind_socket` call, a second call raises (two copies of MILES), on every platform.
5. Windows only (`skipif`): after `bind_socket`, a socket with `SO_REUSEADDR` can't bind the same address.
6. O2, server half: run `build_server` + `bind_socket` on a thread with `server.run(sockets=[sock])`; `GET /api/health` returns 200; set `server.should_exit = True`, join, then the port can be bound again. Always stop the server in a `finally`.

`tests/test_cli.py`

7. The `miles` console script is declared and loads `miles.cli.main` (`importlib.metadata.entry_points(group="console_scripts")`).
8. `main([])` and `main(["nope"])` raise `SystemExit` with code 2, and stderr contains `usage: miles`.
9. Port in use: with the port held by the test, `main(["serve"])` returns 1, stderr names the port, has no `Traceback`, and the database file was not created.
10. Bad settings, parametrised over `MILES_PORT` values `abc`, empty, `0`, `70000`: returns 1; stderr contains `MILES_PORT`; no `Traceback`, no `ValidationError`, and not the value `abc`/`70000`.
11. Database path is a folder: returns 1; stderr contains the `DatabaseSetupError` text and `Check MILES_DB_PATH`; no `Traceback`; the port is free afterwards.
12. Other upgrade error: with `miles.cli.migrate_to_head` patched to raise `ValueError("made-up-secret")`, returns 1; stderr contains `ValueError` and not `made-up-secret`; no `Traceback`; the port is free afterwards.
13. uvicorn startup failure: with `miles.cli.migrate_to_head` patched to do nothing and the database path a folder, the app's own startup fails; `main(["serve"])` returns 1 (not `SystemExit`), and the port is free afterwards.
14. A real run in a subprocess: start `[sys.executable, "-c", "import sys; from miles.cli import main; sys.exit(main(['serve']))"]` with `MILES_DB_PATH`, `MILES_PRIVATE_DIR` and `MILES_PORT` all set in its environment to temporary values. Wait for `GET /api/health` to return 200. Interrupt it: `SIGINT` on Linux; on Windows start it with `CREATE_NEW_PROCESS_GROUP` and send `CTRL_BREAK_EVENT`. Assert exit code 0, `Application shutdown complete` in its output, no `Traceback`, the database file exists and the port is free. Kill the process in a `finally` if it is still running.
15. Import guard, in a subprocess like `tests/test_api_imports.py`: with `sys.modules["webview"] = None` and `Settings.__init__`, `FastAPI.__init__` and `socket.socket.bind` replaced by functions that raise, `import miles.cli` and `import miles.server` succeed, and no `webview` or `miles.desktop` module is loaded.

`tests/test_config.py`: 16. the port range tests listed under "Files to change".

Test 14's subprocess is outside the autouse fixture, so it would read the repo root's `.env`. Setting all three variables in its environment makes that file irrelevant, because the environment wins. Copy `SYSTEMROOT` and `PATH` into the environment as `tests/test_config.py` does.

### Key decisions

- **MILES binds the socket and passes it to uvicorn.** One step is both the check and the bind, the error is caught where the wording lives, the database isn't opened when the port is taken, and T8 gets the error on the main thread.
- **Two modules.** `miles.server` holds the reusable piece and `miles.cli` the command. T8's `miles.desktop` imports the builder, and `miles.cli` will call `miles.desktop`; one module for both would make them import each other.
- **One exit code, 1, for every failed start.** argparse keeps 2 for usage errors. A clean stop is 0.
- **The port range lives in `Settings`.** One rule for every caller, and it arrives as the same `ValidationError` the command already handles.
- **No backup of the database.** Not asked for by the issue (hard rule 3). The command prints the path before it opens it, and the first start on the real database stays an owner step (see "`docs/TODO.md` items").

### Alternatives rejected

- **Let uvicorn bind, and catch its `sys.exit`.** uvicorn runs the app's startup (the migration) before it binds, logs the raw `OSError` and exits with the same code 3 as any other startup failure, so the command couldn't tell the cases apart or word them.
- **Check the port with a test connection, then let uvicorn bind.** Leaves a gap between the check and the bind, and a refused connection takes about two seconds on Windows.
- **`uvicorn.Config.bind_socket()`.** It sets `SO_REUSEADDR` on every platform, which on Windows lets two servers share the port.
- **Catch the error inside the app's startup.** Needs a change to the app factory, which #25 is editing.
- **Exit code 130 after Ctrl+C.** `uvicorn.run` exits 0 after a clean shutdown; follow it.
- **`--port` or `--host` options, `python -m miles`, a migrate command.** Not asked for (scope §5, hard rule 3).
- **Show the full traceback for an unexpected upgrade error.** An exception raised by a revision could include data. `npm run alembic -- upgrade head` shows it when the owner asks for it.

## Acceptance criteria

- [ ] `uv run miles serve` serves on `127.0.0.1:<MILES_PORT>`; the server's configuration has host `127.0.0.1` and the configured port (test 1), and it listens on no other address (manual row).
- [ ] With the port already bound by the test, the command exits non-zero, the message names the port, and no database is created (test 9).
- [ ] O2, server half: a server started by this code answers `GET /api/health` with 200 (tests 6 and 14).
- [ ] Importing `miles.cli` or `miles.server` doesn't import `webview` and opens nothing (test 15).
- [ ] Bare `miles` prints usage and exits with code 2 (test 8).
- [ ] A bad setting, an unusable database, any other upgrade error and a failed uvicorn startup each exit with code 1 and a `MILES could not start:` message with no traceback written by MILES (tests 10 to 13).
- [ ] No message shows a setting's rejected value or an unexpected error's text (tests 10 and 12).
- [ ] `Settings.port` rejects values outside 1 to 65535 (test 16).
- [ ] An interrupt stops the server cleanly with exit code 0, and the port and the database file are released (test 14, manual rows).
- [ ] After every failure the port is free again (tests 11 to 13).
- [ ] `src/miles/api/` and `src/miles/db/` are unchanged. `pyproject.toml` changes only by `[project.scripts]`. `uv.lock` is unchanged; if it changes at all, the change is minimal and the PR says so.
- [ ] No command other than `serve`, no option on it, no host setting, no new dependency.
- [ ] Tests written and passing; `npm run check` passes locally on Windows; CI green (`backend` and `frontend`).
- [ ] The manual rows below pass in Git Bash on Windows, each on a temporary database.
- [ ] Permanent documentation updated to reflect the change (list in "Documentation to update"), at the merge stage as the pipeline requires.
- [ ] The PR description says: MILES was started only on temporary databases; the first start on the real database is an owner step; whether `uv.lock` changed.

## Design notes

### Startup order

```
load settings ──▶ bind + listen 127.0.0.1:port ──▶ print database path ──▶ migrate_to_head
      │                    │                                                    │
      ▼                    ▼                                                    ▼
 bad setting         port not available                              database / other error
      └────────────────────┴──────────────── exit 1 ◀───────────────────────────┘

──▶ build_server ──▶ print address ──▶ server.run(sockets=[sock]) ──▶ Ctrl+C ──▶ exit 0
                                              │
                                              └─ startup fails inside uvicorn ──▶ exit 1
```

### Edge cases

- **Clients that connect before the app is ready.** The socket listens from step 2, so a request sent during the upgrade waits and is answered once uvicorn starts. If the start fails, the connection is dropped when the socket closes.
- **Empty `MILES_DB_PATH=`.** It resolves to the repo root folder. `migrate_to_head` already refuses it ("the path is a directory, not a file"), and the command now shows that as a short message. The settings validator is not changed here.
- **Empty `MILES_PRIVATE_DIR=`.** Not used by `miles serve`. Left to #59, as `docs/TODO.md` says.
- **Empty `MILES_PORT=`.** A `ValidationError`, handled as a bad setting.
- **Port below 1024 on Linux.** The bind fails with a permission error and gives the "port not available" message.
- **Second start right after a stop.** Works on both platforms (tried three times in a row on Windows with `SO_EXCLUSIVEADDRUSE`, each after serving a request).
- **Ctrl+C during the database upgrade.** `KeyboardInterrupt` leaves `main` through the `finally`, the socket closes, exit code 0. A half-run upgrade is rolled back by `migrate_to_head`'s single transaction.
- **A second Ctrl+C during shutdown.** uvicorn's default: it forces the exit.
- **`uv run miles serve` and Ctrl+Break.** `uv` itself is ended by Ctrl+Break and reports Windows' interrupt code, though MILES below it shuts down cleanly (tried during planning). So the subprocess test and the manual rows start Python or `.venv/Scripts/miles.exe` directly when they check the exit code. The `.exe` launcher passes the exit code through (tried with another console script).
- **MILES not run from a source checkout.** `find_repo_root` raises `RuntimeError`. It can't happen under `uv run` in this repo and is not handled.
- **In-process tests that reach `server.run` on the main thread** (test 13) make uvicorn set and restore signal handlers. That is harmless in pytest. The `SIGBREAK` handler must be restored for the same reason.
- **uvicorn changes the logging configuration** when a `Config` is built. It only touches the `uvicorn` loggers.

### `docs/TODO.md` items that name T7 (#26)

| Item | What this task does |
|---|---|
| Friendly errors for bad settings; no port range check (from PR #35) | Done: requirements 4 and 5. Remove the item. |
| Empty `MILES_DB_PATH=` or `MILES_PRIVATE_DIR=` points at the repo root (from PR #35, #62, #77) | The database half now gives a short message at `miles serve`. Reword the item: `MILES_PRIVATE_DIR` is still open for #59, and the validator still accepts both. |
| T7: friendly startup errors (from PR #79) | Done: requirement 4. Remove the item. |
| T7: add the backend's start command to "Local verification setup" and use it in section 12 (from PR #79) | Done: see "Documentation to update". Remove the item. |
| T7 is the first time MILES opens the owner's real database, with no backup (from PR #79) | Partly. The command prints the path before opening it, and nothing in this task starts MILES on the real database. A backup is not built (not asked for). Keep the item, reworded: the first real start is still to be done by the owner; copy `private/miles.db` first if it exists. |
| T12 (#31) migration docs; "Home checks the backend only when it opens" | Not for this task. Leave them. |

New items to add:

- **Windows: a program listening on all addresses on the same port isn't detected** (see "The socket").
- **A startup failure inside uvicorn still prints a traceback.** Only reachable if the command's own upgrade passed and the app's then failed. Fixing it needs a change in the app's startup.
- **T8 (#27) notes:** reuse `bind_socket` and `build_server`; run `server.run(sockets=[sock])` on the thread; stop with `server.should_exit = True`; a failed start raises `SystemExit(3)` inside the thread and leaves `server.started` false; route desktop mode through the same checks as `serve`.

### Manual verification

Run everything in Git Bash on Windows from the worktree root, after `npm run setup` (it runs `uv sync`, which creates `.venv/Scripts/miles.exe`). Every row uses a temporary database in `$TEMP/miles-issue26` and port 8791, except the browser row, which needs the default port 8765 because the UI dev server proxies to it.

**Never run `miles serve` without loading `env.sh` first.** Without `MILES_DB_PATH`, it creates or upgrades a database under `private/`.

Run this block once. It must end with `ready`.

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

echo ready
```

- **Every `cli` row starts by loading `env.sh`.** It goes to the worktree and points MILES at the temporary folder and port 8791.
- **`start`** runs `miles serve` in the background and prints `started` when it answers. Its output goes to `server.log`.
- **`stop`** interrupts it, then prints `port free`.
- **When finished**, run `. "$TEMP/miles-issue26/env.sh"; stop; rm -rf "$W"`.

The helper's way of stopping the server was tried during planning with a stand-in console script. If it doesn't work with the real command, fix the helper, not the row's expectation. `<temp>` below is the temporary folder's path. The version and revision are today's.

Run the rows in order.

| Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|
| Bare `miles` prints usage and starts nothing | `. "$TEMP/miles-issue26/env.sh"; uv run miles; echo "exit $?"; uv run miles serve --help; echo "exit $?"; ls "$W/data"; port` | A line starting `usage: miles` that mentions `serve`, an error line, `exit 2`. Then help text for `serve` and `exit 0`. `ls` says `No such file or directory`. `port free` | cli |
| The first start creates the folder and database, then serves | `. "$TEMP/miles-issue26/env.sh"; start; ls "$W/data"; cat "$W/server.log"` | `started`, then `miles.db`. The log contains `MILES database: <temp>\data\miles.db`, then `MILES is starting at http://127.0.0.1:8791 (press Ctrl+C to stop)`, then `Application startup complete.` | cli |
| Health answers on the configured port | `. "$TEMP/miles-issue26/env.sh"; curl -s -i http://127.0.0.1:8791/api/health` | `HTTP/1.1 200 OK` and the body `{"status":"ok","name":"MILES","version":"0.1.0","db_revision":"0ce10d6767db"}` | cli |
| It listens on `127.0.0.1` only | `. "$TEMP/miles-issue26/env.sh"; netstat -ano \| grep -E ":8791 .*LISTENING"` | Exactly one line, and its address is `127.0.0.1:8791`. No `0.0.0.0:8791` and no `[::]:8791` | cli |
| A second copy is refused and leaves the first running | `. "$TEMP/miles-issue26/env.sh"; uv run miles serve; echo "exit $?"; curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8791/api/health` | One message starting `MILES could not start:` that contains `8791` and `MILES_PORT`. No `Traceback`, no `MILES database:` line. `exit 1`, then `200` | cli |
| An interrupt shuts down cleanly and lets go of the port and the file | `. "$TEMP/miles-issue26/env.sh"; stop; sleep 1; tail -n 4 "$W/server.log"; mv "$W/data/miles.db" "$W/data/moved.db" && mv "$W/data/moved.db" "$W/data/miles.db" && echo released` | `port free`. The log lines include `Application shutdown complete.` and end with `miles serve exited with 0`. No `Traceback`. Then `released` | cli |
| Starting again at once works and changes nothing in the database | `. "$TEMP/miles-issue26/env.sh"; cp "$MILES_DB_PATH" "$W/copy.db"; start; cmp "$MILES_DB_PATH" "$W/copy.db" && echo identical; stop` | `started`, `identical`, `port free` | cli |
| Another program on the port is reported | `. "$TEMP/miles-issue26/env.sh"; export MILES_DB_PATH="$W/other/miles.db"; .venv/Scripts/python.exe -m http.server 8791 --bind 127.0.0.1 > /dev/null 2>&1 & sleep 3; uv run miles serve; echo "exit $?"; kill $!; sleep 1; port; ls "$W/other"` | The `MILES could not start:` message containing `8791`, `exit 1`, `port free`, and `ls` says `No such file or directory` (no database was created) | cli |
| A bad port setting gives a short message | `. "$TEMP/miles-issue26/env.sh"; for v in abc "" 0 70000; do MILES_PORT="$v" uv run miles serve; echo "exit $?"; done` | Four times: `MILES could not start:` and a line saying `MILES_PORT must be a whole number from 1 to 65535.`, then `exit 1`. No `Traceback`, no `ValidationError`, and the values `abc` and `70000` don't appear | cli |
| A database path that is a folder gives a short message | `. "$TEMP/miles-issue26/env.sh"; mkdir -p "$W/folder"; MILES_DB_PATH="$W/folder" uv run miles serve; echo "exit $?"; port; ls -A "$W/folder"; echo done` | `MILES database: <temp>\folder`, then `MILES could not start: Could not set up the MILES database at <temp>\folder: the path is a directory, not a file. Check MILES_DB_PATH.` No `Traceback`, no `Application startup`. `exit 1`, `port free`, then `done` with nothing listed before it | cli |
| A file that isn't a database gives a short message and is left alone | `. "$TEMP/miles-issue26/env.sh"; echo "made-up text, not a database, long enough to be read as one" > "$W/notes.txt"; MILES_DB_PATH="$W/notes.txt" uv run miles serve; echo "exit $?"; cat "$W/notes.txt"` | `MILES could not start:` naming `<temp>\notes.txt`, containing `file is not a database` and ending `Check MILES_DB_PATH.` No `Traceback`. `exit 1`. The last line is the made-up text | cli |
| Home shows the real backend, started by the real command | UI dev server running as in `Local verification setup`. `. "$TEMP/miles-issue26/env.sh"; export MILES_PORT=8765; start`. Open `/` (reload if already open). Afterwards: `. "$TEMP/miles-issue26/env.sh"; export MILES_PORT=8765; stop` | `started`. Under `Home`: `Connected` in green, then `Name` `MILES`, `Version` `0.1.0` and `Database revision` `0ce10d6767db`. Afterwards `port free` | browser |
| Ctrl+C in a real terminal | In a Git Bash window: `. "$TEMP/miles-issue26/env.sh"; .venv/Scripts/miles.exe serve`, wait for `Application startup complete.`, press Ctrl+C, then `echo "exit $?"` | Shutdown lines ending `Finished server process`, no `Traceback`, the prompt returns, `exit 0` | human |
| All automated checks pass on Windows, and the lockfile is unchanged | `. "$TEMP/miles-issue26/env.sh"; npm run check; echo "exit $?"; git diff --stat origin/main -- uv.lock; echo "lock done"` | Ruff prints `All checks passed!`, pytest and vitest report no failures, `exit 0`, then `lock done` with nothing before it | cli |
| No real data or repo file was touched | `. "$TEMP/miles-issue26/env.sh"; ls -d private .env; git status --short; echo done` | `ls` says `No such file or directory` for both. `git status` lists nothing, except a PR summary file that Verify has edited. Then `done` | cli |

### Documentation to update (drafted by the summary stage, committed at merge)

- `docs/TESTING_AND_EVALUATION.md`, "Local verification setup":
  - Keep `Start` as the UI dev server. Sections 3, 9 and 11 need the UI with no backend, or with the stub on port 8765.
  - Add the backend's start command as its own entry, for rows that ask for it: `MILES_DB_PATH="$TEMP/miles-verify/miles.db" MILES_PRIVATE_DIR="$TEMP/miles-verify/private" uv run miles serve` (Git Bash, worktree root), ready when `http://127.0.0.1:8765/api/health` returns 200, stopped with Ctrl+C.
  - Say that it must never be started without `MILES_DB_PATH`, because the default is the real database.
  - Rewrite the paragraph that says no command starts the backend until T7.
- `docs/TESTING_AND_EVALUATION.md`, section 12: replace the throwaway `serve.py` with the real command (the `run.py` helper above, which only starts and stops it). Update the intro, and the row "A database that can't be set up stops the app from starting": it now gives the short message and `exit 1`, not a traceback and `exit 3`.
- `docs/TESTING_AND_EVALUATION.md`: add section 13, "Manual `miles serve` Testing", from the table above, and add it to the contents list.
- `docs/TODO.md`: the changes in "`docs/TODO.md` items that name T7 (#26)".
- Module docstrings of `miles.server` and `miles.cli`: what each owns, and that `miles.server` never prints or exits.
- Not in this task: `README.md` run instructions and `docs/architecture.md` (T12, #31).

### Assumptions

- ASSUMED: The reusable piece lives in a new `src/miles/server.py` and the command in `src/miles/cli.py` (because T8's `miles.desktop` imports the builder and `miles.cli` will call `miles.desktop`; one module would make them import each other. The issue marks the module name as a suggestion).
- ASSUMED: MILES binds the socket itself and passes it to uvicorn (because it is the only way found to report a taken port with MILES's own wording, without a gap between check and bind, and before the database is opened).
- ASSUMED: On Windows the socket uses `SO_EXCLUSIVEADDRUSE` and never `SO_REUSEADDR`; elsewhere it uses `SO_REUSEADDR` (because of the measured Windows behaviour, and to match asyncio's default on Linux).
- ASSUMED: The Windows case of another program listening on all addresses is recorded in `docs/TODO.md`, not fixed (because the fix costs about two seconds per start or a second platform-specific probe, and the issue doesn't ask for it).
- ASSUMED: The command upgrades the database itself before starting uvicorn, and the app upgrades again as a no-op (because the app factory must not change here, and uvicorn hides the app's startup error from the command).
- ASSUMED: Exit codes are 2 for usage errors, 1 for every failed start and 0 after an interrupt (because the issue only says "non-zero", argparse already uses 2, and `uvicorn.run` exits 0 after Ctrl+C).
- ASSUMED: On Windows, Ctrl+Break is treated like Ctrl+C (because otherwise a clean shutdown ends with exit code 3, and it is the only interrupt a test or a helper script can send to another Windows process).
- ASSUMED: The port range check (1 to 65535) is added to `Settings` in `src/miles/config.py`, though the issue's key files don't list it (because `docs/TODO.md` assigns the missing check to T7, and one rule in `Settings` covers every caller). Port 0 is rejected (because it means "pick any port", which the issue forbids).
- ASSUMED: Messages about a bad setting never show the rejected value, and an unexpected upgrade error shows only its type name (because errors that reach the user must not print personal data, and a path or a revision's own error text could hold some).
- ASSUMED: Printing the database path at startup is acceptable (because it is the owner's own path on the owner's own terminal, `DatabaseSetupError` already prints it, and it lets the owner see which database is about to be upgraded).
- ASSUMED: No backup is made before the upgrade, and the first start on the real database is left to the owner (because the issue doesn't ask for a backup, and hard rule 3 forbids adding one).
- ASSUMED: `serve` takes no options, and there is no `python -m miles` (because the issue asks for neither).
- ASSUMED: "Local verification setup" keeps the UI dev server as its `Start` command and lists the backend command separately (because sections 3, 9 and 11 need the UI without the real backend).
- ASSUMED: The settings validator isn't changed for an empty `MILES_DB_PATH=` or `MILES_PRIVATE_DIR=` (because the database case already fails with a clear message that the command now shows, and `docs/TODO.md` gives the other to #59).
- ASSUMED: `SIGTERM` keeps uvicorn's default behaviour (because the issue only speaks of "until interrupted").

## Revision

Review round 1 found a failed start that requirement 4 didn't list:

- **`.env` can't be read.** `load_settings()` raises `UnicodeDecodeError` when the file isn't UTF-8 text (Windows PowerShell 5.1's `>` writes UTF-16), or `OSError` when it can't be opened. The message names `.env` and the fix, never shows the error's own text or any file content, and the exit code is 1. This happens before the port and the database.

## Open Questions

None block the work. For the owner to confirm at review:

1. Is exit code 0 after Ctrl+C right, or do you want a non-zero "interrupted" code?
2. Is printing the database path at every start fine, or should it stay out of the terminal?
3. The first start on your real database: do it yourself after the merge, with a copy of `private/miles.db` taken first if the file exists.
