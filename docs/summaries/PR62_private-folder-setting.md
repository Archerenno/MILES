# PR #62: Private-folder setting (`MILES_PRIVATE_DIR`) with test isolation

Issue #53 (T1 of epic #4). Plan: `plan/issue-53-private-folder-setting.md`. Branch: `feat/issue-53-private-folder-setting`. Review rounds: 1, approved first time.

## 1. Criticality
Criticality: med

- Technical risk: med. The change is small, but it touches two shared pieces: the one settings object, and the fixture that keeps every test away from real personal data. If the fixture line were wrong, a later test of the import command could read the owner's real exports and overwrite real staging files. No code uses the folder yet, so merging this PR can't cause that by itself, and rolling it back undoes it completely.
- Design decisions: low. Nothing the owner does or sees in MILES changes (§3).
- Considered higher: high, for two reasons. First, an empty `MILES_PRIVATE_DIR=` points at the repo root, where personal staging files would not be gitignored (§4.2). Nothing writes there yet, and issue #59 already carries the requirement to handle it. Second, some acceptance criteria have no automated test, but each has a `cli` row in §7.
- Criteria resting only on testing-table rows: 8, 9, 10, 11, 12, 13

## 2. What was built, compared with the plan

### 2.1 A setting for the personal-data folder

The import command planned for epic #4 will read the owner's exports from `private/` and write staging files back there. Until now MILES had no setting for that folder, so the command would have had to work the path out for itself, and tests could not have redirected it.

`Settings` in `src/miles/config.py` now has `private_dir`, read from `MILES_PRIVATE_DIR`, with `private` as the default. It follows the same rules as the database path. A relative value is taken from the repo root, whichever folder the command is run from, and an absolute value is used as given. Loading settings only works out the path. It doesn't check that the folder exists, and it doesn't create it.

The database path keeps its own default (`private/miles.db`) and does not move when `MILES_PRIVATE_DIR` changes. `.env.example` lists the new key with its default.

### 2.2 Tests can't reach the real folder

Every test already runs with its database redirected into a temporary folder. One added line in `tests/conftest.py` does the same for the private folder. Any code that asks the settings for the folder during a test gets a temporary one. This was done before the import command exists so that the command's tests are safe from the start.

The protection only covers code that uses the setting. Code that builds the `private/` path from the repo root would bypass it, so the README now forbids that.

### 2.3 Divergence from the plan

None found. All seven planned files changed as described, and the plan is the only other file in the PR. `tests/conftest.py` has exactly one added line.

## 3. Design decisions

None that change how MILES works for its user. The owner can now move the exports folder with one optional `.env` line. The default matches the folder already in use, so an existing `.env` needs no edit. The issue asked for this, and the planner flagged it as the only owner-visible change.

## 4. Technical notes

### 4.1 Choices

- **One rule for both paths.** `db_path` and `private_dir` share a validator, so they can't start resolving differently.
- **The two paths are independent.** Deriving the database path from the private folder was rejected because it would change existing behaviour. Anyone who moves `MILES_PRIVATE_DIR` and wants the database to move too must also set `MILES_DB_PATH`.
- **The pinned-fields test was renamed** to `test_settings_has_exactly_expected_fields`, because its old name listed the fields.

### 4.2 Risks and gotchas

- **An empty value means the repo root.** `MILES_PRIVATE_DIR=` with nothing after it resolves to the repo root, as an empty `MILES_DB_PATH=` already does. Once the import command exists, that would put personal staging files in a folder that isn't gitignored, in a public repo. The planner left this unfixed on purpose and flagged it. It is recorded in `docs/TODO.md` and in a comment on issue #59, which must handle it before writing anything.
- **`~` is not expanded.** `MILES_PRIVATE_DIR=~/exports` would mean a folder literally named `~` under the repo root.
- **Each worktree has its own default.** In a worktree the default is that worktree's own `private/`, which normally doesn't exist, so agents there don't reach the owner's data by default.
- **Overlap with PR #50.** Both PRs edit `tests/conftest.py`, in separate places: #50 adds imports and an `engine` fixture, and this PR adds one line inside `_isolate_miles`. Reading both diffs, no conflict is expected, but a trial merge was not run. Whichever merges second must keep both changes.
- **Docstrings in `tests/conftest.py` mention only the database path.** They were left alone to keep the overlap with #50 to one line.
- **Later tasks of epic #19** (#22 to #26 and #31) were planned with two settings. Any that pins the list of settings must include `private_dir`.

## 5. What the human should check before merging

- Accept that the empty-value gap waits for issue #59 (§4.2). This is the only open judgement call.
- If PR #50 merges first, check that `tests/conftest.py` still has both sets of changes.

Checked while writing this summary, in the feature worktree:

- CI `backend` and `frontend` passed on commit `dd613c3`.
- The 30 backend tests passed, including with a `.env` file and a shell variable both setting `MILES_PRIVATE_DIR`.
- The commands behind rows 1 to 7, 9, 10 and 12 gave the expected results.
- The full diff was read, and it contains only invented paths and values.

`npm run check` as a whole was not rerun here. Row 8 covers it.

## 6. Proposed doc changes

The README and `docs/TODO.md` edits are already in this PR. For Finish & Cleanup:

- **`docs/TESTING_AND_EVALUATION.md`, section 2.** Add rows 1 to 6 of §7 alongside the existing rows, which stay valid. Add "PR #62, issue #53" to the section's opening sentence. The plan expected no change to this file. It is proposed because the automated tests block the default `.env` lookup, so only a manual row shows a plain `load_settings()` reading `MILES_PRIVATE_DIR` from the real `.env` location.
- Don't copy row 7, because issue #59 is expected to change that behaviour. Don't copy rows 8 to 13, because they only check this PR.
- No other permanent doc needs a change.

## 7. Manual testing for this branch

Run everything in Git Bash from the root of the feature worktree, after `npm run setup`. Never run these from the main checkout, which holds real personal data. Before starting, `ls -d .env private` must report that neither exists, and `env | grep MILES_` must print nothing. If either check fails, stop. No row needs the app to be running.

Rows 1 to 7 use this command, called **SHOW** in the table. Define it once per shell:

```bash
ROOT="$PWD"
SHOW() { uv run --frozen --project "$ROOT" python -c "from miles.config import load_settings as l; s=l(); print(s.private_dir, s.db_path, s.private_dir.exists(), sep='\n')"; }
```

It prints three lines: the private folder, the database path, and whether the private folder exists. `<root>` is the worktree root. Windows prints backslashes. A `VIRTUAL_ENV` warning from uv can be ignored.

| Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|
| Row 1: default folder, nothing created | `SHOW; ls -d private` | `<root>\private`, `<root>\private\miles.db`, `False`. Then `ls` reports that `private` doesn't exist | cli | ✅ auto: three lines as expected, third `False`; `private` not created |
| Row 2: a relative value resolves against the repo root, not the current directory | `(cd src && MILES_PRIVATE_DIR=data/exports SHOW)` | First line is `<root>\data\exports`, with no `src` in it. Third line is `False` | cli | ✅ auto: first line `<root>\data\exports`, no `src`; third `False` |
| Row 3: an absolute value is kept, and the database doesn't follow it | `MILES_PRIVATE_DIR=C:/invented/exports SHOW` | `C:\invented\exports`, then `<root>\private\miles.db`, then `False` | cli | ✅ auto: `C:\invented\exports`, `<root>\private\miles.db`, `False` |
| Row 4: the repo root's `.env` is read, and a shell variable beats it | `echo 'MILES_PRIVATE_DIR=data/from-dotenv' > .env; SHOW; MILES_PRIVATE_DIR=data/from-shell SHOW; rm .env` | The first run's first line is `<root>\data\from-dotenv`. The second run's first line is `<root>\data\from-shell` | cli | ✅ auto: first lines `<root>\data\from-dotenv`, then `<root>\data\from-shell` |
| Row 5: `.env.example` gives the defaults | `cp .env.example .env; SHOW; rm .env` | Same three lines as row 1 | cli | ✅ auto: same three lines as row 1 |
| Row 6: tests ignore the developer's `.env` and shell | `echo 'MILES_PRIVATE_DIR=data/from-dotenv' > .env; MILES_PRIVATE_DIR=data/from-shell uv run --frozen pytest -q; rm .env; ls -d data private` | pytest reports `30 passed`. `ls` reports that neither `data` nor `private` exists | cli | ✅ auto: `30 passed`; neither `data` nor `private` exists |
| Row 7: known gap, an empty value means the repo root | `MILES_PRIVATE_DIR= SHOW` | First line is `<root>` itself, third line is `True`. This is the accepted gap in §4.2, not the wanted end state | cli | ✅ auto: first line is `<root>`, third is `True` (the accepted gap) |
| Row 8: the full check passes locally | `npm run check; echo "exit $?"` | Lint, format check, typecheck, backend tests, frontend tests and the build all pass. The last line is `exit 0` | cli | ✅ auto: lint, format, typecheck, 30 backend tests, 2 frontend tests and build pass; `exit 0` |
| Row 9: the shared fixture file gained one line only | `git diff --numstat origin/main...HEAD -- tests/conftest.py` | One line of output: `1`, `0`, `tests/conftest.py` | cli | ✅ auto: one line: `1 0 tests/conftest.py` |
| Row 10: dependencies and the dev pipeline are untouched | `git diff --name-only origin/main...HEAD -- pyproject.toml uv.lock .claude` | No output | cli | ✅ auto: no output |
| Row 11: CI is green | `gh pr checks 62` | `backend` and `frontend` both show `pass` | cli | ✅ auto: `backend` and `frontend` both `pass` |
| Row 12: no personal paths or email addresses in the change | Run the privacy command below the table | No lines before `exit 1` (grep found nothing) | cli | ✅ auto: no matches, `exit 1` |
| Row 13: the docs cover the setting | `grep -n MILES_PRIVATE_DIR README.md docs/TODO.md` | One README line, the "How settings resolve" bullet. Two `docs/TODO.md` lines: the "Empty `MILES_DB_PATH=`" entry and the "T12 (#31) docs" entry | cli | ✅ auto: README line 92; `docs/TODO.md` lines 11 and 14, the two named entries |

### Verification run
- Commit: cb2e2a5 · Date: 2026-12-13 · Result: PASS
- ✅ 13 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

Privacy command for row 12. It leaves out this summary, which contains the search pattern:

```bash
git diff origin/main...HEAD -- . ':!docs/summaries' | grep -nE '^\+.*(C:[\\/]Users|/home/|[A-Za-z0-9._-]+@[A-Za-z0-9-]+\.[a-z]+)'; echo "exit $?"
```

It catches home-folder paths and email addresses only. The wider criterion, no personal data of any kind, was checked by reading the whole diff (§5).

## 8. Ready to merge? / Suggested further changes?

**Ready to merge** once the rows in §7 pass. The change matches the issue and the plan, and no further changes to this branch are suggested. The empty-value gap must be closed in issue #59 before the import command writes any file.
