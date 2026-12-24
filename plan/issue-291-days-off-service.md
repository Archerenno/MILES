# Issue #291 (T6): days off, service and API

## Source
Issue #291, epic #121. [Scope](epics/issue-121-focus-timer/scope.md) §2.2 to §2.8, §3.2, §3.6, §3.8, A19, hazards 8 and 24; [tasks](epics/issue-121-focus-timer/tasks.md) T6.

## Acceptance criteria
- `GET /api/days-off?start=&end=` gives the marked days in the range, in order.
- `POST /api/days-off` marks every day from `start` to `end`, and `POST /api/days-off/remove` unmarks them. Both answer with the marked days and are safe to repeat, including over a range that is already partly marked.
- Removing the middle of a marked range leaves the days on both sides marked.
- Days are strict `YYYY-MM-DD`, with `end` on or after `start` and at most 62 days. Past and future days are allowed. Anything else is a 422 that doesn't repeat what was sent.
- Two requests marking the same day at once can't produce an error or a duplicate.
- Writes use the shared commit guard.
- `docs/architecture.md` lists the routes. `npm run check` passes.

## Approach
- `src/miles/timer/days_off.py`: `mark`, `unmark`, `marked_between`, `marked_from` and `local_today`. The caller commits.
- `mark` inserts each day with `ON CONFLICT DO NOTHING`: no read before the write, so a racing request waits for the lock and then skips the day.
- `local_today` sits in this module, not in a new shared one, so T5 can be built alongside without both adding the same file.
- `src/miles/api/days_off.py`: the three routes, registered in `router.py`. Reuses `Day` and `ZoneDep` from `miles.api.activity`; range refusals are built as in `miles.api.calendar`. The list is read before `guarded_commit`, under the write lock.
- Tests: `tests/test_api_days_off.py`; add the module to the import guard's subprocess check.

## Assumptions
- ASSUMED: both `POST` routes answer with every marked day from the server's local today onwards, with no upper limit, whatever range was sent (because that is the list the Hours page shows, and it covers days more than 62 days ahead).
- ASSUMED: all three answers are `{"days": ["YYYY-MM-DD", ...]}` (because every answer is a JSON object and nothing more is asked for).
- ASSUMED: `GET` has the same bounds as the `POST` bodies, with `end` included, so a range holds 1 to 62 days (because the criterion on days doesn't exempt it). T12 must cover later days in its own way.
- ASSUMED: `start` is 1900-01-01 or later and `end` 3000-01-01 or earlier (because that is how the calendar route bounds a range, and it keeps date arithmetic from overflowing).
