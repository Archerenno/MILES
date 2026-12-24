# T11: Hours section with four tiles

## Source

Issue #296, epic #121. Scope `plan/epics/issue-121-focus-timer/scope.md` §2.6, §3.4, §3.6, §3.7, A7, A10, A15, hazards 15, 19, 21, 24, 30, 34, 37. Task T11 in `tasks.md`.

## Acceptance criteria

- A section with id `hours` at `/hours` shows four tiles, using the approved Tile style, with times in hours and minutes. An average of null shows as a dash.
- `Alt H` opens it from any screen. The palette has one row for it, not both "Show hours" and "Go to Hours".
- When a run is flagged, the page says that it is left out of the totals, in words.
- The numbers load on opening, when the window is seen again, and often enough while the page is open that a running block shows in today's total. No request each second.
- A failed load shows a quiet message on the page and doesn't break the shell. The page is wrapped in `ErrorBoundary`.
- It works at 800 x 600, and the header still works with a fourth section.
- Pinned rows in `Commands.test.tsx` and `docs/manual-tests/command-palette.md` are updated.
- A synthetic screenshot is in the PR for the owner. `npm run check` passes.

## Approach

- `sections/registry.ts`: add `hours`, with a new optional `shortcut` on `Section`. `allActions` copies it onto the section's "Go to" row, so there is one row and no second action. Other sections are unchanged.
- `api/hours.ts`: types and `getHours`. `timer/useHours.ts`: load on mount, on focus or visibility, and every 60 s while visible; a newer load aborts the older one. Numbers already shown stay when a reload fails.
- `timer/Hours.tsx`: heading, the flagged and failed lines, a two-column grid of tile cards (four across doesn't fit "37h 45m" in Michroma), wrapped in `ErrorBoundary`. A comment marks where T12 and T13 go.
- `styles.css`: tile classes from existing tokens.

## Assumptions

- ASSUMED: the one palette row is labelled "Go to Hours" (because it is the generated row, so no section behaves differently).
- ASSUMED: times show as `3h 05m`, rounded down to the minute (because rounding up would claim time not worked).
- ASSUMED: the page reloads every 60 s while visible (because the scope uses "about once a minute" for the readout).
- ASSUMED: a failed reload keeps the last numbers and says they may be out of date; its line is muted, the flagged line uses the attention colour (because the issue asks for a quiet message and §3.7 makes flagged a warning).
