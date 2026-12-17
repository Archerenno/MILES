# TODO

Open follow-ups that were deferred rather than fixed.

## Core platform (ML-01)

- **Small gap in the pywebview import guard.** A test now imports every `miles` module and catches any attempt to load `webview`. It skips the migration scripts and `__main__` modules, and doesn't cover `tests/`. There, only a direct module-level import is caught, not one inside `if` or `try`. (From PR #33 and PR #82.)
- **Bump `astral-sh/setup-uv` by hand.** It is pinned to the exact tag `v10.4.2` in `.github/workflows/ci.yml` because no floating major tag exists, so it never updates itself. A commit-SHA pin was considered and not adopted. (From PR #33.)
- **Owner to confirm PR #33 assumptions** if not already done: ruff rule set `E, F, I, B, UP`, the extra `npm run format` script, and the third-party `astral-sh/setup-uv` action.
- **Empty `MILES_DB_PATH=` points at the repo root folder.** It becomes `Path(".")`, which resolves to the repo root directory. `miles serve` stops with a clear message ("the path is a directory, not a file"), but the settings still accept the value. Reject it in the `Settings` validator. (From PR #35, PR #77 and PR #81.)
- **`Settings` accepts an unsafe `MILES_PRIVATE_DIR`.** An empty value means the repo root, and a value such as `data/exports` or `~/exports` (`~` isn't expanded) means a folder in the public repo that git doesn't ignore. The import command refuses all of these with `check_private_dir`, but the check lives only there. Any other code that reads or writes `private_dir` needs the same check. The desktop window already does without it: it writes its temporary data to `<private_dir>/webview` and deletes that folder when it closes. With an unsafe value, that data sits in a folder git doesn't ignore while MILES runs, for example `webview` in the repo root. Follow-up: share `check_private_dir` and call it before the window starts. `miles serve` doesn't use the folder. (From PR #62, PR #78, PR #81 and PR #82.)
- **Later ML-01 tasks must count three settings.** #22 to #26 and #31 were planned when `Settings` had only `db_path` and `port`. Any that pins the list of settings, the `.env.example` keys or the settings docs must include `private_dir`. (From PR #62.)
- **Cosmetic, from PR #35's review:** `default_env_file()` in `src/miles/config.py` is annotated `-> Path | None` though only the test patch returns `None`, and the `settings` parameter of `test_settings_fixture_is_outside_private` has no type annotation. From PR #62: the docstrings in `tests/conftest.py` mention only the database path, though the fixture now redirects the private folder too.
- **Standalone `npm run build` doesn't typecheck.** `vite build` never runs `tsc`, so a build on its own can succeed with type errors; `npm run check` and CI run the typecheck as a separate step. Once TypeScript 7's ecosystem settles, consider adding `tsc --noEmit` to `build`. (From PR #36.)
- **Decide on id reuse before ML-02's (#3) first table.** Without `AUTOINCREMENT`, SQLite gives a deleted highest id to the next row. Foreign keys protect links inside the database, but an id kept elsewhere (a log, an export, the AI's notes) could end up pointing at a different record. (From PR #50.)
- **Composite constraint names.** The `uq` and `fk` templates in `NAMING_CONVENTION` use only the first column, so two composite unique constraints on one table that start with the same column silently get the same name, and a later migration can't tell them apart. Name them explicitly, or widen the templates before the first table. (From PR #50.)
- **`base.py` docstring.** It says an unnamed `CheckConstraint` raises when its table is created. It raises earlier, when the model class is defined. (From PR #50.)
- **Worker-thread test.** `test_session_is_usable_from_a_worker_thread` still passes if `check_same_thread=False` is removed from `create_db_engine`, because the locked SQLAlchemy version already defaults to it for file databases. Assert the setting directly. (From PR #50.)
- **Trailing slash on sections.** `/section/` opens the section but doesn't mark its link as current, because every `NavLink` uses `end`. Decide how to handle it when the second section is added. (From PR #52.)
- **Keyboard and screen reader follow-ups.** Reconsider a skip link, and moving focus or announcing the page after switching section, once there are several sections. (From PR #52.)
- **Styling has no automated tests** beyond the first-paint colour. A regression in fonts, contrast, link height or layout would pass CI, so it rests on the manual rows. (From PR #52.)
- **Section registry limits.** Sections can't have sub-pages (paths match exactly), so the first epic that needs them extends the format. Duplicate ids or paths aren't detected. (From PR #52.)
- **Owner to decide before ML-02 (#3): check links after every migration run.** Foreign keys are off during migrations, so one that deletes a parent row leaves its linked rows pointing at nothing and still succeeds. Today each data migration must run `PRAGMA foreign_key_check` itself. One check in `src/miles/migrations/env.py`, before the run is committed, would be safer. (From PR #77.)
- **Owner to confirm the ruff hooks in `alembic.ini`.** They tidy each new revision automatically. The issue didn't ask for them. (From PR #77.)
- **A wrong `MILES_DB_PATH` can change another app's database.** If it points at another program's SQLite file, MILES adds an `alembic_version` table to it without warning. Consider refusing a database that has tables but no `alembic_version`. (From PR #77.)
- **Read ML-02's (#3) first generated revision closely.** The baseline is empty, so that is the first use of autogenerate and table rebuilds on real models. (From PR #77.)
- **Test gap: `isolation_level = None` in `create_migration_engine`.** No test fails if it's removed, because the explicit `BEGIN` is enough on the current driver. It's kept because SQLAlchemy recommends the two together. (From PR #77.)
- **ML-02 (#3), with the first table: test that `env.py` loads `miles.db.models`.** Today, removing that import (`src/miles/migrations/env.py`, line 9) breaks no test, and the drift check would miss a model that isn't registered. (From PR #77.)
- **Small test gap in the migration runner.** `NullPool` or `dispose()` in `src/miles/db/migrate.py` can be removed without a test failing. (From PR #77.)
- **Home checks the backend only when it opens.** There is no "Try again" button and no repeated check; reloading the page does it. There is no timeout either, so a backend that accepts the request but never answers leaves Home on "Checking the backend…". Decide whether it needs any of these, now that `miles serve` starts the backend. (From PR #76.)
- **The API client doesn't check response shapes and drops error details.** On Home, a missing field shows as blank, but a `null` body would crash the page, because there is no error boundary. `ApiError` has only the status. Decide these in the first epic whose backend returns real error messages. (From PR #76.)
- **Home's error wording is loose in two cases.** "Can't reach the backend" also appears when the backend answered with an error status, and a successful answer that isn't JSON is reported as "got no answer". Tidy it if the wording is revised. (From PR #76's review.)
- **Test gap: a cancelled health request.** `Home.test.tsx` proves the request is cancelled when Home closes, but not that its late result is ignored. Rendering Home in `StrictMode` would cover it. (From PR #76's review.)
- **Owner to confirm the look of Home's three states**, if not already done: the wording, the green "Connected" and the first use of orange (`--color-attention`). If the green stays, add status lines to the uses of `--color-highlight` in `docs/design.md`. (From PR #76.)
- **Owner to decide before ML-02 (#3) adds real data: the API documentation pages load outside scripts.** `/docs` and `/redoc` load code from `cdn.jsdelivr.net`, an icon from `fastapi.tiangolo.com` and, for `/redoc`, Google Fonts. That code runs on the same origin as an API with no login, so it could read private data once MILES serves any (hard rule 1 in `CLAUDE.md`). Either turn the pages off in `create_app` or serve the files from MILES. (From PR #79.)
- **Turn FastAPI's telemetry off explicitly.** It exports nothing today, because `FASTAPI_OTEL_AUTO_CONFIGURE` isn't set and the export packages aren't installed. Passing `telemetry={"auto_configure": False, "tracing": False, "metrics": False, "logs": False}` to `FastAPI()` in `src/miles/api/app.py` would keep it off whatever the environment. (From PR #79.)
- **Test that a request's session never commits by itself.** With the first route that writes, add an API test that unsaved changes are dropped, both after a normal answer and after an error. It was tried by hand and works. (From PR #79's review.)
- **Starlette's test client wants `httpx2`.** Tests print a deprecation warning about `httpx`. Switch when dependencies are next changed. (From PR #79.)
- **`MilesModel` docstring on `created_at`.** The docstring in `src/miles/db/base.py` says `created_at` "is set on insert", but its `default_factory` sets it when the object is built. Correct the wording. (From PR #123's review.)
- **Keep `docs/architecture.md` current.** It names the one route (`GET /api/health`), "no table registered yet" and the three settings. Each later epic that adds a table, route or setting should update the page, or it will drift. (From PR #123.)
- **Owner to decide:** delete the "Later ML-01 tasks must count three settings" bullet above, which is stale now that #31 has merged? (From PR #123.)
- **Owner: do the first real start of MILES by hand.** `miles` and `miles serve` both create or upgrade the real database, `private/miles.db`, with no backup. They have only been tried on temporary databases. The database is opened as soon as either one starts, so do steps 1 to 3 first: pressing Ctrl+C when you see the path is too late. In PowerShell, in the main MILES folder, with `main` checked out and up to date, do every step in the same PowerShell window unless it says otherwise:

  1. Install the command, build the UI, then clear settings left over from testing:

     ```powershell
     npm run setup
     npm run build
     Remove-Item Env:MILES_DB_PATH, Env:MILES_PRIVATE_DIR, Env:MILES_PORT -ErrorAction SilentlyContinue
     ```

  2. Check which database, private folder and port `.env` sets:

     ```powershell
     if (Test-Path .env) { Select-String -Path .env -Pattern 'MILES_DB_PATH|MILES_PRIVATE_DIR|MILES_PORT' | ForEach-Object Line } else { "No .env file, so MILES uses private\miles.db and port 8765." }
     ```

     Go on if it prints nothing, the "No .env file" line, or only `MILES_DB_PATH=private/miles.db`, `MILES_PRIVATE_DIR=private` and a port. If either of the first two has another value, or none, stop and correct `.env` first. If `MILES_PORT` isn't 8765, use that port in the steps below.
  3. Copy the database if there is one:

     ```powershell
     if (Test-Path private\miles.db) { Copy-Item private\miles.db "private\miles-backup-$(Get-Date -Format yyyyMMdd-HHmmss).db"; Get-ChildItem private\miles*.db } else { "No database yet, nothing to copy." }
     ```

  4. Start MILES without the window:

     ```powershell
     uv run miles serve
     ```

     `MILES database:` shows `private\miles.db` in this folder, then `MILES is starting at http://127.0.0.1:8765` follows, and `Application startup complete.` appears.
  5. Open the printed address in a browser. Home shows `Connected` in green, with a version and a database revision. If the page says the UI isn't built, run `npm run build` in a second PowerShell window and reload.
  6. In a second PowerShell window, run `Invoke-RestMethod http://127.0.0.1:8765/api/health`. It shows `status` `ok`, `name` `MILES`, a `version` and a `db_revision`.
  7. Press Ctrl+C in the first PowerShell window. The last line from MILES is `Finished server process`, with no `Traceback`. One that ends in `ConnectionResetError` is rare and harmless.
  8. Open the desktop window, and watch it as it appears:

     ```powershell
     uv run miles
     ```

     A window titled `MILES` opens. Below the title bar it's dark from the first moment, with no white flash, then it shows the same Home as the browser did. Resize it, maximise it and restore it: the page follows smoothly. Look at the title bar and the icon for the decision in the next item.
  9. Close the window with the X. The prompt comes back within about five seconds, with no `Traceback` (the same exception as in step 7). Then run `$LASTEXITCODE; Test-Path private\webview`. It shows `0` and `False`. If it shows `True`, that's harmless: the folder holds only the window's temporary data, and the next normal close removes it.
  10. Run `uv run miles` again. When the window shows Home, click the terminal and press Ctrl+C. The window closes within about a second and the prompt comes back within about five. Then run `$LASTEXITCODE`. It shows `0`.

  If something looks wrong, stop MILES and copy the backup back over `private\miles.db`. (From PR #79, PR #81 and PR #82.)
- **Owner to decide: a dark title bar and a MILES icon?** The title bar follows the Windows setting for apps, so it's light above the dark page on a PC where apps are set to light. The icon is a generic one. The owner has been asked and hasn't answered yet. A bar that is always dark needs Windows-specific code or a window without the Windows frame, and an icon needs artwork. (From PR #82.)
- **Owner to confirm the 2-second limit on stopping, if wanted.** Closing the window or pressing Ctrl+C waits at most 2 seconds for open requests (`SHUTDOWN_TIMEOUT` in `src/miles/server.py`). That number is an assumption and easy to change. (From PR #82.)
- **Decide what happens to long requests when MILES stops, before adding any (such as AI calls).** The server waits 2 seconds (`SHUTDOWN_TIMEOUT` in `src/miles/server.py`), then cuts off what is still running, and the client gets a 500. An `async` request is cancelled, so it must be able to stop halfway without leaving anything half done. A plain `def` request isn't cancelled: its thread keeps running after the server's own shutdown. In window mode it's cut off when the process exits. Under `miles serve` it finishes first, which delays the exit. Don't just raise the limit: a lost connection on Windows makes every stop that it affects take the full time. (From PR #82.)
- **Three window failures have never been tried for real:** a missing WebView2, a window that fails to open and a server that is too slow to start. Automated tests imitate the last two. (From PR #82.)
- **A missing or failing WebView2 isn't noticed.** Without it, pywebview silently uses the old Internet Explorer engine. If it fails to start, the window stays empty and only pywebview's log says why. Windows 11 includes WebView2, so this is unlikely. (From PR #82.)
- **Failure messages are lost when MILES is started from a shortcut.** They go to the terminal, which closes together with MILES. The terminal stays open beside the window for now, because hiding it would lose these messages every time. Decide how to show them, for example in a message box, when MILES gets a shortcut. (From PR #82.)
- **Errors on the window's own thread can show their text.** pywebview runs the window on its own thread. A Python error there ends with a .NET traceback that includes the error's text, and pywebview's own log can print tracebacks too. MILES's rule is to show only an error's type. Nothing there is personal today. Revisit before the window handles private data in Python, for example through `js_api`. (From PR #82.)
- **Check links before MILES shows imported or outside content.** A link that asks for a new window goes straight to `webbrowser.open`, whatever its address is. A plain link to another site would load inside the MILES window. MILES has neither today. Allow only `http` and `https` in new windows, and keep other sites out of the window. (From PR #82.)
- **The "UI not built" page gives advice the window can't follow.** It says to reload the page, but the window has no reload key, so MILES must be restarted. Change the wording in `src/miles/api/ui.py`, or add a reload key with the shared shortcuts (ML-28, #49). (From PR #82.)
- **Two copies of MILES on different ports share the window's folder.** Both use `<MILES_PRIVATE_DIR>/webview`, so closing one can delete data that the other is using. On the same port, the second copy is refused before that. (From PR #82.)
- **Smaller limits of the desktop window.** Ctrl+Break, or ending the process, leaves the `webview` folder behind until the next normal close. If the server stops while the window is open, the window stays open on a dead backend. (From PR #82.)
- **Decide on a backup before MILES holds real data (ML-02, #3).** Every start upgrades the database with no copy first. That is harmless while there are no tables. Once there is data, a wrong upgrade that succeeds can't be undone. (From PR #81.)
- **Windows: a program listening on all addresses on the same port isn't detected.** If it listens on `0.0.0.0` or `[::]`, MILES starts anyway, with or without the window, and takes the `127.0.0.1` traffic. Trying a connection first would catch it, but adds about two seconds to every start and leaves a gap between the check and the bind. (From PR #81.)
- **A startup failure inside uvicorn still shows a traceback** before the `MILES could not start:` message. It needs the command's own upgrade to pass and the app's to fail, so it's rare. Fixing it means changing the app's startup in `src/miles/api/app.py`. (From PR #81.)
- **The "not a database" message is three lines long.** `migrate_to_head` in `src/miles/db/migrate.py` puts SQLAlchemy's whole text in `DatabaseSetupError`, including a "Background on this error" link. Use only the database's own message (`error.orig`) for a `DBAPIError`. A locked database also ends with "Check MILES_DB_PATH.", which is misleading there, because the path is right and another program has the file open. Give that case its own advice. (From PR #81.)
- **Test gap: one test could hang instead of failing.** In `tests/test_cli.py`, `test_any_other_upgrade_error_shows_only_its_type` would start a real server and hang if the command stopped calling `migrate_to_head`. Patch `build_server` there to raise an error, so that it fails fast. (From PR #81's review.)
- **Owner to confirm two choices in `miles serve`, if wanted:** Ctrl+C ends with exit code 0, and every start prints the database path. (From PR #81.)
- **Owner to confirm the "UI not built" page**, if not already done: its look and wording. The choices behind it are easy to change too: it has status 503, it appears at every address outside `/api`, and a missing file under `/assets/` is a "Not Found" instead of the UI. (From PR #80.)
- **Decide what Verify should test, now that `miles serve` exists.** "Local verification setup" in `docs/TESTING_AND_EVALUATION.md` starts the Vite dev server. The UI built and served by the backend is closer to what the owner uses. (From PR #80.)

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
- **Owner: do the first real import.** Follow "Run the import" in [`docs/setup/data-export.md`](setup/data-export.md). Then check the results: compare the counts with what you expect (the number of notes and reminders, and the courses and items in the sheet). `suspect_date_columns` should say `5 columns`; a much higher number means a long break, or a wrong date late in the sheet. Look at any `date_unparsed`, `encoding_repaired` or `marks_on_heading_row` line. (From PR #75 and PR #78.)
- **Add a `miles` subcommand for the import, if wanted.** It can call `miles.extract.__main__.main(argv)`, which returns the exit code. (From PR #78.)
- **Owner to decide: keep old staging when every file is skipped?** Today a notes or reminders run that can't read any file replaces good staging with a document that has no records. The skipped file names are listed only there. Failing the source instead would keep the old file. (From PR #78.)
- **A nearly empty checklist can replace good staging.** Only general items, or one stray label read as a course, is enough to pass the "no courses" guard. Compare the counts in the summary. (From PR #78.)
- **Gaps in the private folder check.** It doesn't recognise another checkout or worktree of this repo, or a network share whose root is a subfolder of the repo. (From PR #78.)
- **Unexpected import errors show only a class name.** The message is hidden because it can quote an export. To see it, call the importer by hand, and don't paste the result in public. (From PR #78.)
- **Owner: check the two Shortcut recipes in [`docs/setup/data-export.md`](setup/data-export.md).** They were written from the scope and weren't tested on a phone. Compare them with the Shortcuts you used, correct the page if they differ, then remove its "Check the two Shortcut recipes first" note. Do this before the catch-up export (#51). Check the file names too: the import orders reminders by the number at the end of `RemindersExport-<n>.txt`. (From PR #83.)
- **ML-04 (#10) and the catch-up (#51): don't read hand-added notes as deleted.** A catch-up export holds only what the Shortcut makes. A note file that was added to `private/notes/` by hand, whose name doesn't start with `NotesExport`, won't be in it. The comparison must not report such a note as deleted. (From PR #83.)
- **ML-04 (#10): match records between exports by their fields, not by `id`.** Ids are file names and shift between exports, and note titles aren't unique. See "What staging can't tell ML-04" in [`extract-package.md`](extract-package.md). (From the ML-03 scope.)
- **Small gaps in the export guide, if wanted.** It doesn't say when the `private/old-exports-<date>/` folders are safe to delete. It doesn't say outright when to redo an export (the first one was wrong) rather than do a catch-up (newer data); a redo replaces the baseline `private/staging/`. A second redo on the same day suggests the same folder name; Windows asks before replacing, but the guide could say to add a suffix. (From PR #83's review.)

## Chat core (ML-16)

- **T4 (#89): decide on a key with surrounding spaces.** `MILES_ANTHROPIC_API_KEY` is kept exactly as typed, so a pasted key with a leading or trailing space reaches the client as is. Strip it, or reject it with a clear message, when the client is built. (From PR #141's review.)
- **A raw `ValidationError` shows a rejected cap or rate.** `str(error)` includes `input_value='0'` for a bad `MILES_AI_MONTHLY_CAP_NZD`, as it already does for a bad port. `miles serve` prints only the field's message, but the alembic CLI path (`src/miles/migrations/env.py`) shows the raw value on a bad setting. The key is never shown. If later code logs a raw `ValidationError`, the same applies. (From PR #141's review.)
- **Test gap: `tests/test_isolation.py` restoring the developer's variables.** Its module fixture changes the real `os.environ` and puts each `ANTHROPIC_*` value back afterwards. No test checks the restore (it would have to run after the module); the reviewer read it. (From PR #141.)
- **Undocumented accepted spellings.** `MILES_AI_MONTHLY_CAP_NZD=1e2` is read as 100, and `MILES_AI_HARD_STOP` accepts `yes`, `on` and `1` (pydantic defaults). The README's summary says "a cap or rate of 0 or below stops the start"; `NaN`, blank and words do too. Tidy the wording if wanted. (From PR #141.)
- **The client task: `CLAUDE_*` variables and stored sign-ins.** Tests clear only `ANTHROPIC_*`. The task that builds the Claude client should build it from an explicit key and address so nothing else leaks in. (From PR #141.)
- **Owner to check [`docs/setup/claude-api-key.md`](setup/claude-api-key.md) against the real Console** the first time a key is made: the address `https://platform.claude.com` and the "API keys" wording. Also confirm the defaults: NZ$30 a month, hard stop off (MILES keeps answering in a cheaper form past the cap) and 1.80 NZD per USD. The guide describes behaviour at the cap that later #17 tasks build; its status line says so. (From PR #141.)
