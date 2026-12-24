# PR #319: Pre-session checklist service and API

Issue #292 (T7 of epic #121). Plan: `plan/issue-292-checklist-service.md`.

## 1. Criticality
Criticality: med

- Technical risk: med. This is a normal new feature in modules of its own. A mistake could misplace, refuse or lose a short checklist item, which the owner can type again. The database table already existed, no migration is included, and no screen writes real items yet, so reverting the PR would put things right. The other risk is private item text reaching a log; the log stays on this computer, and tests force the failures that could cause it (§4.1).
- Design decisions: low. No screen uses the routes yet, so nothing changes for the owner (§3).
- Considered higher: high, because deletes remove the owner's text and the text is private. It didn't apply: only an explicit request deletes an item, no real items exist yet, and nothing here sends text outside the computer.
- Criteria resting only on testing-table rows: 10

## 2. What was built

### 2.1 Keeping the owner's checklist
Before a work block starts, MILES will show the owner a short list of their own reminders. Until now there was a table for these items but no way to fill or read it. This PR adds the service that lists, adds, changes, deletes and reorders them (`src/miles/timer/items.py`).

A new item always goes last, even after earlier ones were deleted. Changing an item keeps its place. Text is trimmed and must be 1 to 200 characters. MILES never creates an item itself.

Each change reserves the database before it reads. Two adds at the same moment therefore can't get the same place, and a reorder can't overlook an item that was just added.

### 2.2 Five routes under `/api/presession-items`
The screens reach the service through these routes (`src/miles/api/presession.py`), listed in `docs/architecture.md`. A reorder sends every item's id once, in the new order. If the ids don't match what is stored, for example because the list changed in another window, it is refused, nothing changes, and the screen is told to load the list again.

### 2.3 Compared with the plan
Built as planned, with no divergence. It took one review round. Deliberately broken code got past the tests twice. One test was strengthened (the place of a new item after a delete) and one added (every write uses the shared commit guard).

## 3. Design decisions
None yet for the owner: the checklist first appears with the dialog (#295) and the editor (#298). The planner's `ASSUMED:` choices below fill in details that those screens will show:

- 3.1 A reorder that isn't exactly the stored ids (missing, repeated, unknown or stale) is a 409 `presession_items_changed`. One refusal covers every case and tells the screen to reload.
- 3.2 "Blank" means Unicode whitespace as Python's `str.strip` sees it, so an item made only of zero-width characters counts as text and would look empty.
- 3.3 Text with a NUL character or half a surrogate pair (a broken emoji) is a 422, because the database can't store or measure it properly.
- 3.4 Line breaks and other characters inside an item are kept as typed.
- 3.5 The list and the reorder answer `{"items": [{"id", "text"}]}`, delete answers `{"deleted": true}`, and positions aren't returned because the order of the list carries them.
- 3.6 A storage failure, a busy database included, is a 500 `internal_error`, as in the chat routes.

## 4. Technical notes

- 4.1 **Private text.** Text travels only in request and answer bodies. Every route turns any exception into a fixed answer and logs only the name of the error class, because a database error can hold the text. A new route in this module needs the same decorator; if it were forgotten, a failure could write the owner's words to the log. A test checks that every route is covered.
- 4.2 **Ids outside the valid range.** An id below 1 or above 2^63 - 1 is a 422, not a 404, as in the chat and question routes. The reviewer noted this as not blocking. A screen only sends ids it was given, so the owner wouldn't meet it.
- 4.3 **Gaps in positions.** Deleting leaves a gap in the stored positions. Only their order matters, and the next reorder closes the gaps.
- 4.4 **Separate module.** The routes aren't in `timer.py`, so that this task could be built beside its sibling tasks.

## 5. Check before merging
Nothing needs a decision. CI passed on the last code commit. `npm run check` passed before two later commits that changed only tests.

## 6. Docs updated
- `docs/conventions/backend.md`: a "Pre-session checklist" rule, which keeps the plan's assumptions for the tasks that build the screens.
- `docs/manual-tests/presession-checklist-routes.md`: new, the table below with its setup.
- `docs/architecture.md`: already updated by the implementation; no further change.

## 7. Manual testing for this branch

Run the setup block in `docs/manual-tests/presession-checklist-routes.md` first. The rows use its helper commands.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | A new database has no items; added ones are listed in order, the newest last, and survive a restart | `. "$TEMP/miles-pr319/env.sh"; start; list; add Water; add Phone; stop; again; list; stop` | `{"items":[]} 200`, `{"id":1,"text":"Water"} 200`, `{"id":2,"text":"Phone"} 200`, `{"items":[{"id":1,"text":"Water"},{"id":2,"text":"Phone"}]} 200` | cli | ✅ auto: empty list, ids 1 and 2, both listed in order after restart, all 200 |
| 2 | Changing an item trims the new text and keeps its place | `. "$TEMP/miles-pr319/env.sh"; start; add Water; add Phone; change 1 "  Tea \u00a0"; list; stop` | The last two lines are `{"id":1,"text":"Tea"} 200` and `{"items":[{"id":1,"text":"Tea"},{"id":2,"text":"Phone"}]} 200` | cli | ✅ auto: last two lines returned "Tea" trimmed, still first, 200 |
| 3 | A reorder sets the order, and an item added later still goes last | `. "$TEMP/miles-pr319/env.sh"; start; add A; add B; add C; order 3,1,2; add D; list; stop` | After the three adds: `{"items":[{"id":3,"text":"C"},{"id":1,"text":"A"},{"id":2,"text":"B"}]} 200`, `{"id":4,"text":"D"} 200`, then the list in the order `C`, `A`, `B`, `D` with `200` | cli | ✅ auto: reorder gave C, A, B; D added as id 4 and listed last, all 200 |
| 4 | A reorder with a missing, repeated or unknown id is refused and changes nothing | `. "$TEMP/miles-pr319/env.sh"; start; add A; add B; for o in 2 2,2 2,1,1 2,1,99; do order $o; done; list; stop` | After the two adds, four times `{"detail":"The list has changed. Load it again.","code":"presession_items_changed"} 409`, then `{"items":[{"id":1,"text":"A"},{"id":2,"text":"B"}]} 200` | cli | ✅ auto: four 409 presession_items_changed, list still A, B |
| 5 | Delete answers with JSON, and an id that is gone is a 404 | `. "$TEMP/miles-pr319/env.sh"; start; add A; remove 1; remove 1; change 1 B; list; stop` | `{"id":1,"text":"A"} 200`, `{"deleted":true} 200`, twice `{"detail":"No item has this id.","code":"not_found"} 404`, `{"items":[]} 200` | cli | ✅ auto: 200, deleted true, two 404 not_found, empty list |
| 6 | Text of 200 characters is accepted; blank, longer and broken text is refused without repeating it | `. "$TEMP/miles-pr319/env.sh"; start; L=$(printf 'Q%.0s' $(seq 200)); add $L \| grep -o "200$"; add "\u00a0 "; add Q$L; add "QQQ\u0000Q"; list \| grep -o '"id"' \| wc -l; stop` | `200`, then three `422` answers with the types `item_empty`, `item_too_long` and `broken_character`, none containing `QQ`; then `1` | cli | ✅ auto: 200, then 422 item_empty, item_too_long, broken_character without QQ, count 1 |
| 7 | Item text isn't in the app's log | `. "$TEMP/miles-pr319/env.sh"; start; add ZQmarker; change 1 ZQother; add "ZQ\u0000"; stop; grep -c "presession-items" "$T/app.log"; grep -c ZQ "$T/app.log"` | A `200`, a `200` and a `422` answer, then `3`, then `0` | cli | ✅ auto: 200, 200, 422, then 3 and 0 |
| 8 | A storage failure on add and on change is a fixed 500, and the text is in neither the answer nor the log | `. "$TEMP/miles-pr319/env.sh"; start; add Water; .venv/Scripts/python -c "import os, sqlite3; c = sqlite3.connect(os.environ['MILES_DB_PATH']); [c.execute(f\"CREATE TRIGGER f{e} BEFORE {e} ON presession_item BEGIN SELECT RAISE(ABORT, 'forced'); END\") for e in ('INSERT', 'DELETE')]; c.execute(\"CREATE TRIGGER fu BEFORE UPDATE OF text ON presession_item BEGIN SELECT RAISE(ABORT, 'forced'); END\"); c.commit()"; add ZQmarker; change 1 ZQmarker; list; stop; grep -o "[a-z_]* failed: .*" "$T/app.log"; grep -c ZQ "$T/app.log"` | `{"id":1,"text":"Water"} 200`, twice `{"detail":"Something went wrong. Try again.","code":"internal_error"} 500`, `{"items":[{"id":1,"text":"Water"}]} 200`, `post_item failed: IntegrityError`, `patch_item failed: IntegrityError`, `0` | cli | ✅ auto: two 500 internal_error, list still Water, post_item and patch_item failed: IntegrityError, 0 ZQ |
| 9 | Changes that meet each other wait or are refused, a failed commit leaves no lock, and every write uses the commit guard | `uv run pytest -q tests/test_api_presession.py -k "at_once or meets or failed_commit or commit_guard"` | The last line contains `passed` and no `failed` or `error` | cli | ✅ auto: 8 passed, 45 deselected |
| 10 | The architecture page lists the five routes | `grep -oE "(GET\|POST\|PATCH\|DELETE) /api/presession-items(/order\|/\{id\})?" docs/architecture.md` | `GET /api/presession-items`, `POST /api/presession-items`, `PATCH /api/presession-items/{id}`, `DELETE /api/presession-items/{id}` and `POST /api/presession-items/order` | cli | ✅ auto: all five routes printed |

### Verification run
- Commit: 33ac434 · Date: 2026-12-24 · Result: PASS
- ✅ 10 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Ready to merge? / Suggested further changes?
Ready to merge once Verify has passed the table. No further changes suggested.

## Cloud handoff
Issue: #292
PR: #319
Branch: feat/issue-292-checklist-service
Base: main
Plan: plan/issue-292-checklist-service.md
Reviewed: fc71eca6417554a548b2cccdc578911514687036
Needs Verify: none
