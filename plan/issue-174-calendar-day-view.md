# T20: Day view, view and date controls, single-key navigation

## Source

Issue #174 (epic #5). `plan/epics/issue-5-calendar/scope.md` §2.6, §3.11 ("Controls", "Week view",
"Day view", "Keyboard"), §6.6 item 27, §6.8 item 46, NFR 6 to 8, and `docs/design.md`.

## Acceptance criteria

From the issue (`user-event`, keyboard only):

- Every control is reachable by Tab and works with Enter or Space; each key does its action; a key with Ctrl, Alt or Meta held does nothing.
- Tab then Enter on a day heading opens that day; `t` returns to the range holding `today` from the API.
- Previous and next move by a day or a week across a month and a year end; the query string can be reloaded to the same view.
- Focus is still on the pressed button after the data reloads, and the status region announced the range.
- Screenshots of both views at 1280 x 800 and 800 x 600 with the fake-provider script.

Added:

- The day view shows start and end time, title, location, calendar name and workspace, nothing cut off.
- A render error clears once another range has loaded (review of #173).
- While another range loads, the old one is marked by a loading line (review of #173).
- `readQuery` in `calendar/dates.ts` is used by the section (review of #173).
- The keys are listed in `docs/TODO.md` for #49, and the button is recorded in `docs/design.md`.
- `npm run check` passes.

## Approach

- `calendar/dates.ts`: `readQuery` returns `date: null` when the URL names none, so the section can
  ask the server for today. All-day dates are parsed, not compared as raw text (`docs/TODO.md`).
- `sections/Calendar.tsx`: controls outside the data, so they never unmount and keep focus. The URL
  is the only source of view and date. Previous and next step from the URL's date, or the server's
  today. `today` drops the date, which asks the server again.
- Days are keyed by position, so a focused day heading survives `p` and `n`. A change of view removes
  the headings, so focus moves to that view's button first; otherwise it would drop to the page and
  the keys would stop working.
- Error boundaries: one around the days, reset when new data arrives, so the buttons still work; the
  section-wide one stays and resets when the query changes.
- No outlined button is on `main`, so `.button` is added in `styles.css`.

## Assumptions

- ASSUMED: after Enter on a day heading (or `d`/`w` while on one) focus goes to the `day`/`week` button (because the focused heading no longer exists).
- ASSUMED: the current view button has a 2px highlight outline and text (because the chosen choice-list option already looks like that).
- ASSUMED: the day view says when a timed event starts or ends on another day, such as "22:00 to 01:30 on Saturday 5 April", and on later days "until 01:30" on the last day, with the end's date before it (because "01:30" alone would mislead).
- ASSUMED: each button press adds a history entry, the router's default (because nothing asks otherwise).
- ASSUMED: the range is announced only after a change, not when the section opens (because the page heading already says it).
