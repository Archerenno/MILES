# T4: Ordering and the task service core

## Source

Issue #182 (epic #6, task T4). Scope: [`plan/epics/issue-6-tasks-core/scope.md`](epics/issue-6-tasks-core/scope.md) §2.2, §3.2, §3.3, §3.6 ("Creating", "Places", "Deleting and undoing"), §6.2 and §7.4.

## Acceptance criteria

From the issue:

1. Scope §1.4 item 2 passes at service level: a task moved before the second of three list tasks is second, and both containers are dense.
2. A property-style test applies a long random sequence of creates, moves, triages and deletions and checks 0..n-1 in every container after each step. Later tasks extend it.
3. A container given a gap or duplicate by hand is repaired by the next change to it.
4. A move writes only the rows whose position changed.

From the issue's description:

5. A `before_id` outside the destination gives `409 stale_order` and changes nothing.
6. A list with an open task in it can't be deleted (`409 list_not_empty`). Deleting a list removes its done tasks and reports how many.
7. `create_inbox_task` appends to the inbox, and a due date without a type is `soft`.
8. Service functions never commit.
9. No code in `src/` outside `ordering` assigns `position`.

## Approach

- `src/miles/tasks/ordering.py`: a `Container` is a table model plus the column values that every member has (the lists; the inbox; one list; later a parent, a template, a section, an occurrence). Those values both select the members and are written to a row that joins, so parents and checklist rows reuse `append`, `remove` and `move` as they are. The values are set together with the position, because the `CHECK`s tie them to each other. All refusals happen before the first change.
- `src/miles/tasks/service.py`: one function per action, taking a `Session`. Functions flush (so a new row has its id) and leave the commit to the caller. Refusals are `TaskError`.
- Guard test `tests/test_tasks_position_guard.py`: an AST scan of `src/` for writes to `position`.
- `tests/conftest.py`: a `task_session` fixture and a factory that builds synthetic lists and tasks through the service.
- No schema change, revision, route, setting or dependency. No clock use: nothing here depends on the date.

Manual steps and keyboard use: none, this task has no UI.

## Assumptions

- ASSUMED: title and name trimming, lengths, choices and ranges are enforced in `miles.tasks.service`, and request models added by the route tasks repeat them to name the field (because table models don't validate, and later epics call the service without HTTP).
- ASSUMED: a value the service refuses is `422 validation_failed` with a fixed sentence (because that is the scope's code for a rejected request).
- ASSUMED: a list name already in use, ignoring case, is `409 list_name_taken`; an unknown id is `404 not_found` (because the scope names no code for the first).
- ASSUMED: a deadline type sent without a due date is refused, not silently dropped (because the type is set exactly when the date is).
- ASSUMED: notes are stored as typed, without trimming (because the scope asks for trimming of titles and names only).
- ASSUMED: `move_task` refuses a task that isn't in the inbox or a list with `409 task_not_movable` (because moving subtasks, recurring and checklist tasks belongs to T6, T7 and T9, which give their own codes).
- ASSUMED: `before_id` naming the moved row itself, within its own container, leaves it where it is (because the id is in the destination, so the view wasn't stale).
- ASSUMED: renumbering an occurrence's link rows when a generated task is deleted belongs to T9 (because no generated task can exist before it).
- ASSUMED: the position guard exempts `miles/timer/items.py` (because it orders the pre-session checklist, a separate table that predates this rule).
