# Plan: the `miles.calendar` package foundation (#158)

## Source

Issue #158 (task T4 of epic #5). Scope: `plan/epics/issue-5-calendar/scope.md` §2.5 (import rules), §3.1, §3.3 (event fields), §3.4, §3.5 ("Contract", "The window"), §3.9 (last bullet), §3.13 ("Fakes and data"), §6.2.

## Acceptance criteria

From the issue, "Delivers in `src/miles/calendar/`":

- `model`: `Window` (local dates, end exclusive), `PulledCalendar`, `PulledEvent` (the fields of §3.3), `ProviderError` with `category` (`needs_sign_in`, `auth_failed`, `unreachable`, `rejected`) and the library error's class name only, and the `CalendarProvider` protocol.
- `localtime`: instant to local wall-clock time and back, zone as a parameter (`None` = the computer's zone).
- The window: one calendar month back to six ahead from a given local date, day clamped at a shorter month's end.
- Shared text repair: control characters removed except line breaks and tabs; title and location cut at 300, description at 4,000.
- `tests/fake_calendar.py`: `FakeCalendarProvider` with queued answers or errors, recording each window.
- `tests/test_calendar_imports.py`, copied from `tests/test_ai_imports.py`: from MILES the package imports only `miles.config`, `miles.db`, `miles.privatefiles` and itself; never `fastapi`, `starlette`, `webview`; and it pins which modules may import `google*`, `google_auth_oauthlib`, `caldav`, `icalendar`, `recurring_ical_events` (none yet).
- `miles.calendar` added to `_is_allowed` in `tests/test_api_imports.py`.
- `docs/architecture.md` dependency-rule table and "Where code goes"; README "Backend conventions".

Acceptance:

- Local-time tests name their zone (one that isn't UTC), cover both daylight-saving changes, and give the same result on Linux and Windows.
- Window tests cover month-end clamping and a year boundary.
- `ProviderError` keeps no cause or context and its text holds only the category and a class name.

From the start prompt: `npm run check` passes; imports are absolute; no setting; invented data only.

## Approach

- `src/miles/calendar/`: `model.py` (types, `ProviderError`, protocol, `pull_window`), `localtime.py`, `text.py`. Pure standard library.
- `ProviderError` guarantees the criterion itself rather than trusting each provider: `__cause__` and `__context__` always read as `None`, and the constructor refuses an unknown category or a class name that isn't an identifier, so a message can't be passed by mistake. Providers should still raise outside the `except` block, as `miles.ai.client` does.
- `localtime` takes `zone` as a required keyword, so no caller gets the computer's zone by forgetting it. A repeated wall-clock time means its first occurrence and a skipped one uses the offset from before the change (Python's `fold=0`, as `miles.activity.localday` does).
- Value types are `Literal`s in `model`, tested against the tuples in `miles.db.calendar`.

## Assumptions

- ASSUMED: `miles.calendar` may not import `miles.activity`, although other service packages may (because the issue lists the allowed imports without it, and nothing here records history).
- ASSUMED: a carriage return counts as a line break and is kept; every other control character (Unicode category `Cc`) is removed, before the text is cut (because CRLF is normal in invite descriptions).
- ASSUMED: the window's end is the date six months after today, itself excluded (because §3.5 says "end exclusive").
- ASSUMED: providers call the text repair themselves; `PulledEvent` validates nothing (because the tables set the same pattern and the normalisers are later tasks).
