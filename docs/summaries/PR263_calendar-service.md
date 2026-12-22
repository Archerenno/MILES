# PR #263: calendar service, one pull at a time, wired into the app

Issue #162 (task T8 of epic #5). Plan: `plan/issue-162-calendar-service.md`.

## 1. Criticality
Criticality: med

- Technical risk: med. The change adds a background thread to the app and touches the shared start and stop of MILES. If it were wrong, MILES could be slow to close, or a pull could stop working until a restart. Reverting the PR would put either right: no real provider exists, so no real data is read or stored, and there is no migration.
- Design decisions: low. Nothing here is visible to the owner yet (see §3).
- Considered higher: high, because the calendar will hold private data and this decides what reaches the log and the status. It doesn't apply: no real calendar can be read yet, only error class names are logged, and the status holds fixed names. Tests check both.
- Criteria resting only on testing-table rows: none

## 2. What was built

### 2.1 Pulling without freezing MILES
Asking Google or Apple for events can take seconds, so it can't happen while a screen is waiting. The coordinator (`src/miles/calendar/coordinator.py`) does it on one background thread, Google first, then iCloud. A second request during a pull is told that nothing new started. One source's failure doesn't stop the other.

### 2.2 Saying how each source stands
The service (`src/miles/calendar/service.py`) is the one object the app holds for the calendar. It reports both sources in a fixed order: whether each is set up, needs a sign-in, has never been pulled, or how its last pull went. It also gives the last attempt, the last success and the dates covered. The last result is stored, so it survives a restart. The service can also start a pull of every source that is set up.

### 2.3 Closing MILES during a pull
On stopping, MILES starts no more pulls and waits at most 1 second for the running one. A pull still waiting for its answer is abandoned. If the answer comes later, it isn't stored, because the stop is checked again between the answer and the write (`pull_source` in `src/miles/calendar/store.py`).

### 2.4 Room for the real providers and for tests
`build_providers` in `src/miles/calendar/providers.py` is where the real Google and iCloud connections will be built. It returns none for now, so MILES contacts nothing. Tests pass fakes through `create_app(..., calendar_providers=...)`, and routes will take the service with `CalendarDep`.

### 2.5 Compared with the plan
Built as planned, with no divergence. The issue's documentation changes are in this summary's commit, because Execute doesn't edit the permanent docs.

## 3. Design decisions
None that the owner experiences: no screen or route uses the service yet. The planner made these assumptions, which will shape what a later status screen shows:

- 3.1 An unexpected error in a provider shows as `rejected`, the same as an unreadable answer. Otherwise the source would go on showing its old result, and automatic pulling (#163) would have no attempt time from which to wait.
- 3.2 A source that is set up but has no provider yet shows its usual state, such as `never_pulled`, and a refresh starts nothing for it. This ends when #166 and #168 land.
- 3.3 A source that is no longer set up still shows its last times and covered dates, because its stored events are still served.
- 3.4 A refresh also answers "not started" while MILES is stopping.
- 3.5 A fake provider passed by a test counts as set up and needs no Google token. This affects tests only.

## 4. Technical notes
- 4.1 **A provider that never returns blocks all later pulls** until MILES restarts, and the status keeps saying a pull is running. The real providers need a timeout on every network call. Recorded as a hazard in `docs/architecture.md`.
- 4.2 **Setup is checked once, at start.** New iCloud settings or a new Google client file need a restart. The Google token is checked at every status call, so a sign-in shows at once.
- 4.3 **The thread can't keep MILES open.** It is a daemon thread, so a stuck network call ends with the process.
- 4.4 **One review round**, approved with documentation fixes only, which are applied here.

## 5. Check before merging
Nothing needs the owner's check. The assumptions in §3 can be changed later without touching stored data.

## 6. Docs updated
- `docs/architecture.md`: the service and provider factory in "Where code goes" and the start-up diagram, the pull thread as the one background job, and the hazard in §4.1.
- `README.md`: the calendar service at start and stop, the test-only argument, and how to use the service and its fixtures.
- `docs/TODO.md`: the #162 note is done, so its remaining part now points to #163. New note for #166 and #168.
- `docs/TESTING_AND_EVALUATION.md`: new section 47, and a stale line in section 45.

## 7. Manual testing for this branch
Setup: run the block at the top of section 47 of `docs/TESTING_AND_EVALUATION.md` once. It creates the `check` command used below.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | With nothing set up, MILES starts normally, starts no pull and names what is missing | `. "$TEMP/miles-pr263/env.sh"; check plain` | `health: 200`, `refresh: False`, `google=not_configured icloud=not_configured pulling=False`, `google missing google_oauth_client.json`, `icloud missing MILES_ICLOUD_USERNAME, MILES_ICLOUD_APP_PASSWORD` | cli | ✅ auto: health 200, refresh False, both not_configured, both missing lines as expected |
| 2 | A second refresh during a pull starts nothing, and iCloud waits for Google | `. "$TEMP/miles-pr263/env.sh"; check twice` | `refresh: True`, `refresh: False`, `google=never_pulled icloud=never_pulled pulling=True`, `icloud asked: 0`, `google=ok icloud=ok pulling=False`, `asked: 1 1` | cli | ✅ auto: refresh True then False, pulling=True with icloud asked 0, then both ok, asked 1 1 |
| 3 | Each result of a pull shows as the source's state, and a Google failure doesn't stop iCloud | `. "$TEMP/miles-pr263/env.sh"; check outcomes` | Seven lines. The first is `google=never_pulled icloud=never_pulled pulling=False`. In the next six, Google is `needs_sign_in`, `auth_failed`, `unreachable`, `rejected`, `partial` and `ok`, in that order, with `icloud=ok` each time | cli | ✅ auto: seven lines, Google states in the listed order, icloud=ok each time |
| 4 | An unexpected error in a provider shows as `rejected`, is logged by class name only, and MILES and the other source carry on | `. "$TEMP/miles-pr263/env.sh"; check broken` | `log: the google pull failed: KeyError`, `refresh: True`, `google=rejected icloud=ok pulling=False`, `attempt stored: True success: None`, `health: 200`. `made-up-secret` appears nowhere | cli | ✅ auto: KeyError logged by class name, google=rejected icloud=ok, success None, health 200, no made-up-secret in output |
| 5 | Google that is set up but not signed in says so, and a token is noticed without a restart. No real provider exists yet, so no pull starts | `. "$TEMP/miles-pr263/env.sh"; check token` | `google=needs_sign_in icloud=not_configured pulling=False`, `google=never_pulled icloud=not_configured pulling=False`, `refresh: False` | cli | ✅ auto: needs_sign_in, then never_pulled after token written, refresh False |
| 6 | The last result survives a restart | `. "$TEMP/miles-pr263/env.sh"; check restart` | `refresh: True`, then, from the restarted app, `google=ok icloud=ok pulling=False` | cli | ✅ auto: refresh True, restarted app shows both ok |
| 7 | Stopping during a stuck pull is quick, stores nothing, doesn't go on to iCloud and allows no new pull | `. "$TEMP/miles-pr263/env.sh"; check stop` | `stopped within 2 seconds: True`, `thread ended: True`, `rows written: 0`, `icloud asked: 0`, `refresh: False` | cli | ✅ auto: stopped within 2 s, thread ended, 0 rows, icloud asked 0, refresh False |
| 8 | The automated tests pass, including `storage_failed` and the import rules | `uv run --frozen pytest -q tests/test_calendar_service.py tests/test_calendar_store.py tests/test_calendar_imports.py tests/test_api_imports.py; echo "exit $?"` | Every test passes (93 at the time of writing) and the last line is `exit 0` | cli | ✅ auto: 93 passed, exit 0 |

### Verification run
- Commit: 2b3c414 · Date: 2026-12-23 · Result: PASS
- ✅ 8 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Ready to merge? / Suggested further changes?
Ready to merge once Verify passes. No further changes suggested.
