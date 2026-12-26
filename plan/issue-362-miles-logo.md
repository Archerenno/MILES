# Issue #362: MILES logo, used as the app icon

## Source

GitHub #362 (depends on #280, merged). Look: [`docs/design.md`](../docs/design.md) ("Colour", "Layout", "Desktop window") and `.wordmark::after` in `frontend/src/styles.css`.

## Acceptance criteria

From the issue, word for word:

1. **The mark:** a green bar in the same style as the green bar already in the navbar. Take its colour and shape from the navbar and from docs/design.md. Keep it simple and clean, as the design doc asks.
2. **Where it shows:** the window icon and the taskbar icon, and the Start menu shortcut and the startup shortcut added by #280 (`uv run miles shortcuts add`).
3. **Files:** one source logo (SVG, if possible) plus the icon files Windows needs (.ico with several sizes). Keep them under the frontend or assets folder that the docs describe, not under private/.
4. **Check:** the icon shows at small sizes on the taskbar and in the Start menu, and the window icon matches it.

## Approach

- `frontend/assets/miles.svg` and `miles.ico`. Not in `frontend/public` or `dist`, so the icon needs no UI build.
- The mark is the navbar block (10 x 18, square corners, `--color-highlight`) on a rounded tile of `--color-bg`. The green alone is too faint on a light taskbar.
- The `.ico` holds 16, 20, 24, 32, 40, 48, 64, 128 and 256 px, each drawn on whole pixels. BMP entries below 256 and PNG at 256, the layout Windows and .NET read most reliably.
- `miles.cli` owns the icon path and passes it to `desktop.run` and `shortcuts.add`, so neither gains an import.
- Window: `webview.start(icon=...)`. pywebview 6.2.1 documents it for GTK and Qt only, but its WinForms code reads it too.
- Taskbar: `miles.win32` sets an explicit AppUserModelID before the window opens. Without it Windows files the window under `pythonw.exe` and can show Python's icon.
- Shortcuts: set `IconLocation`. Existing shortcuts change only after `uv run miles shortcuts add` is run again.

## Assumptions

- ASSUMED: the mark sits on a dark rounded tile (because it must show on light and dark taskbars).
- ASSUMED: the files go in a new `frontend/assets/` (because the docs describe no assets folder and the issue allows the frontend).
- ASSUMED: no browser tab favicon (because the issue lists where the icon shows and a tab isn't in it).
- ASSUMED: the shortcuts don't carry the AppUserModelID (because `WScript.Shell` can't set it). If the owner pins MILES to the taskbar, the running window may get a second button.

## Not covered

The title bar stays the Windows one. Real Windows behaviour can't be observed in this Linux session.
