# PR #332: Focus timer shortcuts and fix dialog (issue #294, epic #121 T9)

## 1. Criticality
Criticality: high

- Technical risk: high. This is the first time real work runs, pauses and permanent activity entries are stored, in tables that held no real data until now. If a shortcut stored the wrong thing (a pause of the wrong kind, a run ended by mistake, a fix with the wrong minutes), the owner's productive hours would be wrong. Reverting the PR would remove the shortcuts but leave those records: nothing in the app edits a finished run, and a fix is permanent. The code is well covered by tests, and needed two review rounds.
- Design decisions: high. The focus timer works end to end for the first time (§3.1), and it feeds the main measure of the #1 goal.
- Considered higher: critical, which a solo project doesn't have. No critical criterion is met either: nothing existing is rewritten, exposed or deleted.
- Criteria resting only on testing-table rows: 2 (Chat's own text box), 3 (the real screens), 8 and 9 (focus returns in a real browser)

The automated tests use an invented text box and invented screens, and jsdom has no modal dialog, so a stand-in gives focus back there. That is why those four rows matter.

### 1.1 Formal review checklist

- **Irreversible: what gets stored.** Run rows 2, 6 and 8 and read what `last` prints: the right pause kinds, one run for a double press, and one activity entry per finished run.
- **Irreversible: from the merge on, every press in the real app is real data.** Try the timer on a temporary database first (the setup in §7 does that).
- **Confirm the model in §1.2**, above all §3.2 (what a fix keeps when the run was left paused).
- **Confirm the limit** of 180 minutes for now (§3.3).
- **Run rows 2, 3, 8 and 9 by hand.** They are the only check of these points: the shortcuts work from Chat's own text box and on every real screen, and focus returns after the fix dialog closes. Verify was skipped in the cloud.
- **Look** at the timer line and the dialog (row 17; screenshots in `plan/issue-294-focus-timer-shortcuts-screenshots/`).
- **Run row 15**, the desktop window. Nobody has tried the shortcuts there.
- Risky code, if you read any: `writeFor` in `frontend/src/timer/useTimerCommands.ts` (what each shortcut does in each state) and `confirm` in `frontend/src/timer/FixDialog.tsx` (what a fix sends).

### 1.2 How it works now

The timer measures real working time, so that your hours come from what happened and not from memory.

1. `Alt S` starts a run from any screen, even while typing.
2. `Alt N` pauses for a need and `Alt O` pauses off task. Neither pause counts as work. An off-task pause also restarts the 15-minute count; a need doesn't.
3. `Alt S` resumes, and `Alt X` stops. The finished run counts in your hours and goes into the activity history.
4. If you go over 3 hours without starting, pausing, resuming or stopping, the run is flagged and counts for nothing. Any of the four shortcuts then asks how many minutes of that last stretch to keep. The answer is 0 unless you type more, and it is final.

A shortcut that makes no sense at that moment does nothing.

You could adjust: the keys, the 3-hour limit, the default of 0, how much a fix may keep, and which pauses restart the 15 minutes.

## 2. What was built

Until now the timer could be seen but not used: the line at the bottom of every screen showed its state, and only a script could change it.

**Four shortcuts.** They are ordinary entries in the shared action list, so they also appear in the `Ctrl+K` palette and the `?` help (`frontend/src/actions/registry.ts`). An entry only announces what the owner asked for. The timer line decides what that means.

**Deciding on the real state.** The line on screen can be up to a minute behind, for example when a second window changed the timer. So each shortcut first asks the backend for the current state, then acts, or does nothing if the action doesn't fit. If something changes in the moment between, the backend refuses and the line reloads without an error. A second press while the first is still being handled is ignored (`frontend/src/timer/useTimerCommands.ts`).

**Fixing a run left going.** A flagged run counts for nothing until the owner says how much of it was real. The dialog says when the stretch began and has one field, "Minutes to keep", at 0. `Enter` confirms and `Esc` leaves the run flagged. A key still held from opening the dialog can't confirm it, and one confirm sends one request, because a fix can't be undone (`frontend/src/timer/FixDialog.tsx`).

**When something fails.** The timer stays as it was and a muted "timer action failed" shows on the line until the next shortcut. Typing is never interrupted. A failed fix shows its error in the dialog, which stays open for another try.

**Hints.** The line shows "Alt S start" when idle and "Alt S fix" when flagged.

**Compared to the plan:** no divergence. The first review found the failure note cut off beside a flagged run at 800 px, and key names in lower case. Both are fixed, and the first added an assumption to the plan (§3.4, last item).

## 3. Design decisions

### 3.1 The timer works from the keyboard, everywhere
Component: the focus timer, a core part of MILES. Before, the owner couldn't record any work time. After, starting, pausing and stopping take one key press each on any screen. The issue and the epic scope chose this. While any dialog is open the shortcuts do nothing, and the owner presses `Esc` first (scope A11).

### 3.2 A run left going is settled by the owner, with 0 as the default
Component: what counts as productive time, which is core. MILES never guesses how long the owner worked; the default errs low. The scope chose this over ending the run at the 3-hour cap, which could add up to 3 hours nobody worked. **One consequence isn't said on screen:** if the run was left *paused*, the minutes kept lengthen the pause and add no working time. That follows the scope (§3.3), but "Minutes to keep" could be read as work.

### 3.3 The limit comes from the backend: 180 minutes for now
The issue says 0 to 240, taken from the backend's constant, and that constant is 180 until #321 raises it. ASSUMED: the dialog follows the constant, because accepting 240 now would send values the backend refuses. It needs no UI change when #321 merges.

### 3.4 Smaller choices by the planner
- ASSUMED: the state answer carries the limit as `fix_max_minutes`, because the frontend has no other way to read it, and a copy would have to be changed by hand.
- ASSUMED: a shortcut pressed while the previous one's request is out is ignored, because it makes a double press send one change, and a local request takes milliseconds.
- ASSUMED: a failed action shows "timer action failed" in muted text until the next shortcut, because "shown quietly" rules out a popup and the attention colour.
- ASSUMED: a failed fix keeps the dialog open with an error line and can be retried, because that is how the lapse dialog fails, and nothing was stored.
- ASSUMED: the hints are "Alt S start" and "Alt S fix", because one shortcut is enough to show, and any of the four opens the fix.
- ASSUMED: while the failure note shows, a flagged line says only "flagged", without the date, because both don't fit at 800 px, and the dialog still says when the stretch began.

## 4. Technical notes

- **No schema change, dependency or new route.** The state answer gains one field.
- **Overlapping answers.** A change takes its place in the order when its answer arrives, so a reload asked for while it was out can't put the old state back on screen.
- **A request that never returns** would leave the shortcuts dead until the page is reloaded, because API calls have no timeout. Unlikely with a local backend, and nothing wrong is stored. In `docs/TODO.md`.
- **An open Hours page** can stay up to a minute behind after an action. The plan didn't decide this, so the entry in `docs/TODO.md` stays open.
- **Two small display gaps** are in `docs/TODO.md`: a second failure in a row isn't read out by a screen reader, and one rare combination makes the line 24 px too long at 800 px.
- **For T10 (#295):** starting goes through one function (`writeFor`), which is where the checklist goes in front.

## 5. Check before merging

- The formal review checklist (§1.1).
- **Not tested by anyone:** the desktop window (row 15), a screen reader (row 16), and Chrome or Edge themselves. The browser runs used Chromium.
- **Verify was skipped.** While writing this summary, rows 2 to 14 were run once by script in headless Chromium at 800 x 600 on Linux, against the real backend and a temporary database, and all gave the expected result. That checks the rows; it doesn't replace Verify on the laptop.

## 6. Docs updated

- `docs/manual-tests/focus-timer-shortcuts.md`: new test page.
- `docs/manual-tests/focus-timer-routes.md`: the screens now call the routes, and the state has one more field.
- `docs/manual-tests/focus-timer-readout.md`: links to the new page.
- `docs/architecture.md`: where the shortcuts and the dialog live, and the new field.
- `docs/design.md`: the hints and the failure note on the timer line.
- `docs/TODO.md`: four follow-ups added, and the entries on the Hours page and the look of the line updated.
- `docs/manual-tests/command-palette.md` was already updated by the implementation. `docs/TESTING_AND_EVALUATION.md` needs no change, because newer features have their own page.

## 7. Manual testing for this branch

Setup, `t`, `last`, "break the writes" and "mend the writes": [`docs/manual-tests/focus-timer-shortcuts.md`](../manual-tests/focus-timer-shortcuts.md). Rows 18 and 19 are rows 2 and 8 of [`command-palette.md`](../manual-tests/command-palette.md).

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Automated tests | `npm --prefix frontend test -- --run src/timer src/actions src/activity/ReasonPrompt.test.tsx src/sections/CalendarControls.test.tsx && uv run pytest -q tests/test_api_timer.py` | Exit code 0, and every test passes | cli | pending |
| 2 | The four shortcuts, from Chat's text box | Run `t reset`. Open `/chat`, click into the text box and type `ab`. Press Alt+S, Alt+N, Alt+S, Alt+O, Alt+S, Alt+X, about a second apart. Then run `last` | The timer line shows in turn: `running`, `paused · need`, `running`, `paused · off task`, `running`, then `timer idle` with `Alt S start`. The box still has focus and holds only `ab`. `last` ends with `last=stopped minutes=0 pauses=needs,off_task` | browser | pending |
| 3 | They work on every screen | Run `t reset`. On each of `/`, `/calendar`, `/hours` and `/nowhere`, press Alt+S, then Alt+N, then Alt+X | On each screen: `running`, then `paused · need`, then `timer idle`. Calendar stays on the same dates | browser | pending |
| 4 | A shortcut that doesn't fit changes nothing | Run `t reset` and open `/`. Press Alt+N, Alt+O and Alt+X. Press Alt+S twice, two seconds apart. Press Alt+N, then Alt+O. Run `last` | `timer idle` after the first three. `running` after both Alt+S presses, with the time still counting on. `paused · need` after both pause keys. No error text at any point. `last` ends with `last=open minutes=- pauses=needs` | browser | pending |
| 5 | A stale window acts on the real state | Run `t reset`, open `/`, then run `t start 'pause={"kind":"needs"}'`. In the page press Alt+O. Then press Alt+S | After Alt+O: `paused · need`, not `off task`. After Alt+S: `running`. No error text | browser | pending |
| 6 | A double press starts one run | Run `t reset` and `last`. Open `/` and press Alt+S twice as fast as possible. Run `last` again | `running`. `runs` is exactly 1 higher than before | browser | pending |
| 7 | Every shortcut opens the fix dialog while flagged | Run `t reset start back=11400` and reload `/`. Press Alt+S, then Esc. Do the same with Alt+N, Alt+O and Alt+X | Each time a dialog `Fix the timer` opens and says `This stretch began` with the weekday, day, month and time of 3 hours 10 minutes ago, then `and was left going.` It has one field, `Minutes to keep`, holding `0`, selected. After each Esc the timer line is still orange and flagged | browser | pending |
| 8 | Confirming a fix, and focus comes back | Run `t reset start back=11400` and `last`. Open `/chat`, click into the text box, press Alt+S, type `30` and press Enter. Run `last` | The dialog closes, the text box has focus, and the timer line shows `timer idle`. `last` shows the same `runs`, `entries` 1 higher, and `last=fixed minutes=30 pauses=none` | browser | pending |
| 9 | Esc doesn't fix, and focus comes back | Run `t reset start back=11400`. Open `/chat`, click into the text box, press Alt+X, type `30`, press Esc. Press Alt+X again, look, and press Esc. Run `last` | The text box has focus after each Esc. The second time the field holds `0` again. `last` ends with `last=open minutes=- pauses=none` | browser | pending |
| 10 | Only whole minutes up to the limit are accepted | Run `t reset start back=11400` and `curl -s http://127.0.0.1:8775/api/timer`, and note `fix_max_minutes` (180, or 240 once #321 has merged). Reload `/`, press Alt+S, and enter in turn: the limit plus 1, `-1`, `1.5`, and an empty field, pressing Enter after each. Then enter the limit itself and press Enter. Run `last` | Each of the first four keeps the dialog open with `Enter a whole number from 0 to` and the limit. The limit itself closes it, and `last` ends with `last=fixed`, `minutes=` the limit, and `pauses=none` | browser | pending |
| 11 | A held key doesn't confirm the dialog it opened | Run `t reset start back=11400` and reload `/`. Press Ctrl+K, type `stop the`, then press Enter and hold it for 3 seconds. Release it. Press Esc. Then hold Alt+S for 3 seconds | Both times the fix dialog opens and stays open with `0` in the field and no error line, and the run is still flagged | browser | pending |
| 12 | A failed action is quiet and changes nothing | Run `t reset start`. Open `/chat`, break the writes, click into the text box, press Alt+X and type `ab`. Mend the writes and press Alt+X | After the first Alt+X: the time, `running` and a muted `timer action failed`, with no dialog or popup, and `ab` in the box. After the second: `timer idle`, without the note | browser | pending |
| 13 | A failed fix can be retried | Run `t reset start back=11400`. Reload `/`, press Alt+S, break the writes, type `5` and press Enter. Run `t`. Then run `window.fetch = window.real` in the page, put focus back in the field and press Enter | First `The run wasn't fixed. Try again.` in the dialog, which stays open with `5`, and `t` prints `flagged`. Then the dialog closes and the timer line shows `timer idle` | browser | pending |
| 14 | The note fits beside a flagged run at 800 x 600 | Run `t reset start back=11400`. Set the window to 800 x 600 and reload `/`. Run `window.fetch = () => Promise.reject(new TypeError("Failed to fetch"))` in the page, then press Alt+S within 30 seconds | The timer line shows `flagged`, `Alt S fix` and a muted `timer action failed`, all fully readable on one line beside the command line. The date is left out while the note shows | browser | pending |
| 15 | The desktop window | Stop the backend. Run `npm run build`, then the desktop command of [`command-palette.md`](../manual-tests/command-palette.md) (row 12's setup). In the window press Alt+S, Alt+N, Alt+S, Alt+X on Home and again from Chat's text box | The same states as in row 2. No window menu opens, no beep sounds and nothing is typed into the box | human | 👤 human |
| 16 | A screen reader hears it | With Narrator or NVDA on, run `t reset start back=11400`, open `/` and press Alt+S. Press Enter. Then press Alt+S to start a run, break the writes and press Alt+X | It reads the dialog's title, when the stretch began, and the field's label. After the failure it reads `Timer action failed` once. A second failure in a row isn't read out (known, see `docs/TODO.md`) | human | 👤 human |
| 17 | The look | Look at the timer line idle, flagged and after a failed action, and at the fix dialog, at 1280 x 800 and 800 x 600 | They fit the MILES style in `docs/design.md`, and the key names read clearly beside the words | human | 👤 human |
| 18 | The palette lists everything, with shortcuts | Open `/` and press Ctrl+K | Ten rows in this order: `go to home`, `go to chat`, `go to calendar`, `go to hours` with `Alt H`, `log a lapse` with `L`, `start or resume the timer` with `Alt S`, `pause the timer for a need` with `Alt N`, `pause the timer off task` with `Alt O`, `stop the timer` with `Alt X`, `show keyboard shortcuts` with `?`. The first is outlined | browser | pending |
| 19 | Shortcut help | Open `/` and press `?`. Press Esc. Press `?` again and activate `close` | A dialog headed `Keyboard shortcuts` lists `go to hours` `Alt H`, `log a lapse` `L`, `start or resume the timer` `Alt S`, `pause the timer for a need` `Alt N`, `pause the timer off task` `Alt O`, `stop the timer` `Alt X`, `open the command palette` `Ctrl K` and `show keyboard shortcuts` `?`. Esc and `close` both close it | browser | pending |

### Verification run
- Skipped (--skip-verify: cloud run; the laptop's /autoship-land may verify later)

## 8. Ready to merge?

Yes, once the owner has done the formal review in §1.1. It is rated high, so it is merged by hand.

Suggested, not blocking: say in the fix dialog when the run was left paused, that the minutes kept are pause time (§3.2).

## Cloud handoff
Issue: #294
PR: #332
Branch: feat/issue-294-focus-timer-shortcuts
Base: main
Plan: plan/issue-294-focus-timer-shortcuts.md
Reviewed: f85d32a3d6a69a79578151d84c306a583c577a27
Needs Verify: none
