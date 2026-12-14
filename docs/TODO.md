# TODO

Open follow-ups that were deferred rather than fixed.

## Core platform (ML-01)

- **Widen the pywebview import guard before T8.** `tests/test_no_toplevel_webview.py` only checks direct module-level statements. A `webview` import nested in a module-level `if`/`try` block, or `importlib.import_module("webview")` at module level, still runs at import time but passes the test. If T8 (desktop window) puts the import in a guarded block, extend the test to walk those blocks. (From PR #33.)
- **Bump `astral-sh/setup-uv` by hand.** It is pinned to the exact tag `v10.4.2` in `.github/workflows/ci.yml` because no floating major tag exists, so it never updates itself. A commit-SHA pin was considered and not adopted. (From PR #33.)
- **Owner to confirm PR #33 assumptions** if not already done: ruff rule set `E, F, I, B, UP`, the extra `npm run format` script, and the third-party `astral-sh/setup-uv` action.
- **Empty `MILES_DB_PATH=` points at the repo root folder.** It becomes `Path(".")`, which resolves to the repo root directory. `miles serve` stops with a clear message ("the path is a directory, not a file"), but the settings still accept the value. Reject it in the `Settings` validator. (From PR #35, PR #77 and PR #81.)
- **`Settings` accepts an unsafe `MILES_PRIVATE_DIR`.** An empty value means the repo root, and a value such as `data/exports` or `~/exports` (`~` isn't expanded) means a folder in the public repo that git doesn't ignore. The import command refuses all of these with `check_private_dir`, but the check lives only there. Any other code that reads or writes `private_dir` needs the same check. `miles serve` doesn't use that folder. (From PR #62, PR #78 and PR #81.)
- **Later ML-01 tasks must count three settings.** #22 to #26 and #31 were planned when `Settings` had only `db_path` and `port`. Any that pins the list of settings, the `.env.example` keys or the settings docs must include `private_dir`. (From PR #62.)
- **Cosmetic, from PR #35's review:** `default_env_file()` in `src/miles/config.py` is annotated `-> Path | None` though only the test patch returns `None`, and the `settings` parameter of `test_settings_fixture_is_outside_private` has no type annotation. From PR #62: the docstrings in `tests/conftest.py` mention only the database path, though the fixture now redirects the private folder too.
- **Standalone `npm run build` doesn't typecheck.** `vite build` never runs `tsc`, so a build on its own can succeed with type errors; `npm run check` and CI run the typecheck as a separate step. Once TypeScript 7's ecosystem settles, consider adding `tsc --noEmit` to `build`. (From PR #36.)
- **Decide on id reuse before ML-02's (#3) first table.** Without `AUTOINCREMENT`, SQLite gives a deleted highest id to the next row. Foreign keys protect links inside the database, but an id kept elsewhere (a log, an export, the AI's notes) could end up pointing at a different record. (From PR #50.)
- **Composite constraint names.** The `uq` and `fk` templates in `NAMING_CONVENTION` use only the first column, so two composite unique constraints on one table that start with the same column silently get the same name, and a later migration can't tell them apart. Name them explicitly, or widen the templates before the first table. (From PR #50.)
- **`base.py` docstring.** It says an unnamed `CheckConstraint` raises when its table is created. It raises earlier, when the model class is defined. (From PR #50.)
- **Worker-thread test.** `test_session_is_usable_from_a_worker_thread` still passes if `check_same_thread=False` is removed from `create_db_engine`, because the locked SQLAlchemy version already defaults to it for file databases. Assert the setting directly. (From PR #50.)
- **T12 (#31) storage docs:** cover the conventions in the `miles.db` docstrings, plus these, which aren't there. Hand-written SQL doesn't update `updated_at` (the model and SQLAlchemy's `update()` do), so data migrations must set it. `created_at` is set when the object is built, not when it's saved. Sessions don't auto-commit because that would hide where writes happen; a later epic can add commit-on-success on purpose. Naive datetimes are refused because guessing a zone would hide bugs in calendar and rule code. No SQLite tuning beyond foreign keys is set (no WAL mode or busy timeout). Test-only tables use a `test_` prefix and `create_all(tables=[...])`. (From PR #50.)
- **T12 (#31) docs:** cover `cp .env.example .env`, `MILES_DB_PATH`/`MILES_PRIVATE_DIR`/`MILES_PORT`, and the settings conventions now in the README's "Backend conventions".
- **Trailing slash on sections.** `/section/` opens the section but doesn't mark its link as current, because every `NavLink` uses `end`. Decide how to handle it when the second section is added. (From PR #52.)
- **Keyboard and screen reader follow-ups.** Reconsider a skip link, and moving focus or announcing the page after switching section, once there are several sections. (From PR #52.)
- **Styling has no automated tests** beyond the first-paint colour. A regression in fonts, contrast, link height or layout would pass CI, so it rests on the manual rows. (From PR #52.)
- **T12 (#31) docs:** cover the section registry (one entry adds both the link and the route), exact-path matching with no sub-pages, and `App`'s `sections` prop for tests. (From PR #52.)
- **Section registry limits.** Sections can't have sub-pages (paths match exactly), so the first epic that needs them extends the format. Duplicate ids or paths aren't detected. (From PR #52.)
- **Owner to decide before ML-02 (#3): check links after every migration run.** Foreign keys are off during migrations, so one that deletes a parent row leaves its linked rows pointing at nothing and still succeeds. Today each data migration must run `PRAGMA foreign_key_check` itself. One check in `src/miles/migrations/env.py`, before the run is committed, would be safer. (From PR #77.)
- **Owner to confirm the ruff hooks in `alembic.ini`.** They tidy each new revision automatically. The issue didn't ask for them. (From PR #77.)
- **A wrong `MILES_DB_PATH` can change another app's database.** If it points at another program's SQLite file, MILES adds an `alembic_version` table to it without warning. Consider refusing a database that has tables but no `alembic_version`. (From PR #77.)
- **Read ML-02's (#3) first generated revision closely.** The baseline is empty, so that is the first use of autogenerate and table rebuilds on real models. (From PR #77.)
- **Test gap: `isolation_level = None` in `create_migration_engine`.** No test fails if it's removed, because the explicit `BEGIN` is enough on the current driver. It's kept because SQLAlchemy recommends the two together. (From PR #77.)
- **T12 (#31) migration docs:** say that migrations run automatically on the real database at every `miles serve` with no backup, that a failed run changes nothing but a successful wrong one can't be undone, and that migrations are online only. Cover the two migration bullets in the README's "Backend conventions". (From PR #77.)
- **ML-02 (#3), with the first table: test that `env.py` loads `miles.db.models`.** Today, removing that import (`src/miles/migrations/env.py`, line 9) breaks no test, and the drift check would miss a model that isn't registered. (From PR #77.)
- **Small test gap in the migration runner.** `NullPool` or `dispose()` in `src/miles/db/migrate.py` can be removed without a test failing. (From PR #77.)
- **T12 (#31) docs:** cover the API client. Every backend call goes through `apiFetch` in `frontend/src/api/client.ts` with a path relative to `/api`, an error status arrives as `ApiError`, no answer arrives as the browser's own error, and each response has one hand-written type. (From PR #76.)
- **Home checks the backend only when it opens.** There is no "Try again" button and no repeated check; reloading the page does it. There is no timeout either, so a backend that accepts the request but never answers leaves Home on "Checking the backend…". Decide whether it needs any of these, now that `miles serve` starts the backend. (From PR #76.)
- **The API client doesn't check response shapes and drops error details.** On Home, a missing field shows as blank, but a `null` body would crash the page, because there is no error boundary. `ApiError` has only the status. Decide these in the first epic whose backend returns real error messages. (From PR #76.)
- **Home's error wording is loose in two cases.** "Can't reach the backend" also appears when the backend answered with an error status, and a successful answer that isn't JSON is reported as "got no answer". Tidy it if the wording is revised. (From PR #76's review.)
- **Test gap: a cancelled health request.** `Home.test.tsx` proves the request is cancelled when Home closes, but not that its late result is ignored. Rendering Home in `StrictMode` would cover it. (From PR #76's review.)
- **Owner to confirm the look of Home's three states**, if not already done: the wording, the green "Connected" and the first use of orange (`--color-attention`). If the green stays, add status lines to the uses of `--color-highlight` in `docs/design.md`. (From PR #76.)
- **Owner to decide before ML-02 (#3) adds real data: the API documentation pages load outside scripts.** `/docs` and `/redoc` load code from `cdn.jsdelivr.net`, an icon from `fastapi.tiangolo.com` and, for `/redoc`, Google Fonts. That code runs on the same origin as an API with no login, so it could read private data once MILES serves any (hard rule 1 in `CLAUDE.md`). Either turn the pages off in `create_app` or serve the files from MILES. (From PR #79.)
- **Turn FastAPI's telemetry off explicitly.** It exports nothing today, because `FASTAPI_OTEL_AUTO_CONFIGURE` isn't set and the export packages aren't installed. Passing `telemetry={"auto_configure": False, "tracing": False, "metrics": False, "logs": False}` to `FastAPI()` in `src/miles/api/app.py` would keep it off whatever the environment. (From PR #79.)
- **Test that a request's session never commits by itself.** With the first route that writes, add an API test that unsaved changes are dropped, both after a normal answer and after an error. It was tried by hand and works. (From PR #79's review.)
- **Starlette's test client wants `httpx2`.** Tests print a deprecation warning about `httpx`. Switch when dependencies are next changed. (From PR #79.)
- **Owner: do the first real start of MILES by hand.** `miles serve` creates or upgrades the real database, `private/miles.db`, with no backup. It has only been tried on temporary databases. It opens the database as soon as it starts, so check the path first: pressing Ctrl+C when you see it is too late. In PowerShell, in the main MILES folder, with `main` checked out and up to date, do steps 1 to 4 in the same window:

  1. Install the command, build the UI, then clear settings left over from testing:

     ```powershell
     npm run setup
     npm run build
     Remove-Item Env:MILES_DB_PATH, Env:MILES_PRIVATE_DIR, Env:MILES_PORT -ErrorAction SilentlyContinue
     ```

  2. Check which database and port `.env` sets:

     ```powershell
     if (Test-Path .env) { Select-String -Path .env -Pattern 'MILES_DB_PATH|MILES_PORT' | ForEach-Object Line } else { "No .env file, so MILES uses private\miles.db and port 8765." }
     ```

     Go on if it prints nothing, the "No .env file" line, or `MILES_DB_PATH=private/miles.db`. If `MILES_DB_PATH` has any other value, stop and correct `.env` first. If `MILES_PORT` isn't 8765, use that port in the steps below.
  3. Copy the database if there is one:

     ```powershell
     if (Test-Path private\miles.db) { Copy-Item private\miles.db "private\miles-backup-$(Get-Date -Format yyyyMMdd-HHmmss).db"; Get-ChildItem private\miles*.db } else { "No database yet, nothing to copy." }
     ```

  4. Start MILES:

     ```powershell
     uv run miles serve
     ```

     `MILES database:` shows `private\miles.db` in this folder, then `MILES is starting at http://127.0.0.1:8765` follows, and `Application startup complete.` appears.
  5. Open the printed address in a browser. Home shows `Connected` in green, with a version and a database revision. If the page says the UI isn't built, run `npm run build` in a second window and reload.
  6. In a second PowerShell window, run `Invoke-RestMethod http://127.0.0.1:8765/api/health`. It shows `status` `ok`, `name` `MILES`, a `version` and a `db_revision`.
  7. Press Ctrl+C in the first window. The last line from MILES is `Finished server process`, with no `Traceback`.

  If something looks wrong, stop MILES and copy the backup back over `private\miles.db`. (From PR #79 and PR #81.)
- **Decide on a backup before MILES holds real data (ML-02, #3).** Every start upgrades the database with no copy first. That is harmless while there are no tables. Once there is data, a wrong upgrade that succeeds can't be undone. (From PR #81.)
- **Windows: a program listening on all addresses on the same port isn't detected.** If it listens on `0.0.0.0` or `[::]`, `miles serve` starts anyway and takes the `127.0.0.1` traffic. Trying a connection first would catch it, but adds about two seconds to every start and leaves a gap between the check and the bind. (From PR #81.)
- **A startup failure inside uvicorn still shows a traceback** before the `MILES could not start:` message. It needs the command's own upgrade to pass and the app's to fail, so it's rare. Fixing it means changing the app's startup in `src/miles/api/app.py`. (From PR #81.)
- **The "not a database" message is three lines long.** `migrate_to_head` in `src/miles/db/migrate.py` puts SQLAlchemy's whole text in `DatabaseSetupError`, including a "Background on this error" link. Use only the database's own message (`error.orig`) for a `DBAPIError`. A locked database also ends with "Check MILES_DB_PATH.", which is misleading there, because the path is right and another program has the file open. Give that case its own advice. (From PR #81.)
- **T8 (#27): reuse the server code from `miles serve`.**
  - `_prepared_server()` in `src/miles/cli.py` does every check and gives the server and its bound socket. Use it for desktop mode too, so `main` reports failures the same way. Pass both to `miles.desktop` as arguments: if `miles.desktop` imported `miles.cli`, the two would import each other.
  - Run `server.run(sockets=[sock])` on the thread, inside the `with` block. The window must stay on the main thread.
  - The server is ready when `server.started` is true. If its startup fails, it raises `SystemExit` inside the thread, which ends silently. So wait for `server.started` or the end of the thread, whichever comes first.
  - The socket already listens while the database is upgraded, so an early request waits and is answered once the server is ready.
  - To stop, set `server.should_exit = True` and join the thread before leaving the `with` block. The port is then free at once.
  - uvicorn handles Ctrl+C only on the main thread, so desktop mode must handle it itself. `_ctrl_break_as_ctrl_c()` also works only there.
  - Bare `miles` now exits with code 2, and `test_no_command_or_an_unknown_one_is_a_usage_error` checks that. Change both when it opens the window. (From PR #81.)
- **T12 (#31) docs:** cover `miles serve`, its exit codes and the "Starting MILES" bullet in the README's "Backend conventions". (From PR #81.)
- **Test gap: one test could hang instead of failing.** In `tests/test_cli.py`, `test_any_other_upgrade_error_shows_only_its_type` would start a real server and hang if the command stopped calling `migrate_to_head`. Patch `build_server` there to raise an error, so that it fails fast. (From PR #81's review.)
- **Owner to confirm two choices in `miles serve`, if wanted:** Ctrl+C ends with exit code 0, and every start prints the database path. (From PR #81.)
- **Owner to confirm the "UI not built" page**, if not already done: its look and wording. The choices behind it are easy to change too: it has status 503, it appears at every address outside `/api`, and a missing file under `/assets/` is a "Not Found" instead of the UI. (From PR #80.)
- **T12 (#31) docs:** cover the "Serving the UI" bullet in the README's "Backend conventions". (From PR #80.)
- **Decide what Verify should test, now that `miles serve` exists.** "Local verification setup" in `docs/TESTING_AND_EVALUATION.md` starts the Vite dev server. The UI built and served by the backend is closer to what the owner uses. (From PR #80.)
- **T8 (#27): check the served UI in the desktop window.** PR #80 was verified in an ordinary browser only. The owner's first real start, above, covers the built UI with the real start command. (From PR #80.)

## Data extraction (ML-03)

- **Check the package against the real exports.** It has been tested with invented data only. When the owner first runs the import command (#59), look for `date_unparsed` and `encoding_repaired` warnings. (From PR #63.)
- **Confirm what `✓` and `◦` mean in the real notes.** The importer reads them as ticked and unticked. Check this on the owner's first run of #59. (From PR #66.)
- **Compare the checklist staging file with the real sheet at the first import (#59).** Check that the number of courses and items matches. Look for `marks_on_heading_row` warnings, a course that is really an item (its neighbour's label was deleted), and course-level rows with names other than tutorial, assignment or test, which stay under post-lecture with no warning. (From PR #67.)
- **Owner to decide: warn about ticks on an unlabelled checklist row?** They are dropped silently, because the scope treats every such row as part of the colour key. If an item's label was deleted, its ticks are lost that way. A small warning would show it. (From PR #67.)
- **Owner to review the checklist format assumptions, if wanted.** An unreadable latest file fails the import instead of falling back to an older semester, a section row after a tutorial, assignment or test row is ignored, and ticks on course and section rows aren't stored. (From PR #67.)
- **Owner to answer two questions about the checklist dates, before ML-04 (#10) uses them.** Are the first five date columns of the latest tab the Monday to Friday before the sixth? If so, a follow-up can date their ticks. Does that semester have a break of three or more whole weeks? If so, raise `MAX_STEP_DAYS` in `src/miles/extract/checklist.py`, because every date before the break is dropped. (From PR #75.)
- **ML-04 (#10): handle checklist ticks whose column has no date.** Their heading is kept. Don't drop them silently. (From PR #75.)
- **Test gap: a non-date heading before a suspect date.** No automated test has a heading that isn't a date to the left of a suspect dated one, such as `Notes, 3/3, 4/8`. The current behaviour is correct: `Notes` and `3/3` are both suspect and the warning counts 1. Add the case to `tests/test_extract_checklist.py` when it is next changed. (From PR #75's review.)
- **Check the Reminders importer at the first real import (#59).** It was built from the scope's description of the layout and tested with invented data only. If the real files differ, they are listed as skipped (`bad_layout`) or give warnings. (From PR #65.)
- **Owner to confirm two things the Reminders export lost, before ML-04 (#10) uses the data.** Did any reminder have a due time that matters? The export shows 12:00 AM for all of them, which is read as "no time". Does any reminder outside the `recurring` list repeat? It isn't marked, and nothing warns about it. (From PR #65.)
- **Owner: do the first real import.** In the main MILES folder, with `main` checked out and up to date:
  1. Run `uv run python -m miles.extract`.
  2. Compare the counts with what you expect: the number of notes and reminders, and the courses and items in the sheet. `suspect_date_columns` should say `5 columns`. A much higher number means a long break, or a wrong date late in the sheet.
  3. Look at any `date_unparsed`, `encoding_repaired` or `marks_on_heading_row` line.
  4. Run `git status`. It must not list anything from `private/`.

  Keep the original exports afterwards, because staging has no backup. The summary is safe to paste in an issue apart from the paths, which include the Windows user name. (From PR #75 and PR #78.)
- **#60: reuse the manual rows from PR #78.** All 23 were run against the command and passed. The file was deleted at the merge; read it with `git show bd3eefe:docs/summaries/PR78_import-command.md` (section 6). Rows 1, 2, 3, 5, 6 and 8 cover what the permanent section needs. Rows 9 to 15 and 18 to 20 cover the known limits, the folder check and the output. (From PR #78.)
- **Add a `miles` subcommand for the import, if wanted.** It can call `miles.extract.__main__.main(argv)`, which returns the exit code. (From PR #78.)
- **Owner to decide: keep old staging when every file is skipped?** Today a notes or reminders run that can't read any file replaces good staging with a document that has no records. The skipped file names are listed only there. Failing the source instead would keep the old file. (From PR #78.)
- **A nearly empty checklist can replace good staging.** Only general items, or one stray label read as a course, is enough to pass the "no courses" guard. Compare the counts in the summary. (From PR #78.)
- **Gaps in the private folder check.** It doesn't recognise another checkout or worktree of this repo, or a network share whose root is a subfolder of the repo. (From PR #78.)
- **Unexpected import errors show only a class name.** The message is hidden because it can quote an export. To see it, call the importer by hand, and don't paste the result in public. (From PR #78.)
