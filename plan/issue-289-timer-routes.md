# Focus timer: API routes and the activity entry (#289)

## Source

Issue #289 (T4 of #121). Scope `plan/epics/issue-121-focus-timer/scope.md` §2.4, §2.5, §3.3, §3.5, §3.6, A9, hazards 8, 9, 10, 33.

## Acceptance criteria

- `GET /api/timer` and `POST /api/timer/start`, `/pause`, `/resume`, `/stop` and `/fix` take the bodies and give the timer state of §3.6.
- A refused action gives a 409 with a fixed code, such as `timer_not_running` or `timer_needs_fix`, and stores nothing.
- Bodies forbid extra fields. A 422 never repeats what was sent.
- Writes use the shared commit guard.
- `work_run` is a new activity kind. Stop and fix each write one entry after their commit, with the run's id, its on-task seconds, and the run's start as `occurred_at`. Pauses, refused actions and flagged runs write none.
- A lost entry never fails the action. A run fixed a day or more later is still recorded, and a test covers it.
- A run opened before the app is rebuilt on the same database is still open afterwards, with the same times.
- A run whose stretch is past the cap reads as flagged through the API.
- `docs/architecture.md` (routes, "nothing calls `record` yet"), the `docs/TODO.md` line about one entry per run and per pause, and the pinned tuple in `tests/test_activity_entries.py` are updated. `npm run check` passes.

## Approach

- New `src/miles/api/timer.py`, registered in `router.py`. Plain `def` routes over `miles.timer.runs`; `ZoneDep` comes from `miles.api.activity`.
- A refusal rolls back at once, because the session still holds the write lock.
- Stop and fix answer an idle state built without another read, so nothing can fail the action after its commit.
- `work_run` goes into `KINDS`. New tests in `tests/test_api_timer.py`.

## Assumptions

- ASSUMED: the state always has every field, null when it doesn't apply, and leaves out the service's `pause_id` (because §3.6 lists the fields without it, and entry responses already send nulls).
- ASSUMED: `minutes` in a fix is required and must be a JSON whole number (because a fix is permanent, so a missing or misread value must not silently keep nothing).
- ASSUMED: a 422 for an extra field names it in `loc`, as every route does; no sent value is repeated (because changing the app-wide error handler is outside this task).
