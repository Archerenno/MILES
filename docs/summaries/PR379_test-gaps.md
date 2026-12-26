# PR #379: Close known gaps in the automated tests

Issue #312. Plan: [`plan/issue-312-test-gaps.md`](../../plan/issue-312-test-gaps.md). Review approved it in the first round, and approved it again in one round after `main` was merged in (§2.7).

## 1. Criticality
Criticality: med

- Technical risk: low. Only tests, one test helper and docs change, so nothing the owner runs is different. If a test were wrong, a later fault could go unnoticed or a correct change could be blocked. Reverting the PR would put things right.
- Design decisions: low. Users experience no change (§3).
- Considered higher: med, because the offline guard is shared by every backend test and the proof that each new test notices a fault is done by hand. It didn't apply: the guard has its own tests, the change is test-only, and the breaking edits were repeated by the reviewer and again for this summary, including after the merge of `main`.
- Criteria resting only on testing-table rows: none
- Raised from low to med by /autoship-cloud (Step 6 floor): section 5 lists a check that couldn't be done here, the Windows run of `npm run check`. Both axes stay low.

## 2. What was built

### 2.1 The Host check is now tested in the cases checked only by hand before

MILES has no login, so it refuses any request that isn't addressed to this computer. That stops a website from reaching it through the browser. Four cases had no test, so a later change could have weakened them unnoticed. Now tests fail if a live connection (websocket) with a foreign address gets in, if a "forwarded" header can override the real address, if the check alters an error that a route produced itself, or if the activity history is left out of the check. MILES has no websocket yet, so that test adds a temporary one to a test copy of the app. These are in `tests/test_api_app.py`.

### 2.2 Two startup tests fail instead of hanging

Two tests check that MILES refuses to start, without showing secrets, after a failed database upgrade or a bad iCloud setting. If that refusal had stopped working, a real server would have started and the test run would never have ended. Both now fail at once with a short reason (`tests/test_cli.py`).

### 2.3 Tests can't look up outside computers by three older routes

The test suite blocks contact with other computers, so a forgotten fake can't send anything out. Three older ways of looking up a name or address went around that block. They are now refused too (`tests/conftest.py`, tested in `tests/test_isolation.py`).

### 2.4 Database failures give a plain error with nothing private in it

If the database fails while MILES records that a section was opened, or while it reads the AI budget, the answer should be a plain error 500. Tests now remove the table to force each failure. They check that the answer is only `Internal Server Error` and that the section or API key doesn't reach the log. A further test checks that the error's own text, which the server prints, doesn't show the section that was sent.

### 2.5 Every section's id and address is checked

The backend refuses a badly formed section id and the UI ignores that refusal, so a typing mistake would silently lose that section's history. Two sections with one id would share a history. A new test, `frontend/src/sections/registry.test.ts`, checks the real list of sections for both, and for two sections at one address.

### 2.6 Compared with the plan

Built as planned. One small addition: the test of the error's own text in §2.4. No new test revealed a fault in MILES.

### 2.7 Since the last summary

The PR couldn't merge because it and `main` had both changed the same place in `docs/TODO.md`. `main` was merged in, and both notes in that place were removed: the iCloud setting test gap, which this PR fixes (§2.2), and a note about a validator's name in the settings code, which PR #380 replaced. Nothing else was changed by hand, so this PR's own tests are the same as before. After the merge, `npm run check` passed on Linux: 4157 backend tests passed and 7 were skipped, and 774 frontend tests passed.

## 3. Design decisions

None. Nothing changes for users.

## 4. Technical notes

- **This computer's own name counts as outside.** A test that calls `socket.getfqdn()`, directly or through a library, now fails with the guard's error. The fix is to use `localhost` or a loopback address. No current test is affected.
- **One lookup is still not blocked:** `socket.getnameinfo`, which can also look up an outside address. I confirmed that the guard lets it through. The issue didn't list it. It is recorded in `docs/architecture.md` with the guard's other limits.
- **The guard's message ends in `:None` for these lookups**, because they have no port. This is only cosmetic.
- **`routes` on a section at `/` is still not detected.** The issue didn't ask for it, so it stays in `docs/TODO.md`.

## 5. Check before merging

- **Not run on Windows here.** The checks for this summary ran on Linux. `test_loopback_host_lookup_works` depends on how the computer resolves `localhost`, so it is the one most likely to behave differently. Run `npm run check` on the laptop.
- **ASSUMED (planner):** two section addresses count as the same if they differ only in letter case or a trailing slash, because the router treats them as one page.
- **ASSUMED (planner):** the guard also refuses a reverse lookup of this computer's own name (§4).

## 6. Docs updated

- `docs/architecture.md`: the guard's new coverage and remaining limits, and what the section test checks.
- `docs/manual-tests/test-gaps.md`: new page with rows 1 to 12 below.
- `docs/TESTING_AND_EVALUATION.md`: row 13 below, in section 2.
- `docs/TODO.md`: the implementation had already removed the closed entries and narrowed "Section registry limits". The later merge of main also removed the note about the blank-secret validator's name, which PR #380 made out of date.

## 7. Manual testing for this branch

Rows 1 to 12 need the setup block in [`docs/manual-tests/test-gaps.md`](../manual-tests/test-gaps.md), which sets `$T` and creates `break.py`. That script makes one breaking edit, runs the tests and restores the file. Run the rows one at a time from the worktree root, after `npm run setup`, with no uncommitted changes. A `warning:` line from uv can be ignored.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | A websocket that skips the Host check is noticed | `uv run python "$T/break.py" src/miles/api/host_check.py 'if allowed:' 'if allowed or scope["type"] == "websocket":' tests/test_api_app.py` | The only `FAILED` line names `test_a_websocket_with_a_foreign_host_is_refused`. The last line starts `1 failed` | cli | pending |
| 2 | Trusting `X-Forwarded-Host` or `Forwarded` is noticed | `uv run python "$T/break.py" src/miles/api/host_check.py '        check = Trusted' $'        h = scope.get("headers", [])\n        scope = dict(scope, headers=[(b"host", v.removeprefix(b"host=")) for k, v in h if b"forwarded" in k] + list(h))\n        check = Trusted' tests/test_api_app.py` | Four `FAILED` lines, two each for `test_a_forwarded_local_name_does_not_admit_a_foreign_host` and `test_a_forwarded_foreign_name_does_not_refuse_a_local_host`. The last line starts `4 failed` | cli | pending |
| 3 | Changing a route's own 400 is noticed | `uv run python "$T/break.py" src/miles/api/host_check.py 'await self.app(scope, receive, send)' 'await self.app(scope, receive, lambda m: send(dict(m, status=403) if m.get("status") == 400 else m))' tests/test_api_app.py` | The only `FAILED` line names `test_a_routes_own_400_passes_through_unchanged`. The last line starts `1 failed` | cli | pending |
| 4 | Leaving `/api/activity` out of the Host check is noticed | `uv run python "$T/break.py" src/miles/api/host_check.py 'if allowed:' 'if allowed or scope.get("path") == "/api/activity":' tests/test_api_app.py` | Every `FAILED` line names `test_the_host_check_runs_before_routing` with `/api/activity`. The last line starts `2 failed` | cli | pending |
| 5 | A start that skips the database upgrade fails its test instead of hanging it | `uv run python "$T/break.py" src/miles/cli.py 'migrate_to_head(settings)' 'pass' tests/test_cli.py test_any_other_upgrade_error_shows_only_its_type` | Within a few seconds, one `FAILED` line that names the test and ends with `Failed: built`, then `1 failed` | cli | pending |
| 6 | Renamed iCloud settings fail their test instead of hanging it | `uv run python "$T/break.py" src/miles/config.py icloud_ icloudx_ tests/test_cli.py test_a_bad_icloud_setting_is_named_but_its_value_is_not_shown` | Within a few seconds, one `FAILED` line that names the test and ends with `Failed: accepted`, then `1 failed` | cli | pending |
| 7 | A section open that answers with the database error is noticed | `uv run python "$T/break.py" src/miles/api/activity.py $'    entry = add_entry(session, "section_opened", item=("section", body.section))\n    session.commit()\n' $'    from fastapi import HTTPException\n    try:\n        entry = add_entry(session, "section_opened", item=("section", body.section))\n        session.commit()\n    except Exception as error:\n        raise HTTPException(500, str(error))\n' tests/test_api_activity_section_opens.py` | Two `FAILED` lines: `test_a_storage_failure_is_a_plain_500` and `test_the_exception_of_a_failed_write_shows_no_sent_value`. The last line starts `2 failed` | cli | pending |
| 8 | A database error that shows the values sent is noticed | `uv run python "$T/break.py" src/miles/db/engine.py 'hide_parameters=True' 'hide_parameters=False' tests/test_api_activity_section_opens.py` | The only `FAILED` line names `test_the_exception_of_a_failed_write_shows_no_sent_value`. The last line starts `1 failed` | cli | pending |
| 9 | A budget route that answers with the database error is noticed | `uv run python "$T/break.py" src/miles/api/ai.py '    return budget_response(budget_status(settings, engine))' $'    from fastapi import HTTPException\n    try:\n        return budget_response(budget_status(settings, engine))\n    except Exception as error:\n        raise HTTPException(500, str(error))' tests/test_api_ai.py` | The only `FAILED` line names `test_a_database_error_is_a_plain_500`. The last line starts `1 failed` | cli | pending |
| 10 | A section id with a capital, or longer than 40 characters, is noticed | `for id in Hours aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa; do uv run python "$T/break.py" frontend/src/sections/registry.ts 'id: "hours"' "id: \"$id\"" src/sections/registry.test.ts; done` | Twice: a `FAIL` line with `every section id is 1 to 40 lowercase letters, digits or hyphens`, and `Tests  1 failed \| 2 passed (3)` | cli | pending |
| 11 | Two sections with one id are noticed | `uv run python "$T/break.py" frontend/src/sections/registry.ts 'id: "hours"' 'id: "calendar"' src/sections/registry.test.ts` | A `FAIL` line with `no two sections share an id`, and `Tests  1 failed \| 2 passed (3)` | cli | pending |
| 12 | Two sections with one path are noticed, whatever the letter case or trailing slash | `uv run python "$T/break.py" frontend/src/sections/registry.ts 'path: "/hours"' 'path: "/Calendar/"' src/sections/registry.test.ts` | A `FAIL` line with `no two sections share a path`, and `Tests  1 failed \| 2 passed (3)` | cli | pending |
| 13 | A test that looks up another computer's name or address fails with the guard's error | `printf 'import socket\n\nimport pytest\n\n\n@pytest.mark.parametrize("name", ["gethostbyname", "gethostbyname_ex", "gethostbyaddr"])\ndef test_probe(name):\n    getattr(socket, name)("example.invalid")\n\n\ndef test_address():\n    socket.gethostbyaddr("192.0.2.1")\n\n\ndef test_local():\n    socket.gethostbyaddr("127.0.0.1")\n' > tests/test_tmp_probe.py; uv run --frozen pytest -q tests/test_tmp_probe.py; rm tests/test_tmp_probe.py` | `4 failed, 1 passed`. The output contains `OutsideConnectionRefused: tests may only connect to this computer; refused example.invalid:None` three times and `refused 192.0.2.1:None` once | cli | pending |

### Verification run

- Skipped (this is an /autoship-cloud run, which never runs Verify; it can run on the laptop through /autoship-land)

All 13 rows gave the expected output on Linux when run again after the merge of `main`. That isn't a Verify run, so they stay `pending`.

## 8. Ready to merge?

Yes. No further changes suggested. Optional later: block `socket.getnameinfo` in the guard too (§4).

## Cloud handoff
Issue: #312
PR: #379
Branch: feat/issue-312-test-gaps
Base: main
Plan: plan/issue-312-test-gaps.md
Reviewed: a08e358c8f294d8d5cf469190e6c2abff1b79cad
Needs Verify: none
