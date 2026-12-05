# Testing and Evaluation

Running record of how each feature in MILES is verified by hand. Automated checks run with `npm run check` locally and in CI; the sections below cover what those can't (or what is worth confirming manually). Use synthetic data only.

## Contents

1. [Manual Python Foundation Testing (dev/test-only)](#1-manual-python-foundation-testing-devtest-only)

## 1. Manual Python Foundation Testing (dev/test-only)

Covers the `miles` package skeleton, the locked dependency set, the npm task runner, repo hygiene and the CI `backend` job (PR #33, issue #20). CI only covers Linux, so the Windows rows must be run by hand.

| Functionality | How to simulate/test | Expected output |
|---|---|---|
| Fresh setup on Windows | In a clean checkout on Windows 11 with uv and Node installed, delete `.venv\` if it exists, then run `npm run setup` in `cmd.exe` | uv creates `.venv\` using Python 3.15.x and installs packages without errors. `git status` shows no change to `uv.lock` |
| Full check passes | After setup, run `npm run check` in `cmd.exe` | `ruff check` prints `All checks passed!`, `ruff format --check` reports all files already formatted, and pytest reports `4 passed`. Exit code 0 |
| Version from metadata | `uv run python -c "import miles; print(miles.__version__, miles.__file__)"` | Prints `0.1.0` and a path ending in `src\miles\__init__.py` |
| Webview guard fails on a top-level import | Create `src/miles/_tmp.py` containing `import webview`, run `npm run test`, then delete the file | `test_no_module_imports_webview_at_top_level` fails with `top-level webview imports found: ['src\\miles\\_tmp.py:1']` (or the `/` form on Linux) |
| Webview guard allows a lazy import | Create `src/miles/_tmp.py` containing `def f():\n    import webview`, run `npm run test`, then delete the file | All 4 tests pass |
| Lint failure is reported | Add a line `import os` (unused) to `src/miles/__init__.py`, run `npm run lint`, then revert | `ruff check` reports an `F401` error saying `os` is imported but unused and the script exits non-zero (the format check doesn't run) |
| Format script fixes formatting | Change `__version__ = version("miles")` to `__version__=version( "miles" )`, run `npm run lint` (fails on format), then `npm run format`, then `npm run lint` again | The first lint fails with `Would reformat: src/miles/__init__.py`. `format` reports `1 file reformatted`. The second lint passes. `git diff` is empty afterwards |
| CI rejects a stale lock | On a scratch branch, add a dependency to `pyproject.toml` by hand without running `uv sync`, push, and open a draft PR | CI `backend` job fails at the `uv sync --locked` step with a message that the lockfile needs to be updated |
| CI runs on PRs and main | Open any PR, or look at the Actions tab after a merge to `main` | A `CI / backend` run appears and passes in well under five minutes (about 12 s on PR #33) |
| Ignore rules | Create `test.db`, `test.db-wal`, `node_modules/x`, `htmlcov/index.html` and `.coverage` at the repo root, run `git status --porcelain`, then delete them | None of the created files appear in the output |
| LF normalisation | Run `git add --renormalize . && git status` on a clean checkout | No files are shown as modified |
