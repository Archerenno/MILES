# System changes: `system_change` table and draft store

## Source

Issue #422 (task T5 of epic #146). Scope:
[`plan/epics/issue-146-system-changes-by-request/scope.md`](epics/issue-146-system-changes-by-request/scope.md)
sections 2.7, 3.5, 3.6 (discard and undo rules), risks 23 and 27.

## Acceptance criteria

- Table and columns as in scope 3.5, with named checks, one new migration, and `message_id` set to null when its message is deleted.
- At most one open row (`draft`, `applying`, `undoing`), enforced by a partial unique index. Adding a second gives a clear "draft already open" result, including when two adds race.
- Adding a draft takes the caller's session, so the caller can commit it together with other rows.
- Discard is a compare-and-set from `draft`. A lost race and an unknown id are separate, named errors.
- The list returns `applied`, `undone` and `needs_check` rows, newest first, 50 per page, with `can_undo` on at most one row. Discarded rows never appear.
- `can_undo` is true only for the newest of the `applied` and `undone` rows, if it is `applied` and no row is open.
- No error or log line holds text from the row.

## Approach

- `src/miles/db/system_change.py` (new, registered in `db/models.py`): the table,
  following `db/question.py`. The open-row index is on the expression
  `status IN (...)`, as `uq_work_run_open` is, because one value per row has to
  collide across all three open statuses.
- One revision on `688671996607` (#409), the only head on `main`. The expression index
  is written by hand, because autogenerate skips it.
- `src/miles/ai/changes.py` (new): `add_draft`, `read_open`, `discard`,
  `list_changes`. All take the caller's session and none commits.
- `add_draft` is one `INSERT ... ON CONFLICT DO NOTHING`, as
  `miles.timer.days_off` does it: no read before it, so a race can't slip
  through, and no `IntegrityError` to carry private values.
- Any other storage failure becomes `ChangeStoreFailed`, raised outside the
  `except` block with only the class name, so neither the text nor the bound
  values travel with it.
- `list_changes` works out `can_undo` inside the one `SELECT` that reads the
  page, so a row opened between two queries can't make it wrong.
- Tests: `tests/test_db_system_change.py`, `tests/test_ai_changes.py`, and the
  table list in `tests/test_db_migrate.py`.

## Possible later clash

Open PRs #342 and #406 may each add a revision on an older parent.
Whichever merges later must point its `down_revision` at the head on `main`.

## Assumptions

- ASSUMED: the table also has `updated_at` (because every `MilesModel` table does).
- ASSUMED: besides the status check, the only checks are that `start_line` and `before_line_count` aren't negative and that `applying`, `applied`, `undoing` and `undone` rows have `after_sha256` and `copy_name` (because scope 3.5 and 3.6 state no other rule, and tighter ones could block T6 and T7).
- ASSUMED: discard sets `decided_at` (because discarding is the owner's decision on the draft).
- ASSUMED: "read the open one" returns whichever row is open, including `applying` or `undoing` (because the caller can read its status, and crash recovery needs to see those).
- ASSUMED: "newest" means the highest id, and the next page is asked for by id (because scope 3.6 and 3.7 say so).
