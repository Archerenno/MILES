# ML-01 Core platform: Scope

Source: GitHub issue #2 "ML-01: Core platform" (`Depends on: none`).

## 1. Problem and outcome

### Problem

MILES has an approved stack and seventeen issued epics, but no application code. Every later epic (systems, tasks, calendar, MILES chat) needs somewhere to put a model, a migration, an API route, a UI section and a test, and every plan in the pipeline requires "CI green", which can't be satisfied because no CI exists. Without a shared foundation, each epic would invent its own layout, config and storage conventions.

### Outcome

When this epic is done, the repo holds a runnable, empty MILES application. Later epics only add features to it.

What the owner can do afterwards that they can't do now:

- Run one command and see a desktop window titled MILES showing the app shell. The shell displays live data fetched from the backend (status and version), which proves the window is backed by the API.
- Run the same app without the window and open it in a browser tab at a local address.
- Find a SQLite database created under `private/` on first run, at the latest migration, without doing anything by hand.
- Change where the database lives and which port is used by editing `.env`, starting from a committed `.env.example`.
- Open a PR and see GitHub Actions run backend and frontend tests plus lint, and report green or red.

What a later epic's developer (human or agent) can do afterwards:

- Add a table by subclassing the base model and generating an Alembic migration.
- Add API routes under `/api` by registering a router in one place.
- Add a navigation section to the shell by adding one entry to a section registry.
- Run every check with the same commands CI runs.
- Read `docs/architecture.md` to learn where each kind of code goes.

### How anyone would observe that it works

| # | Observation | How it's checked |
|---|---|---|
| O1 | After the documented one-time setup, the launch command opens a desktop window titled "MILES" showing the shell, and the shell shows the backend's status and version. | Manual check on the owner's Windows machine (can't run in CI). Automated tests cover the pieces around it: the launcher's server start/stop and readiness wait with the window call stubbed, and the shell's health fetch. |
| O2 | The headless run command serves the same shell at `http://127.0.0.1:<port>/` and `GET /api/health` returns 200 JSON. | pytest against the app; manual browser check. |
| O3 | Starting the app with no database creates the file at the default path under `private/` (creating the directory if needed), and the database reports the head Alembic revision. Starting it again changes nothing. | pytest with the data directory redirected to a temp dir. |
| O4 | Setting `MILES_DB_PATH` moves the database. With no `.env` at all, the app starts on defaults. | pytest. |
| O5 | A model that subclasses the base model gets an id and created/updated timestamps, and the updated timestamp advances on change. | pytest with a test-only model. |
| O6 | The backend starts and serves `/api` when the frontend build output is missing, and `/` then explains how to build the UI. Unknown `/api/...` paths return a JSON 404, never the UI. | pytest. |
| O7 | The shell renders the MILES name, a navigation with the Home section, and the Home section's backend status (including a clear error state when the backend can't be reached). | vitest. |
| O8 | A PR runs the CI workflow, and backend lint, backend tests, frontend typecheck, frontend tests and frontend build all pass. | The epic's own PRs. |
| O9 | `requirements.txt` is gone, `pyproject.toml` and `uv.lock` exist, README "Local setup" matches the real commands, and `docs/architecture.md` describes the pieces. | Review. |
| O10 | No test reads the real `.env` or writes inside the real `private/`. | Test isolation fixture plus review. |

## 2. Codebase context and integration points

**This is a greenfield repo.** Apart from `.claude/` and a few docs, there is no application code. No Python package, `pyproject.toml`, `frontend/`, tests, `.github/`, `.env.example` or `docs/architecture.md` exists. Every integration point below is either a file the epic replaces or extends, or an existing convention it has to respect.

### 2.1 Tracked files today (`git ls-files`)

| Path | What it is | Relevance to ML-01 |
|---|---|---|
| `requirements.txt` | Empty (0 bytes). | Issue says to replace it with a `uv`-managed `pyproject.toml`. `README.md` "Local setup" still tells users to `uv pip install -r requirements.txt`. |
| `.python-version` | Contains `3.15` with **no trailing newline**. | `uv` reads it to pick the interpreter. CI setup has to honour it. |
| `.gitattributes` | Only `*.sh text eol=lf`. | Has no rules for `.py`, `.ts`, `.json`, lockfiles or `.yml`. Windows checkout, so line endings could churn (see §6). |
| `.gitignore` | Ignores `.venv/`, `venv/`, `env/`, `__pycache__/`, `*.py[cod]`, `.pytest_cache/`, `.mypy_cache/`, `.ruff_cache/`, `.env`, `.env.*` (re-includes `!.env.example`), `private/`, `.claude/settings.local.json`, `.claude/state/`, `state/`, editor/OS files. | Already ready for `.env.example`. It does **not** ignore `node_modules/`, `frontend/dist/` (or any Vite build output), `*.db`/`*.sqlite`, coverage output or `.venv` lockfile artefacts. Note the bare `state/` pattern: it ignores *any* directory named `state` anywhere in the tree, including e.g. `backend/.../state/` or `frontend/src/state/`. |
| `README.md` | Product blurb, dev pipeline docs, and a "Local setup" section (only `jq` for the merge guard, plus `uv venv --python 3.15 .venv` / `uv pip install -r requirements.txt`). | The issue requires the local-setup section to be updated. The pipeline sections must stay accurate. |
| `CLAUDE.md` | Agent rules: approved stack, hard rules (private data, deterministic rules, build only what's stated, single user, no sync, don't touch `.claude/`). | Binding constraints. Says "don't couple core logic to the desktop window" (ML-14/ML-15 reuse the same HTTP API). |
| `plan/MASTER_PLAN.md` | Vision, principles, stack, epic table, launch order, decisions log. **Has an uncommitted human edit in the main working tree.** | Read-only for this epic. The ML-01 row says "Ready". Updating it is not in the issue's scope. |
| `docs/setup/calendar-credentials.md` | Owner setup for ML-07. Fixes the secret locations `private/secrets/google_oauth_client.json`, `private/secrets/google_token.json`, and `.env` keys `ICLOUD_USERNAME`, `ICLOUD_APP_PASSWORD`. Ends with "If either set of credentials is missing, MILES disables that provider with a clear message and keeps running." | Establishes the existing convention: `.env` at the **repo root**, secrets under `private/secrets/`. ML-01's config loader and `.env.example` set the pattern ML-07 will add keys to. |
| `.claude/**` | Dev pipeline (skills, reviewer agent, `guard-merge.sh` hook, `settings.json`). | Must not be modified (CLAUDE.md rule 6). It constrains how the epic's tasks are executed and verified (see §6). |

Untracked/ignored on disk: `private/` holds `SYSTEMS_INVENTORY.md`, `notes/` (many `NotesExport-*.txt`, `2026-master-system.txt`) and `systems/`. `.claude/state/` holds the per-session stage markers.

### 2.2 Planned integration points named by the issue (none exist yet)

- **Python backend package + `pyproject.toml` (uv).** No package name, layout (`src/` vs flat) or entry points exist. Nothing to conform to except `.python-version` (3.15) and CLAUDE.md's stack list (FastAPI, SQLModel, Alembic, pywebview; later faster-whisper and the Anthropic SDK, both out of scope here).
- **`frontend/`** React + TypeScript (Vite) app. No `package.json`, lockfile or Node version pin in the repo. Local toolchain: Node v26.12.1, npm 11.20.0.
- **FastAPI app** serving the JSON API and the built UI (static files from the Vite build output). Later epics add routers: ML-02 systems CRUD plus a "rotation advance" action (#3), ML-05 tasks (#6), ML-07 calendar (#5), ML-16 MILES v0 (#17). ML-14 (iPhone/PWA) and ML-15 (always-on box) reuse the same HTTP API unchanged, so the API must not depend on the desktop window.
- **Dev run command + pywebview launcher.** "One command opens the MILES desktop window showing the shell, backed by the API" (Done when).
- **SQLite via SQLModel + Alembic.** Base model conventions: ids and created/updated timestamps. DB file under `private/` by default, overridable by env var, created on first run. Downstream epics build their models on these conventions: ML-02 needs versioned, typed primitive schemas and stateful cursors, and ML-07 stores events for later rules.
- **Config via `.env` + committed `.env.example`.** Future keys already promised by other issues: `ICLOUD_USERNAME`, `ICLOUD_APP_PASSWORD` (#5, "add the keys with empty values to `.env.example`"), and the Claude API key (#9, #17). ML-01 only needs to set up the mechanism and its own keys (e.g. DB path).
- **App shell UI.** MILES-branded frame and navigation "that later epics add sections to". Future sections already issued: Systems (#3), Tasks (#6), Calendar (#5), MILES chat/voice (#9/#17), Day plan (#18).
- **Tests and quality.** pytest, vitest, ruff, plus GitHub Actions CI on every PR (backend and frontend). `.github/` does not exist. No branch protection or required checks are visible from the repo.
- **Docs.** New `docs/architecture.md`, and the README "Local setup" updated. `docs/` currently holds only `docs/setup/`.

### 2.3 Downstream conventions other issues already assume

- `private/` is the root for all personal data: `private/notes/`, `private/systems/` (runtime-loaded system docs for #17/#18), `private/staging/` (#4 importer output), `private/secrets/` (#5). The DB default location joins this set.
- #4 (ML-03) adds a **CLI command** for the import. That implies the backend package will eventually expose CLI entry points, but ML-01 doesn't have to provide one beyond its run/launch commands.
- #16 (ML-15): "Core logic must already be decoupled from the desktop window (ML-01)." This is an explicit downstream dependency on ML-01's structure.
- The `/autoship` epic flow (README "Large features → epics") ends with a close-out PR that folds this scope into `docs/` and deletes `plan/epics/issue-2-core-platform/`.

### 2.4 Pipeline/verification conventions that apply to every task

- `.claude/skills/execute/SKILL.md`: tests must cover every acceptance criterion, and the suite and linter must be run locally before handoff. Its `allowed-tools` frontmatter is `Bash(git *, gh *, npm *, pytest *, python *)`.
- `.claude/agents/reviewer.md`: request changes immediately if CI (tests **and** lint) is red, and approve only when CI is green.
- Per-issue git worktrees at `../<repo>-<slug>` (README). `.env` and `private/` are gitignored, so they **do not exist in a fresh worktree**.

## 3. Technical concept

This section describes the finished state. It doesn't order the work. Names marked *(suggested)* may be changed by a task plan as long as the contract holds. Everything else is a contract that other parts or later epics rely on.

### 3.1 Shape of the repo

```
pyproject.toml, uv.lock        Python project: the `miles` package, dependencies, ruff and pytest config
alembic.ini                    Developer-facing Alembic CLI config (points at the package's migrations)
package.json                   Root task runner: scripts only, no dependencies (see 3.9)
.node-version                  Node major version pin, read by CI
.env.example                   Committed template for .env
src/miles/                     Backend package
  config                       Settings loaded from environment and .env
  db                           Engine, session, base model, migration runner
  migrations/                  Alembic environment and revisions (inside the package)
  api                          FastAPI app factory, /api routers, static UI serving
  cli / desktop                Entry points: headless server and pywebview launcher
tests/                         pytest suite (synthetic data only)
frontend/                      Vite + React + TypeScript app, own package.json and package-lock.json
  src/                         Shell, section registry, API client, tests
  dist/                        Build output (gitignored), served by the backend
.github/workflows/ci.yml       CI
docs/architecture.md           How the pieces fit
```

`requirements.txt` is deleted. The Python package is named `miles` and uses a `src/` layout, so tests always run against the installed package and never import by accident from the repo root.

### 3.2 Components and data flow

```
              ┌──────────────────────── one Python process ────────────────────────┐
 pywebview    │  desktop launcher ──starts──▶ HTTP server (uvicorn)                │
 window  ◀────┼── opens URL                     │                                  │
              │                                 ▼                                  │
 browser ◀────┼───────────────────────▶ FastAPI app (create_app(settings))         │
 tab          │                          ├─ /api/*   JSON routers ──▶ session ──▶ SQLite
              │                          └─ /*       built UI from frontend/dist   │
              │                          startup: ensure DB dir, migrate to head   │
              └────────────────────────────────────────────────────────────────────┘
```

The dependency direction is strict: `config` ← `db` ← `api` ← entry points. Nothing in `config`, `db` or `api` imports the desktop launcher or pywebview. The app is fully usable through the headless entry point alone. This is the separation that ML-14 and ML-15 depend on.

### 3.3 Configuration

- One settings object, built from environment variables with an optional `.env` file at the repo root. Environment variables win over `.env`. A missing `.env` is normal and all settings have defaults.
- ML-01 defines exactly two settings:

  | Key | Default | Meaning |
  |---|---|---|
  | `MILES_DB_PATH` | `private/miles.db` | SQLite file. A relative path resolves against the repo root, not the current directory. |
  | `MILES_PORT` | `8765` | Local port for the HTTP server. |

- Later epics add their own keys to the same settings object and to `.env.example`. ML-01 adds no keys for them (no API key, no iCloud keys).
- `.env.example` lists every key with its default and a one-line comment, and contains no real values.
- The settings object is passed in explicitly (`create_app(settings)`, engine factory, launcher). Nothing reads environment variables at import time. This is what lets tests supply isolated settings.
- The repo root is found from the package's own location on disk (the nearest ancestor holding `pyproject.toml`). MILES runs from a source checkout only.

### 3.4 Storage

- **Engine.** One SQLite engine per app, created from `MILES_DB_PATH`. Foreign key enforcement is switched on for every connection. The engine allows use from the server's worker threads.
- **Session.** One session per request, supplied to routes as a FastAPI dependency. Later epics' routes take it the same way.
- **Base model convention.** Every table model subclasses a shared base that provides:

  | Field | Type | Rule |
  |---|---|---|
  | `id` | integer primary key | Assigned by the database. |
  | `created_at` | datetime, UTC | Set once on insert. |
  | `updated_at` | datetime, UTC | Set on insert and on every update. |

  Timestamps are timezone-aware UTC in Python and in API output (ISO 8601 with offset), even though SQLite stores them without a zone. The shared metadata carries a constraint naming convention, so later migrations can alter tables in SQLite's batch mode.
- **Model registry.** One module imports every table model so that Alembic autogenerate sees them. A later epic adds its models there. ML-01 registers none, because it ships no domain tables.
- **Migrations.** Alembic is the only thing that creates or changes schema. `create_all` is never used outside tests of throwaway models. The Alembic environment takes its database URL from the settings object (not from `alembic.ini`), renders in batch mode, and its revision template imports SQLModel's column types. ML-01 ships one baseline revision that creates no tables. Its effect is the `alembic_version` stamp, which is how "migrations run" is observed.
- **First run.** On app startup, before serving requests: create the database file's parent directory if missing, then upgrade to head. This is idempotent. The same function is callable without the HTTP app (tests, later CLI commands).
- **Developer flow.** `alembic revision --autogenerate` and `alembic upgrade head` work from the repo root through `alembic.ini` and use the same settings.

### 3.5 HTTP API

- All JSON routes live under the `/api` prefix. Each feature area contributes one router, and all routers are registered in one place in the app factory.
- ML-01 ships one route:

  `GET /api/health` → `200`
  ```json
  { "status": "ok", "name": "MILES", "version": "0.1.0", "db_revision": "<alembic head id>" }
  ```
  `version` comes from the package metadata (single source: `pyproject.toml`). `db_revision` is read from the database, so the route also proves the database is reachable and migrated.
- Unknown paths under `/api` return FastAPI's JSON 404.
- FastAPI's generated OpenAPI docs stay at their defaults. No custom error envelope, pagination or versioning scheme is defined. Later epics define those when they have a real need.

### 3.6 Serving the UI

- The backend serves the Vite build output from `frontend/dist` at `/`. Any `GET` outside `/api` that doesn't match a built file returns `index.html`, so client-side routes survive a reload.
- If `frontend/dist` is missing, the app still starts. `/api` works, and `/` returns a short plain page that says the UI isn't built and gives the build command. Backend tests therefore never need a frontend build.
- In frontend development, Vite's dev server runs separately with hot reload and proxies `/api` to the backend port. The frontend always calls relative `/api/...` URLs, so the same build works in the desktop window, a browser tab, the Vite proxy, and later on another host (ML-14/ML-15).

### 3.7 Entry points

One console script, `miles`, with two modes:

| Command | What it does |
|---|---|
| `uv run miles` | Desktop mode. Starts the HTTP server on a background thread in the same process, waits until `/api/health` answers, then opens a pywebview window titled "MILES" at the local URL. Closing the window stops the server and the process exits. |
| `uv run miles serve` | Headless mode. Runs the HTTP server in the foreground until interrupted. The UI is reachable in a browser tab. |

- The server binds to `127.0.0.1` only.
- The launcher imports pywebview only inside the function that opens the window. Importing any `miles` module never opens a window and never needs a GUI.
- If the port is already in use, or the server doesn't become ready within a short timeout, the command exits with a clear message instead of opening a blank window.
- The launcher doesn't build the frontend. Building is a setup step (3.9).

Rejected alternatives:

- *Server as a child process of the launcher.* Harder to shut down cleanly on Windows, and gains nothing for a single user.
- *pywebview's built-in server or `file://` loading.* The window would no longer be "backed by the API", and the UI would behave differently from the browser and the later phone client.
- *Separate console scripts per mode.* One script with modes leaves an obvious place for the import command ML-03 will add, without ML-01 building anything for it.

### 3.8 Frontend shell

- **Stack.** Vite, React, TypeScript in strict mode, vitest with Testing Library in a simulated DOM, React Router for client-side routes. Styling is plain CSS with a small set of CSS custom properties (colours, spacing, type). No component library or CSS framework.
- **Frame.** A persistent layout: the MILES wordmark (text, no image asset), a navigation list, and a content area. The document title is "MILES".
- **Section registry.** One typed list is the single source for both the navigation and the routes. Each entry has an `id`, a `label`, a `path` and the component to render. A later epic adds a section by adding one entry. ML-01 registers one section, Home. It does not add placeholders for Systems, Tasks, Calendar or chat.
- **Home section.** Calls `GET /api/health` on load and shows three states: loading, connected (name, version, database revision), and a clear error when the backend can't be reached.
- **API client.** One small typed wrapper around `fetch` that prefixes `/api`, parses JSON and raises a typed error on a non-2xx response. Later epics' calls go through it. Response types are written by hand in ML-01 (there's one).
- **Unknown routes** render a simple not-found message inside the frame.

### 3.9 Commands, checks and CI

The root `package.json` holds scripts and no dependencies. It is the single task runner for both halves, and exists for two reasons: local checks and CI run the same commands, and the pipeline's execute agent is allowed to run `npm` but not `uv` (§6 hazard 1), so `npm run <script>` is how unattended tasks reach `uv`.

| Script *(suggested names)* | Runs |
|---|---|
| `npm run setup` | `uv sync` and `npm ci` in `frontend/` |
| `npm run build` | The frontend production build into `frontend/dist` |
| `npm run lint` | `ruff check` and `ruff format --check` on the backend, TypeScript typecheck on the frontend |
| `npm run test` | pytest and a single vitest run |
| `npm run check` | lint, test and build: everything CI runs |
| `npm run dev:ui` | Vite dev server with the `/api` proxy |

Documented first-time flow: `npm run setup`, `npm run build`, then `uv run miles`.

**Quality tools.** Ruff is both linter and formatter for Python, configured in `pyproject.toml`. pytest is configured there too. The frontend's static check is the TypeScript compiler with no emit. ESLint and Prettier aren't added.

**Test isolation.** A suite-wide pytest fixture gives every test settings that point at a temp directory and ignore any `.env` file. A test that wants the default path asserts on the resolved value without opening it. The window-opening call is stubbed in launcher tests.

**CI.** One workflow, `.github/workflows/ci.yml`, triggered on every pull request and on pushes to `main`. Two independent jobs on `ubuntu-latest`:

- *backend*: install uv, let it provision the Python version from `.python-version`, `uv sync --locked`, ruff check, ruff format check, pytest.
- *frontend*: set up Node from `.node-version`, `npm ci` in `frontend/`, typecheck, vitest, production build.

Both installs fail if a lockfile is out of date. Dependency caches are keyed on the lockfiles. The workflow needs no secrets and has read-only permissions. Neither job depends on the other's output.

### 3.10 Repo hygiene that the design relies on

- `.gitignore` gains `node_modules/`, `frontend/dist/`, SQLite files and their journal/WAL companions, and test coverage output. The existing bare `state/` rule is left alone, and `docs/architecture.md` records that no source directory may be named `state`.
- `.gitattributes` normalises text files to LF, so formatting checks give the same answer on the Windows dev machine and Linux CI.
- `uv.lock` and `frontend/package-lock.json` are committed. Only a task that changes dependencies regenerates a lockfile.

### 3.11 Documentation

- `docs/architecture.md`: the component diagram and dependency rule from 3.2, where each kind of code goes, the conventions later epics must follow (base model, model registry, migrations, `/api` routers, settings keys, section registry, API client, test isolation), the commands, and the `state` directory naming hazard.
- README "Local setup": prerequisites (uv, Node, `jq` for the merge guard, kept as is), the first-time flow, the two run modes, the check commands, and how `.env` works. The pipeline sections of the README aren't changed.

### 3.12 Contracts later epics can rely on

1. Subclass the base model, import the model in the registry, generate an Alembic revision. Never call `create_all`.
2. Expose a router and register it in the app factory under `/api`. Take the session as a dependency.
3. Add settings as new fields on the settings object and new lines in `.env.example`.
4. Add a UI section as one registry entry. Call the backend only through the API client with relative `/api` paths.
5. Never import the desktop launcher or pywebview from core code.
6. Tests get isolated settings from the shared fixture and use synthetic data only.
7. `npm run check` locally means the same as CI.

## 4. Non-functional requirements

- **Privacy.** No personal data, real system definitions or credentials in the repo, fixtures, CI logs or docs. The default database path is under gitignored `private/`. Tests never read the real `.env` and never write under the real `private/`.
- **Local only.** The server binds to `127.0.0.1`. There is no auth, so it must not listen on other interfaces in this epic. The app makes no outbound network calls at runtime.
- **Decoupling.** The backend runs, migrates and serves the UI with pywebview absent from the import path. Core modules never import the launcher.
- **Robust startup.** Works with no `.env`, no `private/` directory and no `frontend/dist` (fresh clone or fresh worktree). Startup is idempotent. Failures (port in use, unwritable database path) give a clear message and a non-zero exit.
- **Platform.** The app must run on the owner's Windows 11 machine with Python 3.15. Backend tests and frontend checks must also pass on Linux (CI). Path handling uses no hard-coded separators.
- **Determinism.** Both lockfiles are committed and CI installs from them without re-resolving. The Python and Node versions are pinned by files in the repo.
- **Cost.** CI uses only free GitHub-hosted runners, needs no secrets or paid services, and a full run should finish within about five minutes. No new paid dependency.
- **Performance.** From launch command to a visible shell in a few seconds on the owner's machine. No further targets, since there are no features to measure.
- **Maintainability.** Ruff clean, TypeScript strict, and every acceptance observation in §1 that can be automated has a test. Each convention in 3.12 is exercised by at least one test, so a later epic that breaks it sees a failure.
- **Accessibility.** The shell uses semantic landmarks (`header`, `nav`, `main`), the navigation is keyboard-operable, the current section is marked for assistive technology, and text meets normal contrast.
- **Naming.** The product is called MILES in the window title, document title, shell, API `name` field, package name and docs.

## 5. Out of scope

- Any domain feature or domain table: systems and rules (ML-02), imports (ML-03), tasks (ML-05), calendar (ML-07), AI or voice (ML-09, ML-16), day plan.
- Placeholder navigation entries, routes, models or settings for those features. This includes the Claude API key and the iCloud keys in `.env.example`: the epics that use them add them.
- An import CLI command or any CLI beyond the two run modes.
- Auth, multiple users, listening on non-loopback interfaces, HTTPS.
- Mobile/PWA work (ML-14) and always-on hosting (ML-15). ML-01 only keeps the separation they need.
- Packaging MILES as an installer or single executable, auto-update, a tray icon, start-on-login, and global hotkeys.
- Background jobs or a scheduler.
- Logging infrastructure beyond the server's default output, metrics, error reporting services.
- A UI component library, theming options, dark mode toggle, logo or icon artwork.
- ESLint, Prettier, mypy/pyright, coverage thresholds, pre-commit hooks, end-to-end browser tests.
- A Windows CI job, or any automated test that opens a real desktop window.
- Generated TypeScript types from OpenAPI.
- Database backup, export or encryption.
- Changes to `.claude/`, to `plan/MASTER_PLAN.md`, or to the pipeline sections of the README. Branch protection and required-check settings on GitHub (a repo setting the owner controls).

## 6. Risks and hazards

1. **Execute agent tool allow-list doesn't include `uv` or `npx`.** `.claude/skills/execute/SKILL.md` allows only `git`, `gh`, `npm`, `pytest` and `python` in Bash. The stack mandates `uv` (CLAUDE.md), and `python` isn't on PATH on this machine (it resolves to the Microsoft Store stub). Python 3.15.1 is installed only via uv (`~/.local/bin/python3.15.exe`, `%APPDATA%\uv\python\...`). Tasks that need `uv sync`/`uv run`/`uv lock` may hit permission prompts or be blocked in unattended runs. `.claude/` must not be changed as product work (CLAUDE.md rule 6), so this has to be designed around (e.g. invoking tools via `npm` scripts or an activated venv), not fixed in the pipeline.
2. **Python 3.15 is very new.** Wheel availability is the risk. pywebview's Windows backend (pythonnet / WebView2 via `clr`), pydantic-core, SQLAlchemy's C extensions and later faster-whisper/ctranslate2 may not ship cp315 wheels, or may need source builds. GitHub Actions `setup-python` / `astral-sh/setup-uv` must be able to provision 3.15. `.python-version` pins `3.15` without a patch version.
3. **pywebview in CI and tests.** CI runners are headless. Linux runners lack a GUI backend (GTK/Qt) by default, and Windows needs WebView2. The launcher can't easily be exercised in CI. The "one command opens the desktop window" criterion is only partly machine-verifiable, so the launcher must stay thin and importable without opening a window.
4. **Coupling hazard (ML-14/ML-15).** If app startup, DB init or config live inside the pywebview launcher, the always-on box and PWA can't reuse them. #16 explicitly depends on this separation.
5. **First-run DB creation vs Alembic.** "Created on first run" plus "migrations run" can conflict if tables are made via `SQLModel.metadata.create_all` rather than Alembic. Alembic with SQLite needs batch mode for ALTERs in later epics. SQLModel autogenerate needs `sqlmodel.sql.sqltypes` imports in migration templates. The default DB path under gitignored `private/` must have its parent dir created, and must never resolve inside a tracked path.
6. **Tests must never touch real data.** The default DB path points into `private/`, which on the owner's machine holds real personal data (`private/notes/`, `private/systems/`). Tests must override the DB location (temp dir / in-memory) and must not read the real `.env`. Fixtures must be synthetic (CLAUDE.md rule 1).
7. **Fresh worktrees lack `.env` and `private/`.** Each `/autoship` task runs in `../<repo>-<slug>`. Code and tests must work with no `.env` (sane defaults) and must create `private/` (or the configured dir) on demand.
8. **`.gitignore` gaps.** `node_modules/`, the Vite build output (`frontend/dist/` or wherever it lands), SQLite files (`*.db`, `*-journal`, `*-wal`) outside `private/`, and coverage output aren't ignored. The bare `state/` rule silently ignores any directory named `state` (a common frontend folder name), which would make files vanish from commits.
9. **Line endings on Windows.** `.gitattributes` normalises only `*.sh`. Python, TS, YAML and lockfiles may get CRLF churn between the Windows dev box and Linux CI. Ruff/prettier formatting checks can fail in CI on content that passes locally.
10. **Built UI served by the backend.** If FastAPI serves `frontend/dist` and that directory doesn't exist (fresh clone, CI backend job, tests), static mounting can crash at startup. Coupling the backend tests to a frontend build would slow and entangle CI. SPA client-side routes also need a fallback that doesn't shadow `/api` paths.
11. **No CI exists, and every later plan requires "CI green".** The reviewer agent declines on red CI. CI is effectively a prerequisite for every other task in this epic and every downstream epic. Until it exists, "CI green" can't be satisfied. The workflow must trigger on `pull_request` against `main` (base branch) and run within free GitHub Actions limits (public repo, cost-conscious principle).
12. **Lockfiles and determinism.** `uv.lock` and `package-lock.json` are both new. Unattended agents across parallel worktrees may regenerate them differently and cause merge conflicts between concurrent tasks (`/autoship-parallel` waves).
13. **Concurrent epic tasks touching shared files.** `README.md`, `.gitignore`, `pyproject.toml`, `frontend/package.json` and the CI workflow are touched by most tasks. Parallel waves risk conflicts.
14. **README must stay accurate for the pipeline.** The README mixes pipeline docs (which `.claude/` behaviour depends on humans reading) and local setup. Only "Local setup" is in scope. The `jq` requirement for the merge guard must be kept.
15. **Uncommitted human edit to `plan/MASTER_PLAN.md`** in the main working tree. No task may modify, stage or commit it.
16. **Build-only-what-is-stated pressure.** Downstream needs (CLI entry points for #4, API key config for #9/#17, calendar `.env` keys for #5, scheduler/background jobs for #5/#14) could tempt the epic into speculative scaffolding that CLAUDE.md rule 3 forbids.
17. **No tests or CI exist to catch regressions**, so the first tasks have no safety net. Each task has to bring its own tests.

Added by the define-done pass (risks the design in §3 introduces):

18. **Dependency resolution on 3.15 was checked, installation was not.** `uv pip compile` for Python 3.15 on Windows resolved fastapi, uvicorn, sqlmodel, alembic, pydantic-settings, ruff, pytest, httpx and pywebview 6.2.1 (with pythonnet 3.2.1 and clr-loader) on 2026-12-05. pywebview's `proxy_tools` and `bottle` dependencies are source-only (pure Python). Nobody has yet installed pythonnet on 3.15 or opened a WebView2 window with it. If that fails at runtime, the desktop mode is blocked while headless mode still works. That is a stop-and-ask for the owner, not something to work around with another GUI library.
19. **pywebview installs differently per platform.** On Linux (CI) it installs without a GUI backend, which is fine only because the launcher imports it lazily and tests stub the window call. A top-level `import webview` anywhere would break CI. `uv.lock` must be a universal lock that covers both Windows and Linux.
20. **Root `package.json` as task runner.** It works around hazard 1, but it is unusual for a Python-first repo, and nothing proves the unattended execute agent's `npm run` → `uv` path is free of permission prompts until the first task tries it. If `uv` isn't reachable that way, tasks stall. `npm` on Windows runs scripts through `cmd.exe`, so scripts must avoid POSIX-only syntax (`&&` is fine; inline env vars, `rm`, globs aren't).
21. **Server on a background thread.** uvicorn installs signal handlers only on the main thread, and pywebview needs the main thread for the window. Shutdown has to be requested explicitly when the window closes, or the process hangs or leaves the port bound. This is the least testable part of the epic.
22. **Fixed default port.** `8765` may already be taken on the owner's machine. The design fails with a clear message rather than picking a free port, because a stable address is what the browser tab and the later phone client need.
23. **Migrations run automatically on startup.** A bad revision in a later epic would be applied to the owner's real database on the next launch, with no backup step (backup is out of scope). Later epics that write destructive migrations need to know this. `docs/architecture.md` must say so.
24. **Repo-root discovery ties MILES to a source checkout.** Resolving the default `private/miles.db` from the nearest `pyproject.toml` breaks if the package is ever installed elsewhere (possible on the ML-15 box). In a git worktree it resolves to the worktree, so a task run that starts the app creates a `private/miles.db` inside that worktree. It is gitignored, but it is not the owner's real database.
25. **An empty baseline migration** proves the Alembic wiring but not autogenerate against real models. The first epic with a table (ML-02) is the first real test of the revision template and batch mode.
26. **SPA fallback can mask mistakes.** A mistyped non-API URL returns the shell with status 200. The `/api` prefix must be excluded from the fallback and tested, or API typos would return HTML to the frontend.
27. **No frontend linter.** With only the TypeScript compiler, React-specific mistakes (hook dependency errors and similar) aren't caught statically. This was chosen to stay within the tools the issue names (see §7).
28. **CI on Linux only.** Windows-specific failures (path handling, WebView2, file locking on the SQLite file during tests) surface only on the owner's machine. Temp-dir database fixtures must dispose the engine before cleanup, or Windows fails to delete the file.
29. **Manual acceptance step.** O1 (the window really opens) can't be verified by CI or by the reviewer agent. Someone has to run `uv run miles` on the Windows machine before the epic is closed.

## 7. Assumptions and open questions

- ASSUMED: The `.claude/` pipeline (including the execute skill's Bash allow-list lacking `uv`) is treated as fixed, and its friction is recorded as a hazard rather than changed (because CLAUDE.md rule 6 forbids modifying the pipeline as part of product work).

- ASSUMED: The shell makes one real call to the backend, `GET /api/health`, and shows the result (because that makes "backed by the API" testable without a domain feature; carried over from triage).
- ASSUMED: The Python package is named `miles`, uses a `src/` layout, and `pyproject.toml` sits at the repo root (because CLAUDE.md says to use the MILES name in code, and a `src/` layout stops tests importing from the working directory by accident).
- ASSUMED: `requirements.txt` is deleted, not kept as an export of the lockfile (because the issue says to replace it and `uv.lock` is the single source).
- ASSUMED: "One command opens the MILES desktop window" means one command after a documented one-time setup (`npm run setup`, `npm run build`), and the launcher doesn't build the frontend itself (because installing dependencies and building are unavoidable on a fresh clone, and making the Python launcher call npm would couple the backend to the Node toolchain).
- ASSUMED: The entry point is one console script, `miles`, where `uv run miles` opens the desktop window and `uv run miles serve` runs headless (because the issue asks for both a dev run command and a pywebview launcher, and the done-when makes the window the primary path).
- ASSUMED: The desktop launcher runs the server on a thread in the same process and points pywebview at the local HTTP URL (because the window must be "backed by the API" and behave the same as a browser tab).
- ASSUMED: The server binds to `127.0.0.1` only, with no host setting (because auth is out of scope and the app is single-user and local-first; ML-15 can add a host setting when it needs one).
- ASSUMED: ML-01 defines only two settings, `MILES_DB_PATH` (default `private/miles.db`) and `MILES_PORT` (default `8765`), and `.env.example` holds only those (because of "build only what is stated"; the epics that need the Claude and iCloud keys add them).
- ASSUMED: `.env` is read from the repo root and relative paths resolve against the repo root, found from the package's location (because `docs/setup/calendar-credentials.md` already puts `.env` at the repo root and MILES runs from a source checkout).
- ASSUMED: Settings are loaded with `pydantic-settings` (because it is the standard companion to FastAPI/Pydantic for `.env` config and is a small free library, not a framework or service). **Flag for review** as an addition not named in the stack list.
- ASSUMED: Base model ids are database-assigned integers, not UUIDs (because there is one user, one database and no sync, so globally unique ids buy nothing).
- ASSUMED: `created_at` and `updated_at` are UTC, maintained by the application layer, and timezone-aware in Python and API output (because SQLite has no timezone type and later calendar and rule epics need unambiguous times).
- ASSUMED: Migrations are applied automatically to head on every app startup (because the issue says the DB "is created on first run" and "migrations run", and a single user shouldn't need a manual migrate step).
- ASSUMED: The baseline Alembic revision creates no tables, and "migrations run" is shown by the `alembic_version` stamp reported in `/api/health` (because any real table would be a domain feature, which is out of scope; the base model is tested with a test-only model).
- ASSUMED: Foreign key enforcement is turned on for every SQLite connection (because it is off by default in SQLite and turning it on after later epics have data is risky).
- ASSUMED: When `frontend/dist` is missing, the backend still starts and `/` returns a plain "UI not built" page (because backend tests and the CI backend job must not depend on a frontend build).
- ASSUMED: The shell registers only a Home section and has no placeholder entries for future sections (because of "build only what is stated"; the section registry is the extension point).
- ASSUMED: Client-side routing uses React Router (because the navigation needs real URLs that later sections extend, and it is the standard free library for React). **Flag for review** as an addition not named in the stack list.
- ASSUMED: vitest uses Testing Library and a simulated DOM (because rendering the shell in a test needs both, and they are dev-only test dependencies).
- ASSUMED: Styling is plain CSS with custom properties and a text wordmark, with no component library, CSS framework or logo asset (because none is in the approved stack and no brand artwork exists).
- ASSUMED: "Lint" means ruff check plus ruff format check for Python and a TypeScript no-emit typecheck for the frontend; ESLint and Prettier aren't added (because the issue names only pytest, vitest and ruff). **Flag for review:** the owner may want ESLint.
- ASSUMED: A root `package.json` with scripts and no dependencies is the task runner for both halves (because the execute agent may run `npm` but not `uv`, `.claude/` can't be changed, and it makes local checks and CI identical).
- ASSUMED: CI runs on `ubuntu-latest` only, on every pull request and on pushes to `main`, as two jobs (because Linux runners are the cheapest and fastest, the window can't be tested on any headless runner, and the issue asks for backend and frontend checks on every PR).
- ASSUMED: The CI frontend job also runs the production build (because a build failure would break the served UI and wouldn't be caught by vitest).
- ASSUMED: The Node version is pinned to major 26 in a root `.node-version` file (because that is the version installed locally and CI needs a pin).
- ASSUMED: The default port is `8765` and a port clash is an error, not a trigger to pick another port (because a stable address is needed for the browser tab and later clients).
- ASSUMED: `.gitignore` and `.gitattributes` are updated as part of this epic, and the bare `state/` ignore rule is left unchanged (because the new build outputs must be ignored and line endings normalised, while the `state/` rule protects the pipeline's state folders).
- ASSUMED: `plan/MASTER_PLAN.md` isn't updated by this epic (because the issue doesn't ask for it and the file has an uncommitted human edit).
- ASSUMED: The desktop window opening is accepted by a manual check on the owner's Windows machine (because no CI runner or reviewer agent can open a WebView2 window).
- ASSUMED: If pywebview or pythonnet fails to install or run on Python 3.15, work stops and the owner is asked, and no other GUI library or Python version is substituted (because the stack is approved and changing it needs the owner's decision).

### Open questions for the owner (not blocking; each has an assumption above)

1. Are `pydantic-settings` and React Router acceptable additions to the approved stack?
2. Is a TypeScript typecheck enough as the frontend's "lint", or should ESLint be added?
3. Is a root `package.json` acceptable as the task runner, given the pipeline's allow-list?
