# Focus timer and productive hours (ML-38, #121): Scope

Ticket: GitHub #121. Sections 2 and 6 describe `origin/main` at `03dbb44` (2026-12-23). The main working tree was on `planning/session-11`, 225 commits behind it, so its own `docs/`, `README.md` and source are out of date: read `main` (`git show origin/main:<path>`), not the tree.

## 1. Problem and outcome

**Problem.** MILES knows only planned time, which includes time off task and burnout rest. The owner times real work on a separate stopwatch, so the main measure of the #1 goal (actual productive hours per day and week) isn't recorded anywhere.

**Outcome.** The owner runs their work stopwatch in MILES with no more steps than today, and MILES shows the real hours. Afterwards the owner can:

1. Start a work block with one chord from any screen. A short checklist of their own items shows first; one key confirms it and the timer starts.
2. Pause for a need or pause off task (one chord each), resume and stop, from any screen, with the keyboard alone.
3. See the timer on every screen while a run is open: on-task time since the last break, the state, and a clear mark once 15 minutes on task is reached.
4. Close and reopen MILES during a run without losing it.
5. Find a run that was left going flagged, kept out of every total, and fix it with one key.
6. Open one view with one chord that shows today's total, this week's total, the average per working day and today's off-task time.
7. Mark a day or a range as a day off in one step, and remove the mark.
8. Add, change, reorder and remove checklist items with the keyboard alone.

**How anyone can see it works** (the ticket's "Done when", made checkable):

- A synthetic day with three runs and two pauses gives the expected on-task total through the API, and the weekly average leaves out days marked off.
- The 15-minute mark appears at 15 minutes of on-task time with paused time not counted.
- A run whose current stretch is older than the cap reads as flagged, adds nothing to any total, and has no activity entry until it is fixed.
- Each finished run has exactly one `work_run` activity entry whose duration is its on-task seconds.
- A run opened before a restart of the app is still open after it, with the same times.
- Starting shows the checklist, resuming doesn't, and every checklist edit works without the mouse.
- A manual test page in `docs/manual-tests/` walks through all of the above against a temporary database.

Breakdown must read §3, §4, §6 and §7 in full; they are not repeated in the ticket.

## 2. Codebase context and integration points

### 2.1 What exists today

- Nothing on `main` measures work time: no timer, day-off or pre-session table, route or UI. The README feature table lists "Focus timer" as Planned.
- All three dependencies are merged: typed API client (#30), action registry (#49), activity history (#68).
- Nothing calls `record` yet (`miles.activity.recorder`). This epic would be its first real caller; `tests/test_activity_contract.py` shows the pattern with a synthetic route.
- The registry has only three explicit actions, plus one generated "Go to" per section. Sections are Home, Chat and Calendar.
- Later consumers: #122 (ML-39) needs on-task time since the last break, whether a new work block has just started, a way to pause, resume and reset the interval for a served break, and the length of a finished off-task pause. The rules engine (#7), not the UI, will decide what those mean.

### 2.2 Storage

| Point | Where | Pattern to follow |
|---|---|---|
| Base model | `src/miles/db/base.py` | Subclass `MilesModel` (`id`, `created_at`, `updated_at`). Instants use `UTCDateTime`, which refuses a naive datetime. A local calendar day is a plain `date` column, as in `activity_entry.day` |
| Clock | `miles.db.base.utc_now` | Look it up on the module at each call (`base.utc_now()`), so tests can patch it |
| Table examples | `src/miles/db/activity.py`, `question.py`, `calendar.py` | One module per feature with a docstring. Fixed values are plain text plus a named `CheckConstraint`, not an `Enum`. SQLite passes a check that evaluates to NULL, so rules on nullable columns need `IS NOT NULL`. `AUTOINCREMENT` through `{"sqlite_autoincrement": True}` |
| Names | `NAMING_CONVENTION` in `base.py` | `uq`, `fk` and `ix` templates use only the first column, so composite ones are named by hand. No table uses a partial unique index yet |
| Registration | `src/miles/db/models.py` | Import the module here and update the docstring, or autogenerate misses it |
| Migration | `src/miles/migrations/versions/` | `main`'s only head is `e21617475b99` (question table). Generate with `npm run alembic -- revision --autogenerate`, with `MILES_DB_PATH` set to a temporary file. Migrations run at every start, after an automatic copy (`src/miles/db/upgrade_copy.py`) |
| Table tests | `tests/test_db_question.py`, `tests/test_db_activity.py` | Columns, each CHECK by plain SQL insert (`alembic check` doesn't compare them), downgrade and upgrade |

Foreign keys are on for the app's engine (`src/miles/db/engine.py`) and off during migrations. There is no WAL mode; a blocked write waits about 5 seconds.

### 2.3 Service layer

- Logic that is neither storage nor HTTP goes in a service package between `miles.db` and `miles.api`. Existing ones: `miles.activity`, `miles.ai`, `miles.calendar`.
- A service package may import only `miles.config`, `miles.privatefiles`, `miles.db`, `miles.activity` and itself, and never `fastapi`, `starlette` or `webview`. A new package needs its own guard test (copied from `tests/test_ai_imports.py`) and an entry in the allowed list and cases of `tests/test_api_imports.py`.
- **Local days.** The owner decided on 2026-12-18 that days roll over at midnight (`plan/MASTER_PLAN.md`, decisions log). "Local" is the computer's zone: functions take `zone: tzinfo | None`, where `None` is the computer's. Weeks in the Calendar UI run Monday to Sunday (`docs/design.md`).
- **There is no shared local-day helper this epic may import.** `miles.activity.localday` is private to its package. `miles.calendar.localtime` (`to_local`, `to_instant`) and `local_today` in `miles.calendar.events` belong to a sibling package, which the import rule forbids. `miles.ai.budget` has its own month arithmetic. `src/miles/tasks/clock.py` exists only in unmerged PR #214.
- **Nothing runs while MILES is closed.** The one background task is the calendar scheduler in `create_app`'s lifespan. The ask service (`miles.ai.ask`) shows the no-scheduler pattern: overdue items are resolved whenever something reads or writes.
- **Startup sweeps.** `create_app` (`src/miles/api/app.py`) calls `sweep_started_calls` and `sweep_pending_messages` after the migrations and before serving. They close work cut off by a crash. An open timer run must survive a restart, so it is the opposite case.
- **Guarded updates.** `miles.ai.ask` resolves a question with one `UPDATE ... WHERE status = 'pending'`, so only one outcome can win. `miles.ai.conversation` uses a `client_token` to make a repeated send harmless.

### 2.4 Activity history

- `KINDS` in `src/miles/activity/entries.py` is `("section_opened", "lapse")`. A new kind is added there in the PR that first records it, with a test that its entries are stored. `tests/test_activity_entries.py` line 59 pins the whole tuple. No migration is needed.
- `record(engine, kind, occurred_at=, item=(type, id), duration_seconds=, ...)` is called **after** the feature's own commit. It never raises and returns the entry id, or `None` when nothing was stored. `duration_seconds` is an exact `int`, 0 or more. The entry's `day` is derived from `occurred_at`.
- Entries are only ever added. The one later change is a reason or note, set once (`tests/test_activity_append_only.py` guards the package). An entry can't be corrected or removed, and `record` drops an entry rather than delay an action.
- `GET /api/activity` and its `Kind` validator read `KINDS`, so a new kind can be filtered there with no change.
- `docs/TODO.md` (line 203) expected one entry per run **and** per pause. The ticket is newer and says one entry per finished run, so that line needs updating.

### 2.5 API

| Point | Where | Pattern |
|---|---|---|
| Router | a module in `src/miles/api/`, registered in `src/miles/api/router.py` | Paths don't repeat `/api`. Routes are plain `def` and thin |
| Dependencies | `src/miles/api/deps.py` | `SessionDep` (the route commits explicitly), `EngineDep` (also needed for `record`), `SettingsDep` |
| Local zone override | `local_zone` / `ZoneDep` in `src/miles/api/activity.py` | Tests use `app.dependency_overrides[local_zone]`. It is defined in that route module, not in `deps.py` |
| Errors | `src/miles/api/errors.py` | `{detail, code, errors?}`; `not_found()` for 404, `error_response(409, <code>, ...)` for a refused state. A 422 never repeats what was sent; custom wording uses `PydanticCustomError` with fixed text |
| Bodies | `src/miles/api/activity.py`, `calendar.py` | `ConfigDict(extra="forbid")`. A `POST` with nothing to send still takes an empty JSON object. Every answer is JSON, never an empty 204, because `apiWrite` parses it |
| Day values | `Day` in `src/miles/api/activity.py` | Strict `YYYY-MM-DD`. `src/miles/api/calendar.py` also bounds a range (1900 to 3000, at most 62 days) |
| Commit failure | `_commit` in `src/miles/api/activity.py` | Private helper that rolls back on the driver's connection if the commit fails (see §6.2) |

The access log prints URLs, so they may carry only ids, days and codes, never free text.

### 2.6 Frontend

- **Actions and shortcuts.** One entry in `actions` in `frontend/src/actions/registry.ts` (`id`, `label`, `run`, `keywords?`, `shortcut?`, `section?`) adds the palette row, the shortcut and the `?` help row. `run` gets only `navigate`, `openPalette` and `openHelp`. An action that needs component state sends a window event, as `frontend/src/activity/openLapseLog.ts` and `LapseLog.tsx` do. The registry is static: an action can depend on the section, but not on state such as "a run is going".
- **Keys in use.** Global: `L`, `?`, `Ctrl+K`. Calendar's own handler: `D W P T N R`. Reason prompt while it shows: `1` to `4`, `N`, `Esc`. Browser-reserved: `Ctrl+T`, `Ctrl+N`, `Ctrl+W`. `Commands.test.tsx` checks clashes inside the registry only, not against section handlers.
- **How a shortcut runs** (`Commands.tsx`, `shortcuts.ts`): one `window` listener. Plain keys do nothing in a text field, `Ctrl` or `Alt` chords do work there, held keys are ignored, and nothing runs while a `<dialog>` is open.
- **Shell** (`frontend/src/shell/Shell.tsx`): header (wordmark, navigation, `LapseLog`), then `ReasonPromptProvider` around `<main>`, then `Commands`. It stays mounted across sections, so it is where something visible everywhere lives. The `actions` and `sections` props let tests pass their own.
- **Bottom docks** (`frontend/src/styles.css`): `.command-dock` is sticky at the bottom, `.reason-dock` sticks above it using `--command-dock-height`, and `html` uses the same value for `scroll-padding-bottom`.
- **Sections** (`frontend/src/sections/registry.ts`): one entry gives a link, a route and a "Go to" action. The `id` is stored in the activity history on every open, so it can never be renamed or reused. Wrap a page in `shell/ErrorBoundary.tsx`.
- **API client** (`frontend/src/api/client.ts`): `apiFetch` and `apiWrite` only. Each feature has a file of hand-written types and calls, such as `api/lapses.ts`. There is no data-fetching library, shared store or timeout.
- **Polling and clocks.** `frontend/src/calendar/useCalendar.ts` is the only repeated loader; it stops while the page is hidden and reloads when seen again. No component ticks every second yet.
- **Dates.** `localToday()` is private to `LapseLog.tsx`. Never use `toISOString()` for a local day, or build a `Date` from a date string.
- **Dialogs.** Native `<dialog>` with `showModal()`. `LapseLog.tsx` shows the form version (focus return, StrictMode, one send only). `Commands.tsx` has an unexported `Modal`. Tests use `standInForModalDialogs` in `frontend/src/test-dialogs.ts`.
- **Reusable parts:** `activity/ChoiceList.tsx`, `activity/keys.ts`, `.button`, `.button-key`, `.dialog`, `.field`, `.rows`. `main` has no tick-list or reorderable list.
- **Design** (`docs/design.md`): the owner approved a **Timer** as a first draft: a ring of 60 thin ticks with the time left in highlight, minutes in Michroma at 64px, and a muted mono label. **Tiles** (muted heading, Michroma number of 42px or more) suit the hours. `--color-attention` is for warnings and debt only. Every screen must work at 800 x 600, and a new screen's look is shown to the owner first.
- **Home** (`frontend/src/sections/Home.tsx`) still shows only the backend status. The approved Home mockup includes the timer, but the ticket doesn't mention Home.

### 2.7 Overlapping unmerged work

All four are drafts with merge conflicts, so nothing here can rely on them.

| PR | Relevance |
|---|---|
| #217 (tasks tables) | Adds `checklist_template`, `checklist_section`, `checklist_item` and others: a different concept from the pre-session checklist, with clashing names. Its revision still has parent `7353c1d58eb8`. Also edits `models.py` and the table list in `tests/test_db_migrate.py` |
| #214 (`miles.tasks`) | Has a `Clock` with `today()` and `now()`, and edits `tests/test_api_imports.py` |
| #154 (form parts) | `frontend/src/forms/ListEditor.tsx`: a keyboard list editor with add, remove, and reorder by `Alt+Up` / `Alt+Down`, very close to what the checklist editor needs |
| #216 (shared UI pieces) | `frontend/src/ui/`: `useRowGrid`, `StatusMessage`, date helpers |

PR #284 (chat status line) also edits `styles.css`.

### 2.8 Tests, docs and checks

- **Backend:** `tests/conftest.py` gives `settings`, `engine`, `app`, `client` and `BASE_URL`. Patch `miles.db.base.utc_now` to move the clock. CI runs in `Pacific/Auckland`, so daylight-saving cases are real; name the zone explicitly in tests about days.
- **Pinned lists a new table changes:** the table list in `tests/test_db_migrate.py`, and the revision ids and table lists in `docs/TESTING_AND_EVALUATION.md` (and one line of `docs/TODO.md`), which name `e21617475b99`.
- **Pinned lists a new action or section changes:** the help-row list in `Commands.test.tsx` ("runs and lists a synthetic action"), and expected rows in `docs/manual-tests/command-palette.md`.
- **Frontend:** vitest with jsdom and globals off; stub `fetch`; use fake timers for clocks. Anything mounted in the shell makes requests in every test that renders `App`, including `sectionOpens.test.tsx`, which treats every `fetch` as a section open.
- **Docs:** `docs/architecture.md` (dependency table, "Where code goes", model registry, routes, "nothing calls `record` yet"), `docs/conventions/backend.md` and `frontend.md`, `docs/design.md`, `docs/manual-tests/`, `docs/TODO.md`, and the README feature table.
- `npm run check` is the same as CI: ruff, TypeScript, pytest, vitest, build. No new dependency appears to be needed.

## 3. Technical concept

Every choice below that the ticket didn't make is an `ASSUMED:` line in §7, referred to here as A1 to A20.

### 3.1 Components

| Part | Where | Holds |
|---|---|---|
| Tables | `src/miles/db/timer.py`, registered in `models.py`, one migration after `e21617475b99` | `work_run`, `work_pause`, `day_off`, `presession_item` |
| Service | new package `miles.timer` (with its import guard test and its entries in `tests/test_api_imports.py`) | Run lifecycle, the flag rule, the interval, totals split by local day, days off, checklist items, and its own small local-day helper (§2.3 allows no shared one) |
| Routes | `src/miles/api/timer.py`, registered in `router.py` | Thin routes over the service; each write commits, then calls `record` where §3.5 says so |
| Timer readout | `frontend/src/timer/`, mounted in `Shell.tsx` | Always-visible state and time, the checklist dialog, the fix dialog, the listeners for the timer actions |
| Hours section | `frontend/src/timer/`, one entry in `sections/registry.ts` (id `hours`, never to be renamed) | Hours tiles, days off, checklist editor |
| Actions | five entries in `frontend/src/actions/registry.ts` | Each sends a window event (the `openLapseLog` pattern); the readout decides what it means in the current state |
| API calls | `frontend/src/api/timer.ts` | Hand-written types and calls over `apiFetch` and `apiWrite` |

Nothing runs in the background. The flag, the interval and every total are worked out from stored instants each time something reads or writes (the `miles.ai.ask` pattern). There is no startup sweep: an open run is left as it is.

### 3.2 Data shapes

All instants are `UTCDateTime`. All ids use `AUTOINCREMENT` (hazard 13). Fixed values are text with a named `CheckConstraint`.

- **`work_run`**: `started_at`; `ended_at` (null while open); `end_kind` (`stopped` or `fixed`, null while open). Checks: `ended_at` and `end_kind` are null together; `ended_at >= started_at`.
- **`work_pause`**: `run_id` (foreign key); `kind` (`needs` or `off_task`); `started_at`; `ended_at` (null while open). Check: `ended_at >= started_at`.
- **`day_off`**: `day` (`date`, unique). One row per day; a range is stored as one row for each of its days.
- **`presession_item`**: `text` (1 to 200 characters after trimming), `position` (integer, order of display).

Invariants the database itself must hold, not only the code: at most one open run, and at most one open pause per run. A partial unique index (`WHERE ended_at IS NULL`) is the intended means; it would be the first in the repo, so it is named by hand and tested by plain SQL insert (§6.6). Nothing derived is stored: on-task time is the run's length minus its pauses.

Names avoid `checklist_*` and `miles.db.checklists` (hazard 12).

### 3.3 Run lifecycle

States, all derived from the rows and the current time: **idle** (no open run), **running**, **paused** (open pause, with its kind), **flagged**.

| Action | Allowed in | Effect |
|---|---|---|
| start | idle | New run starting now. The checklist is a client step before this call; the server doesn't know about it |
| pause (kind) | running | New pause starting now |
| resume | paused | The open pause ends now |
| stop | running, paused | An open pause ends now, then the run ends now with `end_kind = stopped` |
| fix (minutes) | flagged | See below; `end_kind = fixed` |

- An action in any other state is refused with a 409 and a fixed code (such as `timer_not_running`); nothing is stored. This is what makes a double press or a second window harmless: the client reloads the state and shows it, with no error message. Each change is a guarded write (`UPDATE ... WHERE ended_at IS NULL`, checked by row count), so only one of two racing requests wins.
- "Now" is `base.utc_now()` on the server, never a time sent by the client. If the clock went backwards, an end is stored as equal to its start, never before it.
- A **stretch** is the time since the last start, pause or resume. A run is **flagged** when its current stretch is older than the cap, 3 hours (A1), whether it is running or paused (A2). While flagged: the run adds nothing to any total, its earlier stretches included; it has no activity entry; start, pause, resume and stop are refused with `timer_needs_fix`.
- **Fix** takes whole minutes from 0 to 180, default 0 (A3). The stretch ends at its start plus those minutes: for a running stretch that is the run's end; for a paused one the pause and the run both end there. The run then counts like any other.
- **The interval** is on-task time since the latest of: the run's start, and the end of the run's last pause whose kind resets it. `off_task` resets it and `needs` doesn't (A4). The set of resetting kinds is one constant in the service so that #122 can add a served-break kind. The 15-minute mark is `interval >= 900` seconds.
- For #122 the service exposes, as plain functions: the interval, whether a run has just started, pause and resume, and the length of a finished off-task pause. No route or UI is built for #122 here.

### 3.4 Totals

- On-task and off-task time are split at local midnight and each part counts in the day it happened (A5). Split points are the UTC instants of local midnights, so a 23 or 25 hour day is right. A week is Monday to Sunday.
- **Today's total** and **this week's total** include an open run up to now, unless it is flagged (A6).
- **Average per working day** is the on-task time on working days divided by the number of working days. Working days are the finished days of the week, Monday to yesterday, minus days off; a day with no runs still counts; today and future days don't (A7). Time worked on a day off is in the day and week totals but not in the average (A8). With no working days the average is null and shows as a dash.
- **Today's off-task time** is the part of `off_task` pauses that falls in today, including an open one up to now.
- Totals never read the activity history (hazard 10).

### 3.5 Activity history

- New kind `work_run` in `KINDS`. One entry per finished run, written after the commit of the stop or the fix: `item=("work_run", <id>)`, `duration_seconds` = on-task seconds, `occurred_at` = the run's start (A9), the route's zone passed through. No entry for pauses, and none for a flagged run until it is fixed.
- Update `docs/TODO.md` line 203 and the pinned tuple in `tests/test_activity_entries.py`.

### 3.6 API contract

Paths are relative to `/api`. Every answer is JSON. Bodies forbid extra fields. URLs carry only ids and days.

| Route | Body | Answer |
|---|---|---|
| `GET /timer` | | Timer state |
| `POST /timer/start`, `/resume`, `/stop` | `{}` | Timer state |
| `POST /timer/pause` | `{kind}` | Timer state |
| `POST /timer/fix` | `{minutes}` | Timer state |
| `GET /hours` | | Hours summary for the server's local today |
| `GET /days-off?start=&end=` | | The marked days in the range |
| `POST /days-off` and `POST /days-off/remove` | `{start, end}` (strict days, `end >= start`, at most 62 days) | The marked days; both are safe to repeat |
| `GET /presession-items` | | Items in order |
| `POST /presession-items` | `{text}` | The item |
| `PATCH /presession-items/{id}` | `{text}` | The item |
| `DELETE /presession-items/{id}` | | A JSON object, not an empty 204 |
| `POST /presession-items/order` | `{ids}` (every id exactly once) | Items in order |

- **Timer state:** `state` (`idle`, `running`, `paused`, `flagged`), `as_of` (server time), and for an open run: `run_id`, `started_at`, `pause_kind`, `stretch_started_at`, `on_task_seconds`, `interval_seconds`, both as at `as_of`. The client shows a ticking value as the seconds given plus its own elapsed time since the answer arrived, and only while `state` is `running` (hazard 5). It never counts ticks and never compares its clock with the server's.
- **Hours summary:** `day`, `week_start`, `today_seconds`, `week_seconds`, `working_days`, `average_seconds` (or null), `off_task_today_seconds`, `flagged`.
- A 422 never repeats what was sent. Item text must not reach a log or an error (hazard 23).
- Writes use the commit guard of hazard 8.

### 3.7 Interface

**Shortcuts** (A10, A11): `Alt S` start or resume, `Alt N` pause for a need, `Alt O` pause off task, `Alt X` stop, `Alt H` show hours. Chords, because plain keys do nothing in a text field and Chat focuses one on opening (hazard 14). The palette shows each once; "Show hours" and the generated "Go to Hours" must not appear as two rows.

**Readout** in the shell, on every screen:

- Idle: one muted line with the start chord. Open run: the interval as minutes and seconds, the state in words (`running`, `paused · need`, `paused · off task`), and the 15-minute mark.
- The mark is words plus the highlight colour, never the attention colour and never colour alone. Flagged is a warning, so it uses the attention colour, with the time the stretch began and the chord that fixes it.
- It never takes focus. The ticking value is outside any live region; a separate polite line announces a change of state and the mark, once each.
- It loads the state on mount, after each action, when the window is seen again, and about once a minute so that the cap and a second window show up. A failed load shows a muted "timer unavailable" and never breaks the screen (its own error boundary).

**Checklist dialog** (the approved Dialog component): opened by start when idle. Items are checkboxes; arrows or `Tab` move, `Space` ticks, `Enter` confirms the whole list at any point and starts the timer, `Esc` closes without starting. Ticks aren't stored (A12). With no items, start begins the run at once with no dialog (A13). Keys held down from the opening chord are ignored (hazard 17).

**Fix dialog:** any timer chord while flagged opens it. It says when the stretch began and has one number field, "minutes to keep", at 0. `Enter` confirms (A3).

**Hours section** (`/hours`), top to bottom: four tiles (today, this week, average per working day, today's off task); days off (a start day defaulting to today, an end day defaulting to the start, `Enter` marks; the marked days from today onwards listed as ranges, each removable from the keyboard); the checklist editor (add, edit in place, remove, reorder with `Alt Up` and `Alt Down`, the keys of PR #154's `ListEditor`, so that it can replace this one later). Wrapped in `ErrorBoundary`.

**Look.** Tiles and dialogs follow approved components. The readout, the days-off controls and the editor have no approved design (hazard 21): they use existing tokens and classes only, and a screenshot from a temporary database with synthetic runs goes to the owner before the look is settled (A14, A15).

### 3.8 Decisions and rejected alternatives

| Decision | Rejected | Why |
|---|---|---|
| Flag worked out on read | A job that caps at a set time | Nothing runs while MILES is closed or asleep (hazard 3) |
| Fix by minutes after a known instant | Typing a clock time | No midnight or daylight-saving ambiguity, and one key accepts the default |
| Default of 0 minutes | Ending at the cap | The cap would add up to 3 hours nobody worked to the main measure |
| A section for the hours | A dialog | No registry shortcut runs while a dialog is open, so pause and stop would stop working while it shows |
| Alt chords | Plain letters | Hazard 14. Few letters are free and clashes with section handlers aren't checked (hazard 15) |
| One row per day off | A start and end pair | Overlaps and removing part of a range need no logic, and the average is one count |
| 409 and reload for a repeated action | A client token per action | The state machine already makes a repeat harmless |
| Own readout in the shell | The 64px ring of `docs/design.md` | The ring belongs to the Home mockup and shows time left; Home isn't in the ticket (A14) |
| Own list editor | Depending on PR #154 or #216 | Both are unmerged drafts with conflicts (§2.7) |
| Own local-day helper | Importing a sibling's | The import rule forbids it (§2.3) |

## 4. Non-functional requirements

1. **Keyboard only (hard rule 7).** Every action in §1 works without the mouse. The five frequent ones are in the action registry with a chord. Start is one chord plus `Enter`; pause, resume and stop are one chord; a day off for today is two keys once on the page (`Enter` with the defaults).
2. **No lost or invented time.** Durations come from UTC instants on the server. An open run survives a restart, a crash and sleep. A stretch older than the cap is never counted without the owner's fix.
3. **Correct across midnight, week ends and daylight saving.** Tests name their zone (`Pacific/Auckland` and one other) and cover a run across midnight, across Sunday night, and across both changes of the clock.
4. **Safe with two windows and repeated keys.** No state can hold two open runs or two open pauses.
5. **Privacy (hard rule 1).** Run times, hours, days off and item text stay in the local database. None in logs, URLs, error bodies, fixtures, docs, issues, PRs or screenshots; tests and screenshots use synthetic data in a temporary database (hazards 11, 23, 24). No item is seeded by code or a migration.
6. **Design (hard rule 8).** `docs/design.md` tokens and components only; works at 800 x 600 without covering the reason prompt, the command dock or a focused control; `--color-attention` only for the flagged state and errors.
7. **Accessibility.** State is given in words, not colour alone. No ticking value in a live region. Dialogs return focus to where it was.
8. **Fails quietly.** A timer or hours request that fails never breaks another screen and never blocks typing.
9. **Cheap.** A state read touches the open run and its pauses only. The hours read touches the runs of one week. No per-second requests. No AI calls and no new dependency.
10. **Checks.** `npm run check` passes; pinned lists in §2.8 are updated; `docs/architecture.md`, the conventions pages if a pattern is new (partial unique index, shell polling), `docs/design.md` once the look is approved, `docs/TODO.md`, the README feature table and a manual test page are updated.

## 5. Out of scope

- From the ticket: serving burnout steps, skips and debt (#122, #7); linking time to tasks; the phone (ML-14); detecting work automatically (#34); voice commands; targets or alerts on the hours.
- A served-break pause kind, and any route or UI for #122.
- Changing a pause's kind once it has started (A16).
- Editing or deleting a finished run, and any list or chart of past runs or past weeks.
- Storing which checklist items were ticked.
- The timer on Home and the 64px ring.
- Shortcuts that work while a dialog is open, and hotkeys outside the MILES window.
- A settings screen for the cap or the 15 minutes: both are constants in the service.
- A shared local-day helper, a shared commit guard or a shared list editor for other features. Moving the existing private commit helper so this epic can use it is allowed; reshaping other features isn't.
- Changes to `.claude/`.

## 6. Risks and hazards

### 6.1 Time

1. **Midnight.** A run or a pause can cross local midnight, a week boundary or both, while totals are per day and per week. An activity entry has only one day, taken from `occurred_at`, so its duration can't match a split total.
2. **Daylight saving.** Local days in the owner's zone can last 23 or 25 hours. Durations must come from UTC instants, not from wall-clock differences.
3. **Overnight runs.** Nothing runs while MILES is closed or the PC sleeps, so a cap can't depend on a job firing at the right moment. It has to hold when the run is next read, and also in the totals.
4. **The clock can change.** `utc_now` is the wall clock. If it is set back, a pause can appear to end before it starts. The ask service and the scheduler both had to state what happens then.
5. **Slow or stopped browser timers.** A hidden or minimised window throttles `setInterval`, and sleep stops it. Counting ticks would drift; elapsed time has to be worked out from instants.
6. **Two clients.** The window and a browser tab can both be open, so one can show a stale state or repeat an action. Double key presses do the same.

### 6.2 Storage

7. **Two migration heads.** PR #217's revision and any added here would share or skip parents. MILES won't start with two heads. Re-check `npm run alembic -- heads` just before merging, and keep this epic's revisions few and in sequence.
8. **A failed commit can leave the database locked** (`docs/TODO.md` line 81). SQLAlchemy doesn't roll back a commit that failed on a lock, so the pooled connection keeps the write lock. Only `record`, `miles.ai.ask` and the lapse and reason routes handle this; the helper is private to `miles.api.activity`. Lost timer data can't be recovered, so it matters here.
9. **Entries can't be corrected.** A run recorded in the activity history before the owner fixes its end would keep the wrong duration for good.
10. **`record` can lose an entry.** Totals must never be read from the activity history, as the ticket says.
11. **Real data.** In the main checkout, starting MILES migrates the owner's real `private/miles.db`. Use `MILES_DB_PATH` and `MILES_PRIVATE_DIR` for any manual run.
12. **Name clash.** `checklist_*` table names and `miles.db.checklists` are taken by PR #217.
13. **Id reuse.** Without `AUTOINCREMENT`, a deleted highest id is given out again. Activity entries keep item ids as text, so a reused id would point at the wrong run.

### 6.3 Interface

14. **"One key from anywhere" conflicts with plain keys.** They do nothing in a text field, and Chat focuses its text box when it opens. They also do nothing while a dialog is open. Chords work in text fields, but must avoid browser, text-editing and Windows keys. "Anywhere in MILES" doesn't include other programs: global hotkeys are not part of the platform (`docs/architecture.md`, "Design decisions").
15. **Few free letters, unchecked clashes.** The clash test can't see Calendar's or the reason prompt's keys. Calendar's handler wins only when focus is inside its card, so a clash would work in some places and not others.
16. **Function and named keys are untested as shortcuts.** `matchesShortcut` compares lower-cased keys, and `formatShortcut` upper-cases only single characters, so `f9` would show as "f9".
17. **Modal checklist.** While a dialog is open, no registry shortcut runs, pause and stop included. Keys for ticking and confirming have to be handled inside it. A held key can act on the dialog it has just opened (`docs/TODO.md` line 196, the same fault in the lapse dialog).
18. **Focus.** Something always visible must not take focus, and a ticking value inside a live region would make a screen reader talk constantly.
19. **Crowded window at 800 x 600.** The header already wraps, and two sticky docks share the bottom through one height variable. A third fixed element must not cover the reason prompt or focused controls.
20. **Requests from the shell.** They run in every `App` test and on every screen. A backend failure there must not break the rest of the UI: only Calendar has an error boundary today.
21. **Look not approved.** The ring is a first draft and shows "time left", while the ticket describes time that counts up to 15 minutes. The hours view, checklist and day-off controls have no design. `docs/design.md` asks for a mockup or screenshot first.
22. **`styles.css` is one shared file** touched by PRs #154, #216 and #284, so conflicts are likely.

### 6.4 Privacy

23. Checklist items are the owner's own text. They must not reach URLs, logs, errors, fixtures or docs, and never be seeded in code. The API's log prints tracebacks of unhandled exceptions, and a database exception's `params` can hold values even with `hide_parameters=True`; the chat and question routes show how to stop that.
24. Hours, run times and days off are personal too. Screenshots for review must come from a temporary database with synthetic runs.

### 6.5 Scope pressure

25. #122 will build on the stored runs and pauses, but its rules (buffer, debt, serving steps) belong to it and #7. The ticket rules out targets, alerts and linking time to tasks.
26. The ticket leaves these undecided, and each changes stored data or totals: how long a run may go before it is capped, what end time the one-key fix gives, what counts as a "break" that resets the interval (a needs pause, an off-task pause or neither), whether the current run counts in today's total, which days divide the weekly average (days with no runs, today, future days), and whether work done on a day off counts. The define-done pass needs to settle each as an `ASSUMED:` line in §7.

### 6.6 Risks the design adds

27. **First partial unique index.** Autogenerate may not write the `WHERE` clause for SQLite, and `alembic check` may not compare it. Check the generated migration by hand and test the invariant by plain SQL insert. If it can't be made reliable, the fallback is a write that takes the lock first; say so in the plan rather than drop the invariant.
28. **The cap can flag real work.** A stretch of more than 3 hours with no pause loses what is past the cap and ends the run. A pause of more than 3 hours (a long lunch) is flagged as well.
29. **Default of 0 minutes undercounts** when the owner presses `Enter` without thinking. It is the safer direction for the main measure, but it is a loss.
30. **A flagged run hides its earlier, good stretches** from today's total until it is fixed, so the total can drop when the flag appears.
31. **Alt chords and the host.** Checked against Chrome, Edge and the pywebview window only in principle: `Alt D`, `Alt E` and `Alt F` are avoided. Firefox uses `Alt S` and `Alt H` for menus. The handler must call `preventDefault` on a chord it runs; confirm `Commands.tsx` does, and that Calendar's own handler ignores keys with `Alt` held.
32. **Stale readout.** Between loads, a second window or the cap can change the state. The worst case is a refused action followed by a reload, about a minute late for the flag.
33. **Past-dated activity entry.** A fixed run is recorded with a start that can be a day or more old. `record` allows it, but nothing does that today; test it.
34. **Average on a Monday**: there is no finished day, so the tile shows a dash (A7).
35. **Third copy of local-day arithmetic** (after `miles.activity.localday` and `miles.calendar`). Keep it small and tested on the daylight-saving cases; a shared helper is a later refactor.
36. **`sectionOpens.test.tsx` and every `App` test** will see the readout's requests (hazard 20). They need a way to tell them apart before the readout is mounted in the shell.
37. **Section id `hours` is permanent** once it is stored in the activity history.

## 7. Assumptions and open questions

Marks: **[data]** changes what is stored or counted, **[behaviour]** changes what the owner sees or presses, **[look]** needs the owner's eye.

Run lifecycle:

- A1. ASSUMED: a run is flagged when its current stretch (time since the last start, pause or resume) is over 3 hours, a constant (because an unbroken 3 hours is very unlikely with a break allowed every 15 minutes, and a lower cap catches a forgotten stop sooner). **[data]**
- A2. ASSUMED: the same cap applies to a pause left open (because an off-task pause left overnight would otherwise record hours of off-task time for #122 to turn into debt). **[data]**
- A3. ASSUMED: the one-key fix ends the run at the start of the stretch that was left going, the last moment MILES knows the owner was there. Before pressing `Enter` the owner may enter 0 to 180 minutes to keep instead (because ending at the cap would add up to 3 unworked hours to the main measure, and minutes avoid midnight and daylight-saving ambiguity). **[data]**
- A4. ASSUMED: an off-task pause resets the 15-minute interval, a needs pause doesn't, and a new run starts it from zero (because a needs pause is "free", while counting an off-task pause as the break is the stricter reading and stops a break being taken straight after one). #122 adds its own served-break kind. **[behaviour]**
- A16. ASSUMED: a pause keeps the kind it started with; pressing the other pause key while paused does nothing (because the ticket doesn't ask for switching). **[data]**
- A17. ASSUMED: stop while paused ends the pause and the run at that moment, and the pause's length counts (because the owner was off task until then). **[data]**
- A18. ASSUMED: if the clock is set back, a time that would come out negative is stored as zero (because a negative length would corrupt totals). **[data]**

Totals:

- A5. ASSUMED: time is split at local midnight and each part counts in its own day and week (because the owner decided days roll over at midnight). **[data]**
- A6. ASSUMED: the open run counts in today's and this week's totals up to now, unless it is flagged (because the owner looks at the total while working). **[behaviour]**
- A7. Decided by the owner on 2026-12-24 (#316): the average covers the finished days of this week, Monday to yesterday, minus days off; a finished day with no runs still counts, and today doesn't (because an unfinished day makes it read low every morning). **[data]**
- A8. ASSUMED: work on a day off counts in the day and week totals but not in the average (because adding hours without their day would inflate it). **[data]**
- A9. ASSUMED: a run's activity entry is dated at the run's start, and holds the whole on-task time even when the run crossed midnight (because an entry has one day; totals never read it). **[data]**
- A19. ASSUMED: a day off can be any past or future day, in ranges of at most 62 days per step (because that is the calendar route's bound). **[behaviour]**

Interface:

- A10. ASSUMED: the keys are `Alt S` (start or resume), `Alt N` (need), `Alt O` (off task), `Alt X` (stop) and `Alt H` (hours) (because plain letters do nothing in Chat's text box, and these avoid the browser's own chords). **[behaviour]**
- A11. ASSUMED: "from anywhere" excludes the time a dialog is open; the owner presses `Esc` first (because that is how every registry shortcut works, and changing it is #49's ground). **[behaviour]**
- A12. ASSUMED: ticks on the checklist are not stored (because nothing in the ticket reads them). **[data]**
- A13. ASSUMED: with no checklist items, start begins the run at once (because an empty dialog is a wasted key). **[behaviour]**
- A20. ASSUMED: `Esc` on the checklist starts nothing. **[behaviour]**
- A14. ASSUMED: the timer is a compact readout in the shell, not the 64px ring, and Home is unchanged (because the ring belongs to the Home mockup, shows time left, and Home isn't in the ticket). **[look]**
- A15. ASSUMED: the hours are a section, `/hours`, with the days off and the checklist editor below the tiles (because a dialog would switch off pause and stop while it shows). The readout, days-off controls and editor have no approved design; a synthetic screenshot goes to the owner before the look is settled. **[look]**

Open questions for the owner (none blocks the breakdown):

1. Is 3 hours the right cap, and is 0 minutes the right default for the fix (A1, A3)?
2. Should an off-task pause reset the 15 minutes (A4)?
3. Answered on 2026-12-24: today doesn't count in the weekly average (A7).
4. Are the five chords acceptable (A10), and which browser, if any, is used besides the MILES window (risk 31)?
5. The look of the readout and the Hours page (A14, A15).
