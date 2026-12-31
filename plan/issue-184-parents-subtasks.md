# T6: Parents and subtasks

## Source

GitHub issue #184 (part of #6). Scope:
[`plan/epics/issue-6-tasks-core/scope.md`](epics/issue-6-tasks-core/scope.md)
§1.4 items 4 and 5, §3.2, §3.3, §3.6 ("Unit tasks", "Parents and subtasks"),
§6.4 item 14, §6.7 item 38, §7.7.

## Acceptance criteria

From the issue, word for word:

1. Scope §1.4 items 4 and 5 at service level: a parent with three subtasks keeps
   their order through a move to another list; completing its last open subtask
   marks it done; completing it directly is refused.
2. A task that loses its last subtask is a unit task again with its stored values
   intact and can be completed.
3. A row can never become its own parent or form a second level through any
   sequence of moves.
4. The property test gains subtask creation and parent changes; every parent's
   subtasks stay 0..n-1.

From the issue's description, also checked:

5. Each eligibility refusal is a `409` with its own code.
6. Completing or reopening a parent directly gives `409 parent_not_completable`;
   blocking one gives `409 parent_not_blockable`.
7. `is_unit` is computed and never stored; a parent's own due date, type, length,
   tags and block stay in storage untouched.
8. Deleting a parent deletes its subtasks and reports how many.

## Approach

All in `src/miles/tasks/service.py`. `ordering` already has `under_parent`, and no
table or revision changes.

- `create_subtask` and `create_inbox_task` share one private constructor, so both
  check fields the same way.
- `move_task` takes `place="subtask"` with a `parent_id`, and accepts a subtask
  as the row to move. A parent's subtasks follow it, because they point only at
  the parent.
- One private function sets a parent's status from its subtasks. Every function
  that adds, removes, completes or reopens a subtask calls it.
- `is_unit(session, task_id)` asks whether any row names the task as parent.
- `delete_task` returns the number of subtasks deleted with the task.

Refusal codes, checked in this order for a destination parent:

| Code | When |
|---|---|
| `task_own_parent` | The destination parent is the task itself |
| `parent_is_subtask` | The destination parent is a subtask |
| `parent_not_in_list` | The destination parent is otherwise not in the inbox or a list |
| `task_has_subtasks` | The task being moved has subtasks |

## Assumptions

- ASSUMED: a task that loses its last subtask keeps the status it had at that
  moment (because the status rule only covers a task with subtasks, and nothing
  asks for a change).
- ASSUMED: a parent that becomes done takes the latest `completed_at` of its
  subtasks, and a parent that is already done keeps its own (because this needs
  no new clock argument on `delete_task` and `move_task`, and the parent was
  finished when its last work was).
- ASSUMED: a parent's status change never clears its block (because the issue
  says the block stays in storage untouched).
- ASSUMED: `unblock_task` and `update_task` still work on a parent (because only
  completing, reopening and blocking are refused, and these are explicit edits).
- ASSUMED: the count `delete_task` returns is the subtasks only, not the task
  itself (because the issue says deleting a parent "reports how many" of its
  subtasks).
- ASSUMED: recurring and checklist rows get no refusal of their own here: as a
  parent they fall under `parent_not_in_list`, and as the moved task under the
  existing `task_not_movable` (because their codes belong to T7 and T9).
- ASSUMED: the unit count in scope §1.4 item 4 is left to the views task, and is
  checked here through `is_unit` only (because this task has no count query).
- ASSUMED: the permanent docs are not edited in this PR's build (because the
  execute skill leaves them to Summarize and Finish).
