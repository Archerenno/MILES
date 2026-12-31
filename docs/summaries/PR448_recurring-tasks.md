# PR #448: Recurring tasks and catch-up for missed occurrences

Issue #185, task T7 of epic #6 (Tasks core). Plan: `plan/issue-185-recurring-tasks.md`. Approved in the first review round.

## 1. Criticality
Criticality: med
Rated: 535356963283fb1a9cb33fac42827330967d5c3b

- Technical risk: med. This is normal feature work across three modules of the task service, including the shared code that keeps tasks in order. If it's subtly wrong, a repeating task could land on the wrong date, a missed day could go unrecorded, or a list could lose its order (§4). No route, screen or other feature calls it yet, so there is no real task data to damage, and reverting the PR would put everything right. There is no new table, database revision or dependency. One behaviour has no automated test of its own (§4.5).
- Design decisions: low. The owner can't see or use any of this yet. The rules in §3 will shape how repeating tasks feel once a screen uses them, but the main ones come from the issue and the epic's approved scope, and the rest fill in details.
- Considered higher: high on both axes. Technical: catch-up changes stored dates without being asked, but nothing runs it yet and no real data exists. Design: repeating tasks are a core idea of the task system, but the task that makes them work end to end, with routes and screens, is the one to rate high.
- Criteria resting only on testing-table rows: 12 (only the part where changing the rule alone closes missed occurrences)

## 2. What was built

### 2.1 Making a task repeat
Work such as a weekly review comes back on a schedule, and typing it in again each time is upkeep. A task can now be given a rule: every so many days, months or years. It then leaves the inbox or its list, the gap it leaves is closed, and it lives in a separate place for repeating tasks, with no position. Removing the rule puts it at the end of the inbox. This is done through the same edit action as any other field (`update_task` in `miles.tasks.service`), so the date and the rule can be set together.

The schedule counts from the due date the task had when the rule was set, called its anchor. A task on the 31st therefore falls on 28 February and then goes back to 31 March. Changing the date or the rule restarts the schedule from the new due date. Saving a value that hasn't changed doesn't.

### 2.2 Ticking off one occurrence
A repeating task is never finished, so ticking it off records that one date as done, clears any block, and moves the task to its next date. The next date is the first one after both the old due date and today, so one late tick settles everything up to now. The request must say which date it means. A double key press or a retried request therefore records one completion, and a request based on an old view is refused.

### 2.3 Undoing a completion
Reopening removes the newest completion and restores its date. If the newest closed occurrence was missed, or there is none, it is refused. If the schedule has changed since, it restarts from the restored date, because a repeating task's date must always be on its schedule.

### 2.4 Catch-up for missed occurrences
MILES may be off for days, so nothing can rely on a timer to notice a missed date. Instead, `catch_up` in `miles.tasks.catchup` works out what should have happened by a given day. For a task set to "skip to next", each occurrence whose successor is already due is recorded as missed, dated to the day it was missed, and the task moves on. Running it once after ten days gives the same record as running it every day, and running it again changes nothing. The same step runs for a single task right after its date, rule or overdue setting is edited.

### 2.5 The overdue settings
Each repeating task has one of three settings. "Must do", the default, waits until it is done. "Skip to next" is closed by catch-up. "Low gears" is stored with a gear level from 0 to 99 and behaves like "must do" until the waterfall (#7) uses it.

### 2.6 Compared with the plan
Built as planned. The issue says catch-up runs two indexed queries when there is nothing to do. This half runs one, as the plan assumed, and the checklist half (T9) adds the other.

## 3. Design decisions
All concern tasks, a core part of MILES, but none can be seen until a screen uses them. Before this PR a repeating task could be stored but not created, completed or caught up.

1. **One late tick settles a "must do" task.** The dates in between are neither done nor missed, so they leave no record. Chosen by the epic's scope.
2. **"Skip to next" stays open until the next date is due,** then counts as missed. Chosen by the epic's scope.
3. **A repeating task must have a due date.** MILES refuses instead of filling one in. Chosen by the owner on 2026-12-19.
4. **Undoing a "skip to next" completion late is short-lived.** Once the next date is due, the undo restores the old date, but the next catch-up marks it missed (row 20). Alternative: exempt a reopened date from catch-up. Chosen by the planner (`ASSUMED:`).
5. **Removing the rule is the only way to stop a task repeating.** Moving it to the inbox, a list or another task is refused. The issue chose this for lists and other tasks, the planner (`ASSUMED:`) for the inbox.
6. **Removing a rule keeps the record of what was done and missed.** Chosen by the planner (`ASSUMED:`). §4.4 has a side effect.
7. **Some tasks can't repeat:** a subtask, a task with subtasks, a done task and a checklist task. Chosen by the planner (`ASSUMED:`).
8. **A missed occurrence keeps the task's block; completing clears it.** Something still waiting on a delivery stays blocked for the next date. Chosen by the planner (`ASSUMED:`).
9. **An overdue setting must fit the task.** "Low gears" without a level, a level with another setting, and any setting on a task that doesn't repeat are refused. Leaving "low gears" drops the level. Chosen by the planner (`ASSUMED:`).
10. **Two rare completions are refused:** one that names a date on a task that no longer repeats (treated as an old view), and one with no later date up to 2100. Chosen by the planner (`ASSUMED:`).

## 4. Technical notes

1. **Nothing runs catch-up yet.** The first task routes (T11, #189) must run it at the start of each request and commit it first. If that were forgotten, a "skip to next" task would sit on an old date until it was edited. It's in `docs/TODO.md`.
2. **`update_task` now needs a clock,** because an edit can close missed occurrences. No product code called it yet. The manual-test commands that did are updated. The old `task_recurring` refusal is gone.
3. **Rows can now leave a container without being deleted** (`detach` in `miles.tasks.ordering`). If it were wrong, tasks left behind in a list could swap or share places. A test with 1,200 random actions now includes setting and removing rules.
4. **Reopening can reach back to an earlier rule** (reviewer's note). Closed occurrences survive removing a rule. If the task later repeats again, reopening it before any new completion restores a date from the earlier run. This follows the issue's wording. It's in `docs/TODO.md`.
5. **Test gap** (reviewer's note). No automated test fails if a change to the rule alone stops triggering catch-up. The code is correct, and row 12 checks it. If it broke, the task would show an old date until the next catch-up. It's in `docs/TODO.md`.
6. **A date far in the past writes many rows at once.** A daily "skip to next" task dated 2000-01-01 wrote 11,476 missed rows in 0.8 s when tried here. A mistyped year would therefore fill the record with false misses, but wouldn't hang MILES.
7. **A date can already have a record,** when the owner moves a due date back. Completing it again replaces the old record. Catch-up keeps it, so a done day never turns into a missed one.

## 5. Check before deciding to merge

- Nothing blocks the merge. §3.4 (a late undo is closed again) is worth a glance, because you'll notice it once tasks have a screen. It is easy to change later.
- Verify was skipped in the cloud and runs later on the laptop. Row 12 matters most, because of §4.5.
- CI is green. In the cloud session, `npm run check` fails on two iCloud calendar tests because the proxy refuses `caldav.icloud.com`. Both also fail on `main` there and pass with the proxy variables unset.

## 6. Docs updated

- `docs/conventions/backend.md`: the new error codes, and the rules that code touching repeating tasks must keep.
- `docs/architecture.md`: catch-up, taking a row out of its container, and where repeating is handled.
- `docs/TODO.md`: removed two finished items, reworded one, and added five (§3.4, §4.1, §4.4, §4.5 and the second half of catch-up for T9).
- `docs/manual-tests/recurring-tasks.md`: new, with rows 1 to 22 below.
- `docs/manual-tests/task-editing.md`: commands pass the clock, and row 15 expects the new refusals.
- `docs/manual-tests/task-parents.md`: row 10 expects the new refusal.
- `docs/manual-tests/task-ordering-service.md`: row 14 covers repeat rules.

## 7. Manual testing for this branch

Rows 1 to 22 need the setup block in [`../manual-tests/recurring-tasks.md`](../manual-tests/recurring-tasks.md), run once in Git Bash from the worktree root. Row 23 needs the setup block in [`../manual-tests/task-editing.md`](../manual-tests/task-editing.md), and row 24 the one in [`../manual-tests/task-parents.md`](../manual-tests/task-parents.md). Each block defines its own `run`, so run the right one just before its rows. Row 25 needs only `npm run setup`.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Giving a task a rule takes it out of its list and closes the gap. Removing the rule puts it at the end of the inbox, and its closed occurrences are kept | `run $'l = s.create_list(db, "L")\na, b, c = (s.move_task(db, s.create_inbox_task(db, x).id, place="list", list_id=l.id) for x in "abc")\ns.create_inbox_task(db, "x")\nedit(b, D(2), due_date=D(2), recurrence=Repeat("day", 1))\nshow()\ntick(b, D(2), D(2))\nedit(b, D(2), recurrence=None)\nshow()\nlog(b)\nprint(b.recur_unit, b.overdue_policy)'` | 8 lines: `inbox: x=0`, `L: a=0 c=1`, `repeating: b=None`, `inbox: x=0 b=1`, `L: a=0 c=1`, `repeating:`, `open 2031-06-03: 06-02 done 06-02`, `None None` | cli | pending |
| 2 | Late, early and on-time completions move to the first schedule date after both the old due date and today. The task stays open | `run $'for interval, due, today in ((1, D(2), D(5)), (1, D(6), D(5)), (7, D(2), D(2))):\n    t = rep("t", due, "day", interval)\n    tick(t, due, today)\n    log(t)'` | 3 lines: `open 2031-06-06: 06-02 done 06-05`, `open 2031-06-07: 06-06 done 06-05`, `open 2031-06-09: 06-02 done 06-02` | cli | pending |
| 3 | A monthly task on the 31st uses the last day of a short month, then returns to the 31st. Saving an unchanged date keeps that, and a new date restarts the schedule | `run $'t = rep("t", D(31, 1), "month")\ntick(t, D(31, 1), D(2, 2))\nedit(t, D(2, 2), due_date=D(28, 2))\nprint(t.due_date, t.recur_anchor)\ntick(t, D(28, 2), D(28, 2))\nprint(t.due_date, t.recur_anchor)\nedit(t, D(28, 2), due_date=D(5, 4))\nprint(t.due_date, t.recur_anchor)'` | 3 lines: `2031-02-28 2031-01-31`, `2031-03-31 2031-01-31`, `2031-04-05 2031-04-05` | cli | pending |
| 4 | Completing the same occurrence twice records it once. Another date, or none, is refused, and so is an occurrence date on a task that doesn't repeat | `run $'t = rep("t", D(2))\ntick(t, D(2), D(2))\ntick(t, D(2), D(2))\nlog(t)\nno(tick, t, D(9), D(2))\nno(tick, t, None, D(2))\nno(tick, s.create_inbox_task(db, "once"), D(2), D(2))\nlog(t)'` | 5 lines: `open 2031-06-03: 06-02 done 06-02`, `409 stale_occurrence The task has changed. Reload and try again.`, `422 validation_failed Say which date of a repeating task is done.`, `409 stale_occurrence The task has changed. Reload and try again.`, `open 2031-06-03: 06-02 done 06-02` | cli | pending |
| 5 | Completing an occurrence clears the task's block. Closing a missed one keeps it | `run $'t = rep("t", D(2), overdue_policy="skip_to_next")\ns.block_task(db, t.id, "waiting")\ncatch_up(db, D(3))\nlog(t)\nprint(t.blocked_reason)\ntick(t, D(3), D(3))\nprint(t.blocked_reason)'` | 3 lines: `open 2031-06-03: 06-02 missed 06-03`, `waiting`, `None` | cli | pending |
| 6 | Reopening undoes the newest completion, one at a time, and restores its date. With none left it is refused | `run $'t = rep("t", D(2))\ntick(t, D(2), D(2))\ntick(t, D(3), D(3))\nfor _ in range(2):\n    s.reopen_task(db, t.id)\n    log(t)\nno(s.reopen_task, db, t.id)'` | 3 lines: `open 2031-06-03: 06-02 done 06-02`, `open 2031-06-02: none`, `409 nothing_to_reopen There is no completion to undo.` | cli | pending |
| 7 | A missed occurrence can't be reopened, even with a completion before it | `run $'t = rep("t", D(2), overdue_policy="skip_to_next")\ntick(t, D(2), D(2))\ncatch_up(db, D(4))\nno(s.reopen_task, db, t.id)\nlog(t)'` | 2 lines: `409 nothing_to_reopen There is no completion to undo.`, `open 2031-06-04: 06-02 done 06-02, 06-03 missed 06-04` | cli | pending |
| 8 | Reopening after the schedule was changed restores the old date and restarts the schedule from it | `run $'t = rep("t", D(2), "day", 7)\ntick(t, D(2), D(2))\nedit(t, D(2), due_date=D(11))\ns.reopen_task(db, t.id)\nprint(t.due_date, t.recur_anchor)'` | `2031-06-02 2031-06-02` | cli | pending |
| 9 | Catch-up closes three missed periods as three rows, the same whether it runs once or every day. Running it again, or with an earlier date, changes nothing | `run $'a, b = (rep(x, D(1), "day", 3, overdue_policy="skip_to_next") for x in "ab")\ndb.commit()\ncatch_up(db, D(10))\nlog(a)\ndb.rollback()\nfor day in range(1, 11): catch_up(db, D(day))\nlog(b)\nfor day in (10, 1): catch_up(db, D(day))\nlog(b)'` | 3 lines: `open 2031-06-10: 06-01 missed 06-04, 06-04 missed 06-07, 06-07 missed 06-10`, `open 2031-06-10: 06-01 missed 06-04, 06-04 missed 06-07, 06-07 missed 06-10`, `open 2031-06-10: 06-01 missed 06-04, 06-04 missed 06-07, 06-07 missed 06-10` | cli | pending |
| 10 | A weekly occurrence stays open until the day the next one is due | `run $'t = rep("t", D(2), "day", 7, overdue_policy="skip_to_next")\nfor day in (8, 9):\n    catch_up(db, D(day))\n    log(t)'` | 2 lines: `open 2031-06-02: none`, `open 2031-06-09: 06-02 missed 06-09` | cli | pending |
| 11 | Catch-up leaves must do and low gears tasks waiting on their old date | `run $'a = rep("a", D(1))\nb = rep("b", D(1), overdue_policy="low_gears", overdue_gear_max=0)\ncatch_up(db, D(20))\nlog(a)\nlog(b)'` | 2 lines: `open 2031-06-01: none`, `open 2031-06-01: none` | cli | pending |
| 12 | Changing only the rule, only the date or only the overdue setting closes the task's missed occurrences at once. Changing the title doesn't | `run $'a = rep("a", D(9), "day", 7, overdue_policy="skip_to_next")\nedit(a, D(12), title="renamed")\nlog(a)\nedit(a, D(12), recurrence=Repeat("day", 1))\nlog(a)\nb = rep("b", D(9), overdue_policy="skip_to_next")\nedit(b, D(9), due_date=D(7))\nlog(b)\nc = rep("c", D(9))\nedit(c, D(11), overdue_policy="skip_to_next")\nlog(c)'` | 4 lines: `open 2031-06-09: none`, `open 2031-06-12: 06-09 missed 06-10, 06-10 missed 06-11, 06-11 missed 06-12`, `open 2031-06-09: 06-07 missed 06-08, 06-08 missed 06-09`, `open 2031-06-11: 06-09 missed 06-10, 06-10 missed 06-11` | cli | pending |
| 13 | An occurrence date that already has a row: catch-up keeps the row, and completing the date again replaces it | `run $'a = rep("a", D(3), overdue_policy="skip_to_next")\ntick(a, D(3), D(3))\nedit(a, D(5), due_date=D(2))\nlog(a)\nb = rep("b", D(2))\ntick(b, D(2), D(2))\nedit(b, D(5), due_date=D(2))\ntick(b, D(2), D(5))\nlog(b)'` | 2 lines: `open 2031-06-05: 06-02 missed 06-03, 06-03 done 06-03, 06-04 missed 06-05`, `open 2031-06-06: 06-02 done 06-05` | cli | pending |
| 14 | A repeating task is must do unless told otherwise. Low gears needs a level, other settings take none, and leaving low gears drops it | `run $'t = rep("t", D(2))\nprint(t.overdue_policy, t.overdue_gear_max)\nno(edit, t, D(2), overdue_policy="low_gears")\nno(edit, t, D(2), overdue_policy="low_gears", overdue_gear_max=100)\nno(edit, t, D(2), overdue_gear_max=5)\nno(edit, t, D(2), overdue_policy="sometimes")\nedit(t, D(2), overdue_policy="low_gears", overdue_gear_max=99)\nprint(t.overdue_policy, t.overdue_gear_max)\nedit(t, D(2), overdue_policy="must_do")\nprint(t.overdue_policy, t.overdue_gear_max)\nno(edit, s.create_inbox_task(db, "once"), D(2), overdue_policy="must_do")'` | 8 lines: `must_do None`, `422 validation_failed Low gears needs a gear level from 0 to 99.`, `422 validation_failed Low gears needs a gear level from 0 to 99.`, `422 validation_failed Only low gears takes a gear level.`, `422 validation_failed An overdue setting is must do, skip to next or low gears.`, `low_gears 99`, `must_do None`, `409 task_not_recurring Only a repeating task has an overdue setting.` | cli | pending |
| 15 | Only days, months and years from 1 to 999 can be a rule, and a refused rule changes nothing | `run $'t = rep("t", D(2))\nfor unit, interval in (("week", 1), ("day", 0), ("day", 1000)):\n    no(edit, t, D(2), title="new", recurrence=Repeat(unit, interval))\nprint(t.title, t.recur_unit, t.recur_interval)'` | 4 lines: `422 validation_failed A task repeats in days, months or years.`, `422 validation_failed A repeat interval is 1 to 999.`, `422 validation_failed A repeat interval is 1 to 999.`, `t day 1` | cli | pending |
| 16 | A task can't start repeating without a due date, or lose its due date while it repeats. Both refusals change nothing | `run $'a = s.create_inbox_task(db, "a")\nno(edit, a, D(2), title="new", recurrence=Repeat("day", 1))\nb = rep("b", D(2))\nno(edit, b, D(2), title="new", due_date=None)\nlog(b)\nshow()'` | 5 lines: `409 recurring_needs_due_date A repeating task needs a due date.`, `409 recurring_needs_due_date A repeating task needs a due date.`, `open 2031-06-02: none`, `inbox: a=0`, `repeating: b=None` | cli | pending |
| 17 | A subtask, a task with subtasks and a done task can't repeat | `run $'p, d = (s.create_inbox_task(db, x, due_date=D(2)) for x in "pd")\nk = s.create_subtask(db, p.id, "k", due_date=D(2))\ns.complete_task(db, d.id, clock=FixedClock(D(2)))\nfor t in (k, p, d): no(edit, t, D(2), recurrence=Repeat("day", 1))\nshow()'` | 5 lines: `409 subtask_not_recurring A subtask can't repeat.`, `409 parent_not_recurring A task with subtasks can't repeat.`, `409 task_done A done task can't be made to repeat.`, `inbox: p=0 d=1`, `repeating:` | cli | pending |
| 18 | A repeating task can't be put in a list, under a task or back in the inbox by a move, and can't have subtasks | `run $'l = s.create_list(db, "L")\np, r = s.create_inbox_task(db, "p"), rep("r", D(2))\nno(s.move_task, db, r.id, place="list", list_id=l.id)\nno(s.move_task, db, r.id, place="subtask", parent_id=p.id)\nno(s.move_task, db, r.id, place="inbox")\nno(s.create_subtask, db, r.id, "x")\nno(s.move_task, db, p.id, place="subtask", parent_id=r.id)\nshow()'` | 8 lines: `409 recurring_not_listed A repeating task can't be put in a list.`, `409 recurring_not_subtask A repeating task can't be a subtask.`, `409 task_not_movable That task can't be moved.`, `409 recurring_no_subtasks A repeating task can't have subtasks.`, `409 recurring_no_subtasks A repeating task can't have subtasks.`, `inbox: p=0`, `L:`, `repeating: r=None` | cli | pending |
| 19 | The last date the calendar allows can't be completed, because there is no date to move to | `run $'t = rep("t", D(31, 12, 2100))\nno(tick, t, D(31, 12, 2100), D(2))\nlog(t)'` | 2 lines: `409 no_next_date There is no later date to move to.`, `open 2100-12-31: none` | cli | pending |
| 20 | A "skip to next" occurrence reopened after the next one is due is restored, and then closed as missed by the next catch-up | `run $'t = rep("t", D(2), overdue_policy="skip_to_next")\ntick(t, D(2), D(2))\ns.reopen_task(db, t.id)\nlog(t)\ncatch_up(db, D(3))\nlog(t)'` | 2 lines: `open 2031-06-02: none`, `open 2031-06-03: 06-02 missed 06-03` | cli | pending |
| 21 | With nothing to do, catch-up runs one query and writes nothing | `run $'rep("a", D(9), overdue_policy="skip_to_next")\nrep("b", D(1))\ndb.commit()\nseen = []\nevent.listen(engine, "before_cursor_execute", lambda c, cur, q, p, ctx, many: seen.append(q.split()[0]))\ncatch_up(db, D(9))\nprint(seen)'` | `['SELECT']` | cli | pending |
| 22 | Nothing is committed: a rollback undoes a completion and a catch-up | `run $'a, b = rep("a", D(2)), rep("b", D(2), overdue_policy="skip_to_next")\ndb.commit()\ntick(a, D(2), D(2))\ncatch_up(db, D(4))\nlog(a)\nlog(b)\ndb.rollback()\nlog(a)\nlog(b)'` | 4 lines: `open 2031-06-03: 06-02 done 06-02`, `open 2031-06-04: 06-02 missed 06-03, 06-03 missed 06-04`, `open 2031-06-02: none`, `open 2031-06-02: none` | cli | pending |
| 23 | A repeating task can't be completed without saying which date, reopened with nothing to undo, or left without a due date, but its other fields can be edited | `run $'r = repeat("r")\nno(s.complete_task, r.id, clock=clock)\nno(s.reopen_task, r.id)\nno(s.update_task, r.id, clock=clock, due_date=None)\ns.update_task(db, r.id, clock=clock, title="renamed")\nprint(r.title, r.status, r.due_date)'` | 4 lines: `422 validation_failed Say which date of a repeating task is done.`, `409 nothing_to_reopen There is no completion to undo.`, `409 recurring_needs_due_date A repeating task needs a due date.`, `renamed open 2031-06-09` | cli | pending |
| 24 | No task can be its own parent or make a second level, and a repeating task can't have subtasks. A refusal changes nothing | `run $'p, q = add("p"), add("q")\na = sub("a", p)\nr = Task(title="r", place="recurring", due_date=DAY, deadline_type="soft", recur_unit="day", recur_interval=1, recur_anchor=DAY, overdue_policy="must_do")\ndb.add(r); db.flush()\nfor t, parent in ((q, q), (p, p), (q, a), (p, a), (q, r), (p, q)):\n    no(s.move_task, t.id, place="subtask", parent_id=parent.id)\nno(s.create_subtask, a.id, "x")\nno(s.create_subtask, r.id, "x")\nshow()'` | 10 lines: `409 task_own_parent A task can't be its own subtask.` twice, `409 parent_is_subtask A subtask can't have subtasks.` twice, `409 recurring_no_subtasks A repeating task can't have subtasks.`, `409 task_has_subtasks A task with subtasks can't become a subtask.`, `409 parent_is_subtask A subtask can't have subtasks.`, `409 recurring_no_subtasks A repeating task can't have subtasks.`, `inbox: p=0 q=1`, `under p: a=0` | cli | pending |
| 25 | 1,200 random creates (subtasks too), moves (into and out of parents too), deletions, completions, reopens, tag changes, blocks, unblocks, and repeat rules set and removed keep every container, including each parent's subtasks, in the right order from 0, never make a second level, and keep every task's status, tags and block right with no unused tag left, checked after each one | `uv run pytest -q tests/test_tasks_ordering_property.py` | The summary line says `3 passed` and nothing failed | cli | pending |

### Verification run
- Skipped (--skip-verify)

## 8. Ready to merge? / Suggested further changes?

**Ready to merge** once Verify has run on the laptop. One optional change: a one-line test case for §4.5, which could also go in with the next task that touches this code.

## Cloud handoff
Issue: #185
PR: #448
Branch: feat/issue-185-recurring-tasks
Base: main
Plan: plan/issue-185-recurring-tasks.md
Reviewed: c2315dfbb39e14acd6df4c9462a774d263f06545
Needs Verify: none
