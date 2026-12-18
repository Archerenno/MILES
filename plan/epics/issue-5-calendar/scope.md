# ML-07 Calendar (read-only pull): Scope

Source: GitHub issue #5 "ML-07: Calendar (read-only pull)" (`Depends on: #24, #30`, both merged). Milestone M1.

> This file is public. Every example value in it is invented. Nothing under `private/` or `.env` was read to write it, and no calendar was contacted.

Code facts were read from `origin/main` at `d2b2549` on 2026-12-14. Points marked **(probed)** were checked by running the packages in a throwaway copy with invented data. Points marked **(library)** were read in a package's source or PyPI metadata. Points marked **(docs)** come from Google's public documentation. Points marked **(unmerged)** come from drafts or open PRs and can still change. Paths are relative to the repo root.

## 1. Problem and outcome

TBD (define-done pass)

## 2. Codebase context and integration points

### 2.1 What exists today

`origin/main` is the core platform without the desktop window: settings, SQLite storage, Alembic migrations, one API route (`GET /api/health`), serving of the built UI, `miles serve`, and a React shell with one section (Home). A separate one-off import package, `miles.extract`, isn't connected to the app.

A search of `origin/main` confirms that none of these exist:

- **Calendar:** any calendar, provider, OAuth, CalDAV or iCalendar code. The only trace outside the planning docs is the setup guide, `docs/setup/calendar-credentials.md`.
- **Backend:** any table, any route that writes, any outgoing network request, any background job, thread or scheduler, any time zone handling beyond UTC storage, any secret setting, any use of `private_dir` by the app, any logging setup of MILES's own.
- **Frontend:** any button, form, grid, dialog or shared component, any date handling, any data-fetching or date library, any polling, any error boundary.
- **Docs:** `docs/architecture.md` (#31). Until it exists, the rules are README "Backend conventions" and "Frontend conventions".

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
| Settings | `src/miles/config.py`, `.env.example` | `Settings` (pydantic-settings, prefix `MILES_`, `extra="ignore"`) has exactly `db_path`, `private_dir` and `port`. Only entry points call `load_settings()`; everything else is given a `Settings` or an explicit path. A new setting is a field plus a commented line in `.env.example`. Settings are read once at start, so a change in `.env` needs a restart. |
| Secret values | none yet | **(probed)** A blank `MILES_ICLOUD_USERNAME=` loads as `""` and a blank password as an empty `SecretStr`, neither equal to a default of `None`. `test_env_example_matches_settings_defaults` requires the two to be equal. `SecretStr` hides the value in `repr`. |
| Private folder | `settings.private_dir` (`MILES_PRIVATE_DIR`, default `private`) | Absolute once built. Never build `find_repo_root() / "private"`, because the test fixture can't redirect that. `private/` is gitignored. The app itself has never read it or created a folder of its own in it. |
| Safety check | `check_private_dir(private_dir, repo_root)` in `src/miles/extract/__main__.py` | Refuses a folder inside the repo that isn't under one named `private`. The path must be resolved first. `docs/TODO.md` says any other reader or writer of `private_dir` needs the same check. It can't be imported by `miles.api` where it is. |
| Atomic file write | `write_staging` in `src/miles/extract/staging.py` | Temporary file, `fsync`, `os.replace`. Written for staging documents, not reusable as is. |
| Start errors | `src/miles/cli.py` | Names a bad setting and never shows its value. Other unexpected errors show only their type. `_describe_setting` shows pydantic's message for any field except `port`. |

### 2.4 Storage and migrations

| Area | Files | What exists and the pattern to follow |
|---|---|---|
| Base model | `src/miles/db/base.py` | Tables subclass `MilesModel` (`table=True`): integer `id`, `created_at`, `updated_at`. `UTCDateTime` columns hold aware UTC times and refuse naive ones. They store only the moment; the original zone is lost. Plain `date` fields work without a custom type. |
| Constraint names | `NAMING_CONVENTION` in `base.py` | A `CheckConstraint` needs an explicit name. `uq` and `fk` names use only the first column, so two composite unique constraints starting with the same column clash unless named by hand. |
| Table registry | `src/miles/db/models.py` | Alembic sees only tables whose module is imported here. It registers none today. |
| Engine | `src/miles/db/engine.py` | One engine per app, foreign keys on. No WAL mode. SQLite's default wait for a lock applies: **(probed)** a second writer waits about 5 seconds, then fails with `OperationalError`, and the error text includes the row's values. |
| Session | `src/miles/db/session.py` | `iter_session(engine)` never commits. Callers commit explicitly, and closing rolls back. It needs only an engine, so code outside a request can use it. |
| Runner | `src/miles/db/migrate.py`, `src/miles/migrations/env.py` | `migrate_to_head` runs at every start, in one transaction, with foreign keys off and no backup. |
| Revisions | `src/miles/migrations/versions/` | Only the empty baseline `0ce10d6767db`. New ones come from `npm run alembic -- revision --autogenerate -m "..."` and are read before committing. `downgrade` must work. Set `MILES_DB_PATH` to a temporary file first: in the main checkout these commands act on the real database. |

SQLModel `table=True` classes don't validate their values, and a Python enum is stored by member **name** with no `CHECK`. Only constraints and request or response models check anything.

### 2.5 API, app lifetime and where code can live

| Area | Files | What exists and the pattern to follow |
|---|---|---|
| App factory | `src/miles/api/app.py` | `create_app(settings, *, ui_dir=None)`. The lifespan migrates, sets `app.state.engine`, yields, then disposes the engine. This is the only start and stop hook that both ways of running MILES share. **`settings` isn't on `app.state`**, so no route can reach `private_dir` or a credential today. No middleware or exception handlers. |
| Dependencies | `src/miles/api/deps.py` | `SessionDep` and `EngineDep`, read from `request.app.state`. This is the pattern for giving routes a shared object. |
| Registration | `src/miles/api/router.py`, `src/miles/api/health.py` | One `APIRouter` per feature, included only in `router.py`, without repeating `/api`. Routes that use the database are plain `def` and run in a limited thread pool. Responses are pydantic models, and errors are `HTTPException` with a `detail`. |
| UI fallback | `src/miles/api/ui.py` | Every `GET` outside `/api` returns the UI, and no route may be added outside `/api`. That includes an OAuth callback. |
| Server | `src/miles/server.py`, `src/miles/cli.py` | One process, bound to `127.0.0.1:<MILES_PORT>`. `miles serve` runs uvicorn on the main thread. |

**Import rules enforced by tests:**

- `tests/test_api_imports.py`: within `miles`, `miles.api` may import only `miles` (the version), `miles.config`, `miles.db` and itself.
- `tests/test_db_imports.py`: `miles.db` may import only `miles.config` and itself.
- Both scan every import, including ones inside functions.

So a route can't import a `miles.calendar` package today, and a table defined outside `miles.db` can't be registered. The tests, the docstring in `src/miles/api/__init__.py` and the README "API" bullet would have to change on purpose. `CLAUDE.md` also says core logic mustn't be coupled to the desktop window, because the same API later runs on an always-on box (#16). **(unmerged)** #17 settles this with a package of its own (`miles.ai`) that doesn't import `miles.api` or FastAPI, its name added to the allowed list, and table models kept in `miles.db`. #3 also plans its own package (`miles.systems`).

### 2.6 Frontend

Stack: React 19, react-router 8, TypeScript 7 (strict), Vite 8, vitest 5. No date, calendar or component library.

| Area | Files | What exists and the pattern to follow |
|---|---|---|
| Section registry | `frontend/src/sections/registry.ts` | One entry (`id`, `label`, `path`, `component`) adds both the link and the route. Paths match exactly, so `/calendar/week` needs the format extended (`docs/TODO.md`, "Section registry limits"). Query strings aren't used yet. |
| Shell | `frontend/src/shell/Shell.tsx`, `frontend/src/App.tsx` | Header, then `<main>` with the section. A section unmounts when the owner leaves it. `App` takes a `sections` prop for tests. `.shell` has a minimum height and no maximum, so tall content scrolls the whole page. |
| API client | `frontend/src/api/client.ts`, `frontend/src/api/health.ts` | Every call goes through `apiFetch<T>(path, init)`, relative to `/api`. One file per feature, with hand-written `snake_case` types. `ApiError` has only `status`: the error body is dropped. A success is always parsed as JSON, so a 204 fails. |
| Loading data | `frontend/src/sections/Home.tsx` | The only example: `useEffect`, `AbortController`, a tagged-union state, and a `role="status"` region that stays mounted. Nothing refetches. |
| Styles | `frontend/src/styles.css`, `frontend/src/fonts.ts` | Plain CSS with custom properties, never raw colours. `.card` and `.status*` exist. There are no styles for buttons, grids, tabs or lists. Font weights imported: Geist 400, JetBrains Mono 400 and 700, Michroma 400. |

Design rules that bear on this feature (`docs/design.md`, and hard rules 7 and 8 in `CLAUDE.md`):

- Clock times standing alone are JetBrains Mono. Names in lists are Geist, never Michroma. Page headings are Michroma. Controls are JetBrains Mono, lower case through CSS only.
- Text is at least 15px, controls at least 44px high, and text contrast at least 4.5:1. Buttons have a 1px outline and no fill, and are 52px high.
- `--color-highlight` has a list of set uses, and `--color-attention` is for warnings and debt only. **No extra accent colours**, so work and personal can't simply get a colour each.
- No gradients, shadows, card borders or decorative icons. The outline (`#62676b`) and line (`#3a3d40`) colours are "later" tokens, to be added by the first screen that needs them.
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

**(probed)** Adding `google-auth-oauthlib` and `caldav` resolves and imports on Python 3.15.1 on Windows. It changes no locked version and adds 26 packages. `httpx` is only in the `dev` group. #17 plans to add `anthropic`, which brings `httpx2` **(unmerged)**.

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
| `tests/test_config.py::test_settings_has_exactly_expected_fields` | The exact settings |
| `tests/test_config.py::test_env_example_matches_settings_defaults` | The exact `.env.example` keys, and that loading the file equals the defaults |
| `tests/test_db_base.py::test_registry_registers_no_tables` | That MILES has no tables |
| `tests/test_db_migrate.py::test_second_call_changes_nothing` | That a migrated database holds only `alembic_version` |
| `tests/test_api_imports.py` (`_is_allowed`) | The import rules in §2.5 |
| `frontend/src/App.test.tsx`, "registers only Home" | The exact section list |

**Tests that pass only if the work is done properly:** `tests/test_migrations_layout.py` (every model has a revision, one head and one base, downgrade to `base` removes every table) and `test_no_create_all_call_in_src`.

**Backend patterns** (`tests/conftest.py`): fixtures `settings`, `engine`, `app` (not started), `client` (started) and `migrations_copy`. An autouse fixture clears `MILES_*`, and points the database and private folder at `tmp_path`. Tests control the clock by patching `miles.db.base.utc_now`. **Nothing blocks outgoing network requests**, and every `client` test runs the lifespan, so anything started there starts in all of them. `tests/test_api_imports.py` and `tests/test_cli.py` also start the app in child processes, which the fixtures' patches don't reach.

**Frontend patterns:** vitest globals are off. Tests stub `fetch`, query by role and drive the keyboard with `user-event`. jsdom does no layout, so positions in a time grid can't be measured through it. No test sets a time zone.

**Not covered by any test:** that the frontend types match the API.

### 2.9 Checks, CI and how tasks are run

- Root `package.json`: `setup`, `check` (= `lint`, `test`, `build`), `format`, `alembic`, `dev:ui`. `ruff format --check` also checks Python blocks in Markdown files, including this one.
- `.github/workflows/ci.yml`: a `backend` job (`uv sync --locked`, ruff, pytest) and a `frontend` job, both Linux only, 10 minutes each. No secrets are used.
- Adding a dependency changes `pyproject.toml` and `uv.lock` together. The Execute agent's allowed commands are `git`, `gh`, `npm`, `pytest` and `python`, not `uv`; README notes that the npm scripts re-lock when `pyproject.toml` changes. `.claude/` must not be changed (hard rule 6).
- `/verify` starts only the UI dev server, where every `/api` call gives a 502. Rows that need data must start `miles serve` with `MILES_DB_PATH` **and** `MILES_PRIVATE_DIR` in a temporary folder (command in `docs/TESTING_AND_EVALUATION.md`, "Local verification setup"). There's no existing way to load sample data or run with a fake provider.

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

### 2.11 Work in flight

| Work | Files it shares with this epic | Effect |
|---|---|---|
| PR #82 (#27, desktop window, draft) | `src/miles/cli.py`, `src/miles/server.py`, `tests/conftest.py` | Bare `miles` runs the server on a **daemon thread**, with the window on the main thread. At shutdown, requests get 2 seconds, and the window waits up to 15 seconds for the server. External links open in the default browser. The window is 1280 x 800, at least 800 x 600, and runs in private mode, so `localStorage` doesn't survive a restart. It also keeps a temporary folder of its own in `private_dir`. |
| PR #83 (#60, export guide, draft, docs only) | `docs/TESTING_AND_EVALUATION.md`, `docs/TODO.md` | Takes section 15. It doesn't touch the calendar guide. |
| Branch `planning/session-2` (PR #74) | `docs/setup/calendar-credentials.md`, `plan/MASTER_PLAN.md` | Renames the iCloud keys in the guide to `MILES_ICLOUD_*`. `main` still has the old names (§6, item 1). |
| #17 (tasks drafted) | `config.py`, `.env.example`, `api/app.py`, `api/deps.py`, `api/router.py`, `db/engine.py`, `db/models.py`, `client.ts`, `registry.ts`, `styles.css`, `pyproject.toml`, `uv.lock`, the tests in §2.8 | **(unmerged)** Plans a `Host` check on every request, `/docs` off, hidden values in database errors, a blank-means-none secret setting, `{code, message}` errors with `code` on `ApiError`, `check_private_dir` moved to `miles.config`, and a fake client passed to `create_app`. |
| #3 (scope drafted), #6 (being scoped), #68 | The same table, route, section and style files | **(unmerged)** #3 plans sub-pages in the section registry, `settings` reachable by routes, and atomic file writing outside `miles.extract`. |
| #31 (`docs/architecture.md`) | `README.md`, the new file | Documents the conventions as merged. If it lands first, update it too. |

### 2.12 Documentation to update

- `docs/setup/calendar-credentials.md`: key names, the real sign-in steps once built, and the "deferred" status.
- `README.md`: "Backend conventions" (new package and import rule, secrets, background work, network use in tests) and "Frontend conventions" if shared parts are added.
- `docs/design.md`: the calendar views, and any "later" token once added.
- `docs/TESTING_AND_EVALUATION.md`: a new section (16 or later) with its contents line. Section 9, on the app shell, needs checking when a second link appears.
- `docs/TODO.md`: entries this epic settles, and owner checks that need real credentials.
- `.env.example`, and the docstrings in `src/miles/db/models.py` and `src/miles/api/__init__.py`.

## 3. Technical concept

TBD (define-done pass)

## 4. Non-functional requirements

TBD (define-done pass)

## 5. Out of scope

TBD (define-done pass)

## 6. Risks and hazards

### 6.1 Secrets and privacy

1. **The setup guide on `main` has the wrong key names.** It says `ICLOUD_USERNAME` and `ICLOUD_APP_PASSWORD`; the issue says `MILES_ICLOUD_*`. Unknown keys are ignored silently, so an owner following the guide would see "not configured" with no hint why. The fix is on `planning/session-2`, so editing the same lines here may conflict.
2. **Secrets can leak through errors and logs.** HTTP and OAuth exceptions can carry addresses, headers, tokens or response bodies. MILES has no log redaction, and a provider error message shown in the UI or stored in the database is another way out.
3. **The token file is a full credential**, with the client secret inside. A half-written file loses the sign-in. An unsafe `MILES_PRIVATE_DIR` is accepted today (§2.3) and could put the file in the public repo.
4. **First real personal data.** Event titles, places and attendees would be among the first private data behind an API with no login. **(probed)** `main` answers a request with a foreign `Host` header, and serves `/docs`, which runs outside scripts on the same origin. Database errors print stored values. #17's first task covers all three, but this epic doesn't depend on it.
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
15. **Slow network calls against a small database.** A pull can take seconds. Holding a write transaction during it makes other writes fail after about 5 seconds. Running it inside a request holds a worker thread, and shutdown may give it only 2 seconds.
16. **Two pulls at once:** a manual refresh during the daily one, a double key press, or a pull at start-up.
17. **Package weight and licences.** 26 new packages, several compiled, for two providers. Two are LGPL. Only Windows was probed, and CI is Linux.

### 6.4 Scheduling

18. **"Daily" without an always-on machine.** MILES runs only while it's open, and the PC sleeps. A timer at a fixed hour would often be missed, and a long timer may not behave well across sleep.
19. **First background work in MILES.** It sets the pattern for later scheduled features such as #18 and #84. It has to stop cleanly in both `miles serve` and the desktop window, and a failure in it could stop the app from starting or go unnoticed. Blocking code on the event loop would freeze every request.
20. **It would run in every test** that starts the app, and in a developer's own `miles serve`, where real credentials might be configured. Nothing blocks the network in tests today.

### 6.5 Sign-in

21. **Consent needs a person and a browser.** Opening one by surprise at start-up or during a scheduled pull would be disruptive, and impossible on an always-on box. The guide says the browser opens "the first time MILES runs the Google provider".
22. **The wait can hang.** With no timeout, an abandoned sign-in blocks a thread forever. In the desktop window, sign-in happens in a separate browser, so the window has to find out when it's done.
23. **Sign-in will expire.** A weekly expiry is possible (§2.7), so "sign in again" is an ordinary state. One provider failing must not affect the other.
24. **Nothing is proven against real services.** Mocks can be wrong in the same way as the code. Discovery, the numbered host, paging and consent can only be confirmed by the owner, after the credentials exist.

### 6.6 Interface

25. **The first complex screen, with no approved look.** The design rules forbid extra colours, so work and personal need another mark. An unattended run can't get the owner's approval.
26. **Week view in a small window.** At 800px wide, seven columns leave roughly 90px each for text of at least 15px. The whole page scrolls, so headings and the all-day row can scroll away.
27. **Keyboard use of a grid** is new here: moving between days and weeks, reaching events, and returning to today. It must leave room for #49 (its `Ctrl K` hint is already in the design). Focus doesn't move when a section opens.
28. **Old data looks current.** After a failed pull the stored events still show, and the owner can't tell unless the view says when each source last succeeded. Nothing refetches, so a page left open overnight keeps yesterday's "today".
29. **Error details don't reach the UI.** `ApiError` carries only a status (§2.6), but "not configured", "sign in again" and "couldn't reach it" need different messages. `docs/TODO.md` leaves this to the first epic with real error messages.
30. **A render error blanks the whole app**, because there is no error boundary. Odd event data is a likely cause.

### 6.7 Delivery

31. **Parallel epics collide.** #17, #3, #6 and #68 would each add a revision on the same baseline. Two heads fail `test_single_head_and_base` and stop MILES from starting, so whoever merges second re-points theirs. The files in §2.11 also conflict as text, `uv.lock` above all.
32. **Shared decisions could be made twice:** the import rule, error shape, private folder check, blank secrets, hidden database values, button styles and section sub-pages. Check `main` before adding any of them.
33. **Migrations run on the real database with no backup** (#40 isn't built). Calendar rows can be pulled again, but by then the same file may hold tasks or systems that can't.

### 6.8 Points the issue leaves open

Provisional readings from this pass, for the define-done pass to confirm and move to §7:

- ASSUMED: the credential names in the issue win over the setup guide on `main` (because the issue says "exact names", and the guide is already corrected on `planning/session-2`).
- ASSUMED: new libraries for Google sign-in, CalDAV, iCalendar parsing and time zones are allowed if flagged for review (because the issue asks for OAuth and CalDAV, and the approved stack has nothing for either). **(review)**
- ASSUMED: "daily" means at least once a day while MILES runs, catching up at the next start (because there is no always-on box until #16).
- ASSUMED: Google is tagged work and iCloud personal as a fixed rule for each source (because the issue pairs them that way and describes no per-calendar choice).
- ASSUMED: this epic can merge without any check against real accounts, with owner checks listed for later (because the owner has deferred the credentials).

Defaults shown to the owner on 2026-12-18:

- Pull every calendar in both accounts.
- Pull from one month back to six months ahead.
- Hide declined invites.
- The week starts on Monday.
- Events marked "free" are stored with that mark and shown, but don't count as busy time (confirmed 2026-12-18).

Still open, with no reading chosen here unless listed above:

- Which calendars in each account are pulled: all of them, only the visible ones, or also subscribed ones such as holidays and birthdays.
- Whether declined invites, "free" events and Google's working-location entries are stored or shown.
- How far back and ahead to pull.
- Which event fields are kept. #73 mentions titles and descriptions; attendees are other people's data.
- How and where the owner starts the Google sign-in.
- Which day the week starts on.
