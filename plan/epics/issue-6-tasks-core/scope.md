# ML-05 Tasks core: Scope

Source: GitHub issue #6 "ML-05: Tasks core" (`Depends on: #24, #30`, both merged). Milestone M2.

> This file is public. Every example value in it is invented. Nothing under `private/` or `.env` was read to write it.

Code facts were read from `origin/main` at `3efc81a` on 2026-12-18 (first written against `d2b2549` on 2026-12-14). Points marked **(probed)** were checked on 2026-12-14 by running that code in a throwaway copy with made-up tables and data; the locked versions they used haven't changed. Points marked **(unmerged)** come from open PRs or branches and can still change. Paths are relative to the repo root.

Sections 1, 3, 4, 5, 6.7 and 7 were written by the define-done pass on 2026-12-14, with no owner present, and brought in line with the code on 2026-12-18. Every choice the issue doesn't make is recorded in §7 as `ASSUMED:`. The scopes of #3 and #17 are on `main` (`plan/epics/`). Where those epics deliver a piece this one needs, this document uses their interface (§2.8, §3.11).

## 1. Problem and outcome

### 1.1 Problem

The owner's tasks live in Apple Reminders and a spreadsheet checklist. MILES has no tasks at all, so nothing else in it (the rules engine #7, the "Now" card #70, the import #10, voice capture #72) has anything to work on. This epic adds the tasks section: capture, triage into ordered lists, completion, repeating tasks, and reusable checklists.

### 1.2 What the owner can do afterwards

1. Open **Tasks**, type a title and press `Enter`: the task is in the inbox.
2. Create, rename, reorder and delete named lists.
3. Triage an inbox task into a list at a chosen position, and reorder tasks in a list or the inbox.
4. Edit a task: title, notes, due date with a hard or soft deadline type, rough length in minutes, and tags for the devices, tools or places it needs.
5. Group tasks under a parent (one level). The parent is a category; its subtasks are the work.
6. Mark a task blocked (something in its tags is unavailable, something must be bought first, or it's waiting on something already running, such as an AI job) and clear that again. It keeps its place.
7. Make a task repeat (daily, every N days, weekly, fortnightly, monthly, every N months, yearly, every N years) and choose what happens when it's overdue (must do, skip to next, low gears only with a level).
8. Open the **due** view: everything due today or earlier in the inbox and the recurring list, oldest first. Complete an item on the spot, or triage an inbox item.
9. Write a checklist template (sections, items, some optional), attach it to a dated series (e.g. one weekly class), and tick the items for each occurrence. See how far behind each series is.
10. Filter and sort a list view.
11. Do all of the above without the mouse.

### 1.3 What later features get

- #7: unit tasks in waterfall order per list with their blocked state, the stored deadline type, the stored overdue setting and gear level, and a "behind on checklists" figure (§3.8).
- #70: rough length and tags on every unit task, and the due view's order.
- #39, #43, #72: one function that creates an inbox task (§3.6).
- #68, #72: one function each where a completion and a missed occurrence happen.
- #10: fields that can hold an imported reminder (list, place in the list, tags, notes, one parent, due date).
- #49, #72: create, complete, triage and reorder exist as plain functions in the frontend that an action registry can call later.

### 1.4 How anyone can observe that it works

These restate the issue's "Done when", plus the behaviours §3 settles. Each is checked by an automated test with synthetic data, and the UI ones also by manual rows.

1. `POST /api/tasks` with only a title returns a task in the inbox; the UI's quick add does the same with `Enter`.
2. A task moved from the inbox to sit before the second task of a three-task list is second in that list afterwards, the list's positions are 0 to 3 with no gap or duplicate, and the inbox's positions are dense too.
3. Twenty overlapping move requests on one list leave every position dense and unique.
4. A parent with three subtasks keeps their order through a move of the parent to another list. The list's unit count is 3, not 4, and the parent's `is_unit` is false.
5. Completing a parent directly is refused. Completing its last open subtask marks it done.
6. A blocked task stays at its list position and is reported as blocked in the unit-task order.
7. With a fixed clock, the due view returns due inbox items and due recurring tasks in due-date order, and nothing from named lists or checklists.
8. The recurrence table in §3.5 holds for every row (month ends, 29 February, late and early completion).
9. A "skip to next" task left for three periods has three occurrences marked missed, whether the catch-up ran once or on each of the days between.
10. Completing the same occurrence twice records one completion.
11. A series generates one occurrence per date up to today, exactly once. The behind figure matches §3.7 for a synthetic series, ignores optional items and cancelled occurrences, and ignores today's occurrence.
12. An invalid request shows the owner which field is wrong, in the UI.
13. In the UI, with the keyboard only: add a task, triage it, reorder it, complete it, make another one recurring and complete it from the due view.

## 2. Codebase context and integration points

### 2.1 What exists today

`origin/main` is the finished core platform (ML-01, closed): settings, SQLite storage, Alembic migrations, one API route (`GET /api/health`), serving of the built UI, the desktop window (`miles`) and `miles serve`, and a React shell with one section (Home). On top of it are the first pieces of two other epics: the four systems tables (`miles.db.systems`, #111), which nothing writes yet, and the `miles.ai` service package with a price table and a Claude client, which nothing calls yet. A separate one-off import package, `miles.extract` (ML-03, closed), isn't connected to the app.

None of these exist yet:

- **Backend:** any task table, any route that writes, any service package that uses the database, any notion of "today" or the owner's time zone, any background job or scheduler, any stored preference, any shared API error format (open: #109).
- **Frontend:** any button, text field, list, dialog, menu or form, any shared component, any error boundary, any data-fetching or state library, any drag-and-drop library, any shortcut handling. Nothing under `frontend/` has changed since `d2b2549`.

`docs/architecture.md` (#31, merged) now holds the components, the dependency rule, where code goes and the conventions. The detailed rules stay in README "Backend conventions" and "Frontend conventions".

This epic may be the first to merge a route that writes, and #3 and #17 are building several of the missing shared pieces now (§2.8, §3.11).

### 2.2 Storage and migrations

| Area | Files | What exists and the pattern to follow |
|---|---|---|
| Base model | `src/miles/db/base.py` | Tables subclass `MilesModel` (`table=True`), which gives `id` (integer), `created_at` and `updated_at`. Datetimes are aware UTC through `UTCDateTime`; a naive one raises. `updated_at` is set by the model and by SQLAlchemy's `update()`, but not by hand-written SQL. |
| Constraint names | `src/miles/db/base.py` (`NAMING_CONVENTION`) | Names are generated. A `CheckConstraint` needs an explicit name. The `uq` and `fk` names use only the first column, so two composite unique constraints on one table that start with the same column clash unless named by hand. |
| Table registry | `src/miles/db/models.py` | Alembic sees only tables whose module is imported here (`from miles.db import base, systems`). It registers the four systems tables, and its docstring names them. |
| Model module precedent | `src/miles/db/systems.py` | One module per feature. Table models only, with a docstring that says who validates. Each class sets `__tablename__`, and `__table_args__` with `{"sqlite_autoincrement": True}` as its last item, after any named `CheckConstraint`. Single-column unique, foreign key and index names come from the naming convention. Nullable datetimes use `Field(default=None, sa_type=UTCDateTime)`. |
| Engine | `src/miles/db/engine.py` | Foreign keys are on for every connection. No WAL mode or busy timeout is set. Doesn't hide statement values in errors (§6, hazard 4) until #109 merges. |
| Session | `src/miles/db/session.py` | `iter_session` never commits. Callers commit explicitly, and closing rolls back. |
| Runner | `src/miles/db/migrate.py`, `src/miles/migrations/env.py` | `migrate_to_head(settings)` runs at every start. All pending revisions run in one transaction, with foreign keys **off**. A migration that deletes or moves rows must run `PRAGMA foreign_key_check` itself. |
| Revisions | `src/miles/migrations/versions/` | Two revisions in one chain: the empty baseline `0ce10d6767db`, then `7029ccf01790` (systems tables), which is the head. `ebd7a3d25ed5` (`ai_call`, PR #151) also follows `7029ccf01790` **(unmerged)**. New ones come from `npm run alembic -- revision --autogenerate -m "..."`, are tidied by ruff hooks in `alembic.ini`, and are read before committing. `upgrade` and `downgrade` are both expected to work. |

**One head.** `tests/test_migrations_layout.py::test_single_head_and_base` fails when the migrations folder has two heads or two bases, and MILES doesn't start with two heads. CI runs it on every pull request and on every push to `main`. A PR's run only covers the `main` it was tested against, so two PRs that each add a revision can both be green and still collide once both are merged. The rule for this epic is in §3.2.

Never call `create_all` in `src/` (a test scans for it). The commands act on the checkout's configured database, so set `MILES_DB_PATH` to a temporary file first. A feature worktree has its own `private/`, but the main checkout's is the real one.

SQLModel and SQLite behaviour that affects task tables **(probed)**, with SQLModel 0.0.50, SQLAlchemy 2.1.10, Alembic 1.20.1 and SQLite 3.53.1:

- **Table models don't validate.** A `table=True` class accepts an empty title, a negative number or an unknown enum value. Only request models, `CheckConstraint`s and foreign keys check anything.
- **A Python enum field stores the member's name, not its value** (`SOFT`, not `soft`), in a `VARCHAR` as wide as the longest name, with no `CHECK` constraint.
- **The drift check misses some changes.** `alembic check`, which `test_every_registered_model_has_a_revision` uses, doesn't notice a changed `CHECK` constraint, nor a new enum member that isn't longer than the existing ones.
- **`date` fields** work without a custom type (`sa.Date`).
- **A foreign key to the same table** works, including `ondelete="CASCADE"`. Nothing stops a row from being its own parent.
- **A unique constraint on (list, position) blocks ordinary reordering.** Moving a block of rows with one `UPDATE` and swapping two rows both fail, because SQLite checks uniqueness row by row. Rows whose list is `NULL` aren't covered by the constraint at all.
- **`sqlite_autoincrement` is autogenerated correctly, but is silently lost** the next time a migration rebuilds that table in batch mode. README "Systems tables" gives the rule: such a migration passes `sqlite_autoincrement=True` in `table_kwargs` again. SQLite's own `sqlite_sequence` table already exists on `main`, and `table_names()` in `tests/conftest.py` lists it.

### 2.3 API

| Area | Files | What exists and the pattern to follow |
|---|---|---|
| App factory | `src/miles/api/app.py` | `create_app(settings, *, ui_dir=None)`. The lifespan migrates, then puts one engine on `app.state.engine`. No middleware and no exception handlers. `settings` isn't on `app.state`, so routes can't reach it. #109 adds an exception handler and puts `settings` there. |
| Registration | `src/miles/api/router.py` | `api_router` has the `/api` prefix. A feature module exposes `router = APIRouter()` and is included here, nowhere else, without repeating `/api`. |
| Dependencies | `src/miles/api/deps.py` | `SessionDep` (one session per request) and `EngineDep`. |
| Example route | `src/miles/api/health.py` | A plain `def`, with a pydantic response model as the return type and `HTTPException(status_code, detail="...")` for errors. |
| UI fallback | `src/miles/api/ui.py` | Every `GET` outside `/api` returns the UI, so `/tasks` can be opened and reloaded directly. Never add a route outside `/api`. |

Rules: routes that touch the database are plain `def` (FastAPI runs them in worker threads, so two requests can overlap), take `SessionDep` and commit explicitly. Nothing is created at import time (`tests/test_api_imports.py`).

There is **no convention yet** for create, update, delete or list routes: status codes, partial updates, "not found", filtering, sorting or paging. FastAPI's defaults **(probed)**:

- A rejected body gives 422, and `detail` is a **list** of objects. `HTTPException` gives a **string** `detail`. The 422 body repeats the rejected input.
- Unknown JSON fields are ignored without an error. A title of only spaces passes `min_length=1`.
- A `date` field refuses a date with a time and zone.
- `model_dump(exclude_unset=True)` tells a field sent as `null` from one left out.
- A route with status 204 sends an empty body, which the frontend client can't read today (§2.4).

**Import rules enforced by tests.** These decide where task code can live, and the pattern this epic needs is on `main` (#88, README "API" bullet, `docs/architecture.md` "Dependency rule" and "Service packages"):

- **A service package** sits between `miles.db` and `miles.api`. `miles.ai` is the first. From MILES it may import only `miles.config`, `miles.db` and itself: not bare `miles`, not a sibling service package, and never `fastapi`, `starlette` or `webview`. Each package has its own guard test, copied from `tests/test_ai_imports.py`.
- `tests/test_api_imports.py`: within `miles`, code in `miles.api` may import only `miles` (the version), `miles.config`, `miles.db`, `miles.ai` and `miles.api`. A new service package is added to the list in `_is_allowed` and to the cases of `test_api_import_rule`.
- `tests/test_db_imports.py`: code in `miles.db` may import only `miles.config` and `miles.db`, and importing `miles.db.models` must not load `miles.api`, `miles.desktop` or `miles.cli`. So table models stay in `miles.db`.
- All of them scan every import at any depth, including ones inside functions, with `imported_names` in `tests/conftest.py`.

The docstring of `src/miles/api/__init__.py` still names only `miles.config` and `miles.db`.

### 2.4 Frontend

Stack: React 19, react-router 8, TypeScript 7 (strict), Vite 8, vitest 5. Nothing else is installed apart from fonts and test libraries.

| Area | Files | What exists and the pattern to follow |
|---|---|---|
| Section registry | `frontend/src/sections/registry.ts` | One entry (`id`, `label`, `path`, `component`) adds both the navigation link and the route. This is the only registration step. |
| Routing | `frontend/src/App.tsx`, `frontend/src/main.tsx` | Flat routes from the registry inside `Shell`, then a `*` not-found route. Paths match exactly, so a section can't have pages below it (e.g. `/tasks/inbox`) without extending the format (`docs/TODO.md`, "Section registry limits"). Query strings aren't used yet. `App` takes a `sections` prop for tests. |
| Shell | `frontend/src/shell/Shell.tsx` | Wordmark, section links (`NavLink` with `end`), then `<main>` with the section. A section unmounts when the owner leaves it, so state held only in the component is lost. Focus doesn't move when a section opens. |
| API client | `frontend/src/api/client.ts` | Every call goes through `apiFetch<T>(path, init)`, with `path` relative to `/api`. `init` goes straight to `fetch`, so the caller sets the method, the JSON body and `Content-Type`. An error status throws `ApiError`, which has **only `status`**: the body is dropped. A success is **always parsed as JSON**, so a 204 throws. No answer surfaces as the browser's own error. |
| Types | `frontend/src/api/health.ts` | One module per feature in `frontend/src/api/`, with a hand-written interface per response and one function per call, taking an optional `AbortSignal`. Nothing is generated from OpenAPI, and no test compares the types with the backend. Field names stay `snake_case`. |
| Loading data | `frontend/src/sections/Home.tsx` | The only example: `useEffect` with an `AbortController`, a tagged-union state and a `role="status"` region that stays mounted. Nothing refetches or writes. |
| Styles | `frontend/src/styles.css` | One plain CSS file with custom properties. Classes: `.shell*`, `.wordmark`, `.card`, `.status*`. `.card p` is muted by default. |
| Fonts | `frontend/src/fonts.ts` | Imported weights only: Geist 400, JetBrains Mono 400 and 700, Michroma 400. |

Tokens that exist: `--color-bg`, `--color-card`, `--color-text`, `--color-muted`, `--color-highlight`, `--color-attention`, `--space-1` to `--space-4`, `--radius-card`, three font families, three font sizes and a heading size. `docs/design.md` also defines an outline colour (`#62676b`) and a line colour (`#3a3d40`); #116 adds both as tokens.

Design rules that bear directly on this feature (`docs/design.md`, hard rule 8):

- Task names in lists are Geist, never Michroma. Headings and big numbers are Michroma. Buttons and times are JetBrains Mono, lower case through CSS only.
- List pattern: a muted JetBrains Mono time, the task name in Geist, line-coloured dividers.
- Buttons: 1px outline, no fill, 12px radius, 52px high. The main action has a highlight outline and text. Controls are at least 44px high, and text at least 15px.
- `--color-attention` is for warnings and debt only, never decoration.
- No gradients, shadows, card borders, filled buttons, decorative icons or extra accent colours.
- Not covered: text fields, selects, date inputs, checkboxes, tags, filters, menus, dialogs, a selected row, and empty or error states.
- The bottom of every screen is reserved for the command line from #49.
- Every screen must work at the desktop window's minimum size, 800 x 600.
- "Show the owner a mockup or screenshot before settling a new screen's look."

### 2.5 Tests

**Tests that pin today's state** and must be changed on purpose. The first three each hold the exact list of tables, and PR #151 edits the same lines:

| Test | What it pins |
|---|---|
| `tests/test_db_base.py::test_registry_registers_the_systems_tables` (PR #151 renames it `test_registry_registers_exactly_the_known_tables`) | The exact set of registered tables |
| `tests/test_db_migrate.py::test_second_call_changes_nothing` | The exact tables of a migrated database, with `alembic_version` and `sqlite_sequence` |
| `tests/test_db_systems.py::test_env_loads_the_model_registry` | The exact set of registered tables, seen from `env.py` |
| `frontend/src/App.test.tsx`, "registers only Home" | The exact section list |
| `tests/test_api_imports.py` | The list of service packages in §2.3 |
| `tests/test_config.py` | The exact settings and `.env.example` keys, if a setting is added |

**Tests that pass only if the work is done properly:** `tests/test_migrations_layout.py` (every model has a revision, one head and one base, downgrade to `base` removes every table) and `test_no_create_all_call_in_src`. In the same file, `test_autogenerated_revision_runs_without_edits` looks for exactly one file named `*_probe.py` and one named `*_change.py`, so a real revision whose file name ends that way breaks it **(probed)**.

**Backend patterns** (`tests/conftest.py`): fixtures `settings`, `engine`, `app` (not started), `client` (started and migrated) and `migrations_copy`; helpers `head_revision`, `table_names` and `write_revision`. An autouse fixture points the database and private folder at `tmp_path`. The `client` database is empty, and there is no fixture or factory for sample rows. The autouse fixture also clears `ANTHROPIC_*` variables and makes `import webview` fail. Tests control timestamps by patching `miles.db.base.utc_now`; there is nothing similar for "today". Test-only tables use a `test_` prefix. `tests/test_db_systems.py` is the pattern for testing real tables: migrate with `migrate_to_head`, check columns, constraint names and `AUTOINCREMENT` in `sqlite_master`, and read back through a new session. `tests/test_api_session.py` already proves that a request's session never commits by itself. Once #86 merges, every `TestClient` built by hand needs `base_url=BASE_URL` from `tests/conftest.py`, or the Host check answers 400 **(unmerged)**.

**Frontend patterns** (`App.test.tsx`, `Home.test.tsx`, `api/client.test.ts`): vitest globals are off, so import what you need. Tests stub `fetch` with `vi.stubGlobal`; no test may make a real request. Queries are by role, and `@testing-library/user-event` drives the keyboard. jsdom loads no stylesheet, so look, layout and scrolling are only checked by hand.

**Not covered by any test:** that the frontend types match the API. CI runs the two halves in separate jobs.

### 2.6 Checks, CI and how tasks are run

- Root `package.json`: `setup`, `check` (= `lint`, `test`, `build`), `format`, `alembic`, `dev:ui`. `lint` is ruff check, `ruff format --check` and `tsc --noEmit`. `build` doesn't typecheck.
- `ruff format --check` also checks Python code blocks in Markdown files, including this one.
- `.github/workflows/ci.yml`: a `backend` job (ruff, pytest) and a `frontend` job (typecheck, vitest, build), both on Linux, on every pull request and every push to `main`. No change is needed unless a new check is added.
- The Execute agent's allow-list (`.claude/skills/execute/SKILL.md`) has `npm`, `pytest` and `python`, but not `uv`, so backend commands go through `npm run ...`. `.claude/` must not be changed (hard rule 6).
- Don't change `uv.lock` or `frontend/package-lock.json` unless a dependency is really added. A new one needs an `ASSUMED:` entry (`CLAUDE.md`).
- No directory anywhere can be named `state`, because `.gitignore` ignores that name.

### 2.7 Later features that build on this one

These need stable shapes from this epic:

| What they need | Used by |
|---|---|
| Unit tasks (a subtask, or a task without subtasks), list order, and blocked tasks that keep their place | #7 (waterfall and skips), #70, #11 |
| Due date with the stored hard/soft type | #7 (modes), #18, #38 (Orbit deadlines), #72 (suggests the type) |
| Overdue setting and gear level of recurring tasks | #7, which applies them. This epic only stores them |
| "How far behind" on a checklist | #7, as a mode trigger input |
| Rough length and device/tool tags | #70 (gap filling), and the weekly "time spent on my systems" measure (PR #74), which combines rough length with completions from #68 |
| One way to create an inbox task | #39 (phone capture, adds a source and capture time), #43 (evening loose ends), #72 (voice) |
| A task table that can gain a workspace on every row | #8, which then requires every view, search and query to be separated |
| Create, complete, triage and reorder as callable actions | #49 and #72 (palette and shortcuts) |
| Links from tasks to systems and goals | #72, #12 |
| Places where a completion or a missed occurrence happens | #68 and #72 (activity history) |
| Fields that can hold an imported reminder | #10. The staged record is described in `docs/extract-reminders.md`, the checklist in `docs/extract-checklist.md` |

The staged data shows the shapes that #10 will bring: a reminder has a list, a place within its list, tags, notes, one parent link, a due date and a separate optional due **time**. A checklist has courses, sections, items, an `optional` flag, and per-date marks where a blank means "didn't apply that day". Importing is out of scope here, and nothing in the app may import `miles.extract`.

### 2.8 Work in flight

Merged since the first version of this document: the desktop window (#27), the export guide (#60), `docs/architecture.md` (#31), the private file helpers (#110), the systems tables (#111), and `miles.ai` with its price table and Claude client (#87, #88, #89). The window runs in private mode, so **`localStorage` doesn't survive a restart**. It is 1280 x 800, at least 800 x 600, and blocks downloads. At shutdown, requests get 2 seconds to finish.

**Open pull requests (all drafts except #74):**

| PR | What it brings | Effect on this epic |
|---|---|---|
| #149 (issue #109, API foundations). The owner settled its design on 2026-12-18 as built. It conflicts with `main` and needs `main` merged in. | `src/miles/api/errors.py` (error body `{detail, code, errors?}`, `error_response`, the app-wide 422 handler, `install_error_handlers`), `app.state.settings` and `SettingsDep`, `/docs` and `/redoc` off, `hide_parameters=True` on the app engine | **Every route task here waits for it** (§3.9). Nothing in it is built again here. |
| #126 (issue #86, local API hardening). Waits for the owner's formal review, and conflicts with `main`. | A Host check that allows only `127.0.0.1` and `localhost`, `BASE_URL` in `tests/conftest.py`, and the same `/docs` and `hide_parameters` changes as #149 | No wait. Tests here that build a `TestClient` pass `BASE_URL` once it exists. The start script of §3.12 serves on `127.0.0.1`. |
| #151 (issue #90, `ai_call` table) | Revision `ebd7a3d25ed5` on `7029ccf01790`, `src/miles/db/ai_call.py`, `DecimalText` | No wait, but the two revisions would share a parent: apply the rule in §3.2. It sets the same pattern as this epic for fixed choices: text columns with named `CHECK`s. |
| #150 (issue #94, active system document) | `miles.ai.documents`, a change to `miles.privatefiles` | None beyond `docs/architecture.md`. |
| #74 (planning docs) | `plan/`, including this file | Its ML-05 row matches the split of #6 and #72. The version on `main` still says ML-05 needs ML-02, 16 and 28, and includes voice. Issue #6 is the authority. Tasks here shouldn't edit `plan/MASTER_PLAN.md` or `plan/PLANNING_BACKLOG.md`. |

**Issues in progress without a PR:**

| Issue | State | What it delivers | Effect on this epic |
|---|---|---|---|
| #115 (frontend foundations) | Planned, not built | `ApiError` gains `code`, `detail` and `errors`; optional `routes` (sub-pages) on a `Section` | Frontend work that reads an error code or a field error waits for it. Tasks doesn't use `routes`. |
| #102 (frontend API client) | Planned, waits for #115 | `apiWrite(method, path, body?, init?)` in `frontend/src/api/client.ts` | Frontend work that writes waits for it. |
| #116 (form parts) | Branch exists, nothing on it yet | `frontend/src/forms/`: text field, text area, number field, select, checkbox, field and form error lines, outlined button, ordered-list editor; the outline and line tokens; a forms part in `docs/design.md` | Every Tasks screen waits for it. |

**Not started, and touching the same ground:**

- #112 (`miles.systems` service and routes) adds its own service error type and a handler for it in `errors.py`, its name to the import list, and `frontend/src/api/systems.examples.json` with a backend test. This epic follows the same patterns and doesn't wait.
- #117 (Systems pages) puts an error boundary around its own pages, and #104 (Chat) adds a section, a status line and, by its text, styles for a text field and an outlined button that #116 also covers. See §3.11.
- #93 adds a keyword argument to `create_app` for a fake Claude client, beside the `clock` argument of §3.1.
- #97 and #100 each add a revision. #3's later tasks are planned without one.
- #103 adds a start script under `tests/` for manual checks of Chat, the same kind as in §3.12. No shared code is planned.
- #5 (calendar) is still being scoped, and #68 hasn't started. Each is expected to add tables and routes. #5 also needs a local "today".
- #49 (palette and shortcuts) hasn't started. This epic has no action registry to use, and keyboard handling added here must leave room for it: no `Ctrl+K`, no `?`.

**Files that will conflict as text:** `src/miles/db/models.py`, `src/miles/api/router.py`, `src/miles/api/app.py`, `src/miles/api/deps.py`, `src/miles/api/errors.py`, `src/miles/migrations/versions/`, `frontend/src/sections/registry.ts`, `frontend/src/api/client.ts`, `frontend/src/styles.css`, the tests in §2.5, `README.md`, `docs/architecture.md`, `docs/design.md`, `docs/TODO.md` and `docs/TESTING_AND_EVALUATION.md`.

### 2.9 Documentation to update

- `README.md`: "Backend conventions" (a "Task tables" bullet beside "Systems tables", `miles.tasks` as a service package, create, update and delete routes, the clock) and "Frontend conventions" (the shared pieces this epic adds).
- `docs/architecture.md`: the dependency table, "Where code goes", "Model registry" (it lists every table), "API routes" (it says health is the only route) and "UI sections". `docs/TODO.md` asks each epic to keep it current.
- `docs/design.md`: the controls that neither it nor #116 covers (§3.11), and the Tasks screens.
- `docs/TESTING_AND_EVALUATION.md`: a new manual section and its contents entry. "Local verification setup" starts only the UI dev server, where every `/api` call gives a 502. It also has the command that starts a backend on a temporary database and private folder. Sections 1 to 19 are taken on `main`, so the next free number is 20 today. Rows for this feature need that backend and a way to create sample tasks. Section 9 has rows that expect a navigation with only Home and need checking when a second link appears.
- `docs/TODO.md`: remove or update the entries this epic settles (id reuse and composite constraint names for task tables, the error boundary half of the API client entry if this epic builds it, and the keyboard focus entries).
- Docstrings that state today's facts: `src/miles/db/models.py`, `src/miles/api/__init__.py`.

## 3. Technical concept

Names of modules, routes, columns and components below are the intended ones. A task may rename something for a good reason, but the boundaries, rules and data shapes are the decision.

### 3.1 Components and where they live

```
frontend/src/sections/tasks/   the Tasks section (one registry entry, path /tasks)
frontend/src/api/tasks.ts, checklists.ts   hand-written types and calls
frontend/src/forms/            shared form parts, from #116, plus a date field (§3.11)
frontend/src/ui/               the other shared pieces, built once here (§3.11)
        │  HTTP, JSON
        ▼
miles.api.tasks, miles.api.checklists   routes only: parse, call the service, shape the answer
        │
        ▼
miles.tasks        (new package: all task logic, no FastAPI)
  ├─ clock         "today" and "now" (§3.4)
  ├─ runtime       the clock plus the write lock, one per app (§3.3)
  ├─ recurrence    pure date arithmetic (§3.5)
  ├─ ordering      the only code that writes positions (§3.3)
  ├─ service       lists, tasks, subtasks, blocking, completion, moves (§3.6)
  ├─ catchup       closes missed occurrences, generates checklist occurrences (§3.4)
  ├─ checklists    templates, series, occurrences, "behind" (§3.7)
  └─ queries       views: inbox, list, recurring, due, unit-task order (§3.8)
        │
        ▼
miles.db           table models (new modules miles.db.tasks and miles.db.checklists, imported in miles.db.models)
```

**Import rules.** `miles.tasks` is a service package under the rule already on `main` (§2.3). Nothing about the rule changes:

- `miles.tasks` gets its own guard test, copied from `tests/test_ai_imports.py` without its Claude SDK checks. It may import only `miles.config`, `miles.db` and itself from MILES.
- `miles.tasks` is added to the list in `tests/test_api_imports.py`, to the dependency table in `docs/architecture.md` and to the README "API" bullet.
- Table models stay in `miles.db`. Its rule doesn't change.
- The service functions take a `Session`, so that the route owns the commit, as #112 plans for `miles.systems`. Catch-up is the one exception (§3.4).

Rejected: logic inside `miles.api` (#7 and #70 must call task logic without HTTP, and `CLAUDE.md` says not to couple core logic to one front end); tables defined inside `miles.tasks` (`miles.db.models` would have to import a higher layer).

**Wiring.** `create_app` builds one `TasksRuntime` in the lifespan, after the engine, and puts it on `app.state` beside it. Routes reach it through a new dependency in `miles/api/deps.py`, following `EngineDep`. `create_app` gains one optional keyword argument, `clock`, through which tests pass a fixed clock (#93 adds another for a fake Claude client; the two are independent). No setting is added, so `tests/test_config.py` and `.env.example` don't change.

### 3.2 Data model

Eleven tables, all subclasses of `MilesModel`, in two modules that follow `src/miles/db/systems.py` (§2.2): `miles.db.tasks` (`task_list`, `task`, `tag`, `task_tag`, `task_occurrence`) and `miles.db.checklists` (the other six). Unlike the systems tables, task rows can be deleted (§3.6), and they have no `uid`, because nothing exports them. Rules that apply to all of them:

- Every value with a fixed set of choices is stored as a **lower-case string** with a **named `CHECK` constraint** listing the allowed values. No column uses a Python enum type (§2.2: it would store the member's name and add no check). Request and response models use `StrEnum`s with the same values, and one test compares each `CHECK`'s list in the migrated database with its enum, because the drift check doesn't see a changed `CHECK`.
- Every composite unique constraint and every `CHECK` is named by hand. Single-column names come from the naming convention, as in `miles.db.systems`.
- Every table except the two pure link tables (`task_tag`, `checklist_occurrence_task`) uses SQLite `AUTOINCREMENT` through `__table_args__`, so a deleted id is never reused. A test like `test_every_table_uses_autoincrement` in `tests/test_db_systems.py` reads the table definitions at head and fails if the setting is missing, because a later batch rebuild drops it silently.
- No revision inserts rows. No list, tag or task is seeded.
- **One revision for all eleven tables**, as #3 did for its four, so the epic can collide with another epic's revision only once. If a later task needs a change, it adds a new revision; a merged one is never edited. A revision has a working `downgrade`, and its file name doesn't end in `_probe.py` or `_change.py`.

**Two revisions on one parent.** The new revision's `down_revision` is `main`'s head when it is generated: `7029ccf01790` today, or `ebd7a3d25ed5` if PR #151 has merged. The rule:

1. Whoever merges second re-points. Immediately before merging, merge `main` into the branch. If `main` has a new revision, set this revision's `down_revision`, and the `Revises:` line of its docstring, to the new head. Change nothing else in it, because the tables are independent.
2. Then check that `npm run alembic -- heads` prints one line, and run `npm run check`. `test_single_head_and_base` fails on two heads. A green CI run from before the other PR merged proves nothing, so wait for a new one.
3. Never add an Alembic merge revision, and never re-point a revision that is already on `main`.
4. Throw away any temporary database that was upgraded along the old chain.
5. Tasks of this epic that add a revision never run in parallel with each other.

**`task_list`**: a named list.

| Column | Type | Rule |
|---|---|---|
| `name` | text | 1 to 80 characters after trimming. Unique. The service also refuses a name that differs only in case. |
| `position` | integer | Display order of the lists, dense from 0 (§3.3). |

**`task`**: every task, subtask, recurring task and generated checklist item.

| Column | Type | Rule |
|---|---|---|
| `title` | text | 1 to 200 characters after trimming. |
| `notes` | text | Up to 10,000 characters. Empty string when unset. |
| `status` | text | `open` or `done`. |
| `completed_at` | UTC datetime, null | Set exactly when `status` is `done`. |
| `place` | text | `inbox`, `list`, `subtask`, `recurring` or `checklist`. Says where the task lives. |
| `list_id` | FK `task_list`, null | Set exactly when `place` is `list`. `ON DELETE RESTRICT`. |
| `parent_id` | FK `task`, null | Set exactly when `place` is `subtask`. `ON DELETE CASCADE`. A `CHECK` refuses `parent_id = id`. |
| `position` | integer, null | Dense order within the container (§3.3). Set for `inbox`, `list` and `subtask`. Null for `recurring` and `checklist`. |
| `due_date` | date, null | A calendar date, no time. Between 2000-01-01 and 2100-12-31. |
| `deadline_type` | text, null | `hard` or `soft`. Set exactly when `due_date` is set. |
| `rough_minutes` | integer, null | 1 to 1440. |
| `blocked_reason` | text, null | `unavailable`, `purchase` or `waiting`. Null means not blocked. |
| `blocked_tag_id` | FK `tag`, null | Set exactly when `blocked_reason` is `unavailable`. `ON DELETE RESTRICT` (the service handles tag removal, §3.6). |
| `recur_unit` | text, null | `day`, `month` or `year`. Set exactly when `place` is `recurring`. |
| `recur_interval` | integer, null | 1 to 999. Set with `recur_unit`. |
| `recur_anchor` | date, null | The date the schedule counts from. Set with `recur_unit`. |
| `overdue_policy` | text, null | `must_do`, `skip_to_next` or `low_gears`. Set exactly when `place` is `recurring`. |
| `overdue_gear_max` | integer, null | 0 to 99. Set exactly when `overdue_policy` is `low_gears`. |

Each "set exactly when" is a named `CHECK`. A recurring task always has a `due_date` (also a `CHECK`). Indexes: (`place`, `list_id`, `position`), (`parent_id`, `position`), (`due_date`).

**`tag`**: `name`, 1 to 40 characters, trimmed and stored in lower case, unique.

**`task_tag`**: `task_id` and `tag_id`, both `ON DELETE CASCADE`, with a named unique constraint on the pair. It keeps the `id`, `created_at` and `updated_at` of `MilesModel`, like every table.

**`task_occurrence`**: the closed occurrences of a recurring task.

| Column | Type | Rule |
|---|---|---|
| `task_id` | FK `task` | `ON DELETE CASCADE`. |
| `due_date` | date | The occurrence's due date. Unique with `task_id`. |
| `outcome` | text | `done` or `missed`. |
| `closed_on` | date | For `done`: the local date of completion. For `missed`: the date the next occurrence became due. |

**`checklist_template`**: `name`, 1 to 80 characters, unique.

**`checklist_section`**: `template_id` (`ON DELETE CASCADE`), `title` (1 to 80), `position`.

**`checklist_item`**: `section_id` (`ON DELETE CASCADE`), `title` (1 to 200), `optional` (boolean), `position`.

**`checklist_series`**: a template applied to a run of dates.

| Column | Type | Rule |
|---|---|---|
| `template_id` | FK `checklist_template` | `ON DELETE RESTRICT`. |
| `label` | text | 1 to 80 characters, e.g. "SYNTH101 Monday lecture". Unique within the template. |
| `first_date`, `last_date` | date | `first_date <= last_date`, both in the same range as `due_date`. |
| `recur_unit`, `recur_interval` | text, integer | Same values as on `task`. The anchor is `first_date`. |
| `generated_through` | date, null | The last date for which occurrences have been generated. |

**`checklist_occurrence`**: `series_id` (`ON DELETE CASCADE`), `occurrence_date`, `cancelled` (boolean). Unique on (`series_id`, `occurrence_date`).

**`checklist_occurrence_task`**: links one generated task to its occurrence, with a copy of what the template said at that moment: `occurrence_id` (`ON DELETE CASCADE`), `task_id` (unique, `ON DELETE CASCADE`), `section_title`, `optional`, `position` (order within the occurrence, sections first).

**Why one `task` table.** Subtasks, recurring tasks and checklist items all complete, block and carry tags the same way, and #7 counts all of them as unit tasks. Rejected: a series table plus one task row per recurring occurrence (rows multiply, and "must do" has only ever one open occurrence); checklist ticks in their own table (the issue says the checklist is "generated as tasks").

**Tests that pin today's state** (§2.5) change on purpose: the three lists of tables gain these eleven, and the section list gains Tasks.

### 3.3 Order and concurrency

**Containers.** A position orders rows inside one container. The containers are: the lists themselves; the inbox (top-level tasks with `place = inbox`); each list (top-level tasks with that `list_id`); each parent (its subtasks); each template's sections; each section's items; each occurrence's link rows.

**Positions are dense integers from 0 with no unique constraint.** A unique (container, position) constraint is rejected because SQLite checks it row by row and refuses ordinary shifts and swaps (§2.2), and it wouldn't cover the inbox at all. Instead:

1. **One module writes positions.** `miles.tasks.ordering` is the only code that sets `position`. A guard test scans `src/` for any other assignment.
2. **Every change renumbers.** Any operation that adds, removes or moves a row renumbers each affected container to 0..n-1 in the same transaction (both containers, when a row changes container). Only rows whose number changes are written. A container that somehow held a gap or a duplicate is repaired by the next change to it.
3. **Done tasks keep their position.** Reopening a task puts it back where it was. A view that hides done tasks shows the open ones in position order.
4. **Moves are relative, not absolute.** A move names the destination container and `before_id`: the sibling the row should sit directly before, or `null` for the end. If `before_id` isn't in the destination container (the client's view was stale), the answer is `409 stale_order` and nothing changes.
5. **One request at a time.** `TasksRuntime` holds one lock. Every tasks and checklists request, read or write, takes it before its first read and releases it after its commit. Routes are plain `def` in worker threads, so waiting on the lock blocks nothing else. With one writer at a time, two moves can never interleave their read and write.
6. **The UI sends one write at a time** (§3.11), so answers can't arrive out of order, and a reorder is one request per drop, not one per key press.

Rejected: fractional or gapped ranks (need rebalancing, and #7 and #10 want plain order); a linked list (one bad pointer loses the tail); `BEGIN IMMEDIATE` on the shared engine (changes transaction behaviour for every epic); a version number per container for optimistic locking (more for the client to carry, and the lock already removes the race, because MILES is one process).

A property-style test applies a long random sequence of creates, moves, triages, completions, deletions and parent changes, and checks after each step that every container's positions are exactly 0..n-1. A second test fires overlapping move requests from threads and checks the same.

### 3.4 Today, the time zone and catch-up

**Today.** `miles.tasks.clock` defines a small `Clock` with `today()` (a date) and `now()` (an aware UTC datetime). The default clock takes both from `miles.db.base.utc_now`, the one source of "now" that tests already patch, and turns it into today's date with the **computer's local time zone as the operating system reports it** (`astimezone()` with no argument). A day starts at local midnight. There is no time zone setting and no `tzdata` dependency. No other code in `miles.tasks` or the task routes reads the system time: a guard test scans those files for `date.today`, `datetime.now` and `utc_now` outside `clock`. `created_at` and `updated_at` keep coming from `MilesModel`.

**The server decides the day.** Every response that depends on the date carries `today` as `YYYY-MM-DD`. The frontend never works out today, and never passes a date string to `new Date(...)`. Dates travel and are compared as `YYYY-MM-DD` strings, with one small helper module for display and for the difference in days between two such strings.

**Catch-up replaces a scheduler.** `catch_up(session, today)` runs at the start of every tasks and checklists request, under the lock, and commits before the request's own work. It does two things:

1. **Closes missed occurrences.** For each open recurring task with `overdue_policy = skip_to_next`: while the occurrence after the current `due_date` is on or before `today`, write a `task_occurrence` row (`missed`, `closed_on` = that next date) and move `due_date` to that next date.
2. **Generates checklist occurrences** (§3.7) for every series date after `generated_through` and on or before the earlier of `today` and `last_date`, then sets `generated_through`.

Properties, each with a test using an injected clock:

- **Deterministic:** the result depends only on the stored data and `today`. Running it once on day 10, or on every day from 1 to 10, gives identical rows, including `closed_on`.
- **Idempotent:** a second run with the same `today` writes nothing. The unique constraints on (`task_id`, `due_date`) and (`series_id`, `occurrence_date`) back this up.
- **Forward only:** if `today` is earlier than a previous run's (the PC clock was set back), it changes nothing and undoes nothing.
- **Cheap:** two indexed queries when there is nothing to do.

The same step for one task runs after any edit to a recurring task's due date, rule or overdue setting, before the response is built. Rejected: a background thread or timer (nothing in MILES has one, it wouldn't run while MILES is off, and the outcome would depend on when it fired); working it out on read without storing it (#68 and #72 need the missed occurrence to exist as a row).

### 3.5 Recurrence arithmetic

**Stored rule.** `recur_unit` (`day`, `month`, `year`), `recur_interval` (N) and `recur_anchor`. The issue's eight choices map onto it:

| Choice in the UI | Stored |
|---|---|
| daily | `day`, 1 |
| every N days | `day`, N |
| weekly | `day`, 7 |
| fortnightly | `day`, 14 |
| monthly | `month`, 1 |
| every N months | `month`, N |
| yearly | `year`, 1 |
| every N years | `year`, N |

The UI shows `day` 7 as "weekly" and `day` 14 as "fortnightly".

**The schedule** is the dates `occurrence(k)` for k = 0, 1, 2, …, always counted **from the anchor, never from the previous occurrence**, so a short month never shifts later ones:

- `day`: anchor plus k × N days.
- `month`: the month k × N months after the anchor's, on the anchor's day of the month, or that month's last day if it is shorter.
- `year`: the year k × N years after the anchor's, same month, on the anchor's day, or the month's last day if it is shorter (29 February becomes 28 February in a year that isn't a leap year, and is 29 February again in the next leap year).

**Anchor.** Making a task recurring sets the anchor to its due date. Changing the due date or the rule of a recurring task sets the anchor to the task's due date after the edit, so the current `due_date` is always on the schedule.

**Completing an occurrence** with due date `d` on local date `t`: write a `task_occurrence` (`done`, `closed_on` = `t`), then set `due_date` to the **first schedule date strictly after the later of `d` and `t`**. The task stays `open`; its block, if any, is cleared. One completion therefore settles a late "must do" task: the schedule dates between `d` and `t` are neither generated nor marked missed.

**The three overdue settings, as far as this epic goes:**

- `must_do` (default): `due_date` stays until the task is completed. Nothing closes by itself.
- `skip_to_next`: catch-up closes missed occurrences (§3.4). An occurrence is still open and can be done until the day the next one is due.
- `low_gears`: stored with `overdue_gear_max`. In this epic it behaves like `must_do`; the views show the level beside it. #7 decides when it is shown or hidden.

**Table for tests** (all dates synthetic):

| Rule and anchor | Situation | Result |
|---|---|---|
| monthly, 2031-01-31 | schedule | 01-31, 02-28, 03-31, 04-30 |
| yearly, 2032-02-29 | schedule | 2033-02-28, 2034-02-28, 2035-02-28, 2036-02-29 |
| every 3 months, 2031-11-30 | schedule | 2032-02-29, 2032-05-30 |
| daily, must do, due 2031-06-02 | completed 2031-06-05 | one `done` row for 06-02, closed 06-05; next due 06-06 |
| daily, must do, due 2031-06-06 | completed 2031-06-05 (early) | next due 06-07 |
| weekly, must do, due 2031-06-02 | completed 2031-06-02 | next due 06-09 |
| daily, skip to next, due 2031-06-02 | catch-up on 2031-06-05 | `missed` rows for 06-02, 06-03, 06-04 (closed 06-03, 06-04, 06-05); due 06-05 |
| weekly, skip to next, due 2031-06-02 | catch-up on 2031-06-08 | nothing closed; still due 06-02 |
| weekly, skip to next, due 2031-06-02 | catch-up on 2031-06-09 | `missed` row for 06-02, closed 06-09; due 06-09 |
| monthly, must do, due 2031-01-31 | completed 2031-02-02 | next due 02-28 |

**Completing twice.** A completion request for a recurring task must carry `occurrence_due`, the due date the client saw. If it equals the current `due_date`, the occurrence is completed. If a `done` row already exists for it, the answer is `200` with the current task and nothing changes (the double `Enter` and the retried request). Otherwise `409 stale_occurrence`. Completing a task that isn't recurring and is already done also changes nothing.

**Undoing.** Reopening a recurring task removes its newest `task_occurrence` row if that row is `done`, and sets `due_date` back to that row's date. If the newest row is `missed`, or there is none, the answer is `409 nothing_to_reopen`.

### 3.6 Task rules

**Creating.** `create_inbox_task` in the service is the one way a top-level task is made. It appends to the end of the inbox. The route accepts a title alone; notes, due date, deadline type, rough length and tags are optional. Subtasks are created under a parent with the same route and a `parent_id`, appended to that parent.

**Places.** A task is in exactly one of: the inbox, a named list, a parent, the recurring list, a checklist occurrence.

- **"The recurring list" isn't a stored list.** It is every task with a recurrence rule, shown in due-date order, with no positions. Giving an inbox or list task a rule moves it there and closes the gap it leaves. Removing the rule puts the task at the end of the inbox. Recurring tasks aren't triaged into named lists.
- **Triage** is a move from the inbox to a list. The same move route serves reordering, changing list, moving back to the inbox, and moving into or out of a parent.

**Unit tasks.** A task is a unit task when it has no subtasks. `is_unit` is computed, never stored. Recurring tasks and checklist items are always unit tasks.

**Parents and subtasks (one level).**

1. A parent must be in the inbox or a named list. A subtask can't have subtasks. A task with subtasks, a recurring task or a checklist item can't become a subtask, and a recurring task or a checklist item can't get subtasks. Each refusal is a `409` with its own code.
2. A subtask has its own title, notes, status, due date and deadline type, rough length, tags and blocked state. It has no list of its own and can't recur. It goes wherever its parent goes.
3. A parent is a category. While it has subtasks, its own due date, deadline type, rough length, tags and blocked state are **kept in storage but ignored** by every view and count, and the UI shows them muted with a note saying so. Nothing is cleared, so a task that loses its last subtask is a unit task again with its values intact.
4. A parent's status is maintained by the service, never set directly. After any change to its subtasks (add, complete, reopen, delete, move in or out), a parent with at least one subtask is `done` exactly when all of them are done. Completing or reopening a parent directly is refused (`409 parent_not_completable`). A parent can't be blocked (`409 parent_not_blockable`).
5. Moving a parent moves its subtasks with it, in order. Deleting a parent deletes its subtasks; the confirmation names how many.
6. A subtask can be reordered within its parent, moved to another eligible parent, or moved out to the inbox or a list as a top-level task. A top-level unit task that isn't recurring can be moved into a parent.

**Blocking.** Set and cleared by the owner, per task.

- `unavailable`: a device, tool or place the task needs isn't available. The request names which of the task's tags it is, so the task must have at least one tag. A place is just a tag, e.g. "library".
- `purchase`: something must be bought first. No tag.
- `waiting`: the task waits on something already running, such as an AI job. No tag. (Owner decision 2026-12-18.)
- Blocking changes nothing else: the task keeps its list, position, due date and status. Unblocking clears both columns. Completing a blocked task is allowed and clears the block. If the named tag is taken off the task, the block is cleared too.
- There is no per-tag availability switch: marking "laptop" unavailable for every task at once isn't built.

**Tags.** A task's tags are sent as a list of names and replace the previous set. A name that doesn't exist yet is created. A tag that no task uses any more is deleted. There is no tag management screen.

**Deadline type.** Setting a due date without a type stores `soft`. Clearing the date clears the type.

**Deleting and undoing.**

- A task is deleted for good, after a confirmation. There is no bin.
- A list can't be deleted while it holds an open task (`409 list_not_empty`). When only done tasks are left, deleting the list deletes them too, and the confirmation says how many.
- A done task that isn't recurring is reopened by the same control that completed it, and returns to its old position.
- Nothing uses `ON DELETE CASCADE` from a list to its tasks.

**What is stored for #7, and what this epic evaluates.** Stored only, never acted on here: `deadline_type`, `overdue_gear_max`, the meaning of `low_gears`, and the blocked state (this epic only marks it and reports it). Evaluated here, because it is plain date arithmetic rather than a rule: which tasks are due, the next occurrence, closing a missed "skip to next" occurrence, generating checklist occurrences, and the behind figure. No gear, mode, skip count or waterfall cursor exists in this epic.

### 3.7 Checklist templates

**Template.** A name and an ordered tree: sections, each with ordered items, each item with an `optional` flag. A template is saved as a whole (the request carries the full tree, and array order is the order), so there are no separate routes for adding or moving one item.

**Series: where occurrences come from.** There is no calendar yet (#5 isn't a dependency), so the "recurring event" is defined here: a series has a label, a first date, a repeat rule (the same as §3.5, anchored on the first date) and a required last date. A class that meets on Mondays and Thursdays is two series of the same template.

**Occurrences are generated when their date arrives**, by catch-up (§3.4): one `checklist_occurrence` per schedule date, and for each template item one `task` (`place = checklist`, title copied from the item, no due date) plus its link row holding the section title, the optional flag and the order. A series created with a first date in the past gets all its earlier occurrences at the next catch-up.

- **Editing a template** changes only occurrences generated afterwards. Generated tasks are copies.
- **Cancelling an occurrence** (a class that didn't happen) sets `cancelled`. Its tasks are kept but shown muted and never counted. It can be un-cancelled.
- **An item that didn't apply** on one date is deleted from that occurrence, like any task.
- **Deleting a series** deletes its occurrences and their tasks, after a confirmation with the counts. **Deleting a template** is refused while it has a series (`409 template_in_use`).
- A generated task can be completed, reopened, blocked, edited and deleted. It can't be moved, made recurring, given subtasks or made a subtask (`409 checklist_task_fixed`).

**Where they show.** Generated tasks appear only in the checklists view. They are never in the inbox, a named list, the recurring list or the due view, so a long course can't flood them. Each is a unit task, but outside every list, so the waterfall in #7 doesn't walk them; #7 gets the behind figure instead.

**Behind.** Computed on request, never stored. For a series, with `today` from the clock:

- `behind_items`: the number of generated tasks that are open, not optional, and belong to an occurrence that isn't cancelled and whose date is **before** today.
- `behind_occurrences`: the number of such occurrences with at least one such task.
- `oldest_behind_date`: the earliest such occurrence date, or null.

Today's occurrence exists and can be ticked, but doesn't count as behind until tomorrow. Optional items never count. The totals over all series are the sums. Synthetic example: a weekly series from 2031-03-03 with three required items and one optional; on 2031-03-18 the occurrences of 03-03, 03-10 and 03-17 exist; with the first fully ticked, the second missing one required item and the third untouched, the figures are 4 items, 2 occurrences, oldest 03-10.

### 3.8 Views and the contract for later epics

Query functions in `miles.tasks.queries`, each taking a session and, where dates matter, `today`:

- **Inbox / one list:** top-level tasks in position order, each with its subtasks in position order.
- **Recurring:** recurring tasks by `due_date`, then `id`.
- **Due view:** open items whose effective due date is on or before today, from two sources only: top-level inbox tasks and recurring tasks. The effective due date of a unit task is its `due_date`; of a parent, the earliest `due_date` among its open subtasks. Order: effective due date, then `id`. Blocked and `low_gears` items are included and marked. Tasks in named lists and checklist items are never included.
- **Unit tasks of a list, in waterfall order** (for #7 and #70): walk the list's top-level tasks by position; a unit task yields itself; a parent yields its open subtasks by position and never itself. Only open tasks. Each entry carries its blocked state, due date, deadline type, rough length and tags.
- **Checklist behind** (§3.7).

Filters and sorts for the inbox and list views: `status` (`open` default, `done`, `all`), one `tag`, `blocked` (`true` or `false`), and `sort` (`manual` default, `due` with undated tasks last, `created` newest first, `title`). Filters and sorts apply to top-level rows; a parent matches a tag or blocked filter when any of its subtasks does. There is no paging.

### 3.9 HTTP API

All paths are under `/api`. Routes are plain `def`, take `SessionDep` and the runtime dependency, and commit explicitly.

**Conventions.** The error body, the 422 handler, the hidden statement values and the closed documentation pages come from #109 (PR #149). Route tasks start once it is on `main`, and build none of it again. The rest is set here, unless #112 has already put the same thing on `main`:

- **Every answer has a JSON body. No route returns `204`.** A delete returns `{"deleted": <id>}`. A test fails if a tasks or checklists route declares `204`. So `apiFetch` can keep parsing every success as JSON.
- Create returns `201` with the new object. Everything else that succeeds returns `200`.
- `PATCH` changes only the fields sent. A field sent as `null` clears it.
- Request models refuse unknown fields, trim titles and names before checking their length, and take dates as `YYYY-MM-DD` only.
- **The MILES error body, as #109 defines it:** `{"detail": "<one sentence>", "code": "<snake_case>", "errors": [{"loc", "msg", "type"}]}`. `errors` is there only with `422`, and `loc` is a path into the request's JSON, such as `["due_date"]`. `404` uses `not_found`, state conflicts use `409` with the codes named in this document, and a rejected request uses `422` with `validation_failed`, which #109's handler answers by itself.
- **Messages the owner can act on.** #109 passes on only a fixed list of pydantic's own messages (such as a missing field, a text too short or too long, or a number out of range). Any other pydantic error, including a bad date and a plain `ValueError` from a validator, becomes "This value isn't valid." So a rule of this epic that needs a clearer sentence raises a `PydanticCustomError` with a fixed text that never quotes the input.
- **Errors from the service.** `miles.tasks` has one error type that carries the status, `code` and `detail`. One handler for it, added in `install_error_handlers`, answers through `error_response`. This is the pattern #112 plans for `miles.systems`. Neither package can import the other's type.

**Routes.**

| Route | Purpose |
|---|---|
| `GET /tasks/overview` | `today`, the inbox's open count, the due count, the recurring count, and each list with `id`, `name`, `position`, `open_count` and `open_unit_count`. Drives the view switcher. |
| `GET /tasks?place=&list_id=&status=&tag=&blocked=&sort=` | `place` is `inbox`, `list` (with `list_id`) or `recurring`. Returns `today` and the tasks, subtasks nested. |
| `GET /tasks/due` | The due view: `today` and items, each with the task, its `source` (`inbox` or `recurring`) and `effective_due`. |
| `POST /tasks` | Create in the inbox, or as a subtask when `parent_id` is sent. |
| `GET /tasks/{id}` | One task, with subtasks and, for a recurring task, its ten newest occurrences. |
| `PATCH /tasks/{id}` | Title, notes, `due_date`, `deadline_type`, `rough_minutes`, `tags`, `recurrence` (`{unit, interval}` or `null`), `overdue_policy`, `overdue_gear_max`. |
| `POST /tasks/{id}/complete` | Body `{}`; for a recurring task `{"occurrence_due": "..."}`. |
| `POST /tasks/{id}/reopen` | Undo a completion (§3.5, §3.6). |
| `POST /tasks/{id}/block` | Body: `reason`, and `tag` when the reason is `unavailable`. |
| `POST /tasks/{id}/unblock` | Clear the block. |
| `POST /tasks/{id}/move` | Body: `to` (`{"place": "inbox"}`, `{"place": "list", "list_id": n}` or `{"place": "subtask", "parent_id": n}`) and `before_id` (a sibling id or `null` for the end). |
| `DELETE /tasks/{id}` | Delete, with subtasks. |
| `GET /tags` | Every tag name, for suggestions and the filter. |
| `POST /lists`, `PATCH /lists/{id}`, `DELETE /lists/{id}` | Create, rename, delete a list. |
| `POST /lists/{id}/move` | Body: `before_id` or `null`. |
| `GET /checklists/templates`, `POST /checklists/templates` | List; create from a name and a full tree. |
| `GET`, `PUT`, `DELETE /checklists/templates/{id}` | Read, replace as a whole, delete. |
| `GET /checklists/series`, `POST /checklists/series` | List with each series' behind figures; create. |
| `GET /checklists/series/{id}` | The series and its occurrences, each with its tasks grouped by section. |
| `PATCH /checklists/series/{id}` | `label`, `last_date`. |
| `DELETE /checklists/series/{id}` | Delete with its occurrences and tasks. |
| `PATCH /checklists/occurrences/{id}` | `cancelled`. |
| `GET /checklists/behind` | `today`, the totals and the figures per series. |

**The task object** (field names are the contract; values synthetic):

```json
{
  "id": 12,
  "title": "Book the hall",
  "notes": "",
  "status": "open",
  "completed_at": null,
  "place": "list",
  "list_id": 3,
  "parent_id": null,
  "position": 1,
  "is_unit": true,
  "due_date": "2031-06-03",
  "deadline_type": "soft",
  "rough_minutes": 20,
  "tags": ["laptop"],
  "blocked": null,
  "recurrence": null,
  "overdue_policy": null,
  "overdue_gear_max": null,
  "subtasks": [],
  "created_at": "2031-05-30T21:14:00Z",
  "updated_at": "2031-05-30T21:14:00Z"
}
```

`blocked` is `null` or `{"reason": "unavailable", "tag": "laptop"}`. `recurrence` is `null` or `{"unit": "day", "interval": 7, "anchor": "2031-06-02"}`. `subtasks` holds task objects one level deep.

`tests/test_api_session.py` already checks that a request's session never commits by itself, so no task adds that test.

### 3.10 The Tasks section

One registry entry: `id` `tasks`, label "Tasks", path `/tasks`, with no `routes` (#115's sub-pages). **The current view and its filters live in the query string** (for example `/tasks?view=list-3&status=all&sort=due`), because the views share one page, a section loses its state when the owner leaves it, and `localStorage` doesn't survive a restart of the desktop window. With no query string, the view is the inbox.

**Layout.** Inside the Tasks card:

- **Quick add** at the top: one text field. `Enter` adds the task to the inbox, clears the field, keeps the focus there, and announces "Added to inbox". It is present in every view and always adds to the inbox.
- **View switcher:** inbox, due, recurring, each list in order, checklists, with open counts for inbox and due, plus "new list".
- **The view:** its heading, the filter and sort controls (inbox and list views), then the rows.
- **Detail panel:** opens beside or below the row for editing one task.

**Views.**

- **Inbox, a list:** rows in order. A parent row can be opened to show its subtasks and an "add subtask" field. Reordering is offered only with the manual sort and no tag or blocked filter; otherwise the move control is disabled and says why.
- **Recurring:** rows by due date, each with its rule in words and its overdue setting. No reordering, no triage.
- **Due:** rows in due-date order with the due date, how many days overdue, and the source. An inbox row has "done" and "triage". A recurring row has "done" only. A line of text says inbox items are either done now if they take under 15 minutes, or triaged; nothing enforces or times it.
- **Checklists:** the series with their behind figures; opening one shows its occurrences by date, items grouped under section titles, optional items marked. From here the owner also creates and edits templates and series. The template editor uses #116's ordered-list editor for its sections and, nested, their items.

**Keyboard model.** Only focus, arrow keys, `Enter`, `Space`, `Home`, `End` and `Esc` are needed. No letter keys, no modifier combinations (the one exception is `Alt+Up` and `Alt+Down`, which #116's ordered-list editor offers beside its move controls in the template editor), nothing on `Ctrl+K` or `?`, and nothing is listened for outside the section, so #49 can add its layer on top.

- Opening Tasks puts the focus in quick add.
- `Tab` order: section links, quick add, view switcher (one stop), filter and sort controls, the rows (one stop), the detail panel when open.
- **View switcher:** `Up`/`Down` move, `Enter` opens.
- **Rows form one grid with a single `Tab` stop.** `Up`/`Down` move between rows, including opened subtasks, keeping the same column. `Left`/`Right` move between the controls of a row. `Home`/`End` go to the first and last row. `Enter` or `Space` activates the focused control. The controls of a row are, in order: **done** (a checkbox; on a parent, the open/close toggle instead), **title** (opens the detail panel), **move** (inbox and lists), **triage** (inbox rows, in the inbox and due views). Focus starts on "done", so completing a run of tasks is `Enter`, `Down`, `Enter`.
- **Move mode:** `Enter` on "move" picks the row up. `Up`/`Down` shift it among its visible siblings on screen only. `Enter` drops it and sends **one** move request. `Esc` puts it back and sends nothing.
- **Triage picker:** a dialog with two steps. First the list (arrow keys, `Enter`; the list chosen last time in this session is preselected). Then the position: the list's open top-level tasks with an insertion marker that `Up`/`Down`, `Home` and `End` move, starting at the end; `Enter` confirms. `Esc` goes back one step, then closes.
- **Detail panel:** ordinary form controls in `Tab` order: title, notes, due date, deadline type, rough length, tags, blocked (and which tag), repeat (the eight choices and N), overdue setting (and gear level), parent (none, or an eligible task in the same place), delete. **Each field saves when it is committed** (`Enter` in a one-line field, or leaving the field); there is no save button. `Esc` closes the panel and returns the focus to the row's title.
- **When the focused row disappears** (completed with done tasks hidden, triaged, deleted), focus moves to the next row, or the previous one if it was last, or quick add if the view is now empty. Focus never falls back to the page.
- **Confirmations** (delete a task, a list, a series) open with the focus on "cancel" and close on `Esc`.

**Data flow.** A view loads `GET /tasks/overview` and its own list when it opens, when the view or a filter changes, after the write queue empties (§3.11), and when the window regains focus or becomes visible again (so a page left open overnight gets the new `today`). A write updates the screen at once, then the queue sends it; if it fails, the view reloads from the server and shows the error message.

**Scrolling.** The page scrolls as a whole. The focused row, and a row being moved, is kept in view with the browser's "nearest" scrolling.

**Look.** Rows follow the list pattern in `docs/design.md`: a muted JetBrains Mono date, the task name in Geist, line-coloured dividers. Buttons follow its button rule. `--color-attention` marks only overdue dates and "behind" figures. Blocked is shown in muted text with a word, never by colour alone. The outline and line colours are tokens from #116. The Tasks page and every new control (§3.11) are **a proposal**: `docs/design.md` gains them under a heading that says "proposed in #6, not yet confirmed by the owner", each PR that adds a screen includes screenshots of its states, `docs/TODO.md` gains "Owner to confirm the look of Tasks", and no document says the owner approved it. All look is in `styles.css` behind class names, so a restyle doesn't touch logic or tests.

### 3.11 Shared frontend pieces, built once

Parallel tasks must not each invent these, and this epic must not build a second copy of a piece another issue delivers. None of them is on `main` today. Form parts live in `frontend/src/forms/` (#116's folder), the client in `frontend/src/api/client.ts`, and the rest in `frontend/src/ui/`, each with its own test. **Check `main` before adding one.**

**Delivered by other issues. Wait for them, and use their interface as it is:**

| Piece | Delivered by | Interface | What waits |
|---|---|---|---|
| Error body, 422 handler, `error_response` | Open issue #109 (PR #149) | §3.9 | Every route task. Storage and `miles.tasks` don't wait. |
| `SettingsDep`; `/docs` and `/redoc` off; hidden statement values | Open issue #109 (PR #149); #86 (PR #126) makes the last two changes too | Task routes don't need `SettingsDep` | Covered by the wait above |
| `ApiError` details | Open issue #115 | `status`, plus `code`, `detail` and `errors` (`{loc, msg, type}`), undefined when the body isn't a MILES error. `message` is a fixed text, never the server's. | The write queue, and every view that shows an error |
| JSON write helper | Open issue #102, after #115 | `apiWrite<T>(method, path, body?, init?)` with `POST`, `PUT`, `PATCH` or `DELETE`. `apiFetch` keeps its signature. | Every frontend call that writes |
| Text field, text area, number field, select, checkbox, field error line, form error line, outlined button, ordered-list editor; outline and line tokens; the forms part of `docs/design.md` | Open issue #116 (nothing built yet, so names and props aren't fixed) | Native controls with a visible label; a field error tied to its field | Every Tasks screen |

**Built by this epic. No open issue delivers them:**

| Piece | What it is | Can start |
|---|---|---|
| Write queue | A hook that sends a view's writes one at a time, in order, and tells the view when it is empty or when a write failed. It takes a function per write, so it doesn't depend on `apiWrite` itself. | After #115, for the error it reports |
| `DateField` | The browser's date input, in `frontend/src/forms/`, built like #116's fields. Its value is a `YYYY-MM-DD` string and never passes through `Date`. | After #116 |
| `Dialog` | The browser's `<dialog>`: traps focus, closes on `Esc`, returns focus to where it was. Used for confirmations and the triage picker. #3 builds none on purpose. | After #116, for its buttons |
| Row grid hook | The roving-focus behaviour of §3.10 (one `Tab` stop, arrows, `Home`/`End`, focus repair when a row disappears). | Now |
| `StatusMessage` | A `role="status"` region that stays mounted, as Home does, for "added", "saved", "moved" and errors. #104 and #117 plan such a region inside their own pages, not as a shared part. | Now |
| Date helpers | Display of a `YYYY-MM-DD` string, and the number of days between two of them, without time zones. | Now |

**Built by whoever comes first:** `ErrorBoundary`, which shows a short message and a reload button on a render error while the navigation keeps working. Open issue #117 plans one around the Systems pages only, and it waits for #112, #115 and #116. If #117 is on `main` when the Tasks page is built, use its component. If not, this epic builds it in `frontend/src/ui/` and wraps the section inside `Shell`, so that it covers every section and #117 can use it. Tasks doesn't wait for #117.

A field error from the API (an entry of `errors`, matched by its `loc`) is shown under the matching field, and any other error's `detail` in the status region. An error without a `code` shows a fixed sentence.

### 3.12 Tests, verification and docs

- **Backend:** unit tests for recurrence (the table in §3.5), ordering (§3.3), catch-up (§3.4), parents (§3.6), checklists and "behind" (§3.7), each view (§3.8), and API tests for every route and error code. #109 tests the error shape itself. A fixed-clock fixture and a small factory for synthetic lists and tasks are added to `tests/conftest.py`.
- **Guards:** the `miles.tasks` import rule; only `ordering` writes positions; only `clock` reads the time; `CHECK` lists match the enums; `AUTOINCREMENT` is present at head; no route returns `204`. (`tests/test_db_systems.py` already checks that `env.py` loads `miles.db.models`.)
- **Types in step:** one committed file of sample responses with invented values, `frontend/src/api/tasks.examples.json`, following the pattern #112 sets with `systems.examples.json`. The frontend tests use it for their stubbed answers too. A backend test checks each sample against its response model, with no missing or extra field. A frontend test checks each sample has exactly the fields of the hand-written type. A field renamed on one side then fails CI.
- **Frontend:** component tests by role with `user-event` for each keyboard path in §3.10, and for each shared piece. `fetch` is stubbed.
- **Manual checks:** a start script under `tests/` (never importable from `src/`) starts the real app on a temporary database with synthetic lists, tasks, a recurring task and a checklist series, and takes an optional fixed date. `docs/TESTING_AND_EVALUATION.md` gains a section (the next free number when the task runs, 20 today) with the start command and the rows, including look, layout and scrolling, which jsdom can't check.
- **Docs:** the files in §2.9. The README and `docs/architecture.md` gain `miles.tasks`, the task tables and their rules (§3.2), the write conventions of §3.9, "today comes from the clock", and the shared UI pieces this epic adds.

## 4. Non-functional requirements

### 4.1 Speed and manual effort (hard rule 7)

1. **Keyboard-first:** every action in §1.2 works with the keys in §3.10 and no mouse. The mouse works too, but nothing needs it. Each keyboard path has a component test.
2. **Fewest steps for the frequent actions**, counted from the moment the section is open:
   - Add a task: type the title, `Enter`. The focus is already in the field and stays there for the next one.
   - Complete a task: `Enter` on its row. The next: `Down`, `Enter`.
   - Triage: `Right` to "triage", `Enter`, `Enter` to accept the preselected list (or arrows first), `Enter` to accept the end of the list (or arrows first).
   - Reorder: `Enter` on "move", arrows, `Enter`.
3. **Sensible defaults, nothing typed twice:** a new due date is `soft`; a new recurring task is `must do`; the triage picker preselects the list used last in this session and the end of the list; tag entry suggests existing tags; a new series copies nothing by hand, since the template supplies every item.
4. **Fields save as they are committed.** There is no save step and no "unsaved changes" state to lose when the section is left.
5. **No shortcut layer here.** Actions are plain functions so #72 can register them in #49's registry. Until then, nothing in this section claims a global key.
6. **Responsive:** a write shows on screen immediately and is confirmed in the background. With 500 synthetic tasks in one list, each list route answers within 300 ms in an API test on the CI runner, and a move writes only the rows whose position changed.

### 4.2 Correctness and determinism

1. Positions in every container are 0..n-1 after every operation, including under overlapping requests (§3.3).
2. Every date-dependent result is a function of stored data and the injected `today` (§3.4). No test depends on the real date.
3. No AI is involved anywhere in this epic.
4. A failed request changes nothing: each route commits once, at the end.
5. Completing is safe to repeat (§3.5).

### 4.3 Privacy and security

1. Tests, fixtures, the sample response file, the demo start script, screenshots, docs and migrations hold invented values only: no real list name, course code, routine or tag.
2. No migration inserts rows.
3. Task text never reaches a log or a traceback: statement values are hidden on the app engine, the validation error doesn't echo the rejected input, and no route logs a body.
4. Nothing loads from outside sites on the API's origin (`/docs` and `/redoc` are off).
5. No new dependency, backend or frontend. `uv.lock` and `frontend/package-lock.json` don't change.
6. Nothing in `src/` imports `miles.extract`, and nothing reads `private/` except the database at `settings.db_path`.

### 4.4 Accessibility and design

1. Every control has an accessible name, and every field a visible label. The row grid exposes its rows and controls to a screen reader, and the status region announces adds, saves, moves, completions and errors.
2. Focus is always on a visible element (§3.10), with the highlight focus outline.
3. State is never shown by colour alone: blocked, overdue, optional, cancelled and behind each have a word or a number.
4. `docs/design.md` holds throughout: tokens only, task names in Geist, controls at least 44px high, text at least 15px, contrast 4.5:1, no gradients, shadows, card borders, filled buttons or decorative icons, and the bottom of the screen left free for #49's command line.
5. The section works at the desktop window's minimum size, 800 x 600.

### 4.5 Maintainability

1. The import rules of §3.1 hold, enforced by tests.
2. `upgrade` and `downgrade` both work for every revision, and there is one migration head when each PR merges (the rule in §3.2).
3. `.claude/`, `plan/MASTER_PLAN.md` and `plan/PLANNING_BACKLOG.md` aren't changed.
4. `npm run check` passes and CI is green. The permanent docs in §2.9 are updated in the same PRs as the behaviour they describe.

## 5. Out of scope

From the issue:

- Everything in #72: voice capture, MILES suggesting the deadline type, links from tasks to systems, sub-system ideas, registering shortcuts and palette entries, and recording to the activity history.
- Workspaces (ML-06, #8), priority ranking (ML-09), goals (ML-10), scheduling (ML-08, ML-17) and importing existing reminders or the spreadsheet checklist (ML-04, #10).

Settled here as not part of this epic:

- **Anything #7 does:** applying the overdue setting or the gear level, hiding `low_gears` tasks, modes and gears, skips and skip counts, the waterfall cursor, the order in which lists are walked, and rejecting changes that break a rule.
- **Gap filling and the "Now" card** (#70). This epic only stores rough length and tags.
- A scheduler, background job, notification or reminder alarm.
- A time zone setting, a "my day starts at" setting, or any other new setting or preference storage.
- A due **time**. Only a date is stored.
- Availability per tag (one switch that blocks every task needing a device), and a list of places separate from tags.
- Tag management (rename, merge, colours), a bin or undo history for deleted tasks, bulk actions, search, and paging.
- Subtasks deeper than one level, recurring parents, recurring subtasks, and a recurring task inside a named list.
- Postponing or skipping a single occurrence by hand.
- Checklist occurrences taken from the calendar (#5), a series on several weekdays in one rule, and applying a template edit to occurrences already generated.
- Drag and drop as a designed feature, and any drag-and-drop library.
- Sub-pages for Tasks (#115 adds them to the registry for other sections), a data-fetching or state library, and generated API types.
- Backups before an upgrade (#40). The entry in `docs/TODO.md` stays, and it matters more once this merges (§6.1, hazard 1).
- A check of links after every migration run in `env.py`. This epic's revision only creates tables.

## 6. Risks and hazards

### 6.1 Storage and first personal data

The first tables are on `main` (#111), but nothing writes them yet, so tasks may still be the first personal data MILES stores.

1. **No backup before an upgrade.** Every start upgrades the real database with no copy first, and a wrong upgrade that succeeds can't be undone. #40 isn't built. `docs/TODO.md` asks for a decision before the first real data is written.
2. **Deleted ids are reused.** Without `AUTOINCREMENT`, SQLite can give a deleted task's id to the next one, so an id kept elsewhere (history, a log) could point at a different task. #111 settled this for the systems tables only; `docs/TODO.md` leaves it open for the rest. The setting is also lost silently when a later migration rebuilds the table (§2.2), and #8 is likely to rebuild it.
3. **Nothing checks links after a migration**, because foreign keys are off while one runs. Task tables link to each other and to themselves.
4. **Database errors print task text.** **(probed)** An unhandled error on the app's engine includes the statement's values, so a task title would appear in the server's traceback. Only the migration engine hides them today. #109 fixes this.
5. **`/docs` and `/redoc` load scripts from outside sites** on the same origin as an API with no login. #109 turns them off.
6. **The autogenerated revision needs a close read.** Eleven tables with many hand-written `CHECK`s are more than any revision so far, and the drift check doesn't see a wrong `CHECK` (§2.2). `env.py` loading the registry is now tested.
7. **Migration heads collide.** PR #151, #97 and #100 each add a revision, and #5 and #68 are expected to. Two heads fail `test_single_head_and_base` and stop MILES from starting. The rule is in §3.2. The three tests that list every table (§2.5) conflict at the same moment.

### 6.2 Order and concurrency

8. **Reordering is the riskiest write.** The waterfall (#7) depends on exact order. A unique position blocks simple moves, and without one, nothing stops duplicates or gaps (§2.2). Positions also change on triage, deletion, a change of list and a change of parent.
9. **Overlapping requests.** Routes run in parallel threads, and holding down a "move" key sends several requests at once. Each reads, changes and writes positions, so one can overwrite another, or fail with "database is locked" if it waits too long. Answers can also arrive in a different order from the requests.

### 6.3 Dates and recurrence

10. **There is no "today".** Timestamps are UTC, and the owner's day starts about half a day earlier. Using the UTC date would show tasks as due or overdue on the wrong day. There is no time zone setting, and named zones fail on Windows because `tzdata` isn't installed **(probed)**. In the browser, `new Date("2031-06-03")` means UTC midnight, with the same trap.
11. **Nothing runs when a date passes.** Closing a missed "skip to next" occurrence, creating the next one and noticing that something is overdue all depend on time, but MILES has no scheduler and may be off for days. Several occurrences can be missed before the next start, and a result that depends on when the owner opens MILES wouldn't be deterministic.
12. **Calendar edge cases:** monthly on the 31st, yearly on 29 February, a drift from the original day after a short month, and whether the next date counts from the due date or from the completion. The issue doesn't say. No date library is installed beyond Python's own.
13. **Completing twice.** A double `Enter`, or a retry after a lost answer, could complete two occurrences of a recurring task.

### 6.4 Points the issue leaves open

14. **Parents and subtasks:** whether a subtask can have its own due date, list, tags, blocking or recurrence; what completing, deleting, blocking or moving a parent does to its subtasks; whether a parent completes by itself; and what happens when an existing task gets its first subtask and stops being a unit task, or loses its last one.
15. **"The recurring list"** may be a real list with positions or just every recurring task. Recurring tasks aren't triaged, so they may have no place in a named list.
16. **Blocking has two causes:** an unavailable device, tool or place in the tags, and something to purchase first. The issue doesn't say whether availability is set per tag (blocking every task with it) or per task, nor where the places come from, since tags are described as devices or tools.
17. **The gear level is stored before gears exist.** #7 isn't built, and the owner's gear scale is private. The range can't be checked here, and a wrong guess means a later data migration.
18. **Checklist occurrences have no source.** "A recurring event" suggests the calendar, but #5 isn't a dependency. How "behind" is counted (items or occurrences, with or without optional ones, up to which date) isn't defined, and #7 will compute a mode from it. Later edits to a template, and cancelled occurrences, are also open.
19. **Checklist tasks multiply.** A template generated for every class of a course can add hundreds of tasks. They must not flood the inbox, the lists or the due-task pass, and whether each one counts as a unit task affects #7.
20. **Deleting a list or a template that is in use** isn't covered, nor is undoing a completion. `ON DELETE CASCADE` would remove tasks silently.

### 6.5 Interface

21. **First forms, lists and shared controls.** Every component is new, and tasks that build UI in parallel could each invent their own button, text field and list row. #116 covers the form parts, but nothing of it is built yet.
22. **Keyboard use is untested ground.** Focus doesn't move when a section opens, so reaching the quick-add field takes several Tab presses. After completing, triaging, moving or deleting a row, the focused element may disappear and focus falls back to the page. Arrow keys and `Enter` mean different things in a list, a text field and a select. The shortcut layer (#49) comes later.
23. **Error details don't reach the UI.** `ApiError` carries only the status, an empty answer throws, and the two `detail` shapes differ (§2.3). #109 (backend) and #115 (frontend) fix the error details, and neither is merged. An empty answer still throws, so no route sends one (§3.9).
24. **Views go stale.** Nothing refetches. Counts, the inbox and the due-task pass show the same tasks in different places, and a page left open overnight keeps yesterday's "today".
25. **A render error blanks the whole app**, because there is no error boundary.
26. **Long lists scroll the whole page.** `.shell` has a minimum height and no maximum. Moving a row with the keyboard must also keep it in view.
27. **The look needs the owner.** `docs/design.md` asks for a mockup or screenshot before a new screen is settled, and an unattended run can't get that approval.

### 6.6 Delivery

28. **Shared files.** Most tasks of this epic, and the parallel epics, edit the same few files (§2.8). Parallel waves will conflict there.
29. **Types can drift.** The frontend types are written by hand, and no test fails if a field is renamed in the API only.
30. **`/verify` starts with no backend**, so browser rows for tasks fail or are skipped unless each section says how to start one on a temporary database. Running `miles serve` without `MILES_DB_PATH` in the main checkout opens the owner's real database.
31. **Personal examples.** Real list names, course codes and routines must not appear in tests, docs, seeded data or migrations (hard rule 1). Anything inserted by a migration is public.

### 6.7 Risks the design in §3 adds

32. **No database constraint guards order.** Dense positions rest on one module, the lock and the tests (§3.3). Hand-written SQL, a data migration or a later epic that writes `position` directly could break a list without an error. The next change to that container repairs gaps, but not a wrong order.
33. **The lock covers only tasks requests in one process.** Another feature's write at the same moment can still make SQLite report "database is locked" after its wait, and a second MILES process on the same file isn't covered at all. The lock also makes task reads wait for task writes; with one user that is short, but a slow request delays the rest.
34. **Read requests write.** Catch-up runs on `GET`, so a read can fail for a write reason, and anything that assumes reads change nothing (caching, a read-only database) is wrong for these routes.
35. **"Today" follows the computer's clock and zone.** A wrong PC clock, travel, or an always-on box (ML-15) set to another zone shifts every due date and closes "skip to next" occurrences on the wrong day. Missed rows aren't undone when the clock is corrected. A late night past midnight already counts as the next day.
36. **A long absence writes many rows at once.** A daily "skip to next" task after a year off writes about 365 missed rows, and a series created with an old first date generates every past occurrence in one request. The date range check bounds it, but the first request after a long gap is slow.
37. **A late "must do" completion drops the dates in between** (§3.5). If #7 or #68 later needs each skipped date as its own record, the completion rule changes and old data can't be rebuilt.
38. **A parent's ignored values are still stored.** A due date on a task that later became a parent is invisible to the due view and to #7, and comes back when the last subtask goes. Code that reads `due_date` without checking `is_unit` gets it wrong.
39. **Checklist items are unit tasks outside every list.** If #7 counts unit tasks by querying the table instead of using the waterfall-order function (§3.8), hundreds of checklist items inflate the count.
40. **Template edits don't reach generated occurrences,** and a series can't change its rule after creation. Fixing a typo in an item means editing each generated task, or deleting and recreating the series, which loses its ticks.
41. **Done tasks pile up.** They keep their positions and there is no paging, so a list used for years returns thousands of rows under `status=all`, and deleting a list deletes its done tasks.
42. **Shared pieces could be built twice.** Most now have one owner (§3.11), but the error boundary has none until someone starts it, and #104's text still includes styles for a text field and an outlined button that #116 delivers. Every task that touches a shared piece must check `main` first.
43. **This epic waits on unmerged work.** Routes need #109. Screens need #115, #102 and #116. #102 can't start before #115 merges, and #116 has only a branch. If #116 ends up with different parts from those its issue lists, the Tasks screens have to adapt.
44. **Saving each field as it is committed** means a half-finished edit is already stored, and a slip can't be cancelled. Combined with hard deletes, there is no way back from a mistake except typing it again.
45. **The gear range is a guess** (0 to 99). If the owner's scale uses other values, #7 needs a migration.
46. **The look is unapproved** when it merges (§3.10). A restyle after the owner's feedback is likely.

## 7. Assumptions and open questions

Marks: **[BEHAVIOUR]** changes what the owner sees or does. **[DATA]** changes what is stored. Unmarked entries are technical.

### 7.1 From the context pass

- ASSUMED: issue #6 overrides the ML-05 row in `plan/MASTER_PLAN.md` on `main` (because that row predates the split of #6 and #72, and PR #74, still open, updates it).
- ASSUMED: `docs/architecture.md` and the README "Backend conventions" and "Frontend conventions" are the current rules (because #31 has merged).

### 7.2 From the issue

- ASSUMED: the default deadline type is soft (because the issue says so). **[BEHAVIOUR]**
- ASSUMED: the default overdue setting of a recurring task is must do (because the issue says so, matching the owner's current rule). **[BEHAVIOUR]**

### 7.3 Where the code lives and shared conventions

- ASSUMED: all task logic lives in a new package `miles.tasks`, which `miles.api` may import and which may itself import only `miles.config` and `miles.db` (because #7 and #70 must call task logic without HTTP, and `main` now has this service-package rule, with `miles.ai` as its first package).
- ASSUMED: table models stay in `miles.db` (because `miles.db.models` must register them and may not import a higher layer).
- ASSUMED: every route answers with a JSON body and none returns `204` (because `apiFetch` parses every success as JSON, and the scopes of #3 and #17 do the same).
- ASSUMED: errors use the body `{detail, code, errors?}` from #109, with `detail` as a sentence and the code `validation_failed` for a rejected request, and `ApiError` gets the same three from #115. This replaces the `{code, message, fields}` shape first written here (because the owner settled PR #149 as built on 2026-12-18).
- ASSUMED: hidden statement values and turning off `/docs` and `/redoc` come from #109, not from this epic (because PR #149 already contains both).
- ASSUMED: route tasks wait for #109, and screens wait for #115, #102 and #116; storage and the `miles.tasks` logic start without them (because building temporary versions would put second copies on `main`).
- ASSUMED: the error boundary is built here, for every section, unless #117 has merged first (because #117 plans one for its own pages only and waits for three other issues).
- ASSUMED: all eleven tables come in one Alembic revision, and whoever merges second re-points `down_revision` (because #3 did the same, and every extra revision is another chance of two heads).
- ASSUMED: `task_tag` keeps its own `id` and has a unique constraint on the pair, not a composite primary key (because every MILES table subclasses `MilesModel`, which supplies the key). **[DATA]**
- ASSUMED: the default clock is built on `miles.db.base.utc_now` (because tests and the other epics already use that as the one source of "now").
- ASSUMED: tables use `AUTOINCREMENT`, with a test that it is still there at head (because #68 and #72 will keep task ids, and `docs/TODO.md` leaves the question open for tables outside #3). **[DATA]**
- ASSUMED: fixed-choice columns are lower-case strings with named `CHECK` constraints, not enum columns (because an enum column stores the member name and adds no check). **[DATA]**
- ASSUMED: no backup is taken before an upgrade, and this epic's migration gets no link check (because #40 owns backups and the revision only creates tables).
- ASSUMED: one sample-response file is checked against both the backend models and the frontend types (because nothing else catches a field renamed on one side).
- ASSUMED: a start script under `tests/` with synthetic data and an optional fixed date is how `/verify` checks Tasks (because verification otherwise has no backend, and running `miles serve` in the main checkout opens the real database).

### 7.4 Order and concurrency

- ASSUMED: positions are dense integers with no unique constraint, written by one module, and every tasks request runs under one in-process lock (because SQLite refuses ordinary shifts under a unique constraint, and MILES is one process).
- ASSUMED: a move names the sibling to sit before, not an index, and a stale one is refused with 409 (because an index from an old view would silently put the task in the wrong place).
- ASSUMED: lists themselves have an order the owner can change, used for display only; #7 configures the order the waterfall walks them in (because the issue says "named, ordered lists" and #7 says "a configured order"). **[BEHAVIOUR] [DATA]**
- ASSUMED: new tasks go to the end of the inbox, and the inbox can be reordered like a list (because oldest-first suits triage, and the mechanism is the same). **[BEHAVIOUR]**
- ASSUMED: a done task keeps its position, and reopening it puts it back there (because undoing a slip shouldn't lose the task's place). **[BEHAVIOUR] [DATA]**
- ASSUMED: reordering with the keyboard is a pick-up, arrows, drop gesture that sends one request (because it uses only arrows and `Enter`, and avoids a burst of requests from a held key). **[BEHAVIOUR]**

### 7.5 Today and time

- ASSUMED: today is the date in the computer's local time zone, the day starts at midnight, and there is no time zone setting (because there is no `tzdata` on Windows, no settings screen, and #17's scope takes the month the same way). **[BEHAVIOUR]**
- ASSUMED: date-driven changes happen in a catch-up step at the start of each tasks request, not in a scheduler (because nothing in MILES runs in the background, and the result must depend only on the data and the date).
- ASSUMED: tasks have a due date and no due time (because the issue lists "due date" only, and the Reminders export lost its times). **[BEHAVIOUR] [DATA]**
- ASSUMED: dates must lie between 2000 and 2100 (because a mistyped year would otherwise generate thousands of occurrences). **[BEHAVIOUR]**

### 7.6 Recurrence

- ASSUMED: "the recurring list" is every task with a repeat rule, in due-date order, not a stored list; a recurring task is in no named list and has no position (because the issue says recurring tasks aren't triaged, and #7 places overdue ones itself). **[BEHAVIOUR] [DATA]**
- ASSUMED: giving a task a repeat rule moves it to the recurring list, and removing the rule sends it to the end of the inbox (because it then needs triage like any new task). **[BEHAVIOUR]**
- ASSUMED: a recurring task is one row whose due date moves on, with a log row per closed occurrence (because "must do" has only one open occurrence, and #68 and #72 need missed occurrences as records). **[DATA]**
- ASSUMED: weekly and fortnightly are stored as every 7 and every 14 days (because that needs no fourth unit and the dates are identical). **[DATA]**
- ASSUMED: the schedule counts from an anchor date, so monthly on the 31st falls on the last day of shorter months and returns to the 31st, and yearly on 29 February falls on 28 February except in leap years (because counting from the previous occurrence would drift). **[BEHAVIOUR]**
- ASSUMED: completing an occurrence sets the next due date to the first schedule date after both the old due date and today, so one late completion clears a "must do" task and the dates in between aren't recorded (because "must do stays due until it's done" describes one outstanding occurrence, not a backlog). **[BEHAVIOUR] [DATA]**
- ASSUMED: a "skip to next" occurrence stays open until the day the next one is due, and is then recorded as missed with that day as its closing date, however late MILES is opened (because the issue says it closes "when the next one is due"). **[BEHAVIOUR] [DATA]**
- ASSUMED: changing a recurring task's due date or rule restarts the schedule from its due date (because the due date must always be on the schedule, and postponing one occurrence belongs to #72). **[BEHAVIOUR]**
- ASSUMED: "low gears only" behaves like "must do" in this epic and is shown with its level (because this epic stores the setting and #7 applies it). **[BEHAVIOUR]**
- ASSUMED: the gear level is a whole number from 0 to 99 with no meaning attached here (because the owner's scale is private and #7 isn't built). **[DATA]**
- ASSUMED: a repeated completion of the same occurrence is ignored, and the newest completion of a recurring task can be undone (because a double `Enter` or a retried request must not complete two occurrences, and a slip needs a way back). **[BEHAVIOUR]**

### 7.7 Parents, subtasks, blocking, deleting

- ASSUMED: a subtask has its own due date, deadline type, rough length, tags and blocked state, but no list of its own and no repeat rule (because subtasks are the unit tasks that #7 and #70 work with). **[BEHAVIOUR] [DATA]**
- ASSUMED: a parent's own due date, rough length, tags and blocked state are kept but ignored while it has subtasks (because a parent is a category, and clearing them would lose data if the subtasks are removed). **[BEHAVIOUR] [DATA]**
- ASSUMED: a parent can't be completed, reopened or blocked directly; it shows as done when all its subtasks are done (because parents aren't work items). **[BEHAVIOUR]**
- ASSUMED: moving a parent moves its subtasks, and deleting it deletes them after a confirmation with the count. **[BEHAVIOUR]**
- ASSUMED: recurring tasks and checklist items can't have subtasks or be subtasks (because the issue doesn't ask for it, and it would multiply the recurrence rules). **[BEHAVIOUR]**
- ASSUMED: blocking is set and cleared by hand on one task, with a reason of "unavailable" (naming one of the task's tags), "purchase" or "waiting"; there is no switch per tag (because that is the smallest reading of "a task can be blocked"). **[BEHAVIOUR] [DATA]**
- ASSUMED: a place is an ordinary tag (because the issue names places only in the blocking sentence and gives tags no kinds). **[BEHAVIOUR]**
- ASSUMED: completing a blocked task is allowed and clears the block. **[BEHAVIOUR]**
- ASSUMED: tags are stored in lower case, created by typing them on a task, and deleted when no task uses them; there is no tag screen (because nothing more is asked for). **[BEHAVIOUR] [DATA]**
- ASSUMED: deleting a task is permanent after a confirmation; a list can't be deleted while it has open tasks, and deleting it removes its done tasks (because a silent cascade would lose open work, and a list could otherwise never be deleted). **[BEHAVIOUR] [DATA]**

### 7.8 Due view and list views

- ASSUMED: "due" means a due date of today or earlier (because the pass is for what needs action now). **[BEHAVIOUR]**
- ASSUMED: the due view shows top-level inbox tasks and recurring tasks only; an inbox parent appears with the earliest due date of its open subtasks, and triaging it moves the whole parent (because the issue names the inbox and the recurring list, and subtasks go where the parent goes). **[BEHAVIOUR]**
- ASSUMED: "under 15 minutes" is guidance text; nothing times or enforces it (because the issue describes the owner's choice, not a rule). **[BEHAVIOUR]**
- ASSUMED: blocked and "low gears only" items stay in the due view, marked (because this epic doesn't know the gear, and hiding is #7's job). **[BEHAVIOUR]**
- ASSUMED: filters are status, one tag and blocked; sorts are manual, due date, created and title; reordering is offered only in manual order without a tag or blocked filter (because the issue says "filter and sort" without a list). **[BEHAVIOUR]**
- ASSUMED: the view and filters are kept in the address, not stored (because a section loses its state when the owner leaves it and the desktop window keeps no `localStorage`). **[BEHAVIOUR]**
- ASSUMED: quick add is present in every Tasks view and always adds to the inbox (because the issue says everything new lands there). **[BEHAVIOUR]**

### 7.9 Checklists

- ASSUMED: a checklist's "recurring event" is a series defined in MILES: a label, a first date, a repeat rule and a required last date (because the calendar isn't a dependency). **[BEHAVIOUR] [DATA]**
- ASSUMED: an occurrence and its tasks are generated when its date arrives, not all at once (because that keeps hundreds of future tasks out of the database and lets template edits apply to later dates). **[BEHAVIOUR] [DATA]**
- ASSUMED: generated tasks are copies; editing a template changes only later occurrences. **[BEHAVIOUR]**
- ASSUMED: generated tasks appear only in the checklists view, never in the inbox, lists, recurring list or due view, and have no due date (because a course's checklist would flood them). **[BEHAVIOUR]**
- ASSUMED: each generated item is a unit task outside every list, so #7's waterfall doesn't walk it and #7 uses the behind figure instead (because the issue offers "how far behind" as the input for #7).
- ASSUMED: "behind" counts open, required items in occurrences that aren't cancelled and are dated before today, and also gives the number of such occurrences and the oldest date; optional items and today's occurrence don't count (because an occurrence isn't late on its own day). **[BEHAVIOUR]**
- ASSUMED: an occurrence can be cancelled and un-cancelled, and a single item that didn't apply is deleted from its occurrence (because the spreadsheet has blanks for "didn't apply that day"). **[BEHAVIOUR] [DATA]**
- ASSUMED: a template is saved as a whole and can't be deleted while a series uses it; deleting a series deletes its occurrences and tasks after a confirmation. **[BEHAVIOUR]**

### 7.10 Interface

- ASSUMED: the keyboard model uses only focus, arrows, `Enter`, `Space`, `Home`, `End` and `Esc`, with rows as one grid (because the issue says "normal focus, arrow keys and `Enter`" and leaves shortcuts to #72). **[BEHAVIOUR]**
- ASSUMED: each field in the detail panel saves when committed, with no save button (because hard rule 7 asks for few steps). **[BEHAVIOUR]**
- ASSUMED: the template editor uses #116's ordered-list editor, so `Alt+Up` and `Alt+Down` also move a row there (because building a second list editor without them would duplicate a shared part, and the keyboard model still works without the shortcut). **[BEHAVIOUR]**
- ASSUMED: this epic builds only the shared pieces in §3.11 that no open issue delivers (because two versions on `main` would be worse than waiting).
- ASSUMED: views reload after writes, on a change of view and when the window regains focus; there is no timer (because that covers a page left open overnight without polling).
- ASSUMED: the page scrolls as a whole (because an inner scrolling area isn't needed until #49 adds its bar).
- ASSUMED: the look of Tasks and its new controls is a proposal that ships with screenshots and a `docs/TODO.md` entry for the owner to confirm (because `docs/design.md` requires the owner to see a new screen and this run has no owner present). **[BEHAVIOUR]**

### 7.11 Open questions for the owner

On 2026-12-18 the owner was shown the defaults for 1, 3 and 6, changed none of 1 and 3, and confirmed 6. None blocks the work; each has an assumption above. The ones most worth a look before the first real use:

1. Is one late completion of a "must do" task enough, or should each date in between need its own tick? (§3.5)
2. ~~Should a recurring task be able to sit in a named list, in the waterfall? (§3.6)~~ **No, confirmed 2026-12-18.** Recurring tasks appear only in their own due-date view.
3. Is blocking per task enough, or is a switch per device wanted? (§3.6)
4. ~~Is the gear range 0 to 99 wide enough? (§3.2)~~ **Yes, whole numbers 0 to 99, confirmed 2026-12-18.**
5. ~~Should a checklist occurrence count as behind on its own day? (§3.7)~~ **No, confirmed 2026-12-18.** It counts from the next day. Still open: should checklist items ever enter the waterfall?
6. ~~Does the day really start at midnight for due dates? (§3.4)~~ **Yes, confirmed 2026-12-18.** Work rarely runs past midnight, even at the highest gear.
