# PR #304: Focus timer run lifecycle

Issue #288 (T3 of epic #121). Plan: `plan/issue-288-timer-lifecycle.md`.

## 1. Criticality
Criticality: med

- Technical risk: med. This is normal feature work in one new package. A mistake would make work time count wrongly or refuse a valid action, but nothing in the app calls the package yet, so no real data depends on it. Reverting the PR would put everything right: there is no migration, new dependency, outside call or change to existing behaviour.
- Design decisions: low. The owner sees no change until the routes (T4) and screens (T8 onwards) exist. The rules in §3 become noticeable then.
- Considered higher: high, because these rules will decide how the owner's real work time is stored. It doesn't apply, because this PR stores no real data and the tables came in with PR #303. Low was also considered, but this is new core logic, not a refactor or a small fix.
- Criteria resting only on testing-table rows: 14 (the architecture doc lists the package)

## 2. What was built

### 2.1 The rules for a work run

The focus timer measures real productive hours, so something has to decide what counts as work and what happens when the owner forgets the timer. The new `miles.timer` package does that. A run can be started, paused for `needs` or `off_task`, resumed and stopped. Anything that doesn't fit the current state, such as resuming a timer that isn't paused, is refused with a fixed code and stores nothing (`runs.py`, `errors.py`).

Work time is the run's length minus its pauses. A separate count, the interval, tells #122 when a 15-minute stretch is up. It starts again after an off-task pause but not after a needs pause.

### 2.2 The forgotten timer

If the timer has been left in one stretch, running or paused, for more than 3 hours, it is flagged. The only thing allowed then is a fix, which keeps 0 to 180 minutes of that stretch (0 by default) and closes the run. Nothing watches in the background: the flag is worked out whenever the timer is read, so it is also right after a restart.

### 2.3 Compared with the plan

Everything planned was built, with no divergence from the plan. The plan itself differs from the scope on how racing requests are handled (§4.1). Routes, the activity entry, totals and screens belong to later tasks.

## 3. Design decisions

The scope chose the main rules: the 3-hour cap, the default fix of 0 and which pause resets the interval. The planner filled in these details. None is visible yet.

1. **ASSUMED: "just started"** means the run is running, has never been paused and has under 900 seconds on task. This needs no new number.
2. **ASSUMED: a flagged timer shows the time from before the forgotten stretch.** That is what the default fix keeps. A run left going for 4 hours with no pause therefore shows 0, not 4 hours.
3. **ASSUMED: an idle or flagged timer has no interval**, instead of an interval of zero, so #122 can't mistake it for a block under way.
4. **ASSUMED: if the clock goes back, a new pause also starts no earlier than the current stretch.** Otherwise a length could be negative or pauses could overlap.
5. **ASSUMED: a new run isn't moved to after the previous run's end when the clock was set back.** The scope only rules out negative lengths (see §4.3).

## 4. Technical notes and risks

### 4.1 Racing requests

Two requests can arrive together, for example from the window and a browser tab. The scope (§3.3) suggested updating only a run that is still open and checking the row count. That would not stop a pause being added to a run that had just been stopped. Instead, each action takes the database's write lock before it reads, so the second request waits, then sees the first one's result. If this were wrong, the owner could end up with a finished run holding an open pause, and wrong hours.

### 4.2 The lock stays until the caller lets go

Actions never commit. After a refusal, the session still holds the write lock until it is rolled back or closed. T4's routes must do that promptly, or other saves in MILES would wait and could fail.

### 4.3 Overlapping runs

If the computer's clock is set back between two runs, the new run can overlap the previous one, and the overlap could be counted twice in the hours. T5 should bear this in mind; it is in `docs/TODO.md`.

### 4.4 Review and checks

Approved in the first review round. CI passes on the reviewed code.

## 5. Check before merging

- Whether you agree with the five assumptions in §3. All are cheap to change now.

## 6. Docs updated

- `docs/conventions/backend.md`: how to use the timer service, including the lock and the assumptions that later tasks rely on.
- `docs/TODO.md`: the overlap in §4.3.
- `docs/manual-tests/focus-timer-runs.md`: new, the table in §7 with its setup.
- `docs/manual-tests/focus-timer-tables.md`: no longer says that nothing uses the tables.
- `docs/architecture.md`: already updated by the implementation; no further change.

## 7. Manual testing for this branch

Run the setup block in `docs/manual-tests/focus-timer-runs.md` once first; it must end with `ready`. Each printed line is one step's result. A semicolon under "Expected output" separates lines.

| Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|
| 1. A run can be started, paused, resumed and stopped, and paused time doesn't count | `. "$TEMP/miles-pr304/env.sh"; t "09:00 read_state" "09:00 start" "09:20 pause needs" "09:30 resume" "09:50 stop" "09:50 read_state" "09:50 rows"` | `idle`; `running on_task=0 interval=0`; `paused on_task=1200 interval=1200`; `running on_task=1200 interval=1200`; `finished 09:50 on_task=2400`; `idle`; `run 09:00-09:50 stopped`; `pause 09:20-09:30 needs` | cli | ✅ auto: all 8 lines matched |
| 2. Stopping while paused ends the pause at the same moment | `. "$TEMP/miles-pr304/env.sh"; t "09:00 start" "09:20 pause off_task" "09:30 stop" "09:30 rows"` | The last three lines are `finished 09:30 on_task=1200`, `run 09:00-09:30 stopped` and `pause 09:20-09:30 off_task` | cli | ✅ auto: last three lines matched |
| 3. An action that doesn't fit the timer's state is refused and stores nothing | `. "$TEMP/miles-pr304/env.sh"; t "09:00 pause needs" "09:00 resume" "09:00 stop" "09:00 fix" "09:00 start" "09:01 start" "09:01 resume" "09:01 fix" "09:02 pause needs" "09:03 pause off_task" "09:03 start" "09:03 rows"` | `refused: timer_not_running` four times; `running on_task=0 interval=0`; `refused: timer_already_running`; `refused: timer_not_paused`; `refused: timer_not_flagged`; `paused on_task=120 interval=120`; `refused: timer_already_paused`; `refused: timer_already_running`; `run 09:00-open None`; `pause 09:02-open needs` | cli | ✅ auto: all 11 lines matched, nothing stored by refusals |
| 4. A run left going for more than 3 hours is flagged, and then only a fix is allowed | `. "$TEMP/miles-pr304/env.sh"; t "09:00 start" "12:00 read_state" "12:01 read_state" "12:01 start" "12:01 pause needs" "12:01 resume" "12:01 stop" "12:01 rows"` | `running on_task=0 interval=0`; `running on_task=10800 interval=10800`; `flagged on_task=0 interval=0`; `refused: timer_needs_fix` four times; `run 09:00-open None` | cli | ✅ auto: flagged after 3 h, four `timer_needs_fix` refusals |
| 5. A pause left going for more than 3 hours is flagged too, and the time before it still counts | `. "$TEMP/miles-pr304/env.sh"; t "09:00 start" "09:20 pause needs" "12:20 read_state" "12:21 read_state"` | The last two lines are `paused on_task=1200 interval=1200` and `flagged on_task=1200 interval=1200` | cli | ✅ auto: `paused` at 12:20, `flagged on_task=1200` at 12:21 |
| 6. A fix with no number keeps none of the time left going | `. "$TEMP/miles-pr304/env.sh"; t "09:00 start" "13:00 fix" "13:00 rows"` | `running on_task=0 interval=0`; `finished 09:00 on_task=0`; `run 09:00-09:00 fixed` | cli | ✅ auto: `finished 09:00 on_task=0`, `run 09:00-09:00 fixed` |
| 7. Fixing a forgotten pause ends the pause and the run together | `. "$TEMP/miles-pr304/env.sh"; t "09:00 start" "09:20 pause off_task" "13:00 fix 45" "13:00 rows"` | The last three lines are `finished 10:05 on_task=1200`, `run 09:00-10:05 fixed` and `pause 09:20-10:05 off_task` | cli | ✅ auto: last three lines matched |
| 8. A fix keeps 0 to 180 minutes and refuses any other number | `. "$TEMP/miles-pr304/env.sh"; t "09:00 start" "13:00 fix 181" "13:00 fix -1" "13:00 fix 180"` | `running on_task=0 interval=0`; `refused: invalid value` twice; `finished 12:00 on_task=10800` | cli | ✅ auto: 181 and -1 refused, 180 gave `on_task=10800` |
| 9. An off-task pause starts the interval again, and a needs pause doesn't | `. "$TEMP/miles-pr304/env.sh"; t "09:00 start" "09:10 pause needs" "09:15 resume" "09:20 read_state" "09:20 pause off_task" "09:30 resume" "09:35 read_state"` | `running on_task=0 interval=0`; `paused on_task=600 interval=600`; `running on_task=600 interval=600`; `running on_task=900 interval=900`; `paused on_task=900 interval=900`; `running on_task=900 interval=0`; `running on_task=1200 interval=300` | cli | ✅ auto: all 7 lines matched |
| 10. If the computer's clock goes back, no length is negative | `. "$TEMP/miles-pr304/env.sh"; t "09:00 start" "08:50 read_state" "08:50 stop" "08:50 rows"` | `running on_task=0 interval=0` twice; `finished 09:00 on_task=0`; `run 09:00-09:00 stopped` | cli | ✅ auto: no negative length, all lines matched |
| 11. The answers for the off-task prompts (#122): just started, the interval, and the length of an off-task pause | `. "$TEMP/miles-pr304/env.sh"; t "09:00 just_started" "09:00 start" "09:14 just_started" "09:15 just_started" "09:20 interval" "09:20 pause off_task" "09:30 off_task_pause_seconds 1" "09:30 resume" "09:30 off_task_pause_seconds 1" "13:00 interval"` | `False`; `running on_task=0 interval=0`; `True`; `False`; `1200`; `paused on_task=1200 interval=1200`; `None`; `running on_task=1200 interval=0`; `600`; `None` | cli | ✅ auto: all 10 lines matched |
| 12. Of two actions sent at the same moment, only the first one wins | `. "$TEMP/miles-pr304/env.sh"; t "09:00 race start start" "09:10 race stop pause:needs" "09:10 rows"` | `running on_task=0 interval=0`, a bar, `refused: timer_already_running`; then `finished 09:10 on_task=600`, a bar, `refused: timer_not_running`; then `run 09:00-09:10 stopped` and no pause line | cli | ✅ auto: second action refused in both races, no pause line |
| 13. The timer's rules load no web or window code | `. "$TEMP/miles-pr304/env.sh"; .venv/Scripts/python -c 'import sys, miles.timer.runs; print([m for m in ("fastapi", "starlette", "webview", "miles.api") if m in sys.modules])'` | `[]` | cli | ✅ auto: printed `[]` |
| 14. The architecture doc lists the package | `. "$TEMP/miles-pr304/env.sh"; grep -c "^. .miles.timer. ." docs/architecture.md` | `1` | cli | ✅ auto: printed `1` |

### Verification run
- Commit: 23aa1d8 · Date: 2026-12-24 · Result: PASS
- ✅ 14 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Recommendation

Ready to merge once the table in §7 passes. No further changes suggested.
