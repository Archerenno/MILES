# Desktop mode: `miles` opens the MILES window (issue #27, epic #19 task T8)

## Problem statement

`uv run miles serve` runs MILES in a browser tab, but the product is meant to open as a desktop window with one command (scope §3.7, observation O1). Bare `miles` still prints a usage error. This task makes bare `miles` start the same HTTP server on a background thread, wait until it answers, and open a pywebview window titled "MILES" on it. Closing the window stops the server and ends the process.

It is also the first time pywebview, pythonnet and WebView2 are used on Python 3.15 (scope hazards 18 and 29). That risk was tested during planning and is closed: see "Design notes: what the planning probe proved".

## Requirements

### Functional

1. `miles` with no command runs desktop mode. `miles serve`, `miles --help`, `miles serve --help` and an unknown command (exit code 2) behave as today.
2. Desktop mode uses `_prepared_server()` from `src/miles/cli.py`, so the settings, port and database checks, their order (settings, port, database), the `MILES database:` line and every `MILES could not start:` message are the same as for `miles serve`.
3. The server runs on a background thread in the same process: `server.run(sockets=[sock])`, inside the `with _prepared_server()` block. No child process, no pywebview built-in server, no `file://` page.
4. Before any window opens, the launcher waits until the server is ready: `server.started` is true **and** `GET http://127.0.0.1:<port>/api/health` answers 200. It stops waiting at once if the server thread ends, and gives up after `READY_TIMEOUT` (15 seconds).
5. When ready, it opens one pywebview window with the title exactly `MILES` at `http://127.0.0.1:<port>/`, and blocks on the main thread until the window is closed.
6. When the window call returns, for any reason, the launcher sets `server.should_exit = True` and joins the thread before the `with` block ends. The command then exits with 0 and the port is free at once.
7. Failures exit with 1, print one `MILES could not start: ...` message on stderr and never open a window:
   - the port is in use (existing message, from `_prepared_server`);
   - the server thread ended before it was ready: `the server failed during startup. The error is above.` (the wording `miles serve` uses);
   - the server was not ready in time: `the server was not ready after 15 seconds. Run "uv run miles serve" to see whether it starts without the window.`;
   - the WebView2 data folder holds something MILES didn't put there (requirement 10).
8. A window that fails to open (pywebview or pythonnet can't load, no GUI backend) stops the server, exits with 1 and prints `MILES could not start: the window could not be opened (<error type>). MILES still works in a browser: run "uv run miles serve".` Only the error's type is shown, never its text (existing convention).
9. Window settings, all constants in `miles.desktop`:
   - title `MILES`;
   - `background_color` `#1a1b1d`, the value of `--color-bg`, so the window is dark before the page paints;
   - size 1280 x 800, minimum size 800 x 600 (unscaled pixels; pywebview applies the display scaling);
   - `text_select=True`, so text can be selected and copied as in a browser tab;
   - everything else at pywebview's defaults: resizable, with the normal Windows frame, not maximised, position chosen by Windows.
10. Safest pywebview settings that still work:
    - no `js_api`: the page gets no Python functions;
    - `debug=False`: no dev tools, no browser context menu, no browser shortcut keys;
    - `webview.settings["ALLOW_DOWNLOADS"] = False`;
    - `webview.settings["ALLOW_FILE_URLS"] = False` (MILES loads only `http://127.0.0.1`);
    - `webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True`: a link that asks for a new window opens in the default browser and never replaces MILES in its window;
    - `private_mode=True` and `storage_path=<MILES_PRIVATE_DIR>/webview`. WebView2 writes its user-data folder there, and pywebview deletes that folder when the window closes. Because it is deleted, the launcher refuses to start if the folder already exists and is not a leftover of WebView2: it must be a directory that is empty or holds an `EBWebView` entry. Otherwise it raises the failure in requirement 7 with the message `the folder <path> is not MILES's own. MILES keeps the window's temporary data there and deletes the folder on exit. Move or delete it, then start MILES again.` This check runs before the server thread starts.
11. `webview` is imported only inside the function that opens the window. `miles.cli` imports `miles.desktop` only inside the function that runs desktop mode. `miles.desktop` never imports `miles.cli`.
12. Desktop mode prints one extra line on stdout after the `MILES database:` line: `MILES is opening its window at http://127.0.0.1:<port> (close the window to stop)`.

### Non-functional

- **Privacy (hard rule 1).** The WebView2 folder is under the private folder, never in a public place, and never survives a normal exit. No message shows an unexpected error's text. Tests and manual rows use temporary folders and made-up data only.
- **Decoupling (scope §4, hazard 4).** `miles.config`, `miles.db`, `miles.api` and `miles.server` never import `miles.desktop` or `webview`. Importing any `miles` module works with `webview` missing.
- **CI is headless Linux (hazards 3, 19).** No test opens a real window. No top-level `import webview` anywhere.
- **No dependency change.** `pyproject.toml` and `uv.lock` are not touched.
- **Performance.** In the probe, a window showed its page about 1 to 3 seconds after the process started. No target beyond scope §4's "a few seconds".
- **Manual steps are fast (hard rule 7).** One command, no arguments, no prompts. Closing the window is the only step to stop it. Nothing is added to the keyboard: the page's own keyboard handling works as in a browser tab, and Alt+F4 closes the window as in any Windows program.
- **Accessibility.** Unchanged: the window shows the same page as the browser tab.
- **Build only what is stated (hard rule 3).** No tray icon, hotkeys, frameless or custom window chrome, saved window position or size, start-on-login, packaging, new setting, or message box.

## Proposed implementation

### New file `src/miles/desktop.py`

Thin, with no printing and no exit calls (the same rule as `miles.server`). Suggested shape:

```python
TITLE = "MILES"
BACKGROUND = "#1a1b1d"  # the value of --color-bg; a test keeps them in step
SIZE = (1280, 800)
MIN_SIZE = (800, 600)
STORAGE_DIR_NAME = "webview"
READY_TIMEOUT = 15.0
STOP_TIMEOUT = 15.0


class ServerNotReadyError(RuntimeError):
    """The server thread ended (``timed_out`` false) or was too slow (true)."""


class StorageDirError(RuntimeError):
    """``storage_dir`` exists and isn't a leftover of WebView2."""


class WindowError(RuntimeError):
    """The window could not be opened. ``kind`` is the error's type name."""


def run(server: uvicorn.Server, sock: socket.socket, storage_dir: Path) -> None:
    """Serve on a thread, open the window, and stop the server when it closes."""


def open_window(url: str, storage_dir: Path) -> None:
    """Open the MILES window and block until it is closed. Main thread only."""
```

`run` does, in this order:

1. Check `storage_dir` (requirement 10). Raise `StorageDirError` before anything starts.
2. Start `threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)`. Daemon, so that a server that refuses to stop can never keep the process alive.
3. In a `try`: wait for readiness, then call `open_window(url, storage_dir)`. Look `open_window` up as a module global at call time, so tests replace it with `monkeypatch.setattr(desktop, "open_window", stub)`. Wrap any `Exception` from it in `WindowError`.
4. In the `finally`: `server.should_exit = True`, then `thread.join(STOP_TIMEOUT)`.

Waiting for readiness: poll every 20 ms while `not server.started and thread.is_alive()`, as `tests/test_server.py` does. If the thread is dead and the server never started, raise `ServerNotReadyError` with `timed_out=False`. Once `server.started` is true, request `/api/health` with the standard library (`urllib.request`, an opener built with `ProxyHandler({})` so no proxy setting is used, a 2 second timeout per try) until it answers 200. Past the deadline at any point, raise with `timed_out=True`. `time.monotonic()` for the deadline. No new dependency: `httpx` is a dev dependency only.

`open_window` is the only place that imports `webview`:

```python
def open_window(url: str, storage_dir: Path) -> None:
    import webview

    webview.settings["ALLOW_DOWNLOADS"] = False
    webview.settings["ALLOW_FILE_URLS"] = False
    webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
    webview.create_window(
        TITLE,
        url,
        width=SIZE[0],
        height=SIZE[1],
        min_size=MIN_SIZE,
        background_color=BACKGROUND,
        text_select=True,
    )
    webview.start(private_mode=True, storage_path=str(storage_dir))
```

### Changes to `src/miles/cli.py`

- `_build_parser()`: the sub-command is no longer required. Give the parser a description that says bare `miles` opens the MILES window and `miles serve` runs without one.
- `main()`: `command is None` runs `_desktop()`, `serve` runs `_serve()`. The existing `except StartupError` and `except KeyboardInterrupt` stay around both.
- `_prepared_server()` also yields the settings (a third item), because desktop mode needs `settings.private_dir`. `_serve()` ignores it.
- New `_desktop()`: imports `miles.desktop` inside the function, enters `_prepared_server()`, prints the line from requirement 12, calls `desktop.run(server, sock, settings.private_dir / desktop.STORAGE_DIR_NAME)` and turns `ServerNotReadyError`, `StorageDirError` and `WindowError` into `StartupError` with the wording in requirements 7, 8 and 10. All wording stays in `cli.py`, as its docstring says.
- Update the module docstring: it describes only `miles serve` today.
- `_ctrl_break_as_ctrl_c()` is not used in desktop mode (see assumptions).

### Tests

New `tests/test_desktop.py`. Every server runs on `tmp_path` settings and the `free_port` fixture. No test imports the real `webview`.

- Launcher with the window stubbed, using a real server from `build_server` and `bind_socket`: the stub is called once, on the main thread, with the URL `http://127.0.0.1:<port>/` and the storage folder; inside the stub, `GET /api/health` answers 200 (so readiness was really waited for); after `run` returns the thread is dead and `bind_socket(port)` succeeds.
- The stub raising an error gives `WindowError` with the type name and not the text, and the server is stopped and the port free.
- A server whose startup fails (`MILES_DB_PATH` pointing at a folder, as `test_a_startup_failure_inside_uvicorn_is_reported` does): `ServerNotReadyError`, not timed out, the stub never called, the port free.
- Readiness timeout: a small fake server object with `started = False`, a `run` that blocks until `should_exit` is set, and `READY_TIMEOUT` patched to a fraction of a second. `ServerNotReadyError`, timed out, the stub never called, the thread ended.
- Health never 200 though the server started (patch the health check or use an app whose health answers 503): timed out, stub never called.
- Storage folder check: missing, empty, and holding `EBWebView` are accepted; a file at that path, and a folder holding some other file, raise `StorageDirError` before any thread starts, and the other file is still there.
- `open_window` with a fake `webview` module put in `sys.modules` by `monkeypatch.setitem`: asserts the exact `create_window` arguments (title `MILES`, the URL, size, minimum size, background, `text_select`), that `js_api`, `frameless`, `on_top`, `fullscreen` and `debug` are not passed, the three `settings` values, and `start(private_mode=True, storage_path=...)`.
- `desktop.BACKGROUND` equals the `--color-bg` value read from `frontend/src/styles.css` (the same file `tests/test_api_ui.py` reads).
- `desktop.TITLE == "MILES"`.

Changes to `tests/test_cli.py`:

- `test_no_command_or_an_unknown_one_is_a_usage_error`: only `["nope"]` is a usage error now.
- Bare `main([])` with `desktop.open_window` stubbed: returns 0, stdout has the `MILES database:` line then the `MILES is opening its window at http://127.0.0.1:<port> ` line, the stub was called, the port is free, the database file exists.
- Port in use with bare `main([])`: returns 1, stderr starts with `MILES could not start: port <port> `, the stub was never called, the database file doesn't exist.
- Readiness timeout through `main([])` (patch `cli.build_server` to return the fake server and `desktop.READY_TIMEOUT`): returns 1, the message from requirement 7, stub never called, port free.
- Window error through `main([])`: returns 1, the message from requirement 8 with the type name, and the stub's made-up error text is not in the output.
- A storage folder that isn't MILES's own through `main([])`: returns 1, the message from requirement 10, stub never called.
- The stub raising `KeyboardInterrupt`: `main([])` returns 0 and the port is free.
- `test_importing_opens_nothing_and_needs_no_webview`: keep the assertion that importing `miles.cli` loads neither `miles.desktop` nor `webview`. Then, in the same child process, import `miles.desktop` and assert no `webview` module is loaded.
- Add `--help` output mentions both the window and `serve`.

Import guards:

- New test (in `tests/test_no_toplevel_webview.py`): in a child process with `sys.modules["webview"] = None`, import every module that `pkgutil.walk_packages` finds under `miles`, except `miles.migrations.env`, `miles.migrations.versions.*` and any module named `__main__` (they run code when imported and only work inside their own command). It must succeed with no `webview` module loaded. This is the issue's "importing any `miles` module doesn't import `webview`", and it catches what the existing AST test can't see: an import inside a module-level `if` or `try`, and `importlib.import_module("webview")`. The AST test stays as it is for `tests/` and for the excluded modules. No guarded import is used by this task, so the AST test itself isn't widened; the TODO item is rewritten to say what is left (see Docs).
- New test: no file under `src/miles/config.py`, `src/miles/db/`, `src/miles/api/` or `src/miles/server.py` imports `miles.desktop` or `miles.cli`, using `imported_names` from `tests/conftest.py`. `tests/test_api_imports.py` already covers `miles.api`; extend the idea to the others in `tests/test_desktop.py`.
- New test: `miles.desktop` doesn't import `miles.cli` (`imported_names` on `src/miles/desktop.py`).

### Docs

- `README.md`, "Backend conventions" only (the "Local setup" section is T12, #31):
  - "Starting MILES": add desktop mode. Bare `uv run miles` opens the window, uses the same checks, exits 0 when the window closes; **it creates or upgrades the configured database with no backup, exactly like `miles serve`**; the WebView2 folder is `<MILES_PRIVATE_DIR>/webview` and is deleted on exit, so nothing may be kept there; the window has no reload key, so a new `npm run build` needs MILES restarted; Ctrl+C in the terminal closes the window; `miles.desktop` never prints or exits and takes the server and socket as arguments.
  - "Import pywebview lazily": name `miles.desktop.open_window` as the one place that imports it, and describe the new runtime guard and what the AST guard still covers.
- `docs/design.md`: a short "Desktop window" section: title, background equal to `--color-bg`, size and minimum size, and that the frame and icon are Windows' own.
- `docs/TESTING_AND_EVALUATION.md`:
  - Add section 15, "Manual Desktop Window Testing", from "Verification" below, and its Contents entry.
  - Section 14's first row (`Bare miles shows how to use it and starts nothing`) is no longer true and would now open a window. Replace its command with `uv run miles nope; echo "exit $?"; uv run miles serve --help; ...` and adjust the expected text.
  - Repeat the safety warning: never start `miles` without `MILES_DB_PATH` and `MILES_PRIVATE_DIR` set to a temporary folder.
- `docs/TODO.md`:
  - Remove "T8 (#27): reuse the server code from `miles serve`" and "T8 (#27): check the served UI in the desktop window" (done here).
  - Rewrite "Widen the pywebview import guard before T8" to what remains: the AST test still sees only direct module-level statements in `tests/` and in the modules the runtime guard skips.
  - Extend "Owner: do the first real start of MILES by hand" with one line: bare `uv run miles` upgrades the real database in the same way.
  - Add the follow-ups listed under "Open questions" that the owner doesn't settle in review, and the limits listed under "Design notes: known limits".
  - Add "T12 (#31) docs: cover desktop mode".

### Alternatives considered and rejected

- **`import webview` at module level inside `try`/`if`.** Would need the AST guard widened and gains nothing. A function-level import is simpler and is what the issue asks for.
- **Readiness from `server.started` only** (the TODO's suggestion). Cheaper, but the issue and scope §3.7 say the launcher waits until `/api/health` answers, and the health check also proves the database is at a revision. Both are used: `started` first (it also lets a dead thread be noticed at once), then one health request.
- **WebView2 data in pywebview's default place.** With private mode and no path, pywebview uses a random folder in the user's temp folder and deletes it on exit. A crash would leave cached MILES pages in a shared temp folder under a new name each time. A fixed folder under the private folder keeps personal data in one place, and a leftover is reused and removed at the next normal exit.
- **Private mode off, to keep cookies and local storage.** MILES stores nothing in the browser today. Turning it on later is a one-line change for the epic that needs it.
- **A message box for failures.** Would reach an owner who starts MILES from a shortcut, but it is a feature nobody asked for and needs Windows-only code. See assumptions.
- **Handling Ctrl+Break like `miles serve` does.** `signal.default_int_handler` would raise inside pywebview's own wait loop while its window thread is still running. pywebview already handles Ctrl+C by itself.
- **Another GUI library.** Not needed: pywebview works (see below).

## Acceptance criteria

- [ ] `uv run miles` (with temporary `MILES_DB_PATH` and `MILES_PRIVATE_DIR`) opens a window titled exactly `MILES` showing the served UI, on the owner's Windows 11 PC. The PR states whether this was done and how.
- [ ] Closing the window ends the command with exit code 0, the port is free, the database file is released and `<private dir>/webview` is gone.
- [ ] pytest, window stubbed: the launcher starts the server, waits for readiness, calls the window function with title `MILES` and the local URL, and afterwards the server is stopped and the port is free.
- [ ] pytest: readiness timeout, a server that fails to start, and a port in use each exit with 1, print a clear message and never call the window function.
- [ ] pytest: a window error exits with 1 with the error's type and not its text, and the server is stopped.
- [ ] pytest: a storage folder that isn't MILES's own stops the start and is left untouched.
- [ ] pytest: the window arguments and pywebview settings are exactly those in requirements 9 and 10, and the background equals `--color-bg`.
- [ ] pytest: importing any `miles` module (with the stated exceptions) doesn't import `webview`; `miles.config`, `miles.db`, `miles.api` and `miles.server` don't import `miles.desktop`; `miles.desktop` doesn't import `miles.cli`; importing `miles.cli` doesn't load `miles.desktop`.
- [ ] `miles serve`, `--help` and an unknown command behave as before; the existing tests pass with only the one stated change.
- [ ] `pyproject.toml` and `uv.lock` are unchanged.
- [ ] Tests written and passing: `npm run check` is green on Windows.
- [ ] CI green (headless Linux; no test opens a window).
- [ ] Permanent documentation updated: `README.md` "Backend conventions", `docs/design.md`, `docs/TESTING_AND_EVALUATION.md` (new section 15 and section 14's first row), `docs/TODO.md`.
- [ ] No personal data, real paths or user names in code, tests, docs or the PR.

## Design notes

### What the planning probe proved

Run on the owner's Windows 11 PC on 2026-12-14, in a scratch folder outside the repo, with a virtual environment built from `uv.lock` (`uv export --locked`): Python 3.15, pywebview 6.2.1, pythonnet 3.2.1, clr-loader 0.3.1, uvicorn 0.55.0. It used a made-up page from a tiny app, never MILES's database.

- `import webview` and pythonnet load on Python 3.15. The renderer is `edgechromium` (WebView2).
- A uvicorn server on a background thread plus a pywebview window on the main thread works. The page loaded 1 to 3 seconds after the process started.
- The window title stays the one given to `create_window`, also when the page has another `<title>` (so the "UI not built" page doesn't change it).
- `window.destroy()` from code, a `WM_CLOSE` message from another process, and SIGINT each made `webview.start()` return. Then `should_exit` plus `join` stopped the server, the port could be bound again at once, the exit code was 0, and no thread or WebView2 process was left.
- `background_color="#1a1b1d"` gives a dark window; a screenshot showed no white area in the page.
- 1280 x 800 on this display (200% scaling, 1536 x 912 unscaled working area) fits with room around it. `min_size=(800, 600)` is enforced: asking Windows for 300 x 300 gave 800 x 600.
- With `private_mode=True` and `storage_path=<folder>`, WebView2 created `<folder>/EBWebView` and pywebview deleted `<folder>` on exit, in all three ways of closing.
- `ALLOW_FILE_URLS=False` and `ALLOW_DOWNLOADS=False` don't stop an `http://127.0.0.1` page from loading.
- PowerShell can find the window by its exact title, save a picture of only that window with `PrintWindow` (flag 2, which captures WebView2 content), and close it with `WM_CLOSE`. The helper in "Verification" is the tested script.

So hazard 18 is closed for this machine. Hazard 29 (the owner looks at the real window) stays as `human` rows.

### pywebview behaviour the design relies on (read from the 6.2.1 source)

- `webview.start()` must run on the main thread and blocks until the last window closes.
- pywebview installs its own SIGINT handler and checks it twice a second, so Ctrl+C closes the window and `start()` returns normally. It doesn't restore the previous handler; MILES exits right after, so nothing depends on it.
- With `debug=False`, WebView2 has dev tools, the default context menu and browser accelerator keys (F5, Ctrl+R, Ctrl+P and so on) switched off.
- pywebview always injects its own `window.pywebview` object into the page. With no `js_api` it offers no Python functions.
- `OPEN_EXTERNAL_LINKS_IN_BROWSER` applies only to links that ask for a new window. A plain link to another site would load in the MILES window. MILES has no such links.
- If the WebView2 runtime is missing, pywebview silently falls back to the old Internet Explorer engine. Windows 11 always has WebView2.
- A failed WebView2 start is only logged by pywebview; the window stays empty and `start()` keeps blocking.

### Flow

```
main([])                       main thread
 └─ _prepared_server()         settings → bind port → upgrade database
     └─ desktop.run()
         ├─ check storage folder
         ├─ thread: server.run(sockets=[sock])      background thread
         ├─ wait: server.started, then GET /api/health == 200
         ├─ open_window(url, storage_dir)           blocks until closed
         └─ finally: should_exit = True, join
 └─ socket closed, exit code 0
```

### Edge cases

- **Ctrl+C while waiting for readiness:** `KeyboardInterrupt` passes through the `finally`, the server stops, `main` returns 0.
- **Ctrl+C with the window open:** pywebview closes the window; exit code 0.
- **The server thread doesn't stop within `STOP_TIMEOUT`:** the thread is a daemon, so the process still ends and Windows frees the port. `run` returns normally; this isn't reported.
- **`frontend/dist` missing:** the window shows the "UI not built" page, which is acceptable (issue). Its own background is the same colour.
- **Second copy of MILES:** fails on the port before the storage folder or the database is touched, so the first copy's WebView2 folder is safe.
- **`MILES_PORT` changed between runs:** nothing is cached, because of private mode.

### Known limits (record in `docs/TODO.md`)

- The process ends at once on Ctrl+Break or when it is killed, without stopping the server cleanly. The port is freed by Windows and SQLite is safe, but `<private dir>/webview` is left behind until the next normal exit.
- An empty `MILES_PRIVATE_DIR=` already points at the repo root (existing TODO item). The WebView2 folder would then be `<repo>/webview` while MILES runs, which isn't gitignored. It is deleted on exit.
- No reload key in the window; a rebuilt UI needs a restart.
- A WebView2 start failure can't be detected and shows an empty dark window.
- If the server thread dies while the window is open, the window stays open on a dead backend and Home shows its error state after a reload of the app.
- The health request during startup appears in uvicorn's log as one `GET /api/health` line.

## Verification

Planned for `docs/TESTING_AND_EVALUATION.md` section 15 and the PR summary. Claude in Chrome can't see a pywebview window, so every row is `cli` or `human`. Each `cli` row that starts MILES opens a real window on the owner's desktop for a few seconds; close it in the same row and don't leave one open.

**Never start `miles` without `MILES_DB_PATH` and `MILES_PRIVATE_DIR` set to a temporary folder in the same shell.** Without them it creates or upgrades the checkout's own database, which is the owner's real one in the main checkout. Every row below loads `env.sh` first, which sets both. Never open the real `private/` folder.

Run everything in Git Bash on Windows from the feature worktree root, after `npm run setup`. The rows use `$TEMP/miles-issue27` and port 8792. Run this block once; it must end with `ready`.

```bash
W="$(cygpath -m "$TEMP")/miles-issue27"
rm -rf "$W" && mkdir -p "$W"

cat > "$W/env.sh" <<EOF
cd "$(cygpath -m "$PWD")"
W="$W"
unset VIRTUAL_ENV
export MILES_DB_PATH="\$W/data/miles.db"
export MILES_PRIVATE_DIR="\$W/private"
export MILES_PORT=8792
EOF

cat >> "$W/env.sh" <<'EOF'
port() { netstat -ano | grep -E "127\.0\.0\.1:$MILES_PORT .*LISTENING" || echo "port free"; }
win() { powershell -NoProfile -ExecutionPolicy Bypass -File "$(cygpath -w "$W/win.ps1")" "$@"; }
# Starts the real "miles" in the background and waits for its window.
open() {
  [ "$(port)" = "port free" ] || { echo "port $MILES_PORT is in use"; return 1; }
  rm -f "$W/exit.txt"
  ( .venv/Scripts/miles.exe > "$W/miles.log" 2>&1; echo "exit $?" > "$W/exit.txt" ) &
  for _ in $(seq 60); do
    [ -e "$W/exit.txt" ] && { echo "ended early"; cat "$W/miles.log" "$W/exit.txt"; return 1; }
    win find > /dev/null 2>&1 && { win find; return; }
    sleep 0.5
  done
  echo "no window"; cat "$W/miles.log"; return 1
}
# Closes the window the way a click on the X does, then prints how MILES ended.
shut() {
  win close
  for _ in $(seq 40); do [ -e "$W/exit.txt" ] && break; sleep 0.5; done
  cat "$W/exit.txt"; port
}
EOF

cat > "$W/win.ps1" <<'EOF'
# Finds the visible top-level window whose title is exactly $Title, then:
#   find   prints its process and its size in unscaled pixels
#   shot   saves a picture of that window only
#   shrink asks for a 300x300 window, then prints the size Windows allowed
#   close  sends the message a click on the X sends
param([string]$Action, [string]$Out = "", [string]$Title = "MILES")
Add-Type -ReferencedAssemblies System.Drawing @"
using System;
using System.Drawing;
using System.Runtime.InteropServices;
using System.Text;
public static class MilesWin {
    public delegate bool EnumProc(IntPtr h, IntPtr l);
    [DllImport("user32.dll")] static extern bool EnumWindows(EnumProc cb, IntPtr l);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
    [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr h, out RECT r);
    [DllImport("user32.dll")] static extern bool PrintWindow(IntPtr h, IntPtr dc, uint flags);
    [DllImport("user32.dll")] static extern bool PostMessage(IntPtr h, uint msg, IntPtr w, IntPtr l);
    [DllImport("user32.dll")] static extern bool SetWindowPos(IntPtr h, IntPtr after, int x, int y, int cx, int cy, uint flags);
    [DllImport("user32.dll")] static extern uint GetDpiForWindow(IntPtr h);
    [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
    [StructLayout(LayoutKind.Sequential)] public struct RECT { public int L, T, R, B; }
    public static IntPtr Find(string title, out uint pid) {
        IntPtr found = IntPtr.Zero; uint foundPid = 0;
        EnumWindows((h, l) => {
            var text = new StringBuilder(256); GetWindowText(h, text, 256);
            if (!IsWindowVisible(h) || text.ToString() != title) return true;
            found = h; GetWindowThreadProcessId(h, out foundPid); return false;
        }, IntPtr.Zero);
        pid = foundPid; return found;
    }
    public static string Size(IntPtr h) {
        RECT r; GetWindowRect(h, out r); double scale = GetDpiForWindow(h) / 96.0;
        return Math.Round((r.R - r.L) / scale) + "x" + Math.Round((r.B - r.T) / scale);
    }
    public static void Shot(IntPtr h, string path) {
        RECT r; GetWindowRect(h, out r);
        using (var picture = new Bitmap(r.R - r.L, r.B - r.T)) {
            using (var g = Graphics.FromImage(picture)) { IntPtr dc = g.GetHdc(); PrintWindow(h, dc, 2); g.ReleaseHdc(dc); }
            picture.Save(path, System.Drawing.Imaging.ImageFormat.Png);
        }
    }
    public static void Shrink(IntPtr h) { SetWindowPos(h, IntPtr.Zero, 0, 0, 300, 300, 0x0002 | 0x0004 | 0x0010); }
    public static void Close(IntPtr h) { PostMessage(h, 0x0010, IntPtr.Zero, IntPtr.Zero); }
}
"@
[MilesWin]::SetProcessDPIAware() | Out-Null
$id = 0
$h = [MilesWin]::Find($Title, [ref]$id)
if ($h -eq [IntPtr]::Zero) { "no window titled $Title"; exit 1 }
$name = (Get-Process -Id $id).ProcessName
switch ($Action) {
    "find"   { "window $Title, process $name, size $([MilesWin]::Size($h))" }
    "shot"   { [MilesWin]::Shot($h, $Out); "saved $Out" }
    "shrink" { [MilesWin]::Shrink($h); Start-Sleep -Milliseconds 500; "size $([MilesWin]::Size($h))" }
    "close"  { [MilesWin]::Close($h); "close sent to $name" }
}
EOF

echo ready
```

- **Before the first row**, run `. "$TEMP/miles-issue27/env.sh"; win find`. It must print `no window titled MILES`. If it finds one, another MILES is open: stop and report it, and don't close it.
- **`open`** starts `.venv/Scripts/miles.exe` directly, so the exit code is MILES's own, and prints the `window MILES, ...` line once the window exists. **`shut`** closes it and prints `exit <code>` and `port free`.
- **`win shot <file>`** saves a PNG of the window only. Look at the picture to judge the row.
- The helper matches the title exactly, so a browser tab named "MILES" (whose window title has the browser's name after it) is never touched.
- **When finished**, run `. "$TEMP/miles-issue27/env.sh"; win find; port; rm -rf "$W"`. It must print `no window titled MILES` and `port free`.

Run the rows in order. The first runs before the UI is built; if `frontend/dist` already exists, move it aside for that row and back afterwards.

| Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|
| Without a built UI, the window shows the "UI not built" page and keeps the title | `. "$TEMP/miles-issue27/env.sh"; ls frontend/dist; open; win shot "$(cygpath -w "$W/notbuilt.png")"; shut` | `ls` says `No such file or directory`. `window MILES, process python, size 1280x800` (the process may show as `miles`). The picture shows a dark window with the title `MILES` in its title bar and the text `The UI isn't built yet`. Then `close sent to python`, `exit 0`, `port free` | cli |
| Bare `miles` opens a window titled MILES with the built UI, backed by the API | `. "$TEMP/miles-issue27/env.sh"; npm run build; open; sleep 2; win shot "$(cygpath -w "$W/home.png")"; curl -s http://127.0.0.1:8792/api/health; echo; cat "$W/miles.log"` | `window MILES, process python, size 1280x800` (the process may show as `miles`). The picture shows the dark MILES frame: `miles` and a green block, `home` in green, and a card with `Home`, `Connected` in green, a version and a database revision. No white area inside the window. The health body has `"status":"ok"`. The log has `MILES database: <temp>\data\miles.db`, then `MILES is opening its window at http://127.0.0.1:8792 (close the window to stop)`, then `Application startup complete.` No `Traceback`. Leave the window open | cli |
| The window can't be made smaller than its minimum | `. "$TEMP/miles-issue27/env.sh"; win shrink` | `size 800x600` | cli |
| WebView2's data is under the private folder, and only this computer can reach the server | `. "$TEMP/miles-issue27/env.sh"; ls "$W/private/webview"; netstat -ano \| grep -E ":8792 .*LISTENING"` (type `\|` as a plain pipe) | `EBWebView`. Exactly one line, whose first address is `127.0.0.1:8792` | cli |
| A second copy is refused and leaves the first window open | `. "$TEMP/miles-issue27/env.sh"; .venv/Scripts/miles.exe; echo "exit $?"; win find` | `MILES could not start: port 8792 on 127.0.0.1 is not available.` with advice that mentions `MILES_PORT`. No `Traceback`. `exit 1`. Then the `window MILES, ...` line | cli |
| Closing the window stops the server and frees the port, the database and the data folder | `. "$TEMP/miles-issue27/env.sh"; shut; sleep 1; tail -n 3 "$W/miles.log"; ls "$W/private"; mv "$W/data/miles.db" "$W/data/moved.db" && mv "$W/data/moved.db" "$W/data/miles.db" && echo released; win find` | `close sent to python`, `exit 0`, `port free`. The log ends with `Application shutdown complete.` and `Finished server process`, with no `Traceback`. `ls` lists nothing (the `webview` folder is gone). `released`. `no window titled MILES` | cli |
| A port used by another program gives a message and no window | `. "$TEMP/miles-issue27/env.sh"; export MILES_DB_PATH="$W/other/miles.db"; .venv/Scripts/python.exe -m http.server 8792 --bind 127.0.0.1 > /dev/null 2>&1 & sleep 3; .venv/Scripts/miles.exe; echo "exit $?"; win find; kill $!; sleep 1; port; ls "$W/other"` | The port message, `exit 1`, `no window titled MILES`, `port free`. `ls` says `No such file or directory` | cli |
| A folder that isn't MILES's own is never deleted | `. "$TEMP/miles-issue27/env.sh"; mkdir -p "$W/private/webview"; echo made-up > "$W/private/webview/keep.txt"; .venv/Scripts/miles.exe; echo "exit $?"; win find; cat "$W/private/webview/keep.txt"; rm -r "$W/private/webview"; port` | `MILES could not start: the folder <temp>\private\webview is not MILES's own.` and the advice. `exit 1`, `no window titled MILES`, `made-up`, `port free` | cli |
| `uv run miles` works too, and the other commands are unchanged | `. "$TEMP/miles-issue27/env.sh"; (uv run miles > "$W/uv.log" 2>&1; echo "exit $?" >> "$W/uv.log") & for _ in $(seq 60); do win find > /dev/null 2>&1 && break; sleep 0.5; done; win find; win close; wait; tail -n 1 "$W/uv.log"; port; uv run miles nope; echo "exit $?"; uv run miles --help \| head -n 3` | The `window MILES, ...` line, `close sent to ...`, `exit 0`, `port free`. Then a `usage: miles` line with an error and `exit 2`. Then help text that mentions the window and `serve` | cli |
| All automated checks pass on Windows | `. "$TEMP/miles-issue27/env.sh"; npm run check; echo "exit $?"; win find` | Ruff prints `All checks passed!`, pytest and vitest report no failures, `exit 0`. `no window titled MILES` (no test opened one) | cli |
| No real data or repo file was touched | `. "$TEMP/miles-issue27/env.sh"; ls -d private .env webview; git status --short; echo done` | `ls` says `No such file or directory` for all three. `git status` lists nothing except a PR summary file Verify has edited. Then `done` | cli |
| The window appears without a white flash | Open PowerShell in the worktree folder and paste: `$env:MILES_DB_PATH="$env:TEMP\miles-issue27-human\miles.db"; $env:MILES_PRIVATE_DIR="$env:TEMP\miles-issue27-human\private"; $env:MILES_PORT="8792"; uv run miles`. Check that the `MILES database:` line ends in `miles-issue27-human\miles.db`. Watch the window as it appears | The window is dark from the first moment, then shows the MILES frame. No white or light flash inside it | human |
| The window looks right | In the same window: look at its size on your screen, the title bar and the page. Resize it, maximise it and restore it | The title is `MILES`. The size is sensible, the page looks the same as in the browser, and resizing is smooth. Note what you think of the light Windows title bar and the generic icon (see open questions) | human |
| Closing by hand and Ctrl+C both end MILES | Close the window with the X, then run `$LASTEXITCODE`. Start it again with `uv run miles`, click the terminal and press Ctrl+C, then run `$LASTEXITCODE`. Close the terminal afterwards, so the settings are gone | Both times the window closes within about a second, the prompt comes back with no `Traceback`, and `$LASTEXITCODE` shows `0` | human |

## Open Questions

None blocks the work. Each has an assumption that the plan follows.

- ASSUMED: Failure messages go to stderr only, as for `miles serve`, with no message box (because the issue asks for "a clear message" and a non-zero exit, and scope §5 excludes packaging and shortcuts). They reach the owner when `miles` is started from a terminal. Started from a shortcut, the console window closes as soon as MILES exits, so the message is lost. **Flag for review.**
- ASSUMED: The terminal that started `miles` stays open beside the window and shows the server's log (because `miles` is a console script; hiding it means a different kind of entry point and losing the failure messages, which belongs with packaging).
- ASSUMED: The window uses Windows' own frame: a light title bar and pywebview's generic icon (because a dark title bar or a custom icon needs Windows-specific code or artwork, and the task says to add nothing that isn't stated; scope §5 excludes icon artwork). The probe's screenshot shows the light bar above the dark page. **Flag for review: the owner cares about the look, and a `human` row asks for a verdict.**
- ASSUMED: The window opens at 1280 x 800 with a minimum of 800 x 600, and doesn't remember its size or position (because 1280 x 800 fits the owner's display with room to spare, 800 x 600 keeps the frame usable, and saved positions aren't stated).
- ASSUMED: WebView2 runs in private mode with its data in `<MILES_PRIVATE_DIR>/webview`, deleted on exit (because MILES stores nothing in the browser yet, and personal data belongs under the private folder). The first epic that needs cookies or local storage to survive a restart turns private mode off.
- ASSUMED: The launcher refuses to start when `<MILES_PRIVATE_DIR>/webview` exists and isn't a WebView2 leftover (because pywebview deletes that folder on exit, and deleting something the owner put there would be worse than a failed start).
- ASSUMED: Text in the window can be selected (`text_select=True`), unlike pywebview's default (because scope §3.7 wants the window to behave like the browser tab, and copying an error or a revision id is useful).
- ASSUMED: No reload key, context menu or dev tools in the window (because `debug=False` is the safest setting; the browser tab has all three).
- ASSUMED: Readiness needs both `server.started` and a 200 from `/api/health`, with a 15 second limit (because the issue names the health check, the TODO names `server.started`, and the database is already upgraded before the wait starts, so the wait is normally well under a second).
- ASSUMED: A window error shows only the error's type (because of the existing rule that no unexpected error's text is shown). Setting `PYWEBVIEW_LOG=debug` gives pywebview's own details.
- ASSUMED: Ctrl+C closes the window and exits with 0, through pywebview's own handler. Ctrl+Break isn't handled in desktop mode and ends the process at once (because the fix used for `miles serve` would raise inside pywebview's wait loop).
- ASSUMED: The WebView2 runtime is present (because Windows 11 ships it). MILES doesn't check for pywebview's fallback to the old Internet Explorer engine.
- ASSUMED: Desktop mode prints the `MILES is opening its window at ...` line (because `miles serve` prints the address and the owner may want to open the same address in a browser).
- ASSUMED: The README change is limited to "Backend conventions" (because the issue leaves the README's setup text to T12, #31, while every earlier task kept that section current).
- ASSUMED: The AST import guard isn't widened; a runtime guard is added instead (because this task uses no guarded import, and the runtime test covers what the issue's acceptance criterion asks).

## Revision: closing always ends quickly

Found while preparing the summary. On Windows, if the other side resets a connection at the very moment asyncio closes it, asyncio never counts it as closed. uvicorn then waited for it forever: closing the window took the full `STOP_TIMEOUT`, and `miles serve` never stopped on Ctrl+C.

- `build_server` sets `timeout_graceful_shutdown` to `SHUTDOWN_TIMEOUT` (2 seconds), so the window and `miles serve` both get the limit. A normal close is as fast as before.
- `STOP_TIMEOUT` stays at 15 seconds, as a last resort well above that limit.
- [ ] pytest: with the fault forced, closing the window and interrupting `miles serve` both end within a few seconds, with an orderly shutdown.
- ASSUMED: A request still running 2 seconds after the stop is cancelled (because MILES's requests are short, and closing should be quick). Revisit when an epic adds long requests, such as AI calls.
