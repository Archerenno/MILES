# PR #332: Focus timer shortcuts, fix dialog and the warning before a run is flagged (issues #294 and #341, epic #121 T9)

## 1. Criticality
Criticality: high

- Technical risk: high. This is the first time real runs and pauses are stored, in tables that held no real data until now, and each finished run adds a permanent activity entry. If a shortcut stored the wrong thing (a pause of the wrong kind, a run ended by mistake, a fix with the wrong minutes), the owner's productive hours would be wrong. Reverting the PR would not put that right: the records would stay, nothing in the app edits a finished run, and a fix is permanent. The warning adds no such risk, because it stores nothing and closing it sends nothing. The code is well covered by tests. Reviews: two rounds for the first build, three with the warning, then one each for a correction to this summary, an earlier merge with main, and the latest merge with the moved warning. The last one approved the code as it is now.
- Design decisions: high. The focus timer works end to end for the first time (§3.1), and it feeds the main measure of the #1 goal. The warning alone would be med: a contained addition to a core part (§3.3).
- Considered higher: critical, which a solo project doesn't have. No critical criterion is met either: nothing existing is rewritten, exposed or deleted.
- Criteria resting only on testing-table rows: 2, 3, 8, 9, 19, 21

Those six are all `browser` rows. The automated tests use an invented text box, invented screens and a stand-in for modal dialogs, and they don't type real keys. So only these rows check Chat's own text box (2), the real screens (3), focus returning in a real browser (8 and 9), that keys typed as the warning appears are kept (19), and that Tab and Enter work on its `close` button (21).

### 1.1 Formal review checklist

- **Irreversible: what gets stored.** Run rows 2, 6 and 8 and read what `last` prints: the right pause kinds, one run for a double press, and one activity entry per finished run.
- **Irreversible: from the merge on, every press in the real app is real data.** Try the timer on a temporary database first (the setup in §7 does that).
- **Run rows 2, 3, 8, 9, 19 and 21 by hand.** Nothing else checks those criteria. Verify ran them in Chrome on the laptop and they passed (§7).
- **Confirm `Alt W`.** It closes the warning, and you didn't ask for it (§3.3).
- **Confirm that the warning isn't a modal dialog,** unlike the Dialog in `docs/design.md` (§3.3).
- **Confirm the model in §1.2**, above all what a fix keeps when the run was left paused (§3.2).
- **Look** at the timer line, the fix dialog and the warning (rows 17 and 28; screenshots in `plan/issue-294-focus-timer-shortcuts-screenshots/`).
- **Row 15**, the desktop window: tried by the owner, with one key in Chat not confirmed (§7).
- Risky code, if you read any: `writeFor` in `frontend/src/timer/useTimerCommands.ts` (what each shortcut does in each state), `confirm` in `frontend/src/timer/FixDialog.tsx` (what a fix sends) and `frontend/src/timer/useFlagWarning.ts` (when the warning shows).

### 1.2 How it works now

The timer measures real working time, so that your hours come from what happened and not from memory.

1. `Alt S` starts a run from any screen, even while typing.
2. `Alt N` pauses for a need and `Alt O` pauses off task. Neither counts as work. An off-task pause also restarts the 15-minute count.
3. `Alt S` resumes, and `Alt X` stops. The finished run counts in your hours.
4. After 3 h 30 min without any of these, running or paused, a warning shows the time left. It stays until you close it. Closing it changes nothing; pausing, resuming or stopping starts the count again or ends the run.
5. Past 4 hours the run is flagged and counts for nothing. Any of the four shortcuts then asks how many minutes of that last stretch to keep. The answer is 0 unless you type more, and it is final.

A shortcut that makes no sense at that moment does nothing.

You could adjust: the keys, the 4-hour limit, the warning point, the default of 0, how much a fix may keep, and which pauses restart the 15 minutes.

## 2. What was built

Until now the timer could be seen but not used: the line at the bottom of every screen showed its state, and only a script could change it.

**Four shortcuts.** They are ordinary entries in the shared action list, so they also appear in the `Ctrl+K` palette and the `?` help (`frontend/src/actions/registry.ts`). An entry only announces what the owner asked for. The timer line decides what that means.

**Deciding on the real state.** The line on screen can be up to a minute behind, for example when a second window changed the timer. So each shortcut first asks the backend for the current state, then acts, or does nothing if the action doesn't fit. If something changes in the moment between, the backend refuses and the line reloads without an error. A second press while the first is still being handled is ignored (`frontend/src/timer/useTimerCommands.ts`).

**Fixing a run left going.** A flagged run counts for nothing until the owner says how much of it was real. The dialog says when the stretch began and has one field, "Minutes to keep", at 0. `Enter` confirms and `Esc` leaves the run flagged. A key still held from opening the dialog can't confirm it, and one confirm sends one request, because a fix can't be undone (`frontend/src/timer/FixDialog.tsx`).

**The warning before the flag (#341).** Real work could be flagged simply because nobody touched the timer for 4 hours. Now a pop-up near the top of the window appears at 3 h 30 min and counts down the last 30 minutes to the flag. Only its `close` button or `Alt W` closes it. It never takes the keyboard, so typing carries on and the timer's shortcuts still work.

The backend says how long is left until the warning and until the flag. When a countdown runs out, the page asks again before it shows anything, so a run stopped elsewhere isn't warned about. If the stretch ends while the pop-up is open, it says so: the run was flagged, has ended, or has been started, paused or resumed since (`frontend/src/timer/useFlagWarning.ts`, `WarningPopup.tsx`).

**When something fails.** The timer stays as it was and a muted "timer action failed" shows on the line until the next shortcut. Typing is never interrupted. A failed fix shows its error in the dialog, which stays open for another try.

**Hints.** The line shows "Alt S start" when idle and "Alt S fix" when flagged.

**Compared to the plan:** no divergence in what was built. The fix accepts 0 to 240 minutes, as the issue asks, taken from the backend's constant. The warning was added to the plan and to this PR at the owner's request. Its times have changed since: the plan's criteria still say a warning at 2 h 30 min and a 3-hour limit, and it is now 3 h 30 min and 4 hours, both by the owner's decision (§3.4).

## 3. Design decisions

### 3.1 The timer works from the keyboard, everywhere
Component: the focus timer, a core part of MILES. Before, the owner couldn't record any work time. After, starting, pausing and stopping take one key press each on any screen. The issue and the epic scope chose this. While any dialog is open the shortcuts do nothing, and the owner presses `Esc` first (scope A11). The warning is not such a dialog.

### 3.2 A run left going is settled by the owner, with 0 as the default
Component: what counts as productive time, which is core. MILES never guesses how long the owner worked; the default errs low. The scope chose this over ending the run at the limit, which could count hours nobody worked. **One consequence isn't said on screen:** if the run was left *paused*, the minutes kept lengthen the pause and add no working time, but "Minutes to keep" could be read as work.

### 3.3 MILES warns before it flags
Component: the limit on a run, part of the core timer. Before, a run was flagged with no notice, and all of it stopped counting until fixed. After, the owner has 30 minutes to press a key and keep the time (§3.4). The owner chose the point, the pop-up and how it closes. Three choices are the planner's:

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

### 3.4 The limit is 4 hours, and the warning comes 30 minutes before it
A run is flagged once a stretch is longer than 4 hours, a fix keeps at most 240 minutes, and the warning comes at 3 h 30 min. All three apply to a pause left open as well. This PR sets only the warning point. The limit and the 240 came from main with PR #336 (issue #321).

The owner chose both times. When the limit rose from 3 hours to 4, the warning first stayed at 2 h 30 min. The owner then moved it to 3 h 30 min and accepted the 4-hour flag. That settles this assumption, quoted word for word from the plan:

- ASSUMED: after merging main the limit is main's 4 hours and the warning stays at 2 h 30 min, so it comes 90 minutes before the flag (because this PR never set the limit, the owner named 2 h 30 min, and the owner hasn't said yet whether the warning should move).

**Settled by the owner:** the warning did move, so the 2 h 30 min and the 90 minutes in that line no longer apply.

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
- **Adjusting the warning point:** edit `WARN_AFTER` in `src/miles/timer/rules.py`, keep it below the limit, and restart MILES. Tests in `tests/test_timer_runs.py` and `tests/test_api_timer.py` pin 3 h 30 min, so they need editing too, as do the rows of §7 that state it.
- **Overlapping answers.** A change takes its place in the order when its answer arrives, so a reload asked for while it was out can't put the old state back on screen.
- **While the timer can't be read,** the warning's countdown updates only about once a minute. The pop-up says it may be out of date.
- **A request that never returns** would leave the shortcuts dead until the page is reloaded, because API calls have no timeout. Unlikely with a local backend, and nothing wrong is stored.
- **An open Hours page** can stay up to a minute behind after a start, pause, stop or fix. The plan didn't decide this.
- **Two small display gaps:** a second failure in a row isn't read out by a screen reader, and one rare combination makes the line 24 px too long at 800 px.
- **An outdated comment:** `secondsSince` in `frontend/src/timer/useTimer.ts` says "Whole seconds" but returns fractions. Users notice nothing.
- **Calendar's keys and the timer's.** Main now registers Calendar's six plain keys (`D W P T N R`) as actions that exist only on Calendar (PR #352). `N` and `W` are also timer keys, but with `Alt`, so they don't clash. The Calendar test for this was removed, because the timer's action matches first and it would no longer notice Calendar's keys accepting `Alt`. `shortcuts.test.ts` and `ReasonPrompt.test.tsx` cover it.
- **For T10 (#295):** starting goes through one function (`writeFor`), which is where the checklist goes in front.

The open points are in `docs/TODO.md`.

## 5. Check before merging

- The formal review checklist (§1.1).
- **Not tested:** `Alt N` from Chat in the desktop window (row 15), Edge itself, and a screen reader (rows 16 and 28), which the owner dropped.
- **The warning only shows inside MILES.** With the window hidden there is no sound or system notification, so a run can still be flagged unseen.
- **An open dialog can hide it.** The palette covers most of the warning at 800 x 600, and `Alt W` does nothing until the palette closes.
- **Main has moved on since the last merge into this branch.** PR #349 (one-click launch) is on main and not in this branch. It merges without a conflict, but no checks have run on the two together. It changes how the desktop window starts, so it matters most for row 15.
- **Verify has run on the laptop** (§7). Before that, row 1 passed and a script ran rows 2 to 14, 18 to 27, 29 and 30. All gave the expected result, except that row 22 waited 65 seconds and not the 2 minutes it asks for. The script used headless Chromium at 800 x 600 on Linux, with the built UI, the real backend and temporary databases.
- **Also checked in Chromium** by the executor and the reviewer: no warning at 2 h 30 min or just before 3 h 30 min, the flag just past 4 hours, the shortcuts and `Alt W` while typing in Chat and in the checklist's add field, and none of them acting while Chat's delete dialog is open.
- **CI passes** on the current code, backend and frontend.
- **Not caused by this PR:** on the Hours page, the checklist's "Not saved" line can be hidden behind the command line. It is the same on main and already in `docs/TODO.md`.

## 6. Docs updated

- `docs/manual-tests/focus-timer-shortcuts.md`: the test page for this PR, now with the warning's rows.
- `docs/manual-tests/focus-timer-routes.md`: the screens now call the routes, and the state has three more fields.
- `docs/manual-tests/focus-timer-readout.md`: links to the new page, and the hints on the line.
- `docs/manual-tests/command-palette.md`: the five new actions in the palette and the help.
- `docs/architecture.md`: where the shortcuts, the dialog and the warning live, the warning point, the new fields, and 0 to 240 minutes for a fix.
- `docs/design.md`: the hints and the failure note on the timer line, and the look of the warning.
- `docs/TODO.md`: the open points of §3 and §4, including the tests to edit when the warning point changes. The item about moving this PR to the 4-hour limit is gone, because that is done.
- `docs/TESTING_AND_EVALUATION.md` needs no change, because newer features have their own page.

## 7. Manual testing for this branch

Setup, `t`, `last`, "break the writes" and "mend the writes": [`docs/manual-tests/focus-timer-shortcuts.md`](../manual-tests/focus-timer-shortcuts.md), which has rows 1 to 28 under the same numbers. Rows 29 and 30 are rows 2 and 8 of [`command-palette.md`](../manual-tests/command-palette.md). They open Home; on Calendar the palette and the help also list Calendar's six actions at the end, which [`calendar-shortcuts.md`](../manual-tests/calendar-shortcuts.md) covers.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Automated tests | `npm --prefix frontend test -- --run src/timer src/actions src/activity/ReasonPrompt.test.tsx src/sections/CalendarControls.test.tsx && uv run pytest -q tests/test_api_timer.py tests/test_timer_runs.py` | Exit code 0, and every test passes | cli | ✅ auto: exit 0; frontend 319 tests in 11 files and backend 112 tests passed |
| 2 | The four shortcuts, from Chat's text box | Run `t reset`. Open `/chat`, click into the text box and type `ab`. Press Alt+S, Alt+N, Alt+S, Alt+O, Alt+S, Alt+X, about a second apart. Then run `last` | The timer line shows in turn: `running`, `paused · need`, `running`, `paused · off task`, `running`, then `timer idle` with `Alt S start`. The box still has focus and holds only `ab`. `last` ends with `last=stopped minutes=0 pauses=needs,off_task` | browser | ✅ auto: line went running, paused · need, running, paused · off task, running, idle; box kept focus with only `ab`; last=stopped minutes=0 pauses=needs,off_task |
| 3 | They work on every screen | Run `t reset`. On each of `/`, `/calendar`, `/hours` and `/nowhere`, press Alt+S, then Alt+N, then Alt+X | On each screen: `running`, then `paused · need`, then `timer idle`. Calendar stays on the same dates | browser | ✅ auto: all four screens went running, paused · need, timer idle; Calendar stayed on 21 to 27 December 2026 |
| 4 | A shortcut that doesn't fit changes nothing | Run `t reset` and open `/`. Press Alt+N, Alt+O and Alt+X. Press Alt+S twice, two seconds apart. Press Alt+N, then Alt+O. Run `last` | `timer idle` after the first three. `running` after both Alt+S presses, with the time still counting on. `paused · need` after both pause keys. No error text at any point. `last` ends with `last=open minutes=- pauses=needs` | browser | ✅ auto: idle after the first three, running and counting through both starts, paused · need after both pauses, no error; last=open pauses=needs |
| 5 | A stale window acts on the real state | Run `t reset`, open `/`, then run `t start 'pause={"kind":"needs"}'`. In the page press Alt+O. Then press Alt+S | After Alt+O: `paused · need`, not `off task`. After Alt+S: `running`. No error text | browser | ✅ auto: paused · need after Alt+O, running after Alt+S, no error |
| 6 | A double press starts one run | Run `t reset` and `last`. Open `/` and press Alt+S twice as fast as possible. Run `last` again | `running`. `runs` is exactly 1 higher than before | browser | ✅ auto: two real presses 7 ms apart; running; runs 7 to 8 |
| 7 | Every shortcut opens the fix dialog while flagged | Run `t reset start back=15000` and reload `/`. Press Alt+S, then Esc. Do the same with Alt+N, Alt+O and Alt+X | Each time a dialog `Fix the timer` opens and says `This stretch began` with the weekday, day, month and time of 4 hours 10 minutes ago, then `and was left going.` It has one field, `Minutes to keep`, holding `0`, selected. After each Esc the timer line is still orange and flagged | browser | ✅ auto: all four opened the dialog with Sun 27 Dec, 03:53, one field at `0`, selected; orange and flagged after each Esc |
| 8 | Confirming a fix, and focus comes back | Run `t reset start back=15000` and `last`. Open `/chat`, click into the text box, press Alt+S, type `30` and press Enter. Run `last` | The dialog closes, the text box has focus, and the timer line shows `timer idle`. `last` shows the same `runs`, `entries` 1 higher, and `last=fixed minutes=30 pauses=none` | browser | ✅ auto: dialog closed, text box focused, timer idle; runs unchanged, entries 10 to 11, last=fixed minutes=30 pauses=none |
| 9 | Esc doesn't fix, and focus comes back | Run `t reset start back=15000`. Open `/chat`, click into the text box, press Alt+X, type `30`, press Esc. Press Alt+X again, look, and press Esc. Run `last` | The text box has focus after each Esc. The second time the field holds `0` again. `last` ends with `last=open minutes=- pauses=none` | browser | ✅ auto: text box focused after each Esc, field back at `0`; last=open pauses=none |
| 10 | Only whole minutes up to the limit are accepted | Run `t reset start back=15000` and `curl -s http://127.0.0.1:8775/api/timer`, and note `fix_max_minutes` (240). Reload `/`, press Alt+S, and enter in turn: the limit plus 1, `-1`, `1.5`, and an empty field, pressing Enter after each. Then enter the limit itself and press Enter. Run `last` | Each of the first four keeps the dialog open with `Enter a whole number from 0 to` and the limit. The limit itself closes it, and `last` ends with `last=fixed`, `minutes=` the limit, and `pauses=none` | browser | ✅ auto: 241, -1, 1.5 and empty each kept the dialog with `Enter a whole number from 0 to 240.`; 240 closed it; last=fixed minutes=240 pauses=none |
| 11 | A held key doesn't confirm the dialog it opened | Run `t reset start back=15000` and reload `/`. Press Ctrl+K, type `stop the`, then press Enter and hold it for 3 seconds. Release it. Press Esc. Then hold Alt+S for 3 seconds | Both times the fix dialog opens and stays open with `0` in the field and no error line, and the run is still flagged | browser | ✅ owner: worked as described; the run stayed flagged and no fix was sent |
| 12 | A failed action is quiet and changes nothing | Run `t reset start`. Open `/chat`, break the writes, click into the text box, press Alt+X and type `ab`. Mend the writes and press Alt+X | After the first Alt+X: the time, `running` and a muted `timer action failed`, with no dialog or popup, and `ab` in the box. After the second: `timer idle`, without the note | browser | ✅ auto: `running` with `timer action failed`, no dialog, `ab` in the box; after mending, timer idle without the note |
| 13 | A failed fix can be retried | Run `t reset start back=15000`. Reload `/`, press Alt+S, break the writes, type `5` and press Enter. Run `t`. Then run `window.fetch = window.real` in the page, put focus back in the field and press Enter | First `The run wasn't fixed. Try again.` in the dialog, which stays open with `5`, and `t` prints `flagged`. Then the dialog closes and the timer line shows `timer idle` | browser | ✅ auto: `The run wasn't fixed. Try again.` with `5` kept and state flagged; the retry closed the dialog, timer idle |
| 14 | The note fits beside a flagged run at 800 x 600 | Run `t reset start back=15000`. Set the window to 800 x 600 and reload `/`. Run `window.fetch = () => Promise.reject(new TypeError("Failed to fetch"))` in the page, then press Alt+S within 30 seconds | The timer line shows `flagged`, `Alt S fix` and a muted `timer action failed`, all fully readable on one line beside the command line. The date is left out while the note shows | browser | ✅ auto: `flagged`, `Alt S fix` and `timer action failed` in full on one line, no date (in an 800 x 600 frame, as Chrome would not resize) |
| 15 | The desktop window | Stop the backend. Run `npm run build`, then the desktop command of [`command-palette.md`](../manual-tests/command-palette.md) (row 12's setup). In the window press Alt+S, Alt+N, Alt+S, Alt+X on Home and again from Chat's text box | The same states as in row 2. No window menu opens, no beep sounds and nothing is typed into the box | human | 👤 partly: the owner saw no problem. The database shows all four keys working on Home, and Alt+S and Alt+X in Chat. Alt+N in Chat wasn't recorded in this window; it works there in Chrome |
| 16 | A screen reader hears it | With Narrator or NVDA on, run `t reset start back=15000`, open `/` and press Alt+S. Press Enter. Then press Alt+S to start a run, break the writes and press Alt+X | It reads the dialog's title, when the stretch began, and the field's label. After the failure it reads `Timer action failed` once. A second failure in a row isn't read out (known, see `docs/TODO.md`) | human | Dropped by the owner: MILES isn't developed or tested for accessibility |
| 17 | The look | Look at the timer line idle, flagged and after a failed action, and at the fix dialog, at 1280 x 800 and 800 x 600 | They fit the MILES style in `docs/design.md`, and the key names read clearly beside the words | human | 👤 partly: the owner is happy with the look in the desktop window. The failed-action line was seen only in row 14's screenshot, and the owner didn't report on the fix dialog's look separately |
| 18 | The warning appears at 3 h 30 min and counts down | Run `t reset start back=12590`, reload `/`, and watch for 30 seconds | No pop-up at first. Within about 10 seconds a `Timer warning` pop-up appears near the top: `Nothing has started, paused, resumed or stopped the timer since` with the day and time, `The run will be flagged in`, and about `30:00` in orange, counting down each second. Below it a `close Alt W` button | browser | ✅ auto: none at first, pop-up after 10 s at 30:00 in orange, counting down each second, with `close Alt W` |
| 19 | Keys being typed are neither lost nor close it | Run `t reset start back=12590`, open `/chat`, click into the text box and keep typing words with spaces until the pop-up appears, and for a few seconds after | The text box keeps the focus and holds everything typed. The pop-up stays | browser | ✅ auto: pop-up appeared mid-typing; box never lost focus and holds everything typed; pop-up stayed |
| 20 | Esc and clicking outside don't close it | With the pop-up of row 18, press Esc ten times fast. Click the page beside it. Tab to `close` and press Esc five times | The pop-up is still there and counting | browser | ✅ auto: still open and counting after ten Esc, a click outside, and five Esc on `close` |
| 21 | Closing changes nothing, three ways | Run `t reset start back=12600`, reload `/` and click `close`. Reload, Tab to `close` and press Enter. Reload, press Alt+W. Then run `t` | Each time the pop-up closes and the timer line still shows `running`. After a reload of a stretch still past 3 h 30 min it shows again. `t` prints `running` | browser | ✅ auto: click, Enter and Alt+W each closed it with the line on running; it showed again after each reload; state running |
| 22 | Once for each stretch | Run `t reset start back=12600`, reload `/`, click `close`, then wait 2 minutes and dispatch `focus` as in row 10 of [`focus-timer-readout.md`](../manual-tests/focus-timer-readout.md) | No pop-up comes back | browser | ✅ auto: waited 120 s and dispatched `focus`; no pop-up came back |
| 23 | A paused run is warned about too | Run `t reset start 'pause={"kind":"needs"}' back=12600`, reload `/` | The pop-up, with about `30:00` counting down, while the timer line shows `paused · need` | browser | ✅ auto: pop-up counting down from about 30:00 beside `paused · need` |
| 24 | The shortcuts work under it, and it says so | Run `t reset start back=12600`, reload `/`, press Alt+N | The timer line shows `paused · need`. The pop-up stays and says `The timer has been started, paused or resumed since, so this warning no longer applies.` | browser | ✅ auto: paused · need; pop-up stayed with the `no longer applies` text |
| 25 | A stop from a second window | Run `t reset start back=12600`, reload `/`, run `t stop`, then dispatch `focus` | The pop-up stays and says `The run has ended, so there is nothing left to flag.` | browser | ✅ auto: pop-up stayed with `The run has ended, so there is nothing left to flag.` |
| 26 | The flag arrives while it is open | Run `t reset start back=14390`, reload `/`, wait 15 seconds. Then press Alt+S | The countdown reaches the end, then the pop-up says `The run has been flagged. Press Alt S to fix it.` and the timer line is orange. Alt+S opens the fix dialog | browser | ✅ auto: countdown ended, `The run has been flagged. Press Alt S to fix it.`, line orange; Alt+S opened the fix dialog |
| 27 | Another dialog keeps the keyboard | Run `t reset start back=12590`, reload `/`, press Ctrl+K at once and wait 15 seconds. Press Esc | The palette keeps the focus, with the pop-up dimmed behind it. After Esc the pop-up is clear and usable | browser | ✅ auto: palette kept focus with the pop-up dimmed behind; after Esc it was clear and its close button worked |
| 28 | The warning's look and sound | In the desktop window of row 15, at 1280 x 800 and 800 x 600, with the pop-up of row 18 (set the state with the backend on the window's database). With Narrator or NVDA on, let it appear | It reads clearly over the page in the MILES style and doesn't cover the bottom bar or the reason prompt. The screen reader says that the run will be flagged soon and that Alt W closes the warning | human | ✅ owner: looks good. The screen reader part was dropped, as in row 16 |
| 29 | The palette lists everything, with shortcuts | Open `/` and press Ctrl+K | Eleven rows in this order: `go to home`, `go to chat`, `go to calendar`, `go to hours` with `Alt H`, `log a lapse` with `L`, `start or resume the timer` with `Alt S`, `pause the timer for a need` with `Alt N`, `pause the timer off task` with `Alt O`, `stop the timer` with `Alt X`, `close the timer warning` with `Alt W`, `show keyboard shortcuts` with `?`. The first is outlined | browser | ✅ auto: the eleven rows in that order with those shortcuts, first one outlined |
| 30 | Shortcut help | Open `/` and press `?`. Press Esc. Press `?` again and activate `close` | A dialog headed `Keyboard shortcuts` lists `go to hours` `Alt H`, `log a lapse` `L`, `start or resume the timer` `Alt S`, `pause the timer for a need` `Alt N`, `pause the timer off task` `Alt O`, `stop the timer` `Alt X`, `close the timer warning` `Alt W`, `open the command palette` `Ctrl K` and `show keyboard shortcuts` `?`. Esc and `close` both close it | browser | ✅ auto: the nine entries as listed; Esc and `close` both closed it |

### Verification run
- Commit: 82dc5a2 (row 1), 285d10e and 75bb202 (the rest; only this summary differs) · Date: 2026-12-27 · Result: PASS for every automated row
- ✅ 27 (25 automated, 2 by the owner) · ❌ 0 · 👤 2 partly checked (rows 15 and 17) · dropped 1 (row 16)
- Row 14 ran in an 800 x 600 frame inside the page, because Chrome refused the resize.
- Row 15: no pause was ever stored from Chat in the desktop window, and nothing shows that Alt+N was pressed there. It's probably not a bug, because Alt+N works on Home in that window and in Chat in Chrome.
- Run on the owner's laptop, in Chrome with real key presses and in the desktop window, with the real backend and a temporary database. The browser console was read only twice and showed no errors.
- No GIFs were recorded. The browser rows were run by a session that had read a little of the code, not by the separate verifier, whose Chrome tools were not ready.

## 8. Ready to merge?

Yes, once the owner has done the formal review in §1.1. The code is approved, the checks pass and nothing conflicts. It is rated high, so it is merged by hand.

Suggested, not blocking: say in the fix dialog, when the run was left paused, that the minutes kept are pause time (§3.2).

## Cloud handoff
Issue: #294
PR: #332
Branch: feat/issue-294-focus-timer-shortcuts
Base: main
Plan: plan/issue-294-focus-timer-shortcuts.md
Reviewed: 81e3a9bef399ebd5f1d4d5a6e38d2ad744c16b50
Needs Verify: none
