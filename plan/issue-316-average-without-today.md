# Leave today out of the weekly average (#316)

## Source
Issue #316 (T15, epic #121). Scope [`issue-121-focus-timer/scope.md`](epics/issue-121-focus-timer/scope.md) §3.4, A7, A8.

## Acceptance criteria
- Tests cover a Monday, a midweek day with a day off before it, today marked as a day off, and a run that crossed midnight into today.
- A7 in the scope, `docs/architecture.md` and the manual test page for productive hours match.
- `npm run check` passes.

From the description:
- The average covers the finished days of this week, from Monday to yesterday, minus days off. A finished day with no runs still counts.
- On a Monday, or when every finished day was a day off, there is no average, and the tile shows its dash.
- Today's total and this week's total don't change, and both still include today.

## Approach
- `src/miles/timer/totals.py`: `working_days` is the days before today minus days off, so `average_seconds` follows. Nothing else in the sum changes.
- No API or UI change: the fields keep their names and types, the tile already shows a dash for null, and its label "Average per working day" still holds.
- Docs: the scope (A7, §3.4, risk 34, open question 3), `docs/architecture.md`, the `read_hours` rule in `docs/conventions/backend.md`, and the manual test pages `productive-hours.md` and `hours-section.md` (its seed script predicts the average). These ship in this PR because the issue asks for them to match.
- `tasks.md` is left as the record of what T5 built.

## Assumptions
- ASSUMED: `working_days` in `GET /api/hours` also leaves today out (because the start prompt says so, and it stays the divisor of `average_seconds`).
