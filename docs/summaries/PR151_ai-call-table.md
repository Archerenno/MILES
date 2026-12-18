# PR #151: the `ai_call` table and its migration

Issue #90, task T5 of epic #17 (ML-16 MILES v0 chat core). Plan: `plan/issue-90-ai-call-table.md`. Branch `feat/issue-90-ai-call-table`. Review: approved in round 1; after `origin/main` (with PR #148) was merged in and the revision re-pointed, approved again in round 2 on `aa0ad9c` with no required changes. No finding was declined. Team setting: solo.

## 1. Criticality
Criticality: med

- Technical risk: med. This is an additive migration that creates one new, empty table. It chains on PR #148's systems tables (`7029ccf01790`), and it runs against the owner's real database at the next start, with no backup. It touches no existing table or row, and nothing writes to the new table yet. If it were wrong, the worst outcomes are MILES refusing to start (a bad revision, or two Alembic heads if another revision lands on `main` first) or a table shape that later tasks have to rebuild. Neither loses data, because there is none in it. Reverting the PR alone doesn't put a started database right: the database would then record revision `ebd7a3d25ed5`, which the reverted code doesn't know, and MILES would stop at startup with "Can't locate revision". Running `npm run alembic -- downgrade 7029ccf01790` before the revert avoids that (§4.2). That is a recoverable inconvenience, not lasting damage. The change also needed a second review round, after the merge with PR #148, which is a med criterion by itself.
- Design decisions: low. Owners won't notice anything: the table stores a call log that nothing writes or reads yet (§3). The concept "every Claude call is logged with its cost" belongs to epic #17 and will be worth explaining when T6 and T7 make the cap work end to end.
- Considered higher: high, because this migration changes the owner's real database and there is still no backup. It doesn't apply: the revision only adds an empty table, existing data isn't touched, and a downgrade removes the table cleanly (tested). The "first storage of real data in a format costly to change" case starts with T7, when rows are first written.
- Criteria resting only on testing-table rows: none

## 2. What was built vs. planned

### 2.1 The problem

The Claude call service (T7) and the monthly spending cap (T6) both need a place to record every Claude call and what it cost. Before this PR, MILES had only ML-02's four systems tables (PR #148), and nowhere to record a call. This PR adds that record, the `ai_call` table, and the revision that creates it. It is storage only: nothing reads, sums or writes rows yet.

### 2.2 The call log table

Each row of `ai_call` describes one Claude call: what kind of request it was (for example `chat` or `daily_plan`), whether the owner started it or a schedule did, whether it was essential, which model was asked, how it ended (`started`, `ok`, `truncated`, `refused`, `error` or `unknown`), the error's class name if there was one, five token counts, the cost in US dollars and in NZ dollars (as whole millionths, so no rounding drift), whether the cost is still an estimate, and the exchange rate used. Token counts and the error name may be empty, because T7 will insert a row before the call (as `started`, with a worst-case estimated cost) and fill in the real numbers afterwards. Costs are never empty, so a running total is always possible.

Deliberately absent: any column for prompt or reply text (privacy, scope §2.2), any link to another table, any index, any unique rule and any database-side default. The model is `AICall` in `src/miles/db/ai_call.py`, registered in `src/miles/db/models.py`. The allowed origins and outcomes are defined once as `ORIGINS` and `OUTCOMES` in that module, and the database checks are built from them, so T6 and T7 can import the same values instead of repeating them.

### 2.3 What the database itself refuses

Seven named checks make the database reject bad rows even if application code has a bug: an unknown origin or outcome; a request type that is empty or has anything other than lower-case letters and underscores; an owner-started call marked non-essential; a negative token count; a negative cost; and an exchange rate that isn't above zero. The names (`ck_ai_call_...`) matter because SQLite can only change a named constraint later. The table also uses SQLite's `AUTOINCREMENT`, so a deleted row's id is never handed to a new row. Without it, SQLite reuses the highest deleted id, and anything that remembered the old id would silently point at a different call.

### 2.4 Exact decimals: `DecimalText`

The exchange rate (`nzd_per_usd`) must keep its exact digits, but SQLite has no decimal type and would store a float. The new column type `DecimalText` (in `src/miles/db/base.py`, exported from `miles.db`) stores the decimal as its text, for example `1.80`, and reads it back as the same `Decimal`. It refuses anything that isn't a finite `Decimal` (a float, a string, NaN, infinity) with a `ValueError`, so a caller can't store an inexact rate by accident. It lives in `base.py` rather than beside the table because generated revisions import only `miles.db.base`.

### 2.5 The revision

`src/miles/migrations/versions/ebd7a3d25ed5_ai_call_table.py` was produced with Alembic autogenerate against a temporary database, then read line by line against the plan's checklist. Its upgrade is a single `create_table`; its downgrade drops the table and nothing else. The only hand correction was splitting one over-long SQL string across lines for the linter, with identical SQL. It was generated on the baseline `0ce10d6767db`. PR #148 then landed `7029ccf01790` (the four systems tables) on the same parent, so `origin/main` was merged in and this revision's `down_revision` now names `7029ccf01790`. Only that line and the docstring's "Revises" changed. The history is one line: `0ce10d6767db`, `7029ccf01790`, `ebd7a3d25ed5`, with one head.

### 2.6 Tests and docs

`tests/test_db_ai_call.py` runs every test against the real revision (not a shortcut that builds tables directly). It pins the exact columns and their nullability, the absence of links, indexes and unique rules, the constraint names, `AUTOINCREMENT`, that ids are not reused even after every row is deleted, an exact round trip (including costs above 2^31 and the rate's digits), each accepted and each refused value, `DecimalText`'s refusals, and a downgrade and re-upgrade, where the downgrade must remove `ai_call` and leave every other table. Three existing tests that pin the list of tables (in `test_db_base.py`, `test_db_migrate.py` and `test_db_systems.py`) now expect `ai_call` as well as the systems tables. README, `docs/architecture.md`, `docs/TODO.md` and section 10 of `docs/TESTING_AND_EVALUATION.md` were updated on the branch. `npm run check` passes locally on the merged tree, and CI is green on `aa0ad9c`.

### 2.7 Divergence from the plan

None in substance. Four small points:

- The primary key name `pk_ai_call` is in the model and the revision, but SQLite doesn't store it, because with `AUTOINCREMENT` the key has to be written inline on the `id` column. The test checks the name on the model's table and in the revision instead of in the database. Recorded as `ASSUMED:` in the PR and explained in the README.
- No pydantic setting was added for the field called `model`, because pydantic raised no warning for it (checked with warnings as errors). The plan asked for a setting only if it warned.
- The table has 18 columns: the three base ones and 15 of its own. The plan's "sixteen" and "thirteen" are miscounts; its column table lists the same 15.
- The plan asked for two more `docs/TODO.md` edits: reword the entry about reading the first generated revision closely, and remove the one about testing that `env.py` loads the models. PR #148 had already removed both from `main`, so this branch doesn't touch them.

The plan's `env.py` check came out as expected: removing `import miles.db.models` from `env.py` makes the existing drift test fail, so no new test was needed.

## 3. Design decisions

None that owners experience. The table is internal storage that nothing uses yet. The choices that shape it (text columns with named checks rather than enums, the extra checks, `AUTOINCREMENT`, `DecimalText`) are technical and are covered in §4.

## 4. Technical notes

### 4.1 Conventions this table sets

- Fixed sets of values are plain text columns with a named `CheckConstraint`, not `Enum` columns. This keeps the first revision easy to read and avoids SQLAlchemy's separate enum handling. Planner `ASSUMED:`.
- Three checks beyond the issue's list (owner calls are essential, nothing negative, rate above zero) were added now because adding a check to a SQLite table later means rebuilding it. Planner `ASSUMED:`.
- `AUTOINCREMENT` is set through `__table_args__`. Any later `batch_alter_table` on this table must pass `sqlite_autoincrement=True` again in `table_kwargs`, or the rebuild silently drops it. The README now says so. This decision covers `ai_call` only. ML-02's systems tables made the same choice in PR #148; other tables still need their own decision (`docs/TODO.md`).
- SQLite's own `sqlite_sequence` table appears with the first `AUTOINCREMENT` table (now one of the systems tables) and stays after a downgrade. Expected, and the pinned test lists it.

### 4.2 Risks, in terms of what the owner would see

- **Two heads stop MILES starting.** This happened once already: PR #148 landed on the same parent, and this branch was re-pointed to it. Other epics may add revisions too. If another one merges before this PR and this branch isn't re-pointed, `main` would have two heads and MILES would refuse to start. The fix is one line (`down_revision`), and `test_single_head_and_base` catches it, but only if the branch is updated from `main` first. See §5.
- **Reverting after the owner has started MILES.** The owner's database would record `ebd7a3d25ed5`, and code without this revision can't find it, so MILES stops at startup with a "Can't locate revision" error. Run `npm run alembic -- downgrade 7029ccf01790` (on the real database, with this PR's code still checked out) before reverting, or rebuild the database. No data is lost either way, because the table is empty.
- **No backup before the upgrade.** Every start upgrades the database with no copy first. Harmless here, because the revision only adds an empty table, but the backup decision is still open and is now reworded in `docs/TODO.md` to be due before ML-02's (#3) tables are first written or conversations are stored (T12), whichever comes first.
- **The rate check casts text to a number.** `CAST(nzd_per_usd AS REAL) > 0` treats unreadable text as zero, so it is refused. `DecimalText` already refuses everything except finite decimals before the database sees it, so this is a second line of defence only.

### 4.3 Shared test metadata

Importing `miles.db.ai_call` in a test registers `ai_call` on the same in-process metadata that test-only tables use. Tests that build tables directly already pass an explicit table list, so nothing else changed.

## 5. Check before merging

1. **Update the branch from `main` immediately before merge and re-check the single Alembic head.** Merge `origin/main`, run `npm run alembic -- heads` with `MILES_DB_PATH` pointing at a temporary file, and confirm it prints one line. If another revision landed after `7029ccf01790`, set this revision's `down_revision` to that head (only that line), keep both sides of any text conflicts as the plan's "Before finishing" section describes, and run `npm run check` again. Two heads on `main` stop MILES starting. As of this summary the branch contains all of `origin/main`, and no other open PR adds a revision.
2. The stale test rows listed in §6.4 need updating in the Finish stage, or Verify runs of those sections will fail on the old revision id.
3. Optional: read §2.2 and confirm the column list matches what you expect T6 and T7 to need. Changing it later means a table rebuild, though that is cheap while the table is empty.

## 6. Proposed doc changes

The branch already updated README, `docs/architecture.md`, `docs/TODO.md` and section 10 of `docs/TESTING_AND_EVALUATION.md`, as the plan asked. Those edits read correctly. The changes below are what's still missing.

### 6.1 README

No further change.

### 6.2 `docs/architecture.md`

No further change.

### 6.3 `docs/TODO.md`

No further change. Compared with `main`, the branch rewords the id-reuse, constraint-name and backup entries and removes the `base.py` docstring entry, whose fix is in this PR. Those edits are correct.

### 6.4 `docs/TESTING_AND_EVALUATION.md`: stale rows outside section 10

PR #148 already moved these rows from the baseline to its own revision and tables. They will fail against this branch, which adds `ai_call` and a new head. Replace them in place (not alongside):

- **§4, row "The table list holds ML-02's four tables and loads no app or window code".** Rename it "The table list holds ML-02's four tables and `ai_call`, and loads no app or window code", and change the expected output to `Prints ['active_system', 'ai_call', 'ledger_entry', 'system', 'system_primitive'] []`.
- **§12, row "The health check answers with exactly four values".** Change `"db_revision":"7029ccf01790"` to `"db_revision":"ebd7a3d25ed5"`.
- **§12, row "Home shows the real backend's details".** Change `Database revision` `7029ccf01790` to `ebd7a3d25ed5`.
- **§14, rows "The health check answers on the configured port" and "Home shows the real backend, started by the real command".** Change `7029ccf01790` to `ebd7a3d25ed5` in both.
- **§15, row "Bare `miles` opens a window titled MILES ...".** Change every `7029ccf01790` (the health body and `Database revision` in the picture) to `ebd7a3d25ed5`.

Section 19 (PR #148's systems storage) has five more. Its intro keeps `7029ccf01790`, which is still the revision that creates those tables:

- **Row "Upgrading creates the four tables, each with `AUTOINCREMENT`, at the new head".** Change `7029ccf01790 (head)` to `ebd7a3d25ed5 (head)`, "exactly six lines" to "exactly seven lines", and add `ai_call True` after `active_system True`.
- **Rows "Downgrading removes the tables, and upgrading again restores them" and "A database already at the baseline (like the owner's) is upgraded by a normal start".** Change `7029ccf01790 (head)` to `ebd7a3d25ed5 (head)` and "the same six lines" to "the same seven lines" in both.
- **Row "The model registry lists the four tables and loads no app or window code".** Rename it "The model registry lists the four tables and `ai_call`, and loads no app or window code", and change the expected output to `Prints ['active_system', 'ai_call', 'ledger_entry', 'system', 'system_primitive'] []`.
- **Row "The health check reports the new revision".** Change `"db_revision":"7029ccf01790"` to `"db_revision":"ebd7a3d25ed5"`.

If another revision merges first and this one is re-pointed again, these rows (and section 10's) should name whichever revision is the final head.

### 6.5 `docs/TESTING_AND_EVALUATION.md`: section 10

The branch's section 10 edits replace the first-run, developer-commands, another-folder and new-revision rows and add the one-step-down row. Keep them. Add the rows from §7 below that aren't already there (rows 6 to 9) to section 10, using its existing setup block.

## 7. Manual testing for this branch

Rows 1 to 5 are the section 10 rows the branch already changed or added; they rely on the setup block at the top of section 10 of `docs/TESTING_AND_EVALUATION.md` (it creates `$TEMP/miles-pr77/env.sh`, `$W`, `migrate` and `show`). Run every row in Git Bash from the worktree root after `npm run setup`. Every database is temporary; never run these without `MILES_DB_PATH` set.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | A first run creates `ai_call`, the systems tables and Alembic's own table | `. "$TEMP/miles-pr77/env.sh"; export MILES_DB_PATH="$W/first/deeper/miles.db"; ls "$W/first"; migrate; show` | `ls` says `No such file or directory`. Then `migrated`, then SQL with `CREATE TABLE` lines for `active_system`, `ai_call`, `alembic_version`, `ledger_entry`, `system` and `system_primitive` (no others), where `ai_call` starts `id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT` and has seven `CONSTRAINT ck_ai_call_` checks, one `INSERT` line with the value `ebd7a3d25ed5`, and `DELETE FROM "sqlite_sequence";` | cli | ✅ auto: folder absent, `migrated`, exactly the six tables, seven `ck_ai_call_` checks, one `INSERT` with `ebd7a3d25ed5`, `DELETE FROM "sqlite_sequence";` |
| 2 | The developer commands report the new head | `. "$TEMP/miles-pr77/env.sh"; export MILES_DB_PATH="$W/cli/miles.db"; npm run alembic -- upgrade head; echo "exit $?"; npm run alembic -- current; npm run alembic -- check; echo "exit $?"; ls "$W/cli"` | `upgrade head` prints nothing of its own, then `exit 0`. `current` prints `ebd7a3d25ed5 (head)`. `check` prints `No new upgrade operations detected.`, then `exit 0`. `ls` prints `miles.db` | cli | ✅ auto: `exit 0`, `ebd7a3d25ed5 (head)`, `No new upgrade operations detected.`, `exit 0`, `miles.db` |
| 3 | The command line finds the migrations from another folder | After row 1: `. "$TEMP/miles-pr77/env.sh"; export MILES_DB_PATH="$W/first/deeper/miles.db"; R="$PWD"; cd "$W"; uv run --project "$R" alembic -c "$R/alembic.ini" current; cd "$R"` | Prints `ebd7a3d25ed5 (head)` | cli | ✅ auto: `ebd7a3d25ed5 (head)` |
| 4 | One step down removes only `ai_call` | `. "$TEMP/miles-pr77/env.sh"; export MILES_DB_PATH="$W/down/miles.db"; npm run alembic -- upgrade head; show \| grep "^CREATE TABLE" \| cut -c1-30; npm run alembic -- downgrade -1; show; npm run alembic -- current` | Six `CREATE TABLE` lines, one of them `CREATE TABLE ai_call ( id INTE`. Then SQL with `CREATE TABLE` lines for `active_system`, `alembic_version`, `ledger_entry`, `system` and `system_primitive` only (no `ai_call`), the value `7029ccf01790` and `DELETE FROM "sqlite_sequence";`. Then `7029ccf01790` | cli | ✅ auto: six tables including `ai_call`, then five without it, value `7029ccf01790`, `current` prints `7029ccf01790` |
| 5 | A new revision is still created with one command and is lint-clean | The "A new revision is created with one command and is already lint-clean" row of section 10, as changed on this branch | `ls` lists `0ce10d6767db_baseline.py`, `7029ccf01790_systems_tables.py`, `ebd7a3d25ed5_ai_call_table.py` and a file ending `_probe.py` (a `__pycache__` folder may also appear). Then `All checks passed!` and `6 files already formatted`. `git status` prints nothing | cli | ✅ auto: three revisions plus `4dcdd4079752_probe.py` (and `__pycache__`), `All checks passed!`, `6 files already formatted`, `git status` empty |
| 6 | A database at the baseline upgrades through the systems tables to the new table | `. "$TEMP/miles-pr77/env.sh"; export MILES_DB_PATH="$W/owner-like/miles.db"; npm run alembic -- upgrade 0ce10d6767db; npm run alembic -- current; npm run alembic -- upgrade head; npm run alembic -- current; show \| grep -c "^CREATE TABLE ai_call"` | `0ce10d6767db`, then `ebd7a3d25ed5 (head)`, then `1` | cli | ✅ auto: `0ce10d6767db`, `ebd7a3d25ed5 (head)`, `1` |
| 7 | The database refuses an unknown origin by the check's name | After row 2: `. "$TEMP/miles-pr77/env.sh"; export MILES_DB_PATH="$W/cli/miles.db"; uv run python -c $'import os, sqlite3\nc = sqlite3.connect(os.environ["MILES_DB_PATH"])\ntry:\n    c.execute("INSERT INTO ai_call (created_at, updated_at, request_type, origin, essential, model, outcome, cost_usd_micros, cost_nzd_micros, cost_is_estimate, nzd_per_usd) VALUES (\'2026-01-01 00:00:00\', \'2026-01-01 00:00:00\', \'chat\', \'user\', 1, \'synthetic-model\', \'started\', 0, 0, 1, \'1.80\')")\n    print("accepted")\nexcept sqlite3.IntegrityError as e:\n    print(e)'` | Prints `CHECK constraint failed: ck_ai_call_origin_valid` | cli | ✅ auto: `CHECK constraint failed: ck_ai_call_origin_valid` |
| 8 | The health check reports the new revision | `D="$(cygpath -m "$TEMP")/miles-pr151"; rm -rf "$D"; MILES_DB_PATH="$D/miles.db" MILES_PRIVATE_DIR="$D/private" MILES_PORT=8765 uv run miles serve > "$D.log" 2>&1 & P=$!; for i in $(seq 30); do curl -s http://127.0.0.1:8765/api/health && break; sleep 1; done; echo; kill $P` | `{"status":"ok","name":"MILES","version":"0.1.0","db_revision":"ebd7a3d25ed5"}` | cli | ✅ auto: exact JSON on port 8765 with `"db_revision":"ebd7a3d25ed5"`; port free before and after |
| 9 | A database at PR #148's revision upgrades to the new table, and keeps the systems tables | `. "$TEMP/miles-pr77/env.sh"; export MILES_DB_PATH="$W/systems-first/miles.db"; npm run alembic -- upgrade 7029ccf01790; npm run alembic -- current; npm run alembic -- upgrade head; npm run alembic -- current; show \| grep -c "^CREATE TABLE"` | `7029ccf01790`, then `ebd7a3d25ed5 (head)`, then `6` | cli | ✅ auto: `7029ccf01790`, `ebd7a3d25ed5 (head)`, `6` |

### Verification run
- Commit: 7168d40 · Date: 2026-12-18 · Result: PASS
- ✅ 9 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

Rows 1 to 5 replace the matching section 10 rows (the branch already did this). Rows 6 to 9 are new and should be added to section 10. Row 8 overlaps the §12 and §14 health rows, which are corrected in §6.4.

### 7.1 Earlier verification

The **Verified** column was reset when this summary was regenerated. The last run, on `90d9458` (2026-12-18), had rows 1 to 7 and 9 passing. Row 8 was not run as written, because that run wasn't allowed to use port 8765; the same command on port 18791 returned exactly the expected JSON. Only this summary has changed since `90d9458`, not the code, tests or other docs.

## 8. Ready to merge? / Suggested further changes?

Ready to merge, after three things:

1. Immediately before merging, update the branch from `main` and confirm `npm run alembic -- heads` (on a temporary `MILES_DB_PATH`) prints exactly one head. Re-point `down_revision` if another revision landed first, then run `npm run check` (§5, item 1).
2. Run Verify again on §7, including row 8 on port 8765, which hasn't been run as written yet (it passed on another port, §7.1).
3. In the Finish stage, apply §6.4 (the stale rows that still expect `7029ccf01790` as the head, or a table list without `ai_call`) and add §7 rows 6 to 9 to section 10.

No code changes are suggested.
