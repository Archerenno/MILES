# T14: iCloud iCalendar text to pulled events (#168)

## Source
Issue #168. `plan/epics/issue-5-calendar/scope.md` §2.7, §3.3, §3.4, §3.5, §6.2, §6.8 items 37, 38.

## Acceptance criteria
- A weekly event across a daylight-saving change keeps its wall-clock time; a moved and a removed occurrence are right; an endless repeat gives only occurrences inside the window.
- Each occurrence of a series has a distinct `external_key` and the same `series_key`.
- Every mapping and drop rule has a test, including an Outlook-style unknown zone and a floating time (no naive time ever reaches the result).
- Text that can't be parsed is reported for the caller to mark, not raised as a library error.
- Import pins updated in `tests/test_calendar_imports.py`.
- Added: a zone definition in one text never affects how another text is read.

## Approach
- `src/miles/calendar/icloud/parse.py`: `parse_events(text, *, window, apple_id, zone)`. It raises `UnreadableCalendarText`, which carries nothing and keeps no library exception.
- Each event is tidied before expansion, because `recurring-ical-events` swaps a start and end that are the wrong way round, and reads a floating end or exception date in the event's zone instead of the owner's.
- Floating series are expanded as wall-clock times and converted at the end, because the computer's zone (`zone=None`) can't be attached as a `tzinfo` that follows daylight saving.
- `icalendar` caches zone definitions process-wide, so the cache is reset before each parse, under a lock.
- The query is padded by two days and the result filtered with the same overlap rule as `store._overlaps`, so parser and store agree on the window's edges.

## Assumptions
- ASSUMED: an occurrence's `external_key` is `UID/YYYYMMDDTHHMMSSZ`, or `UID/YYYYMMDD` for all-day (because the scope fixes the parts, not the format).
- ASSUMED: a text with an event that has no `UID`, no readable `DTSTART`, or an unreadable repeat rule or exception is unreadable as a whole (because guessing or skipping would delete stored events). A broken end only counts as a missing end.
- ASSUMED: a matched attendee with no `PARTSTAT`, or one other than accepted, tentative or declined, is `needs_action` (because that is the iCalendar default).
- ASSUMED: the attendee's address is the `mailto:` value only; Apple's `EMAIL` parameter isn't read (because the issue says the address; see §6.8 item 37).
- ASSUMED: an event with a `RECURRENCE-ID` and no master counts as repeating (because it is one occurrence of a series).
