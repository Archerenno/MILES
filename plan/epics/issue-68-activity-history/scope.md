# ML-30 Activity history: Scope

Issue: #68. Milestone: M1. Sections 2 and 6 (hazards 1 to 29) were written by the codebase scoping pass on 2026-12-19, and the other sections and hazards 30 to 43 by the define-done pass the same day, both from `origin/main` at `5395b6e`. Unless marked otherwise, every path and statement describes that commit. Work on an open PR is marked **(unmerged)**.

## 1. Problem and outcome

### Problem

MILES can't yet see how the owner really uses their systems. Nothing records what was done, skipped, overridden or opened, so later features (#69 learned profile, #14 automation, #121 focus timer, #7 enforcement) would have nothing to learn from. History that wasn't recorded can't be recovered, which is why this epic comes early in the build order, before the features that produce most of the events.

### Outcome

When the epic is done:

1. **Any backend feature records what happened with one call.** The call takes a kind and, optionally, a time, an item link, the gear, a reason, a note, a duration and a sub-system. It can't raise, and it can't hold the action up for more than a short fixed bound (§3.3).
2. **Entries can be read back by kind and date range**, over HTTP and from Python, with the duration and sub-system when they were given.
3. **The owner can log a lapse with the keyboard alone**: open the lapse log, press one key for what was behind it, press Enter. A note is optional, and the entry can be for now, for an earlier time today, or for an earlier day. Only the owner starts it. It writes one history entry and nothing else.
4. **A shared reason prompt exists for later features.** A feature shows it after a skip or an override. One key press answers it (*no time / not feeling it / wrong timing / the rule is wrong*), a note can be typed instead or as well, and ignoring it costs nothing: it takes no focus, blocks nothing and goes away by itself.
5. **Opening a section is recorded**, keyed by the section's id in the section registry, with no code in the section itself.
6. **Later epics know how and when to record**, from `docs/architecture.md` and `README.md`.

### How anyone would observe that it works

These restate the issue's "Done when" against the design in §3.

| Done when (issue) | Observed by |
|---|---|
| A synthetic feature records entries with and without a reason, and they can be read back by kind and date | A backend test adds a synthetic route (the `tests/test_api_session.py` pattern) that commits a synthetic action and calls the recorder, once with a reason and once without, then reads both through `GET /api/activity` filtered by kind and by day |
| Entries with a duration and a sub-system read back with both; entries without still work | Backend tests on the service and the read route |
| A lapse can be logged with the keyboard alone, for now or an earlier day, with or without a note | Frontend tests with `@testing-library/user-event` using only the keyboard; backend tests on the lapse route; a manual section in `docs/TESTING_AND_EVALUATION.md` run against a temporary database |
| A failure in the recorder doesn't fail the action | Backend tests: the recorder is made to fail (a broken table, a held write lock, an unknown kind) and the synthetic action still commits and answers 2xx, within the time bound |
| The reason prompt can be answered or ignored using only the keyboard | Frontend tests: a synthetic section shows the prompt; a digit answers it; typing in a text field while it shows doesn't answer it; leaving it alone sends nothing |
| Opening a section is recorded through the registry | Frontend test with synthetic sections passed to `App`; one request per section change, none for a sub-page; manual check against the temporary database |
| Privacy | No test fixture, log line, error text or URL holds a note or reason; the guard tests in §4 |

## 2. Codebase context and integration points

### 2.1 What exists today

- **There is no activity history, recorder, reason prompt or lapse log**, under any name. Nothing in `src/` or `frontend/src/` records what the owner does.
- **No feature produces the events the issue lists yet.** Home is the only UI section and `GET /api/health` the only API route. Tasks, plans, rules, suggestions and gears have no running code. The only event in the issue that can really happen on `main` is opening a section, and the only section is Home.
- **The gear isn't available.** No code stores or returns a current gear. It arrives with the mode primitive (#128, open) or the rules engine (#7, open).
- **Sub-systems have a table but no rows or service.** See §2.3.
- Dependencies #24 and #30 have merged.

Where the planning documents differ: `origin/main`'s `plan/MASTER_PLAN.md` doesn't mention ML-30, ML-38 or #68. The newer copy is on `planning/session-2` (PR #74, unmerged), which is checked out in the main working tree. Its relevant additions:

- The #1 goal (long-term productivity), also added to `CLAUDE.md` there.
- Build order: chat (#17), #220, **#68**, command palette (#49), focus timer (#121), calendar (#5), then the rest, with tasks (#6) later.
- Days roll over at midnight (2026-12-18).
- MILES copies its database before an upgrade changes it (#218).

That branch's code and `docs/` are behind `origin/main` (no conversation tables, no prompt assembly). Read code from `origin/main` and plans from the working tree.

### 2.2 Storage and migrations

| Part | File | Pattern to follow |
|---|---|---|
| Base model | `src/miles/db/base.py` | `MilesModel` gives `id`, `created_at`, `updated_at`. `created_at` is set when the object is built. `UTCDateTime` refuses naive datetimes. `utc_now` is looked up on each call, so tests patch `miles.db.base.utc_now` |
| Table models | one module per area in `src/miles/db/` | Models only, no validation beyond structural `CHECK`s |
| Model registry | `src/miles/db/models.py` | Import the new module, and name the table in the docstring |
| Engine | `src/miles/db/engine.py` | One engine per app, foreign keys on, `hide_parameters=True`. No WAL mode and no busy timeout set |
| Sessions | `src/miles/db/session.py` | Never commit by themselves |
| Migrations | `src/miles/migrations/versions/`, `src/miles/db/migrate.py` | Autogenerate with `npm run alembic -- revision --autogenerate -m "..."`, then read it. Runs at every start |

Revision chain: `0ce10d6767db` (baseline), `7029ccf01790` (systems), `ebd7a3d25ed5` (ai_call), `7353c1d58eb8` (calendar), `fcd812f39f71` (conversation, **the current head**).

Closest models to copy:

- **`src/miles/db/ai_call.py`**: an append-style log with no links to other tables, a format `CHECK` on a free-ish name (`request_type` allows only `a-z` and `_`), and fixed values as text columns with a named `CheckConstraint`. Changing a set of values enforced by the database needs a migration.
- **`src/miles/db/conversation.py`**: the owner's private text in a table, with the "never log it or put it in an error" rule in the docstring.
- **`LedgerEntry` in `src/miles/db/systems.py`**: keeps `occurred_at`, when something happened, apart from `created_at`, when it was stored. It is the only precedent for a back-dated entry, which the lapse log needs.

Conventions that apply to a new table: `AUTOINCREMENT` through `__table_args__`, so an id is never reused (used by every table so far; `docs/TODO.md` leaves it open as a general rule); explicit names for check constraints and composite unique constraints; a revision with a working `downgrade`.

`MilesModel` always adds `updated_at`, even to a table whose rows never change. Nothing in the repo enforces "append-only" in the database today; for the systems tables it's a convention.

### 2.3 What an entry can link to

- **Sub-system:** a sub-system is a `system` row with a `parent_id` (`src/miles/db/systems.py`). It has an integer `id` and a unique text `uid`. Rows are archived, never deleted. The table is on `main` and empty, and `miles.systems` (#112) and its routes don't exist. The issue says the sub-system is a plain reference, so that this epic doesn't depend on #3.
- **Items:** tasks (#179, PR #217, **unmerged**) have integer ids with `AUTOINCREMENT`, and can be deleted. Conversations can be deleted too (`miles.ai.conversation.delete_conversation`). Items live in several tables, so one foreign key can't cover them, and an entry can outlive its item.

### 2.4 Service layer

- Logic that is neither storage nor HTTP lives in a service package between `miles.db` and `miles.api`. `miles.ai` is the only one on `main`. `miles.tasks` is in PR #214 **(unmerged)**; `miles.systems` and `miles.calendar` are planned.
- A service package takes `Settings` and `Engine` arguments, never calls `load_settings()` and builds nothing at import time.
- Import rule: from MILES, only `miles.config`, `miles.privatefiles`, `miles.db` and itself. Each package has its own guard test, copied from `tests/test_ai_imports.py`, and is added to the allow-list **and** the parametrised cases in `tests/test_api_imports.py`.
- **The rule forbids one service package from importing another.** `docs/architecture.md` ("Service packages") says an epic that needs this "changes the rule on purpose". This epic is the first that other services will want to call. Today `miles.api` may import any service package on its list, and every service may import `miles.db`.
- Two session styles exist. Functions in `miles.ai.conversation` and `miles.ai.budget` take an `Engine` and open their own short session. Routes get a request session from `SessionDep` and commit explicitly.
- **Local-day helpers:** none is shared on `main`. `miles.ai.budget` has private month-boundary helpers: local time zone by default, a `zone` argument for tests, time read through `base.utc_now`. PR #214 **(unmerged)** has `miles.tasks.clock.Clock` (`now()`, `today()`, day starts at local midnight), but it belongs to `miles.tasks`, so another service can't import it under the current rule. #160 plans a third version for the calendar.

### 2.5 API

- `src/miles/api/router.py` is the only place routers are registered (prefix `/api`). `src/miles/api/health.py` is the only feature router on `main`, so there is **no merged example of a write route, a list route or paging over HTTP**.
- `src/miles/api/deps.py`: `SessionDep`, `EngineDep`, `SettingsDep`. Database routes are plain `def`.
- Errors: `error_response` in `src/miles/api/errors.py` gives `{detail, code, errors?}`. Validation failures become a 422 that never repeats a sent value. A custom rule raises `PydanticCustomError` with fixed text. Only types in `SAFE_TYPES` keep pydantic's own message; date and datetime types aren't in it, so a bad date gets the generic "This value isn't valid."
- Keyset paging by id exists in the service layer only: `read_messages` in `src/miles/ai/conversation.py` (a `before` id and a page size of 50).
- The app's start and stop live in the `lifespan` in `src/miles/api/app.py`. There is no background worker or scheduler. `docs/architecture.md` lists background jobs as something only an epic that needs them adds.

### 2.6 Frontend

- **Section registry** (`frontend/src/sections/registry.ts`): typed entries with `id`, `label`, `path`, `component` and optional `routes`. `id` is documented as the stable, unique key. It's data only: it has **no "opened" event, hook or callback**. Duplicate ids aren't detected.
- **Where an opening could be seen:** `frontend/src/App.tsx` turns the registry into routes, and `frontend/src/shell/Shell.tsx` renders the navigation around an `<Outlet />` and stays mounted while sections change. Neither uses `useLocation` today. A section's sub-pages are separate routes under the same entry. `App` takes a `sections` prop, so tests can pass synthetic ones.
- **API client:** `apiFetch(path, init)` in `frontend/src/api/client.ts`. There is no write helper on `main`: #102 will add one (its branch has only a plan so far). **`apiFetch` always parses a JSON body on success**, so an endpoint that answers 204 or with an empty body makes it reject. Response types are written by hand next to their functions, as in `frontend/src/api/health.ts`.
- **Home** (`frontend/src/sections/Home.tsx`) is the one example of loading data: `AbortController`, a `signal.aborted` check, and a `role="status"` region that stays mounted.
- **No shared state or overlay exists**: no context provider, store, toast, dialog or error boundary. A shared prompt would be the first UI that belongs to no section.
- **Styles:** one file, `frontend/src/styles.css`. It has no button, field, dialog or prompt styles. `docs/design.md` describes buttons (1px outline, no fill, 12px radius, 52px high) under "Parts for later screens", asks for controls at least 44px high, requires the layout to work at 800 x 600, and says to show the owner a mockup or screenshot before settling a new screen's look.
- `frontend/src/main.tsx` renders in `StrictMode`.
- Dependencies are locked. Nothing beyond React, React Router and the fonts is available at runtime.

### 2.7 Keyboard: the action registry isn't there

**Confirmed: ML-28 (#49) hasn't started.** It's open with `status:brief`, has no branch or PR, and `origin/main` has no keyboard handling in `frontend/src` at all (no `keydown` listener, shortcut or action list). The build order puts #49 **after** this epic.

- `CLAUDE.md` rule 7 still applies: every action must work without the mouse. Registering in the shared registry is required only "once ML-28 (#49) lands".
- Available now: native links, buttons and fields (Tab, Enter, Space), and React's `onKeyDown` on a component that holds focus. `@testing-library/user-event` is installed, and `App.test.tsx` has a keyboard-only test to copy.
- Not available: an app-wide shortcut, "ignore plain keys while typing", a conflict check, or shortcut help. #49 will own these. Its stated rules are: plain-key shortcuts do nothing while typing in a text field, section shortcuts work only in their section, and no browser-reserved combination (`Ctrl+T`, `Ctrl+N`, `Ctrl+W`). `Ctrl+K` and `?` are taken by #49.
- #49 turns every section registry entry into a "Go to ..." action automatically. Other actions, such as logging a lapse, must be added to it.
- No system-wide hotkey exists, so nothing can be logged while MILES isn't focused.

### 2.8 Features that will record or read

None is merged. Their issues state these needs:

| Issue | Needs from the history |
|---|---|
| #121 focus timer (next after #49) | Each run with start, end and **pauses of two kinds**, so totals can be rebuilt |
| #7 rules engine | Skips and overrides, with the reason prompt. Its own audit log stays separate |
| #122 losing focus | Every step served, skip used and debt entry |
| #70 "Now" card | Done, skipped and blocked, with how long each item took |
| #18 day plan | Edits made to a draft before approval |
| #146 system changes | Date, the owner's request, section, and **before and after text**, readable by date, with undo |
| #69 learned profile | Counts of skips, overrides and their reasons, ignored suggestions, and features never used |
| #14 automation | Durations per sub-system over a few weeks |
| #72 task extras | Task completions and missed occurrences |

The fields in #68 (time, kind, item link, gear, reason, duration, sub-system) don't obviously hold pauses (#121), draft edits (#18) or before and after text (#146). `plan/PLANNING_BACKLOG.md` in the working tree also expects "bed times (#68)", which #68 doesn't mention.

### 2.9 Open PRs and sibling work

Read on 2026-12-19, when every feature PR below was an open draft. None may be changed by this epic.

| PR | State | What it offers | Overlap |
|---|---|---|---|
| #154 form parts (#116) | mergeable | `frontend/src/forms/`: `Button`, `TextField`, `TextArea`, `SelectField`, `FormError`, with styles and the `--color-outline` and `--color-line` tokens. It fits both the reason prompt and the lapse log | `styles.css` |
| #216 shared UI pieces (#194) | mergeable | `frontend/src/ui/`: `StatusMessage` with `useStatusMessage`, `formatDate` and `daysBetween` on `YYYY-MM-DD` text, `useRowGrid` | `styles.css`, `docs/design.md`, `README.md`, `docs/architecture.md` |
| #214 tasks package (#180) | conflicting | `Clock`, `FixedClock`, a time guard test, a service error type; a second example of a service package | `tests/test_api_imports.py`, `tests/conftest.py`, `README.md`, `docs/architecture.md` |
| #217 task tables (#179) | conflicting | `StrEnum` plus `one_of` for fixed values | `miles/db/models.py`, the three table-list tests, the migration chain |
| #126 local API hardening (#86) | conflicting | Refuses any `Host` other than `127.0.0.1` or `localhost`. Tests then need `base_url="http://127.0.0.1"` on every `TestClient` | `api/app.py`, `tests/conftest.py`, `tests/test_api_imports.py` |
| #222 AI service (#92) | conflicting | Nothing this epic needs | `README.md`, `docs/architecture.md`, `docs/TODO.md`, `docs/TESTING_AND_EVALUATION.md` |
| #215 calendar packages (#156) | mergeable | A test guard that refuses non-loopback connections | `tests/conftest.py`, docs |
| #74 planning docs | mergeable, not a draft | The newer master plan | `CLAUDE.md`, `README.md`, `plan/` |

Open issues that overlap without a PR: #102 (JSON write helper), #196 (`DateField`, `Dialog`, app-wide `ErrorBoundary`), #218 (database copy before an upgrade), #93 (service wiring on `app.state`), #100 (adds the `question` table), #104, #117, #173 and #198 (each adds a section to the registry).

### 2.10 Tests

- `tests/conftest.py` isolates every test: temporary database and private folder, no `.env`. Fixtures: `settings`, `engine`, `app`, `client`, `migrations_copy`.
- **Three tests list every table by name** and must be updated with a new one: `test_second_call_changes_nothing` (`tests/test_db_migrate.py`), `test_env_loads_the_model_registry` (`tests/test_db_systems.py`) and `test_registry_registers_exactly_the_known_tables` (`tests/test_db_base.py`).
- `tests/test_migrations_layout.py` fails on two heads or on a model without a matching revision.
- `tests/test_db_conversation.py` is the fullest pattern for testing a table: columns, constraint names, no id reuse, downgrade and upgrade.
- `tests/test_api_session.py` shows how to add a synthetic route to the app in a test. The issue's "synthetic feature" can follow it.
- Frontend tests sit beside their files and stub `fetch` globally. `App.test.tsx` also pins that Home is the only section.

### 2.11 Documentation to keep current

- `docs/architecture.md`: the registered tables, dependency rule table, "Where code goes", service packages and UI sections. Its sentence that health is "the one route so far" goes stale with the first new route. The issue wants later epics told how and when to record; this page is where they look.
- `README.md`: Backend and Frontend conventions.
- `docs/design.md`: any new shared UI part.
- `docs/TESTING_AND_EVALUATION.md`: a numbered manual section (the last is 25), and how to start a backend on a temporary database.
- `docs/TODO.md`: deferred follow-ups. It is also where the backup and id-reuse questions sit.

### 2.12 How private data is kept out today

- **Database:** `private/miles.db` is gitignored, as is any `*.db`.
- **Errors:** `hide_parameters=True` keeps bound values out of database error text, but the exception still carries them in `params`, so it must never be printed or logged. 422 answers drop the input. `ApiError.message` never holds server text.
- **Logs:** MILES has no logging of its own; `miles.ai.client` only quietens the SDK's loggers. Uvicorn runs with its defaults (`src/miles/server.py`), so it prints tracebacks of unhandled errors and **one access-log line per request, including the query string** (checked in the installed uvicorn 0.55.0).
- **Tests and docs:** synthetic data only, and no fixture file with real data.

## 3. Technical concept

This section describes the finished design. It doesn't order the work.

### 3.1 Components

| Component | Where | Role |
|---|---|---|
| Table model | `src/miles/db/activity.py`, registered in `src/miles/db/models.py` | The `activity_entry` table. Models only |
| Migration | one new revision in `src/miles/migrations/versions/` | Creates the table and its indexes; working `downgrade`. **The epic has exactly one revision** |
| Service package | `src/miles/activity/` (new) | The recorder, the strict write used by this epic's own routes, the reads, the fixed lists (kinds, reasons, lapse causes) and the local-day helper. Guard test `tests/test_activity_imports.py` |
| API router | `src/miles/api/activity.py`, registered in `src/miles/api/router.py` | Four routes under `/api/activity` (§3.5) |
| Frontend module | `frontend/src/activity/` (new) | API functions with hand-written types, the reason prompt and its provider, the lapse log, the section-open hook, and the one-key choice list they share |
| Shell wiring | `frontend/src/shell/Shell.tsx` | Mounts the reason prompt provider, the "Log a lapse" button and the section-open hook |
| Docs | `docs/architecture.md`, `README.md`, `docs/design.md`, `docs/TESTING_AND_EVALUATION.md`, `docs/TODO.md` | §3.9 |

### 3.2 The entry

One table, `activity_entry`, on `MilesModel` with `AUTOINCREMENT`.

| Column | Type | Meaning |
|---|---|---|
| `id`, `created_at`, `updated_at` | from `MilesModel` | `created_at` is when the entry was **logged**. `updated_at` differs from it only when a reason was added later |
| `day` | date, not null | The owner's **local calendar day the entry belongs to** (days roll over at midnight). Fixed when the entry is written. Date-range reads filter on this column only |
| `occurred_at` | `UTCDateTime`, nullable | The instant it **happened**. Null only for a lapse logged for a day with no time |
| `kind` | text, not null | What happened, e.g. `section_opened`, `lapse` |
| `item_type`, `item_id` | text, nullable | The optional link to the item: a type name and that item's id as text (e.g. `section` / `home`). Both set or both null. **No foreign key** |
| `gear` | text, nullable | The gear at the time, when the caller knows it |
| `reason` | text, nullable | A code from a fixed list in code: a skip or override reason, or for a lapse its cause |
| `note` | text, nullable | The owner's optional free text. The only free-text column |
| `duration_seconds` | integer, nullable | How long it took |
| `subsystem_uid` | text, nullable | The `uid` of the sub-system it belongs to. A plain reference, **no foreign key** |

Database checks (each named): `kind`, `item_type` and `reason` are non-empty and hold only `a-z` and `_` (the `request_type_format` pattern from `ai_call`); `item_type` and `item_id` are null together; `duration_seconds` is null or at least 0; `occurred_at` is null only when `kind = 'lapse'`. Indexes: `(kind, day)` and `day`.

**The lists of valid values live in code, not in the database:**

- `KINDS` in `miles.activity`: this epic ships `section_opened` and `lapse` only. A later epic adds its kinds by adding names to this list in its own PR; no migration is needed. Writes with a kind not on the list are refused (for the recorder that means "not stored", §3.3).
- `REASONS`: `no_time`, `not_feeling_it`, `wrong_timing`, `rule_wrong`.
- `LAPSE_CAUSES`: `tired`, `low_mood`, `avoiding_task`, `someone_asked`, `distracted`, `forgot_rule`. A `lapse` entry's `reason` must be one of these; any other kind's `reason` must be null or one of `REASONS`.

**What "append-only" means here:** a row is never deleted, and no column changes after the insert, with one exception: `reason` and `note` may be set **once, together**, on an entry that has neither (the owner answering the prompt after the action). The service has no other update and no delete, and a test checks that the package's source holds none.

Decisions and rejected alternatives:

- *A `day` column beside the instant*, rather than deriving the day from UTC at read time. It settles hazards 20 to 22: reads need no time-zone maths, a back-dated lapse lands on the day the owner meant, and the Windows daylight-saving caveat can't move old entries between days. Rejected: an invented time (noon, midnight) for a day-only lapse, because it would be stored as if it were known.
- *Kinds checked in code, format checked in the database.* Rejected: a database list (a migration per kind, across at least six later epics), and no check at all (a typo would split the history silently).
- *Text ids and no foreign keys for links.* Items live in several tables, some ids aren't integers (section ids), and both tasks and conversations can be deleted. History must outlive its item.
- *Reason set once on the row*, rather than a separate reason row or table. Readers such as #69 count skips with their reasons; one row per event keeps that a plain filter. Rejected: a second insert-only table joined on every read, and a "reason given" entry pointing at the first.
- *No free-form payload column.* The issue lists the fields, and a JSON column would invite personal text with no shape. See §5 for how #121, #146 and #18 are expected to fit.

### 3.3 Recording contract (backend)

`miles.activity` offers two ways to write, for two different callers.

**`record(engine, kind, ...) -> int | None`: for other features.** This is the "one call".

- It opens **its own short session**, writes one entry, commits, and returns the new id, or `None` when nothing was stored.
- **It never raises.** Every failure (unknown kind, bad value, database error, lock) is caught inside.
- **It is called after the caller's own commit.** The action is durable first; the history follows. If the process stops in between, the entry is lost and the action stands. An entry is therefore never stored for an action that was rolled back.
- **Its wait for the database is bounded** to a short fixed time (`ASSUMED:` 250 ms), on its own connection only. The engine's settings and every other caller's wait are unchanged. So a caller that wrongly records while it still holds an uncommitted write loses that entry after the bound instead of stalling for 5 seconds and failing (hazard 1).
- **A failure leaves one trace:** a single fixed line on the server's error output through the standard `logging` module, naming only the exception's class. No kind, value, note or SQL parameter appears in it. Callers may also check for `None`.
- Optional arguments: `occurred_at` (default now, read through `miles.db.base.utc_now`), `item` (type and id), `gear`, `reason`, `note`, `duration_seconds`, `subsystem_uid`, and `zone` for tests. `day` is always derived from `occurred_at` in the local zone; callers don't pass it.
- The gear is whatever the caller passes. The recorder looks nothing up, because no gear source exists yet.

**A strict write, taking the request's session, for this epic's own routes.** Logging a lapse, answering a prompt and recording a section open *are* the action, so their failures must reach the client as normal API errors. This function validates, adds the row to the caller's session and leaves the commit to the route, as the other routes on `main` do. `record` is a thin never-raising wrapper around the same validation.

Rejected alternatives:

- *Recording inside the caller's transaction* (shared session or savepoint). It would make action and entry atomic, but a failed flush can spoil the caller's transaction, and savepoints were seen not to be safe in every order with the current driver settings (hazard 2). Making them safe means changing how the one engine begins transactions, for every feature.
- *A background queue or worker.* `docs/architecture.md` reserves background jobs for an epic that needs them; a queue adds a thread and a shutdown path, and still loses queued entries when the process stops.
- *Turning on WAL or a global busy timeout.* That changes locking for all of MILES and isn't needed once recording happens after the commit.

**Reads.** `read_entries(engine, *, kinds=None, first_day=None, last_day=None, before_id=None, limit=50)` returns entries newest-stored first (by `id` descending) with keyset paging by id, the pattern of `read_messages`. Both days are inclusive and compare against `day`. Because lapses can be back-dated, stored order isn't always the order things happened; every entry carries `day` and `occurred_at` so a reader can sort. Later backend features (#69, #14) call this function directly, not over HTTP.

**Local day.** A small private helper in `miles.activity` turns an instant into the local day and a local day plus optional time into an instant: local zone by default, a `zone` argument for tests, time through `base.utc_now`. It follows `miles.ai.budget`'s helpers. It can't reuse `miles.tasks.clock` (unmerged, and a sibling service).

### 3.4 Where the recorder sits in the import rule

`miles.activity` is a service package with the standard allow-list: `miles.config`, `miles.privatefiles`, `miles.db` and itself. **The rule changes on purpose in one direction only:** every other service package may also import `miles.activity`, and `miles.activity` may import no other service package. This keeps imports one-way and free of cycles.

- `tests/test_ai_imports.py` (the file new packages copy) gains `miles.activity` in its allow-list, so the template carries the new rule. `miles.ai` itself records nothing in this epic.
- `tests/test_activity_imports.py` is the new guard, without that extra entry.
- `tests/test_api_imports.py` gains `miles.activity` in its allow-list and its parametrised cases.
- `docs/architecture.md` (dependency rule table and "Service packages") states the new rule. Guards on unmerged branches (`miles.tasks` in #214) are updated by whichever side merges second.

Rejected: putting the recorder in `miles.db` (that layer holds models only, and the recorder has rules and time logic), and routing all recording through `miles.api` (service code that runs outside a request, such as later agents, couldn't record).

### 3.5 HTTP API

All under `/api/activity`. **Free text, reasons and causes travel only in JSON bodies.** URLs carry at most kind names, days, a paging id and an entry id. Every success answers with a JSON body, because `apiFetch` parses one.

| Route | Body or query | Answers |
|---|---|---|
| `GET /api/activity` | query: `kind` (repeatable, optional), `from` and `to` (`YYYY-MM-DD`, inclusive, each optional), `before` (id, optional) | 200 `{entries: [...], next_before: id or null}`, up to 50 entries |
| `POST /api/activity/lapses` | `{cause, note?, day?, time?}` | 201 with the entry |
| `POST /api/activity/{id}/reason` | `{reason?, note?}`, at least one | 200 with the entry; 404 unknown id; 409 when the entry already has a reason or note |
| `POST /api/activity/section-opens` | `{section}` | 201 `{id}` |

An entry in a response: `{id, kind, day, occurred_at, logged_at, item: {type, id} or null, gear, reason, note, duration_seconds, subsystem_uid}`, with null for anything not set. `logged_at` is `created_at`.

Rules:

- **Lapse:** `cause` is required and must be in `LAPSE_CAUSES`. With no `day` and no `time` the entry is for now. `time` (`HH:MM`, local) with or without `day` gives an exact instant on that day (today when `day` is absent). `day` alone, for a day before today, gives a day-only entry with a null `occurred_at`; `day` equal to today with no `time` means now. A day or instant in the future is a 422. A local time that daylight saving makes ambiguous or skips resolves the way Python's `fold=0` does. The route writes the one entry and touches nothing else (no debt, no ledger).
- **Reason:** `reason` must be in `REASONS`; `note` is trimmed and at most 500 characters (`ASSUMED:`), the same limit as a lapse note; an empty note counts as absent.
- **Section open:** `section` is the registry id. The backend checks its form only (lowercase letters, digits and hyphens, at most 40 characters), since the registry lives in the frontend. It stores kind `section_opened` with item `section` / the id.
- **No general "write any entry" route.** Other features record from their own backend code with `record`.
- Errors use `error_response` and fixed-text `PydanticCustomError`s. No answer repeats a sent value.
- Routes are plain `def`, use `SessionDep` and commit explicitly.

### 3.6 Reason prompt (frontend)

A provider mounted once in the shell, plus a hook a section calls: `askReason(entryId)`.

Data flow: the feature's own backend route performs the action, commits, calls `record` and returns the entry id in its response. The section then calls `askReason(id)`. With no id (recording failed) it shows nothing. When the owner answers, the prompt posts to `/api/activity/{id}/reason`.

Behaviour:

- **It never takes focus and isn't modal.** It renders as a small strip in the shell, outside the section's content, with a `role="status"` announcement.
- **One key answers:** while it shows, `1` to `4` pick a reason and send it at once, and the prompt closes. `N` opens its note field; there the owner types, may choose a reason with Tab and the arrow keys, and Enter sends (a note alone is allowed). `Esc` dismisses it.
- **Keys meant for something else are left alone.** The page-level key listener exists only while the prompt shows, ignores any key pressed with Ctrl, Alt or Meta, and ignores every key while focus is in a text field, select or other editable element. From a text field the owner reaches the prompt's buttons with Tab.
- **Ignoring it is free.** It goes away after a fixed time (`ASSUMED:` 30 seconds, paused while focus is inside it), when dismissed, or when a newer prompt replaces it. Nothing is sent.
- **Failure is quiet.** If sending the answer fails, the prompt closes and nothing is shown or logged to the console; the entry simply keeps no reason.
- Without #49 there is no shared key handling, so this listener is the prompt's own. #49 later registers these keys as scoped actions and removes the listener (recorded in `docs/TODO.md`).

No feature on `main` skips or overrides anything, so nothing in the shipped UI triggers the prompt yet. It is exercised by tests through a synthetic section.

### 3.7 Lapse log (frontend)

- **Reached by a "Log a lapse" button in the shell header**, after the section links, so it is a couple of Tab presses and Enter from anywhere. There is no shortcut for it until #49, which registers the action and gives it one.
- It opens a **modal dialog on the native `<dialog>` element**, which gives focus trapping, `Esc` to close and focus return to the button with no new dependency.
- Contents, in tab order: the six causes as one choice list (keys `1` to `6` pick while focus isn't in a text field; arrow keys also move); a day field (native date input, today by default) and a time field (native time input, empty); a single-line note field; Save and Cancel.
- **Shortest path: open, one digit, Enter.** A digit only picks; Enter saves. Nothing is saved without a cause.
- On success the dialog closes, focus returns to the button and a status region says the lapse was logged. On failure the dialog stays open with what was typed and an inline error with fixed text.
- MILES never opens it by itself, and no other code calls it.
- It has no list of past lapses; reading them back is the read API.

The cause list and the prompt's reason list are the same small component: a numbered one-key choice list. Its look, the strip and the dialog follow `docs/design.md` (outlined controls, at least 44px high, usable at 800 x 600) and are added to it as shared parts. If the form parts of #154 have merged when this is built, they are used; otherwise the few styles needed are added to `styles.css`.

### 3.8 Section opens (frontend)

- A helper beside the registry maps a pathname to its section: the entry whose `path` matches, or under whose `path` the pathname falls when the entry has `routes`.
- A hook in `Shell` (which stays mounted) watches the location. **Whenever the current section's id differs from the last one it recorded, it posts one section open.** That covers the first section shown after a load or reload, and every move from one section to another. Moving between a section's sub-pages records nothing, and the not-found page records nothing.
- The last recorded id is held in a ref, so `StrictMode`'s doubled effects in development don't double the count.
- The call is fire-and-forget: it has its own timeout (`ASSUMED:` 5 seconds), and any failure is swallowed with no console output and no effect on the UI.
- Sections need no code of their own. The registry `id` becomes stored data, so the registry's comment and `docs/architecture.md` say an id is never renamed or reused.

### 3.9 Documentation

- `docs/architecture.md`: a new "Activity history" section telling later epics **how** to record (call `record` after your commit; add your kind to `KINDS`; link the item by type and id; pass the gear, duration in seconds and sub-system `uid` when known; return the entry id if the UI should offer the reason prompt; never put free text anywhere but `note`; check the result only if you need to) and **when** (one entry per thing the owner did or decided, not per internal step; offer the reason prompt only after a skip or an override; never open the lapse log for the owner). Also the table list, the changed import rule, "Where code goes", the routes, and the stale "one route so far" sentence.
- `README.md`: the recording rule in Backend conventions; the prompt hook and section-id rule in Frontend conventions.
- `docs/design.md`: the one-key choice list, the prompt strip and the dialog.
- `docs/TESTING_AND_EVALUATION.md`: manual section 26 (log a lapse by keyboard for now and for an earlier day; see section opens arrive), run against a temporary database.
- `docs/TODO.md`: follow-ups from §5 and §7 (register the lapse action and prompt keys in #49; correcting or removing an entry; the backup note now that history can't be rebuilt).

## 4. Non-functional requirements

**Recording never harms the action**
- `record` raises nothing, under any input or database state.
- Its worst-case added delay is the lock bound (`ASSUMED:` 250 ms); the normal case is one insert on a local file.
- It can't change or roll back the caller's transaction, because it never touches the caller's session.

**Privacy**
- Entries live only in the local database under `private/`. Tests, fixtures, docs, issues and PR text use synthetic values only.
- No note, reason, cause, gear or item id appears in a log line, exception text, API error or URL. The recorder's failure line names an exception class and nothing else. A database exception is never printed or re-raised with its parameters.
- The frontend writes nothing about an entry to the console.
- Tests assert these: the failure line's content, a 422 that doesn't repeat the note, and that the write routes read free text only from the body.

**Keyboard first (`CLAUDE.md` rule 7)**
- Every action works without the mouse: logging a lapse (Tab to the header button, Enter, a digit, Enter), answering the prompt (one digit), adding a note, dismissing, cancelling.
- Known data isn't re-entered: the day defaults to today and the time to now.
- Focus is always visible, returns to the button when the dialog closes, and is never taken by the prompt.
- Shortcuts aren't registered anywhere shared, because #49's registry doesn't exist; the follow-up is recorded.

**Look and accessibility (`docs/design.md`, rule 8)**
- Controls at least 44px high, layout works at 800 x 600, outlined buttons as described under "Parts for later screens".
- The dialog has a label, the choice list is a labelled group that announces the chosen option, and status changes go through a `role="status"` region that stays mounted.
- The owner sees a screenshot of the lapse log and the prompt strip before the look is settled, as `docs/design.md` asks for new screens.

**Determinism and cost**
- No AI call anywhere in this epic. Valid kinds, reasons and causes are fixed lists checked by code.

**Stack and structure**
- No new dependency, setting, background worker or logging framework. The engine's configuration doesn't change.
- Backend and frontend conventions from `README.md`; the import guards pass, including the new one.

**Tests**
- Synthetic data only. Backend: the table (columns, constraint names, no id reuse, downgrade and upgrade, the three table-list tests), the service, the four routes, the synthetic-feature test, the failure and lock cases, the no-update-no-delete check. Frontend: keyboard-only tests for the lapse log and the prompt, the section-open hook with synthetic sections, and existing tests still passing with the extra request on load (hazard 25).
- `npm run check` passes and CI is green. Permanent docs are updated in the same PRs as the behaviour they describe.

**Later clients**
- Nothing depends on the desktop window. The same routes serve the phone client (ML-14) unchanged.

## 5. Out of scope

From the issue:

- Analysing the history or showing patterns (#69).
- Tracking activity outside MILES (#34).
- Replacing the rules engine's audit log (#7).

Left out on purpose, because #68 doesn't state them (`CLAUDE.md` rule 3):

- **Recording calls inside other features.** No task, plan, rule, suggestion or chat code records anything here. Each epic adds its own kinds and calls. Only `section_opened` and `lapse` are produced.
- **Kinds for the issue's other examples** (task completed, task skipped, plan edited, rule overridden, suggestion accepted or ignored). Their epics name and add them.
- **Fields beyond the issue's list.** There is no payload or details column. Expected fit for the epics that need more, for them to confirm when they are scoped:
  - #121 focus timer: one entry per run and per pause, each with its start (`occurred_at`), `duration_seconds` and a kind per pause type. If that can't rebuild its totals, #121 adds its own table.
  - #146 system changes: its own table for the request and the before and after text, with an activity entry linking to it through `item_type` / `item_id`.
  - #18 day plan: draft edits as entries linking to the plan; the content of an edit stays in #18's own data.
  - Bed times, which `plan/PLANNING_BACKLOG.md` expects from #68: not in the issue, not built.
- **Looking up the gear.** The caller passes it. No current-gear source exists (#128, #7).
- **Validating the sub-system reference** against the `system` table, or any sub-system totals (#14).
- **Correcting, editing or deleting an entry**, including a lapse logged by mistake. The only change ever made to a row is the one-time reason.
- **Any screen that shows history**: no lapse list, no activity view, no counts. Reading is the API and the service function.
- **A general write route** that lets the UI store an arbitrary entry.
- **The action registry, a command palette entry, app-wide shortcuts or shortcut help** (#49), and any system-wide hotkey.
- **A demo page or debug trigger** for the reason prompt in the shipped UI.
- **Database backup or copy-before-upgrade** (#218, #40), WAL mode, a global busy timeout, a background worker, a logging framework.
- **Login, or the Host check** of #126.
- **A shared local-day or clock module** for all services. The helper here is private to `miles.activity`.
- **Retention, pruning, export or sync** of the history.
- **Changes to `.claude/`**, to other epics' issues, or to any open PR.

## 6. Risks and hazards

### Recording must not break or slow the action

1. **A second connection stalls behind an open write.** SQLite allows one writer. A test on 2026-12-19 with the locked SQLAlchemy 2.1.10 had one connection hold an uncommitted insert while another tried to write: the second waited about 5 seconds, then failed with "database is locked". A recorder that opens its own session while the caller still has an uncommitted write would do exactly this, inside the action it must not slow.
2. **Sharing the caller's session has the opposite risk.** An error in a flush on a shared session can spoil the caller's transaction. A savepoint contained a failed insert in the same test. But when the savepoint came **before** any other write, a later outer rollback did **not** undo the saved row. With the default driver settings, savepoints aren't safe in every order.
3. **Recording after the commit can lose an entry** if the process stops in between, and recording before it can keep an entry for an action that was rolled back. The issue ranks the action first but doesn't say which loss is acceptable.
4. **A swallowed failure is invisible.** With no logging, a recorder that fails quietly could record nothing for weeks, and the missed history can't be recovered. Reporting the failure must not reveal the entry.
5. **Stopping cuts requests off.** The server waits 2 seconds (`SHUTDOWN_TIMEOUT`). An entry sent by the UI just before the window closes can be lost.

### Coupling and structure

6. **The import rule blocks the obvious design.** Other service packages may not import a new one (§2.4). Each copied guard enforces this, including the ones in unmerged PRs, so any change to the rule has to reach them too.
7. **Later needs may not fit the entry.** See §2.8. #121 and #146 depend directly on this store and need more than the listed fields. Entries already written can't be enriched afterwards.
8. **A fixed list of kinds in the database needs a migration for each new kind.** At least six later epics add kinds. With no check at all, a typo silently splits the history.
9. **Links can outlive their target.** Tasks and conversations can be deleted. A foreign key with a cascade would delete history, and one that restricts would block the delete.
10. **Section ids become stored data.** Renaming a registry `id` later would split that feature's history.

### Migrations and parallel work

11. **Migration heads collide.** The head is `fcd812f39f71`. PR #217's revision still points at `7353c1d58eb8`, so it already has to be re-pointed. #100 will add another, as will this epic. Two heads fail `test_single_head_and_base` and stop MILES from starting. Whoever merges later updates from `main`, checks `npm run alembic -- heads` and re-points `down_revision`. CI shows the clash only once the branch contains the latest `main`.
12. **The same files conflict as text:** `miles/db/models.py`, the three table-list tests, `api/router.py`, `tests/test_api_imports.py`, `tests/conftest.py`, `sections/registry.ts`, `styles.css`, `README.md`, `docs/architecture.md`, `docs/TODO.md`.
13. **Useful parts are unmerged, with no merge date.** Waiting for #154, #216 or #102 delays this epic. Building the same parts again leaves duplicates and conflicts in `styles.css`.
14. **If #126 merges first**, new tests that build their own `TestClient` get 400 until they set the base address.

### Data safety and privacy

15. **This may be the first real personal data MILES stores.** Feature use starts recording as soon as the owner opens an updated MILES. Upgrades run at every start with no copy first. #218 adds one but is open, and only #198 depends on it. `docs/TODO.md` asks for a backup decision before MILES holds data that can't be rebuilt, which describes this history exactly.
16. **Query strings reach the terminal.** Reading "by kind and date range" with query parameters prints those kinds and dates in uvicorn's access log. Free text, reasons and lapse causes in a URL would be printed too.
17. **Exceptions can carry entries.** An unhandled error prints a traceback, and a `DBAPIError` holds the values in `params`. `UTCDateTime` puts a rejected naive datetime in its message.
18. **Lapse entries are the most sensitive data here** (mood, avoidance, free text). Append-only storage means a mistaken entry stays unless a way to remove it is designed. The issue doesn't mention correcting or deleting.
19. **The API has no login, and #126's Host check is unmerged.** Until it merges, a website that points its own name at `127.0.0.1` could read the history through the browser. This risk already exists, but on `main` there is only the health route to read.

### Time

20. **No shared "local day".** Entries are stored in UTC, while the owner means local days that roll over at midnight. Daylight saving makes days of 23 or 25 hours. `docs/architecture.md` notes that on Windows Python applies today's daylight-saving rules to past dates when it uses the computer's own zone.
21. **"For an earlier time or day" may have no exact time.** Every datetime column needs an exact instant, so a lapse logged for a day alone needs either a date of its own or an invented time.
22. **Two times per entry.** A back-dated lapse has a time it happened and a time it was logged. Filtering by the wrong one puts it on the wrong day.

### Frontend

23. **`StrictMode` runs effects twice in development**, so an opening recorded from an effect is counted twice under `npm run dev:ui`, which is also what Verify starts.
24. **"Opening a section" isn't defined.** Every start opens Home, a reload opens the section again, and moving between sub-pages stays in the same section. Counting these as use would skew "features never used" in #69.
25. **An extra request on load can break existing tests.** `App.test.tsx` answers every `fetch` with one shared `Response`, whose body can be read only once. If a recording call reads it first, Home's health check fails.
26. **Focus and stray keys.** The reason prompt must be answered with one key but never block the next action. If it takes focus, it interrupts the owner's next keystrokes. If it listens to the whole page, it can catch letters meant for a text field. Nothing on `main` handles either case.
27. **A failed recording call must stay silent.** An unhandled rejection from `apiFetch` would show in the console, and `apiFetch` has no timeout.
28. **Shortcuts built here will be rebuilt by #49**, the next epic in the build order.
29. **No test covers appearance.** Layout, contrast and focus visibility rest on manual rows and the owner's review.

### Added by the design (define-done pass)

30. **An entry can be lost between the commit and the recording call** (process stop, lock, any recorder failure). This is the chosen trade: the action always wins. The only trace is one line on the server's error output, which nobody may be watching in the desktop window.
31. **The lock bound is set on a pooled connection.** If the recorder's shorter wait isn't put back before the connection returns to the pool, other code would start failing fast on locks. Needs its own test.
32. **Recording before the commit is an easy mistake for later epics.** The result is a lost entry and up to 250 ms of delay, not a broken action, but it would go unnoticed. The docs and the synthetic-feature test must show the right order.
33. **The row isn't strictly immutable.** The one-time reason is an update. The "no other update, no delete" check is a source-level test, not a database guarantee.
34. **A kind used before it is added to `KINDS` is dropped silently in production.** Each later epic needs a test that asserts its entries were stored.
35. **Changing the import rule touches every copied guard.** `tests/test_ai_imports.py` changes here; guards on unmerged branches (#214) won't have the new entry until they update from `main`.
36. **The reason prompt can't be tried in the running app** until a feature triggers it (#7, #70). Its behaviour rests on automated tests, and its look on a screenshot produced during the build with a local, uncommitted trigger.
37. **The prompt's key listener is the first page-level key handling in MILES**, built just before #49 defines the shared rules. If #49's rules differ (for example on digits), it is reworked there.
38. **A one-key lapse can still be a wrong lapse**, and there is no way to remove it. Requiring Enter after the digit lowers the chance; it doesn't remove it.
39. **Native date, time and `<dialog>` elements** look and behave as the embedded browser draws them, and the test environment (jsdom) may support `showModal` only partly, so tests may need a small stand-in. Styling them to `docs/design.md` is limited.
40. **Every app start and reload records a Home open**, which inflates Home's count for #69. Nothing in the entry tells a start from a deliberate visit.
41. **Kind names and days appear in the access log** through the read route's query string. They are not free text, but they do show that, say, lapses were read for a date range.
42. **This table is the first data that can't be rebuilt, and no copy is taken before an upgrade** (#218 is open). Creating the table can't lose history, but every later revision that runs before #218 merges is applied to it with no copy.
43. **The epic needs exactly one revision.** If the table is ever split across two PRs, the second revision collides with other epics' heads twice as often (hazard 11).

## 7. Assumptions and open questions

Marks: **[behaviour]** changes what the owner sees or does; **[data]** changes what is stored; unmarked ones are internal.

Assumptions made while scoping the code:

- ASSUMED: `origin/main` at `5395b6e` is the base for all tasks, and code on open PRs counts as unavailable until it merges (because tasks are built from `origin/main` and other sessions own those branches).
- ASSUMED: where the two master plans differ, the newer one on `planning/session-2` gives the owner's current decisions (because it adds later, dated entries to the one on `origin/main`).

Assumptions made while defining done:

Recording and storage

1. **[data]** ASSUMED: features record **after** their own commit, on the recorder's own session, so a crash in between loses the entry and keeps the action (because the issue ranks the action first, a false entry for a rolled-back action is worse than a gap, and sharing the caller's transaction was seen to be unsafe).
2. ASSUMED: the recorder waits at most 250 ms for the database, on its own connection only, and the engine gets no WAL mode or global busy timeout (because "never slow down the action" needs a bound, and changing the engine affects every feature).
3. ASSUMED: a recorder failure leaves one fixed line on the server's error output naming only the exception class, and nothing else: no counter, no status route, no UI notice (because a silent failure would hide lost history, while anything richer isn't in the issue and must not reveal the entry).
4. **[data]** ASSUMED: "append-only" means rows are never deleted and never changed, except that a reason and note may be set once on an entry that has neither (because the prompt is answered after the entry exists, and one row per event keeps later counting simple).
5. **[data]** ASSUMED: each entry stores the local calendar day it belongs to as well as the instant, and date-range reads use that day (because days roll over at local midnight, back-dated lapses must land on the day meant, and no shared local-day helper exists).
6. **[data]** ASSUMED: a lapse logged for an earlier day with no time has no instant at all, rather than an invented one (because a made-up time would be stored as fact).
7. **[data]** ASSUMED: valid kinds, reasons and lapse causes are lists in code; the database checks only their form (because a database list needs a migration for every kind later epics add, and no check lets a typo split the history).
8. **[data]** ASSUMED: only the kinds `section_opened` and `lapse` exist after this epic; the issue's other examples are added by the epics that produce them (because naming them now would guess at features not yet designed).
9. **[data]** ASSUMED: the item link is a type name plus the item's id as text, and the sub-system is its text `uid`; neither is a foreign key (because items live in several tables, some ids aren't integers, items can be deleted, and the issue calls the sub-system a plain reference).
10. **[data]** ASSUMED: the gear is stored as whatever text the caller passes, and the recorder never looks it up (because no code holds a current gear yet).
11. **[data]** ASSUMED: the duration is whole seconds (because it is the finest grain any listed consumer needs and avoids fractions).
12. **[data]** ASSUMED: no payload or details column is added for #121, #146 or #18; they fit through several entries, the item link, or their own tables (because #68 lists the fields, and free-form data would invite unshaped personal text). Bed times, which the planning backlog attributes to #68, aren't built.
13. **[data]** ASSUMED: notes are trimmed, at most 500 characters, and single-line in the UI (because a bound is needed for validation and Enter must save).
14. **[data]** ASSUMED: entries can't be corrected or deleted, including a lapse logged by mistake (because the issue asks for an append-only store and names no correction; recorded as a follow-up).
15. ASSUMED: the service package is `miles.activity`, and the import rule changes so that any service package may import it while it imports none (because other services must be able to record, and one direction keeps imports free of cycles).
16. ASSUMED: the epic has one migration revision, based on whatever `origin/main`'s head is when its branch is cut and re-pointed if another revision merges first (because heads collide across open PRs, see hazard 11).
17. ASSUMED: this epic neither waits for #218 nor builds a database copy (because creating an empty table can't lose history, and backup belongs to #218 and #40). #218 should merge before the next revision after this one.

API

18. ASSUMED: kind names, days and ids may appear in URLs and so in the local access log; notes, reasons and causes travel only in request bodies (because the first group isn't free text, and a plain `GET` keeps the read API conventional for the later phone client).
19. ASSUMED: reads return 50 entries a page, newest-stored first, with keyset paging by id; `from` and `to` are inclusive local days and each is optional (because it copies the one paging pattern on `main` and stays stable in an append-only table).
20. ASSUMED: there is no general route for the UI to write an arbitrary entry (because every stated need is covered by the three specific write routes and backend recording).
21. **[behaviour]** ASSUMED: a lapse can't be logged for a future day or time, and there is no limit on how far back (because "earlier" is what the issue allows).
22. ASSUMED: a local time that daylight saving skips or repeats resolves as Python's `fold=0` does (because it needs a fixed, testable rule and happens twice a year).
23. ASSUMED: the backend checks only the form of a section id (because the registry exists only in the frontend).

UI

24. **[behaviour]** ASSUMED: the lapse log is reached by a "Log a lapse" button in the shell header and has no shortcut until #49 registers one (because no action registry exists, rule 7 requires registration only once #49 lands, and a temporary app-wide shortcut would be rebuilt by the very next epic).
25. **[behaviour]** ASSUMED: in the lapse log a digit picks the cause and Enter saves, so the shortest path is open, digit, Enter (because the issue says one key *picks*, and entries can't be removed afterwards).
26. **[behaviour] [data]** ASSUMED: a lapse always has a cause; only the note is optional (because the issue's "with or without a note" makes only the note optional).
27. **[behaviour]** ASSUMED: for an earlier day the lapse log offers a day field and an optional time field, using the browser's native inputs, with today and "now" as defaults (because #196's date field isn't merged and no dependency may be added).
28. **[behaviour]** ASSUMED: the lapse log is a modal dialog on the native `<dialog>` element, opened only by the owner (because it gives focus handling and `Esc` for free, and the lapse log, unlike the prompt, is something the owner chose to open).
29. **[behaviour]** ASSUMED: the reason prompt is a strip in the shell that never takes focus; `1` to `4` answer at once, `N` opens the note field, `Esc` dismisses, and keys are ignored while typing in a field or with a modifier held (because it must be one key, must never block the next action, and must not swallow typing).
30. **[behaviour]** ASSUMED: the prompt disappears after 30 seconds unless focus is inside it (because a prompt that stays would keep claiming the digit keys).
31. **[behaviour] [data]** ASSUMED: a prompt answer may be a reason, a note, or both, and each entry can be answered once (because the issue says "plus free text" and the row is otherwise unchangeable).
32. **[behaviour]** ASSUMED: a failed prompt answer or section-open call is dropped silently, while a failed lapse save shows an inline error and keeps the typed text (because the first two are optional extras and the lapse is something the owner deliberately entered).
33. **[data]** ASSUMED: a section open is recorded whenever the shown section changes, including the first one after a start or reload; sub-pages of the same section and the not-found page record nothing (because it is the plainest reading of "opening a section", and it records facts and leaves interpretation to #69).
34. ASSUMED: no demo page or debug trigger for the reason prompt ships; it is verified by automated tests with a synthetic section and by a screenshot for the owner (because nothing on `main` skips or overrides yet, and rule 3 forbids speculative UI).
35. ASSUMED: if #154's form parts or #102's write helper have merged when a task starts, it uses them; otherwise it adds only the minimal styles and a local JSON `POST` call (because waiting has no end date and duplicating whole components would conflict).
36. ASSUMED: nothing is done here about the missing login or the unmerged Host check (#126) (because it is another epic's work), although this epic makes the first personal data readable over the local API.

Open questions for the owner (none blocks the build; each has the assumption above as its default):

- Should #218 (copy before upgrade) and #126 (Host check) merge before this history holds real entries? (17, 36)
- Is losing an occasional entry acceptable in exchange for never touching the action, and is one terminal line enough notice? (1, 3)
- Should a mistaken lapse be removable? (14)
- Should the Home open at every start count as use? (33)
- Do #121, #146 and #18 accept the fit described in §5, or does one of them need a field added before real history accumulates? (12)
- Where do bed times belong, given #68 doesn't mention them? (12)
- Issue #49 should gain "register the lapse log and the reason prompt keys" for the planning session to add. (24, 29)
