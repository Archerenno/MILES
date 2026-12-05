# Python project foundation (issue #20, epic #19 task T1)

Scope: `plan/epics/issue-2-core-platform/scope.md` (§2.1, §3.1, §3.9, §3.10, §6 hazards 1, 2, 12, 13, 18, 19, 20).
Branch: `feat/issue-20-python-foundation` (from `origin/main`). Depends on: none.

## Problem statement

MILES has an approved stack but no application code, no Python project file and no CI. Every other task in the ML-01 epic needs a package to add modules to, a lockfile that doesn't change under it, a test and lint command the unattended execute agent can run, and a CI job that can report green. This task creates that skeleton and nothing else: the `miles` package, the dependency set for the whole epic, repo hygiene, the backend half of the root npm task runner, and the CI backend job.

## Requirements

### Functional

1. `pyproject.toml` at the repo root defines the `miles` package: `src/` layout, version `0.1.0`, `requires-python = ">=3.15"`, with ruff and pytest configured in the same file.
2. All backend dependencies the epic needs are declared now, even though nothing imports them yet:
   - runtime: `fastapi`, `uvicorn`, `sqlmodel`, `alembic`, `pydantic-settings`, `pywebview`
   - dev: `ruff`, `pytest`, `httpx`
3. `uv.lock` is committed and is a universal lock that resolves for both Windows and Linux.
4. `requirements.txt` is deleted.
5. `src/miles/__init__.py` exists and exposes `__version__`, read from the installed package metadata.
6. `tests/` holds a smoke test: the package imports, and its version comes from package metadata and matches `pyproject.toml`.
7. No `.py` file in the repo imports `webview` at module top level, and a test enforces this.
8. `.gitignore` gains `node_modules/`, `frontend/dist/`, SQLite files with their journal/WAL companions, and test coverage output. The bare `state/` rule is unchanged.
9. `.gitattributes` normalises text files to LF.
10. Root `package.json` holds scripts only (no dependencies) for the backend half: `setup`, `lint`, `test`, `check` (plus `format`, see assumptions). Every script works under `cmd.exe`.
11. `.github/workflows/ci.yml` has one job, `backend`: runs on every pull request and on pushes to `main`, on `ubuntu-latest`; uv provisions Python from `.python-version`; `uv sync --locked`; ruff check; ruff format check; pytest. Read-only permissions, no secrets, cache keyed on `uv.lock`.

### Non-functional

- **Determinism.** CI installs from the lockfile and fails if it is stale (`--locked`). Python version comes only from `.python-version`, which is left byte-for-byte as it is.
- **Platform.** `npm run setup` and `npm run check` pass on Windows 11 with Python 3.15; the same checks pass on Linux in CI.
- **Cost.** Free GitHub-hosted runner, no secrets, no paid service. The job should finish well inside five minutes.
- **Privacy.** No personal data anywhere. The tests use no data at all beyond the repo's own project files.
- **Scope discipline.** No settings, database, API, entry points, console script, `frontend/`, `.node-version`, frontend scripts, CI frontend job or docs.

## Proposed implementation

### Files

| Path | Action |
|---|---|
| `pyproject.toml` | Create |
| `uv.lock` | Generate with `npm run setup`, commit |
| `requirements.txt` | Delete (`git rm`) |
| `src/miles/__init__.py` | Create |
| `tests/test_smoke.py` | Create |
| `tests/test_no_toplevel_webview.py` | Create |
| `.gitignore` | Append |
| `.gitattributes` | Replace contents |
| `package.json` | Create |
| `.github/workflows/ci.yml` | Create |

Not touched: `.claude/`, `plan/MASTER_PLAN.md`, `README.md`, `.python-version`, `CLAUDE.md`, `docs/`.

### `pyproject.toml`

```toml
[project]
name = "miles"
version = "0.1.0"
description = "MILES (Master Integration Lifestyle & Execution System): a single-user, local-first personal system manager."
requires-python = ">=3.15"
dependencies = [
    "fastapi",
    "uvicorn",
    "sqlmodel",
    "alembic",
    "pydantic-settings",
    "pywebview",
]

[dependency-groups]
dev = [
    "ruff",
    "pytest",
    "httpx",
]

[build-system]
requires = ["uv_build>=<installed uv minor>,<<next minor>>"]
build-backend = "uv_build"

[tool.ruff]
src = ["src", "tests"]

[tool.ruff.lint]
select = ["E", "F", "I", "B", "UP"]

[tool.pytest.ini_options]
testpaths = ["tests"]
```

Notes for the execute agent:

- **Lower bounds.** After the first successful `npm run setup`, read the resolved versions from `uv.lock` and give each of the nine direct dependencies a `>=` lower bound at that version (no upper bounds). Run `npm run setup` again so the lock matches, and commit both files together.
- **Build backend.** `uv_build` is uv's own backend and supports the `src/` layout with no extra configuration (module `miles` is found at `src/miles`). Its version range follows the pattern uv documents for the installed uv (local uv is 0.13.5, so `>=0.13.5,<0.14`).
- **Dev group.** uv installs the `dev` dependency group by default with `uv sync` and `uv run`, so no extra flag is needed locally or in CI.
- **Ruff target version.** Not set. Ruff infers it from `requires-python`.
- **No `[project.scripts]`.** The console script belongs to T7/T8.
- **No `[tool.uv] environments`.** uv's default lock is universal. After generating it, confirm in `uv.lock` that `pythonnet` (pulled in by pywebview) carries a `sys_platform == 'win32'` marker and that wheels or sdists are recorded for both Windows and Linux for every package.

Rejected:

- *hatchling or setuptools as the build backend.* Either works, but each adds a third-party build dependency for no gain when uv ships one.
- *Flat layout.* The scope fixes `src/` so tests run against the installed package.
- *Pinning exact versions in `pyproject.toml`.* The lockfile already pins; exact pins in both places make later upgrades noisier.
- *Restricting the lock to Windows and Linux with `tool.uv.environments`.* The default universal lock already covers both, and narrowing it adds configuration nobody asked for.

### `src/miles/__init__.py`

A docstring naming MILES, and:

```python
from importlib.metadata import version

__version__ = version("miles")
```

Nothing else. No other modules.

### Tests

`tests/test_smoke.py`:

- `import miles` succeeds.
- `miles.__version__ == importlib.metadata.version("miles")`.
- That version equals `project.version` parsed with `tomllib` from the repo-root `pyproject.toml` (located relative to the test file), so the test doesn't hard-code `0.1.0` and still proves the single source.
- `miles.__file__` resolves inside `src/miles` (guards the `src/` layout).

`tests/test_no_toplevel_webview.py`:

- Walk every `*.py` under `src/` and `tests/`, parse with `ast`, and fail if any module-level statement (the module body, not function or class bodies) is `import webview...` or `from webview... import ...`. It passes trivially today and protects hazard 19 for T8.

No `conftest.py` in this task (the isolation fixture is T2). No `tests/__init__.py`.

### `.gitignore` additions

Append one block, leaving every existing line (including `state/`) as it is:

```
# Node / frontend build output
node_modules/
frontend/dist/

# SQLite databases outside private/
*.db
*.sqlite
*.sqlite3
*-journal
*-wal
*-shm

# Test coverage output
.coverage
.coverage.*
htmlcov/
coverage/
```

### `.gitattributes`

```
* text=auto eol=lf
*.sh text eol=lf
```

`text=auto` lets git detect binaries, so no per-extension list is needed. Every tracked file is already LF in the index (checked with `git ls-files --eol` on `origin/main`), so this causes no renormalisation diff. The execute agent should confirm with `git add --renormalize . && git status`; if that shows a change to any file under `.claude/`, `README.md` or `plan/MASTER_PLAN.md`, stop and report rather than committing it.

### `package.json`

```json
{
  "name": "miles",
  "private": true,
  "scripts": {
    "setup": "uv sync",
    "lint": "uv run ruff check . && uv run ruff format --check .",
    "format": "uv run ruff format .",
    "test": "uv run pytest",
    "check": "npm run lint && npm run test"
  }
}
```

- No `dependencies` or `devDependencies`, and no root `package-lock.json` is committed (nothing to lock).
- Only `&&` chaining is used, which `cmd.exe` supports. No inline env vars, `rm` or globs.
- T9 later extends `setup`, `lint`, `test`, `check` and adds `build` and `dev:ui`. This task doesn't pre-empt those.

### `.github/workflows/ci.yml`

```yaml
name: CI

on:
  pull_request:
  push:
    branches: [main]

permissions:
  contents: read

jobs:
  backend:
    runs-on: ubuntu-latest
    timeout-minutes: 10
    steps:
      - uses: actions/checkout@<current major>
      - uses: astral-sh/setup-uv@<current major>
        with:
          enable-cache: true
          cache-dependency-glob: uv.lock
      - run: uv sync --locked
      - run: uv run --locked ruff check .
      - run: uv run --locked ruff format --check .
      - run: uv run --locked pytest
```

- uv reads `.python-version` itself and downloads Python 3.15 during `uv sync`. No `actions/setup-python` step.
- The execute agent pins both actions to their current major tag, looked up with `gh api repos/<owner>/<repo>/releases/latest`.
- The job calls `uv` directly, not `npm run`, so it has no Node dependency. The commands are the same ones the npm scripts run.
- No `concurrency`, matrix or frontend job. T9 adds the frontend job as a sibling.

### Order of work for the execute agent

1. Hygiene first: `.gitattributes`, `.gitignore`, delete `requirements.txt`.
2. `pyproject.toml`, `src/miles/__init__.py`, tests, `package.json`.
3. `npm run setup` (creates `.venv` and `uv.lock`). Add lower bounds, run it again.
4. `npm run format`, then `npm run check` until green.
5. `ci.yml`, commit, push, open the PR, and confirm the `backend` job is green on the PR.

### Stop conditions (report, don't work around)

- `npm run setup` is blocked by a permission prompt, or `uv` can't be reached through `npm run`. Don't edit `.claude/`.
- Any dependency (most likely pywebview's `pythonnet`, or `pydantic-core`) fails to install on Python 3.15 on Windows, or the lock can't resolve for Linux. Don't substitute a library or change the Python version. Ask the owner.
- CI can't provision Python 3.15 through uv on `ubuntu-latest`.

## Acceptance criteria

- [ ] `npm run setup` then `npm run check` pass locally on Windows with Python 3.15.
- [ ] The PR shows the CI `backend` job green (ruff check, ruff format check, pytest, installed with `uv sync --locked`).
- [ ] `requirements.txt` is gone; `pyproject.toml` and `uv.lock` exist; `uv.lock` covers Windows and Linux.
- [ ] `pyproject.toml` declares exactly the six runtime and three dev dependencies listed, version `0.1.0`, `src/` layout, with ruff and pytest configuration.
- [ ] `src/miles/__init__.py` exists; `miles.__version__` comes from package metadata.
- [ ] Tests written and passing: the smoke test (import, metadata version equals `pyproject.toml` version, package loads from `src/miles`) and the no-top-level-`webview` test.
- [ ] No `.py` file imports `webview` at module top level.
- [ ] `.gitignore` has the new entries and the bare `state/` rule is unchanged; `.gitattributes` normalises text to LF and produces no renormalisation diff.
- [ ] Root `package.json` has scripts only and no dependencies; scripts use only `cmd.exe`-safe syntax.
- [ ] `ci.yml` triggers on `pull_request` and on pushes to `main`, has `permissions: contents: read`, uses no secrets, and caches on `uv.lock`.
- [ ] `.claude/`, `plan/MASTER_PLAN.md`, `README.md` and `.python-version` are unchanged in the PR diff.
- [ ] Permanent documentation: none changes in this task. README "Local setup" and `docs/architecture.md` are owned by sibling task T12; the PR description must say that the README still mentions `requirements.txt` until T12 lands.

## Design notes

- **Version, single source.** `pyproject.toml` → installed metadata → `miles.__version__`. `uv sync` installs the project in editable mode, so the metadata is present whenever tests run. T6's `/api/health` reads the same value.
- **Editable install and `src/` layout.** Tests import `miles` from the environment, never from the repo root. That is why the smoke test checks `miles.__file__`.
- **pywebview on Linux.** It installs without a GUI backend on the CI runner. That is fine because nothing imports it in this task, and T8 must import it lazily. The AST test is the guard.
- **Lockfile ownership.** This task is the only one in the epic meant to generate `uv.lock`. Later tasks run `uv sync` and must not change it (hazards 12, 13). Declaring all nine dependencies now is what makes that possible.
- **`.python-version` has no trailing newline.** uv accepts it. Don't "fix" it.
- **`.venv/`** is created by `uv sync` in the worktree and is already gitignored.
- **Edge case: ruff formatting `uv.lock` or `package.json`.** Ruff only touches Python files, so `ruff format --check .` is safe at the repo root. `.venv` is excluded by ruff's defaults.
- **Edge case: `uv run` re-syncing.** Locally, `uv run` may update the lock if `pyproject.toml` changed. That is intended in this task only. In CI, `--locked` turns it into a failure.

## Open Questions

None blocking. Assumptions made in pipeline mode:

- ASSUMED: The build backend is `uv_build` (because uv is already the mandated tool, it supports `src/` layout out of the box, and it adds no third-party build dependency).
- ASSUMED: Dev dependencies go in a PEP 735 `[dependency-groups] dev` group (because uv installs that group by default, so `uv sync` needs no flags locally or in CI).
- ASSUMED: Direct dependencies get `>=` lower bounds at the first resolved version and no upper bounds (because the lockfile is the pin, and unbounded names alone would let a later re-lock pick an older release).
- ASSUMED: `requires-python = ">=3.15"` (because `.python-version` pins 3.15 and the scope names no older version to support).
- ASSUMED: The lock is left as uv's default universal lock, not narrowed with `tool.uv.environments` (because the default already covers Windows and Linux, and narrowing is extra configuration).
- ASSUMED: Ruff rule selection is `E`, `F`, `I`, `B`, `UP` with the default line length (because the scope asks only for "ruff configured"; this is a small, common set covering errors, import order, likely bugs and outdated syntax). Flag for review: the owner may want more or fewer rules.
- ASSUMED: A `format` npm script (`uv run ruff format .`) is added beyond the four the issue lists (because the execute agent can't call `uv` directly, so without it no unattended task can fix a formatting failure; the scope marks script names as suggested). Flag for review.
- ASSUMED: `miles.__version__` is exposed in `__init__.py` (because the issue's smoke test says "version comes from package metadata", and T6 needs the same value for `/api/health`).
- ASSUMED: The "no top-level `webview` import" criterion gets its own AST-based test now (because the execute skill requires a test for every acceptance criterion, and the guard is most useful before T8 adds the launcher).
- ASSUMED: CI calls `uv` directly instead of `npm run` (because the backend job then needs no Node setup; the commands are identical to the npm scripts).
- ASSUMED: CI uses `astral-sh/setup-uv` with its built-in cache keyed on `uv.lock`, and `actions/checkout`, each pinned to the current major tag (because the scope says "install uv" and "cache keyed on the lockfile", and this is uv's official free action). Flag for review as a third-party GitHub Action.
- ASSUMED: `.gitattributes` uses `* text=auto eol=lf` instead of a per-extension list (because it covers every text type the epic will add and lets git detect binaries).
- ASSUMED: SQLite ignore patterns are `*.db`, `*.sqlite`, `*.sqlite3`, `*-journal`, `*-wal`, `*-shm`, and coverage patterns are `.coverage`, `.coverage.*`, `htmlcov/`, `coverage/` (because §3.10 names the categories but not the patterns; these are the standard outputs of SQLite, coverage.py and vitest).
- ASSUMED: No root `package-lock.json` is committed (because the root `package.json` has no dependencies).
- ASSUMED: No documentation changes in this task, so the README "Local setup" is briefly stale (because the issue forbids touching the README and assigns docs to T12).
