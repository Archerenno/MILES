# Calendar API client and date helpers (#172)

## Source

Issue #172 (T18 of epic #5). Scope `plan/epics/issue-5-calendar/scope.md`: §2.6, §3.4, §3.10, §3.11 ("Spanning events", "Data flow", the query-string paragraph), §6.2 item 9, §6.8 item 51.

## Acceptance criteria

- Helper tests cover month and year ends, leap years, a week crossing a year boundary and bad input.
- No helper builds a JavaScript `Date` from an event time or date string; the tests give the same result whatever the machine's zone.
- The two `POST` calls work with a 202 JSON answer.

## Approach

- `frontend/src/api/calendar.ts`: types copied from §3.10 and the four calls. The `POST`s use `apiWrite` with `{}`.
- `frontend/src/calendar/dates.ts`: the pure helpers. Day arithmetic is integer maths on year, month and day, so `Date` isn't used at all.
- Dates are compared as `YYYY-MM-DD` text, which sorts in date order.
- A timed event ending at 00:00 on a later day doesn't touch that day, matching the server's overlap rule (§3.10).
- No component, styles, registry change or dependency.

## Assumptions

- ASSUMED: a week inside one month reads "7 to 13 April 2031", and one crossing a year names both years (because the scope only gives the month-crossing form).
- ASSUMED: every day after a timed event's first shows "until" with its end time, middle days of a longer event included (because the issue says "on later days").
- ASSUMED: an event whose times can't be read is left out of the day lists (because it can't be placed on a day, and one bad row mustn't break the screen).
