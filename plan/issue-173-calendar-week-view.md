# Plan: Calendar section with the week view (#173, epic #5 task T19)

## Source

- Issue #173.
- `plan/epics/issue-5-calendar/scope.md` §2.6, §3.11, §3.12, §6.6, NFR 7 and 8.
- `docs/design.md`.

## Acceptance criteria

From the issue, word for word:

- Tests with stubbed `fetch` cover the groups, marks, spanning events, the empty day, the failed reload line and the error boundary. "registers only Home" in `App.test.tsx` is changed on purpose.
- Event text is rendered as text, never HTML. No raw colour, no extra accent colour.
- The PR has screenshots at 1280 x 800 and 800 x 600 taken with the fake-provider script, and `browser` rows that use it.

Also delivered, from the issue's "Delivers" list: the `/calendar` section after the existing ones, inside an error boundary with a plain message and a reload link; `view` and `date` in the query string; the week heading and seven day groups; the event rows; seven columns at 1100px or wider and no sideways scroll at 800 x 600; the line token and divided list rows; `docs/design.md`, `docs/TODO.md` and `docs/TESTING_AND_EVALUATION.md` section 9.

## Approach

- `sections/Calendar.tsx`: the section. Loading follows `Home.tsx`. Without a usable `date` in the URL it asks `GET /calendar/status` for `today` first, because the browser never works out today.
- The heading and the days come from the last answer shown, not from the URL, so after a failed load the screen never labels old events with a new week.
- Within a day, all-day entries are moved ahead of the others in the view. The API's order is by start, so an event continuing from an earlier day would otherwise come first.
- `shell/ErrorBoundary.tsx`: new and generic, because `main` has none.
- `sections/registry.ts`, `styles.css`, `App.test.tsx` and the three documents.
- `main` already has the outline token and no list styles, so only `--color-line` and the divided rows are new. No button styles: this task has no buttons.

## Assumptions

- ASSUMED: every `view` value shows the week (because the day view is T20).
- ASSUMED: the status route is used only to learn `today` when the URL names no date (because the events route needs a range, and source lines are T21).
- ASSUMED: a day's heading reads "Tuesday 1 April", without the year, in Geist (because the week heading has the year, and Michroma is too wide for seven columns).
- ASSUMED: day headings aren't links yet (because the day view they lead to is T20).
- ASSUMED: the two-line cut applies to the stacked layout too (because the issue states it without a width).
- ASSUMED: a reload happens when the date in the URL changes, for example through the Calendar link or Back (because refresh and polling are T21).
