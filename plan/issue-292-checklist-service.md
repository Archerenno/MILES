# T7: Pre-session checklist service and API

## Source
Issue #292 (epic #121). Scope `plan/epics/issue-121-focus-timer/scope.md`
§2.3, §2.5, §3.2 (`presession_item`), §3.6, NFR 5, hazards 8, 12 and 23.
Task text: `## T7` of `plan/epics/issue-121-focus-timer/tasks.md`.

## Acceptance criteria
- The five item routes of §3.6 work: list, add, change, delete and reorder. Items always come back in their display order, and a new one goes last.
- Text is trimmed and must be 1 to 200 characters. Anything else is a 422 that doesn't repeat it.
- Reorder takes every id exactly once. A missing, repeated or unknown id is refused and changes nothing.
- An unknown id gives a 404. Delete answers with a JSON object, not an empty 204.
- Item text never reaches a log, a URL or an error body. A test forces a storage failure on add and on change, and shows that the text isn't in the output.
- No item is created by code or a migration.
- Writes use the shared commit guard.
- `docs/architecture.md` lists the routes. `npm run check` passes.

## Approach
- `src/miles/timer/items.py`: the service. Trims and checks the text, and takes
  the write lock before every change reads, so two adds can't share a position
  and a reorder can't miss a concurrent add. It never commits.
- `src/miles/api/presession.py`: the routes, apart from `timer.py` so it can be
  built beside T4 to T6. As in the chat and question routes, no exception leaves
  a route: only the class name is logged.
- Reorder after the list changed: the ids no longer match the stored set, so it
  is refused with 409 and the client reloads. No version number is needed.
- Positions may have gaps after a delete; only their order matters.
- Register the router; update `docs/architecture.md`. No migration: the table
  exists.

## Assumptions
- ASSUMED: a reorder that isn't exactly the stored ids (missing, repeated, unknown or stale) is a 409 `presession_items_changed` (because one refusal covers them all and tells the client to reload)
- ASSUMED: "blank" means Unicode whitespace as `str.strip` sees it, so zero-width characters count as text (because that is Unicode's own definition)
- ASSUMED: text with a NUL character or half a surrogate pair is a 422 (because SQLite stops counting at NUL and can't store the other)
- ASSUMED: line breaks and other characters inside an item are kept as typed (because the issue only limits length and the ends)
- ASSUMED: list and reorder answer `{"items": [{"id", "text"}]}`, delete answers `{"deleted": true}`, and positions aren't returned (because the order of the list carries them)
- ASSUMED: a storage failure, a busy database included, is a 500 `internal_error` (because that is what the chat routes do)
