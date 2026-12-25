# PR #332: Focus timer shortcuts, fix dialog and the warning before a run is flagged (issues #294 and #341, epic #121 T9)

## 1. Criticality
Criticality: high

- Technical risk: high. This is the first time real runs and pauses are stored, in tables that held no real data until now, and each finished run adds a permanent activity entry. If a shortcut stored the wrong thing (a pause of the wrong kind, a run ended by mistake, a fix with the wrong minutes), the owner's productive hours would be wrong. Reverting the PR would not put that right: the records would stay, nothing in the app edits a finished run, and a fix is permanent. The warning adds no such risk, because it stores nothing and closing it sends nothing. The code is well covered by tests. Reviews: two rounds for the first build, three with the warning, one for a correction to this summary and one for the merge with main. The last one approved the code as it is now.
- Design decisions: high. The focus timer works end to end for the first time (§3.1), and it feeds the main measure of the #1 goal. The warning alone would be med: a contained addition to a core part (§3.3).
- Considered higher: critical, which a solo project doesn't have. No critical criterion is met either: nothing existing is rewritten, exposed or deleted.
- Criteria resting only on testing-table rows: 2, 3, 8, 9, 19, 21

Those six are all `browser` rows. The automated tests use an invented text box, invented screens and a stand-in for modal dialogs, and they don't type real keys. So only these rows check Chat's own text box (2), the real screens (3), focus returning in a real browser (8 and 9), that keys typed as the warning appears are kept (19), and that Tab and Enter work on its `close` button (21).

### 1.1 Formal review checklist

- **Decide the limit and the warning point.** For this PR you asked to keep 3 hours, with the warning 30 minutes before the flag. Issue #321 and `plan/MASTER_PLAN.md` record 4 hours as your decision of 2026-12-24. The merge with main took 4 hours and left the warning at 2 h 30 min, so it now comes 90 minutes before the flag. You can:
  - **leave it as it is**, which needs no change;
  - **move the warning to 3 h 30 min**, which means changing `WARN_AFTER` and the tests and rows that state it;
  - **go back to 3 hours**, which means undoing PR #336, already on main. The warning is then 30 minutes before the flag without moving it.

  §3.4 lists what each change needs.
- **Irreversible: what gets stored.** Run rows 2, 6 and 8 and read what `last` prints: the right pause kinds, one run for a double press, and one activity entry per finished run.
- **Irreversible: from the merge on, every press in the real app is real data.** Try the timer on a temporary database first (the setup in §7 does that).
- **Run rows 2, 3, 8, 9, 19 and 21 by hand.** Nothing else checks those criteria, and Verify was skipped. A script ran them on the merged code and they passed (§5).
- **Confirm `Alt W`.** It closes the warning, and you didn't ask for it (§3.3).
- **Confirm that the warning isn't a modal dialog,** unlike the Dialog in `docs/design.md` (§3.3).
- **Confirm the model in §1.2**, above all what a fix keeps when the run was left paused (§3.2).
- **Look** at the timer line, the fix dialog and the warning (rows 17 and 28; screenshots in `plan/issue-294-focus-timer-shortcuts-screenshots/`).
- **Run row 15**, the desktop window. Nobody has tried the shortcuts or the warning there.
- Risky code, if you read any: `writeFor` in `frontend/src/timer/useTimerCommands.ts` (what each shortcut does in each state), `confirm` in `frontend/src/timer/FixDialog.tsx` (what a fix sends) and `frontend/src/timer/useFlagWarning.ts` (when the warning shows).

### 1.2 How it works now

The timer measures real working time, so that your hours come from what happened and not from memory.

1. `Alt S` starts a run from any screen, even while typing.
2. `Alt N` pauses for a need and `Alt O` pauses off task. Neither counts as work. An off-task pause also restarts the 15-minute count.
3. `Alt S` resumes, and `Alt X` stops. The finished run counts in your hours.
4. After 2 h 30 min without any of these, running or paused, a warning shows the time left. It stays until you close it. Closing it changes nothing; pausing, resuming or stopping starts the count again or ends the run.
5. Past 4 hours the run is flagged and counts for nothing. Any of the four shortcuts then asks how many minutes of that last stretch to keep. The answer is 0 unless you type more, and it is final.

A shortcut that makes no sense at that moment does nothing.

You could adjust: the keys, the 4-hour limit, the warning point, the default of 0, how much a fix may keep, and which pauses restart the 15 minutes.

## 2. What was built

Until now the timer could be seen but not used: the line at the bottom of every screen showed its state, and only a script could change it.

**Four shortcuts.** They are ordinary entries in the shared action list, so they also appear in the `Ctrl+K` palette and the `?` help (`frontend/src/actions/registry.ts`). An entry only announces what the owner asked for. The timer line decides what that means.

**Deciding on the real state.** The line on screen can be up to a minute behind, for example when a second window changed the timer. So each shortcut first asks the backend for the current state, then acts, or does nothing if the action doesn't fit. If something changes in the moment between, the backend refuses and the line reloads without an error. A second press while the first is still being handled is ignored (`frontend/src/timer/useTimerCommands.ts`).

**Fixing a run left going.** A flagged run counts for nothing until the owner says how much of it was real. The dialog says when the stretch began and has one field, "Minutes to keep", at 0. `Enter` confirms and `Esc` leaves the run flagged. A key still held from opening the dialog can't confirm it, and one confirm sends one request, because a fix can't be undone (`frontend/src/timer/FixDialog.tsx`).

**The warning before the flag (#341).** Real work could be flagged simply because nobody touched the timer for 4 hours. Now a pop-up near the top of the window appears at 2 h 30 min and counts down to the flag. Only its `close` button or `Alt W` closes it. It never takes the keyboard, so typing carries on and the timer's shortcuts still work.

The backend says how long is left until the warning and until the flag. When a countdown runs out, the page asks again before it shows anything, so a run stopped elsewhere isn't warned about. If the stretch ends while the pop-up is open, it says so: the run was flagged, has ended, or has been started, paused or resumed since (`frontend/src/timer/useFlagWarning.ts`, `WarningPopup.tsx`).

**When something fails.** The timer stays as it was and a muted "timer action failed" shows on the line until the next shortcut. Typing is never interrupted. A failed fix shows its error in the dialog, which stays open for another try.

**Hints.** The line shows "Alt S start" when idle and "Alt S fix" when flagged.

**Compared to the plan:** no divergence in what was built. The fix accepts 0 to 240 minutes, as the issue asks, taken from the backend's constant. The warning was added to the plan and to this PR at the owner's request. One point of that request no longer holds: it said to keep the 3-hour limit, and main has since raised it to 4 (§3.4).

## 3. Design decisions

### 3.1 The timer works from the keyboard, everywhere
Component: the focus timer, a core part of MILES. Before, the owner couldn't record any work time. After, starting, pausing and stopping take one key press each on any screen. The issue and the epic scope chose this. While any dialog is open the shortcuts do nothing, and the owner presses `Esc` first (scope A11). The warning is not such a dialog.

### 3.2 A run left going is settled by the owner, with 0 as the default
Component: what counts as productive time, which is core. MILES never guesses how long the owner worked; the default errs low. The scope chose this over ending the run at the limit, which could count hours nobody worked. **One consequence isn't said on screen:** if the run was left *paused*, the minutes kept lengthen the pause and add no working time, but "Minutes to keep" could be read as work.

### 3.3 MILES warns before it flags
Component: the limit on a run, part of the core timer. Before, a run was flagged with no notice, and all of it stopped counting until fixed. After, the owner has 90 minutes to press a key and keep the time (§3.4). The owner chose the point, the pop-up and how it closes. Three choices are the planner's:

- **`Alt W` also closes it.** Not asked for. CLAUDE.md rule 7 wants a keyboard route, and Tab to the button is slower.
- **It isn't a modal dialog,** unlike `docs/design.md`. A modal one would take the keys being typed, switch off pause and stop, and close on a second `Esc`.
- **A paused run is warned about too,** because a pause left for more than 4 hours is flagged as well.

The planner's assumptions, word for word from the plan:

- ASSUMED: the warning point is a constant in the backend's rules, adjusted by editing it (because "can be adjusted" asks for no screen, and the 3-hour limit is adjusted the same way).
- ASSUMED: the warning is not a modal dialog, unlike `docs/design.md`'s Dialog, and it opens without the owner asking (because a modal one would take the keys being typed, switch off pause and stop, and close on a second Esc).
- ASSUMED: it shows once for each stretch, and again after a page reload while that stretch is still past the point and not flagged (because nothing about the closing is stored, and showing it again is safer than losing it).
- ASSUMED: with another dialog open, the warning appears behind it and can be used once that dialog closes (because interrupting a dialog would lose what is being typed).
- ASSUMED: the timer's shortcuts work while the warning is up (because pausing or stopping is what the owner would do on seeing it).
- ASSUMED: `Alt W` closes it, as well as Tab to its button (because manual steps must be fast, and nothing else uses the chord).
- ASSUMED: if it is still open when its stretch is over, it drops the countdown and says that the run was flagged, has ended, or has been started, paused or resumed since; a new stretch that reaches the point takes its place (because it may not vanish by itself and must not say something false).
- ASSUMED: it appears only inside MILES, with no system notification or sound, and a window that was hidden shows it on return if the run is not yet flagged (because neither was asked for).
- ASSUMED: it is shown near the top of the window and may cover the navigation until closed (because the text box, the reason prompt and the command dock are at the bottom).

The first one was written before the merge with main: the limit it mentions is now 4 hours, and is still adjusted the same way.

### 3.4 The limit is 4 hours, and the warning comes 90 minutes before it
A run is flagged once a stretch is longer than 4 hours, a fix keeps at most 240 minutes, and the warning comes at 2 h 30 min. This PR sets only the warning point. The limit and the 240 came from main with PR #336 (issue #321). They apply to a pause left open as well.

The plan's assumption, word for word:

- ASSUMED: after merging main the limit is main's 4 hours and the warning stays at 2 h 30 min, so it comes 90 minutes before the flag (because this PR never set the limit, the owner named 2 h 30 min, and the owner hasn't said yet whether the warning should move).

The owner hasn't settled this yet (§1.1). What each change would need:

**To move the warning to 3 h 30 min:**

- `WARN_AFTER` in `src/miles/timer/rules.py`.
- Seven backend test cases that state the point or the time left. In `tests/test_timer_runs.py`: `test_the_constants`, `test_each_pause_and_resume_starts_the_countdown_again` and `test_the_countdown_follows_a_clock_set_back`. In `tests/test_api_timer.py`: `test_a_run_from_start_to_stop` and the first three cases of `test_the_countdown_to_the_warning_and_the_flag`. The frontend's tests use invented times and don't fail.
- Rows of the test page (§7): `back=8990` becomes `12590` (rows 18, 19 and 27), `back=9000` becomes `12600` (rows 21 to 25), about `90:00` becomes about `30:00` (rows 18 and 23), and the 2 h 30 min in rows 18 and 21 changes.
- The 2 h 30 min in `docs/architecture.md` and `docs/TODO.md`.

**To go back to 3 hours:**

- Undo PR #336: `CAP` and `FIX_MAX_MINUTES` in `src/miles/timer/rules.py`, its tests in `tests/test_timer_runs.py`, `tests/test_timer_totals.py` and `tests/test_api_timer.py`, and the docs and epic files that state 4 hours or 240.
- This PR's countdown tests in the same files, which state the time left to a 4-hour limit.
- Rows of the test page (§7): the limit in row 10 becomes 180, about `90:00` becomes about `30:00` (rows 18 and 23), and `back=14390` becomes `10790` (row 26).
- The decision of 2026-12-24 in `plan/MASTER_PLAN.md`.

Both lists of tests come from making each change in a temporary copy and running the timer's backend tests.

### 3.5 Smaller choices of the first build
The planner's assumptions, word for word from the plan ("chord" means a shortcut with `Alt`):

- ASSUMED: the dialog accepts 0 to the backend's `FIX_MAX_MINUTES`, which is 180 until #321 merges and 240 after (because the issue says to take the limit from the backend's constant, and raising it is #321's work; accepting 240 now would send values the backend refuses).
- ASSUMED: the state answer carries the limit as `fix_max_minutes` (because the frontend has no other way to read the backend's constant, and a copy would have to be changed by hand).
- ASSUMED: a chord pressed while the previous chord's request is out is ignored (because it makes a double press send one change, and a local request takes milliseconds).
- ASSUMED: a failed action shows "timer action failed" in muted text on the timer line until the next chord (because "shown quietly" rules out a popup and the attention colour).
- ASSUMED: a fix that fails keeps the dialog open with an error line and can be retried (because that is how the lapse dialog fails, and nothing was stored).
- ASSUMED: the readout words are "Alt S start" when idle and "Alt S fix" when flagged, taken from the registry (because one chord is enough to show, and any of the four opens the fix).
- ASSUMED: while the failed note shows, a flagged line says only "flagged", without "left going since …" (because both don't fit at 800 px, and the fix dialog still says when the stretch began).

The first one was written before the merge with main: #321 is now merged in, so the maximum is 240.

## 4. Technical notes

- **No schema change, dependency or new route.** The state answer gains three fields: the most minutes a fix accepts, and the seconds left until the warning and until the flag.
- **Adjusting the warning point:** edit `WARN_AFTER` in `src/miles/timer/rules.py`, keep it below the limit, and restart MILES. The tests pin 2 h 30 min, so they need editing too (§3.4).
- **Overlapping answers.** A change takes its place in the order when its answer arrives, so a reload asked for while it was out can't put the old state back on screen.
- **While the timer can't be read,** the warning's countdown updates only about once a minute. The pop-up says it may be out of date.
- **A request that never returns** would leave the shortcuts dead until the page is reloaded, because API calls have no timeout. Unlikely with a local backend, and nothing wrong is stored.
- **An open Hours page** can stay up to a minute behind after a start, pause, stop or fix. The plan didn't decide this.
- **Two small display gaps:** a second failure in a row isn't read out by a screen reader, and one rare combination makes the line 24 px too long at 800 px.
- **An outdated comment:** `secondsSince` in `frontend/src/timer/useTimer.ts` says "Whole seconds" but returns fractions. Users notice nothing.
- **Calendar's keys and the timer's.** Main now registers Calendar's six plain keys (`D W P T N R`) as actions that exist only on Calendar (PR #352). `N` and `W` are also timer keys, but with `Alt`, so they don't clash. The Calendar test "leaves the timer's Alt chords alone" would no longer notice Calendar's keys accepting `Alt`, because the timer's action matches first. `shortcuts.test.ts` and `ReasonPrompt.test.tsx` would.
- **For T10 (#295):** starting goes through one function (`writeFor`), which is where the checklist goes in front.

The open points are in `docs/TODO.md`.

## 5. Check before merging

- The formal review checklist (§1.1).
- **Not tested by anyone:** the desktop window (row 15), a screen reader (rows 16 and 28), and Chrome or Edge themselves.
- **The warning only shows inside MILES.** With the window hidden there is no sound or system notification, so a run can still be flagged unseen.
- **An open dialog can hide it.** The palette covers most of the warning at 800 x 600, and `Alt W` does nothing until the palette closes.
- **Main is merged in** (up to PR #352). PR #350 has reached main since, and merges without a conflict.
- **Verify was skipped.** On the current code, row 1 passes, and a script ran rows 2 to 14, 18 to 27, 29 and 30 with the times in §7. All gave the expected result. It used headless Chromium at 800 x 600 on Linux, with the built UI, the real backend and temporary databases. That checks the rows; it doesn't replace Verify on the laptop.
- **CI passes** on the merged code, backend and frontend.

## 6. Docs updated

- `docs/manual-tests/focus-timer-shortcuts.md`: the test page for this PR, now with the warning's rows.
- `docs/manual-tests/focus-timer-routes.md`: the screens now call the routes, and the state has three more fields.
- `docs/manual-tests/focus-timer-readout.md`: links to the new page, and the hints on the line.
- `docs/manual-tests/command-palette.md`: the five new actions in the palette and the help.
- `docs/architecture.md`: where the shortcuts, the dialog and the warning live, the warning point, the new fields, and 0 to 240 minutes for a fix.
- `docs/design.md`: the hints and the failure note on the timer line, and the look of the warning.
- `docs/TODO.md`: the open points of §3 and §4, including the limit and the warning point. The merge removed the item about moving this PR to the 4-hour limit, because that is done.
- `docs/TESTING_AND_EVALUATION.md` needs no change, because newer features have their own page.

## 7. Manual testing for this branch

Setup, `t`, `last`, "break the writes" and "mend the writes": [`docs/manual-tests/focus-timer-shortcuts.md`](../manual-tests/focus-timer-shortcuts.md), which has rows 1 to 28 under the same numbers. Rows 29 and 30 are rows 2 and 8 of [`command-palette.md`](../manual-tests/command-palette.md). They open Home; on Calendar the palette and the help also list Calendar's six actions at the end, which [`calendar-shortcuts.md`](../manual-tests/calendar-shortcuts.md) covers.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Automated tests | `npm --prefix frontend test -- --run src/timer src/actions src/activity/ReasonPrompt.test.tsx src/sections/CalendarControls.test.tsx && uv run pytest -q tests/test_api_timer.py tests/test_timer_runs.py` | Exit code 0, and every test passes | cli | pending |
| 2 | The four shortcuts, from Chat's text box | Run `t reset`. Open `/chat`, click into the text box and type `ab`. Press Alt+S, Alt+N, Alt+S, Alt+O, Alt+S, Alt+X, about a second apart. Then run `last` | The timer line shows in turn: `running`, `paused · need`, `running`, `paused · off task`, `running`, then `timer idle` with `Alt S start`. The box still has focus and holds only `ab`. `last` ends with `last=stopped minutes=0 pauses=needs,off_task` | browser | pending |
| 3 | They work on every screen | Run `t reset`. On each of `/`, `/calendar`, `/hours` and `/nowhere`, press Alt+S, then Alt+N, then Alt+X | On each screen: `running`, then `paused · need`, then `timer idle`. Calendar stays on the same dates | browser | pending |
| 4 | A shortcut that doesn't fit changes nothing | Run `t reset` and open `/`. Press Alt+N, Alt+O and Alt+X. Press Alt+S twice, two seconds apart. Press Alt+N, then Alt+O. Run `last` | `timer idle` after the first three. `running` after both Alt+S presses, with the time still counting on. `paused · need` after both pause keys. No error text at any point. `last` ends with `last=open minutes=- pauses=needs` | browser | pending |
| 5 | A stale window acts on the real state | Run `t reset`, open `/`, then run `t start 'pause={"kind":"needs"}'`. In the page press Alt+O. Then press Alt+S | After Alt+O: `paused · need`, not `off task`. After Alt+S: `running`. No error text | browser | pending |
| 6 | A double press starts one run | Run `t reset` and `last`. Open `/` and press Alt+S twice as fast as possible. Run `last` again | `running`. `runs` is exactly 1 higher than before | browser | pending |
| 7 | Every shortcut opens the fix dialog while flagged | Run `t reset start back=15000` and reload `/`. Press Alt+S, then Esc. Do the same with Alt+N, Alt+O and Alt+X | Each time a dialog `Fix the timer` opens and says `This stretch began` with the weekday, day, month and time of 4 hours 10 minutes ago, then `and was left going.` It has one field, `Minutes to keep`, holding `0`, selected. After each Esc the timer line is still orange and flagged | browser | pending |
| 8 | Confirming a fix, and focus comes back | Run `t reset start back=15000` and `last`. Open `/chat`, click into the text box, press Alt+S, type `30` and press Enter. Run `last` | The dialog closes, the text box has focus, and the timer line shows `timer idle`. `last` shows the same `runs`, `entries` 1 higher, and `last=fixed minutes=30 pauses=none` | browser | pending |
| 9 | Esc doesn't fix, and focus comes back | Run `t reset start back=15000`. Open `/chat`, click into the text box, press Alt+X, type `30`, press Esc. Press Alt+X again, look, and press Esc. Run `last` | The text box has focus after each Esc. The second time the field holds `0` again. `last` ends with `last=open minutes=- pauses=none` | browser | pending |
| 10 | Only whole minutes up to the limit are accepted | Run `t reset start back=15000` and `curl -s http://127.0.0.1:8775/api/timer`, and note `fix_max_minutes` (240). Reload `/`, press Alt+S, and enter in turn: the limit plus 1, `-1`, `1.5`, and an empty field, pressing Enter after each. Then enter the limit itself and press Enter. Run `last` | Each of the first four keeps the dialog open with `Enter a whole number from 0 to` and the limit. The limit itself closes it, and `last` ends with `last=fixed`, `minutes=` the limit, and `pauses=none` | browser | pending |
| 11 | A held key doesn't confirm the dialog it opened | Run `t reset start back=15000` and reload `/`. Press Ctrl+K, type `stop the`, then press Enter and hold it for 3 seconds. Release it. Press Esc. Then hold Alt+S for 3 seconds | Both times the fix dialog opens and stays open with `0` in the field and no error line, and the run is still flagged | browser | pending |
| 12 | A failed action is quiet and changes nothing | Run `t reset start`. Open `/chat`, break the writes, click into the text box, press Alt+X and type `ab`. Mend the writes and press Alt+X | After the first Alt+X: the time, `running` and a muted `timer action failed`, with no dialog or popup, and `ab` in the box. After the second: `timer idle`, without the note | browser | pending |
| 13 | A failed fix can be retried | Run `t reset start back=15000`. Reload `/`, press Alt+S, break the writes, type `5` and press Enter. Run `t`. Then run `window.fetch = window.real` in the page, put focus back in the field and press Enter | First `The run wasn't fixed. Try again.` in the dialog, which stays open with `5`, and `t` prints `flagged`. Then the dialog closes and the timer line shows `timer idle` | browser | pending |
| 14 | The note fits beside a flagged run at 800 x 600 | Run `t reset start back=15000`. Set the window to 800 x 600 and reload `/`. Run `window.fetch = () => Promise.reject(new TypeError("Failed to fetch"))` in the page, then press Alt+S within 30 seconds | The timer line shows `flagged`, `Alt S fix` and a muted `timer action failed`, all fully readable on one line beside the command line. The date is left out while the note shows | browser | pending |
| 15 | The desktop window | Stop the backend. Run `npm run build`, then the desktop command of [`command-palette.md`](../manual-tests/command-palette.md) (row 12's setup). In the window press Alt+S, Alt+N, Alt+S, Alt+X on Home and again from Chat's text box | The same states as in row 2. No window menu opens, no beep sounds and nothing is typed into the box | human | 👤 human |
| 16 | A screen reader hears it | With Narrator or NVDA on, run `t reset start back=15000`, open `/` and press Alt+S. Press Enter. Then press Alt+S to start a run, break the writes and press Alt+X | It reads the dialog's title, when the stretch began, and the field's label. After the failure it reads `Timer action failed` once. A second failure in a row isn't read out (known, see `docs/TODO.md`) | human | 👤 human |
| 17 | The look | Look at the timer line idle, flagged and after a failed action, and at the fix dialog, at 1280 x 800 and 800 x 600 | They fit the MILES style in `docs/design.md`, and the key names read clearly beside the words | human | 👤 human |
| 18 | The warning appears at 2 h 30 min and counts down | Run `t reset start back=8990`, reload `/`, and watch for 30 seconds | No pop-up at first. Within about 10 seconds a `Timer warning` pop-up appears near the top: `Nothing has started, paused, resumed or stopped the timer since` with the day and time, `The run will be flagged in`, and about `90:00` in orange, counting down each second. Below it a `close Alt W` button | browser | pending |
| 19 | Keys being typed are neither lost nor close it | Run `t reset start back=8990`, open `/chat`, click into the text box and keep typing words with spaces until the pop-up appears, and for a few seconds after | The text box keeps the focus and holds everything typed. The pop-up stays | browser | pending |
| 20 | Esc and clicking outside don't close it | With the pop-up of row 18, press Esc ten times fast. Click the page beside it. Tab to `close` and press Esc five times | The pop-up is still there and counting | browser | pending |
| 21 | Closing changes nothing, three ways | Run `t reset start back=9000`, reload `/` and click `close`. Reload, Tab to `close` and press Enter. Reload, press Alt+W. Then run `t` | Each time the pop-up closes and the timer line still shows `running`. After a reload of a stretch still past 2 h 30 min it shows again. `t` prints `running` | browser | pending |
| 22 | Once for each stretch | Run `t reset start back=9000`, reload `/`, click `close`, then wait 2 minutes and dispatch `focus` as in row 10 of [`focus-timer-readout.md`](../manual-tests/focus-timer-readout.md) | No pop-up comes back | browser | pending |
| 23 | A paused run is warned about too | Run `t reset start 'pause={"kind":"needs"}' back=9000`, reload `/` | The pop-up, with about `90:00` counting down, while the timer line shows `paused · need` | browser | pending |
| 24 | The shortcuts work under it, and it says so | Run `t reset start back=9000`, reload `/`, press Alt+N | The timer line shows `paused · need`. The pop-up stays and says `The timer has been started, paused or resumed since, so this warning no longer applies.` | browser | pending |
| 25 | A stop from a second window | Run `t reset start back=9000`, reload `/`, run `t stop`, then dispatch `focus` | The pop-up stays and says `The run has ended, so there is nothing left to flag.` | browser | pending |
| 26 | The flag arrives while it is open | Run `t reset start back=14390`, reload `/`, wait 15 seconds. Then press Alt+S | The countdown reaches the end, then the pop-up says `The run has been flagged. Press Alt S to fix it.` and the timer line is orange. Alt+S opens the fix dialog | browser | pending |
| 27 | Another dialog keeps the keyboard | Run `t reset start back=8990`, reload `/`, press Ctrl+K at once and wait 15 seconds. Press Esc | The palette keeps the focus, with the pop-up dimmed behind it. After Esc the pop-up is clear and usable | browser | pending |
| 28 | The warning's look and sound | In the desktop window of row 15, at 1280 x 800 and 800 x 600, with the pop-up of row 18 (set the state with the backend on the window's database). With Narrator or NVDA on, let it appear | It reads clearly over the page in the MILES style and doesn't cover the bottom bar or the reason prompt. The screen reader says that the run will be flagged soon and that Alt W closes the warning | human | 👤 human |
| 29 | The palette lists everything, with shortcuts | Open `/` and press Ctrl+K | Eleven rows in this order: `go to home`, `go to chat`, `go to calendar`, `go to hours` with `Alt H`, `log a lapse` with `L`, `start or resume the timer` with `Alt S`, `pause the timer for a need` with `Alt N`, `pause the timer off task` with `Alt O`, `stop the timer` with `Alt X`, `close the timer warning` with `Alt W`, `show keyboard shortcuts` with `?`. The first is outlined | browser | pending |
| 30 | Shortcut help | Open `/` and press `?`. Press Esc. Press `?` again and activate `close` | A dialog headed `Keyboard shortcuts` lists `go to hours` `Alt H`, `log a lapse` `L`, `start or resume the timer` `Alt S`, `pause the timer for a need` `Alt N`, `pause the timer off task` `Alt O`, `stop the timer` `Alt X`, `close the timer warning` `Alt W`, `open the command palette` `Ctrl K` and `show keyboard shortcuts` `?`. Esc and `close` both close it | browser | pending |

### Verification run
- Skipped (--skip-verify: cloud run)

## 8. Ready to merge?

Yes, once the owner has done the formal review in §1.1. The code is approved, the checks pass and nothing conflicts. It is rated high, so it is merged by hand.

The first point of that review, the limit and the warning point, can be settled before the merge or in a follow-up: moving either later changes no stored data. A run that is flagged at 3 hours but not at 4, or the other way round, only changes state while it is still open.

Suggested, not blocking: say in the fix dialog, when the run was left paused, that the minutes kept are pause time (§3.2).

## Cloud handoff
Issue: #294
PR: #332
Branch: feat/issue-294-focus-timer-shortcuts
Base: main
Plan: plan/issue-294-focus-timer-shortcuts.md
Reviewed: a36bd2963b85eacc627ae74809cc69b5d73109c6
Needs Verify: none
