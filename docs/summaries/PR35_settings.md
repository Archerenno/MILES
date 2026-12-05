# PR #35: Settings, `.env.example` and test isolation fixture

Issue #21 (task T2 of epic #19, ML-01 core platform). Branch `feat/issue-21-settings`. Plan: `plan/issue-21-settings.md`. Review: APPROVED in round 1, no declined rounds. CI `backend` job green.

## 1. Criticality

Criticality: high

- **Environment configuration.** This PR introduces how MILES reads its configuration (`MILES_*` environment variables and the repo-root `.env`). The rubric lists environment configuration as a high trigger.
- **Planner assumptions change behaviour.** Several pipeline-mode assumptions decide what the owner sees at runtime: a relative `MILES_DB_PATH` resolves against the repo root rather than the current directory, unknown `.env` keys are silently ignored, and invalid values raise a raw pydantic `ValidationError` with no friendly message until T7. The rubric marks any behaviour-changing assumption as high.
- **Privacy guardrail (hard rule 1, O10).** The autouse fixture is the only thing stopping the test suite from reading the real `.env` or writing into the real `private/` folder, which holds personal data. If it is wrong, nothing fails loudly.
- **Mitigating factors.** Small diff (one 89-line module, a 4-line template, tests). It matches the plan closely, 20 new tests cover every acceptance criterion, review approved it in one round, and there are no schema, dependency or lockfile changes. Without the triggers above this would be `med`.

## 2. What was built vs. what was planned

### 2.1 The settings object (`src/miles/config.py`)

**Problem:** every later backend task (database engine, migrations, app factory, CLI, launcher) needs to know where the database lives and which port to serve on. Until now MILES had no configuration at all.

**What it does:** there is now one settings object with exactly two values: the database file location (default `private/miles.db`) and the HTTP port (default `8765`). The owner can override either with `MILES_DB_PATH` / `MILES_PORT`, set in the shell or in a `.env` file at the repo root. Shell variables beat the `.env` file, which beats the defaults. If there is no `.env` (a fresh clone or a fresh worktree), the defaults apply and nothing complains.

The class is `Settings` and the entry point is `load_settings()`. Calling `load_settings()` with no argument uses the repo root's `.env`. Passing `env_file=None` means "no `.env`", and passing a path means "use this file". A bare `Settings(...)` reads the environment but never a `.env`. That split is deliberate: only `load_settings()` touches the dotenv file, so the location can be overridden and patched in tests.

**Where a relative path points:** if the database path is relative, it is joined onto the repo root (found by walking up from the package to the first folder holding `pyproject.toml`, `find_repo_root()`), never onto whatever directory the command was launched from. So `miles serve` run from any folder hits the same database. The join is purely textual (no `Path.resolve()`), so building settings never touches the disk beyond finding `pyproject.toml`. After construction, `db_path` is always absolute. If MILES runs outside a source checkout, `find_repo_root()` raises a `RuntimeError` saying MILES must run from a source checkout.

**No import-time side effects:** importing `miles.config` reads nothing. There is no module-level singleton and no cache. Settings exist only when someone calls `load_settings()` and passes the result on. That keeps tests independent and matches the scope's "explicit passing" rule.

**Divergence from the plan:** none of substance. The plan's sketch writes `default_env_file() -> Path | None`. The implementation keeps that annotation, but the real function never returns `None`. Only the test patch does (see 3.4).

### 2.2 The `.env.example` template

The repo root gains a committed `.env.example` listing the two keys with their defaults and a one-line comment each. A test parses it and checks that it holds exactly those two keys and that loading it gives the same values as the code defaults, so the template can't drift from the code. When a later epic adds a setting, that test fails until the new key is added to the template, which is the intended reminder.

### 2.3 Suite-wide test isolation (`tests/conftest.py`)

**Problem:** the owner's real `.env` and `private/` folder sit in the same checkout the tests run in. A test, or code under test that loads settings itself (the CLI in T7, Alembic in T4), could read real configuration or create a real database file.

**What it does:** an autouse fixture (`_isolate_miles`) runs around every test, whether or not the test asks for it. It does three things:
1. It removes any `MILES_*` variables inherited from the developer's shell.
2. It points `MILES_DB_PATH` at a file inside that test's own temporary folder.
3. It disables the default `.env` lookup, so a no-argument `load_settings()` can't see the real file.

A separate `settings` fixture hands tests a ready-made isolated settings object. The plan rejected an opt-in fixture because a test that forgot to request it would fall through to real data.

`tests/test_isolation.py` proves this works. It simulates a `MILES_PORT` set in the outer shell and checks the test doesn't see it. It also checks that a no-argument `load_settings()` lands in the temporary folder and not in `private/`, that the default `.env` lookup is disabled, and that the un-patched lookup really does point at `<repo root>/.env`.

### 2.4 Test count

The suite goes from 4 to 24 tests: 15 in `tests/test_config.py` and 5 in `tests/test_isolation.py`. `pyproject.toml`, `uv.lock`, README and CI are untouched, as planned.

## 3. Key decisions, conventions and gotchas

### 3.1 Convention for later tasks
Later tasks accept a `Settings` argument and never construct one at import time. Only top-level entry points (T7 `miles serve`, T4 Alembic `env.py`) call `load_settings()`. Their tests should use the `settings` fixture.

### 3.2 Unknown keys are ignored
`.env` lines that don't start with `MILES_` (e.g. a future `ICLOUD_USERNAME`) are ignored because of the prefix. `MILES_` keys that aren't fields are ignored because of `extra="ignore"`. That keeps startup robust as the `.env` grows, but it also means a typo such as `MILES_PROT=9000` is silently ignored and the default port is used.

### 3.3 Invalid values
`MILES_PORT=abc` or an empty `MILES_PORT=` makes `load_settings()` raise pydantic's `ValidationError` with a raw traceback. Turning that into a friendly message is T7's job. There is no port range check.

### 3.4 Empty database path (not covered by a test)
`MILES_DB_PATH=` (empty) becomes `Path(".")`, which is relative, so it resolves to the repo root directory itself rather than raising an error. Opening the database there would fail later and confusingly (in T3/T7). Worth deciding whether that's acceptable. It is described here, not fixed.

### 3.5 Worktrees
The repo root is the worktree, so each worktree gets its own default `private/miles.db`. The scope accepts this (hazard 24).

### 3.6 Reviewer nits (non-blocking)
- `default_env_file()` is annotated `-> Path | None`, but only the test patch ever returns `None`. The honest annotation would be `-> Path`, but then the monkeypatched lambda would no longer match the declared type. Cosmetic.
- In `tests/test_isolation.py`, `test_settings_fixture_is_outside_private(settings, ...)` has no `Settings` annotation on the `settings` parameter. Cosmetic.

### 3.7 Isolation test touches `os.environ` directly
`_outer_miles_port` in `tests/test_isolation.py` is a module-scoped fixture that sets `os.environ["MILES_PORT"]` by hand and restores it afterwards. It can't use `monkeypatch` because `monkeypatch` is function-scoped. It is correct, but if a later task copies the pattern, it must keep the restore logic.

## 4. Things to check before merging

1. Confirm you accept the behaviour-shaping assumptions: relative paths resolve against the repo root, unknown keys are ignored silently (typos included), and there is no friendly error until T7.
2. Decide whether the empty `MILES_DB_PATH` case (3.4) should be rejected now or left to T3/T7.
3. If you already have a real `.env` at the repo root, check that only `MILES_*` keys in it would be picked up, and that nothing in it is malformed for `MILES_PORT`.
4. On Windows, run `npm run check` once (CI covers Linux only). See the testing table.

## 5. Proposed doc changes (drafted, not applied)

### 5.1 README and `docs/architecture.md`
No change in this PR, as planned. T12 owns README "Local setup" and the architecture doc. Note for T12: document `MILES_DB_PATH`/`MILES_PORT`, `cp .env.example .env`, the repo-root resolution of relative paths, and the convention in 3.1.

### 5.2 `docs/TESTING_AND_EVALUATION.md`
Add a new section, "2. Manual Settings and Test Isolation Testing", with the table in section 6, and add it to the Contents list. In section 1, the existing "Full check passes" row says pytest reports `4 passed`. **Replace** that number with `24 passed`, or reword it as "all tests pass" so it doesn't go stale with every task.

## 6. Manual testing for this branch

Run these from the repo root of a checkout of this branch, after `npm run setup`. Use synthetic values only. Move any real `.env` aside first (`move .env .env.bak` / `mv .env .env.bak`) and restore it afterwards.

| Functionality | How to simulate/test | Expected output |
|---|---|---|
| Defaults with no `.env` and no variables | With no `.env` at the repo root and no `MILES_*` variables set, run `uv run python -c "from miles.config import load_settings as l; s=l(); print(s.db_path, s.port)"` | Prints `<repo root>\private\miles.db 8765` (or `/` on Linux). The path is absolute. No `private/miles.db` file is created |
| `.env` values are used | Create `.env` at the repo root containing `MILES_PORT=9001` and `MILES_DB_PATH=C:/tmp/synthetic.db` (Linux: `/tmp/synthetic.db`), then run the command above | Prints `C:\tmp\synthetic.db 9001` (Linux: `/tmp/synthetic.db 9001`) |
| Shell variable overrides `.env` | With the `.env` above still present, run in bash `MILES_PORT=9002 uv run python -c "..."` (PowerShell: `$env:MILES_PORT='9002'; uv run python -c "..."; Remove-Item Env:MILES_PORT`) | Port printed is `9002`. The db path still comes from `.env` |
| Relative path resolves against the repo root, not the cwd | Set `.env` to `MILES_DB_PATH=data/x.db`, `cd` into `src`, run `uv run python -c "from miles.config import load_settings as l; print(l().db_path)"` | Prints `<repo root>\data\x.db`, not `<repo root>\src\data\x.db` |
| Unknown keys ignored | Set `.env` to `SOME_OTHER_KEY=abc`, `MILES_NOT_A_FIELD=abc`, `MILES_PORT=9003`, then run the first command | Prints port `9003` with no error or warning |
| Invalid port fails at load time, not at import | In bash: `MILES_PORT=abc uv run python -c "import miles.config; print('imported')"`, then `MILES_PORT=abc uv run python -c "from miles.config import load_settings; load_settings()"` | The first prints `imported` and exits 0. The second exits non-zero with a pydantic `ValidationError` for `port` ("Input should be a valid integer") |
| Missing `.env` is not an error | Delete `.env`, run the first command | Prints the defaults. No error |
| `.env.example` matches the defaults | `cp .env.example .env`, run the first command, then delete `.env` | Prints exactly the same as the "Defaults" row |
| Tests don't see the developer's shell or real `.env` | Create `.env` with `MILES_PORT=1234`, then in bash run `MILES_PORT=4321 npm run check` (PowerShell: set `$env:MILES_PORT='4321'` first) | All checks pass with `24 passed`. Afterwards no `private/miles.db` exists (`dir private` / `ls private` shows no new `.db` file) |
| Full check on Windows | On Windows 11 in `cmd.exe`, run `npm run check` | ruff passes, the format check passes, and pytest reports `24 passed`. Exit code 0 |

## 7. Ready to merge? / Suggested further changes?

**Ready to merge**, subject to the human sign-off a `high` rating requires. The implementation matches the plan, every acceptance criterion has a test, CI is green, and review approved it in round 1.

Optional follow-ups (not blocking, for the human to choose):
- Tidy the two reviewer nits (3.6).
- Decide on the empty `MILES_DB_PATH` behaviour (3.4): reject it in the validator now, or leave it for T7's startup errors.
