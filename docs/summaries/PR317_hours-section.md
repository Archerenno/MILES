# PR #317: Hours section (issue #296, epic #121 T11)

## 1. Criticality
Criticality: med

- Technical risk: med. If the page were wrong, the owner would see a wrong or stale number or no tiles; the stored runs are only read, never changed. Reverting the PR would put that right. It touches shared code (the section and action registries, so the palette and shortcuts of every screen), and the 800 x 600 criterion has no automated test. One trace would outlast a revert: opens of the page are recorded under the id `hours` in the activity history. They are true and harmless.
- Design decisions: med. A new screen showing figures the backend already works out (§3.1), which changes nothing about how time is measured.
- Considered higher: high, because real productive hours are the main measure of the #1 goal and this is the first screen to show them. It doesn't apply: no control in the app can start a work run until T8 (#293), so the focus timer doesn't work end to end here. The look isn't approved yet (§5), but styling isn't a high criterion, and a revert or follow-up fixes it.
- Criteria resting only on testing-table rows: 10 (works at 800 x 600, with a fourth section in the header)

## 2. What was built

Until now MILES could work out the owner's real working hours, but no screen showed them. There is now a fourth section, Hours, at `/hours`, with four tiles: today, this week, the average per working day, and time off task today. An average with no working days shows a dash, which is different from an average of `0h 00m`.

**Opening it.** `Alt H` works from any screen, even while typing. Each section already gets a "Go to" row in the command palette, so a separate "Show hours" action would have listed it twice. Instead, a section can now have a shortcut of its own, which appears on its existing row and in the `?` help. Other sections are unchanged (`frontend/src/sections/registry.ts`, `frontend/src/actions/registry.ts`).

**Staying current.** The page loads when opened, when the window is seen again, and once a minute while visible, so a running block grows in today's total. It asks for nothing while hidden. If two loads overlap, only the newer one counts (`frontend/src/timer/useHours.ts`).

**When something is off.** A run left going too long is out of the totals, and an orange line above the tiles says so. If the first load fails, a grey line says so and the rest of the app works. If a later load fails, the last numbers stay, with a line saying they may be out of date (`frontend/src/timer/Hours.tsx`).

**Compared to the plan:** no divergence. It passed review in one round.

## 3. Design decisions

### 3.1 Hours are a section of their own
Component: navigation, and the first screen of the focus timer. Before, the hours could be seen only through the API. After, they are one chord away. The scope chose a section over a dialog, because a dialog would switch off the timer's shortcuts while open. Days off (T12) and the checklist editor (T13) will go below the tiles.

### 3.2 Planner assumptions
- ASSUMED: the one palette row is labelled "Go to Hours". It is the generated row, so no section behaves differently.
- ASSUMED: times show as `3h 05m`, rounded down to the minute, so the page never claims time that wasn't worked.
- ASSUMED: the page reloads every 60 s while visible.
- ASSUMED: a failed reload keeps the last numbers and says they may be out of date, in grey. The line about a flagged run uses the attention colour.

## 4. Technical notes

- **The id `hours` is permanent** once the page has been opened, because the activity history stores it.
- **Two by two, not four across:** "37h 45m" in the wide Michroma font doesn't fit in a quarter of the window.
- **Tile number size:** the 42px is a literal `2.625rem`, because no font-size token exists for it. It matches the "42px or more" rule in `docs/design.md`. Not blocking.
- **Up to a minute behind:** once T8 adds start, pause and stop, an open Hours page won't notice them until its next reload. Recorded in `docs/TODO.md`.

## 5. Check before merging

- **The look.** The owner hasn't approved it. The screenshots are in the PR (invented data). A med PR merges without waiting for that, so approval is recorded as open in `docs/TODO.md`.
- A flagged run can't be fixed from the app yet, though the page says it is left out "until it is fixed". The fix dialog is a later task of the epic.
- The page shows zeros in real use until T8 lands.

## 6. Docs updated

- `docs/architecture.md`: the reviewer's sentence on `shortcut`, and where the Hours code lives.
- `docs/manual-tests/hours-section.md`: new test page. Its setup script was run once, and the API gave the figures it printed; the rows themselves haven't been run.
- `docs/manual-tests/productive-hours.md`: no longer says that no screen shows the hours.
- `docs/TESTING_AND_EVALUATION.md`: Chat row S1 lists the fourth navigation link.
- `docs/TODO.md`: approval of the look, and the T8 follow-up.
- `README.md`: the focus timer is now "In progress".
- `docs/manual-tests/command-palette.md` was already updated by the implementation (rows 1, 2 and 8).

## 7. Manual testing for this branch

Setup, the `seed`, `up` and `down` commands, and what "count the loads" means: [`docs/manual-tests/hours-section.md`](../manual-tests/hours-section.md). Rows 12 to 14 are rows 1, 2 and 8 of [`command-palette.md`](../manual-tests/command-palette.md).

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Four tiles show the hours | `. "$TEMP/miles-pr317/env.sh"; seed work`, then open `/hours` | The heading `Hours`, then four tiles in this order, with the times the command printed: `Today`, `This week`, `Average per working day`, `Off task today`. No line about a flagged run | browser | ✅ auto: heading and four tiles in order, 2h 45m / 2h 45m / 0h 41m / 0h 25m as printed, no flag line, 0 console errors |
| 2 | No working day gives a dash | `. "$TEMP/miles-pr317/env.sh"; seed daysoff`, then open `/hours` | `Average per working day` shows `–`. The other three tiles show times | browser | ✅ auto: average shows `–`, the other three 2h 45m / 2h 45m / 0h 25m |
| 3 | A flagged run is said in words | `. "$TEMP/miles-pr317/env.sh"; seed flagged`, then open `/hours` | Above the tiles, in orange: `A run is flagged. It is left out of these totals until it is fixed.` The tiles show the printed times, without the flagged run | browser | ✅ auto: orange flag line above the tiles, exact text; tiles as printed |
| 4 | `Alt H` opens it from any screen, also while typing | Open `/chat`, click into the text box and press Alt+H. Then open `/calendar` and press Alt+H | Both times Hours opens at `/hours`, and `hours` in the navigation is marked as the current page | browser | ✅ auto: from the focused chat box and from calendar, Alt+H gave `/hours` with `hours` marked current |
| 5 | A running block shows in today's total by itself | `. "$TEMP/miles-pr317/env.sh"; seed running`, open `/hours` straight away and wait 70 seconds without touching the page | `Today` goes up by at least a minute, with no reload of the page | browser | ✅ auto: Today 0h 30m, then 0h 31m after 70 s, same page (marker kept) |
| 6 | It doesn't load each second | Open `/hours`, count the loads, wait 30 seconds without touching the page, and count again | The second count is the same as the first, or 1 higher | browser | ✅ auto: load count 2, still 2 after 30 s |
| 7 | It loads again when the window is seen | Open `/hours`, count the loads, run `window.dispatchEvent(new Event('focus'))` in the page and count again after a second | The second count is 1 higher (2 if the minute's own reload fell in between) | browser | ✅ auto: load count 2 to 3 after the focus event |
| 8 | A failed reload keeps the numbers | `. "$TEMP/miles-pr317/env.sh"; seed work`, open `/hours`, then `. "$TEMP/miles-pr317/env.sh"; down` and wait 65 seconds. Afterwards run `. "$TEMP/miles-pr317/env.sh"; up` and wait 65 seconds | After `down`: `Couldn't refresh. These numbers may be out of date.` in grey, and the tiles unchanged. After `up`, the line goes away by itself | browser | ✅ auto: grey refresh line with tiles unchanged after down; line gone after up |
| 9 | A failed first load is quiet, and the rest still works | `. "$TEMP/miles-pr317/env.sh"; down`, then open `/hours`. Click `home` in the navigation. Afterwards run `. "$TEMP/miles-pr317/env.sh"; up` | Hours shows its heading and `Couldn't load hours.` in grey, with no tiles. `home` opens Home | browser | ✅ auto: heading and grey `Couldn't load hours.`, no tiles; home opened Home (its backend-down state) |
| 10 | Everything fits at 800 x 600 | `. "$TEMP/miles-pr317/env.sh"; seed flagged`, set the window to 800 x 600 and open `/hours`. Then run in the page: `document.querySelectorAll('.tile-number').forEach(e => e.textContent = '37h 45m'); [document.documentElement.scrollWidth <= innerWidth, [...document.querySelectorAll('.tile-number')].every(e => e.scrollWidth <= e.clientWidth && e.clientHeight < 80)]` | `home`, `chat`, `calendar`, `hours` and `log a lapse` are on one line in the header. The tiles are two by two, all above the command line. The script gives `[true, true]` | browser | ✅ auto: window would not resize, so run in an 800x600 frame in the page: nav on one line, tiles 2x2 above the command line, `[true, true]` (same at 784x561) |
| 11 | The look | `. "$TEMP/miles-pr317/env.sh"; seed flagged`, then open `/hours` at 1280 x 800 and at 800 x 600 | The owner is happy with the tiles, the orange line and the spacing | human | 👤 human |
| 12 | Go to a section without the mouse | Open `/`. Press Ctrl+K, type `cal`, press Enter. Then press Ctrl+K, type `go hom`, press Enter | The palette opens with the cursor in its field. The first Enter shows Calendar at `/calendar`, the second shows Home at `/`. The palette is closed both times | browser | ✅ auto: cursor in field; `cal` gave `/calendar`, `go hom` gave `/`, palette closed both times |
| 13 | The palette lists everything, with shortcuts | Open `/` and press Ctrl+K | Six rows in this order: `go to home`, `go to chat`, `go to calendar`, `go to hours` with `Alt H`, `log a lapse` with `L`, `show keyboard shortcuts` with `?`. The first is outlined | browser | ✅ auto: six rows in order with Alt H, L, ?; first outlined |
| 14 | Shortcut help | Open `/` and press `?`. Press Esc. Press `?` again and activate `close` | A dialog headed `Keyboard shortcuts` lists `go to hours` `Alt H`, `log a lapse` `L`, `open the command palette` `Ctrl K` and `show keyboard shortcuts` `?`. Esc and `close` both close it | browser | ✅ auto: dialog lists the four shortcuts; Esc and `close` (Enter on it) both closed it |

### Verification run
- Commit: 5f9b151 · Date: 2026-12-24 · Result: PASS
- ✅ 13 · ❌ 0 · 👤 1 (of which 0 were automatable rows that could not run)
- Row 10 ran in an 800x600 frame inside the page, not a resized window.
- No GIFs exported: exporting downloads a file, which needs the owner's permission.

## 8. Recommendation

Ready to merge once Verify passes, row 10 above all. No further changes suggested on this branch.
