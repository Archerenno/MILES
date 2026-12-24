# PR #349: one-click launch, and start with Windows

Issue #280. Plan: `plan/issue-280-one-click-launch.md`. Approved after one review round.

## 1. Criticality
Criticality: med

- Technical risk: med. No Windows code has been run: development and CI are on Linux and the tests use fakes, so the real behaviour rests on the laptop rows in §6. It also changes how every window start works. If it's wrong, MILES may not open, a second start may do nothing, or a message box may not appear. Reverting the PR restores the old start. Shortcuts already added would stay and open nothing, but two small files are easily removed (§4.5). No stored data changes format.
- Design decisions: med. MILES can now start by itself at sign-in (§3.1), and a second start shows the open window instead of failing (§3.2). Both are noticeable, but what MILES does once open is the same.
- Considered higher: high on both axes. Technical: the Mode notes in the summarize skill say a criterion checked only by a `human` row makes a change high, but its rating rubric reserves high for damage that a revert can't put right and lists criteria without an automated test under med. This follows the rubric. Design: starting with Windows changes how MILES is opened, not how a core part achieves its outcome.
- Criteria resting only on testing-table rows: 1, 2, 4, 6, 7, 8, 9, 12 (the parts that need real Windows; the logic behind them has automated tests with fakes)

## 2. What was built

### 2.1 Opening MILES without a terminal
Until now the owner had to open a terminal and type a command. `uv run miles shortcuts add` now puts **MILES** in the Start menu, where it can be pinned to the taskbar, and a second shortcut in the Startup folder, which opens MILES minimised at sign-in. `uv run miles shortcuts remove` deletes both. Nothing changes on the computer until the owner runs the command, and it needs no administrator rights. The work is in `src/miles/shortcuts.py`.

### 2.2 Starting MILES when it's already open
A second start used to end with a "port not available" error. With no terminal, that would be a confusing pop-up. A second start now finds the first copy, asks it to show its window and ends, before it touches the port or the database. A request that arrives while the first copy is still opening is kept until its window exists. If MILES crashes, Windows clears the marker, so the next start works (`src/miles/instance.py`).

### 2.3 Errors that can be seen
A start from a shortcut has nowhere to print, so a failure would look like nothing happening. It now shows its short message in a Windows message box. An unexpected error shows only its type, because its text could be personal (`src/miles/windowed.py`).

### 2.4 Compared with the plan
Built as planned, with no divergence. The guide is `docs/setup/start-with-windows.md`.

## 3. Design decisions

### 3.1 MILES starts with Windows, minimised
Before, MILES ran only when the owner opened it. After setup, it's running from sign-in, minimised in the taskbar. This touches how the whole product is opened. The issue chose this, including the minimised start as an `ASSUMED:`. The planner chose the Startup folder over the registry and Task Scheduler, because it's per user, needs no rights and the owner can see it.

### 3.2 A second start shows the first window
Before, it was refused with an error. Now the open window comes forward (the issue's choice). Two planner assumptions fill in the rest:
- An automatic start that finds MILES open does nothing, so it never takes focus.
- "Already open" means a window using the same private folder. A test copy with its own folder and port still opens beside the real one.

### 3.3 The commands, and what remove leaves
The planner chose `uv run miles shortcuts add` and `remove`, because they need no new tool. A taskbar pin made by hand stays, because Windows has no supported way to unpin it.

## 4. Technical notes

1. **The window may come forward without the keyboard.** Windows limits which program may take focus. MILES lifts the window above the others and then asks for focus. If Windows refuses, the owner has to click the window before typing.
2. **Two taskbar buttons are possible.** The pinned icon and the open window may show separately. The guide says so.
3. **Restarting just after closing can silently do nothing.** For up to about 5 seconds the closing copy still counts as open. Starting again works. It's in `docs/TODO.md`.
4. **Unusual characters in paths are untested.** If the user or repo path has characters outside the computer's code page, adding the shortcuts may fail or make a broken one. Row 11 covers only spaces and apostrophes. It's in `docs/TODO.md`.
5. **Run `remove` before going back to an older version,** or the shortcuts stay and open nothing. The guide says so.
6. **A throwaway run must now set `MILES_PRIVATE_DIR` as well as `MILES_DB_PATH`.** With only the database changed, it counts as the same MILES and just brings the real window forward.
7. **An update to the database can now run at sign-in.** The automatic start does the same checks as a manual one, so after `git pull` it upgrades the database, after making the usual copy.
8. All direct Windows calls are in `src/miles/win32.py`. There is no new dependency, setting, table or route.

## 5. Check before deciding to merge

- Nothing here has run on Windows. Rows 1, 2, 4, 6, 8 and 12 are the shortest useful check on the laptop.
- In rows 3 and 4, note whether the window takes the keyboard and whether it shares the pin's button.
- Confirm the assumptions in §3.

## 6. Manual testing for this branch

Rows 1 to 12 match `docs/manual-tests/one-click-launch.md`. Run them on the laptop, in PowerShell, from the repo root, after `npm run setup` and `npm run build`. They use the owner's own MILES and data, because the shortcuts do. Row 13 updates a row in §15 of `docs/TESTING_AND_EVALUATION.md` and needs that section's Git Bash setup first.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Setup adds both shortcuts | Run `uv run miles shortcuts add`, then `Get-ChildItem -Recurse "$env:APPDATA\Microsoft\Windows\Start Menu\Programs" -Filter "MILES*.lnk"` | Two `Added` lines with no administrator prompt, and the two files | cli | pending |
| 2 | Start menu launch | Press Start, type `MILES`, press Enter | The window opens and no terminal or console window appears | human | 👤 human |
| 3 | Pin to the taskbar | Right-click MILES in the Start menu, choose "Pin to taskbar", close MILES and click the pin | MILES opens with no terminal. Note whether the window shares the pin's button or has its own | human | 👤 human |
| 4 | A second start shows the window | With MILES open, maximise it, minimise it, then start it again from the Start menu. Repeat with another window covering MILES | Each time the same window comes to the front, still maximised in the first case. Task Manager shows no second window | human | 👤 human |
| 5 | A second start while the first is opening | Start MILES twice in quick succession | One window, and no message box | human | 👤 human |
| 6 | Start with Windows | Sign out and back in while typing in another app as the desktop loads | MILES is running, minimised in the taskbar, and never took focus. No terminal | human | 👤 human |
| 7 | Start by hand after an automatic start | After row 6, start MILES from the Start menu | The minimised window is restored and comes to the front | human | 👤 human |
| 8 | Port taken | Close MILES. Run `$l = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback, 8765); $l.Start()` (use your `MILES_PORT` if set), start MILES from the Start menu, then run `$l.Stop()` | A message box starting `MILES could not start: port` | human | 👤 human |
| 9 | Database can't be opened | Close MILES. Run `Set-Content "$env:TEMP\miles-broken.db" ("made up " * 200)` and `setx MILES_DB_PATH "$env:TEMP\miles-broken.db"`, sign out and in, then start MILES from the Start menu. Afterwards run `reg delete HKCU\Environment /v MILES_DB_PATH /f`, delete the file, and sign out and in again | A message box starting `MILES could not start:` that names the database. No terminal | human | 👤 human |
| 10 | Closing stops MILES | Close the window, wait 5 seconds, start it again | It opens normally, with no port message | human | 👤 human |
| 11 | A folder with a space or apostrophe | Only if your user or repo path has one: run row 1, then row 2 | Both work | human | 👤 human |
| 12 | Remove leaves nothing | Run `uv run miles shortcuts remove`, repeat the command in row 1's second half, then sign out and in | Two `Removed` lines, no files, and MILES does not start | human | 👤 human |
| 13 | A second copy shows the first window and ends | `. "$TEMP/miles-issue27/env.sh"; start_miles; fail_miles; win find; close_miles` | The `window MILES` line. Then `MILES is already open.` and `exit 0`. No `Traceback` and no `MILES database:`. Then the `window MILES` line again, and a clean close | cli | pending |

### Verification run
- Skipped (--skip-verify)

## 7. Docs updated

- `docs/architecture.md`: the new modules in the dependency and entry point tables; start at login is no longer listed as missing.
- `docs/conventions/backend.md`: how a start from a shortcut works, and both variables for a throwaway run.
- `docs/TESTING_AND_EVALUATION.md`: the second-copy row in §15 now expects the new behaviour.
- `docs/TODO.md`: the gaps in §4.3 and §4.4. The branch had already removed the two entries this closes.
- `docs/setup/start-with-windows.md`: run `remove` before going back to an older version.
- `README.md`: a link to the guide.

## 8. Ready to merge?

Yes, with the Windows rows still to be run on the laptop. No further changes suggested before merging.
