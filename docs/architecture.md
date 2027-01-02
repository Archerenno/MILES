# MILES architecture

How the core platform's parts fit together, where new code goes, and the rules every later epic follows. It describes the code on `main`. The fine detail lives in ["Backend conventions"](conventions/backend.md) and ["Frontend conventions"](conventions/frontend.md); this page states each rule briefly and links there.

## Components

MILES is one Python process.

```text
 uv run miles                          uv run miles serve
      │                                        │
      └──────────────┬─────────────────────────┘
                     ▼
 miles.cli      checks the settings, binds the port (miles.server.bind_socket),
                migrates the database, builds the server (miles.server.build_server)
                     │
      ┌──────────────┴───────────────┐
      ▼                              ▼
 miles.desktop.run              server.run() in the foreground
 server on a background thread, until Ctrl+C
 pywebview window on the main thread
      │                              │
      └──────────────┬───────────────┘
                     ▼
 uvicorn on 127.0.0.1:<MILES_PORT>
                     │
                     ▼
 miles.api.create_app(settings)       on start: migrate to head, open the one engine,
                     │                mark cut-off Claude calls, build the one AI service
                     │                and the one calendar service
      ├── /api/*          JSON routers → SessionDep → miles.db → SQLite (MILES_DB_PATH)
      └── any other GET   the built UI in frontend/dist (miles.api.ui)
                     ▲
      ┌──────────────┴───────────────┐
 pywebview window                browser tab
```

The window and a browser tab are two clients of the same HTTP server. Neither has anything the other lacks, apart from the window's limits listed in the "Desktop window" bullets of [Backend conventions](conventions/backend.md).

## Dependency rule

Imports run one way only: `miles.config` ← `miles.db` ← `miles.ai` ← `miles.api` ← `miles.server` ← `miles.cli`. Here `miles.ai` stands for the service layer, which holds logic that is neither storage nor HTTP; its packages are `miles.activity`, `miles.ai`, `miles.backup`, `miles.calendar`, `miles.systems`, `miles.tasks` and `miles.timer`. A service package imports at most `miles.config`, `miles.privatefiles`, `miles.db`, `miles.activity` (except `miles.calendar` and `miles.systems`, which don't) and itself, and `miles.api` imports the service packages listed in `tests/test_api_imports.py`.

| Module | May import from MILES | Enforced by |
|---|---|---|
| `miles.config` | nothing | |
| `miles.privatefiles` | at most `miles.config`; takes explicit paths, so any layer may import it | `tests/test_privatefiles_imports.py` |
| `miles.db` | `miles.config` | `tests/test_db_imports.py` |
| `miles.activity` | `miles.config`, `miles.privatefiles`, `miles.db`; no other service package; never `fastapi`, `starlette` or `webview` | `tests/test_activity_imports.py` |
| `miles.ai` | `miles.config`, `miles.privatefiles`, `miles.db`, `miles.activity`; never `fastapi`, `starlette` or `webview` | `tests/test_ai_imports.py` |
| `miles.backup` | `miles.config`, `miles.privatefiles`, `miles.db`, `miles.activity`; no other service package; never `fastapi`, `starlette` or `webview`. Only `miles.backup.encryption` imports `cryptography` | `tests/test_backup_imports.py` |
| `miles.calendar` | `miles.config`, `miles.privatefiles`, `miles.db`; no other service package; never `fastapi`, `starlette` or `webview`. Only `miles.calendar.google.provider` imports `google.*`, only `miles.calendar.icloud.gateway` imports `caldav`, and only `miles.calendar.icloud.parse` imports `icalendar` and `recurring_ical_events`; the same test pins which module may import each calendar library | `tests/test_calendar_imports.py` |
| `miles.tasks` | `miles.config`, `miles.db`, `miles.activity`; no other service package; never `fastapi`, `starlette` or `webview` | `tests/test_tasks_imports.py` |
| `miles.timer` | `miles.config`, `miles.privatefiles`, `miles.db`, `miles.activity`; no other service package; never `fastapi`, `starlette` or `webview` | `tests/test_timer_imports.py` |
| `miles.systems` | `miles.config`, `miles.privatefiles`, `miles.db`; no other service package; never `fastapi`, `starlette` or `webview` | `tests/test_systems_imports.py` |
| `miles.api` | `miles.config`, `miles.db`, `miles.activity`, `miles.ai`, `miles.backup`, `miles.calendar`, `miles.systems`, `miles.tasks`, `miles.timer`, `miles.__version__` | `tests/test_api_imports.py` |
| `miles.server` | `miles.api`, `miles.config`; never prints or exits | |
| `miles.win32` | nothing; holds every `ctypes` call, and loads no Windows library on import | |
| `miles.instance` | `miles.win32` | |
| `miles.desktop` | `miles.instance`, `miles.win32`; it's handed the server and socket, and never prints or exits | |
| `miles.shortcuts` | nothing | |
| `miles.cli` | everything above; imports `miles.desktop` only inside the window command | |

Only `miles.desktop.open_window` imports `webview`, and only inside the function (`tests/test_no_toplevel_webview.py`). Core code never imports `miles.desktop`, `miles.cli` or `webview`.

Why: the same HTTP API must run with no window, for the phone app (ML-14) and the always-on box (ML-15).

`miles.extract` (ML-03) sits outside this chain. It's a one-off import package; see [`docs/extract-package.md`](extract-package.md).

## Where code goes

| Kind of code | Place |
|---|---|
| A setting | a field on `Settings` in `src/miles/config.py`, plus a line in `.env.example` |
| A table model | a module that subclasses `MilesModel`, imported in `src/miles/db/models.py` |
| Engine and sessions | `src/miles/db/engine.py`, `src/miles/db/session.py` |
| A migration | `src/miles/migrations/versions/`; the runner is `src/miles/db/migrate.py`, and the copy made first is `src/miles/db/upgrade_copy.py` |
| Logic that isn't storage or HTTP (a service) | a service package such as `src/miles/ai/` or `src/miles/tasks/`, with its own guard test copied from `tests/test_ai_imports.py` |
| Systems, sub-systems, primitives and the active time system (ML-02) | `miles.systems.service`, the only module that reads or writes the systems tables. Over HTTP: `miles.api.systems`. See [Systems framework](systems-framework.md) |
| Today's date, or the current time, in task code | a `Clock` from `miles.tasks.clock`, handed in; never `date.today`, `datetime.now` or `utc_now` |
| The dates of a repeat rule (ML-05) | `Rule` in `miles.tasks.recurrence`; never step from the previous date. Weekly is `day` 7 and fortnightly is `day` 14. `None` from `first_after` means no date is left up to 2100-12-31, so a caller must handle it. The dates you pass in may lie outside 2000-01-01 to 2100-12-31, but an anchor or interval outside its limits raises `ValueError`. `between` over a long period returns many dates (a daily rule over the whole range gives about 36,900), so a caller that writes rows must limit the period |
| Creating, editing, tagging, completing, blocking, moving or deleting a task or subtask, or creating, renaming, moving or deleting a list (ML-05) | `miles.tasks.service`, which also checks every value. The caller commits. See "Task service" in [`conventions/backend.md`](conventions/backend.md) |
| The order of tasks, lists and later checklist rows (ML-05) | `append`, `remove` and `move` in `miles.tasks.ordering`, with a `Container` that says which rows are ordered together; never write `position` yourself |
| An error a task rule raises | `TaskError` from `miles.tasks.errors` (status, code, fixed sentence) |
| Focus timer rules (ML-38) | `miles.timer`: `rules` has the constants (the 4-hour cap, the 3 h 30 min warning point, the 15-minute interval, the pause kinds that reset it) and the arithmetic over a run, its pauses and the logged lapses (a lapse with a length also resets the interval), and `runs` has the state read and `start`, `pause`, `resume`, `stop` and `fix`. An action takes the write lock before it reads, and leaves the commit to the caller. The state, the flag and every length are worked out on read, never stored. `days_off` marks, unmarks and lists the days that aren't working days, and `items` keeps the checklist shown before a block (`miles.api.presession`). The run lifecycle is over HTTP: `miles.api.timer` |
| Productive hours (ML-38) | `read_hours` in `miles.timer.totals`: on-task and off-task time cut at local midnight (`miles.timer.localday`, private to the package), with the week's total and the average per finished working day (today is left out of it). It reads one week's runs, and that week's lapses from the activity history (`miles.timer.lapses`): a lapse with a time and a length moves its minutes from on task to off task. Over HTTP: `miles.api.hours` |
| Calendar providers (ML-07) | follow `CalendarProvider` in `miles.calendar.model`; tests use `tests/fake_calendar.py` |
| Storing a calendar pull (ML-07) | `pull_source` in `miles.calendar.store`, the only module that writes the calendar tables. It asks the provider with no transaction open, then writes everything in one |
| Whether a calendar source is set up (ML-07) | `check_sources` and `has_usable_token` in `miles.calendar.sources`, which also holds the paths of the Google client and token files and the read-only scope. Its results hold fixed names only, so they are safe to show. The calendar service (`miles.calendar.service`) calls `check_sources` once at start and `has_usable_token` at each status call |
| Calendar status, and starting a pull (ML-07) | `CalendarService` in `miles.calendar.service`, one per app at `app.state.calendar`; routes take it with `CalendarDep`. Over HTTP: `miles.api.calendar`. `refresh` returns at once and answers whether a pull started. Pulls run only on the coordinator's thread, one source after another, never in a request or on the event loop. A status holds codes and fixed names only |
| Automatic calendar pulls (ML-07) | `miles.calendar.scheduler` wakes about once a minute, first as soon as the app starts, and calls `CalendarService.pull_due` in a worker thread. It compares clock times, so a computer that slept catches up. A configured source is due when it never succeeded or last did at least 1 hour ago, was last tried at least 15 minutes ago (`miles.calendar.due`), and its sign-in wasn't refused since MILES started. A manual refresh that gets past the sign-in ends that wait. A stored or remembered time later than now, left by a clock that was set back, is ignored |
| Building a real calendar provider (ML-07) | `build_providers` in `miles.calendar.providers`, which returns one for each configured source. Build one only for a configured source, and import its module only then |
| Calendar local time and event text (ML-07) | `miles.calendar.localtime` for instants and the owner's wall clock; `miles.calendar.text` for the repairs made before event text is stored |
| Google Calendar JSON to MILES's types (ML-07) | `map_event` and `map_calendar` in `miles.calendar.google.mapping`: pure functions that import no Google library. `GoogleProvider` in `miles.calendar.google.provider` calls them. One item that stays unreadable makes its calendar incomplete on every pull until it changes or leaves the window |
| Reading an iCloud account (ML-07) | `ICloudGateway` in `miles.calendar.icloud.gateway` sends every request and is what keeps iCloud read-only, because the app password allows writing. A test fails if it names a method that writes or deletes. Every request passes its host check, and errors leave it as a category, a class name, the stage that failed and the HTTP status only. `ICloudProvider` in `miles.calendar.icloud.provider` joins it to the parser. An answer that can't be trusted is a failure or an incomplete calendar, never an empty one, because an empty one would delete stored events. Tests use the real library over `tests/fake_icloud.py` |
| Reading iCalendar text (ML-07) | `parse_events` in `miles.calendar.icloud.parse`: a pure function from one text to normalised events, with repeats expanded inside the window. It raises only `UnreadableCalendarText`, which carries none of the text |
| Reading calendar events (ML-07) | `list_events` and `local_today` in `miles.calendar.events`. Over HTTP: `GET /api/calendar/events` in `miles.api.calendar`. The order is fixed: by start, all-day before timed on the same day, then title, then `id` |
| What goes inside a backup (ML-21) | `take_snapshot` in `miles.backup.snapshot` copies the live database; `write_archive` in `miles.backup.archive` writes that copy and the private folder to any binary stream, such as an `EncryptingWriter`. The caller deletes the snapshot, which is a plain copy of everything, and throws away the output if either fails. See [Backup file format](backup-format.md#archive) |
| Encrypting and decrypting a backup file (ML-21) | `EncryptingWriter` and `DecryptingReader` in `miles.backup.encryption`, with the failure codes in `miles.backup.errors`. The format is fixed: see [Backup file format](backup-format.md) |
| Opening a backup and proving it is whole (ML-21) | `unpack_backup` in `miles.backup.restore`, the only code that should read a backup. The caller makes an empty staging folder and always deletes it, because it receives plain copies of everything, also when the check fails. It returns the database's hash to compare with the snapshot's. See [Checking a backup](backup-format.md#checking-a-backup) |
| Naming, listing and deleting backup files (ML-21) | `miles.backup.files`: `read_set_id` (writes nothing), `ensure_set_id`, `list_backups`, `give_final_name` (never replaces a file; don't use `os.replace`) and `prune_backups`. The name itself is in `miles.backup.names`. Which files to delete is decided only by `names_to_delete` in `miles.backup.retention`, which touches no file |
| Storing a system change (ML-40) | `add_draft`, `read_open`, `get_change`, `discard` and `list_changes` in `miles.ai.changes`. Each takes the caller's session and leaves the commit to the caller; only `move`, which changes a status, commits. To approve a draft or read changes, use `approve`, `open_change` and `change_page` in `miles.ai.approval`, which settle a half-done change first. No route calls them yet; only `recover` runs, at start-up |
| Calls to Claude | only through `AIService.call` in `miles.ai.service`; tests use `tests/fake_claude.py` |
| Recording an activity entry | `record` in `miles.activity.recorder`, after your own commit; only the activity history's own routes use `add_entry`. See [Activity history](#activity-history) |
| Adding a reason to a stored activity entry | `set_reason` in `miles.activity.reasons`, or `POST /api/activity/{id}/reason` in `miles.api.activity`; see [Activity history](#activity-history) |
| Reading activity entries | `read_entries` in `miles.activity.reads`, or `GET /api/activity` in `miles.api.activity`; see [Activity history](#activity-history) |
| A new kind of activity entry | a name in `KINDS` in `miles.activity.entries`, in the PR that first records it |
| API routes | a module under `src/miles/api/` exposing an `APIRouter`, registered in `src/miles/api/router.py` |
| Shared route dependencies (`SessionDep`, `EngineDep`, `SettingsDep`, `AIServiceDep`) | `src/miles/api/deps.py` |
| The API error body, and the handlers for validation errors and the systems service's refusals | `src/miles/api/errors.py` |
| UI serving | `src/miles/api/ui.py` |
| Entry points | `src/miles/cli.py`, `src/miles/windowed.py` (from a shortcut, with no terminal), `src/miles/server.py`, `src/miles/desktop.py` |
| The offer to update, at a start from a shortcut | `src/miles/update.py` decides and asks; `src/miles/update.ps1` does the update in its own terminal. The UI build writes `frontend/dist/build-commit.txt` (`frontend/vite.config.ts`) |
| The app icon | `frontend/assets/`: `miles.svg` (the source) and `miles.ico`. Not part of the UI build. `ICON` in `src/miles/cli.py` holds the path; see [`docs/design.md`](design.md#desktop-window) |
| Backend tests | `tests/`, shared fixtures in `tests/conftest.py` |
| A UI section | a component in `frontend/src/sections/` or its feature's folder (such as `frontend/src/timer/Hours.tsx`), plus an entry in `frontend/src/sections/registry.ts` |
| The shell (navigation, not-found page, error boundary) | `frontend/src/shell/`. The shell wraps every section in `ErrorBoundary`, so that data it can't render shows a message and a reload link instead of blanking the app. Add another inside a page only when a smaller part should fail alone, or with `resetKey` when it should try again as that value changes, such as after new data loads |
| A UI action or keyboard shortcut (#49) | one entry in `actions` in `frontend/src/actions/registry.ts`; see [Actions and shortcuts](#actions-and-shortcuts) |
| Parts that more than one section uses (row grid, status message, dialog, dates, write queue, error messages) | `frontend/src/ui/` |
| API calls and response types | `frontend/src/api/` |
| The Systems pages (ML-02) | `frontend/src/sections/systems/`; see [Pages](systems-framework.md#pages) |
| Form fields, buttons and ordered lists (ML-02) | `frontend/src/forms/`: shared by Systems pages and new forms. The rules are in the [frontend conventions](conventions/frontend.md) |
| Calendar date helpers (ML-07) | `frontend/src/calendar/dates.ts`: weeks, headings, the `view` and `date` query values, and which days an event is on. It takes its day arithmetic from `frontend/src/ui/dates.ts`, and works on year, month and day numbers and on the local time as the server wrote it. Never build a JavaScript `Date` from an event time or date string, because the machine's zone could move it to another day |
| Calendar loading and source status in the UI (ML-07) | `frontend/src/calendar/useCalendar.ts` does all of Calendar's loading, polling and refreshing. Status answers are applied in the order they were asked for, so a slow old one can't hide a pull that has started. Events show only once a status has arrived, so an unconnected calendar never looks like a free week. `frontend/src/calendar/status.ts` turns the API's codes into words and decides the attention colour; the API never sends a message |
| Parts of the activity history UI (#68) | `frontend/src/activity/`: the numbered choice list (`ChoiceList.tsx`) and its key helpers (`keys.ts`), the recording of section opens (`sectionOpens.ts`), the lapse log (`LapseLog.tsx`, rendered by the shell; only its button and the "Log a lapse" action, through `openLapseLog.ts`, open it; a stored lapse sends the window event `LAPSE_LOGGED`, on which the timer readout and the Hours tiles load again), and the reason prompt (`reason.ts` for its hook, `ReasonPrompt.tsx` for the strip the shell mounts). The list doesn't listen for digits: the parent attaches `digitHandler`. A key handler that isn't a registry action checks `shouldIgnoreKey` from `frontend/src/actions/shortcuts.ts` first |
| The Hours section (ML-38) | `frontend/src/timer/`: `Hours.tsx` is the page, with the tiles, and `DaysOff.tsx` is the days off card below them. `useReloaded.ts` loads each of them on opening, when the window is seen again, and every 60 seconds while visible. A failed reload keeps the last answer and says so. Marking or removing days also reloads the tiles |
| The focus timer readout (ML-38) | `frontend/src/timer/`: `useTimer.ts` loads the state and counts on from the answer, by whichever of `performance.now()` and `Date.now()` has moved further, so sleep and a clock set back are both handled. It returns `takeTurn`, for an action to apply the state it gets back in the right order. `TimerReadout.tsx` shows the line and has its own error boundary. The shell passes it to `Commands`, which puts it in the command dock. It must stay on one line, because the reason prompt and scrolling rely on `--command-dock-height` |
| The focus timer's shortcuts and fix dialog (ML-38) | `frontend/src/timer/`: `commands.ts` has the window event that the four registry actions send. `useTimerCommands.ts` handles it: it reads the state from the server first and then decides, so a readout that is behind never does. `writeFor` there is the one place that says what a command does in each state. A command sent while another is out is ignored, a 409 only reloads, and any other failure shows a note on the timer line. A start also asks for the checklist, beside the state read and for at most 2 seconds. An idle timer with items opens the checklist dialog; with none, or if they can't be had, it starts at once. The server knows nothing of this step. `FixDialog.tsx` is the dialog for a flagged run. `useFlagWarning.ts` decides when the warning before the flag shows, only from the server's answers, and `WarningPopup.tsx` is the pop-up: not a modal `<dialog>`, so it takes no focus and the shortcuts keep working |
| The pre-session checklist editor (ML-38) | `frontend/src/timer/ChecklistEditor.tsx`, the card at the bottom of the Hours page. Its types and calls are in `frontend/src/api/presession.ts`, which the checklist dialog (`ChecklistDialog.tsx`, opened by `useTimerCommands.ts` before a start) also uses |
| Styles | `frontend/src/styles.css`; the rules are in [`docs/design.md`](design.md) |
| Frontend tests | next to the file, named `*.test.ts` or `*.test.tsx` |
| CI | `.github/workflows/ci.yml` |
| Task runner | the root `package.json` |

## Conventions for later epics

### Tables and the base model

Subclass `MilesModel`, which supplies `id`, `created_at` and `updated_at`. Datetimes are timezone-aware UTC through `UTCDateTime`. A naive datetime is refused, because guessing a zone would hide bugs in calendar and rule code. Constraint names come from `NAMING_CONVENTION`; a `CheckConstraint` needs an explicit name. An exact decimal is stored as text through `DecimalText`, because SQLite has no decimal type.

- `created_at` is set when the object is built, not when it's saved.
- `updated_at` is updated by the model and by SQLAlchemy's `update()`, but not by hand-written SQL. A data migration that changes rows must set it itself.
- No SQLite tuning beyond foreign keys is set: no WAL mode and no busy timeout.
- **A failed commit is rolled back by the connection itself.** SQLite refuses a commit while another connection is reading, and SQLAlchemy then rolls nothing back. The connections of `create_db_engine` do it instead, then raise the same error. If the rollback fails too, the connection is closed, which releases the lock, and the pool opens a new one. This covers every `commit()` on a session, an engine or the driver's connection, but not a `COMMIT` sent as SQL text, so don't commit that way. The migration engine isn't covered and doesn't need it: it closes its connection after every use, which discards the change.
- Test-only tables use a `test_` prefix and are created with `create_all(tables=[...])`.

### Model registry

Import the module that defines a table in `miles.db.models`, or Alembic's autogenerate won't see it. The registered tables are ML-02's four systems tables (`system`, `system_primitive`, `ledger_entry` and `active_system`), defined in `miles.db.systems`; `ai_call`, the Claude call log, in `miles.db.ai_call`; ML-07's three calendar tables (`calendar_source`, `calendar` and `calendar_event`), in `miles.db.calendar`; `conversation` and `message`, MILES chat's stored conversation, in `miles.db.conversation`; `activity_entry`, the activity history (ML-30), in `miles.db.activity`; `question`, what MILES asks the owner, in `miles.db.question`; `system_change`, every change to a system document asked for in chat (ML-40), in `miles.db.system_change`; `work_run`, `work_pause`, `day_off` and `presession_item`, the focus timer's storage (ML-38), in `miles.db.timer`; and ML-05's eleven tables, where `task_list`, `task`, `tag`, `task_tag` and `task_occurrence` are in `miles.db.tasks`, and `checklist_template`, `checklist_section`, `checklist_item`, `checklist_series`, `checklist_occurrence` and `checklist_occurrence_task` are in `miles.db.checklists`.

### Migrations

Alembic is the only thing that creates or changes schema. Never call `create_all` outside tests. For a new revision, run `npm run alembic -- revision --autogenerate -m "..."`, then read the result before committing it. `npm run alembic -- check` doesn't compare CHECK constraints, so cover each one with a plain SQL insert in a test, as in `tests/test_db_question.py`. Migrations are online only: `--sql` isn't supported.

> **Warning: migrations run automatically on the configured database at every start (`miles` and `miles serve`). An existing database is copied first when an upgrade is pending; if the copy fails, the upgrade doesn't run.** In the main checkout that is the real `private/miles.db`. A failed run changes nothing, because all pending revisions share one transaction. A wrong migration that succeeds can only be undone by going back to a copy, as described below.

**Going back to a copy.** Before an upgrade changes an existing database, MILES copies it beside the original as `<database file name>.before-upgrade-<UTC time>.db` and keeps the last 3. To go back to one:

1. Close MILES.
2. Move `miles.db`, together with any `miles.db-journal`, `miles.db-wal` and `miles.db-shm`, into another folder under `private/`. Keep their names, and keep them together: SQLite may need those files to read that database, and would wrongly apply them to the restored one.
3. Copy (don't move) the chosen `miles.db.before-upgrade-<UTC time>.db` to `miles.db`.
4. Go back to the version of the code from before the upgrade. Otherwise the next start upgrades the database again, after making a new copy.

Anything saved after the copy was made is only in the database you moved away. If `MILES_DB_PATH` is set, use that file's name and folder instead. `npm run alembic -- upgrade` makes no copy.

How the copies behave (`src/miles/db/upgrade_copy.py`):

- Old copies are deleted only after an upgrade succeeds, so there can briefly be more than 3. Only files with exactly that name pattern are deleted, so rename a copy to keep it for good.
- A wrong upgrade must be noticed before 3 more upgrades have run, or the last copy from before it is gone.
- A new copy replaces an earlier one with exactly the same bytes, so starts that keep failing don't use up the 3 places.
- An empty (0-byte) database file counts as no database and isn't copied.
- If another program keeps the database locked, the copy gives up after about 13 seconds and MILES doesn't start.
- If MILES is killed while copying, a `.partial.db` file can stay behind. It's never used as a copy and is gitignored, so delete it by hand.

The rest (foreign keys off during migrations, `PRAGMA foreign_key_check`, bound values, `alembic.ini`) is in the "Migrations" and "Writing a migration" bullets of [Backend conventions](conventions/backend.md).

### API routes

Build the app only with `create_app(settings)` from `miles.api`. A feature exposes an `APIRouter` and registers it in `src/miles/api/router.py`, nowhere else, without repeating `/api` in its paths. Routes that use the database take `SessionDep` from `miles.api.deps`, or `EngineDep` when they call a service that opens its own session, and are plain `def`; a route that needs a setting takes `SettingsDep`. Errors use the MILES body from `miles.api.errors` (`{detail, code, errors?}`), and a 422 never repeats what the client sent. FastAPI's `/docs` and `/redoc` pages are off. Sessions never commit by themselves, so a route commits explicitly; that keeps it visible where writes happen. A later epic can add commit-on-success on purpose. Never add a route outside `/api`: those paths belong to the frontend's router. Details: the "API" and "Serving the UI" bullets in [Backend conventions](conventions/backend.md).

The routes so far:

- `GET /api/health`
- `GET /api/ai/budget` reports the month's Claude spend and can't cause a Claude call.
- The seven under `/api/chat`. Sending and retrying a message can each make one paid call.
- `GET /api/timer` gives the focus timer's state, and `POST /api/timer/start`, `/pause` (`{kind}`), `/resume`, `/stop` and `/fix` (`{minutes}`) change it; the others take `{}`. Each answers with the state, which always has every field (null where it doesn't apply) and leaves out the pause's id. `fix_max_minutes` is the most minutes a fix accepts, so the UI holds no copy of the limit. `warn_in_seconds` and `flag_in_seconds` count from `as_of` to the warning and to the flag, for a running or paused run only. `minutes` is required and must be a JSON whole number from 0 to 240, because a fix is permanent. Stop and fix answer an idle state without reading again, so a failed read can't report a stored action as failed. A refused action is a 409 with a `timer_` code and stores nothing.
- `GET /api/hours` returns today's and this week's on-task time, the average per working day and today's off-task time, for the computer's local today. The average covers Monday to yesterday, minus days off, and is null when that leaves no day.
- `GET /api/activity` reads the activity history; see [Activity history](#activity-history).
- `POST /api/activity/lapses` logs a lapse; see [Activity history](#activity-history).
- `POST /api/activity/section-opens` stores that the owner opened a section; see [Activity history](#activity-history).
- `POST /api/activity/{id}/reason` sets an entry's reason and note, once; see [Activity history](#activity-history).
- `GET /api/questions?status=pending`, `GET /api/questions?since=<time>`, `GET /api/questions/{question_id}` and `POST /api/questions/{question_id}/answer` show what MILES asks the owner and take the answer; see [Question routes](#question-routes).
- `GET /api/calendar/status` says how both calendar sources stand, and `POST /api/calendar/refresh` starts a pull and answers at once. Neither returns event data.
- `GET /api/calendar/events?start=YYYY-MM-DD&end=YYYY-MM-DD` returns the stored events of up to 62 local days. It is the only calendar route that returns event text. Details of all three: the "Calendar routes" bullet in [Backend conventions](conventions/backend.md).
- `GET /api/days-off?start=YYYY-MM-DD&end=YYYY-MM-DD` gives the marked days off in a range of up to 62 days, both ends included. Without `end`, it gives every marked day from `start` onwards. `POST /api/days-off` marks a range and `POST /api/days-off/remove` unmarks one; each takes `{start, end}`, is safe to repeat, and answers with every marked day from today onwards.
- `GET /api/presession-items` lists the checklist shown before a work block, in order. `POST /api/presession-items` (`{text}`) adds an item at the end, `PATCH /api/presession-items/{id}` (`{text}`) changes one, `DELETE /api/presession-items/{id}` removes one and answers `{"deleted": true}`, and `POST /api/presession-items/order` (`{ids}`, every id once) reorders them; ids that no longer match the stored list are a 409 and change nothing. Text is trimmed and 1 to 200 characters. It is personal, so no URL, log line or error holds it.

### Settings

A new setting is a field on `Settings` plus a line in `.env.example`; a test fails if the two drift. Fourteen exist: `db_path`, `private_dir`, `port`, `anthropic_api_key`, `ai_monthly_cap_nzd`, `ai_hard_stop`, `ai_nzd_per_usd`, `icloud_username`, `icloud_app_password`, `backup_dir`, `backup_passphrase`, `backup_keep_daily`, `backup_keep_weekly` and `backup_keep_monthly` (`MILES_DB_PATH`, `MILES_PRIVATE_DIR`, `MILES_PORT`, `MILES_ANTHROPIC_API_KEY`, `MILES_AI_MONTHLY_CAP_NZD`, `MILES_AI_HARD_STOP`, `MILES_AI_NZD_PER_USD`, `MILES_ICLOUD_USERNAME`, `MILES_ICLOUD_APP_PASSWORD`, `MILES_BACKUP_DIR`, `MILES_BACKUP_PASSPHRASE`, `MILES_BACKUP_KEEP_DAILY`, `MILES_BACKUP_KEEP_WEEKLY`, `MILES_BACKUP_KEEP_MONTHLY`). The Claude API key, the two iCloud values and the backup passphrase are pydantic secrets and are `None` when unset or blank, as is `backup_dir`. One field validator, shared by the five, turns a blank or whitespace-only value into `None`; the model-wide `env_ignore_empty` was not used because it would also change how a blank `MILES_PORT=` or `MILES_DB_PATH=` behaves, and misses whitespace-only values. A non-blank secret is kept exactly as typed. The iCloud values get no format check, and setting only one of them is accepted: ML-07 T7 (#161) decides whether the source is configured. The cap and the rate are `Decimal` with `gt=0`, not floats, because later tasks multiply money with them; pydantic refuses `NaN` and infinity for `Decimal`. There is no upper limit or decimal-place rule, as the issue gives none. `hide_input_in_errors` is not set: a secret from the environment or `.env` is always a string, so it can't fail validation, and the CLI prints only each field's message, never `str(error)`, so a raw `ValidationError` shows a rejected cap or rate but never a secret. Only entry points call `load_settings()`; everything else takes a `Settings` argument. `MILES_*` environment variables beat the repo root's `.env`, which beats the defaults. A relative `db_path` or `private_dir` resolves against the repo root. `backup_dir` is left as given, so that a relative one doesn't stop the start and the code that writes backups can refuse it. `Settings.backup_setup` says whether backups are on (folder and passphrase both set), off (neither) or incomplete (one). The keep counts default to 7, 4 and 6, with minimums 1, 0 and 0.

`check_private_dir` lives in `miles.privatefiles`. Every reader or writer of `private_dir` must call it on the resolved path before opening or writing anything there (for the desktop window, `miles.cli` does it before the port and the database). It skips ancestors that are missing or sit under a file. The second case raises `NotADirectoryError` only on POSIX, so the test for it guards the rule only on Linux (CI).

MILES must run from a source checkout: the repo root is the nearest folder above the package that holds `pyproject.toml`. So in a git worktree, the default database is that worktree's own `private/miles.db`, not the owner's real one. Details: the "Settings are passed, never global" and "How settings resolve" bullets in [Backend conventions](conventions/backend.md).

### UI sections

One entry in `sections` in `frontend/src/sections/registry.ts` (`id`, `label`, `path`, `component`) adds both the navigation link and the route. An optional `routes` list adds pages below the section's path (`{ path, component }`, with a relative path), and the section's link stays current on all paths below it, including unknown ones, which show the not-found page. An optional `shortcut` opens the section from any screen and shows on its "Go to" row in the palette, so don't add a second action for it. Without `routes`, the path matches exactly. A section at `/` can't have `routes`. Nothing detects that. Duplicate ids or paths are caught by a test, not by the app. `App` takes an optional `sections` prop, so tests can pass their own list.

**A section `id` is stored data: never rename it, or reuse it for another section.** The shell records an open under it (see [Activity history](#activity-history)), so a new name would split that section's history. It must be 1 to 40 characters, each `a-z`, `0-9` or `-`, or its opens are refused and lost without a sign. `frontend/src/sections/registry.test.ts` checks this form for every section, and that no two share an id or a path; it ignores letter case and a trailing slash in paths, as the router does. A section needs no code of its own to be recorded.

Look and feel: [`docs/design.md`](design.md).

### Actions and shortcuts

`actions` in `frontend/src/actions/registry.ts` is the single source for the command palette (`Ctrl+K`, or the command line along the bottom), the shortcuts and the `?` shortcut help. Add an action by adding one entry: `id`, `label`, `run`, and optionally `keywords`, `shortcut` and `section`. `App` takes an optional `actions` prop, so tests can pass their own list.

- Every section gets a "Go to ..." action from the section registry. Its sub-pages don't.
- `run` gets `navigate`, `openPalette` and `openHelp`. An action that needs a component's state asks it through a window event, as `openLapseLog` in `frontend/src/activity/openLapseLog.ts` does.
- An action with a `section` exists, in the palette, help and keyboard alike, only while that section is open. The component itself may not be ready yet (still loading), so `run` must cope with that.
- A `shortcut` is `{ key, ctrl?, alt? }`, with a letter in lower case. Without `ctrl` or `alt` it is a plain key: it does nothing while typing in a text field, and a letter needs Shift up. Frequent actions get one.
- Two actions on one shortcut in one scope fail `Commands.test.tsx`; a section's shortcut also clashes with a global one. The test sees only the registry, so check other key handlers too: the reason prompt uses `1` to `4`, `N` and `Esc`, and while it shows these win, its `N` over Calendar's.
- Don't use what the browser reserves (`Ctrl+T`, `Ctrl+N`, `Ctrl+W`) or text editing uses (such as `Ctrl+A`, `Ctrl+C`, `Ctrl+V`, `Ctrl+Z`).
- One listener, on `window`, runs shortcuts. A key that something else already took with `preventDefault` is left alone. A held key runs its action once: its repeats run nothing. While a modal dialog is open nothing runs, so open dialogs with `showModal`. In both cases a `Ctrl` or `Alt` shortcut is still kept from the browser.

### The Chat section

`frontend/src/sections/Chat.tsx` holds the screen, and `frontend/src/api/chat.ts` the conversation's types and calls. Questions are read and answered by `useQuestions.ts` and `frontend/src/api/questions.ts`. The waiting ones are one set: `questionSet.ts` is its pure reducer (the place in the set, the unsent picks, what the box is for), `useQuestionBox.ts` connects it to the box and does the sending, and `QuestionPanel.tsx` shows it directly above the box. `QuestionRow.tsx` shows a resolved one in the conversation. `frontend/src/chat/` holds the failure wording and the clear dialog.

The conversation is read when Chat opens, and every 3 seconds while a stored message is `pending` and the window is visible. It is also read after a refused or failed retry, after a send refused with `reply_in_progress`, and after a successful send that follows a failed first load. Older pages load on scrolling to the top. Every read but the first is merged by message id. Messages of another conversation replace what's shown, along with the marker for the next older page. Pending questions are read again every 15 seconds while the window is visible, apart from the conversation's reads. Sending a message waits until the first read of both has finished or failed, because a late conversation read could overwrite or double a message just sent. Each send has a new `client_token`. Message text is only ever rendered as text, never as HTML or Markdown.

One text box serves both messages and answers. The message to MILES (`draft` in `Chat.tsx`) and each question's words (`words` in the set) are kept apart, and `viewOf` in `questionSet.ts` says which the box shows: a message, the current question's words, nothing (off, while a choice or the check is made above it), or words left over from a question that stopped waiting. A message being typed, also one started while the questions load, keeps the box until it is sent or emptied. Keep this rule in any change to the box, or an answer can reach the wrong question or Claude: nothing that arrives, resolves, is deleted, loads or fails may move text from one of these to another. Only the owner's Esc takes words to the message. A message that failed waits until the box is free for one. A click on a choice after Esc is one `choose` action, which also returns the box: never follow one update of the set with another worked out from the last render's set, which would overwrite it. A paused list never takes the focus from a click. A number held since it chose is ignored by the box.

In the box, Ctrl+Enter (with no other modifier) sends a message or takes words, and Enter is left to the browser, which starts a new line. It isn't a registry action, as it acts only in the box. So that a new line never comes from an Enter meant for something else, `useStrayEnter.ts` swallows a repeat of an Enter that didn't start as a plain press in the box, and a press within 500 ms of one outside the box with nothing done in the box since. A key handler added to the box keeps that check first. Text of only new lines and spaces counts as empty everywhere (`isBlank` in `questionSet.ts`).

The focus follows what the keys act on. `Chat.tsx` moves it when the view or the place changes, also after "Try again" and a clear, but never from those two buttons or from an open dialog. For 500 ms after either, Enter doesn't choose, and neither Enter nor Ctrl+Enter sends an answer, so a second press can't answer a question. `useFocusAfterDialog.ts` moves it when a dialog closes and leaves it on nothing, because a dialog can't give it back to a box that has since been switched off.

The conversation goes to its end when the last row changes. Anything that comes in higher up, and a change in the room the panel leaves, keep a view at the end there and leave one further up where it was (`atEnd` and `holdPlace` in `Chat.tsx`).

With one question, choosing sends it. Once the set has held two, nothing is sent before the confirm view, until nothing waits. The confirm view lists the questions it held when it was reached, and `send` posts exactly those answers, one at a time, oldest first, on the existing answer route. A choice is sent as its position number. The confirm view ignores a send for 500 ms each time it comes up, so a double press can't pass it unread. A failure stops there: what is stored shows as resolved and the rest stay listed. A question being sent is left to its own reply, not to the 15-second re-read. Unsent picks are only on screen, so leaving Chat loses them.

Chat shows every pending question (one at a time, in the panel), and resolved ones raised since the oldest loaded message, because the API gives no start time for a conversation. Loading an older page moves that time back, and the older resolved questions then come in by time. Clearing or replacing the conversation drops the resolved ones, also from a read already on its way. Otherwise a question that resolves on screen stays until Chat is left. After an answer that got no clear reply, the question is read again before the next one is sent.

The notices and the first spend figure come from `GET /api/chat/status`, also read once on opening, so a fixed document shows only after Chat is reopened. After that the spend line (`ChatSpend.tsx`) follows the budget each send or retry returns, with the time it was read; a status answer that arrives after one never replaces it. It shows only from 80% of the cap (any state but `normal`). A reply found by a re-read doesn't update it. Only an unusable key stops messages being sent; a waiting question can still be answered, so `send` stays usable while the box holds an answer. In every other state, including a failed status read and the hard stop, the server decides.

`.shell:has(.chat)` in `styles.css` holds the page at the window's height, so only `.chat-log` scrolls. `.chat-log` must stay `position: relative`: it contains each message's visually hidden text, which is absolutely positioned and would otherwise stretch the page. jsdom has no layout, so the test only reads the stylesheet; check changes in a browser with row S5 of [`TESTING_AND_EVALUATION.md`](TESTING_AND_EVALUATION.md#51-chat-devtest-only).

### API client

Every backend call goes through `apiFetch` in `frontend/src/api/client.ts`, with a path relative to `/api` (for example `"/health"`). Writes use `apiWrite` in the same file, which sets the method, JSON body and `Content-Type`, then calls `apiFetch`; every answer must be JSON, so not an empty `204`. A non-2xx status arrives as `ApiError`, which always has a `status`. It also has `code`, `detail` and, when sent, `errors` if the answer has the MILES error body from `src/miles/api/errors.py`; for any other body they're undefined. If any entry of `errors` is malformed, the whole list is dropped, so a partial list never looks complete, and only `loc`, `msg` and `type` are copied from each entry. Its `message` never holds server text. There is no timeout: if a backend sends a status and then stalls, the call stays pending until the connection ends. No answer at all arrives as the browser's own `fetch` error. Each response has one hand-written TypeScript type next to its function, as `Health` in `frontend/src/api/health.ts`, and it's kept in step with the backend by hand.

### Test isolation

An autouse fixture in `tests/conftest.py` clears `MILES_*`, `ANTHROPIC_*`, `CALDAV_*`, `PYTHON_CALDAV*`, `OAUTHLIB_*` and `GOOGLE_*` variables, points the database and the private folder into `tmp_path`, disables the `.env` lookup, points the UI folder at a missing folder and makes `import webview` fail. Fixtures: `settings`, `engine`, `app`, `client`, `migrations_copy`, `fixed_clock` (a tasks clock fixed at 2031-06-03), and `fake_claude`, `ai_app` and `ai_client` for an app with a fake Claude client. `app` and `client` never have a Claude client. The `miles serve` child process in `tests/test_cli.py` runs outside this fixture and would read the repo root's `.env`, so its environment sets a blank `MILES_ANTHROPIC_API_KEY`. Tests use synthetic data only; no fixture file with real data is ever committed. CI runs the backend tests in the `Pacific/Auckland` time zone, because under UTC a local-time mistake would go unnoticed, and a test fails if CI falls back to UTC. Frontend tests run in vitest with jsdom and globals off. Details: the "Tests never see real data" and "API tests" bullets in [Backend conventions](conventions/backend.md), and "Tests" in [Frontend conventions](conventions/frontend.md).

Tests that use the real Claude client pass it `anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(...))`, never an `httpx` transport (the SDK refuses it) and never no transport, so no test reaches the network. Other tests use `FakeClaudeClient`.

As a backstop, `tests/conftest.py` refuses any connection from the test process that isn't to this computer, for the whole run including collection. It raises `OutsideConnectionRefused`, which is deliberately not an `OSError`, so code that handles network errors can't hide it. It patches `socket.socket.connect` and `connect_ex`, `socket.getaddrinfo`, `gethostbyname` and `gethostbyname_ex` (looking up any name except `localhost` is refused too), `gethostbyaddr` (which also refuses every address that isn't loopback, because a reverse lookup leaves the computer) and, on Windows, asyncio's `IocpProactor.connect`, which doesn't use `socket.connect`. It doesn't cover child processes that tests start (they do inherit the cleared environment), an unconnected UDP `sendto`, a reverse lookup through `socket.getnameinfo`, a proxy on this computer, or compiled libraries that open their own sockets. This computer's own host name counts as outside, so `socket.getfqdn()` raises in a test. Fakes and mock transports therefore remain the rule. The `pytest-socket` package wasn't used: it is one more dependency, and it misses asyncio on Windows too.

### Service packages

A service package's import rule is an allow-list: besides `miles.config`, `miles.privatefiles` and `miles.db` it may import only itself and `miles.activity`, so not bare `miles`, `miles.__version__` or any other sibling service package. `miles.activity` is the one exception, so that every service can record history; `miles.calendar` and `miles.systems` record none, so their guards don't allow it. It goes one way: `miles.activity` imports no other service package, so there can be no cycle. An epic that needs one service to call another changes the rule on purpose. Each package gets its own copied guard file rather than a shared parametrised guard. The guard proves itself by writing a forbidden import into a temporary `miles/ai/_tmp.py` under pytest's temporary folder (the `root` argument of `imported_names` in `tests/conftest.py`), never under the real `src/`.

`miles.tasks` holds the task logic. So far that is the clock (`miles.tasks.clock`), `TasksRuntime` (one clock and one lock per app; a later task wires it into the app), `TaskError`, the dates of a repeat rule (`miles.tasks.recurrence`: pure arithmetic, always counted from the anchor), the order of rows (`miles.tasks.ordering`, the only code that writes `position` for tasks and lists) and the actions on lists and tasks (`miles.tasks.service`: takes a session, flushes and never commits). A parent is a task with subtasks, one level deep. The service alone sets its status: done exactly when all its subtasks are, with the latest of their completion times, unless it was already done. A task that loses its last subtask keeps the status it had. It may import `miles.activity`, like the other services that have something to record, though nothing in it does yet. Unlike them it may not import `miles.privatefiles`, because it reads no file from the private folder. "Today" is the local date from the clock, and only `clock.py` reads the time (`tests/test_tasks_time_guard.py` enforces it for the package and the task routes). The default clock calls `miles.db.base.utc_now`, so patching that in a test controls the clock too.

### Activity history

`miles.activity` is the service over the `activity_entry` table. `miles.activity.entries` holds the valid values (`KINDS`, `REASONS`, `LAPSE_CAUSES`) and the strict write, `add_entry(session, kind, ...)`. `miles.activity.recorder` holds `record(engine, kind, ...)`, the one call for other features. `miles.activity.lapses` holds `add_lapse`, which the lapse route calls and which writes through `add_entry`. `POST /api/activity/section-opens` calls `add_entry` directly. The focus timer's stop and fix routes (`miles.api.timer`) call `record`, once for each finished run (kind `work_run`: the item is the run, `duration_seconds` is its length less its pauses, with lapses not taken off, and `occurred_at` its start). `miles.activity.reasons` holds `set_reason`, the one change to a stored entry.

**How to record** from a feature. `tests/test_activity_contract.py` shows it with a synthetic route:

1. Do your action and **commit it**.
2. **Then** call `record(engine, kind, ...)`. A route gets the engine from `EngineDep`. If you call it while your write is sent but not committed, the entry is lost after a short wait and only the log line shows it. If you call it before the write is sent, the entry is stored even if your action then fails.
3. Add your kind to `KINDS`, and **add a test that asserts your entries were stored**. An unlisted kind is dropped in production without an error.
4. Link the item as `item=(type, id)`. Pass `gear`, `duration_seconds` (whole seconds) and `subsystem_uid` (the sub-system's `uid`) when you know them.
5. Put free text **only in `note`**. Never put it in the kind, item, gear or sub-system.
6. If the UI should offer the reason prompt, return the entry id in your route's answer. `POST /api/activity/{id}/reason` stores its answer; the section then calls `askReason(id)`, which shows the reason prompt and sends the answer there (see **Reason prompt** in the [frontend conventions](conventions/frontend.md)). `None` means nothing was stored, so there is nothing to prompt for. Otherwise you needn't check the result.

**When to record:**

- One entry for each thing the owner did or decided, not one for each internal step.
- Offer the reason prompt only after a skip or an override.
- **Never open the lapse log for the owner.** Only the owner starts it.

The database checks little, so these rules are the service's:

- **Other features call `record`, after their own commit.** It writes one entry through `add_entry` on its own connection, commits, and returns the id, or `None` when nothing was stored. It never raises an `Exception`. Called while the caller's own write is still open, it loses the entry and leaves that write alone. It takes no `day`.
- **A lock delays `record` only briefly.** SQLite may wait 250 ms (`LOCK_WAIT_MS`) over the whole call, so the real delay is about 0.35 s, or up to about 0.8 s under an exclusive lock. The connection gets its normal wait back, with no open transaction, before it returns to the pool. Waiting for a free connection when the pool is used up isn't bounded.
- **Write only through `record` or `add_entry`, and only add, with one exception.** `add_entry` is for this feature's own routes, where a failure must reach the client. The exception is `set_reason(session, entry_id, reason=..., note=...)`, which sets `reason` and `note` together, once, on an entry that has neither. `tests/test_activity_append_only.py` checks that the package's source holds no other update and no delete. The database itself doesn't stop either, or check text length.
- **The caller of `set_reason` commits, or rolls back when it's refused.** It is one conditional `UPDATE`, so of two racing answers exactly one is stored. An update that matches nothing still holds SQLite's write lock, so roll back after `EntryNotFound` or `AlreadyAnswered`.
- **Answering over HTTP.** `POST /api/activity/{id}/reason` takes `{reason?, note?}`, with at least one, and answers 200 with the entry. An unknown id is 404. An entry that already has a reason or a note is 409 `already_answered`, even if the answer is the same. That includes every lapse, because its cause is its reason. A field the route doesn't know is a 422, so a misspelt `note` can't use up the only answer. It commits with the same `guarded_commit` helper (`miles.api.commit`) as the lapse route, so an answer that got a 500 because the commit failed isn't stored later and can be sent again.
- **The caller of `add_entry` commits.** `add_entry` checks every value, adds one row to the caller's session and returns it, with no `id` until a flush or commit. It never flushes or commits. A refused value raises `InvalidEntry` and leaves the session untouched.
- **`day` is derived** from `occurred_at` (default now) in the computer's time zone. Only a lapse whose time isn't known passes `day` itself, and its `occurred_at` stays null. A datetime passed as `day` is refused, not converted. `add_entry` doesn't refuse future days and times; `add_lapse` does.
- **Values are refused, never converted.** An item is a type (`a-z` and `_`) and an id, together. Item types, item ids, `gear` and `subsystem_uid` are non-blank and at most 200 characters. A note is trimmed, empty becomes null, and it's at most 500 characters. A duration is exactly an `int`, 0 or more. Text with a NUL or a lone surrogate is refused. A lapse needs a reason from `LAPSE_CAUSES`; any other kind takes none or one from `REASONS`.
- **A new kind** goes in `KINDS` in the PR that uses it, with a test that its entries are stored. It needs no migration.
- **Privacy.** The package logs only one fixed line, when `record` stores nothing, and it names just the exception's class. No value, SQL or traceback is logged, and an `InvalidEntry` message is fixed text with no value in it and no chained exception. Never log a database exception from this table: its `params` can hold the note.
- **Local days.** `miles.activity.localday` is private to the package. A time that daylight saving repeats means its first occurrence; a skipped one uses the offset from before the change. A day with no time gives no instant, never an invented one.
- **Logging a lapse.** `POST /api/activity/lapses` takes `{cause, note?, day?, time?, minutes?}` and answers 201 with the entry; `cause` alone is enough. An unknown field is a 422, so a misspelt `day` can't log a lapse for now. `add_lapse(session, cause, *, note, day, time, minutes, zone)` sets the day and time, where null means absent: neither given, or only today's date, means now; a `time` alone means that time today; an earlier day with a `time` means that time on that day; an earlier day alone is stored with a null `occurred_at`. `minutes` (a whole number from 1 to 240) is stored as `duration_seconds`, and `occurred_at` is then the lapse's start: the given time, or that many minutes before now. A day after today, an instant after now, or a lapse that would end after now is refused. A time that daylight saving skips is moved forward before that comparison. The clock is read once per call. An `InvalidEntry` becomes a 422 with an empty `loc` and the type `invalid_entry`; a database error is a plain 500. If the commit fails, the shared `guarded_commit` helper (`miles.api.commit`) rolls back on the driver's connection, or drops the connection, and raises the error again, so the pool's next user can't store that lapse. Days are the computer's local ones: tests set another zone through `app.dependency_overrides[local_zone]`, from `miles.api.activity`.
- **Reading.** Use `read_entries(engine, ...)` in `miles.activity.reads`, or `GET /api/activity` (query: `kind`, repeatable; `from`; `to`; `before`). Both give up to 50 entries, highest id first, and the id to pass as `before` for the next page, or null. That is the order entries were stored in, not the order things happened: a back-dated lapse comes first. Days are inclusive and compare with `day` only, never with when the entry was logged. The access log prints URLs, so they carry only kinds, days and ids, never a reason or a note. Every route that answers with an entry builds it with `entry_response` in `miles.api.activity`, including the lapse route and the reason route.
- **Section opens.** `POST /api/activity/section-opens` takes `{section}`, stores one `section_opened` entry for now with the item `section` / the id, and answers 201 with `{id}`. The id is 1 to 40 characters, each `a-z`, `0-9` or `-`. The backend checks only that form, because the list of sections lives in the frontend's registry, so an unknown id is stored. Every call stores an entry; nothing is de-duplicated here. The shell is the one caller: `useRecordSectionOpens` in `frontend/src/activity/sectionOpens.ts` posts once whenever the section shown differs from the last one it recorded. So the first section shown after a start or reload counts (usually Home), a move between a section's sub-pages doesn't, and nor does the not-found page. The call gives up after 5 seconds and drops any failure without a sign.

**Why it is built this way** (ML-30, epic #68). Respect these reasons before changing the design:

- **Recording comes after the caller's commit, on the recorder's own connection.** The action matters more than its history: a gap is better than a failed action or an entry for something that was rolled back. So an entry is lost if the process stops between the two, or if the window closes while the shell's section-open call is in flight. Rejected: recording inside the caller's transaction or a savepoint (a failed flush can spoil that transaction, and savepoints weren't safe in every order with the current driver settings), a background queue (still loses entries on exit), and WAL mode or a global busy timeout (changes locking for all of MILES).
- **Valid kinds, reasons and causes are lists in code; the database checks only their form.** A list in the database would need a migration for every kind a later epic adds.
- **`day` is stored beside the instant.** Range reads then need no time-zone maths, a back-dated lapse lands on the day meant, and daylight saving can't move old entries between days.
- **Links have no foreign keys, and ids are text.** Items live in several tables, some ids aren't integers, and history must outlive a deleted item. A sub-system reference isn't checked against the `system` table either, and nothing looks up the gear: the caller passes it.
- **No payload or details column.** Free-form data would invite personal text with no shape. A feature that needs more keeps its own table and links an entry to it.
- **The reason is set on the entry's own row**, so counting skips by reason stays one plain filter.
- **The service is `miles.activity`, not part of `miles.db` or `miles.api`**: it has rules and time logic, and code with no request must be able to record.

The rules engine's audit log (#7) is separate, and this history doesn't replace it. These entries can't be rebuilt if the database is lost, and there is no full backup yet (#40).

### AI costs

`miles.ai.pricing` prices Claude calls for the two models MILES uses, `claude-haiku-5-5` and `claude-sonnet-5-5`. `cost` prices a finished call from its five token counts (uncached input, 5-minute and 1-hour cache writes, cache reads, output); `worst_case_cost` estimates a call's cost before it's sent, assuming the full output limit; it isn't a true upper bound (see [Hazards](#hazards)). Both return whole US and NZ micro-dollars, always rounded up.

- Prices are `Decimal` values built from strings; no float appears in the module (a test checks). USD per million tokens equals micro-dollars per token, so a cost is a plain sum. Sums run in a private 80-digit decimal context, so the caller's decimal settings don't change the result.
- Haiku charges its long-prompt prices when the prompt (uncached input plus both cache writes plus cache reads) is strictly over 100,000 tokens, and they then apply to the whole request, output included. Sonnet has no long-prompt tier.
- Cache writes cost 1.25x (5 minutes) and 2x (1 hour) the input price; cache reads 0.1x on Haiku and 0.05x on Sonnet.
- NZD is the exact USD figure times the rate, rounded up once. Rounding USD first would overcharge tiny calls.
- The rate must be a finite `Decimal` above zero; floats, ints and strings are refused, and so are negative or non-int token counts. An unknown model raises `UnknownModel`; it is never priced as free.
- The worst case counts one input token per three characters sent, as uncached input, plus the full output limit, and applies Haiku's tier rule.
- `_price` uses `except KeyError, TypeError:` without brackets (PEP 758, Python 3.14+). It is valid on 3.15 and catches both.

### Budget

`miles.ai.budget` decides whether a Claude call may go ahead and how big it may be. `budget_status(settings, engine)` returns the month, spend and cap in NZ dollars, percent used, state and hard-stop flag. `decide(state, origin=..., essential=..., quality=...)` returns go, downgrade (use Haiku) or refuse (`hard_stop` or `paused`), and `limits_for(state)` returns the size limits. It only reads and advises: the caller must ask before each call, obey the answer, and hold a lock from that read until the call is logged, so that two calls can't both pass on the same reading.

- **States.** `normal` is under 80% of `ai_monthly_cap_nzd`, `warning` is 80% to under 100%, and from 100% it is `degraded`, or `stopped` when `ai_hard_stop` is on. `degraded` refuses scheduled non-essential requests as `paused` and downgrades `high` ones. `stopped` refuses everything. With the hard stop off, owner and essential requests keep spending past the cap. It is off by default, and the exchange rate defaults to NZ$1.90 per US$1; the owner settled both on 2026-12-19.
- **Limits.** `NORMAL_LIMITS` and `DEGRADED_LIMITS` are starting values, defined only here.
- **Spend** sums `cost_nzd_micros` over every `ai_call` row created in the local calendar month, whatever its outcome, so worst-case rows count. A fractional sum is rounded up.
- **Month.** It runs from local midnight on the 1st to the next one, in the computer's time zone, read on each call. On Windows, Python applies today's daylight-saving rules to past dates too. Tests pass `zone` and patch `miles.db.base.utc_now`.
- **Exact thresholds.** Whole-number arithmetic only. `percent_used` is rounded down and can pass 100.
- **Overshoot.** Cost is known only after a call, so the call that crosses the cap runs at full size.
- **Bad input.** `decide` raises `ValueError` for an unknown value or an owner request marked non-essential.

### Claude client

`miles.ai.client` is the only code that talks to Claude and the only importer of `anthropic` (`tests/test_ai_imports.py` enforces both, and that nothing under `src/` imports `httpx` or `httpx2`). Callers pass a model name, a system prompt, a list of `Turn`s (role and text) and `max_tokens` to `send`, and get a `Reply`: the text of the `text` blocks joined in order (thinking blocks dropped; none gives `""`), the API's stop reason string, and a `Usage` with the five counts `miles.ai.pricing.cost` takes. No SDK object crosses the boundary. The `ClaudeClient` protocol is what later code depends on; `AnthropicClaudeClient` is the real one.

- **Built from an explicit key and a fixed address.** The key is a `SecretStr` passed in; the address is `https://api.anthropic.com`. The client sets `X-Api-Key` itself and removes `Authorization` and `anthropic-beta`, so `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN`, `ANTHROPIC_BASE_URL`, stored sign-ins and profiles, the federation variables and `ANTHROPIC_CUSTOM_HEADERS` can't change the credential or the address. Other headers named in `ANTHROPIC_CUSTOM_HEADERS`, and proxy and certificate variables, are still honoured. OpenTelemetry tracing and propagation are off. Surrounding whitespace is stripped from the key; an empty key or one with inner whitespace, control or non-ASCII characters raises `InvalidApiKey`, which never shows it.
- **One request per call.** No retries, a 60-second timeout. Server-side refusal fallbacks are not used, because they rerun the request on another model. The wrapper doesn't check the model against the price table (that is the service's job, T7) and has no `close()`, because the process ends right after the app stops. `tests/conftest.py` clears `MILES_*` and `ANTHROPIC_*` but no `CLAUDE_*` variable: the SDK documents none, and the client is built from an explicit key and address anyway.
- **What is sent.** Exactly `model`, `max_tokens`, `messages`, `system` (left out when empty) and `output_config: {"effort": "low"}`. Never `thinking`, sampling parameters, tools, streaming, metadata, fallbacks, `cache_control` or a beta header. A conversation must start and end with a user turn and use only `user` and `assistant`; anything else, or a non-positive `max_tokens`, raises `ValueError` before sending.
- **One typed failure.** Anything raised inside the SDK call becomes `AIUnavailable` with only `category` (`auth` for 401 and 403; `rate_limited` for 429; `unreachable` for connection errors, timeouts, 408, 5xx, unreadable replies and unexpected errors; `rejected` for every other 4xx), `error_class` (the SDK class name) and `may_be_billed` (false only for `auth`, `rate_limited` and `rejected`). It is raised after the `except` block, not `from None`, so the SDK error, which holds the request headers and so the key, isn't kept on `__context__`. Never catch or log an SDK exception outside the wrapper. A traceback still shows the `send` frame, so a tool that prints local variables would show the failing call's messages; nothing in MILES does that.
- **Cache writes** the API reports without a 5-minute/1-hour breakdown are counted as 1-hour writes, so spend is never undercounted.
- **SDK logging stays off.** The `anthropic`, `httpx2` and `httpcore2` loggers are held at `WARNING` on import and on every build, so `ANTHROPIC_LOG=debug` or `info` logs nothing. `httpcore2` was never observed on a real connection, because no test may open one. The wrapper logs nothing itself.
- **The fake.** Tests use `FakeClaudeClient` from `tests/fake_claude.py`: it records requests, returns or raises queued items in order, returns a default "ok" reply when the queue is empty, and applies the real argument checks (`check_request`).

### AI service

`miles.ai.service` is the only way MILES makes a Claude call. `AIService(settings, engine, client).call(request)` takes an `AIRequest` and returns an `AIResult`, or raises `NoApiKey` (no client), `BudgetRefused`, `AIUnavailable` or `UnknownModel`. The app builds one at start and keeps it at `app.state.ai_service`; routes take it with `AIServiceDep`. Chat calls it through [`send_message`](#conversation-service), which the chat routes call. `has_client` says whether there is a client. `standard` quality is Haiku and `high` is Sonnet (`MODELS`).

- **Which client.** `build_ai_service(settings, engine, client=None)` uses the client it's given, and otherwise builds the real one from `anthropic_api_key`. With an unset, blank or malformed key there is no client, `has_client` is false and `call` raises `NoApiKey`; MILES still starts. `key_unusable` is true only for a malformed key, which `GET /api/chat/status` reports as `bad_key` instead of `no_key`. Any other error while building the client stops the start with `ClientBuildFailed`, which holds only the error's class name, so a real fault doesn't look like a missing key. Only tests pass a client, through `create_app(settings, claude_client=...)`; there is no fake mode or setting.
- **One call at a time.** One lock for the whole process, shared by every `AIService`, is held from the budget read until the row's final update is committed. Callers wait for it with no timeout.
- **Logged before it's sent.** The `ai_call` row is committed as `started` with its worst-case cost first, then updated with the real tokens and cost. No session or transaction is open while Claude answers. If the budget read or the insert fails, nothing is sent.
- **Unknown bills keep the estimate.** A failure that may have been billed, or any unexpected error, keeps the worst-case estimate with `cost_is_estimate` true. The estimate is not a true upper bound (one input token per three characters), so a call that timed out or was cut off can stay slightly under-counted: by about 5 US cents on Sonnet and 0.3 on Haiku at today's size limits, or more for a caller that sends longer prompts. A failure that proves nothing was billed costs 0. If the final update fails, the reply is lost, the database error is raised and the row stays `started`.
- **Nothing logged when nothing is sent.** A missing key, a bad request (`ValueError`), a budget refusal and an unpriced model leave no row. The `refused` outcome means that Claude declined to answer.
- **Output is limited, input isn't.** `max_output_tokens` is lowered to the budget state's limit. The caller applies the input limits by passing them to `parts_to_send` or `select_parts`, `document_sections` and `build_prompt`.
- **Privacy.** The module logs nothing, and no row, failure or `repr` holds prompt or reply text.
- **No SQL on `nzd_per_usd`.** It's stored as text, so the service only inserts it. That is why the final update is an `UPDATE` by id and never loads the row.
- **Startup sweep.** `sweep_started_calls(engine)` turns rows left `started` by a crash into `unknown` and keeps their cost. The app calls it at start, after the migrations and before it answers any request.

### System document

`miles.ai.documents.load_system_document(settings)` reads the owner's system document, `systems/active-system.md` under `private_dir`, and nothing else: it opens no other file and lists no folder (the [other files](#other-files) are read separately). It reads the file on every call, so an edit applies to the next message without a restart. [Part selection](#part-selection) decides which of its parts are sent, and the prompt builder ([Prompt assembly](#prompt-assembly)) takes the chosen ones.

- **States.** It never raises for a problem with the file or folder. The result's `state` is `loaded`, `missing` (also when `systems` is a file), `empty`, `unreadable` (also when the document is a folder), `too_large` (over 1,048,576 bytes; exactly that size loads) or `unsafe_location`. No lock is taken, so a load during a save returns whatever the system gave.
- **Safety first.** Before opening anything it runs `check_private_dir` on the resolved private folder and on the resolved document path, so a link that leads elsewhere in the repo is caught. A check that can't be made counts as unsafe.
- **Decoding.** UTF-8 with a leading BOM dropped and bad bytes replaced. CRLF and CR become LF. `split_document` splits on line feeds only, never `str.splitlines()` (a test checks).
- **Splitting.** Each ATX heading (`#` to `######`) outside a fenced code block starts a part. A fence can also open on a list item's first line (`- ` then the fence); its closing fence may then be indented up to the item's text plus three spaces. Indents are measured in columns, with a tab stop every four. An unclosed fence of either kind runs to the end of the document, so no later heading splits. A part has a heading path such as `("Work", "Gears")` and only the text directly under its heading; every heading gives a part, even with no text, so the parts give the whole outline. Text before the first heading is a part headed `Active system`. Underlined (setext) headings don't split, because `---` is also a rule or front matter and a wrong split is worse than a larger part. A bare `#`, `#hashtag` and a line indented four spaces are ordinary text. `split_document` is public, so later tasks can test with invented text.
- **Labels.** `DocumentPart.heading` joins the path with ` > `, which is ambiguous if a heading contains ` > `; `heading_path` keeps the items apart.
- **No paths.** No state, part or `repr` holds a path or an exception message, so results are safe to show in the UI or send to Claude. Never store the text `check_private_dir` returns: it names the folder.
- **Tests** patch `documents.find_repo_root`, because the loader imports it by name. Calling it through `miles.config` instead would quietly bypass those patches.

### Editable documents

`miles.ai.editable` is the lossless side of the system documents, for code that writes them back. The loaders above and below drop the BOM, line endings and heading lines, so never write back what they return. It is pure (bytes in, values or bytes out). `miles.ai.drafted_edit`, which parses and checks Claude's drafted edit, and `miles.ai.approval`, which writes an approved one, use it. `miles.ai.editable_files` finds the documents that may be changed and loads each into this model; `miles.ai.approval` reads through it. Nothing calls `miles.ai.drafted_edit` yet (system changes, #146).

- **Model.** `read_document(data)` keeps the bytes, their SHA-256, the BOM flag and every line with its own ending. Invalid UTF-8 gives `editable=False`, never replacement characters. `sections` gives each section's heading path, title and line numbers, heading line included, using `find_sections` from `miles.ai.documents`, the one place that knows what a heading and a code fence are.
- **Edit.** `replace_lines` changes one line range and raises `EditError` rather than write anything else. Its docstring has the rules for line endings and the final newline. Callers must handle that error even for a valid range: removing the lines between one that ends in a lone CR and a blank LF line would merge the two, so it is refused.
- **Undo restores a saved copy of the bytes**, never a reverse `replace_lines`. New lines take the ending of the line before them, so in a file with mixed endings a reverse edit may not give the original bytes back.
- **Stored text.** `lines_to_text` and `text_to_lines` are the one conversion between a run of lines and the text to store and show.
- **No text** appears in a `repr` or an exception.
- **Which documents** (`load_editable_documents`, fresh every time): `active-system.md`, then the other `.md` and `.txt` files directly in `systems/`, then those in `systems/designed/`. No other subfolder and no name starting with `.`. This includes documents about paid work.
- **Stricter than chat, because it leads to a write.** Left out without a word: links and junctions (`systems/` and `designed/` themselves too), files that aren't regular, are over 1 MiB, aren't valid UTF-8 or hold a NUL byte (possibly UTF-16, which a write would corrupt), and names that aren't valid text. So chat can read a linked `active-system.md` that can't be changed. Blank files are listed. `check_private_dir` runs on the private folder, both folders and each file; an unsafe or failed check on the private folder gives no documents, and its reason is dropped because it names a folder.
- **Key.** The path relative to `systems/`, with forward slashes. It is private: never log it, put it in an error or send it to Claude. `load_editable_document(settings, key)` only compares it with the listed keys. Never build a path from a key; use the document's `path`, which passed every check.
- **Title.** "Active system" for the active document, otherwise `system_title` in `miles.ai.files`, the one title rule, shared with chat. Two documents can have the same title.

### Approving a change

`miles.ai.approval` writes an approved draft to its document. The steps and the rule for any code that overwrites a private document are in [`conventions/backend.md`](conventions/backend.md) ("Overwriting private documents").

- **Refusals.** `document_changed`: the document was edited, removed or is no longer editable. `document_busy`: the copy or the write failed, or the `system-history` folder is a link or unsafe. `validation_failed`: the new text changes nothing, holds a NUL, can't be written as given or makes the document larger than 1 MiB. Each leaves the document as it was and the change a `draft`.
- **The owner's edit.** Text is compared and stored in the store's line form, so a different line ending isn't an edit. `owner_edited` stays true once set, even after a failed approval, because the first draft is no longer stored.
- **After a failure** `after_sha256` and `copy_name` are cleared, but a copy already made stays on disk.
- **Recovery** compares the document's hash with the two stored ones: the new one gives `applied` with its activity entry, the old one `draft`, and anything else, a document that can't be read included, `needs_check`. That is final and sets `decided_at`. A recovery that fails logs the error's class name and is tried again at the next read.
- **The activity entry can be missing** after a crash between the last commit and the entry. The `system_change` table is the reliable record.
- **A very small window remains.** A save by another program between the second hash check and the replace is overwritten, and the copy doesn't hold it.
- **One process only.** The lock doesn't cover a second MILES process, whose recovery could misread a write in progress.

### Drafted edits

`miles.ai.drafted_edit` decides whether Claude's reply to a request for a system change is a usable edit. `parse_drafted_edit(reply, sent)` is pure. It returns a checked `DraftedEdit`, or a `DraftFailure` whose value is the chat's failure code. The reply format is in the module's docstring.

- **It never guesses.** Anything outside the format makes the whole reply unusable. The lines to replace must be in the named section exactly once, compared exactly apart from line endings. Don't loosen this by normalising spaces, quotes or list markers: a near match could change the wrong rule.
- **The draft is the smallest range that differs,** as line numbers of the raw file that `replace_lines` takes directly. Those numbers hold only for bytes whose hash is `base_sha256`, so check that before applying. An edit `replace_lines` would refuse is unusable.
- **Lines that look like the format.** A section with a line that starts like `SECTION:` or `CONFLICT:`, or is only `FIND:` or `REPLACE:`, indented or not, can't be edited by request, because the reply couldn't be split with certainty.
- **Blank lines count** inside both blocks, including one before the first `CONFLICT` and at the end of the reply.
- **What code can't catch.** Closing remarks or a stray code fence after `REPLACE:` read as replacement text. Only the owner's review of the draft catches them.
- **The caller checks the outcome first.** A reply that was cut off can still parse, so a `truncated` or `refused` one must never get here.

### Part selection

`miles.ai.selection.parts_to_send(message, previous_message, parts, limit)` returns every part that has text, in document order, when together they fit `limit` (40,000 characters). Otherwise `select_parts`, with the same arguments, chooses the parts the question needs. Past the monthly cap (`Limits.whole_document` is false) the [conversation service](#conversation-service) calls `select_parts` directly with the smaller limit, even for a document that would fit. Both are pure and deterministic: no file, database, settings, Claude call or logging. `select_parts` is the one piece to replace if word matching does badly on the real document. The rest of this section describes it; the limit and heading-only rules apply to both.

- **Words.** Both messages count equally, so just after a change of subject, parts about the old one can still be chosen. Case, common words (`COMMON_WORDS`), single letters and a plural `s` are ignored, so "gear" matches "Gears". Other plurals don't match ("boxes" and "box"); a word library was rejected as a new dependency. Text is normalised first (NFKC), so composed and decomposed accents match, but accents are kept. Contractions such as "don't" and "we'll" are ignored whole, "gear's" counts as "gear", and other words with an apostrophe ("o'clock") are kept whole.
- **Score.** Each distinct shared word adds `HEADING_WEIGHT` (3) if it is in the heading path and `BODY_WEIGHT` (1) if it is in the text. Both weights are starting values. Tests pin the 3 to 1 ratio and repeat the whole common-word list, so changing either means changing its test too.
- **Choice.** Parts that score above zero are taken highest first, ties in document order. Parts that score zero are left out. They are left out even when there is room. If nothing scores, parts are taken in document order instead, so the order of the document matters for vague questions.
- **Limit.** A part costs the characters of its joined heading plus its text, plus `PART_OVERHEAD_CHARS` (150) for the tags and label it's sent with, and the total never exceeds `limit`. A part that doesn't fit is skipped whole and later ones are still tried, so one very long section can be missing from an answer that needed it; short sections under their own headings avoid this. The outline isn't counted; it has its own limit.
- **Heading-only parts** are never chosen, because the outline lists the headings.

### Other files

For each message the [conversation service](#conversation-service) also searches the owner's other files and sends the best matches on top of the system document. There is no extra Claude call.

- **What is read** (`miles.ai.files.load_owner_files`, fresh every time): the `.md` and `.txt` files directly in `systems/` except `active-system.md`, the `.txt` files directly in `notes/` and `reminders/`, `onenote/lists.md`, `goals.txt` and `orbit/tickets.md`. Nothing else, and no subfolder.
- **Safety.** A link or junction anywhere inside the private folder is skipped, so no name can lead outside those places; a private folder that is itself a link works. Every resolved path also passes `check_private_dir`. Files that are not regular files, are over 1 MiB, are blank, are damaged (hold a NUL byte) or can't be read are skipped. The bare names of those that are over 1 MiB, damaged or can't be read are stored in the reply's `skipped_files` and shown under it; they are never sent to Claude. Nothing is logged.
- **Documents.** The reminders of one list become one document, in export order, so that "what comes after X?" can be answered. A note's title comes from its header, and the header lines aren't sent. The importers aren't used, because `miles.ai` may not import `miles.extract`, so a change to an export's layout needs a change in both.
- **Matching** (`miles.ai.search.find_matches`, pure and deterministic) compares words as [part selection](#part-selection) does, ignoring accents. Asking words such as `show`, `thing` and `item` are dropped only as written, so `shows` still finds "TV shows". Words of five letters or more also match one edit apart, numbers must be equal, and a whole title or list item also matches with its spaces and punctuation removed. Only the current message is searched, so a follow-up that names nothing finds nothing. Meaning isn't matched. There is no minimum score: one shared word is enough to send a file, if nothing matches better.
- **Which files.** At most 5: those that score a third of the best, or hold three quarters as much of what was asked as the fullest file. The second rule, and a share of the room held for another system document, keep a title match from crowding out a system document that disagrees with a note or list.
- **Excerpts.** A file that fits its share is sent whole. Otherwise lines are sent in file order, with the heading above and `[...]` for gaps. When the title or a heading identifies the list, its start (the top of the file, or the matched heading) is always sent, and the best other lines share the room. In the OneNote lists, a heading that matches more than the file's title does replaces the top. With `next` in the question, the tickets always include the start of their `Next` part (a heading first, then a `Next` label, then a line starting with the word). Other ticket lines share the room only if the question points at one. `next` doesn't choose other lines once a start is known.
- **Limit.** `Limits.file_chars` is 12,000 characters, or 3,000 past the cap, counting each section's label, text and `PART_OVERHEAD_CHARS`.
- **Labels and sources.** Sections are of kind `other_system_document`, `owner_file`, `owner_list` or `work_tickets`. Notes, reminders and OneNote lists (`owner_list`) were imported once and MILES is now their source of truth, so their label is the title alone and the system prompt says not to mention their age. The tickets are still a copy of Orbit, so their label says how old it is, from the first date in its first 10 lines, and the prompt says to pass that on. The prompt says which wins: the active system document, then other system documents, then the rest. Titles, never paths, are added to the reply's `context_headings`.

### Prompt assembly

`miles.ai.context` builds what Claude is sent. `build_prompt` takes plain inputs (the owner's message, the local time, the document's state, data sections, earlier turns and the history limits) and returns the system prompt, the messages and the marker. It reads no settings, file, clock or database, and never calls Claude. The [conversation service](#conversation-service) calls it.

- **Outside text is data, never instructions.** Any text that MILES didn't write and the owner didn't type goes in as a `DataSection` (`kind`, `label`, `text`), never in the system prompt or as a bare turn. This includes the owner's own system document: a line in it written as an order to MILES is reported, not followed. A new source, such as calendar events (#73) or tickets (#38), adds its own `kind` (`[a-z][a-z0-9_]*`) and passes its sections to `build_prompt`.
- **Markers.** Each request draws a random 32-character marker, and every section's opening and closing tag holds it. A marker that appears in any input is redrawn, so a section's text can't close it. That is why the text is never escaped or changed.
- **Labels** are cleaned to one line of at most 200 characters, with `"` turned into `'`. They must never hold a file name or path. `document_sections` keeps to that; for other sections it is the caller's duty and isn't checked, because a heading may contain `/`.
- **The system prompt is written only in code.** It changes between requests only by the marker, one fixed sentence for each document state other than `loaded`, and a fixed note with two counts when the outline was cut.
- **Short answers come from the prompt's wording only.** One paragraph tells MILES to answer, then stop. Its last sentence says brevity never drops what the prompt says to tell the owner, such as instructions found in a section or a missing document. Keep that sentence when you change the length rules. A length setting and a lower output limit were ruled out (issue #328), because they would cut replies without saying why. The cost of brevity is that a caveat which could change the answer may be left out; the rules on not guessing and on what MILES can't see are what limit that.
- **Layout.** Kept earlier turns, then one owner turn: the outline, the chosen parts, the matches from the other files, any extra sections, the date and time, and the owner's message unchanged.
- **Outline.** One line per heading, indented two spaces per level and cleaned as a label is. It holds at most `outline_chars` characters: whole levels are dropped, deepest first, and if the top level alone doesn't fit, its headings are taken in order until one doesn't. `document_sections` returns how many were left out, so the system prompt can tell MILES that the outline is incomplete.
- **History.** The newest turns that fit both the count and the character limit, never cut and with no gaps, so one very long message can hide everything before it. Empty turns are left out, and a leading MILES turn is dropped because a conversation must start with an owner turn. The caller leaves out failed and pending messages.
- **Limits of this.** The tests prove how text is marked, not that Claude obeys. Earlier turns and text the owner pastes into a message aren't marked as data.

### Conversation service

`miles.ai.conversation.send_message(settings, engine, ai, text, client_token=...)` is the one operation every input uses: it stores what the owner said, makes at most one Claude call and stores the reply or a failure code. `retry_message` answers a failed message again from its stored text. The chat routes call both; voice input (#73) will use them too.

- **Refused before anything is stored:** a bad extra section or token (`ValueError`), then `SendRefused` (`no_api_key`, `budget_hard_stop`), `InvalidMessage` (empty, or over 4,000 characters) and `SendRefused` with `reply_in_progress` while another message is being answered.
- **Stored before the call.** The owner's message is committed as `pending`, the call runs with no session open, then the reply and the `answered` status are committed together. A failed call is a `SendResult` with a `failure_code`, one of `FAILURE_CODES`. An unexpected error stores `internal_error` and is raised unchanged. If the conversation was deleted during the call, nothing is stored and `MessageNotFound` is raised; the call's cost stays.
- **Never two paid calls for one message.** A repeated `client_token` returns what is stored. A message is claimed under one process-wide lock, which is never held during a call. The claims under way are remembered, so the sweep skips them; each attempt releases only its own claim, because a retry can start before the failed attempt has finished. Every status change checks the status it expects. This holds within one process only. A send that a retry overtakes raises `SendRefused` (`reply_in_progress`) although its message is stored, so read the conversation again after that code.
- **Startup sweep.** `sweep_pending_messages(engine)` marks messages left `pending` by a crash as failed with `interrupted`. The app calls it at startup, before it serves requests.
- **Clearing** the chat (`clear_conversation`) adds a new, empty conversation, which becomes the current one because it has the highest id. The old one and its messages stay stored. Clearing an empty chat adds nothing. **Deleting** a conversation removes its messages for good; only the API does it, with no button. Both are refused with `SendRefused` (`reply_in_progress`) while a message in that conversation is `pending`, checked under the same lock. Deleting the newest conversation makes the one before it current again, so a cleared chat can come back on screen that way.
- **History** is whole exchanges from the same conversation, so failed and pending messages are never sent. When document parts have to be selected, the newest answered question also helps to choose them.
- **Extra sections** are outside text from the caller, such as calendar events: at most 20, with 8,000 characters of label and text in total, and never of a kind the service sends itself (`outline`, `system_document` or one of the [other files](#other-files)' kinds).
- **Size of one request.** Every input has a limit. The largest requests the tests build are about 80,000 characters, and 33,000 past the cap.

### Ask service

`miles.ai.ask` is how a feature asks the owner something and reads the answer later, even after a restart. Callers are code inside MILES. `raise_question` stores a question, `read_question`, `pending_questions` and `questions_since` read them, and `answer_question` resolves one from the owner's typed text. Each takes only an `Engine`: the module never calls Claude and needs no key. The [question routes](#question-routes) read and answer through it. No feature raises a question yet.

- **Two kinds.** With choices (2 to 6 from the caller, each a value and a label) the owner names one, or picks "Other" and writes their own. Without, the answer is free text, trimmed for `answer_value` and kept as typed in `answer_text`.
- **Every choice question offers "Other"**, numbered after the caller's choices. MILES adds it: a caller can't pass it or switch it off, and it isn't stored in `question.choices`. Typing its number or "other" stores nothing and is refused with `other_needs_text`. The owner's words are then sent as `answer_question(..., other=True)`, where they are never read as a position. Words that equal a label or value, ignoring case, count as that choice.
- **Callers must cope with own words.** `answer_value` then holds the owner's trimmed text and is none of the values. `own_words(question)` returns it, or `None` when the outcome is a listed choice. A default is always one of the caller's values.
- **Matching is exact.** A choice is named by its number, label or value, ignoring case, Unicode form (NFKC) and outer spaces. `02` and `2.` match nothing.
- **Choices can't overlap.** `raise_question` refuses a question (`ambiguous_choices`) if a label or value of one choice equals one of another, or equals "Other", ignoring case. A label or value may equal another choice's number, so "2 / 4 / 6" is allowed: a typed number that is a position always means that position ("Other" included, so `4` picks "Other" there), and only other text is matched against values and labels. If a stored question overlaps anyway, text that matches two choices is refused.
- **A bare number is always the position in the list.** With "2 blocks / 4 blocks / 6 blocks", typing `2` stores "4 blocks". This is the owner's decision (2026-12-22): labels may contain numbers and a number isn't confirmed. (Chat's check before sending several answers is separate.) The UI makes the position clear by showing it in brackets, such as `[1] 2 blocks` (#107).
- **Timeouts need no scheduler.** A timeout comes with a default. Every read, list and answer first gives each overdue question its default, with `resolved_at` set to `expires_at`, so the outcome doesn't depend on when MILES looked.
- **The boundary.** A question can be answered until just before `expires_at`. From that instant on, the default applies.
- **One outcome.** The answer and the timeout are each one `UPDATE` guarded by `status = 'pending'` with opposite time tests, so only one can win, across threads and processes. The loser of an answer gets `already_resolved`.
- **If the clock moves back,** a stored outcome stays. Lists are ordered by id, so their order stays too, but `questions_since` can miss a question raised after the change. `pending_questions` can't.
- **Long lists.** `questions_since(engine, since, limit=n)` returns only the newest `n`, still oldest first. Without `limit` it returns all of them. `pending_questions` has no limit, because a question left out could never be answered.
- **A locked database.** Every operation writes first, so even a read needs SQLite's write lock and raises `OperationalError` after the 5-second wait. A failed outcome is rolled back on the driver's connection at once. Otherwise the pool's next user would store an answer that was reported as not stored.
- **Refusals.** `InvalidQuestion` and `InvalidAnswer` (free text and "Other" answers) have a `reason`; `AnswerRefused` has a `code`, `no_matching_choice`, `other_needs_text` or `already_resolved`; `QuestionNotFound` has the id. None holds any text. After `no_matching_choice`, `other_needs_text` or `InvalidAnswer` the question stays open.
- **Limits** are starting values: 2,000 characters for a prompt, 100 for a value or label and 4,000 for an answer.
- **Privacy.** The module logs nothing. A `Question`'s `repr` shows its text, so never log or format one. A database error hides the values in its text but carries them in `params`, so never log that.

#### Question routes

`miles.api.questions` puts the ask service behind HTTP. No route raises, cancels or deletes a question, none needs a key, and the module never imports the AI service or a client (a test enforces it).

- **Lists** take exactly one of `status=pending` and `since`, and answer `{questions, truncated}`, oldest first. `since` gives at most the newest 200, and `truncated` says whether older ones were left out. `since` needs a time zone. Send `Z`, or encode the `+` of an offset as `%2B`, because a plain `+` in a URL is a space.
- **A question** always has the same fields. `choices` are `{number, value, label}` and end with "Other" (value and label `Other`), and `matched_choice` is the one that became the outcome, so the owner can see a wrong match. It is null for the owner's own words. `answer_text` is what was typed.
- **An answer** is `{text}`, or `{text, other: true}` for the owner's own words after picking "Other".
- **Failures.** 404 `not_found`; 409 `already_resolved`; 409 `no_matching_choice`, whose body also has `choices`; 409 `other_needs_text`; 422 `validation_failed`; 503 `database_busy`; 500 `internal_error` for anything else. A new failure in the ask service needs an entry in `REFUSALS` or `INVALID_ANSWERS`, and a test fails without one.
- **After `database_busy`** on an answer, read the question before sending the answer again. Nothing is half stored, but if the lock came between the write and the read that follows it, the answer is already in. Sending it twice can't store it twice.
- **Privacy.** Text travels only in JSON bodies. URLs hold only ids, times and `pending`, because the access log prints them. No exception leaves a route, because the server would log its traceback; the route logs its own name and the exception's class.

### Why chat is built this way

Choices made when MILES chat was scoped (ML-16, epic #17). Respect these reasons before changing the design.

- **Contracts other features build on:** `AIService.call` for any Claude call, `send_message` for anything the owner says, `DataSection` for outside text, and `miles.ai.ask` for asking the owner something. A second input or caller uses these rather than a path of its own.
- **Advisory until the rules engine says otherwise.** Every reply from Claude is stored with `advisory: true` and shown with the label, because nothing can yet tell reliably whether an answer depended on the rules. Acting on data (#9) removes it area by area, as the rules engine (#7) covers each one. Rejected: asking the model whether its answer depended on rules, which would rest the label on its own judgement.
- **Chat always asks for `standard` quality (Haiku).** `high` is there for later callers. Claude is given no tools, so chat can't change anything.
- **One conversation on screen.** The tables and the API handle many, addressed by id; the UI shows only the current one (the highest id), so typed and later spoken messages land together. A list of past ones would need titles and sub-pages.
- **No streaming and no push channel.** A reply arrives whole, which keeps cost logging and storage simple, and Chat polls. Server-sent events would add a second transport and partial replies to store.
- **Questions are not sent to Claude.** They and their answers belong to the feature that asked, and are not part of the conversation history. No HTTP route raises or cancels one.
- **The ask service has no callbacks or timer.** A caller may be gone when the answer arrives, nothing in memory survives a restart, and the computer may be asleep at the timeout. Callers read the answer back by id. Answers are matched by code and never interpreted by Claude.
- **A fixed exchange rate and prices in code.** A live rate would be a new outside service and a call that can fail, for a figure that is an estimate anyway. Both US and NZ costs are stored on each row with the rate used, so a rate change doesn't rewrite history. The spend shown is an estimate; the Claude Console is the bill.
- **No scheduled AI runs exist yet.** Only the rule they must obey is built (`scheduled`, non-essential calls are refused at the cap). The first one (#18) should keep its calls short or revisit the one-call-at-a-time lock, which would make a chat message wait behind it.

## Commands

The first-time flow is in [Local setup](setup/local-setup.md).

| Command | What it does |
|---|---|
| `npm run setup` | `uv sync` (creates `.venv`), then `npm ci` in `frontend/` |
| `npm run build` | builds the UI into `frontend/dist`, which the backend serves |
| `uv run miles` | migrates the database, then opens the MILES window; closing it stops MILES |
| `uv run miles serve` | migrates the database, then runs the server only, until Ctrl+C |
| `npm run check` | lint, then test, then build: the same checks as CI |
| `npm run lint` | ruff check, ruff format check, TypeScript typecheck |
| `npm run test` | pytest, then vitest |
| `npm run format` | applies ruff formatting |
| `npm run dev:ui` | Vite dev server, proxying `/api` to `127.0.0.1:<MILES_DEV_API_PORT>` (never the real MILES on 8765) |
| `npm run alembic -- <args>` | the Alembic CLI, for example `current` or `revision --autogenerate -m "..."` |
| `npm run fake-claude -- <options>` | the real app with a fake Claude, on a new temporary database and an invented document, for checking Chat by hand |
| `npm run fake-calendar -- --port <n>` | the real app with two invented calendars in the current week, for checking Calendar by hand. Needs `MILES_DB_PATH` and `MILES_PRIVATE_DIR` set to places in the temporary folder |

`npm run fake-claude` runs `tests/fake_claude_server.py`; the product itself has no fake mode, and a test fails if anything under `src/` mentions the script. It passes every `Settings` field by hand so that no `MILES_*` variable can point it at real data or a real key. **When you add a setting, add it to `fake_settings` there too**, or the script will take it from the environment. Its options are in [`TESTING_AND_EVALUATION.md`](TESTING_AND_EVALUATION.md#51-chat-devtest-only).

`npm run fake-calendar` runs `tests/fake_calendar_server.py`, which reuses `fake_settings` and its temporary-folder checks and is kept out of `src/` in the same way. How to start it is in [`TESTING_AND_EVALUATION.md`](TESTING_AND_EVALUATION.md#local-verification-setup).

CI (`.github/workflows/ci.yml`) has two independent jobs, `backend` and `frontend`. Locally, `npm run …` is the interface; CI calls `uv` and the `frontend/` scripts directly.

The two `miles` commands and `npm run alembic -- upgrade` or `downgrade` act on the configured database.

## Design decisions

Choices made when the core platform was scoped (ML-01, epic #19), with the reasons later work should respect.

- **The window runs the server in the same process.** The server runs on a background thread and pywebview opens the local HTTP address, so the window behaves exactly like a browser tab and the later phone client. Rejected: the server as a child process (harder to stop cleanly on Windows, no gain for one user), and pywebview's built-in server or `file://` loading (the window would no longer be backed by the API).
- **One console script, `miles`, with modes.** A new command belongs as another mode of `miles` rather than a separate script. The one-off import still runs as `python -m miles.extract`; see [`TODO.md`](TODO.md) for adding it as a mode.
- **Local only.** The server binds to `127.0.0.1` and has no login, so it must not listen on other addresses until something adds auth. Requests whose `Host` isn't `127.0.0.1` or `localhost` are refused before any route runs (`src/miles/api/host_check.py`), so a website can't point its own name at this computer and use the API (DNS rebinding). The check stops websites, not other programs on the computer. The owner approved it as the API's only protection for now, with no login or token (2026-12-22, PR #126). `[::1]` and `localhost.` are refused too, because the server listens on IPv4 only, and UI addresses get the same JSON refusal as the API. There is no host setting; the always-on box (ML-15) adds one when it needs it. The one thing MILES sends on its own at runtime is the calendar pull (ML-07): while a calendar source is configured and MILES runs, it pulls that source when it is due (`miles.calendar.scheduler`). Apart from Claude, MILES's only outbound calls are the Google provider's: read-only `GET`s to the Calendar API and token refreshes, made only during a pull (automatic or asked for) with Google configured and a token file present. `miles.ai.client` can call Claude, and only `miles.ai.service` calls it (`miles.ai.context` imports just its `Turn` type). The app builds a live client at start when a key is set, which sends nothing, and only the [conversation service](#conversation-service) calls the service. Only the two chat `POST` routes lead there.
- **A fixed port.** If `MILES_PORT` is taken, MILES stops with a message instead of picking another port, because the browser tab and later clients need a stable address.
- **Integer ids.** Table ids are integers assigned by SQLite, not UUIDs: there is one user, one database and no sync. See the id-reuse item in [`TODO.md`](TODO.md).
- **Relative `/api` URLs.** The frontend never has a base URL, so one build works in the window, a browser tab, the Vite dev proxy and, later, on another host (ML-14, ML-15).
- **A root `package.json` as the task runner.** It holds scripts only. It exists so that local checks and CI run the same commands, and because the pipeline's execute agent may run `npm` but not `uv`. npm runs scripts through `cmd.exe` on Windows, so scripts may use `&&` but not POSIX-only syntax such as inline environment variables, `rm` or globs.
- **No frontend linter.** The TypeScript compiler is the only static check, so React mistakes such as wrong hook dependencies aren't caught.
- **CI runs on Linux only.** Windows-only failures (paths, WebView2, file locks) show up only on the owner's machine. A test that uses a database in a temporary folder must dispose its engine before the folder is removed, or Windows can't delete the file.
- **Python 3.15 is new.** Before adding a dependency, check that it installs on 3.15 on both Windows and Linux; compiled packages such as ctranslate2 (for faster-whisper) are the likely problems. If a stack dependency fails on 3.15, ask the owner rather than switch library or Python version.
- **Calendar packages (ML-07).** `google-auth-oauthlib` (Google sign-in), `google-auth` (authorised calls to Google Calendar), `caldav` (iCloud), `icalendar` (parsing events), `recurring-ical-events` (expanding repeats) and `tzdata` (named time zones on Windows). They are additions to the original stack; the owner approved them, their licences and the `urllib3-future` source build on 2026-12-19 (#156). `recurring-ical-events` and its dependency `x-wr-timezone` are LGPL-3.0-or-later. `caldav`, `calendaring-config` and `icalendar-searcher` are GPL or Apache-2.0, and are used under Apache-2.0. So far only `google-auth` (by the Google provider) and `icalendar` and `recurring-ical-events` (by `miles.calendar.icloud.parse`, #168) are imported. `caldav` also brings `urllib3-future`, whose wheel copies itself over `urllib3` every time Python starts, so Google's sign-in traffic would silently run on that fork. `[tool.uv]` in `pyproject.toml` builds it from source with `URLLIB3_NO_OVERRIDE` set, which keeps the two apart, and `tests/test_calendar_packages.py` checks it.
- **Backup encryption (ML-21).** `cryptography` (PyCA; Apache-2.0 or BSD-3-Clause), with scrypt and AES-256-GCM in MILES's own chunked container ([Backup file format](backup-format.md)). It is an addition to the original stack, approved by the owner (PR #381). It was already installed through `google-auth`, and is declared so that a calendar change can't remove it. Rejected: `pyrage` (the `age` file format), which has the advantage of a standard format and stand-alone tools, but would be a second new package and wasn't tried on Python 3.15. Fernet holds the whole content in memory. The scrypt cost is N = 2^17, r = 8, p = 1 (about 128 MiB of memory for each file opened or made), a common published minimum. Each file's header carries its own, so the default can be raised later without a new format version.

Not part of the core platform, to be added only by an epic that needs it: auth and HTTPS, an installer or single executable, auto-update, a tray icon, global hotkeys, a scheduler or background jobs other than the calendar's (`miles.calendar.scheduler`, one asyncio task that the app's lifespan starts while a source is configured, and the one pull thread of `miles.calendar.coordinator`; nothing runs while MILES is closed), logging beyond the server's output, database backup (ML-21, #40), generated TypeScript types, end-to-end browser tests, a Windows CI job, ESLint, Prettier, a Python type checker, coverage thresholds and pre-commit hooks.

### Focus timer (ML-38)

Choices made when the focus timer was scoped (#121), with the reasons later work should respect.

- **The flag is worked out on read, not set by a job**, because nothing runs while MILES is closed or the PC sleeps. A flagged run adds nothing to any total, its earlier stretches included, until it is fixed.
- **A fix keeps whole minutes after the start of the stretch that was left going, 0 by default.** Ending at the cap would add up to 4 unworked hours to the main measure, and a typed clock time would be ambiguous over midnight and daylight saving.
- **An off-task pause restarts the 15 minutes; a needs pause doesn't** (the owner, 2026-12-24). A pause keeps the kind it started with, and stopping while paused counts the pause up to that moment.
- **Totals split time at local midnight, but a run's activity entry is dated at its start and holds the whole run**, because an entry has one day. So totals never read a run from the activity history. They read only the lapses there.
- **Minutes lost on a lapse (#434).** Nothing derived is stored: the lapses are read each time, so one logged after a run has ended corrects it too. A lapse outside any run adds to off task only, and one inside a needs pause stays a need. A lapse restarts the 15 minutes from its end, but doesn't move the 3 h 30 min warning or the 4-hour flag, which watch for a timer left going. The run's own activity entry isn't changed by a lapse. `start`, `pause`, `resume` and the state read now need the activity history to be readable; `stop` and `fix` deliberately don't. A lapse inside a flagged run still counts as off task, while the run itself is left out until it is fixed.
- **The average leaves out today and days off.** Work on a day off still counts in the day and week totals. A day off is one row per day, so overlapping ranges and removing part of one need no extra logic.
- **The hours are a section, not a dialog**, because no registry shortcut runs while a dialog is open, so pause and stop would stop working. The shortcuts are `Alt` chords because a plain key does nothing while Chat's text box has focus.
- **The timer is a one-line readout, not the ring in [`design.md`](design.md)**, which shows time left and belongs to the Home mockup.
- Not built, on purpose: editing or deleting a finished run, a list of past runs or weeks, storing which checklist items were ticked, and settings for the 4 hours or the 15 minutes.

## Hazards

- **No directory may be named `state`, anywhere.** `.gitignore` ignores `state/` at any depth (it's there for the pipeline's `.claude/state/`), so files in such a folder silently never reach a commit. This applies to `src/`, `tests/` and `frontend/` alike.
- `.gitignore` also ignores `*.db`, `*.sqlite`, `*.sqlite3`, `*-journal`, `*-wal`, `*-shm` and `coverage/` anywhere.
- **A key in `.env` makes every caller of `AIService.call` spend real money.** The app builds the live client at start, so nothing else has to be switched on. With `MILES_AI_HARD_STOP` off, the default, the cap makes answers cheaper and shorter but stops no owner or essential call. The only hard limits are that setting and a spend limit set in the Claude Console.
- Migrations run at every start. The copy made before an upgrade is on the same disk and unencrypted, so it is not a full backup (#40). See [Migrations](#migrations).
- `<MILES_PRIVATE_DIR>/webview` is deleted when the window closes, so never keep anything there. See the "Desktop window" bullet in [Backend conventions](conventions/backend.md).
- **A calendar provider that never returns blocks every later pull.** One pull runs at a time, so until MILES restarts, `refresh` answers false and the status says a pull is running. Every network call in a provider needs a timeout.
- **Claude prices go stale.** They are written in `src/miles/ai/pricing.py`, and `PRICES_AS_OF` records the day they were checked (2026-12-17). Nothing checks them. If Anthropic raised its prices, MILES would undercount spend and could pass the monthly cap unnoticed until someone edits the table.
- **The worst-case estimate can be too low for unusual text.** One token per three characters is generous for English prose, but text that is mostly digits, symbols or non-Latin script can use more tokens. The estimate never gates the call it belongs to, and real usage replaces it when a reply arrives. If the reply is lost, the estimate stays, so the month's spend can be slightly too low.
- **Two MILES processes can pass the same budget check.** The AI lock covers one process, so two windows, or a script beside the app, on one database can both see room under the cap. The lock that stops a chat message being answered twice is per process too. One's startup sweep can also mark the other's call in progress `unknown`, until that call's final update corrects it.
- **The budget month follows the computer's clock and time zone.** A wrong clock, a zone change or a move to a machine in another zone shifts when the Claude budget resets, so calls near the 1st can count towards the wrong month.
- **Thinking effort `low` is unproved.** Every Claude call sends `output_config: {"effort": "low"}`, checked against the docs but not yet against the real API. If the API refuses it, every call fails as `rejected`.
- **Re-run the Claude client tests after any `anthropic` upgrade.** Which environment variables, stored sign-ins and headers the SDK consults is pinned by `tests/test_ai_client.py` and `tests/test_ai_client_secrets.py` against SDK 2.22.0. A new SDK version could add a source that changes the key or the address. The completeness test also fails if the SDK exports a new error class.
- **Deleting a conversation relies on foreign keys being on.** Its messages go through `ON DELETE CASCADE`, which SQLite applies only when the connection has turned foreign keys on, as MILES's own engine does. Deleting a `conversation` row with another tool that leaves them off keeps the private messages behind.
- **An overdue question can become answerable again.** A timeout is written only when something reads or answers a question. If the clock passes `expires_at` and is set back before that, the question is still open.
- **Never run `miles`, `miles serve` or Alembic's `upgrade` or `downgrade` in the main checkout just to try something** without first setting `MILES_DB_PATH` and `MILES_PRIVATE_DIR` to a temporary location.
