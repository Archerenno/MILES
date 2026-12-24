# PR #307: focus timer routes and the activity entry for a finished run

Issue #289 (T4 of #121). Plan: `plan/issue-289-timer-routes.md`.

## 1. Criticality
Criticality: med

- Technical risk: med. This is the first way to write focus runs from outside the code. If it were wrong, an action could report failure after it was stored, leave the database locked for other features, or put a wrong length in the activity history. The change spans several modules and adds a caller to two shared pieces (`guarded_commit`, `record`), and it needed a revision (§2.5). Reverting the PR stops all of it, and no real run exists yet because no screen uses the routes.
- Design decisions: med. The timer becomes usable by a client, and finished runs join the activity history (§3.1, §3.2). The owner sees nothing new until a screen is built.
- Considered higher: high, on technical risk, because activity entries can't be corrected later, and on design, because the timer is a core capability. Neither applies: no real data is stored until a screen calls the routes, and the timer first works for the owner end to end in that later task.
- Criteria resting only on testing-table rows: 11 (the documentation updates; every behaviour has an automated test)

## 2. What was built

### 2.1 Using the timer from outside the code
The timer's rules already existed (PR #304), but nothing could reach them. A screen, or later the phone app, can now ask for the timer's state and start, pause, resume, stop or fix a run. Each request answers with the resulting state, so the screen needs no second request. The code is in `src/miles/api/timer.py`.

### 2.2 When an action doesn't fit
Stopping a timer that isn't running, or pausing one that was left going for over 3 hours, is refused with a fixed code the screen can act on. Nothing is stored. The refused action had already reserved the database for writing, so the route releases it at once; otherwise other features would have to wait.

### 2.3 Finished runs in the activity history
When a run is stopped or fixed, one `work_run` entry is added with the run's id, its time on task and its start. It is written after the run itself is saved, and losing it never makes the stop fail. A run fixed days later is still recorded, under the day it started.

### 2.4 Compared with the plan
Built as planned, with no divergence.

### 2.5 Review history
- **Round 1:** approved, with one docs fix.
- **Thorough review:** declined, because the branch had a merge conflict with main in `src/miles/api/router.py`. PRs #305 (hours totals) and #306 (days off) had merged and registered their routes in the same place.
- **Revision (`3345ab2`):** merged main into the branch and kept all three sets of routes. The timer's behaviour didn't change, and `npm run check` passed.
- **New review round:** approved, with one docs fix, because the days-off routes now use the shared commit guard too (§6).

## 3. Design decisions

### 3.1 One history entry per finished run, none per pause
Component: activity history, which later reviews of the owner's habits build on. Before, `docs/TODO.md` expected an entry for each run and each pause. Now only a finished run is recorded, and pauses stay in the timer's own table. Chosen by the issue and scope.

### 3.2 A lost entry doesn't stop the action
Component: focus timer. If the history can't be written, the run is still saved and the owner isn't told, so the history can occasionally miss a run that the timer's own table has. Chosen by the scope; the general trade-off is already in `docs/TODO.md` for the owner to confirm.

### 3.3 Planner assumptions
None changes how the owner works.
- ASSUMED: the state always has every field, null when it doesn't apply, and leaves out the service's `pause_id` (scope §3.6 lists the fields without it).
- ASSUMED: `minutes` in a fix is required and must be a JSON whole number, because a fix is permanent. A missing value must not silently keep nothing.
- ASSUMED: a 422 for an extra field names that field in `loc`, as every route does; no sent value is repeated. Changing the app-wide handler is outside this task.

## 4. Technical notes

- **Nothing can fail after the save.** Stop and fix answer an idle state they build themselves. Reading it back could fail, and the owner would see an error for a stop that had worked.
- **Failed saves.** All five actions use the shared commit guard, so a failed save stores nothing and leaves no lock. Without it, later writes elsewhere in MILES would wait 5 seconds and fail.
- **An extra field's name is repeated.** The third assumption means a misspelt field name appears in the error answer; its value doesn't.

## 5. Check before merging

Nothing needs a decision. The assumptions in §3.3 are the only choices the issue didn't settle.

## 6. Docs updated

- `docs/TODO.md` line 81: the docs fixes from both review rounds, applied word for word. The routes that use the commit guard now read "the lapse, reason, timer and days-off routes (`guarded_commit` in `src/miles/api/commit.py`)".
- `docs/architecture.md`: the route line now holds the lasting facts from §3.3 and §4.
- `docs/manual-tests/focus-timer-routes.md`: new, the table in §7 with its setup.
- `docs/manual-tests/focus-timer-runs.md`, `docs/manual-tests/commit-guard.md`: no longer say that no route uses the timer, or that only two routes use the guard.
- `docs/TESTING_AND_EVALUATION.md`: the list of kinds has three, and `record` has a real caller.

## 7. Manual testing for this branch

Run the setup block in [`docs/manual-tests/focus-timer-routes.md`](../manual-tests/focus-timer-routes.md) first; it also explains the steps. Each row starts its own backend, so the UI dev server isn't needed.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | With nothing running, the timer is idle and still gives every field | `. "$TEMP/miles-pr307/env.sh"; new idle; t get keys; stop` | `idle run=None pause=None on_task=None interval=None`; `state as_of run_id started_at pause_kind stretch_started_at on_task_seconds interval_seconds` | cli | ✅ auto: idle line with all None; the eight keys as listed |
| 2 | A run goes from start to stop. Only the stop adds an activity entry, with the time on task and the run's start | `. "$TEMP/miles-pr307/env.sh"; new run; t start back=10 'pause={"kind":"off_task"}' back=5 resume entries back=7 stop entries get; stop` | `running run=1 pause=None on_task=0 interval=0`; `back 10`; `paused run=1 pause=off_task on_task=10 interval=10`; `back 5`; `running run=1 pause=None on_task=10 interval=0`; `entries 0`; `back 7`; `idle run=None pause=None on_task=None interval=None`; `entries 1 item=work_run/1 minutes=17 at_start=True`; the same `idle` line | cli | ✅ auto: all 10 lines matched; entries 0 before stop, then one work_run/1 entry, minutes=17 at_start=True |
| 3 | A needs pause doesn't restart the 15-minute interval | `. "$TEMP/miles-pr307/env.sh"; new needs; t start back=10 'pause={"kind":"needs"}' back=5 resume; stop` | The last line is `running run=1 pause=None on_task=10 interval=10` | cli | ✅ auto: last line `running run=1 pause=None on_task=10 interval=10` |
| 4 | An action that doesn't fit is a 409 with a fixed code, and stores nothing | `. "$TEMP/miles-pr307/env.sh"; new refused; t stop resume 'pause={"kind":"needs"}' 'fix={"minutes":0}' rows start start resume 'fix={"minutes":0}' 'pause={"kind":"needs"}' 'pause={"kind":"needs"}' rows entries; stop` | Four times `409 timer_not_running`; `runs [] pauses 0`; `running run=1 pause=None on_task=0 interval=0`; `409 timer_already_running`; `409 timer_not_paused`; `409 timer_not_flagged`; `paused run=1 pause=needs on_task=0 interval=0`; `409 timer_already_paused`; `runs [(1, None)] pauses 1`; `entries 0` | cli | ✅ auto: all 409 codes matched; runs [] pauses 0 first, runs [(1, None)] pauses 1 after, entries 0 |
| 5 | A run left going for over 3 hours is flagged, refuses everything but a fix, and adds no entry until then | `. "$TEMP/miles-pr307/env.sh"; new flagged; t start back=181 get start 'pause={"kind":"needs"}' resume stop entries 'fix={"minutes":25}' entries rows; stop` | `running run=1 pause=None on_task=0 interval=0`; `back 181`; `flagged run=1 pause=None on_task=0 interval=0`; four times `409 timer_needs_fix`; `entries 0`; `idle run=None pause=None on_task=None interval=None`; `entries 1 item=work_run/1 minutes=25 at_start=True`; `runs [(1, 'fixed')] pauses 0` | cli | ✅ auto: flagged, four `409 timer_needs_fix`, entries 0, then fix gave one entry minutes=25 and runs [(1, 'fixed')] pauses 0 |
| 6 | A run fixed days later is still recorded | `. "$TEMP/miles-pr307/env.sh"; new late; t start back=4320 'fix={"minutes":0}' entries; stop` | The last two lines are `idle run=None pause=None on_task=None interval=None` and `entries 1 item=work_run/1 minutes=0 at_start=True` | cli | ✅ auto: idle, then `entries 1 item=work_run/1 minutes=0 at_start=True` |
| 7 | A body with an extra field, or a wrong or missing value, is refused, stores nothing and repeats nothing sent | `. "$TEMP/miles-pr307/env.sh"; new bodies; t 'start={"at":"zebra"}' 'pause={}' 'pause={"kind":"zebra"}' 'fix={}' 'fix={"minutes":"5"}' 'fix={"minutes":181}' rows; curl -s -X POST -H "Content-Type: application/json" -d '{"kind":"zebra"}' "$BASE_URL/api/timer/pause" \| grep -c zebra; stop` | Six times `422 validation_failed`, with `['at'] extra_forbidden`, `['kind'] missing`, `['kind'] literal_error`, `['minutes'] missing`, `['minutes'] int_type` and `['minutes'] less_than_equal`; `runs [] pauses 0`; `0` | cli | ✅ auto: six 422s with the listed loc and type, runs [] pauses 0, grep count 0 |
| 8 | An open run is still open after the app restarts | `. "$TEMP/miles-pr307/env.sh"; new restart; t start back=20; stop; again; t get stop entries; stop` | `running run=1 pause=None on_task=0 interval=0`; `back 20`; `running run=1 pause=None on_task=20 interval=20`; `idle run=None pause=None on_task=None interval=None`; `entries 1 item=work_run/1 minutes=20 at_start=True` | cli | ✅ auto: after restart still running, on_task=20 interval=20; stop gave one entry minutes=20 |
| 9 | If the activity entry can't be stored, the stop still works | `. "$TEMP/miles-pr307/env.sh"; new lost; t start drop stop rows; stop; grep -c "An activity entry was not stored" "$LOG"` | `running run=1 pause=None on_task=0 interval=0`; `dropped`; `idle run=None pause=None on_task=None interval=None`; `runs [(1, 'stopped')] pauses 0`; `1` | cli | ✅ auto: stop answered idle after table drop, runs [(1, 'stopped')] pauses 0, log count 1 |
| 10 | The automated cases pass, including the failed commit and the released lock | `. "$TEMP/miles-pr307/env.sh"; uv run pytest -q tests/test_api_timer.py tests/test_activity_entries.py` | The last line contains `passed` and no `failed` or `error` | cli | ✅ auto: 149 passed, 1 warning (deprecation) |
| 11 | The docs describe the routes and the entry, and the old statements are gone | `grep -c "GET /api/timer" docs/architecture.md; grep -c "nothing calls .record. yet" docs/architecture.md; grep -c "one .work_run. entry per finished run" docs/TODO.md; grep -c "one entry per run and per pause" docs/TODO.md` | `1`; `0`; `1`; `0` | cli | ✅ auto: `1`; `0`; `1`; `0` |

### Verification run
- Commit: 22bdd20 · Date: 2026-12-24 · Result: PASS
- ✅ 11 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Recommendation

Ready to merge once Verify passes. No further changes suggested.
