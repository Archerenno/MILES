# PR #33: Python project foundation (issue #20, epic #19 task T1)

Branch: `feat/issue-20-python-foundation`. Plan: `plan/issue-20-python-foundation.md`. Review: approved in round 1, no declined rounds. CI `backend` job: passing.

## 1. Criticality

Criticality: high

- **CI and environment configuration.** This PR adds the repo's first GitHub Actions workflow (`.github/workflows/ci.yml`) and the npm task runner every later task uses to set up, lint and test. Infrastructure, CI and environment changes are rated high whatever their size.
- **Third-party dependencies, locked for the whole epic.** It declares nine new dependencies (six runtime, three dev) and commits `uv.lock`. Later tasks are meant to leave that lock unchanged, so any mistake here carries through all of ML-01.
- **Assumptions flagged for owner review.** The planner and reviewer flagged three choices for the owner: the ruff rule set, an extra `format` npm script, and the third-party `astral-sh/setup-uv` action, now pinned to an exact tag.
- **One acceptance criterion can only be checked by hand.** "`npm run setup` then `npm run check` pass on Windows with Python 3.15" was run locally by the execute agent. CI only covers Linux.

Nothing here touches user data, schemas, secrets or runtime behaviour, so the risk is in configuration, not in the product. The rating is high because of the rules above, not because anything looks wrong.

## 2. What was built vs. what was planned

All of it matches the plan. Before this PR the repo had an approved stack but no Python project, no lockfile, no test command and no CI, so no other ML-01 task had anywhere to put code. This PR adds only that skeleton.

### 2.1 The `miles` package and its version

The plan called for an installable package from which later tasks (T6's `/api/health` in particular) can read one version number. `pyproject.toml` defines the `miles` project at version `0.1.0` with a `src/` layout and `requires-python = ">=3.15"`. `src/miles/__init__.py` sets `__version__` from the installed package metadata rather than a second hard-coded string, so `pyproject.toml` is the only place the version lives. `uv sync` installs the project in editable mode, so that metadata is always present when tests or the app run.

### 2.2 Dependencies and the lockfile

Every backend dependency the epic needs is declared now, even though nothing imports them yet. The reason is that the lockfile should be generated once, by this task, and not re-resolved by each later task. Otherwise parallel tasks would conflict on `uv.lock` (scope hazards 12 and 13).

- Runtime: `fastapi`, `uvicorn`, `sqlmodel`, `alembic`, `pydantic-settings`, `pywebview`.
- Dev (a PEP 735 `[dependency-groups] dev` group, which uv installs by default): `ruff`, `pytest`, `httpx`.
- Each has a `>=` lower bound at the version first resolved and no upper bound. The lockfile is the real pin, and the lower bound stops a later re-lock from silently picking an older release.
- `uv.lock` is uv's default universal lock, covering Windows and Linux (and macOS). Platform-specific transitive dependencies of pywebview carry markers. For example, `pythonnet` is only installed on `win32` and the `pyobjc-*` packages only on `darwin`, which is why the same lock installs cleanly on the Linux CI runner.
- The build backend is `uv_build`, pinned to `>=0.13.5,<0.14`, so no other build tool is needed.
- The empty `requirements.txt` is deleted.

### 2.3 Tests

There are two test files, both run by plain `pytest` (`testpaths = ["tests"]`):

- **Smoke test** (`tests/test_smoke.py`). It checks that the package imports, that `__version__` equals the installed metadata version and the `pyproject.toml` version, and that `miles` loads from `src/miles` and not from some other copy. The last check catches a broken `src/` layout or a stale install.
- **The "no top-level `webview` import" guard** (`tests/test_no_toplevel_webview.py`). pywebview has no GUI backend on the Linux CI runner or on a future headless always-on box (ML-15). If any module imported it at load time, the server and tests would break there. The test parses every `.py` file under `src/` and `tests/` and fails if a module's top-level statements include `import webview` or `from webview...`. T8, which adds the desktop window, must therefore import pywebview inside a function.

### 2.4 Repo hygiene

- `.gitignore` now ignores `node_modules/`, `frontend/dist/`, SQLite files and their journal/WAL/SHM companions (`*.db`, `*.sqlite`, `*.sqlite3`, `*-journal`, `*-wal`, `*-shm`), and coverage output (`.coverage`, `.coverage.*`, `htmlcov/`, `coverage/`). The existing bare `state/` rule is unchanged.
- `.gitattributes` gains `* text=auto eol=lf` above the existing `*.sh` rule, so text files are stored with LF line endings even when edited on Windows. The PR reports that renormalising the repo changed no files.

### 2.5 The npm task runner (backend half)

The root `package.json` has scripts only, with no dependencies and no `package-lock.json`. It gives one set of command names that the owner, the pipeline's execute agent and (in T9) the frontend all share:

| Script | Runs |
|---|---|
| `npm run setup` | `uv sync` |
| `npm run lint` | `ruff check .` then `ruff format --check .` |
| `npm run format` | `ruff format .` (added beyond the plan's list, see 3.2) |
| `npm run test` | `pytest` |
| `npm run check` | lint, then test |

Every script uses only `&&` chaining, so each one works under `cmd.exe`.

### 2.6 CI `backend` job

`.github/workflows/ci.yml` runs one job on every pull request and on every push to `main`, on `ubuntu-latest`, with read-only `contents` permission, no secrets and a 10-minute timeout. Steps: check out the repo, install uv with `astral-sh/setup-uv` (cache keyed on `uv.lock`), then `uv sync --locked`, ruff check, ruff format check and pytest, each run with `--locked`. With `--locked`, CI fails if `uv.lock` no longer matches `pyproject.toml`, so a stale lock can't get through. Python comes from `.python-version`, which this PR doesn't touch. The job passed on this PR in about 12 seconds.

### 2.7 Divergences from the plan

- **`astral-sh/setup-uv` is pinned to the exact tag `v10.4.2`**, not the major `v10` the plan expected. The action no longer publishes a floating major tag. The effect is that the action never updates itself, so the owner (or Dependabot, if enabled later) has to bump it by hand. `actions/checkout` is pinned to major `v7` as planned.
- No other divergence. Everything the plan listed as out of scope (settings, database, API, entry points, `frontend/`, CI frontend job, docs) is absent, and `.claude/`, `plan/MASTER_PLAN.md`, `README.md` and `.python-version` are not in the diff.

## 3. Key decisions, conventions and gotchas

### 3.1 Conventions later tasks must follow

- **Don't re-lock.** `uv.lock` belongs to this task. Later tasks run `npm run setup` (`uv sync`), and if they change the lock CI fails with `--locked`. A task that truly needs a new dependency has to say so explicitly.
- **The version lives only in `pyproject.toml`.** Code reads `miles.__version__` and never repeats the number.
- **Import pywebview lazily.** The AST guard enforces this (see 3.3 for its limits).
- **Use the npm scripts.** The execute agent calls `npm run …`, not `uv` directly. CI calls `uv` directly so the backend job doesn't need Node. The commands are the same, so the two can't drift apart unless someone edits only one of them.

### 3.2 Assumptions for the owner to confirm

1. **Ruff rule set `E, F, I, B, UP`, default line length (88).** The scope only said "ruff configured". This set covers syntax and style errors, unused names, import order, likely bugs and outdated syntax. Adding rules later (e.g. `SIM`, `RUF`) means fixing the code that's already there at that time. Fewer rules now makes that cheaper.
2. **Extra `format` script.** It's there because the execute agent can't call `uv` itself, so without it no unattended task could fix a format-check failure.
3. **Third-party action `astral-sh/setup-uv`.** It's uv's official, free action. It's pinned to a tag, not a commit SHA. A SHA pin would be stricter supply-chain hygiene, but that would be a new convention and nobody has asked for it.

The other planner assumptions (`uv_build` backend, PEP 735 dev group, `>=` lower bounds, `>=3.15`, universal lock, `__version__` from metadata, AST-based test, CI calls uv directly, `* text=auto eol=lf`, the ignore patterns, no root `package-lock.json`, no doc changes) are all low-impact and implemented as planned.

### 3.3 Gotchas

- **What the webview guard can't see.** It checks only the statements directly at module level. A `webview` import nested inside a module-level `if` or `try`/`except` block would pass, even though it still runs at import time. Neither would be caught: `importlib.import_module("webview")` at module level, or a `.py` file outside `src/` and `tests/` (none exist yet). This is enough for now. If T8 puts the import in a guarded block, widen the test to walk those blocks.
- **The ignore patterns are broad.** `*-journal`, `*-wal`, `*-shm` and `coverage/` apply anywhere in the tree, not just to SQLite files. That's unlikely to matter, but a file legitimately named something like `release-journal` would be ignored silently.
- **`.python-version` has no trailing newline.** That's intentional and uv accepts it. Don't "fix" it, because the plan requires it to stay byte-for-byte the same.
- **README "Local setup" is out of date until T12.** It still tells the reader to `uv pip install -r requirements.txt`, but this PR deletes that file. Anyone following the README between this merge and T12 will hit a missing-file error. The PR description says so.
- **Local `uv run` can update the lock.** Locally, if `pyproject.toml` changes, `uv run` (and so the npm scripts) re-locks without asking. CI catches it, but a careless local edit can still add lock churn to a commit.

## 4. What to check before merging

1. Confirm the three flagged assumptions in 3.2 (ruff rules, `format` script, setup-uv pinned to `v10.4.2`).
2. Decide whether the README being out of date until T12 is acceptable, or whether to apply the README change in 5.1 at merge time (Finish & Cleanup can do this without a new branch).
3. Optionally run the Windows checks in section 6 yourself, because CI only covers Linux.
4. Check that the CI `backend` check on PR #33 is green (it is at the time of writing).

## 5. Proposed doc changes (drafted, not applied)

The plan gives README and architecture docs to sibling task T12. The drafts below are for Finish & Cleanup if the owner wants the README fixed at merge time instead of waiting.

### 5.1 `README.md`, "Local setup" section

Replace the PowerShell block:

```powershell
uv venv --python 3.15 .venv
.venv\Scripts\activate
uv pip install -r requirements.txt
```

with:

````markdown
Requires [uv](https://docs.astral.sh/uv/) and Node.js (for the npm task runner). uv provisions Python 3.15 from `.python-version`.

```powershell
npm run setup    # uv sync: creates .venv and installs locked dependencies
npm run check    # ruff lint + format check, then pytest
npm run format   # apply ruff formatting
```

`uv.lock` is committed. Don't regenerate it unless you're intentionally changing dependencies. CI runs `uv sync --locked` and fails if the lock is stale.
````

### 5.2 `docs/TESTING_AND_EVALUATION.md`

This file doesn't exist yet. Finish & Cleanup should create it with a short intro ("Running record of how each feature is verified by hand") and the table from section 6 under a heading such as `## Python foundation (PR #33)`. There are no existing rows to replace.

## 6. Manual testing for this branch

| Functionality | How to simulate/test | Expected output |
|---|---|---|
| Fresh setup on Windows | In a clean checkout of the branch on Windows 11 with uv and Node installed, delete `.venv\` if it exists, then run `npm run setup` in `cmd.exe` | uv creates `.venv\` using Python 3.15.x and installs packages without errors. `git status` shows no change to `uv.lock` |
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

## 7. Recommendation

**Ready to merge? Yes, once the owner confirms the three flagged assumptions in 3.2.** The implementation matches the plan, CI is green and review passed in one round. The high rating comes from it being CI and environment configuration plus a Windows-only manual check, not from any defect.

**Suggested further changes (optional, none blocking):**
1. Apply the README fix in 5.1 at merge time, so nobody hits the deleted `requirements.txt` before T12 lands.
2. Before T8, widen the webview guard to look inside module-level `if`/`try` blocks (see 3.3).
