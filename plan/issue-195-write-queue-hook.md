# Write queue hook (issue #195, ML-05 T17)

## Source
Issue #195. [ML-05 scope](epics/issue-6-tasks-core/scope.md) §3.3 point 6, §3.10 ("Data flow"), §3.11 and §6.2 item 9.

## Acceptance criteria
1. With three queued writes whose promises resolve out of order under test control, the second starts only after the first settles.
2. "Empty" fires once after the last write, not between writes.
3. A failed write reports its `code`, `detail` and `errors`; the remaining writes aren't sent.
4. Unmounting the view while a write is in flight causes no state update and no unhandled rejection.
5. README "Frontend conventions" describes the hook.

## Approach
- `frontend/src/ui/useWriteQueue.ts`: returns one stable `enqueue(write)`. It holds the queue in refs and has no React state. It takes `onEmpty` and `onFailure` and always calls the latest ones, because they close over the view's current filters.
- A failure calls `onFailure` only, never `onEmpty` as well, so the view reloads once.
- `frontend/src/ui/showError.ts`: `showError(error, fieldLocs)` gives the field messages and the status text. `loc` is matched exactly (the API sends no leading `body`).
- The convention text goes in `docs/conventions/frontend.md`, where the README's "Frontend conventions" now live.

## Assumptions
- `ASSUMED: writes already queued are still sent after the view unmounts, and no listener is called (because dropping them would silently lose changes the screen had already shown).`
- `ASSUMED: onFailure receives whatever the write rejected with, an ApiError or e.g. a network failure (because a failure without an ApiError must still make the view reload).`
- `ASSUMED: an error entry that matches no field is shown in the status text after the detail (because the frontend conventions say it is never lost).`
- `ASSUMED: the fixed sentence is "Something went wrong. Try again." (because it must also fit a network failure).`
