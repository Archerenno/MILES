# A failed save must not leave the database locked

## Source

GitHub issue #308. Code: `src/miles/db/engine.py`, the commit sites below.

## Acceptance criteria

1. "Every commit in `src/miles` leaves nothing behind when it fails: no held lock and no row that turns up later. Check each `commit()` call, including the chat conversation, the AI call log, the calendar store, `raise_question` and `POST /api/activity/section-opens`."
2. "Prefer one shared fix (for example in the engine or the session) over a copy in each place. Service packages can't import from `miles.api`, so a shared helper has to live lower down."
3. "What callers see on a failed save doesn't change."
4. "A test makes a commit fail while another connection reads, for each kind of caller. Straight afterwards a new write succeeds, and the failed row is never stored."
5. "Existing behaviour and tests are unchanged."

## Approach

`create_db_engine` passes `factory=` to `sqlite3.connect`: a `sqlite3.Connection` whose `commit` rolls back when it fails, then re-raises the same error. If the rollback fails too, it closes the connection, which releases the lock; the pool then drops it. This covers every commit made through the engine (session, `engine.begin()`, connection, driver) without SQLAlchemy internals, and without any caller having to remember a helper.

## Every commit

No `engine.begin()`, `begin_nested`, `executescript` or `with <sqlite3 connection>` commit exists in `src/miles`.

| Commit | Covered by | Test in `tests/test_db_failed_commit.py` |
| --- | --- | --- |
| `api/activity.py` `post_section_open` | engine | `section_open` |
| `api/commit.py` `guarded_commit` (lapse, reason, timer, days off, pre-session routes) | engine, plus its own rollback | `lapse`; existing `test_api_commit.py`, `test_api_timer.py` |
| `activity/recorder.py` `_write` | engine, plus its own rollback | `record` |
| `ai/service.py` `_log_started`, `_finish` | engine | `send_message` commits 2 and 3 |
| `ai/service.py` `sweep_started_calls` | engine | `sweep_started_calls` |
| `ai/conversation.py` `_claim_new`, `_store_reply`, `_mark_failed` | engine | `send_message` commits 1 and 4, and 4 after a failed call |
| `ai/conversation.py` `_claim_failed` | engine | `retry_message` |
| `ai/conversation.py` `delete_conversation`, `sweep_pending_messages` | engine | same names |
| `ai/ask.py` `raise_question` | engine | `raise_question` |
| `ai/ask.py` `_writing` (timeouts, answers) | engine, plus its own rollback | `resolve_overdue`, `answer_question` |
| `calendar/store.py` `pull_source`, `record_failure` | engine | `pull_source`, `record_failure` |
| Alembic's commit in `migrations/env.py` (`create_migration_engine`) | `NullPool`: the connection closes, which rolls back | `test_a_failed_migration_commit_leaves_nothing` |

`db/upgrade_copy.py` uses SQLite's online backup and commits nothing.

## Assumptions

- ASSUMED: the existing rollbacks in `guarded_commit`, `record` and `_writing` stay (because their tests must stay unchanged and removing them isn't asked for).
- ASSUMED: the migration engine needs no change (because it closes its connection after every use, which already releases the lock and discards the change).
- ASSUMED: when the rollback fails too, closing the connection is right (because it is the only way left to release the lock from inside the connection).
