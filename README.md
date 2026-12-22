# MILES

**MILES** (Master Integration Lifestyle & Execution System) is a local-first personal system manager: one place that holds my personal systems (calendar, work priorities, day scheduling, goals and more), enforces their rules and automates the well-defined parts. MILES is also the name of the AI built into it.

**Its #1 goal is to make me more productive over the long term**, by enforcing my systems, continually improving them, getting rid of bad habits and cutting the time my systems take to run. See [`plan/MASTER_PLAN.md`](plan/MASTER_PLAN.md) for the vision, principles and epics.

The code is public. Personal data lives in the gitignored `private/` folder and is never committed.

## Dev pipeline

The pipeline lives in `.claude/`: the prompts are under `.claude/skills/` and `.claude/agents/`, and `.claude/hooks/guard-merge.sh` just blocks merges until the workflow is at the correct point, which means it can be easily removed if needed. `.claude/settings.json` registers that hook. Also for a conceptual overview, its a bit messy but the drawing below is how I planned the interaction between the diff agents:
<img width="1150" height="1530" alt="image" src="https://github.com/user-attachments/assets/6180cbe8-5565-4c4c-82c7-9016937b5c6a" />


## One-command pipeline: `/autoship <github-issue-number>`

`/autoship 12` runs the whole flow with nobody watching: it fetches GitHub issue #12 (via `gh`), has one agent plan and build it, loops review→revise up to 3 times, writes the summary with a **low / med / high** criticality rating, runs the summary's manual testing table against the locally running app (see below), and then:
- **low**: runs finish-cleanup, merges, and closes the issue (label `status:done`).
- **med**: the same, after an extra thorough reviewer pass (callers, edge cases, test strength).
- **high**: stops before merging and labels the issue `status:review`. You do a formal review using the summary's checklist and record it as a PR comment starting `Formal review: approved`, then run `/finish-cleanup`.
- Any stage that blocks: stops and labels the issue `status:blocked`, with a comment saying why.

Either way it sends a push notification and prints `CRITICALITY: ...` at the end. Finish-cleanup refuses to merge a high PR without its formal review. Every PR opens as a draft, and finish-cleanup takes it out of draft just before it merges.

**How the rating is decided.** Each change is scored on two axes, and the rating is the higher of the two:
- **Technical risk**: whether reverting the PR would put things right if the code is wrong. It's high only if it wouldn't, for one of these: your real data, privacy, actions outside MILES (messages, other accounts, files it doesn't own), or money.
- **Design decisions**: how much the change alters how MILES works conceptually, whether or not the issue asked for it. Only a really big change to a core part is high, so that reading the high reviews is enough to understand how MILES achieves its outcomes. Those summaries include a short "How it works now" section.

Planner assumptions, CI changes and unchecked criteria don't make a change high on their own. Assumptions that change behaviour or stored data are listed under "Decisions made for you" in the final report.

The summary's first section shows both scores. The full rubric is in `.claude/skills/summarize/SKILL.md`. The pipeline also supports a **critical** level that needs a second developer's approval, but only for team projects. MILES is set to `Team: solo` in `.claude/workflow.md`, so anything that would be critical is rated high.

Run it from:
- **Laptop:** `claude --agent orchestrator "/autoship 12"` in the project repo. The `orchestrator` agent runs the pipeline on Haiku with a small context. Plain `claude "/autoship 12"` still works, but then the orchestration runs on your session's own model and context, which costs much more.
- **Phone:** start a Claude Code session on the project repo in the Claude app (cloud), or connect via Remote Control to a session on your laptop, and send `/autoship 12`. Claude in Chrome only works on your laptop, so use Remote Control if you want Verify to run.

### Automated manual testing: `/verify <PR#>`

Each summary's manual testing table tags every row with a `Mode`: `browser`, `cli` or `human`. A Verify agent then works through the table as a black-box tester. It reads only the table, never the code. It starts the app from the feature worktree, runs `browser` rows in a new tab of your Chrome through the **Claude in Chrome** extension, runs `cli` rows with the shell, and writes ✅ / ❌ / 👤 plus what it saw into the table's `Verified` column.

- **❌** goes back to Execute as a revision, which counts as a review round. Nobody edits an expected output to make a row pass.
- If a row is the *only* check of an acceptance criterion and it isn't ✅ (skipped, couldn't run, or a `human` row), the thorough reviewer checks it from the code, and if it can't, the issue is marked blocked for you to check. On a high change, the row goes on your review checklist instead.

**Skipping it:** `/autoship 12 --skip-verify` skips Verify for that run. To turn it off for the whole project, add `- Verify: off` to the `## Local verification setup` section.

Setup: the `## Local verification setup` section at the top of `docs/TESTING_AND_EVALUATION.md` tells Verify how to start the app (start command, readiness check, base URL, allowed hosts, test accounts). The format is in `.claude/skills/verify/SKILL.md`. Keep it current when the way the app starts changes; without it, Verify can't start the app and marks those rows 👤.

### Large features → epics

The planner first sorts each ticket by size. A **large** feature isn't planned as one PR:
1. An Opus agent maps the codebase integration points, then a Fable agent defines the finished feature at both outcome and technical level, together producing `plan/epics/<slug>/scope.md`.
2. A fresh Opus agent (low effort) that sees only that document splits it into atomic tasks, each with an id, title, description, dependencies and start prompt (`tasks.md`, see `.claude/skills/breakdown/SKILL.md`).
3. `/autoship` turns the original issue into the epic (label `epic`, plus a task checklist in its body) and creates one issue per task (label `epic:<slug>`, dependencies recorded in the body), with the parent's milestone if it has one.
4. The scope and tasks merge to the base branch in a docs-only PR. Each task then runs through the normal single-ticket pipeline, and a task only starts once all its dependencies have merged. A HIGH task pauses only the tasks that depend on it.
5. When every task has merged, a close-out PR folds the scope into `docs/`, deletes `plan/epics/<slug>/`, and closes the epic.

- `/autoship <id>`: epic tasks run **one at a time**.
- `/autoship-parallel <id>`: independent tasks run **concurrently** (waves of up to 3, merged one by one).
- `/autoship <epic-issue-number>` (or `/autoship-parallel <epic-issue-number>`) **resumes** an epic, e.g. after you've reviewed and merged a HIGH task with `/finish-cleanup`.

### Dependencies

Every issue must have a machine-read `Depends on:` line in its body, e.g. `Depends on: #3, #5` or `Depends on: none`. Before doing anything else, `/autoship` checks it. If the line is missing, or any dependency isn't closed as completed, the run stops without changing anything and reports what it's waiting on. An issue that's split into an epic becomes the epic and stays open until every task has merged, so anything that depends on it waits for the whole epic. Epics made before this change were separate issues, and the original carries a `Replaced by epic: #N` line, which the check follows.

### Running several at once

Each issue gets its own branch and git worktree (`../<repo>-<slug>`), and the merge guard keeps a stage marker per session (`.claude/state/current-stage-<session id>`). So you can run several `/autoship` sessions at the same time, locally or in the cloud.

### Project settings and token tracking

`.claude/workflow.md` holds `- Team: solo` and `- Check: npm run check`. The merge script runs the check once before it merges.

The pipeline in `.claude/` was synced from Conductor `dev` (commit `776043b`) on 2026-12-22 (2026-12-21T23:15Z). To check whether its token savings hold, wait until 5-10 issues have shipped on it, then run Conductor's script against this project's transcripts:

```
node ../Claude_Code_Workflow/metrics/token-usage.js ~/.claude/projects/C--Users-User-Repos-My-Life---A-personal-system-manager --since 2026-12-21T23:15:00Z
```

Compare the average per run for each stage with Conductor's `metrics/baseline-2026-12.md`. Also check the number of review rounds and blocked issues, since extra rounds can cancel out a saving.

### Issue tracking

Tickets are GitHub Issues on the project repo, managed with the `gh` CLI (`gh auth login` once). The pipeline creates these labels on first use:
- `status:brief`, `status:progress`, `status:review`, `status:blocked`, `status:done`
- `epic` for epic issues, and `epic:<slug>` for each epic's tasks

## Local setup

The merge-guard hook needs `jq` (`winget install jqlang.jq`) on Git Bash's PATH, and runs under Git Bash. Without `jq` it fails closed: it blocks every merge.

Requires [uv](https://docs.astral.sh/uv/) and Node.js 26 (see `.node-version`; for the npm task runner and the frontend). uv provisions Python 3.15 from `.python-version`.

**First time.** From the repo root:

```powershell
npm run setup    # uv sync (creates .venv), then npm ci in frontend/
npm run build    # builds the UI into frontend/dist, which the backend serves
uv run miles     # opens the MILES window
```

Without the build, MILES starts but shows a "UI not built" page.

**Running MILES.** `uv run miles` opens the desktop window; closing it stops MILES. `uv run miles serve` runs the server only, until Ctrl+C; open `http://127.0.0.1:8765` in a browser. **Both commands create or upgrade the configured database with no backup. In the main checkout that is the real `private/miles.db`, so set `MILES_DB_PATH` (and `MILES_PRIVATE_DIR`) to a temporary location first when you only want to try something.**

**Checks.**

```powershell
npm run check    # lint, test and build: the same checks as CI; run setup first
npm run lint     # ruff check, ruff format check and the TypeScript typecheck
npm run test     # pytest, then vitest
npm run format   # apply ruff formatting
npm run dev:ui   # Vite dev server for the UI; needs "uv run miles serve" running for /api calls
```

**Settings.** A `.env` file is optional: the defaults work. To change a setting, run `cp .env.example .env` and edit the copy. It has nine keys:

- `MILES_DB_PATH`: the SQLite database file (default `private/miles.db`).
- `MILES_PRIVATE_DIR`: the folder for personal exports and staging (default `private`).
- `MILES_PORT`: the local port for the HTTP server (default `8765`).
- `MILES_ANTHROPIC_API_KEY`: the Claude API key (default blank: no key). Setup: [`docs/setup/claude-api-key.md`](docs/setup/claude-api-key.md).
- `MILES_AI_MONTHLY_CAP_NZD`: the monthly budget for Claude calls, in NZ dollars (default `30`).
- `MILES_AI_HARD_STOP`: refuse every Claude call once the cap is reached (default `false`).
- `MILES_AI_NZD_PER_USD`: the fixed exchange rate used to cost Claude calls (default `1.80`).
- `MILES_ICLOUD_USERNAME`: the Apple ID email for the iCloud calendar (default blank: not set). Setup: [`docs/setup/calendar-credentials.md`](docs/setup/calendar-credentials.md).
- `MILES_ICLOUD_APP_PASSWORD`: the iCloud app-specific password (default blank: not set). Setup: [`docs/setup/calendar-credentials.md`](docs/setup/calendar-credentials.md).

Environment variables beat `.env`, which beats the defaults. A relative path resolves against the repo root. `.env` is gitignored.

`uv.lock` is committed. Don't regenerate it unless you're intentionally changing dependencies. CI runs `uv sync --locked` and fails if the lock is stale.

How the parts fit together, and what later work must follow: [`docs/architecture.md`](docs/architecture.md).

### Backend conventions

- **Python package.** `miles` lives in `src/miles` (`src/` layout, installed editable by `uv sync`), so tests always import the installed package, never the repo root.
- **One version number.** The version lives only in `pyproject.toml`; code reads `miles.__version__`, which comes from the installed package metadata.
- **Don't re-lock casually.** Every backend dependency the core platform needs is already declared. Locally, `uv run` (and so the npm scripts) silently re-locks if `pyproject.toml` changes, so check `uv.lock` isn't in your diff unless you meant to change dependencies.
- **Settings are passed, never global.** Only top-level entry points (the `miles` CLI, `python -m miles.extract`, Alembic's `env.py`) call `load_settings()`; everything else takes a `Settings` argument. Code that needs the private folder takes `settings.private_dir` or an explicit path from its entry point; it never builds `find_repo_root() / "private"` itself, because the test fixture can't redirect that. Nothing builds settings at import time. A bare `Settings(...)` reads the environment but never `.env`. Add a setting as a field on `Settings` plus a line in `.env.example` (a test fails if the two drift).
- **How settings resolve.** `MILES_*` environment variables beat the repo root's `.env` (start from `.env.example`), which beats the defaults. A relative `MILES_DB_PATH` or `MILES_PRIVATE_DIR` resolves against the repo root, not the current directory, so each worktree gets its own default `private/miles.db` and `private/`. `MILES_PRIVATE_DIR` (default `private`) is the folder for personal exports and staging; `MILES_DB_PATH` has its own default and doesn't follow it. Unknown keys are ignored silently, so a typo such as `MILES_PROT=9000` leaves the default in place. The Claude key is a pydantic secret, so printing the settings never shows it, and a blank one means no key; a cap or rate of 0 or below stops the start. MILES must run from a source checkout.
- **Tests never see real data.** An autouse fixture in `tests/conftest.py` clears `MILES_*` and `ANTHROPIC_*` variables, points the database and the private folder into `tmp_path` and disables the default `.env` lookup. Use the `settings` fixture when a test needs settings. `monkeypatch` is function-scoped, so a wider-scoped fixture that changes `os.environ` by hand (as in `tests/test_isolation.py`) must restore it itself.
- **Migrations.** Alembic is the only thing that creates or changes schema; never call `create_all` outside tests. The environment and revisions live in `src/miles/migrations/`. The app uses `migrate_to_head(settings)` and `current_revision(engine)` from `miles.db.migrate`. For a new table or column, import the model's module in `miles.db.models`, then run `npm run alembic -- revision --autogenerate -m "..."` and read the result before committing it. `npm run alembic -- upgrade head` prints nothing on success; `npm run alembic -- current` confirms it. **These commands act on the current checkout's configured database: in the main checkout, `upgrade` and `downgrade` change the real `private/miles.db` unless `MILES_DB_PATH` is set to another file first.** The app builds its Alembic config in code and never reads `alembic.ini`, which is for these commands only. Don't add a database URL to that file, or logging sections and `fileConfig`, which would disable existing loggers in the app and the tests.
- **Writing a migration.** All pending revisions run in one transaction, so a failed run changes nothing. Don't use `autocommit_block()`: it saves the earlier steps, and `VACUUM` still fails inside it. Foreign keys are off during migrations, because SQLite rebuilds a table to change it and enforcement could delete linked rows. A migration that deletes or moves rows must therefore run `PRAGMA foreign_key_check` itself and raise an error if it returns anything. Pass data as bound values, never inside the SQL text, because errors hide only bound values. `--sql` mode isn't supported. Two branches that add a revision on the same parent leave `main` with two heads, and MILES won't start. Right before merging, update the branch from `main`; if `npm run alembic -- heads` prints more than one line, point this revision's `down_revision` at the head from `main`. Reverting a PR that added a revision, after a database was upgraded to it, leaves that database at a revision the code no longer knows, and MILES refuses to start ("Can't locate revision"). Run `npm run alembic -- downgrade <previous revision>` on that database with the PR's code still checked out before reverting; no data is lost if this is forgotten, only the start.
- **Systems tables.** ML-02's four tables (`system`, `system_primitive`, `ledger_entry`, `active_system`) live in `miles.db.systems`. Rows are never deleted and the tables use `AUTOINCREMENT`, so an id is never given out twice. A later migration that rebuilds one of them (`batch_alter_table`) must pass `sqlite_autoincrement=True` in `table_kwargs` again; a test fails if it's lost. `sqlite_sequence` is SQLite's own table and stays after a downgrade. JSON columns use `JSON(none_as_null=True)` and are not nullable; assign a new value, never change one in place. A JSON column with a default uses `sa_column`, because with `sa_type` SQLModel also makes the default a column default and an explicit `None` would be stored as that default. Tests read back through a new session.
- **Call log table.** `ai_call` in `miles.db.ai_call` is the Claude call log. It holds what each call was for, its outcome, token counts and cost, never prompt or reply text, and it links to no other table. It sets these patterns: `AUTOINCREMENT` comes from `__table_args__` (`{"sqlite_autoincrement": True}`), and a later `batch_alter_table` on the table must pass it again in `table_kwargs`, or the rebuild drops it. With `AUTOINCREMENT` the primary key is stored inline, so its name `pk_ai_call` is in the model and revision but not in the database. A fixed set of values is a plain text column with a named `CheckConstraint`, not an `Enum`. An exact decimal uses `DecimalText`. SQLite's own `sqlite_sequence` table appears with the first `AUTOINCREMENT` table and stays after a downgrade. Using `AUTOINCREMENT` here decides nothing for other epics' tables.
- **Calendar tables.** ML-07's three tables (`calendar_source`, `calendar`, `calendar_event`) live in `miles.db.calendar`, which also exports the allowed values of each fixed-value column; the database checks them too, so adding a value needs a migration. An event is one occurrence: all-day with `start_date` and an exclusive `end_date`, or timed with `starts_at` and `ends_at`; the `time_shape` check refuses anything else. The database doesn't check that an end follows its start or limit text length, so the calendar service must. Delete a calendar's events before the calendar. No attendee, organiser, conference link or reminder is stored. A later `batch_alter_table` must pass `sqlite_autoincrement=True` in `table_kwargs` again.
- **API.** Build the app only with `create_app(settings)` from `miles.api`; no module creates an app at import time. Starting it runs `migrate_to_head`, then opens the app's one engine. Any error there stops startup. Two copies starting at once isn't handled, because MILES is one process. A feature exposes an `APIRouter` and registers it in `src/miles/api/router.py`, nowhere else, without repeating `/api` in its paths. Routes that use the database take `SessionDep`, commit explicitly, and are plain `def` so they don't block the event loop. Routes stay thin: logic that isn't storage and isn't HTTP lives in a service package between `miles.db` and `miles.api`, and the route calls it. A service package imports, from MILES, only `miles.config`, `miles.privatefiles`, `miles.db` and itself, and never `fastapi`, `starlette`, `miles.api`, `miles.server`, `miles.cli`, `miles.desktop` or `webview`, so it runs with no window and no request. It takes a `Settings` and an `Engine` and never calls `load_settings()`. Table models stay in `miles.db`. Each service package has its own guard test, copied from `tests/test_ai_imports.py`, and is added to the allowed list in `tests/test_api_imports.py`. `miles.ai` is the first one. `miles.api` imports only `miles.config`, `miles.db` and the service packages on that list from the rest of MILES (a test enforces this). The engine lives on `app.state`, not in a module global, so two apps in one process (as in tests) never share a database. `settings` is on `app.state` from the moment the app is built; a route that needs a setting takes `SettingsDep` from `miles.api.deps`, and no route returns the `Settings` object or calls `get_secret_value()` on it. FastAPI's `/docs` and `/redoc` pages are off, so those addresses belong to the UI; `/openapi.json` stays.
- **API errors.** Errors MILES answers itself use one body, defined in `src/miles/api/errors.py`: `{"detail": "<one sentence>", "code": "<snake_case>", "errors": [...]}`, where `errors` is there only with 422. Build it with `error_response`. A request that fails validation gets 422 with `code` `validation_failed` and one entry per problem, each holding exactly `loc`, `msg` and `type`. `loc` is a path into the request's JSON: no leading `body` (query, path and header errors keep their first segment) and no tagged-union tag. The tag is found by walking the body, so a union member must not have a field named like its own tag. No answer repeats a value the client sent: `input` and `ctx` are dropped, and `msg` is pydantic's own only for the types in `SAFE_TYPES`; other pydantic types get `"This value isn't valid."` A validator that needs its own wording raises `PydanticCustomError(type, text)` with a fixed text that has no placeholder for the value; a plain `ValueError` reaches the client as the fallback. Add a type to `SAFE_TYPES` only with a test that sends a marker value. `HTTPException` answers (404, 405, health's 503) keep FastAPI's `{"detail": ...}`. The app's engine hides bound values in database errors (`hide_parameters=True`), but the exception still holds them in `params`, so never print or log `error.params`.
- **Calling Claude.** Only `miles.ai.client` imports `anthropic` (a test enforces it). Everything else uses the `ClaudeClient` protocol and catches only `AIUnavailable`; never catch, log or show an SDK exception outside the wrapper, because it carries the key. Tests use `FakeClaudeClient` from `tests/fake_claude.py`, or the real client with an `httpx2` mock transport, never an `httpx` one. Take the budget state, the size limits and the go, downgrade or refuse decision from `miles.ai.budget`; never work them out elsewhere. Details: "Claude client" in [`docs/architecture.md`](docs/architecture.md#claude-client).
- **Health check.** `GET /api/health` returns exactly four strings: `status`, `name`, `version` and `db_revision`, matching `Health` in `frontend/src/api/health.ts`. The revision is read from the database on every request. A database with no revision gives a 503, not a 200 with `null`, which would break that type.
- **Serving the UI.** The backend serves `frontend/dist` for every `GET` outside `/api` (`miles.api.ui`). An unknown path gets `index.html`, so the frontend's router handles it, but a missing file under `/assets/` is a 404. With no build, every such path gets a 503 "UI not built" page. Whether there is a build is checked on each request, so `npm run build` needs a reload and no restart. The desktop window has no reload key, so restart MILES there. Never add a route outside `/api`. In tests, pass a folder with `create_app(settings, ui_dir=...)`; an autouse fixture points the default at a missing temporary folder, so no test depends on a real build. Content types come from a table in `miles.api.ui`, because the Windows registry can give `.js` a type that browsers refuse, so add an entry for a new kind of asset. The page repeats the colour values of `frontend/src/styles.css`, and a test fails if they differ.
- **UI route details.** Files under `/assets/` have a content hash in their names, so browsers keep them for a year; everything else is rechecked on each load, and the "UI not built" page is never stored. There is no compression, in-memory copy or `304` answer, because nothing needs them. A path with `..`, a backslash, a colon or an empty segment is refused before any disk access, because on Windows looking up a network path already contacts that computer. While `npm run build` runs, a request can briefly get the 503 page or a 404; reloading fixes it. One harmless oddity: an address with an encoded line break gets a JSON 404.
- **API tests.** Use the `client` fixture for a started app, or `app` for one that isn't started. If you create a `TestClient` yourself, use it in a `with` block; otherwise the app never starts and has no database.
- **Starting MILES.** `uv run miles` opens the desktop window (next bullet). `uv run miles serve` (`miles.cli`) runs the server in the foreground on `127.0.0.1:<MILES_PORT>` until Ctrl+C. It checks the settings, then the port, then the database, so a second copy never opens the database. **Both commands create or upgrade the configured database with no backup. In the main checkout that is the real `private/miles.db`, so set `MILES_DB_PATH` to another file first when you only want to try something.** A failed start prints `MILES could not start: ...` and exits with 1, a wrong command exits with 2, and Ctrl+C exits with 0. Report a new kind of failure by raising `StartupError`, and never show a rejected setting or an unexpected error's text, because either could be personal. `miles.server` holds the parts that other ways of running MILES share (`bind_socket`, `build_server`), and it never prints or exits. Always bind with `bind_socket` and pass the socket to uvicorn. If uvicorn binds, it opens the database first, and on Windows the option it sets lets two programs share a port. With a socket passed in, uvicorn doesn't log the address, so the command prints it. **Stopping has a 2-second limit, with and without the window** (`SHUTDOWN_TIMEOUT` in `miles.server`): the server stops waiting for connections and requests that are still open by then. The limit exists because asyncio on Windows can miss that a connection has closed if it's reset at that very moment, and uvicorn would then wait for it forever. When that happens, the log shows a traceback that ends in `ConnectionResetError`, and `Cancel 0 running task(s), timeout graceful shutdown exceeded`. Both are harmless, and the exit code is still 0. A number above 0 means that a real request was cut off.
- **Desktop window.** Bare `uv run miles` does the same checks as `miles serve`, runs the same server on a background thread, waits until `/api/health` answers, then opens a pywebview window titled `MILES`. Closing the window, or Ctrl+C in the terminal, stops the server and exits with 0. Nothing runs in the background once the window is closed, so anything that should happen on its own needs MILES open. `miles.desktop` takes the server and socket as arguments, never prints or exits, and never imports `miles.cli`, which owns all wording. The window must run on the main thread. **Never keep anything in `<MILES_PRIVATE_DIR>/webview`, not even while MILES runs: it holds the window's temporary data, and the whole folder is deleted when the window closes.** It's there so that nothing personal ends up in a shared temporary folder. MILES refuses to start unless that folder is missing, is empty, or is a real folder that holds only a real `EBWebView` folder. A crash leaves it behind, and the next normal close removes it. The window has no reload key, right-click menu, downloads or developer tools, and the page can't call Python. Use `miles serve` and a browser when you need those.
- **Desktop window details.** The window doesn't remember its size or position, and nothing the page stores in the browser (cookies, local storage) survives a restart. The first feature that must keep browser data has to turn off pywebview's private mode (`private_mode` in `miles.desktop.open_window`). pywebview handles Ctrl+C itself. Ctrl+Break isn't handled and ends MILES at once. Don't reuse `_ctrl_break_as_ctrl_c` from `miles serve` for it, because it would raise inside pywebview's wait loop. If the window can't be opened, MILES shows only the error's type; set `PYWEBVIEW_LOG=debug` to see pywebview's own details.
- **Import pywebview lazily.** It has no GUI backend on the Linux CI runner or a headless box, so no module may import `webview` at top level. Only `miles.desktop.open_window` imports it, inside the function. `tests/test_no_toplevel_webview.py` enforces this in two ways. One test imports every `miles` module, except the migration scripts and `__main__` modules, and fails on any attempt to load `webview`. The other reads the source of `src/` and `tests/`, but sees only direct module-level statements. In tests, `import webview` always fails, so no test can open a window; put a fake module in `sys.modules` to test `open_window`.
- **npm scripts are the interface.** Use `npm run …` locally; CI's `backend` job (`.github/workflows/ci.yml`, Linux only) calls the same `uv` commands directly so it needs no Node. Keep the two in step when editing either.
- **Ruff** uses rule set `E, F, I, B, UP` with the default line length (88). `ruff format` also checks Python code blocks in Markdown files, so `npm run lint` can fail on a doc.
- **CI actions.** `astral-sh/setup-uv` is pinned to an exact tag (`v10.4.2`) because the action publishes no floating major tag, so it must be bumped by hand. `actions/checkout` is pinned to major `v7`.
- **Line endings.** `.gitattributes` stores text files as LF (`* text=auto eol=lf`). `.python-version` has no trailing newline on purpose; uv accepts it.
- **Ignore rules.** `.gitignore` ignores `*.db`, `*.sqlite*`, `*-journal`, `*-wal`, `*-shm` and `coverage/` anywhere in the tree, so a file legitimately named e.g. `release-journal` would be ignored silently.
- **Extract package.** `uv run python -m miles.extract` runs the one-off import. `miles.extract` modules take explicit paths; only its `__main__` may call `load_settings()`, resolves `private_dir` and refuses one that git doesn't ignore (`tests/test_extract_guard.py` enforces the first part). Read exports as bytes through `miles.extract.text`, and never use `str.splitlines()`, which splits on U+2028. Synthetic exports are built as bytes into `tmp_path` with the helpers in `tests/synthetic_exports/`; no fixture file is committed. The public API, importer usage notes and staging file format are in [`docs/extract-package.md`](docs/extract-package.md). Any code that reads or writes under `private_dir` calls `miles.privatefiles.check_private_dir` first and writes files with `write_bytes_atomic`; the module takes explicit paths.

### Frontend conventions

- **Layout.** The UI is a Vite + React + TypeScript (strict) app in `frontend/`, with its own `package.json` and committed `package-lock.json`. Node major 26 is pinned in the root `.node-version`. The root `package.json` stays dependency-free.
- **Don't re-lock casually.** Every frontend dependency the core platform needs is already declared. Don't change `frontend/package.json` or the lockfile unless you mean to change dependencies. When you do, lock from a clean state (delete `frontend/node_modules` and the lockfile, then `npm install` once) and check the lockfile still lists Linux x64 native packages such as `@rolldown/binding-linux-x64-gnu`; otherwise CI's `npm ci` fails.
- **Scripts.** `frontend/package.json` has `dev` (Vite dev server), `build` (production build into `frontend/dist`), `typecheck` (`tsc --noEmit`) and `test` (a single vitest run). The root scripts call them with `npm --prefix frontend …`: `setup` runs `npm ci`, `lint` adds `typecheck`, `test` adds `test`, `build` and `dev:ui` map directly, and `check` runs lint, test and build. CI's `frontend` job calls the `frontend/` scripts directly (`npm ci`, `typecheck`, `test`, `build`) so it needs no Python; the `backend` and `frontend` jobs run independently.
- **Dev proxy.** `npm run dev:ui` proxies `/api` to `http://127.0.0.1:<MILES_PORT>` (default `8765`), reading `MILES_PORT` from the environment, then the repo-root `.env`. The client bundle never sees the root `.env`. The target is `127.0.0.1`, not `localhost`, because the backend binds IPv4 only and Node may resolve `localhost` to `::1`. Vitest evaluates the same config, so it also reads `MILES_*` keys from the root `.env`, but only the proxy uses them.
- **API errors.** Call the backend only through `apiFetch`, which throws `ApiError` on a non-2xx status. `status` is always set. `code`, `detail` and `errors` are set only when the answer has the MILES error body (see **API errors** in the backend conventions above). Decide on `code`, show `detail`, and match `errors[].loc` to a field. Show an entry that matches no field (for example `loc: []`, sent for invalid JSON) in a general place on the form, so it's never lost. When `code` is undefined, show your own wording. `message` never holds server text. The call rejects only after the error body is read, and cancelling during that read gives an `ApiError`, not an `AbortError`, so check `signal.aborted` before showing an error, as `Home.tsx` does.
- **Sub-pages.** A section's optional `routes` in `frontend/src/sections/registry.ts` lists pages below its path, as `{ path, component }` with a relative path such as `":systemId"`. The section's link stays current on them, and on an unknown path below the section. A section at `/` can't have `routes`.
- **`build` doesn't typecheck.** `npm run build` on its own can succeed with type errors. `npm run check` and CI run the typecheck separately.
- **Tests.** Vitest runs in jsdom with globals off, so import `describe`, `it` and `expect` from `vitest`. `src/test-setup.ts` loads the jest-dom matchers and unmounts after each test. jsdom never loads `index.html`, so the title test reads that file as text; a title set at runtime needs its own test.
- **CI actions.** `actions/setup-node` is pinned to major `v7`. `.node-version` holds only the major, so CI uses the newest 26.x.
- **No directory named `state`.** `.gitignore` ignores `state/` anywhere in the tree, so never name a directory under `frontend/` `state`.
