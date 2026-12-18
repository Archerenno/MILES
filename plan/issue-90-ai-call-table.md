# The `ai_call` table and the first real migration

Issue #90, task T5 of epic #17 (ML-16 MILES v0 chat core). Epic scope: `plan/epics/issue-17-miles-chat-core/scope.md` (§2.2, §2.7, §3.3, §6.5, §6.7 item 44).

Branch `feat/issue-90-ai-call-table`, based on `origin/main` at `f569827`. The single Alembic head there is the empty baseline `0ce10d6767db`. Since then PR #148 landed `7029ccf01790` on that baseline, so this revision now chains on `7029ccf01790`, as "Before finishing" describes.

## Problem statement

Every Claude call MILES makes has to be logged with its cost, so that the monthly cap (T6) and the call service (T7) have something to read and write. The log is the `ai_call` table. On `main` it is also MILES's first real table and the first non-empty Alembic revision. That revision runs against the owner's real database at the next start, with no backup, so it must be small, read line by line, and reversible.

This task delivers only storage: the model, the revision, and tests. Nothing reads, sums or writes rows yet.

## Requirements

### Functional

1. A table model `AICall` (`__tablename__ = "ai_call"`) in a new module `src/miles/db/ai_call.py`, a subclass of `MilesModel`, imported in `src/miles/db/models.py`.
2. Columns besides `id`, `created_at`, `updated_at` (exactly these, no others):

   | Column | Type | Null | Notes |
   |---|---|---|---|
   | `request_type` | text | no | Lower-case letters and underscores only, not empty |
   | `origin` | text | no | `owner` or `scheduled` |
   | `essential` | boolean | no | Must be true when `origin` is `owner` |
   | `model` | text | no | The model ID sent |
   | `outcome` | text | no | `started`, `ok`, `truncated`, `refused`, `error`, `unknown` |
   | `error_type` | text | yes | An error class name; never a message |
   | `input_tokens`, `cache_write_5m_tokens`, `cache_write_1h_tokens`, `cache_read_tokens`, `output_tokens` | integer | yes | Null until known; never negative |
   | `cost_usd_micros`, `cost_nzd_micros` | integer | no | Never negative |
   | `cost_is_estimate` | boolean | no | |
   | `nzd_per_usd` | exact decimal, stored as text | no | Greater than zero |

3. The table uses SQLite `AUTOINCREMENT`, so a deleted row's id is never given to a new row.
4. Every check constraint has an explicit name. The primary key gets `pk_ai_call` from `NAMING_CONVENTION`. There are no foreign keys, no unique constraints, no indexes, no column for prompt or reply text, and no server defaults.
5. One Alembic revision that creates the table, chained on the single head, with a `downgrade` that drops it.
6. A column type `DecimalText` in `src/miles/db/base.py` (exported from `miles.db`) that stores a `Decimal` as its exact string and reads it back as a `Decimal`. It refuses anything that isn't a finite `Decimal`.
7. The tests that pin "MILES has no tables" are updated on purpose (see "Tests").
8. Docs updated: README, `docs/architecture.md`, `docs/TODO.md`, `docs/TESTING_AND_EVALUATION.md` section 10.

### Non-functional

- **Safety of the real database.** Every Alembic command in this task runs with `MILES_DB_PATH` pointing at a temporary file. Never run `upgrade`, `downgrade` or `revision --autogenerate` without it.
- **Exactly one head** on the branch at every commit, and again after the final update from `main` (see "Before finishing").
- **Privacy.** Synthetic test data only. The table can't hold prompt or reply text.
- **Import rules unchanged.** `miles.db` imports only `miles.config` and `miles.db` from MILES. Nothing here imports `miles.ai`.
- **Manual steps (hard rule 7).** None for the owner: the table appears at the next start. No UI, so nothing keyboard-related.
- No new dependency.

## Proposed implementation

### 1. `src/miles/db/base.py`: add `DecimalText`

A `TypeDecorator[Decimal]` beside `UTCDateTime`, `impl = String`, `cache_ok = True`.

- Bind: `None` passes through. Otherwise the value must be a `Decimal` (not `bool`, `int`, `float` or `str`) and `is_finite()`; if not, raise `ValueError` naming the type or value. Store `str(value)`.
- Result: `None` or `Decimal(value)`.

Add it to the imports and `__all__` in `src/miles/db/__init__.py`, and add one line to that docstring's conventions list ("Use `DecimalText` for an exact decimal; SQLite has no decimal type").

Rejected: `sa.Numeric` (SQLite stores a float, loses exactness and SQLAlchemy warns); a plain `str` field (every caller would convert by hand); an integer of scaled units (the rate's precision isn't fixed by the setting). The type lives in `base.py`, not in `ai_call.py`, because the revision template imports only `miles.db.base` and autogenerate renders the type by its module path.

### 2. `src/miles/db/ai_call.py`: the model

```python
ORIGINS = ("owner", "scheduled")
OUTCOMES = ("started", "ok", "truncated", "refused", "error", "unknown")


class AICall(MilesModel, table=True):
    __tablename__ = "ai_call"
    __table_args__ = (
        CheckConstraint(
            "request_type <> '' AND request_type NOT GLOB '*[^a-z_]*'",
            name="request_type_format",
        ),
        CheckConstraint("origin IN ('owner', 'scheduled')", name="origin_valid"),
        CheckConstraint(
            "origin <> 'owner' OR essential = 1", name="owner_is_essential"
        ),
        CheckConstraint("outcome IN (...six values...)", name="outcome_valid"),
        CheckConstraint(
            "...each token column IS NULL OR >= 0...", name="tokens_not_negative"
        ),
        CheckConstraint(
            "cost_usd_micros >= 0 AND cost_nzd_micros >= 0", name="costs_not_negative"
        ),
        CheckConstraint("CAST(nzd_per_usd AS REAL) > 0", name="nzd_per_usd_positive"),
        {"sqlite_autoincrement": True},
    )
```

- Build the `IN (...)` text of the `origin` and `outcome` checks from `ORIGINS` and `OUTCOMES`, so T6 and T7 import the same tuples and the values exist once.
- Fields are plain `str`, `bool`, `int`, `int | None`, `str | None`. Don't type a field as an `Enum`: SQLModel would create an `sa.Enum` column. Nullable fields default to `None`; every other field has no default.
- `nzd_per_usd: Decimal = Field(sa_type=DecimalText, nullable=False)`.
- `GLOB` is case-sensitive in SQLite, so `Chat` is refused.
- The final names are `ck_ai_call_<name>` through the convention.
- Module docstring: what the table is, that it holds no prompt or reply text and links to no other table, and that ids are never reused.
- If pydantic warns about the field name `model`, keep the column name `model` and silence the warning in the model's config; don't rename the column.

### 3. `src/miles/db/models.py`

Import `ai_call` beside `base` and fix the docstring ("There are no tables yet").

### 4. The revision

With `MILES_DB_PATH` set to a temporary file in the shell first:

```bash
npm run alembic -- upgrade head
npm run alembic -- revision --autogenerate -m "ai_call table"
```

Then read the generated file against this list and correct it by hand:

- `down_revision` is the single head (`0ce10d6767db` unless another revision has landed; see "Before finishing").
- `upgrade` is one `op.create_table("ai_call", ...)` and nothing else: no change to any other table, no index.
- Sixteen columns (three base, thirteen from requirement 2) with the nullability in the table above. `created_at` and `updated_at` are `miles.db.base.UTCDateTime()`. `nzd_per_usd` is `miles.db.base.DecimalText()`. Text columns are `sqlmodel.sql.sqltypes.AutoString()`.
- All seven check constraints are present, each as `name=op.f("ck_ai_call_...")`. The primary key is `name=op.f("pk_ai_call")`.
- `sqlite_autoincrement=True` is passed to `create_table`.
- No unnamed constraint. In particular the two boolean columns must not bring a `CHECK` of their own.
- `downgrade` is `op.drop_table("ai_call")` only.
- No import of `miles.db.ai_call` or `miles.db.models` in the revision.

Then, still on the temporary database: `upgrade head`, `check` (must print "No new upgrade operations detected."), `downgrade -1`, `upgrade head`, `heads` (one line). Record in the PR description that the revision was read against this list and what, if anything, was corrected.

`sqlite_sequence` is SQLite's own table. It appears with the first `AUTOINCREMENT` table and stays after a downgrade. That is expected.

### 5. Tests

New file `tests/test_db_ai_call.py`. Its `db` fixture runs `migrate_to_head(settings)` and returns the `engine` fixture, so every test exercises the real revision, not `create_all`. Synthetic values only.

| Test | Checks |
|---|---|
| columns and nullability | The exact column set and each column's nullability, through `inspect`. This is also the "no prompt or reply text" check. |
| no links | `get_foreign_keys`, `get_unique_constraints` and `get_indexes` are all empty. |
| constraint names | `pk_ai_call`, and exactly the seven `ck_ai_call_*` names. |
| autoincrement | The table's SQL in `sqlite_master` contains `AUTOINCREMENT`. |
| ids are not reused | Insert two rows, delete the one with the highest id, insert another: its id is higher than both. Also delete every row and insert: the id is still higher. |
| round trip | A `started` row with null tokens and null `error_type`, read back in a new session. Cost values above 2^31 survive. `nzd_per_usd` comes back as `Decimal("1.80")` with the same digits. |
| valid values | Each of the six outcomes, both origins, `request_type` `chat` and `daily_plan`, and a scheduled non-essential row are accepted. |
| refused values (parametrised, each `IntegrityError`) | `origin` `user`; `outcome` `done`; `request_type` `""`, `Chat`, `chat1`, `chat-x`, `chat x`; `origin` `owner` with `essential` false; a negative value in each token column; a negative value in each cost column; `nzd_per_usd` of `Decimal("0")`. |
| `DecimalText` refuses bad values | A `float`, a `str`, `Decimal("NaN")` and `Decimal("Infinity")` each raise `StatementError` whose `orig` is a `ValueError`. |
| down and up again | Find the `ai_call` revision in `ScriptDirectory`, downgrade to its `down_revision`: no `ai_call` table. Upgrade to head: the table is back. |

Existing tests to change on purpose:

- `tests/test_db_base.py::test_registry_registers_no_tables`: rename to `test_registry_registers_exactly_the_known_tables` and assert `set(metadata.tables) == {"ai_call"}`.
- `tests/test_db_migrate.py::test_second_call_changes_nothing`: it pins `["alembic_version"]`. Compare sorted names with `["ai_call", "alembic_version", "sqlite_sequence"]`, before and after the second call.

Existing tests that must pass unchanged: `test_every_registered_model_has_a_revision`, `test_single_head_and_base`, `test_baseline_downgrades_cleanly` (SQLAlchemy's inspector leaves `sqlite_sequence` out; confirm, and don't loosen the test), `test_autogenerated_revision_runs_without_edits`, `test_no_create_all_call_in_src`, `tests/test_db_imports.py`.

**`env.py` check (a `docs/TODO.md` entry).** Remove `import miles.db.models` from `src/miles/migrations/env.py` temporarily and run `test_every_registered_model_has_a_revision`. With a real table it is expected to fail. Restore the import. If it fails, the entry is covered and is removed from `docs/TODO.md`. If it still passes, add a test to `tests/test_db_ai_call.py` that fails without the import, then remove the entry.

Run `npm run check` at the end.

### 6. Docs

- **`README.md`, Backend conventions.** A new bullet after "Writing a migration", "Call log table": `ai_call` in `miles.db.ai_call` is the Claude call log and the first table; it holds costs and token counts, never prompt or reply text, and links to nothing. The pattern it sets: `AUTOINCREMENT` through `__table_args__`, which a later `batch_alter_table` on the table must pass again in `table_kwargs`; fixed sets of values as plain text columns with a named `CheckConstraint`, not `Enum`; `DecimalText` for an exact decimal; `sqlite_sequence` stays after a downgrade. State that `AUTOINCREMENT` here decides nothing for other epics' tables.
- **`docs/architecture.md`.** "Model registry": replace "No table is registered yet" with the registered table and its module. "Tables and the base model": one line on `DecimalText`. "Integer ids": keep the pointer to `TODO.md`.
- **`docs/TODO.md`.** Reword, don't delete, unless stated:
  - "Decide on id reuse before ML-02's (#3) first table": decided for `ai_call` (it uses `AUTOINCREMENT`, #90); still open as a rule for other tables.
  - "Composite constraint names": `ai_call` has none; still open for the first table that needs one.
  - "Read ML-02's (#3) first generated revision closely": the first generated `create_table` was read in #90; the first generated rebuild of a real table (`batch_alter_table`) still needs the same read.
  - "test that `env.py` loads `miles.db.models`": per the check above.
  - "Decide on a backup before MILES holds real data": the first table now exists and holds only call costs; the decision is still needed before conversations (#17, T12) or ML-02 (#3) store data that can't be rebuilt.
  - "`base.py` docstring" (an unnamed `CheckConstraint` raises at class definition): fix the docstring while editing `base.py` and remove the entry.
- **`docs/TESTING_AND_EVALUATION.md`, section 10.** Its intro says to update the expected ids and tables when a revision is added. Update the rows that name `0ce10d6767db` as the head or say "exactly one `CREATE TABLE`" (the first run, `current`, and "from another folder" rows), and add one `cli` row: upgrade a temporary database, show it, downgrade one step, show it again; `ai_call` is there and then gone. Rows that use the made-up `start` revision need no change.

### Before finishing (single head)

Draft PR #148 (`feat/issue-111-systems-storage`, epic #3) carries revision `7029ccf01790` on the same baseline, and edits the same lines of `models.py`, both pinned tests, `README.md`, `docs/TODO.md` and `docs/architecture.md`. Other epics (#5, #6, #68) may add revisions too. So, immediately before opening the PR and again before any later push:

1. `git fetch origin` and merge `origin/main` into the branch.
2. `npm run alembic -- heads` (with the temporary `MILES_DB_PATH`). If it prints more than one line, set this revision's `down_revision` to the head that came from `main`. Don't regenerate: the table is independent, so only that line changes.
3. Resolve text conflicts by keeping both sides: both imports in `models.py`, the union of table names in the two pinned tests (plus `sqlite_sequence` once), both README bullets, and for `docs/TODO.md` entries the other side already removed, leave them removed.
4. Run `npm run check` again. `test_single_head_and_base` and `test_every_registered_model_has_a_revision` must pass on the merged tree.

Say in the PR description which head the revision chains on, and that the branch must be updated from `main` and re-checked immediately before merge (scope §6.7 item 44). Two heads on `main` stop MILES starting.

### Alternatives rejected

- **`sa.Enum` for `origin` and `outcome`.** It brings its own constraint and type handling; a text column with a named check is plainer to read in the first revision and to change later.
- **Defining the table in `miles.ai`.** `miles.db.models` can't import a higher layer (scope §3.1).
- **An index on `created_at` for the monthly sum.** Not asked for; one user makes few rows. T6 can add one if it measures a need.
- **Writing the revision by hand.** The issue requires autogenerate plus a close read, and this is the first real use of it.

## Acceptance criteria

- [ ] `AICall` exists in `src/miles/db/ai_call.py` with exactly the columns in requirement 2, and is imported in `miles.db.models`.
- [ ] One new revision creates `ai_call` with `AUTOINCREMENT`, `pk_ai_call` and seven named checks; its `downgrade` drops the table.
- [ ] `npm run alembic -- heads` prints one head after the final merge of `origin/main`.
- [ ] `test_every_registered_model_has_a_revision`, `test_single_head_and_base`, `test_baseline_downgrades_cleanly` and `test_no_create_all_call_in_src` pass.
- [ ] Upgrade then downgrade on a temporary database leaves no `ai_call` table (tested).
- [ ] A deleted row's id is not reused (tested).
- [ ] The checks on `origin`, `outcome`, `request_type`, owner-is-essential, negative tokens and costs, and a non-positive rate are tested, with accepted and refused values.
- [ ] `DecimalText` round-trips a `Decimal` exactly and refuses non-`Decimal` and non-finite values (tested).
- [ ] The two pinned tests are updated as described; `tests/test_db_imports.py` passes unchanged.
- [ ] No Alembic command was run against a real database.
- [ ] Tests written and passing; `npm run check` passes; CI green.
- [ ] Permanent documentation updated: README, `docs/architecture.md`, `docs/TODO.md`, `docs/TESTING_AND_EVALUATION.md` section 10.
- [ ] The PR description records the close read of the generated revision and the head it chains on.

## Design notes

- **Row lifecycle (for context; T7 builds it).** Insert with `outcome` `started`, worst-case cost and `cost_is_estimate` true; update to a final outcome with real tokens and cost. So tokens and `error_type` start null, and costs are never null.
- **`essential` rule.** `origin = 'owner'` implies `essential`. A scheduled row may be either.
- **`request_type`.** `chat`, `daily_plan` pass. Empty, upper case, digits, hyphens, spaces and non-ASCII letters fail.
- **Integers.** SQLite integers are 64-bit, so micros can't overflow in practice.
- **`nzd_per_usd` as text.** `"1.80"` is stored and read as `Decimal("1.80")`. The positive check casts to a real only inside the constraint.
- **Timestamps.** `created_at` (UTC) is what T6 will use for the month. No extra time column.
- **Downgrade and data.** Dropping the table loses the call log. Acceptable: a downgrade is a developer action, never run by the app.
- **Shared metadata in tests.** Importing `miles.db.ai_call` in a test module registers `ai_call` on the in-process metadata that test-only tables share. Tests that call `create_all` already pass an explicit `tables=` list, so nothing changes for them.

## Open Questions

None block the build. Assumptions made in pipeline mode:

- ASSUMED: `nzd_per_usd` is stored as text through a new `DecimalText` type in `miles.db.base` (because SQLite has no decimal type, a float would lose the exact rate, and the revision template imports only `miles.db.base`).
- ASSUMED: `origin`, `outcome` and `request_type` are plain text columns with named check constraints, not `Enum` columns (because the issue wants every constraint named explicitly and the first revision easy to read).
- ASSUMED: three checks beyond the ones the issue lists are added: owner rows are essential, token and cost values are never negative, and the rate is above zero (because scope §3.3 states the first, the others protect the spend total, and adding a check later means rebuilding the table).
- ASSUMED: no index, unique constraint, foreign key or server default is added (because the issue asks for none and one user makes few rows).
- ASSUMED: the model lives in `src/miles/db/ai_call.py` as class `AICall`, with `ORIGINS` and `OUTCOMES` tuples for T6 and T7 to import (because the issue says "a new `miles.db` module" and names no file).
- ASSUMED: the revision chains on `0ce10d6767db`, and is re-pointed by hand if PR #148's `7029ccf01790` or another revision reaches `main` first (because that is the single head on `origin/main` today and scope §6.7 item 44 gives this rule).
- ASSUMED: no dedicated test that `env.py` loads the registry is added if removing the import already fails the drift test (because the existing test then covers it and hard rule 3 says build only what's stated).
- ASSUMED: `docs/architecture.md` and section 10 of `docs/TESTING_AND_EVALUATION.md` are updated as well as the README and `docs/TODO.md` the issue names (because both pages state facts this change makes false, and each says to update it when a table or revision is added).
- ASSUMED: the stale `base.py` docstring noted in `docs/TODO.md` is corrected in passing (because the file is being edited and the entry is about check constraints, which this task is the first to use).
- ASSUMED: the backup decision stays open and is only reworded in `docs/TODO.md` (because `ai_call` holds no data that can't be lost, and backup is ML-21, #40).
