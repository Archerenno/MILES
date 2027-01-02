# T9: Checklist templates and series

## Source
Issue #187 (epic #6). [Scope](epics/issue-6-tasks-core/scope.md) §3.2 (checklist tables), §3.3 ("Containers"), §3.4, §3.7, §6.4 items 18 to 20, §6.7 items 36 and 40, §7.9. Depends on #185 (merged).

## Acceptance criteria
From the issue, word for word:
- A series generates one occurrence per date up to today exactly once, including all earlier dates when `first_date` is in the past, and none after `last_date`.
- Generation is deterministic, idempotent and forward only, like T7's half.
- Editing a template changes only occurrences generated afterwards.
- Sections, items and link rows are dense from 0 and written through `ordering`.

From the issue's description (added as criteria):
- Templates can be created, read, listed, replaced as a whole and deleted; deleting one that a series uses gives `409 template_in_use`.
- Series can be created (label unique within the template), listed, read, have `label` and `last_date` changed, and be deleted with their occurrences and tasks, reporting the counts.
- A generated task can be completed, reopened, blocked, edited and deleted; moving it, making it recurring, giving it subtasks or making it a subtask gives `409 checklist_task_fixed`.

## Approach
- `tasks/checklists.py`: templates and series. Takes a `Session`, flushes, never commits; checks everything before changing anything.
- `tasks/catchup.py`: generation lives here, not in `checklists.py`, because `checklists` uses `service`, which imports `catchup`.
- `tasks/ordering.py`: containers for sections, items and link rows, and `append_all` so an occurrence's links are added with one read.
- `tasks/service.py`: one `checklist_task_fixed` refusal for moves and subtasks; deleting a generated task closes the gap in its link rows; shared helpers (`trimmed`, `invalid`, `check_repeat`, `delete_generated_tasks`) become public.
- No revision, route, screen or dependency. Cancelling, the grouped detail and "behind" are T10.

## Assumptions
- ASSUMED: shortening `last_date` keeps occurrences already generated, and `generated_through` never goes back (because generation is forward only and removing ticked tasks would lose data).
- ASSUMED: template names, and series labels within a template, are refused when they differ only in case (`409 template_name_taken`, `409 series_label_taken`), as list names are (because two that look the same can't be told apart).
- ASSUMED: a template may have no sections and a section no items (because the scope sets no minimum); its occurrences then have no tasks.
- ASSUMED: templates are listed by name ignoring case and series in the order they were made (because no order is stated).
- ASSUMED: the series catch-up query reads the whole `checklist_series` table (because it has no index that fits, the task allows no revision, and one user has few series).
