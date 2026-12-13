# PR #50: Storage core (SQLite engine, sessions and base model)

Issue #22 (T3 of epic #19) · Branch `feat/issue-22-storage-core` · Plan `plan/issue-22-storage-core.md` · Summarises code at `e7d012c` · Review: approved in round 1

## 1. Criticality
Criticality: high

- Raised from med to high by /autoship: two planner assumptions affect persisted data (datetimes without a timezone are refused on write, and sessions never commit automatically), which the pipeline rates at least high. The axis scores below are the summary's own. Verify passed all 15 rows.
- Technical risk: med. This is shared foundation code that every later table builds on. A subtle mistake here would show up later as wrong times on entries, or links between records that point at nothing. Today nothing in MILES uses it: there are no tables, no stored data and no running app, so a mistake found now is undone by reverting the PR.
- Design decisions: low. Nothing a user sees or does changes (§3).
- Considered higher: high, because conventions such as constraint names and id behaviour get expensive to change once tables hold real data. It doesn't apply yet, because this PR adds no table or migration and touches no stored data.
- Criteria resting only on testing-table rows: 11, 14, 15

Row 11 checks that the shared test fixture releases the database file before cleanup. Row 14 checks that no dependencies, tables, migrations or settings were added. Row 15 checks that the full check passes on Windows, which CI (Linux only) can't show. The other criteria are covered by automated tests, by CI itself, or by the docstrings in the diff.

## 2. What was built

### 2.1 The problem

MILES could read its settings but had no way to open its database. Each later epic adds tables, and without shared rules each would invent its own ids, timestamps and connection setup. SQLite makes some of that easy to get wrong: it ignores links between records unless told otherwise, and it forgets which timezone a time was in. This PR settles those rules once, in a new `miles.db` package, before the first table exists.

### 2.2 Opening the database

Code that needs the database hands MILES's settings to `create_db_engine` (`src/miles/db/engine.py`) and gets back an engine, the object that manages connections to the file. Building it touches nothing on disk; the file is only opened on first use. Every connection has foreign key enforcement switched on, so a record can't refer to another that doesn't exist. A connection can also move between threads, because the web server coming in T5 runs requests on worker threads.

It doesn't create the folder the database lives in. First-run creation is T4's job, so until then a missing folder gives SQLite's "unable to open database file" error.

### 2.3 Working with the database safely

`iter_session` (`src/miles/db/session.py`) lends out one session, a unit of database work, and always closes it afterwards, even after an error. Anything not explicitly saved is thrown away. T5 will wrap it so that each web request gets its own session.

### 2.4 What every record has in common

Every future table extends `MilesModel` (`src/miles/db/base.py`). That gives each record a number assigned by the database, a created time and an updated time. The updated time moves whenever the record changes; the created time stays put.

Times are always stored in UTC and come back marked as UTC, through a column type called `UTCDateTime`. A time in another timezone is converted. A time with no timezone is refused with an error, not guessed at.

### 2.5 Groundwork for migrations

SQLite can only change a constraint later if it has a name, so the package gives constraints predictable names. `src/miles/db/models.py` is the one place where future tables are listed, so that the migration tool (T4) can find them. It lists none yet.

### 2.6 Built vs. planned

Execute reported no deviations, and I found none of substance. The planned fallback for `updated_at` wasn't needed. One detail differs from the issue's wording: `created_at` is set when the record is created in memory, not at the moment it is inserted (§4.1).

The branch also adds three guard tests: `miles.db` loads no higher layer (API, launcher, webview), it imports only `miles.config` from the rest of MILES, and nothing in `src/` creates tables outside migrations.

## 3. Design decisions

There are none that users experience: this is internal groundwork with no screen, command or stored data. Two planner assumptions do set rules for later features, so they need the owner's confirmation:

1. **Times without a timezone are refused.** Later code that forgets a timezone gets an error, not a silently shifted time. This applies to searches as well as saves. The alternative was to treat such times as UTC. The calendar and rules epics will feel this most.
2. **Nothing is saved automatically.** Code must save explicitly. If a later feature forgets, the user's change is lost without an error. The alternative was to save after each successful request, which T5 can still add on purpose.

## 4. Technical notes

### 4.1 Behaviour to know about

I confirmed each of these by running it against the branch.

- **`created_at` is the time the object was built.** An object built at 12:00 and saved at 13:00 records 12:00. The gap is normally milliseconds. It would matter only if later code builds a record and holds it for a while before saving.
- **Raw SQL updates skip `updated_at`.** Changes made through the model, or through SQLAlchemy's `update()`, move it. Hand-written SQL doesn't, so data migrations must set it themselves.
- **Saving with no changes leaves `updated_at` alone.** This is intended.
- **Ids can be reused.** If the newest record is deleted, the next one gets the same id. Links inside the database are protected by foreign keys, but an id kept anywhere else (a log, an export, a saved link, the AI's notes) could end up pointing at a different record. Preventing this needs SQLite's `AUTOINCREMENT`, and is easiest to decide before the first real table in ML-02.
- **Some unique rules can end up with the same name.** Names use only the first column, so two multi-column unique rules on one table that start with the same column get the same name. SQLite accepts this without complaint, and a later migration couldn't tell them apart. The foreign key template uses the same first-column pattern. The workaround is to name such constraints explicitly.
- **Check constraints must be named by hand.** Otherwise MILES fails as soon as the model class is defined. This is deliberate. The `base.py` docstring says the error comes later, when the table is created; that wording is slightly off.

### 4.2 Test coverage gap

`test_session_is_usable_from_a_worker_thread` would pass even if the line it is meant to protect (`check_same_thread=False`) were deleted, because the locked SQLAlchemy version already uses that setting for file databases. The behaviour is right today; the test just doesn't guard that line.

### 4.3 Handoff to T4 (#23)

- Generated migrations are expected to refer to `miles.db.base.UTCDateTime()`, so T4's revision template must import `miles.db.base`. Without it, the first migration that adds a table would fail when it runs. This comes from the plan and the reviewer; it can't be tested until Alembic is set up.
- Test tables share the production table list (`SQLModel.metadata`) while the test suite runs. T4's autogenerate tests should run in a separate process or ignore tables starting with `test_`.

### 4.4 Other choices

These were planner assumptions: the names `MilesModel`, `engine`, `session`, `base` and `models`; one shared metadata object; the standard five-key naming convention; timestamps set in Python and not by SQL defaults or triggers; no SQLite tuning beyond foreign keys (no WAL mode or busy timeout); a shared `engine` test fixture; and docstrings as the permanent documentation, because T12 (#31) owns `docs/architecture.md` and the README.

## 5. Check before merging

1. Confirm the two rules in §3: times without a timezone are refused, and nothing is saved automatically.
2. Decide whether reusing the id of a deleted record is acceptable (§4.1). It doesn't block this PR, but should be settled before ML-02 adds a table.

CI's backend and frontend jobs passed on `e7d012c`.

## 6. Proposed doc changes

For Finish & Cleanup to apply. Nothing here is applied yet.

1. **`docs/TESTING_AND_EVALUATION.md`**: add the §7 table as a new section, "4. Manual Storage Core Testing (dev/test-only)", with its intro and a Contents entry. Drop the `#` and `Verified` columns to match the other sections, and drop row 14, which only makes sense on this branch. No existing rows need replacing. The `Local verification setup` section needs no change.
2. **`docs/TODO.md`**, under "Core platform (ML-01)", each marked "(From PR #50.)":
   - **T4 (#23) migration template.** `script.py.mako` must import `miles.db.base`, because autogenerate is expected to render `miles.db.base.UTCDateTime()`. Autogenerate tests need a subprocess or a `test_` prefix filter, because test models share `SQLModel.metadata`.
   - **Decide on id reuse before ML-02's first table.** Without `AUTOINCREMENT`, SQLite gives a deleted highest id to the next row.
   - **Composite constraint names.** The `uq` and `fk` templates use only the first column, so two composite unique constraints starting with the same column silently get the same name. Name them explicitly, or widen the templates before the first table.
   - **`base.py` docstring.** An unnamed `CheckConstraint` raises when the model class is defined, not when its table is created.
   - **Worker-thread test.** It doesn't fail if `check_same_thread=False` is removed. Assert the setting directly.
   - **T12 (#31) docs:** cover the storage conventions in the `miles.db` docstrings, plus two that aren't there: raw SQL doesn't update `updated_at`, and `created_at` is set when the object is built.
3. **README and `docs/architecture.md`**: no change here; they belong to T12.

## 7. Manual testing for this branch

These are all new behaviours with no existing rows. Run `npm run setup` first, then run every command in Git Bash from the worktree root. No row needs the app running. Commands that open a database use a new temporary folder and synthetic data. `uv` may also print a `VIRTUAL_ENV ... will be ignored` warning, which doesn't matter.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | The database file isn't created until it's used | `uv run python -c $'import tempfile, pathlib\nfrom sqlalchemy import text\nfrom miles.config import Settings\nfrom miles.db import create_db_engine\np = pathlib.Path(tempfile.mkdtemp()) / "t.db"\ne = create_db_engine(Settings(db_path=p))\nprint("after build:", p.exists())\nwith e.begin() as c:\n    c.execute(text("CREATE TABLE t (x INTEGER)"))\nprint("after use:", p.exists())\ne.dispose()'` | Prints `after build: False`, then `after use: True` | cli | ✅ auto: `after build: False`, then `after use: True` |
| 2 | A missing folder gives an error and isn't created | `uv run python -c $'import tempfile, pathlib\nfrom miles.config import Settings\nfrom miles.db import create_db_engine\np = pathlib.Path(tempfile.mkdtemp()) / "missing" / "t.db"\ne = create_db_engine(Settings(db_path=p))\ntry:\n    e.connect()\nexcept Exception as x:\n    print(type(x).__name__, x.orig)\nprint("folder created:", p.parent.exists())'` | Prints `OperationalError unable to open database file`, then `folder created: False` | cli | ✅ auto: `OperationalError unable to open database file`, then `folder created: False` |
| 3 | Foreign keys are enforced on every connection, and a link to a missing record is refused | `uv run python -c $'import tempfile, pathlib\nfrom sqlalchemy import text\nfrom sqlmodel import Field, Session\nfrom miles.config import Settings\nfrom miles.db import MilesModel, create_db_engine, metadata\nclass Parent(MilesModel, table=True):\n    pass\nclass Child(MilesModel, table=True):\n    parent_id: int = Field(foreign_key="parent.id")\ne = create_db_engine(Settings(db_path=pathlib.Path(tempfile.mkdtemp()) / "t.db"))\nmetadata.create_all(e)\nwith e.connect() as a, e.connect() as b:\n    print(a.scalar(text("PRAGMA foreign_keys")), b.scalar(text("PRAGMA foreign_keys")))\nwith Session(e) as s:\n    s.add(Child(parent_id=999))\n    try:\n        s.commit()\n        print("saved")\n    except Exception as x:\n        print(type(x).__name__, x.orig)\ne.dispose()'` | Prints `1 1`, then `IntegrityError FOREIGN KEY constraint failed`. Doesn't print `saved` | cli | ✅ auto: `1 1`, then `IntegrityError FOREIGN KEY constraint failed`; no `saved` |
| 4 | Saving a record gives it an id and UTC times; a later change moves only the updated time | `uv run python -c $'import tempfile, pathlib, time\nfrom sqlmodel import Session, select\nfrom miles.config import Settings\nfrom miles.db import MilesModel, create_db_engine, metadata\nclass Item(MilesModel, table=True):\n    name: str = "synthetic"\ne = create_db_engine(Settings(db_path=pathlib.Path(tempfile.mkdtemp()) / "t.db"))\nmetadata.create_all(e)\nwith Session(e) as s:\n    s.add(Item())\n    s.commit()\nwith Session(e) as s:\n    i = s.exec(select(Item)).one()\n    c, u = i.created_at, i.updated_at\n    print("id", i.id, "offsets", c.utcoffset(), u.utcoffset())\n    time.sleep(1.1)\n    i.name = "changed"\n    s.commit()\nwith Session(e) as s:\n    i = s.exec(select(Item)).one()\n    print("created unchanged:", i.created_at == c)\n    print("updated moved by 1s or more:", (i.updated_at - u).total_seconds() >= 1)\ne.dispose()'` | Prints `id 1 offsets 0:00:00 0:00:00`, then `created unchanged: True`, then `updated moved by 1s or more: True` | cli | ✅ auto: `id 1 offsets 0:00:00 0:00:00`, then `True` for both checks |
| 5 | A time in another timezone is stored as the same moment in UTC | `uv run python -c $'import tempfile, pathlib\nfrom datetime import datetime, timedelta, timezone\nfrom sqlalchemy import text\nfrom sqlmodel import Field, Session, select\nfrom miles.config import Settings\nfrom miles.db import MilesModel, UTCDateTime, create_db_engine, metadata\nclass Item(MilesModel, table=True):\n    due: datetime = Field(sa_type=UTCDateTime)\ne = create_db_engine(Settings(db_path=pathlib.Path(tempfile.mkdtemp()) / "t.db"))\nmetadata.create_all(e)\nwith Session(e) as s:\n    s.add(Item(due=datetime(2030, 6, 1, 9, 30, tzinfo=timezone(timedelta(hours=10)))))\n    s.commit()\nwith Session(e) as s:\n    print(s.exec(select(Item)).one().due)\n    print(s.scalar(text("SELECT due FROM item")))\ne.dispose()'` | Prints `2030-05-31 23:30:00+00:00`, then the raw stored value `2030-05-31 23:30:00.000000` | cli | ✅ auto: `2030-05-31 23:30:00+00:00`, then raw `2030-05-31 23:30:00.000000` |
| 6 | A time with no timezone is refused | `uv run python -c $'import tempfile, pathlib\nfrom datetime import datetime\nfrom sqlmodel import Field, Session, select\nfrom miles.config import Settings\nfrom miles.db import MilesModel, UTCDateTime, create_db_engine, metadata\nclass Item(MilesModel, table=True):\n    due: datetime = Field(sa_type=UTCDateTime)\ne = create_db_engine(Settings(db_path=pathlib.Path(tempfile.mkdtemp()) / "t.db"))\nmetadata.create_all(e)\nwith Session(e) as s:\n    s.add(Item(due=datetime(2030, 6, 1, 9, 30)))\n    try:\n        s.commit()\n    except Exception as x:\n        print(type(x.orig).__name__, x.orig)\nwith Session(e) as s:\n    print("rows saved:", len(s.exec(select(Item)).all()))\ne.dispose()'` | Prints `ValueError naive datetime datetime.datetime(2030, 6, 1, 9, 30) rejected: use a timezone-aware datetime`, then `rows saved: 0` | cli | ✅ auto: `ValueError naive datetime ... rejected: use a timezone-aware datetime`, then `rows saved: 0` |
| 7 | Only explicitly committed work is kept | `uv run python -c $'import tempfile, pathlib\nfrom sqlmodel import Session, select\nfrom miles.config import Settings\nfrom miles.db import MilesModel, create_db_engine, iter_session, metadata\nclass Item(MilesModel, table=True):\n    name: str\ne = create_db_engine(Settings(db_path=pathlib.Path(tempfile.mkdtemp()) / "t.db"))\nmetadata.create_all(e)\nfor s in iter_session(e):\n    s.add(Item(name="kept"))\n    s.commit()\n    s.add(Item(name="dropped"))\n    s.flush()\nwith Session(e) as s:\n    print([i.name for i in s.exec(select(Item)).all()])\ne.dispose()'` | Prints `['kept']` | cli | ✅ auto: `['kept']` |
| 8 | Constraints get predictable names | `uv run python -c $'from sqlalchemy import CheckConstraint\nfrom sqlalchemy.schema import CreateTable\nfrom sqlmodel import Field\nfrom miles.db import MilesModel\nclass Parent(MilesModel, table=True):\n    pass\nclass Thing(MilesModel, table=True):\n    __table_args__ = (CheckConstraint("size > 0", name="size_positive"),)\n    code: str = Field(unique=True)\n    label: str = Field(index=True)\n    size: int\n    parent_id: int = Field(foreign_key="parent.id")\nddl = str(CreateTable(Thing.__table__))\nfor n in ["pk_thing", "uq_thing_code", "fk_thing_parent_id_parent", "ck_thing_size_positive"]:\n    print(n, ("CONSTRAINT " + n + " ") in ddl)\nprint([i.name for i in Thing.__table__.indexes])'` | Prints `pk_thing True`, `uq_thing_code True`, `fk_thing_parent_id_parent True` and `ck_thing_size_positive True` on separate lines, then `['ix_thing_label']` | cli | ✅ auto: all four constraint names `True`, then `['ix_thing_label']` |
| 9 | A check constraint with no name is refused | `uv run python -c $'from sqlalchemy import CheckConstraint\nfrom miles.db import MilesModel\ntry:\n    class Thing(MilesModel, table=True):\n        __table_args__ = (CheckConstraint("size > 0"),)\n        size: int\n    print("accepted")\nexcept Exception as x:\n    print(type(x).__name__, x)'` | Prints `InvalidRequestError Naming convention including %(constraint_name)s token requires that constraint is explicitly named.` Doesn't print `accepted` | cli | ✅ auto: `InvalidRequestError` with the expected message; no `accepted` |
| 10 | A session opened on one thread works on another | `uv run python -c $'import tempfile, pathlib\nfrom concurrent.futures import ThreadPoolExecutor\nfrom sqlalchemy import text\nfrom sqlmodel import Session\nfrom miles.config import Settings\nfrom miles.db import create_db_engine\ne = create_db_engine(Settings(db_path=pathlib.Path(tempfile.mkdtemp()) / "t.db"))\nwith Session(e) as s, ThreadPoolExecutor(1) as pool:\n    print(s.scalar(text("SELECT 1")), pool.submit(s.scalar, text("SELECT 2")).result())\ne.dispose()'` | Prints `1 2` with no error | cli | ✅ auto: `1 2`, no error |
| 11 | The shared test fixture releases the database file before its folder is deleted (run on Windows; Linux can't show a failure) | `D="$(cygpath -m "$(mktemp -d)")/bt"; uv run pytest -q -p no:cacheprovider -o tmp_path_retention_policy=failed --basetemp="$D" tests/test_db_engine.py tests/test_db_base.py; echo "leftover databases:"; find "$D" -name '*.db'` | pytest prints `16 passed`. `leftover databases:` is the last line, with no file paths after it | cli | ✅ auto: `16 passed`; nothing listed after `leftover databases:` (Windows 11) |
| 12 | The table list is empty and loads no app or window code | `uv run python -c $'import sys\nimport miles.db.models\nfrom miles.db import metadata\nprint(list(metadata.tables), [m for m in sys.modules if m.startswith(("miles.api", "miles.desktop", "miles.cli", "webview"))])'` | Prints `[] []` | cli | ✅ auto: `[] []` |
| 13 | The backend tests pass without creating a real database | `uv run pytest -q; ls private` | pytest prints `43 passed`. `ls` then reports `No such file or directory`, because this worktree has no `private` folder and the tests don't create one | cli | ✅ auto: `43 passed`; `ls` reports no `private` folder |
| 14 | No dependency, table, migration, app or setting was added | `git diff --name-only origin/main...HEAD -- . ':!docs' ':!plan'` | Prints exactly these nine paths: `src/miles/db/__init__.py`, `src/miles/db/base.py`, `src/miles/db/engine.py`, `src/miles/db/models.py`, `src/miles/db/session.py`, `tests/conftest.py`, `tests/test_db_base.py`, `tests/test_db_engine.py`, `tests/test_db_imports.py`. So `pyproject.toml`, `uv.lock` and `src/miles/config.py` are unchanged, and there is no `alembic.ini` | cli | ✅ auto: exactly the nine listed paths; no `alembic.ini` |
| 15 | The full check passes on Windows | On Windows 11: `npm run check; echo "exit $?"` | ruff prints `All checks passed!`, pytest prints `43 passed`, vitest reports `2 passed` tests, Vite reports a build into `dist/`, and the last line is `exit 0` | cli | ✅ auto: ruff `All checks passed!`, pytest `43 passed`, vitest `2 passed`, build into `dist/`, `exit 0` (Windows 11) |

### Verification run

- Commit: d76ad8d · Date: 2026-12-13 · Result: PASS
- ✅ 15 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Ready to merge?

**Yes, once Verify passes.** The branch does what the issue asked, and no code change is needed first. The id reuse, composite naming and worker-thread test points are cheap to fix before the first real table, and §6 records them as follow-ups.
