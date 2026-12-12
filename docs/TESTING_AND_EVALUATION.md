# Testing and Evaluation

Running record of how each feature in MILES is verified by hand. Automated checks run with `npm run check` locally and in CI; the sections below cover what those can't (or what is worth confirming manually). Use synthetic data only.

## Contents

1. [Manual Python Foundation Testing (dev/test-only)](#1-manual-python-foundation-testing-devtest-only)
2. [Manual Settings and Test Isolation Testing (dev/test-only)](#2-manual-settings-and-test-isolation-testing-devtest-only)

## 1. Manual Python Foundation Testing (dev/test-only)

Covers the `miles` package skeleton, the locked dependency set, the npm task runner, repo hygiene and the CI `backend` job (PR #33, issue #20). CI only covers Linux, so the Windows rows must be run by hand.

| Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|
| Fresh setup on Windows | In a clean checkout on Windows 11 with uv and Node installed, delete `.venv\` if it exists, then run `npm run setup` in `cmd.exe` | uv creates `.venv\` using Python 3.15.x and installs packages without errors. `git status` shows no change to `uv.lock` | — |
| Full check passes | After setup, run `npm run check` in `cmd.exe` | `ruff check` prints `All checks passed!`, `ruff format --check` reports all files already formatted, and pytest reports that all tests passed. Exit code 0 | cli |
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

Covers `miles.config` (`Settings`, `load_settings()`), `.env.example` and the suite-wide isolation fixture in `tests/conftest.py` (PR #35, issue #21). The automated tests deliberately block the default `.env` lookup, so only these rows prove that a plain `load_settings()` reads the repo root's `.env`.

Run these from the repo root after `npm run setup`, with synthetic values only. Several rows create and delete `.env`, so use a separate clean worktree, or move any real `.env` aside first (`move .env .env.bak` / `mv .env .env.bak`) and restore it afterwards.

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
| Full check on Windows | On Windows 11 in `cmd.exe`, run `npm run check` | ruff passes, the format check passes, and pytest reports that all tests passed. Exit code 0 | cli |
