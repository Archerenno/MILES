# PR #384: advance and skip a rotation

Issue #114, task T6 of the Systems framework epic (#3). Plan: `plan/issue-114-rotation-advance-skip.md`. Reviewed in one round and approved at `e1be0be`, with two fixes to expected route counts in the manual tests, applied here.

## 1. Criticality
Criticality: med

- Technical risk: med. It is contained feature work across the systems package and its routes, and the documentation deliverable is checked by no automated test (row 14). If the code were wrong, a turn could go to the wrong item or move twice. Reverting the PR would put things right: no screen uses these routes, no real rotation is stored yet, and the database layout is unchanged.
- Design decisions: low. The owner can't see or use a rotation yet, and the rules in §3 fill in a concept the epic scope already set.
- Considered higher: design high, because taking turns is a core capability and it now works through the API. It has no screen, so the task where it first works end to end for the owner (T11, #119) is the one to read about.
- Criteria resting only on testing-table rows: 14

## 2. What was built

### 2.1 Moving the turn on
MILES could store a rotation and say whose turn it was, but nothing could move the turn. Two actions now do:

- **Advance** means "the next item was done". Normally the turn passes to the item after it, and from the last item back to the first.
- **Skip** means "not this one". The item whose turn it is loses it, available or not, and the turn passes to the item after it.

The answer holds the updated rotation and what happened: which item was done or skipped, and whether the turn wrapped back to the start. The rules are in `src/miles/systems/rotation.py`. They are plain calculations with no AI, randomness or database access.

### 2.2 When the item can't be done
If the item whose turn it is is marked unavailable, advance records the next available item as done but leaves the turn where it was. The unavailable item isn't forgotten and comes first again once it's available.

An empty rotation refuses both actions. If nothing is available, advance is refused and skip still works. A lone item keeps its turn, and each action reports a wrap.

### 2.3 Pressing twice
A double key press must not move the turn twice. Each request names the state version it was based on, and that version rises with every action, also when the turn stays. The second request is therefore refused as outdated. An action doesn't touch the version that guards edits, so a rotation open in a form can still be saved. This is in `_change_state` in `src/miles/systems/service.py`, which later kinds with state will reuse.

### 2.4 Compared with the plan
Built as planned.

## 3. Design decisions
None that the owner experiences today. These will show once the screens exist (T11):

1. **An unavailable item holds the turn** (epic scope, marked there for the owner's review). With A, B, C and B unavailable, repeated advances do A, C, C, C, until B is skipped or available again. The alternative is to carry on round the others.
2. **A wrap is reported only when the turn itself goes from last to first**, or stays on a lone item. Doing a later item while an unavailable one holds the turn never counts, even if finding that item went past the end of the list (planner, `ASSUMED:`).
3. **With one item, the answer says the turn didn't move and did wrap** (planner, `ASSUMED:`, from the issue's wording).

## 4. Technical notes
- **Lock before reading.** Marking an item unavailable changes the definition but not the state version, so that version alone wouldn't notice it. The action takes the database's write lock before it reads. Without that, a turn could move by an outdated list. A test covers it.
- **Order of refusals:** unknown id, outdated version, archived, wrong kind, then the rotation's own. An outdated screen is told to reload before anything else.
- **The rules take no request argument**, although the issue describes one. The only field, the expected version, is checked by the service (planner, `ASSUMED:`).
- **`wrong_kind` can't happen through the app yet**, because rotation is the only kind. Row 12 changes the database by hand to reach it.
- No new dependency, setting or migration.

## 5. What to check before merging
- The manual testing table hasn't been run by Verify (§7).
- Row 14 is the only check of the documentation deliverable.
- Whether an unavailable item should hold the turn (§3, item 1). It needn't delay the merge: it is easiest to judge on the screens of T11, and is noted in `docs/TODO.md`.

## 6. Docs updated
- `docs/systems-framework.md`: how to add a state action to a kind, the lock and the order of refusals. The execution stage wrote the rest, because the issue lists it as a deliverable.
- `docs/TODO.md`: the open question in §3, item 1.
- `docs/manual-tests/rotation-actions.md`: new, the table in §7.
- `docs/manual-tests/primitives-routes.md` and `docs/manual-tests/systems-routes.md`: rows 18 and 22 expect 15 routes instead of 13 (the reviewer's wording).

## 7. Manual testing for this branch
First follow the setup in [`docs/manual-tests/rotation-actions.md`](../manual-tests/rotation-actions.md): it starts the app on a temporary database and defines `api`, `rot`, `off`, `new` and `act`. Run the rows in order, once each. Where a command shows `\|`, type a plain `|`.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Three items take turns A, B, C, then A again, and the wrap is reported | `api POST systems '{"name":"Sample household"}'; new "$(rot 'a b c')"; act 1 advance 1; act 1 advance 2; act 1 advance 3` | Two lines with status 201, then three with status 200. Their results are `{"done_item_id":"a","cursor_moved":true,"wrapped":false}`, the same with `"b"`, then `{"done_item_id":"c","cursor_moved":true,"wrapped":true}`. `cursor_item_id` is `"b"`, `"c"`, then `"a"`. The last has `"definition_version":1` and `"state_version":4` | cli | pending |
| 2 | A repeated request doesn't move the turn twice | `act 1 advance 3; api GET primitives/1` | `{"detail":"This changed elsewhere. Load it again.","code":"stale_write"} 409`, then status 200 with `"cursor_item_id":"a"` and `"state_version":4` | cli | pending |
| 3 | An unavailable item keeps its turn while the next available one is done | `new "$(off 'a b c' b)"; act 2 advance 1; act 2 advance 2; act 2 advance 3` | Status 201 with `"id":2`. Then three lines with status 200. The first has `"cursor_item_id":"b"`, `"next_item_id":"c"` and `"done_item_id":"a"`. The other two keep `"cursor_item_id":"b"` and have the result `{"done_item_id":"c","cursor_moved":false,"wrapped":false}`, with `"state_version":3`, then `4` | cli | pending |
| 4 | Skipping takes the turn from an unavailable item | `act 2 skip 4` | Status 200 with `"cursor_item_id":"c"`, `"state_version":5` and the result `{"skipped_item_id":"b","wrapped":false}` | cli | pending |
| 5 | An empty rotation refuses both actions | `new "$(rot '')"; act 3 advance 1; act 3 skip 1` | Status 201 with `"id":3`, then two times `{"detail":"This rotation has no items.","code":"rotation_empty"} 409` | cli | pending |
| 6 | With nothing available, only skip works | `new "$(rot 'a b' \| sed 's/true/false/g')"; act 4 advance 1; act 4 skip 1` | Status 201 with `"id":4`; `{"detail":"No item is available.","code":"no_available_item"} 409`; then status 200 with `"cursor_item_id":"b"`, `"state_version":2` and the result `{"skipped_item_id":"a","wrapped":false}` | cli | pending |
| 7 | A lone item keeps the turn, and each action reports a wrap | `new "$(rot 'a')"; act 5 advance 1; act 5 skip 2` | Status 201 with `"id":5`, then two lines with status 200 and `"cursor_item_id":"a"`. Their results are `{"done_item_id":"a","cursor_moved":false,"wrapped":true}` and `{"skipped_item_id":"a","wrapped":true}`. `state_version` is 2, then 3 | cli | pending |
| 8 | An edit that was open while the turn moved can still be saved | `api PUT primitives/1 "{\"expected_definition_version\":1,\"name\":\"Renamed\",\"notes\":\"\",\"definition\":$(rot 'a b c')}"` | Status 200 with `"name":"Renamed"`, `"definition_version":2` and `"state_version":4` | cli | pending |
| 9 | An archived rotation refuses actions | `api POST primitives/1/archive '{"expected_definition_version":2}'; act 1 skip 4; api POST primitives/1/unarchive '{"expected_definition_version":3}'` | Status 200; `{"detail":"This primitive or its system is archived.","code":"archived"} 409`; then status 200 with `"archived_at":null`, `"definition_version":4` and `"state_version":4` | cli | pending |
| 10 | An unknown id is a 404, and the wrong version field is refused | `act 99 advance 1; api POST primitives/1/rotation/skip '{"expected_definition_version":4}'` | `{"detail":"No primitive has this id.","code":"not_found"} 404`, then status 422 with `"loc":["expected_state_version"]` as `missing` and `"loc":["expected_definition_version"]` as `extra_forbidden` | cli | pending |
| 11 | Of two requests at the same time, one moves the turn | `act 1 skip 4 & act 1 skip 4 & wait; api GET primitives/1` | In either order, one line with status 200 and `"skipped_item_id":"a"`, and one with `"code":"stale_write"} 409` (the shell may add job lines). Then status 200 with `"cursor_item_id":"b"` and `"state_version":5` | cli | pending |
| 12 | A primitive of another kind refuses the actions | `uv run python -c "import os, sqlite3; c = sqlite3.connect(os.environ['TEMP'] + '/miles-pr384/miles.db'); c.execute(\"UPDATE system_primitive SET kind = 'other' WHERE id = 5\"); c.commit()"; act 5 advance 3; act 5 skip 3` | Two times `{"detail":"This primitive's kind has no such action.","code":"wrong_kind"} 409` | cli | pending |
| 13 | The automated tests pass | `uv run pytest -q tests/test_api_primitives.py tests/test_systems_definitions.py; echo "exit $?"` | No failures, and the last line is `exit 0` | cli | pending |
| 14 | The docs describe both actions and name the version each route takes | `grep -cE '^. .(advance\|skip). [\|] The ' docs/systems-framework.md; grep -cE '^. .POST /primitives/.id./rotation/(advance\|skip). [\|] .. expected_state_version .. ' docs/systems-framework.md; grep -c 'take it, as .expected_state_version.' docs/systems-framework.md` | `2`, `2`, `1` | cli | pending |

### Verification run
- Skipped (--skip-verify: this is a cloud run, which never runs Verify; the laptop's /autoship-land can still run the table)

## 8. Ready to merge? / Suggested further changes?
Ready to merge. The review approved it in one round, and automated tests cover every acceptance criterion except the documentation deliverable (row 14). No further change is needed on this branch.

## Cloud handoff
Issue: #114
PR: #384
Branch: feat/issue-114-rotation-advance-skip
Base: main
Plan: plan/issue-114-rotation-advance-skip.md
Reviewed: 5b6111c4074b7fbbce6f172817e200d5985c51d2
Needs Verify: none
