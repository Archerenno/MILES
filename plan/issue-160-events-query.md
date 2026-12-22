# Events query: a range of local days in the owner's local time (#160)

## Source

Issue #160 (T6 of epic #5). Scope `plan/epics/issue-5-calendar/scope.md`
sections 3.3, 3.4, 3.10 (`GET /events` and the last paragraph), 6.2 and NFR 5,
10 and 11.

## Acceptance criteria

From the issue, word for word. In a named zone that isn't UTC, passing on Linux
and Windows:

1. Range edges: an event ending exactly at the range's start or starting exactly at its end is excluded; one crossing midnight is in both days' ranges.
2. All-day events with an exclusive end land on the right days, including a multi-day one.
3. A range that holds a daylight-saving change returns the right offsets on each side.
4. The order is identical across repeated calls.

From the issue's description:

5. Timed events that start before the range's end and end after its start; a zero-length event belongs to the instant it starts. All-day events whose dates overlap. Indexed columns only.
6. The result shape: `id`, `source`, `workspace`, `calendar_name`, `title`, `location`, `description`, `all_day`, `start`, `end` (local wall-clock time with its offset for timed events, plain dates for all-day), `shows_as`, `response`.
7. The fixed order: by start, all-day before timed on the same day, then title, then `id`.
8. `today` as the current local date, from `miles.db.base.utc_now` and the zone.

## Approach

- New `src/miles/calendar/events.py`, tested by `tests/test_calendar_events.py`.
- `list_events(session, start, end, *, zone)` returns `today`, `start`, `end`
  and the events, so the route (T11) only has to serialise it. `end` is
  exclusive. `local_today(zone=...)` is separate so status (T8) can use it.
- The range's edges are the local midnights as instants, from
  `localtime.to_instant`, so 23 and 25 hour days need no special case.
- Timed and all-day events are two queries, each narrowed by its own indexed
  column (`starts_at`, `start_date`).
- Sorting is done in Python on the local start date, because the database holds
  instants and doesn't know the owner's days. Timed events on one day sort by
  instant, so a repeated hour stays in the order it happens.

## Assumptions

ASSUMED: "indexed columns only" means each query is narrowed by an indexed start column and the end is checked on those rows, with no new index or migration (because overlap needs the end, and NFR 10 says a few thousand events).
ASSUMED: a range with `end` not after `start` holds no days and returns no events, without an error (because validating the range belongs to the route).
ASSUMED: titles are ordered by plain character order, so capitals come first (because no other collation is specified).
