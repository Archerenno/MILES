# T11: GET /api/calendar/events

## Source

Issue #165 (task T11 of epic #5). Scope `plan/epics/issue-5-calendar/scope.md`
§3.4, §3.10, §3.12, §6.1 items 4 and 5, §6.8 item 45, NFR 2. The `Host` check
(#86) is on `main`.

## Acceptance criteria

Delivers:

- `GET /api/calendar/events?start=YYYY-MM-DD&end=YYYY-MM-DD` in `src/miles/api/calendar.py`: 200 with `today`, `start`, `end` and `events` exactly as §3.10 shows, from the T6 query with the computer's zone.
- 422 in the MILES error body when a date is missing or not a real date, `end` isn't after `start`, or the range is over 62 days. The answer never repeats what was sent.

Acceptance:

- With fake providers and a pull, the answer holds the invented events with local times and offsets; an all-day event has plain dates and an exclusive end.
- Each 422 case is tested; 62 days passes and 63 fails.
- A request with a foreign `Host` header gets no event data.
- A database error answers without its text or any stored value.
- The summary's manual table has a `cli` row for the route against a temporary database.

Added:

- Dates at the ends of the calendar (0001-01-01, 9999-12-31) get 422, not 500.
- No log line holds a database error's text or any stored value.

## Approach

- `src/miles/api/calendar.py`: the route, its response models, and a call to
  `list_events(..., zone=None)`. Dates reuse `Day` from `miles.api.activity`
  (strict `YYYY-MM-DD`, fixed error text).
- `start` and `end` of an event are sent as `isoformat()` text, because
  pydantic writes a zero offset as `Z` and §3.10 shows an offset.
- Every exception is answered inside the route (500, `internal_error`) and only
  its class name is logged: a driver or conversion error can quote a stored
  value, and the server would print an escaping traceback.

## Assumptions

- ASSUMED: `start` before 1900-01-01 or `end` after 3000-01-01 is refused with 422 (because the computer's zone can't be applied near the ends of the calendar on Windows, and no real calendar use lies outside these).
- ASSUMED: a failure while reading answers 500 with code `internal_error` and no retry advice beyond "Try again" (because it matches the chat and question routes, and the issue asks only that nothing leaks).
