# PR #361: primitive API and rotations

Issue #113, task T5 of the Systems framework epic (#3). Plan: `plan/issue-113-primitive-api-rotation.md`. Reviewed in one round and approved, with three non-blocking notes (§4.2).

## 1. Criticality
Criticality: med

- Technical risk: med. The change spans several modules, alters the error handling that every route shares (§4.1), and has one documentation deliverable that no automated test covers (row 18). If the code were wrong, an edit could overwrite a newer one or give the turn to the wrong item, or a form could mark the wrong field. Reverting the PR would put things right: no screen uses these routes, no real data is stored through them yet, and the database layout is unchanged.
- Design decisions: low. The owner can't see or use a rotation yet (§3).
- Considered higher: technical high, because this fixes the format in which the owner's rules will be stored. It holds no real data today and carries a format version, so it doesn't apply. Design med or high, because rules inside a system are a core concept. But nothing can move a turn yet and there is no screen; the task where it first works end to end is the one to read about.
- Criteria resting only on testing-table rows: 18

## 2. What was built

### 2.1 Rules inside a system
A system was only a name and a description. It can now hold **primitives**, the structured rules that make it work. One can be added to a system or sub-system, read, edited, archived and unarchived, and opening a system lists its primitives. Nothing can be deleted. The routes are in `src/miles/api/systems.py` and the logic in `src/miles/systems/service.py`.

### 2.2 The first kind: rotation
A rotation is a list of items that take turns. MILES remembers whose turn it is and works out which item is next, skipping any marked unavailable. Moving the turn on (advance and skip) is the next task, T6.

The hard part is editing the list while someone has the turn. The turn is stored by the item's id, not its position, so reordering doesn't change it. If that item is removed, the turn passes to the item that came after it. The rules are in `src/miles/systems/rotation.py`.

### 2.3 Strict checking
Later code will act on these definitions without asking an AI, so a vague or mistyped one must never be stored. A definition with an unknown field, a repeated item id, a wrong type or an unknown format version is refused as a whole, and the answer points to the exact place, so a form can mark it. The shared rules are in `src/miles/systems/definitions.py`, ready for the other ten kinds.

### 2.4 Edits that collide
As with systems, a save names the version it was based on, and an outdated save is refused. A primitive has a second counter for its state, so that a turn moving on doesn't spoil an edit that is open in a form.

### 2.5 Stored data that can't be read
If a stored primitive has a format MILES doesn't know, or a turn that points to no item, MILES answers with a fixed error instead of guessing. The error doesn't show the content, which is personal.

### 2.6 Compared with the plan
Built as planned, with one addition: the shared error-path code in `src/miles/api/errors.py` also changed (§4.1).

## 3. Design decisions
None that the owner experiences today. The issue and epic scope chose the main rules in §2. The planner settled these details, each an `ASSUMED:`, which will show once there are screens:

1. **Replacing every item restarts the turn** at the first new item.
2. **Every field must be sent**, including whether an item is available. There is no hidden default.
3. **A primitive can be unarchived inside an archived system**, but stays hidden until the system is unarchived too.
4. **An archived system lists no primitives** unless archived things are asked for, the same as for its sub-systems.
5. **A primitive can't change its kind.** An edit that tries is refused with its own code, `wrong_kind`.
6. **Labels are trimmed and longer texts kept as typed.** Both refuse a broken (NUL) character.
7. **A turn that points to no item counts as damaged data**, and so does no turn at all while there are items (§2.5).
8. **The state counter rises only when an edit really changes the state.**
9. **The format version must be exactly the number 1.** `true` and `1.0` are refused.

## 4. Technical notes

### 4.1 Shared error paths
An error's path must not contain the internal name of the kind. The code that removes it was confused when a client sent an extra field called `rotation`, and gave a wrong path. It now also compares with the object's `kind`. Every route uses this code, so a mistake would make a form mark the wrong field, or none. Tests cover the new case (row 10), and the convention is recorded.

### 4.2 Risks and gaps
- **One unreadable primitive blocks its whole system.** Opening that system fails, and no route can repair the primitive. This follows the plan and can happen only if the database is changed outside MILES or by a newer version.
- **Text that isn't JSON at all** in a stored definition probably gives a general error instead of the specific one (reviewer, from reading the code only).
- **One test proves less than its name says.** It would pass without the second check on the state version. The owner wouldn't notice: MILES takes the database's write lock first, so the state can't change in between (reviewer).
- **A later kind that stores a date in its state** must convert the stored text itself (reviewer).

All four are in `docs/TODO.md`.

### 4.3 Adding the next kind
A new kind needs one module, one registry entry and one union member, and no database change. The steps are in `docs/systems-framework.md`. There are no new dependencies, settings or migrations.

## 5. What to check before merging
- The manual testing table hasn't been run (§7).
- Row 18 is the only check of the documentation deliverable.
- If you disagree with a detail in §3, now is the cheapest time to change it, before screens and more kinds build on it.

## 6. Docs updated
- `docs/architecture.md`: the systems row now names primitives (the reviewer's wording).
- `docs/systems-framework.md`: a turn that points to no item counts as unreadable data. The execution stage wrote the rest.
- `docs/conventions/backend.md`: how the kind's name is removed from error paths, and what that asks of new kinds.
- `docs/TODO.md`: the four gaps in §4.2.
- `docs/manual-tests/primitives-routes.md`: new, the table in §7.
- `docs/manual-tests/systems-routes.md`: row 22 expects 13 routes instead of 8.

## 7. Manual testing for this branch
First follow the setup in [`docs/manual-tests/primitives-routes.md`](../manual-tests/primitives-routes.md): it starts the app on a temporary database and defines `api`, `rot` and `edit`. Run the rows in order, once each. Where a command shows `\|`, type a plain `|`.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | A rotation is created, with its name trimmed and its first item's turn | `api POST systems '{"name":"Sample household"}'; api POST systems/1/primitives "{\"name\":\"  Sample rotation  \",\"definition\":$(rot 'a b c')}"` | Two lines with status 201. The second has `"id":1`, `"system_id":1`, `"kind":"rotation"`, `"name":"Sample rotation"`, `"notes":""`, `"state":{"cursor_item_id":"a"}`, `"derived":{"next_item_id":"a"}`, `"definition_version":1` and `"state_version":1` | cli | pending |
| 2 | An unavailable first item keeps the turn, but isn't next | `api POST systems/1/primitives "{\"name\":\"Second\",\"definition\":$(rot 'a b' \| sed 's/true/false/')}"` | Status 201, with `"id":2`, `"state":{"cursor_item_id":"a"}` and `"derived":{"next_item_id":"b"}` | cli | pending |
| 3 | A rotation can be empty | `api POST systems/1/primitives "{\"name\":\"Third\",\"definition\":$(rot '')}"` | Status 201, with `"id":3`, `"items":[]`, `"state":{"cursor_item_id":null}` and `"derived":{"next_item_id":null}` | cli | pending |
| 4 | A primitive is read alone and in its system's list | `api GET primitives/1; api GET systems/1` | Status 200 with `Sample rotation`; then status 200 with ids 1, 2 and 3 in that order in `primitives` | cli | pending |
| 5 | Moving items keeps the turn on the same item | `edit 1 1 "$(rot 'c b a')"` | Status 200, with `"name":"Renamed"`, `"state":{"cursor_item_id":"a"}`, `"definition_version":2` and `"state_version":1` | cli | pending |
| 6 | Removing the item whose turn it is passes the turn to the next one in the old order, wrapping | `edit 1 2 "$(rot 'b c')"` | Status 200, with `"state":{"cursor_item_id":"c"}` (not `b`), `"definition_version":3` and `"state_version":2` | cli | pending |
| 7 | Replacing or removing every item, then adding some, restarts the turn | `edit 1 3 "$(rot 'd e')"; edit 1 4 "$(rot '')"; edit 1 5 "$(rot 'b c')"` | Three lines with status 200. `cursor_item_id` is `"d"`, then `null`, then `"b"`. The last has `"definition_version":6` and `"state_version":5` | cli | pending |
| 8 | An edit based on an old version is refused | `edit 1 1 "$(rot 'x')"; api GET primitives/1` | `{"detail":"This changed elsewhere. Load it again.","code":"stale_write"} 409`, then items `b` and `c` with `"definition_version":6` | cli | pending |
| 9 | An invalid definition is refused, with a path to the problem, and not stored | `for d in "$(rot 'a' \| sed 's/"items"/"extra":1,"items"/')" "$(rot 'a a')" "$(rot 'a' \| sed 's/true/1/')" "$(rot 'a' \| sed 's/_version":1/_version":2/')"; do api POST systems/1/primitives "{\"name\":\"Bad\",\"definition\":$d}"; done; api GET systems/1` | Four lines with `"code":"validation_failed"` and status 422. Their `loc` and `type` are `["definition","extra"]` with `extra_forbidden`, `["definition","items",1,"id"]` with `duplicate_id`, `["definition","items",0,"available"]` with `bool_type`, and `["definition","schema_version"]` with `less_than_equal`. The last line still lists only ids 1, 2 and 3 | cli | pending |
| 10 | A field named like the kind doesn't confuse the path | `api POST systems/1/primitives '{"name":"Bad","definition":{"kind":"rotation","schema_version":1,"rotation":{"items":[]}}}'` | Status 422 with two problems: `"loc":["definition","items"]` and `"loc":["definition","rotation"]` | cli | pending |
| 11 | An archived primitive is hidden and refuses edits until it's unarchived | `api POST primitives/2/archive '{"expected_definition_version":1}'; edit 2 2 "$(rot 'a')"; api GET systems/1; api GET 'systems/1?include_archived=true'; api POST primitives/2/unarchive '{"expected_definition_version":2}'` | Status 200 with a time in the primitive's `archived_at`; `{"detail":"This primitive or its system is archived.","code":"archived"} 409`; a list with ids 1 and 3; a list with ids 1, 2 and 3; then status 200 with `"archived_at":null` and `"definition_version":3` | cli | pending |
| 12 | Everything in an archived system refuses changes | `api POST systems/1/archive '{"expected_version":1}'; api POST systems/1/primitives "{\"name\":\"x\",\"definition\":$(rot 'a')}"; edit 1 6 "$(rot 'a')"; api GET systems/1; api POST systems/1/unarchive '{"expected_version":2}'` | Status 200; `{"detail":"This system is archived.","code":"archived"} 409`; `{"detail":"This primitive or its system is archived.","code":"archived"} 409`; status 200 ending with `"primitives":[]} 200`; then status 200 with `"archived_at":null` | cli | pending |
| 13 | An unknown id is a 404 | `api GET primitives/99; api POST systems/99/primitives "{\"name\":\"x\",\"definition\":$(rot 'a')}"` | `{"detail":"No primitive has this id.","code":"not_found"} 404`, then `{"detail":"No system has this id.","code":"not_found"} 404` | cli | pending |
| 14 | A primitive can't be deleted | `api DELETE primitives/1` | `{"detail":"Method Not Allowed"} 405` | cli | pending |
| 15 | An edit survives a restart | Stop the app with Ctrl+C and start it again with only the `MILES_DB_PATH=...` line. Then: `api GET primitives/1` | Status 200, with `"name":"Renamed"`, items `b` and `c`, `"state":{"cursor_item_id":"b"}`, `"definition_version":6` and `"state_version":5` | cli | pending |
| 16 | A stored primitive that MILES can't read is reported without its content | `uv run python -c "import os, sqlite3; c = sqlite3.connect(os.environ['TEMP'] + '/miles-pr361/miles.db'); c.execute('UPDATE system_primitive SET schema_version = 2 WHERE id = 3'); c.commit()"; api GET primitives/3; api GET systems/1; api GET primitives/1` | Two times `{"detail":"Stored data can't be read.","code":"stored_data_invalid"} 500`, then primitive 1 with status 200 | cli | pending |
| 17 | The automated tests pass | `uv run pytest -q tests/test_api_primitives.py tests/test_systems_definitions.py tests/test_systems_examples.py tests/test_api_errors.py; echo "exit $?"` | No failures, and the last line is `exit 0` | cli | pending |
| 18 | The docs describe the shared rules, rotation and the routes | `grep -c '^### Rules every definition follows' docs/systems-framework.md; grep -c '^### .rotation.' docs/systems-framework.md; grep -c '^. .[GP][A-Z]* /' docs/systems-framework.md` | `1`, `1`, `13` | cli | pending |

### Verification run
- Skipped (--skip-verify)

## 8. Ready to merge? / Suggested further changes?
Ready to merge. The review approved it in one round, and automated tests cover every acceptance criterion except the documentation one (row 18). No further change is needed on this branch. Decide the first gap in §4.2 before the Systems pages (T10) are built.

## Cloud handoff
Issue: #113
PR: #361
Branch: feat/issue-113-primitive-api-rotation
Base: main
Plan: plan/issue-113-primitive-api-rotation.md
Reviewed: 44512639d7189beb23a4d7786482572775457beb
Needs Verify: none
