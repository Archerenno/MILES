# System changes: approve a draft with a previous-version copy and crash recovery

## Source

Issue #423 (epic #146, task T6). [Scope](epics/issue-146-system-changes-by-request/scope.md)
sections 2.4, 2.7, 3.6 and 4, risks 1 to 6, 28, 37 and 38.

## Acceptance criteria

- Follows the approve steps in scope 3.6 in order: hash check, `draft -> applying`, copy, atomic write, `applying -> applied`, activity entry.
- Only the approved line range changes; every other byte is the same.
- If the document changed, vanished or is no longer editable: `document_changed`, nothing written, still `draft`.
- An `OSError` from the copy or the write gives `document_busy` and returns the row to `draft`.
- The copy holds the exact previous bytes, is named as in scope 3.6, sits in `<private_dir>/system-history/`, and never replaces an existing file.
- A row left `applying` becomes `applied`, `draft` or `needs_check` by the file's hash. Running recovery twice is safe, and a recovered `applied` row gets its activity entry.
- Tests stop the sequence after each step and check both the file and the row.

## Approach

- `miles/ai/approval.py` (new): `approve`, `recover`, and `open_change` and
  `change_page`, which recover before reading. One process-wide lock. It is
  apart from `miles.ai.changes`, which stays free of files.
- `miles/ai/changes.py`: `get_change` and `move` (compare-and-set), so database
  errors stay inside the store as class names.
- `miles/privatefiles.py`: `create_bytes_atomic`, the same code as PR #410
  (not merged), so the two merge cleanly.
- `miles/activity/entries.py`: the `system_change_applied` kind.
- `miles/api/app.py`: recovery with the start-up sweeps.
- `docs/conventions/backend.md`: the rule for overwriting private documents.

Not here: undo and `undoing` rows (T7), routes and HTTP errors (T8).

## Assumptions

- ASSUMED: the document is read and hashed again just before the write, after
  the copy; a change there returns the row to `draft` with `document_changed`
  (because an edit saved in another program during approval must not be lost).
- ASSUMED: an `after_text` equal to `before_text`, holding a NUL, not writable
  as given, or making the document over 1 MiB is refused as `validation_failed`
  before anything changes (because each is an empty change or leaves a document
  that MILES could no longer read or check).
- ASSUMED: `after_text` is compared and stored in the store's line form, so a
  different line ending or a missing final one is not an owner edit (because the
  written bytes are the same).
- ASSUMED: `owner_edited` stays true once set, also after a failed approval
  (because the first draft is no longer stored to compare with).
- ASSUMED: a row returned to `draft` has `after_sha256` and `copy_name` cleared;
  a copy already made stays on disk (because MILES never deletes copies).
- ASSUMED: `needs_check` sets `decided_at` (because the list shows the row and
  it is final).
- ASSUMED: a `system-history` folder that is a link or junction, or fails
  `check_private_dir`, gives `document_busy` (because a copy must not land
  anywhere else).
- ASSUMED: `open_change` and `change_page` are how routes (T8) read, so recovery
  runs before each list and open-draft read (because no route exists yet).
