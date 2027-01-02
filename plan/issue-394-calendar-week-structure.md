# Calendar: a clearer week view (#394)

## Source

Issue #394, its "Approved design (owner, 2027-01-02)" section. Look: `docs/design.md`.

## Acceptance criteria

- The built screen matches the approved design above.
- The look follows `docs/design.md`, and any new pattern is recorded there.
- Every existing key and action in Calendar works as before.
- `docs/manual-tests/` is updated.

## Approach

- `calendar/dates.ts`: a pure `allDayBars` that clips each all-day event to the week and gives it a lane, so overlapping spans never collide.
- `sections/Calendar.tsx`: one grid of seven columns with three shared rows (headers, all-day strip, timed events), so headers and the strip's divider line up. The bars sit in their own list across the columns, because one bar covers several days. The day view is one box of the same kind.
- `calendar/Sources.tsx` and `styles.css`: the source lines become a panel at the bottom. No data, route, key or action changes.

## Assumptions

- ASSUMED: `tentative`, `not answered` and `free` stay on timed blocks beside `work` or `personal` (because a visual change shouldn't drop information).
- ASSUMED: an all-day bar holds the title, plus `tentative` or `not answered` (because the design's bar is one cut line, and muted text on the line colour is under 4.5:1). `work`, `personal` and the rest stay in the day view.
- ASSUMED: a free all-day event is dashed with a muted title, as a free timed one is (because the design gives one look for free).
- ASSUMED: the strip keeps one bar's height in a week without all-day events (so the timed events don't jump between weeks).
- ASSUMED: seven columns at every width, and the page scrolls, as in other sections, when a day doesn't fit (because the design drops the stacked layout).
- ASSUMED: the day view is one box with the same header, its all-day events as line-colour blocks with every detail, and timed blocks (because the issue asks only for it to match).
- ASSUMED: a day with no events still says "No events", and the line about dates not fetched stays above the days (because neither is in the design and both exist today).
