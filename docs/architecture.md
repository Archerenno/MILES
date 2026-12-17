# MILES architecture

How the core platform's parts fit together, where new code goes, and the rules every later epic follows. It describes the code on `main`. The fine detail lives in the README's ["Backend conventions"](../README.md#backend-conventions) and ["Frontend conventions"](../README.md#frontend-conventions); this page states each rule briefly and links there.

## Components

MILES is one Python process.

```text
 uv run miles                          uv run miles serve
      │                                        │
      └──────────────┬─────────────────────────┘
                     ▼
 miles.cli      checks the settings, binds the port (miles.server.bind_socket),
                migrates the database, builds the server (miles.server.build_server)
                     │
      ┌──────────────┴───────────────┐
      ▼                              ▼
 miles.desktop.run              server.run() in the foreground
 server on a background thread, until Ctrl+C
 pywebview window on the main thread
      │                              │
      └──────────────┬───────────────┘
                     ▼
 uvicorn on 127.0.0.1:<MILES_PORT>
                     │
                     ▼
 miles.api.create_app(settings)       on start: migrate to head, open the one engine
      ├── /api/*          JSON routers → SessionDep → miles.db → SQLite (MILES_DB_PATH)
      └── any other GET   the built UI in frontend/dist (miles.api.ui)
                     ▲
      ┌──────────────┴───────────────┐
 pywebview window                browser tab
```

The window and a browser tab are two clients of the same HTTP server. Neither has anything the other lacks, apart from the window's limits listed in the README's "Desktop window" bullets.

## Dependency rule

Imports run one way only: `miles.config` ← `miles.db` ← `miles.ai` ← `miles.api` ← `miles.server` ← `miles.cli`. Here `miles.ai` stands for the service layer, which holds logic that is neither storage nor HTTP; it is the layer's first package. A service package imports only `miles.config`, `miles.db` and itself, and `miles.api` imports the service packages listed in `tests/test_api_imports.py`.

| Module | May import from MILES | Enforced by |
|---|---|---|
| `miles.config` | nothing | |
| `miles.db` | `miles.config` | `tests/test_db_imports.py` |
| `miles.ai` | `miles.config`, `miles.db`; never `fastapi`, `starlette` or `webview` | `tests/test_ai_imports.py` |
| `miles.api` | `miles.config`, `miles.db`, `miles.ai`, `miles.__version__` | `tests/test_api_imports.py` |
| `miles.server` | `miles.api`, `miles.config`; never prints or exits | |
| `miles.desktop` | nothing; it's handed the server and socket, and never prints or exits | |
| `miles.cli` | everything above; imports `miles.desktop` only inside the window command | |

Only `miles.desktop.open_window` imports `webview`, and only inside the function (`tests/test_no_toplevel_webview.py`). Core code never imports `miles.desktop`, `miles.cli` or `webview`.

Why: the same HTTP API must run with no window, for the phone app (ML-14) and the always-on box (ML-15).

`miles.extract` (ML-03) sits outside this chain. It's a one-off import package; see [`docs/extract-package.md`](extract-package.md).

## Where code goes

| Kind of code | Place |
|---|---|
| A setting | a field on `Settings` in `src/miles/config.py`, plus a line in `.env.example` |
| A table model | a module that subclasses `MilesModel`, imported in `src/miles/db/models.py` |
| Engine and sessions | `src/miles/db/engine.py`, `src/miles/db/session.py` |
| A migration | `src/miles/migrations/versions/`; the runner is `src/miles/db/migrate.py` |
| Logic that isn't storage or HTTP (a service) | a service package such as `src/miles/ai/`, with its own guard test copied from `tests/test_ai_imports.py` |
| API routes | a module under `src/miles/api/` exposing an `APIRouter`, registered in `src/miles/api/router.py` |
| Shared route dependencies (`SessionDep`, `EngineDep`, `SettingsDep`) | `src/miles/api/deps.py` |
| The API error body and the validation-error handler | `src/miles/api/errors.py` |
| UI serving | `src/miles/api/ui.py` |
| Entry points | `src/miles/cli.py`, `src/miles/server.py`, `src/miles/desktop.py` |
| Backend tests | `tests/`, shared fixtures in `tests/conftest.py` |
| A UI section | a component in `frontend/src/sections/`, plus an entry in `frontend/src/sections/registry.ts` |
| The shell (navigation, not-found page) | `frontend/src/shell/` |
| API calls and response types | `frontend/src/api/` |
| Styles | `frontend/src/styles.css`; the rules are in [`docs/design.md`](design.md) |
| Frontend tests | next to the file, named `*.test.ts` or `*.test.tsx` |
| CI | `.github/workflows/ci.yml` |
| Task runner | the root `package.json` |

## Conventions for later epics

### Tables and the base model

Subclass `MilesModel`, which supplies `id`, `created_at` and `updated_at`. Datetimes are timezone-aware UTC through `UTCDateTime`. A naive datetime is refused, because guessing a zone would hide bugs in calendar and rule code. Constraint names come from `NAMING_CONVENTION`; a `CheckConstraint` needs an explicit name.

- `created_at` is set when the object is built, not when it's saved.
- `updated_at` is updated by the model and by SQLAlchemy's `update()`, but not by hand-written SQL. A data migration that changes rows must set it itself.
- No SQLite tuning beyond foreign keys is set: no WAL mode and no busy timeout.
- Test-only tables use a `test_` prefix and are created with `create_all(tables=[...])`.

### Model registry

Import the module that defines a table in `miles.db.models`, or Alembic's autogenerate won't see it. No table is registered yet.

### Migrations

Alembic is the only thing that creates or changes schema. Never call `create_all` outside tests. For a new revision, run `npm run alembic -- revision --autogenerate -m "..."`, then read the result before committing it. Migrations are online only: `--sql` isn't supported.

> **Warning: migrations run automatically on the configured database at every start (`miles` and `miles serve`), with no backup.** In the main checkout that is the real `private/miles.db`. A failed run changes nothing, because all pending revisions share one transaction. A wrong migration that succeeds can't be undone.

The rest (foreign keys off during migrations, `PRAGMA foreign_key_check`, bound values, `alembic.ini`) is in the "Migrations" and "Writing a migration" bullets of the README's [Backend conventions](../README.md#backend-conventions).

### API routes

Build the app only with `create_app(settings)` from `miles.api`. A feature exposes an `APIRouter` and registers it in `src/miles/api/router.py`, nowhere else, without repeating `/api` in its paths. Routes that use the database take `SessionDep` from `miles.api.deps` and are plain `def`; a route that needs a setting takes `SettingsDep`. Errors use the MILES body from `miles.api.errors` (`{detail, code, errors?}`), and a 422 never repeats what the client sent. FastAPI's `/docs` and `/redoc` pages are off. Sessions never commit by themselves, so a route commits explicitly; that keeps it visible where writes happen. A later epic can add commit-on-success on purpose. Never add a route outside `/api`: those paths belong to the frontend's router. `GET /api/health` is the one route so far. Details: the "API" and "Serving the UI" bullets in [Backend conventions](../README.md#backend-conventions).

### Settings

A new setting is a field on `Settings` plus a line in `.env.example`; a test fails if the two drift. Seven exist: `db_path`, `private_dir`, `port`, `anthropic_api_key`, `ai_monthly_cap_nzd`, `ai_hard_stop` and `ai_nzd_per_usd` (`MILES_DB_PATH`, `MILES_PRIVATE_DIR`, `MILES_PORT`, `MILES_ANTHROPIC_API_KEY`, `MILES_AI_MONTHLY_CAP_NZD`, `MILES_AI_HARD_STOP`, `MILES_AI_NZD_PER_USD`). The key is a pydantic secret and is `None` when unset or blank. A field validator turns a blank or whitespace-only key into `None`; the model-wide `env_ignore_empty` was not used because it would also change how a blank `MILES_PORT=` or `MILES_DB_PATH=` behaves, and misses whitespace-only values. A non-blank key is kept exactly as typed. The cap and the rate are `Decimal` with `gt=0`, not floats, because later tasks multiply money with them; pydantic refuses `NaN` and infinity for `Decimal`. There is no upper limit or decimal-place rule, as the issue gives none. `hide_input_in_errors` is not set: a key can't fail validation, and the CLI prints only each field's message, never `str(error)`, so a raw `ValidationError` shows a rejected cap or rate but never the key. Only entry points call `load_settings()`; everything else takes a `Settings` argument. `MILES_*` environment variables beat the repo root's `.env`, which beats the defaults. Relative paths resolve against the repo root.

MILES must run from a source checkout: the repo root is the nearest folder above the package that holds `pyproject.toml`. So in a git worktree, the default database is that worktree's own `private/miles.db`, not the owner's real one. Details: the "Settings are passed, never global" and "How settings resolve" bullets in [Backend conventions](../README.md#backend-conventions).

### UI sections

One entry in `sections` in `frontend/src/sections/registry.ts` (`id`, `label`, `path`, `component`) adds both the navigation link and the route. Paths match exactly, so a section has no sub-pages yet. Duplicate ids or paths aren't detected. `App` takes an optional `sections` prop, so tests can pass their own list. Look and feel: [`docs/design.md`](design.md).

### API client

Every backend call goes through `apiFetch` in `frontend/src/api/client.ts`, with a path relative to `/api` (for example `"/health"`). A non-2xx status arrives as `ApiError`, which has a `status`. No answer at all arrives as the browser's own `fetch` error. Each response has one hand-written TypeScript type next to its function, as `Health` in `frontend/src/api/health.ts`, and it's kept in step with the backend by hand.

### Test isolation

An autouse fixture in `tests/conftest.py` clears `MILES_*` and `ANTHROPIC_*` variables, points the database and the private folder into `tmp_path`, disables the `.env` lookup, points the UI folder at a missing folder and makes `import webview` fail. Fixtures: `settings`, `engine`, `app`, `client` and `migrations_copy`. Tests use synthetic data only; no fixture file with real data is ever committed. Frontend tests run in vitest with jsdom and globals off. Details: the "Tests never see real data" and "API tests" bullets in [Backend conventions](../README.md#backend-conventions), and "Tests" in [Frontend conventions](../README.md#frontend-conventions).

### Service packages

A service package's import rule is an allow-list: besides `miles.config` and `miles.db` it may import only itself, so not bare `miles`, `miles.__version__` or a sibling service package. An epic that needs one service to call another changes the rule on purpose. Each package gets its own copied guard file rather than a shared parametrised guard. The guard proves itself by writing a forbidden import into a temporary `miles/ai/_tmp.py` under pytest's temporary folder (the `root` argument of `imported_names` in `tests/conftest.py`), never under the real `src/`.

### AI costs

`miles.ai.pricing` prices Claude calls for the two models MILES uses, `claude-haiku-5-5` and `claude-sonnet-5-5`. `cost` prices a finished call from its five token counts (uncached input, 5-minute and 1-hour cache writes, cache reads, output); `worst_case_cost` estimates the most a call could cost before it's sent. Both return whole US and NZ micro-dollars, always rounded up, so spend is never undercounted.

- Prices are `Decimal` values built from strings; no float appears in the module (a test checks). USD per million tokens equals micro-dollars per token, so a cost is a plain sum. Sums run in a private 80-digit decimal context, so the caller's decimal settings don't change the result.
- Haiku charges its long-prompt prices when the prompt (uncached input plus both cache writes plus cache reads) is strictly over 100,000 tokens, and they then apply to the whole request, output included. Sonnet has no long-prompt tier.
- Cache writes cost 1.25x (5 minutes) and 2x (1 hour) the input price; cache reads 0.1x on Haiku and 0.05x on Sonnet.
- NZD is the exact USD figure times the rate, rounded up once. Rounding USD first would overcharge tiny calls.
- The rate must be a finite `Decimal` above zero; floats, ints and strings are refused, and so are negative or non-int token counts. An unknown model raises `UnknownModel`; it is never priced as free.
- The worst case counts one input token per three characters sent, as uncached input, plus the full output limit, and applies Haiku's tier rule.
- `_price` uses `except KeyError, TypeError:` without brackets (PEP 758, Python 3.14+). It is valid on 3.15 and catches both.

## Commands

The first-time flow is in the README's [Local setup](../README.md#local-setup).

| Command | What it does |
|---|---|
| `npm run setup` | `uv sync` (creates `.venv`), then `npm ci` in `frontend/` |
| `npm run build` | builds the UI into `frontend/dist`, which the backend serves |
| `uv run miles` | migrates the database, then opens the MILES window; closing it stops MILES |
| `uv run miles serve` | migrates the database, then runs the server only, until Ctrl+C |
| `npm run check` | lint, then test, then build: the same checks as CI |
| `npm run lint` | ruff check, ruff format check, TypeScript typecheck |
| `npm run test` | pytest, then vitest |
| `npm run format` | applies ruff formatting |
| `npm run dev:ui` | Vite dev server, proxying `/api` to `127.0.0.1:<MILES_PORT>` |
| `npm run alembic -- <args>` | the Alembic CLI, for example `current` or `revision --autogenerate -m "..."` |

CI (`.github/workflows/ci.yml`) has two independent jobs, `backend` and `frontend`. Locally, `npm run …` is the interface; CI calls `uv` and the `frontend/` scripts directly.

The two `miles` commands and `npm run alembic -- upgrade` or `downgrade` act on the configured database.

## Design decisions

Choices made when the core platform was scoped (ML-01, epic #19), with the reasons later work should respect.

- **The window runs the server in the same process.** The server runs on a background thread and pywebview opens the local HTTP address, so the window behaves exactly like a browser tab and the later phone client. Rejected: the server as a child process (harder to stop cleanly on Windows, no gain for one user), and pywebview's built-in server or `file://` loading (the window would no longer be backed by the API).
- **One console script, `miles`, with modes.** A new command belongs as another mode of `miles` rather than a separate script. The one-off import still runs as `python -m miles.extract`; see [`TODO.md`](TODO.md) for adding it as a mode.
- **Local only.** The server binds to `127.0.0.1` and has no login, so it must not listen on other addresses until something adds auth. There is no host setting; the always-on box (ML-15) adds one when it needs it. MILES makes no outbound network calls of its own at runtime.
- **A fixed port.** If `MILES_PORT` is taken, MILES stops with a message instead of picking another port, because the browser tab and later clients need a stable address.
- **Integer ids.** Table ids are integers assigned by SQLite, not UUIDs: there is one user, one database and no sync. See the id-reuse item in [`TODO.md`](TODO.md).
- **Relative `/api` URLs.** The frontend never has a base URL, so one build works in the window, a browser tab, the Vite dev proxy and, later, on another host (ML-14, ML-15).
- **A root `package.json` as the task runner.** It holds scripts only. It exists so that local checks and CI run the same commands, and because the pipeline's execute agent may run `npm` but not `uv`. npm runs scripts through `cmd.exe` on Windows, so scripts may use `&&` but not POSIX-only syntax such as inline environment variables, `rm` or globs.
- **No frontend linter.** The TypeScript compiler is the only static check, so React mistakes such as wrong hook dependencies aren't caught.
- **CI runs on Linux only.** Windows-only failures (paths, WebView2, file locks) show up only on the owner's machine. A test that uses a database in a temporary folder must dispose its engine before the folder is removed, or Windows can't delete the file.
- **Python 3.15 is new.** Before adding a dependency, check that it installs on 3.15 on both Windows and Linux; compiled packages such as ctranslate2 (for faster-whisper) are the likely problems. If a stack dependency fails on 3.15, ask the owner rather than switch library or Python version.

Not part of the core platform, to be added only by an epic that needs it: auth and HTTPS, an installer or single executable, auto-update, a tray icon, start-on-login, global hotkeys, background jobs or a scheduler (nothing runs while MILES is closed), logging beyond the server's output, database backup (ML-21, #40), generated TypeScript types, end-to-end browser tests, a Windows CI job, ESLint, Prettier, a Python type checker, coverage thresholds and pre-commit hooks.

## Hazards

- **No directory may be named `state`, anywhere.** `.gitignore` ignores `state/` at any depth (it's there for the pipeline's `.claude/state/`), so files in such a folder silently never reach a commit. This applies to `src/`, `tests/` and `frontend/` alike.
- `.gitignore` also ignores `*.db`, `*.sqlite`, `*.sqlite3`, `*-journal`, `*-wal`, `*-shm` and `coverage/` anywhere.
- Migrations run at every start, with no backup. See [Migrations](#migrations).
- `<MILES_PRIVATE_DIR>/webview` is deleted when the window closes, so never keep anything there. See the "Desktop window" bullet in [Backend conventions](../README.md#backend-conventions).
- **Claude prices go stale.** They are written in `src/miles/ai/pricing.py`, and `PRICES_AS_OF` records the day they were checked (2026-12-17). Nothing checks them. If Anthropic raised its prices, MILES would undercount spend and could pass the monthly cap unnoticed until someone edits the table.
- **The worst-case estimate can be too low for unusual text.** One token per three characters is generous for English prose, but text that is mostly digits, symbols or non-Latin script can use more tokens. A budget check could then let through a call that goes slightly over the cap.
- **Never run `miles`, `miles serve` or Alembic's `upgrade` or `downgrade` in the main checkout just to try something** without first setting `MILES_DB_PATH` and `MILES_PRIVATE_DIR` to a temporary location.
