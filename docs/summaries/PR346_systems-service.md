# PR #346: systems service and routes

Issue #112, task T4 of the Systems framework epic (#3). Plan: `plan/issue-112-systems-service.md`. Reviewed in one round, approved at d85de02.

## 1. Criticality
Criticality: med

- Technical risk: med. The change spans several modules and touches the shared API error handling, and the documentation deliverable has no automated test (row 22). If the code were wrong, an edit could overwrite a newer one, or an archived system could still be changed. Reverting the PR would put things right: no screen uses these routes yet, so they hold none of the owner's data, and the database layout is unchanged.
- Design decisions: low. The owner can't see or use any of this until the Systems pages exist (§3).
- Considered higher: high on both axes. Technical: this code will later write the owner's real systems, but it stores none today, and its tables were added earlier (PR #148). Design: systems are a core concept, but this is only its first backend slice, with no rules inside a system and no screen. The task where it first works end to end is the one to read about.
- Criteria resting only on testing-table rows: 22

## 2. What was built

### 2.1 Systems and sub-systems
MILES needs to hold the owner's systems as data before it can show or enforce them. Until now only empty tables existed. MILES can now create a system with a name and description, add sub-systems to it, list them all, read one and edit it. There is one level of sub-systems, and a sub-system can't move to another parent.

A name is 1 to 120 characters after trimming, and a description at most 2000. These rules are checked in the service (`src/miles/systems/service.py`), not in the web routes (`src/miles/api/systems.py`), so later callers without HTTP, such as the import, get the same rules.

### 2.2 Archiving instead of deleting
Nothing can be deleted. A system that is no longer used is archived, which hides it and its sub-systems and refuses every change until it's unarchived. A sub-system keeps its own archive mark, so unarchiving the parent brings back exactly what was visible before.

### 2.3 The active time system
Only one time system is active at a time. MILES now stores which one, or none. It must be a top-level system that isn't archived, and it can't be archived while it's active.

### 2.4 Two edits at once
If the same system is open in the window and in a browser tab, a save from the older copy could silently undo the newer one. Every system therefore has a version number, and a change names the version it was based on. The check and the change are one database statement, so nothing can slip in between. The second save is refused with a message to load the system again.

### 2.5 Refusals
A refused request gets a fixed sentence and a short code that a screen can act on, such as `archived` or `stale_write`. The answer never repeats what was sent, because names and descriptions are personal. The full list is in `docs/systems-framework.md`.

### 2.6 Compared with the plan
Built as planned. The list of rules inside a system (`primitives`) is always empty for now, as the issue asks. The convention text the issue wanted in the README is in `docs/conventions/backend.md`, where such rules now live.

## 3. Design decisions
None that the owner experiences today. The issue and epic scope chose the main rules in §2. The planner settled these details, which will show once there are screens:

1. **An outdated copy is reported first** (`ASSUMED:`). If a save is both out of date and against another rule, the answer is "load it again", because the reason may have changed too.
2. **A sub-system can be unarchived while its parent is archived** (`ASSUMED:`). It stays hidden until the parent is unarchived.
3. **Unarchiving a system that isn't archived succeeds** (`ASSUMED:`) and only raises its version.
4. **An archived system can still be opened by its id** (`ASSUMED:`), because its version is needed to unarchive it. "Include archived" then affects only its sub-systems. The archive time shown is always the system's own, never its parent's (`ASSUMED:`).
5. **Adding a sub-system in the wrong place** is refused as archived, not top-level or not found, depending on the parent (`ASSUMED:`).
6. **Descriptions are kept exactly as typed** (`ASSUMED:`), without trimming. Text with broken characters is refused, because the database can't store it faithfully.

## 4. Technical notes
- **Rules that depend on another row**, such as adding a sub-system, take the database's write lock before reading, so the parent can't be archived in between.
- **The active pointer has no version.** If two windows set it, the last one wins.
- **A locked database gives a plain-text error.** If another program holds the database too long, the routes answer 500 without the usual MILES body. A screen that expects JSON would have to handle that. Nothing is saved in that case.
- **Reading one system loads them all** and filters afterwards: 0.65 s with 10,000 systems, far above the expected number.
- **An outdated comment** in `src/miles/db/systems.py` still says this service comes "in later tasks". It has no effect.
- **The examples file** `frontend/src/api/systems.examples.json` is keyed by part, starting with `system` (`ASSUMED:`). A backend test checks it against the real schema, so frontend tests can rely on it.
- `miles.systems` records no activity history, and a test stops it from importing that package.
- No new dependency, setting or migration.

## 5. Check before merging
- Whether you agree with §3, items 1 to 3.
- The work was built and tested on Linux only. Nobody has run it on Windows.

## 6. Docs updated
- `docs/architecture.md`: the dependency rule, the places table and the service package rule name `miles.systems`.
- `docs/conventions/backend.md`: `miles.systems` is the second service package that can't record activity.
- `docs/systems-framework.md`: the details from §3, why the pointer's row is never deleted, and how to extend the examples file.
- `docs/TODO.md`: removed the entry about the pointer's row, now done and tested; added the three follow-ups from §4.
- `docs/manual-tests/systems-routes.md`: new, with the rows below.

## 7. Manual testing for this branch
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

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | No system is active at first | `api GET active-system` | `{"system_id":null} 200` | cli | pending |
| 2 | A system is created and its name trimmed | `api POST systems '{"name":"  Sample household  "}'` | Status 201, with `"id":1`, `"parent_id":null`, `"name":"Sample household"`, `"version":1`, `"is_active":false` and a `uid` of 32 hex characters | cli | pending |
| 3 | A sub-system is created under it | `api POST systems '{"name":"Sample kitchen","parent_id":1}'; api POST systems '{"name":"Sample garden"}'` | Two lines with status 201: `"id":2` with `"parent_id":1`, then `"id":3` with `"parent_id":null` | cli | pending |
| 4 | One system is read with its sub-systems | `api GET systems/1` | Status 200. `system` is `Sample household`, `sub_systems` holds only `Sample kitchen`, and it ends with `"primitives":[]} 200` | cli | pending |
| 5 | A system's name and description change | `api PUT systems/3 '{"expected_version":1,"name":"Sample yard","description":"Weekly"}'` | Status 200, with `"name":"Sample yard"`, `"description":"Weekly"` and `"version":2` | cli | pending |
| 6 | A change based on an old version is refused | `api PUT systems/3 '{"expected_version":1,"name":"Too late","description":""}'; api GET systems/3` | `{"detail":"This changed elsewhere. Load it again.","code":"stale_write"} 409`, then the system still named `Sample yard` with `"version":2` | cli | pending |
| 7 | Of two changes sent at once, one wins | `for n in A B; do api PUT systems/3 "{\"expected_version\":2,\"name\":\"Yard $n\",\"description\":\"\"}" & done; wait; api GET systems/3` | In either order, one answer with status 200 and `"version":3`, and one with `"code":"stale_write"` and 409. The last line has the winner's name and `"version":3` | cli | pending |
| 8 | A sub-system can't have its own | `api POST systems '{"name":"Shelf","parent_id":2}'` | `{"detail":"This needs a top-level system.","code":"not_top_level"} 409` | cli | pending |
| 9 | An empty or too long name is refused | `api POST systems '{"name":"  "}'; api POST systems "{\"name\":\"$(printf 'n%.0s' {1..121})\"}"` | Two lines with `"code":"validation_failed"` and status 422. The first has `"type":"name_empty"`, the second `"type":"name_too_long"` and no `nnn` | cli | pending |
| 10 | A system's parent can't change | `api PUT systems/2 '{"expected_version":1,"name":"x","description":"","parent_id":3}'` | Status 422, with `"code":"validation_failed"` and `"loc":["parent_id"]` | cli | pending |
| 11 | An unknown id is a 404 | `api GET systems/99` | `{"detail":"No system has this id.","code":"not_found"} 404` | cli | pending |
| 12 | A sub-system can't be the active system | `api PUT active-system '{"system_id":2}'` | `{"detail":"This needs a top-level system.","code":"not_top_level"} 409` | cli | pending |
| 13 | The active system can't be archived | `api PUT active-system '{"system_id":1}'; api POST systems/1/archive '{"expected_version":1}'` | `{"system_id":1} 200`, then `{"detail":"The active time system can't be archived.","code":"system_is_active"} 409` | cli | pending |
| 14 | Archiving hides a system and its sub-systems | `api PUT active-system '{"system_id":3}'; api POST systems/1/archive '{"expected_version":1}'; api GET systems` | `{"system_id":3} 200`; then status 200 with a time in `archived_at` and `"version":2`; then a list with only id 3, with `"is_active":true` | cli | pending |
| 15 | Archived systems can still be listed | `api GET 'systems?include_archived=true'` | Status 200 with ids 1, 2 and 3. Id 1 has a time in `archived_at`; id 2 has `"archived_at":null`, because it keeps its own flag | cli | pending |
| 16 | An archived system refuses changes, also through its parent | `api PUT systems/2 '{"expected_version":1,"name":"x","description":""}'; api PUT active-system '{"system_id":1}'; api POST systems '{"name":"x","parent_id":1}'` | Three times `{"detail":"This system is archived.","code":"archived"} 409` | cli | pending |
| 17 | Unarchiving brings both back | `api POST systems/1/unarchive '{"expected_version":2}'; api GET systems` | Status 200 with `"archived_at":null` and `"version":3`, then a list with ids 1, 2 and 3 | cli | pending |
| 18 | Nothing can be deleted | `api DELETE systems/1; api DELETE active-system` | Two times `{"detail":"Method Not Allowed"} 405` | cli | pending |
| 19 | Systems and the active one survive a restart | Stop the app with Ctrl+C and start it again with only the `MILES_DB_PATH=...` line. Then: `api GET active-system; api GET systems` | `{"system_id":3} 200`, then ids 1, 2 and 3 as before | cli | pending |
| 20 | The active system can be cleared | `api PUT active-system '{"system_id":null}'; api GET active-system` | Two times `{"system_id":null} 200` | cli | pending |
| 21 | The automated tests pass | `uv run pytest -q tests/test_api_systems.py tests/test_systems_service.py tests/test_systems_examples.py tests/test_systems_imports.py tests/test_api_imports.py; echo "exit $?"` | No failures, and the last line is `exit 0` | cli | pending |
| 22 | The docs describe the model, the routes and the version rule | `grep -c '^. .[GP][A-Z]* /' docs/systems-framework.md; grep -c '^## Model' docs/systems-framework.md; grep -o 'A write that depends on what the caller last read is compare-and-set' docs/conventions/backend.md` | `8`, `1`, then the sentence `A write that depends on what the caller last read is compare-and-set` | cli | pending |

### Verification run
- Skipped (this is a cloud run (/autoship-cloud), which never runs Verify; /autoship-land can run it on the laptop)

## 8. Ready to merge?
Yes. No further changes are suggested on this branch. The follow-ups in §4 can wait for later tasks of the epic.

## Cloud handoff
Issue: #112
PR: #346
Branch: feat/issue-112-systems-service
Base: main
Plan: plan/issue-112-systems-service.md
Reviewed: 1735755399db8f56b4634bae53961ca2a7bc9198
Needs Verify: none
