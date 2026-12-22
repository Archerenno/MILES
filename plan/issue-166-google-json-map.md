# Plan: map Google calendar and event JSON (#166, T12)

## Source

Issue #166. `plan/epics/issue-5-calendar/scope.md` §2.7 "Google behaviour", §3.3, §3.4,
§3.5 ("What a provider drops", "Google"), §6.2, §7.2 "What is pulled and stored".

## Acceptance criteria

On hand-written JSON with invented names:

- Each mapping and drop rule has a test, including birthdays, focus time and out-of-office entries kept as ordinary events with Google's own busy or free mark.
- A timed event with no end ends when it starts; an all-day end not after the start gives one day; overlong text is cut and control characters removed.
- An item that can't be read at all is reported so the caller can mark the answer `rejected`, never guessed at.
- No Google module is imported by this module (pinned in `tests/test_calendar_imports.py`).

`npm run check` passes.

## Approach

- New package `src/miles/calendar/google/`, with the pure functions in `mapping.py`:
  `map_event(item, *, zone)` gives a `PulledEvent` or `None` (dropped), and
  `map_calendar(entry)` gives a `CalendarEntry(external_id, name)`. The transport (T13)
  builds `PulledCalendar`, since only it knows `complete`.
- An unreadable item raises `UnreadableItem`. It carries no text from the item and no
  chained exception, because parser errors quote the value they failed on.
- Drop rules run first, so a dropped item needn't be readable otherwise.
- Times go through `miles.calendar.localtime`, text through `miles.calendar.text`.
- Tests: `tests/test_calendar_google_mapping.py`, and the import pins.

## Assumptions

- ASSUMED: a timed event whose end is before its start ends when it starts (because storage never allows an end before the start, and this matches the rule for a missing end).
- ASSUMED: the owner's attendee entry gives `response` even when the owner is also the organiser (because the issue's mapping rule has no organiser exception).
- ASSUMED: a calendar's name is `summaryOverride` when set, else `summary`, repaired like a title (because that is the name Google shows the owner, and the name is outside text too). T13's request must not filter `summaryOverride` out.
- ASSUMED: a field of the wrong type, an answer value on the owner's entry that Google doesn't document, or a start with both or neither of `date` and `dateTime` makes the item unreadable (because the issue says never to guess).
- ASSUMED: a `dateTime` with no offset is read in its `timeZone` when Python knows it, else in the owner's zone (because §3.4 gives this rule).
