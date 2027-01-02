# ML-02 Systems framework: Scope

Source: GitHub issue #3 "ML-02: Systems framework" (`Depends on: #24, #30`, both merged). Milestone M1.

> This file is public. Every example value in it is invented. Nothing under `private/` or `.env` was read to write it. Task agents work in worktrees that have neither, and must not go looking for them.

Code facts were read from `origin/main` at `d2b2549` on 2026-12-14. Paths are repo-relative. Points marked **(probed)** were checked by running the locked packages in a throwaway folder with invented data. Points marked **(unmerged)** come from planning notes or open PRs that aren't on `main` and can still change.

Sections 1, 3, 4, 5, 6.7 and 7 were written by the define-done pass on 2026-12-14, with no owner present. Every choice the issue doesn't make is recorded in §7 as `ASSUMED:`. Points marked **(probed, done pass)** were checked the same way as the context pass's probes.

> **Changed by the owner on 2026-12-31: no hand-editing screens.** Systems are designed and changed by talking to an agent (#220, #146, #41). The editors, state panels, and export and import screens of §3.9 that aren't built yet are dropped, and the built pages stay unlinked (#439). Everything about the backend, API, export and import still holds. Where this document and an issue differ, the issue wins.

## 1. Problem and outcome

### 1.1 Problem

The owner's personal systems exist only as documents. MILES has no way to hold a system as data, so nothing can answer "what's next in this rotation?", keep a ledger, or give later epics (#7, #10, #18, #41, #43) something to read and act on. Phase 0 found that almost every system is built from eleven primitives. This epic gives MILES one generic model for them.

### 1.2 What the owner can do afterwards

- Create a system, give it sub-systems, and add primitives of any of the eleven kinds to either.
- View and edit every definition in the UI, with the keyboard alone, and see which field is wrong when a definition is invalid.
- Archive and unarchive a system or a primitive. Nothing is ever deleted.
- Mark one top-level system as the active time system, and change or clear that.
- Use the four stateful primitives: advance a rotation or skip its current item, set the current mode, record a streak day, and add ledger entries and see the balance and rolling total.
- Export a top-level system (with its sub-systems, definitions and state) to a file under `private/systems/exports/`, and import such a file into a database that doesn't hold that system.

### 1.3 What later features get

- One HTTP API and one Python service (`miles.systems`) for definitions and state, usable without HTTP.
- Settled shapes for all eleven primitives (§3.4), each with a `schema_version`.
- Stable identities: integer ids that are never reused inside a database, a `uid` that survives export and import, and string ids for items inside a definition.
- Shared building blocks other epics also need: the MILES error shape, error details in the frontend's `ApiError`, `settings` reachable by routes, the private folder check and atomic file writing outside `miles.extract`, sub-pages in the section registry, and the first form styles.

### 1.4 How anyone can observe that it works

These restate the issue's "Done when" in checkable form. All use invented data.

1. Through the API alone, and through the UI alone, a system named for example "Sample household" is created with one primitive of each of the eleven kinds, then each is edited and the change is still there after a restart.
2. An invalid definition (an unknown field, a duplicate item id, overlapping time blocks, a wrong type) is refused with status 422, a `code`, and a path to the wrong field. The UI shows the message beside that field. Nothing is stored.
3. A rotation of three items advances A, B, C, A. With B unavailable and the cursor on B, "next" is C and advancing leaves the cursor on B. Skipping moves the cursor from B to C.
4. A ledger with a 14-day window and entries 1, 13 and 15 days old returns a rolling total that counts the first two only, a balance that counts all three, and the cap it was given.
5. Exporting a system, importing the file into an empty database and exporting again gives a byte-identical file. Cursor, current mode, streak counts and every ledger entry are the same.
6. Exporting never creates, changes or removes any file outside `private/systems/exports/`, and never replaces a file it didn't write.
7. Two requests carrying the same expected version change the state once. The second gets status 409.

### 1.5 Build order the issue requires

The storage, API and UI foundations come before any primitive. The primitives are then built in this order, and no other: **rotation**, priority waterfall, schedule template, mode, ladder, ledger, constraint, streak, lookup, process, inbox. Rotation must be usable end to end (API, state actions and UI) before the others, because it covers the most systems. Export and import must cover every kind that exists when they're built, and each kind added after that must come with its export coverage.

## 2. Codebase context and integration points

### 2.1 What exists today

`main` has the core platform except the desktop window: settings, SQLite engine and sessions, Alembic migrations, an app factory with one route (`GET /api/health`), serving of the built UI, `miles serve`, and a React shell with one section (Home). `miles.extract` is a separate one-off import package.

None of these exist yet, so this epic may be the first to add them and its choices become the pattern others copy:

- any database table, or any migration that creates one
- any route that writes, takes a body, takes a path parameter, or returns a 404 or 409 of its own
- any use of `private_dir` by the app (only `miles.extract` uses it)
- any form, button, text field, list, dialog or sub-page in the UI
- `docs/architecture.md` (#31). Until then the conventions are README's "Backend conventions" and "Frontend conventions".

There is no code, type or name for a "system" or any primitive in `src/`, `tests/` or `frontend/src/`.

### 2.2 Storage, models and migrations

| Part | Files | What exists and the pattern to follow |
|---|---|---|
| Base model | `src/miles/db/base.py` | Every table subclasses `MilesModel`: integer `id`, `created_at`, `updated_at` (set in Python, `updated_at` through `onupdate`). |
| Datetimes | `src/miles/db/base.py` | `UTCDateTime` for every datetime column. It refuses naive values and returns aware UTC. Tests control the clock by patching `miles.db.base.utc_now`. There is no convention yet for a local date or time of day. |
| Constraint names | `src/miles/db/base.py` | `NAMING_CONVENTION` on the shared metadata. A `CheckConstraint` needs an explicit name. Composite unique and foreign keys need explicit names too (§6.1). |
| Registry | `src/miles/db/models.py` | Import each table's module here, or Alembic doesn't see it. It's empty today and its docstring says so. |
| Engine | `src/miles/db/engine.py` | One engine per app, foreign keys on for every connection. No WAL, no busy timeout. Statement values are not hidden in errors. |
| Sessions | `src/miles/db/session.py` | `iter_session` never commits. Callers commit explicitly; closing rolls back. |
| Migrations | `src/miles/migrations/`, `src/miles/db/migrate.py`, `alembic.ini` | `npm run alembic -- revision --autogenerate -m "..."`, then read the result. One revision exists: the empty baseline `0ce10d6767db`. All pending revisions run in one transaction at every start. Batch mode is on and foreign keys are off during migrations. |
| Migration rules | `README.md`, "Writing a migration" | A migration that moves or deletes rows runs `PRAGMA foreign_key_check` itself. Data goes in as bound values. `--sql` mode isn't supported. Hand-written SQL doesn't set `updated_at`. |

No column of structured data (JSON) exists yet. Behaviour of the locked versions (SQLModel 0.0.50, SQLAlchemy 2.1.10, pydantic 2.14.4) **(probed)**:

- SQLModel classes with `table=True` **don't validate**. A `Literal` field, a length limit and a type are all accepted unchecked when the object is built. Validation needs a separate pydantic model.
- Changing a list or dict **inside** a plain `sa.JSON` column isn't saved, and `updated_at` doesn't move. Assigning a new value is saved.
- `None` in a nullable JSON column is stored as the JSON text `null`, not SQL `NULL`.
- JSON key order is kept on a round trip.
- Autogenerate handles a JSON column and a foreign key from a table to itself. The result upgrades, passes the drift check and downgrades.

### 2.3 API

| Part | Files | What exists and the pattern to follow |
|---|---|---|
| App factory | `src/miles/api/app.py` | `create_app(settings, *, ui_dir=None)`. The lifespan migrates, then sets `app.state.engine`. **`settings` isn't on `app.state`**, so no route can reach `private_dir` today. No middleware or exception handlers. |
| Router registration | `src/miles/api/router.py` | One `APIRouter` per feature, included here and nowhere else. Paths in it don't repeat `/api`. Nothing outside `/api` may be a route, because `src/miles/api/ui.py` owns every other `GET`. |
| Dependencies | `src/miles/api/deps.py` | `SessionDep` and `EngineDep`, read from `request.app.state`. This is the pattern for giving routes a shared object. |
| Route style | `src/miles/api/health.py` | Plain `def` (never `async def`) for database routes. The response is a pydantic model with snake_case fields. |

**Error shapes today.** MILES has no shape of its own, only FastAPI's defaults:

| Case | Status and body |
|---|---|
| `HTTPException` (one use, in `health.py`) | `{"detail": "<one sentence>"}` |
| Invalid request body **(probed)** | 422, `{"detail": [{"type", "loc", "msg", "input"}, …]}`. `detail` is a **list** here. With a tagged union, `loc` includes the tag, e.g. `["body", "rotation", "items", 0]`. |
| Unhandled exception **(probed)** | 500, plain text `Internal Server Error`, not JSON |

A pydantic `ValidationError` raised inside a route, for example while checking an imported file or stored JSON, isn't a request error: it gives the 500, not a 422.

**Import rules enforced by tests.** These decide where new code can live:

- `tests/test_api_imports.py`: `miles.api` may import only `miles.config`, `miles.db` and itself from `miles`. Importing it must build no settings and no app.
- `tests/test_db_imports.py`: `miles.db` may import only `miles.config` and itself. No `create_all` call anywhere in `src/`.
- Both scan imports at any depth, including inside functions.

So today a route can't import a framework package outside `miles.api` and `miles.db`, and a table defined outside `miles.db` can't be registered in `miles.db.models`. Either the code fits these rules, or the tests and the matching README lines change on purpose. #17 faces the same choice (unmerged, `plan/epics/issue-17-miles-chat-core/scope.md` §2.2), and later epics (#7, #18, #41) need the same code without going through HTTP.

### 2.4 Settings, the private folder and file writing

| Part | Files | What exists and the pattern to follow |
|---|---|---|
| Settings | `src/miles/config.py`, `.env.example` | Exactly `db_path`, `private_dir`, `port`, prefix `MILES_`. Only entry points call `load_settings()`; everything else takes a `Settings` or an explicit path. A new setting is a field plus a line in `.env.example`. |
| Private folder | `settings.private_dir` (`MILES_PRIVATE_DIR`, default `private`) | Absolute once built. Never build `find_repo_root() / "private"`, because the test fixture can't redirect that. `db_path` doesn't follow it. |
| Safety check | `check_private_dir` in `src/miles/extract/__main__.py` | Refuses a folder inside the repo that isn't under one named `private`. The path must be resolved first. `Settings` doesn't do this check, and `docs/TODO.md` says any other reader or writer of `private_dir` needs it. It lives where `miles.api` can't import it. |
| Atomic writing | `write_staging` in `src/miles/extract/staging.py` | Writes a temporary file in the same folder, `fsync`, then `os.replace`. Skips the write if the bytes are equal. A failed write keeps the old file and removes the temporary one. It accepts only a `StagingDocument`, so it isn't reusable as it stands. |
| File format precedent | `to_json_bytes` and `StagingModel` in the same file; `docs/extract-package.md` | UTF-8 without BOM, LF, two-space indent, real non-ASCII, one final newline, declared key order. `schema_version: Literal[1]`, unknown fields rejected. There is no reader and no version upgrade path to copy. |

`tests/test_extract_guard.py` stops `miles.extract` from importing `miles.db`. Nothing outside `miles.extract` imports from it today.

`private/systems/` **already holds the owner's hand-written documents.** `plan/MASTER_PLAN.md` names `private/systems/active-system.md`, and #38 names `private/systems/arro-work-system.md`. #17 and #18 read documents from that folder at run time. The issue sends definition exports to the same folder.

### 2.5 Frontend

| Part | Files | What exists and the pattern to follow |
|---|---|---|
| Section registry | `frontend/src/sections/registry.ts`, `frontend/src/App.tsx` | One entry (`id`, `label`, `path`, `component`) adds both the link and the route. Paths match exactly: **a section can't have sub-pages** such as one per system without extending the format. A test pins that a path below a section shows "Page not found". |
| Shell | `frontend/src/shell/Shell.tsx` | Header, then `<main>` with the section. `NavLink` uses `end`, so a sub-page wouldn't mark its section as current. A section unmounts when left, losing unsaved state. No error boundary. |
| API client | `frontend/src/api/client.ts`, `frontend/src/api/health.ts` | Every call goes through `apiFetch<T>(path, init)`, with one file of hand-written types and functions per feature. `init` is passed through, so a write must set its own method, `Content-Type` and JSON body. It **drops the error body** (`ApiError` has only `status`) and **always parses JSON**, so a 204 answer would fail. Types aren't generated or checked against the backend. |
| Loading data | `frontend/src/sections/Home.tsx` | The only example: `useEffect` with an `AbortController`, a tagged-union state, and a `role="status"` region that stays mounted. No data or form library. |
| Design system | `docs/design.md`, `frontend/src/styles.css`, `frontend/src/fonts.ts` | Plain CSS with custom properties, never raw colours. Only `.card`, `.status*`, `h1` and shell styles exist. |
| Dependencies | `frontend/package.json` | React 19, react-router 8 and fonts only. No drag-and-drop, form or schema library. |

Design rules that matter here (`docs/design.md`):

- It specifies outlined buttons, tiles, lists and meters "for later screens", but has **nothing for text fields, selects, forms, field errors, tabs or confirmation dialogs**.
- The outline (`#62676b`) and line (`#3a3d40`) tokens are marked "later": add them to `styles.css` when first needed.
- Page headings are Michroma, item names in lists are Geist, controls are lower-case JetBrains Mono through CSS.
- Orange is for warnings and debt only. Controls are at least 44px high, text at least 15px.
- No shadows, card borders, filled buttons or decorative icons.
- The owner sees a mockup or screenshot before a new screen's look is settled.

`CLAUDE.md` hard rule 7 makes the UI keyboard-first: every action works without the mouse, including reordering. The shared action registry is ML-28 (#49) and isn't built, so there's nowhere to register shortcuts yet.

### 2.6 Tests and test isolation

- `tests/conftest.py` has an autouse fixture that clears `MILES_*`, points the database and private folder into `tmp_path`, and disables `.env`. Use the fixtures `settings`, `engine`, `app`, `client`, `migrations_copy` and the helpers `head_revision`, `table_names`, `write_revision`, `imported_names`.
- A `TestClient` made by hand needs a `with` block, or the app never starts. `engine` alone isn't migrated: call `migrate_to_head(settings)`.
- Test-only tables use a `test_` prefix and `create_all(tables=[...])`. They share `SQLModel.metadata` with the real tables, so checks of the whole metadata run in a subprocess.
- Subprocess tests pass `Settings` explicitly, because the fixture's patches don't reach them.
- Frontend tests (`frontend/src/**/*.test.tsx`) stub `fetch` with `vi.stubGlobal`, and no test may make a real request. Import `describe`, `it` and `expect` from `vitest`. `App` takes a `sections` prop. Stylesheets aren't loaded, so the look isn't tested.

**Tests that pin today's state** and need changing on purpose:

| Test | What it pins |
|---|---|
| `tests/test_db_base.py::test_registry_registers_no_tables` | No tables exist |
| `tests/test_db_migrate.py::test_second_call_changes_nothing` | The only table is `alembic_version` |
| `frontend/src/App.test.tsx`, "registers only Home" | The section list |
| `frontend/src/App.test.tsx`, "shows not-found … for a path below a section" | No sub-pages (only if the format is extended) |
| `tests/test_config.py::test_settings_has_exactly_expected_fields`, `::test_env_example_matches_settings_defaults` | The settings (only if one is added) |
| `tests/test_api_imports.py`, `tests/test_db_imports.py` | The import rules in §2.3 |
| `tests/test_api_health.py`, `tests/test_api_ui.py` | `/docs` and `/redoc` work (only if they're turned off, §6.2) |

`tests/test_migrations_layout.py` must keep passing as it is: one head and one base, every model has a matching revision, and a full downgrade leaves only `alembic_version`, so each revision needs a working `downgrade`.

### 2.7 Local checks, CI and manual verification

- `npm run setup` once, then `npm run check`: ruff check, ruff format check, `tsc --noEmit`, pytest, vitest, frontend build.
- CI (`.github/workflows/ci.yml`, Linux only) runs the same steps directly in two jobs, `backend` and `frontend`. It doesn't run on Windows, where the owner uses MILES, so file replacing and paths need a local Windows run. Keep the npm scripts and CI in step.
- `ruff format --check` also checks Python blocks in Markdown files, including this one.
- `uv.lock` and `frontend/package-lock.json` should stay out of the diff unless a dependency is meant. Everything this epic needs on the backend (FastAPI, SQLModel, pydantic, Alembic) is already declared.
- `/verify` reads "Local verification setup" in `docs/TESTING_AND_EVALUATION.md`. It starts only the Vite dev server (`http://localhost:5173`, proxying `/api` to port 8765). Rows that need data must also start `miles serve` with `MILES_DB_PATH` **and** `MILES_PRIVATE_DIR` in a temporary folder. The command is in that section. There's no way to load sample systems yet.

### 2.8 Later features that use the framework

From the open issues (current GitHub text) and the planning notes. The shapes this epic settles become their contracts.

| Used by | What it needs from here |
|---|---|
| #7 rules engine | Reads every primitive's definition and state. Its issue adds needs that definitions must be able to hold: modes with cumulative and sticky stages and manual flags, ladders with skip counts, restarts and step sizes, configurable ledger accrual and clearing. It also says the waterfall keeps a daily cursor, while #3 describes the waterfall without state. |
| #10 migration | Drafts real systems "in the ML-02 format"; the owner approves each one |
| #18 daily plan | The debt ledger: entries with a reason and timestamp, and the balance |
| #43 evening review | Streaks marked as evening check-ins (which ones is data), current count and high score; a check-in can stay open overnight without a reset. A lookup table for clothes by temperature. |
| #71 personal CRM | A rotation of people |
| #38 ARRO work | A priority waterfall |
| #46 purchases | A ledger balance and constraints |
| #14 automation | Processes as data |
| #41 and #42 system designer | All definitions as model input, validation errors it can feed back for one retry, the create API, and the editors for changes before approval |
| #72, #12 | Stable links from tasks and goals to a system, sub-system or streak |
| #9 MILES v1 | Advancing a rotation and other state changes as single API actions |
| #6 tasks | Owns tasks, ordered task lists, its own task inbox and availability tags. The framework's waterfall and inbox primitives sit next to these. #6 no longer depends on #3 (unmerged plan), and both are in progress now. |
| #68 activity history | Records actions from any feature. Not merged, so nothing to call yet. |

### 2.9 Work in flight

| Item | Overlap with this epic |
|---|---|
| **PR #82** (draft, #27 desktop window): `src/miles/cli.py`, `src/miles/server.py`, `src/miles/desktop.py` (new), `tests/conftest.py`, `tests/test_cli.py`, `tests/test_desktop.py` (new), `tests/test_no_toplevel_webview.py` | Direct file overlap only in `tests/conftest.py`, if fixtures are added there, and `docs/TESTING_AND_EVALUATION.md` and `docs/TODO.md` once its docs are written. Effects: the window **blocks downloads**, so an export can't be a browser download; `localStorage` doesn't survive a restart; requests get 2 seconds to finish on close; it uses and deletes `<private_dir>/webview`; it's 1280×800, at least 800×600. |
| **PR #83** (draft, #60 export guide): `docs/setup/data-export.md` (new), `docs/TESTING_AND_EVALUATION.md`, `docs/TODO.md`, `docs/extract-package.md`, its plan file | Docs only. It takes **section 15** of `docs/TESTING_AND_EVALUATION.md` and edits the contents list there, so a new section here collides. |
| **PR #74** (`planning/session-2`) | Planning docs, including `plan/MASTER_PLAN.md`. This epic doesn't need to edit them. |
| **#17 and #6** (labelled `status:progress`) and **#5, #68** (can launch any time) | Each adds tables, a revision, routes and a section. See §6.5. |
| **#31** | Will write `docs/architecture.md` from the README conventions. |

### 2.10 Documentation this feature touches

- `README.md`, "Backend conventions" and "Frontend conventions": first tables, first writes, import rules, error shape, sub-pages.
- `docs/design.md`: forms, fields, errors, confirmation.
- `docs/TESTING_AND_EVALUATION.md`: a new manual section, and "Local verification setup" if sample data is added.
- `docs/TODO.md`: close the entries that wait for "the first table" or name #3 (§6).
- A permanent description of the primitives and the export format. `docs/extract-package.md` is the precedent for a package with a file format.

## 3. Technical concept

### 3.1 Components and where the code lives

```text
miles.config  <-  miles.privatefiles  <-  miles.systems  <-  miles.api.systems  <-  frontend
                  miles.db (tables)   <-/
```

| Component | Location | Holds |
|---|---|---|
| Tables | `src/miles/db/systems.py`, imported in `src/miles/db/models.py` | Four storage tables (§3.2). No validation and no logic. |
| Private file helpers | `src/miles/privatefiles.py` (new) | `check_private_dir` and a byte-level atomic write, moved out of `miles.extract` so the app can use them. Imports only `miles.config`. |
| Framework service | `src/miles/systems/` (new package) | Pydantic schemas for the eleven kinds, the only code that reads or writes the tables, pure state-transition functions, export and import. No FastAPI import. |
| Routes | `src/miles/api/systems.py`, registered in `src/miles/api/router.py` | Thin: parse, call the service, commit, shape the answer. |
| Error handling | `src/miles/api/errors.py` (new), installed by `create_app` | The MILES error shape (§3.6). |
| API client | `frontend/src/api/systems.ts`, `frontend/src/api/client.ts` | Hand-written types and one function per route. |
| UI | `frontend/src/sections/systems/`, shared form parts in `frontend/src/forms/` | List, system page, one editor per kind (§3.9). |

**Import rules (resolves §2.3).** The tables stay inside `miles.db`, so `tests/test_db_imports.py` doesn't change. `tests/test_api_imports.py` changes on purpose in one way: its allow-list gains `miles.systems`. A new guard test pins the new layer: `miles.systems` may import only `miles.config`, `miles.db`, `miles.privatefiles` and itself from `miles`, and never `fastapi`. A second new guard: no module in `miles.api` imports `miles.db.systems`, so every read and write goes through the service and its validation. The README's "API" bullet is updated to say that a feature's logic lives in its own package between `miles.db` and `miles.api`. Later epics (#7, #18, #41) import `miles.systems` directly.

Rejected: putting the service inside `miles.api` (later epics would import the HTTP layer to reach it), and defining tables in `miles.systems` (`miles.db.models` would have to import a higher layer).

**Moving the helpers.** `check_private_dir(private_dir, repo_root)` and the write logic of `write_staging` move to `miles.privatefiles` as `check_private_dir` and `write_bytes_atomic(path, data) -> "written" | "unchanged"`. `miles.extract` keeps its current names as thin callers or re-exports, so its tests and behaviour don't change.

**Settings for routes.** `create_app` sets `app.state.settings = settings` when the app is built, and `src/miles/api/deps.py` gains `SettingsDep`, following `EngineDep`.

**Check `main` first.** The error shape, `ApiError` details, `SettingsDep`, the helper move, sub-pages and form styles may already have been added by #17 or #6. If one exists on `main`, use it and adapt this design to it; don't add a second.

### 3.2 Storage

Four tables, all subclassing `MilesModel`, all with `__table_args__ = {"sqlite_autoincrement": True}`.

| Table | Columns besides `id`, `created_at`, `updated_at` |
|---|---|
| `system` | `uid` (text, unique, `uq_system_uid`), `parent_id` (nullable, foreign key to `system.id`), `name` (text), `description` (text, default empty), `archived_at` (`UTCDateTime`, nullable), `version` (integer, starts at 1) |
| `system_primitive` | `uid` (text, unique), `system_id` (foreign key, indexed), `kind` (text), `schema_version` (integer), `name` (text), `notes` (text, default empty), `definition` (JSON, not null), `state` (JSON, not null, `{}` for kinds without state), `definition_version` (integer, starts at 1), `state_version` (integer, starts at 1), `archived_at` (nullable) |
| `ledger_entry` | `uid` (text, unique), `primitive_id` (foreign key, indexed), `amount` (integer, not zero), `reason` (text), `rule_id` (text, nullable), `occurred_at` (`UTCDateTime`) |
| `active_system` | `system_id` (nullable, foreign key to `system.id`). At most one row, with `id` 1, kept by a named check constraint (`single_row`). No row means no active system. The row is created on first use, not by the migration. |

Decisions:

- **One generic primitive table, one revision for the whole epic.** All eleven kinds are rows of `system_primitive`, told apart by `kind`. Adding a kind adds a schema in Python and no table, so the storage work creates this epic's only Alembic revision. That keeps the two-heads collision of §6.5 to one moment. The revision's `down_revision` is whatever `main`'s head is when it's written; if another epic's revision merges first, this one is re-pointed before merge, and `test_single_head_and_base` proves it. If later work in this epic finds it needs a column, it adds a new revision; a merged one is never edited. Rejected: a table per kind (eleven tables, up to eleven revisions, and a schema change for every shape change).
- **No deletes, and ids are never reused (resolves §6.1 item 2).** No route or service function deletes a row from these tables. Systems and primitives are archived, ledger entries are append-only, and import only inserts. `AUTOINCREMENT` backs this up in the database. **(probed, done pass)** SQLModel renders it, and autogenerate writes `sqlite_autoincrement=True` into `create_table`. A test checks that the upgraded database's table definitions contain `AUTOINCREMENT`. Outside the database, things are identified by `uid` (32 lower-case hex characters from a random UUID, made by the server at creation), never by integer id.
- **No composite constraints**, so the name clash in §6.1 item 3 can't occur. Every unique and foreign key is on one column and takes its name from the convention.
- **JSON is replaced, never changed in place (resolves §6.1 item 6).** The service builds a new validated model and assigns `model_dump(mode="json")` to the column. JSON columns are not nullable. Tests read back through a new session, never the one that wrote.
- **Versions make writes compare-and-set (resolves §6.1 item 8).** Every change is one conditional `UPDATE … WHERE id = :id AND <version> = :expected` that also adds 1 to the version, done with SQLAlchemy's `update()` so `updated_at` moves. Zero rows changed means a stale write. **(probed, done pass)** The row count is reliable here. The check is in the database, not a read followed by a compare in Python.
  - `system.version` guards the name, description, parent and archive flag.
  - `system_primitive.definition_version` guards name, notes, definition and archive flag.
  - `system_primitive.state_version` guards the state and the ledger's entries. A definition edit that has to adjust the state (§3.5) checks and raises both. So a state change doesn't invalidate an open edit form, and an edit can't undo a newer state change.
- **The engine hides statement values (resolves §6.2 item 9).** `create_db_engine` gains `hide_parameters=True`, as the migration engine already has.
- **A stored `schema_version` per row.** It repeats `definition.schema_version`. Reading a row whose version or shape the code doesn't know raises a service error (answered as 500 with code `stored_data_invalid` and no values). Only version 1 exists. No upgrade code is built now. The rule for later: a shape change that old rows don't satisfy gets a new version number and either a data migration or an upgrade step on read, decided by the epic that needs it.
- The first revision is read closely and pasted in the PR description, as `docs/TODO.md` asks. A test checks that `src/miles/migrations/env.py` loads `miles.db.models`. A test checks that a request's session doesn't commit by itself, after a normal answer and after an error.

### 3.3 System model

- A **system** has a name (1 to 120 characters after trimming) and a description (up to 2000). Names needn't be unique, because nothing derives a path or key from a name.
- A **sub-system** is a system with a `parent_id`. Only one level: a sub-system can't have sub-systems. The parent of an existing system can't be changed.
- A **primitive** belongs to one system or sub-system, and has a name (1 to 120), notes (up to 2000), a kind that never changes, a definition, and a state.
- **Archiving** sets `archived_at`. An archived system hides its sub-systems and primitives with it. While a system or primitive is archived (itself or through its parent), every write to it is refused except unarchive. The active system can't be archived.
- **Active time system.** The pointer holds one top-level, non-archived system, or nothing. Setting it replaces the previous one. There is no inheritance and no link between systems other than parent and child.
- Order everywhere is creation order (`id` ascending). Systems and primitives can't be reordered. Items inside a definition can.

### 3.4 The eleven primitive schemas

Shared rules for every definition:

- The top level has `kind` (the tag) and `schema_version` (must be `1`). Unknown fields are rejected at every level. Types are strict: `"3"` isn't a number and `1` isn't a boolean.
- **Item id:** a string matching `^[a-z0-9][a-z0-9_-]{0,39}$`, unique across the whole definition. The client supplies it (the UI generates one). It's the item's identity: state refers to item ids, never to positions.
- **Label:** 1 to 200 characters after trimming. **Text:** 1 to 2000. **Clock:** `HH:MM`, 24-hour, `00:00` to `23:59`, local wall-clock time, stored as a string and never evaluated here.
- A list holds at most 200 entries. Lists may be empty unless a minimum is given.
- Conditions and triggers are stored as text. Nothing in this epic evaluates them (§6.4 item 19).
- Every rule below is checked by the pydantic model, including the rules across fields, so every failure arrives as a 422 in the same shape.

Kind names, in build order: `rotation`, `waterfall`, `schedule_template`, `mode`, `ladder`, `ledger`, `constraint`, `streak`, `lookup`, `process`, `inbox`.

**1. `rotation`** (stateful)

```json
{
  "kind": "rotation",
  "schema_version": 1,
  "items": [
    { "id": "item-a", "label": "Item A", "available": true },
    { "id": "item-b", "label": "Item B", "available": false }
  ]
}
```

State: `{ "cursor_item_id": "item-a" }`, or `null` when there are no items. The cursor is the item whose turn it is. A new rotation's cursor is its first item. Availability is a flag on the item, changed by editing the definition (resolves §6.4 item 20 for rotations).

**2. `waterfall`** (no state here)

```json
{
  "kind": "waterfall",
  "schema_version": 1,
  "items": [
    {
      "id": "list-1",
      "label": "First list",
      "items": [
        { "id": "list-1-a", "label": "Sub-list", "items": [{ "id": "leaf-1", "label": "Leaf", "items": [] }] }
      ]
    }
  ]
}
```

Every item has `id`, `label` and `items`. Sub-lists nest two levels below the top list; an item at the second level must have empty `items`. Order is priority, top first.

**3. `schedule_template`** (no state)

```json
{
  "kind": "schedule_template",
  "schema_version": 1,
  "blocks": [
    { "id": "morning", "name": "Morning block", "start": "08:00", "end": "10:30" },
    { "id": "midday", "name": "Midday block", "start": "12:00", "end": "13:00" }
  ],
  "importance_order": ["midday", "morning"]
}
```

`start` is before `end`; `end` may also be `24:00`. Blocks don't overlap (one may start when another ends) and don't cross midnight. `importance_order` lists every block id exactly once, most important first. The service stores `blocks` sorted by `start`.

**4. `mode`** (stateful)

```json
{
  "kind": "mode",
  "schema_version": 1,
  "states": [
    { "id": "normal", "name": "Normal", "entry_triggers": ["Nothing else applies"], "rules": ["Sample rule one"] },
    { "id": "busy", "name": "Busy", "entry_triggers": ["A sample deadline is close"], "rules": ["Sample rule two"] }
  ]
}
```

At least one state. `entry_triggers` and `rules` are lists of Text. State: `{ "current_state_id": "normal", "entered_at": "2026-01-05T09:00:00Z" }`. A new mode starts in its first state.

**5. `ladder`** (no state here)

```json
{
  "kind": "ladder",
  "schema_version": 1,
  "climb_condition": "The sample event happens again",
  "reset_condition": "A sample week passes without it",
  "steps": [
    { "id": "step-1", "label": "First step", "counters": [{ "id": "skips", "label": "skip", "count": 3 }] },
    { "id": "step-2", "label": "Second step", "counters": [] }
  ]
}
```

At least one step. The two conditions are Text. `count` is an integer from 1 to 999. Order is the climbing order, lowest first.

**6. `ledger`** (stateful)

```json
{
  "kind": "ledger",
  "schema_version": 1,
  "unit": "minutes",
  "accrual_rules": [{ "id": "late", "label": "Sample late start", "amount": 15 }],
  "clearing_rules": [{ "id": "extra", "label": "Sample extra session", "amount": null }],
  "window_days": 14,
  "cap": 600
}
```

`unit` is a label of 1 to 40 characters. All quantities are **integers in that unit** (resolves §6.4 item 23): no decimals and no floats anywhere. A rule's `amount` is its usual size, from 1 to 1,000,000,000, or `null`. `window_days` is 1 to 3660 or `null` (no rolling total). `cap` is 1 to 1,000,000,000,000 or `null`. The cap is stored and returned; nothing refuses or warns when it's passed. The stored state is `{}`: the ledger's state is its entries.

An **entry** has `amount` (a non-zero integer of at most 1,000,000,000 either way; positive accrues, negative clears), `reason` (1 to 500 characters), `rule_id` (optional; must name a rule of this ledger when the entry is added) and `occurred_at` (UTC; the server's time if left out; never later than the server's time). Entries are never changed or removed; a mistake is corrected by an opposite entry.

**7. `constraint`** (no state)

```json
{
  "kind": "constraint",
  "schema_version": 1,
  "effect": "prohibit",
  "subject": "Sample activity",
  "scope": { "type": "time", "days": ["mon", "tue", "wed", "thu", "fri"], "start": "16:00", "end": "24:00" }
}
```

`effect` is `prohibit` or `permit`. `subject` is a Label. `scope` is one of:

- `{ "type": "always" }`
- `{ "type": "time", "days": [...], "start": Clock, "end": Clock or "24:00" }`. `days` is a non-empty list of distinct values from `mon` to `sun`, stored in week order. `start` and `end` differ. An `end` earlier than `start` means the window runs past midnight.
- `{ "type": "condition", "condition": Text }`

**8. `streak`** (stateful)

```json
{ "kind": "streak", "schema_version": 1, "pass_condition": "The sample habit was done today" }
```

State: `{ "current_count": 0, "high_score": 0, "last_recorded_day": null, "last_result": null }`. `last_recorded_day` is an ISO date, `last_result` is `pass` or `fail`.

**9. `lookup`** (no state)

```json
{
  "kind": "lookup",
  "schema_version": 1,
  "input_label": "Sample reading",
  "output_label": "Sample choice",
  "bands": [
    { "id": "low", "min": null, "max": 10, "output": "Choice one" },
    { "id": "mid", "min": 10, "max": 20, "output": "Choice two" },
    { "id": "high", "min": 20, "max": null, "output": "Choice three" }
  ]
}
```

At least one band. `min` is inclusive and `max` exclusive; both are integers or `null` for no bound. Where both are set, `min` is below `max`. Bands don't overlap, and gaps are allowed. `output` is a Label. The service stores bands in ascending order.

**10. `process`** (no state)

```json
{
  "kind": "process",
  "schema_version": 1,
  "steps": [
    {
      "id": "check",
      "text": "Check the sample list",
      "decisions": [
        { "id": "empty", "condition": "The list is empty", "then": { "action": "stop" } },
        { "id": "long", "condition": "The list is long", "then": { "action": "go_to", "step_id": "split" } }
      ]
    },
    { "id": "split", "text": "Split the list in two", "decisions": [] }
  ]
}
```

At least one step. With no matching decision, the procedure goes on to the next step. A `go_to` names an existing step, which may be an earlier one.

**11. `inbox`** (no state here)

```json
{
  "kind": "inbox",
  "schema_version": 1,
  "captured": [{ "id": "c1", "text": "A sample thought" }],
  "lists": [{ "id": "soon", "name": "Soon", "items": [{ "id": "c0", "text": "A sorted sample item" }] }]
}
```

`captured` is what hasn't been triaged; `lists` are the ordered lists. Capturing adds to `captured` and triage moves an item into a list. Both are ordinary definition edits: there are no separate capture or triage routes.

### 3.5 State and state actions

The issue names four kinds with state: rotation cursors, ledger balances, streak counts and current mode. Each transition is a pure function in `miles.systems` (old definition, old state and the request in; new state out), so the same inputs always give the same result (hard rule 2). No AI is involved anywhere.

**Rotation.** Let *next* be the first available item found by starting at the cursor and walking forward, wrapping once. It's `null` if there are no items or none is available.

| Action | Effect |
|---|---|
| `advance` | Means "the *next* item was done". If *next* is the cursor item, the cursor moves to the item after it, wrapping from last to first. If *next* is a later item, because the cursor item is unavailable, **the cursor doesn't move**: the unavailable item keeps its turn. The answer says which item was done, whether the cursor moved and whether it wrapped. |
| `skip` | Skipping by choice. The cursor item loses its turn: the cursor moves to the item after it, wrapping, whether or not it's available. |

Edge cases: no items gives 409 `rotation_empty` for both actions. No available item gives 409 `no_available_item` for `advance`, and `skip` still works. With one item, both actions leave the cursor on it and report a wrap. The cursor may rest on an unavailable item.

**Mode.** `set` takes a `state_id` of the definition, and stores it with `entered_at` as the server's time. Setting the state it's already in changes nothing except the version. Triggers aren't evaluated; the owner or a later epic chooses the state.

**Streak.** `record` takes `day` (ISO date) and `result` (`pass` or `fail`). The **client supplies the day**, so the server needs no time zone (resolves §6.4 item 22 for streaks), and a check-in for yesterday can be made after midnight. `day` must be later than `last_recorded_day`, or the answer is 409 `day_already_recorded`. A pass adds 1 to `current_count`; a fail sets it to 0. `high_score` becomes the larger of itself and `current_count`. Days with no record aren't interpreted: whether a missed day breaks a streak is for #7.

**Ledger.** Adding an entry is the only action. Read values, computed by the database on every read and never stored:

- `balance`: the sum of all entries' amounts.
- `rolling_total`: the sum of the amounts of entries with `now - window_days × 24 hours < occurred_at <= now`, or `null` without a window. It's measured in elapsed time, so it needs no time zone. An entry exactly `window_days` old is outside.
- `entry_count`.

**Editing a definition that has state (resolves §6.4 item 21).** Done in the same conditional update as the edit:

| Kind | Rule |
|---|---|
| Rotation | If the cursor item still exists, the cursor stays on it, wherever it moved. If it was removed, the cursor goes to the first item that followed it in the old order and still exists, wrapping. If no items remain, it's `null`. If items are added to an empty rotation, it's the first item. |
| Mode | An edit that removes the current state is refused with 409 `current_state_removed`. The owner sets another state first. |
| Ledger | An edit that changes `unit` while entries exist is refused with 409 `ledger_has_entries`. Removing a rule leaves old entries' `rule_id` as it was. |
| Streak | Nothing to adjust. |

### 3.6 API contract

All paths are under `/api`. All bodies and answers are JSON with snake_case fields. No route answers 204. Datetimes are ISO 8601 UTC.

**Objects**

```text
System     { id, uid, parent_id, name, description, archived_at, version,
             is_active, created_at, updated_at }
Primitive  { id, uid, system_id, kind, name, notes, definition, state, derived,
             definition_version, state_version, archived_at, created_at, updated_at }
LedgerEntry { id, uid, amount, reason, rule_id, occurred_at, created_at }
```

`derived` holds computed values: `{ "next_item_id": … }` for a rotation, `{ "balance", "rolling_total", "entry_count" }` for a ledger, `{}` otherwise.

**Routes**

| Method and path | Body | Answer |
|---|---|---|
| `GET /systems?include_archived=false` | | `{ systems: [System] }`, every level, flat |
| `POST /systems` | `{ name, description?, parent_id? }` | 201, `System` |
| `GET /systems/{id}?include_archived=false` | | `{ system: System, sub_systems: [System], primitives: [Primitive] }` |
| `PUT /systems/{id}` | `{ expected_version, name, description }` | `System` |
| `POST /systems/{id}/archive`, `…/unarchive` | `{ expected_version }` | `System` |
| `GET /active-system` | | `{ system_id: int or null }` |
| `PUT /active-system` | `{ system_id: int or null }` | the same |
| `POST /systems/{id}/primitives` | `{ name, notes?, definition }` | 201, `Primitive` |
| `GET /primitives/{id}` | | `Primitive` |
| `PUT /primitives/{id}` | `{ expected_definition_version, name, notes, definition }` | `Primitive` |
| `POST /primitives/{id}/archive`, `…/unarchive` | `{ expected_definition_version }` | `Primitive` |
| `POST /primitives/{id}/rotation/advance` | `{ expected_state_version }` | `{ primitive, result: { done_item_id, cursor_moved, wrapped } }` |
| `POST /primitives/{id}/rotation/skip` | `{ expected_state_version }` | `{ primitive, result: { skipped_item_id, wrapped } }` |
| `POST /primitives/{id}/mode/set` | `{ expected_state_version, state_id }` | `{ primitive }` |
| `POST /primitives/{id}/streak/record` | `{ expected_state_version, day, result }` | `{ primitive }` |
| `POST /primitives/{id}/ledger/entries` | `{ expected_state_version, amount, reason, rule_id?, occurred_at? }` | 201, `{ primitive, entry }` |
| `GET /primitives/{id}/ledger/entries?limit=50&before_id=` | | `{ entries: [LedgerEntry] }`, newest first, `limit` 1 to 200 |
| `POST /systems/{id}/export` | `{}` | `{ file_name, result: "written" or "unchanged" }` |
| `GET /system-exports` | | `{ files: [{ file_name, readable, system_uid, name, already_present }] }` |
| `POST /system-exports/import` | `{ file_name }` | 201, `{ system: System, warnings: [code] }` |

Every expected version is required. The UI and any later caller read first, then write.

**Error shape (resolves §6.6 item 28).** Every error from these routes, and every request-validation error in the app, has this body:

```json
{
  "detail": "The definition isn't valid.",
  "code": "validation_failed",
  "errors": [{ "loc": ["definition", "items", 1, "id"], "msg": "This id is used twice.", "type": "duplicate_id" }]
}
```

- `detail` is always one sentence as a string, so `health.py`'s existing answer already fits. `code` is a stable snake_case word. `errors` is present only with status 422.
- `loc` is a path into the request's JSON. The leading `body` and the union's tag segment (§2.3) are removed, so the UI can match it to a field.
- Errors never contain the input. `input`, `ctx` and `url` are dropped, and messages written for this epic are fixed texts that never quote a value (resolves §6.2 item 10). Nothing logs a request body.
- `create_app` installs two handlers: one for FastAPI's `RequestValidationError`, one for the service's own error type. A pydantic error raised inside the service (a file or a stored row) is caught by the service and turned into its own error, never left to become a bare 500.

| Status | Codes |
|---|---|
| 404 | `not_found` |
| 409 | `stale_write`, `archived`, `wrong_kind`, `system_is_active`, `not_top_level`, `rotation_empty`, `no_available_item`, `day_already_recorded`, `current_state_removed`, `ledger_has_entries`, `private_dir_unsafe`, `export_write_failed`, `export_target_foreign`, `system_exists` |
| 422 | `validation_failed`, `import_invalid` |
| 500 | `stored_data_invalid` |

**API documentation pages (resolves §6.2 item 11).** `create_app` turns `/docs` and `/redoc` off. `/openapi.json` stays, because it loads nothing from outside. The tests that require the two pages are changed to require that they're gone.

### 3.7 Export and import

**Where and what (resolves §6.3 items 15 and 16, §6.2 items 12 and 13).**

- Files go only to `<private_dir>/systems/exports/`, a folder this feature owns. The owner's documents sit one level up and are never listed, read, written or removed. That subfolder is still "under `private/systems/`", as the issue asks.
- One file per top-level system, named `<uid>.miles-system.json`. The name comes from the `uid` alone, so no system name ever becomes part of a path.
- Before any read or write, the service resolves `private_dir`, runs `check_private_dir` against the repo root, and checks that the resolved exports folder is inside the resolved private folder. Failure gives 409 `private_dir_unsafe`, with no path in the message.
- Before replacing an existing file, the service reads it and requires the export marker and the same system `uid`. Otherwise it refuses with 409 `export_target_foreign` and writes nothing.
- Writing uses `write_bytes_atomic`: same bytes means no write, a failed write keeps the old file. An `OSError`, such as Windows refusing to replace a file that's open elsewhere (§6.6 item 32), gives 409 `export_write_failed` with advice to close the file.
- Import accepts only a `file_name` that matches `^[0-9a-f]{32}\.miles-system\.json$` and exists in that folder. It takes no path. Listing ignores every other file.
- The desktop window blocks downloads (§2.9), so export is a file written by the backend, never a browser download.

**File format.** Bytes follow the staging precedent: UTF-8 without BOM, LF, two-space indent, non-ASCII as itself, one final newline, keys in declared order.

```json
{
  "format": "miles-system-export",
  "export_version": 1,
  "active": false,
  "system": {
    "uid": "0123456789abcdef0123456789abcdef",
    "name": "Sample household",
    "description": "",
    "archived_at": null,
    "primitives": [
      {
        "uid": "fedcba9876543210fedcba9876543210",
        "name": "Sample ledger",
        "notes": "",
        "archived_at": null,
        "definition": { "kind": "ledger", "schema_version": 1, "unit": "minutes", "accrual_rules": [], "clearing_rules": [], "window_days": 14, "cap": null },
        "state": {},
        "ledger_entries": [
          { "uid": "00112233445566778899aabbccddeeff", "amount": 15, "reason": "Sample reason", "rule_id": null, "occurred_at": "2026-01-05T09:00:00Z" }
        ]
      }
    ],
    "sub_systems": []
  }
}
```

- A sub-system has the same shape as `system`, with an empty `sub_systems`. `ledger_entries` is always present and is empty for other kinds.
- Systems, primitives and entries are in `id` order. Import inserts in file order, so the order survives.
- Included: `uid`s, names, texts, archive times, definitions, state, entries, and whether the system is the active one. **Not included:** integer ids, the three version counters, `created_at` and `updated_at`. There's no export time in the file. So exporting an unchanged system gives the same bytes, and "round-trip safe" has an exact test: export, import into an empty database, export again, compare bytes.
- Unknown fields, a wrong `format`, or an `export_version` other than 1 are refused.

**Import.** The whole file is validated first, with the same schemas as the API. Then everything is inserted in one transaction, or nothing is.

- If a system, primitive or entry with any `uid` in the file already exists, including an archived one, the import is refused with 409 `system_exists`. Import never changes or replaces existing rows.
- New rows get new integer ids and versions of 1. State is stored as the file gives it, after the same validation as any state (a cursor must name an item, a current state must exist).
- If the file says `active: true`, the pointer is set only when no system is active and the imported system isn't archived. Otherwise the pointer is left alone and the answer carries the warning `active_not_applied`.
- A validation failure gives 422 `import_invalid`, with `loc` as a path into the file and no values.

### 3.8 Shared examples file (resolves §6.6 item 31)

One committed JSON file of invented data, `frontend/src/api/systems.examples.json`, holds a valid definition and state for each of the eleven kinds, one example of each API object, and one complete export document that uses every kind. A backend test loads it, validates each part with the real schemas and checks that dumping gives the same JSON. The frontend tests use the same file for their stubbed answers and check it against the hand-written types. A shape change on either side then fails a test on the other. The export document in it is also the sample data for manual checks: copy it into a temporary private folder under its `uid` name and import it through the UI.

### 3.9 UI

A new section, **Systems**, at `/systems`.

**Sub-pages (resolves the registry limit in §2.5).** `Section` gains an optional `routes` list of `{ path, component }` for pages below the section's own path. `App` registers them, and the section's link stays current on them (no `end` for a section that has `routes`). Sections without `routes` behave as today, so the "not found below a section" test keeps its meaning for Home.

| Page | Path | What it does |
|---|---|---|
| List | `/systems` | Top-level systems with their sub-systems indented, the active one marked. New system. Show archived. The export files that can be imported, each with an import action. |
| System | `/systems/:systemId` | Edit name and description. Set or clear active (top level only). Archive or unarchive. Export (top level only). Add a sub-system. The primitives, each with its kind and a one-line summary, and for stateful kinds the current value and its actions in place (a rotation shows "next" with advance and skip). Add a primitive by choosing a kind. |
| New primitive | `/systems/:systemId/primitives/new/:kind` | The editor for that kind, empty. |
| Primitive | `/systems/:systemId/primitives/:primitiveId` | The editor for its kind, a state panel for the four stateful kinds (a ledger shows balance, rolling total, cap, the newest entries and an add-entry form), archive or unarchive. |

**Editors.** One per kind, each a form over that kind's definition. They share parts in `frontend/src/forms/`: text field, text area, number field, select and checkbox (native controls, styled), a field error line, a form error line, and an ordered-list editor with add, remove, move up and move down. The waterfall editor nests the list editor to the allowed depth. Saving sends the whole definition; the server is the only validator. A 422 puts each message beside the field its `loc` names, moves focus to the first one, and lists any that match no field at the top. A new item gets a generated id; ids aren't shown or edited.

**Keyboard-first (hard rule 7; resolves §6.6 item 30).** Every action is a focusable native control, reachable by Tab and worked by Enter or Space. Reordering is by the move-up and move-down buttons, and by Alt+Up and Alt+Down while focus is inside a row. Focus follows the moved row. After a removal, focus goes to the next row, or to the add button. After an add, focus goes to the new row's first field. Opening a page moves focus to its heading. No shortcut is global, and nothing is registered anywhere, because the action registry (#49) doesn't exist. No drag and drop, and no new dependency.

**Confirmation.** Archive is the only action that asks. The button is replaced in place by "confirm archive" and "cancel", with focus on cancel. No dialog component is built.

**Stale writes.** A 409 `stale_write` on a state action refetches and shows the current value with a short status message; the action isn't repeated automatically. On a definition save, the draft is kept, a message says the item changed elsewhere, and the owner chooses "save again" (which refetches the version first when only the state moved) or "load latest".

**Unsaved edits and crashes (resolves §6.6 item 29).** Each editor's draft lives in an in-memory store keyed by primitive (or by system and kind for a new one), so leaving the page or the section and coming back restores it. An editor with a draft shows "unsaved changes", and closing or reloading the window asks first. The Systems section wraps its pages in an error boundary that shows a plain message and a reload link, so a wrong answer shape can't blank the whole app.

**Client.** `ApiError` gains `code`, `detail` and `errors`, filled when the error body is JSON in the MILES shape and left empty otherwise. `apiFetch` gets no other change. `frontend/src/api/systems.ts` has a discriminated union on `kind` for definitions.

**Look (resolves §6.6 item 27 as far as an unattended run can).** The pages follow `docs/design.md`: cards on the page colour, Michroma page headings, Geist for names and text, lower-case JetBrains Mono for controls, outlined buttons as specified there, orange only for errors and warnings, controls at least 44px high, text at least 15px. The outline and line tokens are added to `styles.css`. The form parts that `docs/design.md` doesn't cover are added to it as a new part, marked as a first draft the owner hasn't seen: fields use the page colour inside a card, with a 1px outline-colour border and 12px radius, labels are muted Geist above the field, the focus outline is the highlight colour, and an error line is orange text below the field with the field's border in orange. Each PR that adds a screen includes screenshots for the owner.

**Naming (§6.3 item 17).** The UI calls the pointer "active time system". Its help text says it's separate from the document MILES v0 answers from. Nothing reads or writes `active-system.md`.

### 3.10 Tests and documentation

- Backend tests use synthetic systems only, built in the test or loaded from the examples file. They cover: each schema's valid and invalid cases, each transition function as a pure function, each route including 404, 409 and 422, stale writes with two sessions, the migration (upgrade, drift check, downgrade, `AUTOINCREMENT`), export and import against `tmp_path` including a foreign file in the target name, an unsafe private folder, and files beside the exports folder being left untouched.
- Tests that control time patch `miles.db.base.utc_now`; the service takes its "now" from there and nowhere else.
- Frontend tests stub `fetch` with answers from the examples file. They cover each editor's save and error display, keyboard reordering with focus, the stale-write paths, draft restore and the error boundary.
- The pinned tests in §2.6 are changed on purpose: the two "no tables" tests, "registers only Home", the API import allow-list, and the two tests about `/docs` and `/redoc`. No setting is added, so the settings tests stay.
- Documentation: a new permanent `docs/systems-framework.md` (the model, the eleven schemas, state actions, the API, the export format and folder); `README.md` conventions (the feature-package layer, first tables, compare-and-set writes, the error shape, sub-pages, the examples file); `docs/design.md` (form parts); a manual section in `docs/TESTING_AND_EVALUATION.md`, numbered after whatever is on `main` then (§2.9), with the sample import in "Local verification setup"; `docs/TODO.md` entries closed or added (§7).

## 4. Non-functional requirements

1. **Deterministic.** Every state change is a pure function of stored data and the request. No AI call anywhere in this epic, and no cost.
2. **Private.** No real system, rule or name in code, tests, fixtures, docs, screenshots or placeholder text. Server logs, error bodies and exception messages never contain a definition's text, a ledger reason or a file's content. Files are written only under the checked private folder.
3. **Safe for the owner's documents.** The only files this feature creates, replaces or reads are `*.miles-system.json` in `private/systems/exports/`.
4. **No lost or doubled writes.** Every change is compare-and-set on a version. A stale request changes nothing and gets 409.
5. **Nothing is deleted** by any route, and integer ids are never reused.
6. **Keyboard-first and fast (hard rule 7).** Every action works without the mouse. Creating a system takes a name and Enter. Advancing a rotation is one key press from the system page, and adding a ledger entry needs only an amount and a reason. Known data is never re-entered: an edit form opens filled in, drafts survive navigation, and `occurred_at` and the streak day default to now and today.
7. **Accessible.** Every field has a visible label tied to it. Errors are tied to their field and announced. Status messages use a `role="status"` region that stays mounted. Contrast is at least 4.5:1 for text and 3:1 for focus outlines.
8. **Looks right (hard rule 8).** `docs/design.md` is followed, and screenshots go to the owner with each new screen.
9. **Small-scale performance is enough.** One user, hundreds of primitives, thousands of ledger entries. Sums run in SQL, and the entries list is the only paged answer. No caching.
10. **Runs on Windows and Linux.** File writing is tried by hand on Windows, since CI is Linux only, including an export while the target file is open in an editor.
11. **Stack unchanged.** No new backend or frontend dependency, no new setting, and `uv.lock` and `package-lock.json` stay out of the diff.
12. **Core logic is separate from HTTP and the window**, so the iPhone app (ML-14), the always-on box (ML-15) and later epics can reuse it.
13. `npm run check` and CI pass, and the import guards hold.

## 5. Out of scope

- Evaluating or enforcing anything (#7): mode triggers, constraint scopes and conditions, ladder climbing and resetting, ladder and waterfall state (current step, skip counts, the daily cursor), cap enforcement, automatic accrual or clearing, working out the top-most available waterfall item, and looking a value up in a lookup table.
- Whether a missed day breaks a streak, evening check-ins and overnight grace (#7, #43).
- Running processes (#14), and migrating or drafting real systems (#10, #41).
- Inheritance, links between systems, more than one level of sub-systems, and more than one active system.
- Deleting systems, primitives or ledger entries, and editing a ledger entry.
- Reordering systems or primitives, moving a primitive or sub-system to another parent, and changing a primitive's kind.
- Import that updates, merges with or replaces an existing system. Export of everything in one action. Export as a browser download. Reading, writing or syncing the owner's documents in `private/systems/`, including `active-system.md`.
- Upgrade code for older schema or export versions. Only version 1 exists.
- A time zone setting, and any calendar-day logic on the server.
- Decimal quantities and currencies. Ledger quantities are whole numbers of the ledger's unit.
- Links from tasks or goals to systems (#72, #12), activity history records (#68), global shortcuts and the action registry (#49), and MILES answering from framework data (#17, #9).
- Owner decisions in `docs/TODO.md` this epic doesn't need: a foreign-key check after every migration run, a backup before upgrades (#40), FastAPI telemetry, trailing slashes on sections, and a skip link.
- `docs/architecture.md` (#31), and any change under `.claude/`.

## 6. Risks and hazards

### 6.1 Storage and migrations

1. **First real migration.** The baseline is empty, so nobody has used autogenerate or table rebuilds on real models. `docs/TODO.md` asks for a close read of this epic's first revision, and for a test that `env.py` loads `miles.db.models` (removing that import breaks no test today).
2. **Deleted ids come back.** **(probed)** SQLite gives a deleted highest `id` to the next row. Ids kept outside the database (exports, logs, AI notes) could then point at a different record. `docs/TODO.md` wants this decided before the first table. Archiving instead of deleting reduces it but doesn't cover primitives or entries.
3. **Clashing constraint names.** Two composite unique or foreign keys on one table that start with the same column silently get the same name. Ordered children (`parent`, `position`) are a likely case.
4. **Links aren't checked after a migration.** Foreign keys are off during migrations. Whether `env.py` should run `PRAGMA foreign_key_check` for every run is an open owner decision that `docs/TODO.md` places before #3.
5. **No backup before a start upgrades the database.** Backups (#40) aren't built, and `docs/TODO.md` asks for a decision before MILES holds real data. Exports hold definitions and state, but only if the owner has run one.
6. **Silent lost edits.** **(probed)** In-place changes to a JSON value aren't saved, with no error. A test that reads back from the same session can miss it.
7. **Stored data skips validation.** **(probed)** Table models accept anything, so a write path that forgets the schema stores a bad definition, and it only fails later, when read. Stored definitions are versioned, so old rows also have to stay readable after a schema changes. No upgrade pattern for stored JSON exists.
8. **Two writes can overwrite each other.** **(probed)** A second session holding an old copy saves over the first without an error. Routes run in parallel threads, so a double key press can advance a cursor twice or lose an advance, and an open edit form can undo a newer state change.

### 6.2 Privacy

9. **Database errors print stored values.** **(probed)** Only the migration engine hides statement values. An unhandled constraint error on the app's engine puts the definition's text in the exception, and so in the server's traceback.
10. **Validation errors echo the input.** **(probed)** FastAPI's 422 includes `input`, and a pydantic error's text includes the value. That's useful to the UI but must not reach logs, issues or CI output.
11. **`/docs` and `/redoc` run outside scripts** on the same origin as an API with no login. `docs/TODO.md` says the owner should decide before #3 adds real data. Two tests require those pages to work.
12. **An unsafe `MILES_PRIVATE_DIR` is accepted.** Export would be the app's first writer to that folder. With an empty or relative value it could write system definitions into the public repo, where git doesn't ignore them.
13. **Names become paths.** A system's name used in a file name can contain `..`, separators, characters or reserved names Windows refuses, or differ from another only in case. Two systems can also have the same name.
14. **Real rules must not leak through examples.** The repo is public. Tests, docs, screenshots, sample data and placeholder text need invented systems, not ones copied from the owner's descriptions in issues.

### 6.3 The shared `private/systems/` folder

15. **Exports land beside the owner's only copy of hand-written documents.** A name clash would overwrite one, and no backup exists. Import has to ignore files that aren't its own.
16. **Other features read the same folder.** #17 and #18 load documents from it to send to Claude. Export files there could be picked up as documents, sending more than intended.
17. **Two meanings of "active system".** The pointer in this epic and the document `active-system.md` are separate, and nothing keeps them in step until #10. MILES v0 answers from the document, so a cursor or ledger changed here won't show in its answers.

### 6.4 Domain model

18. **Eleven primitives of very different shape.** Some have state (rotation, ledger, streak, mode, ladder), some are only definitions (lookup, constraint, template, process), and waterfalls nest. The issue's table is the only description, and the epic that gives them meaning (#7) is written but not designed. Too strict a schema forces changes to stored data later; too loose a one fails "invalid definitions are rejected".
19. **The line with #7.** Evaluation and enforcement are out of scope here, but advancing a cursor, skipping an item, a rolling total and a streak's high score all compute something. Constraint conditions, ladder triggers and mode triggers have to be stored without being evaluated.
20. **"Unavailable" has no source.** Rotations and waterfalls skip unavailable items, but nothing records availability. Tasks in #6 have their own version of it.
21. **Editing a definition while it has state.** Reordering, renaming or removing a rotation item, a mode's current state or a ladder's current step leaves the state pointing at something that moved or is gone. State that refers to a position rather than a stable identity goes wrong silently. Cases to settle: an empty rotation, one item, and every item unavailable.
22. **Days and windows need a time zone.** The database stores UTC and there's no time zone setting. **(probed)** Named time zones fail on Windows because `tzdata` isn't installed. Streak days, "last 14 days" and "after 4pm" all change meaning between UTC and local time, and around daylight saving. The window's edge (exactly 14 days ago) also needs one definition.
23. **Money and time in ledgers.** Nothing sets a number type. Floating-point totals drift, and SQLite has no decimal type.
24. **Round trips cover state too.** The issue asks for definitions **and** state to survive. Ids, timestamps (`created_at` is set when the object is built), entry order, the active pointer, archived systems and importing over an existing system are all easy to lose or double.

### 6.5 Parallel work

25. **Epics running at once collide.** #17 and #6 are in progress, and #5 and #68 can launch. Two revisions on the same parent make two heads, which fails `test_single_head_and_base` and stops the app from starting. Whoever merges second must re-point its revision. The same files also conflict as text: `src/miles/db/models.py`, `src/miles/api/router.py`, `frontend/src/sections/registry.ts`, `frontend/src/styles.css`, `frontend/src/App.test.tsx`, `tests/test_db_base.py`, `tests/test_db_migrate.py`, `docs/TODO.md` and `docs/TESTING_AND_EVALUATION.md`.
26. **Shared decisions could be made twice.** The import rules, the error shape in `ApiError`, the private folder check, `settings` on `app.state` and the first form styles are all needed by #17 or #6 as well. Check `main` before adding any of them.

### 6.6 Interface and verification

27. **This is a large editor with no building blocks.** Eleven editors, nested lists and reordering, with no form, field, button or dialog styles and no library for them. `docs/design.md` wants the owner to see the look first, which an unattended run can't arrange.
28. **Error details don't reach the UI.** "Invalid definitions are rejected" is only useful if the owner sees which field is wrong. `ApiError` drops the body, `detail` has two shapes, and `docs/TODO.md` leaves the decision to the first epic with real error messages.
29. **Unsaved edits are easy to lose.** Leaving a section unmounts it, and a wrong answer shape can crash the whole page, because there's no error boundary.
30. **Keyboard reordering is new ground.** Focus must follow a moved item and survive a list refresh. Focus doesn't move when a section opens either (`docs/TODO.md`). Shortcuts chosen now may clash with #49.
31. **The backend and UI can disagree unnoticed.** Types are written by hand on both sides, and frontend tests use invented answers. With eleven schemas, drift is likely, and only a run against the real backend shows it.
32. **Windows behaviour isn't in CI.** `os.replace` raises `PermissionError` on Windows when the target is open in another program, such as an editor showing the export.

### 6.7 Risks the design introduces

33. **The import rule is widened.** Allowing `miles.api` to import `miles.systems` sets the pattern for every feature package. #17 may choose a different layout at the same time, and the two must be reconciled on `main` by whichever merges second.
34. **`AUTOINCREMENT` and table rebuilds.** A later batch migration that rebuilds one of these tables must pass `sqlite_autoincrement=True` again, or the guarantee is lost silently. It was probed without the naming convention's named primary key, so the first revision's SQL needs reading. The test in §3.2 catches both.
35. **Whole-definition saves.** A primitive is one JSON value, so every edit replaces all of it, and two edits to different items of one primitive conflict. An inbox used heavily would rewrite its whole list on each capture. That's acceptable for one user and 200 items a list.
36. **Two version counters.** A caller that sends the wrong one, or doesn't refetch after a 409, sees refusals that look like bugs. The API document must say which counter each route takes.
37. **A held cursor repeats the same item.** While the cursor rests on an unavailable item, every advance does the same next available item again, until the owner skips the unavailable one or it becomes available. That follows the issue's wording, but may not be what the owner expects.
38. **The rolling window is elapsed time, not calendar days.** "Last 14 days" here means the last 336 hours. An owner thinking in whole days can see a difference of up to a day at the edge.
39. **The streak day is trusted.** The server can't tell a wrong date from a right one, beyond requiring it to be later than the last.
40. **Import can't update.** A file for a system that already exists, even archived, is refused. A hand-edited export can only go into a database that doesn't have that system.
41. **Export files will age.** There's no upgrade path for `export_version` or `schema_version`, so a file written now may be refused after a later shape change, until that epic adds an upgrade.
42. **Moving the private-folder helpers touches `miles.extract`**, a tested package that ran on the owner's real exports. Its tests must pass unchanged.
43. **The examples file ties a backend test to a path under `frontend/`.** Moving or renaming it breaks the backend job.
44. **Turning `/docs` and `/redoc` off** removes a tool developers may expect, and changes two tests.
45. **Drafts live in memory only.** A reload, a crash or closing the window loses them, after the browser's own warning.
46. **Form styles are settled without the owner's eye.** `docs/design.md` asks for a mockup first. The first-draft styles may need rework across eleven editors after review, so they must live in the shared form parts and nowhere else.
47. **The four tables' names are generic** (`system`, `ledger_entry`). Another epic in flight could pick the same name; check `main` before the revision is written.

## 7. Assumptions and open questions

There are no open questions that block the work. Each entry below is a decision the owner can overturn. Those marked **(review)** change what the owner sees or does and are worth a look first.

Recorded by the define-done pass:

- ASSUMED: framework logic lives in a new package `miles.systems`, tables stay in `miles.db`, and the API import test's allow-list gains `miles.systems` (because it's the smallest change to the import rules that lets later epics use the logic without HTTP).
- ASSUMED: all eleven kinds share one generic primitive table and the epic has one Alembic revision (because parallel epics make every extra revision a chance of two heads).
- ASSUMED: nothing is ever deleted and these tables use `AUTOINCREMENT`, which answers the id-reuse decision in `docs/TODO.md` for this epic's tables only (because ids kept outside the database must never point at another record, and other epics' tables aren't this epic's to decide).
- ASSUMED: unarchive is included for systems and primitives (because without delete it's the only way back from a mistaken archive). **(review)**
- ASSUMED: sub-systems go one level deep (because the issue names systems and sub-systems only, and loosening a limit later needs no data change).
- ASSUMED: a system has no "time system" type; the pointer may hold any top-level, non-archived system, and may be empty (because the issue describes a pointer and nothing else, and a new database has no system to point at).
- ASSUMED: the active system can't be archived until the pointer is moved or cleared (because silently clearing the pointer would hide a change the owner didn't ask for).
- ASSUMED: only rotation, ledger, streak and mode have state in this epic; ladder steps, skip counts and the waterfall's daily cursor are left to #7 (because the issue's state list names exactly those four). **(review)**
- ASSUMED: availability is a manual flag on each rotation item, and waterfall items have none (because the issue's rotation test needs a source of "unavailable", while the waterfall's comes from tasks in #6 and evaluation in #7).
- ASSUMED: when the cursor item is unavailable, advancing does the next available item and leaves the cursor where it is, and skip always applies to the cursor item (because the issue says skipping an unavailable item holds the cursor and skipping by choice moves it on). **(review)**
- ASSUMED: "nest to depth 2" means two levels of sub-lists below the top list (because a looser limit can't make a real system unrepresentable, and tightening it later would need a data change). **(review)**
- ASSUMED: the importance ranking of a schedule template is a strict order of its blocks with no ties, and blocks don't overlap or cross midnight (because that's the strictest reading, and loosening it later is safe).
- ASSUMED: mode triggers and rules, ladder conditions, constraint conditions and process decisions are stored as plain text (because evaluating them is #7's work and their structure isn't designed yet). **(review)**
- ASSUMED: the current mode is set by hand through the API, and a new mode starts in its first state (because nothing in this epic evaluates triggers).
- ASSUMED: ledger quantities are whole numbers of the ledger's unit, such as minutes or cents (because floating-point totals drift and SQLite has no decimal type).
- ASSUMED: the rolling total is the signed sum of all entries in the last `window_days × 24` hours, and an entry exactly that old is outside (because it needs no time zone setting, which doesn't exist). **(review)**
- ASSUMED: the cap is stored and returned but never enforced or warned about (because the issue says the ledger "stores its cap", and enforcement is #7).
- ASSUMED: ledger entries can't be edited or removed, and a `reason` is required (because #18 needs entries with a reason, and an append-only list can't be corrupted by a stale write).
- ASSUMED: a streak's day is supplied by the client, a pass adds one, a fail resets to zero, and unrecorded days aren't interpreted (because the server has no time zone, and deciding what a gap means is evaluation). **(review)**
- ASSUMED: a recorded streak day can't be changed afterwards (because allowing it needs the earlier counts, which aren't kept).
- ASSUMED: lookup bands are integer ranges with an inclusive lower and exclusive upper bound (because that avoids floats and makes "no overlap" exact).
- ASSUMED: an inbox's captured items and lists are part of its definition, and capture and triage are ordinary edits (because the issue's state list doesn't include the inbox, and #6 owns the task inbox).
- ASSUMED: item ids inside a definition are supplied by the client and generated by the UI (because one input shape for the API, imports and stored data is simpler to validate).
- ASSUMED: systems and primitives are shown in creation order and can't be reordered (because the issue doesn't ask for it).
- ASSUMED: every write requires the caller's expected version, with separate counters for a primitive's definition and its state (because a double key press must not advance twice, and an open edit form must not undo a newer state change).
- ASSUMED: editing a mode so that its current state disappears is refused, while a rotation's cursor moves on to the next surviving item (because a mode has no natural "next" state, and a rotation does).
- ASSUMED: all errors use one shape, `{detail, code, errors?}`, without the input values, and `ApiError` carries it (because `docs/TODO.md` leaves this to the first epic with real error messages, and inputs can be personal).
- ASSUMED: `/docs` and `/redoc` are turned off and `/openapi.json` stays (because `docs/TODO.md` asks for a decision before this epic stores real data, and off is the safe choice). **(review)**
- ASSUMED: the app's engine hides statement values in errors (because a constraint error would otherwise print a definition into the server log).
- ASSUMED: exports go to `private/systems/exports/`, one file per top-level system named by its `uid` (because the folder above holds the owner's hand-written documents, and a name built from a system's name could overwrite one or be an unsafe path). **(review)**
- ASSUMED: export is a per-system action started by the owner, never automatic and never "export all" (because the issue asks for export and import, not backup, which is #40).
- ASSUMED: export files leave out integer ids, version counters, `created_at`, `updated_at` and any export time (because that makes a round trip byte-identical and keeps database ids out of files).
- ASSUMED: import only creates; a file whose system, primitive or entry already exists is refused (because replacing or merging risks the owner's live state and there's no backup yet). **(review)**
- ASSUMED: an imported file's `active` flag is applied only when no system is active (because import must not change which system is active behind the owner's back).
- ASSUMED: `check_private_dir` and the atomic write move to a new `miles.privatefiles` module, with `miles.extract` keeping its names (because the app needs them and `miles.extract` is a one-off import package).
- ASSUMED: no setting and no time zone are added (because the design avoids needing either).
- ASSUMED: no foreign-key check is added to every migration run, and no backup before upgrades (because this epic's only revision creates tables and moves no rows; both stay open in `docs/TODO.md` for the owner).
- ASSUMED: the section registry gains optional `routes` for sub-pages (because `docs/TODO.md` leaves that to the first epic that needs them).
- ASSUMED: reordering uses move buttons and Alt+Up and Alt+Down inside a row, with no global shortcuts (because every action must work from the keyboard, and the action registry of #49 isn't built).
- ASSUMED: archive is confirmed in place, without a dialog (because it's the only confirmation and can be undone).
- ASSUMED: drafts are kept in memory, not in browser storage (because `localStorage` doesn't survive a restart of the desktop window, and definitions are private).
- ASSUMED: form styles are added to `docs/design.md` as a first draft, with screenshots in each PR in place of a mockup beforehand (because an unattended run can't show the owner a mockup). **(review)**
- ASSUMED: one shared examples file under `frontend/src/api/` is checked by both test suites (because hand-written types on both sides would otherwise drift unnoticed, and a type generator would be a new dependency).
- ASSUMED: the UI says "active time system" and doesn't touch `active-system.md` (because the two stay separate until #10).

Recorded by the context pass:

- ASSUMED: README "Backend conventions" and "Frontend conventions" are the current rules (because the issue says so until #31 adds `docs/architecture.md`).
- ASSUMED: the needs of later epics in §2.8 are context, not scope (because `CLAUDE.md` rule 3 says to build only what the issue states).
- ASSUMED: the real documents in `private/systems/` stay unknown to this epic, and only their public names and purpose are used (because this file is public).
- ASSUMED: #17 and #6 may merge first, so "first table" and "first write" in this document describe `main` at `d2b2549` (because both are labelled in progress).
