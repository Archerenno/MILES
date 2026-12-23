# PR 282: Command palette and keyboard shortcuts (#49, ML-28)

Issue: #49. PR: #282.

## 1. Criticality
Criticality: med

- Technical risk: med. This is frontend only, with no new dependency, no stored data and no outside calls, so reverting the PR puts everything right. It is not low because it adds a page-wide key listener to the shell, which every screen uses: a fault there could swallow keys or run an action at the wrong moment on any screen (§4.1). One acceptance criterion, the desktop window, also has no automated test.
- Design decisions: med. The owner gets a new way to reach and run what already exists (§3.1), plus the `L` key (§3.2). The sections and the lapse log work as before.
- Considered higher: high on design, because this is the keyboard entry point that later epics plug into. It didn't apply: the palette adds a faster route to existing features and changes nothing about how MILES achieves its outcomes. High on technical risk didn't apply because nothing would remain after a revert. The one `human` row (13, a real screen reader) isn't a criterion's only check: tests cover the dialog, search field and list roles, and focus.
- Criteria resting only on testing-table rows: 12 (works in the desktop window)

## 2. What was built

### 2.1 One list of actions
Until now each keyboard feature wired up its own keys, so nothing could list them or notice two features claiming the same one. There is now a single list of actions (`frontend/src/actions/registry.ts`). Each entry has a name and what it does, and optionally extra search words, a shortcut and the section it belongs to. The palette, the shortcuts and the help are all generated from it, so a later epic adds one entry and gets all three. Every section appears as "Go to ..." without an entry.

### 2.2 Command palette and command line
The owner presses `Ctrl+K`, types a few letters and presses `Enter`. Every typed word must start a word of the action's name or search words, so `go cal` finds Calendar while stray letters in the middle of a word don't match. A slim bar along the bottom of every screen shows `>` and `Ctrl K`, and opens the same palette when clicked. Closing the palette returns focus to where it was, and does so before the action runs, so the action starts from the right place (`Commands.tsx`).

### 2.3 Shortcuts and their help
One listener handles every shortcut in the list. It ignores plain keys while the owner is typing, and lets a section or the reason prompt use a key first. `?` lists the shortcuts that work on the current screen. A test fails if two actions claim the same shortcut where both would work.

### 2.4 Logging a lapse from the keyboard
"Log a lapse" (#233) is the first real action in the list. It opens the existing dialog from the palette or with `L`, and focus then returns to where the owner was instead of always going to the header button.

### 2.5 Compared with the plan
Built as planned, and approved in the first review round. No section has an action of its own yet, so section-only shortcuts are checked by automated tests with an invented action, not by hand.

## 3. Design decisions

### 3.1 The palette is the main keyboard route
- **Component:** the shell, which is around every screen, so it is core.
- **Before and after:** moving between sections meant tabbing to the navigation or clicking. Now it is `Ctrl+K`, a few letters and `Enter`.
- **Who chose:** the issue. The planner added (`ASSUMED:`) that sections get no shortcuts of their own.

### 3.2 `L` logs a lapse
- **Component:** the lapse log, a small part of the activity history.
- **Before and after:** it took a click or tabbing to the header button. Now one key opens it from any screen, unless the owner is typing or a dialog is open. It only opens the dialog and saves nothing by itself.
- **Who chose:** the planner (`ASSUMED:`), because frequent actions should have a shortcut and `L` was free.

### 3.3 Dialogs block every shortcut
- **Component:** all dialogs.
- **Before and after:** while a dialog is open, no shortcut runs, `Ctrl+K` included. The owner closes the dialog first.
- **Who chose:** the planner (`ASSUMED:`), because an action running behind a dialog would surprise. The alternative was to let `Ctrl+K` through.

### 3.4 Calendar's keys are not in the help
- **Component:** Calendar.
- **Before and after:** `D W P T N R` work as before and are shown on Calendar's buttons, but `?` doesn't list them, so the help is incomplete there.
- **Who chose:** the planner (`ASSUMED:`), because the issue leaves calendar actions out of scope.

## 4. Technical notes

### 4.1 Risks
- **A page-wide listener.** If its checks were wrong, a letter typed into a note could open a dialog, or a key could do nothing. Tests cover typing, held keys, dialogs, keys already used, and AltGr.
- **Holding `Ctrl+K`** may trigger the browser's own `Ctrl+K` in a browser tab, because repeats aren't blocked. The effect is a nuisance and loses nothing.
- **Calendar's keys do nothing straight after the palette opens Calendar,** because they need focus inside the section. This was already so when focus was elsewhere, but the palette makes it easier to notice.

### 4.2 Conventions
- A shortcut equal to a global one is a clash even if it belongs to a section, because both would work there (`ASSUMED:`).
- The clash test sees only the list. Keys handled inside a section or the reason prompt must be checked by hand.
- The rule for ignoring plain keys moved to the shared shortcut code (`actions/shortcuts.ts`) and is unchanged.
- The palette and help are native modal dialogs, so the browser keeps focus inside them.

## 5. Check before merging

- Row 12: nobody has tried this in the real desktop window. The author checked it in headless Edge, which uses the same engine. The row's debugging command is also untried; if it fails, press the keys by hand.
- Row 13: nobody has tried a real screen reader.
- `CLAUDE.md` rule 7 still says "once ML-28 (#49) lands". It can lose that condition after the merge. It is outside what this stage may edit.

## 6. Docs updated

- `docs/architecture.md`: who may open the lapse log.
- `docs/TODO.md`: removed three finished #49 entries, corrected the Calendar keys and "UI not built" entries, and added three (held `Ctrl+K`, screen reader, shortcut choices to confirm).
- `docs/manual-tests/command-palette.md`: new, the table in §7 with its setup.

The build itself had already updated `docs/architecture.md`, `docs/design.md` and `docs/conventions/frontend.md`.

## 7. Manual testing for this branch

Setup, including the command for row 12, is in `docs/manual-tests/command-palette.md`.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Go to a section without the mouse | Open `/`. Press Ctrl+K, type `cal`, press Enter. Then press Ctrl+K, type `go ho`, press Enter | The palette opens with the cursor in its field. The first Enter shows Calendar at `/calendar`, the second shows Home at `/`. The palette is closed both times | browser | ✅ auto: `cal`+Enter showed `/calendar`, `go ho`+Enter showed `/`, field focused, palette closed both times (the first Ctrl+K right after page load did not register; every later one did) |
| 2 | The palette lists everything, with shortcuts | Open `/` and press Ctrl+K | Four rows in this order: `go to home`, `go to calendar`, `log a lapse` with `L`, `show keyboard shortcuts` with `?`. The first is outlined | browser | ✅ auto: four rows in order with `L` and `?`, first outlined |
| 3 | Arrows move and wrap | Open `/`, press Ctrl+K, then the up arrow, then the down arrow | The outline goes to the last row, then back to the first | browser | ✅ auto: up selected the last row, down went back to the first |
| 4 | Nothing matches | Open `/`, press Ctrl+K, type `zzz`, press Enter | `No matching action` shows. Enter does nothing and the palette stays open | browser | ✅ auto: `No matching action`, Enter left the palette open on `/` |
| 5 | Esc closes and gives focus back | Open `/`, press Tab until `calendar` in the navigation is outlined, press Ctrl+K, type `cal`, press Esc | The palette closes, the page is still Home, and `calendar` in the navigation has focus | browser | ✅ auto: palette closed on Home, `calendar` link focused and outlined |
| 6 | The command line opens the palette on every screen | Open `/`, `/calendar` and `/nowhere`. On each, click the bar along the bottom | Each screen has the bar, with a green `>` at the left and `Ctrl K` at the right. A click opens the palette | browser | ✅ auto: bar with green `>` and `Ctrl K` on `/`, `/calendar` and `/nowhere`; a click opened the palette on each |
| 7 | The command line stays in view | Set the window to 800 x 600, open `/calendar` and scroll to the end. Then press Ctrl+K | The bar stays at the bottom while scrolling, and the end of the page isn't hidden behind it. The whole palette fits in the window | browser | 👤 Chrome would not resize the window (stayed 1536 px wide when asked for 800x600) |
| 8 | Shortcut help | Open `/` and press `?`. Press Esc. Press `?` again and activate `close` | A dialog headed `Keyboard shortcuts` lists `log a lapse` `L`, `open the command palette` `Ctrl K` and `show keyboard shortcuts` `?`. Esc and `close` both close it | browser | ✅ auto: `Keyboard shortcuts` listed the three entries; Esc and `close` (activated with Enter) both closed it |
| 9 | `L` opens the lapse log | Open `/`, press Tab until `calendar` in the navigation is outlined, press `L`, then Esc | The lapse dialog opens with nothing chosen. After Esc, `calendar` has focus again | browser | ✅ auto: lapse dialog opened with no radio checked; after Esc `calendar` had focus |
| 10 | Plain keys are text while typing | Open `/`, press `L`, move to the note field and type `l?`. Press Esc. Then press Ctrl+K and type `l?` | Both fields contain `l?`, and no other dialog opens | browser | ✅ auto: note field and palette field both held `l?`, no other dialog opened |
| 11 | No shortcut runs behind a dialog | Open `/`, press `L`, then Ctrl+K. Press Esc, then `?`, then `L` | While the lapse dialog is open, Ctrl+K opens nothing, in MILES or the browser. While the help is open, `L` does nothing | browser | ✅ auto: Ctrl+K over the lapse dialog opened nothing and was default-prevented; `L` over the help did nothing |
| 12 | The palette and shortcuts work in the desktop window | Start the window as above. In it, press Ctrl+K, type `cal`, press Enter. Press `?`, then Esc. Press `L`, then Esc. By script: connect to `http://127.0.0.1:9333`, press the same keys on its page and read the page after each | The window shows Calendar, then the `Keyboard shortcuts` dialog, then the lapse dialog. Each Esc closes the open dialog | cli | ✅ auto: by script over port 9333, window showed Calendar, shortcuts dialog, lapse dialog; each Esc closed; 0 exceptions or 5xx |
| 13 | Usable with a screen reader | Turn on Narrator (Ctrl+Windows+Enter). Open `/`, press Ctrl+K, press the down arrow twice, type `zzz`, press Esc | Narrator says the dialog `Command palette` and the field `Search actions`, then each row as it is selected, then `No matching action`. After Esc it reads where focus returned | human | 👤 human |

### Verification run
- Commit: 3a0e17e · Date: 2026-12-24 · Result: PARTIAL
- ✅ 11 · ❌ 0 · 👤 2 (of which 1 was an automatable row that could not run)
- Row 7: Chrome would not resize its window to 800x600, so the small-window behaviour was not observed.
- No GIFs were saved: exporting one downloads a file, which was not approved for this run.

## 8. Recommendation

**Ready to merge?** Yes, once row 12 passes.

**Suggested further changes?** None needed first. The held `Ctrl+K` fix is small and could be done on this branch or later.
