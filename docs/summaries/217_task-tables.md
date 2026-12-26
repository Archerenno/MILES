# PR #217: task and checklist tables (#179)

Task T1 of epic #6 (ML-05, tasks core). Plan: [`plan/issue-179-task-tables.md`](../../plan/issue-179-task-tables.md). Review: approved in round 1. Team: solo.

## 1. Criticality
Criticality: med

- Technical risk: med. The upgrade runs on the owner's real database at the next start, but it only adds eleven empty tables and changes no existing table or row. The new tables hold no real data, so a wrong rule in them can still be corrected by a later PR. Reverting puts things right, with one manual step: an upgraded database must first be stepped back (§4.2), or MILES refuses to start. No data is lost either way. Also med: "the upgrade inserts no rows" and "no column uses an enum type" have no automated test (rows 1 and 2).
- Design decisions: low. Nothing reads or writes the tables, so the owner sees no change (§3).
- Considered higher: high, on "storing real data for the first time in a format that is costly to change later". It doesn't apply yet, because the format holds no real data. It may apply to the task that first writes tasks (T4).
- Criteria resting only on testing-table rows: 1, 2

## 2. What was built

### 2.1 The problem

MILES has nowhere to keep tasks. Every later backend part of the tasks epic needs the same storage, so this PR adds the storage and nothing else. There is no screen, no address to call and no logic yet.

### 2.2 Tasks

The main table holds every kind of task: inbox tasks, tasks in a named list, subtasks, recurring tasks and tasks generated from a checklist. Each row says which of these it is. They share a table because they are completed, blocked and tagged in the same way.

Four smaller tables sit beside it: named lists, tags, which tags are on which task, and a history of how each past occurrence of a recurring task ended (done or missed). The code is in `src/miles/db/tasks.py`.

### 2.3 Checklists

A checklist template, such as "what to do for every lecture", has sections, and sections have items. A series applies a template on repeating dates. Each date is an occurrence, and each occurrence is linked to the tasks generated for it. That is six tables, in `src/miles/db/checklists.py`.

### 2.4 Rules the database enforces

A bug in later code could save a task that contradicts itself, such as one marked done with no completion time. The database now refuses such rows:

- Fixed choices accept only their listed values.
- Fields that belong together are set together. A due date always has a type (hard or soft), "unavailable" always names the tag it waits for, and a repeat rule exists only on a recurring task.
- A recurring task always has a due date. A task can't be its own parent.
- A list that still has tasks, a tag that blocks a task, and a template in use by a series can't be deleted.
- Deleting a task also deletes its subtasks, tag links and history.
- The id of a deleted row is never given to a new one. The two link tables are the exception, because nothing refers to their ids.

### 2.5 Compared with the plan

Built as planned, with two small differences that the reviewer accepted:

- **One extra test file changed.** The undo test for the Claude call log assumed that table came from the newest upgrade, so any later upgrade broke it. A two-line fix in `tests/test_db_ai_call.py` undoes later upgrades first.
- **There are 12 foreign keys, not 11.** The plan's totals line miscounted its own table definitions. The definitions were followed: 3 refuse the deletion and 9 cascade it.

## 3. Design decisions

None in this PR. The way tasks are structured comes from the epic's scope, and the owner first experiences it when a later task makes it work. One rule is now fixed in storage: a recurring task can't also sit in a named list (scope §3.6).

## 4. Technical notes

### 4.1 What the planner assumed

These are the planner's choices (`ASSUMED:` in the plan) that affect what can be stored. Changing one later needs another upgrade, which is easy while the tables are empty.

| Choice | Effect |
|---|---|
| No database checks on lengths, number ranges or dates | An empty title, a gear level of 500, or a series that ends before it starts is accepted unless the later code refuses it |
| "Set exactly when" rules on optional fields compare with `IS`, not `=` | With `=`, SQLite would silently accept a blocking tag on a task that isn't blocked |
| Repeat interval and start date are set exactly when the repeat unit is | No half-filled repeat rules |
| Four indexes: three on `task`, one on `checklist_occurrence_task.occurrence_id` | The three serve the planned views. The fourth, one more than the issue names, keeps deleting a checklist series fast |
| Default values are set in Python, not in the database | Code that writes SQL directly must supply every required value |

### 4.2 Risks

- **Two upgrades on the same parent.** Draft PR #213 (calendar tables) also builds on `ebd7a3d25ed5`. If both merge unchanged, MILES won't start until it's fixed. Whichever merges second must be re-pointed.
- **Reverting after an upgrade.** A database that has this upgrade stops older code from starting. With this PR's code still checked out, run `npm run alembic -- downgrade ebd7a3d25ed5` on that database, then revert. If the revert came first, check this code out again to do it. This deletes the eleven tables, so it's only harmless while they are empty.
- **No backup is made before an upgrade.** That is harmless now, but not once there are real tasks. The decision is still open in `docs/TODO.md`.

### 4.3 What later tasks must do

The database doesn't enforce these, so the code from T4 onwards must:

- check lengths and ranges, and that a series' first date isn't after its last
- keep subtasks to one level
- make sure the tag a task waits for is one of that task's own tags
- delete the generated tasks when a checklist series or occurrence is deleted. The database removes only the links, so the tasks would stay behind, belonging to no checklist.

## 5. Check before merging

1. `main` has moved since the last CI run (PR #153 merged). Merge `main` in and wait for a green run.
2. If PR #213 merged first, change this upgrade's `down_revision` and its `Revises:` line to the new head. `npm run alembic -- heads` must print one line.
3. Settle the backup decision before T4 writes real tasks. It doesn't block this PR.

## 6. Proposed doc changes

`docs/conventions/backend.md`, `docs/architecture.md` and `docs/TODO.md` were already updated in this PR. For Finish & Cleanup:

1. **`docs/TESTING_AND_EVALUATION.md`, new section 21**, "Manual Task Storage Testing (dev/test-only)", plus its Contents line: the setup block and table from §7.
2. **The same file, existing rows.** Rows that expect `ebd7a3d25ed5` as the latest revision are now out of date. Search for that id and update the expected results in place, mainly in §10 and §19, and in the health check rows of the other sections:
   - The latest revision becomes `eefb818b2246`.
   - Lists of all tables gain the eleven new ones, and the count of `CREATE TABLE` lines rises from 6 to 17.
   - In §10, the "One step down" row now removes the eleven new tables, not `ai_call`, and ends at `ebd7a3d25ed5`.
   - In §10, the "A new revision is created" row also lists `eefb818b2246_task_and_checklist_tables.py`, and the format check counts one more file.
3. **`docs/TODO.md`, "Decide on a backup":** its deadline names only ML-02's tables and stored conversations. Add "or before ML-05's T4 (#6) first writes tasks".
4. **`docs/TODO.md`, new entry:** deleting a checklist series or occurrence leaves its generated tasks behind without a link, so the checklist service must delete them. (From PR #217.)

## 7. Manual testing for this branch

Run everything in Git Bash on Windows from the worktree root, after `npm run setup`. All data is made up and lives in `$TEMP/miles-pr217`, so no real database is touched. Run this block once; it must end with `ready`. Each row uses its own database and can run alone. To repeat a row, run the block again first.

```bash
W="$(cygpath -m "$TEMP")/miles-pr217"
rm -rf "$W" && mkdir -p "$W"

cat > "$W/env.sh" <<EOF
cd "$(cygpath -m "$PWD")"
W="$W"
unset VIRTUAL_ENV
export MILES_DB_PATH="\$W/db/miles.db" MILES_PRIVATE_DIR="\$W/private"
migrate() { uv run python "\$W/migrate.py"; }
tables() { uv run python "\$W/tables.py"; }
try() { uv run python "\$W/try.py" "\$@"; }
T="INSERT INTO task (created_at, updated_at, title, notes, status, place, position"
S="INSERT INTO checklist_series (created_at, updated_at, template_id, label, first_date, last_date, recur_unit, recur_interval)"
EOF

cat > "$W/migrate.py" <<'EOF'
# Does what the app does at startup.
from miles.config import load_settings
from miles.db.migrate import migrate_to_head
migrate_to_head(load_settings())
print("migrated")
EOF

cat > "$W/tables.py" <<'EOF'
# Each table: its name, its number of rows, and whether it uses AUTOINCREMENT.
import os, sqlite3
db = sqlite3.connect(os.environ["MILES_DB_PATH"])
for name, sql in db.execute("SELECT name, sql FROM sqlite_master WHERE type='table' ORDER BY name").fetchall():
    print(name, db.execute(f"SELECT count(*) FROM {name}").fetchone()[0], "AUTOINCREMENT" in sql)
EOF

cat > "$W/try.py" <<'EOF'
# Runs each argument as one SQL statement, with foreign keys on as in the app.
# NOW stands for the two timestamps every row needs.
import sys
from sqlalchemy import text
from miles.config import load_settings
from miles.db import create_db_engine
engine = create_db_engine(load_settings())
for sql in sys.argv[1:]:
    sql = sql.replace("NOW", "'2026-01-01 00:00:00', '2026-01-01 00:00:00'")
    try:
        with engine.begin() as c:
            result = c.execute(text(sql))
            print(result.fetchall() if result.returns_rows else "ok")
    except Exception as error:
        print("refused:", error.orig)
engine.dispose()
EOF

. "$W/env.sh" && echo ready
```

`npm` also prints the command it runs, as lines starting with `>`; ignore those. When finished: `rm -rf "$TEMP/miles-pr217"`. The expected revision ids assume PR #213 hasn't merged first.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | A database like the owner's gains the eleven tables, all empty, and keeps its existing row | `. "$TEMP/miles-pr217/env.sh"; export MILES_DB_PATH="$W/old/miles.db"; npm run alembic -- upgrade ebd7a3d25ed5; try "INSERT INTO ai_call (created_at, updated_at, request_type, origin, essential, model, outcome, cost_usd_micros, cost_nzd_micros, cost_is_estimate, nzd_per_usd) VALUES (NOW, 'chat', 'owner', 1, 'synthetic-model', 'started', 0, 0, 1, '1.80')"; migrate; npm run alembic -- current; tables` | `ok`, `migrated`, `eefb818b2246 (head)`, then exactly 18 lines: `active_system 0 True`, `ai_call 1 True`, `alembic_version 1 False`, `checklist_item 0 True`, `checklist_occurrence 0 True`, `checklist_occurrence_task 0 False`, `checklist_section 0 True`, `checklist_series 0 True`, `checklist_template 0 True`, `ledger_entry 0 True`, `sqlite_sequence 1 False`, `system 0 True`, `system_primitive 0 True`, `tag 0 True`, `task 0 True`, `task_list 0 True`, `task_occurrence 0 True`, `task_tag 0 False` | cli | ✅ auto: `eefb818b2246 (head)`, 18 tables as listed, `ai_call` kept its 1 row, new tables empty |
| 2 | None of the eleven tables has an enum-typed column | `. "$TEMP/miles-pr217/env.sh"; uv run python -c $'import sqlalchemy as sa\nimport miles.db.models\nfrom miles.db import metadata\nnew = [t for n, t in metadata.tables.items() if n.startswith(("task", "tag", "checklist_"))]\nprint(len(new), [str(c) for t in new for c in t.columns if isinstance(c.type, sa.Enum)])'` | `11 []` | cli | ✅ auto: printed `11 []` |
| 3 | There is one latest revision, and the models match it | `. "$TEMP/miles-pr217/env.sh"; export MILES_DB_PATH="$W/drift/miles.db"; migrate; npm run alembic -- heads; npm run alembic -- check; echo "exit $?"` | `migrated`, then only one revision line, `eefb818b2246 (head)`, then `No new upgrade operations detected.` and `exit 0` | cli | ✅ auto: one head `eefb818b2246`, no new upgrade operations, exit 0 |
| 4 | Stepping back removes only the new tables, and upgrading restores them | `. "$TEMP/miles-pr217/env.sh"; export MILES_DB_PATH="$W/down/miles.db"; migrate; npm run alembic -- downgrade ebd7a3d25ed5; tables; migrate; tables` | `migrated`, then exactly seven lines, for `active_system`, `ai_call`, `alembic_version`, `ledger_entry`, `sqlite_sequence`, `system` and `system_primitive`. Then `migrated` and 18 lines, with the same tables as row 1 | cli | ✅ auto: seven tables after the downgrade, the same 18 as row 1 after the upgrade |
| 5 | Tasks that contradict themselves are refused, by the name of the rule | `. "$TEMP/miles-pr217/env.sh"; export MILES_DB_PATH="$W/rules/miles.db"; migrate; try "$T) VALUES (NOW, 'a', '', 'open', 'inbox', 0)" "$T) VALUES (NOW, 'b', '', 'open', 'someday', NULL)" "$T) VALUES (NOW, 'c', '', 'done', 'inbox', 0)" "$T, due_date) VALUES (NOW, 'd', '', 'open', 'inbox', 0, '2026-01-05')" "$T, recur_unit, recur_interval, recur_anchor, overdue_policy) VALUES (NOW, 'e', '', 'open', 'recurring', NULL, 'day', 1, '2026-01-05', 'must_do')" "SELECT count(*) FROM task"` | `migrated`, `ok`, then four lines starting `refused: CHECK constraint failed:` and ending, in order, `ck_task_place_valid`, `ck_task_completed_at_matches_status`, `ck_task_deadline_type_matches_due_date`, `ck_task_recurring_has_due_date`. Then `[(1,)]` | cli | ✅ auto: four refusals naming the expected rules in order, then `[(1,)]` |
| 6 | A blocking tag needs a blocked task, and can't be deleted while in use | `. "$TEMP/miles-pr217/env.sh"; export MILES_DB_PATH="$W/tag/miles.db"; migrate; try "INSERT INTO tag (created_at, updated_at, name) VALUES (NOW, 'synthetic')" "$T, blocked_tag_id) VALUES (NOW, 'a', '', 'open', 'inbox', 0, 1)" "$T, blocked_reason, blocked_tag_id) VALUES (NOW, 'b', '', 'open', 'inbox', 0, 'unavailable', 1)" "DELETE FROM tag WHERE id = 1"` | `migrated`, `ok`, `refused: CHECK constraint failed: ck_task_blocked_tag_matches_reason`, `ok`, `refused: FOREIGN KEY constraint failed` | cli | ✅ auto: output matched line for line, both refusals as expected |
| 7 | A list with a task can't be deleted, deleting a task deletes its subtask, and ids aren't reused | `. "$TEMP/miles-pr217/env.sh"; export MILES_DB_PATH="$W/list/miles.db"; migrate; try "INSERT INTO task_list (created_at, updated_at, name, position) VALUES (NOW, 'Synthetic list', 0)" "$T, list_id) VALUES (NOW, 'a', '', 'open', 'list', 0, 1)" "DELETE FROM task_list WHERE id = 1" "$T, parent_id) VALUES (NOW, 'b', '', 'open', 'subtask', 0, 1)" "DELETE FROM task WHERE id = 1" "SELECT count(*) FROM task" "$T) VALUES (NOW, 'c', '', 'open', 'inbox', 0)" "SELECT id FROM task"` | `migrated`, `ok`, `ok`, `refused: FOREIGN KEY constraint failed`, `ok`, `ok`, `[(0,)]`, `ok`, `[(3,)]` | cli | ✅ auto: list deletion refused, subtask deleted with its parent, next id 3 |
| 8 | A template in use can't be deleted. Deleting a series removes its occurrences and links but leaves the generated task | `. "$TEMP/miles-pr217/env.sh"; export MILES_DB_PATH="$W/check/miles.db"; migrate; try "INSERT INTO checklist_template (created_at, updated_at, name) VALUES (NOW, 'Synthetic lecture')" "$S VALUES (NOW, 1, 'Synthetic course', '2026-01-05', '2026-03-30', 'day', 7)" "INSERT INTO checklist_occurrence (created_at, updated_at, series_id, occurrence_date, cancelled) VALUES (NOW, 1, '2026-01-05', 0)" "$T) VALUES (NOW, 'a', '', 'open', 'checklist', NULL)" "INSERT INTO checklist_occurrence_task (created_at, updated_at, occurrence_id, task_id, section_title, optional, position) VALUES (NOW, 1, 1, 'Before', 0, 0)" "DELETE FROM checklist_template WHERE id = 1" "DELETE FROM checklist_series WHERE id = 1" "SELECT (SELECT count(*) FROM checklist_occurrence), (SELECT count(*) FROM checklist_occurrence_task), (SELECT count(*) FROM task)"` | `migrated`, `ok` five times, `refused: FOREIGN KEY constraint failed`, `ok`, `[(0, 0, 1)]` | cli | ✅ auto: template deletion refused, then `[(0, 0, 1)]` |
| 9 | Known limit: the database accepts an empty name and a series that ends before it starts | `. "$TEMP/miles-pr217/env.sh"; export MILES_DB_PATH="$W/loose/miles.db"; migrate; try "INSERT INTO checklist_template (created_at, updated_at, name) VALUES (NOW, '')" "$S VALUES (NOW, 1, 'x', '2026-03-30', '2026-01-05', 'day', 7)"` | `migrated`, `ok`, `ok` | cli | ✅ auto: `migrated`, `ok`, `ok` |
| 10 | MILES starts on a new database and reports the new revision | Port 8791 must be free. `. "$TEMP/miles-pr217/env.sh"; export MILES_DB_PATH="$W/serve/miles.db" MILES_PORT=8791; uv run miles serve > "$W/serve.log" 2>&1 & P=$!; for i in $(seq 60); do curl -sf http://127.0.0.1:8791/api/health && break; sleep 0.5; done; echo; kill $P` | `{"status":"ok","name":"MILES","version":"0.1.0","db_revision":"eefb818b2246"}` | cli | ✅ auto: health returned the expected JSON with `eefb818b2246`; port 8791 free afterwards |

### Verification run
- Commit: d081684 · Date: 2026-12-18 · Result: PASS
- ✅ 10 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Recommendation

**Ready to merge** once the branch has `main` merged in, CI is green on that commit, and the table above passes. No further code changes suggested.
