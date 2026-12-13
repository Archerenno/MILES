# Testing and Evaluation

Running record of how each feature in MILES is verified by hand. Automated checks run with `npm run check` locally and in CI; the sections below cover what those can't (or what is worth confirming manually). Use synthetic data only.

## Local verification setup

Read by `/verify` (format in `.claude/skills/verify/SKILL.md`). Keep it current: a PR that changes how the app starts, or adds test data or accounts, updates this section too.

- Before first start: `npm run setup`          (a fresh worktree has no `.venv` or `frontend/node_modules`)
- Start: `npm --prefix frontend run dev -- --strictPort`          (run from the worktree root)
- Ready when: `http://localhost:5173/` returns 200
- Startup timeout: 60 s
- Base URL: http://localhost:5173
- Allowed hosts: localhost, 127.0.0.1
- Test accounts: none (single user, no sign-in)
- Verify: on

This starts only the UI dev server, because MILES has no backend server yet. Until one exists, `/api/...` requests return 502. The task that adds it (T5 or T7 of epic #19) must add its start command here.

`--strictPort` makes the start fail if port 5173 is already in use. Without it, Vite silently moves to the next port, and Verify could test another worktree's app. Use `localhost` rather than `127.0.0.1` for the UI, because on Windows the dev server may listen on IPv6 only.

Use synthetic data only. Run from the feature worktree, which has no `.env` or `private/` folder of its own, never from a checkout that holds real data.

## Contents

1. [Manual Python Foundation Testing (dev/test-only)](#1-manual-python-foundation-testing-devtest-only)
2. [Manual Settings and Test Isolation Testing (dev/test-only)](#2-manual-settings-and-test-isolation-testing-devtest-only)
3. [Manual Frontend Scaffold Testing (dev/test-only)](#3-manual-frontend-scaffold-testing-devtest-only)
4. [Manual Storage Core Testing (dev/test-only)](#4-manual-storage-core-testing-devtest-only)

## 1. Manual Python Foundation Testing (dev/test-only)

Covers the `miles` package skeleton, the locked dependency set, the npm task runner, repo hygiene and the CI `backend` job (PR #33, issue #20). CI only covers Linux, so the Windows rows must be run by hand.

| Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|
| Fresh setup on Windows | In a clean checkout on Windows 11 with uv and Node 26 installed, delete `.venv\` if it exists, then run `npm run setup` in `cmd.exe` | uv creates `.venv\` using Python 3.15.x and installs packages without errors, then `npm ci` installs the frontend packages without errors. `git status` shows no change to `uv.lock` or `frontend/package-lock.json` | cli |
| Full check passes | After setup, run `npm run check` in `cmd.exe` | `ruff check` prints `All checks passed!`, `ruff format --check` reports all files already formatted, `tsc --noEmit` prints nothing, pytest and vitest each report that all tests passed, and Vite reports a build into `dist/`. Exit code 0 | cli |
| Version from metadata | `uv run python -c "import miles; print(miles.__version__, miles.__file__)"` | Prints `0.1.0` and a path ending in `src\miles\__init__.py` | — |
| Webview guard fails on a top-level import | Create `src/miles/_tmp.py` containing `import webview`, run `npm run test`, then delete the file | `test_no_module_imports_webview_at_top_level` fails with `top-level webview imports found: ['src\\miles\\_tmp.py:1']` (or the `/` form on Linux) | — |
| Webview guard allows a lazy import | Create `src/miles/_tmp.py` containing `def f():\n    import webview`, run `npm run test`, then delete the file | All tests pass | cli |
| Lint failure is reported | Add a line `import os` (unused) to `src/miles/__init__.py`, run `npm run lint`, then revert | `ruff check` reports an `F401` error saying `os` is imported but unused and the script exits non-zero (the format check doesn't run) | — |
| Format script fixes formatting | Change `__version__ = version("miles")` to `__version__=version( "miles" )`, run `npm run lint` (fails on format), then `npm run format`, then `npm run lint` again | The first lint fails with `Would reformat: src/miles/__init__.py`. `format` reports `1 file reformatted`. The second lint passes. `git diff` is empty afterwards | — |
| CI rejects a stale lock | On a scratch branch, add a dependency to `pyproject.toml` by hand without running `uv sync`, push, and open a draft PR | CI `backend` job fails at the `uv sync --locked` step with a message that the lockfile needs to be updated | — |
| CI runs on PRs and main | Open any PR, or look at the Actions tab after a merge to `main` | A `CI / backend` run appears and passes in well under five minutes (about 12 s on PR #33) | — |
| Ignore rules | Create `test.db`, `test.db-wal`, `node_modules/x`, `htmlcov/index.html` and `.coverage` at the repo root, run `git status --porcelain`, then delete them | None of the created files appear in the output | — |
| LF normalisation | Run `git add --renormalize . && git status` on a clean checkout | No files are shown as modified | — |

## 2. Manual Settings and Test Isolation Testing (dev/test-only)

Covers `miles.config` (`Settings`, `load_settings()`), `.env.example` and the suite-wide isolation fixture in `tests/conftest.py` (PR #35, issue #21), plus the private-folder setting `MILES_PRIVATE_DIR` (PR #62, issue #53). The automated tests deliberately block the default `.env` lookup, so only these rows prove that a plain `load_settings()` reads the repo root's `.env`.

Run these from the repo root after `npm run setup`, with synthetic values only. Several rows create and delete `.env`, so use a separate clean worktree, or move any real `.env` aside first (`move .env .env.bak` / `mv .env .env.bak`) and restore it afterwards.

The rows about the private folder use a Git Bash helper called **SHOW**. Run them in a clean worktree: before starting, `ls -d .env private` must report that neither exists, and `env | grep MILES_` must print nothing. Define SHOW once per shell, from the repo root:

```bash
ROOT="$PWD"
SHOW() { uv run --frozen --project "$ROOT" python -c "from miles.config import load_settings as l; s=l(); print(s.private_dir, s.db_path, s.private_dir.exists(), sep='\n')"; }
```

It prints three lines: the private folder, the database path, and whether the private folder exists. A `VIRTUAL_ENV` warning from uv can be ignored.

| Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|
| Defaults with no `.env` and no variables | With no `.env` at the repo root and no `MILES_*` variables set, run `uv run python -c "from miles.config import load_settings as l; s=l(); print(s.db_path, s.port)"` | Prints `<repo root>\private\miles.db 8765` (or `/` on Linux). The path is absolute. No `private/miles.db` file is created | cli |
| `.env` values are used | Create `.env` at the repo root containing `MILES_PORT=9001` and `MILES_DB_PATH=C:/tmp/synthetic.db` (Linux: `/tmp/synthetic.db`), then run the command above | Prints `C:\tmp\synthetic.db 9001` (Linux: `/tmp/synthetic.db 9001`) | cli |
| Shell variable overrides `.env` | With the `.env` above still present, run in bash `MILES_PORT=9002 uv run python -c "..."` (PowerShell: `$env:MILES_PORT='9002'; uv run python -c "..."; Remove-Item Env:MILES_PORT`) | Port printed is `9002`. The db path still comes from `.env` | cli |
| Relative path resolves against the repo root, not the cwd | Set `.env` to `MILES_DB_PATH=data/x.db`, `cd` into `src`, run `uv run python -c "from miles.config import load_settings as l; print(l().db_path)"` | Prints `<repo root>\data\x.db`, not `<repo root>\src\data\x.db` | cli |
| Unknown keys ignored | Set `.env` to `SOME_OTHER_KEY=abc`, `MILES_NOT_A_FIELD=abc`, `MILES_PORT=9003`, then run the first command | Prints port `9003` with no error or warning | cli |
| Invalid port fails at load time, not at import | In bash: `MILES_PORT=abc uv run python -c "import miles.config; print('imported')"`, then `MILES_PORT=abc uv run python -c "from miles.config import load_settings; load_settings()"` | The first prints `imported` and exits 0. The second exits non-zero with a pydantic `ValidationError` for `port` ("Input should be a valid integer") | cli |
| Missing `.env` is not an error | Delete `.env`, run the first command | Prints the defaults. No error | cli |
| `.env.example` matches the defaults | `cp .env.example .env`, run the first command, then delete `.env` | Prints exactly the same as the "Defaults" row | cli |
| Tests don't see the developer's shell or real `.env` | Create `.env` with `MILES_PORT=1234`, then in bash run `MILES_PORT=4321 npm run check` (PowerShell: set `$env:MILES_PORT='4321'` first) | All checks and tests pass. Afterwards no `private/miles.db` exists (`dir private` / `ls private` shows no new `.db` file) | cli |
| Full check on Windows | On Windows 11 in `cmd.exe`, run `npm run check` | ruff, the format check and the typecheck pass, pytest and vitest report that all tests passed, and the frontend builds. Exit code 0 | cli |
| Private folder: default, nothing created | `SHOW; ls -d private` | `<repo root>\private`, `<repo root>\private\miles.db`, `False`. Then `ls` reports that `private` doesn't exist | cli |
| Private folder: a relative value resolves against the repo root, not the cwd | `(cd src && MILES_PRIVATE_DIR=data/exports SHOW)` | First line is `<repo root>\data\exports`, with no `src` in it. Third line is `False` | cli |
| Private folder: an absolute value is kept, and the database doesn't follow it | `MILES_PRIVATE_DIR=C:/invented/exports SHOW` | `C:\invented\exports`, then `<repo root>\private\miles.db`, then `False` | cli |
| Private folder: the repo root's `.env` is read, and a shell variable beats it | `echo 'MILES_PRIVATE_DIR=data/from-dotenv' > .env; SHOW; MILES_PRIVATE_DIR=data/from-shell SHOW; rm .env` | The first run's first line is `<repo root>\data\from-dotenv`. The second run's first line is `<repo root>\data\from-shell` | cli |
| Private folder: `.env.example` gives the defaults | `cp .env.example .env; SHOW; rm .env` | Same three lines as the "Private folder: default" row | cli |
| Private folder: tests ignore the developer's `.env` and shell | `echo 'MILES_PRIVATE_DIR=data/from-dotenv' > .env; MILES_PRIVATE_DIR=data/from-shell uv run --frozen pytest -q; rm .env; ls -d data private` | pytest reports that all tests passed. `ls` reports that neither `data` nor `private` exists | cli |

## 3. Manual Frontend Scaffold Testing (dev/test-only)

Covers the `frontend/` toolchain, the root npm scripts that chain both halves, the dev-server proxy and the CI `frontend` job (PR #36, issue #28). No automated test covers the proxy, so only these rows prove it. CI only covers Linux, so the Windows rows must be run on Windows.

Run these from the repo root after `npm run setup`. Some rows create and delete `.env` or edit a source file, so use a separate clean worktree, or move any real `.env` aside first and restore it afterwards.

| Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|
| Fresh setup installs both toolchains (Windows) | On Windows 11 with uv and Node 26 installed, check out the branch, delete `frontend\node_modules` if present, and run `npm run setup` in `cmd.exe` | `uv sync` completes, then `npm ci` in `frontend/` reports `added N packages` with no errors. `git status` shows no change to `frontend/package-lock.json` or `uv.lock` | cli |
| Full check runs every step (Windows) | After setup, run `npm run check` in `cmd.exe` | In order: ruff prints `All checks passed!`, the format check reports everything already formatted, `tsc --noEmit` prints nothing, pytest and vitest each report that all tests passed, vitest exits by itself, and Vite reports a build into `dist/`. Exit code 0 | cli |
| Production build has the MILES title | Run `npm run build`, then open `frontend\dist\index.html` in a text editor | The file exists and contains `<title>MILES</title>` and a `<script type="module" ... src="/assets/index-<hash>.js">` tag | cli |
| Build clears stale output | Create `frontend\dist\stale.txt`, run `npm run build`, then list `frontend\dist` | `stale.txt` is gone | cli |
| Dev server renders MILES | Run `npm run dev:ui` and open the URL Vite prints (normally `http://localhost:5173/`) | The browser tab title is `MILES` and the page shows a large "MILES" heading. No console errors | browser |
| Dev proxy targets the default port | With no `MILES_PORT` set and no `.env`, start a dummy server with `uv run python -m http.server 8765 --bind 127.0.0.1`, run `npm run dev:ui`, then `curl -i http://localhost:5173/api/` | The dummy server logs `GET /api/` and curl gets its 404 response (Python's error page), not Vite's HTML | cli |
| Dev proxy follows `MILES_PORT` from `.env` | Create a repo-root `.env` with `MILES_PORT=9001`, start the dummy server on port 9001 (as in the row above), restart `npm run dev:ui`, then `curl -i http://localhost:5173/api/`. Afterwards, delete `.env` | The request reaches the server on 9001. With nothing listening on 9001, the dev server logs an `http proxy error ... ECONNREFUSED 127.0.0.1:9001` instead | cli |
| Process env overrides `.env` | Keep `.env` with `MILES_PORT=9001`, run `set MILES_PORT=9002` in the same `cmd.exe`, then `npm run dev:ui` and curl as above | Proxy errors (or hits) name port `9002`, not `9001` | cli |
| Backend down doesn't break the UI | With nothing listening on 8765, run `npm run dev:ui`, open the page, then `curl -i http://localhost:5173/api/x` | The page still renders "MILES". The curl gets an error status (500/502) and the terminal logs a proxy `ECONNREFUSED` | browser |
| Typecheck catches errors | Change `App.tsx` to `const n: number = "x"; export default function App() { return <h1>MILES</h1>; }`, run `npm run lint`, then revert | ruff passes, then `tsc` reports a `TS2322` "Type 'string' is not assignable to type 'number'" error and the script exits non-zero | cli |
| Failing UI test fails `npm run test` | Change the heading text in `App.tsx` to `MILE`, run `npm run test`, then revert | pytest passes, then vitest reports `1 failed` for `renders MILES` and the script exits non-zero | cli |
| Generated files stay untracked | After running setup, check and build, run `git status --porcelain` | No output: `frontend/node_modules` and `frontend/dist` are ignored | cli |
| CI frontend job on a PR | Open any PR (or look at PR #36's checks) | Two checks appear, `CI / backend` and `CI / frontend`, and they run in parallel. `frontend` runs checkout, setup-node (Node 26.x), `npm ci`, typecheck, test and build, and passes | cli |
| CI rejects a stale npm lockfile | On a scratch branch, add a dependency to `frontend/package.json` by hand without re-locking, push, and open a draft PR | The `CI / frontend` job fails at `npm ci` with an error that `package.json` and `package-lock.json` are not in sync. `CI / backend` is unaffected | human |

## 4. Manual Storage Core Testing (dev/test-only)

Covers the `miles.db` package: the SQLite engine, sessions, the base model and the table registry (PR #50, issue #22). The automated tests cover most of this too. The fixture clean-up and full-check rows must be run on Windows, because CI only covers Linux.

Run `npm run setup` first, then run every command in Git Bash from the root of a clean worktree. No row needs the app running. Commands that open a database use a new temporary folder and synthetic data. `uv` may also print a `VIRTUAL_ENV ... will be ignored` warning, which doesn't matter.

| Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|
| The database file isn't created until it's used | `uv run python -c $'import tempfile, pathlib\nfrom sqlalchemy import text\nfrom miles.config import Settings\nfrom miles.db import create_db_engine\np = pathlib.Path(tempfile.mkdtemp()) / "t.db"\ne = create_db_engine(Settings(db_path=p))\nprint("after build:", p.exists())\nwith e.begin() as c:\n    c.execute(text("CREATE TABLE t (x INTEGER)"))\nprint("after use:", p.exists())\ne.dispose()'` | Prints `after build: False`, then `after use: True` | cli |
| A missing folder gives an error and isn't created | `uv run python -c $'import tempfile, pathlib\nfrom miles.config import Settings\nfrom miles.db import create_db_engine\np = pathlib.Path(tempfile.mkdtemp()) / "missing" / "t.db"\ne = create_db_engine(Settings(db_path=p))\ntry:\n    e.connect()\nexcept Exception as x:\n    print(type(x).__name__, x.orig)\nprint("folder created:", p.parent.exists())'` | Prints `OperationalError unable to open database file`, then `folder created: False` | cli |
| Foreign keys are enforced on every connection, and a link to a missing record is refused | `uv run python -c $'import tempfile, pathlib\nfrom sqlalchemy import text\nfrom sqlmodel import Field, Session\nfrom miles.config import Settings\nfrom miles.db import MilesModel, create_db_engine, metadata\nclass Parent(MilesModel, table=True):\n    pass\nclass Child(MilesModel, table=True):\n    parent_id: int = Field(foreign_key="parent.id")\ne = create_db_engine(Settings(db_path=pathlib.Path(tempfile.mkdtemp()) / "t.db"))\nmetadata.create_all(e)\nwith e.connect() as a, e.connect() as b:\n    print(a.scalar(text("PRAGMA foreign_keys")), b.scalar(text("PRAGMA foreign_keys")))\nwith Session(e) as s:\n    s.add(Child(parent_id=999))\n    try:\n        s.commit()\n        print("saved")\n    except Exception as x:\n        print(type(x).__name__, x.orig)\ne.dispose()'` | Prints `1 1`, then `IntegrityError FOREIGN KEY constraint failed`. Doesn't print `saved` | cli |
| Saving a record gives it an id and UTC times; a later change moves only the updated time | `uv run python -c $'import tempfile, pathlib, time\nfrom sqlmodel import Session, select\nfrom miles.config import Settings\nfrom miles.db import MilesModel, create_db_engine, metadata\nclass Item(MilesModel, table=True):\n    name: str = "synthetic"\ne = create_db_engine(Settings(db_path=pathlib.Path(tempfile.mkdtemp()) / "t.db"))\nmetadata.create_all(e)\nwith Session(e) as s:\n    s.add(Item())\n    s.commit()\nwith Session(e) as s:\n    i = s.exec(select(Item)).one()\n    c, u = i.created_at, i.updated_at\n    print("id", i.id, "offsets", c.utcoffset(), u.utcoffset())\n    time.sleep(1.1)\n    i.name = "changed"\n    s.commit()\nwith Session(e) as s:\n    i = s.exec(select(Item)).one()\n    print("created unchanged:", i.created_at == c)\n    print("updated moved by 1s or more:", (i.updated_at - u).total_seconds() >= 1)\ne.dispose()'` | Prints `id 1 offsets 0:00:00 0:00:00`, then `created unchanged: True`, then `updated moved by 1s or more: True` | cli |
| A time in another timezone is stored as the same moment in UTC | `uv run python -c $'import tempfile, pathlib\nfrom datetime import datetime, timedelta, timezone\nfrom sqlalchemy import text\nfrom sqlmodel import Field, Session, select\nfrom miles.config import Settings\nfrom miles.db import MilesModel, UTCDateTime, create_db_engine, metadata\nclass Item(MilesModel, table=True):\n    due: datetime = Field(sa_type=UTCDateTime)\ne = create_db_engine(Settings(db_path=pathlib.Path(tempfile.mkdtemp()) / "t.db"))\nmetadata.create_all(e)\nwith Session(e) as s:\n    s.add(Item(due=datetime(2030, 6, 1, 9, 30, tzinfo=timezone(timedelta(hours=10)))))\n    s.commit()\nwith Session(e) as s:\n    print(s.exec(select(Item)).one().due)\n    print(s.scalar(text("SELECT due FROM item")))\ne.dispose()'` | Prints `2030-05-31 23:30:00+00:00`, then the raw stored value `2030-05-31 23:30:00.000000` | cli |
| A time with no timezone is refused | `uv run python -c $'import tempfile, pathlib\nfrom datetime import datetime\nfrom sqlmodel import Field, Session, select\nfrom miles.config import Settings\nfrom miles.db import MilesModel, UTCDateTime, create_db_engine, metadata\nclass Item(MilesModel, table=True):\n    due: datetime = Field(sa_type=UTCDateTime)\ne = create_db_engine(Settings(db_path=pathlib.Path(tempfile.mkdtemp()) / "t.db"))\nmetadata.create_all(e)\nwith Session(e) as s:\n    s.add(Item(due=datetime(2030, 6, 1, 9, 30)))\n    try:\n        s.commit()\n    except Exception as x:\n        print(type(x.orig).__name__, x.orig)\nwith Session(e) as s:\n    print("rows saved:", len(s.exec(select(Item)).all()))\ne.dispose()'` | Prints `ValueError naive datetime datetime.datetime(2030, 6, 1, 9, 30) rejected: use a timezone-aware datetime`, then `rows saved: 0` | cli |
| Only explicitly committed work is kept | `uv run python -c $'import tempfile, pathlib\nfrom sqlmodel import Session, select\nfrom miles.config import Settings\nfrom miles.db import MilesModel, create_db_engine, iter_session, metadata\nclass Item(MilesModel, table=True):\n    name: str\ne = create_db_engine(Settings(db_path=pathlib.Path(tempfile.mkdtemp()) / "t.db"))\nmetadata.create_all(e)\nfor s in iter_session(e):\n    s.add(Item(name="kept"))\n    s.commit()\n    s.add(Item(name="dropped"))\n    s.flush()\nwith Session(e) as s:\n    print([i.name for i in s.exec(select(Item)).all()])\ne.dispose()'` | Prints `['kept']` | cli |
| Constraints get predictable names | `uv run python -c $'from sqlalchemy import CheckConstraint\nfrom sqlalchemy.schema import CreateTable\nfrom sqlmodel import Field\nfrom miles.db import MilesModel\nclass Parent(MilesModel, table=True):\n    pass\nclass Thing(MilesModel, table=True):\n    __table_args__ = (CheckConstraint("size > 0", name="size_positive"),)\n    code: str = Field(unique=True)\n    label: str = Field(index=True)\n    size: int\n    parent_id: int = Field(foreign_key="parent.id")\nddl = str(CreateTable(Thing.__table__))\nfor n in ["pk_thing", "uq_thing_code", "fk_thing_parent_id_parent", "ck_thing_size_positive"]:\n    print(n, ("CONSTRAINT " + n + " ") in ddl)\nprint([i.name for i in Thing.__table__.indexes])'` | Prints `pk_thing True`, `uq_thing_code True`, `fk_thing_parent_id_parent True` and `ck_thing_size_positive True` on separate lines, then `['ix_thing_label']` | cli |
| A check constraint with no name is refused | `uv run python -c $'from sqlalchemy import CheckConstraint\nfrom miles.db import MilesModel\ntry:\n    class Thing(MilesModel, table=True):\n        __table_args__ = (CheckConstraint("size > 0"),)\n        size: int\n    print("accepted")\nexcept Exception as x:\n    print(type(x).__name__, x)'` | Prints `InvalidRequestError Naming convention including %(constraint_name)s token requires that constraint is explicitly named.` Doesn't print `accepted` | cli |
| A session opened on one thread works on another | `uv run python -c $'import tempfile, pathlib\nfrom concurrent.futures import ThreadPoolExecutor\nfrom sqlalchemy import text\nfrom sqlmodel import Session\nfrom miles.config import Settings\nfrom miles.db import create_db_engine\ne = create_db_engine(Settings(db_path=pathlib.Path(tempfile.mkdtemp()) / "t.db"))\nwith Session(e) as s, ThreadPoolExecutor(1) as pool:\n    print(s.scalar(text("SELECT 1")), pool.submit(s.scalar, text("SELECT 2")).result())\ne.dispose()'` | Prints `1 2` with no error | cli |
| The shared test fixture releases the database file before its folder is deleted (run on Windows; Linux can't show a failure) | `D="$(cygpath -m "$(mktemp -d)")/bt"; uv run pytest -q -p no:cacheprovider -o tmp_path_retention_policy=failed --basetemp="$D" tests/test_db_engine.py tests/test_db_base.py; echo "leftover databases:"; find "$D" -name '*.db'` | pytest reports that all tests passed. `leftover databases:` is the last line, with no file paths after it | cli |
| The table list is empty and loads no app or window code | `uv run python -c $'import sys\nimport miles.db.models\nfrom miles.db import metadata\nprint(list(metadata.tables), [m for m in sys.modules if m.startswith(("miles.api", "miles.desktop", "miles.cli", "webview"))])'` | Prints `[] []` | cli |
| The backend tests pass without creating a real database | `uv run pytest -q; ls private` | pytest reports that all tests passed. `ls` then reports `No such file or directory`, because a fresh worktree has no `private` folder and the tests don't create one | cli |
| The full check passes on Windows | On Windows 11: `npm run check; echo "exit $?"` | ruff prints `All checks passed!`, pytest and vitest each report that all tests passed, Vite reports a build into `dist/`, and the last line is `exit 0` | cli |
