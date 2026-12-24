# PR #302: share the commit guard (#287)

T2 of epic #121. Plan: `plan/issue-287-shared-commit-guard.md`.

## 1. Criticality
Criticality: low

- Technical risk: low. This moves one helper with its body unchanged, and both callers keep calling it at the same point. If the move were wrong, a lapse or a reason that showed an error could be saved later anyway, or later saves could fail while the database stays locked. Both routes have tests for this, and the helper now has its own. Reverting the PR would restore the old code; it changes no stored data or format.
- Design decisions: low. None (§3).
- Considered higher: med, because the helper is now shared and because no automated test covers the "no copy remains" and docs criteria. It didn't apply: only the same two routes use the helper, their behaviour is unchanged and tested, and those criteria are about where text sits, not what the app does.
- Criteria resting only on testing-table rows: 3, 4

## 2. What was built

When another program is reading the database at the moment MILES saves, the save can fail in a harmful way. The failed entry stays pending on a reused connection, so the next save can store it by accident, and the database can stay locked. The lapse and reason routes already guarded against this, but with a helper private to their own file. The focus timer's routes need the same protection, because lost timer data can't be recovered.

The helper is now `guarded_commit` in its own module, `src/miles/api/commit.py`. It writes the pending changes, commits, and if the commit fails undoes everything on the underlying database connection. If even that fails, it discards the connection. The original error is still raised, so the client still gets its 500. The lapse and reason routes in `src/miles/api/activity.py` call it, and the private copy is gone.

New tests in `tests/test_api_commit.py` exercise the helper directly: a good commit, a commit blocked by a reader, a failed write before the commit, an interrupted commit and a failed undo.

There is no divergence from the plan.

## 3. Design decisions

None. Nothing changes for the owner.

## 4. Technical notes

- **4.1 Place and name.** The issue left these open. The planner chose `guarded_commit` in `miles.api.commit` (`ASSUMED:`), rather than `deps.py`, because that file holds route dependencies and this isn't one.
- **4.2 New convention.** New write routes commit with `guarded_commit`, not `session.commit()`. Nothing enforces this automatically, so a route that forgets it would have the problem in §2.
- **4.3 Not fixed here.** Other ordinary sessions, including the one behind `POST /api/activity/section-opens`, still lack the guard. The issue excludes them, and the general fix in the engine stays in `docs/TODO.md`.

## 5. Check before merging

Nothing beyond the table in §7. The PR reports that `npm run check` passed; this stage re-ran only the tests in rows 1 and 2, before Verify, and they passed.

## 6. Docs updated

- `docs/architecture.md`: "Answering over HTTP" and "Logging a lapse" name the shared helper instead of `_commit` (the reviewer's two doc fixes, word for word).
- `docs/manual-tests/commit-guard.md`: new, the table in §7.
- `docs/TODO.md` and `docs/conventions/backend.md` were already updated in the implementation commit.

The epic's `scope.md` and `tasks.md` still say `_commit`. They describe the state before this task, so they are left alone.

## 7. Manual testing for this branch

Run in Git Bash from the worktree root, after `npm run setup`. One pytest warning is normal.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | The guard stores a good commit. After a failed one, nothing is stored and another connection can write | `uv run pytest -q tests/test_api_commit.py` | `6 passed`, and none fail | cli | ✅ auto: `6 passed, 1 warning` |
| 2 | A lapse or a reason answer that got a 500 because something was reading the database is never stored later | `uv run pytest -q tests/test_api_activity_lapses.py tests/test_api_activity_reason.py -k never_stored` | `2 passed`, and none fail | cli | ✅ auto: `2 passed, 95 deselected, 1 warning` |
| 3 | The API has one copy of the guard | `git grep -nE "\b_commit\(\|driver\.rollback\(\)" -- src/miles/api` | One line only, in `src/miles/api/commit.py` | cli | ✅ auto: one line, `src/miles/api/commit.py:20` |
| 4 | The docs name the shared helper | `git grep -c guarded_commit -- docs/TODO.md docs/conventions/backend.md docs/architecture.md` | `docs/TODO.md:1`, `docs/architecture.md:2` and `docs/conventions/backend.md:1` | cli | ✅ auto: TODO.md:1, architecture.md:2, backend.md:1 |
| 5 | In the running app, an answer that got a 500 isn't stored by a later save and can be sent again | Run the setup block in `docs/manual-tests/activity-reason.md` until it prints `ready`, then its row 15: `. "$TEMP/miles-pr248/env.sh"; start busy; py "$W/busy.py" busy "$BASE_URL"; stop` (about 5 seconds). Afterwards `rm -rf "$TEMP/miles-pr248"` | `while reading: 500`, then `another save: 201 stored: (None, None)`, then `sent again: 200 stored: ('no_time', 'Invented note')` | cli | ✅ auto: `while reading: 500`, `another save: 201 stored: (None, None)`, `sent again: 200 stored: ('no_time', 'Invented note')` |

### Verification run
- Commit: a9bbd7e · Date: 2026-12-24 · Result: PASS
- ✅ 5 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Recommendation

Ready to merge once Verify passes. No further changes suggested.
