# PR #336: flag a forgotten timer after 4 hours instead of 3

Issue #321, epic #121 (T16). Plan: [`plan/issue-321-forgotten-timer-4-hours.md`](../../plan/issue-321-forgotten-timer-4-hours.md).

## 1. Criticality
Criticality: med

- Technical risk: med. The code change is two constants and one error message, and tests cover both sides of each limit. It is med for two reasons only: one acceptance criterion, that no text still states the old limit, has no automated test (row 9 is its only check), and more than one review round was needed. If the limit were wrong, real work would be flagged too early, or a forgotten timer would be counted for longer. No stored data is rewritten, and reverting the PR restores the old limit.
- Design decisions: med. It moves a limit in how productive time is counted, which is core, but the way flagging and fixing work stays the same (§3.1).
- Considered higher: high on design, because a rule the owner relies on changes. It doesn't apply: the owner chose this value, and how the timer works is the same with a different number.
- Criteria resting only on testing-table rows: 9

## 2. What was built

A timer that nobody stops would otherwise count a whole evening as work. MILES therefore flags a run when too long passes without a start, pause or resume. A flagged run counts for nothing until the owner says how many minutes of that last stretch to keep.

The old limit was 3 hours. The owner normally works up to 4 hours without a break, so real work could be flagged. The limit is now 4 hours: exactly 4 hours is still fine, and anything longer is flagged. A fix can keep up to 240 minutes, so the whole stretch up to the limit can be kept.

Both numbers are constants in `src/miles/timer/rules.py`, and the API's own limit follows from them. The message for a refused number now takes its limit from the constant too, so it can't go out of date.

**Against the plan:** no divergence. After the first approval, a later review asked for current main to be merged in. That merge had one conflict, in docs/architecture.md, and both sides' text was kept. The review after it approved the branch.

## 3. Design decisions

### 3.1 The limit is 4 hours, not 3
Component: what counts as productive time, which is core. Chosen by the owner in the issue.

- **Before:** after 3 hours with no pause, the run was flagged and left out of today's total.
- **After:** that happens after 4 hours. The cost is that a timer really left running shows as working for up to an hour longer. If it is stopped in that extra hour, the idle time counts as work, with no question asked.

### 3.2 A pause left open also gets 4 hours
ASSUMED by the planner: one limit covers running and paused time, and the issue doesn't separate them. A forgotten pause is now flagged after 4 hours too, so an off-task pause can add up to 4 hours of off-task time, not 3.

### 3.3 What a fix keeps
From the issue: up to 240 minutes, where it was 180. It still keeps 0 unless the owner enters more.

## 4. Technical notes

- **It applies at once to a run already going.** The flag is worked out on each read and never stored. A run flagged at 3.5 hours stops being flagged after the update, until it passes 4 hours. Finished and fixed runs don't change.
- **The planning files changed too.** The epic's scope and tasks now say 4 hours, and the scope marks the question as answered. ASSUMED by the planner: this includes the text of finished tasks, because the issue wants no doc to state the old limit.
- **PR #332 (#294, timer shortcuts) is open and conflicts with this one.** A trial merge of the two branches conflicts in `docs/TODO.md`, `docs/architecture.md` and `docs/manual-tests/focus-timer-readout.md`. The code merges without a conflict, and #332's dialog reads its limit from the backend, so it needs no code change. Its manual tests do: they make a flagged run with `back=11400` (3 hours 10 minutes), which is no longer flagged. This affects rows 8 and 13 of the readout page and rows 7 to 11, 13, 14 and 16 of its new shortcuts page. The full list is in `docs/TODO.md`.

## 5. Check before merging

- **Merge order with #332.** Whichever merges second has to make the changes listed in `docs/TODO.md`.
- **Verify was skipped** (cloud run). The `browser` rows below haven't been run with the new times. The PR says the changed `cli` rows in the runs, routes and productive hours pages passed on Linux.
- **The 4-hour limit on a pause** (§3.2), if you want pauses flagged sooner.
- `npm run check` passed on this branch after main was merged in (f24dff6): 3690 Python tests (7 skipped) and 628 frontend tests. The backend and frontend CI checks passed too.

## 6. Docs updated

- `docs/TODO.md`: what the second of #332 and #336 must change, and the pause limit for the owner to confirm.
- Nothing else. The feature commit already updated the architecture page, the backend conventions and the rows in `docs/manual-tests/`, so the testing table adds no new rows there. Row 9 is a one-off check and isn't kept.

## 7. Manual testing for this branch

Rows 1 to 8 need the setup block at the top of the page named in the row, run once in Git Bash on Windows. Rows 7 and 8 also need the UI dev server (see "Local verification setup" in `docs/TESTING_AND_EVALUATION.md`). Both use port 8775, so stop one page's backend before starting the other's.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | A run is flagged only after more than 4 hours, and then only a fix is allowed | Setup: `docs/manual-tests/focus-timer-runs.md`. `. "$TEMP/miles-pr304/env.sh"; t "09:00 start" "13:00 read_state" "13:01 read_state" "13:01 stop"` | `running on_task=0 interval=0`; `running on_task=14400 interval=14400`; `flagged on_task=0 interval=0`; `refused: timer_needs_fix` | cli | pending |
| 2 | A pause is flagged only after more than 4 hours | Same setup. `. "$TEMP/miles-pr304/env.sh"; t "09:00 start" "09:20 pause needs" "13:20 read_state" "13:21 read_state"` | The last two lines are `paused on_task=1200 interval=1200` and `flagged on_task=1200 interval=1200` | cli | pending |
| 3 | A fix keeps up to 240 minutes and refuses 241 | Same setup. `. "$TEMP/miles-pr304/env.sh"; t "09:00 start" "14:00 fix 241" "14:00 fix 240"` | `running on_task=0 interval=0`; `refused: invalid value`; `finished 13:00 on_task=14400` | cli | pending |
| 4 | A fix with no number still keeps nothing | Same setup. `. "$TEMP/miles-pr304/env.sh"; t "09:00 start" "14:00 fix"` | `running on_task=0 interval=0`; `finished 09:00 on_task=0` | cli | pending |
| 5 | The API refuses 241 minutes and accepts 240 | Setup: `docs/manual-tests/focus-timer-routes.md`. `. "$TEMP/miles-pr307/env.sh"; new limit; t start back=241 get 'fix={"minutes":241}' 'fix={"minutes":240}' entries; stop` | `running run=1 pause=None on_task=0 interval=0`; `back 241`; `flagged run=1 pause=None on_task=0 interval=0`; `422 validation_failed ['minutes'] less_than_equal`; `idle run=None pause=None on_task=None interval=None`; `entries 1 item=work_run/1 minutes=240 at_start=True` | cli | pending |
| 6 | A run of exactly 4 hours still counts in the totals | Setup: `docs/manual-tests/productive-hours.md`. `. "$TEMP/miles-pr305/env.sh"; h Pacific/Auckland 2030-01-16T18:00 "run 2030-01-16T14:00 open"` | `day=2030-01-16 week_start=2030-01-14 flagged=False`, then `today=14400 week=14400 working_days=3 average=4800 off_task=0` | cli | pending |
| 7 | The timer line shows a run as running below 4 hours and flagged above it | Setup: `docs/manual-tests/focus-timer-readout.md`. Run `t reset start back=11400` and reload `/`. Then run `t reset start back=15000` and reload `/` | First about `190:00` (minutes and seconds), `running` and a green `15 min reached`, not flagged. Then, in orange, `flagged · left going since` with the weekday, day, month and time of 4 hours 10 minutes ago, and no ticking time | browser | pending |
| 8 | The Hours page says a run is flagged | Setup: `docs/manual-tests/hours-section.md`, after 05:00 local time. `. "$TEMP/miles-pr317/env.sh"; seed flagged`, then open `/hours` | Above the tiles, in orange: `A run is flagged. It is left out of these totals until it is fixed.` The tiles show the times the command printed | browser | pending |
| 9 | Nothing still states the old limit | From the worktree root: `git grep -nEi -e '3[- ]hours?' -e 'three hours' -e '0 to 180' -e '180 (whole )?minutes' -e 'fix 18[01]' -e 'back=181' -e 'back=11400' -- src tests frontend/src docs/architecture.md docs/conventions docs/manual-tests plan/epics/issue-121-focus-timer` | Exactly two lines, both in `docs/manual-tests/productive-hours.md` and neither about this limit: row 11 ("3 hours, not 4") and row 13 ("23 hours") | cli | pending |

### Verification run
- Skipped (--skip-verify)

## 8. Ready to merge? / Suggested further changes?

Ready to merge. No further changes suggested on this branch.

## Cloud handoff
Issue: #321
PR: #336
Branch: feat/issue-321-forgotten-timer-4-hours
Base: main
Plan: plan/issue-321-forgotten-timer-4-hours.md
Reviewed: cfec5e314542d65c52b1786f9ab0f6491b127cc0
Needs Verify: none
