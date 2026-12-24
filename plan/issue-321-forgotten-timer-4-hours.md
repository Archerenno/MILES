# Flag a forgotten timer after 4 hours (#321, epic #121 T16)

## Source

Issue #321. Scope: [`plan/epics/issue-121-focus-timer/scope.md`](epics/issue-121-focus-timer/scope.md), §3.3, §3.8, risk 28, A1, A3 and open question 1. Owner's decision of 2026-12-24 in `plan/MASTER_PLAN.md`.

## Acceptance criteria

- A stretch of exactly 4 hours isn't flagged, and a longer one is.
- A fix accepts 240 minutes and refuses 241.
- No test, message, API description or doc still says 3 hours or 180 minutes for this limit, including the scope.
- `npm run check` passes.

## Approach

- `src/miles/timer/rules.py`: `CAP` is 4 hours and `FIX_MAX_MINUTES` is 240. The route's bound and the API description already come from the constant.
- `src/miles/timer/runs.py`: the refusal message takes its number from `FIX_MAX_MINUTES`, so it can't go stale.
- Tests: update the values, and move the times that only flagged a run because the limit was 3 hours. Cover both sides of each boundary through the service and the routes.
- Docs: the manual test pages (commands, seed times and expected output) and `docs/architecture.md`. These state the old value, so the issue asks for them here and not at Summarize.
- Epic scope and tasks files: state the new value wherever they give the old one, and mark A1 and open question 1 as decided. `MASTER_PLAN.md` already says 4 hours.
- Follow-up, not in this branch: #294 (PR #332) is open. It takes the fix limit from the backend, so its UI needs no change, but its mock data says 180 and its edit of `docs/manual-tests/focus-timer-readout.md` says "over 3 hours" with `back=11400`. Whichever of the two merges second takes 4 hours and `back=15000` there.

## Assumptions

- ASSUMED: the limit on a pause left open is 4 hours too (because one constant covers running and paused stretches, and the issue says nothing else about flagging changes).
- ASSUMED: the `tasks.md` text of finished tasks is updated as well as the scope (because the criterion says no doc still states the old limit).
