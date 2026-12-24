# T5: Productive hours, daily and weekly totals (#290)

## Source

Issue #290 (epic #121). `plan/epics/issue-121-focus-timer/scope.md` §2.3, §3.3, §3.4, §3.6, NFR 3 and 9, A5 to A8, hazards 1, 2, 10, 30, 34, 35; task T5 in `tasks.md`.

## Acceptance criteria

- `GET /api/hours` answers with the fields of §3.6 for the server's local today.
- Time is split at local midnight, and each part counts in its own day and week. Weeks run Monday to Sunday.
- An open run counts up to now. A flagged run adds nothing, its earlier stretches included, and `flagged` is true.
- The average divides on-task time on working days by the number of working days, Monday to today, minus days off. Days with no runs count. Work on a day off is in the totals but not the average. With no working days the average is null.
- Today's off-task time covers only the part of `off_task` pauses inside today, including an open one.
- Tests name their zone (`Pacific/Auckland` and one other). They cover a run and a pause across midnight, a run across Sunday night, and both clock changes (23 and 25 hour days).
- A synthetic day with three runs and two pauses gives the expected total through the API.
- `docs/architecture.md` lists the route. `npm run check` passes.
- Added: an instant covered by two runs (the clock was set back between them) counts once.

## Approach

- `miles/timer/localday.py`: today and the UTC instant of a local midnight, for this package only (the import rule forbids the siblings' helpers).
- `miles/timer/totals.py`: `read_hours(session, zone=...)`. It reads the open run and the runs that ended after Monday's midnight, with their pauses, in one statement. It reuses `rules.is_flagged` and `rules.on_task_spans`, merges overlapping spans, then cuts them at the midnights' instants, so only instants are subtracted.
- `miles/api/hours.py`: the thin route, registered in `router.py`. `ZoneDep` comes from `miles.api.activity`, so tests override one dependency.
- An open run ends at `max(now, stretch start)`, as in the state read, so a clock set back never drops an earlier stretch.

## Assumptions

- ASSUMED: where two runs cover the same instants, because the clock was set back between them, that time counts once, in on-task and in off-task totals each (because an undercount is safer for the main measure than counting an hour twice; each run's own length and activity entry are unchanged).
- ASSUMED: the week's total runs from Monday to the end of today, so time stamped later than today (only possible after the clock is set back) is left out until that day comes (because the average counts no future day either).
- ASSUMED: every total is rounded down to whole seconds, from the unrounded lengths (because the timer state rounds down too).
