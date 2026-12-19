# Activity service package (#224)

Task T2 of epic #68 (ML-30). Branch `feat/issue-224-activity-service`, base `origin/main`.

**Execute must read:** issue #224; `plan/epics/issue-68-activity-history/scope.md` §3.2 ("lists", "append-only"), §3.3 ("strict write", "Local day"), §3.4, hazards 17, 20 to 22, 34, 35; `src/miles/db/activity.py`; the `miles.activity` entry in `docs/TODO.md`.

## Problem statement

The `activity_entry` table (#223) exists, but nothing may write to it safely. The database checks little: it accepts a wrong day, a non-integer duration, empty ids and some malformed names. The recorder (T3), reads (T4) and routes (T5 to T7) need one validated write, one set of valid values and one way to work out the owner's local day. Other services must also be allowed to import the package.

## Requirements

### Functional

1. `miles.activity` defines `KINDS`, `REASONS` and `LAPSE_CAUSES` with exactly the values in scope §3.2.
2. A package-private helper turns an instant into its local day, and a local day plus an optional `HH:MM` time into an instant.
3. A strict write validates everything, adds one row to the caller's session and returns it. It never flushes, commits, updates or deletes.
4. Every refusal is the package's own error type with fixed text.
5. Every service package may import `miles.activity`; it imports no other service package. `miles.api` may import it.

### Non-functional

- **Privacy:** no error text, chained exception or log line holds a sent value. The package logs nothing.
- **Deterministic:** plain code and fixed lists, no AI.
- **No work at import time;** never calls `load_settings()`.
- **No** new dependency, setting, worker, migration, table check, engine change or route.
- **Manual steps and accessibility:** none apply, as there is no UI.

## Proposed implementation

### New files

| File | Intent |
|---|---|
| `src/miles/activity/__init__.py` | Docstring only, like `miles/ai/__init__.py`: the import rule, its guard, "import from the submodules" |
| `src/miles/activity/errors.py` | `InvalidEntry(ValueError)`. The message names the field and the rule, never the value |
| `src/miles/activity/localday.py` | The private local-day helper. Its docstring says only `miles.activity` may use it |
| `src/miles/activity/entries.py` | The three lists, `NOTE_MAX_LENGTH = 500`, `add_entry` |
| `tests/test_activity_entries.py`, `tests/test_activity_localday.py` | Service tests |
| `tests/test_activity_imports.py` | Copied from `tests/test_ai_imports.py` without the SDK tests |

### Local-day helper

- `local_day(instant, *, zone=None) -> date`
- `local_instant(day, time, *, zone=None) -> datetime | None`: `time` is `"HH:MM"` text or `None`. It returns a UTC datetime, or `None` when there is no time.
- With no zone, use the computer's own: `astimezone(None)`, and a naive value's `astimezone()`, as `_first_of_month` in `miles.ai.budget` does. Build the local value with `fold=0`.
- The current time always comes from `base.utc_now()`, looked up on the module at each call so tests can patch it.

### Strict write

`add_entry(session, kind, *, occurred_at=None, day=None, item=None, gear=None, reason=None, note=None, duration_seconds=None, subsystem_uid=None, zone=None) -> ActivityEntry`

`item` is a `(type, id)` pair. All validation runs before the row is built, so a refusal leaves the session untouched.

| Field | Rule |
|---|---|
| `kind` | a `str` in `KINDS` |
| `reason` | for `lapse`, required and in `LAPSE_CAUSES`; otherwise `None` or in `REASONS` |
| `occurred_at` | an aware datetime, stored as UTC; default now. Naive, non-datetime or unconvertible values are refused |
| `day` | only for a day-only lapse: `kind` is `lapse` and `occurred_at` is `None`. Any other use is refused. Otherwise `day` is derived from `occurred_at` |
| `item` | `None`, or a pair with both parts. Type: the whole text is one or more of `a-z` and `_`. Id: the identifier rule below |
| `gear`, `subsystem_uid` | `None` or the identifier rule |
| `note` | `None` or a `str`; trimmed, empty becomes `None`, then at most 500 characters. Inner line breaks are kept |
| `duration_seconds` | `None` or a whole number from 0 to 2^63 - 1 |

**Identifier rule:** a `str`, not blank, at most 200 characters, stored unchanged. Item types share the 200 limit.

**All text** is refused if it contains a NUL character or a lone surrogate. SQLite's text functions stop at NUL, and a lone surrogate (which JSON can carry) fails later, at flush, with an exception that holds the whole text.

### The gaps T1's review found

1. **A datetime passed as `day` is refused, not converted.** `datetime` is a subclass of `date`, so the check is `type(day) is date`. Converting would guess between the UTC and local date. `local_instant` applies the same check. Callers holding an instant pass `occurred_at`.
2. **`duration_seconds` must be exactly an `int`:** `type(value) is int`. This refuses `'abc'`, `'5'`, `1.5`, `2.0` and `True`. Nothing is rounded or parsed.
3. **`item_type` is checked with `re.fullmatch` on the whole Python string**, so text after a NUL, and a trailing newline, are refused. `$` with `re.match` would let the newline through. `kind` and `reason` are closed by the fixed lists. The table's check stays as it is: changing it needs a second revision, and the epic has exactly one.

### Import rule

- `tests/test_ai_imports.py`: add `miles.activity` to `ALLOWED_MILES`, the module docstring and the "allows" test. Update the import-rule docstring in `src/miles/ai/__init__.py` to match.
- `tests/test_activity_imports.py`: allow only `miles.config`, `miles.privatefiles`, `miles.db` and `miles.activity`. Include `from miles.ai import pricing` as a forbidden case. The subprocess test imports every submodule with `load_settings`, `Settings.__init__` and `sqlalchemy.create_engine` replaced by functions that raise, and also checks that no HTTP, window or higher layer is loaded.
- `tests/test_api_imports.py`: add `miles.activity` to the allow-list, plus the cases `miles.activity` and `miles.activity.entries.add_entry` (allowed) and `miles.activityx` (refused).
- If `miles.tasks` (#214) or `miles.calendar` (#215) has merged by then, add `miles.activity` to its guard too. Don't touch those branches.

### Documentation

- `docs/architecture.md`: the layer sentence and table under "Dependency rule" (a `miles.activity` row, and it as an allowed import for `miles.ai` and `miles.api`); "Service packages" (the one-way exception); "Where code goes" (recording an activity entry, adding a kind). Add a short "Activity history" section with the rules the database doesn't enforce:
  - Write only through `add_entry`; entries are only ever added.
  - The caller commits.
  - `day` is derived.
  - Add a kind to `KINDS` in the PR that uses it, with a test that its entries are stored.
  - Never log a database exception from this table, because its `params` can hold the note.
- `README.md` "Backend conventions": one bullet with the import rule and the strict write.
- `docs/TODO.md`: remove the "`miles.activity` must enforce what the `activity_entry` table doesn't" entry once those rules are in `docs/architecture.md`.

Don't document `record` or the read function as existing; T3 and T4 do that.

### Rejected alternatives

- *Re-exporting names from `miles/activity/__init__.py`:* `miles.ai` doesn't, and importing from submodules keeps one pattern.
- *Pydantic validation:* its errors carry the input, and it converts values such as `'5'` and `2.0` by default.
- *Returning local midnight when there is no time:* scope §3.2 rejects invented times.
- *Sharing helpers with `miles.ai.budget` or `miles.tasks.clock`:* the scope excludes a shared clock.

## Acceptance criteria

- [ ] The three lists equal scope §3.2 exactly.
- [ ] Each validation rule has an accepting and a refusing test. They cover: unknown kind; a lapse with no reason or one from `REASONS`; another kind with a lapse cause; half an item; a 500 and a 501 character note, counted after trimming; an empty and a whitespace-only note stored as null; blank and 201-character identifiers.
- [ ] `day` given as a datetime (naive or aware) is refused, as is `day` with another kind or together with `occurred_at`.
- [ ] Durations `'abc'`, `'5'`, `1.5`, `2.0`, `True`, `-1` and 2^63 are refused; `0` and `None` are stored.
- [ ] Item types `"task\x00X"`, `"task\n"`, `"Task"` and `""` are refused. NUL and a lone surrogate are refused in the note, item id, gear and sub-system `uid`.
- [ ] A naive `occurred_at`, and one too close to the limits of `datetime` to convert, raise `InvalidEntry`.
- [ ] With a test zone, instants just before and at local midnight get different days, both different from or equal to the UTC day as expected. The default instant comes from the patched `utc_now`.
- [ ] A day-only lapse stores the given `day` and a null `occurred_at`.
- [ ] Both helper directions are tested, including a daylight-saving gap and overlap, the `None` time, malformed times (`"24:00"`, `"9:00"`, `"09:00:00"`, `"09:00\n"`, non-ASCII digits) and the default zone.
- [ ] `add_entry` leaves the row pending. A rollback leaves nothing stored, and a commit by the caller stores exactly one row. A refusal adds nothing to the session and leaves the caller's other pending work intact.
- [ ] For every refusal, using a recognisable synthetic marker as the bad value: `str` and `repr` of the error don't hold it, `__cause__` and `__context__` are `None`, and nothing is logged.
- [ ] The import guards pass with the changed rule, and the package builds nothing at import.
- [ ] Permanent docs are updated as listed above.
- [ ] Tests are written and passing, `npm run check` passes, CI is green, and `uv.lock` is unchanged.

## Design notes

- **Daylight-saving tests need a synthetic `tzinfo`.** `ZoneInfo("Pacific/Auckland")` fails on this Windows machine because `tzdata` isn't installed, and no dependency may be added. Write a small class with one gap and one overlap whose `utcoffset` honours `fold` and which implements `fromutc`. `_ShiftingZone` in `tests/test_ai_budget.py` is a simpler example and has no `fold` support.
- **`fold=0`:** a repeated time means its first occurrence. A skipped time uses the offset from before the change, so 02:30 in a one-hour gap reads back as 03:30.
- **Conversion failures.** On this Windows machine, converting year 1 or year 1500 with the computer's own zone raised `OverflowError`. Catch `OverflowError`, `OSError` and `ValueError`.
- **No chained exceptions.** Raise `InvalidEntry` after the `except` block ends. `raise ... from None` still keeps the original in `__context__`.
- **Type checks come first,** so a wrong type gives `InvalidEntry`, not `TypeError`. This includes an `item` that isn't a two-part tuple.
- **The row's `id` is `None`** until the caller flushes or commits. Say so in the docstring.
- **Left to T5:** refusing future days and times, and treating today with no time as now. `add_entry` doesn't compare with the clock; its docstring says so.
- **Left to T6:** the set-once reason and the source test for "no other update, no delete".
- **Likely text conflicts** with open PRs: `tests/test_api_imports.py`, `README.md`, `docs/architecture.md`, `docs/TODO.md`.

### Assumptions

Scope assumptions 5 to 13, 15 and 22 apply. New here:

1. **[stored data]** ASSUMED: a datetime passed as `day` is refused, not converted (because converting would guess which date was meant).
2. **[stored data]** ASSUMED: durations must be exactly `int`, up to SQLite's limit, with no rounding or parsing (because scope assumption 11 says whole seconds, and a larger value fails at flush).
3. **[stored data]** ASSUMED: `item_type` is checked in the service only, and the table's check is unchanged (because the epic has exactly one migration).
4. **[stored data]** ASSUMED: item id, gear and sub-system `uid` must be non-blank text of at most 200 characters, and an item type is also at most 200 (because `docs/TODO.md` says the service must cover what the table doesn't, and no limit is stated).
5. **[stored data]** ASSUMED: text holding a NUL or a lone surrogate is refused (because it is cut short by SQLite's text functions or fails at flush with the text in the exception).
6. **[stored data]** ASSUMED: a lapse with no reason is refused (because scope assumption 26 says a lapse always has a cause).
7. **[stored data]** ASSUMED: `day` is accepted only for a lapse without `occurred_at` (because the day is otherwise derived, and two sources could disagree).
8. ASSUMED: the helper returns no instant when no time is given (because the scope rejects invented times).
9. ASSUMED: the helper takes the time as strict `HH:MM` text (because the issue names that form, and T5 receives it as text).
10. ASSUMED: future instants aren't refused here (because that rule belongs to T5).
11. ASSUMED: there is one error class with no error code (because no caller yet needs to tell refusals apart).

None changes user-visible behaviour, security or permissions: nothing calls the package yet.

## Open Questions

None that block the build.
