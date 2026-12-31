# Issue #185: recurring tasks and catch-up for missed occurrences (ML-05 T7)

## Source

Issue #185 (epic #6). `plan/epics/issue-6-tasks-core/scope.md` §3.2 (`task` recurrence
columns, `task_occurrence`), §3.4, §3.5, §3.6 ("Places", "What is stored for #7"), §6.3,
§6.7 items 35 to 37, §7.6. The owner's decision of 2026-12-19 in the issue body replaces
the issue comment of 2026-12-18.

## Acceptance criteria

1. Every completion and catch-up row of the §3.5 table passes with a fixed clock.
2. Catch-up is deterministic (once on day 10 equals every day from 1 to 10, including
   `closed_on`), idempotent, forward only, and runs two indexed queries when there is
   nothing to do.
3. Making a task recurring without a due date, and clearing the due date of a recurring
   task, are both refused and change nothing.
4. Scope §1.4 items 9 and 10 pass at service level.

Added from "Delivers" and "Constraints":

5. A rule can be set, changed and removed, with the places, positions and anchor the
   issue describes. Only `ordering` writes positions.
6. `overdue_policy` and `overdue_gear_max` are stored and checked.
7. Completing and reopening an occurrence behave as the issue describes.
8. A recurring task can't be moved to a list, become a subtask or get subtasks, each with
   its own `409` code.

## Approach

- `tasks/service.py`: `update_task` takes `recurrence` (a `Repeat(unit, interval)` or
  `None`), `overdue_policy`, `overdue_gear_max` and a required `clock`, so the date and
  the rule can be set in one checked request. The clock is needed for the one-task
  catch-up. `complete_task` takes `occurrence_due`; `reopen_task` handles occurrences.
- `tasks/ordering.py`: a row leaves its container without being deleted (`detach`), and
  `append` takes the other column values. Both set the new values after reading the
  container, because the table's `CHECK`s refuse a half-changed row.
- `tasks/catchup.py`: `catch_up` and the one-task step `close_missed`.
- The anchor moves only when the due date or rule really changes, so saving an unchanged
  field doesn't turn "monthly on the 31st" into "monthly on the 28th".
- A date can already have an occurrence row (the owner moved the due date back).
  Completing it replaces the row; catch-up keeps the row and moves on.
- Reopening re-anchors only if the restored date is no longer on the schedule.

## Assumptions

- ASSUMED: this half of catch-up runs one indexed query when there is nothing to do, and
  T9's series query makes two (because scope §3.4 counts both halves, and a second query
  now would have nothing to read).
- ASSUMED: a subtask, a parent, a done task and a checklist task are refused a repeat rule
  (because a subtask can't recur, and a recurring task is never done).
- ASSUMED: a recurring task can't be moved back to the inbox with a move; removing its
  rule does that (because the issue gives that as the way out).
- ASSUMED: an overdue setting sent for a task that doesn't repeat is refused, and leaving
  `low_gears` drops the gear level (because the two are set exactly with their owner).
- ASSUMED: `low_gears` without a level is refused (because a level is never filled in).
- ASSUMED: completing with `occurrence_due` on a task that no longer repeats is refused as
  stale (because the client's view is out of date).
- ASSUMED: completing is refused if no later date exists up to 2100 (because the task must
  keep a due date on its schedule).
- ASSUMED: closing a missed occurrence keeps the task's block (because only completing is
  said to clear it).
- ASSUMED: reopening doesn't run catch-up itself (because it would close the reopened
  occurrence at once; the next request's catch-up still applies the setting).
- ASSUMED: removing a rule keeps the occurrence rows (because they are the record of what
  was done and missed).
