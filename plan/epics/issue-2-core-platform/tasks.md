# ML-01 Core platform: Tasks

Scope: plan/epics/issue-2-core-platform/scope.md

## T1: Python project foundation: uv pyproject, miles package skeleton, repo hygiene, root task runner and CI backend job
- Depends on: none
- Risk: high
- Issue: #20

### Description
Lays the foundation every other task builds on, and gives the epic a CI that can go green (scope §6 hazards 11, 17).

Delivers:
- `pyproject.toml` at the repo root for the `miles` package (`src/` layout, version `0.1.0`), with ruff and pytest configured there. All backend dependencies the epic needs are declared now, so later tasks don't regenerate the lockfile (hazards 12, 13): fastapi, uvicorn, sqlmodel, alembic, pydantic-settings, pywebview as runtime; ruff, pytest, httpx as dev.
- A universal `uv.lock` (Windows and Linux, hazard 19). `requirements.txt` deleted.
- `src/miles/__init__.py` and `tests/` with a smoke test (package imports; version comes from package metadata).
- `.gitignore` additions and `.gitattributes` LF normalisation per §3.10. The bare `state/` rule is left alone.
- Root `package.json` with scripts only and no dependencies (§3.9), covering the backend half: `setup` (`uv sync`), `lint` (ruff check and ruff format check), `test` (pytest), `check`. Scripts must work under `cmd.exe` (hazard 20).
- `.github/workflows/ci.yml` with the *backend* job only (§3.9): on every pull request and pushes to `main`, `ubuntu-latest`, uv provisions Python from `.python-version`, `uv sync --locked`, ruff check, ruff format check, pytest. Read-only permissions, no secrets, cache keyed on `uv.lock`.

Acceptance criteria:
- `npm run setup` then `npm run check` pass locally on Windows with Python 3.15.
- The task's own PR shows the CI backend job green.
- `requirements.txt` is gone; `pyproject.toml` and `uv.lock` exist (part of O9).
- No `.py` file imports `webview` at module top level.

### Start prompt
Goal: create the Python project skeleton, repo hygiene, root npm task runner and the CI backend job for MILES, a greenfield repo with no application code.

Read scope §2.1, §3.1, §3.9, §3.10 and §6 hazards 1, 2, 12, 13, 18, 19, 20. Key files: `requirements.txt` (delete), `.python-version` (keep as is), `.gitignore`, `.gitattributes`, new `pyproject.toml`, `uv.lock`, `package.json`, `src/miles/__init__.py`, `tests/`, `.github/workflows/ci.yml`.

Constraints:
- The execute agent may run `npm` but not `uv` directly, and `python` isn't on PATH. Reach `uv` through `npm run <script>`. If that path is blocked by permission prompts, stop and report rather than editing `.claude/`.
- Declare every backend dependency listed above now, even though nothing imports them yet. If pywebview/pythonnet (or any other dependency) fails to install on Python 3.15, stop and ask the owner. Don't substitute another library or Python version.
- Don't touch `.claude/`, `plan/MASTER_PLAN.md` or the README (a sibling task updates "Local setup").

NOT part of this task: settings, database, API, entry points or a console script (T2 to T8); anything under `frontend/`, `.node-version`, the frontend npm scripts and the CI frontend job (T9); docs (T12).

## T2: Settings from environment and .env, .env.example, and the suite-wide test isolation fixture
- Depends on: T1
- Risk: low
- Issue: #21

### Description
Delivers the configuration mechanism of scope §3.3 and the test isolation every later backend task relies on (§3.9 "Test isolation", hazards 6, 7).

Delivers:
- A `miles.config` module with one settings object (pydantic-settings) holding exactly two settings: `MILES_DB_PATH` (default `private/miles.db`) and `MILES_PORT` (default `8765`).
- Environment variables win over an optional `.env` at the repo root. A missing `.env` is normal.
- Repo root discovery from the package's own location (nearest ancestor holding `pyproject.toml`). A relative `MILES_DB_PATH` resolves against the repo root, not the current directory.
- Nothing reads the environment at import time; settings are built by an explicit call and passed in.
- Committed `.env.example` listing both keys with defaults and a one-line comment each, and nothing else.
- A suite-wide pytest fixture in `tests/conftest.py` that gives every test settings pointing at a temp directory and ignoring any `.env` file.

Acceptance criteria (pytest):
- With no `.env` and no environment variables, settings load with the defaults, and the default DB path resolves to `<repo root>/private/miles.db` (asserted on the value; the path is never opened).
- `MILES_DB_PATH` set in the environment moves the path (part of O4); an environment variable overrides the same key in a `.env` file.
- A relative path resolves against the repo root when the current directory is elsewhere.
- O10: no test reads the real `.env` or writes inside the real `private/`.

### Start prompt
Goal: add the MILES settings object, `.env.example` and the shared test isolation fixture.

Read scope §3.3, §3.9 ("Test isolation"), §3.12 items 3 and 6, §4 (Privacy, Robust startup) and §6 hazards 6, 7, 16, 24. Key files: new `src/miles/config.py` (name suggested), `.env.example`, `tests/conftest.py`, tests for config. `pydantic-settings` is already declared in `pyproject.toml` by T1; don't change dependencies or `uv.lock`.

Constraints:
- Only the two settings above. No Claude API key, iCloud keys, host setting or any other key (scope §5).
- Tests must not depend on the developer's real `.env`; `.env` behaviour is tested with a temp file.
- No hard-coded path separators.
- Run checks with `npm run check`.

NOT part of this task: the engine or anything that opens the database (T3, T4); the FastAPI app (T5); README or architecture docs (T12).

## T3: Storage core: SQLite engine, per-request session provider and the base model convention
- Depends on: T2
- Risk: low
- Issue: #22

### Description
Delivers the storage conventions of scope §3.4 that every later epic's tables build on, without migrations (T4 adds those).

Delivers, in a `miles.db` package:
- An engine factory that builds one SQLite engine from the settings object's `MILES_DB_PATH`, switches on foreign key enforcement for every connection, and allows use from the server's worker threads.
- A session provider usable as a FastAPI dependency later (one session per request). It is not wired to an app in this task.
- A shared base model: `id` (database-assigned integer primary key), `created_at` and `updated_at` (timezone-aware UTC in Python; `created_at` set once on insert, `updated_at` set on insert and every update). Values read back from SQLite are timezone-aware UTC.
- Shared metadata with a constraint naming convention, so later migrations can alter tables in SQLite batch mode.
- A model registry module that imports every table model. It registers none in ML-01.

Acceptance criteria (pytest, temp-dir database from the T2 fixture):
- O5: a test-only model subclassing the base gets an id and both timestamps on insert; `updated_at` advances on update while `created_at` doesn't; timestamps read back are timezone-aware UTC.
- A foreign key violation is rejected, which proves enforcement is on.
- Constraints created from a test-only model carry names from the naming convention.
- The engine is disposed before the temp directory is cleaned up (hazard 28).

### Start prompt
Goal: add the SQLite engine factory, session provider, base model and model registry for MILES.

Read scope §3.2 (dependency direction), §3.4, §3.12 item 1, and §6 hazards 5, 6, 28. Key files: new `src/miles/db/` (engine, session, base model, registry; module names suggested), tests under `tests/`. Uses `miles.config` settings and the isolation fixture from T2. Dependencies are already declared; don't change `pyproject.toml` dependencies or `uv.lock`.

Constraints:
- `create_all` may be used only in tests, on throwaway test-only models. No production code path calls it.
- No domain tables or placeholder models (scope §5).
- `miles.db` imports only `miles.config`, never the API or launcher.
- Timestamps are maintained by the application layer and are UTC.
- Run checks with `npm run check`.

NOT part of this task: Alembic, `alembic.ini`, the baseline revision and first-run database creation (T4); the FastAPI app and wiring the session as a route dependency (T5).

## T4: Alembic migrations: environment inside the package, empty baseline revision and the first-run migrate-to-head function
- Depends on: T3
- Risk: high
- Issue: #23

### Description
Makes Alembic the only thing that creates or changes schema (scope §3.4 "Migrations", "First run", "Developer flow"). Isolated as its own task because migrations are high-risk.

Delivers:
- An Alembic environment and revisions folder inside the package (`src/miles/migrations/`), plus a root `alembic.ini` for the developer CLI.
- The environment takes its database URL from the settings object, not from `alembic.ini`; uses the shared metadata and model registry from T3; renders in batch mode; and its revision template imports SQLModel's column types.
- One baseline revision that creates no tables. Its effect is the `alembic_version` stamp.
- A first-run function, callable without the HTTP app: create the database file's parent directory if missing, then upgrade to head. Idempotent.
- A helper that reads the current revision from a database (T5's health route uses it).

Acceptance criteria (pytest, temp-dir settings):
- O3: with no database and no parent directory, the function creates both, and the database reports the head revision. Calling it again changes nothing.
- O4 (rest): with `MILES_DB_PATH` pointing elsewhere, the database is created there.
- The current-revision helper returns the head id after migration.
- The migrations and `alembic.ini` are found when running from an installed package in a checkout (resolved from the package location, not the current directory).
- An unwritable or invalid database path gives a clear error.

### Start prompt
Goal: wire Alembic into MILES with an empty baseline revision and an idempotent "ensure directory, upgrade to head" function.

Read scope §3.4, §3.12 item 1, and §6 hazards 5, 23, 24, 25, 28. Key files: new `alembic.ini`, `src/miles/migrations/` (`env.py`, `script.py.mako`, `versions/`), a migration runner module in `src/miles/db/`, tests. Builds on `miles.config` (T2) and the engine, metadata and registry from T3. Make sure the migration files are included as package data so they're found from `src/`.

Constraints:
- Never use `create_all` for real schema.
- The baseline revision creates no tables; no domain tables (scope §5).
- `alembic revision --autogenerate` and `alembic upgrade head` must work from the repo root via `alembic.ini` using the same settings. The execute agent can't run `uv` directly; if a script is needed to reach Alembic, add it to the root `package.json` rather than editing `.claude/`.
- Tests use temp directories only and dispose engines before cleanup.
- Don't change dependencies or `uv.lock`.

NOT part of this task: running migrations at app startup and the `/api/health` route (T5); docs about automatic migration risk (T12).

## T5: FastAPI app factory with /api router registration, GET /api/health and migrate-on-startup
- Depends on: T4
- Risk: low
- Issue: #24

### Description
Delivers the HTTP API of scope §3.5: the app factory later epics register routers in, and the one route ML-01 ships.

Delivers, in a `miles.api` package:
- `create_app(settings)`: builds the FastAPI app from an explicit settings object. On startup, before serving requests, it runs T4's first-run function (ensure directory, upgrade to head) and creates the app's one engine; on shutdown it disposes the engine.
- One place where all `/api` routers are registered.
- The per-request session wired as a FastAPI dependency.
- `GET /api/health` returning 200 with `{"status": "ok", "name": "MILES", "version": "<package version>", "db_revision": "<alembic head id>"}`. `version` comes from package metadata; `db_revision` is read from the database.
- Unknown paths under `/api` return FastAPI's JSON 404.

Acceptance criteria (pytest with the test client and isolated settings):
- O2 (API half): `GET /api/health` returns 200 JSON with the four fields; `version` equals the `pyproject.toml` version and `db_revision` equals the Alembic head.
- O3 through the app: starting the app with no database creates and migrates it; starting again changes nothing.
- An unknown `/api/...` path returns a JSON 404.
- Importing `miles.api` and creating the app works with `webview` absent from the import path (decoupling, §4).

### Start prompt
Goal: add the FastAPI app factory, router registration point, session dependency and `GET /api/health`.

Read scope §3.2, §3.5, §3.12 items 2 and 5, §4 (Decoupling, Robust startup) and §6 hazards 4, 23. Key files: new `src/miles/api/` (app factory, health router; names suggested), tests. Builds on `miles.config` (T2), the engine and session provider (T3) and the first-run function and current-revision helper (T4).

Constraints:
- `create_app` takes settings explicitly; nothing reads the environment at import time, and no module-level app object reads real settings.
- Dependency direction is `config` <- `db` <- `api`. Nothing here imports the launcher or pywebview.
- OpenAPI docs stay at FastAPI defaults. No custom error envelope, pagination, versioning or extra routes (scope §3.5, §5).
- Don't change dependencies or `uv.lock`. Run checks with `npm run check`.

NOT part of this task: serving the built UI, the SPA fallback and the "UI not built" page (T6); running a server or any console script (T7, T8).

## T6: Serve the built UI from frontend/dist with SPA fallback and a "UI not built" page
- Depends on: T5
- Risk: low
- Issue: #25

### Description
Delivers scope §3.6: the backend serves the Vite build output at `/`, so the desktop window and a browser tab see the same UI as the API they call.

Delivers, in the app factory from T5:
- Files from `frontend/dist` (located from the repo root) served at `/`.
- Any `GET` outside `/api` that doesn't match a built file returns `index.html`, so client-side routes survive a reload.
- If `frontend/dist` is missing, the app still starts, `/api` works, and `/` returns a short plain page saying the UI isn't built and giving the build command (`npm run build`).
- The `/api` prefix is excluded from the fallback: unknown `/api/...` paths keep returning a JSON 404, never HTML.

Acceptance criteria (pytest; the UI directory is a temp directory with synthetic files, no real frontend build needed):
- With a fake dist: `/` returns its `index.html`; an existing asset is returned as itself; a non-existent client route such as `/some/section` returns `index.html`.
- O6: with dist missing, the app starts, `/api/health` returns 200, and `/` explains how to build the UI.
- O6 / hazard 26: an unknown `/api/...` path returns a JSON 404 in both cases (dist present and dist missing).
- Requests can't escape the dist directory (path traversal returns no file from outside it).

### Start prompt
Goal: make the MILES backend serve the built frontend with a SPA fallback, and degrade gracefully when the build output is missing.

Read scope §3.6, §4 (Robust startup) and §6 hazards 10, 26. Key files: the app factory in `src/miles/api/` from T5, tests. The dist location defaults to `<repo root>/frontend/dist`; make it injectable for tests (for example a parameter of the app factory) rather than a new setting.

Constraints:
- No new setting or `.env` key for the UI directory (scope §3.3 allows exactly two settings).
- Backend tests must never need a frontend build or Node.
- `frontend/` may not exist yet in this branch; that is the "dist missing" case and must work.
- Don't change dependencies or `uv.lock`. Run checks with `npm run check`.

NOT part of this task: the frontend app itself (T9 to T11); entry points (T7, T8); docs (T12).

## T7: `miles` console script with headless `miles serve` mode
- Depends on: T5
- Risk: low
- Issue: #26

### Description
Delivers the headless half of scope §3.7: `uv run miles serve` runs the HTTP server in the foreground until interrupted. This is the mode ML-14/ML-15 reuse, and the server-running code T8's desktop launcher builds on.

Delivers:
- A `miles` console script declared in `pyproject.toml`, backed by a `miles.cli` module (name suggested).
- `miles serve`: loads settings, builds the app with `create_app(settings)`, and runs uvicorn in the foreground bound to `127.0.0.1` on `MILES_PORT`.
- If the port is already in use, the command exits non-zero with a clear message. An unwritable database path also exits non-zero with a clear message.
- A small reusable piece that builds the configured uvicorn server (host, port, app), so T8 can run the same server on a thread.
- Until T8 lands, bare `miles` (no mode) prints usage and exits non-zero. T8 changes it to desktop mode.

Acceptance criteria (pytest, isolated settings, no real long-running server needed beyond a short-lived one on a free port):
- `miles serve` builds a server bound to `127.0.0.1` and the configured port (asserted on the server configuration).
- With the port already bound by the test, the command exits non-zero and the message names the port.
- O2 (server half): a server started by this code answers `GET /api/health` with 200.
- Importing `miles.cli` doesn't import `webview` and opens nothing.

### Start prompt
Goal: add the `miles` console script and its headless `serve` mode.

Read scope §3.2, §3.7, §4 (Local only, Robust startup, Decoupling) and §6 hazards 4, 16, 22. Key files: `pyproject.toml` (`[project.scripts]` only), new `src/miles/cli.py`, tests. Builds on `miles.config` (T2) and `create_app` (T5).

Constraints:
- Bind to `127.0.0.1` only. No host setting, no auto-picking another port.
- No other CLI commands (no import command, no migrate command); scope §5.
- Adding the script entry must not change dependencies. If `uv.lock` changes at all, keep the change minimal and say so in the PR.
- Tests pick a free port themselves and never use the real `.env` or `private/`.
- Run checks with `npm run check`.

NOT part of this task: desktop mode, the background-thread server, readiness wait and pywebview (T8); README run instructions (T12).

## T8: Desktop mode: `miles` starts the server on a thread, waits for health and opens the pywebview window
- Depends on: T7
- Risk: med
- Issue: #27

### Description
Delivers the desktop half of scope §3.7 and observation O1: one command opens a window titled "MILES" backed by the API.

Delivers, in a `miles.desktop` module (name suggested):
- `uv run miles` (no mode): starts the HTTP server on a background thread in the same process using T7's server builder, waits until `GET /api/health` answers, then opens a pywebview window titled "MILES" at `http://127.0.0.1:<port>/`.
- Closing the window requests server shutdown explicitly; the thread ends and the process exits with the port released (hazard 21).
- If the port is in use, or the server isn't ready within a short timeout, the command exits non-zero with a clear message instead of opening a blank window.
- `webview` is imported only inside the function that opens the window.

Acceptance criteria:
- pytest, with the window-opening call stubbed: the launcher starts the server, waits for readiness, calls the window function with title "MILES" and the local URL, and after the stub returns the server is stopped and the port is free.
- pytest: readiness timeout and port-in-use both exit non-zero with a clear message and never call the window function.
- pytest: importing any `miles` module doesn't import `webview`; `miles.config`, `miles.db` and `miles.api` don't import `miles.desktop`.
- Manual (O1, hazards 18, 29): on the owner's Windows 11 machine, `uv run miles` opens the window. The PR must state whether this was done. If pythonnet/WebView2 fails on Python 3.15, stop and ask the owner.

### Start prompt
Goal: add the desktop launcher so bare `miles` opens the MILES window on top of the same HTTP server `miles serve` runs.

Read scope §3.2, §3.7 (including rejected alternatives), §4 (Decoupling) and §6 hazards 3, 4, 18, 19, 21, 22, 29. Key files: new `src/miles/desktop.py`, `src/miles/cli.py` from T7 (bare `miles` currently prints usage; route it to desktop mode), tests.

Constraints:
- Server on a thread in the same process; no child process, no pywebview built-in server, no `file://` loading.
- uvicorn installs signal handlers only on the main thread and pywebview needs the main thread, so shutdown must be requested explicitly when the window closes.
- CI is headless Linux with no GUI backend: no test may open a real window, and no top-level `import webview` anywhere.
- The launcher doesn't build the frontend. With `frontend/dist` missing the window shows T6's "UI not built" page if T6 has merged, which is acceptable.
- No tray icon, hotkeys, start-on-login or packaging (scope §5). Don't change dependencies or `uv.lock`.
- Don't substitute another GUI library if pywebview fails; stop and ask.

NOT part of this task: headless mode (T7, already merged); static UI serving (T6); README (T12).

## T9: Frontend scaffold: Vite + React + TypeScript strict, vitest, frontend npm scripts and the CI frontend job
- Depends on: T1
- Risk: med
- Issue: #28

### Description
Creates the frontend toolchain (scope §3.8 "Stack", §3.9) so the shell tasks only add UI code, and completes CI with the frontend job.

Delivers:
- `frontend/` with its own `package.json` and committed `package-lock.json`: Vite, React, TypeScript in strict mode, vitest with Testing Library and a simulated DOM, React Router. All frontend dependencies the epic needs are declared now so later tasks don't regenerate the lockfile.
- A minimal app that renders the text "MILES", with the document title "MILES", and one vitest test for it.
- Vite config: production build into `frontend/dist`; dev server proxies `/api` to the backend port (default `8765`).
- Root `.node-version` pinning Node major 26.
- Root `package.json` scripts extended to the full set in §3.9: `setup` also runs `npm ci` in `frontend/`; `build`; `lint` also runs the TypeScript no-emit typecheck; `test` also runs a single vitest run; `check` runs lint, test and build; `dev:ui`.
- `.github/workflows/ci.yml` gains the independent *frontend* job: Node from `.node-version`, `npm ci` in `frontend/`, typecheck, vitest, production build; cache keyed on `frontend/package-lock.json`.

Acceptance criteria:
- `npm run setup` then `npm run check` pass locally on Windows, covering both halves, and `npm run build` produces `frontend/dist/index.html`.
- O8: the task's own PR shows both CI jobs green; neither job depends on the other.
- `frontend/dist` and `node_modules` are not committed (ignored by T1's `.gitignore`).
- No directory under `frontend/` is named `state` (the repo's bare `state/` ignore rule would hide it).

### Start prompt
Goal: scaffold the MILES frontend toolchain and add the CI frontend job.

Read scope §3.1, §3.6 (dev proxy, relative `/api` URLs), §3.8 ("Stack"), §3.9, §3.10 and §6 hazards 8, 9, 12, 13, 20, 27. Key files: new `frontend/` (package.json, package-lock.json, tsconfig, vite config, index.html, `src/`), `.node-version`, root `package.json` (extend the scripts from T1, keep it dependency-free), `.github/workflows/ci.yml` (add a job; don't alter the backend job).

Constraints:
- Plain CSS only. No component library, CSS framework, ESLint or Prettier (scope §5).
- Root scripts must work under `cmd.exe`: `&&` is fine; inline env vars, `rm` and globs aren't. Use `npm --prefix frontend ...` or equivalent.
- CI installs with `npm ci` so an out-of-date lockfile fails.
- Don't touch `pyproject.toml`, `uv.lock` or anything under `src/miles/`.

NOT part of this task: the shell frame, navigation, section registry and not-found route (T10); the API client and Home health section (T11); backend serving of `frontend/dist` (T6); docs (T12).

## T10: App shell frame: MILES layout, typed section registry driving navigation and routes, and a not-found view
- Depends on: T9
- Risk: low
- Issue: #29

### Description
Delivers the shell of scope §3.8 ("Frame", "Section registry", "Unknown routes"): the MILES-branded frame later epics add sections to.

Delivers, in `frontend/src/`:
- A persistent layout: the MILES wordmark (text, no image), a navigation list and a content area, using semantic landmarks (`header`, `nav`, `main`).
- A typed section registry: one list that is the single source for both the navigation and the routes. Each entry has `id`, `label`, `path` and the component to render. Adding a section means adding one entry.
- One registered section, Home, at `/`, with simple static content for now (T11 replaces its content with the backend status).
- React Router client-side routing generated from the registry. Unknown routes render a not-found message inside the frame.
- Plain CSS with a small set of custom properties (colours, spacing, type). Text meets normal contrast.
- The current section is marked for assistive technology (`aria-current`), and the navigation is keyboard-operable (real links).

Acceptance criteria (vitest with Testing Library):
- O7 (frame half): the shell renders the MILES name, a navigation containing Home, and the Home section in the main area.
- The navigation and routes both come from the registry: a test that supplies a registry with an extra synthetic section sees it in the navigation and can route to it.
- The current section's link is marked `aria-current`.
- An unknown path renders the not-found message with the frame still present.
- Typecheck and build pass (`npm run check`).

### Start prompt
Goal: build the MILES app shell frame, section registry and not-found view on the scaffold from T9.

Read scope §3.8, §3.12 item 4, §4 (Accessibility, Naming) and §5. Key files: `frontend/src/` (layout, registry, Home section, router setup, CSS, tests). React Router and Testing Library are already installed by T9; don't change `frontend/package.json` dependencies or the lockfile.

Constraints:
- Register only Home. No placeholder entries for Systems, Tasks, Calendar, chat or Day plan.
- No component library, CSS framework, theming option, dark mode toggle, logo or icon asset.
- Don't create a directory named `state` anywhere (the repo's bare `state/` ignore rule would silently drop it from commits).
- Make the registry injectable enough for a test to pass a synthetic one, without adding features.

NOT part of this task: the API client and the Home section's health fetch and its loading/connected/error states (T11); any backend change; docs (T12).

## T11: Typed API client and Home section showing live backend status from GET /api/health
- Depends on: T10
- Risk: low
- Issue: #30

### Description
Delivers the rest of scope §3.8 ("Home section", "API client"): the shell shows live data from the backend, which is what proves the window is "backed by the API".

Delivers, in `frontend/src/`:
- One small typed wrapper around `fetch` that prefixes `/api`, parses JSON and raises a typed error on a non-2xx response. Later epics' calls go through it.
- A hand-written response type for the health route: `{ status: string; name: string; version: string; db_revision: string }`, matching scope §3.5.
- The Home section calls `GET /api/health` on load and shows three states: loading; connected (name, version, database revision); and a clear error when the backend can't be reached or returns a non-2xx response.

Acceptance criteria (vitest with Testing Library, `fetch` mocked; no running backend):
- API client: requests go to a relative `/api/...` URL; a 2xx JSON response is returned typed; a non-2xx response raises the typed error carrying the status; a network failure surfaces as an error.
- O7 (Home half): Home shows a loading state first, then name, version and database revision from the mocked response.
- O7: when the fetch rejects or returns a non-2xx status, Home shows a clear error state.
- Typecheck and build pass (`npm run check`).

### Start prompt
Goal: add the typed API client and make the Home section show the backend's status and version.

Read scope §3.5 (the health response contract), §3.6 (relative `/api` URLs), §3.8 ("Home section", "API client") and §3.12 item 4. Key files: `frontend/src/` (API client module, health type, the Home section from T10, tests).

Constraints:
- Always call relative `/api/...` URLs; no base URL setting or environment variable.
- The response type is written by hand. No OpenAPI type generation, no data-fetching library, no new dependency; don't change `frontend/package.json` dependencies or the lockfile.
- Tests mock `fetch`; they don't need the Python backend. The backend route is built in a sibling task (T5) to the same contract in scope §3.5.
- Don't create a directory named `state`.

NOT part of this task: the frame, navigation, registry and not-found view (T10, already merged); any backend code; docs (T12).

## T12: docs/architecture.md and README "Local setup" for the finished core platform
- Depends on: T6, T8, T11
- Risk: low
- Issue: #31

### Description
Delivers the documentation of scope §3.11 once the real commands and module names exist, so the docs describe what was built rather than what was planned (O9).

Delivers:
- New `docs/architecture.md`: the component diagram and strict dependency rule from §3.2; where each kind of code goes; the conventions later epics must follow (base model, model registry, migrations and never `create_all`, `/api` routers and the session dependency, settings keys and `.env.example`, section registry, API client, test isolation); the commands; the hazard that no source directory may be named `state`; and the warning that migrations are applied automatically to the real database on every startup with no backup (hazard 23).
- README "Local setup" rewritten: prerequisites (uv, Node, and `jq` for the merge guard, kept as is), the first-time flow (`npm run setup`, `npm run build`, `uv run miles`), the two run modes, the check commands, and how `.env` works starting from `.env.example`.

Acceptance criteria (review, plus running the commands):
- O9: every command in README "Local setup" and `docs/architecture.md` exists and works as written against the merged code; no mention of `requirements.txt` remains.
- Module, file and script names in `docs/architecture.md` match the code (names in the scope marked "suggested" may have changed).
- The pipeline sections of the README are byte-for-byte unchanged apart from "Local setup".
- The docs contain no personal data, real system definitions or credentials.
- `npm run check` still passes.

### Start prompt
Goal: write `docs/architecture.md` and update the README "Local setup" section to match the core platform as merged.

Read scope §3.2, §3.9, §3.11, §3.12 and §6 hazards 8, 14, 15, 23, 24. Then read the actual code to confirm names and commands: `pyproject.toml`, root `package.json`, `src/miles/` (config, db, migrations, api, cli, desktop), `frontend/src/` (registry, API client), `tests/conftest.py`, `.env.example`, `.github/workflows/ci.yml`. Key files to change: `README.md` ("Local setup" only), new `docs/architecture.md`.

Constraints:
- Document what exists. If the code differs from the scope, describe the code and note the difference in the PR.
- Keep the `jq` requirement for the merge guard. Don't edit the pipeline sections of the README, `.claude/`, `plan/MASTER_PLAN.md` or `docs/setup/calendar-credentials.md`.
- Don't document features that don't exist (no import command, API keys, scheduler).
- No code changes beyond docs. If a documented command doesn't work, report it rather than fixing it here.

NOT part of this task: any backend, frontend or CI change (T1 to T11); the epic close-out PR that folds the scope into `docs/` (done by `/autoship`); the owner's manual window check (recorded in T8).
