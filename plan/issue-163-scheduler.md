# T9: calendar scheduler

## Source
Issue #163 (epic #5). `plan/epics/issue-5-calendar/scope.md` §3.6 ("Scheduler", "Shutdown"), §3.8, §6.4, §6.8 items 42-43, §7.2 "Pulling and time".

## Acceptance criteria
From the issue:
- Each of the three due rules is tested on both sides of its limit; an overdue source is pulled straight after start; a source that just failed isn't retried for 15 minutes; a wrong-password source is tried once per start.
- No second pull starts while one runs.
- An error inside the task is swallowed after recording its class name and the task carries on; it can't stop the app starting.
- With isolated settings (no source configured) no task is started, so every existing `client` test is unaffected.

Also delivered (issue "Delivers"):
- `create_app(..., calendar_auto_pull=True)` switches the task off.
- Shutdown cancels the task before the pull thread is stopped.
- `docs/architecture.md` "Local only" and background work, and README.

## Approach
- `miles/calendar/scheduler.py`: the due rule's two limits, and the asyncio loop. Each check runs in a worker thread, because it reads the database.
- `CalendarService.pull_due(session)`: picks the configured, due sources and calls `Coordinator.start`.
- The coordinator remembers, for this run of MILES only, each source's last attempt time and whether it ended in `needs_sign_in` or `auth_failed`. In memory, because the stored outcome outlives a restart, and a database that can't be written would otherwise make a source due every minute.
- `PullResult` keeps the fact that the provider refused the sign-in even when storing that failed.
- A manual refresh needs no special call: its own result replaces the remembered one.
- On shutdown a check already under way gets a short moment, so the engine isn't disposed under it.

## Assumptions
- ASSUMED: "cleared by a manual refresh" means the refresh's result replaces the old one, so a refresh that hits the same wrong password keeps automatic pulls stopped (because scope §6.8 item 43 allows one try per start and one per manual refresh).
- ASSUMED: stored times are compared as they are, so after the clock is set back a source waits until the clock passes them again, or for a manual refresh (because the scope states only "at least N old").
