# ML-07 Calendar (read-only pull): Tasks

Scope: plan/epics/issue-5-calendar/scope.md

Outside this epic: T10 (#164) also waits for #109, and T11 (#165) for #86 and #109. Their issues list these in `Depends on:`.

## T1: iCloud credential settings, .env.example keys and the corrected key names in the setup guide
- Depends on: none
- Risk: low
- Issue: #155

### Description
Adds the two settings the iCloud source reads (scope §3.2) and fixes the setup guide, which still names keys MILES ignores silently (§6.1 item 1). Nothing reads the settings yet.

Delivers:
- `icloud_username` and `icloud_app_password` on `Settings`, both `SecretStr | None`, default `None`. The blank-means-none validator of `anthropic_api_key` is extended to cover them.
- `.env.example`: `MILES_ICLOUD_USERNAME` and `MILES_ICLOUD_APP_PASSWORD`, empty, one comment line each pointing to `docs/setup/calendar-credentials.md`.
- `docs/setup/calendar-credentials.md`: the `MILES_ICLOUD_*` names, and that a secret takes effect at the next start. Status stays "deferred".
- `docs/architecture.md` "Settings": the new count and fields.

Acceptance:
- `test_settings_has_exactly_expected_fields` and `test_env_example_matches_settings_defaults` are changed on purpose and pass.
- Blank or whitespace-only values give `None`. `repr(settings)` shows neither value.
- A start error for either field never shows its value (`src/miles/cli.py`, `_describe_setting`).

### Start prompt
Plan one PR that adds the two iCloud settings for ML-07 (issue #5). Read `plan/epics/issue-5-calendar/scope.md` §2.3, §3.2 (the settings table only), §6.1 item 1, §2.8 (pinned tests).

Key files: `src/miles/config.py`, `.env.example`, `tests/test_config.py`, `src/miles/cli.py`, `docs/setup/calendar-credentials.md`, `docs/architecture.md`.

Constraints: no other setting (no time zone, interval, window or auto-pull switch). Follow the `anthropic_api_key` pattern exactly; don't use `env_ignore_empty`. The guide's key-name lines are also edited on `planning/session-2` (PR #74): if that is on `main`, keep its wording and add on top. Synthetic values only; never open `private/` or `.env`. `npm run check` must pass.

Not part of this task: deciding whether a source is configured (T7), the Google files, the sign-in step in the guide (T23), any calendar code.

## T2: Declare the calendar packages and make the test suite refuse non-loopback connections
- Depends on: none
- Risk: med
- Issue: #156

### Description
Brings in every Python package the epic needs in one reviewable step, proves they install on Python 3.15 on Linux (CI) as well as Windows, and adds the guard that stops any test reaching a real service (scope §2.7, §3.8, §6.3 item 17, §7.2).

Delivers:
- `pyproject.toml` and `uv.lock`: `google-auth-oauthlib`, `google-auth`, `caldav`, `icalendar`, `recurring-ical-events`, `tzdata`. Nothing else changes in the lock.
- A test that imports each package and that `ZoneInfo("Pacific/Auckland")` resolves, so CI proves Linux.
- `tests/conftest.py`: the autouse fixture also clears `CALDAV_*`, `PYTHON_CALDAV*`, `OAUTHLIB_*` and `GOOGLE_*`; a suite-wide guard makes any connection to a non-loopback address fail. `tests/test_isolation.py` proves both.
- `docs/architecture.md` ("Test isolation", stack note) and README "Backend conventions" (network use in tests).
- The PR body lists each package with its licence as `ASSUMED:` stack additions for owner review (two are LGPL; `caldav` is used under Apache-2.0).

Acceptance:
- CI passes on Linux with `uv sync --locked`; the package count and "no locked version changed" are recounted and stated in the PR.
- A test that opens a socket to a non-loopback address fails with the guard's error; loopback still works (`TestClient`, `tests/test_cli.py` child processes).
- `tests/test_no_toplevel_webview.py` and the `httpx` pin in `tests/test_ai_imports.py` still pass.

### Start prompt
Plan one PR that adds the calendar dependencies and a network guard for ML-07 (issue #5). Read `plan/epics/issue-5-calendar/scope.md` §2.7, §2.8, §2.9, §3.8 (last bullet), §6.3 item 17, §6.4 item 20, §7.2 "Dependencies and stack".

Key files: `pyproject.toml`, `uv.lock`, `tests/conftest.py`, `tests/test_isolation.py`, `docs/architecture.md`, `README.md`.

Constraints: the Execute agent can't run `uv`; the npm scripts re-lock when `pyproject.toml` changes. If any package has no build for Python 3.15 on Linux or Windows, stop and report it for the owner; don't switch library or Python version. No frontend dependency. No scheduling library. Nothing under `src/` imports the new packages in this task. `npm run check` must pass.

Not part of this task: any `miles.calendar` code, the per-module import pins for these libraries (T4), settings (T1).

## T3: Storage: the three calendar tables and one Alembic revision
- Depends on: none
- Risk: med
- Issue: #157

### Description
The tables every other backend task writes to or reads from (scope §3.3). Purely additive; nothing uses them yet.

Delivers:
- `src/miles/db/calendar.py`: `calendar_source`, `calendar` and `calendar_event`, exactly the columns of §3.3, subclassing `MilesModel`, `__tablename__` given, `sqlite_autoincrement`, enumerated values as text with named `CHECK` constraints, the named `time_shape` check, hand-named composite unique constraints (`source`+`external_id`; `calendar_id`+`external_key`), indexes on `calendar_id`, `starts_at`, `start_date`.
- Registration in `src/miles/db/models.py` and one revision chained on the current head, with a working `downgrade`.
- `docs/architecture.md` "Model registry" and the `models.py` docstring.

Acceptance:
- `tests/test_migrations_layout.py` passes (one head, downgrade to base removes everything).
- The pinned table lists in `tests/test_db_base.py` and `tests/test_db_migrate.py` are changed on purpose.
- Tests show: `time_shape` refuses a row with both shapes or neither; each text `CHECK` refuses an unknown value; both unique constraints hold; deleting a calendar with events is refused by the foreign key; an id isn't reused after a delete.

### Start prompt
Plan one PR that adds the calendar tables for ML-07 (issue #5). Read `plan/epics/issue-5-calendar/scope.md` §2.4, §3.3, §2.8 (pinned tests), §6.7 items 31 and 33.

Key files: `src/miles/db/base.py`, `src/miles/db/systems.py` and `src/miles/db/ai_call.py` (the conventions, including the named-`CHECK` pattern), `src/miles/db/models.py`, `src/miles/migrations/versions/`, `tests/test_db_ai_call.py`, `tests/test_db_base.py`, `tests/test_db_migrate.py`, `tests/test_migrations_layout.py`.

Constraints: the head was `ebd7a3d25ed5` when this was written; chain on whatever the head is, and re-point `down_revision` if another revision merges first. Generate with `npm run alembic -- revision --autogenerate` with `MILES_DB_PATH` set to a temporary file, then read the revision. `miles.db` imports only `miles.config` and itself. Models validate nothing. No attendee, organiser or other column beyond §3.3. Invented data only. `npm run check` must pass.

Not part of this task: any reading or writing logic (T5, T6), the service package (T4).

## T4: miles.calendar package foundation: provider contract, local time, pull window, import guards and the fake provider
- Depends on: T2
- Risk: low
- Issue: #158

### Description
Creates the service package and the contract everything else depends on (scope §3.1, §3.4, §3.5 "Contract" and "The window", §3.9 last bullet, §3.13 "Fakes"). Pure code: no database, no network, no provider library.

Delivers in `src/miles/calendar/`:
- `model`: `Window` (local dates, end exclusive), `PulledCalendar`, `PulledEvent` (the fields of §3.3), `ProviderError` with `category` (`needs_sign_in`, `auth_failed`, `unreachable`, `rejected`) and the library error's class name only, and the `CalendarProvider` protocol.
- `localtime`: instant to local wall-clock time and back, zone as a parameter (`None` = the computer's zone).
- The window: one calendar month back to six ahead from a given local date, day clamped at a shorter month's end.
- Shared text repair: control characters removed except line breaks and tabs; title and location cut at 300, description at 4,000.
- `tests/fake_calendar.py`: `FakeCalendarProvider` with queued answers or errors, recording each window.
- `tests/test_calendar_imports.py`, copied from `tests/test_ai_imports.py`: from MILES the package imports only `miles.config`, `miles.db`, `miles.privatefiles` and itself; never `fastapi`, `starlette`, `webview`; and it pins which modules may import `google*`, `google_auth_oauthlib`, `caldav`, `icalendar`, `recurring_ical_events` (none yet).
- `miles.calendar` added to `_is_allowed` in `tests/test_api_imports.py`.
- `docs/architecture.md` dependency-rule table and "Where code goes"; README "Backend conventions".

Acceptance:
- Local-time tests name their zone (one that isn't UTC), cover both daylight-saving changes, and give the same result on Linux and Windows.
- Window tests cover month-end clamping and a year boundary.
- `ProviderError` keeps no cause or context and its text holds only the category and a class name.

### Start prompt
Plan one PR that creates the `miles.calendar` package foundation for ML-07 (issue #5). Read `plan/epics/issue-5-calendar/scope.md` §2.5 (import rules), §3.1, §3.3 (event fields), §3.4, §3.5 ("Contract", "The window"), §3.9, §3.13 ("Fakes and data"), §6.2.

Key files: `src/miles/ai/client.py` (the model for a typed error and a protocol), `tests/fake_claude.py`, `tests/test_ai_imports.py`, `tests/test_api_imports.py`, `docs/architecture.md`.

Constraints: imports are absolute, so `import calendar` inside the package still means Python's module. Every function needing a zone takes it as a parameter. No setting. Invented data only. `npm run check` must pass.

Not part of this task: tables (T3), reconciling (T5), event queries (T6), configured checks (T7), either real provider or its mapping (T12 to T15).

## T5: Pull one source: reconcile a provider's answer into the tables and record the outcome
- Depends on: T3, T4
- Risk: med
- Issue: #159

### Description
The heart of storing events safely (scope §3.6 "One pull", "Reconcile rules", "Outcome codes"; D2, D3). A function that pulls one source through a `CalendarProvider` and writes the result. It is called directly by tests here; threads come later.

Delivers in `miles.calendar` (store module):
- One pull in two phases: `provider.pull(window)` with no transaction open, then one short transaction that reconciles and updates `calendar_source`, committed explicitly.
- Every row of the reconcile table: complete calendar (create or rename, update in place on `calendar_id`+`external_key`, add, delete stored events overlapping the window that weren't returned), incomplete calendar untouched, a stored calendar missing from a full list deleted with its events, `ok` versus `partial`, `ProviderError` changing only `last_attempt_at` and `last_outcome`.
- `workspace` set from the source when a calendar row is created (`google` work, `icloud` personal).
- `storage_failed` when the write phase fails: rolled back whole, only the error's class name kept.

Acceptance (all with `FakeCalendarProvider` and a patched `miles.db.base.utc_now`):
- A second pull keeps the row id of a changed event, adds new ones and removes ones that left.
- A complete answer with no events empties that calendar inside the window; events wholly before the window are never touched.
- An error on sign-in, on one calendar, or a `complete: false` calendar removes nothing; status rows say so; `last_success_at` and covered dates move only on full success.
- The same `ical_uid` in two calendars gives two rows.
- A locked database gives `storage_failed`, and marker event text appears in no log or raised error.

### Start prompt
Plan one PR that implements a single pull and its reconcile rules for ML-07 (issue #5). Read `plan/epics/issue-5-calendar/scope.md` §3.3, §3.6 (through "Outcome codes"), §2.4 (engine and session rows), §6.3 items 12, 13 and 15, §6.8 items 39 and 40, NFR 4 and 10.

Key files: `src/miles/db/calendar.py`, `src/miles/db/session.py`, `src/miles/calendar/` (model, window), `tests/fake_calendar.py`, `tests/conftest.py`.

Constraints: takes an `Engine`, a provider, a window and a zone; never calls `load_settings()`. No transaction is open during `provider.pull`. Never log or return a database error's text. Hard delete, no `removed_at` mark. Tests dispose engines before `tmp_path` is removed. Invented data only. `npm run check` must pass.

Not part of this task: threads, one-pull-at-a-time and the stop flag (T8), the scheduler (T9), reading events for a range (T6), status states (T8).

## T6: Events query: the events of a range of local days, in the owner's local time
- Depends on: T3, T4
- Risk: low
- Issue: #160

### Description
The read side later features call (scope §3.10 `GET /events` semantics, §3.4; D7). A service function that takes a session, a start and end local date and a zone, and returns events ready for the API. No route yet.

Delivers in `miles.calendar`:
- The query: timed events that start before the range's end and end after its start (a zero-length event belongs to the instant it starts); all-day events whose dates overlap. Indexed columns only.
- The result shape: `id`, `source`, `workspace`, `calendar_name`, `title`, `location`, `description`, `all_day`, `start`, `end` (local wall-clock time with its offset for timed events, plain dates for all-day), `shows_as`, `response`.
- The fixed order: by start, all-day before timed on the same day, then title, then `id`.
- `today` as the current local date, from `miles.db.base.utc_now` and the zone.

Acceptance, in a named zone that isn't UTC, passing on Linux and Windows:
- Range edges: an event ending exactly at the range's start or starting exactly at its end is excluded; one crossing midnight is in both days' ranges.
- All-day events with an exclusive end land on the right days, including a multi-day one.
- A range that holds a daylight-saving change returns the right offsets on each side.
- The order is identical across repeated calls.

### Start prompt
Plan one PR that adds the events range query for ML-07 (issue #5). Read `plan/epics/issue-5-calendar/scope.md` §3.3, §3.4, §3.10 (the `GET /events` answer and its bullets, and the last paragraph), §6.2, NFR 5, 10 and 11.

Key files: `src/miles/db/calendar.py`, `src/miles/calendar/localtime` and `model`, `src/miles/db/base.py` (`utc_now`, `UTCDateTime`).

Constraints: the function takes a session, local dates and the zone; tests always pass a named `ZoneInfo`. No caching. The 62-day limit and 422 belong to the route, not here. Rows are inserted directly by the tests with invented values. `npm run check` must pass.

Not part of this task: the HTTP route and its validation (T11), status (T8), reconciling (T5).

## T7: Decide at start which sources are configured, without network or provider libraries
- Depends on: T1, T4
- Risk: med
- Issue: #161

### Description
Works out, from the settings and two files, whether each source can be used and what is missing (scope §3.2 "Whether a source is configured"; D4). This is the first server code that reads the private folder, so the folder check is part of it.

Delivers in `miles.calendar`:
- A function from `Settings` to a per-source result: configured or not, `missing` (names only) and `reason` (`missing`, `invalid`, `unsafe_private_dir`).
- iCloud: configured when both settings are set; otherwise `missing` lists the unset variable names.
- Google: `check_private_dir` on the resolved private folder with `find_repo_root()`; the client file at `<private_dir>/secrets/google_oauth_client.json` exists, is JSON with top-level `installed`, `auth_uri` on `accounts.google.com` and `token_uri` exactly `https://oauth2.googleapis.com/token`.
- The fixed paths of the client file and `google_token.json`, and a cheap "has a usable token file" check: present, JSON, scopes exactly the read-only calendar scope (the scope constant lives here, once).

Acceptance:
- Every branch is tested, including `OSError` from the folder check or the read, a non-Desktop client file, foreign endpoints and an unsafe private folder: each gives `not_configured` and never raises.
- With isolated settings both sources are not configured, and no `google*`, `caldav` or `icalendar` module is in `sys.modules` afterwards.
- Marker values for the Apple ID, password and client secret appear in no result, log or error.

### Start prompt
Plan one PR that adds the source configuration check for ML-07 (issue #5). Read `plan/epics/issue-5-calendar/scope.md` §2.3, §3.2, §6.1 item 3, §6.8 item 49, NFR 2, 3 and 13.

Key files: `src/miles/config.py`, `src/miles/privatefiles.py`, `tests/test_privatefiles.py`, `tests/test_calendar_imports.py`, `src/miles/calendar/`.

Constraints: no network call and no provider library import. Never build `find_repo_root() / "private"`; use `settings.private_dir`. Nothing under `<private_dir>/webview`. The check must not be able to stop MILES starting. Tests write invented client files under `tmp_path` only; never open the real `private/` or `.env`. `npm run check` must pass.

Not part of this task: loading credentials or refreshing a token (T13), writing the token (T16), wiring into the app and the status answer (T8).

## T8: Calendar service, one-pull-at-a-time coordinator and app wiring with injectable providers
- Depends on: T5, T7
- Risk: med
- Issue: #162

### Description
Puts the calendar into the running app (scope §3.6 "Coordinator" and "Shutdown", §3.8, §3.10 `state` table). After this, an app built with fake providers can pull on request from code and report status; real providers don't exist yet, so the product builds none.

Delivers:
- Coordinator: owns the providers, runs a pull of the requested sources on one dedicated daemon thread, one source after another, one failure not stopping the next. A request while one runs reports "already running". A stop flag is checked before each source and each write phase.
- Service (the one object on `app.state.calendar`): `status` (both sources always, fixed order, `state` worked out in the order of §3.10 except `signing_in`, plus `pulling`, `window`, `today`, times as local time with offset) and `refresh` (pull every configured source now, returns `started`).
- A provider factory that builds real providers only for configured sources, importing lazily. It returns none for now.
- `create_app(..., calendar_providers=None)`; `CalendarDep` in `src/miles/api/deps.py`; lifespan builds the service after the engine, and on exit sets the stop flag and waits at most 1 second for the pull thread before disposing the engine.
- `tests/conftest.py`: fixtures for an app with fake providers.
- `docs/architecture.md` (background work, `app.state`), README.

Acceptance:
- Two refresh requests while a slow fake pulls start one pull.
- Shutdown with a fake blocked in `pull` returns within the limit and writes nothing.
- Each `state` of §3.10 (except `signing_in`) is reached in a test.
- The existing `app` and `client` fixtures pass unchanged; with isolated settings nothing is built, imported or sent.
- An unexpected error in the pull thread is recorded by class name and never crashes the app.

### Start prompt
Plan one PR that adds the calendar coordinator, service and app wiring for ML-07 (issue #5). Read `plan/epics/issue-5-calendar/scope.md` §2.5, §3.1, §3.6 ("Coordinator", "Shutdown"), §3.8, §3.10 (`GET /status` answer and `state` table), §6.3 items 15 and 16, §6.4 items 19 and 20, §6.8 item 50.

Key files: `src/miles/api/app.py`, `src/miles/api/deps.py`, `src/miles/server.py` (`SHUTDOWN_TIMEOUT`), `tests/conftest.py`, `tests/fake_calendar.py`, `src/miles/calendar/`.

Constraints: check `main` first: another epic may have added a keyword to `create_app` (#93) or `settings` on `app.state` (#109); adapt, don't duplicate. Pulls never run in a request or on the event loop; no `asyncio.to_thread`. Injected providers count as configured sources. The status holds codes and names only. `npm run check` must pass.

Not part of this task: automatic pulling (T9), HTTP routes (T10, T11), sign-in and `signing_in` (T16), real providers (T13, T15).

## T9: Scheduler: pull a source automatically when it is due, and straight after start
- Depends on: T8
- Risk: med
- Issue: #163

### Description
MILES's first background job (scope §3.6 "Scheduler" and "Shutdown"; D5). It makes the calendar stay current while MILES is open, and it changes two statements in `docs/architecture.md`: "no background jobs" and "no outbound calls of its own".

Delivers:
- One asyncio task started by the lifespan that wakes about once a minute, compares `miles.db.base.utc_now` with the stored times and asks the coordinator to pull the due sources. The first check runs as soon as the app has started.
- The due rule: configured, and never succeeded or `last_success_at` at least 1 hour old; and `last_attempt_at` at least 15 minutes old; and the last attempt in this run didn't end in `needs_sign_in` or `auth_failed` (cleared by a manual refresh).
- `create_app(..., calendar_auto_pull=True)`: the test seam that switches it off. The task starts only when a source is configured and the seam allows it.
- Shutdown cancels the task before the pull thread is stopped.
- `docs/architecture.md` "Local only" decision and background work; README.

Acceptance, with a controlled clock and fake providers:
- Each of the three due rules is tested on both sides of its limit; an overdue source is pulled straight after start; a source that just failed isn't retried for 15 minutes; a wrong-password source is tried once per start.
- No second pull starts while one runs.
- An error inside the task is swallowed after recording its class name and the task carries on; it can't stop the app starting.
- With isolated settings (no source configured) no task is started, so every existing `client` test is unaffected.

### Start prompt
Plan one PR that adds the calendar scheduler for ML-07 (issue #5). Read `plan/epics/issue-5-calendar/scope.md` §3.6 ("Scheduler", "Shutdown"), §3.8, §3.14 (scheduling rows), §6.4, §6.8 items 42 and 43, §7.2 "Pulling and time".

Key files: `src/miles/api/app.py`, `src/miles/calendar/` (coordinator, service), `src/miles/db/base.py` (`utc_now`), `tests/conftest.py`, `docs/architecture.md`.

Constraints: standard library only (`asyncio`, `threading`); no `apscheduler`. Compare wall-clock times, never count sleeps. Nothing blocking runs on the event loop. No setting for the interval or for switching it off. Tests don't really sleep for a minute. `npm run check` must pass.

Not part of this task: the coordinator itself (T8), routes (T10), the pull that follows a sign-in (T16).

## T10: HTTP routes GET /api/calendar/status and POST /api/calendar/refresh
- Depends on: T8
- Risk: low
- Issue: #164

### Description
The first calendar routes (scope §3.10). They return codes and names only, never event data, so they need the shared error body but not the `Host` check.

Delivers:
- `src/miles/api/calendar.py` with an `APIRouter` registered in `src/miles/api/router.py`: `GET /status` (200, the §3.10 body) and `POST /refresh` (202, the status body plus `started`).
- The `POST` takes a JSON body (an empty object) and refuses anything that isn't `application/json`, with the MILES error body.
- Pydantic response models; plain `def` routes that only call the service through `CalendarDep`.
- The `src/miles/api/__init__.py` docstring and README.

Acceptance:
- Both sources are always listed in the fixed order, with `missing` and `reason` for `not_configured`.
- `POST /refresh` with fake providers answers `started: true`, then `false` while the pull runs, and `false` when no source is configured.
- A form-encoded or bodiless `POST` is refused and starts nothing.
- Marker values (Apple ID, password, calendar name, event title, a provider's own message) appear in no answer.

### Start prompt
Plan one PR that adds the calendar status and refresh routes for ML-07 (issue #5). Read `plan/epics/issue-5-calendar/scope.md` §2.5, §3.10, §3.12 (error body and `Host` rows), §6.8 item 45, §7.2 "API and UI".

Key files: `src/miles/api/router.py`, `src/miles/api/health.py`, `src/miles/api/deps.py`, `src/miles/api/errors.py` (if on `main`), `tests/conftest.py`, `tests/test_api_imports.py`.

Constraints: **precondition** — the MILES error body (`error_response`, PR #149 / #109) must be on `main`. If `src/miles/api/errors.py` isn't there, answer `PLAN_BLOCKED: waiting for #109`; never write a second error helper. If the `Host` check (#86) is on `main`, tests use `base_url="http://127.0.0.1"`. No route outside `/api`. Routes stay thin. `npm run check` must pass.

Not part of this task: `GET /events` (T11), `POST /google/sign-in` (T16), any frontend.

## T11: HTTP route GET /api/calendar/events
- Depends on: T6, T10
- Risk: high
- Issue: #165

### Description
The route that puts event text behind the API: the first private data MILES serves (scope §3.10, §6.1 item 4). Kept alone and small because of that. It is what #73, #18, #44 and #13 will read.

Delivers:
- `GET /api/calendar/events?start=YYYY-MM-DD&end=YYYY-MM-DD` in `src/miles/api/calendar.py`: 200 with `today`, `start`, `end` and `events` exactly as §3.10 shows, from the T6 query with the computer's zone.
- 422 in the MILES error body when a date is missing or not a real date, `end` isn't after `start`, or the range is over 62 days. The answer never repeats what was sent.

Acceptance:
- With fake providers and a pull, the answer holds the invented events with local times and offsets; an all-day event has plain dates and an exclusive end.
- Each 422 case is tested; 62 days passes and 63 fails.
- A request with a foreign `Host` header gets no event data.
- A database error answers without its text or any stored value.
- The summary's manual table has a `cli` row for the route against a temporary database.

### Start prompt
Plan one PR that adds `GET /api/calendar/events` for ML-07 (issue #5). Read `plan/epics/issue-5-calendar/scope.md` §3.4, §3.10, §3.12, §6.1 items 4 and 5, §6.8 item 45, NFR 2.

Key files: `src/miles/api/calendar.py`, `src/miles/api/errors.py`, `src/miles/api/app.py` (the `Host` middleware), `src/miles/calendar/` (the events query), `tests/conftest.py`.

Constraints: **precondition** — the `Host` check (PR #126 / #86) must be on `main`, as well as the error body. If the app still answers a request with a foreign `Host`, answer `PLAN_BLOCKED: waiting for #86`; this epic doesn't add the check itself. The route is a plain `def` and holds no logic beyond validation and the call. Event text is returned as plain strings, as stored. Tests use `base_url="http://127.0.0.1"` and invented events only. `npm run check` must pass.

Not part of this task: the query's own rules (T6), status and refresh (T10), the fake start script (T17), the UI.

## T12: Google: map calendar and event JSON to pulled events (pure, no library)
- Depends on: T4
- Risk: low
- Issue: #166

### Description
The Google normaliser as pure functions over JSON dictionaries (scope §3.5 "Google" mapping, "What a provider drops", §3.4; D6, D7). Split from the transport so every mapping rule is tested without credentials, sessions or `google.*`.

Delivers in `src/miles/calendar/google` (a module that imports no Google library):
- One `events.list` item to a `PulledEvent` or nothing: `start.date`/`end.date` all-day (end already exclusive); `start.dateTime` timed, converted to UTC; `transparency: "transparent"` gives `free`, else `busy`; `status: "cancelled"` and `eventType: "workingLocation"` dropped; the `self: true` attendee gives `response`, `declined` drops the event, no such entry gives `none`; `external_key` from `id`, `series_key` from `recurringEventId`, `ical_uid` from `iCalUID`; a missing `summary` gives an empty title.
- One `calendarList` entry to the calendar's `external_id` and `name`.
- The awkward-time rules of §3.4 and the shared text repair.

Acceptance, on hand-written JSON with invented names:
- Each mapping and drop rule has a test, including birthdays, focus time and out-of-office entries kept as ordinary events with Google's own busy or free mark.
- A timed event with no end ends when it starts; an all-day end not after the start gives one day; overlong text is cut and control characters removed.
- An item that can't be read at all is reported so the caller can mark the answer `rejected`, never guessed at.
- No Google module is imported by this module (pinned in `tests/test_calendar_imports.py`).

### Start prompt
Plan one PR that adds the Google event mapping for ML-07 (issue #5). Read `plan/epics/issue-5-calendar/scope.md` §2.7 ("Google behaviour"), §3.3, §3.4, §3.5 ("What a provider drops", "Google"), §6.2, §7.2 "What is pulled and stored".

Key files: `src/miles/calendar/` (model, localtime, text repair), `tests/test_calendar_imports.py`.

Constraints: pure functions; the zone is a parameter. Nothing about attendees other than the owner's own entry is read or kept. Test JSON is written by hand with invented values; never copy a real calendar answer. `npm run check` must pass.

Not part of this task: credentials, the session, paging, request parameters and error categories (T13), iCloud (T14, T15).

## T13: Google provider: read-only authorised GET calls, paging, token refresh and the read-only guards
- Depends on: T8, T12
- Risk: med
- Issue: #167

### Description
The real Google source (scope §3.5 "Google" and "Library logging", §3.2 token rules, §3.9; D9, D10). Once merged, a configured MILES with a token file would call Google; no token can exist until the sign-in (T16), so it first works end to end there.

Delivers:
- One module that is the only importer of `google.*`: loads credentials from the token file with the single read-only scope, refreshes when needed and rewrites the token with `write_bytes_atomic` after the folder check. A refused refresh or an unusable token is `needs_sign_in`.
- A session wrapper that offers `GET` only, to `https://www.googleapis.com/calendar/v3` only, with a timeout of at most 30 seconds. The provider takes the session by injection.
- `calendarList.list` (all pages) and `events.list` per calendar with `singleEvents=true`, `timeMin`, `timeMax`, `showDeleted=false`, `maxAttendees=1` and a `fields` list; paging until `nextPageToken` is absent. A calendar that fails comes back `complete: false` with no events.
- Every library error becomes `ProviderError` with a category and class name only. Library loggers held at `WARNING`.
- The factory builds it when Google is configured. Import pins updated.

Acceptance (fake session with invented JSON that fails on any other method or host):
- A short page with a token continues; a failure on the second page marks only that calendar incomplete; a failed calendar list raises.
- 401 or a refused refresh gives `needs_sign_in`; timeout, 5xx and 429 give `unreachable`; other refusals give `rejected`.
- A guard test fails if any scope string other than the constant appears under `src/miles/calendar`.
- Marker tokens and the client secret appear in no log, error or status. With Google not configured, no `google` module is imported.

### Start prompt
Plan one PR that adds the Google Calendar provider for ML-07 (issue #5). Read `plan/epics/issue-5-calendar/scope.md` §2.7 ("Google behaviour"), §3.2 (last paragraph), §3.5 ("Contract", "Google", "Library logging"), §3.9, §6.1 items 2, 3 and 6, §6.8 items 34 and 48, NFR 1 to 3.

Key files: `src/miles/calendar/google*` (the mapping), the configuration check and factory, `src/miles/privatefiles.py`, `src/miles/ai/client.py` (the error pattern), `tests/test_calendar_imports.py`.

Constraints: no `google-api-python-client`, no sync token. Never keep, log or show the library's exception. No test loads a real token or reaches the network. `os.replace` failing on Windows is reported, not fatal. `npm run check` must pass.

Not part of this task: the consent flow and writing the first token (T16), mapping rules (T12), the scheduler (T9).

## T14: iCloud: turn iCalendar text into pulled events, with repeats expanded (pure)
- Depends on: T4
- Risk: low
- Issue: #168

### Description
The iCloud normaliser as a pure function from iCalendar text to `PulledEvent`s (scope §3.5 "iCloud" pure part and mapping, §3.4; D6, D7). All parsing lives here so the gateway can stay thin (§6.8 item 35).

Delivers in `src/miles/calendar/icloud` (the only importer of `icalendar` and `recurring_ical_events`; no `caldav`):
- Expansion of repeating events inside the window, including moved and removed occurrences.
- Mapping: a date `DTSTART` gives an all-day event (`DTEND` exclusive); `TRANSP:TRANSPARENT` gives `free`; `STATUS:CANCELLED` dropped; an `ATTENDEE` whose address equals the given Apple ID, ignoring case, gives `response` from `PARTSTAT`, `DECLINED` drops the event, none gives `none`; `external_key` is the `UID` for a single event and `UID` plus the occurrence's original start in UTC for an occurrence; `series_key` is the `UID` of a repeating event; `ical_uid` is the `UID`; `VTODO` not read.
- The §3.4 rules: floating times read in the owner's zone; an unknown zone name uses the file's own zone definition, else the owner's zone; missing or bad ends; and the shared text repair.

Acceptance, on iCalendar text built in the tests with invented values, in a named zone:
- A weekly event across a daylight-saving change keeps its wall-clock time; a moved and a removed occurrence are right; an endless repeat gives only occurrences inside the window.
- Each occurrence of a series has a distinct `external_key` and the same `series_key`.
- Every mapping and drop rule has a test, including an Outlook-style unknown zone and a floating time (no naive time ever reaches the result).
- Text that can't be parsed is reported for the caller to mark, not raised as a library error.
- Import pins updated in `tests/test_calendar_imports.py`.

### Start prompt
Plan one PR that adds the iCalendar parsing and expansion for ML-07 (issue #5). Read `plan/epics/issue-5-calendar/scope.md` §2.7 ("Event data shapes", "Time zones"), §3.3, §3.4, §3.5 ("What a provider drops", "iCloud"), §6.2, §6.8 items 37 and 38.

Key files: `src/miles/calendar/` (model, localtime, text repair), `tests/test_calendar_imports.py`.

Constraints: pure: the Apple ID, window and zone are parameters; no network, no settings, no `caldav`. The Apple ID is never logged or put in an error. Tests name their zone and pass on Linux and Windows. Never commit text copied from a real calendar. `npm run check` must pass.

Not part of this task: fetching anything, the host rule, error categories (T15), Google (T12, T13).

## T15: iCloud provider: the read-only CalDAV gateway, wired into the app
- Depends on: T8, T14
- Risk: high
- Issue: #169

### Description
The first code that sends a real credential off the machine: with both iCloud settings present, MILES signs in to iCloud with the app-specific password and reads the calendars (scope §3.5 "iCloud" gateway and "Library logging", §3.9; D9, D10). An app password isn't limited to reading, so only this code keeps iCloud read-only. Kept as thin as possible.

Delivers:
- A gateway module, the only importer of `caldav`: builds the client with the explicit address `https://caldav.icloud.com`, username and password (never the library's helpers that read environment variables or a config file); lists the calendars that hold events; fetches one calendar's events overlapping the window as iCalendar text. Reading only.
- It refuses to send anything to a host that isn't `icloud.com` or a subdomain over HTTPS, removes `PYTHON_CALDAV_COMMDUMP` from the environment before any request, and uses a timeout of at most 30 seconds.
- The provider: gateway plus the T14 parser; `auth_failed`, `unreachable` and `rejected` categories with class name only; a failing calendar comes back `complete: false`. Library loggers at `WARNING`.
- The factory builds it when iCloud is configured. Import pins updated.
- `docs/TODO.md`: what of the host rule the library gives no hook for, and the proxy and `.netrc` note.

Acceptance (stand-in client that records every call and fails on a write):
- A guard test reads the gateway's source and fails on any writing or deleting method (`save`, `save_event`, `add_event`, `delete`, `put`, `set_properties`, `make_calendar`).
- An address on another host or over plain HTTP is refused before use.
- Refused sign-in gives `auth_failed`; one failing calendar doesn't fail the source.
- Marker username and password appear in no log, error or status. With iCloud not configured, `caldav` is never imported.
- An owner-run row (real credentials) is listed; it doesn't block merging.

### Start prompt
Plan one PR that adds the iCloud CalDAV provider for ML-07 (issue #5). Read `plan/epics/issue-5-calendar/scope.md` §2.7 ("iCloud behaviour"), §3.5 ("Contract", "iCloud", "Library logging"), §3.9, §6.1 items 2 and 6, §6.8 items 34 to 36, 43 and 48, NFR 1 to 3.

Key files: `src/miles/calendar/icloud*` (the parser), the configuration check and factory, `src/miles/ai/client.py` (the error pattern), `tests/test_calendar_imports.py`, `docs/TODO.md`.

Constraints: no parsing in the gateway. Never keep, log or show the library's exception. No test reaches the network (the suite guard enforces it) or uses a real account. No `UID` search (iCloud answers 412). `npm run check` must pass.

Not part of this task: parsing and expansion (T14), the scheduler's rule for `auth_failed` (T9), the setup guide's final text (T23).

## T16: Google sign-in: the owner-started consent flow, the token file and POST /api/calendar/google/sign-in
- Depends on: T10, T13
- Risk: high
- Issue: #170

### Description
Makes Google usable end to end (scope §3.7, §3.10; D8). It opens the default browser, opens a temporary loopback port, and writes a full credential (refresh token and client secret) into the private folder, so it stands alone.

Delivers:
- Service: start the installed-app flow on a daemon thread with the read-only scope only, offline access, forced consent prompt, a loopback listener on a system-chosen free port, the browser opened, no address printed, and a 5-minute limit. The flow sits behind a small injectable function.
- State: `signing_in` while it waits (a second start does nothing new); on success the token is written with `write_bytes_atomic` after `check_private_dir`, and a pull of Google starts at once; on timeout, refusal or any error back to `needs_sign_in` with `sign_in_failed` true until the next attempt.
- `POST /api/calendar/google/sign-in`: 202 with the status body when started or already running; 409 `calendar_not_configured` when Google isn't configured; JSON body only.
- The real flow function lives in the Google module (still the only importer of `google_auth_oauthlib`).

Acceptance (fake flow that succeeds, times out or fails):
- Success writes the token and starts one Google pull; the scheduler's stop on `needs_sign_in` is cleared.
- Timeout and failure leave no thread waiting and no token file; `sign_in_failed` is reported, then cleared by the next attempt.
- A double start runs one flow. Shutdown during a waiting flow doesn't hang.
- No test opens a browser or a listener. Nothing opens a browser unless the route is called.
- A token is never written into an unsafe private folder. Marker token text appears in no log or answer.
- Owner-run rows (real consent) are listed; they don't block merging.

### Start prompt
Plan one PR that adds the Google sign-in for ML-07 (issue #5). Read `plan/epics/issue-5-calendar/scope.md` §2.7 ("Google behaviour", first three bullets), §3.2 (last paragraph), §3.7, §3.10 (the route and `state` tables), §3.14 (sign-in row), §6.5, §6.8 items 44 and 45, NFR 2 and 3.

Key files: `src/miles/calendar/` (service, coordinator, Google module, configuration paths), `src/miles/api/calendar.py`, `src/miles/privatefiles.py`, `tests/conftest.py`.

Constraints: no route outside `/api`; the callback is the library's own temporary listener. The library's `run_local_server` has no timeout and prints the address by default: both must be handled. The token is never logged, returned or copied. `npm run check` must pass.

Not part of this task: the button in the UI (T22), the setup guide's step 5 (T23), Gmail (#84).

## T17: Fake-provider start script for manual checks and screenshots
- Depends on: T11
- Risk: low
- Issue: #171

### Description
There is no way to see the calendar with data and without credentials (scope §3.13 "Fake-provider start", §2.9). This script gives `/verify` rows and UI screenshots a real server with invented events. It is outside the product.

Delivers:
- A small script (for example `tests/manual/serve_fake_calendar.py`) that starts the real server through `create_app(..., calendar_providers=[...])` with two fake providers holding a fixed set of invented events placed around today: timed, all-day, multi-day, one crossing midnight, a free one, a tentative one, an unanswered one, a long title, an empty title, and both workspaces.
- It refuses to start unless `MILES_DB_PATH` and `MILES_PRIVATE_DIR` are both set.
- "Local verification setup" in `docs/TESTING_AND_EVALUATION.md`: the command to start it on a temporary folder.

Acceptance:
- A test starts it without the two variables and gets a refusal that names them.
- A test (or `cli` row) starts it on a temporary folder, calls `POST /api/calendar/refresh`, then `GET /api/calendar/events` for this week, and sees the invented events.
- The script is not importable from `src/` and adds no product option.

### Start prompt
Plan one PR that adds a fake-provider start script for ML-07 (issue #5). Read `plan/epics/issue-5-calendar/scope.md` §2.9, §3.8, §3.12 (fake start script row), §3.13 ("Fakes and data", "Fake-provider start"), §6.4 item 20.

Key files: `tests/fake_calendar.py`, `src/miles/api/app.py`, `src/miles/server.py`, `docs/TESTING_AND_EVALUATION.md` ("Local verification setup"), `tests/test_cli.py` (how child processes are started in tests).

Constraints: check `main` first: if #103's fake-Claude start script exists, follow its place and shape. No fake mode, flag or setting in the product. Never run against the real database or private folder. Invented events only, dated relative to today so they always show. `npm run check` must pass.

Not part of this task: any UI, the manual test section's rows (T23), a sign-in fake beyond what the status needs.

## T18: Frontend calendar API client and pure date helpers
- Depends on: none
- Risk: low
- Issue: #172

### Description
The non-visual frontend base (scope §3.4 frontend rules, §3.11 "Data flow" first sentence and the query-string rules). Nothing is shown yet, so it can be built while the backend is.

Delivers:
- `frontend/src/api/calendar.ts`: hand-written `snake_case` types for the `GET /events` and `GET /status` answers exactly as scope §3.10, and the four calls through `apiFetch` (`getEvents`, `getStatus`, `refresh`, `signInToGoogle`; the two `POST`s send `{}` as JSON).
- A pure helper module working on year, month and day numbers only: parse and format `YYYY-MM-DD`, validate a real date, add days, the Monday-to-Sunday week holding a date, previous and next for day and week, the headings ("31 March to 6 April 2031", "Tuesday 1 April 2031"), read the date and `HH:MM` out of an ISO local time string, and read `view` and `date` from a query string with the defaults (week holding `today`; unknown `view` or bad `date` falls back).
- Splitting events onto days: an all-day event on every day it covers (exclusive end), a timed event on each day it touches with the "until HH:MM" case on later days, in the API's order.

Acceptance:
- Helper tests cover month and year ends, leap years, a week crossing a year boundary and bad input.
- No helper builds a JavaScript `Date` from an event time or date string; the tests give the same result whatever the machine's zone.
- The two `POST` calls work with a 202 JSON answer.

### Start prompt
Plan one PR that adds the calendar API client and date helpers for ML-07 (issue #5). Read `plan/epics/issue-5-calendar/scope.md` §2.6, §3.4, §3.10 (both answers), §3.11 (first paragraph, "Spanning events", "Data flow"), §6.2 item 9, §6.8 item 51.

Key files: `frontend/src/api/client.ts`, `frontend/src/api/health.ts`, `frontend/src/api/client.test.ts`.

Constraints: no new dependency; `frontend/package-lock.json` stays out of the diff. vitest globals are off. The types are copied from the scope by hand; the backend routes may not be merged yet and aren't needed. No component, no styles, no registry change. `npm run check` must pass.

Not part of this task: the section and views (T19, T20), polling and source states (T21).

## T19: Calendar section with the week view
- Depends on: T17, T18
- Risk: med
- Issue: #173

### Description
The first visible slice: a Calendar section that shows the week as time-ordered lists (scope §3.11; D1). The look is a proposal, since no approved design covers a calendar.

Delivers:
- The section at `/calendar`, added to `frontend/src/sections/registry.ts` after the existing ones, wrapped in an error boundary with a plain message and a reload link.
- It reads `view` and `date` from the query string (week only for now), loads the events for that week following the `Home.tsx` pattern, and keeps the last events on screen with a line when a reload fails.
- The Michroma week heading, then seven day groups Monday to Sunday: a heading per day (today's says "today" and is in main text, others muted), all-day events first with `all day`, then timed events with the start time, "No events" for an empty day. Real lists and headings.
- Event rows: muted JetBrains Mono time, title in Geist ("(no title)" when empty), marks `work` or `personal`, `free` (muted title), `tentative`, `not answered`; spanning events as scope §3.11; a long title cut to two lines.
- Seven columns at 1100px or wider, stacked below; no sideways scroll at 800 x 600.
- Shared styles unless `main` has them: outline and line tokens, list rows with dividers.
- `docs/design.md` "Calendar (proposed in #5, not yet confirmed by the owner)"; `docs/TODO.md` "Owner to confirm the look of Calendar"; `docs/TESTING_AND_EVALUATION.md` section 9 for the new link.

Acceptance:
- Tests with stubbed `fetch` cover the groups, marks, spanning events, the empty day, the failed reload line and the error boundary. "registers only Home" in `App.test.tsx` is changed on purpose.
- Event text is rendered as text, never HTML. No raw colour, no extra accent colour.
- The PR has screenshots at 1280 x 800 and 800 x 600 taken with the fake-provider script, and `browser` rows that use it.

### Start prompt
Plan one PR that adds the Calendar section and week view for ML-07 (issue #5). Read `plan/epics/issue-5-calendar/scope.md` §2.6 (all, including the design rules), §3.11, §3.12, §6.6, NFR 7 and 8, and `docs/design.md`.

Key files: `frontend/src/sections/registry.ts`, `frontend/src/sections/Home.tsx`, `frontend/src/App.test.tsx`, `frontend/src/styles.css`, `frontend/src/api/calendar.ts` and the date helpers, `docs/design.md`.

Constraints: check `main` first for tokens, list styles or an error boundary from #116, #104 or #117 and use them. Lists, not an hour grid. The browser never converts a time or works out "today". No new dependency. Descriptions aren't shown. `npm run check` must pass.

Not part of this task: the buttons, keys and day view (T20), source lines, refresh and polling (T21), sign-in (T22).

## T20: Day view, the view and date controls, and single-key navigation
- Depends on: T19
- Risk: low
- Issue: #174

### Description
Makes the calendar navigable from the keyboard (scope §3.11 "Controls", "Day view", "Keyboard"; D11, hard rule 7).

Delivers:
- Day view (`?view=day&date=...`): one day group with start and end time, title, location, calendar name and workspace for each event, nothing cut off; the Michroma day heading.
- One row of outlined buttons in lower-case JetBrains Mono: `day`, `week` (current one `aria-pressed`), `previous`, `today`, `next`, each changing the query string.
- Each week day's heading becomes a link to that day's day view.
- Keys while focus is inside the section, not in a text field and with no modifier held: `d`, `w`, `t`, `p`, `n`. Hints beside the button labels.
- Changing the range keeps focus where it was; a polite status region that stays mounted announces the new range.
- The outlined button style unless `main` has one (1px outline, no fill, 12px radius, 52px high, at least 44px), recorded in `docs/design.md`.
- `docs/TODO.md`: the keys to register in #49's action registry.

Acceptance (`user-event`, keyboard only):
- Every control is reachable by Tab and works with Enter or Space; each key does its action; a key with Ctrl, Alt or Meta held does nothing.
- Tab then Enter on a day heading opens that day; `t` returns to the range holding `today` from the API.
- Previous and next move by a day or a week across a month and a year end; the query string can be reloaded to the same view.
- Focus is still on the pressed button after the data reloads, and the status region announced the range.
- Screenshots of both views at 1280 x 800 and 800 x 600 with the fake-provider script.

### Start prompt
Plan one PR that adds the day view, controls and keys to the Calendar section for ML-07 (issue #5). Read `plan/epics/issue-5-calendar/scope.md` §2.6 (design rules), §3.11 ("Controls", "Week view", "Day view", "Keyboard"), §6.6 item 27, §6.8 item 46, NFR 6 to 8, and `docs/design.md`.

Key files: the Calendar section files from T19, the date helpers, `frontend/src/styles.css`, `docs/design.md`, `docs/TODO.md`.

Constraints: check `main` first for an outlined button from #116 or #104 and use it. No global shortcut; keys are handled inside the section. Leave the bottom of the screen free for #49. No new dependency. `npm run check` must pass.

Not part of this task: the `refresh` button and `r` key, source lines and polling (T21), sign-in (T22).

## T21: Source status lines, refresh, polling and the freshness messages
- Depends on: T20
- Risk: low
- Issue: #175

### Description
Makes the section honest about what it shows and lets the owner pull on demand (scope §3.11 "Source line", "Outside the window", "Nothing connected", "Data flow"; NFR 9).

Delivers:
- The status loaded with the events. One line per source in muted JetBrains Mono (`work · google · updated 08:12`, with the date when more than a day old), or the wording for each `state`; the attention colour for any state other than `ok`, `never_pulled` while a pull runs, or `signing_in`. `not_configured` names what is missing and points to `docs/setup/calendar-credentials.md`.
- The `refresh` button (the main action, highlight outline) and the `r` key: `POST /refresh`.
- Polling: the status every 2 seconds while `pulling` is true or a source is `signing_in`, then the events again; a reload when the tab becomes visible or focused, and every 5 minutes while visible.
- One muted line when part of the shown range is outside every source's covered dates.
- When both sources are `not_configured`, a card in place of the lists naming what is missing for each.
- Pull results announced in the status region.

Acceptance (stubbed `fetch`, fake timers):
- Each `state`'s wording and colour rule is tested, including `sign_in_failed` and `partial`.
- `r` and the button start one refresh; the lists update when `pulling` goes false; focus stays put.
- Timers stop when the section unmounts or the tab is hidden; a new `today` from the API moves the default week.
- The outside-window line and the nothing-connected card appear only in their cases.
- A `browser` row uses the fake-provider script: press `r`, see the update time change.

### Start prompt
Plan one PR that adds source status, refresh and polling to the Calendar section for ML-07 (issue #5). Read `plan/epics/issue-5-calendar/scope.md` §3.10 (`GET /status` answer and `state` table), §3.11 ("Source line", "Outside the window", "Nothing connected", "Keyboard", "Data flow"), §6.6 items 28 and 29, NFR 8 and 9.

Key files: the Calendar section files, `frontend/src/api/calendar.ts`, `frontend/src/styles.css`, `docs/design.md`.

Constraints: states come from 200 answers; don't change `ApiError`. The wording for each code lives in the frontend; the status never carries a message. `--color-attention` only for the unhealthy states. Times are read from the text, never converted. No new dependency. `npm run check` must pass.

Not part of this task: the **sign in to google** button (T22); `needs_sign_in` shows its wording only.

## T22: The "sign in to google" button in the Calendar section
- Depends on: T16, T21
- Risk: low
- Issue: #176

### Description
The one-key-press consent start where the message appears (scope §3.7 steps 1, 3 and 5, §3.11 "Source line"; outcome 5).

Delivers:
- An outlined **sign in to google** button on Google's source line whenever its state is `needs_sign_in`. Pressing it sends `POST /api/calendar/google/sign-in`.
- While the state is `signing_in`: the waiting wording, the button disabled or replaced, and the existing 2-second status polling running until it ends.
- When `sign_in_failed` is true: "the sign-in didn't finish, try again" beside the button.
- A 409 (`calendar_not_configured`) leaves the section showing the status it then loads.
- `docs/design.md` for the new state wording if it adds any.

Acceptance (stubbed `fetch`, fake timers, keyboard only):
- The button appears only for `needs_sign_in`; Tab and Enter start one request; a second press while `signing_in` sends nothing.
- From `signing_in` to `ok`, the events load by themselves; from `signing_in` back to `needs_sign_in` with `sign_in_failed`, the retry line shows.
- Focus isn't lost when the button is replaced by the waiting wording.
- An owner-run `human` row (real consent) is listed; it doesn't block merging.

### Start prompt
Plan one PR that adds the Google sign-in button to the Calendar section for ML-07 (issue #5). Read `plan/epics/issue-5-calendar/scope.md` §3.7, §3.10 (`POST /google/sign-in`, `state` table), §3.11 ("Source line", "Data flow"), §6.5, NFR 6.

Key files: the Calendar section files, `frontend/src/api/calendar.ts` (`signInToGoogle`).

Constraints: the page never opens the consent address itself; the server opens the browser. No new polling mechanism: reuse the one from T21. No single-key shortcut for sign-in. No new dependency. `npm run check` must pass.

Not part of this task: the backend flow (T16), the setup guide (T23).

## T23: Closing: manual test section, owner checks, final setup guide and the follow-up issue for calendar rules
- Depends on: T9, T15, T22
- Risk: med
- Issue: #177

### Description
Finishes the epic's documents and opens the follow-up the issue requires (scope §2.12, §3.13 "Manual section", "Documents", "Follow-up issue"; D13). No product code.

Delivers:
- `docs/TESTING_AND_EVALUATION.md`: a new section at the next free number with its "Contents" line: `browser`, `cli` and `human` rows for the section using the fake-provider script, plus the owner-run rows that need real credentials, clearly marked as not run by the pipeline (the full list in scope §3.13).
- `docs/TODO.md`: "Owner checks once the calendar credentials exist" with the same list; entries this epic settled are closed; the known gaps (iCloud declined-invite matching, the host rule, proxy and `.netrc`, #16 needing a zone setting, the keys for #49) are present once each.
- `docs/setup/calendar-credentials.md`: step 5 rewritten (open Calendar in MILES and press the button), the 7-day expiry note for an External "Testing" consent screen, status still "deferred".
- A last pass over `docs/architecture.md`, `README.md` and `docs/design.md` against scope §2.12, fixing only what the earlier tasks left out.
- One GitHub issue for calendar rules and protected time, with `Depends on:` #7 and Phase 0 #1, saying what this epic stored for it (`series_key`, `shows_as`, `workspace`, stable rows) and what it left out.

Acceptance:
- Every row of scope §1.3 (D1 to D13) maps to a test or a manual row named in the new section.
- The follow-up issue exists, its number is in the PR, and it holds no personal data.
- `ruff format --check` passes on the Markdown's Python blocks; `npm run check` passes.

### Start prompt
Plan one PR that closes ML-07 (issue #5): documents and the follow-up issue. Read `plan/epics/issue-5-calendar/scope.md` §1.3, §2.10, §2.12, §3.13, §5, §6.8, §7.3, then the docs named there as they stand on `main`.

Key files: `docs/TESTING_AND_EVALUATION.md`, `docs/TODO.md`, `docs/setup/calendar-credentials.md`, `docs/architecture.md`, `README.md`, `docs/design.md`.

Constraints: don't edit `plan/MASTER_PLAN.md` (the planning session records the new issue there) or `.claude/`. Check for an existing follow-up issue before opening one; open exactly one, with a `Depends on:` first line. Every example value is invented; nothing from `private/` or `.env`. Describe what was actually built: read the merged code, not only the scope. Owner-run rows don't block merging.

Not part of this task: any code change, setting up real credentials, any calendar rule or protected-time design.
