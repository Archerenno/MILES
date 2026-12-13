# Storage core: SQLite engine, per-request session provider and the base model convention

Issue: #22 (epic #19, task T3 of ML-01 Core platform). Depends on #21 (merged).
Scope: `plan/epics/issue-2-core-platform/scope.md` §3.2, §3.4, §3.12 item 1, §6 hazards 5, 6, 28.
Size: atomic (one task of an epic; not split further).

## Problem statement

MILES has a settings object (`miles.config`, T2) but nothing that opens the database. Every later epic adds tables, and each would otherwise invent its own engine setup, session handling, id and timestamp columns and constraint names. SQLite makes three of those easy to get wrong: foreign keys are off by default, datetimes come back without a timezone, and unnamed constraints can't be altered later in Alembic's batch mode.

This task fixes those conventions once, in a `miles.db` package, before the first table exists. It delivers no migrations (T4) and no HTTP wiring (T5).

## Requirements

### Functional

1. **Engine factory.** A function builds one SQLAlchemy engine for the SQLite file at `settings.db_path`. It takes the settings object explicitly. It reads no environment and opens no file at import or at call time (the engine connects lazily).
2. **Foreign keys.** Every connection the engine opens has `PRAGMA foreign_keys=ON` applied, including connections opened later by the pool.
3. **Worker threads.** A connection or session created on one thread can be used from another (`check_same_thread=False`), because FastAPI runs sync routes and dependencies in a thread pool.
4. **Session provider.** A generator function takes an engine, yields one `sqlmodel.Session` and closes it when the generator finishes or is closed, including on error. It is shaped so T5 can wrap it in a FastAPI dependency in a few lines. It is not wired to any app here.
5. **Base model.** A non-table SQLModel base class that every table model subclasses, providing:
   - `id`: integer primary key, `None` until the database assigns it.
   - `created_at`: timezone-aware UTC datetime, set once on insert.
   - `updated_at`: timezone-aware UTC datetime, set on insert and on every update.
   Both timestamps are set by Python code (column default and `onupdate` callables), never by SQL defaults or triggers.
6. **UTC round trip.** Timestamps read back from SQLite are timezone-aware with a zero UTC offset. An aware non-UTC value is converted to UTC on write. A naive datetime is rejected on write with a clear error.
7. **Shared metadata and naming convention.** One shared `MetaData` object carries a naming convention for indexes, unique, check, foreign key and primary key constraints. It is exported from `miles.db` for T4's Alembic environment.
8. **Model registry.** One module that imports every table model. It imports none in ML-01 and says so in its docstring, with the one-line instruction for later epics.
9. **Dependency direction.** Within `miles.*`, `miles.db` imports only `miles.config` (and itself). It never imports the API, the launcher or `webview`.
10. **No `create_all` in production code.** `create_all` appears only in tests, on test-only models.
11. **Engine fixture.** `tests/conftest.py` gains an `engine` fixture built from the existing `settings` fixture that disposes the engine on teardown, before `tmp_path` is cleaned up.

### Non-functional

- **Privacy.** Tests use the T2 isolation fixture and synthetic data only. Nothing touches the real `.env` or `private/`.
- **Platform.** Passes on Windows 11 (Python 3.15) and on Linux CI. No hard-coded path separators. The database URL is built with `sqlalchemy.URL.create`, not string formatting, so Windows paths and odd characters are handled.
- **Determinism.** No change to `pyproject.toml` dependencies or `uv.lock`. Timestamp tests don't depend on clock resolution or `sleep`.
- **Maintainability.** Ruff clean (`E`, `F`, `I`, `B`, `UP`). Each convention in scope §3.12 item 1 that this task owns has a test.
- **Security, accessibility.** Not applicable: no network surface and no UI.

## Proposed implementation

### Files to create

| File | Contents |
|---|---|
| `src/miles/db/__init__.py` | Package docstring stating the conventions. Re-exports the public names: `create_db_engine`, `iter_session`, `MilesModel`, `metadata`, `NAMING_CONVENTION`, `UTCDateTime`, `utc_now`. Does not import the registry module. |
| `src/miles/db/engine.py` | `create_db_engine(settings: Settings) -> Engine`. |
| `src/miles/db/session.py` | `iter_session(engine: Engine) -> Iterator[Session]`. |
| `src/miles/db/base.py` | `NAMING_CONVENTION`, `metadata`, `utc_now()`, `UTCDateTime`, `MilesModel`. |
| `src/miles/db/models.py` | The model registry. Imports `miles.db.base` and no table models. |
| `tests/test_db_engine.py` | Engine, foreign key, threading and disposal tests. |
| `tests/test_db_base.py` | Base model, timestamp, naming convention, session and registry tests. |
| `tests/test_db_imports.py` | Dependency-direction and no-`create_all` guards. |

### Files to change

| File | Change |
|---|---|
| `tests/conftest.py` | Add the `engine` fixture. The autouse isolation fixture and the `settings` fixture are unchanged. |

Module names are the scope's "suggested" ones. If execution has a good reason to rename one, T12 documents whatever was built.

### Approach

**Engine (`engine.py`).**
- URL: `sqlalchemy.URL.create("sqlite", database=str(settings.db_path))`.
- `create_engine(url, connect_args={"check_same_thread": False})`. Pool class is left at SQLAlchemy's default for file databases.
- A `connect` event listener registered on that engine instance (not globally on the `Engine` class) runs `PRAGMA foreign_keys=ON` on each new DBAPI connection and closes its cursor.
- It does not create the parent directory (T4's first-run function does) and does not connect.

**Session (`session.py`).**
- `iter_session(engine)` is a plain generator: `with Session(engine) as session: yield session`.
- No automatic commit. Callers commit explicitly. Closing the session rolls back anything uncommitted.
- T5 wraps it, for example `def get_session(request): yield from iter_session(request.app.state.engine)`. The exact wiring is T5's decision.

**Base model (`base.py`).**
- `NAMING_CONVENTION`, the standard Alembic-friendly set:

  ```python
  {
      "ix": "ix_%(column_0_label)s",
      "uq": "uq_%(table_name)s_%(column_0_name)s",
      "ck": "ck_%(table_name)s_%(constraint_name)s",
      "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
      "pk": "pk_%(table_name)s",
  }
  ```

- `metadata`: the shared metadata is `SQLModel.metadata` with `naming_convention` set to the dict above at import of `miles.db.base`, re-exported as `miles.db.metadata`. This must happen before any table model class is defined, which holds because every table model imports `MilesModel` from this module first.
- `utc_now() -> datetime`: `datetime.now(UTC)`. The column default and `onupdate` call it through a module-level lookup at call time (a small wrapper, not a bound reference), so tests can monkeypatch `miles.db.base.utc_now` to control the clock.
- `UTCDateTime`: a `TypeDecorator` over `DateTime` with `cache_ok = True`.
  - Bind: `None` passes through. A naive datetime raises `ValueError` naming the problem. An aware one is converted to UTC and stored without tzinfo.
  - Result: `None` passes through. Otherwise `tzinfo=UTC` is attached.
- `MilesModel(SQLModel)`, not a table:
  - `id: int | None = Field(default=None, primary_key=True)`
  - `created_at: datetime = Field(default_factory=<now wrapper>, sa_type=UTCDateTime, nullable=False)`
  - `updated_at: datetime = Field(default_factory=<now wrapper>, sa_type=UTCDateTime, nullable=False, sa_column_kwargs={"onupdate": <now wrapper>})`
  - `sa_type` and `sa_column_kwargs` are used instead of `sa_column`, because a `Column` object can't be shared between the tables of several subclasses.

**Registry (`models.py`).** Docstring explains: every module that defines a table model is imported here so Alembic autogenerate sees it; ML-01 registers none. Body: `from miles.db import base  # noqa: F401` only. T4's Alembic `env.py` imports this module and uses `miles.db.metadata` as `target_metadata`.

**Engine fixture (`conftest.py`).**

```python
@pytest.fixture
def engine(settings: Settings) -> Iterator[Engine]:
    engine = create_db_engine(settings)
    yield engine
    engine.dispose()
```

`settings.db_path` is under `tmp_path`, whose directory already exists, so no directory creation is needed. pytest finalises `engine` before `tmp_path`, which gives hazard 28's order.

**Test-only models.** Defined at module level in `tests/test_db_base.py` (and a parent/child pair for the foreign key test, in `tests/test_db_engine.py` or a shared private test helper module). Table names are prefixed `test_`. Tables are created with `metadata.create_all(engine, tables=[...])`, naming the test tables explicitly. See "Design notes" for the shared-metadata caveat.

### Tests

`tests/test_db_engine.py`
1. The engine URL points at `settings.db_path` and uses the `sqlite` driver; creating the engine does not create the file.
2. `PRAGMA foreign_keys` returns `1` on a connection, and on a second connection checked out while the first is still open.
3. Foreign key violation: inserting a child row whose parent id doesn't exist raises `IntegrityError`.
4. Threads: a session created on the main thread runs a query inside a worker thread without `ProgrammingError`.
5. Disposal (hazard 28): build an engine, connect and write, dispose, then delete the database file; the delete succeeds. On Windows this fails if a connection is still open.
6. Two calls to the factory return distinct engines and both have the listener (no global state).

`tests/test_db_base.py`
7. O5 insert: a test model row gets an integer `id`, and aware-UTC `created_at` and `updated_at`.
8. O5 update: with the clock monkeypatched to a later fixed instant, changing a field and committing moves `updated_at` to that instant and leaves `created_at` unchanged.
9. O5 read back: after expiring and re-reading in a fresh session, both timestamps have `tzinfo` with zero offset and equal the written instants.
10. An aware non-UTC datetime is stored as the same instant in UTC; a naive datetime is rejected with `ValueError` (surfaced by SQLAlchemy as a statement error; assert on the cause or message).
11. Naming convention: on a test model with a unique column, an indexed column, a foreign key and a named check constraint, the reflected or table-level constraint names are `pk_<table>`, `uq_<table>_<col>`, `ix_<table>_<col>`, `fk_<table>_<col>_<referred>` and `ck_<table>_<name>`.
12. `miles.db.metadata` is `SQLModel.metadata` and carries `NAMING_CONVENTION`.
13. `iter_session`: yields a `Session` bound to the engine; uncommitted work is not visible after the generator is closed; the generator closes the session when an exception is thrown into it.
14. Registry: in a subprocess, importing `miles.db.models` leaves `miles.db.metadata.tables` empty. A subprocess is used because test models in the same process share the metadata.

`tests/test_db_imports.py`
15. In a subprocess, `import miles.db, miles.db.models` leaves no `miles.api`, `miles.desktop`, `miles.cli` or `webview` in `sys.modules`.
16. Static (AST, in the style of `tests/test_no_toplevel_webview.py`): every `miles.*` import under `src/miles/db/` is `miles.config` or `miles.db*`.
17. Static: no file under `src/` contains a `create_all` call.

Subprocess tests follow whatever pattern `tests/test_config.py` already uses to launch the interpreter (`sys.executable`).

### Key decisions and rejected alternatives

| Decision | Rejected alternative | Why |
|---|---|---|
| `TypeDecorator` (`UTCDateTime`) for the UTC round trip | `DateTime(timezone=True)` | SQLite ignores the flag and returns naive values. |
| | A pydantic validator that re-attaches UTC | ORM loads don't run validators on SQLModel table models, so values read back would stay naive. |
| | Storing ISO strings or epoch integers | Loses SQLAlchemy's datetime handling and makes later queries and migrations awkward. |
| Python-side `default_factory` and `onupdate` | `server_default` / `server_onupdate`, SQLite triggers | The issue says timestamps are maintained by the application layer. SQLite has no `ON UPDATE` and its `CURRENT_TIMESTAMP` has one-second resolution. |
| | A `before_flush` session event | Works, but is global, harder to reason about and unnecessary when the column `onupdate` does the job. |
| Naming convention set on `SQLModel.metadata` | A separate `MetaData` and SQLAlchemy registry for `MilesModel` | SQLModel 0.0.50 supports it only through less-travelled paths; one well-known metadata is simpler for Alembic and later epics. |
| Listener on the engine instance | Listener on the `Engine` class | A class-level listener is process-global state and would fire for any engine, including ones tests build for other purposes. |
| `iter_session(engine)` generator | A module-level engine plus argument-free `get_session()` | Needs import-time or global settings, which T2 ruled out; `create_app(settings)` in T5 owns the engine. |
| | A factory returning a dependency closed over the engine | T5 creates the engine at app startup, after routes are declared, so a closure doesn't fit. |
| No auto-commit in the session provider | Commit on successful request | Hides write boundaries; nothing in the scope asks for it and it's easy for T5 or a later epic to add deliberately. |
| Default pool, no WAL or other pragmas | WAL mode, busy timeout, `StaticPool` | Not in the scope. Build only what is stated. |

## Acceptance criteria

- [ ] `src/miles/db/` exists with the engine factory, session provider, base model, shared metadata and registry module described above.
- [ ] O5: a test-only model subclassing the base gets an `id` and both timestamps on insert; `updated_at` advances on update while `created_at` doesn't; timestamps read back are timezone-aware UTC (tests 7 to 9).
- [ ] A foreign key violation is rejected with `IntegrityError` (test 3), and `PRAGMA foreign_keys` is `1` on every connection (test 2).
- [ ] Constraints created from a test-only model carry names from the naming convention (test 11).
- [ ] The `engine` fixture disposes the engine before the temp directory is cleaned up, and the database file can be deleted after disposal (test 5). The suite leaves no undeletable temp files on Windows.
- [ ] A session can be used from a worker thread (test 4).
- [ ] The registry module registers no tables (test 14).
- [ ] `miles.db` imports only `miles.config` from the rest of `miles`, and nothing under `src/` calls `create_all` (tests 15 to 17).
- [ ] No domain tables, placeholder models, Alembic files, `alembic.ini`, FastAPI app or new settings are added.
- [ ] `pyproject.toml` dependencies and `uv.lock` are unchanged.
- [ ] Tests written and passing: `npm run check` passes locally on Windows.
- [ ] CI green on the PR (backend and frontend jobs).
- [ ] Permanent documentation updated: the `miles.db` package and module docstrings state the conventions (subclass `MilesModel`, import the model in `miles.db.models`, never call `create_all`, timestamps are aware UTC). `docs/architecture.md` and the README are T12's and are not touched here.

## Design notes

### Data shapes

Columns every table gets from `MilesModel`:

| Column | SQLite storage | Python value | Nullable |
|---|---|---|---|
| `id` | `INTEGER PRIMARY KEY` | `int` (`None` before insert) | no |
| `created_at` | `DATETIME` text, UTC, no zone | aware `datetime`, UTC | no |
| `updated_at` | `DATETIME` text, UTC, no zone | aware `datetime`, UTC | no |

Public surface of `miles.db` that T4 and T5 build on:

```python
create_db_engine(settings: Settings) -> Engine
iter_session(engine: Engine) -> Iterator[Session]
MilesModel            # base class for table models
metadata              # shared MetaData (SQLModel.metadata) with NAMING_CONVENTION
NAMING_CONVENTION     # dict
UTCDateTime           # column type for any later aware-UTC datetime column
utc_now() -> datetime
```

### Edge cases and hazards

- **`updated_at` only moves when a row is actually updated.** A commit with no changed columns emits no `UPDATE`, so `updated_at` stays. That is the intended meaning.
- **`created_at` and `updated_at` on insert** come from two clock calls and may differ by microseconds. Tests assert `updated_at >= created_at` on insert, not equality, unless the clock is patched.
- **Clock control in tests.** The now wrapper must look up `utc_now` at call time. If it captured the function at class-definition time, monkeypatching would silently do nothing and the "advances" test would depend on clock resolution.
- **Check constraints need explicit names.** With the `ck` template using `%(constraint_name)s`, an unnamed `CheckConstraint` raises at DDL time. That is deliberate: it forces later epics to name them. Note it in the `base.py` docstring.
- **Test models share the production metadata.** Any test-only table model registers on `SQLModel.metadata` for the life of the pytest process. Consequences: test tables use a `test_` name prefix; `create_all` in tests always passes `tables=[...]`; the "registry is empty" check runs in a subprocess. T4 should keep this in mind for any autogenerate assertion (run it in a subprocess or filter the `test_` prefix).
- **`UTCDateTime` in migrations (handoff to T4).** Alembic autogenerate will render this column type as `miles.db.base.UTCDateTime()`. T4's `script.py.mako` needs the matching import alongside SQLModel's column types, or T4 can set a render hook. This task doesn't add Alembic files; the note is here so T4 doesn't discover it at ML-02.
- **Parent directory.** `create_db_engine` doesn't create it. Connecting to a path whose directory is missing fails with SQLite's "unable to open database file". T4's first-run function creates the directory before connecting; tests here use `tmp_path`, which exists.
- **Windows file locking (hazard 28).** Any test that builds its own engine (rather than using the fixture) must dispose it in a `try/finally` or by using the fixture.
- **Locked versions.** `sa_type` with a `TypeDecorator` and `onupdate` through `sa_column_kwargs` are untested here on the locked versions (SQLModel 0.0.50, SQLAlchemy 2.1.10, pydantic 2.14.4, Python 3.15). If either misbehaves, a mapper-level `before_update` listener on `MilesModel` subclasses (`propagate=True`) is the fallback for `updated_at`; it keeps the same public behaviour. Don't fall back to `server_default`, triggers or a dependency change; report it in the PR instead.

### Out of scope (belongs to other tasks)

- Alembic, `alembic.ini`, the baseline revision, first-run creation, the current-revision helper (T4, #23).
- `create_app`, the session as a route dependency, engine lifecycle in the app, `/api/health` (T5, #24).
- `docs/architecture.md` and README changes (T12, #31).
- WAL mode, busy timeouts, backups, soft delete, UUID ids, any domain table.

## Assumptions

- ASSUMED: The base class is named `MilesModel` (because `BaseModel` collides with pydantic's and the issue leaves names open).
- ASSUMED: Module names are `engine.py`, `session.py`, `base.py` and `models.py` (registry) under `src/miles/db/` (because the issue suggests engine, session, base model and registry modules without fixing names).
- ASSUMED: The shared metadata is `SQLModel.metadata` with the naming convention set on it, not a separate `MetaData` (because it is the simplest arrangement SQLModel and Alembic both support, and there is one database).
- ASSUMED: The naming convention is the standard SQLAlchemy/Alembic five-key set shown above (because the scope requires a convention but doesn't specify one).
- ASSUMED: UTC round trip is done by a `UTCDateTime` `TypeDecorator`, which rejects naive datetimes on write (because SQLite drops timezone info, and silently guessing a zone for a naive value would hide bugs in later calendar and rule code).
- ASSUMED: "Maintained by the application layer" means Python-side column `default` and `onupdate` callables, with no SQL defaults or triggers (because that is the issue's constraint and SQLite has no `ON UPDATE`).
- ASSUMED: The session provider is a generator taking the engine explicitly, `iter_session(engine)`, and T5 writes the thin FastAPI dependency around it (because T5 owns the engine's lifecycle and the issue says the provider is not wired to an app here).
- ASSUMED: The session provider never commits automatically; callers commit (because the scope doesn't ask for auto-commit and explicit writes are the conservative choice).
- ASSUMED: The engine factory doesn't create the database's parent directory and doesn't connect (because first-run creation is explicitly T4's).
- ASSUMED: No WAL mode, busy timeout or other pragmas beyond `foreign_keys` (because the scope names only foreign key enforcement).
- ASSUMED: The shared `engine` pytest fixture goes in `tests/conftest.py` (because T4 and T5 need the same dispose-before-cleanup behaviour and the T2 fixtures already live there).
- ASSUMED: "Permanent documentation updated" is met by package and module docstrings (because `docs/architecture.md` and the README are assigned to T12, which documents the merged code).
- ASSUMED: Test-only models live on the shared metadata with a `test_` table prefix and are created with `create_all(tables=[...])` (because the issue allows `create_all` on throwaway test models, and a separate test metadata would mean the tests don't exercise the real base).

## Open Questions

None blocking. Two points the owner may want to confirm at review; each has an assumption above:

1. Rejecting naive datetimes on write (rather than treating them as UTC). Stricter, and later epics must always pass aware values.
2. No auto-commit in the session provider. T5 or a later epic can add a commit-on-success wrapper if that turns out to be the preferred style.
