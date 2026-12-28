# Task service: edit fields, tags, complete and reopen, block and unblock (#183)

## Source

Issue #183 (task T5 of epic #6). [Scope](epics/issue-6-tasks-core/scope.md) §3.2 (`task`, `tag`, `task_tag`), §3.3 point 3, §3.6 and §7.7.

## Acceptance criteria

From the issue, word for word:

1. A done task reopened is at its old position, and the container is still dense.
2. Blocking with `unavailable` on a task without that tag is refused with its own code; so is an unknown reason.
3. Removing the last use of a tag deletes the tag row, including when the task itself is deleted. The `RESTRICT` on `blocked_tag_id` never surfaces as a database error.
4. The property test from T4 gains completions, reopens and tag changes.

Added from the issue's description:

5. `update_task` changes title, notes, `due_date`, `deadline_type` and `rough_minutes`. A due date without a type stores `soft`; clearing the date clears the type. Dates lie between 2000-01-01 and 2100-12-31.
6. A list of tag names replaces the task's set. Names are trimmed and stored in lower case; an unknown name is created. `create_inbox_task` accepts tags too.
7. Completing and reopening a task that isn't recurring change `status` and `completed_at` (from the clock) together; completing a done task changes nothing.
8. Blocking with `unavailable`, `purchase` or `waiting`, and unblocking, change nothing else. Completing a blocked task clears the block, and so does taking the named tag off the task.
9. `npm run check` passes.

## Approach

- All in `miles.tasks.service`. No new revision, no new dependency, no position written.
- `update_task` takes keyword arguments; one left out is unchanged, and `None` clears it, so a `PATCH` route can pass only the fields sent. Every field is checked before any is changed.
- Tags are cleaned up by one helper that deletes every tag with no `task_tag` row. It covers cascaded subtasks in `delete_task` and `delete_list` without listing them. It runs only after the task rows are changed or deleted and flushed, so `blocked_tag_id` never points at a tag being deleted.
- The clock is passed to `complete_task`, as the only function that needs "now".
- Property test: completions, reopens, tag changes, blocks and unblocks, with the model also checking status, tags, block and that no tag is unused.

## Assumptions

- ASSUMED: changing only the date of a task keeps its deadline type, and `deadline_type=None` on a dated task stores `soft` (because a `PATCH` changes only what is sent, and a dated task must have a type).
- ASSUMED: `None` clears notes to an empty string and tags to none, and a `None` title is refused (because a title is required).
- ASSUMED: clearing a recurring task's due date is refused with 409 `recurring_needs_due_date` (because the database requires one). Restarting the schedule on a date change is left to T7.
- ASSUMED: completing or reopening a recurring task is refused with 409 `task_recurring` (because T7 delivers that, and marking it done here would corrupt its schedule).
- ASSUMED: blocking a done task is refused with 409 `task_done` (because completing clears a block, so a done task is never blocked).
- ASSUMED: blocking a blocked task replaces the block, and unblocking or reopening a task that has nothing to undo changes nothing.
- ASSUMED: the codes are 409 `tag_not_on_task` and 422 `unknown_blocked_reason`; `unavailable` without a tag, or a tag with another reason, is 422 `validation_failed` (because a value the service can't use is refused, not dropped).
- ASSUMED: parents are not refused completion or blocking here (because the issue gives the parent rules to T6).
