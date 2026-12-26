# Manual Rotation Actions Testing (dev/test-only)

Covers `advance` and `skip` under `/api/primitives/{id}/rotation/` (PR #384, issue #114). Extends [`primitives-routes.md`](primitives-routes.md). All data is invented.

Run in Git Bash from the worktree root, after `npm run setup`. In one terminal, start the real app on a new temporary database:

```bash
rm -rf "${TEMP:?}/miles-pr384"
MILES_DB_PATH="$TEMP/miles-pr384/miles.db" MILES_PRIVATE_DIR="$TEMP/miles-pr384/private" MILES_PORT=8775 uv run miles serve
```

In a second terminal, define these helpers. `api` prints the answer's body, then its status code. `rot 'a b'` prints a rotation with items `a` and `b`, both available, and `off 'a b' b` the same with `b` unavailable. `new DEFINITION` adds a primitive to system 1. `act ID ACTION VERSION` runs a state action:

```bash
export BASE_URL=http://127.0.0.1:8775
api() { curl -s -w ' %{http_code}\n' -X "$1" "$BASE_URL/api/$2" -H 'Content-Type: application/json' ${3:+-d "$3"}; }
rot() { local out= i; for i in $1; do out="$out,{\"id\":\"$i\",\"label\":\"Item $i\",\"available\":true}"; done; printf '{"kind":"rotation","schema_version":1,"items":[%s]}' "${out#,}"; }
off() { rot "$1" | sed "s/\(\"Item $2\",\"available\":\)true/\1false/"; }
new() { api POST systems/1/primitives "{\"name\":\"Sample\",\"definition\":$1}"; }
act() { api POST "primitives/$1/rotation/$2" "{\"expected_state_version\":$3}"; }
```

**Run the rows in order, once each**, because each builds on the ones before. Where a command shows `\|`, type a plain `|`: the backslash only keeps the table intact. To start over, stop the app and run the first block again. When finished, stop the app with Ctrl+C and run `rm -rf "${TEMP:?}/miles-pr384"`.

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | Three items take turns A, B, C, then A again, and the wrap is reported | `api POST systems '{"name":"Sample household"}'; new "$(rot 'a b c')"; act 1 advance 1; act 1 advance 2; act 1 advance 3` | Two lines with status 201, then three with status 200. Their results are `{"done_item_id":"a","cursor_moved":true,"wrapped":false}`, the same with `"b"`, then `{"done_item_id":"c","cursor_moved":true,"wrapped":true}`. `cursor_item_id` is `"b"`, `"c"`, then `"a"`. The last has `"definition_version":1` and `"state_version":4` | cli |
| 2 | A repeated request doesn't move the turn twice | `act 1 advance 3; api GET primitives/1` | `{"detail":"This changed elsewhere. Load it again.","code":"stale_write"} 409`, then status 200 with `"cursor_item_id":"a"` and `"state_version":4` | cli |
| 3 | An unavailable item keeps its turn while the next available one is done | `new "$(off 'a b c' b)"; act 2 advance 1; act 2 advance 2; act 2 advance 3` | Status 201 with `"id":2`. Then three lines with status 200. The first has `"cursor_item_id":"b"`, `"next_item_id":"c"` and `"done_item_id":"a"`. The other two keep `"cursor_item_id":"b"` and have the result `{"done_item_id":"c","cursor_moved":false,"wrapped":false}`, with `"state_version":3`, then `4` | cli |
| 4 | Skipping takes the turn from an unavailable item | `act 2 skip 4` | Status 200 with `"cursor_item_id":"c"`, `"state_version":5` and the result `{"skipped_item_id":"b","wrapped":false}` | cli |
| 5 | An empty rotation refuses both actions | `new "$(rot '')"; act 3 advance 1; act 3 skip 1` | Status 201 with `"id":3`, then two times `{"detail":"This rotation has no items.","code":"rotation_empty"} 409` | cli |
| 6 | With nothing available, only skip works | `new "$(rot 'a b' \| sed 's/true/false/g')"; act 4 advance 1; act 4 skip 1` | Status 201 with `"id":4`; `{"detail":"No item is available.","code":"no_available_item"} 409`; then status 200 with `"cursor_item_id":"b"`, `"state_version":2` and the result `{"skipped_item_id":"a","wrapped":false}` | cli |
| 7 | A lone item keeps the turn, and each action reports a wrap | `new "$(rot 'a')"; act 5 advance 1; act 5 skip 2` | Status 201 with `"id":5`, then two lines with status 200 and `"cursor_item_id":"a"`. Their results are `{"done_item_id":"a","cursor_moved":false,"wrapped":true}` and `{"skipped_item_id":"a","wrapped":true}`. `state_version` is 2, then 3 | cli |
| 8 | An edit that was open while the turn moved can still be saved | `api PUT primitives/1 "{\"expected_definition_version\":1,\"name\":\"Renamed\",\"notes\":\"\",\"definition\":$(rot 'a b c')}"` | Status 200 with `"name":"Renamed"`, `"definition_version":2` and `"state_version":4` | cli |
| 9 | An archived rotation refuses actions | `api POST primitives/1/archive '{"expected_definition_version":2}'; act 1 skip 4; api POST primitives/1/unarchive '{"expected_definition_version":3}'` | Status 200; `{"detail":"This primitive or its system is archived.","code":"archived"} 409`; then status 200 with `"archived_at":null`, `"definition_version":4` and `"state_version":4` | cli |
| 10 | An unknown id is a 404, and the wrong version field is refused | `act 99 advance 1; api POST primitives/1/rotation/skip '{"expected_definition_version":4}'` | `{"detail":"No primitive has this id.","code":"not_found"} 404`, then status 422 with `"loc":["expected_state_version"]` as `missing` and `"loc":["expected_definition_version"]` as `extra_forbidden` | cli |
| 11 | Of two requests at the same time, one moves the turn | `act 1 skip 4 & act 1 skip 4 & wait; api GET primitives/1` | In either order, one line with status 200 and `"skipped_item_id":"a"`, and one with `"code":"stale_write"} 409` (the shell may add job lines). Then status 200 with `"cursor_item_id":"b"` and `"state_version":5` | cli |
| 12 | A primitive of another kind refuses the actions | `uv run python -c "import os, sqlite3; c = sqlite3.connect(os.environ['TEMP'] + '/miles-pr384/miles.db'); c.execute(\"UPDATE system_primitive SET kind = 'other' WHERE id = 5\"); c.commit()"; act 5 advance 3; act 5 skip 3` | Two times `{"detail":"This primitive's kind has no such action.","code":"wrong_kind"} 409` | cli |
| 13 | The automated tests pass | `uv run pytest -q tests/test_api_primitives.py tests/test_systems_definitions.py; echo "exit $?"` | No failures, and the last line is `exit 0` | cli |
| 14 | The docs describe both actions and name the version each route takes | `grep -cE '^. .(advance\|skip). [\|] The ' docs/systems-framework.md; grep -cE '^. .POST /primitives/.id./rotation/(advance\|skip). [\|] .. expected_state_version .. ' docs/systems-framework.md; grep -c 'take it, as .expected_state_version.' docs/systems-framework.md` | `2`, `2`, `1` | cli |
