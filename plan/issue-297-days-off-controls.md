# Plan: Days off controls on the Hours page (#297)

## Source

Issue #297 (epic #121, T12). [Scope](epics/issue-121-focus-timer/scope.md) §2.6, §3.6 (days-off rows), §3.7, NFR 1, 6, 7, A15, A19, hazards 21 and 24.

## Acceptance criteria

1. A start day defaults to today and an end day defaults to the start. `Enter` marks them, so marking today takes only `Enter` once focus is in the start field.
2. An end before the start, or a range over 62 days, is explained next to the field, and nothing is sent.
3. Marked days from today onwards are listed, with days in a row joined into one range. Each range can be removed from the keyboard.
4. After removing a range, focus goes somewhere sensible, not to the top of the page.
5. Marking or removing a day updates the average on the same page without a reload.
6. A failed request is explained quietly, and what was entered is kept.
7. Local days are right near midnight and across clock changes.
8. It works at 800 x 600. A synthetic screenshot is in the PR for the owner. `npm run check` passes.

## Approach

- `timer/DaysOff.tsx`: a component of its own below the tiles (T13 adds to the same page). `api/daysOff.ts` holds the calls, `timer/dayRanges.ts` joins and splits days.
- Day arithmetic reuses `calendar/dates.ts` (year, month and day numbers only). `localToday()` moves out of `LapseLog.tsx` into `localToday.ts`, so there is one copy.
- The loading in `useHours` becomes a shared `useReloaded`, so the list loads on the same occasions as the tiles (open, seen again, once a minute) and recovers from a failure by itself. After a write the tiles reload, which updates the average.
- `GET /api/days-off` takes `end` as optional: without it, every marked day from `start` onwards, as both `POST` answers already give.
- The date fields are uncontrolled, so half-typed dates are never overwritten. A start day nobody has changed follows today past midnight.
- A joined range can be longer than 62 days, so removing it sends one request for each 62 days.
- A past mark is undone with the same two fields and an `unmark` button beside `mark`. `Enter` always marks.
- Focus after a removal: the range now in that place, else the one before, else the start field. A held `Enter` is ignored on `remove`.
- Look: existing tokens and classes, plus a few layout rules under `.days-off`.

## Assumptions

- ASSUMED: `GET /api/days-off` without `end` returns every marked day from `start` onwards (because one request then lists days marked any distance ahead; asking in 62-day steps would need a horizon past which days are hidden).
- ASSUMED: a past mark is undone with an `unmark` button that uses the same fields (because past days aren't listed, and without it a mistaken past day would stay out of this week's average for good).
- ASSUMED: the fields keep their values after a successful mark or unmark, with one line saying what was done (because a past day doesn't appear in the list, so nothing else would show it, and the values are there to undo it).
- ASSUMED: an emptied end field means the start day (because the end defaults to the start).
