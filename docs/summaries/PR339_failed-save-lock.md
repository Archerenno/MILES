# PR #339: A failed save no longer leaves the database locked

Issue #308. Plan: `plan/issue-308-failed-save-lock.md`.

## 1. Criticality
Criticality: med

- Technical risk: med. The change is small, but every save in the app passes through it. If it were wrong, a save could be dropped, or one reported as failed could still turn up later. Reverting the PR would put things right: it changes no stored format, has no migration and touches no existing rows. It only acts when a save has already failed.
- Design decisions: low. It restores intended behaviour and the owner sees no new concept (§3).
- Considered higher: high, because the owner's real data goes through this code. It didn't apply: the only thing discarded is a save that the caller is told has failed, and a revert leaves no damage behind.
- Criteria resting only on testing-table rows: none

## 2. What was built

### 2.1 The problem
SQLite refuses to finish a save while another connection is reading. The library MILES uses for its database (SQLAlchemy) then treats the save as over but doesn't undo it. The connection went back into the shared pool with the unfinished save still open. Two things could follow: other connections couldn't write, waiting 5 seconds and failing, and the next user of that connection could store the "failed" row along with its own.

I reproduced this in the running app with the old engine: a section open that answered 500 was stored by the next one, and another writer was locked out until then. With this branch neither happens (row 5).

### 2.2 One fix for every save
The connections that MILES opens now undo a failed save themselves, then pass on the same error, so callers see what they saw before (`_Connection` in `src/miles/db/engine.py`). No caller has to remember anything. This covers chat, the Claude call log, questions, the calendar store, activity entries and every route.

If the undo fails as well, the connection is closed, which also releases the lock. The pool replaces it the next time one is needed.

### 2.3 Tests for each kind of caller
`tests/test_db_failed_commit.py` makes a chosen save fail while another connection reads. It then checks that the database is unchanged, that nothing is locked, and that a new save goes through alone. It has 21 cases, including a failed undo, an interrupted save and a migration.

### 2.4 Compared with the plan
Built as planned, with no divergence. The review approved it in the first round. It asked for one documentation correction, now applied (§6).

## 3. Design decisions
None. The owner's only difference is that one failed save no longer makes later ones fail or appears afterwards.

## 4. Technical notes

- 4.1 **Why in the connection.** The issue preferred one shared fix. At this level it covers every way of saving, and service packages can use it without importing from `miles.api`.
- 4.2 **Older rollbacks stay** (`ASSUMED:` by the planner). `guarded_commit`, `record` and part of `miles.ai.ask` still undo a failed save themselves, because their tests had to stay unchanged. Undoing twice is harmless. Their comments now describe a problem the engine solves; removing them is in `docs/TODO.md`.
- 4.3 **The migration engine is unchanged** (`ASSUMED:`). It closes its connection after every use, which already discards the change. A test confirms it.
- 4.4 **Closing the connection when the undo fails** (`ASSUMED:`) is the only way left to release the lock from inside the connection. If this were wrong, later saves could fail until MILES restarts. A test covers it.
- 4.5 **Limit.** A save finished by sending `COMMIT` as SQL text isn't covered. Nothing in `src/miles` does that, and `docs/architecture.md` says not to.
- 4.6 **Unchanged on purpose.** A blocked save still waits 5 seconds before it fails, and nothing is retried. Both are out of the issue's scope.

## 5. Check before merging

- 5.1 The checks for this summary ran on Linux. Nobody has run this branch on Windows, where the owner uses MILES. Rows 5 and 6 can be run there.
- 5.2 Confirm that keeping the older rollbacks for now (§4.2) is fine.

## 6. Docs updated

- `docs/conventions/backend.md`: the reviewer's correction on how a new write route saves.
- `docs/architecture.md`: how a failed commit is handled, and the limit in §4.5.
- `docs/manual-tests/commit-guard.md`: rows 5 and 6, with the script for row 5.
- `docs/TODO.md`: the entry for §4.2. The branch had already removed the text this issue closes.

## 7. Manual testing for this branch

Run in Git Bash from the worktree root, after `npm run setup`. Row 5 needs the script at the top of `docs/manual-tests/commit-guard.md`. Where `TEMP` isn't set, set it to a temporary folder first. Row numbers match that page; its row 3 is unaffected by this branch.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | The older route guard still works on top of the engine's | `uv run pytest -q tests/test_api_commit.py` | `6 passed`, and none fail | cli | pending |
| 2 | A lapse or a reason answer that got a 500 is still never stored later | `uv run pytest -q tests/test_api_activity_lapses.py tests/test_api_activity_reason.py -k never_stored` | `2 passed`, and none fail | cli | pending |
| 4 | The docs still name the shared helper | `git grep -c guarded_commit -- docs/TODO.md docs/conventions/backend.md docs/architecture.md` | `docs/TODO.md:1`, `docs/architecture.md:2` and `docs/conventions/backend.md:1` | cli | pending |
| 5 | In the running app, a save that fails because something is reading the database leaves no lock and is never stored, and the next save works at once | `uv run python "$TEMP/miles-pr339/probe.py"` | After about 5 seconds, exactly four lines: `while someone reads: 500 slow`, `another writer can start: True`, `afterwards: 201 fast`, `stored: afterwards` | cli | pending |
| 6 | The same holds for each kind of caller that saves, for a rollback that fails too, for an interrupted save and for a migration | `uv run pytest -q tests/test_db_failed_commit.py` | `21 passed`, and none fail | cli | pending |

### Verification run
- Skipped (--skip-verify)

## 8. Ready to merge?
Yes. Suggested later, not here: remove the spare rollbacks (§4.2).

## Cloud handoff
Issue: #308
PR: #339
Branch: feat/issue-308-failed-save-lock
Base: main
Plan: plan/issue-308-failed-save-lock.md
Reviewed: 59bbbece45181d6e0398abe8487cd5aa44f4eabc
Needs Verify: none
