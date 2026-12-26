# Manual Primitives Routes Testing (dev/test-only)

Covers `/api/systems/{id}/primitives`, `/api/primitives/{id}` and the `rotation` kind (PR #361, issue #113). Extends [`systems-routes.md`](systems-routes.md). All data is invented.

Run in Git Bash from the worktree root, after `npm run setup`. In one terminal, start the real app on a new temporary database:

```bash
rm -rf "${TEMP:?}/miles-pr361"
MILES_DB_PATH="$TEMP/miles-pr361/miles.db" MILES_PRIVATE_DIR="$TEMP/miles-pr361/private" MILES_PORT=8775 uv run miles serve
```

In a second terminal, define these helpers. `api` prints the answer's body, then its status code. `rot 'a b'` prints a rotation with items `a` and `b`, both available. `edit ID VERSION DEFINITION` saves a primitive with the name `Renamed`:

```bash
export BASE_URL=http://127.0.0.1:8775
api() { curl -s -w ' %{http_code}\n' -X "$1" "$BASE_URL/api/$2" -H 'Content-Type: application/json' ${3:+-d "$3"}; }
rot() { local out= i; for i in $1; do out="$out,{\"id\":\"$i\",\"label\":\"Item $i\",\"available\":true}"; done; printf '{"kind":"rotation","schema_version":1,"items":[%s]}' "${out#,}"; }
edit() { api PUT "primitives/$1" "{\"expected_definition_version\":$2,\"name\":\"Renamed\",\"notes\":\"\",\"definition\":$3}"; }
```

**Run the rows in order, once each**, because each builds on the ones before. Where a command shows `\|`, type a plain `|`: the backslash only keeps the table intact. To start over, stop the app and run the first block again. When finished, stop the app with Ctrl+C and run `rm -rf "${TEMP:?}/miles-pr361"`.

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | A rotation is created, with its name trimmed and its first item's turn | `api POST systems '{"name":"Sample household"}'; api POST systems/1/primitives "{\"name\":\"  Sample rotation  \",\"definition\":$(rot 'a b c')}"` | Two lines with status 201. The second has `"id":1`, `"system_id":1`, `"kind":"rotation"`, `"name":"Sample rotation"`, `"notes":""`, `"state":{"cursor_item_id":"a"}`, `"derived":{"next_item_id":"a"}`, `"definition_version":1` and `"state_version":1` | cli |
| 2 | An unavailable first item keeps the turn, but isn't next | `api POST systems/1/primitives "{\"name\":\"Second\",\"definition\":$(rot 'a b' \| sed 's/true/false/')}"` | Status 201, with `"id":2`, `"state":{"cursor_item_id":"a"}` and `"derived":{"next_item_id":"b"}` | cli |
| 3 | A rotation can be empty | `api POST systems/1/primitives "{\"name\":\"Third\",\"definition\":$(rot '')}"` | Status 201, with `"id":3`, `"items":[]`, `"state":{"cursor_item_id":null}` and `"derived":{"next_item_id":null}` | cli |
| 4 | A primitive is read alone and in its system's list | `api GET primitives/1; api GET systems/1` | Status 200 with `Sample rotation`; then status 200 with ids 1, 2 and 3 in that order in `primitives` | cli |
| 5 | Moving items keeps the turn on the same item | `edit 1 1 "$(rot 'c b a')"` | Status 200, with `"name":"Renamed"`, `"state":{"cursor_item_id":"a"}`, `"definition_version":2` and `"state_version":1` | cli |
| 6 | Removing the item whose turn it is passes the turn to the next one in the old order, wrapping | `edit 1 2 "$(rot 'b c')"` | Status 200, with `"state":{"cursor_item_id":"c"}` (not `b`), `"definition_version":3` and `"state_version":2` | cli |
| 7 | Replacing or removing every item, then adding some, restarts the turn | `edit 1 3 "$(rot 'd e')"; edit 1 4 "$(rot '')"; edit 1 5 "$(rot 'b c')"` | Three lines with status 200. `cursor_item_id` is `"d"`, then `null`, then `"b"`. The last has `"definition_version":6` and `"state_version":5` | cli |
| 8 | An edit based on an old version is refused | `edit 1 1 "$(rot 'x')"; api GET primitives/1` | `{"detail":"This changed elsewhere. Load it again.","code":"stale_write"} 409`, then items `b` and `c` with `"definition_version":6` | cli |
| 9 | An invalid definition is refused, with a path to the problem, and not stored | `for d in "$(rot 'a' \| sed 's/"items"/"extra":1,"items"/')" "$(rot 'a a')" "$(rot 'a' \| sed 's/true/1/')" "$(rot 'a' \| sed 's/_version":1/_version":2/')"; do api POST systems/1/primitives "{\"name\":\"Bad\",\"definition\":$d}"; done; api GET systems/1` | Four lines with `"code":"validation_failed"` and status 422. Their `loc` and `type` are `["definition","extra"]` with `extra_forbidden`, `["definition","items",1,"id"]` with `duplicate_id`, `["definition","items",0,"available"]` with `bool_type`, and `["definition","schema_version"]` with `less_than_equal`. The last line still lists only ids 1, 2 and 3 | cli |
| 10 | A field named like the kind doesn't confuse the path | `api POST systems/1/primitives '{"name":"Bad","definition":{"kind":"rotation","schema_version":1,"rotation":{"items":[]}}}'` | Status 422 with two problems: `"loc":["definition","items"]` and `"loc":["definition","rotation"]` | cli |
| 11 | An archived primitive is hidden and refuses edits until it's unarchived | `api POST primitives/2/archive '{"expected_definition_version":1}'; edit 2 2 "$(rot 'a')"; api GET systems/1; api GET 'systems/1?include_archived=true'; api POST primitives/2/unarchive '{"expected_definition_version":2}'` | Status 200 with a time in the primitive's `archived_at`; `{"detail":"This primitive or its system is archived.","code":"archived"} 409`; a list with ids 1 and 3; a list with ids 1, 2 and 3; then status 200 with `"archived_at":null` and `"definition_version":3` | cli |
| 12 | Everything in an archived system refuses changes | `api POST systems/1/archive '{"expected_version":1}'; api POST systems/1/primitives "{\"name\":\"x\",\"definition\":$(rot 'a')}"; edit 1 6 "$(rot 'a')"; api GET systems/1; api POST systems/1/unarchive '{"expected_version":2}'` | Status 200; `{"detail":"This system is archived.","code":"archived"} 409`; `{"detail":"This primitive or its system is archived.","code":"archived"} 409`; status 200 ending with `"primitives":[]} 200`; then status 200 with `"archived_at":null` | cli |
| 13 | An unknown id is a 404 | `api GET primitives/99; api POST systems/99/primitives "{\"name\":\"x\",\"definition\":$(rot 'a')}"` | `{"detail":"No primitive has this id.","code":"not_found"} 404`, then `{"detail":"No system has this id.","code":"not_found"} 404` | cli |
| 14 | A primitive can't be deleted | `api DELETE primitives/1` | `{"detail":"Method Not Allowed"} 405` | cli |
| 15 | An edit survives a restart | Stop the app with Ctrl+C and start it again with only the `MILES_DB_PATH=...` line. Then: `api GET primitives/1` | Status 200, with `"name":"Renamed"`, items `b` and `c`, `"state":{"cursor_item_id":"b"}`, `"definition_version":6` and `"state_version":5` | cli |
| 16 | A stored primitive that MILES can't read is reported without its content | `uv run python -c "import os, sqlite3; c = sqlite3.connect(os.environ['TEMP'] + '/miles-pr361/miles.db'); c.execute('UPDATE system_primitive SET schema_version = 2 WHERE id = 3'); c.commit()"; api GET primitives/3; api GET systems/1; api GET primitives/1` | Two times `{"detail":"Stored data can't be read.","code":"stored_data_invalid"} 500`, then primitive 1 with status 200 | cli |
| 17 | The automated tests pass | `uv run pytest -q tests/test_api_primitives.py tests/test_systems_definitions.py tests/test_systems_examples.py tests/test_api_errors.py; echo "exit $?"` | No failures, and the last line is `exit 0` | cli |
| 18 | The docs describe the shared rules, rotation and the routes | `grep -c '^### Rules every definition follows' docs/systems-framework.md; grep -c '^### .rotation.' docs/systems-framework.md; grep -c '^. .[GP][A-Z]* /' docs/systems-framework.md` | `1`, `1`, `13` | cli |
