# Plan: T2, share the commit guard (#287)

## Source

Issue #287 (T2 of epic #121). [Scope](epics/issue-121-focus-timer/scope.md) §2.5 (commit failure row), §5 and hazard 8; T2 in [tasks](epics/issue-121-focus-timer/tasks.md).

## Acceptance criteria

- The helper lives in a shared module of `miles.api` under a public name. The lapse and reason routes use it, and no copy remains.
- Its behaviour is unchanged: flush, commit, and roll back on the driver's connection if the commit fails.
- A test on the shared helper shows that after a failed commit the row isn't stored and another connection can write. Existing tests pass.
- The commit entry in `docs/TODO.md` names the new location, and `docs/conventions/backend.md` says that new write routes use the helper.
- `npm run check` passes.

## Approach

- New `src/miles/api/commit.py` with `guarded_commit(session)`: the body and comments of `_commit`, unchanged. Its own module because `deps.py` holds route dependencies, and this isn't one.
- `activity.py` calls it from the lapse and reason routes; `_commit` goes.
- New `tests/test_api_commit.py` tests the helper directly.
- Update the TODO entry and the "API" bullet of the backend conventions.

## Assumptions

ASSUMED: the helper is `guarded_commit` in `miles.api.commit` (because the task leaves the place and name open).
ASSUMED: `docs/architecture.md`, which mentions `_commit` by name, is left for Summarize (because the issue asks only for the TODO and backend conventions edits).
