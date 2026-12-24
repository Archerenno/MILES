# T3: Recurrence arithmetic (issue #181)

## Source

Issue #181, task T3 of epic #6. Scope `plan/epics/issue-6-tasks-core/scope.md`
§3.5 ("Stored rule", "The schedule", the test table), §6.3 item 12 and §7.6.

## Acceptance criteria

From the issue, word for word:

1. The three "schedule" rows of the §3.5 table pass exactly: monthly from 2031-01-31, yearly from 2032-02-29, every 3 months from 2031-11-30.
2. The "next due" results of the other rows hold as pure arithmetic: for example daily from 2031-06-02, first date after 2031-06-05 is 06-06; monthly from 2031-01-31, first date after 2031-02-02 is 02-28.
3. Day rules with N = 7 and N = 14 give weekly and fortnightly dates.
4. A date outside 2000-01-01 to 2100-12-31 is never returned; the functions stop at the range's end without looping.
5. The module's rule is covered by T2's import and time guards without changing them.

## Approach

- New `src/miles/tasks/recurrence.py`, standard library only: a frozen `Rule`
  (`unit`, `interval`, `anchor`, matching the stored `recur_*` columns) with
  `occurrence(k)`, `first_after(day)` and `between(first, last)`.
- `occurrence(k)` computes from the anchor alone, so short months never drift.
- `first_after` and `between` work out the starting `k` by arithmetic instead of
  stepping from the anchor.
- `None` (or an empty list) means there is no schedule date left in range.
- New `tests/test_tasks_recurrence.py`. The existing guards already scan every
  file in `miles.tasks`, so they stay unchanged.

## Assumptions

- ASSUMED: one `first_after(day)` serves both "first date after a given date" and "the date that follows a given schedule date" (because the second is the first applied to a schedule date, and a second function would only repeat it).
- ASSUMED: a `Rule` with an unknown unit, an interval outside 1 to 999 or an anchor outside 2000-01-01 to 2100-12-31, and a negative `k`, raise `ValueError` (because the anchor is itself a schedule date, so accepting one outside the range would return a date outside it).
- ASSUMED: the dates passed to `first_after` and `between` may lie outside the range; only returned dates are limited (because a caller's "today" or window edge is not a stored date).
- ASSUMED: the schedule starts at the anchor, so there are no dates before it (because §3.5 counts k from 0).
- ASSUMED: `between` returns an empty list when `first` is later than `last` (because a closed range in that order holds no dates, which is what T9 gets when a series is already generated).
