# `record()`: the never-raising, time-bounded recorder

Issue #225 (T3 of epic #68). Base: `origin/main` at `15e6256`. #223 and #224 have merged.

## Problem statement

Later features need one call that stores what happened and can never break or noticeably delay the action it describes. `add_entry` can't be that call: it raises, needs the caller's session and leaves the commit to the caller.

**Execute must read:** issue #225; `plan/epics/issue-68-activity-history/scope.md` §3.3, §4 ("Recording never harms the action", "Privacy") and hazards 1, 2, 17, 30 to 32 and 34; `src/miles/activity/entries.py`; `docs/architecture.md` "Activity history".

## Requirements

Functional:

1. `record(engine, kind, *, occurred_at=None, item=None, gear=None, reason=None, note=None, duration_seconds=None, subsystem_uid=None, zone=None) -> int | None` in a new module, `miles.activity.recorder`. There is no `day` argument.
2. It writes one entry through `add_entry` on its own connection and session, commits, and returns the id, or `None` when nothing was stored.
3. Every `Exception` is caught. `KeyboardInterrupt` and `SystemExit` still pass.
4. The lock wait is shortened to 250 ms on that connection only. The connection goes back to the pool with its previous wait and **no open transaction**.
5. Each failure logs one fixed line naming only the exception's class.

Non-functional:

- No second validation path, retry, queue, setting, dependency, engine change or gear lookup (issue constraints).
- Privacy: no kind, value, note, SQL or exception text in the log, and no traceback.
- Manual steps and keyboard (`CLAUDE.md` rule 7): not applicable, because there is no UI or manual step.

## Proposed implementation

### `src/miles/activity/recorder.py` (new)

A module constant `LOCK_WAIT_MS = 250`, a module logger, `record`, and at most two small private helpers (the write and the connection clean-up). The order matters:

1. `with engine.connect() as connection`, and take the driver connection (`connection.connection.driver_connection`). Run the PRAGMAs on the **driver** connection. Through SQLAlchemy they would begin a transaction, the session would only join it, and its `commit()` wouldn't commit.
2. Read the current `PRAGMA busy_timeout` and set 250. Never hard-code 5000 for the restore.
3. `Session(connection)`: `add_entry`, `flush`, then read `entry.id`. Reading it after the commit would run another SELECT.
4. Before the commit, set the wait to what is left of the 250 ms (never below 0). The commit can wait separately, for an open reader, so one fixed value could be spent twice.
5. Commit. Then, in a `finally` that runs while the connection is still checked out: `rollback()` on the driver connection, then restore the old wait. If either fails, `connection.invalidate()` so the pool drops the connection. A clean-up failure must not turn a stored entry into `None`.
6. Log **after** the `except` block has ended, keeping only `type(error).__name__`: `logger.warning("An activity entry was not stored: %s", name)`. No `exc_info`. Inside the block, a failing log handler would print a traceback with the database exception chained to it. With no logging set up, Python's last-resort handler sends warnings to stderr.

Docstring: call it after your own commit; what `None` means; a new kind needs adding to `KINDS` and a test that it is stored.

**Why the explicit rollback is essential.** Checked on 2026-12-19 with the locked versions: when a commit fails because another connection is reading, SQLAlchemy counts the transaction as finished and skips the pool's rollback. The connection returns to the pool still holding SQLite's write lock, so the action's next write would stall for 5 seconds and fail. A driver-level `rollback()` before the return fixed it in the same probe.

### Other files

| File | Change | Conflict with #226 |
|---|---|---|
| `tests/test_activity_recorder.py` (new) | All tests below, with its own small helpers | none |
| `docs/architecture.md` | "Where code goes" row and "Activity history": `record` for other features, `add_entry` for this epic's own routes; after the commit; the bound; the privacy bullet's "the package logs nothing" becomes the one fixed line; "Nothing calls it yet" stays true of both writes | **likely** |
| `README.md` | The "Activity history" bullet says to write only with `add_entry`; name `record` for other features | **likely** |
| `docs/TODO.md` | One follow-up: ordinary sessions elsewhere in MILES have the same failed-commit lock problem, and this PR fixes only the recorder | **likely** |
| `src/miles/activity/__init__.py` | Only if "the one way to write it" no longer reads true | possible, one line |

Don't edit `entries.py` or `tests/test_activity_imports.py`. The import guard finds new modules by itself, and its name check is a subset check. #226 should likewise put `read_entries` in its own module if it can. Keep doc edits to single bullets, and merge `origin/main` before the final check.

### Rejected

- The alternatives in scope §3.3 (caller's session, queue, WAL, global timeout).
- `Session(engine)`: it releases its connection at commit, before the wait can be restored.
- A separate engine or raw `sqlite3` connection: it would copy the engine's setup (foreign keys, hidden parameters).
- A Python polling loop with a zero busy timeout: a stricter bound (see the second assumption), but custom lock code for a rare case.

## Acceptance criteria

Tests use synthetic data and the real migrations, as the `db` fixture in `tests/test_activity_entries.py` does. Hold locks with a separate `sqlite3` connection, released in a `finally`.

- [ ] A full entry, with duration and sub-system, is stored and its id returned; a minimal one stores nulls. The row is visible from a new session.
- [ ] `None`, no exception and no row for: an unknown kind, a bad value for each kind of argument, a non-string kind, a missing table, a table with a missing column, and a database path whose folder doesn't exist.
- [ ] With an uncommitted write (`BEGIN IMMEDIATE`) held elsewhere, `record` returns `None` in under 1.5 s. The same holds under `BEGIN EXCLUSIVE`, in under 2.5 s.
- [ ] With an open reader, the commit fails: `None`, no row, and **another connection can take the write lock straight afterwards** while the reader is still open. This fails without the explicit rollback.
- [ ] The wait is shared between insert and commit. With `LOCK_WAIT_MS` patched to 1000, a reader open and a writer that releases after about 0.7 s, the call takes under 1.4 s (measured about 1.1 s; a wait spent twice gives about 1.7 s).
- [ ] After both a success and a lock failure, the same pooled connection reports its original `busy_timeout`, including a non-default original. An ordinary session then outlasts a lock released after about 0.75 s and stores its row.
- [ ] If clean-up fails after a successful commit, the id is still returned and the pool doesn't reuse that connection.
- [ ] Each failure gives exactly one log record, whose whole formatted text is the fixed line plus the class name, with no `exc_info`. Check a bad value and a database error, both with a marker in the note, item, gear and kind. A success logs nothing.
- [ ] With no logging configured (subprocess), that line reaches stderr, with no traceback and no marker.
- [ ] `record` leaves a caller's open session alone: the caller's pending write still commits after a `record` that failed on its lock.
- [ ] `KeyboardInterrupt` raised inside the write isn't swallowed, and the connection is still cleaned up.
- [ ] No change to the engine, settings, dependencies or migrations.
- [ ] `npm run check` passes, CI is green, and the permanent docs above are updated.

## Design notes

- **Bound by case**, measured on Windows with 250 ms: an uncommitted write elsewhere 0.35 to 0.38 s; an open reader 0.33 s; an exclusive lock 0.62 to 0.78 s, because SQLite waits more than once inside one statement. MILES takes an exclusive lock only for the instant of a commit.
- **Pool exhaustion isn't bounded.** With all 15 pooled connections in use, checkout waits up to SQLAlchemy's 30 s. Changing that means changing the engine, which the issue rules out.
- **Called too early**, with the caller's write still open: the entry is lost after the bound and the action is unharmed (hazard 32).
- **Stored or not:** `None` means nothing was stored. An id is returned only after the commit succeeded.

Assumptions. Marks: **[behaviour]** user-visible, **[data]** what is stored, **[security]** privacy.

- ASSUMED: **[data]** scope assumptions 1 to 3, 10 and 11 hold as written: record after the caller's commit, 250 ms, one log line, gear as passed, whole seconds (because the issue names them as constraints).
- ASSUMED: **[behaviour]** 250 ms is the budget given to SQLite, so the real delay is about 0.35 s in the normal lock case and up to about 0.8 s under an exclusive lock (because the issue allows a margin, and a stricter bound needs custom lock polling).
- ASSUMED: **[behaviour]** pool exhaustion stays outside the bound (because one user is very unlikely to hold 15 connections, and the engine must not change).
- ASSUMED: **[data]** `record` takes no `day`, so it can't store a lapse with no known time; that stays with `add_entry` (because scope §3.3 says callers of `record` don't pass a day).
- ASSUMED: **[security]** the line is logged at warning level under the module's logger name, and includes no hint of which call failed (because scope §3.3 allows only the exception's class).
- ASSUMED: callers import it from `miles.activity.recorder`, with no re-export from the package (because the package docstring says to import from the submodules).
- ASSUMED: the failed-commit lock problem is fixed only inside `record`, and recorded in `docs/TODO.md` for the rest of MILES (because a general fix changes the engine or every caller).

## Open Questions

None that block the work.
