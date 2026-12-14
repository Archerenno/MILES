# T5: FastAPI app factory, `/api` router registration, `GET /api/health` and migrate-on-startup

Issue: #24. Epic: #19 (ML-01 core platform), task T5. Depends on #23 (merged as PR #77).
Scope: `plan/epics/issue-2-core-platform/scope.md` §3.2, §3.5, §3.12 items 2 and 5, §4 (Decoupling, Robust startup), §6 hazards 4 and 23.

## Problem statement

MILES has settings (`miles.config`), an engine and session provider (`miles.db`) and a migration runner (`miles.db.migrate`), but no HTTP application. The frontend already calls `GET /api/health` through the Vite dev proxy and shows "Can't reach the backend", because nothing answers. Every later epic needs one place to register its routes and one way to get a database session in a route.

This task adds the `miles.api` package: an app factory that migrates the database before serving, the single `/api` registration point, the session dependency and the health route. It doesn't add a way to run a server (T7, #26) or serve the built UI (T6, #25).

## Requirements

### Functional

1. `miles.api.create_app(settings: Settings) -> FastAPI` builds the app from an explicit settings object. Building the app touches neither the database nor the filesystem.
2. On startup, before any request is served, the app calls `migrate_to_head(settings)` and only then creates its one engine with `create_db_engine(settings)`. On shutdown it disposes that engine.
3. If `migrate_to_head` raises anything, startup stops and the error reaches the caller unchanged. This covers `DatabaseSetupError` and every other exception (a plain Python error inside a revision, SQLAlchemy's `NoSuchTableError`). No engine is created and no request is served.
4. All `/api` routers are registered in one module. Adding a feature's router is one line there.
5. A per-request database session is available as a FastAPI dependency. It is closed after the request and never commits by itself (the `miles.db` convention).
6. `GET /api/health` returns 200 with exactly this JSON object, and no other keys:

   ```json
   { "status": "ok", "name": "MILES", "version": "0.1.0", "db_revision": "0ce10d6767db" }
   ```

   `version` is `miles.__version__` (package metadata). `db_revision` is read from the database on every request with `current_revision(engine)`. All four values are strings, matching `Health` in `frontend/src/api/health.ts`.
7. An unknown path under `/api` returns FastAPI's default JSON 404, `{"detail": "Not Found"}`.
8. FastAPI's OpenAPI docs stay at their default addresses (`/docs`, `/redoc`, `/openapi.json`).

### Non-functional

- **Decoupling.** Dependency direction is `config` <- `db` <- `api`. `miles.api` imports nothing from a launcher, a CLI module or `webview`, and works with `webview` impossible to import.
- **No import-time side effects.** Importing `miles.api` reads no environment variable, no `.env` and no file, and builds no app. There is no module-level `app` object.
- **Privacy.** Tests use the isolated `settings` fixture and temporary folders only. No personal data in tests, fixtures or docs. Startup error messages come from `miles.db.migrate`, which already hides statement parameters.
- **Local only.** This task binds no socket. Verification helpers bind `127.0.0.1` only.
- **Platform.** Tests pass on Windows and on Linux (CI). The engine is disposed on shutdown so Windows can delete the temporary database file.
- **Dependencies.** No change to `pyproject.toml` or `uv.lock`. FastAPI, uvicorn and httpx (for the test client) are already locked.
- **Manual steps (hard rule 7).** This task adds nothing the owner does by hand: migration runs automatically at startup, and there is no new setting. The only manual steps are the tester's, and they are two pasted commands (see "Manual verification").
- **Performance and accessibility.** No targets apply; there is one small route and no UI.

## Proposed implementation

### Files to create

| File | Purpose |
|---|---|
| `src/miles/api/__init__.py` | Package docstring with the API conventions (below). Exports `create_app`. |
| `src/miles/api/app.py` | `create_app(settings)` and the lifespan. |
| `src/miles/api/deps.py` | `get_engine`, `get_session`, and the aliases `EngineDep` and `SessionDep`. |
| `src/miles/api/router.py` | `api_router`: the one place all `/api` routers are registered. |
| `src/miles/api/health.py` | `HealthResponse` and the `GET /health` route. |
| `tests/test_api_app.py` | Startup, shutdown, failure and session-dependency tests. |
| `tests/test_api_health.py` | Health route and 404 tests. |
| `tests/test_api_imports.py` | Layering and no-webview tests. |

File names are the plan's choice (the issue says "names suggested"). Keep the public names `create_app`, `api_router`, `SessionDep` and `get_session`, because T6, T7 and later epics will be planned against them.

### Files to change

| File | Change |
|---|---|
| `tests/conftest.py` | Add `app` and `client` fixtures (below). Update the module docstring only if needed. |
| `tests/test_db_imports.py` | No change expected. `test_no_create_all_call_in_src` already scans the new package. |

No change to `src/miles/config.py`, `src/miles/db/`, `pyproject.toml`, `uv.lock`, `frontend/` or `.claude/`.

### Approach

`app.py`: the lifespan closes over `settings`. Nothing is caught, so any migration error stops startup.

```python
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from miles import __version__
from miles.api.router import api_router
from miles.config import Settings
from miles.db import create_db_engine
from miles.db.migrate import migrate_to_head


def create_app(settings: Settings) -> FastAPI:
    """Build the MILES HTTP app. Nothing is opened until the app starts."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # Any error here stops startup: never serve on a database that isn't
        # at the latest revision.
        migrate_to_head(settings)
        engine = create_db_engine(settings)
        app.state.engine = engine
        try:
            yield
        finally:
            engine.dispose()

    app = FastAPI(title="MILES", version=__version__, lifespan=lifespan)
    app.include_router(api_router)
    return app
```

`deps.py`: the engine lives on `app.state`, so two apps in one process (tests) never share one.

```python
from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import Engine
from sqlmodel import Session

from miles.db import iter_session


def get_engine(request: Request) -> Engine:
    return request.app.state.engine


EngineDep = Annotated[Engine, Depends(get_engine)]


def get_session(engine: EngineDep) -> Iterator[Session]:
    yield from iter_session(engine)


SessionDep = Annotated[Session, Depends(get_session)]
```

`router.py`:

```python
from fastapi import APIRouter

from miles.api import health

api_router = APIRouter(prefix="/api")
api_router.include_router(health.router)
```

`health.py`: a plain `def` route, so FastAPI runs the blocking database read in its thread pool.

```python
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from miles import __version__
from miles.api.deps import EngineDep
from miles.db.migrate import current_revision

router = APIRouter()


class HealthResponse(BaseModel):
    status: str
    name: str
    version: str
    db_revision: str


@router.get("/health")
def get_health(engine: EngineDep) -> HealthResponse:
    revision = current_revision(engine)
    if revision is None:
        raise HTTPException(status_code=503, detail="The database is not migrated.")
    return HealthResponse(
        status="ok", name="MILES", version=__version__, db_revision=revision
    )
```

The code blocks show the intended shape. The executor may adjust details (docstrings, import order) but not the public names or behaviour.

`tests/conftest.py` additions:

```python
@pytest.fixture
def app(settings: Settings) -> FastAPI:
    """The MILES app on isolated settings. Not started."""
    return create_app(settings)


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    """A started app: migrated on entry, engine disposed on exit."""
    with TestClient(app) as client:
        yield client
```

The test client must be used as a context manager. Without `with`, Starlette doesn't run the lifespan, so there is no engine and no migration.

### Package docstring (`src/miles/api/__init__.py`)

State these conventions, which later epics follow:

- Build the app only with `create_app(settings)`. No module creates an app or settings at import time.
- A feature exposes an `APIRouter` and registers it in `miles.api.router`, nowhere else. Paths in the feature's router don't repeat `/api`.
- Routes that use the database take `SessionDep`. Sessions don't commit by themselves.
- Routes that touch the database are plain `def`, not `async def`, so they don't block the event loop.
- Within `miles`, this package imports only `miles` (for `__version__`), `miles.config` and `miles.db`.

### Tests to write

`tests/test_api_health.py` (uses the `client` fixture):

1. `GET /api/health` returns 200, content type `application/json`, and a body equal to `{"status": "ok", "name": "MILES", "version": <pyproject version>, "db_revision": <Alembic head>}`. Compare the whole dictionary, so an extra or missing key fails. Read the version from `pyproject.toml` with `tomllib` (as `tests/test_smoke.py` does) and the head with `ScriptDirectory.from_config(alembic_config(settings)).get_current_head()` (as `tests/test_db_migrate.py` does).
2. `db_revision` really comes from the database: with the `migrations_copy` fixture, add a made-up revision on top of the baseline, start the app, and check that health reports the new id. Write the revision file the way `_write_revision` in `tests/test_db_migrate.py` does; if that helper is needed in two files, move it to `tests/conftest.py` instead of copying it.
3. Health returns 503 with a JSON `detail` when the database has no revision stamp: start the app, delete the row from `alembic_version` through a separate engine (dispose it afterwards), then request health.
4. `GET /api/no-such-route` returns 404, content type `application/json` and body `{"detail": "Not Found"}`. Also check a deeper path such as `/api/health/extra`.
5. `GET /openapi.json` returns 200 and lists `/api/health`; `GET /docs` returns 200.

`tests/test_api_app.py`:

6. `create_app(settings)` alone creates nothing: the database file and its parent folder don't exist afterwards.
7. O3 through the app: with `db_path` in a folder that doesn't exist yet (see `nested_settings` in `tests/test_db_migrate.py`), starting the app creates the folder and the file, and the database is at head.
8. Starting a second app on the same settings changes nothing: same revision, same list of tables, and health still answers.
9. Order: migration runs before the engine exists. Replace `migrate_to_head` as imported in `miles.api.app` with a function that records whether `create_db_engine` has been called yet (spy on both with `monkeypatch`), then calls the real one.
10. Startup stops on a `DatabaseSetupError`: with `db_path` pointing at a directory, `with TestClient(create_app(settings)):` raises `DatabaseSetupError`, and `create_db_engine` was never called.
11. Startup stops on an error that isn't a `DatabaseSetupError`: with `migrations_copy`, add a revision whose `upgrade()` raises `RuntimeError("boom")`. Entering the test client raises `RuntimeError`, `create_db_engine` was never called, and the database is still at the baseline (or absent).
12. Shutdown disposes the engine: capture the engine (from `app.state.engine` while started), make a request, leave the `with` block, then assert `engine.pool.checkedin() == 0` and that the database file can be deleted.
13. Session dependency: build an app with `create_app(settings)`, then add a test-only router under `/api` on that app object (not in `miles.api.router`) whose route takes `SessionDep`. Check that the route can run `SELECT 1`, that `PRAGMA foreign_keys` is `1` (it is the app's engine, not a migration engine), that two requests get different session objects, and that the session's connection is back in the pool after the response (`engine.pool.checkedout() == 0`).
14. Two apps built in one process have separate engines (`app_a.state.engine is not app_b.state.engine` while both are started, using two temporary databases).

`tests/test_api_imports.py`:

15. In a subprocess: put `None` at `sys.modules["webview"]` (which makes any `import webview` fail), then import `miles.api`, build an app on a `Settings(db_path=..., private_dir=...)` whose paths arrive through `sys.argv` and point into `tmp_path`, start it with the test client and get a 200 from `/api/health`. Then assert that no module named `miles.desktop`, `miles.cli` or `webview.*` was loaded. Model it on `test_importing_db_loads_no_higher_layer` in `tests/test_db_imports.py`.
16. Static check: every `miles.*` import in `src/miles/api/**/*.py` is `miles`, `miles.config`, `miles.db` or `miles.api` (or below those). Reuse the AST approach of `_imported_names` in `tests/test_db_imports.py`; share the helper instead of copying it if that is simple (tests import siblings by top-level name, as with `synthetic_exports`).
17. Importing `miles.api` builds no settings: in a subprocess, replace `miles.config.load_settings` and `Settings.__init__` with functions that raise, then `import miles.api` and `import miles.api.router`; it must succeed.

Run `npm run check` before opening the PR. `ruff format --check` also checks Python blocks in Markdown, including this plan.

### Key decisions

- **Migration errors are not caught or wrapped.** The lifespan lets every exception out. Uvicorn then logs the traceback and "Application startup failed. Exiting." and exits with a non-zero code. Turning `DatabaseSetupError` into a short friendly message is T7's job (#26), which owns the command line. This covers the `docs/TODO.md` item "T5 (#24): stop startup on every migration error".
- **`migrate_to_head` runs first and uses its own engine.** It opens and closes a short-lived engine with foreign keys off; the app's engine (foreign keys on) is created only after it returns. This covers the TODO item "T5 (#24): calling the migration runner".
- **Two processes migrating at once is not handled.** MILES is one process for one user. If two started together, SQLite's write lock would make one wait or fail with "database is locked", which stops that process's startup (requirement 3). No lock file is added. Recorded in "Design notes" for the docs.
- **The engine is kept on `app.state`, not in a module global.** Tests build many apps in one process, and a global would leak one test's database into the next.
- **Health takes the engine, not a session.** `current_revision` takes an engine. A second way of reading the revision through a session would duplicate that helper. The session dependency is proven by test 13 instead.
- **One registration module (`router.py`) with one `api_router`.** The `/api` prefix is written once. T6's catch-all for the UI is added to the app after `api_router`, and test 4 guards that unknown `/api` paths stay JSON.

### Alternatives rejected

- **A module-level `app = create_app(load_settings())`** for `uvicorn miles.api:app`. Rejected: the issue forbids a module-level app that reads real settings, and it would read `.env` at import time.
- **Migrating inside `create_app` instead of the lifespan.** Rejected: building the app would create the real database as a side effect (for example when T7 only wants to print help), and the issue says "on startup, before serving requests".
- **FastAPI's `on_event("startup")` hooks.** Rejected: deprecated in favour of the lifespan, and a lifespan pairs the engine's creation with its disposal.
- **Catching non-`DatabaseSetupError` errors and re-raising them as `DatabaseSetupError`.** Rejected: it hides the real error type and belongs, if anywhere, in `miles.db.migrate`, which this task doesn't change.
- **Commit-on-success in the session dependency.** Rejected: `miles.db` says callers commit explicitly, no route writes yet, and the TODO leaves this to "T5 or a later epic ... on purpose". The first epic with a writing route decides.
- **Storing `settings` on `app.state`.** Rejected for now: nothing reads it. T6 or T7 can add it when they need it.
- **A file lock around startup migration.** Rejected: speculative for a single-process app (hard rule 3).

## Acceptance criteria

- [ ] `from miles.api import create_app` works, and `create_app(settings)` returns a FastAPI app without creating the database or its folder.
- [ ] O2 (API half): `GET /api/health` returns 200 JSON with exactly `status`, `name`, `version`, `db_revision`; `status` is `"ok"`, `name` is `"MILES"`, `version` equals the `pyproject.toml` version and `db_revision` equals the Alembic head.
- [ ] `db_revision` follows the database (test 2), and a database with no stamp gives 503, not a 200 with `null` (test 3).
- [ ] O3 through the app: starting with no database creates and migrates it; starting again changes nothing.
- [ ] Migration runs before the app's engine is created; a `DatabaseSetupError` and a plain `RuntimeError` from a revision both stop startup with no engine created.
- [ ] The engine is disposed on shutdown.
- [ ] A route can take `SessionDep` and gets a working session on the app's engine that is closed after the request.
- [ ] An unknown `/api/...` path returns 404 with `{"detail": "Not Found"}` as JSON.
- [ ] `/docs` and `/openapi.json` answer at FastAPI's default addresses.
- [ ] `miles.api` imports and serves health with `webview` blocked, and imports nothing from `miles` outside `miles`, `miles.config`, `miles.db` and itself.
- [ ] Importing `miles.api` builds no settings and no app.
- [ ] No route other than `/api/health` (plus FastAPI's docs routes) exists; no static files, no console script, no new setting.
- [ ] `pyproject.toml` and `uv.lock` are unchanged.
- [ ] Tests written and passing; `npm run check` passes locally; CI green (`backend` and `frontend`).
- [ ] The manual rows below pass on Windows, including Home showing `Connected` from the real backend.
- [ ] Permanent documentation updated to reflect the change (list in "Documentation to update"), at the merge stage as the pipeline requires.

## Design notes

### Data shape

`GET /api/health` -> `200 application/json`

| Field | Type | Value |
|---|---|---|
| `status` | string | always `"ok"` |
| `name` | string | always `"MILES"` |
| `version` | string | `miles.__version__`, today `"0.1.0"` |
| `db_revision` | string | the id in `alembic_version`, today `"0ce10d6767db"` |

Error answers use FastAPI's defaults: `{"detail": "..."}` for 404, 405 and the 503 above. An unexpected exception in a route gives FastAPI's plain 500.

### Startup and shutdown

```
create_app(settings)          no I/O
  startup (lifespan enter)
    migrate_to_head(settings)   mkdir, own engine, upgrade, dispose; any error stops startup
    create_db_engine(settings)  the app's one engine -> app.state.engine
  serving
    request -> get_engine -> [get_session] -> route
  shutdown (lifespan exit)
    engine.dispose()
```

### Edge cases

- **Database file deleted or replaced while the app runs.** Health then fails with a 500 or the 503. The frontend shows its error state with that status. No recovery is attempted; restarting migrates again.
- **Test client without `with`.** No lifespan runs, `app.state.engine` is missing and every database route fails with a 500. The `client` fixture avoids this; say so in the package docstring or the fixture docstring.
- **Trailing slash.** `/api/health/` gets FastAPI's default redirect to `/api/health`. Left at the default and not tested.
- **`HEAD` or `POST` on `/api/health`.** FastAPI's default 405. Not tested.
- **Blocking migration in an async lifespan.** Deliberate: nothing may be served until it finishes.
- **Alembic logging.** `migrate_to_head` builds its config in code and never calls `fileConfig`, so uvicorn's loggers are not disabled.
- **Two processes starting at once.** Not handled; see "Key decisions".
- **Automatic migration of the real database (hazard 23).** From this task on, starting the app upgrades whatever `MILES_DB_PATH` points at, with no backup. No product entry point starts the app yet (T7), so the owner's real database is first touched when T7 lands. The docs item for T12 (#31) in `docs/TODO.md` already covers this.

### `docs/TODO.md` items that name T5

| Item | Handling |
|---|---|
| "T5 (#24): stop startup on every migration error" | Done here (requirement 3, tests 10 and 11). Remove at merge. |
| "T5 (#24): calling the migration runner" | Done here (requirement 2, test 9). Remove at merge; keep the two-process note as a sentence in the README. |
| "T5 (#24) or T7 (#26): check Home against the real backend" | Done here as a manual row. Remove at merge if the row passes; otherwise reword it to name T7 only. |
| "Home checks the backend only when it opens ... once the backend exists (T5/T7)" | Not decided here: it is a frontend and owner decision and this task changes no UI. Reword to name T7 (#26) only. |
| "Sessions don't auto-commit ... T5 or a later epic can add commit-on-success on purpose" (inside the T12 storage docs item) | Not added here (see "Alternatives rejected"). Reword to "a later epic". |
| Local verification setup: "The task that adds the backend server (T5 or T7 of epic #19) must add its start command here" | T5 adds no start command. The paragraph is updated to say the app exists, T7 adds the command, and the new section has a helper. |
| "Later ML-01 tasks must count three settings" | Doesn't apply: this task pins no list of settings and adds none. |
| "Friendly errors for bad settings in T7", empty `MILES_DB_PATH` | T7's. Unchanged. With an empty `MILES_DB_PATH`, startup already stops with `DatabaseSetupError` ("the path is a directory"). |

### Manual verification

There is no command that runs the server until T7. A black-box tester runs the app with a throwaway helper kept outside the repo, on a temporary database. Nothing is added to the product for this.

Run in Git Bash on Windows from the worktree root, after `npm run setup`. Port 8765 must be free (stop any stub from section 11 first). Setup block, run once; it must end with `ready`:

```bash
W="$(cygpath -m "$TEMP")/miles-pr24"
rm -rf "$W" && mkdir -p "$W"

cat > "$W/env.sh" <<EOF
cd "$(cygpath -m "$PWD")"
W="$W"
unset VIRTUAL_ENV
export MILES_DB_PATH="\$W/data/miles.db"
export MILES_PRIVATE_DIR="\$W/private"
serve() { uv run python "\$W/serve.py"; }
EOF

cat > "$W/serve.py" <<'EOF'
# Runs the MILES app the way T7's command will. Settings come from MILES_* variables only.
import uvicorn

from miles.api import create_app
from miles.config import Settings

uvicorn.run(create_app(Settings()), host="127.0.0.1", port=8765)
EOF

echo ready
```

A bare `Settings()` reads `MILES_*` variables but never a `.env` file, so the helper can't reach a real database as long as `env.sh` has been sourced. Stop the server with Ctrl+C, or by its process id if it runs in the background.

Draft rows for a new section of `docs/TESTING_AND_EVALUATION.md` ("Manual API App Testing (dev/test-only)"). The summary stage finalises them.

| Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|
| First start creates and migrates the database | `source "$W/env.sh"; ls "$W/data"; serve` in one terminal (or in the background) | `ls` reports no such folder. The server logs `Application startup complete.` and `Uvicorn running on http://127.0.0.1:8765`. `$W/data/miles.db` now exists | cli |
| Health answers with the four fields | Server running. `curl -s -i http://127.0.0.1:8765/api/health` | `HTTP/1.1 200 OK`, `content-type: application/json`, body `{"status":"ok","name":"MILES","version":"0.1.0","db_revision":"0ce10d6767db"}` | cli |
| Unknown API path is a JSON 404 | Server running. `curl -s -i http://127.0.0.1:8765/api/nope` | `HTTP/1.1 404 Not Found`, `content-type: application/json`, body `{"detail":"Not Found"}` | cli |
| API docs are at the default addresses | Server running. `curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8765/docs; curl -s http://127.0.0.1:8765/openapi.json` | `200`, then JSON whose `info.title` is `MILES` and whose `paths` holds only `/api/health` | cli |
| Home shows the real backend | Server running, and the UI dev server running as in "Local verification setup". Open `http://localhost:5173/` (reload if already open) | Under `Home`: `Connected` in green, then `Name` `MILES`, `Version` `0.1.0`, `Database revision` `0ce10d6767db`. No console error for `/api/health` | browser |
| Second start changes nothing | Stop the server. `source "$W/env.sh"; uv run python -c "import sqlite3,sys; print(sqlite3.connect(sys.argv[1]).execute('select * from alembic_version').fetchall())" "$W/data/miles.db"`; start `serve` again; `curl -s http://127.0.0.1:8765/api/health`; stop it | Prints `[('0ce10d6767db',)]`. The server starts without error and health shows the same `db_revision` | cli |
| A database that can't be set up stops startup | Server stopped. `source "$W/env.sh"; MILES_DB_PATH="$W" serve; echo "exit $?"` | A traceback ending in `DatabaseSetupError: Could not set up the MILES database at ...: the path is a directory, not a file. Check MILES_DB_PATH.`, then `Application startup failed. Exiting.` and a non-zero exit code (`exit 3`). `curl http://127.0.0.1:8765/api/health` fails to connect | cli |
| The app runs without pywebview | Server stopped. `source "$W/env.sh"; uv run python -c "import sys; sys.modules['webview']=None; from fastapi.testclient import TestClient; from miles.api import create_app; from miles.config import Settings; c=TestClient(create_app(Settings())); c.__enter__(); print(c.get('/api/health').status_code); c.__exit__(None,None,None)"` | Prints `200` | cli |
| No real data was touched | `ls private 2>&1; git status --short` from the worktree root | `ls` reports no such folder (a fresh worktree has none) and `git status` lists nothing the rows created | cli |

Clean up with `rm -rf "$W"`.

### Documentation to update (drafted by the summary stage, committed at merge)

- **`docs/TESTING_AND_EVALUATION.md`**
  - Add the new section above and its contents entry.
  - "Local verification setup": the `Start` line stays (UI dev server only). Replace the paragraph that says MILES has no backend server yet: the app now exists but no command starts it until T7 (#26); `/api/...` still returns 502 under the standard setup; the new section's helper runs the real backend; T7 must add its start command.
  - Section 3: no row changes. Its rows say "with no backend running" or "nothing listening on 8765", which is still the standard setup. Add nothing.
  - Section 9: no row changes, for the same reason. Its intro ("run these with no backend and no stub") stays true.
  - Section 11: rows keep using the stub, because they need a controllable answer (a delay, a fixed made-up revision, an off state). Change only the intro sentence "The stub stands in for the backend until T5 (#24) and T7 (#26) add the real one" to say the real backend is checked in the new section and the stub stays for these rows.
- **`README.md`, "Backend conventions"**: one bullet for the API package (the five conventions in the package docstring, the `app` and `client` fixtures, tests must use the client as a context manager, startup migrates and stops on any error, two processes starting at once isn't handled).
- **`docs/TODO.md`**: the changes in the table above. Add: T6 (#25) must keep unknown `/api` paths as JSON 404 when it adds the UI catch-all; T7 (#26) must turn `DatabaseSetupError` at startup into a short message and a non-zero exit, and add the start command to "Local verification setup".
- `docs/architecture.md` doesn't exist yet (T12, #31). Nothing to do there.

## Open Questions

None block the work. Assumptions made in pipeline mode:

- ASSUMED: the package layout is `app.py`, `deps.py`, `router.py`, `health.py` under `src/miles/api/` (because the issue gives the package name and says file names are only suggested, and one module per concern keeps the registration point obvious).
- ASSUMED: every startup migration error reaches the caller unchanged and is not wrapped in `DatabaseSetupError` (because the TODO asks only that startup stops, and friendly messages belong to T7's command line).
- ASSUMED: health returns 503 with FastAPI's default `{"detail": ...}` body when the database has no revision stamp (because the frontend type says `db_revision` is a string, so a 200 with `null` would break the contract; this uses FastAPI's default error shape, not a custom envelope).
- ASSUMED: health reads the revision through the engine with the existing `current_revision(engine)` helper, and the session dependency is proven by a test-only route (because no shipped route needs a session yet and duplicating the helper for a session would add code nobody asked for).
- ASSUMED: the session dependency doesn't commit on success (because `miles.db` says callers commit explicitly and no route writes yet).
- ASSUMED: the app's title in the OpenAPI document is `MILES` and its version is the package version (because scope §4 "Naming" wants MILES everywhere; the docs addresses stay at defaults).
- ASSUMED: `settings` isn't stored on `app.state` (because nothing reads it in this task).
- ASSUMED: shared `app` and `client` fixtures go in `tests/conftest.py` (because scope §3.12 item 6 expects later epics to get isolated test setup from shared fixtures).
- ASSUMED: two processes migrating at once stays unhandled and is only documented (because MILES is single-process and the TODO says so).
- ASSUMED: "Local verification setup" keeps starting only the UI dev server, and the real backend is run with a throwaway helper outside the repo for this PR's rows (because the start command is T7's, and adding a product entry point here is out of scope).
- ASSUMED: sections 3, 9 and 11 of the testing doc keep their rows, with only two intro sentences reworded (because their rows state "no backend" or use the stub on purpose, and both stay valid until T7 changes the standard setup).
- ASSUMED: permanent docs (`README.md`, `docs/TODO.md`, `docs/TESTING_AND_EVALUATION.md`) are not edited by the execute stage but drafted in the summary and committed at merge (because `.claude/skills/execute/SKILL.md` and the merge skill say so).
