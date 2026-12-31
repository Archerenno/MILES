# Lapse log: a "Minutes lost" field

## Source
Issue #434. No epic. Builds on the focus timer (`miles.timer`) and the lapse log (`miles.activity.lapses`).

## Acceptance criteria
From the issue's "Done when":
1. During a 60-minute run with no pauses, a 20-minute lapse leaves 40 minutes on task and 20 off task.
2. The same lapse logged after the run has ended gives the same totals.
3. A lapse that overlaps an off-task pause counts the shared minutes once.
4. A lapse logged with no minutes changes no totals.
5. The minutes can be entered and saved without the mouse.

From "In scope":
6. "Minutes lost" is optional, a whole number from 1 to 240. Left empty, a lapse works as before.
7. It is stored on the lapse in the existing duration field.
8. The lapse's time inside a work run counts as off task instead of on task, in the timer, today's and the week's totals, and the average.
9. Time already paused, or covered by another lapse, isn't taken off again.
10. It works for the run in progress and for one that has ended.
11. A lapse outside any run adds to off-task time and leaves on-task time alone.
12. A lapse restarts the 15-minute interval.
13. A lapse on an earlier day with no time keeps its length but doesn't change the hours.
14. A lapse that would end in the future is refused with a clear message, and what was typed is kept.

## Approach
- `activity/lapses.py`: `add_lapse(minutes=...)` checks the range and stores seconds. `occurred_at` is when the lapse started, so every reader gets the span as `occurred_at` plus the duration.
- `timer/lapses.py` (new): reads those spans from the history. Nothing derived is stored, so one code path covers open and finished runs.
- `timer/rules.py`: subtracts the spans from on-task time and restarts the interval at a lapse's end.
- `timer/totals.py`: off task is the union of off-task pauses and lapse time outside "need" pauses.
- `api/activity.py`: `minutes` on the lapse body.
- Frontend: the field sits right after the cause (one Tab away). The dialog shows the backend's refusal text. A saved lapse reloads the readout and the Hours tiles at once.

## Non-functional
Keyboard only: digit for the cause, Tab, type the minutes, Enter.

## Assumptions
- ASSUMED: a time given in the dialog is when the lapse started. With no time, the lapse has just ended, so the minutes are counted back from now (from the issue).
- ASSUMED: a lapse outside any run adds to off-task time and leaves on-task time alone (from the issue).
- ASSUMED: a lapse restarts the 15-minute interval, as an off-task pause does (from the issue).
- ASSUMED: a lapse on an earlier day with no time keeps its length but doesn't change the hours (from the issue).
- ASSUMED: a lapse with minutes stores its start as its time, so one counted back across midnight is listed on the day it started (because the hours need its place in the day).
- ASSUMED: lapse time inside a "need" pause stays a need and isn't added to off task (because only time that stops counting as on task moves).
- ASSUMED: the work run's history entry still holds the run less its pauses, with lapses not taken off (because a lapse logged later couldn't change it, no total reads it, and a stop must not fail when the history can't be read).
- ASSUMED: a lapse doesn't move the 3 h 30 min warning or the 4-hour flag (because they watch for a timer left going, and a lapse isn't a timer action).
