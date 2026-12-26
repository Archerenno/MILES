# Clearer messages when MILES can't open its database

## Source
Issue #314 (Scope and Done when). It also closes two `docs/TODO.md` entries from PR #81
(the traceback from inside uvicorn, and the three-line "not a database" message).

## Acceptance criteria
From the issue:
- One plain sentence for each case that says what is wrong and what to do. For a locked database: close the other program or the other copy of MILES.
- No traceback for these cases, both in `miles serve` and in the window.
- Keep the rule that an unexpected error shows only its type, never its text.
- Tests cover a file that isn't a database, a locked one, and a failure during the server's own start. Each prints one short message, with no traceback and no link.

## Approach
- `db/migrate.py`: recognise "not a database" and "locked" by SQLite's primary error
  code, not by message text. Other database errors keep their advice but show only
  SQLite's own message, without SQLAlchemy's SQL and link.
- `db/upgrade_copy.py`: the backup's own "locked" error gets the SQLite busy code, so
  the same sentence is used when the copy is what hits the lock.
- `api/app.py` and a small `api/startup.py`: the lifespan records a startup error on
  `app.state`, and a middleware drops the traceback Starlette hands to uvicorn. This
  is needed because a write lock passes the migration check and only fails in the
  startup sweeps, inside the server.
- `cli.py`: one function words the recorded error, for `serve` and the window.

## Assumptions
- ASSUMED: any error during the server's own start prints no traceback, and an unexpected one shows its type only (because a traceback includes the error's text).
- ASSUMED: uvicorn's ordinary log lines, including "Application startup failed. Exiting.", stay (because they are short, and the issue asks only for no traceback).
- ASSUMED: database errors other than "locked" and "not a database" keep SQLite's one-line message (because `DatabaseSetupError` already shows it and `docs/TODO.md` asked for exactly that).
- ASSUMED: keyboard and manual steps are unaffected (because this changes error text only).
- ASSUMED: a start from a shortcut shows the recorded reason in its message box, and keeps the "Run `uv run miles serve`" message only when no error was recorded (because the reason is already one short, safe sentence, and there is no terminal to read it in).
