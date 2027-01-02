# miles.garmin package foundation (#451)

## Source

Issue #451, task T2 of epic #411. Scope `plan/epics/issue-411-garmin-runs/scope.md` §2.3 "Provider contract", §2.6, §3.1, §3.2 "Errors", §3.3, §3.13.

## Acceptance criteria

From the issue, word for word:

1. A traceback of a `GarminError` shows nothing of the original error, tested with a marker value.
2. Window tests cover a month end, a leap day and a year change.
3. The guards fail on planted bad imports, as the calendar's do.

Added from the issue's "Delivers" list:

4. `model.py` holds `Window`, `PulledRun` (exactly the fields in §3.3), `PulledRuns`, `GarminError`, the `GarminProvider` protocol, the pull window (90 days back to 1 day ahead) and the one rule for a running `typeKey`.
5. `tests/fake_garmin.py` has `FakeGarminProvider` with queued answers or errors, a look-up table, recorded windows, `hold()` and `release()`.
6. `miles.garmin` is in `_is_allowed` in `tests/test_api_imports.py` and in the dependency table and "Where code goes" in `docs/architecture.md`, with the naming rule.

## Approach

- `src/miles/garmin/__init__.py` and `model.py`: pure standard library, written after `miles.calendar.model` without importing it.
- `pull_window(today)` and `counts_as_run(type_key)` live in `model.py`, so the real provider, the store and the fake share one of each.
- `GarminError` refuses a category, class name or `Retry-After` it doesn't expect, without quoting the value, because that value could come from an answer.
- `tests/fake_garmin.py` follows `tests/fake_calendar.py`. It also records the ids looked up, which the store's tests will need.
- `tests/test_garmin_imports.py` follows `tests/test_calendar_imports.py`. Its `requests` guard expects no importer; the task that adds the real session names that one module.
- No app wiring, tables, requests or field mapping (T3, T5, T6, T9, T11).

## Assumptions

- ASSUMED: the running rule ignores letter case (because treating more types as a run can only keep a run, never remove one).
- ASSUMED: an unreadable `typeKey` is one that isn't text or is blank (because the scope says "no readable `typeKey`" without defining it, and counting it as a run is the safe answer).
- ASSUMED: `retry_after` is a whole number of seconds, 0 or more, or `None`; turning the header into that number belongs to the session (because the scope says "a `Retry-After` number of seconds").
- ASSUMED: the fake answers `run` for an id not in its look-up table, and an empty complete pull when nothing is queued (because neither can make a later test remove a run by accident).
- ASSUMED: "no chat route" means `miles.api.chat`, checked for direct imports (because it is the only route that talks to Claude).
