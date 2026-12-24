# PR #334: Leave today out of the weekly average

Issue #316, epic #121. Plan: [`plan/issue-316-average-without-today.md`](../../plan/issue-316-average-without-today.md).

## 1. Criticality
Criticality: med

- Technical risk: low. If this were wrong, the Hours screen would show a wrong average. Nothing is stored, because every figure is worked out when the screen loads, so reverting the PR would put it right. The change is one condition in one module, and tests cover every case the issue names.
- Design decisions: med. It changes what the average on the Hours screen means (§3.1), a figure of the product's main measure. The owner will notice it but won't have to rethink how the timer works.
- Considered higher: high on design, because a default behind a core measure changes. It didn't apply: the totals, days off and the tile stay as they were, and the owner made this decision in the issue.
- Criteria resting only on testing-table rows: none

## 2. What was built

### 2.1 An average that doesn't sink every morning
The Hours screen shows an average per working day for the current week. Today used to count as a full day from midnight, so the average fell each morning and only recovered as the day was worked.

It now covers finished days only: Monday to yesterday, minus days off. A finished day with no work still counts and pulls the average down, as it should. On a Monday, or when every finished day was a day off, there is no average and the tile shows its dash. When a run crosses midnight into today, only the part before midnight counts. The change is in `read_hours` in `src/miles/timer/totals.py`.

### 2.2 What stays the same
Today's total and this week's total still include today. The tile, its label and the shape of the `GET /api/hours` answer are unchanged.

### 2.3 Built vs. planned
Built as planned, with no divergence. The review added one correction to a code comment in `frontend/src/api/hours.ts`, which now says the average is null when the week has no finished working day yet.

## 3. Design decisions

### 3.1 The average covers finished days only
- **Component:** the average tile on the Hours screen, part of the epic's main measure.
- **Before:** today counted, so the average read low until the day's work was done. On a Monday it was that day's total so far.
- **After:** the average stays steady during the day. Work done today shows in it from tomorrow. On a Monday there is a dash.
- **Who chose:** the owner, in issue #316, replacing the earlier assumption A7 in the scope.

### 3.2 The number of working days also leaves today out
- **Component:** the `working_days` field in `GET /api/hours`. No screen shows it, so the owner sees no difference.
- **Before and after:** on a Wednesday with no days off it was 3 and is now 2. It is still the number the average is divided by.
- **Who chose:** the planner, as an `ASSUMED:` in the plan. The alternative, still counting today, would leave the field and the average disagreeing.

## 4. Technical notes
- **Average times working days no longer equals the week's total.** The total includes today and work on days off; the average doesn't. Code that needs a total must read `week_seconds`. If someone multiplied instead, the owner would see too few hours.
- **No average is null, not 0.** This now happens every Monday. A new screen that treated it as 0 would tell the owner that no work was done. The current tile already shows a dash, and a test covers it.
- **The T5 entry in the epic's `tasks.md` still says "Monday to today".** The plan leaves it as the record of what T5 built. The scope has the current rule.

## 5. Check before merging
- **Manual rows not run:** the live-app row (P1) and the two Hours screen rows (H1, H2). Rows P2 to P15 gave the expected output for the executor, and P17 did while this summary was written, all on Linux rather than Git Bash on Windows.

## 6. Docs updated
- `docs/manual-tests/productive-hours.md`: added row 17, because no row covered today marked as a day off.
- No other doc needed a change: the implementation had already updated the scope, `docs/architecture.md`, `docs/conventions/backend.md` and both manual test pages.

## 7. Manual testing for this branch

`P` rows are from [`productive-hours.md`](../manual-tests/productive-hours.md) and `H` rows from [`hours-section.md`](../manual-tests/hours-section.md), with their row numbers there. Run that page's setup block first.

| Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|
| P1: The running app answers for the computer's own today | `. "$TEMP/miles-pr305/env.sh"; rm -rf "$W/h"; (MILES_PORT=8775 .venv/Scripts/miles serve >"$W/serve.log" 2>&1 & echo $! >"$W/pid"); for i in $(seq 30); do curl -sf http://127.0.0.1:8775/api/health >/dev/null && break; sleep 1; done; curl -s http://127.0.0.1:8775/api/hours; echo; date +%F; kill $(cat "$W/pid")` | JSON with `day` equal to the date printed below it, `week_start` the Monday on or before it, `today_seconds`, `week_seconds` and `off_task_today_seconds` all `0`, `average_seconds` `null` on a Monday and `0` otherwise, `working_days` 0 on a Monday up to 6 on a Sunday, and `flagged` `false` | cli | pending |
| P2: With nothing stored, every finished day this week is still a working day | `. "$TEMP/miles-pr305/env.sh"; h Pacific/Auckland 2030-01-16T18:00` | `day=2030-01-16 week_start=2030-01-14 flagged=False`, then `today=0 week=0 working_days=2 average=0 off_task=0` | cli | pending |
| P3: Pauses are left out of a day of three runs and two pauses, and only the off-task pause counts as off task | `. "$TEMP/miles-pr305/env.sh"; h Pacific/Auckland 2030-01-16T18:00 "run 2030-01-16T09:00 2030-01-16T11:00" "needs 2030-01-16T09:30 2030-01-16T09:40" "run 2030-01-16T12:00 2030-01-16T13:00" "off_task 2030-01-16T12:15 2030-01-16T12:35" "run 2030-01-16T14:00 2030-01-16T14:45"` | `day=2030-01-16 week_start=2030-01-14 flagged=False`, then `today=11700 week=11700 working_days=2 average=0 off_task=1200` | cli | pending |
| P4: A run and a pause across midnight are split between the two days | `. "$TEMP/miles-pr305/env.sh"; h Pacific/Auckland 2030-01-16T18:00 "run 2030-01-15T23:00 2030-01-16T01:00" "off_task 2030-01-15T23:50 2030-01-16T00:10"` | `day=2030-01-16 week_start=2030-01-14 flagged=False`, then `today=3000 week=6000 working_days=2 average=1500 off_task=600` | cli | pending |
| P5: Only the part of a run after Sunday midnight counts in the new week | `. "$TEMP/miles-pr305/env.sh"; h Europe/London 2030-01-16T18:00 "run 2030-01-13T23:00 2030-01-14T02:00"` | `day=2030-01-16 week_start=2030-01-14 flagged=False`, then `today=0 week=7200 working_days=2 average=3600 off_task=0` | cli | pending |
| P6: An open run and an open off-task pause count up to now | `. "$TEMP/miles-pr305/env.sh"; h Pacific/Auckland 2030-01-16T18:00 "run 2030-01-16T16:00 open" "off_task 2030-01-16T17:30 open"` | `day=2030-01-16 week_start=2030-01-14 flagged=False`, then `today=5400 week=5400 working_days=2 average=0 off_task=1800` | cli | pending |
| P7: A run left going for over 3 hours is flagged and adds nothing, its earlier hour included | `. "$TEMP/miles-pr305/env.sh"; h Pacific/Auckland 2030-01-16T18:00 "run 2030-01-16T09:00 2030-01-16T10:00" "run 2030-01-16T11:00 open" "needs 2030-01-16T12:00 2030-01-16T12:10"` | `day=2030-01-16 week_start=2030-01-14 flagged=True`, then `today=3600 week=3600 working_days=2 average=0 off_task=0` (the finished run only) | cli | pending |
| P8: A run going for exactly 3 hours still counts | `. "$TEMP/miles-pr305/env.sh"; h Pacific/Auckland 2030-01-16T18:00 "run 2030-01-16T15:00 open"` | `day=2030-01-16 week_start=2030-01-14 flagged=False`, then `today=10800 week=10800 working_days=2 average=0 off_task=0` | cli | pending |
| P9: Work on a day off is in the week's total but not in the average | `. "$TEMP/miles-pr305/env.sh"; h Pacific/Auckland 2030-01-16T18:00 "dayoff 2030-01-15" "run 2030-01-14T09:00 2030-01-14T11:00" "run 2030-01-15T09:00 2030-01-15T12:00"` | `day=2030-01-16 week_start=2030-01-14 flagged=False`, then `today=0 week=18000 working_days=1 average=7200 off_task=0` | cli | pending |
| P10: On a Monday there is no average, and today's time is still in the totals | `. "$TEMP/miles-pr305/env.sh"; h Pacific/Auckland 2030-01-14T18:00 "run 2030-01-14T09:00 2030-01-14T10:00"` | `day=2030-01-14 week_start=2030-01-14 flagged=False`, then `today=3600 week=3600 working_days=0 average=None off_task=0` | cli | pending |
| P11: Time covered by two runs counts once | `. "$TEMP/miles-pr305/env.sh"; h Pacific/Auckland 2030-01-16T18:00 "run 2030-01-16T09:00 2030-01-16T11:00" "run 2030-01-16T10:00 2030-01-16T12:00"` | `day=2030-01-16 week_start=2030-01-14 flagged=False`, then `today=10800 week=10800 working_days=2 average=0 off_task=0` (3 hours, not 4) | cli | pending |
| P12: Time stamped later than today is left out | `. "$TEMP/miles-pr305/env.sh"; h Pacific/Auckland 2030-01-16T18:00 "run 2030-01-16T17:00 2030-01-16T17:30" "run 2030-01-17T09:00 2030-01-17T10:00"` | `day=2030-01-16 week_start=2030-01-14 flagged=False`, then `today=1800 week=1800 working_days=2 average=0 off_task=0` | cli | pending |
| P13: The day the clocks go forward has 23 hours, and an average is rounded down | `. "$TEMP/miles-pr305/env.sh"; h Pacific/Auckland 2030-09-29T23:30 "run 2030-09-29T00:00 2030-09-30T00:00" "run 2030-09-23T09:00 2030-09-23T10:00:05"` | `day=2030-09-29 week_start=2030-09-23 flagged=False`, then `today=82800 week=86405 working_days=6 average=600 off_task=0` | cli | pending |
| P14: The day the clocks go back has 25 hours | `. "$TEMP/miles-pr305/env.sh"; h Europe/London 2030-10-27T23:30 "run 2030-10-27T00:00 2030-10-28T00:00"` | `day=2030-10-27 week_start=2030-10-21 flagged=False`, then `today=90000 week=90000 working_days=6 average=0 off_task=0` | cli | pending |
| P15: With every finished day off there is no average | `. "$TEMP/miles-pr305/env.sh"; h Pacific/Auckland 2030-01-16T18:00 "dayoff 2030-01-14" "dayoff 2030-01-15" "run 2030-01-16T09:00 2030-01-16T10:00"` | `day=2030-01-16 week_start=2030-01-14 flagged=False`, then `today=3600 week=3600 working_days=0 average=None off_task=0` | cli | pending |
| P17: Marking today as a day off doesn't change the average | `. "$TEMP/miles-pr305/env.sh"; h Pacific/Auckland 2030-01-16T18:00 "dayoff 2030-01-16" "run 2030-01-14T09:00 2030-01-14T11:00" "run 2030-01-16T09:00 2030-01-16T10:00"` | `day=2030-01-16 week_start=2030-01-14 flagged=False`, then `today=3600 week=10800 working_days=2 average=3600 off_task=0` (the same without the `dayoff` step) | cli | pending |
| H1: Four tiles show the hours | `. "$TEMP/miles-pr317/env.sh"; seed work`, then open `/hours` | The heading `Hours`, then four tiles in this order, with the times the command printed: `Today`, `This week`, `Average per working day`, `Off task today`. No line about a flagged run | browser | pending |
| H2: No working day gives a dash | `. "$TEMP/miles-pr317/env.sh"; seed daysoff`, then open `/hours` | `Average per working day` shows `–`. The other three tiles show times | browser | pending |

### Verification run
- Skipped (--skip-verify)

## 8. Ready to merge?
Yes. The review approved it after one round, and `npm run check` passes with the comment fix in place. No further changes suggested.

## Cloud handoff
Issue: #316
PR: #334
Branch: feat/issue-316-average-without-today
Base: main
Plan: plan/issue-316-average-without-today.md
Reviewed: 23dc354b02a241126fe3510280f7825189ef6f59
Needs Verify: none
