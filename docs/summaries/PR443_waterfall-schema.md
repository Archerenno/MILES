# PR #443: the priority waterfall, schema only

Issue #120 (ML-02, epic #3). Plan: `plan/issue-120-waterfall-schema.md`. Approved in the first review round.

## 1. Criticality
Criticality: med
Conflict fix reviewed: 8a44ab5c3a123da2c6d809ffb0f7f3bfdea92776
Rated: 14f08a2b9eac46ece4600a62f7444a14c141d045

- Technical risk: med. This is ordinary feature work with a contained reach: a second kind joins the shared list of kinds that every primitive is read and checked through (§4.1). If that were wrong, a system holding a waterfall, or in the worst case a rotation, could fail to open. The existing rotation tests still pass. Reverting the PR puts the code right and loses nothing, but a system that already holds a waterfall wouldn't open until the code came back (§4.2).
- Design decisions: low. MILES can store a waterfall, but nothing uses one yet, and there is no screen for it (§3).
- Considered higher: high on both axes. Technical: a stored format can be costly to change later, but no real waterfall exists yet, and the one change that would hurt, allowing less nesting, is unlikely (§4.3). Design: the waterfall is a core idea, but it doesn't work end to end until the rules engine (#7) reads it.
- Criteria resting only on testing-table rows: 14 (only its part about the docs; every other criterion has an automated test)

## 2. What was built

### 2.1 A place to store priority lists
Some of the owner's systems are lists of lists: work through the first list, then the next, and inside each one the same again. Until now MILES could store only rotations, where items take turns. It can now also store a **waterfall**, a nested list in priority order with the most important at the top. This is the second of the eleven kinds in the epic, and the rules engine (#7) will read it to work out what comes first.

A waterfall has a top list, and lists may nest two levels below it. Every item has an id, a label and its own list, which may be empty. The model is in `src/miles/systems/waterfall.py`, with one type for each level, because the depth is fixed and an error can then point at the exact nested field.

### 2.2 What is refused
Nothing is stored when a list nests too deep, an id is used twice anywhere in the waterfall, a field is unknown or missing, or a list has more than 200 items. The answer names the exact place, so an agent writing the definition can correct it.

### 2.3 Creating, editing and archiving
These use the routes primitives already have. No route, table, migration, setting or dependency was added. A waterfall has no state: nothing records progress through it, and the rotation actions refuse it.

### 2.4 Compared with the plan
Built as planned, with no divergence. The shared examples file gained a waterfall, which a backend test checks against the real schema.

## 3. Design decisions

1. **MILES can hold a second kind of system part.** This touches the systems framework, which is core. Before, only rotations could be stored; now waterfalls can too, but only by an agent or script through the API. The issue chose this.
2. **There is no screen for it.** On a system's page a waterfall is listed by name with the word `waterfall`. Opening it shows "Something went wrong", because the page has no editor for the kind. The issue dropped hand-editing screens, since the owner designs systems by talking to an agent. Leaving that message as it is was the planner's `ASSUMED:`. The alternative is a small read-only view, noted in `docs/TODO.md`.
3. **Nesting stops at three levels of items.** The scope and the planner (`ASSUMED:`) read "two levels below the top list" this way. A deeper real system would have to be flattened or split.
4. **The 200-item limit is per list, with no total.** The planner's `ASSUMED:`. The owner won't notice it with real systems.

## 4. Technical notes

1. **Shared code changed only by registration.** `src/miles/systems/kinds.py` gained one entry and one member of the union. The service, routes and tables are untouched, because the shared id check and error paths already handled nesting.
2. **Reverting after a waterfall is stored blocks its system.** Older code doesn't know the kind and answers `Stored data can't be read.` for the whole system, which then can't be opened or changed. Nothing is lost, and bringing the code back fixes it. This is the known "one unreadable primitive" gap in `docs/TODO.md`.
3. **The depth is easy to raise and hard to lower.** Allowing fewer levels later would mean changing stored waterfalls.
4. **Export and import must cover this kind** when they are built (T24 to T26). The epic scope already requires it.
5. **`main` has moved on since this branch was cut.** `main` has been merged in. The only conflict was in `docs/TESTING_AND_EVALUATION.md`, where both sides were kept: the testing section added here is numbered 74 because `main` already uses 68 to 73.

## 5. Check before deciding to merge

- Is it acceptable that opening a waterfall shows an error message (§3.2)? See row 12.
- Are three levels of items enough for the owner's real systems (§3.3)?
- `npm run check` doesn't pass in the cloud container: 2 calendar tests fail because the network blocks iCloud, and the same 2 fail on a clean `main` there. Both CI checks on the PR pass. A full run on the laptop would settle it.

## 6. Docs updated

- `docs/manual-tests/waterfall-schema.md`: new, the rows of §7.
- `docs/TESTING_AND_EVALUATION.md`: section 74 and its Contents line point to that file.
- `docs/TODO.md`: three follow-ups, on the missing page, the missing total limit and the depth.
- `docs/systems-framework.md`: updated by the builder in this PR, plus two wording fixes from the thorough review.

## 7. Manual testing for this branch

Run in Git Bash from the worktree root, after `npm run setup` and `npm run build`. In one terminal, start the real app on a new temporary database:

```bash
rm -rf "${TEMP:?}/miles-pr443"
MILES_DB_PATH="$TEMP/miles-pr443/miles.db" MILES_PRIVATE_DIR="$TEMP/miles-pr443/private" MILES_PORT=8775 uv run miles serve
```

In a second terminal, define these helpers. `api` prints the answer's body, then its status code. `n ID ITEMS` prints one item with the given sub-list, `wf ITEMS` a waterfall and `many N` a list of N items. `new DEFINITION` adds a primitive to system 1, and `edit ID VERSION DEFINITION` saves one with the name `Renamed`:

```bash
export BASE_URL=http://127.0.0.1:8775
api() { curl -s -w ' %{http_code}\n' -X "$1" "$BASE_URL/api/$2" -H 'Content-Type: application/json' ${3:+-d "$3"}; }
n() { printf '{"id":"%s","label":"Item %s","items":[%s]}' "$1" "$1" "$2"; }
wf() { printf '{"kind":"waterfall","schema_version":1,"items":[%s]}' "$1"; }
new() { api POST systems/1/primitives "{\"name\":\"Sample\",\"definition\":$1}"; }
edit() { api PUT "primitives/$1" "{\"expected_definition_version\":$2,\"name\":\"Renamed\",\"notes\":\"\",\"definition\":$3}"; }
many() { local out= i; for i in $(seq "$1"); do out="$out,$(n "x$i")"; done; printf '%s' "${out#,}"; }
```

**Run the rows in order, once each**, because each builds on the ones before. The browser rows work at `$BASE_URL`, or on the UI dev server. To start over, stop the app and run the first block again. When finished, stop the app with Ctrl+C and run `rm -rf "${TEMP:?}/miles-pr443"`.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | A nested waterfall is created, with nothing in its state | `api POST systems '{"name":"Sample household"}'; new "$(wf "$(n a "$(n b "$(n c),$(n d)")"),$(n e)")"` | Two lines with status 201. The second has `"id":1`, `"kind":"waterfall"`, items `a` and `e` at the top, `b` inside `a`, `c` and `d` inside `b`, `"state":{}`, `"derived":{}`, `"definition_version":1` and `"state_version":1` | cli | ✅ auto: two 201s; `"id":1`, nesting as listed, empty state and derived, both versions 1 |
| 2 | A waterfall can be empty | `new "$(wf '')"` | Status 201, with `"id":2`, `"items":[]` and `"state":{}` | cli | ✅ auto: 201, `"id":2`, `"items":[]`, `"state":{}` |
| 3 | An edit moves and removes nested items, and an edit from an old version is refused | `edit 1 1 "$(wf "$(n e),$(n a "$(n b "$(n d)")")")"; edit 1 1 "$(wf '')"` | Status 200, with `"name":"Renamed"`, `e` before `a`, only `d` left inside `b`, `"definition_version":2` and `"state_version":1`. Then `{"detail":"This changed elsewhere. Load it again.","code":"stale_write"} 409` | cli | ✅ auto: 200 with `Renamed`, `e` before `a`, only `d` in `b`, versions 2 and 1; then 409 `stale_write` |
| 4 | A list nested too deep is refused | `new "$(wf "$(n a "$(n b "$(n c "$(n d)")")")")"` | Status 422 with `"loc":["definition","items",0,"items",0,"items",0,"items"]` and `"type":"too_long"` | cli | ✅ auto: 422 `too_long` at the listed `loc` |
| 5 | An id used twice is refused, on another level or in another branch | `new "$(wf "$(n a "$(n b "$(n a)")")")"; new "$(wf "$(n a "$(n b)"),$(n b)")"` | Two lines with status 422 and `"type":"duplicate_id"`. Their `loc` is `["definition","items",0,"items",0,"items",0,"id"]`, then `["definition","items",1,"id"]` | cli | ✅ auto: two 422 `duplicate_id` at the listed `loc`s |
| 6 | An unknown field and a missing `items` are refused | `new "$(wf "$(n a "$(n b '{"id":"c","label":"Item c","available":true,"items":[]}')")")"; new "$(wf '{"id":"a","label":"Item a"}')"` | Two lines with status 422. The first has `"loc":["definition","items",0,"items",0,"items",0,"available"]` and `"type":"extra_forbidden"`, the second `"loc":["definition","items",0,"items"]` and `"type":"missing"` | cli | ✅ auto: 422 `extra_forbidden`, then 422 `missing`, at the listed `loc`s |
| 7 | A sub-list holds 200 items but not 201, and nothing refused was stored | `new "$(wf "$(n a "$(many 201)")")"; new "$(wf "$(n a "$(many 200)")")"` | Status 422 with `"loc":["definition","items",0,"items"]` and `"type":"too_long"`. Then status 201 with `"id":3`: the id shows that none of the refused ones was stored | cli | ✅ auto: 422 `too_long` for 201 items, then 201 with `"id":3` for 200 |
| 8 | An archived waterfall refuses edits until it's unarchived | `api POST primitives/1/archive '{"expected_definition_version":2}'; edit 1 3 "$(wf '')"; api POST primitives/1/unarchive '{"expected_definition_version":3}'` | Status 200 with a time in `archived_at`; `{"detail":"This primitive or its system is archived.","code":"archived"} 409`; then status 200 with `"archived_at":null` and `"definition_version":4` | cli | ✅ auto: 200 with `archived_at` set; 409 `archived`; 200 with `"archived_at":null`, version 4 |
| 9 | A waterfall has no rotation actions and can't become a rotation | `api POST primitives/1/rotation/advance '{"expected_state_version":1}'; edit 1 4 '{"kind":"rotation","schema_version":1,"items":[]}'` | `{"detail":"This primitive's kind has no such action.","code":"wrong_kind"} 409`, then `{"detail":"A primitive's kind can't change.","code":"wrong_kind"} 409` | cli | ✅ auto: both 409 `wrong_kind` with the listed messages |
| 10 | An edit survives a restart | Stop the app with Ctrl+C and start it again with only the `MILES_DB_PATH=...` line. Then: `api GET primitives/1` | Status 200, with `"name":"Renamed"`, `e` before `a`, `"definition_version":4` and `"state_version":1` | cli | ✅ auto: after restart: 200, `Renamed`, `e` before `a`, versions 4 and 1 |
| 11 | A system's page lists a waterfall by its kind name and offers no way to add one | Open `/systems/1` and look under `Primitives` | `Renamed`, `Sample` and `Sample`, each marked `waterfall` with no summary. **Kind** offers only `Rotation` | browser | ✅ auto: `Renamed`, `Sample`, `Sample` marked `waterfall`, no summary; Kind has only `Rotation`; no console errors |
| 12 | A waterfall's own page shows a message, not a blank app | On `/systems/1`, click the `Renamed` link | `/systems/1/primitives/1` shows `Something went wrong` and `This page couldn't be shown.`, with the navigation still there | browser | ✅ auto: both lines shown with navigation, plus a `Reload the page` link; API calls 200; console logged the caught `TypeError` behind the message |
| 13 | The automated tests pass | `uv run pytest -q tests/test_api_primitives.py tests/test_systems_definitions.py tests/test_systems_examples.py; echo "exit $?"` | No failures, and the last line is `exit 0` | cli | ✅ auto: 192 passed, `exit 0` |
| 14 | The docs describe the kind | `grep -c '^### .waterfall.' docs/systems-framework.md; grep -c 'Sub-lists nest two levels below the top list' docs/systems-framework.md` | `1`, `1` | cli | ✅ auto: `1`, `1` |

### Verification run
- Commit: 7d2f061 · Date: 2027-01-02 · Result: PASS
- ✅ 14 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)
- No GIFs were saved for rows 11 and 12: exporting one downloads a file, which was not approved for this run

## 8. Ready to merge? / Suggested further changes?

**Ready to merge** once the rows in §7 have been run on the laptop. No changes are needed. A read-only view of a waterfall would be a sensible later task if the error message in §3.2 gets in the way.

## Cloud handoff
Issue: #120
PR: #443
Branch: feat/issue-120-waterfall-schema
Base: main
Plan: plan/issue-120-waterfall-schema.md
Reviewed: 8a44ab5c3a123da2c6d809ffb0f7f3bfdea92776
Needs Verify: none
