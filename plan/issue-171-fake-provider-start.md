# Fake-provider start script (T17)

## Source

Issue #171 (epic #5). `plan/epics/issue-5-calendar/scope.md` §2.9, §3.8,
§3.12 (fake start script row), §3.13 ("Fakes and data", "Fake-provider start"),
§6.4 item 20.

## Acceptance criteria

From the issue:

- A test starts it without the two variables and gets a refusal that names them.
- A test (or `cli` row) starts it on a temporary folder, calls
  `POST /api/calendar/refresh`, then `GET /api/calendar/events` for this week,
  and sees the invented events.
- The script is not importable from `src/` and adds no product option.

Added from its description:

- It starts the real server through `create_app(..., calendar_providers=[...])`
  with two fake providers holding a fixed set of invented events placed around
  today: timed, all-day, multi-day, one crossing midnight, a free one, a
  tentative one, an unanswered one, a long title, an empty title, and both
  workspaces.
- "Local verification setup" in `docs/TESTING_AND_EVALUATION.md` gives the
  command to start it on a temporary folder.

## Approach

- `tests/fake_calendar_server.py` and `npm run fake-calendar`, the place and
  shape of #103's `fake_claude_server.py`.
- It reuses that script's `fake_settings`, so both paths must be temporary and
  outside the checkout, and no Claude key or iCloud secret is taken from the
  environment. Paths are made absolute first, because the settings would
  resolve a relative one against the repo root, not the folder that was checked.
- The providers subclass `FakeCalendarProvider` and answer every pull with the
  same events (the plain fake empties its queue, which would delete them on the
  second pull).
- `tests/test_fake_calendar_server.py` covers the criteria.

## Assumptions

- ASSUMED: the variables' paths must also be inside the computer's temporary
  folder and outside the checkout (because the script must never run against the
  real database or private folder).
- ASSUMED: "around today" means within the current Monday-to-Sunday week, with
  some events on today itself (because the acceptance reads this week, and every
  event should show in it on any weekday).
- ASSUMED: the port is a `--port` option, default 8765, as in the fake-Claude
  script.
- ASSUMED: automatic pulling stays on, so screenshots have data without a
  refresh.
