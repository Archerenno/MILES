# ML-50 Garmin runs (read-only pull): Tasks

Scope: plan/epics/issue-411-garmin-runs/scope.md

Waiting on the owner, outside the graph: T13 needs agreement to store `key_mark`; T16 needs an approved mockup; T17 needs the posted output of `miles garmin check` (T4) and the owner's one real pull. No other task waits for the owner before it can be built.

## T1: Garmin key settings, the key setup guide and the plan's record of the decision
- Depends on: none
- Risk: low
- Issue: #450

### Description
Lets the owner make the key and put it in `.env` straight away, so the field check (T4) can run as soon as it exists. Nothing reads the settings yet. Scope §2.4, §3.8 (settings table), §3.14.

Delivers:
- `garmin_api_key: SecretStr | None` and `garmin_key_expires: date | None` on `Settings`; blank means `None` for both.
- `.env.example`: `MILES_GARMIN_API_KEY` and `MILES_GARMIN_KEY_EXPIRES`, empty, with a short comment naming the guide and saying the date is optional.
- `docs/setup/garmin-key.md`: where to make the key, choose one year, paste it in the same day, restart; that the key can read more than runs; how to delete it.
- `tests/conftest.py` also clears `GARMIN_*` variables.
- `docs/architecture.md` "Settings": new count (16) and names.
- `plan/MASTER_PLAN.md`: the ML-50 row, and a decision entry replacing "No Garmin data" for runs only.

Acceptance:
- `test_settings_has_exactly_expected_fields` and `test_env_example_matches_settings_defaults` are updated and pass; `fake_settings` in `tests/fake_claude_server.py` covers both fields.
- Blank and whitespace-only values give `None`. `repr(settings)` and a start error never show the key.
- `tests/test_isolation.py` proves `GARMIN_*` is cleared.

### Start prompt
Plan one PR that adds the two Garmin settings and the key guide for ML-50 (issue #411). Read `plan/epics/issue-411-garmin-runs/scope.md` §2.1, §2.4, §2.11 "Key and token", §3.8 (settings table and guess), §3.14, §4 "Secrets" and "Manual steps".

Key files: `src/miles/config.py`, `.env.example`, `tests/test_config.py`, `tests/conftest.py`, `tests/test_isolation.py`, `tests/fake_claude_server.py`, `src/miles/cli.py` (`_describe_setting`), `docs/setup/claude-api-key.md` (style), `docs/architecture.md`, `plan/MASTER_PLAN.md`.

Constraints: follow the `anthropic_api_key` pattern. No other setting (no address, window, interval or fake switch). Never open `.env` or `private/`. The guide must take the least time to follow. `npm run check` must pass.

Not part of this task: deciding whether Garmin is configured (T9), anything that uses the expiry date (T13), the check command and its lines in the guide (T4), any `miles.garmin` code.

## T2: miles.garmin package foundation: provider contract, pull window, import guards and the fake provider
- Depends on: none
- Risk: low
- Issue: #451

### Description
Creates the service package and the contract that lets everything else be built without a key. Pure code: no database or network. Scope §3.1, §3.2 "Errors", §3.3 (contract), §3.13.

Delivers:
- `src/miles/garmin/model.py`: `Window` (local dates, both inclusive), `PulledRun`, `PulledRuns`, `GarminError` (`category` of `key_refused`, `unreachable` or `rejected`; `error_class`; optional `Retry-After` seconds; `__cause__` and `__context__` blocked), and the `GarminProvider` protocol (`pull`, `look_up`, `key_expiry_hint`).
- The pull window for a given local date: 90 days back to 1 day ahead.
- The one rule for what a running `typeKey` is, including that an unreadable one counts as a run in a look-up.
- `tests/fake_garmin.py`: `FakeGarminProvider` with queued answers or errors for `pull`, a table for `look_up`, recorded windows, `hold()` and `release()`.
- `tests/test_garmin_imports.py`: the package imports only `miles.config`, `miles.db` and itself from MILES, never `fastapi`, `starlette` or `webview`; no module in it imports `requests` yet; no `miles.ai` module and no chat route imports `miles.garmin`.
- `miles.garmin` in `_is_allowed` in `tests/test_api_imports.py`, and in the `docs/architecture.md` dependency table and "Where code goes", with the naming rule (always `garmin` or `garmin_run`, because "run" is a timer session).

Acceptance:
- A traceback of a `GarminError` shows nothing of the original error, tested with a marker value.
- Window tests cover a month end, a leap day and a year change.
- The guards fail on planted bad imports, as the calendar's do.

### Start prompt
Plan one PR that creates the `miles.garmin` package's contract for ML-50 (issue #411). Read `plan/epics/issue-411-garmin-runs/scope.md` §2.3 "Provider contract", §2.6, §3.1, §3.2 "Errors", §3.3, §3.13.

Key files to copy the pattern from: `src/miles/calendar/model.py`, `tests/fake_calendar.py`, `tests/test_calendar_imports.py`, `tests/test_calendar_model.py`, `tests/test_api_imports.py`, `docs/architecture.md`, `docs/conventions/backend.md`.

Constraints: don't import from or change `miles.calendar`. `PulledRun` has exactly the fields in §3.3; no name, type or location. Invented data only. `npm run check` must pass.

Not part of this task: any request to Garmin (T3) or field mapping (T11), tables (T5), storing (T6), app fixtures and wiring (T9).

## T3: The locked-down Garmin session: three allowed requests, the in-memory token and safe errors
- Depends on: T2
- Risk: med
- Issue: #452

### Description
The only code that talks to Garmin and holds the key. It is separate from the field mapping so the secret handling can be reviewed alone, and so the field check (T4) can use it early. Nothing in the app calls it yet. Scope §3.2, §4 "Secrets" and "Read-only".

Delivers in `src/miles/garmin/provider.py`:
- A session class on the pattern of `ReadOnlySession`, fixed to `https://personal.connectapi.garmin.com`, that can send only the token `POST`, the list `GET` and the single-activity `GET` (whole-number id). No general `request`; redirects refused; `trust_env` off; 10-second connect and 30-second read limits.
- The token: in memory only, renewed when missing or within 5 minutes of its end, its `exp` read without a signature check, one new token tried after a 401 on a read.
- Every failure mapped to a `GarminError` category by the §3.2 table, keeping `Retry-After` when sent.
- Reading the list page by page (§3.3: `limit=50`, at most 10 pages, repeated ids kept once), saying whether everything was read, with the 120-second limit checked before each request.
- `requests` and `urllib3` loggers held at `WARNING`.
- `requests` declared in `pyproject.toml` at the locked range, and the import pin in `tests/test_garmin_imports.py`.

Acceptance, through a `requests` transport adapter with synthetic answers:
- The key appears only in the token request's header; tests search URLs, logs, exceptions and `repr` for marker key, token, coordinates and names.
- Proxy, `.netrc` and `GARMIN_*` variables have no effect. A redirect is `rejected` and isn't followed.
- Each row of the error table has a test, as do token renewal, the second 401, an unreadable `exp`, the page limit and the time limit.

### Start prompt
Plan one PR that adds the Garmin session for ML-50 (issue #411). Read `plan/epics/issue-411-garmin-runs/scope.md` §2.4, §2.11, §3.2, §3.3 "How the real provider lists runs", §4, §6.1, §6.7 items 36, 46, 47 and 49, §7 "Dependencies and security".

Key files: `src/miles/calendar/google/provider.py` (`ReadOnlySession`, `_LIBRARY_LOGGERS`, error mapping), `src/miles/garmin/model.py`, `tests/test_calendar_google_provider.py`, `pyproject.toml`, `uv.lock`, `docs/conventions/backend.md`.

Constraints: Garmin's Python client is not used. No package may be added to `uv.lock`. The Execute agent can't run `uv` directly; if the lock can't be updated through the npm scripts, leave `requests` undeclared and note it in `docs/TODO.md`. Raise `GarminError` outside the `except` block. No test contacts Garmin. `npm run check` must pass.

Not part of this task: turning items into `PulledRun`, `look_up`, `key_expiry_hint` (T11), the check command (T4), use by the app (T12).

## T4: The `miles garmin check` command: which fields real runs have, with no values shown
- Depends on: T1, T3
- Risk: high
- Issue: #453

### Description
The issue's "check first" step. The owner runs it once with their real key and pastes the output on the public issue #411. It is alone in its task because a mistake could publish health or location data, which reverting can't undo. Scope §3.12.

Delivers:
- `miles garmin check`: lists the last 90 days of runs, looks up the newest one, and prints only the HTTP status of each request, how many runs came back and how many per `typeKey`, how many runs have each field filled (list and single-activity answers), and whether each of the six things #408 needs is covered.
- Clear one-line messages for no key, a refused key and no network, with a non-zero exit code.
- The command added to `docs/setup/garmin-key.md` and to the commands in `docs/architecture.md`.

Acceptance:
- With synthetic answers full of marker values (coordinates, names, free text, ids, dates, numbers), no marker appears in the output, the logs or an error.
- Text from Garmin is printed only when it has the plain form of a field name or type key; anything else is counted as "other". This covers unexpected and nested keys.
- It writes nothing to the database or disk, and works while MILES is open.
- No runs, and runs with missing fields, both give a useful result.

### Start prompt
Plan one PR that adds the `miles garmin check` command for ML-50 (issue #411). Read `plan/epics/issue-411-garmin-runs/scope.md` §2.10, §2.11 (field tables and "Not confirmed"), §3.3, §3.12, §4 "Privacy" and "Manual steps", §6.1 item 6.

Key files: `src/miles/cli.py`, `tests/test_cli.py`, `src/miles/garmin/provider.py` (the session and page reading from T3), `src/miles/garmin/model.py`, `docs/setup/garmin-key.md`, `docs/architecture.md`.

Constraints: use T3's session; make no other request. The command module lives in `miles.garmin` and `cli.py` imports it only when the command is used. All wording shown to the owner stays in `cli.py`. No option that prints values. Agents never run it against Garmin: the owner does, and the PR says so. `npm run check` must pass.

Not part of this task: changing the mapping from what the check finds (T17), storing anything, reading the activity file.

## T5: Storage: garmin_run, garmin_run_correction and garmin_pull_state in one migration
- Depends on: none
- Risk: med
- Issue: #454

### Description
The three tables the rest of the backend uses. Purely additive; nothing reads or writes them yet. Scope §3.4.

Delivers:
- `src/miles/db/garmin.py`: the three `MilesModel` tables with exactly the columns and checks of §3.4: unique `activity_id`; `removed_at`; one correction per run by a unique foreign key; the limits on corrected values; one state row, enforced by a `CHECK`.
- Registration in `src/miles/db/models.py`, and one Alembic revision with a working `downgrade`.
- `docs/architecture.md` "Model registry".

Acceptance:
- `tests/test_migrations_layout.py` passes with one head. The pinned table lists in `tests/test_db_base.py` and `tests/test_db_migrate.py` are updated.
- Tests show that each `CHECK` refuses a bad value (time form, zero distance, heart rate out of range, unknown error category), a second correction for a run is refused, a second state row is refused, and climb may be 0.
- A 64-bit `activity_id` is stored exactly.
- An upgrade of a database that already holds rows changes none of them.

### Start prompt
Plan one PR that adds the Garmin tables for ML-50 (issue #411). Read `plan/epics/issue-411-garmin-runs/scope.md` §2.5, §3.4, §6.3 item 20, §6.5 items 25, 26 and 30.

Key files: `src/miles/db/base.py`, `src/miles/db/calendar.py` (closest pattern), `src/miles/db/models.py`, `src/miles/migrations/versions/`, `tests/test_db_calendar.py`, `tests/test_db_base.py`, `tests/test_db_migrate.py`, `tests/test_migrations_layout.py`.

Constraints: the head was `c67db60c36c0` when this was written; chain on whatever it is at merge time and re-point `down_revision` if another revision lands first (PRs #342, #438 and #406 each add one). Generate the revision with `MILES_DB_PATH` set to a temporary file, never the owner's database. No column beyond §3.4: no name, type, location or pace on `garmin_run`. `key_mark` is created here as a nullable column; only T13 writes it, once the owner agrees. `npm run check` must pass.

Not part of this task: any reading or writing logic (T6, T7, T13).

## T6: Pull and reconcile runs: insert, update, remove only on evidence, and record each attempt
- Depends on: T2, T5
- Risk: med
- Issue: #455

### Description
The core rule of the epic: pulling again never duplicates a run, never removes one on absence alone, and never touches a correction. Built against the fake provider. Scope §3.6, and the back-off of §3.7.

Delivers `src/miles/garmin/store.py`:
- One pull: ask the provider with no transaction open, look up at most 10 missing runs (oldest first, only after a complete answer, only well inside the window), then write everything in one short transaction.
- Insert, update in place, set `removed_at` for `gone` or `not_a_run`, and clear it when a run returns.
- The state row: attempt, success, error, `last_partial`, `failure_count` and `next_attempt_at` (15 minutes doubling to 6 hours; `Retry-After` up to 24 hours; reset on success).
- `storage_failed` when the write fails, returned and never raised.
- Nothing written if a stop was asked for while the provider was answering.

Acceptance:
- The same answer twice changes no run row and no run's `updated_at`; ids are stable.
- One test for each way a pull can fall short removes nothing: error, timeout, skipped item, page limit, empty answer, failed look-up, look-up saying `run`, more than 10 missing.
- Runs outside the window, or on its edge days, aren't candidates.
- A correction row is unchanged by an update, a removal and a return.
- A locked database ends as `storage_failed`. No run value or database error text is logged.
- Tests pass in `Pacific/Auckland` and UTC.

### Start prompt
Plan one PR that stores pulled runs for ML-50 (issue #411). Read `plan/epics/issue-411-garmin-runs/scope.md` §2.3 "Storing", §3.3, §3.4, §3.6, §3.7 (back-off only), §4 "Resilience" and "Correctness", §6.2 items 10 to 13, §6.3, §6.7 items 37, 38 and 44.

Key files: `src/miles/calendar/store.py` (two-phase pattern; its overwrite-and-delete rule must not be copied), `src/miles/garmin/model.py`, `src/miles/db/garmin.py`, `tests/fake_garmin.py`, `tests/test_calendar_store.py`.

Constraints: the store never reads or writes `garmin_run_correction`. No hard delete. Take the clock from `miles.db.base.utc_now` and the zone as a parameter. `npm run check` must pass.

Not part of this task: deciding when to pull and threads (T8), `key_mark`, `key_first_ok_at` and `key_expiry_seen` (T13), reading runs (T7), real requests (T11).

## T7: Read stored runs with corrections applied, work out pace, and save a correction
- Depends on: T2, T5
- Risk: med
- Issue: #456

### Description
The service functions #408 will use: runs in a date range with the owner's values winning over Garmin's, and setting or clearing a correction. Scope §3.4 (correction table), §3.5, §3.9 (run shape), §3.10.

Delivers in `src/miles/garmin/`:
- One pure function for pace in seconds per kilometre, by the five rules of §3.5 in order.
- Reading the runs whose effective local start is in a range of local dates (exclusive end), oldest first, without removed runs. Each carries effective values, which fields are corrected, and Garmin's own values with its own pace.
- Setting a run's whole correction: fields given are stored, the rest are cleared, and a correction with nothing left deletes its row. An unknown or removed run is reported as not found.

Acceptance:
- Each pace rule has a test, including a corrected distance without a corrected duration, average speed missing, and nothing to work from (null). Nothing divides by zero.
- A run whose corrected start moves it into or out of the range is returned by its corrected date.
- Changing the pulled values under a correction leaves the corrected fields as they were, shows the new Garmin values beside them, and updates uncorrected fields.
- Saving a correction never changes `garmin_run`.
- Correcting the start time leaves `started_at` alone, as documented.
- Reading makes no network call.

### Start prompt
Plan one PR that reads and corrects stored Garmin runs for ML-50 (issue #411). Read `plan/epics/issue-411-garmin-runs/scope.md` §2.7, §2.10, §3.4, §3.5, §3.9, §3.10, §6.2 item 16, §6.7 items 42 to 44, §7 "Stored data and corrections".

Key files: `src/miles/db/garmin.py`, `src/miles/calendar/events.py` (a range read), `src/miles/db/base.py`, `tests/test_calendar_events.py`, `docs/conventions/backend.md`.

Constraints: this is the only module that writes `garmin_run_correction`. Pace is never stored as a pulled value and never rounded here. Commit handling follows the other service packages. Build the rows in tests directly; T6 isn't needed. `npm run check` must pass.

Not part of this task: the routes (T10), pulling (T6), and what #408 owns: leaving a run out, runs added by hand, run types, guesses, limits, any screen. No `expected_version` check and no activity-history entry.

## T8: Background pulls: one at a time, when due, with back-off
- Depends on: T6
- Risk: med
- Issue: #457

### Description
Decides when a pull happens and runs it off the request thread. Kept apart from the app wiring because the threading needs its own careful review. Scope §3.7.

Delivers in `src/miles/garmin/`:
- The due rule: last success at least 1 hour old or none, and `next_attempt_at` reached or null. A last success in the future is ignored.
- A coordinator with one daemon thread and one pull at a time. It remembers in memory a refused key and an attempt that couldn't be recorded. Stopping waits at most 0.5 seconds; an unfinished pull writes nothing.
- The manual start rule, with its reason when refused: `pulling`, `too_soon` (under 60 seconds since the last attempt ended) or `waiting` (`Retry-After` not passed).
- A scheduler that checks at once and then every 60 seconds, in a worker thread, comparing clock times.
- A `docs/TODO.md` entry on the scheduling code now duplicated in two packages.

Acceptance:
- Tests with a patched clock cover hourly pulls, several restarts within an hour (one pull), growing back-off, `Retry-After`, a sleeping computer catching up, and a clock moved back.
- After `key_refused`, no automatic pull runs until a manual one succeeds or MILES restarts.
- An ordinary back-off doesn't block a manual refresh, but `Retry-After` does.
- An unexpected error in a pull is recorded and never stops the scheduler.
- A held provider doesn't delay stopping beyond the limit.

### Start prompt
Plan one PR that schedules Garmin pulls for ML-50 (issue #411). Read `plan/epics/issue-411-garmin-runs/scope.md` §2.3 "When pulls happen", §3.6 (last paragraph), §3.7, §4 "Restraint" and "Resilience", §6.3 items 17 to 20, §6.5 item 24.

Key files: `src/miles/calendar/coordinator.py`, `scheduler.py`, `due.py`, `src/miles/garmin/store.py`, `tests/fake_garmin.py`, `tests/test_calendar_scheduler.py`, `docs/TODO.md`.

Constraints: write this inside `miles.garmin`; don't import, move or edit the calendar's modules (PR #272 edits them). Note that the stored `next_attempt_at` doesn't say whether it came from `Retry-After`, so the plan must say how `waiting` is told apart, without a new column; state what a restart does to it. Tests use the fake's `hold()` and no real sleeping. `npm run check` must pass.

Not part of this task: status, app start and stop, routes (T9), key expiry (T13).

## T9: Garmin service in the app: status, start and stop, and the status and refresh routes
- Depends on: T1, T8
- Risk: med
- Issue: #458

### Description
Connects the pull machinery to the running app, with an injectable provider, and lets it be seen and started over HTTP. Works end to end with the fake provider; the real one is connected in T12. Scope §3.7 (last bullet), §3.8 (states), §3.9.

Delivers:
- `check_source(settings)`: whether a key is set, with no network call or `requests` import.
- The service and its builder: `state` by the first-match table of §3.8, times, error class, whether a pull is running, and starting a refresh. A failure that couldn't be stored is still reported.
- `create_app(..., garmin_provider=None, garmin_auto_pull=True)`: built after the migrations, scheduler started only when a key is set, stopped before the engine is disposed.
- `GarminDep`, `GET /api/garmin/status` and `POST /api/garmin/refresh` in `src/miles/api/garmin.py`, registered in the router.
- Fixtures `garmin_provider`, `garmin_app` and `garmin_client`, with automatic pulls off.
- `docs/architecture.md` (components, routes, and the two statements about background work and outgoing calls) and `docs/conventions/backend.md`.

Acceptance:
- One test per state and per refresh reason, including `not_configured`.
- MILES starts normally with no key, a refused key, or a provider that raises.
- Stopping the calendar and Garmin together, both with stuck pulls, stays within the server's 2 seconds.
- No response or log holds the key or run data.

### Start prompt
Plan one PR that puts the Garmin service in the app for ML-50 (issue #411). Read `plan/epics/issue-411-garmin-runs/scope.md` §2.3 "Choosing a provider", "Status and messages" and "HTTP", §3.7, §3.8 (states table), §3.9 (first two routes), §4 "Resilience", §6.3 item 19.

Key files: `src/miles/api/app.py`, `deps.py`, `router.py`, `src/miles/calendar/service.py`, `sources.py`, `providers.py`, `src/miles/api/calendar.py`, `src/miles/server.py`, `tests/conftest.py`, `tests/test_api_calendar.py`.

Constraints: `create_app` arguments are the only way to inject a fake; no fake mode in the product. Answers hold codes, fixed names and times only; wording belongs to the frontend. Leave the `key` object out of the status answer: T13 adds it. Until T12, a set key with no injected provider starts no pulls, and MILES must still run normally. `npm run check` must pass.

Not part of this task: the runs and correction routes (T10), building the real provider (T12), key expiry (T13), any UI.

## T10: HTTP routes to read runs and save a correction, with proof that corrections survive pulls
- Depends on: T7, T9
- Risk: med
- Issue: #459

### Description
The API #408 and the Runs section read from, and the test that proves the issue's key promise: correct a run, pull again, and the correction still holds. Scope §3.9, §3.10.

Delivers:
- `GET /api/garmin/runs?start&end`: local dates, exclusive end, at most 366 days, oldest first, without removed runs.
- `PUT /api/garmin/runs/{id}/correction`: any of the seven fields, replacing the whole correction. An unknown field is a 422; an unknown or removed run is a 404. It answers with the run.
- The run shape of §3.9, with MILES's own id and never Garmin's.
- `docs/architecture.md` routes and `docs/conventions/backend.md`, including that a correction's screen belongs to #408.

Acceptance:
- One test goes only through HTTP with the fake provider: refresh, correct, refresh with changed Garmin values, read. The corrected field holds and Garmin's new value is beside it. It repeats over several pulls, and over a removal and return.
- Clearing a field, and clearing all, gives Garmin's values back.
- Out-of-range values, a bad time form, a reversed range and a range that is too long get the MILES error body.
- With the provider failing, stored runs are still returned.
- The Garmin id isn't in any response.

### Start prompt
Plan one PR that adds the runs and correction routes for ML-50 (issue #411). Read `plan/epics/issue-411-garmin-runs/scope.md` §1, §2.10, §3.5, §3.9, §3.10, §4 "Privacy", §6.7 items 42 and 43.

Key files: `src/miles/api/garmin.py` (from T9), the reading and correcting functions in `src/miles/garmin/` (from T7), `src/miles/api/calendar.py` (range validation), `src/miles/api/errors.py`, `tests/test_api_calendar_events.py`, `tests/conftest.py`.

Constraints: handlers are plain `def` and hold no rules of their own; validation limits match the table's checks so a bad value is a 422, never a 500. The access log prints URLs, so nothing personal beyond the asked dates goes in one. `npm run check` must pass.

Not part of this task: adding or leaving out a run, run types, limits or any screen (#408), `expected_version`, the fake start script (T14).

## T11: Turn Garmin's answers into runs: the field allow-list, look-ups and the expiry hint
- Depends on: T3
- Risk: med
- Issue: #460

### Description
Completes the real provider on top of T3's session: list items become `PulledRun`, and nothing else in an answer survives the parse. This is the only place the field check can later change. Not used by the app yet. Scope §3.3, §3.8 item 2.

Delivers:
- A pure mapping of one list item by the allow-list table of §3.3: what makes an item skipped, what becomes `None`, rounding of heart rates, zero speed as missing, and the start-time fallback.
- `pull(window)`: T3's paged list, mapped, with `skipped` and `complete` set correctly.
- `look_up(activity_id)`: 404 is `gone`; 200 is `run` or `not_a_run` by the type rule; anything else raises.
- `key_expiry_hint()`: the token's end, only when its life was more than 5 minutes short of 24 hours.

Acceptance:
- Payloads carrying marker coordinates, place, names, free text and other health data leave no marker in the result, a log record or an exception, including when an item is malformed.
- Each row of the allow-list has tests for present, missing, wrong type and negative.
- A skipped item makes the pull incomplete; a missing optional field doesn't.
- Treadmill-like (no climb) and hand-entered-like (no heart rate) runs are accepted.
- An answer that isn't a list of objects is `rejected`.
- `look_up` covers a trail run, a treadmill run, a walk, no readable type, 404, 401, 429 and 500.
- Local start text is kept as wall-clock time and never converted.

### Start prompt
Plan one PR that maps Garmin's answers for ML-50 (issue #411). Read `plan/epics/issue-411-garmin-runs/scope.md` §2.11 (field tables, "Not confirmed"), §3.2 "Errors", §3.3, §3.8 "Expiry" item 2, §4 "Privacy", §6.2, §6.4.

Key files: `src/miles/garmin/provider.py` and `model.py`, `src/miles/calendar/google/mapping.py` (a pure mapping module), `tests/test_calendar_google_mapping.py`, `tests/test_garmin_imports.py`.

Constraints: copy named fields only; never keep, log or attach a raw item. The mapping module doesn't import `requests`. If the owner's `miles garmin check` output is already on #411, use it and say so in the PR; don't wait for it. No test contacts Garmin. `npm run check` must pass.

Not part of this task: connecting the provider to the app (T12), storing (T6), the check command (T4), the activity file.

## T12: Connect the real Garmin provider, so MILES pulls the owner's runs by itself
- Depends on: T9, T11
- Risk: high
- Issue: #461

### Description
The small change that turns the feature on: with a key in `.env`, MILES starts calling Garmin and storing the owner's real runs. Kept to itself because it is where runs first work end to end, a new outside service is contacted automatically, and real health data is stored. Scope §3.1, §3.7, §3.8.

Delivers:
- The service builder makes the real provider when a key is set and none was injected, importing its module only then.
- A whole-app privacy test with the real provider over a synthetic transport.
- `docs/architecture.md`: the outgoing call to Garmin, what is sent and what is kept.

Acceptance:
- With no key, neither the provider module nor its session is loaded, no scheduler starts, and MILES behaves as before.
- Through the real app and the synthetic transport: start, pull, read runs, edit, delete, refused key and no connection each give the expected status and runs.
- After those steps, a search of every table, all log output and every response finds no marker key, token, coordinate, place, name or free text.
- A normal scheduled pull makes one list request, or two requests with the token.
- Start doesn't wait for Garmin: it completes while the transport is held.

### Start prompt
Plan one PR that connects the real Garmin provider for ML-50 (issue #411). Read `plan/epics/issue-411-garmin-runs/scope.md` §1, §2.3 "Choosing a provider", §3.1, §3.2, §3.7, §3.8, §4 (all of it), §6.1, §6.7 items 36, 37 and 50.

Key files: the builder and `check_source` in `src/miles/garmin/` (from T9), `src/miles/garmin/provider.py`, `src/miles/calendar/providers.py` (pattern), `src/miles/api/app.py`, `tests/conftest.py`, `docs/architecture.md`.

Constraints: keep it small; a bug found in the session, mapping or store gets a fix with a test in its own module. No setting to switch it off: removing the key does that. Agents never use a real key. The PR says plainly that merging it makes MILES contact Garmin at the next start if a key is set, and that Garmin's answers haven't been confirmed unless the check's output is on #411. `npm run check` must pass.

Not part of this task: key expiry (T13), the owner's real pull and changes from the check (T17), any UI.

## T13: Warn before the key expires: the expiry date, its guess and noticing a new key
- Depends on: T9
- Risk: med
- Issue: #462

### Description
Garmin doesn't return the key's expiry date, so MILES works it out and warns 14 days ahead. Separate because it stores a short one-way mark of the key, which **the owner must agree to first** (scope §7, owner item 3); nothing else but the UI waits for that. Scope §3.8.

Delivers:
- `expires_on` and its `basis`, first match wins: `setting` (`MILES_GARMIN_KEY_EXPIRES`), `token` (`key_expiry_seen`, from the provider's `key_expiry_hint`), `guess` (first success with this key plus 365 days).
- `key_mark`: the first 16 hex characters of SHA-256 over a fixed MILES prefix and the key. When it differs from the stored one at a success, the first-success time restarts and the seen expiry is cleared.
- The `key` object (`expires_on`, `basis`, `expiring`) in `GET /api/garmin/status`.
- `docs/architecture.md`: what is stored about the key and why.

Acceptance:
- Tests cover each basis and their order, 15, 14 and 0 days left, an expiry already passed, and no basis at all (null).
- A new key put in before the old one fails restarts the guess after its first success; the same key after a restart doesn't.
- A failed pull changes none of the three stored values.
- The mark and the key are in no response, log or error; the key isn't in the database.
- Dates are the owner's local dates, tested in `Pacific/Auckland`.

### Start prompt
Plan one PR that adds the Garmin key's expiry to the status for ML-50 (issue #411). First check issue #411 and this issue for the owner's agreement to storing `key_mark`. If they refused, use the fallback in scope §7 "Only the owner can decide or do" item 3 and don't write the column. If there is no answer, stop and ask.

Read `plan/epics/issue-411-garmin-runs/scope.md` §2.11 "Key and token", §3.4 (state table), §3.8, §3.9 (status), §6.2 item 8, §6.7 items 40, 41 and 47, §7 "Key expiry".

Key files: the service, store and coordinator in `src/miles/garmin/`, `src/miles/api/garmin.py`, `src/miles/db/garmin.py`, `tests/fake_garmin.py`, `docs/architecture.md`.

Constraints: the scope restarts the guess "at the first successful token", but the contract doesn't report a token by itself, so a successful pull counts as the proof; state this as `ASSUMED:`. The columns exist already (T5): no migration. `npm run check` must pass.

Not part of this task: the wording of the warning (T15), reading `exp` (T3) or working out the hint (T11).

## T14: `npm run fake-garmin`: the real app on invented runs, and the manual test guide
- Depends on: T10
- Risk: low
- Issue: #463

### Description
Lets the owner and agents see every state by hand without a key, and gives the Runs section something to be built and photographed against. Scope §3.13, §3.14.

Delivers:
- `tests/fake_garmin_server.py` and the npm script: the real app in a temporary folder with invented runs. Each refresh moves to the next step of a fixed story: three runs; a fourth appears; one is edited; one is deleted; Garmin unreachable; key refused.
- The printed address, and what the next refresh will do.
- `docs/manual-tests/garmin-runs.md`: the story step by step with what to expect, including the `curl` step that corrects a run and shows that it survives the next pull.
- `docs/TESTING_AND_EVALUATION.md` and the `docs/architecture.md` commands. Garmin is not added to "Real services".

Acceptance:
- A test walks the whole story through HTTP and checks runs and status at each step.
- The script refuses any path outside the temporary folder and never reads `.env` or the owner's database.
- It makes no outside connection, and never builds the real provider.
- A test fails if anything in `src/` mentions the script.
- The 60-second gap between manual refreshes doesn't make the story slow to walk through, and the product's own rule isn't changed.

### Start prompt
Plan one PR that adds the fake Garmin start script for ML-50 (issue #411). Read `plan/epics/issue-411-garmin-runs/scope.md` §1 (table), §2.12, §3.7 "On request", §3.13, §3.14, §6.6 item 34.

Key files: `tests/fake_calendar_server.py`, `tests/test_fake_calendar_server.py`, `tests/fake_garmin.py`, `tests/fake_claude_server.py` (`fake_settings`), `package.json`, `docs/manual-tests/icloud-provider.md` (style), `docs/TESTING_AND_EVALUATION.md`.

Constraints: no fake mode, setting or switch in `src/`; decide in the script how the 60-second gap is passed, for example by moving its clock on. Invented data only, clearly not the owner's. The network guard covers only the test process, so the script must be safe by itself. `npm run check` must pass.

Not part of this task: UI steps in the guide (T16), the owner's real pull guide (T17).

## T15: Frontend Garmin client: API types, status wording, run formatting and the polling hook
- Depends on: T10, T13
- Risk: low
- Issue: #464

### Description
Everything the Runs section needs that doesn't depend on its look, so the part waiting for a mockup (T16) stays small. Nothing is shown yet. Scope §3.8 (states), §3.9, §3.11.

Delivers:
- `frontend/src/api/garmin.ts`: hand-written types and calls for status, refresh and reading runs.
- `frontend/src/garmin/`: one plain line for each status state, saying what to do and naming `docs/setup/garmin-key.md` where a key is needed; the "probably expired" and "about to expire" lines, with "probably" when the basis is a guess; which lines need the attention colour.
- Formatting of date and start time, distance in km, duration, pace per km, heart rate and climb, with a dash for a missing value.
- `useGarminRuns`: loads on opening, on focus and every 5 minutes, polls every 2 seconds during a pull, reloads the runs when a pull ends, and applies answers in the order they were asked for.

Acceptance:
- Every state and refresh reason has wording, checked by the compiler as well as a test.
- Formatting tests cover rounding that carries (4:59.6 per km becomes 5:00), runs over an hour, and nulls.
- The local start is shown as given, never moved by the browser's time zone.
- Hook tests cover a late answer arriving out of order, a failed request keeping the last runs on screen, and polling that stops.

### Start prompt
Plan one PR that adds the frontend logic for Garmin runs for ML-50 (issue #411). Read `plan/epics/issue-411-garmin-runs/scope.md` §2.9, §3.8 (states table), §3.9, §3.11.

Key files: `frontend/src/api/client.ts`, `frontend/src/api/calendar.ts`, `frontend/src/calendar/useCalendar.ts`, `status.ts`, `dates.ts` and their tests, `frontend/src/ui/`, `docs/conventions/frontend.md`.

Constraints: follow the calendar's hook, but don't import from or change `frontend/src/calendar/`. Wording is short, plain and says what to do. No new dependency. Hard rule 10: no accessibility work. No call for saving a correction: #408 adds it with its screen. `npm run check` must pass.

Not part of this task: the section, its registry entry, layout, styling and the `r` key (T16).

## T16: The Runs section: status, the list of runs and refresh with `r`
- Depends on: T14, T15
- Risk: med
- Issue: #465

### Description
Where the owner sees that runs arrive and what to do when they don't. **Needs a mockup approved by the owner before it is built** (scope §3.11 and §7, owner item 2). Read-only.

Delivers:
- A section with the permanent id `runs`, label "Runs" and path `/runs`.
- The status line or lines, then the stored runs, newest first, one row each: date and start time, distance, duration, pace, average heart rate, climb. A corrected value has a small muted mark; a missing one shows a dash.
- `r` refreshes while the section is open, registered like the calendar's, with a plain reason when a refresh doesn't start.
- The Runs part of `docs/design.md`, `docs/conventions/frontend.md` if a rule is added, and UI steps in `docs/manual-tests/garmin-runs.md`.

Acceptance:
- Tests cover each state's line, an empty list, a corrected value, missing values, a removed run disappearing after a refresh, and `r` working only in this section.
- The shortcut clash test passes, and nothing needs the mouse.
- Runs stay on screen when Garmin or the network is down.
- The PR has screenshots from `npm run fake-garmin` matching the mockup, at the window sizes `docs/design.md` names.

### Start prompt
Plan one PR that builds the Runs section for ML-50 (issue #411). First find the owner's approved mockup on #411 or this issue. If there is none, stop and report that it is needed; it should be drawn with #408's Next run screen and the navigation changes (#440, PR #442) in mind.

Read `plan/epics/issue-411-garmin-runs/scope.md` §2.9, §3.8 (states table), §3.10, §3.11, §4 "Manual steps" and "UI", §6.5 item 28, §6.7 item 48.

Key files: `docs/design.md`, `frontend/src/sections/registry.ts` and its test, `frontend/src/sections/Calendar.tsx`, `frontend/src/calendar/Sources.tsx` and `actions.ts`, `frontend/src/actions/registry.ts`, `frontend/src/garmin/` (from T15), `frontend/src/ui/`.

Constraints: the section id is stored in the activity history, so it can never change. Use the shared parts in `frontend/src/ui/`. No new global shortcut. No accessibility work (hard rule 10). `npm run check` must pass.

Not part of this task: editing, adding or leaving out a run, run types, limits and the Next run screen (all #408); a settings page.

## T17: Closing: apply what the owner's field check found, and the guide for one real pull
- Depends on: T4, T12, T16
- Risk: med
- Issue: #466

### Description
Settles the real provider against real answers and hands the owner the last check. **Needs the output of `miles garmin check` posted on #411** (scope §3.12 and §7, owner items 1 and 5).

Delivers:
- Any change the output calls for in the real provider: the allow-list, the `running` filter and type rule, the page size, and the refused-key statuses. If nothing needs changing, the PR says so.
- The confirmed facts recorded in the provider's tests, with synthetic payloads in the real shape.
- A comment-ready note for #411 naming any field the programme needs that Garmin doesn't give.
- `docs/manual-tests/garmin-real-pull.md`, for the owner only: put the key in, restart, compare a few runs with Garmin Connect (including pace), refresh with `r`, and, if wanted, edit and delete a throwaway activity to confirm the 404 rule.
- A last pass over the documents of §3.14 against what was built, and the ML-50 row's status in `plan/MASTER_PLAN.md`.

Acceptance:
- Each "Not confirmed" item in §2.11 is marked in the PR as confirmed, changed, or still open with what would show it.
- Changes stay inside the real provider's module, its mapping and the type rule; the contract, store, routes and screen are untouched.
- No value from a real run is in the PR, the tests, the documents or the issue.

### Start prompt
Plan one PR that closes ML-50 (issue #411). First find the `miles garmin check` output on #411, posted by the trusted account. If it isn't there, stop and report that it is needed.

Read `plan/epics/issue-411-garmin-runs/scope.md` §1, §2.11 (especially "Not confirmed"), §3.3, §3.12, §3.14, §6.2, §6.7 items 36, 37 and 50, §7.

Key files: `src/miles/garmin/provider.py`, its mapping module and `model.py`, their tests, `docs/manual-tests/garmin-runs.md`, `docs/setup/garmin-key.md`, `docs/architecture.md`, `docs/TESTING_AND_EVALUATION.md`, `plan/MASTER_PLAN.md`.

Constraints: agents never call Garmin or read the owner's key; the real pull is the owner's and is listed in the PR as theirs to do. A needed field in neither JSON answer stays null and is reported: don't parse the activity file. The guide asks for the fewest possible steps. `npm run check` must pass.

Not part of this task: new features, anything #408 owns, adding Garmin to the real services an agent may call.
