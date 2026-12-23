# PR #265: calendar status and refresh routes (#164)

Issue: #164 (T10 of epic #5). Plan: `plan/issue-164-calendar-routes.md`.

## 1. Criticality
Criticality: med

- Technical risk: med. This is normal feature work: two new addresses, one of which starts a background calendar pull. The risk to name is a private value (Apple ID, password, event text) reaching an answer; the answers are built from a fixed list of fields, and a test plants marker values and finds none. Nothing is stored in a new format, and no real calendar provider exists yet, so no outside service can be contacted. More than one review round was needed (§5.3). Reverting the PR would put things right.
- Design decisions: low. No screen uses these addresses yet, so the owner sees no change (§3).
- Considered higher: high, for privacy, because the routes sit next to credentials and calendar data. It doesn't apply: the answers go only to this computer, hold codes and fixed names, and leave nothing behind after a revert.
- Criteria resting only on testing-table rows: none

## 2. What was built

### 2.1 Asking how the calendars stand
MILES already had a calendar service that knows whether Google and iCloud are set up and how their last pull went, but nothing outside the backend could ask it. `GET /api/calendar/status` now answers that. It always lists Google first and iCloud second, even when neither is set up, so a screen never has to handle a missing source. For a source that isn't set up, it names the file or setting that is missing, never its content.

### 2.2 Asking for a pull now
`POST /api/calendar/refresh` asks for every configured source to be read now. It answers at once instead of waiting for the pull, with the same status plus `started`. That is false when a pull is already running or when nothing is configured, so asking twice does no harm. The pull is started before the status is read, so the answer to a new pull normally already says that it is running.

### 2.3 Keeping other websites out
A web page on another site can make a browser send a simple form to a program on this computer. To stop that from starting pulls, the refresh accepts only an empty JSON object. Forms, plain text, a missing body and extra fields are refused with the standard MILES error before anything starts. This is now written down as the rule for every `POST` that has nothing to send.

### 2.4 Compared with the plan
Built as planned, with no divergence. The code is in `src/miles/api/calendar.py`, registered in `src/miles/api/router.py`. The README part of the issue was left to this step and is done (§6).

## 3. Design decisions
None: nothing the owner sees or does changes until a calendar screen uses these routes.

## 4. Technical notes

- **4.1 Refusals are 422 `validation_failed`** (planner, `ASSUMED:`). Every other route with a JSON body answers that way, so there is no new error code.
- **4.2 `application/*+json` counts as JSON** (planner, `ASSUMED:`). The web framework treats it so, and another site can't send it without the browser asking MILES first.
- **4.3 Extra fields are refused** (planner, `ASSUMED:`), because the issue says an empty object. The error names the extra field but never repeats its value.
- **4.4 A very fast pull could finish before the status is read.** The answer would then say `started: true` and `pulling: false`. Both are true, and a screen should read the status again anyway.
- **4.5 `signing_in` isn't a possible state yet.** It comes with the Google sign-in task (T16). The frontend's types already list it.

## 5. Anything the human should check

- **5.1 The `null` test gap is closed.** The automated `null` case used to repeat the bodiless case, because the test client sent no body for it. It now sends a real JSON `null`, which the route refuses.
- **5.2 The three assumptions** in §4.1 to §4.3.
- **5.3 Review history: three rounds.** Round 1 approved. The thorough review then declined, for two reasons: the branch conflicted with `main` once automatic pulls (PR #266) had merged, and in the privacy test an automatic pull could race with the pulls the test asks for. The revision merged `main` in and switched automatic pulls off in that test. Round 3 approved it.

## 6. Docs updated

- `README.md`: "Calendar routes", and the rule for a `POST` with nothing to send.
- `docs/architecture.md`: the two routes in the route list, and a pointer from the calendar service row.
- `docs/TESTING_AND_EVALUATION.md`: new §50; §47 no longer says that no route uses the service.
- `docs/TODO.md`: how far the frontend's calendar types have been compared with the routes.

## 7. Manual testing for this branch

Setup: see `docs/TESTING_AND_EVALUATION.md` §50. Rows 1 to 3 need the backend on port 8765; rows 4 to 6 need the setup block there.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | With nothing set up, the status lists Google then iCloud and names what is missing | `curl -s -w " %{http_code}\n" http://127.0.0.1:8765/api/calendar/status` | One line ending `200`, with `"pulling":false`. In `sources`, `google` (`work`) comes first with `"missing":["google_oauth_client.json"]`, then `icloud` (`personal`) with `"missing":["MILES_ICLOUD_USERNAME","MILES_ICLOUD_APP_PASSWORD"]`. Both have `"state":"not_configured"` and `"reason":"missing"` | cli | ✅ auto: 200, pulling false, google (work) then icloud (personal), both not_configured/missing with the expected missing names |
| 2 | With nothing set up, a refresh is accepted but starts nothing | `curl -s -w " %{http_code}\n" --json "{}" http://127.0.0.1:8765/api/calendar/refresh` | The status body plus `"started":false`, with `"pulling":false`, ending `202` | cli | ✅ auto: 202, same status body, started false, pulling false |
| 3 | A plain form post and a post with no body are refused with the MILES error body | `curl -s -w " %{http_code}\n" -d "ZQ=ZQ" http://127.0.0.1:8765/api/calendar/refresh; curl -s -w " %{http_code}\n" -X POST http://127.0.0.1:8765/api/calendar/refresh` | Two lines, each with `"detail":"The request isn't valid."` and `"code":"validation_failed"`, ending `422`. No `ZQ` | cli | ✅ auto: two 422 validation_failed lines with "The request isn't valid.", no ZQ |
| 4 | A second refresh during a pull starts nothing, and the status shows the result afterwards | `. "$TEMP/miles-pr265/env.sh"; check twice` | `202 started=True pulling=True google=never_pulled icloud=never_pulled`, `202 started=False pulling=True google=never_pulled icloud=never_pulled`, `200 started=None pulling=False google=ok icloud=ok`, `asked: 1 1` | cli | ✅ auto: the four expected lines, asked: 1 1 |
| 5 | With both sources ready to pull, anything but an empty JSON object is refused, isn't repeated and starts nothing | `. "$TEMP/miles-pr265/env.sh"; check refused` | Eight lines (`no body`, `form`, `object as form`, `plain text`, `no content type`, `extra field`, `list`, `null`), each ending `422 validation_failed ZQ=False`, then `asked: 0 0` | cli | ✅ auto: eight lines all 422 validation_failed ZQ=False, asked: 0 0 |
| 6 | No answer holds the Apple ID, the password, a calendar's name or a provider's detail | `. "$TEMP/miles-pr265/env.sh"; check private` | `200 started=None pulling=False google=ok icloud=auth_failed`, `leaked: False` | cli | ✅ auto: 200 google=ok icloud=auth_failed, leaked: False |
| 7 | The automated tests pass | `uv run --frozen pytest -q tests/test_api_calendar.py tests/test_api_imports.py; echo "exit $?"` | Every test passes (37 at the time of writing) and the last line is `exit 0` | cli | ✅ auto: 37 passed, exit 0 |

### Verification run
- Commit: 7742415 · Date: 2026-12-23 · Result: PASS
- ✅ 7 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Ready to merge?
Yes. After PR #266 (automatic pulls) was merged in, the privacy test was changed to switch automatic pulls off, so they can't race with it. The reviewer approved the result.

Still to do before the merge: Verify has to run the table in §7 on the revised branch.
