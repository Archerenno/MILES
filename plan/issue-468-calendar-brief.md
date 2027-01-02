# Calendar brief (ML-35 T1)

## Source
Issue #468 (epic #73). Scope `plan/epics/issue-73-voice-and-calendar/scope.md`: 2.5, 2.10, 3.4, hazards 11 to 13.

## Acceptance criteria
- Today uncovered gives the unseen sight and no sections: nothing configured, never pulled, failed first sign-in, or dates outside the covered range.
- `not_configured` never makes the sight incomplete; any other state but `ok` does. Events from an earlier successful pull still count after a failed one.
- `as_of` is the oldest success among the covering sources.
- Tests cover each trimming step, the "N more events not shown" line, an event spanning both days, all-day, free, tentative and needs-action events, and a description that tries to imitate another event's line.
- `tests/test_calendar_imports.py` still passes.
- `docs/setup/calendar-credentials.md` no longer says iCloud is deferred.

Also from the issue's description: one line per event with line breaks and control characters in every field turned into single spaces; a covered day with no events says "No events."; at most 6,000 characters, labels included, trimmed in the scope's order; never raises because of size.

## Approach
- New `src/miles/calendar/brief.py`: `calendar_brief(session, service, *, zone) -> Brief(sections, sight)`. Plain values only, since `miles.calendar` can't import `miles.ai`. Nothing calls it yet.
- `covered_end` is exclusive (`Window.end`, `docs/conventions/backend.md`), so a day is covered when `covered_start <= day < covered_end`.
- "Today" is the one `status.today`, so coverage and events can't straddle midnight differently.
- `list_events` is read once per covered day, so "which day is this event on" is its rule and isn't repeated.
- Tests in `tests/test_calendar_brief.py`; edit the status line in `docs/setup/calendar-credentials.md`.

## Assumptions
- ASSUMED: A `not_configured` source neither covers a day nor has its stored events sent (because "nothing configured" must give the unseen sight, and events left from removed credentials are never refreshed).
- ASSUMED: The unseen sight is always the empty one (no days, not incomplete, no `as_of`), whatever the source states (because the prompt then says nothing about the calendar).
- ASSUMED: Events a partial pull stored for a source that never fully succeeded are sent when another source covers the day (because they are real events and the sight is already incomplete).
- ASSUMED: Each day that loses events ends with its own "N more events not shown" line, worded that way for one event too (because the owner's day a count belongs to matters).
- ASSUMED: A timed event that isn't wholly within its day shows both dates with its times (because "22:00-02:00" alone doesn't say which day it starts).
- ASSUMED: An event with no title shows "(no title)", and empty locations and descriptions are left out.
