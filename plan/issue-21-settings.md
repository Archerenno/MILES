# Settings, `.env.example` and the test isolation fixture (ML-01 T2)

Issue: #21 (task T2 of epic #19). Depends on #20 (merged, PR #33).
Scope: `plan/epics/issue-2-core-platform/scope.md` §3.3, §3.9 "Test isolation", §3.12 items 3 and 6, §4, §6 hazards 6, 7, 16, 24.

## Problem statement

MILES has a Python package but no way to configure it. Every later backend task (engine T3, migrations T4, app factory T5, CLI T7, launcher T8) takes a settings object, and every later test needs settings that can't reach the owner's real `.env` or real `private/` folder, which holds personal data. This task adds the one settings object, the committed `.env.example`, and the suite-wide pytest fixture that isolates tests.

## Requirements

### Functional

1. A module `miles.config` exposes one settings class, `Settings` (pydantic-settings `BaseSettings`), with exactly two fields:

   | Field | Env key | Type | Default |
   |---|---|---|---|
   | `db_path` | `MILES_DB_PATH` | `Path` | `private/miles.db` |
   | `port` | `MILES_PORT` | `int` | `8765` |

2. `load_settings()` builds a `Settings` from environment variables plus an optional `.env` at the repo root. Environment variables win over `.env`. A missing `.env` is not an error.
3. `find_repo_root()` returns the nearest ancestor of the `miles` package directory that holds `pyproject.toml`. It raises a clear `RuntimeError` if none is found.
4. A relative `db_path` is resolved against the repo root, never the current directory. An absolute `db_path` is kept as given. After construction `settings.db_path` is always absolute.
5. Nothing reads the environment, a `.env` file or the filesystem at import time. Importing `miles.config` has no side effects. Settings exist only after an explicit `load_settings()` (or `Settings(...)`) call and are passed to consumers.
6. `.env.example` is committed at the repo root with both keys, their defaults and a one-line comment each, and nothing else.
7. `tests/conftest.py` holds an autouse, function-scoped fixture that isolates every test, plus a `settings` fixture that returns isolated settings (see Design notes).

### Non-functional

- **Privacy (O10).** No test reads the real `.env` or creates, opens or writes anything under the real `private/`. Tests use synthetic values only.
- **Platform.** No hard-coded path separators; paths are built with `pathlib`. Tests pass on Windows and Linux.
- **Scope discipline.** No other settings (no host, API key, iCloud keys, UI directory). No dependency or `uv.lock` change. Nothing opens the database or creates directories.
- **Dependency direction.** `miles.config` imports nothing else from `miles`.

## Proposed implementation

### Files

| File | Change |
|---|---|
| `src/miles/config.py` | New. `Settings`, `find_repo_root()`, `load_settings()`. |
| `.env.example` | New. Two keys with defaults and comments. |
| `tests/conftest.py` | New. Autouse isolation fixture and `settings` fixture. |
| `tests/test_config.py` | New. Tests for the acceptance criteria. |
| `tests/test_isolation.py` | New. Tests that the fixture really isolates (O10). |

No change to `pyproject.toml`, `uv.lock`, `package.json`, CI, `README.md` or `.gitignore` (`.env.example` is already re-included there).

### `src/miles/config.py`

```python
ENV_FILE_NAME = ".env"

def find_repo_root() -> Path:
    """Nearest ancestor of this package holding pyproject.toml."""

def default_env_file() -> Path | None:
    """The repo root's .env path (returned whether or not it exists)."""

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="MILES_", env_file=None, extra="ignore")
    db_path: Path = Path("private/miles.db")
    port: int = 8765

    @field_validator("db_path", mode="after")   # resolves relative paths against find_repo_root()

def load_settings(env_file: Path | None | _Unset = UNSET) -> Settings:
    """Environment + optional .env. With no argument, uses default_env_file()."""
```

Key decisions:

- **`load_settings()` is the one entry point.** It passes pydantic-settings' `_env_file` at call time. The class itself has `env_file=None`, so a bare `Settings(...)` never reads a `.env`. Later code (T7 `miles serve`, T4 Alembic `env.py`) calls `load_settings()` and passes the result on.
- **`env_file` parameter.** Omitted means "the repo root's `.env`", looked up through `default_env_file()` at call time. `None` means "no `.env`". A path means "this file" (used by tests with a temp file). pydantic-settings skips a file that doesn't exist, which gives "missing `.env` is normal".
- **Precedence** is pydantic-settings' default: init arguments, then environment, then dotenv, then field defaults. Nothing custom.
- **`extra="ignore"`** so that keys later epics add to `.env` before their fields exist, or a stray `MILES_*` key, don't crash startup. Non-`MILES_` keys in `.env` (e.g. `ICLOUD_USERNAME` from ML-07) are already ignored by the prefix.
- **Relative path resolution lives in a field validator**, so it applies however the object is built (`load_settings()`, `Settings(db_path=...)`). It joins `find_repo_root() / value` and does not call `Path.resolve()`, so it never touches the filesystem beyond locating `pyproject.toml`. The default value goes through the same validator (`validate_default=True`).
- **`find_repo_root()`** walks `Path(__file__).resolve().parents` and returns the first that contains `pyproject.toml`. Not cached (it's cheap, and caching would complicate tests).

### `.env.example`

```
# Path to the SQLite database file. A relative path is resolved against the repo root.
MILES_DB_PATH=private/miles.db
# Local port for the MILES HTTP server.
MILES_PORT=8765
```

### `tests/conftest.py`

- `_isolate_miles` (autouse, function scope). For every test:
  1. removes every `MILES_*` variable from the environment (`monkeypatch.delenv`);
  2. sets `MILES_DB_PATH` to `<tmp_path>/miles.db`;
  3. monkeypatches `miles.config.default_env_file` to return `None`, so a no-argument `load_settings()` anywhere in the code under test can't read the real `.env`.
- `settings` fixture: returns `load_settings()` under that isolation (`db_path` in `tmp_path`, default port).

Because the isolation acts on the environment and on the default `.env` lookup, it also covers code that calls `load_settings()` itself (the CLI in T7, Alembic's `env.py` in T4), not only tests that request the `settings` fixture.

A test that wants the real default path calls `monkeypatch.delenv("MILES_DB_PATH")` and asserts on the value only.

### Alternatives considered and rejected

- **`env_file` fixed in `model_config` (computed at import).** Rejected: computes the repo root at import time and makes the `.env` location hard to override in tests.
- **Module-level `settings = Settings()` singleton or `lru_cache`d `get_settings()`.** Rejected: reads the environment at import or hides state between tests; the scope requires explicit passing.
- **Isolation only through a `settings` fixture that tests must request.** Rejected: a test that forgets to request it, or code that loads settings itself, would fall through to the real `.env` and `private/`. Autouse closes that hole.
- **Resolving the path with `Path.resolve()` or against the current directory.** Rejected: the first touches the filesystem and follows symlinks; the second is what the scope forbids.
- **Hand-rolled `.env` parsing or `python-dotenv` directly.** Rejected: `pydantic-settings` is already declared and does it.
- **Port range validation.** Rejected as unstated; a bad port fails when the server binds (T7 owns that message).

## Acceptance criteria

- [ ] `miles.config` exposes `Settings` with exactly the fields `db_path` and `port` (test asserts the field set).
- [ ] With no `.env` and no `MILES_*` variables, `load_settings(env_file=None)` gives `port == 8765` and `db_path == find_repo_root() / "private" / "miles.db"`. The test asserts on the value and never opens or creates the path.
- [ ] `find_repo_root()` returns the directory holding `pyproject.toml` (equal to the test file's repo root).
- [ ] `MILES_DB_PATH` in the environment moves `db_path`; `MILES_PORT` in the environment changes `port`.
- [ ] Values in a temp `.env` file are used when the environment doesn't set them.
- [ ] An environment variable overrides the same key in a temp `.env` file.
- [ ] A path to a `.env` file that doesn't exist loads defaults without error.
- [ ] A relative `MILES_DB_PATH` resolves against the repo root when the current directory is a temp directory (`monkeypatch.chdir`), for both environment and `.env` sources.
- [ ] An absolute `MILES_DB_PATH` is kept unchanged.
- [ ] Unrelated keys in the `.env` file (one without the `MILES_` prefix, one unknown `MILES_` key) don't cause an error.
- [ ] Importing `miles.config` in a fresh interpreter with `MILES_PORT=not-a-number` set succeeds (proves nothing is read at import time); calling `load_settings()` with that value raises a validation error.
- [ ] O10: under the autouse fixture, a no-argument `load_settings()` returns a `db_path` inside `tmp_path` and not inside `<repo root>/private`; `default_env_file()` returns `None`; a `MILES_PORT` set in the outer environment before the test is not visible. The un-patched `default_env_file` (captured before patching, or checked by its return for a known root) points at `<repo root>/.env`.
- [ ] `.env.example` parses to exactly the keys `MILES_DB_PATH` and `MILES_PORT`, and loading it as the env file yields the same values as the defaults (keeps the template and the code in step).
- [ ] No test creates `<repo root>/private` (a test asserts the suite's settings path is outside it; review confirms nothing writes there).
- [ ] Tests written and passing; `npm run check` passes locally (ruff check, ruff format check, pytest).
- [ ] CI green on the PR.
- [ ] `uv.lock` and `pyproject.toml` are not in the diff.
- [ ] Permanent documentation: `.env.example` and the docstrings in `miles.config` and `tests/conftest.py` are the permanent documentation for this task. README "Local setup" and `docs/architecture.md` are written by T12 and are not changed here.

## Design notes

### Precedence

```
Settings(db_path=...) init args   (highest; tests and explicit callers)
environment variables MILES_*
.env file (repo root, or the path passed to load_settings)
field defaults                    (lowest)
```

### Edge cases

- **`.env` absent** (fresh clone, fresh worktree): defaults apply.
- **Git worktree:** the repo root is the worktree, so the default database path is inside that worktree's (gitignored) `private/` (hazard 24). Accepted by the scope.
- **Invalid value** (`MILES_PORT=abc`, or an empty `MILES_PORT=`): `load_settings()` raises pydantic's `ValidationError`. Turning that into a friendly exit message is the CLI's job (T7).
- **`pyproject.toml` not found** (package installed outside a checkout): `find_repo_root()` raises `RuntimeError("MILES must run from a source checkout ...")`. Only reached when a relative path needs resolving or the default `.env` is looked up.
- **Windows:** absolute-path detection uses `Path.is_absolute()`; tests build expected paths with `/` joins on `Path` objects, never string separators.
- **Import-time test** runs a subprocess with `sys.executable -c "import miles.config"`; it must pass its own minimal environment so the result doesn't depend on the developer's shell.
- **`.env.example` test** reads the committed template (it holds no real values), not `.env`.

### How later tasks use this

- T3/T4/T5 take a `Settings` argument and use the `settings` fixture in tests.
- T7 calls `load_settings()` once in `miles serve` and passes it to `create_app(settings)`.
- A later epic adds a field to `Settings` and a line to `.env.example` (scope §3.12 item 3); the `.env.example` test then needs the new key added, which is the intended reminder.

## Open Questions

None blocking. Assumptions made in pipeline mode:

- ASSUMED: Python field names are `db_path` and `port`, mapped to `MILES_DB_PATH` and `MILES_PORT` by an `env_prefix` of `MILES_` (because lowercase attributes are idiomatic and the issue only fixes the environment key names).
- ASSUMED: The public API is `Settings`, `load_settings(env_file=...)`, `find_repo_root()` and `default_env_file()` in `src/miles/config.py` (because the issue marks the module name as suggested and leaves function names open).
- ASSUMED: Unknown keys in `.env` are ignored, not rejected (because later epics add keys such as `ICLOUD_USERNAME` to the same `.env`, and startup must stay robust).
- ASSUMED: The resolved `db_path` is made absolute by joining with the repo root without `Path.resolve()` (because the default path must never be touched on disk in tests, and symlink resolution isn't asked for).
- ASSUMED: The isolation fixture is autouse and works by clearing `MILES_*` variables, pointing `MILES_DB_PATH` at `tmp_path`, and patching the default `.env` lookup; a separate `settings` fixture returns the object (because "gives every test settings" must also protect tests and code paths that load settings themselves).
- ASSUMED: No port range validation and no friendly error for invalid values in this task (because neither is stated; T7 owns startup error messages).
- ASSUMED: README and `docs/architecture.md` are not updated here even though T1 added a README "Backend conventions" section (because the issue explicitly assigns README and architecture docs to T12); `.env.example` and docstrings serve as this task's permanent documentation.
- ASSUMED: The plan branches from `origin/main`, not `dev` as the planning skill's text says (because the pipeline brief names `main` as the base and no `dev` branch is used).
