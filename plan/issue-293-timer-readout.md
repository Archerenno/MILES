# T8: Focus timer readout in the shell (#293)

## Source

Issue #293 (epic #121). [Scope](epics/issue-121-focus-timer/scope.md) §2.6, §3.6 (timer state), §3.7 (Readout, Look), NFR 6 to 9, A14, hazards 5, 6, 18 to 22, 32, 36. Task text: "T8" in [tasks](epics/issue-121-focus-timer/tasks.md).

## Acceptance criteria

1. Idle shows one muted line. An open run shows minutes and seconds, the state in words (`running`, `paused · need`, `paused · off task`), and the 15-minute mark in words plus the highlight colour.
2. Flagged uses the attention colour and says when the stretch began.
3. The value ticks only while running. It is the seconds given plus the time elapsed since the answer. It is right after the window was hidden or its timers were slowed.
4. The mark appears at 15 minutes of on-task time, with paused time not counted.
5. The state loads on mount, when the window is seen again, and about once a minute. A failed load shows a muted "timer unavailable", and a crash in the readout doesn't break the screen.
6. It never takes focus. The ticking value is outside any live region. A separate polite line announces each change of state and the mark once.
7. At 800 x 600 it doesn't cover the reason prompt, the command dock or a focused control.
8. `sectionOpens.test.tsx` and other `App` tests tell its requests apart from section opens.
9. A synthetic screenshot is in the PR for the owner. `npm run check` passes.

## Approach

- `api/timer.ts`: the state type and `getTimer`. An answer with no known `state` is a failed load.
- `timer/useTimer.ts`: the loader, after `calendar/useCalendar.ts` (turns, abort, stop while hidden). It exposes `takeTurn` so that T9 can apply the state an action returns.
- `timer/TimerReadout.tsx`: the line, the announcement and its own error boundary.
- It sits in the command dock, beside the command line (`Commands` takes it as a prop from `Shell`). The dock is already on every screen and keeps its height, so no third fixed element is needed and nothing new can be covered.
- Elapsed time is the larger of the `performance.now()` and `Date.now()` differences since the answer: the second counts sleep, the first survives a clock set back.
- `ErrorBoundary` gains an optional `fallback`.

## Assumptions

ASSUMED: the readout sits in the command dock beside the command line (because it stays in view on every screen without covering anything more than the dock does; the look is not yet approved).
ASSUMED: idle reads "timer idle" with no chord (because T9 adds the chords).
ASSUMED: a flagged run reads "left going since" with the weekday, date and time, always (because the stretch can be from an earlier day, and this avoids reading the browser's clock).
ASSUMED: nothing is announced for the first answer (because it is not a change).
ASSUMED: a clock set forward can overstate the value until the next load, at most about a minute (because counting sleep matters more).
