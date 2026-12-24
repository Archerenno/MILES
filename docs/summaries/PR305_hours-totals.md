# PR #305: Productive hours, daily and weekly totals

Issue #290 (T5 of epic #121). Plan: `plan/issue-290-hours-totals.md`.

## 1. Criticality
Criticality: med

- Technical risk: med. This is new feature work across the timer service and the API. The risk is a wrong number: hours shown too high or too low, which would mislead the owner about the epic's main measure. It only reads. Nothing derived is stored, so reverting or fixing the code puts every figure right, past ones included. One criterion (the docs list the route) has no automated test.
- Design decisions: med. It fixes what counts as a productive hour (§3.1 to §3.4), but no screen shows the figures yet.
- Considered higher: high on design, because this is the epic's main measure. It doesn't apply: the issue and scope set the rules, the planner only filled in rare cases, and the measure first works end to end with the Hours page (T11).
- Criteria resting only on testing-table rows: 15

## 2. What was built

The timer already stored when each work run and pause began and ended, but nothing could say how much work that adds up to. Asking `GET /api/hours` now gives today's date and the week's Monday, on-task time today and this week, the average per working day, today's off-task time, and whether a run was left going too long.

The answer is worked out afresh on each request (`read_hours` in `src/miles/timer/totals.py`). It takes the runs that touch this week, removes their pauses with the same arithmetic the timer uses, and cuts what is left at each local midnight. A session from 23:00 to 01:00 therefore gives an hour to each day, and one across Sunday night is shared between two weeks. Work still under way counts up to now. The cuts are exact moments rather than clock readings, so the 23 and 25 hour days when the clocks change come out right (`src/miles/timer/localday.py`).

**Compared with the plan:** no divergence. Counting overlapping runs once was added to the issue's criteria by the plan. Review approved it in the first round with nothing declined.

## 3. Design decisions

Before this PR there were no totals at all. These are the rules the owner will meet once the Hours page exists.

### 3.1 A forgotten timer counts for nothing until it is fixed
Core. A run left going for over 3 hours adds nothing, not even its earlier good stretches, and the answer says so. Totals can jump up once it is fixed. Chosen by the issue.

### 3.2 The average is per working day so far
Core. It divides by the days from Monday to today, minus days off. A day with no work pulls it down, and so does today from its first minute. Work on a day off adds to the week but not to the average. With no working days there is no average, rather than 0. Chosen by the issue.

### 3.3 Overlapping runs count once
Rare. `ASSUMED:` by the planner. If the computer's clock is set back between two runs, both can cover the same time. That time counts once, in the on-task and in the off-task totals each. Each run's own length and activity entry are unchanged. The alternative is adding them up; see §5.1.

### 3.4 Smaller planner assumptions
- `ASSUMED:` the week's total runs from Monday to the end of today. Time stamped later than today, possible only after a clock set-back, is left out until that day.
- `ASSUMED:` every total is rounded down to whole seconds, from the unrounded lengths. Today's figures can therefore add up to a second less than the week's.

## 4. Technical notes

- **One read.** Runs and pauses come from a single query, so a pause saved at the same moment can't be half seen. If this were wrong, a figure could be briefly off and right on the next request.
- **Clock set back during a run.** An open run never ends before its latest start, pause or resume, so hours already worked don't vanish.
- **Shared zone setting.** The route uses the activity route's time zone dependency, so tests override one thing. In use it is the computer's own zone. If the owner travels and the computer's zone changes, this week's days are cut at the new zone's midnights.
- **No new library, table or migration.** The timer package's import rule is why it has its own small local-day helper.

## 5. Check before merging

### 5.1 Open question for the owner
Overlapping runs may both be real work. Should shared time count once (as built, may read too low) or be added up (may read too high)? It matters only after a clock set-back and can be changed later, because nothing is stored. It is also in `docs/TODO.md`.

## 6. Docs updated

- `docs/architecture.md`: already updated by the implementation (where the code lives, and the route); nothing further needed.
- `docs/conventions/backend.md`: a "Productive hours" rule for code that uses the totals.
- `docs/TODO.md`: the open overlap note is now a decision for the owner to confirm.
- `docs/manual-tests/productive-hours.md`: new, with the setup and the table below.

## 7. Manual testing for this branch

Run the setup block in `docs/manual-tests/productive-hours.md` first. Lengths are in seconds.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | The running app answers for the computer's own today | `. "$TEMP/miles-pr305/env.sh"; rm -rf "$W/h"; (MILES_PORT=8775 .venv/Scripts/miles serve >"$W/serve.log" 2>&1 & echo $! >"$W/pid"); for i in $(seq 30); do curl -sf http://127.0.0.1:8775/api/health >/dev/null && break; sleep 1; done; curl -s http://127.0.0.1:8775/api/hours; echo; date +%F; kill $(cat "$W/pid")` | JSON with `day` equal to the date printed below it, `week_start` the Monday on or before it, `today_seconds`, `week_seconds`, `average_seconds` and `off_task_today_seconds` all `0`, `working_days` 1 on a Monday up to 7 on a Sunday, and `flagged` `false` | cli | ✅ auto: day 2026-12-24 = date, week_start 2026-12-21, all four lengths 0, working_days 4 (Thursday), flagged false |
| 2 | With nothing stored, every day so far this week is still a working day | `. "$TEMP/miles-pr305/env.sh"; h Pacific/Auckland 2030-01-16T18:00` | `day=2030-01-16 week_start=2030-01-14 flagged=False`, then `today=0 week=0 working_days=3 average=0 off_task=0` | cli | ✅ auto: today=0 week=0 working_days=3 average=0 off_task=0, flagged=False |
| 3 | Pauses are left out of a day of three runs and two pauses, and only the off-task pause counts as off task | `. "$TEMP/miles-pr305/env.sh"; h Pacific/Auckland 2030-01-16T18:00 "run 2030-01-16T09:00 2030-01-16T11:00" "needs 2030-01-16T09:30 2030-01-16T09:40" "run 2030-01-16T12:00 2030-01-16T13:00" "off_task 2030-01-16T12:15 2030-01-16T12:35" "run 2030-01-16T14:00 2030-01-16T14:45"` | `day=2030-01-16 week_start=2030-01-14 flagged=False`, then `today=11700 week=11700 working_days=3 average=3900 off_task=1200` | cli | ✅ auto: today=11700 week=11700 working_days=3 average=3900 off_task=1200, flagged=False |
| 4 | A run and a pause across midnight are split between the two days | `. "$TEMP/miles-pr305/env.sh"; h Pacific/Auckland 2030-01-16T18:00 "run 2030-01-15T23:00 2030-01-16T01:00" "off_task 2030-01-15T23:50 2030-01-16T00:10"` | `day=2030-01-16 week_start=2030-01-14 flagged=False`, then `today=3000 week=6000 working_days=3 average=2000 off_task=600` | cli | ✅ auto: today=3000 week=6000 working_days=3 average=2000 off_task=600, flagged=False |
| 5 | Only the part of a run after Sunday midnight counts in the new week | `. "$TEMP/miles-pr305/env.sh"; h Europe/London 2030-01-16T18:00 "run 2030-01-13T23:00 2030-01-14T02:00"` | `day=2030-01-16 week_start=2030-01-14 flagged=False`, then `today=0 week=7200 working_days=3 average=2400 off_task=0` | cli | ✅ auto: today=0 week=7200 working_days=3 average=2400 off_task=0, flagged=False |
| 6 | An open run and an open off-task pause count up to now | `. "$TEMP/miles-pr305/env.sh"; h Pacific/Auckland 2030-01-16T18:00 "run 2030-01-16T16:00 open" "off_task 2030-01-16T17:30 open"` | `day=2030-01-16 week_start=2030-01-14 flagged=False`, then `today=5400 week=5400 working_days=3 average=1800 off_task=1800` | cli | ✅ auto: today=5400 week=5400 working_days=3 average=1800 off_task=1800, flagged=False |
| 7 | A run left going for over 3 hours is flagged and adds nothing, its earlier hour included | `. "$TEMP/miles-pr305/env.sh"; h Pacific/Auckland 2030-01-16T18:00 "run 2030-01-16T09:00 2030-01-16T10:00" "run 2030-01-16T11:00 open" "needs 2030-01-16T12:00 2030-01-16T12:10"` | `day=2030-01-16 week_start=2030-01-14 flagged=True`, then `today=3600 week=3600 working_days=3 average=1200 off_task=0` (the finished run only) | cli | ✅ auto: flagged=True, today=3600 week=3600 working_days=3 average=1200 off_task=0 |
| 8 | A run going for exactly 3 hours still counts | `. "$TEMP/miles-pr305/env.sh"; h Pacific/Auckland 2030-01-16T18:00 "run 2030-01-16T15:00 open"` | `day=2030-01-16 week_start=2030-01-14 flagged=False`, then `today=10800 week=10800 working_days=3 average=3600 off_task=0` | cli | ✅ auto: today=10800 week=10800 working_days=3 average=3600 off_task=0, flagged=False |
| 9 | Work on a day off is in the week's total but not in the average | `. "$TEMP/miles-pr305/env.sh"; h Pacific/Auckland 2030-01-16T18:00 "dayoff 2030-01-15" "run 2030-01-14T09:00 2030-01-14T11:00" "run 2030-01-15T09:00 2030-01-15T12:00"` | `day=2030-01-16 week_start=2030-01-14 flagged=False`, then `today=0 week=18000 working_days=2 average=3600 off_task=0` | cli | ✅ auto: today=0 week=18000 working_days=2 average=3600 off_task=0, flagged=False |
| 10 | With no working days there is no average | `. "$TEMP/miles-pr305/env.sh"; h Pacific/Auckland 2030-01-14T18:00 "dayoff 2030-01-14" "run 2030-01-14T09:00 2030-01-14T10:00"` | `day=2030-01-14 week_start=2030-01-14 flagged=False`, then `today=3600 week=3600 working_days=0 average=None off_task=0` | cli | ✅ auto: today=3600 week=3600 working_days=0 average=None off_task=0, flagged=False |
| 11 | Time covered by two runs counts once | `. "$TEMP/miles-pr305/env.sh"; h Pacific/Auckland 2030-01-16T18:00 "run 2030-01-16T09:00 2030-01-16T11:00" "run 2030-01-16T10:00 2030-01-16T12:00"` | `day=2030-01-16 week_start=2030-01-14 flagged=False`, then `today=10800 week=10800 working_days=3 average=3600 off_task=0` (3 hours, not 4) | cli | ✅ auto: today=10800 week=10800 working_days=3 average=3600 off_task=0, flagged=False |
| 12 | Time stamped later than today is left out | `. "$TEMP/miles-pr305/env.sh"; h Pacific/Auckland 2030-01-16T18:00 "run 2030-01-16T17:00 2030-01-16T17:30" "run 2030-01-17T09:00 2030-01-17T10:00"` | `day=2030-01-16 week_start=2030-01-14 flagged=False`, then `today=1800 week=1800 working_days=3 average=600 off_task=0` | cli | ✅ auto: today=1800 week=1800 working_days=3 average=600 off_task=0, flagged=False |
| 13 | The day the clocks go forward has 23 hours, and an average is rounded down | `. "$TEMP/miles-pr305/env.sh"; h Pacific/Auckland 2030-09-29T23:30 "run 2030-09-29T00:00 2030-09-30T00:00"` | `day=2030-09-29 week_start=2030-09-23 flagged=False`, then `today=82800 week=82800 working_days=7 average=11828 off_task=0` | cli | ✅ auto: day=2030-09-29, today=82800 week=82800 working_days=7 average=11828 off_task=0 |
| 14 | The day the clocks go back has 25 hours | `. "$TEMP/miles-pr305/env.sh"; h Europe/London 2030-10-27T23:30 "run 2030-10-27T00:00 2030-10-28T00:00"` | `day=2030-10-27 week_start=2030-10-21 flagged=False`, then `today=90000 week=90000 working_days=7 average=12857 off_task=0` | cli | ✅ auto: day=2030-10-27, today=90000 week=90000 working_days=7 average=12857 off_task=0 |
| 15 | The architecture doc lists the route | `git grep -c "GET /api/hours" -- docs/architecture.md` | `docs/architecture.md:1` | cli | ✅ auto: `docs/architecture.md:1` |

### Verification run
- Commit: c77c175 · Date: 2026-12-24 · Result: PASS (re-run of all rows after a merge revision)
- ✅ 15 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Ready to merge?

Yes, once Verify passes. No further changes suggested; §5.1 doesn't block the merge.
