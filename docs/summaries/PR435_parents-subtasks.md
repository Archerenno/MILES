# PR #435: Parents and subtasks in the task service

Issue #184, part of epic #6 (Tasks core). Plan: `plan/issue-184-parents-subtasks.md`. Approved in the first review round.

## 1. Criticality
Criticality: med
Rated: 105838734c84ea6868052c17d79170f7723762d1

- Technical risk: med. This is normal feature work in the task service, which every later task feature will build on. If it's subtly wrong, a parent could show the wrong status, subtasks could lose their order, or a delete could report the wrong number (§4). No route, screen or other feature calls it yet, so no real task data exists, and reverting the PR would put everything right. There is no new table, database revision or dependency, and every acceptance criterion has an automated test.
- Design decisions: low. The owner can't see or use any of this yet. The rules in §3 will shape how tasks feel once a screen uses them, but they come from the epic's approved scope or fill in a detail of it.
- Considered higher: high on both axes. Technical: deleting a parent deletes its subtasks for good, but there is no real data to lose yet. Design: grouping tasks under parents is a core idea of the task system, but it isn't usable until the routes and screens exist, and the task that makes it work end to end is the one to rate high.
- Criteria resting only on testing-table rows: none

## 2. What was built

### 2.1 Grouping tasks under a parent
Some work is one task and some is a heading with several pieces under it. The task service now supports both, one level deep. A subtask is created at the end of its parent's list (`create_subtask`) and has its own title, notes, date, length, tags and block. It can be reordered, moved to another parent, or moved out to the inbox or a list, and an ordinary task can be moved under another one (`move_task` with `place="subtask"`). When a parent moves, its subtasks go with it in the same order, because they are tied only to the parent.

### 2.2 A parent's status follows its subtasks
A parent has no work of its own, so ticking it off by hand would mean nothing. It is done exactly when all its subtasks are. The service works this out again after every subtask is added, completed, reopened, moved or deleted. Completing, reopening or blocking a parent directly is refused.

### 2.3 Telling work from headings
Later features count and rank only real pieces of work, called unit tasks. `is_unit` says whether a task is one, meaning it has no subtasks. The answer is worked out each time and never stored, so it can't go out of date. A parent's own date, length, tags and block stay stored but don't count while it has subtasks. They apply again if it loses its last one.

### 2.4 Refusals
A task can't be its own parent, a subtask can't have subtasks, a task with subtasks can't become a subtask, and only a task in the inbox or a list can be a parent. Each has its own error code, so a screen can say what went wrong, and a refused action changes nothing. The codes are in `docs/conventions/backend.md`, "Task service".

### 2.5 Compared with the plan
Built as planned. The count of unit tasks in a list (scope §1.4 item 4) has no query yet, as the plan assumed. It is checked through `is_unit`, and the count belongs to the views task (#186).

## 3. Design decisions
All concern tasks, a core part of MILES, but none can be seen until a screen uses them. Before this PR a task couldn't be given subtasks at all.

1. **A parent is a category, not a task to tick off.** Its status can only change through its subtasks. Chosen by the epic's scope.
2. **Adding an open subtask to a done parent reopens it.** This follows from the scope's status rule.
3. **A task that loses its last subtask keeps the status it had.** If all its subtasks were done, it stays done, and the owner can reopen it. Alternative: reopen it automatically. Chosen by the planner (`ASSUMED:`).
4. **A parent's completion time is the latest among its subtasks,** not the moment it became done. If the last open subtask is deleted, the parent counts as finished when the last real work was. A parent that is already done keeps its time. Chosen by the planner (`ASSUMED:`).
5. **A parent's stored block survives a change of status,** although completing an ordinary task clears its block (§4.2). Chosen by the planner (`ASSUMED:`), because the issue says the block stays untouched.
6. **A parent can still be edited and unblocked.** Only completing, reopening and blocking are refused. Chosen by the planner (`ASSUMED:`).
7. **Deleting a parent reports its subtasks only,** not counting the parent, so a confirmation can say "and its 3 subtasks". Chosen by the planner (`ASSUMED:`).

## 4. Technical notes

1. **New code must keep the status rule going.** The database doesn't enforce it. Code that changes subtasks without calling `_update_parent_status` would leave a parent open with nothing left to do, or done with work outstanding, which hides that work from the owner.
2. **A done task can still have its block.** This happens when a blocked parent becomes done and then loses its last subtask. A view that lists every task with a block would show finished work as blocked. It's in `docs/TODO.md` for the views task (#186).
3. **Using a subtask after deleting its parent in the same database session** gives a warning (on delete) or an unexpected error (on complete) instead of "not found". No current code does this and the data stays correct. It's in `docs/TODO.md`.
4. **Repeating tasks and checklist items have no refusal of their own.** As a parent they get `parent_not_in_list`, and as the moved task the existing `task_not_movable`. Their own rules belong to T7 (#185) and T9.
5. **`delete_task` now returns a number** where it returned nothing. No caller is affected.

## 5. Check before deciding to merge

- Nothing blocks the merge. Two planner choices are worth a glance, because you'll notice them once tasks have a screen: §3.3 (a task left with no subtasks stays done) and §3.4 (a parent's completion time). Both are easy to change later.
- In the cloud session, `npm run check` passed only with `caldav.icloud.com` added to `NO_PROXY`. Without it, two calendar tests that this PR doesn't touch fail with `ProxyError`. The reviewer found CI green without it.

## 6. Docs updated

- `docs/TODO.md`: removed a finished item, reworded another, moved two rules to "enforced", and added a note for the views task (#186).
- `docs/conventions/backend.md`: the new error codes, and what code that touches subtasks must do.
- `docs/architecture.md`: where subtasks are handled, and who sets a parent's status.
- `docs/manual-tests/task-parents.md`: new, with rows 1 to 13 below.
- `docs/manual-tests/task-ordering-service.md`: row 11 now expects a subtask to move, and row 14 covers subtasks.
- `docs/manual-tests/task-editing.md`: row 7 blocks its task before giving it a subtask, because a parent can't be blocked.

## 7. Manual testing for this branch

Rows 1 to 13 need the setup block in [`../manual-tests/task-parents.md`](../manual-tests/task-parents.md), run once in Git Bash from the worktree root. Row 14 needs only `npm run setup`. It is row 14 of [`../manual-tests/task-ordering-service.md`](../manual-tests/task-ordering-service.md).

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | A parent moved to another list keeps its three subtasks in order. It isn't a unit task, and its subtasks are | `run $'l, m = s.create_list(db, "L"), s.create_list(db, "M")\np = add("p", l)\nkids = [sub(x, p) for x in "abc"]\nadd("q", m)\ns.move_task(db, p.id, place="list", list_id=m.id)\nshow()\nprint(s.is_unit(db, p.id), [s.is_unit(db, k.id) for k in kids])'` | 5 lines: `inbox:`, `L:`, `M: q=0 p=1`, `under p: a=0 b=1 c=2`, `False [True, True, True]` | cli | ✅ auto: 5 lines as expected, ending `False [True, True, True]` |
| 2 | A parent becomes done when its last open subtask does, with the latest completion time of its subtasks, and opens again when one is reopened | `run $'p = add("p")\na, b = sub("a", p), sub("b", p)\ndone(b, 9)\nprint(p.status, p.completed_at)\ndone(a, 8)\nprint(p.status, p.completed_at)\ns.reopen_task(db, a.id)\nprint(p.status, p.completed_at)'` | 3 lines: `open None`, `done 2031-06-09 09:00:00+00:00`, `open None` | cli | ✅ auto: `open None`, `done 2031-06-09 09:00:00+00:00`, `open None` |
| 3 | A parent can't be completed, reopened or blocked directly | `run $'p = add("p")\na = sub("a", p)\nno(s.complete_task, p.id, clock=FixedClock(DAY))\nno(s.block_task, p.id, "waiting")\ndone(a)\nno(s.reopen_task, p.id)\nshow()'` | 5 lines: `409 parent_not_completable A parent is done when its subtasks are.`, `409 parent_not_blockable A parent can't be blocked. Block a subtask instead.`, `409 parent_not_completable A parent is done when its subtasks are.`, `inbox: p=0*`, `under p: a=0*` | cli | ✅ auto: three 409 refusals with the expected texts, then p and a done |
| 4 | A new subtask goes to the end and reopens a done parent | `run $'p = add("p")\ndone(sub("a", p))\nshow()\nsub("b", p)\nshow()'` | 4 lines: `inbox: p=0*`, `under p: a=0*`, `inbox: p=0`, `under p: a=0* b=1` | cli | ✅ auto: 4 lines as expected, parent reopened with `a=0* b=1` |
| 5 | A parent becomes done when its last open subtask is deleted or moved out | `run $'for leave in ("delete", "move"):\n    p = add(leave)\n    a, b = sub("a", p), sub("b", p)\n    done(b)\n    s.delete_task(db, a.id) if leave == "delete" else s.move_task(db, a.id, place="inbox")\nshow()'` | 3 lines: `inbox: delete=0* move=1* a=2`, `under delete: b=0*`, `under move: b=0*` | cli | ✅ auto: `inbox: delete=0* move=1* a=2`, both parents done |
| 6 | A subtask can be reordered within its parent and moved before a given subtask of another, and both parents' statuses follow | `run $'p, q = add("p"), add("q")\na, b, c = (sub(x, p) for x in "abc")\nd = sub("d", q)\nunder(c, p, a)\nshow()\nfor t in (a, b, d): done(t)\nunder(c, q, d)\nshow()'` | 6 lines: `inbox: p=0 q=1`, `under p: c=0 a=1 b=2`, `under q: d=0`, `inbox: p=0* q=1`, `under p: a=0* b=1*`, `under q: c=0 d=1*` | cli | ✅ auto: 6 lines as expected |
| 7 | A top-level task can be moved under another task, and out again to a list | `run $'l = s.create_list(db, "L")\np, a, z = add("p"), add("a"), add("z")\nunder(a, p)\nshow()\ns.move_task(db, a.id, place="list", list_id=l.id)\nshow()'` | 5 lines: `inbox: p=0 z=1`, `L:`, `under p: a=0`, `inbox: p=0 z=1`, `L: a=0` | cli | ✅ auto: 5 lines as expected, `L: a=0` after the move out |
| 8 | A task that loses its last subtask is a unit task again, still has its own date, type, length, tag and block, and can be completed | `run $'p = add("p", due_date=DAY, deadline_type="hard", rough_minutes=45, tags=["desk"])\ns.block_task(db, p.id, "unavailable", tag="desk")\nvalues = lambda: print(s.is_unit(db, p.id), p.status, p.due_date, p.deadline_type, p.rough_minutes, p.blocked_reason, db.get(Tag, p.blocked_tag_id).name)\na = sub("a", p)\nvalues()\ns.delete_task(db, a.id)\nvalues()\ndone(p)\nprint(p.status)'` | 3 lines: `False open 2031-06-09 hard 45 unavailable desk`, `True open 2031-06-09 hard 45 unavailable desk`, `done` | cli | ✅ auto: `False ... desk`, `True ... desk`, `done` |
| 9 | A task that loses its last subtask while done stays done, and can then be reopened directly | `run $'p = add("p")\na = sub("a", p)\ndone(a)\ns.move_task(db, a.id, place="inbox")\nshow()\ns.reopen_task(db, p.id)\nshow()'` | 2 lines: `inbox: p=0* a=1*`, `inbox: p=0 a=1*` | cli | ✅ auto: `inbox: p=0* a=1*`, then `inbox: p=0 a=1*` |
| 10 | No task can be its own parent or make a second level, and a repeating task can't have subtasks. A refusal changes nothing | `run $'p, q = add("p"), add("q")\na = sub("a", p)\nr = Task(title="r", place="recurring", due_date=DAY, deadline_type="soft", recur_unit="day", recur_interval=1, recur_anchor=DAY, overdue_policy="must_do")\ndb.add(r); db.flush()\nfor t, parent in ((q, q), (p, p), (q, a), (p, a), (q, r), (p, q)):\n    no(s.move_task, t.id, place="subtask", parent_id=parent.id)\nno(s.create_subtask, a.id, "x")\nno(s.create_subtask, r.id, "x")\nshow()'` | 10 lines: `409 task_own_parent A task can't be its own subtask.` twice, `409 parent_is_subtask A subtask can't have subtasks.` twice, `409 parent_not_in_list Only a task in the inbox or a list can have subtasks.`, `409 task_has_subtasks A task with subtasks can't become a subtask.`, `409 parent_is_subtask A subtask can't have subtasks.`, `409 parent_not_in_list Only a task in the inbox or a list can have subtasks.`, `inbox: p=0 q=1`, `under p: a=0` | cli | ✅ auto: 10 lines as expected, in order |
| 11 | Deleting a parent deletes its subtasks and their tags, and returns how many subtasks went. A task without any returns 0 | `run $'p, q = add("p"), add("q")\nsub("a", p, tags=["desk"]); sub("b", p)\nprint(s.delete_task(db, p.id), len(db.exec(select(Tag)).all()))\nshow()\nprint(s.delete_task(db, q.id))'` | 3 lines: `2 0`, `inbox: q=0`, `0` | cli | ✅ auto: `2 0`, `inbox: q=0`, `0` |
| 12 | An unknown parent is not found, a subtask move needs a parent and nothing else, and a bad title is refused without reopening a done parent | `run $'l = s.create_list(db, "L")\np, q = add("p"), add("q")\ndone(p)\nno(s.create_subtask, 999, "x")\nno(s.is_unit, 999)\nno(s.move_task, q.id, place="subtask", parent_id=999)\nno(s.move_task, q.id, place="subtask")\nno(s.move_task, q.id, place="subtask", parent_id=p.id, list_id=l.id)\nno(s.create_subtask, p.id, " ")\nshow()'` | 8 lines: `404 not_found That task no longer exists.` three times, `422 validation_failed Move a task to the inbox, to one list or under one task.` twice, `422 validation_failed A title needs 1 to 200 characters.`, `inbox: p=0* q=1`, `L:` | cli | ✅ auto: 8 lines as expected |
| 13 | Nothing is committed: a rollback undoes a new subtask and the parent's change of status | `run $'p = add("p")\ndone(p)\ndb.commit()\nsub("a", p)\nshow()\ndb.rollback()\nshow()'` | 3 lines: `inbox: p=0`, `under p: a=0`, `inbox: p=0*` | cli | ✅ auto: `inbox: p=0`, `under p: a=0`, `inbox: p=0*` |
| 14 | 1,200 random creates (subtasks too), moves (into and out of parents too), deletions, completions, reopens, tag changes, blocks and unblocks keep every container, including each parent's subtasks, in the right order from 0, never make a second level, and keep every task's status, tags and block right with no unused tag left, checked after each one | `uv run pytest -q tests/test_tasks_ordering_property.py` | The summary line says `3 passed` and nothing failed | cli | ✅ auto: `3 passed`, 1 deprecation warning from a dependency |

### Verification run
- Commit: e8a832e · Date: 2026-12-31 · Result: PASS
- ✅ 14 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Ready to merge? / Suggested further changes?

**Ready to merge** once Verify has run on the laptop. No further changes are suggested.

## Cloud handoff
Issue: #184
PR: #435
Branch: feat/issue-184-parents-subtasks
Base: main
Plan: plan/issue-184-parents-subtasks.md
Reviewed: 5a9ae18729f873ec89000b0cc4910d3ef73e7046
Needs Verify: none
