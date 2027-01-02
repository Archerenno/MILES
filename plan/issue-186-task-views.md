# Plan: task views (ML-05 T8)

## Source

Issue #186. Scope `plan/epics/issue-6-tasks-core/scope.md`: §2.7, §3.6 ("Unit tasks", parent rule 3), §3.8, §6.7 items 38, 39 and 41, and §7.8.

## Acceptance criteria

From the issue:

1. Scope §1.4 items 4 (unit count 3, not 4), 6 (a blocked task keeps its place and is reported blocked) and 7 (nothing from named lists or checklist places in the due view) pass with a fixed `today`.
2. A parent's own stored due date is ignored while it has subtasks.
3. Each filter and sort has a test, including their combination.

Added from the issue's description and constraints:

4. Inbox and one list give top-level tasks in position order with their subtasks nested in order.
5. Recurring tasks come by `due_date`, then `id`.
6. The due view holds open top-level inbox tasks and recurring tasks with an effective due date on or before today, by that date then `id`, each with its `source`. Blocked and `low_gears` items are included.
7. Unit tasks of a list come in waterfall order, open only, each with blocked state, due date, type, length and tags.
8. Overview gives the inbox's open count, the due count, the recurring count and each list with `open_count` and `open_unit_count`. Every tag name can be read.
9. Nothing with `place = checklist` appears in any view or count.
10. Queries never write or read the time, and never run one query per row.

Added from review:

11. A done task is never reported or matched as blocked, even if a block is still stored, and neither is a parent (scope §3.6 rule 3). `blocked_reason` and `blocked_tag` stay as stored.

## Approach

- New `src/miles/tasks/queries.py`, with frozen dataclasses as results, so a route and #7 get data that isn't tied to a session.
- One `TaskView` type serves every view. Its `is_unit` and `effective_due_date` are computed from its subtasks, so a parent's stored date can't leak into a sort or the due view (risk 38). The stored values stay readable, because the UI shows them muted.
- One loader reads the tasks, their subtasks and their tags in three queries, whatever the row count. Filters and sorts then run in Python on the top-level rows, which keeps the parent rules in one place. There is no paging, so every row is read anyway.
- The overview builds its counts with the same code as the due view and the unit tasks, so the numbers can't disagree with the views.
- Refusals are `TaskError`, as in the service: an unknown list is 404, an unknown status or sort is 422.
- Tests in `tests/test_tasks_queries.py`. `tests/test_tasks_imports.py` also imports the new module.

## Assumptions

ASSUMED: the due sort uses a parent's effective due date (the earliest among its open subtasks), and a parent with no dated open subtask is undated (because its stored date is ignored while it has subtasks).

ASSUMED: "any subtask" in the tag and blocked filters includes done subtasks, and `blocked=false` matches a parent with any subtask that isn't blocked (because that is the literal reading of scope §3.8).

ASSUMED: ties in the due and title sorts keep manual order, tasks created at the same instant come highest `id` first, and the title sort ignores case (because the issue gives no tie rule).

ASSUMED: the filters and sorts never reorder or drop subtasks (because they apply to top-level rows only).

ASSUMED: `open_count` and the inbox's open count are open top-level tasks, and the recurring count is every recurring task (because a parent is one row in a view, and recurring tasks are always open).

ASSUMED: the tag filter is trimmed and lower-cased like a stored tag, and a tag no task has matches nothing (because tags are stored in lower case).
