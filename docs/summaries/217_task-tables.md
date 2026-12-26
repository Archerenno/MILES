# PR #217: task and checklist tables (#179)

Task T1 of epic #6 (ML-05, tasks core). Plan: [`plan/issue-179-task-tables.md`](../../plan/issue-179-task-tables.md). Team: solo. Approved head: `f50f20a`, in round 2 of this run. Round 1 was declined because one cascading link had no index, which made deleting a large checklist series take seconds, and because `main` had to be merged in again. An earlier version was also reviewed on 2026-12-18.

## 1. Criticality
Criticality: med

- Technical risk: med. The upgrade runs on the owner's real database at the next start, but it only adds eleven empty tables and touches no existing table or row. Reverting the PR puts things right, with one manual step: an upgraded database must first be stepped back (§4.2), or MILES refuses to start. No existing data is lost either way. Also med: two acceptance criteria have no automated test (rows 1 and 2), and more than one review round was needed.
- Design decisions: low. No screen, address or service uses the tables, so the owner experiences no change (§3).
- Considered higher: high, for "storing real data for the first time in a format that is costly to change later". It doesn't apply, because nothing writes to these tables yet, so the format holds no real data. It may apply to the task that first saves tasks (T4, #182).
- Criteria resting only on testing-table rows: 1, 2

## 2. What was built

### 2.1 The problem

MILES has nowhere to keep tasks. Every later backend part of the tasks epic needs the same storage, so this PR adds the storage and nothing else.

### 2.2 Tasks

One main table holds every kind of task: inbox tasks, tasks in a named list, subtasks, recurring tasks and tasks generated from a checklist. Each row says which of these it is. They share a table because they are all completed, blocked and tagged in the same way.

Four smaller tables sit beside it: named lists, tags, which tags are on which task, and a history of how each past occurrence of a recurring task ended (done or missed). The code is in `src/miles/db/tasks.py`.

### 2.3 Checklists

A checklist template is a reusable set of steps, for example what to do around every lecture. It has titled sections, and each section has items that can be marked optional. A series repeats a template between two dates. Each date in the series is an occurrence, which can be cancelled. A last table links each generated task to the occurrence it was made for. The code is in `src/miles/db/checklists.py`.

### 2.4 Rules the database enforces

A bug in later code could save a task that contradicts itself, such as one marked done with no completion time. The database refuses such rows:

- Fixed choices accept only their listed values.
- Fields that belong together are set together. A due date always has a type (hard or soft), "unavailable" always names the tag it waits for, and a repeat rule exists only on a recurring task.
- A recurring task always has a due date. A task can't be its own parent.
- A list that still has tasks, a tag that blocks a task, and a template in use by a series can't be deleted.
- Deleting a task also deletes its subtasks, tag links and history.
- The id of a deleted row is never given to a new one. The two link tables are the exception, because nothing refers to their ids.

### 2.5 Compared with the plan

The tables match the plan's definitions. The differences are small:

- **There are 12 foreign keys, not 11.** The plan's totals line miscounted its own table definitions. The definitions were followed: 3 refuse the deletion and 9 pass it on.
- **The upgrade follows a different one.** The plan started from the Claude call log's revision, `ebd7a3d25ed5`. Others have merged since, so this one now follows the focus timer's, `5a33d614a692`. Only that link changed, as the plan prescribes.
- **Two `docs/TODO.md` edits differ.** The entry on composite constraint names stays open, because its question is still open for other tables. The planned backup note was dropped, because MILES now copies the database before an upgrade.

## 3. Design decisions

None in this PR. How tasks are structured comes from the epic's scope, and the owner first experiences it when a later task makes it work.

## 4. Technical notes

### 4.1 What the planner assumed

These `ASSUMED:` choices affect what can be stored. Changing one later needs another upgrade, which is easy while the tables are empty.

| Choice | Effect |
|---|---|
| No database checks on lengths, number ranges or date order | An empty title, a gear level of 500, or a series that ends before it starts is accepted unless later code refuses it |
| "Set exactly when" rules on optional fields compare with `IS`, not `=` | With `=`, SQLite would silently accept a blocking tag on a task that isn't blocked |
| Repeat interval and start date are set exactly when the repeat unit is | No half-filled repeat rules |
| A position is required on lists, sections, items and checklist links, and optional only on tasks | Recurring and checklist tasks have no manual order of their own |
| Every checklist series has a repeat unit and interval | A one-off series can't be stored without a repeat rule |
| A fourth index, `ix_checklist_occurrence_task_occurrence_id`, beyond the issue's three | Deleting a large checklist series stays fast. Added now because a merged revision is never edited |
| Default values are set in Python, not in the database | Code that writes SQL directly must supply every required value |

### 4.2 Risks

- **Two upgrades with the same parent.** If another upgrade that follows `5a33d614a692` reaches `main` first, merging this one unchanged stops MILES from starting. Draft PR #342 (feedback notes) has one. Whichever merges second must be re-pointed, as "Writing a migration" in `docs/conventions/backend.md` describes.
- **Reverting after an upgrade.** Older code refuses to start on an upgraded database. With this PR's code still checked out, run `npm run alembic -- downgrade 5a33d614a692` on that database, then revert. This deletes the eleven tables, so it is harmless only while they are empty. The other way back is the copy MILES makes before an upgrade ("Going back to a copy" in `docs/architecture.md`), which loses anything saved since.

### 4.3 What later tasks must do

The database doesn't enforce everything. The full list for T4 onwards is in `docs/TODO.md`, "Tasks (ML-05)". The one most likely to surprise the owner: deleting a checklist series removes only the links, so its generated tasks stay behind, belonging to no checklist, unless the service deletes them.

### 4.4 Other links without an index

The plan says the new index covers the one cascading link that lacked one. Three more have none: a section's template, an item's section, and the tag side of a task's tags. Deleting a template reads the whole item table once per section, and deleting a tag reads the task-tag table once. Those deletions repeat the read far less often than a long series does, so I don't suggest a change.

## 5. Check before merging

1. **The upgrade must still follow the newest one on `main`.** It did when this was written. If `main` has gained a revision since, re-point this one. `npm run alembic -- heads` must print one line, and CI must be green on the final commit.
2. **The testing table hasn't been run on this version.** Its commands are written for Git Bash on Windows, and this was a cloud run. Rows 1 and 2 matter most, because nothing else checks those two criteria.

## 6. Docs updated

Changed after the approval:

- `docs/manual-tests/focus-timer-tables.md`: the undo row names its target revision, because one step down now removes this PR's tables instead of the timer's.
- `docs/architecture.md`: grammar of the table list in "Model registry".
- `docs/conventions/backend.md`, "Task tables": why the checklist link has its own index.
- `docs/TODO.md`: the two follow-ups moved into the existing "Tasks (ML-05)" section, with three more rules the database doesn't enforce.
- `docs/TESTING_AND_EVALUATION.md` §63: a row for the new index.

Already updated on the approved commit and checked: the "Task tables" conventions, the "Model registry" list, the id reuse and constraint name entries in `docs/TODO.md`, and §63 with the revision ids in the other sections.

## 7. Manual testing for this branch

First run the setup block in `docs/TESTING_AND_EVALUATION.md` §63, in Git Bash on Windows from the worktree root. All data is made up and lives in a temporary folder. `npm run alembic -- check` also prints two expected warnings about `uq_work_run_open`.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | A database like the owner's gains the eleven tables, all empty, and keeps its existing row | `. "$TEMP/miles-pr217/env.sh"; export MILES_DB_PATH="$W/old/miles.db"; npm run alembic -- upgrade 5a33d614a692; try "INSERT INTO ai_call (created_at, updated_at, request_type, origin, essential, model, outcome, cost_usd_micros, cost_nzd_micros, cost_is_estimate, nzd_per_usd) VALUES (NOW, 'chat', 'owner', 1, 'synthetic-model', 'started', 0, 0, 1, '1.80')"; migrate; npm run alembic -- current; tables` | `ok`, `migrated`, `eefb818b2246 (head)`, then exactly 29 lines: `active_system 0 True`, `activity_entry 0 True`, `ai_call 1 True`, `alembic_version 1 False`, `calendar 0 True`, `calendar_event 0 True`, `calendar_source 0 True`, `checklist_item 0 True`, `checklist_occurrence 0 True`, `checklist_occurrence_task 0 False`, `checklist_section 0 True`, `checklist_series 0 True`, `checklist_template 0 True`, `conversation 0 True`, `day_off 0 True`, `ledger_entry 0 True`, `message 0 True`, `presession_item 0 True`, `question 0 True`, `sqlite_sequence 1 False`, `system 0 True`, `system_primitive 0 True`, `tag 0 True`, `task 0 True`, `task_list 0 True`, `task_occurrence 0 True`, `task_tag 0 False`, `work_pause 0 True`, `work_run 0 True` | cli | pending |
| 2 | None of the eleven tables has an enum-typed column | `. "$TEMP/miles-pr217/env.sh"; uv run python -c $'import sqlalchemy as sa\nimport miles.db.models\nfrom miles.db import metadata\nnew = [t for n, t in metadata.tables.items() if n.startswith(("task", "tag", "checklist_"))]\nprint(len(new), [str(c) for t in new for c in t.columns if isinstance(c.type, sa.Enum)])'` | `11 []` | cli | pending |
| 3 | There is one latest revision, and the models match it | `. "$TEMP/miles-pr217/env.sh"; export MILES_DB_PATH="$W/drift/miles.db"; migrate; npm run alembic -- heads; npm run alembic -- check; echo "exit $?"` | `migrated`, then only one revision line, `eefb818b2246 (head)`, then `No new upgrade operations detected.` and `exit 0` | cli | pending |
| 4 | Stepping back removes only the new tables, and upgrading restores them | `. "$TEMP/miles-pr217/env.sh"; export MILES_DB_PATH="$W/down/miles.db"; migrate; npm run alembic -- downgrade 5a33d614a692; tables; migrate; tables` | `migrated`, then exactly eighteen lines, for `active_system`, `activity_entry`, `ai_call`, `alembic_version`, `calendar`, `calendar_event`, `calendar_source`, `conversation`, `day_off`, `ledger_entry`, `message`, `presession_item`, `question`, `sqlite_sequence`, `system`, `system_primitive`, `work_pause` and `work_run`. Then `migrated` and 29 lines, with the same tables as the first row | cli | pending |
| 5 | Tasks that contradict themselves are refused, by the name of the rule | `. "$TEMP/miles-pr217/env.sh"; export MILES_DB_PATH="$W/rules/miles.db"; migrate; try "$T) VALUES (NOW, 'a', '', 'open', 'inbox', 0)" "$T) VALUES (NOW, 'b', '', 'open', 'someday', NULL)" "$T) VALUES (NOW, 'c', '', 'done', 'inbox', 0)" "$T, due_date) VALUES (NOW, 'd', '', 'open', 'inbox', 0, '2026-01-05')" "$T, recur_unit, recur_interval, recur_anchor, overdue_policy) VALUES (NOW, 'e', '', 'open', 'recurring', NULL, 'day', 1, '2026-01-05', 'must_do')" "SELECT count(*) FROM task"` | `migrated`, `ok`, then four lines starting `refused: CHECK constraint failed:` and ending, in order, `ck_task_place_valid`, `ck_task_completed_at_matches_status`, `ck_task_deadline_type_matches_due_date`, `ck_task_recurring_has_due_date`. Then `[(1,)]` | cli | pending |
| 6 | A blocking tag needs a blocked task, and can't be deleted while in use | `. "$TEMP/miles-pr217/env.sh"; export MILES_DB_PATH="$W/tag/miles.db"; migrate; try "INSERT INTO tag (created_at, updated_at, name) VALUES (NOW, 'synthetic')" "$T, blocked_tag_id) VALUES (NOW, 'a', '', 'open', 'inbox', 0, 1)" "$T, blocked_reason, blocked_tag_id) VALUES (NOW, 'b', '', 'open', 'inbox', 0, 'unavailable', 1)" "DELETE FROM tag WHERE id = 1"` | `migrated`, `ok`, `refused: CHECK constraint failed: ck_task_blocked_tag_matches_reason`, `ok`, `refused: FOREIGN KEY constraint failed` | cli | pending |
| 7 | A list with a task can't be deleted, deleting a task deletes its subtask, and ids aren't reused | `. "$TEMP/miles-pr217/env.sh"; export MILES_DB_PATH="$W/list/miles.db"; migrate; try "INSERT INTO task_list (created_at, updated_at, name, position) VALUES (NOW, 'Synthetic list', 0)" "$T, list_id) VALUES (NOW, 'a', '', 'open', 'list', 0, 1)" "DELETE FROM task_list WHERE id = 1" "$T, parent_id) VALUES (NOW, 'b', '', 'open', 'subtask', 0, 1)" "DELETE FROM task WHERE id = 1" "SELECT count(*) FROM task" "$T) VALUES (NOW, 'c', '', 'open', 'inbox', 0)" "SELECT id FROM task"` | `migrated`, `ok`, `ok`, `refused: FOREIGN KEY constraint failed`, `ok`, `ok`, `[(0,)]`, `ok`, `[(3,)]` | cli | pending |
| 8 | A template in use can't be deleted. Deleting a series removes its occurrences and links but leaves the generated task | `. "$TEMP/miles-pr217/env.sh"; export MILES_DB_PATH="$W/check/miles.db"; migrate; try "INSERT INTO checklist_template (created_at, updated_at, name) VALUES (NOW, 'Synthetic lecture')" "$S VALUES (NOW, 1, 'Synthetic course', '2026-01-05', '2026-03-30', 'day', 7)" "INSERT INTO checklist_occurrence (created_at, updated_at, series_id, occurrence_date, cancelled) VALUES (NOW, 1, '2026-01-05', 0)" "$T) VALUES (NOW, 'a', '', 'open', 'checklist', NULL)" "INSERT INTO checklist_occurrence_task (created_at, updated_at, occurrence_id, task_id, section_title, optional, position) VALUES (NOW, 1, 1, 'Before', 0, 0)" "DELETE FROM checklist_template WHERE id = 1" "DELETE FROM checklist_series WHERE id = 1" "SELECT (SELECT count(*) FROM checklist_occurrence), (SELECT count(*) FROM checklist_occurrence_task), (SELECT count(*) FROM task)"` | `migrated`, `ok` five times, `refused: FOREIGN KEY constraint failed`, `ok`, `[(0, 0, 1)]` | cli | pending |
| 9 | Deleting a checklist occurrence finds its links through an index, not by reading the whole table | `. "$TEMP/miles-pr217/env.sh"; export MILES_DB_PATH="$W/index/miles.db"; migrate; try "EXPLAIN QUERY PLAN SELECT id FROM checklist_occurrence_task WHERE occurrence_id = 1"` | `migrated`, then one line containing `SEARCH checklist_occurrence_task USING COVERING INDEX ix_checklist_occurrence_task_occurrence_id (occurrence_id=?)`. It doesn't contain `SCAN` | cli | pending |
| 10 | Known limit: the database accepts an empty name and a series that ends before it starts | `. "$TEMP/miles-pr217/env.sh"; export MILES_DB_PATH="$W/loose/miles.db"; migrate; try "INSERT INTO checklist_template (created_at, updated_at, name) VALUES (NOW, '')" "$S VALUES (NOW, 1, 'x', '2026-03-30', '2026-01-05', 'day', 7)"` | `migrated`, `ok`, `ok` | cli | pending |
| 11 | MILES starts on a new database and reports the new revision | Port 8791 must be free. `. "$TEMP/miles-pr217/env.sh"; export MILES_DB_PATH="$W/serve/miles.db" MILES_PORT=8791; uv run miles serve > "$W/serve.log" 2>&1 & P=$!; for i in $(seq 60); do curl -sf http://127.0.0.1:8791/api/health && break; sleep 0.5; done; echo; kill $P` | `{"status":"ok","name":"MILES","version":"0.1.0","db_revision":"eefb818b2246"}` | cli | pending |

### Verification run
- Skipped (--skip-verify)

## 8. Recommendation

**Ready to merge** once the two checks in §5 are done. No further code changes suggested.

## Cloud handoff
Issue: #179
PR: #217
Branch: feat/issue-179-task-tables
Base: main
Plan: plan/issue-179-task-tables.md
Reviewed: 6e9e84e5f37515654d6e197610acfeb898741cab
Needs Verify: none
