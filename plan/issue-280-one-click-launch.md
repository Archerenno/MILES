# Issue #280: one-click launch, and start with Windows

## Source

GitHub issue #280. Not part of an epic. See the "Desktop window" bullets in [backend conventions](../docs/conventions/backend.md).

## Acceptance criteria

1. After the setup command, MILES opens from the Start menu with no terminal, and is running after signing out and back in.
2. A second start shows the first window.
3. A start with the port taken by another program, or with a database that can't be opened, shows a message box.
4. The remove command leaves no shortcut and no automatic start behind.
5. The parts that don't need Windows are tested automatically. The rest are rows in `docs/manual-tests/` for the laptop, because a cloud session runs on Linux and can't check them.

From "In scope" and "Notes":

6. One documented command sets up both the shortcut and the automatic start, and one removes them. Nothing changes until the owner runs it. Current user only, no administrator rights.
7. After an automatic start the window opens minimised.
8. Unexpected errors show only their type.
9. The guide in `docs/setup/` uses no personal paths and says how to update MILES.
10. The `docs/TODO.md` entries this closes are removed, and `npm run check` passes.

## Approach

- `miles shortcuts add|remove` (`miles/shortcuts.py`): two `.lnk` files under `%APPDATA%`, in the Start menu's `Programs` and `Programs\Startup`. PowerShell's `WScript.Shell` writes them, so there is no new dependency; values go in environment variables, never into the script text.
- The shortcuts run the venv's `pythonw.exe -m miles.windowed`, so there is no console. `miles/windowed.py` gives the missing output streams somewhere to go (uvicorn needs them), then calls `cli.main` with a message-box reporter.
- One copy at a time (`miles/instance.py`): a named Windows event for the current sign-in, keyed on the private folder (the folder two copies must not share). It is claimed before the port and database. A later start signals it; the first copy raises its window.
- All `ctypes` calls live in `miles/win32.py`, imported without loading any Windows library, so the rest is tested on Linux with fakes.
- Docs: `docs/setup/start-with-windows.md`, `docs/manual-tests/one-click-launch.md`.

## Non-functional

Manual steps: one command to set up, one to remove, then one click or none.

## Assumptions

- ASSUMED: after an automatic start the window opens minimised, so it never takes focus (stated in the issue).
- ASSUMED: an automatic start that finds MILES already open does nothing, without raising the window (because an automatic start must never take focus).
- ASSUMED: "already running" means a window using the same private folder, so a test copy with its own folder still opens (because that folder is what two copies would damage).
- ASSUMED: the commands are `uv run miles shortcuts add` and `uv run miles shortcuts remove` (because they need no new tool or npm script).
- ASSUMED: automatic start uses the Startup folder, not the registry or Task Scheduler (because it is per user, needs no rights and the owner can see it).
- ASSUMED: only MILES's Start menu and Startup shortcuts are removed; a taskbar pin the owner made by hand is theirs to unpin (because Windows gives no supported way to unpin).
