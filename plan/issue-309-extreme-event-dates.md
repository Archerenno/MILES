# Issue 309: one event with an extreme date makes its range fail

## Source
GitHub #309. Code: `src/miles/calendar/events.py`, `src/miles/calendar/localtime.py`. Recorded in `docs/TODO.md` (from PR #271).

## Acceptance criteria
From the issue:
- With an event ending in year 9999 and one starting near year 1, a normal week still returns every ordinary event.
- The fix is in the events query or where events are normalised, not in the route.
- Tests cover it on Windows and in CI's time zone.
- No event title or text reaches a log.

From its "Expected" section:
- The other events in the range always show. The odd event is shown with its time held to the nearest one that can be converted, and the docs say so.

## Approach
- **Hold, don't drop.** The odd event is real time on the owner's calendar, so hiding it would be worse than showing a held time. The issue's "left out" fallback is never needed: some time can always be converted.
- `localtime.py`: add `to_local_held`. It returns `to_local`'s answer, and when that raises `OverflowError`, `OSError` or `ValueError`, searches by halving between the instant and 2000-01-01 UTC for the convertible instant nearest to it. No per-platform limits are hard-coded, because they differ by system and zone. `to_local` stays strict for other callers.
- `events.py`: use it for a timed event's start, end and sort day. The overlap query and the order within a day still use the stored instants.
- Nothing is logged.
- Tests: real overflow in named zones and in the computer's zone, plus a stand-in zone that fails as the computer's zone does on Windows with Python 3.15 (`OverflowError` before 1601, `OSError` after 3000), so CI covers both failures.
- Docs: one sentence in `docs/conventions/backend.md`, and remove the `docs/TODO.md` entry.

## Assumptions
- ASSUMED: a held time is not marked as held in the API or UI (because the issue asks only for it to be held, and a marker would be a new field).
- ASSUMED: an all-day event needs no change (because its dates are never converted).
- ASSUMED: range bounds that have no instant are not handled here (because the route already refuses the extremes, and the issue is about one event).
