# Pull one source (#159, T5 of epic #5)

## Source

Issue #159. `plan/epics/issue-5-calendar/scope.md` §3.3, §3.6 (through "Outcome codes"),
§2.4 (engine and session rows), §6.3 items 12, 13 and 15, §6.8 items 39 and 40, NFR 4 and 10.

## Acceptance criteria

All with `FakeCalendarProvider` and a patched `miles.db.base.utc_now`:

- A second pull keeps the row id of a changed event, adds new ones and removes ones that left.
- A complete answer with no events empties that calendar inside the window; events wholly before the window are never touched.
- An error on sign-in, on one calendar, or a `complete: false` calendar removes nothing; status rows say so; `last_success_at` and covered dates move only on full success.
- The same `ical_uid` in two calendars gives two rows.
- A locked database gives `storage_failed`, and marker event text appears in no log or raised error.

From the issue's description and constraints:

- `provider.pull(window)` runs with no transaction open; the write is one short transaction, committed explicitly.
- A calendar is created or renamed; a stored calendar missing from the answer is deleted with its events.
- `workspace` is set from the source when a calendar row is created (`google` work, `icloud` personal).
- A failed write is rolled back whole, and only the error's class name is kept.
- The function never calls `load_settings()`; `npm run check` passes.

## Approach

- New `src/miles/calendar/store.py`: `pull_source(engine, provider, window, zone) -> PullResult`
  (`outcome`, `error_class`). Tests in `tests/test_calendar_store.py`.
- The zone turns the window's local dates into instants, so that "overlaps the window" is
  right for timed events. An event with no length at the window's first instant counts.
- Events are matched in Python against all of one calendar's rows: the volume is small
  (NFR 10), and a returned key can match a row outside the window.
- Deleted events are flushed before their calendar row, because no ORM relationship
  orders the two deletes.
- Text isn't repaired here: providers return it already normalised (§3.5).

## Assumptions

- ASSUMED: after a failed write, `storage_failed` is recorded in a second short transaction, and if that fails too the status row stays as it was and only the returned result says so (because a database that is still locked can't be written, and a pull must not raise).
- ASSUMED: the class name of a failed write is returned in the result and logged as a warning, not stored (because no column holds it).
- ASSUMED: `last_attempt_at`, `last_success_at` and each calendar's `last_success_at` are the time the pull started (because the data is at least as old as that, so it never looks fresher than it is).
