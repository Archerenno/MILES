# Lapse route: `POST /api/activity/lapses`

Issue: #227 (T5 of epic #68, ML-30). Base: `origin/main` at `3fd9a67`.

## Problem statement

The history can store and read a lapse, but nothing lets the owner log one. This adds the backend half of outcome 3; the dialog is T11.

## Read first

- `plan/epics/issue-68-activity-history/scope.md`: §3.2, §3.5 (lapse row and rule), §2.12, hazards 18, 21, 22, assumptions 6, 13, 21, 22, 26.
- `docs/architecture.md`: "API routes" and "Activity history".
- `src/miles/activity/entries.py`, `src/miles/activity/localday.py`, `src/miles/api/activity.py`, `src/miles/api/errors.py`.

## Requirements

Functional:

1. `POST /api/activity/lapses`, JSON body `{cause, note?, day?, time?}`, answers 201 with the entry in the shape of `GET /api/activity`.
2. The day and time rules:

| Case | `day` | `time` | Stored `occurred_at` | Stored `day` |
|---|---|---|---|---|
| A | absent | absent | now | today |
| B | absent | given | that time today | today |
| C | before today | given | that time on that day | that day |
| D | before today | absent | null | that day |
| E | today | absent | now | today |

   `day` equal to today with a `time` is the same as B. "Today" is the owner's local day. An explicit `null` means absent.
3. A future day, or an instant after now, is a 422. An instant equal to now is accepted.
4. `cause` is required and in `LAPSE_CAUSES`. The note is trimmed, at most 500 characters after trimming, and empty means null.
5. Exactly one `lapse` row is written; nothing else changes. A refused request writes nothing.

Non-functional:

- **Privacy:** cause and note travel only in the body. No 4xx or 5xx answer, and no log line, holds a sent value. Nothing here logs, and no database exception is caught in order to log it.
- **Least effort for the owner (hard rule 7):** `{cause}` alone is a complete request, so T11 can save with one digit and Enter.
- No new dependency, setting, worker, migration or engine change.

## Proposed implementation

**New `src/miles/activity/lapses.py`** (its own module, so it can't conflict with #228's edits to the package). One function, `add_lapse(session, cause, *, note=None, day=None, time=None, zone=None) -> ActivityEntry`:

- Reads `base.utc_now()` **once**, through the module so tests can patch it, and works out today with `local_day`. One reading means a request at midnight can't mix two days.
- Runs `checked_day` on a given day, then refuses a day after today. This comes before any conversion, so a far-future day gets the future message, not the out-of-range one.
- With a `time`, gets the instant from `local_instant(day or today, time, zone=zone)` and refuses one after now. The future check compares instants, not clock text.
- Calls `add_entry` with either `occurred_at` or `day`, `reason=cause`, the note and the zone. It doesn't repeat `add_entry`'s checks, and doesn't commit.
- Refusals are `InvalidEntry` with fixed text: `A lapse can't be on a future day.` and `A lapse can't be at a future time.`

**`src/miles/api/activity.py`**, added as one block at the end of the file:

- `LapseBody`: `cause: str`, `note: str | None`, `day: Day | None` (the existing type, so only `YYYY-MM-DD`), `time: str | None`, with `extra="forbid"`.
- `local_zone()`, a FastAPI dependency that returns `None` (the computer's zone), with `ZoneDep` beside it. Tests replace it through `app.dependency_overrides`. This is how the test zone reaches the route.
- `post_lapse`: plain `def`, `SessionDep`, status 201, `response_model=EntryResponse`. It calls `add_lapse`, commits, and returns `entry_response(entry)`, in that order, because the id exists only after the commit.
- An `InvalidEntry` from `add_lapse` becomes `error_response(422, VALIDATION_FAILED, VALIDATION_DETAIL, [ErrorItem(loc=[], msg=<its text>, type="invalid_entry")])`. `InvalidEntry` messages are fixed text by contract, so this is safe. Catch only `InvalidEntry`, only around `add_lapse`, never `ValueError` or `Exception`.

So the service is the only place that checks cause, time form, note and future times. Pydantic checks only types, required fields, the day form and unknown fields.

### Settling the notes for #227 in `docs/TODO.md`

- **Future times aren't refused by `add_entry`:** `add_lapse` refuses them. `add_entry` stays as it is.
- **Dates too far away to convert:** far-future dates are always refused as future. A very old day with a time that can't be converted is a 422 from `InvalidEntry`. A very old day with no time is stored, since scope assumption 21 sets no limit on how far back.
- **`item` must be a tuple:** doesn't apply. A lapse takes no item and the body has no such field (sending one is a 422).
- **Database exceptions can carry the note:** the route doesn't catch or log them. An unexpected one is a plain 500. Uvicorn prints its traceback, where `hide_parameters=True` keeps bound values out; a test proves it.

Remove both #227 notes from `docs/TODO.md` (lines 173 and 174 at the base).

### Rejected

- *Resolving the day and time in the route:* the issue wants it testable without HTTP.
- *Checking cause, time and note in pydantic too:* it gives each error a field path, but duplicates the service's rules. T11 shows one fixed error text (scope §3.7), so it doesn't need the path.
- *A zone setting, or patching `localday` in route tests:* the first is forbidden; the second reaches into a private module.
- *Calling `record`:* it swallows failures, and the owner must learn that a lapse wasn't saved.

## Files and likely conflicts

| File | Change | Conflict with #228 and #229 |
|---|---|---|
| `src/miles/activity/lapses.py` | new | no |
| `tests/test_activity_lapses.py` | new, service tests | no |
| `tests/test_api_activity_lapses.py` | new, route tests | no |
| `src/miles/api/activity.py` | imports, and one block at the end | **likely** (imports and end of file): keep every block |
| `docs/architecture.md` | route list, "Activity history" | **likely** |
| `docs/TODO.md` | remove two lines | possible |

Don't edit `tests/test_api_activity.py`, `tests/conftest.py`, `deps.py` or `entries.py`. If #228 or #229 has merged with its own `InvalidEntry`-to-422 helper or zone dependency, use that instead of adding a second.

## Design notes: edge cases

- **Repeated hour:** the first occurrence. **Skipped hour:** `local_instant` moves it forward (02:30 reads back as 03:30), and the moved instant is the one compared with now.
- **Just after midnight:** at 00:30, `time: "23:00"` with no day is a future time, so a 422. The caller must send yesterday's day.
- **Current minute:** at 10:30:45, `10:30` is accepted and `10:31` refused.
- **Local day differs from the UTC day:** all comparisons use the local day.
- **Malformed `time`:** `""`, `9:05`, `24:00`, `10:30:00`, `10:30\n` and non-ASCII digits are refused, not converted.
- **Note with a NUL or a lone surrogate:** a 422, not a 500.
- **Repeated requests:** two posts make two rows. There is no duplicate check, as none is asked for.

## Acceptance criteria

Synthetic data only, `miles.db.base.utc_now` patched, a fixed-offset or invented test zone.

- [ ] Route: each of cases A to E stores the expected `day` and `occurred_at`, with and without a note (checked on the stored row and in the 201 body). The clock and zone are chosen so the local day differs from the UTC day.
- [ ] Route: the entry reads back through `GET /api/activity?kind=lapse` with `from` and `to` set to the day meant, and not on the day it was logged when those differ.
- [ ] Route: a note is trimmed; a blank note is null; 500 characters after trimming is accepted and 501 refused.
- [ ] Route: each of these is a 422 in the MILES error body that doesn't repeat the sent note or the bad value, and writes no row: missing cause, unknown cause, a `REASONS` value as cause, future day, future time today, malformed day, malformed time, over-long note, NUL in the note, unknown field. Each request also carries a marker note.
- [ ] Route: a success adds exactly one `activity_entry` row and leaves the content of every other application table unchanged (SQLite's own `sqlite_sequence` is excepted).
- [ ] Route: with the override removed, a `{cause}` request works on the computer's own zone.
- [ ] Route: with the write forced to fail (for example by dropping the table), the answer is a 500 that holds no marker, and neither the formatted exception nor captured logs hold it.
- [ ] Service: `add_lapse` covers cases A to E, now exactly, one minute ahead, tomorrow, a far-future day with and without a time, a very old day with no time, an unconvertible old day with a time, a repeated and a skipped hour, and just after midnight. A refusal leaves the session empty, and its error holds no value.
- [ ] Service: the clock is read once per call by `add_lapse`.
- [ ] `docs/architecture.md`: the route in "The routes so far"; in "Activity history", `add_lapse`, the day and time rules, the future rule, the `local_zone` override for tests, and a correction to "Nothing calls either yet". The sentence that names the write routes to come is updated for #227.
- [ ] Both #227 notes are gone from `docs/TODO.md`.
- [ ] If #126 has merged, any `TestClient` built here uses `base_url="http://127.0.0.1"`. Prefer the shared `client` fixture; only the 500 test should need its own.
- [ ] `npm run check` passes and CI is green.

## Merge order and known limits

- `docs/TODO.md` says to merge **#126** (Host check) before #227, and **#218** (copy before an upgrade) before a feature first writes `activity_entry`. Both were open on 2026-12-19. Neither blocks building this. Check both before merging; if either is still open, report it rather than deciding silently. Nothing in the app calls the route until T11.
- A commit that fails behind an open reader can leave the database locked (`docs/TODO.md`, from #225). This route uses an ordinary session, so it is exposed to that. The fix belongs in the engine, which this task may not change. Leave the note in place.

## Assumptions

- ASSUMED **[behaviour]**: unknown body fields are a 422 (because a misspelt `day` would otherwise log a lapse for now, and entries can't be corrected).
- ASSUMED **[behaviour]**: an empty `time` or `day` is malformed, while `null` means absent (because only the note is defined as "empty means absent").
- ASSUMED **[behaviour]**: errors found by the service have an empty `loc` and the type `invalid_entry` (because `InvalidEntry` names its field only in its text, and T11 shows one fixed text).
- ASSUMED **[data]**: a very old day with no time is stored as given (because scope assumption 21 sets no limit).
- ASSUMED **[behaviour]**: a skipped local time is compared with now after it moves forward, so it can be refused as future during the hour after the change (because that instant is what would be stored).
- ASSUMED: the test zone arrives through a dependency override in `src/miles/api/activity.py` (because it needs no setting and keeps `deps.py` free of conflicts).

## Open Questions

None.
