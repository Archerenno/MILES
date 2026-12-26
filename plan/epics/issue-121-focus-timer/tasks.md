# Focus timer and productive hours (ML-38, #121): Tasks

Scope: plan/epics/issue-121-focus-timer/scope.md

## T1: Focus timer: database tables for runs, pauses, days off and checklist items
- Depends on: none
- Risk: med
- Issue: #286

### Description
Adds the four tables that the rest of the epic stores its data in, in one migration, so that the epic adds only one revision. Nothing reads or writes them yet.

Integration points: scope §2.2 and §3.2; hazards 7, 11, 12, 13, 27.

Acceptance criteria:
- `src/miles/db/timer.py` defines `work_run`, `work_pause`, `day_off` and `presession_item` with the columns and checks of §3.2. It is registered in `src/miles/db/models.py`.
- Every id uses `AUTOINCREMENT`. Instants use `UTCDateTime`; `day_off.day` is a plain, unique `date`.
- The database itself refuses a second open run, and a second open pause for the same run. A finished run or pause never blocks a new one.
- Plain SQL insert tests cover every named check and both open-row rules, including the NULL cases.
- One migration follows the current head. Downgrade and upgrade both work, and `npm run alembic -- heads` shows one head.
- The pinned table lists and revision ids in `tests/test_db_migrate.py`, `docs/TESTING_AND_EVALUATION.md` and `docs/TODO.md` are updated, and so is the model registry part of `docs/architecture.md`.
- `npm run check` passes.

### Start prompt
Add the storage for the focus timer: four tables and one Alembic migration, with tests.

Read scope §2.2, §2.8, §3.2 and hazards 7, 11, 12, 13, 27. Read code from `origin/main`.

Key files: `src/miles/db/base.py`, `src/miles/db/activity.py` and `question.py` (patterns), `src/miles/db/models.py`, `src/miles/migrations/versions/`, `tests/test_db_question.py`, `tests/test_db_activity.py`, `tests/test_db_migrate.py`.

Constraints:
- Fixed values are text with a named `CheckConstraint`, not an `Enum`. SQLite passes a check that evaluates to NULL, so write `IS NOT NULL` where it matters.
- The open-row rules are meant to be partial unique indexes (`WHERE ended_at IS NULL`), the first in this repo. Name them by hand. Autogenerate may drop the `WHERE` clause, so check the migration by hand. If an index can't be made reliable, say so in the plan and use the fallback in hazard 27. Don't drop the rule.
- If the pattern works, add a line on it to `docs/conventions/backend.md`.
- Generate the revision with `MILES_DB_PATH` set to a temporary file. Never touch the real `private/miles.db`.
- Another open PR (#217) also adds a revision and uses `checklist_*` names. Avoid those names and re-check the head just before merging.
- Seed no rows.

NOT part of this task: any service logic, routes or UI (later tasks).

## T2: Share the commit guard so that new routes can use it
- Depends on: none
- Risk: low
- Issue: #287

### Description
A commit that fails because another connection is reading can leave the database locked. The lapse and reason routes avoid this with `_commit`, which is private to `src/miles/api/activity.py`. Lost timer data can't be recovered, so this epic's write routes need the same guard. This task moves the helper to a shared place in `miles.api`, with no change in behaviour.

Integration points: scope §2.5 (commit failure row), §5 (moving the helper is allowed, reshaping other features isn't); hazard 8.

Acceptance criteria:
- The helper lives in a shared module of `miles.api` under a public name. The lapse and reason routes use it, and no copy remains.
- Its behaviour is unchanged: flush, commit, and roll back on the driver's connection if the commit fails.
- A test on the shared helper shows that after a failed commit the row isn't stored and another connection can write. Existing tests pass.
- The commit entry in `docs/TODO.md` names the new location, and `docs/conventions/backend.md` says that new write routes use the helper.
- `npm run check` passes.

### Start prompt
Move `_commit` from `src/miles/api/activity.py` to a shared place in `miles.api` (for example `deps.py` or a small module of its own), so that the focus timer's routes can use it.

Read scope §2.5, hazard 8 and the last bullet but one of §5. Read code from `origin/main`.

Key files: `src/miles/api/activity.py` (`_commit` and its two callers), `src/miles/api/deps.py`, `tests/test_api_activity_lapses.py` and the reason route's tests, `tests/test_api_session.py`, `docs/TODO.md` (the entry that starts "A commit that fails because another connection is reading").

Constraints:
- This is a pure move plus a direct test. Keep the comments that explain why it exists.
- `tests/test_api_imports.py` limits what `miles.api` may import.
- `Day`, `local_zone` and `ZoneDep` are already importable from `miles.api.activity` (`calendar.py` imports `Day` from there), so leave them where they are.

NOT part of this task: a general fix in the engine, applying the guard to other routes such as section opens, or any timer code.

## T3: Focus timer: run lifecycle service (start, pause, resume, stop, flag and fix)
- Depends on: T1
- Risk: med
- Issue: #288

### Description
Creates the `miles.timer` service package with the rules for a work run. This is the core logic that the routes, the totals and later #122 use.

Integration points: scope §2.3, §3.3, NFR 2 and 4; assumptions A1 to A4, A16, A17, A18; hazards 3, 4, 6, 28.

Acceptance criteria:
- Start, pause (`needs` or `off_task`), resume, stop and fix work as in the §3.3 table. An action in any other state is refused with a typed error and stores nothing.
- Each change is a guarded write, so only one of two racing requests wins. A test covers this.
- The state is derived on read: idle, running, paused, flagged. A run is flagged when its current stretch is over 4 hours, whether running or paused. While flagged, only fix is allowed.
- Fix takes 0 to 240 whole minutes, default 0. It ends the stretch at its start plus those minutes and closes the run as `fixed`, and closes an open pause at the same instant.
- On-task seconds are the run's length minus its pauses. The interval resets after an `off_task` pause and not after a `needs` pause. The resetting kinds, the cap and the 15 minutes (900 seconds) are constants.
- If the clock goes backwards, an end is stored as equal to its start. No length is ever negative.
- Plain functions exist for #122: the interval, whether a run has just started, pause, resume, and the length of a finished off-task pause.
- `miles.timer` has its own import guard test and is allowed in `tests/test_api_imports.py`.
- `docs/architecture.md` lists the package. `npm run check` passes.

### Start prompt
Build the `miles.timer` package: the run lifecycle over the `work_run` and `work_pause` tables.

Read scope §2.3, §3.2, §3.3, NFR 2, 4 and 9, assumptions A1 to A4 and A16 to A18, and hazards 3, 4, 6 and 28. Read code from `origin/main`.

Key files: `src/miles/db/timer.py`, `src/miles/db/base.py` (`utc_now`), `src/miles/ai/ask.py` (guarded update and resolve-on-read patterns), `tests/test_ai_imports.py` (guard test to copy), `tests/test_api_imports.py`.

Constraints:
- The package may import only `miles.config`, `miles.privatefiles`, `miles.db`, `miles.activity` and itself, never `fastapi`.
- "Now" is `base.utc_now()`, looked up on the module at each call. Never take a time from the caller of an HTTP route.
- No background job, startup sweep or stored derived value. A state read touches only the open run and its pauses.
- Decide in the plan what "just started" means for #122, and keep it minimal: the ticket gives no rule beyond that phrase.
- Make the flag rule and the on-task arithmetic reusable, because the totals task needs both.
- Leave the commit to the caller, so that the routes can use the shared commit guard.

NOT part of this task: routes and the activity entry (T4), daily and weekly totals and local days (T5), days off (T6), checklist items (T7), any UI.

## T4: Focus timer: API routes and the activity entry for a finished run
- Depends on: T2, T3
- Risk: med
- Issue: #289

### Description
Puts the run lifecycle on the HTTP API and records one activity entry for each finished run. After this the timer works through the API.

Integration points: scope §2.4, §2.5, §3.5, §3.6; A9; hazards 8, 9, 10, 33.

Acceptance criteria:
- `GET /api/timer` and `POST /api/timer/start`, `/pause`, `/resume`, `/stop` and `/fix` take the bodies and give the timer state of §3.6.
- A refused action gives a 409 with a fixed code, such as `timer_not_running` or `timer_needs_fix`, and stores nothing.
- Bodies forbid extra fields. A 422 never repeats what was sent.
- Writes use the shared commit guard.
- `work_run` is a new activity kind. Stop and fix each write one entry after their commit, with the run's id, its on-task seconds, and the run's start as `occurred_at`. Pauses, refused actions and flagged runs write none.
- A lost entry never fails the action. A run fixed a day or more later is still recorded, and a test covers it.
- A run opened before the app is rebuilt on the same database is still open afterwards, with the same times.
- A run whose stretch is past the cap reads as flagged through the API.
- `docs/architecture.md` (routes, "nothing calls `record` yet"), the `docs/TODO.md` line about one entry per run and per pause, and the pinned tuple in `tests/test_activity_entries.py` are updated. `npm run check` passes.

### Start prompt
Add `src/miles/api/timer.py` with the timer routes, and record finished runs in the activity history.

Read scope §2.4, §2.5, §3.3, §3.5, §3.6 (the timer rows, the timer state and the last two bullets), A9, and hazards 8, 9, 10 and 33. Read code from `origin/main`.

Key files: `src/miles/timer/`, `src/miles/api/router.py`, `deps.py`, `errors.py`, `activity.py` (body patterns, `ZoneDep`), `src/miles/activity/entries.py` (`KINDS`), `src/miles/activity/recorder.py`, `tests/test_activity_contract.py` (how a feature calls `record`), `tests/conftest.py`.

Constraints:
- Routes are plain `def` and thin: call the service, commit, then `record`, then answer.
- `record` runs after the commit and never raises. Pass the route's zone through. Entries can't be corrected, so nothing is recorded before a flagged run is fixed.
- The state's seconds are as at `as_of`, the server's time. The client doesn't send times.
- Every answer is JSON. A `POST` with nothing to send still takes `{}`.
- No run times in logs or errors. Tests use synthetic data and name their zone when a day matters.

NOT part of this task: `GET /hours` (T5), days off (T6), checklist items (T7), any UI (T8 onwards), any route for #122.

## T5: Productive hours: daily and weekly totals with GET /hours
- Depends on: T3
- Risk: med
- Issue: #290

### Description
Works out the epic's main measure from the stored runs, pauses and days off: on-task time today and this week, the average per working day, and today's off-task time. Serves it at `GET /api/hours`.

Integration points: scope §3.4, §3.6 (hours summary), NFR 3 and 9; A5 to A8; hazards 1, 2, 10, 30, 34, 35.

Acceptance criteria:
- `GET /api/hours` answers with the fields of §3.6 for the server's local today.
- Time is split at local midnight, and each part counts in its own day and week. Weeks run Monday to Sunday.
- An open run counts up to now. A flagged run adds nothing, its earlier stretches included, and `flagged` is true.
- The average divides on-task time on working days by the number of working days, Monday to today, minus days off. Days with no runs count. Work on a day off is in the totals but not the average. With no working days the average is null.
- Today's off-task time covers only the part of `off_task` pauses inside today, including an open one.
- Tests name their zone (`Pacific/Auckland` and one other). They cover a run and a pause across midnight, a run across Sunday night, and both clock changes (23 and 25 hour days).
- A synthetic day with three runs and two pauses gives the expected total through the API.
- `docs/architecture.md` lists the route. `npm run check` passes.

### Start prompt
Add the totals to `miles.timer` and serve them at `GET /api/hours`.

Read scope §2.3 (local days), §3.3 (flag rule), §3.4, §3.6 (hours summary), NFR 3 and 9, A5 to A8, and hazards 1, 2, 10, 30, 34 and 35. Read code from `origin/main`.

Key files: `src/miles/timer/`, `src/miles/db/timer.py`, `src/miles/activity/localday.py` (a pattern to read, not to import), `src/miles/api/activity.py` (`local_zone` and `ZoneDep`, which tests override), `src/miles/api/router.py`.

Constraints:
- Write a small local-day helper inside `miles.timer`. The import rule forbids the ones in `miles.activity.localday` and `miles.calendar`. Split points are the UTC instants of local midnights; never subtract wall-clock times.
- `zone: tzinfo | None`, where `None` is the computer's zone.
- Never read totals from the activity history.
- Read only the week's runs, including one that began before Monday and runs into it.
- Reuse the service's flag rule and on-task arithmetic rather than repeating them.
- Put the route in its own module, such as `src/miles/api/hours.py`, so that this can be built alongside T4, T6 and T7. The scope names one `timer.py` for all routes; splitting it is deliberate.
- Tests can insert `day_off` rows directly.

NOT part of this task: marking days off (T6), the Hours page (T11), targets, alerts or past weeks (out of scope).

## T6: Days off: service and API to mark and unmark a day or range
- Depends on: T2, T3
- Risk: low
- Issue: #291

### Description
Lets a day or a range be marked as a day off in one step, and unmarked. The weekly average leaves these days out.

Integration points: scope §3.2 (`day_off`), §3.6 (days-off rows); A19; hazards 8 and 24.

Acceptance criteria:
- `GET /api/days-off?start=&end=` gives the marked days in the range, in order.
- `POST /api/days-off` marks every day from `start` to `end`, and `POST /api/days-off/remove` unmarks them. Both answer with the marked days and are safe to repeat, including over a range that is already partly marked.
- Removing the middle of a marked range leaves the days on both sides marked.
- Days are strict `YYYY-MM-DD`, with `end` on or after `start` and at most 62 days. Past and future days are allowed. Anything else is a 422 that doesn't repeat what was sent.
- Two requests marking the same day at once can't produce an error or a duplicate.
- Writes use the shared commit guard.
- `docs/architecture.md` lists the routes. `npm run check` passes.

### Start prompt
Add days off to `miles.timer` and expose the three days-off routes.

Read scope §2.5, §3.2 (`day_off`), §3.6 and its last two bullets, §3.8 ("One row per day off"), A19, and hazards 8 and 24. Read code from `origin/main`.

Key files: `src/miles/db/timer.py`, `src/miles/timer/`, `src/miles/api/activity.py` (`Day`), `src/miles/api/calendar.py` (how it bounds a range: 1900 to 3000, at most 62 days), `src/miles/api/errors.py`, the shared commit guard in `miles.api`, `src/miles/api/router.py`.

Constraints:
- A range is stored as one row for each day. There is no range table.
- Bodies use `ConfigDict(extra="forbid")`. Custom wording uses `PydanticCustomError` with fixed text.
- The scope doesn't say which marked days the two `POST` answers contain. Choose one, state it in the plan as an `ASSUMED:`, and keep it useful to a page that lists marked days from today onwards.
- Put the routes in their own module, such as `src/miles/api/days_off.py`, so that this can be built alongside T4, T5 and T7. The scope names one `timer.py`; splitting it is deliberate.
- Synthetic days only in tests.

NOT part of this task: the average itself (T5), the days-off controls (T12), checklist items (T7).

## T7: Pre-session checklist: service and API for the owner's items
- Depends on: T2, T3
- Risk: med
- Issue: #292

### Description
Stores the owner's own checklist items, which show before a work block starts, and lets them be added, changed, removed and reordered through the API.

Integration points: scope §3.2 (`presession_item`), §3.6 (item rows), NFR 5; hazards 8, 12, 23.

Acceptance criteria:
- The five item routes of §3.6 work: list, add, change, delete and reorder. Items always come back in their display order, and a new one goes last.
- Text is trimmed and must be 1 to 200 characters. Anything else is a 422 that doesn't repeat it.
- Reorder takes every id exactly once. A missing, repeated or unknown id is refused and changes nothing.
- An unknown id gives a 404. Delete answers with a JSON object, not an empty 204.
- Item text never reaches a log, a URL or an error body. A test forces a storage failure on add and on change, and shows that the text isn't in the output.
- No item is created by code or a migration.
- Writes use the shared commit guard.
- `docs/architecture.md` lists the routes. `npm run check` passes.

### Start prompt
Add the pre-session checklist items to `miles.timer` and expose their routes.

Read scope §2.5, §3.2 (`presession_item`), §3.6 and its last two bullets, NFR 5, and hazards 8, 12 and 23. Read code from `origin/main`.

Key files: `src/miles/db/timer.py`, `src/miles/timer/`, `src/miles/api/errors.py`, `src/miles/api/chat.py` and `questions.py` (how they keep private text out of tracebacks of database errors), the shared commit guard in `miles.api`, `src/miles/api/router.py`, `tests/test_api_chat.py`.

Constraints:
- A database exception's `params` can hold values even with `hide_parameters=True`, and the API's log prints tracebacks of unhandled exceptions. Follow the chat and question routes.
- Avoid the names `checklist_*` and `miles.db.checklists`: an open PR (#217) uses them for another concept.
- Bodies use `ConfigDict(extra="forbid")`. URLs carry only ids.
- Decide in the plan how a reorder behaves when the list has changed since the client loaded it. Refusing it is enough.
- Put the routes in their own module, such as `src/miles/api/presession.py`, so that this can be built alongside T4, T5 and T6. The scope names one `timer.py`; splitting it is deliberate.
- Test items are obviously synthetic.

NOT part of this task: the checklist dialog (T10), the editor (T13), storing which items were ticked (out of scope).

## T8: Focus timer: always-visible readout in the shell
- Depends on: T4
- Risk: med
- Issue: #293

### Description
Shows the timer on every screen: on-task time since the last break, the state in words, and a clear mark at 15 minutes. It only displays; the chords come in T9.

Integration points: scope §2.6, §3.6 (timer state), §3.7 (Readout), NFR 6 to 9; A14; hazards 5, 6, 18 to 22, 32, 36.

Acceptance criteria:
- Idle shows one muted line. An open run shows minutes and seconds, the state in words (`running`, `paused · need`, `paused · off task`), and the 15-minute mark in words plus the highlight colour.
- Flagged uses the attention colour and says when the stretch began.
- The value ticks only while running. It is the seconds given plus the time elapsed since the answer. It is right after the window was hidden or its timers were slowed.
- The mark appears at 15 minutes of on-task time, with paused time not counted.
- The state loads on mount, when the window is seen again, and about once a minute. A failed load shows a muted "timer unavailable", and a crash in the readout doesn't break the screen.
- It never takes focus. The ticking value is outside any live region. A separate polite line announces each change of state and the mark once.
- At 800 x 600 it doesn't cover the reason prompt, the command dock or a focused control.
- `sectionOpens.test.tsx` and other `App` tests tell its requests apart from section opens.
- A synthetic screenshot is in the PR for the owner. `npm run check` passes.

### Start prompt
Add `frontend/src/timer/` with a readout mounted in `frontend/src/shell/Shell.tsx`, and `frontend/src/api/timer.ts` with the timer types and calls.

Read scope §2.6, §3.6 (timer state), §3.7 (Readout and Look), NFR 6 to 9, A14, and hazards 5, 18 to 22, 32 and 36. Read `docs/design.md`. Read code from `origin/main`.

Key files: `shell/Shell.tsx`, `shell/ErrorBoundary.tsx`, `calendar/useCalendar.ts` (the repeated loader pattern), `styles.css` (docks and `--command-dock-height`), `activity/sectionOpens.test.tsx`, `api/lapses.ts` and `api/client.ts`.

Constraints:
- Never count ticks, and never compare the browser's clock with the server's. Hazard 5 covers sleep: choose a source of elapsed time that handles it, or reload on wake.
- No request each second, no data-fetching library and no shared store.
- Existing tokens and classes only. The look isn't approved, so take the screenshot from a temporary database (`MILES_DB_PATH`, `MILES_PRIVATE_DIR`) with invented runs.
- Add shell polling to `docs/conventions/frontend.md` if it is a new pattern.
- Don't show a chord that doesn't work yet: T9 adds the chord hints.
- Structure it so that T9 can apply the state returned by an action.

NOT part of this task: actions, chords and the fix dialog (T9), the checklist dialog (T10), the hours (T11), the 64px ring or Home (out of scope).

## T9: Focus timer: start, pause, resume, stop and fix from the keyboard
- Depends on: T8
- Risk: high
- Issue: #294

### Description
Makes the timer usable: four chords that work on every screen, and the dialog that fixes a run left going. This is where the timer first works end to end for the owner, and from here real runs and permanent activity entries are stored.

Integration points: scope §2.6, §3.3, §3.7 (Shortcuts, Fix dialog); A3, A10, A11, A16; hazards 6, 14, 15, 17, 28, 29, 31.

Acceptance criteria:
- `Alt S` starts or resumes, `Alt N` pauses for a need, `Alt O` pauses off task and `Alt X` stops. Each works on every screen, also while Chat's text box has focus, and is in the palette and the `?` help.
- An action that doesn't fit the state, a double press or a second window changes nothing wrongly: the readout reloads and shows the real state, with no error message. Pressing the other pause key while paused does nothing.
- Any of the four chords while flagged opens the fix dialog. It says when the stretch began and has one number field, "minutes to keep", at 0. `Enter` confirms, `Esc` closes without fixing, and only 0 to 240 is accepted.
- Keys still held from the opening chord don't act on the dialog. One confirm sends one request. Focus returns to where it was.
- A failed request leaves the timer as it was, is shown quietly, and never blocks typing.
- The readout shows the chords that apply: start when idle, fix when flagged.
- Pinned help rows in `Commands.test.tsx` and `docs/manual-tests/command-palette.md` are updated. `npm run check` passes.

### Start prompt
Add four timer actions to the action registry, handle them in the readout, and add the fix dialog.

Read scope §2.6 (actions, keys, dialogs), §3.3, §3.6, §3.7 (Shortcuts, Readout, Fix dialog), A3, A10, A11, A16, and hazards 6, 14, 15, 17 and 31. Read code from `origin/main`.

Key files: `frontend/src/actions/registry.ts`, `actions/Commands.tsx` and `shortcuts.ts`, `activity/openLapseLog.ts` and `LapseLog.tsx` (window event and dialog patterns), `frontend/src/timer/`, `frontend/src/api/timer.ts`, `test-dialogs.ts`.

Constraints:
- The registry is static. Each action sends a window event, and the readout decides what it means in the current state.
- No registry shortcut runs while a dialog is open. That is accepted (A11), so don't change `Commands.tsx` for it.
- `Commands.tsx` calls `preventDefault` on a chord it runs. Confirm that Calendar's handler and the reason prompt ignore keys with `Alt` held, and test it.
- Start calls the API at once here. Keep that step easy to put a dialog in front of, because T10 does so.
- The dialog uses the approved Dialog component and existing classes.
- Manual runs use a temporary database.

NOT part of this task: the checklist before starting (T10), `Alt H` and the Hours page (T11), changing a pause's kind, global hotkeys.

## T10: Pre-session checklist dialog before a work block starts
- Depends on: T7, T9
- Risk: med
- Issue: #295

### Description
Shows the owner's checklist when they start a work block. One key confirms it and the timer starts.

Integration points: scope §3.7 (Checklist dialog); A12, A13, A20; hazards 6, 17, 23.

Acceptance criteria:
- `Alt S` when idle opens the dialog with the items in order. Resuming a paused run never shows it.
- Items are checkboxes. Arrows or `Tab` move and `Space` ticks. `Enter` confirms the whole list at any point, ticked or not, closes the dialog and starts the timer. `Esc` closes it and starts nothing.
- With no items, `Alt S` starts the run at once with no dialog.
- Keys still held from the opening chord, and repeated key events, don't confirm or tick anything. A double `Enter` sends one start.
- Ticks aren't stored or sent, and every opening begins with none ticked.
- If the items can't be loaded, the owner can still start the timer and isn't left with a dead key.
- Focus returns to where it was. The dialog works at 800 x 600 with a long list and long item texts.
- Item text isn't logged. Tests use invented items.
- `npm run check` passes.

### Start prompt
Put the pre-session checklist dialog in front of starting a run.

Read scope §2.6 (dialogs, reusable parts), §3.7 (Checklist dialog), NFR 1, 6 and 7, A12, A13, A20, and hazards 6, 17 and 23. Read `docs/design.md` (Dialog). Read code from `origin/main`.

Key files: `frontend/src/timer/` (the start step from T9), `frontend/src/activity/LapseLog.tsx` (the form dialog pattern: focus return, StrictMode, one send only), `activity/ChoiceList.tsx` and `keys.ts`, `api/client.ts`, `test-dialogs.ts`.

Constraints:
- The checklist is a client step. The server doesn't know about it, so don't change the start route.
- Put the item types and calls in a small file of their own, such as `frontend/src/api/presession.ts`. T13 needs the same file and may be built at the same time: if it already exists, extend it.
- The scope doesn't say what happens when loading the items fails. The criterion above follows NFR 8 (fail quietly). State the exact behaviour in the plan as an `ASSUMED:`.
- Loading must not make the start chord feel slow. The dialog handles its own keys, because registry shortcuts are off while it is open.
- `Enter` on a checkbox must confirm the list, not toggle the box.

NOT part of this task: adding or editing items (T13), storing ticks, changes to the fix dialog.

## T11: Hours section with today, week, average and off-task tiles
- Depends on: T5
- Risk: med
- Issue: #296

### Description
Adds the one view that shows real productive hours, opened with one chord: today's total, this week's total, the average per working day and today's off-task time.

Integration points: scope §2.6 (sections, polling), §3.6 (hours summary), §3.7 (Shortcuts, Hours section, Look); A10, A15; hazards 15, 19, 21, 24, 30, 34, 37.

Acceptance criteria:
- A section with id `hours` at `/hours` shows four tiles, using the approved Tile style, with times in hours and minutes. An average of null shows as a dash.
- `Alt H` opens it from any screen. The palette has one row for it, not both "Show hours" and "Go to Hours".
- When a run is flagged, the page says that it is left out of the totals, in words.
- The numbers load on opening, when the window is seen again, and often enough while the page is open that a running block shows in today's total. No request each second.
- A failed load shows a quiet message on the page and doesn't break the shell. The page is wrapped in `ErrorBoundary`.
- It works at 800 x 600, and the header still works with a fourth section.
- Pinned rows in `Commands.test.tsx` and `docs/manual-tests/command-palette.md` are updated.
- A synthetic screenshot is in the PR for the owner. `npm run check` passes.

### Start prompt
Add the Hours section with its four tiles and the `Alt H` action.

Read scope §2.6, §3.4 (what the numbers mean), §3.6 (hours summary), §3.7 (Shortcuts, Hours section, Look), A7, A10, A15, and hazards 15, 19, 21, 24, 30, 34 and 37. Read `docs/design.md` (Tiles). Read code from `origin/main`.

Key files: `frontend/src/sections/registry.ts`, `frontend/src/actions/registry.ts` (`allActions` makes a "Go to" row for each section), `actions/Commands.test.tsx`, `calendar/useCalendar.ts` (loader pattern), `shell/ErrorBoundary.tsx`, `styles.css`.

Constraints:
- The id `hours` is stored in the activity history for good, so it can never be renamed.
- Choose the smallest way to avoid the double palette row, and don't change how other sections behave.
- Put the types and call in their own file, such as `frontend/src/api/hours.ts`, and the page in `frontend/src/timer/`. T8 may be adding files to the same folder at the same time.
- Leave a clear place below the tiles for the days off (T12) and the checklist editor (T13), but show nothing there yet.
- Existing tokens and classes only. Take the screenshot from a temporary database with invented runs.

NOT part of this task: days-off controls (T12), the checklist editor (T13), the timer readout (T8), charts, past weeks, targets.

## T12: Days off controls on the Hours page
- Depends on: T6, T11
- Risk: low
- Issue: #297

### Description
Lets the owner mark a day or a range as a day off in one step on the Hours page, see the marked days and remove them, all from the keyboard.

Integration points: scope §3.6 (days-off rows), §3.7 (Hours section), NFR 1; A15, A19; hazards 21, 24.

Acceptance criteria:
- A start day defaults to today and an end day defaults to the start. `Enter` marks them, so marking today takes only `Enter` once focus is in the start field.
- An end before the start, or a range over 62 days, is explained next to the field, and nothing is sent.
- Marked days from today onwards are listed, with days in a row joined into one range. Each range can be removed from the keyboard.
- After removing a range, focus goes somewhere sensible, not to the top of the page.
- Marking or removing a day updates the average on the same page without a reload.
- A failed request is explained quietly, and what was entered is kept.
- Local days are right near midnight and across clock changes.
- It works at 800 x 600. A synthetic screenshot is in the PR for the owner. `npm run check` passes.

### Start prompt
Add the days-off controls below the tiles on the Hours page.

Read scope §2.6 (dates, reusable parts), §3.6 (days-off rows), §3.7 (Hours section, Look), NFR 1, 6 and 7, A15, A19, and hazards 21 and 24. Read `docs/design.md`. Read code from `origin/main`.

Key files: the Hours page in `frontend/src/timer/`, `src/miles/api/days_off.py` (or wherever T6 put the routes), `frontend/src/activity/LapseLog.tsx` (its private `localToday()` and date field), `frontend/src/api/client.ts`, `styles.css`.

Constraints:
- Never use `toISOString()` for a local day, and never build a `Date` from a date string.
- `GET /days-off` takes at most 62 days if T6 gave it the calendar's bound, and days can be marked further ahead than that. Decide in the plan how the list covers later days, and state it as an `ASSUMED:`.
- The scope lists only days from today onwards. A past day can still be marked or unmarked through the same fields only if that needs no extra feature; say in the plan how a past mark is undone.
- Existing tokens and classes only. Keep it a separate component from the tiles, because T13 adds to the same page.
- Invented days in tests and screenshots.

NOT part of this task: the checklist editor (T13), how the average is worked out (T5), importing days off from the calendar.

## T13: Checklist editor on the Hours page
- Depends on: T7, T11
- Risk: low
- Issue: #298

### Description
Lets the owner add, change, reorder and remove their pre-session checklist items on the Hours page with the keyboard alone.

Integration points: scope §2.7 (PR #154), §3.6 (item rows), §3.7 (Hours section), NFR 1 and 5; A15; hazards 21, 22, 23.

Acceptance criteria:
- Items show in order. Adding takes typing and `Enter`, and the field is then ready for the next item.
- An item is edited in place: `Enter` saves and `Esc` cancels.
- `Alt Up` and `Alt Down` move the focused item, and focus stays on it. At either end nothing happens.
- An item can be removed from the keyboard, and focus moves to a neighbour or the add field.
- Empty text and text over 200 characters are explained next to the field, and nothing is sent.
- A failed save keeps what was typed and says so. After a refused reorder the list shows the stored order.
- Quick repeated moves end in the order shown on screen.
- With no items, a short line says that the timer then starts without a checklist.
- Every control has a name for a screen reader, and a move is announced once.
- It works at 800 x 600. A screenshot with invented items is in the PR for the owner. `npm run check` passes.

### Start prompt
Add the checklist editor at the bottom of the Hours page.

Read scope §2.6 (reusable parts), §2.7, §3.6 (item rows), §3.7 (Hours section, Look), §3.8 ("Own list editor"), NFR 1, 5, 6 and 7, A15, and hazards 21 to 23. Read `docs/design.md`. Read code from `origin/main`.

Key files: the Hours page in `frontend/src/timer/`, `src/miles/api/presession.py` (or wherever T7 put the routes), `frontend/src/activity/ChoiceList.tsx` and `keys.ts`, `frontend/src/api/client.ts` (`apiWrite` supports `PATCH` and `DELETE`), `styles.css`.

Constraints:
- PR #154 has a similar `ListEditor`, but it is unmerged. Don't depend on it. Use the same keys, so that it can replace this one later, and keep this editor small.
- Put the item types and calls in a small file, such as `frontend/src/api/presession.ts`. T10 needs the same file and may be built at the same time: if it already exists, extend it.
- Keep it a separate component, because T12 adds to the same page.
- Plain-key shortcuts do nothing in a text field, but `Alt` chords do work there. Check that the editor's keys don't clash with `Alt S N O X H`.
- No item is seeded. Item text never reaches a URL or the console.

NOT part of this task: the dialog that shows the items (T10), days off (T12), a shared list editor for other features.

## T14: Focus timer: manual test page and final docs
- Depends on: T10, T12, T13
- Risk: low
- Issue: #299

### Description
Closes the epic: one manual test page that walks through everything the ticket asks for, and documentation that matches what was built.

Integration points: scope §1 ("How anyone can see it works"), §2.8 (docs), NFR 10; hazards 11, 24.

Acceptance criteria:
- A page in `docs/manual-tests/` walks through every point of the "How anyone can see it works" list against a temporary database: start with the checklist, both pauses, resume, the 15-minute mark, stop, a restart during a run, a flagged run and its fix, the hours, a day off, and every checklist edit, without the mouse.
- It explains how to reach the 15-minute mark and the 4-hour flag with synthetic data, without waiting.
- The steps were carried out once, and the PR says which passed. Small faults found are fixed here; larger ones are reported.
- An API test covers the whole path with a patched clock: three runs and two pauses give the expected total, the average leaves out a day off, and each finished run has exactly one `work_run` entry. Skip any part that an earlier task's test already covers.
- The README feature table, `docs/architecture.md`, `docs/conventions/` and `docs/TODO.md` match what was built. `docs/TODO.md` lists the owner's open questions from scope §7 that are still open.
- `docs/design.md` describes the readout, days-off controls and editor only if the owner has approved their look. Otherwise `docs/TODO.md` says that approval is pending.
- `npm run check` passes.

### Start prompt
Write the focus timer's manual test page, carry it out, and bring the docs up to date.

Read scope §1, §2.8, §4 (NFR 10), §7 and hazards 11 and 24. Read code from `origin/main`.

Key files: `docs/manual-tests/` (existing pages for the format), `docs/TESTING_AND_EVALUATION.md` (local verification setup), `docs/architecture.md`, `docs/design.md`, `docs/TODO.md`, `README.md` (feature table), `tests/` for the timer and hours routes.

Constraints:
- Starting MILES in the main checkout migrates the owner's real database. Every step must set `MILES_DB_PATH` and `MILES_PRIVATE_DIR` to temporary places first.
- Only invented runs, days and items, in the page and in screenshots.
- Prefer a short command that puts synthetic rows in the temporary database over a new script or a debug setting in the app.
- Earlier tasks updated their own parts of the docs, so check for gaps rather than rewriting.

NOT part of this task: new behaviour, changing the look, anything for #122, changes to `.claude/`.
