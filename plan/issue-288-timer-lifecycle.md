# T3: Focus timer: run lifecycle service

## Source

Issue #288 (epic #121). [Scope](epics/issue-121-focus-timer/scope.md): §2.3, §3.2, §3.3, NFR 2, 4 and 9, A1 to A4 and A16 to A18, hazards 3, 4, 6 and 28. Task text: [tasks](epics/issue-121-focus-timer/tasks.md) T3.

## Acceptance criteria

1. Start, pause (`needs` or `off_task`), resume, stop and fix work as in the §3.3 table. An action in any other state is refused with a typed error and stores nothing.
2. Each change is a guarded write, so only one of two racing requests wins. A test covers this.
3. The state is derived on read: idle, running, paused, flagged. A run is flagged when its current stretch is over 3 hours, whether running or paused. While flagged, only fix is allowed.
4. Fix takes 0 to 180 whole minutes, default 0. It ends the stretch at its start plus those minutes and closes the run as `fixed`, and closes an open pause at the same instant.
5. On-task seconds are the run's length minus its pauses. The interval resets after an `off_task` pause and not after a `needs` pause. The resetting kinds, the cap and the 15 minutes (900 seconds) are constants.
6. If the clock goes backwards, an end is stored as equal to its start. No length is ever negative.
7. Plain functions exist for #122: the interval, whether a run has just started, pause, resume, and the length of a finished off-task pause.
8. `miles.timer` has its own import guard test and is allowed in `tests/test_api_imports.py`.
9. `docs/architecture.md` lists the package. `npm run check` passes.

## Approach

- `miles.timer.rules`: the constants and pure arithmetic (stretch start, flag rule, on-task spans). No session, so the totals task can reuse it and split the spans by day.
- `miles.timer.runs`: the state read, the actions and the functions for #122. `miles.timer.errors`: the typed refusals, each with a fixed code.
- **Guard:** every action first runs an `UPDATE` on the open run that changes nothing. That takes SQLite's write lock (also when no row matches), and only then are the state and the time read. A second request waits for the first one's commit and then sees its result. This covers pause against stop, which `WHERE ended_at IS NULL` on the closing updates would not: nothing in the database stops an open pause being added to a finished run.
- Actions flush but never commit. After a refusal the caller rolls back (closing the session does).
- The state read is one joined query, so it never sees half of another write.
- Start, pause and resume return the new state. Stop and fix return the finished run (id, start, end, on-task seconds), which the routes need for the activity entry.
- `tests/test_timer_runs.py`, `tests/test_timer_imports.py`, the allow list in `tests/test_api_imports.py`, `docs/architecture.md`.

## Assumptions

- ASSUMED: "just started" means the run is running, has never been paused and has under 900 on-task seconds (because it needs no new number, and a run that has passed its first interval or a pause is no longer new).
- ASSUMED: a flagged state gives on-task and interval seconds as at the start of the stretch that was left going (because that is what the default fix keeps, and nothing after it counts).
- ASSUMED: the interval of an idle or flagged timer is none, not zero (because #122 must not read either as a block that is under way).
- ASSUMED: if the clock goes back, a new pause also starts no earlier than the current stretch did (because the stretch would otherwise have a negative length and pauses could overlap).
- ASSUMED: a new run isn't moved to after the previous run's end when the clock was set back (because the scope only rules out negative lengths, and "now" is the server's clock).
