# Manual Commit Guard Testing (dev/test-only)

Covers `guarded_commit` in `miles.api.commit`, the shared commit helper for routes that write (PR #302, issue #287). The guard's effect in the running app is row 15 of [`activity-reason.md`](activity-reason.md); row 2 here covers the lapse and reason routes, and `tests/test_api_timer.py` the timer routes. The days-off routes have their own check, row 9 of [`days-off-routes.md`](days-off-routes.md).

Run in Git Bash from the worktree root, after `npm run setup`. The tests use their own temporary databases and invented data. One pytest warning is normal.

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | The guard stores a good commit. After a failed one, nothing is stored and another connection can write | `uv run pytest -q tests/test_api_commit.py` | `6 passed`, and none fail | cli |
| 2 | A lapse or a reason answer that got a 500 because something was reading the database is never stored later | `uv run pytest -q tests/test_api_activity_lapses.py tests/test_api_activity_reason.py -k never_stored` | `2 passed`, and none fail | cli |
| 3 | The API has one copy of the guard | `git grep -nE "\b_commit\(\|driver\.rollback\(\)" -- src/miles/api` | One line only, in `src/miles/api/commit.py` | cli |
| 4 | The docs name the shared helper | `git grep -c guarded_commit -- docs/TODO.md docs/conventions/backend.md docs/architecture.md` | `docs/TODO.md:1`, `docs/architecture.md:2` and `docs/conventions/backend.md:1` | cli |
