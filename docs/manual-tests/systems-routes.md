# Manual Systems Routes Testing (dev/test-only)

Covers `/api/systems` and `/api/active-system` (PR #346, issue #112). Extends "Manual Systems Storage Testing" in `docs/TESTING_AND_EVALUATION.md` and replaces none of its rows. All data is invented.

Run in Git Bash from the worktree root, after `npm run setup`. In one terminal, start the real app on a new temporary database:

```bash
rm -rf "${TEMP:?}/miles-pr346"
MILES_DB_PATH="$TEMP/miles-pr346/miles.db" MILES_PRIVATE_DIR="$TEMP/miles-pr346/private" MILES_PORT=8775 uv run miles serve
```

In a second terminal, define this helper. It prints the answer's body, then its status code:

```bash
export BASE_URL=http://127.0.0.1:8775
api() { curl -s -w ' %{http_code}\n' -X "$1" "$BASE_URL/api/$2" -H 'Content-Type: application/json' ${3:+-d "$3"}; }
```

**Run the rows in order, once each**, because each builds on the ones before. To start over, stop the app and run the first block again. When finished, stop the app with Ctrl+C and run `rm -rf "${TEMP:?}/miles-pr346"`.

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | No system is active at first | `api GET active-system` | `{"system_id":null} 200` | cli |
| 2 | A system is created and its name trimmed | `api POST systems '{"name":"  Sample household  "}'` | Status 201, with `"id":1`, `"parent_id":null`, `"name":"Sample household"`, `"version":1`, `"is_active":false` and a `uid` of 32 hex characters | cli |
| 3 | A sub-system is created under it | `api POST systems '{"name":"Sample kitchen","parent_id":1}'; api POST systems '{"name":"Sample garden"}'` | Two lines with status 201: `"id":2` with `"parent_id":1`, then `"id":3` with `"parent_id":null` | cli |
| 4 | One system is read with its sub-systems | `api GET systems/1` | Status 200. `system` is `Sample household`, `sub_systems` holds only `Sample kitchen`, and it ends with `"primitives":[]} 200` | cli |
| 5 | A system's name and description change | `api PUT systems/3 '{"expected_version":1,"name":"Sample yard","description":"Weekly"}'` | Status 200, with `"name":"Sample yard"`, `"description":"Weekly"` and `"version":2` | cli |
| 6 | A change based on an old version is refused | `api PUT systems/3 '{"expected_version":1,"name":"Too late","description":""}'; api GET systems/3` | `{"detail":"This changed elsewhere. Load it again.","code":"stale_write"} 409`, then the system still named `Sample yard` with `"version":2` | cli |
| 7 | Of two changes sent at once, one wins | `for n in A B; do api PUT systems/3 "{\"expected_version\":2,\"name\":\"Yard $n\",\"description\":\"\"}" & done; wait; api GET systems/3` | In either order, one answer with status 200 and `"version":3`, and one with `"code":"stale_write"` and 409. The last line has the winner's name and `"version":3` | cli |
| 8 | A sub-system can't have its own | `api POST systems '{"name":"Shelf","parent_id":2}'` | `{"detail":"This needs a top-level system.","code":"not_top_level"} 409` | cli |
| 9 | An empty or too long name is refused | `api POST systems '{"name":"  "}'; api POST systems "{\"name\":\"$(printf 'n%.0s' {1..121})\"}"` | Two lines with `"code":"validation_failed"` and status 422. The first has `"type":"name_empty"`, the second `"type":"name_too_long"` and no `nnn` | cli |
| 10 | A system's parent can't change | `api PUT systems/2 '{"expected_version":1,"name":"x","description":"","parent_id":3}'` | Status 422, with `"code":"validation_failed"` and `"loc":["parent_id"]` | cli |
| 11 | An unknown id is a 404 | `api GET systems/99` | `{"detail":"No system has this id.","code":"not_found"} 404` | cli |
| 12 | A sub-system can't be the active system | `api PUT active-system '{"system_id":2}'` | `{"detail":"This needs a top-level system.","code":"not_top_level"} 409` | cli |
| 13 | The active system can't be archived | `api PUT active-system '{"system_id":1}'; api POST systems/1/archive '{"expected_version":1}'` | `{"system_id":1} 200`, then `{"detail":"The active time system can't be archived.","code":"system_is_active"} 409` | cli |
| 14 | Archiving hides a system and its sub-systems | `api PUT active-system '{"system_id":3}'; api POST systems/1/archive '{"expected_version":1}'; api GET systems` | `{"system_id":3} 200`; then status 200 with a time in `archived_at` and `"version":2`; then a list with only id 3, with `"is_active":true` | cli |
| 15 | Archived systems can still be listed | `api GET 'systems?include_archived=true'` | Status 200 with ids 1, 2 and 3. Id 1 has a time in `archived_at`; id 2 has `"archived_at":null`, because it keeps its own flag | cli |
| 16 | An archived system refuses changes, also through its parent | `api PUT systems/2 '{"expected_version":1,"name":"x","description":""}'; api PUT active-system '{"system_id":1}'; api POST systems '{"name":"x","parent_id":1}'` | Three times `{"detail":"This system is archived.","code":"archived"} 409` | cli |
| 17 | Unarchiving brings both back | `api POST systems/1/unarchive '{"expected_version":2}'; api GET systems` | Status 200 with `"archived_at":null` and `"version":3`, then a list with ids 1, 2 and 3 | cli |
| 18 | Nothing can be deleted | `api DELETE systems/1; api DELETE active-system` | Two times `{"detail":"Method Not Allowed"} 405` | cli |
| 19 | Systems and the active one survive a restart | Stop the app with Ctrl+C and start it again with only the `MILES_DB_PATH=...` line. Then: `api GET active-system; api GET systems` | `{"system_id":3} 200`, then ids 1, 2 and 3 as before | cli |
| 20 | The active system can be cleared | `api PUT active-system '{"system_id":null}'; api GET active-system` | Two times `{"system_id":null} 200` | cli |
| 21 | The automated tests pass | `uv run pytest -q tests/test_api_systems.py tests/test_systems_service.py tests/test_systems_examples.py tests/test_systems_imports.py tests/test_api_imports.py; echo "exit $?"` | No failures, and the last line is `exit 0` | cli |
| 22 | The docs describe the model, the routes and the version rule | `grep -c '^. .[GP][A-Z]* /' docs/systems-framework.md; grep -c '^## Model' docs/systems-framework.md; grep -o 'A write that depends on what the caller last read is compare-and-set' docs/conventions/backend.md` | `13`, `1`, then the sentence `A write that depends on what the caller last read is compare-and-set` | cli |
