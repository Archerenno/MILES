# Issue #175 (T21): source status, refresh, polling and freshness messages

## Source

Issue #175, part of epic #5. [Scope](epics/issue-5-calendar/scope.md) §3.10 (`GET /status` and the `state` table), §3.11 ("Source line", "Outside the window", "Nothing connected", "Keyboard", "Data flow"), §6.6 items 28 and 29, NFR 8 and 9. The T21 items in `docs/TODO.md`.

## Acceptance criteria

From the issue (stubbed `fetch`, fake timers):

1. Each `state`'s wording and colour rule is tested, including `sign_in_failed` and `partial`.
2. `r` and the button start one refresh; the lists update when `pulling` goes false; focus stays put.
3. Timers stop when the section unmounts or the tab is hidden; a new `today` from the API moves the default week.
4. The outside-window line and the nothing-connected card appear only in their cases.
5. A `browser` row uses the fake-provider script: press `r`, see the update time change.

Added from `docs/TODO.md`:

6. An unconnected calendar no longer says "No events" every day.
7. With no date in the URL, `t` loads again, so a day that has passed or a failed load is put right.

## Approach

- `frontend/src/calendar/status.ts`: the wording, the colour rule, the outside-window test and the pull result, as pure functions.
- `frontend/src/calendar/useCalendar.ts`: loading (status with the events), polling, reloading and refresh, so the section stays about display.
- `frontend/src/calendar/Sources.tsx`: the source lines and the nothing-connected block.
- `frontend/src/sections/Calendar.tsx`, `frontend/src/styles.css`: the `refresh` button and `r` key, and the new lines.
- A reload of the same range is quiet (no "Loading…", no new announcement), so the 5-minute reload doesn't flicker or talk.
- Status answers are applied in the order they were asked for, so a slow old one can't hide a pull that has started.
- The events are shown only with a status beside them, so an unconnected calendar never shows empty days first.

## Assumptions

- ASSUMED: an update shows its date whenever it wasn't made on the server's `today`, not only after 24 hours (because it needs no time conversion, and last night's `23:50` can't pass for today's).
- ASSUMED: a source that isn't `ok` still shows when it last succeeded (because NFR 9 says the section always does).
- ASSUMED: `sign_in_failed` adds a sentence and leaves the colour to the state (because the colour rule is by state).
- ASSUMED: a source that has never succeeded covers no dates, so the outside-window line shows until a full pull (because an empty week then isn't known to be free).
- ASSUMED: `r` does nothing while a refresh or a pull is already running (because one is enough).
- ASSUMED: `refresh` is added after `next` (because the scope lists it there).
- ASSUMED: pull results are announced to screen readers only; sighted users see "Fetching…" and then the source lines (because the lines already show the result).
