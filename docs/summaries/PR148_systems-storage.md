# PR #148 summary: systems storage, the four tables and the epic's one Alembic revision (#111)

Task T3 of epic #3 (ML-02, the systems framework). Plan: `plan/issue-111-systems-storage.md`. Branch: `feat/issue-111-systems-storage`. Review: approved in round 1, no declined rounds. Team setting: solo. CI (`backend`, `frontend`) is green. `main` has moved since the branch was cut (#141, #143, #144, #145 and #147 merged) and was merged into the branch. The only conflict was the README's "API" bullet, which `main` rewrote for service packages; the merge keeps `main`'s wording and this PR's "Systems tables" bullet above it, with no code change. The Alembic head on `main` is still the baseline `0ce10d6767db`, so the new revision's parent is correct.

## 1. Criticality
Criticality: med

- Technical risk: med. This is the first Alembic revision that creates tables, and it runs on the owner's real database (`private/miles.db`) the next time MILES starts from `main`. It is additive: it creates four empty tables and two indexes, moves and deletes no rows, and inserts nothing, which is the "additive migration" med criterion. No real data is stored yet: nothing writes these tables until later tasks of the epic add the service, so the "storing real data for the first time in a costly format" high criterion doesn't apply yet. One risk does survive a plain revert (§3.4): once the real database has been upgraded to `7029ccf01790`, reverting this PR leaves a database whose revision the code no longer knows, and MILES refuses to start ("Can't locate revision") until someone runs `npm run alembic -- downgrade 0ce10d6767db` on it before reverting. No data is lost in that case and the fix is one command, so it is a nuisance, not damage. The schema is pinned by automated tests (columns, nullability, constraint names, `AUTOINCREMENT`, drift check, down-and-up).
- Design decisions: low. Nothing a user sees or does changes (§2.1). The shape of the systems data (systems with sub-systems, primitives, a ledger, one active system) was decided in the epic scope (§3.2), not here; the planner's choices only fill in details (§2.2), and the concept first works end to end in a later task.
- Considered higher: high on the technical axis, because this fixes the storage format that ML-02's real data will first be written in, and because a revert after the upgrade has run leaves the real database at an unknown revision. It didn't apply: the tables hold no real data yet, so changing the format now costs one more migration, and the revert case loses nothing and is fixed by one documented command. On the fence, so the lower level.
- Criteria resting only on testing-table rows: none

## 2. Design decisions

### 2.1 None that users experience

This PR is storage only. It adds no route, no screen, no setting and no rule. The tables are empty and nothing in MILES reads or writes them yet. The one outward trace is that `GET /api/health` and Home's "Database revision" now show `7029ccf01790` instead of `0ce10d6767db` (§3.5).

### 2.2 Details the planner chose (all `ASSUMED:` in the plan, none changed by the executor)

These fix how the systems data will be held, but each is a detail inside the shape the scope already set:

- **Ids are never reused.** Every table uses SQLite's `AUTOINCREMENT`, and rows are never deleted (archived instead, via `archived_at`). An id that ends up in a log, an export or the AI's notes therefore always means the same record. This settles the open TODO on id reuse for these four tables only.
- **One active system at most.** `active_system` is a one-row pointer table, enforced by a check constraint (`id = 1`). The row isn't created here; a later task creates it on first use.
- **The database checks little.** Only `NOT NULL`, uniqueness of `uid`, foreign keys and the one-row check are enforced by SQLite. Rules such as "amount isn't zero", allowed `kind` values and name lengths belong to the service's schemas (later tasks), as the issue says "no validation".
- **Deletes aren't planned for.** Foreign keys have no `ON DELETE` action, and there are no ORM relationships; the service looks records up by id.

## 3. What was built vs. what was planned

Everything in the plan was built, file for file. Nothing under `src/miles/api/`, `frontend/` or `.claude/` changed, and `uv.lock` is untouched. Three departures, all accepted by the reviewer:

1. **Indexes created directly, not in batch blocks.** Autogenerate wrapped the two `create_index` / `drop_index` calls in `batch_alter_table` blocks (because `env.py` turns batch mode on for SQLite). The plan forbids `batch_alter_table` in this revision, so the executor replaced them with the equivalent plain calls. On a fresh table a batch block would only have added an unneeded table rebuild. `alembic check` still reports no difference.
2. **`state` uses the plan's fallback, `sa_column`.** With the plan's first choice (`sa_type` plus a `{}` default), SQLModel also turned the default into a SQLAlchemy column default, so an explicit `state=None` was quietly stored as `{}` instead of being refused, and the planned test caught it. The fallback keeps the default in Python only; the generated table is identical. `definition`, which has no default, keeps `sa_type`.
3. **One extra TODO entry closed.** "Test that a request's session never commits by itself" (from PR #79) is now covered by the new `tests/test_api_session.py`, so it was removed along with the two the plan named.

### 3.1 The four tables

Problem: ML-02 needs somewhere to keep systems, the parts they're built from, the history of balance changes, and which system is active, and MILES had no table at all. `src/miles/db/systems.py` now defines four table models, each built on `MilesModel` (so each has an id and UTC created/updated times):

- **`system`**: a system, or a sub-system when `parent_id` points at another system. Name, description, an archive time and a version counter.
- **`system_primitive`**: one building block of a system: its `kind`, a schema version, a name and notes, a JSON `definition`, a JSON `state` (default `{}`), separate version counters for each, and an archive time.
- **`ledger_entry`**: one change to a primitive's balance: a whole-number `amount`, a `reason`, an optional `rule_id` naming the rule that caused it, and when it happened.
- **`active_system`**: the single pointer to the active system, which may be empty.

Each record also has a text `uid`, unique per table, which later tasks use as the stable outside name. The module's docstring records the two rules later code must keep: rows are never deleted, and a JSON value is replaced by assigning a new one, never edited in place (the ORM doesn't notice in-place edits). `src/miles/db/models.py` imports the module so Alembic sees the tables.

### 3.2 JSON that really refuses "nothing"

Problem: with SQLAlchemy's plain JSON type, Python `None` is saved as the JSON text `null`, which satisfies `NOT NULL`, so "not nullable" would mean nothing. The JSON columns use `JSON(none_as_null=True)`, so `None` becomes a real SQL `NULL` and SQLite refuses it. A test covers both JSON columns.

### 3.3 The revision

`src/miles/migrations/versions/7029ccf01790_systems_tables.py` was generated by Alembic's autogenerate from the models (its first use on real models), then read line by line. It creates the four tables (`system` first, children after), each with `AUTOINCREMENT`, plus non-unique indexes on `system_primitive.system_id` and `ledger_entry.primitive_id`. Every constraint gets a predictable name from the naming convention (`uq_system_uid`, `fk_system_primitive_system_id_system`, `ck_active_system_single_row` and so on). `downgrade` drops the indexes and tables, children first. The full text is in the PR description. Two things in it look like faults but aren't: the `PrimaryKeyConstraint(..., name="pk_...")` lines are kept although SQLite doesn't store the name (it needs the key on the column itself for `AUTOINCREMENT`), and SQLite's own `sqlite_sequence` table appears with the first `AUTOINCREMENT` table and can't be dropped, so it stays after a full downgrade.

### 3.4 Tests

`tests/test_db_systems.py` (new) migrates a temporary database with the real runner, never `create_all`, and reads everything back through a new session. It checks that all four table definitions contain `AUTOINCREMENT` and that a deleted top id isn't handed out again; the exact columns and nullability; the exact constraint and index names; that a second `active_system` row is refused while an empty pointer is accepted; that both JSON columns refuse `None`; a full round trip (defaults, JSON key order, UTC times); that foreign keys are enforced; that `env.py` loads the model registry (in a subprocess, and by reading its imports); and downgrade-then-upgrade.

`tests/test_api_session.py` (new) adds throwaway routes to a test app that add a `system` row and then return normally, raise an HTTP error, or crash. After each, a fresh session finds no row and no connection is left checked out; a route that commits does leave its row, so the test can't pass by accident.

Changed on purpose: `test_registry_registers_no_tables` became `test_registry_registers_the_systems_tables` (it pins exactly the four names, so an accidentally registered table also fails it), and `test_second_call_changes_nothing` now expects the four tables plus `sqlite_sequence`. `tests/test_migrations_layout.py` and `tests/test_db_imports.py` pass without edits.

### 3.5 Docs on the branch

README "Backend conventions" gains a "Systems tables" bullet (no deletes, `AUTOINCREMENT` and how a later table rebuild must keep it, `sqlite_sequence`, the JSON rules, the `sa_column` gotcha). `docs/architecture.md`'s "Model registry" names the four tables. `docs/TODO.md`: the id-reuse and composite-name entries are narrowed and kept open for other epics; "read the first generated revision", "test that `env.py` loads the models" and "test the request session never commits" are closed.

## 4. Technical notes and risks

### 4.1 The migration runs on the real database at the next start

Every start of MILES upgrades the database first. After this merges, the next `miles` or `miles serve` from `main` adds the four tables to `private/miles.db`. That is additive and was checked on temporary databases (§6), including one already at the baseline. Two open owner TODOs still apply and are not settled here: "do the first real start of MILES by hand" and "decide on a backup before MILES holds real data". This revision holds no data, so neither blocks it, but the backup decision is due before the task that first writes these tables.

### 4.2 Reverting after the upgrade has run

If this PR were reverted after the real database was upgraded, the reverted code wouldn't know revision `7029ccf01790` and MILES would stop at startup with `DatabaseSetupError: ... Can't locate revision identified by '7029ccf01790'`. Nothing is lost; run `npm run alembic -- downgrade 0ce10d6767db` against the real database (with the branch's code still checked out) before reverting. The user-facing effect if this is forgotten: MILES doesn't open until it's done.

### 4.3 Later rebuilds must keep `AUTOINCREMENT`

SQLite changes most column definitions by rebuilding the table. A later migration that rebuilds one of these tables with `batch_alter_table` must pass `sqlite_autoincrement=True` again, or ids could start being reused silently. The README says so and `test_every_table_uses_autoincrement` fails if it's lost.

### 4.4 Other open PRs

Any other branch that adds a revision on `0ce10d6767db` will now create a second head and must be re-pointed at `7029ccf01790`; `test_single_head_and_base` catches it. Text conflicts with open PRs in `README.md`, `docs/architecture.md` and `docs/TODO.md` are settled by whichever merges second.

## 5. Check before merging

- That you're content for the next start of MILES from `main` to add the four empty tables to your real database without a backup step (§4.1). Nothing is written to them yet.
- The stale testing-doc rows in §7.2: several existing rows pin `0ce10d6767db` as the head or say the table list is empty, and fail after this merges until Finish updates them.

## 6. Manual testing for this branch

Extends "Manual Storage Core Testing" (§4) and "Manual Migration Testing" (§10) of `docs/TESTING_AND_EVALUATION.md`. Add these rows as a new section, "Manual Systems Storage Testing (dev/test-only)", alongside them, and update the existing rows listed in §7.2.

Run everything in Git Bash on Windows from the worktree root, after `npm run setup`. No row needs the app running except row 8. All databases are made up and live in `$TEMP/miles-pr148`. Run this block once; it must end with `ready`. Rows 1 to 3 run in order on the same database; the others stand alone.

```bash
W="$(cygpath -m "$TEMP")/miles-pr148"
rm -rf "$W" && mkdir -p "$W"

cat > "$W/env.sh" <<EOF
cd "$(cygpath -m "$PWD")"
W="$W"
unset VIRTUAL_ENV
export MILES_DB_PATH="\$W/db/miles.db" MILES_PRIVATE_DIR="\$W/private"
tables() { uv run python "\$W/tables.py"; }
migrate() { uv run python "\$W/migrate.py"; }
EOF

cat > "$W/tables.py" <<'EOF'
# Every table in the database, and whether its definition says AUTOINCREMENT.
import os, sqlite3
db = sqlite3.connect(os.environ["MILES_DB_PATH"])
for name, sql in db.execute("SELECT name, sql FROM sqlite_master WHERE type='table' ORDER BY name"):
    print(name, "AUTOINCREMENT" in sql)
EOF

cat > "$W/migrate.py" <<'EOF'
# Does what the app does at startup.
from miles.config import load_settings
from miles.db.migrate import migrate_to_head
migrate_to_head(load_settings())
print("migrated")
EOF

. "$W/env.sh" && echo ready
```

`npm` also prints the command it runs, as lines starting with `>`; ignore those. When finished: `rm -rf "$TEMP/miles-pr148"`.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Upgrading creates the four tables, each with `AUTOINCREMENT`, at the new head | `. "$TEMP/miles-pr148/env.sh"; npm run alembic -- upgrade head; npm run alembic -- current; tables` | `current` prints `7029ccf01790 (head)`. Then exactly six lines: `active_system True`, `alembic_version False`, `ledger_entry True`, `sqlite_sequence False`, `system True`, `system_primitive True` | cli | ✅ auto: current `7029ccf01790 (head)`, then the six expected lines |
| 2 | The models and the revision agree | After row 1: `. "$TEMP/miles-pr148/env.sh"; npm run alembic -- check; echo "exit $?"` | `No new upgrade operations detected.`, then `exit 0` | cli | ✅ auto: `No new upgrade operations detected.`, `exit 0` |
| 3 | Downgrading removes the tables, and upgrading again restores them | After row 2: `. "$TEMP/miles-pr148/env.sh"; npm run alembic -- downgrade base; tables; npm run alembic -- upgrade head; npm run alembic -- current; tables` | After the downgrade, exactly `alembic_version False` and `sqlite_sequence False`. After the upgrade, `7029ccf01790 (head)` and the same six lines as row 1 | cli | ✅ auto: after downgrade only `alembic_version False`, `sqlite_sequence False`; after upgrade `7029ccf01790 (head)` and the six lines |
| 4 | A database already at the baseline (like the owner's) is upgraded by a normal start | `. "$TEMP/miles-pr148/env.sh"; export MILES_DB_PATH="$W/old/miles.db"; npm run alembic -- upgrade 0ce10d6767db; tables; migrate; npm run alembic -- current; tables` | First only `alembic_version False`. Then `migrated`, `7029ccf01790 (head)` and the same six lines as row 1 | cli | ✅ auto: first only `alembic_version False`; then `migrated`, `7029ccf01790 (head)` and the six lines |
| 5 | The active-system table holds one row at most | `. "$TEMP/miles-pr148/env.sh"; export MILES_DB_PATH="$W/one/miles.db"; migrate; uv run python -c $'from sqlmodel import Session\nfrom miles.config import load_settings\nfrom miles.db import create_db_engine\nfrom miles.db.systems import ActiveSystem\ne = create_db_engine(load_settings())\nwith Session(e) as s:\n    s.add(ActiveSystem())\n    s.commit()\n    print("first row", s.get(ActiveSystem, 1) is not None)\nwith Session(e) as s:\n    s.add(ActiveSystem())\n    try:\n        s.commit()\n        print("saved")\n    except Exception as x:\n        print(type(x).__name__, x.orig)\ne.dispose()'` | `migrated`, `first row True`, then `IntegrityError CHECK constraint failed: ck_active_system_single_row`. Doesn't print `saved` | cli | ✅ auto: `migrated`, `first row True`, `IntegrityError CHECK constraint failed: ck_active_system_single_row`; no `saved` |
| 6 | A primitive's definition can't be left empty, and a primitive can't point at a missing system | `. "$TEMP/miles-pr148/env.sh"; export MILES_DB_PATH="$W/json/miles.db"; migrate; uv run python -c $'from sqlmodel import Session\nfrom miles.config import load_settings\nfrom miles.db import create_db_engine\nfrom miles.db.systems import System, SystemPrimitive\ne = create_db_engine(load_settings())\nwith Session(e) as s:\n    sy = System(uid="s1", name="Synthetic")\n    s.add(sy)\n    s.commit()\n    sid = sy.id\nfor system_id, definition in ((sid, None), (999, {})):\n    with Session(e) as s:\n        s.add(SystemPrimitive(uid="p1", system_id=system_id, kind="k", schema_version=1, name="n", definition=definition))\n        try:\n            s.commit()\n            print("saved")\n        except Exception as x:\n            print(type(x).__name__, x.orig)\ne.dispose()'` | `migrated`, then `IntegrityError NOT NULL constraint failed: system_primitive.definition`, then `IntegrityError FOREIGN KEY constraint failed`. Doesn't print `saved` | cli | ✅ auto: `migrated`, NOT NULL failure on `system_primitive.definition`, then `FOREIGN KEY constraint failed`; no `saved` |
| 7 | The model registry lists the four tables and loads no app or window code | `. "$TEMP/miles-pr148/env.sh"; uv run python -c $'import sys\nimport miles.db.models\nfrom miles.db import metadata\nprint(sorted(metadata.tables), [m for m in sys.modules if m.startswith(("miles.api", "miles.desktop", "miles.cli", "webview"))])'` | Prints `['active_system', 'ledger_entry', 'system', 'system_primitive'] []` | cli | ✅ auto: printed `['active_system', 'ledger_entry', 'system', 'system_primitive'] []` |
| 8 | The health check reports the new revision | In one Git Bash window: `. "$TEMP/miles-pr148/env.sh"; export MILES_DB_PATH="$W/serve/miles.db" MILES_PORT=8765; uv run miles serve`. When it says the app is running, in a second window: `curl -s http://127.0.0.1:8765/api/health; echo`. Then press Ctrl+C in the first window | The body is exactly `{"status":"ok","name":"MILES","version":"0.1.0","db_revision":"7029ccf01790"}` | cli | ✅ auto: body exactly `{"status":"ok","name":"MILES","version":"0.1.0","db_revision":"7029ccf01790"}`; server stopped, port free |

### Verification run
- Commit: ace7271 · Date: 2026-12-17 · Result: PASS
- ✅ 8 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 7. Proposed doc changes (drafted here, applied in Finish & Cleanup)

### 7.1 `docs/TESTING_AND_EVALUATION.md`: new section

Add §6's setup block and rows 1 to 8 as a new section, "Manual Systems Storage Testing (dev/test-only)", with a line that it covers ML-02's four storage tables and their revision (PR #148, issue #111), and add it to Contents. Drop the `#` and `Verified` columns, as the existing sections do.

### 7.2 `docs/TESTING_AND_EVALUATION.md`: existing rows that become stale (replace, don't add)

- §4 "Manual Storage Core Testing", row "The table list is empty and loads no app or window code": expected output becomes `['active_system', 'ledger_entry', 'system', 'system_primitive'] []` (the code needs `sorted(...)` around `metadata.tables`), and rename it "The table list holds ML-02's four tables and loads no app or window code". Or remove it, since §6 row 7 replaces it.
- §10 "Manual Migration Testing": the note "The expected ids, tables and file lists are those of the baseline" applies now. Update:
  - "First run creates the missing folders and the database, with no tables except Alembic's own": the SQL now has `CREATE TABLE` lines for `alembic_version`, `system`, `active_system`, `system_primitive`, `ledger_entry` and `sqlite_sequence`, and the revision value `7029ccf01790`.
  - "The developer commands work from the repo root" and "The command line finds the migrations from another folder": `current` prints `7029ccf01790 (head)`.
  - "A new revision is created with one command and is already lint-clean": `ls` also lists `7029ccf01790_systems_tables.py`, and ruff reports `5 files already formatted`.
  - The made-up revisions in that section's setup are added after the current head, so they still work unchanged.
- §12, §14 and §15 rows that pin `"db_revision":"0ce10d6767db"` or Home's `Database revision` `0ce10d6767db` (lines with the health body and Home's details): the value becomes `7029ccf01790`.

### 7.3 Nothing else

The README, `docs/architecture.md` and `docs/TODO.md` changes are already on the branch (§3.5) and need nothing more. The `docs/TODO.md` line "Keep `docs/architecture.md` current" still says the page names "no table registered yet"; Finish could drop those words, since this PR updates the page.

## 8. Ready to merge? / Suggested further changes?

Ready to merge, once you're content with §5's first point. The build matches the plan, the three departures are sound and explained, the tests pin the schema closely, and CI is green. No code change is suggested. Finish & Cleanup should apply §7, including the stale testing rows, in the same PR.
