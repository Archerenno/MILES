# ML-50 Garmin runs (read-only pull): Scope

Source: issue #411. Consumer: #408 (ML-49, "Next run").

## 1. Problem and outcome

Today MILES holds no runs. The running programme (#408) needs each run's date and time, distance, duration, pace, heart rate and climb, and the owner would have to type them in.

**When this is finished:**

- The owner creates a Garmin Personal API key once, pastes it into `.env` by following a short guide, and restarts MILES. Nothing else is entered.
- A run recorded on the watch is in MILES within about an hour of reaching Garmin Connect, or at once after a refresh, with no input. The first pull brings in the last 90 days.
- Pulling again never makes a second copy. A run edited in Garmin shows its new values. A run deleted in Garmin, or changed to another activity type, stops being listed.
- Stored runs can be read with no network and when Garmin is down.
- A correction to a stored run, made through MILES's API, still holds after any number of later pulls.
- A **Runs** section shows when the last pull worked, the stored runs, and one plain line saying what to do when the key is missing, refused, or probably about to expire. The key `r` refreshes.
- With no key, a refused key or no network, MILES starts and works as before.
- #408 can read runs and their corrections through one service function and one route.

**How anyone can see that it works**

| Observation | How |
|---|---|
| New, repeated, edited and deleted runs | Automated tests with the fake provider, and `npm run fake-garmin` by hand |
| A correction survives a pull | An automated test through the HTTP routes: correct, pull, read. No part of #408 is needed |
| A failed, partial or cut-off pull removes nothing | Automated tests, one for each way a pull can fall short (section 3.6) |
| No key, refused key, no network | Automated tests of the status route and of starting; the fake start script for the wording |
| The key and location data are never stored, logged or returned | Automated tests that search the database, log output, error text and responses for marker values |
| Which fields real runs have | The owner runs `miles garmin check` once. Its output holds no values and is posted on #411 |
| One real pull | The owner follows `docs/manual-tests/garmin-real-pull.md` |

## 2. Codebase context and integration points

Read at `origin/main` `763dca8`, 2026-12-31. "Merged" means on that commit. Paths are from the repo root.

### 2.1 What exists for Garmin or runs today

- **No code, table, setting, route, screen, test or guide.** "Garmin" appears only in planning text and in `CLAUDE.md` hard rule 5, which already names the Garmin pull as an allowed read-only exception.
- `plan/MASTER_PLAN.md` still records the 2026-12-17 "No Garmin data" decision and the 2026-12-23 note on it. It has no ML-50 row.
- **"Run" already has a meaning in MILES:** a focus-timer work session. Taken names include the table `work_run`, the module `miles.timer.runs`, the activity kind `work_run` and `docs/manual-tests/focus-timer-runs.md`.

### 2.2 The calendar (epic #5): merged, open and planned

The issue names this as the pattern to follow. Design: `plan/epics/issue-5-calendar/scope.md`. As-built rules: the ML-07 rows of "Where code goes" in `docs/architecture.md`, and the "Calendar tables", "Calendar service" and "Calendar routes" bullets of `docs/conventions/backend.md`.

| Part | State |
|---|---|
| Settings, packages, tables, provider contract, store, service, coordinator, scheduler, three routes, Google and iCloud providers, fake start script, Calendar section with day and week views, status lines and refresh (T1 to T15, T17 to T21) | Merged |
| Google sign-in (#170, T16) | Open draft PR #272, on hold. Changes `app.py`, `api/calendar.py`, `calendar/service.py`, `calendar/sources.py`, `tests/conftest.py` and `tests/fake_calendar.py`, and adds `calendar/sign_in.py` |
| Sign-in button (#176, T22), closing task with the final guide (#177, T23) | Open issues, not built |
| New look for the week view and a separate status panel (#394) | Open; needs an approved mockup first |

`frontend/src/api/calendar.ts` already has `signInToGoogle` and the `signing_in` state, but `main` has no backend for either.

### 2.3 How the merged calendar works

**Provider contract** (`src/miles/calendar/model.py`)
- `CalendarProvider` is a `Protocol`: a `source` and one synchronous `pull(window)`. It returns frozen dataclasses (`PulledCalendar`, `PulledEvent`) and never touches the database.
- It raises only `ProviderError(category, error_class)`. Categories: `needs_sign_in`, `auth_failed`, `unreachable`, `rejected`. The class blocks `__cause__` and `__context__`, so no traceback shows the library's error. Providers raise it outside the `except` block.
- `PulledCalendar.complete` says whether everything was read. Only a complete answer may delete stored rows.
- `Window` is a pair of local dates with an exclusive end: one month back to six months ahead.

**Choosing a provider**
- `check_sources(settings)` (`sources.py`) decides at start whether a source is configured. It uses no network or library, never raises, and returns fixed names only (`missing`, `reason`).
- `build_providers` (`providers.py`) builds a provider only for a configured source and imports its module only then.
- `create_app(settings, calendar_providers=None, calendar_auto_pull=True)` (`src/miles/api/app.py`) is the only way to inject fakes. **There is no fake setting or mode in the product.**
- `FakeCalendarProvider` (`tests/fake_calendar.py`) has queued answers or errors, records windows, and can `hold()` and `release()` a pull.
- `npm run fake-calendar` runs `tests/fake_calendar_server.py`: the real app with invented data, refusing any path outside the temporary folder. A test fails if anything in `src/` mentions it.

**When pulls happen**
- `scheduler.run` is one asyncio task, started by the app's lifespan only when a source is configured. It checks at once, then every 60 seconds, in a worker thread. It compares clock times, so a computer that slept catches up.
- `is_due` (`due.py`): the last success is at least 1 hour old and the last attempt at least 15 minutes old. Times in the future are ignored.
- After a refused sign-in, that source isn't pulled automatically again until a manual refresh gets past the sign-in, or MILES restarts. This is held in memory only (`Coordinator.refused`).
- `Coordinator` runs one pull at a time on one daemon thread. `start` returns `False` if one is running. `stop` waits at most 1 second; the server's own limit is 2 (`src/miles/server.py`).
- There is no longer back-off and no use of `Retry-After`. A 429 is `unreachable`, so it is tried again after 15 minutes. A manual refresh has no minimum gap.

**Storing** (`store.py`)
- `pull_source` asks the provider with no transaction open, then reconciles in one short transaction.
- Rows match on a natural key and are updated in place, so ids are stable. A stored row inside the window that a complete answer lacks is **hard-deleted**. Rows outside the window are left alone.
- `last_success_at` and the covered dates move only on full success. A failed write is rolled back and recorded as `storage_failed`.
- `_copy` overwrites every stored field on each pull.

**Status and messages**
- `CalendarService.status` works out one `state` per source: `not_configured`, `needs_sign_in`, `never_pulled`, `ok`, `partial`, `auth_failed`, `unreachable`, `rejected`, `storage_failed`.
- The API sends codes, fixed names and times only. All wording is in `frontend/src/calendar/status.ts`.

**HTTP** (`src/miles/api/calendar.py`)
- `GET /api/calendar/status`; `POST /api/calendar/refresh` (an empty JSON object, 202, `started`); `GET /api/calendar/events` (local dates, exclusive end, at most 62 days).
- Handlers are plain `def` and take `CalendarDep` and `SessionDep` (`src/miles/api/deps.py`). The router is registered in `src/miles/api/router.py`.

**Frontend**
- `frontend/src/calendar/useCalendar.ts`: loads on opening, on focus and every 5 minutes, polls every 2 seconds during a pull, and applies status answers in the order they were asked for.
- `Sources.tsx`: one muted line per source, in the attention colour when something needs doing, naming the setup guide when not configured.
- Refresh is the key `r`, only while Calendar is open (`frontend/src/calendar/actions.ts`).

**Reuse.** All of this is typed to the calendar: `Source` is `"google" | "icloud"`, and the coordinator, scheduler, due rule and `ProviderError` live inside `miles.calendar`. A sibling service package may not import them (section 2.6). No shared pull code exists.

### 2.4 Settings, secrets and log safety

- **A setting** is a field on `Settings` (`src/miles/config.py`) plus a line in `.env.example`. Secrets are `SecretStr | None`, and the shared `_blank_is_unset` validator turns a blank value into `None`. Fourteen settings exist, none for Garmin. Changes take effect only after a restart.
- **Tests and scripts that list every setting:** `test_settings_has_exactly_expected_fields` and `test_env_example_matches_settings_defaults` in `tests/test_config.py`, `fake_settings` in `tests/fake_claude_server.py` (also used by the fake-calendar script), and the count and names in "Settings" in `docs/architecture.md`.
- **Files with secrets** live in `<private_dir>/secrets/`. Code that opens them calls `check_private_dir` first and writes with `write_bytes_atomic` (both in `src/miles/privatefiles.py`).
- **There is no general log redaction.** Each module logs fixed text and an exception's class name only. Each library wrapper holds its library's loggers at `WARNING` (`_LIBRARY_LOGGERS` in `google/provider.py`, `_silence_sdk_logging` in `src/miles/ai/client.py`). Only the iCloud gateway rewrites library log records.
- `google/provider.py` holds the `google`, `urllib3`, `requests`, `oauthlib` and `requests_oauthlib` loggers at `WARNING`, but only once a `GoogleProvider` is built.
- The server's access log prints URLs, so personal values never go in a URL.
- **Read-only is enforced in code:** `ReadOnlySession` in `google/provider.py` offers only `GET` to one fixed address, with a 30-second timeout and redirects refused.

### 2.5 Storage, migrations, backups and activity history

**Tables**
- A model subclasses `MilesModel` (`src/miles/db/base.py`), which gives `id`, `created_at` and `updated_at`. Instants use `UTCDateTime`, which refuses naive values. Exact decimals use `DecimalText`.
- Fixed values are text with a named `CHECK`. Composite unique constraints are named by hand. Tables that may lose rows use `sqlite_autoincrement`.
- The module must be imported in `src/miles/db/models.py`. The known tables are also pinned in `tests/test_db_base.py` and `tests/test_db_migrate.py`, and listed in "Model registry" in `docs/architecture.md`.

**Migrations.** One chain of 11 revisions with one head:

`0ce10d6767db` > `7029ccf01790` > `ebd7a3d25ed5` > `7353c1d58eb8` > `fcd812f39f71` > `a9771580536e` > `e21617475b99` > `5a33d614a692` > `eefb818b2246` > `688671996607` > **`c67db60c36c0` (head, `system_change`)**

Open PRs that add a revision:

| PR | Revision | Parent | Note |
|---|---|---|---|
| #342 feedback notes | `e5f86ff8fbdb` | `c67db60c36c0` | On the current head |
| #438 park and flow | `d4ef9a47a572` | `688671996607` | Behind the head; must be re-pointed |
| #406 older messages | `b41c9e7d2a05` | `688671996607` | Behind the head; must be re-pointed |

`test_single_head_and_base` in `tests/test_migrations_layout.py` fails if there are two heads. Migrations run by themselves at every start, on the owner's real database.

**Backups (epic #40).** Nothing has to be registered: `take_snapshot` copies the whole database and `write_archive` adds the private folder, so new tables and files are included. `.env` is not in a backup. Merged: the container, settings, archive, restore check and file naming (#363 to #367). Not merged: running a backup (#368, PR #446), `verify` (#371, PR #447), and the schedule, restore and UI. So no automatic backup runs yet.

**Activity history (`miles.activity`)** records what the owner did or decided. A new kind goes in `KINDS` in `src/miles/activity/entries.py`, with no migration. The calendar records nothing, and its import guard forbids it. Issue #411 doesn't ask for an entry.

### 2.6 Where code can live

- Imports go one way: `config` < `db` < service packages < `api` < `server` < `cli`. A service package may import `miles.config`, `miles.privatefiles`, `miles.db`, itself and `miles.activity`, **not another service package**.
- Each package has its own guard test (`tests/test_calendar_imports.py` is the closest model; it also pins which module may import each outside library). `_is_allowed` in `tests/test_api_imports.py` and the dependency table in `docs/architecture.md` list every package.
- The app's lifespan in `src/miles/api/app.py` builds services after the migrations and stops them before the engine is disposed.
- **Time helpers are private to packages.** `miles.calendar.localtime`, `miles.activity.localday`, `miles.timer.localday` and `miles.tasks.clock` each do part of the job. All take the zone as a parameter, with `None` meaning the computer's. Tests patch `miles.db.base.utc_now`.

### 2.7 Local corrections to pulled data

**None exist.** No table holds a pulled value beside the owner's value, and nothing stops a pull overwriting a field, because calendar data is never edited in MILES. The nearest patterns:

- The timer's `fix` changes a flagged run once (`miles.timer.runs`).
- Lapses are stored apart and applied when the hours are read, so the original run is never changed (`miles.timer.totals`).
- `set_reason` can be set once on an activity entry.
- Systems use `expected_version` and `expected_state_version` to refuse a stale write (`miles.systems.service`).

### 2.8 What reaches Claude

- `miles.ai.service` makes every Claude call. Chat (`src/miles/ai/conversation.py`) sends the conversation, the system document, and matches from the owner's files.
- `miles.ai.files` reads fixed places in the private folder: `.md` and `.txt` directly in `systems/`, `.txt` directly in `notes/` and `reminders/`, `onenote/lists.md`, `goals.txt` and `orbit/tickets.md`. **Text about runs in any of those can be sent.**
- Chat reads no feature table and gives Claude no tools. `send_message` accepts `extra_sections`, meant for data such as calendar events, but nothing on `main` passes any. That is the path by which stored data could later reach Claude.
- The system prompt (`src/miles/ai/context.py`) tells Claude it can't see the calendar or tasks. It doesn't mention runs.

### 2.9 Frontend

- Sections are entries in `frontend/src/sections/registry.ts`: Home, Chat, Calendar, Hours, Systems. A section `id` is stored in the activity history, so it can never be renamed or reused.
- Actions and shortcuts are entries in `frontend/src/actions/registry.ts`; a test catches clashes. Global keys in use: `l`, `?`, `Ctrl+K`, `Alt+H`, `Alt+S`, `Alt+N`, `Alt+O`, `Alt+X`, `Alt+W`.
- API calls go through `apiFetch` and `apiWrite` (`frontend/src/api/client.ts`), with hand-written types.
- Shared parts: `frontend/src/ui/` (dialog, status message, row grid, dates, write queue) and `frontend/src/forms/`.
- **There is no settings, connections or status page.** Calendar's status is inside Calendar.
- Layout is changing: #440 rebuilds Home and removes the Hours section, and PR #442 removes days off and the Systems link. #408 owns the "Next run" screen.
- The look follows `docs/design.md`. Its Calendar part, including the status lines, is marked as not yet confirmed by the owner.

### 2.10 What #408 needs from this feature

| #408 uses | For |
|---|---|
| Date and local time of each run | The rolling window, a break, a run the day after another, the weekly event (by day and time) |
| Distance | The limit (longest single run in the window), guessing the type |
| Pace and heart rate | Guessing the type, pace steps |
| Climb | Guessing whether it was hilly |
| Edits to any detail, leaving a run out, adding a run by hand | **#408 lists these in its own scope** |
| Limits that update when a run arrives, changes or goes | Recalculation from stored runs |

#411 requires that corrections survive a pull, while #408 owns the correcting. The issues don't say which one builds the edit storage, route or screen. "How it went", run types and guesses belong to #408.

### 2.11 Garmin Personal API: what was read

Read on 2026-12-31 without an account or key. Nothing here was tried against the real service.

Sources:
- **[G]** Guide: https://developer.garmin.com/gc-developer-program/personal/personal-api/
- **[F]** FAQ: https://developer.garmin.com/gc-developer-program/personal/personal-faq/
- **[S]** API reference: https://developer.garmin.com/gc-developer-program/personal/swagger-docs/ . The page is drawn by JavaScript and has no text of its own. The OpenAPI 3.0.1 document ("Garmin Connect Personal API", 1.0.0) was read from the script that the page loads.
- **[C]** Client source, README and `pyproject.toml`: https://github.com/garmin/connect-personal-api-python (last commit 2026-11-20)
- **[P]** https://pypi.org/pypi/garmin-connect-personal-api-python/json

**Key and token**

| Fact | Source |
|---|---|
| The owner creates the key at https://connect.garmin.com/app/settings/personalApiToken . It is shown once | [G] [F] |
| Lifetime is chosen at creation: 30, 90 or 180 days, or one year | [F] |
| Garmin emails the owner about a week before expiry. Status and expiry date show on Garmin Connect Web | [F] |
| Deleting a key also stops its access tokens | [F] |
| The key only buys an access token: `POST https://personal.connectapi.garmin.com/personalapitoken-service/personal-api/personal-api-key/token` with `Authorization: ApiKey <key>` | [G] |
| A token lasts 24 hours or until the key expires, whichever is first. There are no refresh tokens; ask again | [F] |
| The answer is the bare token text, a JWT whose `exp` gives its expiry | [C] `auth.py` |
| **The key's own expiry date isn't returned** by any documented endpoint or by the client | [S] [C] |

**Listing activities:** `GET /activitylist-service/activities/search/activities` [S]
- `startDate` and `endDate` are `YYYY-MM-DD`, both inclusive, compared with the activity's **local** start date.
- `start` is a zero-based offset. `limit` defaults to 99 in the reference; the client sends 20. No maximum is stated.
- `sortBy` defaults to local start and `sortOrder` to `desc`.
- `activityType` takes a parent type such as `running`; `activitySubType` a child such as `trail_running`. An unknown or mismatched type is a 400.
- `excludeChildren` defaults to true, which leaves out the legs of a multisport activity.
- The answer is a plain array with no total and no next-page marker. No match gives an empty array.

**Fields of a listed activity** (`SummarizedActivityDTO`) [S]. No field is marked as required.

| Needed | Field | Unit or form |
|---|---|---|
| Identity | `activityId` | 64-bit integer |
| Start | `startTimeLocal`, `startTimeGMT` | `yyyy-MM-dd HH:mm:ss`, no offset |
| | `beginTimestamp` | Milliseconds since 1970 |
| Distance | `distance` | Metres |
| Duration | `duration`, `movingDuration`, `elapsedDuration` | Seconds, with decimals |
| Pace | No pace field. `averageSpeed`, `avgGradeAdjustedSpeed` | Metres per second |
| Heart rate | `averageHR`, `maxHR` | Beats per minute |
| Climb | `elevationGain`, `elevationLoss` | Metres |
| Type | `activityType` (`typeId`, `typeKey`, `parentTypeId`) | |
| Typed in by hand | `isManualActivity` | True or false |

**By the reference, every field the programme needs is in the list answer.** Whether the owner's runs fill them is still the issue's "check first" step.

The same answer also holds data MILES must not store: start and end latitude and longitude, `locationName`, the owner's names and picture addresses, free text (`activityName`, `description`, `comments`) and much other health data. No parameter to choose fields is documented.

**One activity:** `GET /activity-service/activity/{activityId}` [S]
- Adds `averageMovingSpeed`, the activity's time zone, and `metadataDTO` with `lastUpdateDate`, `uploadedDate`, `isOriginal`, `trimmed` and `manualActivity`.
- Its times use ISO form (`2022-08-10T09:47:59.031`), unlike the list. An unknown id is a 404.

**Activity file:** `GET /download-service/files/activity/{activityId}` returns the original file as a ZIP [S]. The client holds it all in memory [C]. The format inside isn't stated.

**Changes and deletions** [S]
- There is no "changed since" filter, deleted list, webhook or push.
- The list answer has no last-updated field; only the single-activity answer does.
- So a deletion shows only as an absence from the list (or a 404), and an edit only as different values.

**Limits and errors**
- Limits exist, may change, and have no published numbers. Garmin asks apps to slow down when refused [F].
- The reference documents 400, 401, 403, 404 and 500. It doesn't mention 429 or `Retry-After` [S].
- The API holds "commonly used" attributes and may lack things the app shows [F].

**Garmin's Python client** [C] [P]

| | |
|---|---|
| Package | `garmin-connect-personal-api-python`, imported as `garmin_personal_api` |
| Version | 1.1.0 (2026-11-20). First release 1.0.0 (2026-10-21). Classed as Beta |
| Python | 3.12 or later. Classifiers stop at 3.14, so 3.15 is allowed but not claimed |
| Depends on | `requests>=2.31,<3` only. `uv.lock` already has 2.34.2 through other packages, though `pyproject.toml` doesn't declare it |
| Licence | Apache-2.0 |
| Style | Synchronous, 30-second timeout, returns undecoded JSON values with no typed models |
| Covers | Every read above, plus sleep, weight and other health data that is out of scope. No method writes |
| Retries | None. No special handling of 429 |

How it behaves where MILES has rules:
- It **writes the access token in plain text** to `~/.config/garmin/connect-personal-api-bearer-token.json` by default. The path can be changed, but `obtain_token` always writes a file.
- `resolve_api_key` also looks in `GARMIN_PERSONAL_API_KEY` and a file in the home folder. A key can be passed in directly instead.
- `GARMIN_PERSONAL_API_BASE_URL` changes the address that the key is sent to.
- `HttpError`'s message holds the address and the **whole response body**. Network errors are raw `requests` exceptions.
- It logs request paths with their query, including activity ids and dates, at `INFO` to the `garmin_personal_api` logger.
- It follows redirects and honours proxy and `.netrc` settings, as `requests` does by default.
- Both classes accept a `requests.Session`, which allows tests without a network.

**Not confirmed; don't treat as known**
- The rate limits, and what a refusal looks like.
- What a refused, expired or deleted key gets from the token address. It isn't in the reference.
- The largest `limit`, and whether paging is stable while activities change.
- Whether `activityType=running` returns every subtype, such as treadmill, track and trail.
- How soon a run appears after the watch syncs, and how soon edits and deletions show.
- Whether `averageSpeed` uses `duration` or `movingDuration`, and which fields are missing for treadmill or hand-entered runs.
- Whether the client works on Python 3.15.
- Garmin's Terms and the Supplemental Terms for Personal API Access. The FAQ names them; they weren't read. The FAQ says commercial use is prohibited, and allows training recommendations from your own data for personal use.

### 2.12 Tests, manual checks and documents

**Tests**
- `tests/conftest.py` clears variables starting with `MILES_`, `ANTHROPIC_`, `CALDAV_`, `PYTHON_CALDAV`, `OAUTHLIB_` and `GOOGLE_`. **`GARMIN_` isn't on the list.** `tests/test_isolation.py` tests the list.
- A guard for the whole run refuses every connection to another computer.
- Calendar fixtures to copy: `calendar_providers`, `calendar_app`, `calendar_client` (with automatic pulls off).
- CI runs on Linux in `Pacific/Auckland`, and installs with `uv sync --locked`. `npm run check` is the local equivalent.

**Manual checks** are in `docs/manual-tests/` and `docs/TESTING_AND_EVALUATION.md`. Its "Real services" list says which real services an agent may call. Garmin isn't on it, so the real pull is the owner's.

**Documents that will need changes**
- `docs/architecture.md`: components, dependency table, "Where code goes", model registry, routes, settings, commands, stack decisions, and two statements about background work and outgoing calls that name only the calendar and Claude.
- `docs/conventions/backend.md` and `frontend.md`, `.env.example`, `docs/design.md` for any new screen part.
- `docs/setup/`: no Garmin guide exists. `calendar-credentials.md` and `claude-api-key.md` show the style.

## 3. Technical concept

Every choice here that the issue doesn't state is also an `ASSUMED:` line in section 7.

### 3.1 Shape

A new service package, `miles.garmin`, built like `miles.calendar` but with one source. It imports only `miles.config`, `miles.db` and itself.

```
.env key ─> Settings ─> GarminProvider ──https──> Garmin (1 POST for a token, GETs for runs)
                              │ PulledRun values only
scheduler ─> coordinator ─> store ─> garmin_run, garmin_pull_state      (pulled values)
POST /api/garmin/refresh ──┘
PUT  /api/garmin/runs/{id}/correction ─> corrections ─> garmin_run_correction
GET  /api/garmin/runs, /status ─> service: pulled values + corrections = effective values
```

**Names.** "Run" alone already means a focus-timer session. In code, tables, routes, file names and documents this feature is always `garmin` or `garmin_run`. On screen it is "Runs", because Hours is the timer's screen.

| Part | Does | Never does |
|---|---|---|
| `GarminProvider` (contract) | Returns the runs in a date range, and says what became of one activity | Touches the database |
| Real provider | Gets a token with the key, makes the read requests, turns answers into `PulledRun` | Keeps, logs or raises anything from an answer except the named fields |
| Store | Reconciles pulled runs into `garmin_run`; records each attempt | Reads or writes `garmin_run_correction` |
| Corrections | Stores the owner's values for one run | Changes a pulled value |
| Service | Status, effective runs, starting a refresh | Makes a network call on a request thread |
| Coordinator, scheduler, due rule | One pull at a time on a background thread; decides when | |
| Routes | Four under `/api/garmin` | |
| Runs section | Status line, list of runs, refresh | Edits anything |

### 3.2 Talking to Garmin: MILES makes the requests itself

**Decision: Garmin's Python client is not used.** The issue allows this when the client doesn't fit the conventions, and it doesn't (section 2.11):

| The client | The rule it breaks |
|---|---|
| Always writes the access token to a plain-text file, by default in the home folder | Secret files live only in `private/secrets/`, behind `check_private_dir` |
| Puts the whole response body in its error text | An answer holds coordinates and names; nothing from a library error may be logged or shown |
| Reads `GARMIN_PERSONAL_API_KEY`, a key file and `GARMIN_PERSONAL_API_BASE_URL` from outside MILES | The key comes only from `Settings`, and goes only to one fixed address |
| Follows redirects; honours proxy and `.netrc` settings | The Google provider's `ReadOnlySession` refuses redirects |
| Beta, a month old, not declared for Python 3.15 | Each new dependency must be shown to install on 3.15 on Windows and Linux |

Wrapping it would mean replacing its token storage, its key lookup, its session and its errors, which leaves a URL builder. MILES needs three requests.

**The session.** One class in the real provider's module, on the pattern of `ReadOnlySession`, using `requests` (already installed, and already imported by the Google provider):

- Host fixed in code: `https://personal.connectapi.garmin.com`. No setting or variable changes it.
- It can send exactly three requests, and has no general `request` method:
  1. `POST /personalapitoken-service/personal-api/personal-api-key/token`, header `Authorization: ApiKey <key>`, no body.
  2. `GET /activitylist-service/activities/search/activities`, header `Authorization: Bearer <token>`.
  3. `GET /activity-service/activity/{activityId}`, same header, with a whole-number id only.
- Redirects are refused. `trust_env` is off, so no proxy variable or `.netrc` entry applies.
- Each request waits at most 10 seconds to connect and 30 to read. A whole pull has a 120-second limit, checked before each request.
- The `requests` and `urllib3` loggers are held at `WARNING` when the provider is built.

**The token** is held in memory only, never in a file or the database. MILES asks for one when it has none or the one it has ends within 5 minutes, so at most once per start and once a day. The token's end time is read from its `exp` claim without checking the signature; if that can't be read, the token is used for that pull only. If a read request answers 401, the token is dropped and one new token is tried once.

**Errors.** The provider raises only `GarminError(category, error_class)`, built like the calendar's `ProviderError`: raised outside the `except` block, with `__cause__` and `__context__` blocked. It carries a fixed category, the original exception's class name and, when Garmin sent one, a `Retry-After` number of seconds. Nothing else.

| Category | From |
|---|---|
| `key_refused` | 401 or 403 from the token address, or a second 401 on a read after a new token |
| `unreachable` | No connection, a timeout, the 120-second limit, 429, any 5xx |
| `rejected` | 400, 404 on the list, a redirect, an answer that isn't the expected JSON shape |

### 3.3 Provider contract

```
class GarminProvider(Protocol):
    def pull(self, window: Window) -> PulledRuns
    def look_up(self, activity_id: int) -> Literal["run", "not_a_run", "gone"]
    def key_expiry_hint(self) -> datetime | None      # section 3.8
```

- `Window`: two local dates, both inclusive, as Garmin's parameters are.
- `PulledRuns`: `runs: tuple[PulledRun, ...]`, `complete: bool`, `skipped: int`.
- `PulledRun` (frozen dataclass): `activity_id: int`, `started_local: str`, `started_at: datetime` (UTC), and optional `distance_m`, `duration_s`, `moving_duration_s`, `average_speed_mps`, `average_hr`, `max_hr`, `elevation_gain_m`.
- `look_up`: 404 is `gone`. 200 with a running type is `run`. 200 with another type is `not_a_run`. Anything else raises `GarminError`. A running type is one whose `typeKey` contains `run` (`running`, `trail_running`, `treadmill_running` and so on). A 200 with no readable `typeKey` counts as `run`, the safe answer.

**How the real provider lists runs**

- Parameters: `activityType=running`, `startDate`, `endDate`, `sortOrder=asc`, `limit=50`, `start` going up by 50.
- It stops at the first page with fewer than 50 items. After 10 pages it stops with `complete=False`.
- The same `activityId` on two pages is kept once.

**Reading one item: an allow-list.** The provider copies these fields and nothing else, then drops the answer:

| `PulledRun` | Garmin field | Rule |
|---|---|---|
| `activity_id` | `activityId` | Must be a whole number, or the item is skipped |
| `started_local` | `startTimeLocal` | Rewritten as `YYYY-MM-DDTHH:MM:SS`. Unreadable: skipped |
| `started_at` | `beginTimestamp`, else `startTimeGMT` read as UTC | Neither readable: skipped |
| `distance_m` | `distance` | The others are `None` when missing, not a number, or negative |
| `duration_s`, `moving_duration_s` | `duration`, `movingDuration` | |
| `average_speed_mps` | `averageSpeed` | Zero counts as missing |
| `average_hr`, `max_hr` | `averageHR`, `maxHR` | Rounded to whole beats |
| `elevation_gain_m` | `elevationGain` | |

A skipped item adds one to `skipped` and sets `complete=False`. A missing optional field does neither. Coordinates, `locationName`, `activityName`, `description`, comments, names, picture addresses and every other field are never copied into any object that outlives the parse.

### 3.4 Stored data

Three tables in one migration, all subclasses of `MilesModel`.

**`garmin_run`**: what Garmin last said. Only the store writes it.

| Column | Type | Note |
|---|---|---|
| `activity_id` | integer, unique | The natural key. Not sent to the frontend |
| `started_local` | text, `CHECK` on the form | Wall-clock time where the run happened |
| `started_at` | `UTCDateTime` | |
| `distance_m`, `duration_s`, `moving_duration_s`, `average_speed_mps`, `elevation_gain_m` | real, nullable | Garmin's units, unrounded |
| `average_hr`, `max_hr` | integer, nullable | |
| `removed_at` | `UTCDateTime`, nullable | Set when Garmin no longer has it as a run (section 3.6) |

**`garmin_run_correction`**: the owner's values. At most one row per run (`garmin_run_id`, unique, foreign key). Only the corrections module writes it.

| Column | Type |
|---|---|
| `started_local` | text, nullable, same `CHECK` |
| `distance_m`, `duration_s`, `pace_s_per_km`, `elevation_gain_m` | real, nullable, `CHECK` above 0 (climb: 0 or more) |
| `average_hr`, `max_hr` | integer, nullable, `CHECK` 1 to 300 |

A null column means "no correction; use Garmin's value". A row with every column null is deleted.

**`garmin_pull_state`**: one row, enforced by a `CHECK` on a fixed id.

| Column | Note |
|---|---|
| `last_attempt_at`, `last_success_at` | |
| `last_error`, `last_error_class` | A category from section 3.2, `storage_failed`, or null; and a class name |
| `last_partial` | True when the last success skipped items or stopped at the page limit |
| `failure_count`, `next_attempt_at` | The back-off (section 3.7) |
| `key_mark`, `key_first_ok_at`, `key_expiry_seen` | Section 3.8 |

**Not stored anywhere:** the key, the token, any raw answer, location, free text, the activity's type or name.

### 3.5 Effective values and pace

The service joins a run with its correction. For each field, the effective value is the correction when there is one, otherwise Garmin's.

**Pace is never pulled or stored as pulled; it is worked out when read**, by one pure function, in seconds per kilometre. The first rule that applies wins:

1. The corrected `pace_s_per_km`.
2. If distance or duration is corrected: effective duration ÷ effective distance × 1000.
3. 1000 ÷ `average_speed_mps`.
4. `duration_s` ÷ `distance_m` × 1000.
5. Otherwise null.

Rule 3 comes before rule 4 so that MILES shows the pace Garmin shows, whichever duration Garmin's average uses. The value isn't rounded by the backend.

### 3.6 Reconciling a pull

**The window** is today minus 90 days to today plus 1 day, in the computer's local dates, on every pull. One page of 50 normally covers it, so a normal pull is one request.

**Steps** (the provider is asked with no transaction open, as the calendar does):

1. `pull(window)`. A `GarminError` ends the pull: the attempt is recorded and no run is touched.
2. Read the stored `activity_id`s that are not removed and whose pulled `started_local` date is at least one day inside each end of the window.
3. Only if `complete` is true: those ids missing from the answer are candidates. For at most 10 of them, oldest first, call `look_up`. A `GarminError` here stops the look-ups; what was already learnt is kept.
4. In one short transaction:
   - A pulled run with a new `activity_id` is inserted.
   - A pulled run with a known `activity_id` has its pulled columns set in place and `removed_at` cleared. The row id never changes. `updated_at` moves only if a value changed.
   - A candidate that came back `gone` or `not_a_run` gets `removed_at`. One that came back `run`, or wasn't looked up, is left alone.
   - The state row is updated.

**A removal needs positive evidence.** Absence from a list only makes a run a candidate. It is removed only when Garmin answers for that one activity that it doesn't exist or isn't a run. So none of these can remove a run: a failed pull, a timeout, a skipped item, the page limit, a page shifted by a change during paging, a filter that stops matching, or an empty answer.

**Removal keeps the row.** A removed run isn't returned by the service or the routes, which is what "removed in MILES" means to the owner and to #408. Its row and its correction stay, because corrections exist nowhere else and no automatic backup runs yet. If the activity comes back, for example its type is changed back to a run, it returns with its correction.

**Runs older than the window** are left as they are. An edit or deletion in Garmin of a run more than 89 days old isn't seen.

**Garmin edits a corrected run:** the pulled columns take the new values and the correction still wins. The route shows both (section 3.9).

**A storage error** rolls the transaction back and is recorded as `storage_failed`. If that can't be recorded either, the service reports it from memory until the next attempt.

### 3.7 When pulls happen

A scheduler and a coordinator inside `miles.garmin`, written on the calendar's design but for one source. **The calendar's modules aren't shared or moved**, because a sibling package may not import them and PR #272 edits the same files.

- The scheduler starts in the app's lifespan only when a key is set. It checks at once, then every 60 seconds, and compares clock times.
- **Due** when both are true: the last success is at least 1 hour old or there is none; and now is at or after `next_attempt_at`, or that is null. A time in the future is ignored for the first test, as in the calendar.
- "At start" therefore means "at start if due". Restarting MILES several times in an hour makes one pull.
- **Back-off.** After a failed attempt, `failure_count` goes up by one and `next_attempt_at` is the end of the attempt plus 15 minutes × 2^(count − 1), at most 6 hours. If Garmin sent `Retry-After`, the longer of the two is used, at most 24 hours. A success sets the count to 0 and clears the time. Both are stored, so a restart doesn't reset them.
- **After `key_refused`** no automatic pull runs until MILES restarts or a manual refresh succeeds. The key is read at start only, so trying again can't help.
- **On request:** `POST /api/garmin/refresh` starts a pull whatever the due rule says, except when one is running, or the last attempt ended less than 60 seconds ago, or a `Retry-After` time hasn't passed.
- One pull at a time, on one daemon thread. Stopping sets a flag and waits at most 0.5 seconds; an unfinished pull is left behind and writes nothing. The app's total shutdown wait, with the calendar's, must stay within the server's 2 seconds.
- `create_app` gains `garmin_provider=None` and `garmin_auto_pull=True`, the only way to put a fake in. There is no fake mode in the product.

### 3.8 The key: setting, state and expiry

**Settings** (two, making 16):

| `.env` line | Field | |
|---|---|---|
| `MILES_GARMIN_API_KEY` | `garmin_api_key: SecretStr \| None` | Blank means not set |
| `MILES_GARMIN_KEY_EXPIRES` | `garmin_key_expires: date \| None` | Optional. Only to correct MILES's guess |

A `check_source(settings)` function says at start whether the key is set, with no network call. No key: no provider is built, no scheduler starts, and the status is `not_configured`.

**Expiry.** Garmin doesn't return the key's expiry date. MILES works out `expires_on` from the first of these that exists:

1. `setting`: `MILES_GARMIN_KEY_EXPIRES`.
2. `token`: a token whose life is more than 5 minutes short of 24 hours can only have been cut short by the key's expiry, so its `exp` is the key's expiry. The provider reports this through `key_expiry_hint`, and the store saves it as `key_expiry_seen`. It can only appear in the key's last day.
3. `guess`: the day this key first got a token (`key_first_ok_at`) plus 365 days. The guide tells the owner to choose the one-year lifetime and to put the key in on the day it is made, which makes the guess right.

The key is **expiring** when `expires_on` is 14 days away or less.

**Knowing that the key was replaced.** The guess must start again when the owner puts in a new key, including before the old one fails. `key_mark` holds the first 16 hex characters of SHA-256 over a fixed MILES prefix and the key. When the mark differs from the stored one at the first successful token, `key_first_ok_at` is set to now and `key_expiry_seen` is cleared. The mark can't be turned back into the key and is never sent to the frontend. It is the only thing derived from the key that is stored (flagged for review in section 7).

**Status states**, one at a time, first match wins:

| `state` | When | What the Runs section says (wording lives in the frontend) |
|---|---|---|
| `not_configured` | No key | Not set up, and names `docs/setup/garmin-key.md` |
| `key_refused` | Last attempt ended so | Garmin refused the key: make a new one, with the guide's name. If `expires_on` has passed, it says the key has probably expired |
| `unreachable` | Last attempt ended so | Can't reach Garmin; shows the last success and when it will try again |
| `rejected` | Last attempt ended so | Garmin didn't accept the request; nothing for the owner to do but report it |
| `storage_failed` | Last attempt ended so | Couldn't save the runs |
| `never_pulled` | No attempt has ended yet | Not pulled yet |
| `partial` | Last success had `last_partial` | Pulled, but some runs couldn't be read |
| `ok` | Otherwise | Last pulled at a time |

Beside any state, when the key is expiring: a line in the attention colour giving the date, saying "probably" when the basis is `guess`, and naming the guide.

### 3.9 HTTP

Handlers are plain `def`, take a `GarminDep` and `SessionDep`, and the router is registered in `src/miles/api/router.py`. Answers hold codes, fixed names, numbers and times only.

| Route | Body or query | Answer |
|---|---|---|
| `GET /api/garmin/status` | | `{state, pulling, last_success_at, last_attempt_at, next_attempt_at, error_class, key: {expires_on, basis, expiring}}`. `basis` is `setting`, `token`, `guess` or null |
| `POST /api/garmin/refresh` | `{}` | 202 `{started: bool, reason}`. `reason` is null, `pulling`, `too_soon`, `waiting` or `not_configured` |
| `GET /api/garmin/runs` | `start`, `end`: local dates, exclusive end, at most 366 days | `{runs: [...]}`, oldest first, by effective `started_local`. Removed runs are left out |
| `PUT /api/garmin/runs/{id}/correction` | Any of the seven correction fields; an unknown field is a 422 | The run, as below. 404 for an unknown or removed run |

A run in an answer:

```
{ "id": 12, "started_local": "2027-01-02T07:15:00", "started_at": "...Z",
  "distance_m": 8040.0, "duration_s": 2710.0, "pace_s_per_km": 337.1,
  "average_hr": 148, "max_hr": 171, "elevation_gain_m": 62.0,
  "corrected": ["distance_m"],
  "garmin": { "started_local": ..., "distance_m": 8012.3, "duration_s": ..., "pace_s_per_km": ...,
              "average_hr": ..., "max_hr": ..., "elevation_gain_m": ... } }
```

The top-level values are effective. `garmin` holds what Garmin last said, with its pace from rules 3 to 5. `PUT` replaces the whole correction: a field that is null or left out has no correction afterwards. `id` is MILES's own, so no Garmin id goes in a URL.

### 3.10 The boundary with #408

| | This epic (#411) | #408 |
|---|---|---|
| **Storage** | `garmin_run`, `garmin_run_correction`, `garmin_pull_state`, and the rule that a pull never writes a correction | Leaving a run out, runs added by hand, the run type, hilly or not, the weekly event, "how it went", every guess and its "is a guess" mark, the programme's rules. In its own tables, or in columns it adds |
| **Service and API** | Reading effective runs; setting and clearing a correction to the seven pulled details; status; refresh | Its own routes for everything in the cell above; working out limits |
| **UI** | The Runs section: status, read-only list, refresh | Every control that changes a run, the Next run screen, the next-morning line |

So a correction's storage and route exist here, and its screen is #408's. This epic's "survives the next pull" criterion is met by tests through `PUT` and `GET`, and by a `curl` step in the manual check.

`miles.garmin` is a service package, and a service package may not import another. How #408's code reads runs (an addition to the dependency table, as `miles.activity` has, or composing in `miles.api`) is #408's decision; nothing here blocks either.

### 3.11 Runs section

- A new entry in `frontend/src/sections/registry.ts`: id `runs`, label "Runs", path `/runs`. The id is permanent.
- Contents: the status line or lines of section 3.8; a list of runs, newest first, one row each: date and start time, distance in km, duration, pace per km, average heart rate, climb in metres. A corrected value carries a small muted mark. A missing value shows a dash. Nothing is editable.
- `r` refreshes while the section is open, registered like the calendar's. No new global shortcut.
- Loading and polling follow `frontend/src/calendar/useCalendar.ts`: on opening, on focus, every 5 minutes, and every 2 seconds during a pull.
- Shared parts from `frontend/src/ui/` are used; the calendar's `Sources.tsx` is the model for the status line, not imported from it.
- No ARIA roles, live regions or screen-reader text (hard rule 10).
- **An approved mockup comes first.** `docs/design.md` says to show the owner a mockup or screenshot before settling a new screen's look, and the repo's current practice for a new view (#394) is to wait for an approved mockup. Only this section waits for it.

### 3.12 The field check, and what depends on the owner

`miles garmin check` is a command that uses the real provider's session and the key from `.env`. It lists the last 90 days of runs, looks up the newest one, and prints only:

- the HTTP status of each request;
- how many runs came back, and how many per `typeKey`;
- for each field name in the list answer and in the single-activity answer: how many runs have it filled;
- whether each of the six things the programme needs is covered.

It prints no value of any field, no id, date or name, and writes nothing to the database or disk. Its output is safe to paste on #411.

**What truly depends on the owner**

| Work | Needs |
|---|---|
| `miles garmin check` itself | Nothing: built and tested against synthetic answers |
| Running the check | The owner's key |
| Confirming or adjusting the allow-list (section 3.3), the `running` filter, the page size and the refused-key statuses | The check's output |
| The Runs section | An approved mockup |
| The one real pull | The owner, after everything else |
| Everything else: settings, tables, contract, store, corrections, service, scheduler, routes, fake provider, fake start script, guide, documents | Nothing. It is built against the contract and the fake provider |

The contract in section 3.3 is the seam: the check can change only the real provider's field mapping and request parameters, not what the store, the routes or the screen receive. If a needed field turns out to be missing from the list answer, the provider's `PulledRun` simply carries `None` for it, and the finding is written on #411.

**The activity file is not parsed in this epic.** By the reference every needed field is in the list answer. If the check shows one is in neither JSON answer, the owner is told on #411; reading the file would need a parser for a format Garmin doesn't state, which is a new dependency and a separate decision.

### 3.13 Fake provider and tests

- `tests/fake_garmin.py`: `FakeGarminProvider` with queued answers or errors for `pull`, a table of answers for `look_up`, a record of the windows asked for, and `hold()` and `release()`.
- Fixtures `garmin_provider`, `garmin_app`, `garmin_client`, with automatic pulls off.
- `npm run fake-garmin` runs `tests/fake_garmin_server.py`: the real app on invented runs in a temporary folder. Each refresh moves to the next step of a fixed story: three runs; a fourth appears; one is edited; one is deleted; Garmin unreachable; key refused. A test fails if anything in `src/` mentions it.
- The real provider is tested through a `requests` transport adapter that answers from synthetic payloads. Those payloads carry marker coordinates, names and free text, and a marker key, so tests can prove none of it reaches the database, a log record, an exception, or a response.
- `tests/test_garmin_imports.py` pins the package's imports, and that only the real provider's module imports `requests`.
- A guard test: no module in `miles.ai`, and no chat route, imports `miles.garmin`.

### 3.14 Documents

- `docs/setup/garmin-key.md`: where to make the key, choose one year, paste it into `.env` the same day, restart. It says the key reads more than runs, and how to delete it.
- `docs/manual-tests/garmin-runs.md` (fake start script, including the `curl` correction step) and `garmin-real-pull.md` (owner only).
- `docs/architecture.md`, `docs/conventions/backend.md` and `frontend.md`, `docs/design.md` (the Runs section, once approved), `.env.example`.
- `docs/TESTING_AND_EVALUATION.md`: the fake start script. Garmin is not added to "Real services".
- `plan/MASTER_PLAN.md`: the ML-50 row, and the 2026-12-28 decision that replaces "No Garmin data" for runs only.
- `docs/TODO.md`: the duplicated pull scheduling in two packages.

## 4. Non-functional requirements

**Secrets**
- The key is read only from `Settings`, sent only in the `Authorization` header of the token request to the fixed host, and never placed in a URL, a log record, an exception, a response, the database or a file.
- The token is held in memory only, and has the same limits.
- No environment variable other than `MILES_GARMIN_API_KEY` and `MILES_GARMIN_KEY_EXPIRES` affects the feature.

**Privacy**
- Only the fields in section 3.3 leave the parse. No location, free text or name is stored, logged or returned.
- No run data is logged: log lines hold fixed text, counts, a category and an exception's class name.
- No run data is sent to Claude, written under the private folder, or put in the activity history.
- Tests, fixtures, the fake start script, documents, issues and PRs hold invented runs only. The check's output holds no values.

**Read-only.** The only request that isn't a `GET` is the token request, which changes nothing in Garmin. The session can't send anything else.

**Restraint**
- A normal scheduled pull is one request, or two when a token is needed.
- No more than one automatic pull an hour; no more than 10 look-ups in a pull; no more than 10 pages.
- Failures back off from 15 minutes to 6 hours, and `Retry-After` is obeyed up to 24 hours.

**Resilience**
- MILES starts with no key, a refused key, no network, or Garmin answering nonsense. Starting never waits for Garmin.
- No pull error reaches a request handler or stops the scheduler.
- Every network wait has a limit, and a whole pull ends within about 120 seconds plus one request's wait.
- Reading runs and status makes no network call, so both work offline.
- A locked database ends a pull as `storage_failed`, not a crash.
- Shutdown still completes within the server's 2 seconds.

**Correctness**
- Rules here are fixed code: no AI takes part in pulling, reconciling, pace or status.
- Reconciling is idempotent: the same answer twice changes no run row and no `updated_at` on one.
- A row's id never changes while the run exists.
- Tests patch the clock (`miles.db.base.utc_now`) and pass the zone in; they pass in `Pacific/Auckland` and in UTC.

**Manual steps (hard rule 7)**
- Setup is one key pasted into one line of `.env`, then a restart. The expiry date is guessed, not asked for.
- The field check is one command whose output is pasted as it is.
- Refresh is one key. Nothing on the Runs section needs the mouse.

**UI.** Follows `docs/design.md`; keyboard-first; no accessibility work (hard rule 10).

**Dependencies.** No new package is installed. `requests`, which is already installed through other packages, becomes a declared dependency.

**Delivery.** Tests written and passing, `npm run check` and CI green, and the documents in section 3.14 updated. The migration has the current head as its parent on the day it merges.

## 5. Out of scope

From the issue: writing anything to Garmin; unofficial Garmin libraries or sign-ins; Strava; MCP servers; sleep, weight and other health data; activities other than runs; maps and routes; sending run data to Claude.

Also not built here:

- **Everything #408 owns** (section 3.10): any screen or key for correcting a run, leaving a run out, runs added by hand, run types, hilliness, "how it went", guesses, limits and the Next run screen.
- Garmin's Python client, and parsing the activity file.
- The legs of a multisport activity, which the list leaves out by default.
- Seeing edits and deletions of runs older than the 90-day window.
- A settings or connections page, entering the key in the UI, and applying a new key without a restart.
- Storing the token on disk.
- A shared pull framework for the calendar and Garmin, and any change to `miles.calendar`.
- Activity-history entries for pulls or corrections.
- A change to Claude's system prompt, or any way for chat to see runs.
- Guarding against two edits of one correction at the same time (`expected_version`); #408 can add it with its screen.
- Accessibility work.
- Adding Garmin to the real services an agent may call.

## 6. Risks and hazards

### 6.1 Secrets and privacy

1. **The key opens more than runs.** It also reads sleep, weight and other health data. No narrower scope is documented.
2. **The client can leak through errors.** `HttpError` carries the response body, and a run's answer holds coordinates and names. No library exception may be logged, shown or kept.
3. **The client's default token file is outside MILES's control:** plain text in the home folder, not covered by `check_private_dir`. A file in `private/secrets/` instead would go into the encrypted backups, as the Google token does.
4. **`GARMIN_PERSONAL_API_BASE_URL` can send the key to another address.** With `requests` defaults, a `.netrc` entry for the host can also replace the `Authorization` header; `docs/TODO.md` notes this for Google.
5. **Every list answer contains location data.** The issue forbids storing it. `activityName`, `description` and `locationName` are free text that may name a place.
6. **Owner-check output can leak.** The "check first" step looks at real answers, and its result goes on a public issue. Only field names and whether they are filled may be posted, never values.
7. **Run data could reach Claude later** through `extra_sections` or a file in a folder that `miles.ai.files` reads. No test forbids that today.

### 6.2 What Garmin does and doesn't tell MILES

8. **"About to expire" has no source in the API.** The key's expiry date isn't returned. A token's `exp` is capped by the key's expiry, so it can reveal it only within the last 24 hours. Earlier notice needs a date from the owner, or relies on Garmin's email.
9. **A missing key, a refused key and an expired key may look alike.** The token address's error answers aren't documented.
10. **Deletion is inferred from absence.** A short page, a filter that leaves out a subtype, or a page shifted by a change during paging would look like deleted runs. There is no total to check against.
11. **An activity whose type is changed** (a run becoming a walk, or the reverse) leaves or enters a `running` filter without being deleted or new.
12. **Edits and deletions older than the pulled dates aren't seen.** The calendar leaves rows outside its window alone. Any window smaller than the stored history has this gap.
13. **All fields are optional in the reference.** Runs may lack heart rate, climb or distance.
14. **The API and client are new** (first client release 2026-10-21, Beta), and Garmin says attributes may change.

### 6.3 Pulling and storing

15. **The calendar's store would erase corrections.** `_copy` overwrites every field and reconciling hard-deletes missing rows. Neither meets "corrections are never overwritten".
16. **A corrected run that is then edited or deleted in Garmin** has no rule in either issue.
17. **The calendar's due rule isn't a back-off.** It retries a 429 every 15 minutes for as long as it lasts, and a manual refresh has no minimum gap. The issue asks for both restraint and back-off.
18. **A provider that never returns blocks later pulls** until a restart, so every network call needs a timeout. `requests` timeouts limit each wait for data, not the whole call.
19. **Shutdown** allows about 2 seconds in all, and the calendar's `stop` may already use 1 of them.
20. **SQLite has one writer and no WAL.** Two background pulls can meet; a locked database must end as a recorded failure, not a crash.

### 6.4 Time

21. **List times have no offset.** `startTimeLocal` is local to where the run was, which may not be the computer's zone. The list has no zone field; only the single-activity answer does. #408's "day after" and weekly-event rules depend on which one is used.
22. **`startDate` and `endDate` compare with the activity's local date**, so the edges can differ by a day from a window worked out in the computer's zone.
23. **The list and single-activity answers write times differently.**

### 6.5 Coupling and delivery

24. **Copying or sharing the pull code.** The coordinator, scheduler, due rule and error type are inside `miles.calendar`. Copying duplicates subtle threading code. Extracting them touches merged, well-tested code and conflicts with PR #272, which edits the same files.
25. **Migration order.** Three open PRs add revisions, two of them behind the head, and #411 adds at least one more. Whichever merges second must re-point `down_revision`, or MILES won't start. A wrong migration runs on the owner's real database at the next start.
26. **No automatic backup yet.** Garmin can supply runs again, but corrections made in MILES exist nowhere else.
27. **Shared lists that conflict easily:** the settings tests and `fake_settings`, the pinned table lists, `app.py`, `deps.py`, `router.py`, `models.py`, `tests/conftest.py` and `docs/architecture.md`. Many open PRs edit them too.
28. **No screen to put the status on.** There is no settings page, Home and the navigation are being rebuilt (#440, PR #442), and the run screen belongs to #408.
29. **The boundary with #408 is unclear for corrections** (section 2.10). Without some way to correct a run, #411's own "done when" can be shown only by tests.
30. **"Run" already means a timer session** in code, tables, routes and documents. Reusing the bare word invites mistakes.
31. **Adding the client changes `uv.lock`** and is a stack addition the issue marks for review. It must install on Python 3.15 on Windows and Linux. The pipeline's Execute agent can't run `uv` directly.
32. **Two owner steps can't be done by an agent:** the field check with the real key, and the one real pull. The first is meant to come before the rest is built.

### 6.6 Test gaps to know about

33. `GARMIN_*` variables aren't cleared, so a developer's own key or address could enter a test through the client.
34. The network guard covers the test process, not child processes such as the fake start scripts.
35. The frontend has no layout tests, so any status line or list needs manual checks and screenshots.

### 6.7 Risks the design adds (define-done pass)

36. **MILES now owns the Garmin requests.** With no client, a change to Garmin's addresses, header form or field names breaks the pull until MILES is changed. The check command and the `rejected` state are how it would be noticed.
37. **The 404 rule is unconfirmed.** Removal relies on the single-activity address answering 404 for a deleted activity. If Garmin answers something else, deleted runs stay listed (the safe direction) until the rule is fixed. If it answers 404 for a run that still exists, that run disappears until the next pull lists it again; its correction is kept.
38. **More than 10 deletions at once take several pulls** to clear, one hour apart or one refresh each.
39. **Removed rows are kept for good.** They are small, but a deleted run's values stay in the database and in backups.
40. **The expiry guess can be wrong.** A key made with a shorter lifetime, or put into MILES long after it was made, expires before MILES warns. Garmin's own email a week ahead, the last-day `token` signal and the `key_refused` message are the backstops.
41. **`key_mark` is derived from the key.** It is a truncated one-way hash of a long random value, so it can't give the key back, but it is stored in the database and so in backups. It needs the owner's agreement (section 7).
42. **A correction can go stale.** If Garmin's value for a corrected field later changes, the correction still wins without a word. The route returns both values so that #408's screen can show the difference.
43. **A correction to the start time doesn't move `started_at`.** Anything that needs the instant of a corrected run gets Garmin's.
44. **Rows are matched to the window by Garmin's start date, not the corrected one.** This is deliberate, so a correction can't put a run out of reach of updates.
45. **Second copy of the scheduling code.** A fix to the calendar's coordinator or due rule won't reach Garmin's, and the reverse.
46. **`requests` with `trust_env` off ignores a system proxy.** On a network that needs one, pulls are `unreachable`.
47. **The token's `exp` is read without checking its signature.** It is used only for timing and the expiry hint, never for a decision about access, and it arrives over TLS from the fixed host.
48. **The Runs section may be short-lived.** #408 builds the Next run screen and #440 rebuilds the navigation; the mockup should be drawn with both in mind.
49. **Declaring `requests` changes `uv.lock`**, though no package is added. The pipeline's Execute agent can't run `uv` directly.
50. **Work built before the check may need a small change after it**, limited to the real provider's mapping and parameters by the contract.

## 7. Assumptions and open questions

Each `ASSUMED:` line is a decision taken without asking, as `/autoship` requires. **(review)** marks those that change behaviour, stored data, security or dependencies.

**Dependencies and security**

- `ASSUMED:` Garmin's Python client is not used; MILES makes the three requests itself with `requests` (because the client always writes the token to a plain-text file, puts response bodies in its errors, reads its own environment variables and follows redirects, and the issue names this fallback). **(review)**
- `ASSUMED:` `requests` is declared in `pyproject.toml` at the range already locked (because first-party code imports it; no package is added). If the pipeline can't update `uv.lock`, it stays undeclared, as it is for the Google provider today, and that is noted in `docs/TODO.md`. **(review)**
- `ASSUMED:` The access token is kept in memory only (because a file would be one more secret on disk and in backups, and asking again costs one request per start). **(review)**
- `ASSUMED:` A 16-character truncated SHA-256 of the key is stored as `key_mark` (because MILES must notice a replaced key to restart the expiry guess, and the hash can't give the key back). The issue says the key never appears in the database; this stores a mark of it, not the key. **(review)**
- `ASSUMED:` The session ignores proxy variables and `.netrc` (because either could redirect the request or replace the key header).

**Key expiry**

- `ASSUMED:` Expiry is guessed as one year from the day the key first worked, with an optional `MILES_GARMIN_KEY_EXPIRES` line to correct it (because the API doesn't return the date and the owner prefers a guess to a required entry). **(review)**
- `ASSUMED:` "About to expire" means 14 days or less (because Garmin's own email comes at about 7, and making a key takes a minute).
- `ASSUMED:` A token that lasts noticeably less than 24 hours means the key expires when the token does (because the FAQ says a token lasts 24 hours or until the key expires).
- `ASSUMED:` A missing key shows `not_configured`; a refused, deleted and expired key all show `key_refused`, with "probably expired" added when the expiry date has passed (because Garmin's answers for these aren't documented).

**Pulling and deletions**

- `ASSUMED:` Every pull covers the last 90 days through tomorrow (because the issue asks for at least 60, one request normally covers it, and it lets edits and deletions in that span be seen). Older runs are kept and never re-checked. **(review)**
- `ASSUMED:` Automatic pulls are at most hourly, and "at start" means "at start if due" (because that is the calendar's rule and about 25 requests a day). **(review)**
- `ASSUMED:` Back-off doubles from 15 minutes to 6 hours and obeys `Retry-After` up to 24 hours; a manual refresh is refused within 60 seconds of the last attempt (because the issue asks to back off when refused and the calendar's rule doesn't).
- `ASSUMED:` A run is removed only when the single-activity address answers 404 or a non-running type, never on absence alone, with at most 10 look-ups a pull (because a short, shifted or wrongly filtered list would otherwise read as deletions). **(review)**
- `ASSUMED:` A removed run is hidden, not deleted, and its correction is kept (because corrections exist nowhere else, no automatic backup runs yet, and a run whose type is changed back should return whole). **(review)**
- `ASSUMED:` A run changed in Garmin to another activity type is treated as removed (because activities other than runs are out of scope).
- `ASSUMED:` `activityType=running` returns every kind of run, and a running type is one whose `typeKey` contains `run` (to be confirmed by the check).
- `ASSUMED:` Run legs inside a multisport activity are not pulled (because the list leaves them out by default and the issue doesn't ask for them).
- `ASSUMED:` An item with no readable id or start is skipped and makes the pull `partial`; any other missing field is stored as null (because every field is optional in the reference).

**Stored data and corrections**

- `ASSUMED:` Stored per run: Garmin's id, local start, UTC start, distance, duration, moving duration, average speed, average and maximum heart rate, and climb. Nothing else, and never the activity's name, type or location. **(review)**
- `ASSUMED:` Pace is worked out from average speed when read, by the order in section 3.5, and never stored as a pulled value (because Garmin gives only speed).
- `ASSUMED:` Days and times of day use `startTimeLocal`, the wall-clock time where the run happened (because #408's "day after" and weekly-event rules are about the owner's day).
- `ASSUMED:` This epic builds the storage, service and `PUT` route for corrections to the seven pulled details, and no screen for them; #408 builds the screen and everything else in its "Correcting a run" (because #411 must show that a correction survives a pull, and #408 lists the correcting). **(review)**
- `ASSUMED:` When Garmin changes a field the owner has corrected, the correction still wins and both values are returned (because the issue says corrections are never overwritten).
- `ASSUMED:` No activity-history entry is written (because the issue doesn't ask for one and the calendar writes none).

**UI**

- `ASSUMED:` Status and a read-only list go in a new section with the permanent id `runs` (because there is no settings page, Home is being rebuilt by #440, and the issue's "appears in MILES" needs somewhere to be seen). **(review)**
- `ASSUMED:` The Runs section needs an approved mockup before it is built (because `docs/design.md` asks for one before a new screen's look is settled, and #394 waits for one).
- `ASSUMED:` Refresh is `r` inside the section, with no global shortcut (because that is the calendar's rule and a pull is rarely needed by hand).

**Order of work**

- `ASSUMED:` "Check first" is met by building `miles garmin check` first and asking the owner to run it at once, while the rest is built against the fake provider (because the provider contract keeps the check's findings inside one module, and the key may not exist yet). The real provider's mapping isn't treated as final before the check. **(review)**
- `ASSUMED:` The activity file isn't parsed; a field found in neither JSON answer is reported on #411 and left null (because the file's format isn't stated and reading it would need a new dependency).
- `ASSUMED:` The scheduler, coordinator and due rule are written again inside `miles.garmin` (because a service package may not import the calendar's, and PR #272 edits those files).

**Only the owner can decide or do**

1. Make the key (one-year lifetime) and run `miles garmin check`. Accepting Garmin's Terms and the Supplemental Terms for Personal API Access is part of making it; they weren't read here.
2. Approve a mockup for the Runs section, and say whether it should be drawn together with #408's Next run screen.
3. Agree to `key_mark` being stored. Without it, the expiry guess restarts only after a key is refused, and an "about to expire" line can stay up to 14 days after a new key is put in unless the `.env` date is set.
4. Agree that the check and the rest go ahead side by side, not one after the other.
5. Do the one real pull.

**Open, and not blocking**

- How #408's package reads runs under the dependency rule (section 3.10). #408 decides.
- Whether `sortOrder=asc`, `limit=50` and the 404 rule hold on the real service. The check answers the first two; the third shows only when a run is deleted.
