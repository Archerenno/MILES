# PR #390: Task ordering and the task service core (issue #182, epic #6)

## 1. Criticality
Criticality: med

- Technical risk: med. This is the shared core that the rest of the tasks epic builds on, and it changes the order of stored rows and deletes them. If it were subtly wrong, tasks would appear in the wrong order, or deleting a list would take a task the owner still needed. Nothing in the app calls it yet and there is no task data, so neither can happen today, and reverting the PR would put everything right.
- Design decisions: low. The owner experiences no change yet. The rules a later screen will show (§3) come from the epic scope, or fill in small details.
- Considered higher: high, because the code deletes lists and tasks for good. It didn't apply because no route or screen reaches it and no real task is stored, so no damage could outlast a revert. Low was considered too, but this is new shared code that writes and deletes data, not a small isolated change.
- Criteria resting only on testing-table rows: none

## 2. What was built

### 2.1 Keeping things in order

The owner's lists are meant to be worked from the top, so their order has to be exact, and it changes with every triage, move and deletion. The database can't guard it: a rule against two rows sharing a place would also block ordinary moves. Instead, one module (`src/miles/tasks/ordering.py`) does all the numbering.

Every change to a list or the inbox numbers its rows again from 0 with no gaps. If something ever damages the numbers, the next change there repairs them. Only rows whose number changes are written, so moving a task near the end of a long list touches a few rows, not all of them.

A move says "put this directly before that one" or "put it at the end", never "put it at place 7". If the other task has since gone elsewhere, the caller was looking at an old view. The move is then refused and nothing changes, so the task doesn't land somewhere unexpected.

The module describes a group of ordered rows in general terms (`Container`), so subtasks and checklist rows can use the same code later. A test scans the source and fails if other code writes these numbers.

### 2.2 What can be done with lists and tasks

These actions are in `src/miles/tasks/service.py`:

- **Lists** can be created, renamed, moved and deleted. A list with an open task or open subtask in it can't be deleted. Otherwise its done tasks go with it, and the caller is told how many, so a screen can say so.
- **Tasks** always start at the end of the inbox. They can then be moved to a list (triage), between lists, within a list, or back to the inbox. Deleting a task is permanent and takes its subtasks with it.

Each action checks everything before it changes anything. It leaves saving to its caller, so several actions can succeed or fail together.

### 2.3 Compared with the plan

Built as planned: no route, screen, database change, setting or dependency. All nine acceptance criteria have automated tests, including 1,200 random actions checked one by one against a separate model. The reviewer approved in round 1 and no finding was declined.

## 3. Design decisions

None that the owner experiences yet, because nothing calls this code. These planner assumptions will show once the Tasks screens exist. The lists and the inbox are core to the product, but each choice is a small detail and easy to change:

- **3.1 List names that differ only in case count as the same.** "Study" and "study" can't both exist. A list can still change its own case.
- **3.2 A deadline type (hard or soft) without a due date is refused**, not silently dropped.
- **3.3 Notes are kept exactly as typed.** Only titles and list names lose spaces at the ends.

That a due date without a type is soft, and that a list with open tasks can't be deleted, come from the epic scope.

## 4. Technical notes

- **4.1 Values are checked in the service**, not only in the later routes, because other features will call it without HTTP and the tables accept anything. Routes will repeat the limits only to name the wrong field.
- **4.2 Text that can't be stored gives a raw error.** Half of a surrogate pair (a broken character that JSON can carry) in a title, name or notes passes the checks and then fails on writing. Nothing is stored, but a screen would show a general failure, not a clear refusal. I reproduced it. It should be fixed before the first task route (#189).
- **4.3 Deleting a parent and then its subtask in one session** gives a library warning, not "not found". The data stays correct. I reproduced it. It matters for T6.
- **4.4 Two gaps for later tasks.** Taking a row out of a container always deletes it, but T7 must take a task out of its list and keep it. When a checklist's task is deleted, T9 must renumber that checklist's rows.
- **4.5 Overlapping requests aren't handled here.** The lock around each request, and its test, belong to T11 (#189).
- **4.6 The position guard has limits.** It skips the pre-session checklist, which orders a table of its own, and can't see hand-written SQL or renamed imports.

## 5. Check before merging

- Nothing needs a person. §4.2 is worth fixing soon, but nothing can reach it yet.
- The manual rows haven't been through Verify (see §7).

## 6. Docs updated

- `docs/architecture.md`: the `miles.tasks` paragraph, and two rows in "Where code goes" for the service and the ordering.
- `docs/conventions/backend.md`: new "Task service" and "Order of tasks and lists" rules, which also keep the plan's lasting decisions.
- `docs/TODO.md`: the unenforced-rules entry now says what is checked, and there are four new entries for §4.2 to §4.4.
- `docs/manual-tests/task-ordering-service.md`: new page with the setup and the rows below.

## 7. Manual testing for this branch

First run the setup block in [`docs/manual-tests/task-ordering-service.md`](../manual-tests/task-ordering-service.md), in the same terminal.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | An inbox task moved before the second of three list tasks is second, and both places are numbered from 0 with no gap | `run $'l = s.create_list(db, "L")\na, b, c = (add(x, l) for x in "abc")\nx, y, z = (add(t) for t in "xyz")\ns.move_task(db, y.id, place="list", list_id=l.id, before_id=b.id)\nshow()'` | 3 lines: `lists: L=0`, `inbox: x=0 z=1`, `L: a=0 y=1 b=2 c=3` | cli | ✅ auto: 3 lines as expected, `L: a=0 y=1 b=2 c=3` |
| 2 | A new task goes to the end of the inbox with its title trimmed, and a due date without a type is soft | `run $'add("first")\nt = add("  second  ", due_date=date(2031, 6, 9))\nprint(repr(t.title), t.place, t.position, t.status, t.deadline_type)\nprint(add("third").deadline_type)\nprint(add("fourth", due_date=date(2031, 6, 9), deadline_type="hard").deadline_type)'` | 3 lines: `'second' inbox 1 open soft`, `None`, `hard` | cli | ✅ auto: `'second' inbox 1 open soft`, `None`, `hard` |
| 3 | A move to before a task that isn't in the destination is refused and changes nothing | `run $'l = s.create_list(db, "L")\na, b, c = (add(x, l) for x in "abc")\nx = add("x")\nno(s.move_task, x.id, place="list", list_id=l.id, before_id=999)\nno(s.move_task, a.id, place="list", list_id=l.id, before_id=x.id)\nshow()'` | 5 lines: `409 stale_order The order has changed. Reload and try again.`, `409 stale_order The order has changed. Reload and try again.`, `lists: L=0`, `inbox: x=0`, `L: a=0 b=1 c=2` | cli | ✅ auto: both moves 409 stale_order, containers unchanged |
| 4 | Tasks and lists can be put first, last or before themselves (which changes nothing) | `run $'l = s.create_list(db, "L")\na, b, c = (add(x, l) for x in "abc")\nm = s.create_list(db, "M")\nn = s.create_list(db, "N")\ns.move_task(db, c.id, place="list", list_id=l.id, before_id=a.id)\ns.move_task(db, a.id, place="list", list_id=l.id)\ns.move_task(db, b.id, place="list", list_id=l.id, before_id=b.id)\ns.move_list(db, n.id, l.id)\nshow()'` | 5 lines: `lists: N=0 L=1 M=2`, `inbox:`, `N:`, `L: c=0 b=1 a=2`, `M:` | cli | ✅ auto: `lists: N=0 L=1 M=2`, `L: c=0 b=1 a=2` |
| 5 | A gap or a duplicate put in by hand is repaired by the next change | `run $'l = s.create_list(db, "L")\na, b, c = (add(x, l) for x in "abc")\na.position, b.position, c.position = 4, 4, 9\ndb.flush()\nshow()\ns.move_task(db, c.id, place="list", list_id=l.id, before_id=b.id)\nshow()'` | 6 lines: `lists: L=0`, `inbox:`, `L: a=4 b=4 c=9`, `lists: L=0`, `inbox:`, `L: a=0 c=1 b=2` | cli | ✅ auto: `a=4 b=4 c=9` before, `a=0 c=1 b=2` after |
| 6 | A move writes only the rows whose position changed | `run $'l = s.create_list(db, "L")\nts = [add(f"t{i}", l) for i in range(10)]\nwrites = []\nevent.listen(engine, "before_cursor_execute", lambda c, cur, q, p, ctx, many: writes.extend(p if many else [p]) if q.startswith("UPDATE") else None)\ns.move_task(db, ts[9].id, place="list", list_id=l.id, before_id=ts[7].id)\nprint(len(writes), "rows written")\nshow()'` | 4 lines: `3 rows written`, `lists: L=0`, `inbox:`, `L: t0=0 t1=1 t2=2 t3=3 t4=4 t5=5 t6=6 t9=7 t7=8 t8=9`. Before the move, `t9` was at 9 | cli | ✅ auto: `3 rows written`, final order as expected; `t9` at 9 before the move (checked with a separate `show()`) |
| 7 | A list with an open task, or an open subtask, can't be deleted | `run $'l = s.create_list(db, "L")\na = add("a", l)\nno(s.delete_list, l.id)\nkid = sub("kid", a)\ndone(a)\nno(s.delete_list, l.id)\nshow()'` | 5 lines: `409 list_not_empty Finish or move the list's open tasks first.`, `409 list_not_empty Finish or move the list's open tasks first.`, `lists: L=0`, `inbox:`, `L: a=0` | cli | ✅ auto: both deletes 409 list_not_empty, list and task kept |
| 8 | Deleting a list removes its done tasks and their subtasks, returns how many, and closes the gap between the lists | `run $'k, l, m = (s.create_list(db, n) for n in "KLM")\na, b = add("a", l), add("b", l)\nkid = sub("kid", a)\nadd("keep", m)\nfor t in (a, b, kid): done(t)\nprint(s.delete_list(db, l.id))\ndb.expire_all()\nshow()'` | 5 lines: `3`, `lists: K=0 M=1`, `inbox:`, `K:`, `M: keep=0` | cli | ✅ auto: returned `3`, `lists: K=0 M=1`, `M: keep=0` |
| 9 | Bad titles, notes, dates, types and lengths are refused, and nothing is stored | `run $'for f in ({"title": "  "}, {"title": "x" * 201}, {"notes": "x" * 10001}, {"due_date": date(1999, 12, 31)}, {"deadline_type": "soft"}, {"due_date": date(2031, 6, 9), "deadline_type": "firm"}, {"rough_minutes": 0}, {"rough_minutes": 1441}):\n    no(s.create_inbox_task, **{"title": "ok", **f})\nshow()'` | 10 lines: `422 validation_failed A title needs 1 to 200 characters.`, `422 validation_failed A title needs 1 to 200 characters.`, `422 validation_failed Notes can have at most 10,000 characters.`, `422 validation_failed A due date must be between 2000 and 2100.`, `422 validation_failed A deadline type needs a due date.`, `422 validation_failed A deadline type is hard or soft.`, `422 validation_failed A rough length is 1 to 1440 minutes.`, `422 validation_failed A rough length is 1 to 1440 minutes.`, `lists:`, `inbox:` | cli | ✅ auto: 8 refusals with the expected texts, `lists:` and `inbox:` empty |
| 10 | List names are trimmed, can't be empty or longer than 80, and can't repeat in another case. A list can change its own case | `run $'l = s.create_list(db, "  Éclair ")\nm = s.create_list(db, "M")\nno(s.create_list, " ")\nno(s.create_list, "x" * 81)\nno(s.create_list, "éCLAIR")\nno(s.rename_list, m.id, "éclair")\ns.rename_list(db, l.id, "ÉCLAIR")\nshow()'` | 8 lines: `422 validation_failed A list name needs 1 to 80 characters.`, `422 validation_failed A list name needs 1 to 80 characters.`, `409 list_name_taken Another list already has that name.`, `409 list_name_taken Another list already has that name.`, `lists: ÉCLAIR=0 M=1`, `inbox:`, `ÉCLAIR:`, `M:` | cli | ✅ auto: 4 refusals as expected, `lists: ÉCLAIR=0 M=1` |
| 11 | A subtask can't be moved by this action, a destination must be the inbox or one list, and an unknown id is not found | `run $'l = s.create_list(db, "L")\na = add("a", l)\nkid = sub("kid", a)\nno(s.move_task, kid.id, place="inbox")\nno(s.move_task, a.id, place="list")\nno(s.move_task, a.id, place="inbox", list_id=l.id)\nno(s.move_task, a.id, place="list", list_id=999)\nno(s.delete_task, 999)\nshow()'` | 8 lines: `409 task_not_movable That task can't be moved.`, `422 validation_failed Move a task to the inbox or to one list.`, `422 validation_failed Move a task to the inbox or to one list.`, `404 not_found That list no longer exists.`, `404 not_found That task no longer exists.`, `lists: L=0`, `inbox:`, `L: a=0` | cli | ✅ auto: 5 refusals as expected, `L: a=0` unchanged |
| 12 | Deleting a task closes its gap and takes its subtasks. Nothing is committed: a rollback undoes it all | `run $'l = s.create_list(db, "L")\na, b, c = (add(x, l) for x in "abc")\nsub("kid", a)\ndb.commit()\ns.delete_task(db, a.id)\nshow()\nprint(len(db.exec(select(Task)).all()))\ndb.rollback()\nshow()\nprint(len(db.exec(select(Task)).all()))'` | 8 lines: `lists: L=0`, `inbox:`, `L: b=0 c=1`, `2`, `lists: L=0`, `inbox:`, `L: a=0 b=1 c=2`, `4`. The second half, after the rollback, shows `a` and all four tasks back | cli | ✅ auto: `L: b=0 c=1`, `2`, then after rollback `L: a=0 b=1 c=2`, `4` |
| 13 | Code elsewhere that writes a position fails the guard test | `bash "${TEMP:-/tmp}/miles-pr390/guard.sh" src/miles/tasks/_tmp.py "task.position = 1" tests/test_tasks_position_guard.py` | Names `miles/tasks/_tmp.py:1`. The only `FAILED` line is `test_only_ordering_writes_a_position`. The last line starts `1 failed` | cli | ✅ auto: names `miles/tasks/_tmp.py:1`, only FAILED is `test_only_ordering_writes_a_position`, `1 failed, 13 passed` |
| 14 | 1,200 random creates, moves and deletions keep every container in the right order from 0, checked after each one | `uv run pytest -q tests/test_tasks_ordering_property.py` | The summary line says `3 passed` and nothing failed | cli | ✅ auto: `3 passed, 1 warning` (a FastAPI deprecation warning) |

### Verification run

- Commit: 45ad24b · Date: 2026-12-27 · Result: PASS
- ✅ 14 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Ready to merge?

Yes. No further changes are suggested on this branch. The follow-ups in §4 are recorded in `docs/TODO.md`.

## Cloud handoff
Issue: #182
PR: #390
Branch: feat/issue-182-ordering-task-service
Base: main
Plan: plan/issue-182-ordering-task-service.md
Reviewed: b802d7551f9f7327a9775c2ea5d9070f77a15368
Needs Verify: none
