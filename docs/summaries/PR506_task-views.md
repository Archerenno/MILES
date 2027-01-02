# PR #506: task views (#186)

Plan: [`plan/issue-186-task-views.md`](../../plan/issue-186-task-views.md). Issue: #186, a task of epic #6.

## 1. Criticality
Criticality: med
Rated: c2d8263fb93418ec6130078271d0f203b8e44609

- Technical risk: med. This is normal feature work in one new module that only reads. A mistake would show wrong tasks, order or counts once a screen or the waterfall uses it, as the fault in §4.1 would have. That fault took a second review round, which alone makes this at least med. Nothing is written and nothing calls the module yet, so reverting the PR puts everything right.
- Design decisions: low. No screen or route uses the views yet, so the owner experiences no change. §3 lists the rules that later screens will inherit.
- Considered higher: high, because the waterfall (#7) and the Tasks screens build on these rules. It didn't apply: no data is touched, and the concept isn't usable end to end until those land.
- Criteria resting only on testing-table rows: none

## 2. What was built

### 2.1 The problem
MILES could already store and change tasks, but had no way to answer "what is in this list?", "what is due?" or "what comes next?". This PR adds those answers as plain functions in `miles.tasks.queries`, for the routes (T13), the waterfall (#7) and #70 to share.

### 2.2 The answers it gives
- **Inbox or one list:** top-level tasks in the owner's order, each with its subtasks. They can be narrowed by status, one tag or blocked state, and sorted by hand order, due date, newest or title.
- **Repeating tasks:** all of them, by due date.
- **What is due:** open inbox and repeating tasks due by a given day, oldest first, each saying where it comes from. Tasks in named lists are left out, because the waterfall brings those up instead.
- **Unit tasks of a list:** the pieces of work to do, in order. A parent is replaced by its open subtasks, and a blocked task keeps its place and is marked.
- **Counts and tags:** the numbers for the Tasks section, and every tag name.

### 2.3 How it works
A parent's own due date, tags and block are only leftovers while it has subtasks. Every view therefore works out a parent's state from its subtasks in one shared type (`TaskView`), so that the leftovers can't leak into one view and not another. The counts are made with the same code as the views, so they can't disagree. Each view runs a fixed number of database queries, however many tasks there are.

### 2.4 Against the plan
Built as planned. Review added one rule to the plan, criterion 11: a done task or a parent is never reported as blocked (§4.1). It also led to reading one list through the index (§4.2), and to a test that the order doesn't depend on an index.

## 3. Design decisions

None that the owner can experience yet. These rules will show once a screen uses the views. The first follows from the scope's wording; the planner chose the details as `ASSUMED:`.

- **3.1 Filters on a parent look at any subtask, done ones included.** A parent with one blocked and one unblocked subtask appears under both "blocked" and "not blocked". A parent whose only open subtask is blocked also appears under "not blocked" if it has a done one, because a done task is never blocked. The alternative, counting open subtasks only, would be less surprising there but departs from the scope's wording.
- **3.2 A parent sorts by its earliest open subtask's date.** With no dated open subtask it counts as undated and goes last.
- **3.3 Counts of open tasks count a parent once.** The unit count beside it counts its open subtasks.
- **3.4 Small details.** Filters and sorts never hide or reorder subtasks. Ties keep the hand order, titles sort without regard to case, and a tag filter ignores case and outer spaces.

## 4. Technical notes

- **4.1 Fixed in review: a done task could be reported as blocked.** Block a task, add a subtask, complete the subtask, then delete it. The task is now done but still holds its block, because only completing a task directly clears it. The first version marked such a task as blocked and the blocked filter found it. Moved under an open parent, it even made that parent match in the default view. The owner would have seen finished work listed as stuck. Now `TaskView.is_blocked` is true only for an open task without subtasks that has a block, so a parent's leftover block never counts either. The stored reason and tag are still returned, so later code must ask `is_blocked`, not check for a reason. Three tests and rows 15 and 16 cover this.
- **4.2 Speed on a large database.** Reading one list used to scan the whole task table. It now uses the index, and a test checks the query plan. The reviewer measured these with 50,000 made-up tasks: one list 12 to 23 ms, unit tasks about 40 ms, the due view 35 to 41 ms. The overview took about 320 ms with 10,000 open list tasks, because it loads every open task to count it. With far fewer open tasks it is quicker, but it is the first view that would feel slow.
- **4.3** No new revision, route, setting or dependency.

## 5. Check before merging

- Nothing needs a decision. §3.1 is the rule most likely to surprise on a screen.
- **Checks:** the frontend and backend jobs pass in GitHub CI. In the cloud session, `npm run check` has two failures: `test_without_the_stand_in_the_suite_guard_stops_the_real_client` in `tests/test_calendar_icloud_provider.py` and `test_configured_icloud_is_pulled_by_the_real_provider` in `tests/test_calendar_service.py`. Both fail the same way on unmodified `main` there, because that session's network refuses `caldav.icloud.com`.
- **Review:** approved in round 1. The thorough review then declined it for §4.1, and the next review approved the fix.

## 6. Docs updated

- `docs/architecture.md`: the new module in the description of `miles.tasks`, and a row for where to read tasks.
- `docs/conventions/backend.md`: a "Task views" rule with the behaviour in §3 and §4.1.
- `docs/TODO.md`: the entry about a done task listed as blocked is gone, because §4.1 fixes it.
- `docs/manual-tests/task-views.md`: new, with the setup for the rows below. Rows 15 and 16 were added after the fix.

## 7. Manual testing for this branch

Run the setup block in [`manual-tests/task-views.md`](../manual-tests/task-views.md) first. It defines `run`.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | The inbox and a list show top-level tasks in their own order, with subtasks in order under their parent | `run $'l = s.create_list(db, "L")\na, p, c = (add(x, l) for x in "apc")\nx, y = sub(p, "x"), sub(p, "y")\ns.move_task(db, y.id, place="subtask", parent_id=p.id, before_id=x.id)\ns.move_task(db, c.id, place="list", list_id=l.id, before_id=a.id)\nadd("i")\nshow(q.list_tasks(db, l.id))\nshow(q.inbox_tasks(db))'` | 2 lines: `c a p(y x)`, `i` | cli | pending |
| 2 | A view shows open tasks unless asked for done or all | `run $'a, b = add("a"), add("b")\ndone(a)\nshow(q.inbox_tasks(db))\nfor status in ("done", "all"): show(q.inbox_tasks(db, status=status))'` | 3 lines: `b`, `a`, `a b` | cli | pending |
| 3 | The tag filter ignores case and spaces around the tag. A parent matches by its subtasks' tags, never its own, and keeps all its subtasks | `run $'add("a", tags=["pc"])\nadd("b")\np = add("p")\nsub(p, "x")\nsub(p, "y", tags=["pc"])\no = add("o", tags=["pc"])\nsub(o, "z")\nshow(q.inbox_tasks(db, tag=" PC "))\nshow(q.inbox_tasks(db, tag="none"))'` | 2 lines: `a p(x y)`, `nothing` | cli | pending |
| 4 | The blocked filter matches a parent by its subtasks. One with a blocked and an unblocked subtask is in both answers | `run $'a, b, p = (add(x) for x in "abp")\nblock(a)\nblock(sub(p, "x"))\nsub(p, "y")\nfor value in (True, False): show(q.inbox_tasks(db, blocked=value))'` | 2 lines: `a* p(x* y)`, `b p(x* y)` | cli | pending |
| 5 | The four sorts. By date, a parent counts as its earliest open subtask, its own date is ignored, and undated tasks are last | `run $'add("c")\nadd("B", due_date=D(5))\np = add("p", due_date=D(1))\nsub(p, "x", due_date=D(4))\nadd("a", due_date=D(3))\nfor sort in ("manual", "due", "created", "title"): show(q.inbox_tasks(db, sort=sort))'` | 4 lines: `c B p(x) a`, `a p(x) B c`, `a p(x) B c`, `a B c p(x)` | cli | pending |
| 6 | Filters and a sort work together | `run $'for x, day, tags in (("a", 5, ["pc"]), ("b", 2, ["pc"]), ("c", 1, [])): block(add(x, due_date=D(day), tags=tags))\nadd("d", due_date=D(1), tags=["pc"])\nshow(q.inbox_tasks(db, status="all", tag="pc", blocked=True, sort="due"))'` | `b* a*` | cli | pending |
| 7 | An unknown status, sort or list is refused | `run $'no(q.inbox_tasks, db, status="closed")\nno(q.inbox_tasks, db, sort="size")\nno(q.list_tasks, db, 99)\nno(q.unit_tasks, db, 99)'` | 4 lines: `422 validation_failed A status is open, done or all.`, `422 validation_failed Sort by manual, due, created or title.`, then `404 not_found That list no longer exists.` twice | cli | pending |
| 8 | Repeating tasks come by due date, and the older task first on a tie | `run $'rep("a", D(4)), rep("b", D(2)), rep("c", D(2))\nshow(q.recurring_tasks(db))'` | `b c a` | cli | pending |
| 9 | The due view has inbox and repeating tasks due by the given day, oldest first, with blocked and low gears ones. Nothing from a list or a checklist is in it | `run $'l = s.create_list(db, "L")\nadd("listed", l, due_date=D(1))\nchecklist("check")\nadd("today", due_date=D(3))\nadd("later", due_date=D(4))\nblock(add("stuck", due_date=D(2)))\nrep("low", D(1), overdue_policy="low_gears", overdue_gear_max=2)\ndue(3)\ndue(4)'` | 2 lines: `low 06-01 recurring, stuck 06-02 inbox, today 06-03 inbox`, then the same followed by `, later 06-04 inbox` | cli | pending |
| 10 | In the due view a parent is due on its earliest open subtask's date, whatever its own date says | `run $'p = add("p", due_date=D(1))\nx = sub(p, "x", due_date=D(2))\nsub(p, "y", due_date=D(3))\ndue(3)\ndone(x)\ndue(2)\ndue(3)'` | 3 lines: `p 06-02 inbox`, `nothing`, `p 06-03 inbox` | cli | pending |
| 11 | A list's unit tasks are its open tasks in order, with a parent replaced by its open subtasks. A blocked one keeps its place | `run $'l = s.create_list(db, "L")\nadd("a", l)\np = add("p", l)\nx, y, z = (sub(p, n) for n in "xyz")\nadd("b", l)\ndone(x)\nblock(y)\nshow(q.unit_tasks(db, l.id))'` | `a y* z b` | cli | pending |
| 12 | The counts: a parent with three subtasks is one open task and three unit tasks. Checklist tasks aren't counted | `run $'l = s.create_list(db, "L")\np = add("p", l)\nfor n in "xyz": sub(p, n)\nadd("i", due_date=D(3))\nadd("j")\nrep("r", D(9))\nchecklist("check")\no = q.overview(db, D(3))\nprint(o.inbox_open_count, o.due_count, o.recurring_count)\nfor x in o.lists: print(x.name, x.open_count, x.open_unit_count)'` | 2 lines: `2 1 1`, `L 1 3` | cli | pending |
| 13 | Every tag in use is listed once, in order | `run $'add("a", tags=["pc", "phone"])\nadd("b", tags=["PC", "home"])\nprint(q.tag_names(db))'` | `['home', 'pc', 'phone']` | cli | pending |
| 14 | A list of 500 tasks loads quickly | `run $'l = s.create_list(db, "L")\nfor n in range(500): db.add(Task(title=f"t{n}", place="list", list_id=l.id, position=n))\ndb.commit()\nstart = time.perf_counter()\nrows = q.list_tasks(db, l.id)\nprint(len(rows), time.perf_counter() - start < 0.3)'` | `500 True` | cli | pending |
| 15 | A done task that was once blocked isn't blocked, and as a done subtask it doesn't make its open parent blocked | `run $'p = add("p")\nblock(p)\nx = sub(p, "x")\ndone(x)\ns.delete_task(db, x.id)\nprint(p.status, p.blocked_reason)\nshow(q.inbox_tasks(db, status="done"))\nfor value in (True, False): show(q.inbox_tasks(db, status="all", blocked=value))\no = add("o")\nsub(o, "y")\ns.move_task(db, p.id, place="subtask", parent_id=o.id)\nfor value in (True, False): show(q.inbox_tasks(db, blocked=value))'` | 6 lines: `done waiting`, `p`, `nothing`, `p`, `nothing`, `o(y p)` | cli | pending |
| 16 | A parent's own earlier block is ignored while it has subtasks | `run $'p = add("p", due_date=D(1))\nblock(p)\nshow(q.inbox_tasks(db))\nsub(p, "x", due_date=D(1))\nprint(p.blocked_reason)\nshow(q.inbox_tasks(db))\nshow(i.task for i in q.due_view(db, D(3)))\nfor value in (True, False): show(q.inbox_tasks(db, blocked=value))'` | 6 lines: `p*`, `waiting`, `p(x)`, `p(x)`, `nothing`, `p(x)` | cli | pending |

### Verification run
- Skipped (cloud session, the laptop runs Verify later through /autoship-land)

## 8. Recommendation

Ready to merge? Yes, once Verify has run: every acceptance criterion is met and tested.

Suggested further changes: none.

## Cloud handoff
Issue: #186
PR: #506
Branch: feat/issue-186-task-views
Base: main
Plan: plan/issue-186-task-views.md
Reviewed: 2a22d7db626c682112217926a0edc4178fd6b63f
Needs Verify: none
