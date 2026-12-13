# Private-folder setting (`MILES_PRIVATE_DIR`) with test isolation

Issue: #53. Task T1 of epic #4 (ML-03 one-off data extraction). Depends on: none.
Epic scope: `plan/epics/issue-4-one-off-data-extraction/scope.md` (§2.1, §3.2, §6 hazards 2, 23, 26, 27).
Branch: `feat/issue-53-private-folder-setting`, based on `origin/main` at `f3bb5b0`.

## Problem statement

The import command that later tasks of epic #4 add (`python -m miles.extract`) reads the owner's exports from `private/` and writes staging files back there. MILES has no setting for that folder. If the command built the path itself from the repo root, the suite-wide isolation fixture could not redirect it, and a test that ran the command with no arguments in the owner's main checkout would read real exports and overwrite real staging (hazard 2).

This task adds the one setting, `private_dir`, and makes the test suite redirect it into each test's `tmp_path`, before any code that uses it exists. It is kept separate because it changes shared settings, two tests that pin the exact settings set (hazard 23), and the isolation fixture that PR #50 also edits (hazard 26).

## Requirements

### Functional

1. `Settings` has a new field `private_dir: Path`, read from `MILES_PRIVATE_DIR`, default `private`.
2. A relative `private_dir` is joined to `find_repo_root()`. An absolute value is kept as given. This holds for all three sources: environment variable, `.env` file and init argument. The current directory has no effect.
3. Resolving `private_dir` uses a join only: no `Path.resolve()`, no existence check, and no folder is created.
4. `db_path` is unchanged. Its default stays `private/miles.db` and it is not derived from `private_dir`.
5. `.env.example` has a `MILES_PRIVATE_DIR=private` line with a one-line comment.
6. The autouse fixture in `tests/conftest.py` sets `MILES_PRIVATE_DIR` to a folder inside `tmp_path`, so `load_settings()` in any test returns a `private_dir` under that test's `tmp_path`.
7. `tests/test_config.py` and `tests/test_isolation.py` cover the new field (list under "Tests" below).
8. README "Backend conventions" describes the setting and the rule that only an entry point resolves it.

### Non-functional

1. **Privacy.** No test reads or writes the real `private/`. All test values are invented. Nothing from `private/` appears in code, tests, docs, the commit or the PR.
2. **Importing reads nothing.** `import miles.config` still reads no environment variable, `.env` file or disk. The existing subprocess test keeps passing unchanged.
3. **No dependency change.** `pyproject.toml` and `uv.lock` are not in the diff.
4. **Small conflict surface.** `tests/conftest.py` gains exactly one line, inside `_isolate_miles`. No import, docstring or other fixture in that file changes.
5. **Quality gate.** `npm run check` passes (ruff check, ruff format check, pytest, frontend lint, tests and build).
6. **Manual steps (rule 7).** The owner does nothing: the default matches the folder that already exists. No UI is involved, so shortcuts and the action registry don't apply.
7. `.claude/` is not touched.

## Proposed implementation

### Files to change

| File | Change |
|---|---|
| `src/miles/config.py` | New field, validator covers both path fields, module docstring updated |
| `.env.example` | Two new lines (comment and key) |
| `tests/conftest.py` | One new line in `_isolate_miles` |
| `tests/test_config.py` | Two pinned tests updated, default test extended, new tests |
| `tests/test_isolation.py` | Two existing tests extended |
| `README.md` | "Backend conventions": three bullets edited |
| `docs/TODO.md` | Two existing entries extended |

No file is created. Nothing under `src/miles/extract/` is added here.

### `src/miles/config.py`

- Add, directly after `db_path`:

  ```python
  private_dir: Path = Field(default=Path("private"), validate_default=True)
  """Folder for personal data: exports and staging (``MILES_PRIVATE_DIR``). Always absolute once built."""
  ```

  (Wrap the docstring to fit the 88-column limit.)
- Change the validator decorator to `@field_validator("db_path", "private_dir", mode="after")`. The body and its comment stay as they are. One validator serves both fields, so they can't drift apart.
- Module docstring: the last paragraph says a relative `db_path` or `private_dir` is resolved against the repo root.
- `find_repo_root()`, `default_env_file()` and `load_settings()` are not changed.

### `.env.example`

Add after the `MILES_DB_PATH` line:

```
# Folder holding personal exports and staging files. A relative path is resolved against the repo root.
MILES_PRIVATE_DIR=private
```

### `tests/conftest.py`

Add one line in `_isolate_miles`, directly after the `MILES_DB_PATH` line:

```python
monkeypatch.setenv("MILES_PRIVATE_DIR", str(tmp_path / "private"))
```

Nothing else in the file changes, including the module docstring and the `settings` fixture's docstring. The folder is not created. Tests that need it create it.

PR #50 (#22 storage core, open) adds imports and an `engine` fixture to the same file but leaves `_isolate_miles` alone, so the two changes should merge cleanly. Before opening the PR, check whether #50 has merged. If it has, rebase onto `origin/main` and keep all of its changes.

### Tests

`tests/test_config.py`:

- Rename `test_settings_has_exactly_db_path_and_port` to `test_settings_has_exactly_expected_fields` and assert `{"db_path", "private_dir", "port"}`.
- `test_env_example_matches_settings_defaults`: the key set becomes `{"MILES_DB_PATH", "MILES_PRIVATE_DIR", "MILES_PORT"}`. Also `delenv("MILES_PRIVATE_DIR")` before the comparison. Without this the fixture's environment value overrides both loads and the test would pass whatever `.env.example` says.
- `test_defaults_without_env_file_or_variables`: also `delenv("MILES_PRIVATE_DIR")` and assert `private_dir == find_repo_root() / "private"`.
- New tests, mirroring the `db_path` ones (each uses `monkeypatch.chdir(tmp_path)` where the current directory could matter):
  - relative value from the environment resolves against the repo root and is absolute;
  - relative value from a `.env` file resolves against the repo root (after `delenv`);
  - relative init argument resolves against the repo root;
  - absolute value from the environment is kept unchanged;
  - `db_path` does not follow `private_dir`: with `MILES_PRIVATE_DIR` set to an invented absolute folder and `MILES_DB_PATH` removed, `db_path` is still `find_repo_root() / "private" / "miles.db"`;
  - nothing on disk is touched: after `load_settings()`, `settings.private_dir` does not exist.
- `test_import_reads_nothing_and_load_validates` is not changed.

`tests/test_isolation.py`:

- `test_no_argument_load_settings_stays_in_tmp_path`: also assert `private_dir.is_relative_to(tmp_path)` and `not private_dir.is_relative_to(PRIVATE_DIR)`.
- `test_settings_fixture_is_outside_private`: also assert `settings.private_dir == tmp_path / "private"` and that it is not under `PRIVATE_DIR`.

All paths in tests are built from `tmp_path` or invented names such as `data/exports`.

### Docs

`README.md`, "Backend conventions":

- **Settings are passed, never global.** Add: code that needs the private folder takes `settings.private_dir` or an explicit path from its entry point. It never builds `find_repo_root() / "private"` itself, because the test fixture can't redirect that.
- **How settings resolve.** `MILES_DB_PATH` and `MILES_PRIVATE_DIR` both resolve against the repo root when relative. `MILES_PRIVATE_DIR` (default `private`) is the folder for personal exports and staging. `MILES_DB_PATH` has its own default and doesn't follow it.
- **Tests never see real data.** The fixture also points the private folder into `tmp_path`.

`docs/TODO.md`:

- The "Empty `MILES_DB_PATH=`" entry: note that an empty `MILES_PRIVATE_DIR=` behaves the same way.
- The "T12 (#31) docs" entry: add `MILES_PRIVATE_DIR` to the settings to cover (hazard 27).

`docs/TESTING_AND_EVALUATION.md` is not changed. The automated tests cover everything this task adds, and the first manual check that uses the folder belongs to the command (T7).

### Key decisions and alternatives

- **One shared validator, not a second copy.** Chosen so both path fields always resolve the same way.
- **Rejected: derive `db_path` from `private_dir`.** The issue and scope §3.2 rule it out. It would change existing behaviour outside this task.
- **Rejected: no setting, with the command building `find_repo_root() / "private"`.** The isolation fixture couldn't redirect it (scope §3.2).
- **Rejected: settings for the sub-folders (`notes`, `reminders`, `sheets`, `staging`).** They are fixed constants of the extract package and belong to later tasks.
- **Rejected: rejecting an empty value or expanding `~` in the validator.** `db_path` does neither, and the brief says to follow its pattern. The empty-value gap is already tracked in `docs/TODO.md`.
- **Rejected: updating the `conftest.py` docstrings.** They would be more accurate, but the brief limits that file to one line because of PR #50. The module docstring already says tests can't touch the real `private/`.

## Acceptance criteria

- [ ] `Settings.model_fields` is exactly `db_path`, `private_dir`, `port`.
- [ ] With no environment and no `.env`, `private_dir` is `<repo root>/private` and `db_path` is `<repo root>/private/miles.db`.
- [ ] A relative `MILES_PRIVATE_DIR` (environment, `.env` or init argument) resolves against the repo root, whatever the current directory. An absolute one is kept unchanged.
- [ ] Setting `MILES_PRIVATE_DIR` does not change `db_path`.
- [ ] `load_settings()` in a test returns a `private_dir` under that test's `tmp_path` and outside the real `private/` (part of O9).
- [ ] Loading settings creates no file or folder.
- [ ] `.env.example` has exactly the keys `MILES_DB_PATH`, `MILES_PRIVATE_DIR`, `MILES_PORT`, and loading it gives the same settings as the defaults.
- [ ] Importing `miles.config` still reads nothing (existing subprocess test passes unchanged).
- [ ] `git diff origin/main -- tests/conftest.py` shows one added line and no removed line (apart from anything brought in by rebasing onto #50).
- [ ] `uv.lock` and `pyproject.toml` are unchanged. Nothing under `.claude/` is changed.
- [ ] Tests written and passing: `npm run check` exits 0 locally.
- [ ] CI is green.
- [ ] Permanent docs updated: README "Backend conventions" and `docs/TODO.md` as described above.
- [ ] No real personal data in any changed file, the commit message or the PR.

## Design notes

**Resolution**

| `MILES_PRIVATE_DIR` | `settings.private_dir` |
|---|---|
| unset | `<repo root>/private` |
| `data/exports` | `<repo root>/data/exports` |
| an absolute path | that path, unchanged |
| in a test (fixture) | `<tmp_path>/private` |

**Edge cases**

- **Empty value (`MILES_PRIVATE_DIR=`).** Becomes `Path(".")`, so `private_dir` is the repo root. Same as `db_path` today. Not handled here; noted in `docs/TODO.md`.
- **`~` is not expanded,** and `..` segments are not collapsed, because there is no `Path.resolve()`.
- **The folder may not exist.** Nothing here creates it. The command (T7) decides what a missing folder means.
- **Worktrees.** Each worktree's default is its own `<worktree>/private`, which doesn't exist, so an agent in a worktree can't reach the owner's data through the default.
- **Tests that remove the variable.** The three `test_config.py` tests that `delenv("MILES_PRIVATE_DIR")` get the real `<repo root>/private` path as a value. They only compare paths and never open them.
- **Fixture folder name.** `tmp_path / "private"` lives outside the repo, so the `.gitignore` rule for `private/` (hazard 12) doesn't apply.

**For later tasks (hazard 27).** #22 to #26 and #31 were planned against two settings fields. Any of them that pins the field set, the `.env.example` keys or the settings docs must now include `private_dir`.

## Open Questions

None blocking. Assumptions made in pipeline mode:

- ASSUMED: the fixture folder is `tmp_path / "private"` and is not created (because the issue only says "a folder inside `tmp_path`", and settings never touch the disk).
- ASSUMED: the field sits after `db_path` and shares its validator (because the issue says to resolve it the same way).
- ASSUMED: an empty `MILES_PRIVATE_DIR=` is left pointing at the repo root, as `db_path` does, and added to the existing `docs/TODO.md` entry (because the brief says to follow the `db_path` pattern and add nothing else). **Flag: persisted data.** Once T7 exists, an empty value would make the command look for `notes/`, `reminders/` and `sheets/` in the repo root and write `staging/` there, outside the gitignored folder.
- ASSUMED: the `conftest.py` docstrings are left as they are, although they mention only the database path (because the brief allows one added line in that file).
- ASSUMED: `test_settings_has_exactly_db_path_and_port` is renamed to `test_settings_has_exactly_expected_fields` (because the old name would be wrong).
- ASSUMED: `docs/TODO.md` is edited and `docs/TESTING_AND_EVALUATION.md` is not (because the TODO entries name the settings explicitly, and there is nothing to check by hand until the command exists).
- ASSUMED: the new `.env.example` key is the only owner-visible change, as already recorded in scope §7. **Flag: user-visible.** The owner's existing `.env` needs no edit, because the default applies.
