# Remove days off, checklist reordering and the Systems link

## Source

Issue #439. No epic scope section; it changes parts of ML-38 (#121) and unlinks ML-02's pages (the read-only view is #41).

## Acceptance criteria

- The Hours page shows the four tiles and the checklist, with nothing about days off.
- With synthetic runs on Monday and Wednesday, Thursday's average is their total divided by three.
- The removed routes answer 404, and nothing in the code calls them.
- The checklist still adds, edits and removes by keyboard, and the "Before you start" dialog shows the items in the same order as the editor.
- Neither the header nor the palette lists Systems, and `/systems` still opens.
- An existing database opens with no migration and no lost checklist items.
- `docs/architecture.md`, `docs/design.md`, `docs/conventions/` and the manual tests no longer describe what was removed.
- `npm run check` passes.

From the issue's "Change" section:

- The weekly average covers every day from Monday to yesterday, today still left out. It is null only on a Monday. Its label is "Average per day".
- Zero-hour days are never skipped automatically.
- Items stay in their stored order, and a new one goes at the end.
- The shortcut help has no "Go to Systems" row either.
- The systems API and data don't change.

## Approach

- **Days off:** delete the route, service, card, client, `dayRanges.ts`, their tests and manual pages. `read_hours` counts every finished day. `useReloaded` loses `replace`, which only the card used. `reload` stays, because logging a lapse reloads the tiles. The `DayOff` model and its tests stay, so the schema and migrations are unchanged.
- **Reordering:** delete the buttons, keys, move messages, route, service function and client call. The write queue stays for add, edit and remove. `position` still sets the order.
- **404 for the removed order route:** `/{item_id}` would match the word `order` and answer 405, so the item routes take `{item_id:int}`.
- **Systems:** one optional `unlinked` field on `Section`, read by the header and by `allActions` (palette, shortcut help). Routes and section-open records still use every section.
- Out of scope as in the issue: the Home page, moving things out of Hours, deleting Systems pages, `miles.systems`.

## Assumptions

- ASSUMED: the empty `day_off` table and its model stay, and dropping them is in `docs/TODO.md` (because the issue says so: other open PRs add migrations).
- ASSUMED: the Systems pages and `/systems` stay, unlinked through one registry field (because the issue says so: a read-only view comes back, #41).
- ASSUMED: `GET /api/hours` keeps the field name `working_days`, now every finished day of the week (because renaming it isn't asked for).
- ASSUMED: days already stored in `day_off` are ignored, so a week that had one now counts it (because days off are removed, and the owner never marked any).
- ASSUMED: an item id in a URL that isn't digits, such as `-1`, is now a 404 instead of a 422 (because it is what makes the removed order route answer 404).
