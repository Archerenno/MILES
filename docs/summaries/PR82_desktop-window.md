# PR #82: MILES opens in its own window

Issue #27, task T8 of epic #19. Plan: `plan/issue-27-desktop-window.md`. Review: approved in rounds 1 and 2, with one revision between them (§4.2).

## 1. Criticality
Criticality: med

- Technical risk: med. This is the first use of the window library (pywebview), and no automated test can open a real window. The library also deletes a folder inside the owner's private folder every time the window closes. The harm to fear is losing a file the owner put there. MILES refuses to start when that folder holds anything else, and the folder exists only for this purpose, so a file could be lost only if it were added while MILES runs. Bare `miles` upgrades the real database, as `miles serve` already does. MILES has no tables yet, so that can't damage any records. The PR also changes how `miles serve` stops: a request still running after 2 seconds is cut off (§4.2). No request takes that long today. Reverting the PR would put things right.
- Design decisions: med. The everyday way to open MILES works for the first time (§3.1). It shows the same screens as the browser tab, so nothing about how MILES does its job changes.
- Considered higher: high for technical risk, because of the folder that is deleted. It didn't apply, because no damage that can be expected would remain after a revert. High for design was considered, because the window is the main way in. It didn't apply, because the window is a new frame around screens that already exist, and the approved scope describes it.
- Criteria resting only on testing-table rows: 2, 6, 14, 16

## 2. What was built

### 2.1 `miles` opens a window

Until now MILES ran only in a browser tab, and typing `miles` on its own gave a usage error. Now `uv run miles` opens a window titled `MILES` that shows the same interface. Closing the window stops everything within seconds: the server ends, the port is free, the command finishes with exit code 0, and nothing keeps running in the background.

Behind the window is the same server that `miles serve` runs, so the two can't drift apart. It runs inside the same process. `src/miles/desktop.py` holds the window part, and `src/miles/cli.py` holds the command and all the messages.

### 2.2 No blank window when something is wrong

A window on a server that isn't working would be empty and explain nothing. So MILES first checks its settings, port and database, as `miles serve` does. Then it starts the server and waits until the health check answers. Only then does the window open.

If a step fails, no window opens. The terminal shows one `MILES could not start:` message and the exit code is 1. New messages cover a server that isn't ready within 15 seconds, a window that can't be opened, and a data folder that isn't MILES's own (§2.3). An unexpected error shows only its type, because its text could be personal.

### 2.3 The window's temporary data

The window is built on Microsoft's browser engine (WebView2), which needs a folder for its data. MILES gives it `webview` inside the private folder, so nothing personal ends up in a shared temporary folder. The whole folder is deleted when the window closes.

Deleting a folder is only safe if nothing else is in it. So MILES starts only if the folder is missing, is empty, or holds the engine's own `EBWebView` folder and nothing else. It also refuses links, and folders it can't read. Otherwise it stops and leaves everything where it is. A leftover from a crash is accepted and is removed at the next normal close.

### 2.4 Compared with the plan

Built as planned, with three differences that the review accepted. The plan also got a revision after the first review: stopping now has a time limit (§4.2).

- **A stricter folder check.** The plan's requirement 10 accepted any folder that contains `EBWebView`. A file of the owner's next to it would then have been deleted. Read the requirement as: the folder must be missing, empty, or a real folder that holds a real `EBWebView` folder and nothing else. The doc drafts in §6 use this wording.
- **Tests can't open a window.** Loading the window library fails in every test, so a mistake can't open one on the owner's screen.
- **The import check records attempts.** It imports every MILES module and notes any try at loading the window library. The planned version would have missed a try whose error the module catches itself.

Still open: the permanent docs are drafted in §6 and applied at the merge stage.

## 3. Design decisions

### 3.1 MILES is a window that runs only while it's open

- **Component:** how the owner opens and uses MILES. Every later screen appears in it.
- **Before:** start `miles serve`, then open the address in a browser.
- **After:** one command opens the window, and closing it stops MILES. Nothing runs in the background, so anything that should happen on its own later needs the window open, until the always-on box (ML-15). The terminal that started it stays open beside it. Closing doesn't wait for long work: anything still running after 2 seconds is cut off or abandoned (§4.2). Nothing takes that long today.
- **Who chose:** the approved scope and the issue. The planner chose to leave the terminal visible. The 2 seconds were chosen in the revision.

### 3.2 The window has no browser extras

- **Component:** the window, which is how the owner sees MILES.
- **Before:** a browser tab has reload, a right-click menu, downloads and developer tools.
- **After:** the window has none of these. Text can be selected and copied. After a new `npm run build`, MILES must be restarted to show it. `miles serve` still gives the browser tab.
- **Who chose:** the planner, as the safest settings that work.

### 3.3 The window remembers nothing

- **Component:** the window. It affects no MILES data, which lives in the database.
- **Before:** a browser keeps its own cookies and storage.
- **After:** everything the window stores is deleted on close, and it opens at 1280 x 800 each time. It can't be made smaller than 800 x 600. The first feature that needs the window to remember something has to change this.
- **Who chose:** the planner.

### 3.4 Windows draws the title bar

- **Component:** the look of the window.
- **Before:** no window.
- **After:** a normal Windows frame with a generic icon. The title bar follows the Windows setting for apps: light on this PC, because Windows apps are set to light here, and dark if that changes. I checked this in the locked pywebview 6.2.1 source: `update_title_bar_theme` reads `AppsUseLightTheme`, and runs again when the setting changes.
- **Alternatives:** a dark bar and a MILES icon. The owner has been asked and hasn't answered yet.
- **Who chose:** the planner, because the issue asks for neither.

## 4. Technical notes

### 4.1 Choices worth knowing

- **The window runs on the main thread and the server on a second one.** The window library requires this. The server can't notice Ctrl+C there, so MILES tells it to stop when the window closes. The server itself waits 2 seconds at most (§4.2). If it hasn't stopped after 15 seconds, the program ends anyway, as a last resort.
- **Ctrl+C in the terminal closes the window** and gives exit code 0. Ctrl+Break isn't handled: it ends MILES at once and leaves the `webview` folder behind until the next normal close.
- **The page gets no access to Python.** A fault in the interface can't reach the computer through the window. File addresses are refused too.
- **No dependency changed.** pywebview was already declared.
- **Closing takes a few seconds in the terminal.** The window disappears at once, then MILES waits for the browser engine to let go of its files.

### 4.2 Stopping has a 2-second limit

The first version of this PR had a rare fault, found while trying the testing table. It's fixed.

- **The fault:** if a connection is cut off at the wrong moment, Python's network code on Windows (asyncio) can fail to mark it as closed. The server (uvicorn) then waited for it forever. Closing the window took 15 seconds, and `miles serve` never stopped on Ctrl+C. It also made one automated test fail now and then.
- **The fix:** the server now waits at most 2 seconds for open connections and requests, then goes on with its orderly shutdown (`SHUTDOWN_TIMEOUT` in `src/miles/server.py`). The window and `miles serve` share this code, so both have the limit. A normal close is as fast as before.
- **Checked with the fault forced:** the window closes in 2.2 seconds, and `miles serve` stops in about 2.5. Both exit with 0. The real moment can't be hit on purpose, so one new test for each raises the same error from the same call.
- **What the owner may still see, rarely:** an error trace that ends in `ConnectionResetError`, and the line `Cancel 0 running task(s), timeout graceful shutdown exceeded`. Both are harmless. The trace comes from Python, and the fix doesn't hide it.
- **The cost:** a request that is still running 2 seconds after the stop is cut off. That doesn't matter today, because MILES's requests are short. It will matter for long ones, such as AI calls. I tried it with a small server that has the same limit and no MILES code:
  - The client gets a 500 error in every case.
  - An `async` request is cancelled.
  - A plain `def` request isn't. Its thread keeps running: cut off when the process exits in window mode, and finished first under `miles serve`, which delays the exit.
- **A test helper changed too.** After a stop, the server tells its request threads to end but doesn't wait for them. The tests now do, so a thread that is just ending no longer fails them.

### 4.3 Known gaps

All of these go to `docs/TODO.md` (§6.3).

- **A message can be missed.** Started from a shortcut, the terminal closes with MILES, and the failure message goes with it.
- **Some errors can show more than their type.** An error on the window library's own thread ends with a .NET error trace that includes the error's text, and the library's own log can print traces. Nothing there is personal today.
- **The "UI not built" page gives advice the window can't follow.** It says "Then reload this page. MILES doesn't need a restart.", but the window has no reload key.
- **A link that opens a new window goes to the default browser unchecked.** MILES has no such links. It matters once MILES shows imported or outside content.
- **Two copies on different ports share the `webview` folder.** Closing one can disturb the other.
- **Long requests are cut off when MILES stops** (§4.2). This matters once MILES has any.
- **A missing or failing WebView2 isn't noticed.** Without it, the library falls back to the old Internet Explorer engine. If it fails to start, the window stays empty. Windows 11 includes WebView2.

## 5. Anything the human should check

- **Is 2 seconds right?** (§4.2) It's an assumption in the plan. Nothing in MILES runs that long today, so there is nothing to decide now.
- **The look** (rows 17 and 18): the window's first moment, its size, the title bar and the icon. The table can't judge these. The decision about a dark title bar and an icon is still open.
- **Closing it by hand** (row 19). Rows 6 and 12 send the same signals from a script, but nobody has clicked the X or pressed Ctrl+C for this table.
- **The first start on the real database.** Nobody has done this, on purpose. §6.3 has the steps for after the merge, and one session covers both `miles serve` and the window.
- **Not tried for real:** a missing WebView2, a window that fails to open and a server that is too slow. Automated tests imitate the last two.

## 6. Proposed doc changes

For the merge stage. Bring `main` into this branch first, because PR #78 may change the same files. If a quoted text is no longer there, keep what `main` has and apply only the meaning of the edit.

### 6.1 `README.md`, "Backend conventions"

In "**Serving the UI.**", replace

```markdown
so `npm run build` needs a reload and no restart.
```

with

```markdown
so `npm run build` needs a reload and no restart. The desktop window has no reload key, so restart MILES there.
```

In "**Starting MILES.**", replace

```markdown
- **Starting MILES.** `uv run miles serve` (`miles.cli`) runs the server
```

with

```markdown
- **Starting MILES.** `uv run miles` opens the desktop window (next bullet). `uv run miles serve` (`miles.cli`) runs the server
```

and replace

```markdown
**It creates or upgrades the configured database with no backup. In the main checkout
```

with

```markdown
**Both commands create or upgrade the configured database with no backup. In the main checkout
```

and, at the end of the same bullet, replace

```markdown
With a socket passed in, uvicorn doesn't log the address, so the command prints it.
```

with

```markdown
With a socket passed in, uvicorn doesn't log the address, so the command prints it. **Stopping has a 2-second limit, with and without the window** (`SHUTDOWN_TIMEOUT` in `miles.server`): the server stops waiting for connections and requests that are still open by then. The limit exists because asyncio on Windows can miss that a connection has closed if it's reset at that very moment, and uvicorn would then wait for it forever. When that happens, the log shows a traceback that ends in `ConnectionResetError`, and `Cancel 0 running task(s), timeout graceful shutdown exceeded`. Both are harmless, and the exit code is still 0. A number above 0 means that a real request was cut off.
```

Insert this bullet directly before the bullet that starts with `- **Import pywebview lazily.**`:

```markdown
- **Desktop window.** Bare `uv run miles` does the same checks as `miles serve`, runs the same server on a background thread, waits until `/api/health` answers, then opens a pywebview window titled `MILES`. Closing the window, or Ctrl+C in the terminal, stops the server and exits with 0. `miles.desktop` takes the server and socket as arguments, never prints or exits, and never imports `miles.cli`, which owns all wording. The window must run on the main thread. **Never keep anything in `<MILES_PRIVATE_DIR>/webview`, not even while MILES runs: it holds the window's temporary data, and the whole folder is deleted when the window closes.** MILES refuses to start unless that folder is missing, is empty, or is a real folder that holds only a real `EBWebView` folder. A crash leaves it behind, and the next normal close removes it. Nothing the page stores in the browser survives a restart. The window has no reload key, right-click menu, downloads or developer tools, and the page can't call Python. Use `miles serve` and a browser when you need those.
```

Replace

```markdown
`tests/test_no_toplevel_webview.py` enforces this, but it only inspects direct module-level statements (not imports nested in a module-level `if`/`try`, nor `importlib.import_module`).
```

with

```markdown
Only `miles.desktop.open_window` imports it, inside the function. `tests/test_no_toplevel_webview.py` enforces this in two ways. One test imports every `miles` module, except the migration scripts and `__main__` modules, and fails on any attempt to load `webview`. The other reads the source of `src/` and `tests/`, but sees only direct module-level statements. In tests, `import webview` always fails, so no test can open a window; put a fake module in `sys.modules` to test `open_window`.
```

### 6.2 `docs/design.md`

Insert before the heading `## Parts for later screens`:

```markdown
## Desktop window

- The title is `MILES`. The window opens at 1280 x 800 and can't be smaller than 800 x 600, so every screen must work at that size.
- Its background is the value of `--color-bg`, so it's dark before the page appears. `src/miles/desktop.py` repeats the value, and a test fails if the two differ.
- Windows draws the frame and the title bar. The bar follows the Windows setting for apps, light or dark, so it's light above the dark page when Windows apps are set to light. The icon is a generic one. The owner hasn't decided yet on a dark bar and a MILES icon (see `docs/TODO.md`).

```

### 6.3 `docs/TODO.md`, "Core platform (ML-01)"

**Remove** the whole item "**T8 (#27): reuse the server code from `miles serve`.**" with its sub-items, and the item "**T8 (#27): check the served UI in the desktop window.**". This PR completes both.

**Replace** the item

```markdown
- **Widen the pywebview import guard before T8.** `tests/test_no_toplevel_webview.py` only checks direct module-level statements. A `webview` import nested in a module-level `if`/`try` block, or `importlib.import_module("webview")` at module level, still runs at import time but passes the test. If T8 (desktop window) puts the import in a guarded block, extend the test to walk those blocks. (From PR #33.)
```

with

```markdown
- **Small gap in the pywebview import guard.** A test now imports every `miles` module and catches any attempt to load `webview`. It skips the migration scripts and `__main__` modules, and doesn't cover `tests/`. There, only a direct module-level import is caught, not one inside `if` or `try`. (From PR #33 and PR #82.)
```

In "**Empty `MILES_DB_PATH=`", replace

```markdown
`miles serve` doesn't use that folder, so it doesn't check it.
```

with

```markdown
`miles serve` doesn't use that folder, so it doesn't check it. The desktop window does: its temporary data would go to `webview` in the repo root, which isn't gitignored, until the window closes.
```

In "**T12 (#31) migration docs:**", replace

```markdown
at every `miles serve` with no backup
```

with

```markdown
at every start (`miles` or `miles serve`) with no backup
```

Replace

```markdown
- **T12 (#31) docs:** cover `miles serve`, its exit codes and the "Starting MILES" bullet in the README's "Backend conventions". (From PR #81.)
```

with

```markdown
- **T12 (#31) docs:** cover `miles` and `miles serve`, their exit codes and the "Starting MILES" and "Desktop window" bullets in the README's "Backend conventions". (From PR #81 and PR #82.)
```

**Replace the whole item** "**Owner: do the first real start of MILES by hand.**", from its first line to "(From PR #79 and PR #81.)", with:

````markdown
- **Owner: do the first real start of MILES by hand.** `miles` and `miles serve` both create or upgrade the real database, `private/miles.db`, with no backup. They have only been tried on temporary databases. The database is opened as soon as either one starts, so do steps 1 to 3 first: pressing Ctrl+C when you see the path is too late. In PowerShell, in the main MILES folder, with `main` checked out and up to date, do every step in the same window unless it says otherwise:

  1. Install the command, build the UI, then clear settings left over from testing:

     ```powershell
     npm run setup
     npm run build
     Remove-Item Env:MILES_DB_PATH, Env:MILES_PRIVATE_DIR, Env:MILES_PORT -ErrorAction SilentlyContinue
     ```

  2. Check which database, private folder and port `.env` sets:

     ```powershell
     if (Test-Path .env) { Select-String -Path .env -Pattern 'MILES_DB_PATH|MILES_PRIVATE_DIR|MILES_PORT' | ForEach-Object Line } else { "No .env file, so MILES uses private\miles.db and port 8765." }
     ```

     Go on if it prints nothing, the "No .env file" line, or only `MILES_DB_PATH=private/miles.db`, `MILES_PRIVATE_DIR=private` and a port. If either of the first two has another value, or none, stop and correct `.env` first. If `MILES_PORT` isn't 8765, use that port in the steps below.
  3. Copy the database if there is one:

     ```powershell
     if (Test-Path private\miles.db) { Copy-Item private\miles.db "private\miles-backup-$(Get-Date -Format yyyyMMdd-HHmmss).db"; Get-ChildItem private\miles*.db } else { "No database yet, nothing to copy." }
     ```

  4. Start MILES without the window:

     ```powershell
     uv run miles serve
     ```

     `MILES database:` shows `private\miles.db` in this folder, then `MILES is starting at http://127.0.0.1:8765` follows, and `Application startup complete.` appears.
  5. Open the printed address in a browser. Home shows `Connected` in green, with a version and a database revision. If the page says the UI isn't built, run `npm run build` in a second PowerShell window and reload.
  6. In a second PowerShell window, run `Invoke-RestMethod http://127.0.0.1:8765/api/health`. It shows `status` `ok`, `name` `MILES`, a `version` and a `db_revision`.
  7. Press Ctrl+C in the first window. The last line from MILES is `Finished server process`, with no `Traceback`. One that ends in `ConnectionResetError` is rare and harmless.
  8. Open the desktop window:

     ```powershell
     uv run miles
     ```

     A window titled `MILES` opens, dark from the first moment, and shows the same Home as the browser did. Resize it, maximise it and restore it. Look at the title bar and the icon for the decision in the next item.
  9. Close the window with the X. The prompt comes back within about five seconds, with no `Traceback` (the same exception as in step 7). Then run `$LASTEXITCODE; Test-Path private\webview`. It shows `0` and `False`.

  If something looks wrong, stop MILES and copy the backup back over `private\miles.db`. (From PR #79, PR #81 and PR #82.)
- **Owner to decide: a dark title bar and a MILES icon?** The title bar follows the Windows setting for apps, so it's light above the dark page on a PC where apps are set to light. The icon is a generic one. The owner has been asked and hasn't answered yet. A bar that is always dark needs Windows-specific code or a window without the Windows frame, and an icon needs artwork. (From PR #82.)
- **Failure messages are lost when MILES is started from a shortcut.** They go to the terminal, which closes together with MILES. Decide how to show them, for example in a message box, when MILES gets a shortcut. (From PR #82.)
- **Errors on the window's own thread can show their text.** pywebview runs the window on its own thread. A Python error there ends with a .NET traceback that includes the error's text, and pywebview's own log can print tracebacks too. MILES's rule is to show only an error's type. Nothing there is personal today. Revisit before the window handles private data in Python, for example through `js_api`. (From PR #82.)
- **Check links before MILES shows imported or outside content.** A link that asks for a new window goes straight to `webbrowser.open`, whatever its address is. A plain link to another site would load inside the MILES window. MILES has neither today. Allow only `http` and `https` in new windows, and keep other sites out of the window. (From PR #82.)
- **The "UI not built" page gives advice the window can't follow.** It says to reload the page, but the window has no reload key, so MILES must be restarted. Change the wording in `src/miles/api/ui.py`, or add a reload key with the shared shortcuts (ML-28, #49). (From PR #82.)
- **Two copies of MILES on different ports share the window's folder.** Both use `<MILES_PRIVATE_DIR>/webview`, so closing one can delete data that the other is using. On the same port, the second copy is refused before that. (From PR #82.)
- **A missing or failing WebView2 isn't noticed.** Without it, pywebview silently uses the old Internet Explorer engine. If it fails to start, the window stays empty and only pywebview's log says why. Windows 11 includes WebView2, so this is unlikely. (From PR #82.)
- **Decide what happens to long requests when MILES stops, before adding any (such as AI calls).** The server waits 2 seconds (`SHUTDOWN_TIMEOUT` in `src/miles/server.py`), then cuts off what is still running, and the client gets a 500. An `async` request is cancelled, so it must be able to stop halfway without leaving anything half done. A plain `def` request isn't cancelled: its thread keeps running after the server's own shutdown. In window mode it's cut off when the process exits. Under `miles serve` it finishes first, which delays the exit. Don't just raise the limit: a lost connection on Windows makes every stop that it affects take the full time. (From PR #82.)
- **Smaller limits of the desktop window.** Ctrl+Break, or ending the process, leaves the `webview` folder behind until the next normal close. If the server stops while the window is open, the window stays open on a dead backend. (From PR #82.)
````

In "**Windows: a program listening on all addresses on the same port isn't detected.**", replace

```markdown
`miles serve` starts anyway and takes the `127.0.0.1` traffic.
```

with

```markdown
MILES starts anyway, with or without the window, and takes the `127.0.0.1` traffic.
```

### 6.4 `docs/TESTING_AND_EVALUATION.md`, existing sections

In "Local verification setup", replace

```markdown
**Never run `miles serve` without `MILES_DB_PATH` and `MILES_PRIVATE_DIR` set to a temporary folder.** Without them it creates or upgrades the checkout's own database, which is the owner's real one in the main checkout.
```

with

```markdown
**Never run `miles` or `miles serve` without `MILES_DB_PATH` and `MILES_PRIVATE_DIR` set to a temporary folder.** Without them it creates or upgrades the checkout's own database, which is the owner's real one in the main checkout. Bare `miles` also opens a window.
```

In section 14, replace

```markdown
**Never run `miles serve` without `MILES_DB_PATH` and `MILES_PRIVATE_DIR` set to a temporary folder.** Without them, the command
```

with

```markdown
**Never run `miles` or `miles serve` without `MILES_DB_PATH` and `MILES_PRIVATE_DIR` set to a temporary folder.** Without them, the command
```

In section 14, replace the first row of the table. It runs bare `miles`, which would now open a window and wait until it's closed. The new row was tried and passes.

```markdown
| Bare `miles` shows how to use it and starts nothing | `. "$TEMP/miles-issue26/env.sh"; uv run miles; echo "exit $?"; uv run miles serve --help; echo "exit $?"; ls "$W/data"; port` | A line that starts with `usage: miles` and contains `serve`, then an error line, then `exit 2`. Then a line that starts with `usage: miles serve`, a help text and `exit 0`. `ls` says `No such file or directory`. Then `port free` | cli |
```

with

```markdown
| A wrong command shows how to use it and starts nothing | `. "$TEMP/miles-issue26/env.sh"; uv run miles nope; echo "exit $?"; uv run miles serve --help; echo "exit $?"; ls "$W/data"; port` | A line that starts with `usage: miles` and contains `serve`, then an error line that contains `invalid choice: 'nope'`, then `exit 2`. Then a line that starts with `usage: miles serve`, a help text and `exit 0`. `ls` says `No such file or directory`. Then `port free` | cli |
```

### 6.5 `docs/TESTING_AND_EVALUATION.md`, new section

Add this line after the last entry in Contents. If 15 isn't the next free number at the merge, use the one that is, here, in the link and in the section heading.

```markdown
15. [Manual Desktop Window Testing (dev/test-only)](#15-manual-desktop-window-testing-devtest-only)
```

At the end of the file, add this heading and introduction:

```markdown
## 15. Manual Desktop Window Testing (dev/test-only)

Covers the window that bare `miles` opens: what it shows, closing it, each way a start can fail, and the folder it deletes (PR #82, issue #27). The automated tests never open a real window, so these rows are the only check of one. The expected version and database revision are today's; update them when either changes.
```

Then copy §7.1 and the table in §7.2, without their headings and without the `#` and `Verified` columns. Leave out row 16, which is about this branch only.

## 7. Manual testing for this branch

### 7.1 Before the rows

**Never run `miles` or `miles serve` without `MILES_DB_PATH` and `MILES_PRIVATE_DIR` set to a temporary folder.** Without them, the command creates or upgrades the checkout's own database. In the main checkout, that is the owner's real one. Bare `miles` counts too: it no longer just prints a usage text. Every `cli` row sets both by loading `env.sh` first, and every `human` row sets them in its own command. Never open the real `private/` folder.

Run everything in Git Bash on Windows from the worktree root, after `npm run setup` and `npm run build`. The rows use `$TEMP/miles-issue27` and port 8792. They open real windows on the owner's desktop. Each row closes its own within seconds, and takes up to about 25 seconds in all.

Run this block once. It must end with `ready`. Run it again to start over.

```bash
W="$(cygpath -m "$TEMP")/miles-issue27"
[ -d frontend/dist ] || mv "$W/dist-aside" frontend/dist 2> /dev/null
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
win() { powershell -NoProfile -ExecutionPolicy Bypass -File "$(cygpath -w "$W/win.ps1")" "$@"; }
port() { netstat -ano | grep -E "127\.0\.0\.1:$MILES_PORT .*LISTENING" || echo "port free"; }
# Every line that listens on the port, on any address.
listeners() { netstat -ano | grep -E ":$MILES_PORT .*LISTENING"; }
# Starts the real "miles", or the command given, and waits for its window.
start_miles() {
  [ "$(port)" = "port free" ] || { echo "port $MILES_PORT is in use"; return 1; }
  [ $# -gt 0 ] || set -- .venv/Scripts/miles.exe
  rm -f "$W/exit.txt"
  ( "$@" > "$W/miles.log" 2>&1; echo "exit $?" > "$W/exit.txt" ) &
  win wait || cat "$W/miles.log"
}
# Waits up to 20 seconds for MILES to end, then prints how it ended.
ended() {
  for _ in $(seq 40); do [ -e "$W/exit.txt" ] && break; sleep 0.5; done
  cat "$W/exit.txt" || echo "MILES did not end"
  port
  win left
}
# Closes the window the way a click on its X does.
close_miles() { win close; ended; }
# Starts a "miles" that should fail. If it doesn't end by itself, stops it.
fail_miles() {
  rm -f "$W/failed.txt"
  ( .venv/Scripts/miles.exe > "$W/failed.log" 2>&1; echo "exit $?" > "$W/failed.txt" ) &
  for _ in $(seq 40); do [ -e "$W/failed.txt" ] && break; sleep 0.5; done
  cat "$W/failed.log"
  cat "$W/failed.txt" || { echo "STILL RUNNING, so it was stopped"; win kill; }
}
# Another program that uses the port, and how to end it.
block_port() {
  .venv/Scripts/python.exe -m http.server "$MILES_PORT" --bind 127.0.0.1 > /dev/null 2>&1 &
  BLOCKER=$!
  for _ in $(seq 20); do [ "$(port)" = "port free" ] || break; sleep 0.5; done
}
unblock_port() {
  kill "$BLOCKER"
  for _ in $(seq 20); do [ "$(port)" = "port free" ] && break; sleep 0.5; done
  port
}
hide_build() { mv frontend/dist "$W/dist-aside" && echo "build moved aside"; }
show_build() { mv "$W/dist-aside" frontend/dist && echo "build put back"; }
EOF

cat > "$W/win.ps1" <<'EOF'
# Acts only on the test's own window: the title is exactly MILES, and the window
# belongs to this worktree's python process that listens on MILES_PORT. A browser
# tab with that title, or the owner's own MILES, is never touched.
#   wait    waits up to 30 seconds for the window, then prints it
#   find    prints its process and its size, without display scaling
#   shot    waits 3 seconds, then saves a picture of that window only
#   shrink  asks for a 300x300 window, then prints the size it got
#   close   sends the message that a click on the X sends
#   kill    ends the process at once, as a crash would
#   left    waits up to 10 seconds for the test's processes to end
param([string]$Action, [string]$Out = "")
Add-Type -ReferencedAssemblies System.Drawing @"
using System;
using System.Collections.Generic;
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
    public static IntPtr Find(string title, uint pid) {
        IntPtr found = IntPtr.Zero;
        EnumWindows((h, l) => {
            uint owner; GetWindowThreadProcessId(h, out owner);
            if (owner != pid || !IsWindowVisible(h)) return true;
            var text = new StringBuilder(256); GetWindowText(h, text, 256);
            if (text.ToString() != title) return true;
            found = h; return false;
        }, IntPtr.Zero);
        return found;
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

function Get-MilesProcess {
    $venv = "$(Get-Location)\.venv\Scripts\".ToLower()
    Get-CimInstance Win32_Process -Filter "Name='miles.exe' OR Name='python.exe' OR Name='msedgewebview2.exe'" | Where-Object {
        $command = "$($_.CommandLine)".Replace("/", "\").ToLower()
        $command.Contains("miles-issue27\private") -or ($command.Contains($venv) -and $command.Contains("miles.exe"))
    }
}
function Get-TestProcess {
    $line = netstat -ano | Select-String "127\.0\.0\.1:$($env:MILES_PORT) .*LISTENING\s+(\d+)" | Select-Object -First 1
    if ($line) { Get-MilesProcess | Where-Object { $_.Name -eq "python.exe" -and $_.ProcessId -eq $line.Matches[0].Groups[1].Value } }
}
function Get-TestWindow {
    $process = Get-TestProcess
    if ($process) { [MilesWin]::Find("MILES", $process.ProcessId) } else { [IntPtr]::Zero }
}

if ($Action -eq "left") {
    for ($i = 0; $i -lt 20 -and ($left = Get-MilesProcess); $i++) { Start-Sleep -Milliseconds 500 }
    if ($left) { $left | ForEach-Object { "LEFT RUNNING: $($_.Name) $($_.ProcessId)" }; exit 1 }
    "no processes left"; exit
}
if ($Action -eq "kill") {
    Get-TestProcess | ForEach-Object { Stop-Process -Id $_.ProcessId -Force; "MILES killed" }; exit
}
$h = Get-TestWindow
for ($i = 0; $Action -eq "wait" -and $i -lt 60 -and $h -eq [IntPtr]::Zero; $i++) {
    Start-Sleep -Milliseconds 500; $h = Get-TestWindow
}
if ($h -eq [IntPtr]::Zero) { "no test window"; exit 1 }
switch ($Action) {
    { $_ -in "wait", "find" } { "window MILES, process python, size $([MilesWin]::Size($h))" }
    "shot"   { Start-Sleep -Seconds 3; [MilesWin]::Shot($h, $Out); "picture saved" }
    "shrink" { [MilesWin]::Shrink($h); Start-Sleep -Milliseconds 500; "size $([MilesWin]::Size($h))" }
    "close"  { [MilesWin]::Close($h); "close sent" }
}
EOF

cat > "$W/ctrl_c.py" <<'EOF'
# Runs a command in a hidden terminal of its own, waits for the MILES window,
# sends Ctrl+C to that terminal, then prints the output and the exit code.
import ctypes, subprocess, sys, time
from pathlib import Path

LOG = Path(__file__).with_name("ctrl_c.log")

if sys.argv[1] != "inside":
    args = [sys.executable, __file__, "inside", *sys.argv[1:]]
    subprocess.run(args, creationflags=subprocess.CREATE_NO_WINDOW)
    print(LOG.read_text(encoding="utf-8"), end="")
    sys.exit()

wait = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File"]
wait += [str(Path(__file__).with_name("win.ps1")), "wait"]
console = ctypes.windll.kernel32
with LOG.open("w", encoding="utf-8") as log:
    console.SetConsoleCtrlHandler(None, False)  # the calling shell may ignore Ctrl+C
    miles = subprocess.Popen(sys.argv[2:], stdout=log, stderr=log)
    subprocess.run(wait, stdout=log, stderr=log)
    time.sleep(2)  # let the page load
    console.SetConsoleCtrlHandler(None, True)  # only MILES should stop
    console.GenerateConsoleCtrlEvent(0, 0)
    try:
        code = miles.wait(timeout=20)
    except subprocess.TimeoutExpired:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(miles.pid)], stdout=log)
        code = "nothing: it ignored Ctrl+C"
    print(f"exited with {code}", file=log)
EOF

echo ready
```

- **Every `cli` row starts by loading `env.sh`.** It goes to the worktree and points MILES at the temporary folder, so no row can touch a real database.
- **`start_miles`** starts `miles` in the background and prints `window MILES, process python, size 1280x800` when its window exists. The size is without display scaling. If it prints `port 8792 is in use`, something else has the port. Report it, and don't end that process.
- **`close_miles`** does what a click on the X does. MILES needs 3 to 5 seconds to end after that, and the helper waits for it. It prints `close sent`, `exit` with the exit code, `port free` and `no processes left`. The rows call these four lines, with `exit 0`, **a clean close**.
- **A rare, harmless error when MILES stops:** if a `Traceback` ends in `ConnectionResetError` and the log also has `Cancel 0 running task(s), timeout graceful shutdown exceeded`, Windows reset a connection at the wrong moment. MILES must still end with `exit 0`. Run the row again, and report it if it happens twice in a row. Any other `Traceback` fails the row.
- **`fail_miles`** starts a `miles` that should fail, and prints its output and exit code. `STILL RUNNING` means that it started after all, and the row fails.
- **`win shot`** saves a picture of the test window only. Open the picture to judge the row.
- **The helpers act only on the test's own window.** It must have the exact title `MILES` and belong to this worktree's `python` process on port 8792. A browser tab titled "MILES", and any other copy of MILES, is never touched.
- **If a row stops halfway**, run `. "$TEMP/miles-issue27/env.sh"; win kill; show_build; port; win left`. An error from `show_build` is fine if `frontend/dist` exists.
- **Paths:** `<temp>` stands for the temporary folder's full path, which ends in `miles-issue27`.
- **When finished**, run `. "$TEMP/miles-issue27/env.sh"; port; win left; ls frontend/dist && rm -rf "$W"`. It must print `port free`, `no processes left` and the two names `assets` and `index.html`.

Run the rows in order.

### 7.2 Testing table

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Without a built UI, the window says so | `. "$TEMP/miles-issue27/env.sh"; hide_build; start_miles; win shot "$W/notbuilt.png"; close_miles; show_build; ls frontend/dist`. Then open `notbuilt.png` in `$TEMP/miles-issue27` | `build moved aside`, the `window MILES` line, `picture saved`, a clean close, `build put back`, then `assets` and `index.html`. The picture shows a window with `MILES` in its title bar and a dark page with `The UI isn't built yet` | cli | ✅ auto: window opened, picture shows title bar `MILES` and dark page with `The UI isn't built yet`, clean close, build put back |
| 2 | Bare `miles` opens a window titled MILES with the built UI, backed by the server | `. "$TEMP/miles-issue27/env.sh"; start_miles; win shot "$W/home.png"; curl -s http://127.0.0.1:8792/api/health; echo; close_miles; head -n 5 "$W/miles.log"`. Then open `home.png` in `$TEMP/miles-issue27` | `window MILES, process python, size 1280x800`, `picture saved`, `{"status":"ok","name":"MILES","version":"0.1.0","db_revision":"0ce10d6767db"}` and a clean close. The log starts with `MILES database: <temp>\data\miles.db` and `MILES is opening its window at http://127.0.0.1:8792 (close the window to stop)`, and then contains `Application startup complete.` The picture shows `MILES` in the title bar and a dark page with `miles` and a green block, `home` in green, and a card with `Home`, `Connected` in green, `Name` `MILES`, `Version` `0.1.0` and `Database revision` `0ce10d6767db`. No white area below the title bar, apart from a thin edge around the window | cli | ✅ auto: window 1280x800, health JSON and log lines as expected, picture shows dark Home with `Connected` in green and revision `0ce10d6767db`, clean close |
| 3 | The window can't be made smaller than 800 x 600 | `. "$TEMP/miles-issue27/env.sh"; start_miles; win shrink; close_miles` | The `window MILES` line, `size 800x600`, a clean close | cli | ✅ auto: `size 800x600`, clean close |
| 4 | The window's data is in the private folder, and only this computer can reach the server | `. "$TEMP/miles-issue27/env.sh"; start_miles; ls "$W/private/webview"; listeners; close_miles` | The `window MILES` line, then `EBWebView` and nothing else. Then exactly one line, whose first address is `127.0.0.1:8792` (not `0.0.0.0:8792` or `[::]:8792`). Then a clean close | cli | ✅ auto: only `EBWebView`, one listener on `127.0.0.1:8792`, clean close |
| 5 | A second copy is refused and leaves the first window open | `. "$TEMP/miles-issue27/env.sh"; start_miles; fail_miles; win find; close_miles` | The `window MILES` line. Then `MILES could not start: port 8792 on 127.0.0.1 is not available.` with advice that mentions `MILES_PORT`, and `exit 1`. No `Traceback` and no `MILES database:`. Then the `window MILES` line again, and a clean close | cli | ✅ auto: second copy printed the port message and `exit 1`, first window still there, clean close |
| 6 | Closing the window stops everything and lets go of the port, the database and the data folder | `. "$TEMP/miles-issue27/env.sh"; start_miles; close_miles; tail -n 3 "$W/miles.log"; grep -c Traceback "$W/miles.log"; ls -A "$W/private"; mv "$W/data/miles.db" "$W/data/moved.db" && mv "$W/data/moved.db" "$W/data/miles.db" && echo released` | The `window MILES` line and a clean close. The log lines include `Application shutdown complete.` and end with `Finished server process` and a number. Then `0` (no `Traceback`), and directly after it `released`: nothing is listed in between, because the `webview` folder is gone. Windows refuses to move a file that is still open, so `released` shows that the database is free | cli | ✅ auto: clean close, log ends with `Finished server process [22688]`, 0 tracebacks, nothing left in the private folder, `released` |
| 7 | A port used by another program gives a message, and no window or database | `. "$TEMP/miles-issue27/env.sh"; export MILES_DB_PATH="$W/other/miles.db"; block_port; fail_miles; unblock_port; ls "$W/other"` | `MILES could not start: port 8792 on 127.0.0.1 is not available.` and the advice, `exit 1`, `port free`. `ls` says `No such file or directory` | cli | ✅ auto: port message and advice, `exit 1`, `port free`, no `other` folder created |
| 8 | A data folder that holds something else stops the start, and nothing in it is deleted | `. "$TEMP/miles-issue27/env.sh"; mkdir -p "$W/private/webview"; echo made-up > "$W/private/webview/keep.txt"; fail_miles; mkdir "$W/private/webview/EBWebView"; fail_miles; cat "$W/private/webview/keep.txt"; rm -r "$W/private/webview"; port` | Twice the same: the two lines `MILES database:` and `MILES is opening its window at`, then `MILES could not start: the folder <temp>\private\webview is not MILES's own.` with advice that ends in `Move or delete it, then start MILES again.`, then `exit 1`. No `Traceback`. Then `made-up` and `port free` | cli | ✅ auto: refused twice with the `is not MILES's own` message and `exit 1`, `made-up` kept, `port free` |
| 9 | After a crash, the next start works and the next close cleans up | `. "$TEMP/miles-issue27/env.sh"; start_miles; win kill; ended; ls "$W/private/webview"; start_miles; close_miles; ls -A "$W/private"; echo done` | The `window MILES` line, `MILES killed`, `exit` with a number that isn't 0, `port free`, `no processes left`, and `EBWebView` (left behind). Then the `window MILES` line, a clean close, and `done` with nothing listed before it | cli | ✅ auto: killed with `exit 127`, `EBWebView` left behind, next start worked, clean close, folder empty |
| 10 | A bad port setting gives a short message without the value | `. "$TEMP/miles-issue27/env.sh"; MILES_PORT=abc fail_miles` | `MILES could not start: MILES_PORT must be a whole number from 1 to 65535.`, `Fix it in .env or in the environment.` and `exit 1`. No `abc` and no `Traceback` | cli | ✅ auto: both message lines and `exit 1`, no `abc`, no traceback |
| 11 | It also works when started with `uv run miles` | `. "$TEMP/miles-issue27/env.sh"; start_miles uv run miles; close_miles` | The `window MILES` line and a clean close | cli | ✅ auto: window 1280x800, clean close |
| 12 | Ctrl+C in the terminal closes the window, also with `uv run` | `. "$TEMP/miles-issue27/env.sh"; .venv/Scripts/python.exe "$W/ctrl_c.py" "$PWD/.venv/Scripts/miles.exe"; echo ---; .venv/Scripts/python.exe "$W/ctrl_c.py" uv run miles; port; win left` | Two logs with `---` between them. Each contains the `window MILES` line, then `Application shutdown complete.`, then `Finished server process` with a number, and ends with `exited with 0`. No `Traceback`. Then `port free` and `no processes left` | cli | ✅ auto: both logs complete with `exited with 0`, no traceback, `port free`, `no processes left` |
| 13 | A wrong command and the help text open nothing | `. "$TEMP/miles-issue27/env.sh"; uv run miles nope; echo "exit $?"; uv run miles --help; echo "exit $?"; uv run miles serve --help; echo "exit $?"; port` | A `usage: miles` line, an error with `invalid choice: 'nope'`, `exit 2`. Then a help text with `Open the MILES window. "miles serve" runs MILES without one.` and `exit 0`. Then a `usage: miles serve` line, a help text and `exit 0`. Then `port free` | cli | ✅ auto: `invalid choice: 'nope'` with `exit 2`, both help texts with `exit 0`, `port free` |
| 14 | All automated checks pass on Windows | `. "$TEMP/miles-issue27/env.sh"; npm run check; echo "exit $?"` | Ruff prints `All checks passed!`, pytest and vitest each report passed tests and no failures, then `exit 0`. Skipped tests and deprecation warnings are fine. | cli | ✅ auto: ruff passed, pytest 569 passed and 2 skipped, vitest 19 passed, `exit 0` |
| 15 | No real data or repo file was touched | `. "$TEMP/miles-issue27/env.sh"; ls -d private .env webview; git status --short; echo done` | `ls` says `No such file or directory` for all three. `git status` lists nothing, except a PR summary file that Verify has edited. Then `done` | cli | ✅ auto: none of the three exist, `git status` empty, `done` |
| 16 | This branch changes no dependency | `. "$TEMP/miles-issue27/env.sh"; git fetch -q origin main; git diff --stat origin/main...HEAD -- pyproject.toml uv.lock; echo done` | Only `done` | cli | ✅ auto: only `done` |
| 17 | The window appears without a white flash | Open PowerShell in the worktree folder and paste this line: `$env:MILES_DB_PATH="$env:TEMP\miles-issue27-human\miles.db"; $env:MILES_PRIVATE_DIR="$env:TEMP\miles-issue27-human\private"; $env:MILES_PORT="8792"; uv run miles`. Check that the `MILES database:` line ends in `miles-issue27-human\miles.db`, and watch the window as it appears | Below the title bar, the window is dark from the first moment, then shows Home. No white or light flash. Leave it open for the next row | human | 👤 human |
| 18 | The window looks right and resizes well | In the window from row 17, look at its size, the title bar, the icon and the page. Resize it, maximise it and restore it | The title is `MILES` and the size suits your screen. The page looks the same as in a browser and follows the new size smoothly. The title bar is light if Windows apps are set to light, and the icon is a generic one. Note whether you want either changed | human | 👤 human |
| 19 | Closing by hand and Ctrl+C both end MILES | Close the window from row 17 with the X, then run `$LASTEXITCODE`. In the same PowerShell window, where the settings from row 17 still apply, run `uv run miles` again. Click the terminal, press Ctrl+C, then run `$LASTEXITCODE`. Close the terminal afterwards, so the settings are gone | Both times the window disappears at once or within a second, and the prompt comes back within about five seconds with no `Traceback`. `$LASTEXITCODE` shows `0` both times | human | 👤 human |

Row 14 was run again on the revised code and passed: 569 backend tests passed and 2 were skipped, and 19 frontend tests passed. The other `cli` rows haven't changed. Each passed as written on the first version, before the 2-second limit, and wasn't run again. Verify has to run them all on the current code.

Not in the table, because neither can be caused safely by hand: a server that isn't ready in time, and a window that can't be opened. Automated tests cover both.

### Verification run
- Commit: 9430b17 · Date: 2026-12-14 · Result: PASS
- ✅ 16 · ❌ 0 · 👤 3 (of which 0 were automatable rows that could not run)

## 8. Ready to merge?

**Yes, once Verify has run the testing table.** Everything the issue asks for works. The slow close that the previous version of this summary suggested fixing is fixed and tested (§4.2). I suggest no further changes.

Nothing has to be decided first. A dark title bar or a MILES icon would be a follow-up, whatever the owner answers.
