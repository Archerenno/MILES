# ML-07 Calendar (read-only pull): Scope

Source: GitHub issue #5 "ML-07: Calendar (read-only pull)" (`Depends on: #24, #30`, both merged). Milestone M1.

> This file is public. Every example value in it is invented. Nothing under `private/` or `.env` was read to write it, and no calendar was contacted.

Code facts were first read from `origin/main` at `d2b2549` on 2026-12-14, and rechecked against `origin/main` at `3efc81a` on 2026-12-18; sections 2 and 6 describe `3efc81a`. Points marked **(probed)** were checked on 2026-12-14 by running the packages in a throwaway copy with invented data, and weren't run again. Points marked **(library)** were read in a package's source or PyPI metadata. Points marked **(docs)** come from Google's public documentation. Points marked **(unmerged)** come from open PRs or task issues and can still change. Paths are relative to the repo root.

Owner decisions come from the issue, from `plan/MASTER_PLAN.md` on the `planning/session-2` branch (the newer statement of intent), and from the answers of 2026-12-18 listed in §7.1.

## 1. Problem and outcome

### 1.1 Problem

The owner's time is fixed by two calendars: Google Calendar for work (ARRO) and iCloud Calendar for personal life. MILES can't see either. So MILES can't answer "what's on today", the daily plan agent (#18) can't plan around meetings, the voice assistant (#73) has to say it can't see the calendar, and the owner keeps opening two other apps to check one day. Every later feature that plans or enforces time (#7, #13, #18, #44, #73) needs the events inside MILES first.

### 1.2 Outcome

When this epic is done:

1. **Both calendars are in MILES.** With credentials set up, MILES pulls every calendar of the Google account and of the iCloud account into its own database: from one month back to six months ahead, read-only. Each event is tagged with its source (`google` or `icloud`) and its workspace (`work` or `personal`).
2. **It stays current by itself.** While MILES is open, each source is pulled again once its last good pull is an hour old, and straight after start if it's already that old. This meets "at least daily" whenever MILES is opened that day. Nothing runs while MILES is closed.
3. **Refresh on demand.** One key press in the Calendar section (or one `POST`) pulls both sources now.
4. **Day and week views.** A new Calendar section shows a week (Monday to Sunday) or a single day, with all-day events, events marked "free", work and personal told apart, and the time each source was last updated. Everything works from the keyboard.
5. **One-step Google sign-in.** The owner starts the Google consent from the Calendar section with one key press. The browser opens, the owner agrees, and the first pull starts by itself. When the sign-in expires, the same button appears again.
6. **Missing or broken credentials never stop MILES.** A source without its secrets is switched off with a message that names what is missing. A source that fails keeps its last good events, shows that they're old, and doesn't affect the other source.
7. **An API for later features.** `GET /api/calendar/events` and `GET /api/calendar/status` give #73, #18, #44 and #13 the events of any range of days and whether each source is available.
8. **Stored for rules later.** Each event has a stable row, a series key for repeating events, its busy or free mark and its workspace, so that calendar rules and protected time can refer to events. A follow-up issue for those rules is opened as part of this epic.

### 1.3 How anyone can tell it works

| # | Observable | How it is checked |
|---|---|---|
| D1 | With two fake providers holding invented events, a pull stores them, and the week view shows them on the right local days | Backend tests, frontend tests with stubbed `fetch`, and `/verify` browser rows against the fake-provider start script (§3.13) |
| D2 | A second pull updates changed events in place (same row id), adds new ones and removes ones that left the source | Backend tests |
| D3 | A failed or partial answer removes nothing, and the status says so | Backend tests with a fake provider that fails on the second page, on one calendar, and on sign-in |
| D4 | With no secrets, MILES starts, both sources report `not_configured` naming what is missing, no calendar library is loaded and no request leaves the machine | Backend tests and a `/verify` row |
| D5 | A source is pulled when its last success is an hour old, straight after start when overdue, and never twice at once | Scheduler tests with a controlled clock |
| D6 | Declined invites, cancelled events and Google working-location entries aren't stored. "Free" events are stored and shown with a `free` mark | Normaliser tests on invented Google JSON and invented iCalendar text |
| D7 | All-day events, events crossing midnight, daylight-saving changes and repeating events land on the right days in a zone that isn't UTC | Backend tests with a fixed named zone, run on CI (Linux, UTC) and on Windows |
| D8 | The Google sign-in can be started, finishes, times out and fails without hanging a thread or opening a browser unasked | Tests with a fake consent flow |
| D9 | Nothing can write to a calendar: Google is asked only for the read-only scope and only with `GET`, and no CalDAV write method is called or even referenced | Guard tests (§3.9) |
| D10 | No secret, token, address or event text reaches a log, an error answer or the status answer | Tests that plant marker values and search the outputs |
| D11 | Every Calendar action works with the keyboard alone | Frontend tests with `user-event` |
| D12 | `npm run check` and CI pass with mocks only | CI |
| D13 | With real credentials, both calendars are pulled and show in the week view | **Owner-run rows only** (§3.13). They can't be run by the pipeline and don't block merging |

"Done when" in the issue ("with credentials configured, both calendars are pulled daily and on demand, and events show in the week view; CI passes using mocks") is met by D1 to D12 under mocks, and confirmed by the owner through D13 once the credentials exist.

## 2. Codebase context and integration points

### 2.1 What exists today

`origin/main` (`3efc81a`) is the finished core platform (ML-01) plus the first parts of two other epics:

- Settings, SQLite storage, Alembic migrations, one API route (`GET /api/health`), serving of the built UI, `miles serve`, the desktop window (bare `miles`, `src/miles/desktop.py`) and a React shell with one section (Home).
- `miles.ai`, the first **service package**: a price table and a Claude client wrapper. Nothing calls it yet.
- `miles.privatefiles`: the shared private-folder check and atomic file write.
- The first real tables: ML-02's four systems tables in `src/miles/db/systems.py`, with Alembic revision `7029ccf01790`.
- `docs/architecture.md`, which states the dependency rule, where code goes and the conventions. Read it before the README's "Backend conventions" and "Frontend conventions", which hold the fine detail.
- A separate one-off import package, `miles.extract`, isn't connected to the app.

A search of `origin/main` confirms that none of these exist:

- **Calendar:** any calendar, provider, OAuth, CalDAV or iCalendar code. The only trace outside the planning docs is the setup guide, `docs/setup/calendar-credentials.md`.
- **Backend:** any route besides health, any route that writes, any outgoing network request that actually runs (`miles.ai.client` can call Claude, but nothing calls it), any background job or scheduler (the only thread is the desktop window's server thread), any time zone handling beyond UTC storage, any reading or writing of `private_dir` by the server (only the desktop window's temporary folder and `miles.extract` use it), any logging setup of MILES's own, any object on `app.state` besides the engine.
- **Frontend:** any button, form, grid, dialog or shared component, any date handling, any data-fetching or date library, any polling, any error boundary. The frontend hasn't changed since `d2b2549`.

### 2.2 What the issue fixes

These are given, not open to design:

- Google OAuth client (Desktop app type) at `private/secrets/google_oauth_client.json`, supplied by the owner. The token file `private/secrets/google_token.json` is written by MILES on first consent.
- `MILES_ICLOUD_USERNAME` and `MILES_ICLOUD_APP_PASSWORD` in `.env`, also added to `.env.example` with empty values.
- The only Google scope is `https://www.googleapis.com/auth/calendar.readonly`. iCloud is CalDAV at `https://caldav.icloud.com`.
- A missing secret disables that provider with a clear message, and the app still runs.
- Events are stored locally and tagged by source and by workspace (work or personal). The issue pairs Google with work and iCloud with personal.
- Pull at least daily, plus a manual refresh. Day and week views.
- Tests use mocked providers. The owner hasn't created the credentials, so nothing can be checked against a real account during the build.
- Nothing is written to any calendar. Calendar rules and protected time are a follow-up issue, which this epic must open.

### 2.3 Settings, secrets and the private folder

| Area | Files | What exists and the pattern to follow |
|---|---|---|
| Settings | `src/miles/config.py`, `.env.example` | `Settings` (pydantic-settings, prefix `MILES_`, `extra="ignore"`) has exactly seven fields: `db_path`, `private_dir`, `port`, `anthropic_api_key`, `ai_monthly_cap_nzd`, `ai_hard_stop` and `ai_nzd_per_usd`. Only entry points call `load_settings()`; everything else is given a `Settings` or an explicit path. A new setting is a field plus a commented line in `.env.example`. Settings are read once at start, so a change in `.env` needs a restart. Unknown keys are ignored silently. |
| Secret values | `anthropic_api_key` in `src/miles/config.py` | The pattern exists: the field is `SecretStr \| None` with default `None`, and a `mode="before"` field validator (`_blank_key_is_no_key`) turns a blank or whitespace-only value into `None`, so a blank line in `.env.example` equals the default and `test_env_example_matches_settings_defaults` passes. The model-wide `env_ignore_empty` was rejected on purpose (`docs/architecture.md`, "Settings"). `SecretStr` hides the value in `repr`. |
| Private folder | `settings.private_dir` (`MILES_PRIVATE_DIR`, default `private`) | Absolute once built, but not resolved. Never build `find_repo_root() / "private"`, because the test fixture can't redirect that. `private/` is gitignored. The server itself never reads or writes it. The desktop window keeps `<private_dir>/webview` and **deletes that whole folder when it closes**, so nothing may be stored there. |
| Safety check | `check_private_dir(private_dir, repo_root)` in `src/miles/privatefiles.py` | Returns a refusal text, or `None` when the folder is safe: outside the repo, or inside it under a folder named `private`. The path must be resolved first, and `OSError` must not count as safe. `Settings` still accepts an unsafe value (`docs/TODO.md`), so every reader or writer of `private_dir` calls the check itself. The module takes explicit paths and imports at most `miles.config`, so any layer may import it. **(unmerged)** PR #150 adds `miles.privatefiles` to the `miles.ai` guard's allow-list and makes the check treat a path under a file as missing. |
| Atomic file write | `write_bytes_atomic(path, data)` in `src/miles/privatefiles.py` | Creates the folder, writes a temporary file beside the target, `fsync`, `os.replace`. Returns `"unchanged"` and writes nothing when the bytes are the same. A failed write leaves the old file. On Windows, `os.replace` raises `PermissionError` when another program has the target open. |
| Start errors | `src/miles/cli.py` | Names a bad setting and never shows its value. Other unexpected errors show only their type. `_describe_setting` shows pydantic's message for any field except `port`, so a validator's message must never repeat the value. |

### 2.4 Storage and migrations

| Area | Files | What exists and the pattern to follow |
|---|---|---|
| Base model | `src/miles/db/base.py` | Tables subclass `MilesModel` (`table=True`): integer `id`, `created_at`, `updated_at`. `UTCDateTime` columns hold aware UTC times and refuse naive ones. They store only the moment; the original zone is lost. Plain `date` fields work without a custom type. |
| Constraint names | `NAMING_CONVENTION` in `base.py` | A `CheckConstraint` needs an explicit name. `uq` and `fk` names use only the first column, so two composite unique constraints starting with the same column clash unless named by hand. |
| Table registry | `src/miles/db/models.py` | Alembic sees only tables whose module is imported here. It registers `miles.db.systems` (four tables). **(unmerged)** PR #151 adds `miles.db.ai_call`. |
| Table conventions | `src/miles/db/systems.py` | The pattern set by the first tables: one module per feature under `miles.db`, `__tablename__` given, `__table_args__` with `{"sqlite_autoincrement": True}` so an id is never reused, enumerated values held as text. Models validate nothing; the service checks values. **(unmerged)** PR #151 adds named `CHECK` constraints listing the allowed text values (`_one_of`). |
| Engine | `src/miles/db/engine.py` | One engine per app, foreign keys on. No WAL mode and no busy timeout. SQLite's default wait for a lock applies: **(probed)** a second writer waits about 5 seconds, then fails with `OperationalError`, and the error text includes the row's values. **(unmerged)** PRs #126 and #149 both set `hide_parameters=True`, which removes the values. |
| Session | `src/miles/db/session.py` | `iter_session(engine)` never commits. Callers commit explicitly, and closing rolls back (`tests/test_api_session.py` pins this for requests). It needs only an engine, so code outside a request can use it. |
| Runner | `src/miles/db/migrate.py`, `src/miles/migrations/env.py` | `migrate_to_head` runs at every start (once in the CLI, once in the app's lifespan), in one transaction, with foreign keys off and no backup. |
| Revisions | `src/miles/migrations/versions/` | The empty baseline `0ce10d6767db`, then `7029ccf01790` (systems tables), which is the head. **(unmerged)** PR #151 adds `ebd7a3d25ed5` on top of it. New ones come from `npm run alembic -- revision --autogenerate -m "..."` and are read before committing. `downgrade` must work. Set `MILES_DB_PATH` to a temporary file first: in the main checkout these commands act on the real database. |

SQLModel `table=True` classes don't validate their values, and a Python enum is stored by member **name** with no `CHECK`. Only constraints and request or response models check anything.

### 2.5 API, app lifetime and where code can live

| Area | Files | What exists and the pattern to follow |
|---|---|---|
| App factory | `src/miles/api/app.py` | `create_app(settings, *, ui_dir=None)`. The lifespan migrates, sets `app.state.engine`, yields, then disposes the engine. This is the only start and stop hook that both ways of running MILES share. The lifespan closes over `settings`, but **`settings` isn't on `app.state`**, so no route can reach `private_dir` or a credential today. No middleware or exception handlers. **(unmerged)** PR #149 puts `settings` on `app.state` with a `SettingsDep`, installs the MILES error body, and turns `/docs` and `/redoc` off. PR #126 adds a `Host` check as the outermost middleware (only `127.0.0.1` and `localhost`), after which a `TestClient` needs `base_url="http://127.0.0.1"`. #93 plans one optional keyword on `create_app` for a fake Claude client. |
| Dependencies | `src/miles/api/deps.py` | `SessionDep` and `EngineDep`, read from `request.app.state`. This is the pattern for giving routes a shared object. |
| Registration | `src/miles/api/router.py`, `src/miles/api/health.py` | One `APIRouter` per feature, included only in `router.py`, without repeating `/api`. Routes that use the database are plain `def` and run in a limited thread pool. Responses are pydantic models. Routes stay thin and call a service package. |
| Error answers | none on `main` | Health raises `HTTPException` with a text `detail`. **(unmerged)** PR #149 adds `src/miles/api/errors.py`: every error MILES answers with is `{detail, code, errors?}`, built with `error_response(status_code, code, detail)`, and a 422 never repeats what the client sent. The owner decided on 2026-12-18 that this is the one error format across MILES. |
| UI fallback | `src/miles/api/ui.py` | Every `GET` outside `/api` returns the UI, and no route may be added outside `/api`. That includes an OAuth callback. |
| Server | `src/miles/server.py`, `src/miles/cli.py`, `src/miles/desktop.py` | One process, bound to `127.0.0.1:<MILES_PORT>`. `miles serve` runs uvicorn on the main thread. Bare `miles` runs the same server on a **daemon thread**, with the pywebview window on the main thread. Stopping gives open requests 2 seconds (`SHUTDOWN_TIMEOUT`), and the window waits up to 15 seconds for the server thread. External links open in the default browser. The window is 1280 x 800, at least 800 x 600, and runs in private mode, so nothing the page stores survives a restart. |

**Import rules enforced by tests** (the full table is in `docs/architecture.md`, "Dependency rule"):

- Imports run one way: `miles.config` ← `miles.db` ← service packages ← `miles.api` ← `miles.server` ← `miles.cli`.
- `tests/test_api_imports.py` (`_is_allowed`): within `miles`, `miles.api` may import only `miles` (the version), `miles.config`, `miles.db`, `miles.ai` and itself. A new service package is added to that list on purpose.
- `tests/test_ai_imports.py`: a service package may import, from MILES, only `miles.config`, `miles.db` and itself, so not bare `miles` and **not a sibling service package**; and never `fastapi`, `starlette` or `webview`. It also pins that only `miles/ai/client.py` imports `anthropic` and that nothing under `src/` imports `httpx` or `httpx2`. Each new service package gets its **own copy** of this guard file.
- `tests/test_db_imports.py`: `miles.db` may import only `miles.config` and itself. Table models stay in `miles.db`.
- `tests/test_no_toplevel_webview.py` imports every `miles` module (except migration scripts and `__main__` modules) and fails if `webview` loads.
- All scan every import, including ones inside functions.

So a calendar feature is a new service package between `miles.db` and `miles.api`, with its tables in `miles.db`, its own guard test, and its name added to the API allow-list. `CLAUDE.md` says core logic mustn't be coupled to the desktop window, because the same API later runs on an always-on box (#16). `miles.ai` is the model to copy: one module is the only importer of the outside library, callers depend on a protocol, every failure becomes one typed error with a category, the library's exception is never kept or logged, and tests use a fake that follows the protocol. **(unmerged)** #3 plans `miles.systems` the same way.

### 2.6 Frontend

Stack: React 19, react-router 8, TypeScript 7 (strict), Vite 8, vitest 5. No date, calendar or component library.

| Area | Files | What exists and the pattern to follow |
|---|---|---|
| Section registry | `frontend/src/sections/registry.ts` | One entry (`id`, `label`, `path`, `component`) adds both the link and the route. Paths match exactly, so `/calendar/week` needs the format extended (`docs/TODO.md`, "Section registry limits"). A query string doesn't affect matching, and none is used yet. **(unmerged)** #115 plans an optional `routes` list for sub-pages. |
| Shell | `frontend/src/shell/Shell.tsx`, `frontend/src/App.tsx` | Header, then `<main>` with the section. A section unmounts when the owner leaves it. `App` takes a `sections` prop for tests. `.shell` has a minimum height and no maximum, so tall content scrolls the whole page. |
| API client | `frontend/src/api/client.ts`, `frontend/src/api/health.ts` | Every call goes through `apiFetch<T>(path, init)`, relative to `/api`. `init` is passed through, so a write sets its own method, `Content-Type` and body. One file per feature, with hand-written `snake_case` types. `ApiError` has only `status`: the error body is dropped. A success is always parsed as JSON, so a 204 fails. **(unmerged)** #115 and #102 each plan to add the error code to `ApiError`. |
| Loading data | `frontend/src/sections/Home.tsx` | The only example: `useEffect`, `AbortController`, a tagged-union state, and a `role="status"` region that stays mounted. Nothing refetches. |
| Styles | `frontend/src/styles.css`, `frontend/src/fonts.ts` | Plain CSS with custom properties, never raw colours. Tokens: `--color-bg`, `--color-card`, `--color-text`, `--color-muted`, `--color-highlight`, `--color-attention`. `.card` and `.status*` exist. There are no styles for buttons, grids, tabs or lists. Font weights imported: Geist 400, JetBrains Mono 400 and 700, Michroma 400. **(unmerged)** #116 and #104 each plan an outlined button and the outline and line tokens. |

Design rules that bear on this feature (`docs/design.md`, and hard rules 7 and 8 in `CLAUDE.md`):

- Clock times standing alone are JetBrains Mono. Names in lists are Geist, never Michroma. Page headings are Michroma. Controls are JetBrains Mono, lower case through CSS only.
- Text is at least 15px, controls at least 44px high, and text contrast at least 4.5:1. Buttons have a 1px outline and no fill, and are 52px high.
- `--color-highlight` has a list of set uses, and `--color-attention` is for warnings and debt only. **No extra accent colours**, so work and personal can't simply get a colour each.
- No gradients, shadows, card borders or decorative icons. The outline (`#62676b`) and line (`#3a3d40`) colours are "later" tokens, to be added by the first screen that needs them.
- "Lists: a muted JetBrains Mono time, then the task name in Geist, with line-coloured dividers" is an approved part for later screens.
- Every screen must work at 800 x 600, the window's smallest size ("Desktop window" in `docs/design.md`).
- The bottom of the screen is kept for the command line (#49).
- Nothing covers a calendar, a time grid, a view switch, an all-day row, or empty and "not connected" states. "Show the owner a mockup or screenshot before settling a new screen's look."
- Everything must work from the keyboard. The shared action registry is #49 and doesn't exist, so shortcuts can't be registered yet.

### 2.7 Libraries and services

**Nothing for calendars is declared.** Any package below is outside the approved stack in `CLAUDE.md` and needs an `ASSUMED:` entry flagged for review.

| Need | Candidates and facts |
|---|---|
| Google sign-in | `google-auth-oauthlib` 1.5.0 (Apache 2.0), Google's own package. Brings `google-auth`, `cryptography`, `requests`, `requests-oauthlib`, `oauthlib`, `urllib3`, `charset-normalizer` and two ASN.1 packages. |
| Google Calendar calls | The REST API is plain JSON over HTTPS. `google-api-python-client` 2.204.1 exists, but `google-auth` with `requests` can already make authorised calls. |
| CalDAV | `caldav` 3.7.0 (GPL-3.0-or-later **or** Apache-2.0) has an iCloud profile. Brings `niquests`, `urllib3-future`, `jh2`, `qh3`, `wassima`, `lxml`, `dnspython`, `pyyaml`, `icalendar` and more. The alternative is hand-written XML requests. |
| iCalendar parsing and repeats | `icalendar` 7.3.3 (BSD) and `recurring-ical-events` 3.10.3 (**LGPL**), which also needs `x-wr-timezone` (LGPL). `caldav` brings all three. |
| Named time zones on Windows | `tzdata` (Apache 2.0), which the iCalendar packages bring in. |
| Scheduling | Nothing declared. `apscheduler` 3.11.3 (MIT) exists; the standard library's `asyncio` and `threading` are the other option. |

**(probed, on the lockfile of `d2b2549`)** Adding `google-auth-oauthlib` and `caldav` resolved and imported on Python 3.15.1 on Windows, changed no locked version and added 26 packages. Since then `anthropic` has been added, which brings `httpx2`, so the count and the "no locked version changes" result must be checked again when the packages are added. `uv.lock` at `3efc81a` holds none of `requests`, `cryptography`, `lxml` or `tzdata`. `httpx` and `httpx2` are in the `dev` group. Linux, which CI uses, was never probed.

**Google behaviour:**

- **(library)** `InstalledAppFlow.run_local_server` opens the default browser, then waits for one request on a loopback port (8080 by default). It blocks its thread with **no timeout by default**, and it prints the sign-in address. It handles a single request, so a first request that isn't the callback uses up the wait.
- **(probed)** The saved token JSON holds the refresh token **and the client secret**.
- **(docs)** A refresh token stops working if access is revoked, after six months unused, or when an admin restricts the service. With an External consent screen in "Testing", it expires after **7 days**. So "connected" can turn into "sign in again" at any time.
- **(docs)** `events.list` with `singleEvents=true` returns each occurrence of a repeating event, so MILES needn't expand them. `timeMin` and `timeMax` are exclusive limits on the event's end and start. Pages hold 250 events by default, up to 2,500. A short page doesn't mean the last page: only a missing `nextPageToken` does.
- **(docs)** A `syncToken` can't be combined with `timeMin`, `timeMax` or `orderBy`. An expired one gives 410 and needs a full pull.
- **(docs)** Event types include `birthday`, `focusTime`, `outOfOffice` and `workingLocation`. All are returned unless filtered.
- An account can have several calendars, each with its own event list.

**iCloud behaviour**, from the `caldav` package's iCloud profile, measured by its users and not by us **(library)**:

- Sign-in is Basic authentication with an app-specific password. The account's calendars live on a numbered host such as `pNN-caldav.icloud.com`, found by discovery, so requests don't all stay on `caldav.icloud.com`.
- Recurring events are found and expanded. Searching by `UID` fails with 412. Tasks need a calendar of their own.
- **(probed)** `DAVClient(...)` with explicit values ignored `CALDAV_*` environment variables. Helper functions in the same package read environment variables and a config file by default. Its HTTP library honours a `.netrc` file and proxy settings.
- Setting `PYTHON_CALDAV_COMMDUMP` dumps request and response bodies and headers.

**Event data shapes (probed)** with `recurring-ical-events` on an invented calendar:

- A repeating event expands correctly across a daylight-saving change (09:00 stays 09:00), and a moved or removed occurrence is handled.
- All-day events come back as `date`, and the end date is **exclusive**: 1 to 2 April has end 3 April.
- A time with no zone comes back naive, which `UTCDateTime` refuses.
- A `CANCELLED` event is still returned. The caller must drop it.
- Every occurrence shares one `UID`. In iCalendar, an occurrence is identified by `UID` plus its original start (`RECURRENCE-ID`).

**Time zones (probed):** on the locked dependencies, `ZoneInfo("Pacific/Auckland")` fails on Windows because `tzdata` isn't installed. `datetime.astimezone()` with no argument uses the computer's own zone and gets summer and winter right. CI runs on Linux, normally in UTC, so a local-time mistake can pass there and fail on the owner's PC, or the other way round.

### 2.8 Tests

**Tests that pin today's state** and must be changed on purpose:

| Test | What it pins |
|---|---|
| `tests/test_config.py::test_settings_has_exactly_expected_fields` | The exact seven settings |
| `tests/test_config.py::test_env_example_matches_settings_defaults` | The exact `.env.example` keys, and that loading the file equals the defaults |
| `tests/test_db_base.py::test_registry_registers_the_systems_tables` | The exact list of registered tables |
| `tests/test_db_migrate.py` (the test around line 48) | The exact tables of a migrated database |
| `tests/test_api_imports.py` (`_is_allowed` and its parametrised cases) | The import rules in §2.5 |
| `frontend/src/App.test.tsx`, "registers only Home" | The exact section list |

**Tests that pass only if the work is done properly:** `tests/test_migrations_layout.py` (every model has a revision, one head and one base, downgrade to `base` removes every table) and `test_no_create_all_call_in_src`.

**Backend patterns** (`tests/conftest.py`): fixtures `settings`, `engine`, `app` (not started), `client` (started) and `migrations_copy`. An autouse fixture clears `MILES_*` and `ANTHROPIC_*` variables, points the database and private folder at `tmp_path`, disables the `.env` lookup, points the UI folder at a missing folder and makes `import webview` fail. `tests/test_isolation.py` proves it. Tests control the clock by patching `miles.db.base.utc_now`. `tests/fake_claude.py` is the model for a fake that follows a protocol and applies the real argument checks. **Nothing blocks outgoing network requests**, and every `client` test runs the lifespan, so anything started there starts in all of them. `tests/test_api_imports.py` and `tests/test_cli.py` also start the app in child processes, which the fixtures' patches don't reach (they do inherit the cleared environment). A test that uses a database in a temporary folder must dispose its engine before the folder is removed, or Windows can't delete the file.

**Frontend patterns:** vitest globals are off. Tests stub `fetch`, query by role and drive the keyboard with `user-event`. jsdom does no layout, so positions in a time grid can't be measured through it. No test sets a time zone.

**Not covered by any test:** that the frontend types match the API.

### 2.9 Checks, CI and how tasks are run

- Root `package.json`: `setup`, `check` (= `lint`, `test`, `build`), `format`, `alembic`, `dev:ui`. `ruff format --check` also checks Python blocks in Markdown files, including this one.
- `.github/workflows/ci.yml`: a `backend` job (`uv sync --locked`, ruff, pytest) and a `frontend` job, both Linux only, 10 minutes each. No secrets are used.
- Adding a dependency changes `pyproject.toml` and `uv.lock` together. The Execute agent's allowed commands are `git`, `gh`, `npm`, `pytest` and `python`, not `uv`; README notes that the npm scripts re-lock when `pyproject.toml` changes. `.claude/` must not be changed (hard rule 6).
- `/verify` starts only the UI dev server, where every `/api` call gives a 502. Rows that need data must start `miles serve` with `MILES_DB_PATH` **and** `MILES_PRIVATE_DIR` in a temporary folder (command in `docs/TESTING_AND_EVALUATION.md`, "Local verification setup"). There's no existing way to load sample data or run with a fake provider. **(unmerged)** #103 plans a fake-Claude start script for manual checks.
- `docs/TESTING_AND_EVALUATION.md` has sections 1 to 19 at `3efc81a`. A new section takes the next free number at the time it is written, with its line in "Contents".
- Python 3.15 is new. `docs/architecture.md` says: check that a new dependency installs on 3.15 on both Windows and Linux, and if one fails, ask the owner rather than switch library or Python version.

### 2.10 Later features that use the calendar

| What they need | Used by |
|---|---|
| Today's and tomorrow's events from the API, and whether the calendar is available, so MILES can say it can't see it | #73 |
| Event titles and descriptions, including invites written by others, kept apart so they can be passed on as data and never as instructions | #73, through #17's data sections |
| Tomorrow's events, with compulsory and optional ones marked in the plan | #18 |
| Events due today | #44 |
| Events as inputs to gears and rules, and protected time | #7, and the follow-up issue this epic opens |
| Events as input to the day plan | #13 |
| The source tag. #8 separates tasks only, and relies on the tag from here | #8 |
| The Google OAuth client, reused for `gmail.readonly` with its **own** consent step, and tokens in `private/secrets/` | #84 |
| Calendar actions in the palette | #49, where each epic registers its own |

A sibling service package can't import this one (§2.5). #73 lives with `miles.ai`, so it either goes through `miles.api` or changes the rule on purpose. That is #73's decision, not this epic's.

### 2.11 Work in flight

| Work | Files it shares with this epic | Effect |
|---|---|---|
| PR #126 (#86, local API hardening, open, conflicting, awaiting the owner's review) | `src/miles/api/app.py`, `src/miles/db/engine.py`, `tests/conftest.py`, API tests | **(unmerged)** `Host` check on every request, `/docs` and `/redoc` off, `hide_parameters=True` on the engine. `TestClient` then needs `base_url="http://127.0.0.1"`. |
| PR #149 (#109, API foundations, open, conflicting; the owner decided on 2026-12-18 to keep it as built) | `src/miles/api/app.py`, `deps.py`, new `errors.py`, `src/miles/db/engine.py` | **(unmerged)** The MILES error body `{detail, code, errors?}`, `SettingsDep` with `settings` on `app.state`, `/docs` and `/redoc` off, `hide_parameters=True`. It overlaps PR #126 on the last two. |
| PR #150 (#94, open) | `src/miles/privatefiles.py`, `tests/test_ai_imports.py` | **(unmerged)** A one-line fix to `check_private_dir`, and `miles.privatefiles` allowed in the `miles.ai` guard. |
| PR #151 (#90, open) | `src/miles/db/models.py`, `src/miles/db/base.py`, a new revision, table tests | **(unmerged)** The `ai_call` table, revision `ebd7a3d25ed5` on `7029ccf01790`, a `DecimalText` column type and the named-`CHECK` pattern. |
| Branch `planning/session-2` (PR #74) | `docs/setup/calendar-credentials.md`, `plan/MASTER_PLAN.md`, `CLAUDE.md` | Renames the iCloud keys in the guide to `MILES_ICLOUD_*`. `main` still has the old names (§6, item 1). Holds the decisions of 2026-12-18. |
| #17 (task issues #86 to #107; #87, #88, #89 merged) | `api/app.py`, `api/deps.py`, `api/router.py`, `db/models.py`, `client.ts`, `registry.ts`, `styles.css`, `tests/conftest.py`, the tests in §2.8 | **(unmerged)** Still to come: AI objects on `app.state` and a fake-client keyword on `create_app` (#93), three more tables each with a revision (#90, #97, #100), the error code on `ApiError` (#102), a fake start script (#103), and the Chat section with the first text field and buttons (#104). Its tasks text still says `{code, message}` errors; the 2026-12-18 decision replaces that with PR #149's shape. |
| #3 (task issues #109 to #140; #110, #111 merged) | The same route, section and style files | **(unmerged)** Still to come: `miles.systems` in the API allow-list (#112), error details on `ApiError` and sub-pages in the section registry (#115), shared form parts with an outlined button and the outline and line tokens (#116), a Systems section with an error boundary (#117). It adds no further revision. |
| #6 (being scoped), #68 | Tables, routes, sections | **(unmerged)** Each will add at least one revision and a section. |

### 2.12 Documentation to update

- `docs/setup/calendar-credentials.md`: key names, the real sign-in steps once built, and the "deferred" status.
- `docs/architecture.md`: the dependency-rule table and "Where code goes" (new service package), "Settings" (the count and the new fields), "Model registry", "Test isolation", and the "Local only" design decision, which says MILES makes no outbound calls of its own and has no background jobs.
- `README.md`: "Backend conventions" (new package and import rule, secrets, background work, network use in tests) and "Frontend conventions" if shared parts are added.
- `docs/design.md`: the calendar views, and any "later" token once added.
- `docs/TESTING_AND_EVALUATION.md`: a new section (the next free number, 20 or later) with its contents line, and "Local verification setup" for the fake-provider start. Section 9, on the app shell, pins the exact navigation and needs updating when a second link appears.
- `docs/TODO.md`: entries this epic settles, and owner checks that need real credentials.
- `.env.example`, and the docstrings in `src/miles/db/models.py` and `src/miles/api/__init__.py`.

## 3. Technical concept

This section describes the finished feature. It doesn't order the work.

### 3.1 Shape

```text
 Calendar section (React)                       later: #73, #18, #44, #13
        │  GET /api/calendar/events, /status           │
        │  POST /api/calendar/refresh, /google/sign-in │
        ▼                                              ▼
 miles.api.calendar   (thin routes, CalendarDep from app.state)
        ▼
 miles.calendar       (service package: no FastAPI, no window)
   ├── service        the one object on app.state: status, events, refresh, sign-in
   ├── coordinator    one pull at a time, on its own daemon thread
   ├── scheduler      decides which sources are due; driven by the app's lifespan
   ├── store          reconcile a provider's answer into the tables; read events
   ├── localtime      the owner's zone: instant ↔ local day
   ├── model          Window, PulledCalendar, PulledEvent, ProviderError, CalendarProvider
   ├── google         the only importer of google-auth / google-auth-oauthlib
   └── icloud         parsing and expansion (icalendar), plus a gateway module that
                      is the only importer of caldav
        ▼
 miles.db.calendar    three tables, one Alembic revision
```

Module names inside `miles.calendar` are a suggestion; the boundaries are not. `miles.calendar` follows every service-package rule in §2.5: from MILES it imports only `miles.config`, `miles.db`, `miles.privatefiles` and itself, takes a `Settings` and an `Engine`, and never calls `load_settings()`. It gets its own guard test copied from `tests/test_ai_imports.py`, and `miles.calendar` is added to the allow-list in `tests/test_api_imports.py`. Inside the package, `import calendar` still means Python's own module, because imports are absolute.

**Check `main` first.** Shared parts that other epics are adding may be on `main` by the time a task starts: the MILES error body (#109), the `Host` check (#86), `hide_parameters`, the outline and line tokens and an outlined button (#116, #104), an error boundary (#117), a fake start script (#103), an extra keyword on `create_app` (#93). If one exists, use it and adapt; never add a second. §3.12 says what happens when one hasn't landed.

### 3.2 Settings and secrets

Two new settings, both `SecretStr | None` with default `None`, both using the blank-means-none validator pattern of `anthropic_api_key` (extend that validator to cover them):

| Field | Variable | Meaning |
|---|---|---|
| `icloud_username` | `MILES_ICLOUD_USERNAME` | Apple ID email. A secret type so that printing the settings never shows it. |
| `icloud_app_password` | `MILES_ICLOUD_APP_PASSWORD` | iCloud app-specific password. |

`.env.example` gains both keys with empty values and one comment line each that points to `docs/setup/calendar-credentials.md`. No other setting is added: no time zone, no interval, no window size, no switch for automatic pulling.

Google's two files live under the private folder, at exactly `<private_dir>/secrets/google_oauth_client.json` (the owner's, read only) and `<private_dir>/secrets/google_token.json` (written by MILES). With the default `MILES_PRIVATE_DIR` these are the paths in the issue.

**Whether a source is configured** is worked out once, when the app starts, without any network call and without importing a provider library:

| Source | Configured when | Otherwise |
|---|---|---|
| `icloud` | both settings are set | `not_configured`, with `missing` listing the unset variable names |
| `google` | the private folder passes `check_private_dir` (on the resolved path, with `find_repo_root()`), and the client file exists, is JSON of the Desktop type (top-level key `installed`) and names Google's own endpoints (`auth_uri` on `accounts.google.com`, `token_uri` `https://oauth2.googleapis.com/token`) | `not_configured`, with `missing` holding `google_oauth_client.json` and a `reason` of `missing`, `invalid` or `unsafe_private_dir` |

Adding or fixing a secret takes effect at the next start, like every setting. A source that isn't configured is never built, so its library is never imported. None of this can stop MILES from starting: any error while checking, including `OSError` from the folder check, makes that source `not_configured`.

The token file is read only by the Google provider and written only with `write_bytes_atomic`, after the same folder check. It holds the refresh token and the client secret, so it's never logged, returned or copied. A token whose scopes aren't exactly the read-only calendar scope is treated as no token.

### 3.3 Storage

Three tables in a new module `src/miles/db/calendar.py`, registered in `miles.db.models`, all subclassing `MilesModel`, all with `sqlite_autoincrement`. Enumerated values are text with a named `CHECK` constraint. Unique constraints over two columns are named by hand (§2.4). One Alembic revision adds all three, chained on whatever the head is when it's written, with a working `downgrade`.

**`calendar_source`**: one row per source, created at its first pull attempt. It holds what the last pull did; whether the source is configured is never stored.

| Column | Type | Notes |
|---|---|---|
| `source` | text, unique | `google` or `icloud` |
| `last_attempt_at` | `UTCDateTime`, null | |
| `last_success_at` | `UTCDateTime`, null | Set only when every calendar of the source was read in full |
| `last_outcome` | text, null | One of the outcome codes in §3.6 |
| `covered_start`, `covered_end` | date, null | The window of the last full success, as local dates, end exclusive |

**`calendar`**: one row per calendar found in an account.

| Column | Type | Notes |
|---|---|---|
| `source` | text | `google` or `icloud` |
| `workspace` | text | `work` or `personal`. Set from the source when the row is created: `google` gives `work`, `icloud` gives `personal` |
| `external_id` | text | Google's calendar id, or the CalDAV calendar's URL path. Unique together with `source` |
| `name` | text | The calendar's display name |
| `last_success_at` | `UTCDateTime`, null | When this calendar was last read in full |

**`calendar_event`**: one row per occurrence. A repeating event is stored as its separate occurrences inside the window, never as a rule.

| Column | Type | Notes |
|---|---|---|
| `calendar_id` | foreign key to `calendar.id`, indexed | |
| `external_key` | text | Identifies the occurrence within its calendar (§3.5). Unique together with `calendar_id` |
| `series_key` | text, null | The same for every occurrence of one repeating event; null for a single event |
| `ical_uid` | text, null | The iCalendar `UID`, which both providers give. Kept so a later feature can match the same event across accounts |
| `title` | text | May be empty |
| `location` | text | Default empty |
| `description` | text | Default empty |
| `all_day` | boolean | |
| `starts_at`, `ends_at` | `UTCDateTime`, null | Timed events only. `ends_at` is never before `starts_at`; they're equal for an event with no length |
| `start_date`, `end_date` | date, null | All-day events only. `end_date` is **exclusive** and later than `start_date` |
| `shows_as` | text | `busy` or `free` |
| `response` | text | The owner's own answer: `none` (not an invite, or the owner organises it), `accepted`, `tentative` or `needs_action`. `declined` never appears, because those events aren't stored |

A named `CHECK` (`time_shape`) requires exactly one of the two shapes: all-day with both dates and no instants, or timed with both instants and no dates. `starts_at` and `start_date` are indexed.

Nothing else is kept. In particular **no attendee, organiser, guest list, conference link or reminder is stored**, and nothing about other people beyond what the owner's own title, location and description contain. Text is stored as received, as plain text, after two repairs: control characters other than line breaks and tabs are removed, and overlong text is cut (title and location at 300 characters, description at 4,000).

Row ids are stable: a pull updates a known event in place and never deletes and re-adds it. A later feature that needs to point at an event across a deletion uses `external_key` or `series_key`, not the row id.

### 3.4 The owner's time zone and "today"

The owner's zone is **the computer's own zone, taken from the operating system**. There is no time zone setting, which matches what #17 and #3 decided. Days roll over at local midnight (owner decision, 2026-12-18).

All local-time logic sits in one small module with two operations: an instant to local wall-clock time, and a local wall-clock time to an instant. Everything that needs a zone takes it as a parameter, where `None` means the computer's zone (`datetime.astimezone()` with no argument) and tests pass a named `ZoneInfo`. So every test of day logic names its zone, and gives the same result on CI (Linux, UTC) and on the owner's PC.

The server is the only authority on local time. The browser never converts a time and never works out "today":

- The API takes ranges as local dates and answers with each timed event's start and end as ISO 8601 **local time with its offset** (`2031-04-01T09:00:00+13:00`), and each all-day event's dates as plain dates.
- Every answer carries `today`, the current local date.
- The frontend reads the date and the clock time from the text and never builds a JavaScript `Date` from an event time or a date string. Date arithmetic for moving between days and weeks works on year, month and day numbers only.

Rules for awkward times, applied when an event is normalised (§3.5):

| Case | Rule |
|---|---|
| A time with a UTC offset or a known zone | Converted to UTC |
| A time with no zone ("floating") | Read as the owner's zone |
| A zone name Python doesn't know | The zone definition inside the iCalendar file if there is one, else the owner's zone |
| A timed event with no end | It ends when it starts |
| An all-day event with no end | One day |
| An all-day end that isn't after the start | One day |

`tzdata` is declared as a dependency, so named zones work on Windows.

### 3.5 Providers

**Contract.** `miles.calendar` defines a `CalendarProvider` protocol, and everything except the two real providers depends only on it:

- `source`: `"google"` or `"icloud"`.
- `pull(window)`: returns a list of `PulledCalendar`, each with `external_id`, `name`, `complete` (whether every page of its events was read) and its `PulledEvent`s, already normalised to the fields of §3.3. It makes network calls and never touches the database.
- It raises only `ProviderError`, with a `category` and the library error's class name and nothing else. As in `miles.ai.client`, the library's exception is never kept as context, logged or shown, because it can hold addresses, headers, the password or a token.

`ProviderError.category` is one of: `needs_sign_in` (Google has no usable token), `auth_failed` (iCloud refused the Apple ID or password), `unreachable` (no connection, timeout, 5xx, rate limit), `rejected` (any other refusal, or an answer that can't be read).

No library object crosses this boundary. A calendar that fails while others succeed is returned with `complete` false and no events, not raised; `ProviderError` is for failures of the whole source (sign-in, listing the calendars).

**The window** is local dates: from one calendar month before today to six calendar months after today, end exclusive, worked out at the start of each pull. Providers are asked for events that overlap it.

**What a provider drops** (never returned, so never stored):

- cancelled events;
- invites the owner has declined;
- Google working-location entries.

Everything else is returned, including events marked free, tentative and unanswered invites, birthdays, focus time, out-of-office entries, and events on subscribed calendars such as public holidays.

**Google.** One module is the only importer of `google.*` and `google_auth_oauthlib`.

- Credentials are loaded from the token file with the single scope `https://www.googleapis.com/auth/calendar.readonly`. The access token is refreshed by the library when needed, and the token file is rewritten after a refresh. A refresh that Google refuses is `needs_sign_in`.
- Calls go to the fixed address `https://www.googleapis.com/calendar/v3` through the library's authorised session, with a timeout on every call, and **only with `GET`**. The provider is built around an injectable session, so tests pass a fake that returns invented JSON and fails on any other method or host.
- Calendars come from `calendarList.list` (all pages). Every entry is pulled, ticked or not, the owner's own and subscribed ones alike. Entries the owner has hidden from the list in Google aren't returned by default and aren't asked for.
- Events come from `events.list` per calendar with `singleEvents=true`, `timeMin` and `timeMax` from the window, `showDeleted=false`, `maxAttendees=1` **(docs: with this, only the owner's own attendee entry is returned)** and a `fields` list naming only what is kept. Paging follows `nextPageToken` until it's absent; a short page isn't the end. A sync token isn't used, because it can't be combined with a time window.
- Mapping: `start.date` and `end.date` give an all-day event (Google's end is already exclusive). `start.dateTime` gives a timed event. `transparency: "transparent"` gives `free`, anything else `busy`. `status: "cancelled"` and `eventType: "workingLocation"` are dropped. The owner's own attendee entry (`self: true`) gives `response`; `declined` drops the event; no such entry gives `none`. `external_key` is the instance's `id`, `series_key` is `recurringEventId`, `ical_uid` is `iCalUID`. A missing `summary` gives an empty title.

**iCloud.** Two parts.

- A **gateway** module is the only importer of `caldav`. It builds the client with the explicit address `https://caldav.icloud.com`, the username and the password (never the library's helper functions that read environment variables or a config file), lists the account's calendars that hold events, and fetches the events of one calendar that overlap the window as iCalendar text. It refuses to send anything to a host that isn't `icloud.com` or a subdomain of it over HTTPS, since discovery moves requests to a numbered host. It removes `PYTHON_CALDAV_COMMDUMP` from the process environment before any request. It exposes reading only.
- A **pure** part turns iCalendar text into `PulledEvent`s with `icalendar` and `recurring-ical-events`: it expands repeating events inside the window, including moved and removed occurrences, and applies the rules of §3.4. It is tested with invented iCalendar text built in the tests.
- Mapping: a `DTSTART` that is a date gives an all-day event (`DTEND` is exclusive). `TRANSP:TRANSPARENT` gives `free`. `STATUS:CANCELLED` is dropped. An `ATTENDEE` whose address equals the configured Apple ID, ignoring case, gives `response` from its `PARTSTAT`; `DECLINED` drops the event; no such attendee gives `none`. `external_key` is the `UID` for a single event, and the `UID` plus the occurrence's original start in UTC for an occurrence. `series_key` is the `UID` of a repeating event. `ical_uid` is the `UID`. Tasks (`VTODO`) aren't read.

**Library logging.** The loggers of the provider libraries (`caldav`, `niquests`, `urllib3`, `requests`, `google`, `oauthlib`, `requests_oauthlib`) are held at `WARNING` when a provider is built. `miles.calendar` itself logs no event text, calendar name, address, username or token.

### 3.6 Pulling

**One pull** of one source has two phases:

1. **Network phase, no database transaction open.** Call `provider.pull(window)`.
2. **Write phase, one short transaction.** Reconcile the answer and update the status rows, then commit.

**Reconcile rules** (resolves §6.3 items 12 and 13):

| Answer | Effect |
|---|---|
| `ProviderError` | Nothing about calendars or events changes. `last_attempt_at` and `last_outcome` are set |
| A calendar with `complete` true | Its row is created or its name updated. Each returned event is matched on (`calendar_id`, `external_key`): found rows are updated in place, others added. Stored events of that calendar that **overlap the window** and weren't returned are deleted. `calendar.last_success_at` is set |
| A calendar with `complete` false | Nothing about it changes |
| A stored calendar missing from an answer whose calendar list was read in full | Its events, then its row, are deleted |
| Every calendar complete | `last_outcome` is `ok`; `last_success_at`, `covered_start` and `covered_end` are set |
| Some calendars incomplete | `last_outcome` is `partial`; `last_success_at` and the covered dates stay as they were |

A complete answer with no events is believed. Stored events that lie wholly before the window are never touched again: they stay as last seen and are returned by the API like any other. Two events with the same `ical_uid` in different calendars are two rows.

**Outcome codes** stored in `last_outcome`: `ok`, `partial`, `needs_sign_in`, `auth_failed`, `unreachable`, `rejected`, `storage_failed` (the write phase failed, for example because the database stayed locked). A failed write is rolled back whole and only its class name is kept.

**Coordinator.** One object owns the providers and runs pulls on **one dedicated daemon thread at a time**, never inside a request and never on the event loop. A request to pull while one runs doesn't start a second: it reports that one is already running. Sources are pulled one after the other within a run, and one source's failure doesn't stop the next. The thread checks a stop flag before each source and before each write phase.

**Scheduler** (resolves §6.4). The app's lifespan starts one asyncio task that wakes about once a minute and compares the wall clock (through `miles.db.base.utc_now`, so tests control it) with the stored times. Comparing clock times, not counting sleeps, means a PC that slept catches up at the next wake. A source is **due** when it's configured and:

- it has never succeeded, or its `last_success_at` is at least **1 hour** old; and
- its `last_attempt_at` is at least **15 minutes** old, so a failing source isn't hammered; and
- its last attempt in this run of MILES didn't end in `needs_sign_in` or `auth_failed`. Those wait for the owner (a sign-in, a manual refresh or a restart), so a wrong password is tried once per start and not every 15 minutes.

The first check runs as soon as the app has started, which is the catch-up after MILES was closed. When any source is due, the scheduler asks the coordinator to pull the due ones. The task is started only if at least one source is configured and automatic pulling wasn't switched off by the test hook (§3.8). An unexpected error inside the task is swallowed after recording its class name, and the task carries on; it can never stop the app from starting or crash it.

**Shutdown.** The lifespan cancels the scheduler task, sets the stop flag and waits at most 1 second for the pull thread, before the engine is disposed. A pull caught in a network call is abandoned with the process, which loses nothing: nothing was written yet. This fits the server's 2-second limit in both `miles serve` and the window.

### 3.7 Google sign-in

The owner starts it; MILES never opens a browser by itself (resolves §6.5 items 21 and 22).

1. The Calendar section shows a **sign in to google** button whenever Google's state is `needs_sign_in`. Pressing it sends `POST /api/calendar/google/sign-in`.
2. The service starts the library's installed-app flow on a daemon thread: the read-only scope only, offline access, the consent prompt forced so that a refresh token is always issued, a loopback listener on a free port chosen by the system, the default browser opened, no address printed to the console, and a **5-minute limit**. The listener is the library's own temporary server on its own port, not a route of MILES, so the rule "no route outside `/api`" holds.
3. While it waits, Google's state is `signing_in`. A second press does nothing new.
4. On success the token is written with `write_bytes_atomic` and a pull of Google starts at once. On a timeout, a refusal or any error, the state goes back to `needs_sign_in`, with `sign_in_failed` true in the status until the next attempt, so the section can say "the sign-in didn't finish, try again".
5. The section finds out by polling the status (§3.11); nothing is pushed to it. This works the same in the window, where the consent happens in the separate default browser.

The flow sits behind a small injectable function, so tests replace it with a fake that succeeds, times out or fails, and no test opens a browser or a listener.

`docs/setup/calendar-credentials.md` step 5 is rewritten to match: open Calendar in MILES and press the button.

### 3.8 App wiring

- `create_app` gains two optional keyword arguments: `calendar_providers` (a list of `CalendarProvider`s that replaces the real ones) and `calendar_auto_pull` (default true). They are a test seam only; the product has no fake mode and no setting for either. With `calendar_providers` left out, the real providers are built from the settings as §3.2 describes.
- In the lifespan, after the engine exists: build the calendar service (no network, no library import for a source that isn't configured), put it on `app.state.calendar`, and start the scheduler task when §3.6 says so. On exit, stop it as §3.6 says, before disposing the engine.
- `src/miles/api/deps.py` gains `CalendarDep`, following `EngineDep`.
- `tests/conftest.py`: the shared `app` and `client` fixtures keep working unchanged, because isolated settings configure no source. Calendar tests get fixtures that build the app with fake providers and automatic pulling off. The autouse fixture also clears `CALDAV_*`, `PYTHON_CALDAV*`, `OAUTHLIB_*` and `GOOGLE_*` variables, and a suite-wide guard makes any connection to an address that isn't loopback fail, so a mistake can't reach a real service.

### 3.9 Read-only, enforced in code

- The Google scope is a single constant, and a test fails if any other scope string appears under `src/miles/calendar`.
- The Google provider's session wrapper offers `GET` only; its tests' fake session fails on anything else.
- The iCloud gateway is the only module that imports `caldav`. A guard test reads its source and fails if it references any of the library's writing or deleting methods (for example `save`, `save_event`, `add_event`, `delete`, `put`, `set_properties`, `make_calendar`). The gateway's tests use a stand-in client that records every call and fails on a write.
- The calendar's guard test also pins which modules may import `google*`, `google_auth_oauthlib`, `caldav`, `icalendar` and `recurring_ical_events`.

### 3.10 HTTP API

All under `/api/calendar`, in `src/miles/api/calendar.py`, registered in `router.py`. Routes are plain `def`, thin, and call the service.

| Route | Answer |
|---|---|
| `GET /events?start=YYYY-MM-DD&end=YYYY-MM-DD` | 200 with the events that overlap the local days from `start` up to but not including `end`. `end` must be after `start`, and the range at most 62 days; otherwise 422 |
| `GET /status` | 200 with the state of both sources |
| `POST /refresh` | 202. Asks for a pull of every configured source now, whatever is due. Answers with the same body as `GET /status` plus `started` (false when a pull was already running or no source is configured) |
| `POST /google/sign-in` | 202 with the status body when the flow started or was already running. 409 with code `calendar_not_configured` when Google isn't configured |

The two `POST` routes take a JSON body (an empty object) and refuse a request that isn't `application/json`, so a web page on another site can't trigger them with a plain form post.

`GET /events` answer, with invented values:

```json
{
  "today": "2031-04-01",
  "start": "2031-03-31",
  "end": "2031-04-07",
  "events": [
    {
      "id": 12,
      "source": "google",
      "workspace": "work",
      "calendar_name": "Example team",
      "title": "Planning session",
      "location": "Room 2",
      "description": "",
      "all_day": false,
      "start": "2031-04-01T09:00:00+13:00",
      "end": "2031-04-01T10:00:00+13:00",
      "shows_as": "busy",
      "response": "accepted"
    },
    {
      "id": 31,
      "source": "icloud",
      "workspace": "personal",
      "calendar_name": "Home",
      "title": "Example public holiday",
      "location": "",
      "description": "",
      "all_day": true,
      "start": "2031-04-03",
      "end": "2031-04-04",
      "shows_as": "free",
      "response": "none"
    }
  ]
}
```

- `all_day` tells the two shapes of `start` and `end` apart. An all-day `end` is exclusive.
- A timed event overlaps the range when it starts before the range's end and ends after the range's start; an event with no length belongs to the instant it starts. An all-day event overlaps when its dates do.
- Order: by start, all-day events before timed ones on the same day, then by title, then by `id`, so the order never changes between calls.
- `shows_as: "free"` events are returned like any other. Whether an event counts as busy time is the consumer's rule: free events don't (owner decision, 2026-12-18).

`GET /status` answer:

```json
{
  "today": "2031-04-01",
  "pulling": false,
  "window": { "start": "2031-03-01", "end": "2031-10-01" },
  "sources": [
    {
      "source": "google",
      "workspace": "work",
      "state": "needs_sign_in",
      "sign_in_failed": false,
      "missing": [],
      "reason": null,
      "last_attempt_at": null,
      "last_success_at": null,
      "covered_start": null,
      "covered_end": null
    },
    {
      "source": "icloud",
      "workspace": "personal",
      "state": "ok",
      "sign_in_failed": false,
      "missing": [],
      "reason": null,
      "last_attempt_at": "2031-04-01T08:12:00+13:00",
      "last_success_at": "2031-04-01T08:12:00+13:00",
      "covered_start": "2031-03-01",
      "covered_end": "2031-10-01"
    }
  ]
}
```

Both sources are always listed, in this order. `state` is one value, worked out in this order:

| `state` | When |
|---|---|
| `not_configured` | §3.2 says so. `missing` and `reason` say why, with names only |
| `signing_in` | A Google consent is waiting |
| `needs_sign_in` | Google is configured and has no token, or its last outcome was `needs_sign_in` |
| `never_pulled` | Configured, and no pull has been attempted yet |
| otherwise | The stored `last_outcome`: `ok`, `partial`, `auth_failed`, `unreachable`, `rejected` or `storage_failed` |

`pulling` is true while the pull thread runs. The status holds codes and names only: never a provider's own message, an address, a username or a calendar name. The wording for each code lives in the frontend.

Errors use the MILES body `{detail, code}` (§3.12). The service functions behind `GET /events` and `GET /status` are what later backend features call; they take a session, local dates and the zone.

### 3.11 Calendar section (UI)

A new section, **Calendar**, at `/calendar`, added to `frontend/src/sections/registry.ts` after the sections that are there. The view and the date live in the query string, `/calendar?view=week&date=2031-04-01`, so the registry's exact-match paths need no change and a view can be reloaded or linked. With no query string it shows the week that holds today. An unknown `view` or a `date` that isn't a real date falls back to those defaults.

**The look is a proposal.** No approved design covers a calendar, and an unattended run can't ask. So the section follows `docs/design.md` strictly, `docs/design.md` gains a part "Calendar (proposed in #5, not yet confirmed by the owner)", `docs/TODO.md` gains "Owner to confirm the look of Calendar", and every PR that changes the screen includes screenshots with invented events, taken with the fake-provider start script.

**Both views are time-ordered lists, not an hour grid** (§7.2). They build on the approved list part: a muted JetBrains Mono time, then the name in Geist, with line-coloured dividers.

| Part | Content |
|---|---|
| Heading | Michroma page heading: the week ("31 March to 6 April 2031") or the day ("Tuesday 1 April 2031") |
| Controls | Outlined buttons in lower-case JetBrains Mono, one row: `day`, `week` (the current one marked with `aria-pressed`), `previous`, `today`, `next`, `refresh`. `refresh` is the main action (highlight outline) |
| Source line | One line per source in muted JetBrains Mono: `work · google · updated 08:12`, or the state's wording. Any state other than `ok`, `never_pulled` with a pull running, or `signing_in` is in the attention colour. `needs_sign_in` adds the **sign in to google** button. `not_configured` names what is missing and points to `docs/setup/calendar-credentials.md`. An update more than a day old shows its date too |
| Week view | Seven day groups, Monday to Sunday. Each has a heading that is a link to that day's day view (weekday and date; today's also says "today" and is in main text while the others are muted), then that day's events: all-day events first with `all day` in place of the time, then timed events with their start time. A day with nothing says "No events". At 1100px wide or more the groups are seven columns; below that they stack, so the smallest window (800 x 600) never scrolls sideways |
| Day view | One day group with full detail for each event: start and end time, title, location, calendar name and workspace. Nothing is cut off |
| Event row | Time, title (an empty title shows as "(no title)"), and small muted JetBrains Mono marks after it where they apply: `work` or `personal`, `free`, `tentative`, `not answered`. Free events have a muted title. In the week's columns a long title is cut to two lines; the day view shows it whole |
| Spanning events | An all-day event shows on every day it covers. A timed event that crosses midnight shows on each day it touches, with "until 02:00" on the later day |
| Outside the window | When part of the shown range is outside every source's covered dates, one muted line says which dates MILES pulls, so an empty week isn't mistaken for a free one |
| Nothing connected | When both sources are `not_configured`, the card says so in place of the lists, names what is missing for each, and points to the setup guide |

Work and personal are told apart by the written mark, never by colour, because no extra accent colour is allowed. Descriptions are stored and returned by the API but not shown in this epic. All event text is rendered as text, never as HTML.

**Keyboard.** Every control is a real button or link in tab order. While focus is inside the section and not in a text field, and no modifier key is held, single keys act: `d` day, `w` week, `t` today, `p` previous, `n` next, `r` refresh. Enter on a week day's heading opens that day. Changing the range keeps focus where it was, and a polite status region that stays mounted announces the new range and pull results. The shared action registry (#49) doesn't exist, so the keys are handled inside the section, shown as hints beside the buttons' labels, and listed in `docs/TODO.md` for registering in #49.

**Data flow.** `frontend/src/api/calendar.ts` holds the hand-written types and the four calls, through `apiFetch`. The section loads events for the shown range and the status:

- when it opens and whenever the range changes;
- every 2 seconds while `pulling` is true or a source is `signing_in`, the status only; when that ends, events again;
- when the window or tab becomes visible or focused again, and every 5 minutes while it's visible. This is also how a page left open overnight moves to the new `today`.

Loading follows the `Home.tsx` pattern (`AbortController`, a tagged-union state, a status region that stays mounted). After a failed load, the last events stay on screen with a line saying they couldn't be refreshed. The section is wrapped in an error boundary that shows a plain message and a reload link, so odd data can't blank the whole app.

**New shared styles**, unless `main` already has them: the outline and line tokens from `docs/design.md`, an outlined button (1px outline, no fill, 12px radius, 16px lower-case JetBrains Mono; 52px high as designed, and at least 44px), and list rows with dividers.

### 3.12 What is reused from open PRs, and what happens without them

| Open work | If it's on `main` | If it isn't |
|---|---|---|
| The MILES error body, PR #149 (#109) | Calendar routes build errors with `error_response` and add no helper | The calendar routes **wait for it**. This epic doesn't write a second error helper, because the owner fixed the one format on 2026-12-18. Everything below the routes doesn't depend on it |
| `Host` check and `/docs` off, PR #126 (#86) or PR #149 | Nothing to do; calendar tests use `base_url="http://127.0.0.1"` as the others do | No route that returns event data merges before the `Host` check is on `main`: events would be the first private data behind the API (§6.1 item 4). This epic doesn't add the check itself |
| `hide_parameters=True`, PR #126 or PR #149 | Nothing to do | Calendar code never logs or returns a database error's text, only its class name, which is required either way |
| `SettingsDep`, PR #149 | Not needed: the lifespan already has `settings` and hands it to the service | Same |
| `check_private_dir` fix and the guard allow-list, PR #150 (#94) | The calendar guard copies the allow-list including `miles.privatefiles` | The calendar guard allows `miles.privatefiles` itself |
| `ai_call` table, PR #151 (#90), and #17's later revisions | The calendar revision chains on the head of the day | Same rule: whichever merges second re-points its `down_revision` (§6.7 item 31) |
| Error code on `ApiError` (#115 or #102), sub-pages (#115) | Not needed: the section reads states from 200 answers and uses a query string | Same |
| Outline and line tokens, outlined button (#116 or #104), error boundary (#117) | Use them | Add them here, in the shared stylesheet and in `docs/design.md`, so the next epic can reuse them |
| Fake start script (#103) | Follow its place and shape | Add the calendar's own script |

### 3.13 Tests, manual checks and documents

**Fakes and data.** `tests/fake_calendar.py` holds a `FakeCalendarProvider` that follows the protocol: it returns queued answers or raises queued `ProviderError`s and records each window it was asked for. All events are invented in the tests; no file copied from a real calendar answer is ever committed. Google JSON and iCalendar text for normaliser tests are written by hand with invented names.

**Backend tests cover:** settings (the two pinned tests in §2.8 changed on purpose); the migration (upgrade, downgrade, the `CHECK`, the pinned table lists changed on purpose); every reconcile rule of §3.6; the scheduler's three due rules with a patched clock; one pull at a time; shutdown with a slow fake; each state in §3.10; the events query at range edges, with all-day events, events crossing midnight, events with no length and a daylight-saving change, in a named zone that isn't UTC; both normalisers on every rule of §3.4 and §3.5; the sign-in flow's success, timeout, failure and double start; the configured checks of §3.2 including an unsafe private folder; the guards of §3.9; that with isolated settings nothing is built, imported or sent; that marker secrets and marker event text don't appear in logs, answers or errors.

**Frontend tests cover:** both views from stubbed answers, the marks, spanning events, each source state's wording, the empty and not-connected states, every key, the query string, polling with fake timers, and the error boundary. No test depends on the machine's zone, because the frontend never converts a time.

**Fake-provider start for manual checks.** A small script, outside the product (for example under `tests/manual/`), starts the real server with two fake providers that hold a fixed set of invented events placed around today, on a temporary database and private folder. It refuses to start unless `MILES_DB_PATH` and `MILES_PRIVATE_DIR` are both set. `/verify` browser rows and the screenshots use it. "Local verification setup" in `docs/TESTING_AND_EVALUATION.md` says how to start it.

**Manual section** in `docs/TESTING_AND_EVALUATION.md`: `browser`, `cli` and `human` rows for the section, plus **owner-run rows that need real credentials**, clearly marked and not run by the pipeline: the Google consent opens and finishes; the first pull brings both accounts; a repeating event, an all-day event, a declined invite, a free event and a working-location entry behave as §3.5 says; an event edited in the source changes after refresh; times are right on both sides of a daylight-saving change; iCloud discovery reaches the account's numbered host; an account with more events than one page is read whole; `maxAttendees=1` returns only the owner's entry. The same list goes into `docs/TODO.md` as "Owner checks once the calendar credentials exist".

**Documents** are those in §2.12. In `docs/setup/calendar-credentials.md`: the `MILES_ICLOUD_*` names, the new sign-in step, that secrets take effect at the next start, and the status stays "deferred" until the owner has done it.

**Follow-up issue.** The epic opens one GitHub issue for calendar rules and protected time, depending on #7 and Phase 0 #1, which says what this epic stored for it (`series_key`, `shows_as`, `workspace`, stable rows) and what it left out. `plan/MASTER_PLAN.md` isn't edited by this epic; the planning session records the new issue there.

### 3.14 Decisions and the alternatives rejected

| Decision | Rejected | Why |
|---|---|---|
| A service package `miles.calendar` with a provider protocol | Calendar logic inside `miles.api` | The same logic must run with no request (the scheduler) and later with no window (#16). It's also the documented pattern |
| Store each occurrence as a row | Store repeat rules and expand on read | Google already returns occurrences; consumers want plain rows; an endless repeat is bounded by the window |
| Update in place, delete what left the source, keep row ids stable | Replace every row on each pull | Later features will point at events (§6.3 item 13) |
| Hard delete, with `series_key` and `external_key` as lasting handles | A `removed_at` mark kept forever | Nothing refers to events yet; cancelled events would keep other people's text for ever; a later feature can add the mark when it needs it |
| Declined, cancelled and working-location entries dropped at the provider | Store them and filter on read | One place decides, so no later consumer can forget the filter and plan around a declined meeting |
| Reconcile per calendar | All or nothing per source | With "every calendar", one broken subscribed calendar would otherwise freeze the whole account |
| A full window pull each time | Google sync tokens, CalDAV sync | Sync tokens can't be combined with a time window; a full pull is one small request per calendar; one code path for both sources |
| Due after 1 hour, checked against the wall clock | A timer at a fixed hour; exactly once a day | A fixed hour is missed when the PC sleeps or MILES is closed; "at least daily" is a floor, and a day-old calendar misleads planning |
| The standard library for scheduling | `apscheduler` | One periodic check doesn't need a library |
| Pulls on a dedicated daemon thread | Inside the request; `asyncio.to_thread` | A request would hold a worker and die at the 2-second shutdown; the default executor is joined at shutdown and could hang the exit |
| Sign-in started from the UI, using the library's loopback listener | A browser opened at start or by the scheduler; a `miles` CLI mode; MILES's own callback route | Surprising and impossible unattended; a CLI step is slower than one key press where the message appears (hard rule 7) and the weekly re-consent case makes it frequent; a callback outside `/api` is forbidden and one inside it can't be proven without credentials |
| `google-auth-oauthlib` with plain REST calls | `google-api-python-client` | Two endpoints don't justify a generated client and its discovery documents |
| `caldav`, `icalendar`, `recurring-ical-events` | Hand-written CalDAV requests and repeat expansion | iCloud's discovery and quirks can't be tested without credentials; the library's iCloud behaviour has been measured by its users; repeat expansion is easy to get wrong |
| The computer's zone, passed as a parameter | A `MILES_TIME_ZONE` setting | #17 and #3 already chose the computer's zone and no setting; one less thing to set up |
| The server sends local times and `today` | The browser converts UTC | One authority; frontend tests don't depend on a zone; the window and a later phone can't disagree with the server |
| Lists for day and week | An hour grid | See §7.2 |
| View and date in the query string | Sub-pages `/calendar/week` | Needs no registry change and no dependency on #115 |
| States in a 200 status answer | Error codes the UI must decode | "Not configured" is a normal state, and `ApiError` drops the body today |

## 4. Non-functional requirements

1. **Read-only, provably.** No code path can change a calendar. §3.9's guards are part of the feature, not optional tests.
2. **Secrets and private data.**
   - Credentials are read only from the places in the issue. No secret, token, Apple ID, calendar address, calendar name or event text appears in a log line, a console message, an error answer, the status answer, an exception that leaves the package, a test fixture, a doc, a PR or an issue.
   - The token file is written atomically, only inside a private folder that passes `check_private_dir`.
   - Only what §3.3 lists is stored. Other people's details beyond the event's own text are neither stored nor, for Google, downloaded.
   - Event text is untrusted: stored and shown as plain text, never as HTML, and never treated as an instruction. Later features that send it to Claude fence it as data (#73).
   - The iCloud password is sent only to `icloud.com` hosts over HTTPS, and the Google token only to Google's fixed addresses.
3. **Never blocks MILES.** Missing, wrong or expired credentials, an unreachable service, an unsafe private folder or a failing pull never stop the start, never crash the app and never freeze a request. One source's failure doesn't affect the other. Every network call has a timeout (30 seconds at most per call), and the sign-in wait has a 5-minute limit.
4. **Never loses good data on a bad answer.** Only a complete answer for a calendar can delete its events.
5. **Deterministic.** No AI call anywhere in this epic and no cost. The same provider answers always give the same rows, and the same query the same order.
6. **Manual steps are fast and keyboard-first** (hard rule 7).
   - iCloud setup is two lines in `.env` and a restart. Google setup is one file and one button press. Nothing known is entered twice.
   - Refresh is one key (`r`). Moving a day or a week is one key. Switching view is one key. Opening a day from the week is Tab and Enter. Re-consent after an expiry is one button press plus Google's own page.
   - Every action works without the mouse, focus is always visible, and focus isn't lost when the data reloads.
   - No shortcut is registered globally. The keys are documented for #49's action registry.
7. **Looks right** (hard rule 8). `docs/design.md` is followed: tokens only, no extra accent colour, no gradients, shadows, card borders or icons, text at least 15px, controls at least 44px high, contrast at least 4.5:1. It works at 800 x 600 without sideways scrolling and leaves the bottom of the screen free for #49's command line. Screenshots go to the owner with each PR that changes the screen.
8. **Accessible.** Lists and headings are real lists and headings, state changes are announced through a status region that stays mounted, and nothing is told by colour alone.
9. **Honest about freshness.** The section always shows when each source last succeeded, marks a source that isn't healthy, and says when the shown dates are outside what MILES pulls.
10. **Small-scale performance is enough.** One user, two accounts, a few thousand events. A pull holds no database transaction during network calls, and its write is one short transaction. The events query for a week answers from indexed columns. No caching.
11. **Runs on Windows and Linux, in any time zone.** Day logic is tested in a named zone that isn't UTC. Nothing depends on the machine's zone in a test. File writing behaves on Windows (`os.replace` with the target open is reported, not fatal).
12. **Testable without credentials.** Everything is built and tested with fakes. No test reaches the network, opens a browser, or needs a real file under `private/`. Tests use invented data only.
13. **Core logic is separate from HTTP and the window**, so #16 and #15 can reuse it. No provider library is imported unless its source is configured.
14. **Stack additions are flagged.** The new Python packages are listed in §7.2 for the owner's review. No frontend dependency is added and `frontend/package-lock.json` stays out of the diff. `uv.lock` changes only by those packages.
15. `npm run check` and CI pass, the import guards hold, and `.claude/` isn't touched.

## 5. Out of scope

- **Any write to a calendar:** creating, changing, answering or deleting events, and two-way sync.
- **Calendar rules and protected time**, and any use of events by gears or rules (#7, and the follow-up issue this epic opens).
- **Using events:** putting them into chat context (#73), the daily plan (#18), the morning briefing (#44), day scheduling (#13) or the "Now" card (#70). This epic only stores, serves and shows them.
- **Deciding what "busy" means beyond the mark.** The mark is stored; counting busy time, finding gaps and detecting clashes belong to the planners.
- **Workspace separation** beyond the tag (#8), a workspace switcher or filter in the calendar, and choosing the workspace per calendar.
- **Choosing which calendars to pull**, hiding a calendar, or renaming one in MILES.
- **Showing or pulling declined invites**, attendees, organisers, guests' answers, conference links, reminders, attachments and colours.
- **An hour grid**, drag and drop, an event detail dialog, a month or agenda view, search, and showing descriptions in the UI.
- **Event de-duplication** across the two accounts.
- **More accounts or providers:** a second Google or iCloud account, Outlook, `.ics` file import, tasks and reminders (`VTODO`).
- **Gmail** (#84). It will reuse the OAuth client file with its own consent and its own token; nothing for it is built here.
- **Pulling while MILES is closed**, start-on-login, a tray icon (#16 covers always-on hosting), and sign-in on a machine with no browser.
- **Settings** for the pull interval, the window, the week's first day, the time zone, or switching automatic pulling off.
- **Push or incremental sync:** Google push notifications, sync tokens, CalDAV sync collections.
- **Notifications** about events (#73).
- **A general background-job framework**, a shared time zone module for other packages, log redaction machinery, and a network test harness beyond the loopback guard.
- **The shared action registry and command palette** (#49), a shared `ApiError` change (#115, #102), sub-pages in the section registry (#115), and the `Host` check and error body themselves (#86, #109).
- **A fake mode in the product.** The fake providers exist only for tests and the manual start script.
- **Setting up the real credentials** and any check against real accounts. Those are the owner's, after merge.
- **Database backup** before the migration (#40).

## 6. Risks and hazards

### 6.1 Secrets and privacy

1. **The setup guide on `main` has the wrong key names.** It says `ICLOUD_USERNAME` and `ICLOUD_APP_PASSWORD` (still true at `3efc81a`); the issue says `MILES_ICLOUD_*`. Unknown keys are ignored silently, so an owner following the guide would see "not configured" with no hint why. The fix is on `planning/session-2` (PR #74), so editing the same lines here may conflict; the wording there wins, and this epic's further edits go on top.
2. **Secrets can leak through errors and logs.** HTTP and OAuth exceptions can carry addresses, headers, tokens or response bodies. MILES has no log redaction, and a provider error message shown in the UI or stored in the database is another way out.
3. **The token file is a full credential**, with the client secret inside. A half-written file loses the sign-in. `Settings` still accepts an unsafe `MILES_PRIVATE_DIR` (§2.3), which could put the file in the public repo unless the writer calls `check_private_dir` first. The check has known gaps (`docs/TODO.md`): it doesn't recognise another checkout or worktree of this repo.
4. **First real personal data.** Event titles and places would be among the first private data behind an API with no login. **(probed at `d2b2549`; the code is unchanged at `3efc81a`)** `main` answers a request with a foreign `Host` header, and serves `/docs`, which runs outside scripts on the same origin. Database errors print stored values. PR #126 (#86) and PR #149 (#109) cover these between them, and both are open and conflicting. §3.12 makes the routes that return events wait for the `Host` check.
5. **Event text is untrusted.** Anyone can send an invite. Titles and descriptions can hold HTML, links, very long text and instructions aimed at an AI.
6. **Read-only has to hold in code, not just by intent.** Google's scope enforces it. An app-specific password isn't limited to reading, and the `caldav` package has save and delete methods, so for iCloud only MILES's own code prevents a write.
7. **Real calendar data in tests.** Fixtures copied from a real response would put personal data in a public repo.

### 6.2 Time

8. **There is no notion of "today" or the owner's zone.** Times are stored in UTC, and the owner's day starts about half a day earlier. Local days are 23 or 25 hours long when daylight saving changes.
9. **All-day events aren't moments.** Stored as UTC midnight, they land on the wrong day. The exclusive end date is an easy off-by-one. In the browser, `new Date("2031-04-01")` means UTC midnight, with the same trap.
10. **Awkward events:** times with no zone, zone names Python doesn't know (some Outlook invites), events that cross midnight or last days, zero-length events, events with no end, and events that overlap in the grid.
11. **Tests that depend on the machine's zone.** CI and the owner's PC differ (§2.7).

### 6.3 Pulling and storing

12. **Deleted and moved events.** Rows for events that have left the source must go too. But an empty or partial answer (a failed page, one calendar failing, an expired sign-in) must not wipe good data.
13. **Identity of an event.** Google ids and iCalendar `UID`s are different, every occurrence shares a `UID`, and the same event can appear in both accounts or in two calendars of one account. Later features (#7, #18) may attach facts to an event, so replacing every row on each pull would lose them or leave dangling ids.
14. **Endless repeats.** A repeating event with no end needs a limited window. How far back and ahead isn't stated, and a view outside the window would look empty rather than unknown.
15. **Slow network calls against a small database.** A pull can take seconds. Holding a write transaction during it makes other writes fail after about 5 seconds. Running it inside a request holds a worker thread, and shutdown gives open requests only 2 seconds (`SHUTDOWN_TIMEOUT`), in `miles serve` and in the window alike.
16. **Two pulls at once:** a manual refresh during the daily one, a double key press, or a pull at start-up.
17. **Package weight and licences.** About 26 new packages (counted against the lockfile of `d2b2549`; recount when adding), several compiled, for two providers. Two are LGPL. Only Windows was probed, and CI is Linux. Python 3.15 is new, so a compiled package may have no wheel for it on Linux; `docs/architecture.md` says to ask the owner in that case, not to switch library.

### 6.4 Scheduling

18. **"Daily" without an always-on machine.** MILES runs only while it's open, and the PC sleeps. A timer at a fixed hour would often be missed, and a long timer may not behave well across sleep.
19. **First background work in MILES.** It sets the pattern for later scheduled features such as #18 and #84. It has to stop cleanly in both `miles serve` and the desktop window, where the server runs on a daemon thread. A failure in it could stop the app from starting or go unnoticed. Blocking code on the event loop would freeze every request. `docs/architecture.md` lists background jobs as "not part of the core platform, to be added only by an epic that needs it", and says MILES makes no outbound calls of its own; both statements change here.
20. **It would run in every test** that starts the app, and in a developer's own `miles serve`, where real credentials might be configured. Nothing blocks the network in tests today. `/verify` rows and manual checks start a real server too, and must never do so in a checkout that holds real secrets.

### 6.5 Sign-in

21. **Consent needs a person and a browser.** Opening one by surprise at start-up or during a scheduled pull would be disruptive, and impossible on an always-on box. The guide says the browser opens "the first time MILES runs the Google provider".
22. **The wait can hang.** With no timeout, an abandoned sign-in blocks a thread forever. In the desktop window, sign-in happens in a separate browser, so the window has to find out when it's done.
23. **Sign-in will expire.** A weekly expiry is possible (§2.7), so "sign in again" is an ordinary state. One provider failing must not affect the other.
24. **Nothing is proven against real services.** Mocks can be wrong in the same way as the code. Discovery, the numbered host, paging and consent can only be confirmed by the owner, after the credentials exist.

### 6.6 Interface

25. **The first complex screen, with no approved look.** The design rules forbid extra colours, so work and personal need another mark. An unattended run can't get the owner's approval.
26. **Week view in a small window.** The window can be as small as 800 x 600, and `docs/design.md` now says every screen must work at that size. Seven columns there leave roughly 90px each for text of at least 15px. The whole page scrolls, so headings and an all-day row can scroll away.
27. **Keyboard use of a grid** is new here: moving between days and weeks, reaching events, and returning to today. It must leave room for #49 (its `Ctrl K` hint is already in the design). Focus doesn't move when a section opens.
28. **Old data looks current.** After a failed pull the stored events still show, and the owner can't tell unless the view says when each source last succeeded. Nothing refetches, so a page left open overnight keeps yesterday's "today".
29. **Error details don't reach the UI.** `ApiError` carries only a status (§2.6), but "not configured", "sign in again" and "couldn't reach it" need different messages. #115 and #102 both plan to add the code, and neither has a PR.
30. **A render error blanks the whole app**, because there is no error boundary. Odd event data is a likely cause.

### 6.7 Delivery

31. **Parallel epics collide.** The head is `7029ccf01790`. #17 adds three more revisions (the first is PR #151), and #6 and #68 at least one each. Two heads fail `test_single_head_and_base` and stop MILES from starting, so whoever merges second re-points its `down_revision`; this already happened once (PR #151). The files in §2.11 also conflict as text: `uv.lock`, `src/miles/api/app.py`, `tests/conftest.py`, `registry.ts`, `styles.css`, the pinned tests and the docs above all.
32. **Shared decisions could be made twice:** the error shape, the `Host` check, hidden database values, button styles, the outline and line tokens, an error boundary, a fake start script and section sub-pages. Check `main` before adding any of them (§3.12). The import rule, the private folder check and blank secrets are already settled on `main`.
33. **Migrations run on the real database with no backup** (#40 isn't built). Calendar rows can be pulled again, but by then the same file may hold tasks or systems that can't.


### 6.8 Risks the design introduces

34. **Nothing in the two real providers is proven.** Every test runs against fakes written from documentation and library source. The Google request parameters (`maxAttendees`, `fields`, paging), the consent flow, iCloud discovery, the host check and repeat expansion on real data can all be wrong in ways the tests share. The owner-run rows in §3.13 are the only proof, and they run after merge.
35. **The iCloud gateway is hard to test below the library.** The `caldav` package brings its own HTTP stack, so the gateway is tested with a stand-in client, not with fake HTTP answers. Keep it as thin as possible, with all parsing in the pure part.
36. **The `icloud.com` host rule may be hard to enforce inside the library**, which follows discovery and redirects by itself. If the library gives no hook, the gateway checks each address it is handed before using it, and the gap that remains is recorded in `docs/TODO.md`.
37. **Recognising the owner's own declined answer on iCloud is a guess.** It matches the invite's attendee address against the Apple ID. An invite sent to another of the owner's addresses isn't recognised, so a declined event would still show. Google marks the owner's entry itself, so it isn't affected.
38. **`external_key` for iCloud occurrences changes when a series is moved.** Moving a whole repeating event gives every occurrence a new key, so the rows are replaced and their ids change. A later feature that hangs data on one occurrence must expect that, or use `series_key`.
39. **Deleting on a complete answer trusts the provider.** A provider bug that returns a complete but wrong empty list removes that calendar's events in the window until the next good pull. Nothing else depends on those rows yet. A later feature that does must revisit this (§3.14, "hard delete").
40. **Old events go stale silently.** Events that have passed out of the window's back edge are kept as last seen and never corrected.
41. **The computer's zone is the owner's zone only on the owner's PC.** On an always-on box (#16), which may run in UTC, "today", the window and floating times would be wrong. #16 must add a zone setting then. On Windows, the operating system's rules for past years can differ from the real ones, which could shift old events by an hour.
42. **Hourly pulls of a failing source.** The 15-minute gap and the stop on sign-in failures limit it, but an `unreachable` source is retried every 15 minutes while MILES is open. Each try is one or two small requests.
43. **A wrong iCloud password is tried once per start and on every manual refresh.** Many restarts with a wrong password could make Apple lock the app-specific password.
44. **The sign-in listener.** For up to 5 minutes a second local port is open, on loopback only, run by the library. The library handles one request, so a stray first request ends the attempt and the owner has to press the button again. The flow needs the default browser on the same machine.
45. **Requests from other web pages.** The API has no login. The JSON-only rule stops a plain cross-site form post from starting a pull or a sign-in, and the `Host` check (#86) stops another site's name being pointed at MILES. Without the `Host` check, events could be read by such a page, which is why the event routes wait for it (§3.12).
46. **Single-key shortcuts can clash with #49.** They work only while focus is inside the Calendar section and outside text fields, but #49's command line and global keys must be checked against `d`, `w`, `t`, `p`, `n` and `r` when it is built.
47. **The look is unapproved, and lists may not be what the owner expects from a "week view".** If the owner wants an hour grid, the views are rebuilt; the API and storage don't change.
48. **Proxy and `.netrc` settings on the computer** are honoured by the provider libraries' HTTP stacks. A proxy would see the traffic's destination, and a `.netrc` entry for a Google or iCloud host could interfere with sign-in. Explicit credentials are always passed; the rest is recorded in `docs/TODO.md`.
49. **Start-up does a little more.** Checking the Google client file and the private folder happens at every start. It must stay free of network calls and must never raise.
50. **Two epics each adding a keyword to `create_app`** (#93 for the fake Claude client, this one for fake providers) conflict as text and make the signature grow. A later epic may want one shared seam.
51. **Hand-written types on both sides.** The frontend's calendar types are kept in step with the API by hand, and frontend tests use invented answers, so drift shows only in a run against the real backend (the `/verify` rows).

## 7. Assumptions and open questions

### 7.1 Decided by the owner (not open)

- Events marked "free" are stored with that mark and shown, but don't count as busy time (confirmed 2026-12-18; `plan/MASTER_PLAN.md` on `planning/session-2`).
- Every calendar in both accounts is pulled (default shown 2026-12-18).
- The pull window is one month back to six months ahead (default shown 2026-12-18).
- Declined invites are hidden (default shown 2026-12-18).
- The week starts on Monday (default shown 2026-12-18).
- Days roll over at midnight (2026-12-18).
- One error format across MILES, `{detail, code, errors?}`, as built in PR #149 (2026-12-18).
- Credential setup is deferred; the epic is built and tested with mocked providers (issue comment).

### 7.2 Assumptions

**(review)** marks one that changes behaviour, stored data, security or dependencies, and that the owner should look at.

Dependencies and stack:

- ASSUMED: these Python packages are added, all outside the approved stack: `google-auth-oauthlib` and `google-auth` (Apache-2.0, Google sign-in and authorised calls, bringing `requests`, `cryptography` and others), `caldav` (used under its Apache-2.0 option, bringing `niquests`, `lxml` and others), `icalendar` (BSD), `recurring-ical-events` (LGPL-3.0, with `x-wr-timezone`, also LGPL) and `tzdata` (Apache-2.0) (because the issue requires Google OAuth and CalDAV, the approved stack has nothing for either, and hand-written CalDAV and repeat expansion can't be proven without credentials). About 26 packages in all. **(review: dependencies and licences)**
- ASSUMED: no scheduling library; the standard library's `asyncio` and `threading` are used (because one periodic check doesn't need one).
- ASSUMED: no frontend dependency is added, so no date or calendar library (because the server sends local times and the views are lists).
- ASSUMED: if a package has no build for Python 3.15 on Linux, the task stops and asks the owner (because `docs/architecture.md` says so).

Credentials and sign-in:

- ASSUMED: the credential names in the issue win over the setup guide on `main` (because the issue says "exact names", and the guide is already corrected on `planning/session-2`).
- ASSUMED: `private/secrets/...` in the issue means `<MILES_PRIVATE_DIR>/secrets/...` (because `private` is that setting's default, and tests must be able to redirect it).
- ASSUMED: the Apple ID is held as a secret setting, like the password (because it's a personal email address and must never be printed).
- ASSUMED: the owner starts the Google sign-in with a button in the Calendar section, and MILES never opens a browser by itself; the setup guide's "the first time MILES runs the Google provider" is rewritten (because a surprise browser at start is disruptive, and with a 7-day expiry the step may be weekly, so it has to be one key press where the message appears). **(review: behaviour)**
- ASSUMED: the consent uses the library's loopback listener on a free port with a 5-minute limit, and forces the consent prompt (because a callback route outside `/api` is forbidden, and a refresh token must be issued every time). **(review: security)**
- ASSUMED: a Google client file that isn't the Desktop type, or names endpoints other than Google's, counts as not configured (because a changed file could send the sign-in elsewhere). **(review: security)**
- ASSUMED: secrets are checked once at start, so adding one needs a restart (because every other setting works that way).
- ASSUMED: this epic can merge without any check against real accounts, with owner checks listed for later (because the owner has deferred the credentials).

What is pulled and stored:

- ASSUMED: the fields kept for an event are title, location, description, start, end, all-day, busy or free, the owner's own response, and the three identity keys; **attendees, organisers and everything else about other people aren't stored, and for Google aren't downloaded** (because #73 needs titles and descriptions, no named consumer needs the guest list, and it's other people's data). **(review: stored data)**
- ASSUMED: descriptions are stored and returned by the API but not shown in the UI (because #73 needs them and the views have no detail panel).
- ASSUMED: text is cut at 300 characters (title, location) and 4,000 (description), and control characters are removed (because invites are untrusted and can be very long). **(review: stored data)**
- ASSUMED: a declined invite isn't stored at all, and an event that becomes declined is removed at the next pull (because one filter at the source is safer than a filter every consumer must remember). **(review: stored data)**
- ASSUMED: Google working-location entries aren't stored; birthdays, focus time and out-of-office entries are stored as ordinary events with Google's own busy or free mark (because a working location is a place, not an event, and nothing asks for it). **(review: stored data)**
- ASSUMED: cancelled events aren't stored.
- ASSUMED: "every calendar" means every calendar the account lists, ticked or not, including subscribed ones such as holidays and birthdays, but not calendars the owner has hidden from the list in Google, and not iCloud reminder lists (because that is what the two services return by default). **(review: behaviour)**
- ASSUMED: Google is tagged work and iCloud personal as a fixed rule for each source, stored on each calendar's row (because the issue pairs them that way and describes no per-calendar choice).
- ASSUMED: a repeating event is stored as its occurrences inside the window (because Google returns them that way and consumers want plain rows).
- ASSUMED: an event that left the source is deleted from MILES, and row ids are otherwise stable (because nothing refers to events yet, and keeping cancelled events for ever keeps other people's text). **(review: stored data)**
- ASSUMED: events older than the window's back edge are kept as last seen and never deleted by a pull (because deleting history needs extra code nobody asked for, and later features may want past days).
- ASSUMED: the same event in both accounts is stored and shown twice (because de-duplication isn't in the issue; `ical_uid` is kept so it can be added).
- ASSUMED: a calendar that fails while others succeed leaves its stored events alone, and the source is marked `partial` (because one broken subscribed calendar shouldn't freeze the account or wipe data).

Pulling and time:

- ASSUMED: "at least daily" is met by pulling a source when its last success is an hour old while MILES is open, and at start; a failing source is retried no sooner than every 15 minutes; neither is a setting (because there is no always-on box until #16, daily is a floor, a day-old calendar would mislead planning, and a pull is a few small read calls). **(review: behaviour)**
- ASSUMED: after a sign-in or password failure, automatic pulls of that source stop until the owner acts or MILES restarts (because repeated attempts with a bad password could lock it).
- ASSUMED: every pull reads the whole window again; no sync tokens (because Google's can't be combined with a time window).
- ASSUMED: the owner's zone is the computer's zone, with no setting (because #17 and #3 chose the same, and it needs no setup). **(review: behaviour, matters for #16)**
- ASSUMED: a time with no zone, or with a zone that can't be resolved, is read in the owner's zone (because that is what the calendar apps do for floating times).
- ASSUMED: the window's "month" is a calendar month, with the day clamped at a shorter month's end.
- ASSUMED: this epic changes two statements in `docs/architecture.md`, "no outbound network calls" and "no background jobs" (because the issue requires both).

API and UI:

- ASSUMED: the API takes and returns local dates and local times with their offset, and `today`, and the browser converts nothing (because one authority avoids disagreements and zone-dependent tests).
- ASSUMED: the events range is limited to 62 days per call (because no view or named consumer needs more).
- ASSUMED: the two `POST` routes accept only JSON (because the API has no login and a web page could otherwise trigger them). **(review: security)**
- ASSUMED: routes that return events don't merge before the `Host` check (#86) is on `main`, and calendar routes use PR #149's error body and wait for it (because events are the first private data behind the API, and the owner fixed the one error format). **(review: security, sequencing)**
- ASSUMED: the day and week views are time-ordered lists, seven columns for the week when the window is wide enough and stacked below that, not an hour grid (because `docs/design.md` has an approved list part and none for a grid, lists stay readable at 800 x 600, they work with the keyboard and a screen reader, and they can be tested without layout; #13 will need a time grid of its own design). **(review: behaviour and look)**
- ASSUMED: work and personal are told apart by a written mark, not a colour (because `docs/design.md` forbids extra accent colours).
- ASSUMED: the week view is the default, and the view and date live in the query string (because "done" names the week view, and it needs no change to the section registry).
- ASSUMED: the section's keys are `d`, `w`, `t`, `p`, `n` and `r`, handled inside the section until #49 exists (because hard rule 7 asks for shortcuts and the shared registry isn't built). **(review: behaviour)**
- ASSUMED: the look ships as a proposal with screenshots, recorded in `docs/design.md` as not yet confirmed (because an unattended run can't show the owner a mockup first). **(review: look)**
- ASSUMED: a fake-provider start script outside the product is added for `/verify` and screenshots (because there is no other way to see the section with data and without credentials).
- ASSUMED: the test suite gains a guard that refuses connections to anything but loopback (because this is the first feature that could reach a real service from a test).

Process:

- ASSUMED: the follow-up issue for calendar rules and protected time is opened by this epic's last piece of work, and `plan/MASTER_PLAN.md` is left to the planning session (because the issue says to open it, and the plan is edited only on the planning branch).

### 7.3 Questions for the owner

None of these blocks the work; each has an assumption above.

1. Is a list-style week acceptable, or do you want an hour grid in this epic?
2. Are the new packages and their licences acceptable (two are LGPL)?
3. Is one hour the right freshness while MILES is open?
4. Should declined invites and working-location entries be kept in the database after all, hidden?
5. When you create the Google client: Internal, or External in "Testing" (a new sign-in every 7 days)? The design handles both.
