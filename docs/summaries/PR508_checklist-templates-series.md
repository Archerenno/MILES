# PR #508: checklist templates, series and generated occurrences

Issue #187 (T9 of epic #6). Plan: `plan/issue-187-checklist-templates-series.md`. One review round, approved first time.

## 1. Criticality
Criticality: med
Rated: 616f6732a5d57019a182708ca21f3fab51689c24

- Technical risk: med. The change spans four modules of the task logic and touches the shared ordering, catch-up and task service code. If it were wrong, a checklist could miss a class, show one twice, or lose ticked tasks when a series is deleted (§4.1). None of that can happen yet: no route or screen calls this code, so it holds no real data, and reverting the PR puts everything right. There is no database revision and no new dependency.
- Design decisions: low. Checklists are a new part of MILES, but the owner can't see or use them yet (§3). The choices in §3.1 to §3.4 reach the owner with the routes and the screens.
- Considered higher: high on both axes. Technical: deleting a series deletes tasks for good, but no real checklist data exists and nothing can trigger it. Design: checklists are a major concept, but only the task where they first work end to end should be rated high for it. Med on design also didn't apply, because nothing changes for the owner.
- Criteria resting only on testing-table rows: none

## 2. What was built

### 2.1 Saving a reusable checklist
A class needs the same steps every time: some before it, some after. A template holds them once, as a name and titled sections of items in order, where an item can be optional. It is saved as a whole, so a change sends the full tree and there are no separate actions for one item. Templates can be created, read, listed, replaced and deleted. Wrong names or titles are refused before anything changes. The code is in `src/miles/tasks/checklists.py`.

### 2.2 Repeating it on dates
A series says when a template applies: a label such as "SYNTH101 Monday lecture", a first and a last date, and a repeat rule. A class on Mondays and Thursdays is two series. The label and last date can be changed later; the first date and rule can't. Deleting a series also deletes its occurrences and their tasks, and reports how many of each, so that a screen can show the numbers.

### 2.3 Creating each date's tasks
When a date arrives, MILES should have that day's checklist ready without the owner making it. Catch-up, the step that brings stored tasks up to today, now does this as its second half (`generate_occurrences` in `src/miles/tasks/catchup.py`). For each date not yet handled, up to today or the last date, it makes one occurrence and a task for every item. Each series remembers how far it has been generated, so running catch-up again, or with the computer's clock set back, adds nothing. A series that began in the past gets all its earlier dates.

### 2.4 What can be done with a generated task
It can be edited, blocked, completed, reopened and deleted like any task, but it stays in its checklist: moving it, making it repeat, giving it subtasks or making it a subtask is refused. Deleting one, for an item that didn't apply that day, closes the gap in the order, and it doesn't come back. This is in `src/miles/tasks/service.py`.

### 2.5 Compared with the plan
Built as planned. One difference from the epic's scope (§3.4), recorded in the plan: with nothing to do, catch-up runs two queries as the scope asks, but the second has no index that fits and reads the whole series table. The task allowed no database revision, and one owner has few series.

Not part of this task: cancelling a date, the view by section and the "behind" figures (T10), routes (T14) and screens (T28, T29).

## 3. Design decisions

Nothing below is visible to the owner yet. The issue and the epic's scope chose the main model: tasks are copies made when their date arrives, and editing a template affects only later dates. The planner filled in the rest as assumptions.

### 3.1 An earlier last date keeps what exists
ASSUMED: shortening a series stops new dates, but keeps the occurrences already generated, even those after the new last date. Removing them would lose ticked tasks. To be rid of them, the owner can delete the tasks or the whole series.

### 3.2 Names that differ only in case are refused
ASSUMED: this applies to template names, and to series labels within one template, as it already does to list names. Two different templates may use the same label.

### 3.3 Empty templates are allowed
ASSUMED: a template may have no sections and a section no items, because the scope sets no minimum. Its dates then have no tasks.

### 3.4 Listing order
ASSUMED: templates are listed by name ignoring case, and series in the order they were made, because no order was stated.

## 4. Technical notes

### 4.1 Risks
- **A mistyped first date.** Eight years of a daily series took 8.2 s to generate. A first date in 2000 would make the next catch-up take roughly 25 to 30 s (extrapolated), so once routes exist, the first request would seem to hang, and thousands of overdue items would appear. Deleting the series undoes it. T14 or T29 could show the number of past dates before the series is created.
- **Deleting a series is final.** It removes ticked tasks too. The scope wants a confirmation with the counts, which belongs to the screen.
- **Nothing runs catch-up yet.** Until the first task route calls it (#189), no date is generated.

### 4.2 Where generation lives
It is in `catchup.py` rather than `checklists.py`, because `checklists` uses `service`, which imports `catchup`, and the reverse would be a circular import.

### 4.3 Order of rows
Sections, items and an occurrence's tasks are numbered from 0 by `miles.tasks.ordering`, like all other rows. A new `append_all` adds many rows with one read, so a long series doesn't read its rows again for each task.

### 4.4 One refusal code replaced
`parent_not_in_list` is gone. Only checklist tasks could still raise it, and they now give `checklist_task_fixed`. No route or screen used the old code.

### 4.5 Small test gaps
No test fails if `append_all` ignores rows already in its container, because every caller passes an empty one. Two checklist tests take an `engine` argument they don't use. Checklist actions aren't in the random ordering test. None of these blocks the merge.

## 5. Anything the human should check

Nothing blocks the merge. GitHub CI passes. In the cloud session `npm run check` has two calendar test failures, because the session's proxy refuses iCloud; the same two fail on plain `main`.

## 6. Docs updated

- `docs/conventions/backend.md`: the reviewer's fixes to the refusal codes, and a new bullet on checklist templates and series.
- `docs/architecture.md`: the reviewer's fixes, and a row saying where checklist code goes.
- `docs/TODO.md`: removed three settled entries (both "For T9" ones, and the one on deleting a series), updated three, and added the past-dates, query and test-gap notes.
- `docs/TESTING_AND_EVALUATION.md`: new section 73, with its rows in the new `docs/manual-tests/checklist-series.md`.
- `docs/manual-tests/recurring-tasks.md`: row 21 now expects two queries.

## 7. Manual testing for this branch

Rows 1 to 20 need the setup block in [`docs/manual-tests/checklist-series.md`](../manual-tests/checklist-series.md), and row 21 the one in [`docs/manual-tests/recurring-tasks.md`](../manual-tests/recurring-tasks.md). Run each block once, in its own terminal, from the worktree root.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | A template is stored trimmed and in order, and listed by name whatever the case | `run $'for name in ("lab b", " Lab C ", "Lab A"): t = c.create_template(db, name, TREE)\nprint(*(r.name for r in c.list_templates(db)), sep=", ")\nfor sec in c.get_template(db, t.id).sections: print(sec.title, [(i.title, i.optional) for i in sec.items])'` | 3 lines: `Lab A, lab b, Lab C`, `Before [('Read', False), ('Skim', True)]`, `After [('Exercises', False)]` | cli | pending |
| 2 | A template is replaced as a whole. A refused replacement changes nothing | `run $'t = c.create_template(db, "Lecture", TREE)\nno(c.replace_template, db, t.id, "New", [Section("Fine"), Section(" ")])\nprint(c.get_template(db, t.id).name, len(c.get_template(db, t.id).sections))\nc.replace_template(db, t.id, "New", [Section("Only", [Item("Second"), Item("First")])])\nr = c.get_template(db, t.id)\nprint(r.name, [(q.title, [i.title for i in q.items]) for q in r.sections])'` | 3 lines: `422 validation_failed A section title needs 1 to 80 characters.`, `Lecture 2`, `New [('Only', ['Second', 'First'])]` | cli | pending |
| 3 | Empty or too long names and titles are refused | `run $'for name, tree in ((" ", []), ("n" * 81, []), ("New", [Section("s" * 81)]), ("New", [Section("Fine", [Item("i" * 201)])])): no(c.create_template, db, name, tree)\nprint(len(c.list_templates(db)))'` | 5 lines: `422 validation_failed A template name needs 1 to 80 characters.`, `422 validation_failed A template name needs 1 to 80 characters.`, `422 validation_failed A section title needs 1 to 80 characters.`, `422 validation_failed An item title needs 1 to 200 characters.`, `0` | cli | pending |
| 4 | Two templates, or two series of one template, can't differ only in case. Another template may reuse a label | `run $'t = c.create_template(db, "Lecture", TREE)\nx = series(t)\nno(c.create_template, db, "LECTURE")\nno(series, t, "MONDAY")\nu = c.create_template(db, "Lab")\nprint(series(u, "Monday").label)'` | 3 lines: `409 template_name_taken Another template already has that name.`, `409 series_label_taken Another series of this template already has that label.`, `Monday` | cli | pending |
| 5 | A template that a series uses can't be deleted. Without the series it can | `run $'t = c.create_template(db, "Lecture", TREE)\nx = series(t)\nno(c.delete_template, db, t.id)\nc.delete_series(db, x.id)\nc.delete_template(db, t.id)\nprint(len(c.list_templates(db)))'` | 2 lines: `409 template_in_use Delete the template's series first.`, `0` | cli | pending |
| 6 | A series with wrong dates or a wrong rule is refused | `run $'t = c.create_template(db, "Lecture", TREE)\nfor bad in ({"first": D(4), "last": D(3)}, {"first": D(31, 12, 1999)}, {"last": D(1, 1, 2101)}, {"unit": "week"}, {"interval": 0}): no(series, t, **bad)\nprint(len(c.list_series(db)))'` | 6 lines: `422 validation_failed A series can't end before it starts.`, `422 validation_failed A series date must be between 2000 and 2100.`, `422 validation_failed A series date must be between 2000 and 2100.`, `422 validation_failed A task repeats in days, months or years.`, `422 validation_failed A repeat interval is 1 to 999.`, `0` | cli | pending |
| 7 | A series that started in the past gets one occurrence for each date up to today, each with a copy of the template | `run $'t = c.create_template(db, "Lecture", TREE)\nx = series(t)\ncatch_up(db, D(18))\ndates(x)\nitems(D(3))\nitems(D(17))\ncount()'` | 4 lines: `03-03 03-10 03-17 \| through 2031-03-18`, `0 Before/Read open, 1 Before/Skim? open, 2 After/Exercises open`, `0 Before/Read open, 1 Before/Skim? open, 2 After/Exercises open`, `9 tasks, 3 occurrences` | cli | pending |
| 8 | Nothing is generated before the first date, or after the last one | `run $'t = c.create_template(db, "Lecture", TREE)\nx = series(t, last=D(16))\ncatch_up(db, D(2))\ndates(x)\ncatch_up(db, D(31))\ndates(x)'` | 2 lines: `\| through None`, `03-03 03-10 \| through 2031-03-16` | cli | pending |
| 9 | Running every day gives the same as running once. Running again, or with an earlier date, adds nothing | `run $'t = c.create_template(db, "Lecture", TREE)\nx = series(t)\ndb.commit()\ncatch_up(db, D(20))\ndates(x)\ndb.rollback()\nfor day in range(1, 21): catch_up(db, D(day))\ndates(x)\nfor day in (20, 5): catch_up(db, D(day))\ndates(x)\ncount()'` | 4 lines: `03-03 03-10 03-17 \| through 2031-03-20`, `03-03 03-10 03-17 \| through 2031-03-20`, `03-03 03-10 03-17 \| through 2031-03-20`, `9 tasks, 3 occurrences` | cli | pending |
| 10 | Editing a template changes only the dates generated afterwards | `run $'t = c.create_template(db, "Lecture", TREE)\nx = series(t)\ncatch_up(db, D(3))\nc.replace_template(db, t.id, "Lecture", [Section("New", [Item("Quiz")])])\ncatch_up(db, D(10))\nitems(D(3))\nitems(D(10))'` | 2 lines: `0 Before/Read open, 1 Before/Skim? open, 2 After/Exercises open`, `0 New/Quiz open` | cli | pending |
| 11 | An earlier last date keeps what was generated. A later one adds only the new dates | `run $'t = c.create_template(db, "Lecture", TREE)\nx = series(t)\ncatch_up(db, D(17))\nc.update_series(db, x.id, last_date=D(3))\ncatch_up(db, D(24))\ndates(x)\nc.update_series(db, x.id, last_date=D(31), label="Mondays")\ncatch_up(db, D(24))\ndates(x)\nprint(x.label)'` | 3 lines: `03-03 03-10 03-17 \| through 2031-03-17`, `03-03 03-10 03-17 03-24 \| through 2031-03-24`, `Mondays` | cli | pending |
| 12 | A refused change to a series changes nothing | `run $'t = c.create_template(db, "Lecture", TREE)\nx = series(t)\nno(c.update_series, db, x.id, label="New", last_date=D(2))\nno(c.update_series, db, x.id, label=" ")\nprint(x.label, x.last_date)'` | 3 lines: `422 validation_failed A series can't end before it starts.`, `422 validation_failed A series label needs 1 to 80 characters.`, `Monday 2031-03-31` | cli | pending |
| 13 | A monthly series from the 31st uses the last day of a short month, then returns to the 31st | `run $'t = c.create_template(db, "Lecture", TREE)\nx = series(t, first=D(31, 1), last=D(30, 4), unit="month", interval=1)\ncatch_up(db, D(1, 5))\ndates(x)'` | `01-31 02-28 03-31 04-30 \| through 2031-04-30` | cli | pending |
| 14 | A generated task can be edited, blocked, completed and reopened, and stays in its checklist | `run $'t = c.create_template(db, "Lecture", TREE)\nx = series(t)\ncatch_up(db, D(3))\nk, clock = task("Read"), FixedClock(D(3))\ns.update_task(db, k.id, clock=clock, title="Read twice")\ns.block_task(db, k.id, "waiting")\nprint(k.blocked_reason)\ns.complete_task(db, k.id, clock=clock)\nitems(D(3))\ns.reopen_task(db, k.id)\nitems(D(3))'` | 3 lines: `waiting`, `0 Before/Read twice done, 1 Before/Skim? open, 2 After/Exercises open`, `0 Before/Read twice open, 1 Before/Skim? open, 2 After/Exercises open` | cli | pending |
| 15 | A generated task can't be moved, repeat, have subtasks or become a subtask | `run $'t = c.create_template(db, "Lecture", TREE)\nx = series(t)\ncatch_up(db, D(3))\nk, other = task("Read"), s.create_inbox_task(db, "Other")\nno(s.move_task, db, k.id, place="inbox")\nno(s.move_task, db, k.id, place="subtask", parent_id=other.id)\nno(s.move_task, db, other.id, place="subtask", parent_id=k.id)\nno(s.create_subtask, db, k.id, "New")\nno(s.update_task, db, k.id, clock=FixedClock(D(3)), recurrence=Repeat("day", 1))'` | 5 lines: `409 checklist_task_fixed A checklist task can't be moved, repeat or have subtasks.`, `409 checklist_task_fixed A checklist task can't be moved, repeat or have subtasks.`, `409 checklist_task_fixed A checklist task can't be moved, repeat or have subtasks.`, `409 checklist_task_fixed A checklist task can't be moved, repeat or have subtasks.`, `409 checklist_task_fixed A checklist task can't be moved, repeat or have subtasks.` | cli | pending |
| 16 | Deleting a generated task closes the gap it leaves, and the task doesn't come back | `run $'t = c.create_template(db, "Lecture", TREE)\nx = series(t)\ncatch_up(db, D(3))\ns.delete_task(db, task("Skim").id)\ncatch_up(db, D(4))\nitems(D(3))'` | `0 Before/Read open, 1 After/Exercises open` | cli | pending |
| 17 | Deleting a series deletes its occurrences and tasks, ticked ones too, and reports how many. Other tasks stay | `run $'t = c.create_template(db, "Lecture", TREE)\nx = series(t)\ny = series(t, "Thursday", first=D(6))\ns.create_inbox_task(db, "Other")\ncatch_up(db, D(10))\ns.complete_task(db, task("Read").id, clock=FixedClock(D(10)))\nprint(c.delete_series(db, x.id))\ncount()\ndates(y)'` | 3 lines: `Deleted(occurrences=2, tasks=6)`, `4 tasks, 1 occurrences`, `03-06 \| through 2031-03-10` | cli | pending |
| 18 | A template without items gives occurrences without tasks | `run $'t = c.create_template(db, "Empty")\nx = series(t)\ncatch_up(db, D(3))\ndates(x)\ncount()'` | 2 lines: `03-03 \| through 2031-03-03`, `0 tasks, 1 occurrences` | cli | pending |
| 19 | A missing template or series is refused | `run $'no(c.get_template, db, 9)\nno(c.delete_series, db, 9)'` | 2 lines: `404 not_found That template no longer exists.`, `404 not_found That series no longer exists.` | cli | pending |
| 20 | Nothing is committed: a rollback undoes a catch-up | `run $'t = c.create_template(db, "Lecture", TREE)\nx = series(t)\ndb.commit()\ncatch_up(db, D(10))\ncount()\ndb.rollback()\ncount()\ndates(x)'` | 3 lines: `6 tasks, 2 occurrences`, `0 tasks, 0 occurrences`, `\| through None` | cli | pending |
| 21 | With nothing to do, catch-up runs two queries (missed occurrences and checklist series) and writes nothing | `run $'rep("a", D(9), overdue_policy="skip_to_next")\nrep("b", D(1))\ndb.commit()\nseen = []\nevent.listen(engine, "before_cursor_execute", lambda c, cur, q, p, ctx, many: seen.append(q.split()[0]))\ncatch_up(db, D(9))\nprint(seen)'` | `['SELECT', 'SELECT']` | cli | pending |

### Verification run

- Skipped (this is a cloud run; /autoship-land runs Verify on the laptop)

## 8. Ready to merge? / Suggested further changes?

Ready to merge once Verify has run the rows in §7. No changes suggested on this branch. The follow-ups are in `docs/TODO.md`.

## Cloud handoff
Issue: #187
PR: #508
Branch: feat/issue-187-checklist-templates-series
Base: main
Plan: plan/issue-187-checklist-templates-series.md
Reviewed: ab58a4f75e67d8730478fa1ea314fbc42f2c2887
Needs Verify: none
