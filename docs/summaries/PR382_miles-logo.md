# PR #382: MILES logo, used as the app icon

Issue [#362](https://github.com/archerenno/miles/issues/362). Plan: `plan/issue-362-miles-logo.md`. Approved in the first review round.

## 1. Criticality
Criticality: med

- Technical risk: med. Nobody has seen the icon on Windows, so the check the issue asks for (§6, rows 2 to 7) has no automated test behind it. If this is wrong, the owner would see Python's icon or a blank one. In the worst case, a file that Windows can't read could stop the window from opening (§4.1). Reverting the PR would put things right, apart from rerunning `uv run miles shortcuts add` (§4.4). No data is touched.
- Design decisions: low. MILES gets a look of its own in the taskbar and Start menu (§3.1). How it works doesn't change.
- Considered higher: high, for technical risk. The testing-table rules in the summarize skill say that a criterion only a person can check makes a change high. The rating rubric itself lists a criterion without an automated test as med, and keeps high for damage that a revert would leave behind. There is none here, so med applies. PR #349 was rated the same way.
- Criteria resting only on testing-table rows: 1 (`cli`, the icon stored in the real shortcuts), 2 to 7 (`human`, the icon as Windows draws it)

## 2. What was built

### 2.1 The mark
MILES had no logo, so Windows showed a generic icon. The logo is now the green block that follows the wordmark in the navbar: same green, same proportions, square corners. It sits on a rounded tile in the page's dark background colour. The source is `frontend/assets/miles.svg`.

Windows uses a different size in each place, and a shrunken picture gets blurry. So `frontend/assets/miles.ico` holds nine sizes from 16 to 256 px, each drawn on whole pixels to keep the bar sharp. The tests read the pixels of every size and compare the colours with the stylesheet, so the logo can't drift from the app's colours unnoticed.

### 2.2 Where it shows
- **Window:** MILES hands the icon to the window when it opens (`src/miles/desktop.py`).
- **Taskbar:** MILES runs inside Python, so Windows would group its window with Python and could show Python's icon. MILES now tells Windows that it is its own app before the window opens (`set_app_id` in `src/miles/win32.py`).
- **Start menu and startup shortcuts:** `uv run miles shortcuts add` now sets the icon on both (`src/miles/shortcuts.py`). Shortcuts made earlier keep the old icon until the command is run again.

All of them use the same file, so they should match.

### 2.3 Compared with the plan
Built as planned.

## 3. Design decisions

1. **A dark tile behind the bar.** Before, a generic icon; now, a green bar on a dark tile. The issue asked for the bar. The planner added the tile as an `ASSUMED:`, because the green alone is too faint on a light taskbar. On a dark taskbar the tile nearly disappears.
2. **No icon on a browser tab.** `ASSUMED:` by the planner, because the issue lists where the icon shows and a tab isn't in it.

Neither changes how the product works.

## 4. Technical notes

1. **Setting the window icon relies on undocumented behaviour.** The window library, pywebview, documents its icon option for Linux only. Its Windows code (6.2.1) was read and uses it too. If a later version stopped, the owner would see Python's icon again. That code also loads the file while it opens the window, so an unreadable icon file could stop MILES from opening. The file uses the most widely supported layout and the tests check its structure, but only a real start on Windows settles it (row 4).
2. **A pinned MILES may get a second taskbar button.** The window has its own identity and the shortcuts don't carry it, because the tool that makes them can't set it (`ASSUMED:` by the planner). The owner would see the pin and the open window side by side. Row 6 checks it.
3. **If Windows refuses the identity, MILES still opens.** Only the taskbar icon would be affected.
4. **Undoing this later leaves the shortcuts pointing at a missing icon** until `uv run miles shortcuts add` is run again. They would still open MILES.
5. **The icon file is drawn once and checked in.** No script remakes it. A change to either colour makes a test fail until both files are redrawn.
6. `frontend/assets/` is a new folder (`ASSUMED:` by the planner, because the docs named none). It is outside the UI build, so the icon works without one. There is no new dependency, setting or stored data.

## 5. Check before deciding to merge

- **The icon on the real laptop.** Run `uv run miles shortcuts add` first, then rows 2 and 4. They cover the Start menu, the title bar and the taskbar, and are the shortest useful check.
- **The look of the mark** (§3.1). Open `frontend/assets/miles.svg` on GitHub to judge the bar and tile.
- **If you pin MILES to the taskbar,** row 6 shows whether you get a second button (§4.2).

## 6. Manual testing for this branch

Rows 1 to 8 match `docs/manual-tests/app-icon.md`. Except for row 8, run them on the laptop, in PowerShell, from the repo root, after `npm run setup` and `npm run build`. They use the owner's own MILES and data, because the shortcuts do. Row 9 is an updated row in §15 of `docs/TESTING_AND_EVALUATION.md` and follows that section's steps.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Both shortcuts carry the icon | Run `uv run miles shortcuts add`, then `$s = New-Object -ComObject WScript.Shell; foreach ($f in Get-ChildItem -Recurse "$env:APPDATA\Microsoft\Windows\Start Menu\Programs" -Filter "MILES*.lnk") { $s.CreateShortcut($f.FullName).IconLocation }` | Two `Added` lines, then two lines that both end in `\frontend\assets\miles.ico,0`, inside this repo folder | cli | pending |
| 2 | The Start menu shows the icon | After row 1, press Start and type `MILES`. Then open the full app list and find MILES there, where the icon is small | In both places: an upright green bar on a dark rounded tile, sharp and easy to make out. Not a Python or blank-page icon. If the old icon shows, sign out and in and look again | human | 👤 human |
| 3 | The startup shortcut shows the icon | After row 1, press Win+R, type `shell:startup` and press Enter | `MILES (start with Windows)` has the same green bar icon | human | 👤 human |
| 4 | The window and the taskbar show the icon, and match | Close MILES, then open it from the Start menu. Look at the left end of the title bar and at the taskbar button, then hold Alt and press Tab | All three show the same green bar on a dark tile as the Start menu. The bar is still clear at title bar size. No Python icon | human | 👤 human |
| 5 | The icon shows on a light and a dark taskbar | With MILES open, go to Settings > Personalisation > Colours and set "Choose your mode" to Light, look at the taskbar, then set it to Dark and look again. Put your own setting back | The bar is easy to see both times. On light, the dark tile shows round it. On dark, the tile nearly disappears and the green bar stands out | human | 👤 human |
| 6 | A pinned MILES shows the icon | Unpin MILES if it is pinned. Right-click it in the Start menu, choose "Pin to taskbar", close MILES and click the pin | The pin and the open window both show the green bar. Note whether the window shares the pin's button or gets a second one: a second one is a known possibility, not a failure | human | 👤 human |
| 7 | A start from the terminal shows the same icon | Close MILES, run `uv run miles` and look at the title bar and the taskbar button | The same green bar on a dark tile in both. No Python or terminal icon on the MILES button | human | 👤 human |
| 8 | The icon file has every size | `uv run python -c "import pathlib; d=pathlib.Path('frontend/assets/miles.ico').read_bytes(); print([d[6+16*i] or 256 for i in range(d[4])])"` (any computer) | `[16, 20, 24, 32, 40, 48, 64, 128, 256]` | cli | pending |
| 9 | The window looks right and resizes well | In the window that the row "The window appears without a white flash" left open, look at its size, the title bar, the icon and the page. Resize it, maximise it and restore it | The title is `MILES` and the size suits your screen. The page looks the same as in a browser and follows the new size smoothly. The title bar is light if Windows apps are set to light, and the icon is the MILES green bar on a dark tile. Note whether you want the title bar changed. Leave it open for the next row | human | 👤 human |

### Verification run
- Skipped (--skip-verify)

## 7. Docs updated

- `docs/design.md`: what the icon is, why it has a tile, and how to change it.
- `docs/TODO.md`: the icon question is closed and the dark title bar stays open. New entries for the check on Windows and the possible second taskbar button.
- `docs/TESTING_AND_EVALUATION.md`: the window row in §15 expects the new icon.
- `docs/manual-tests/app-icon.md`: new, with rows 1 to 8.
- `docs/architecture.md`: where the icon lives.
- `docs/conventions/backend.md`: the window library and taskbar identity gotchas.
- `docs/setup/start-with-windows.md`: run `add` again to get the icon.

## 8. Ready to merge? / Suggested further changes?

Ready to merge, with the Windows rows still to be run on the laptop. No further changes are suggested. If row 4 fails, that needs a follow-up fix. If row 6 shows a second button and it bothers you, that can be a small follow-up too.
