# Manual Waterfall Schema Testing (dev/test-only)

Covers the `waterfall` kind of primitive through the API, and what the Systems pages show for one (PR #443, issue #120). Extends [`primitives-routes.md`](primitives-routes.md). All data is invented.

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

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | A nested waterfall is created, with nothing in its state | `api POST systems '{"name":"Sample household"}'; new "$(wf "$(n a "$(n b "$(n c),$(n d)")"),$(n e)")"` | Two lines with status 201. The second has `"id":1`, `"kind":"waterfall"`, items `a` and `e` at the top, `b` inside `a`, `c` and `d` inside `b`, `"state":{}`, `"derived":{}`, `"definition_version":1` and `"state_version":1` | cli |
| 2 | A waterfall can be empty | `new "$(wf '')"` | Status 201, with `"id":2`, `"items":[]` and `"state":{}` | cli |
| 3 | An edit moves and removes nested items, and an edit from an old version is refused | `edit 1 1 "$(wf "$(n e),$(n a "$(n b "$(n d)")")")"; edit 1 1 "$(wf '')"` | Status 200, with `"name":"Renamed"`, `e` before `a`, only `d` left inside `b`, `"definition_version":2` and `"state_version":1`. Then `{"detail":"This changed elsewhere. Load it again.","code":"stale_write"} 409` | cli |
| 4 | A list nested too deep is refused | `new "$(wf "$(n a "$(n b "$(n c "$(n d)")")")")"` | Status 422 with `"loc":["definition","items",0,"items",0,"items",0,"items"]` and `"type":"too_long"` | cli |
| 5 | An id used twice is refused, on another level or in another branch | `new "$(wf "$(n a "$(n b "$(n a)")")")"; new "$(wf "$(n a "$(n b)"),$(n b)")"` | Two lines with status 422 and `"type":"duplicate_id"`. Their `loc` is `["definition","items",0,"items",0,"items",0,"id"]`, then `["definition","items",1,"id"]` | cli |
| 6 | An unknown field and a missing `items` are refused | `new "$(wf "$(n a "$(n b '{"id":"c","label":"Item c","available":true,"items":[]}')")")"; new "$(wf '{"id":"a","label":"Item a"}')"` | Two lines with status 422. The first has `"loc":["definition","items",0,"items",0,"items",0,"available"]` and `"type":"extra_forbidden"`, the second `"loc":["definition","items",0,"items"]` and `"type":"missing"` | cli |
| 7 | A sub-list holds 200 items but not 201, and nothing refused was stored | `new "$(wf "$(n a "$(many 201)")")"; new "$(wf "$(n a "$(many 200)")")"` | Status 422 with `"loc":["definition","items",0,"items"]` and `"type":"too_long"`. Then status 201 with `"id":3`: the id shows that none of the refused ones was stored | cli |
| 8 | An archived waterfall refuses edits until it's unarchived | `api POST primitives/1/archive '{"expected_definition_version":2}'; edit 1 3 "$(wf '')"; api POST primitives/1/unarchive '{"expected_definition_version":3}'` | Status 200 with a time in `archived_at`; `{"detail":"This primitive or its system is archived.","code":"archived"} 409`; then status 200 with `"archived_at":null` and `"definition_version":4` | cli |
| 9 | A waterfall has no rotation actions and can't become a rotation | `api POST primitives/1/rotation/advance '{"expected_state_version":1}'; edit 1 4 '{"kind":"rotation","schema_version":1,"items":[]}'` | `{"detail":"This primitive's kind has no such action.","code":"wrong_kind"} 409`, then `{"detail":"A primitive's kind can't change.","code":"wrong_kind"} 409` | cli |
| 10 | An edit survives a restart | Stop the app with Ctrl+C and start it again with only the `MILES_DB_PATH=...` line. Then: `api GET primitives/1` | Status 200, with `"name":"Renamed"`, `e` before `a`, `"definition_version":4` and `"state_version":1` | cli |
| 11 | A system's page lists a waterfall by its kind name and offers no way to add one | Open `/systems/1` and look under `Primitives` | `Renamed`, `Sample` and `Sample`, each marked `waterfall` with no summary. **Kind** offers only `Rotation` | browser |
| 12 | A waterfall's own page shows a message, not a blank app | On `/systems/1`, click the `Renamed` link | `/systems/1/primitives/1` shows `Something went wrong` and `This page couldn't be shown.`, with the navigation still there | browser |
| 13 | The automated tests pass | `uv run pytest -q tests/test_api_primitives.py tests/test_systems_definitions.py tests/test_systems_examples.py; echo "exit $?"` | No failures, and the last line is `exit 0` | cli |
| 14 | The docs describe the kind | `grep -c '^### .waterfall.' docs/systems-framework.md; grep -c 'Sub-lists nest two levels below the top list' docs/systems-framework.md` | `1`, `1` | cli |
