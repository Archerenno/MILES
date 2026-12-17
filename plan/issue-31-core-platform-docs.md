# T12: `docs/architecture.md` and README "Local setup" for the finished core platform

Issue: #31 (task T12 of epic #19, ML-01 Core platform). Depends on #25, #27 and #30, all merged.
Branch: `docs/issue-31-core-platform-docs`. Base: `main` (at `b3309f4` when planned).
Epic scope: `plan/epics/issue-2-core-platform/scope.md` (§3.2, §3.9, §3.11, §3.12, §6 hazards 8, 14, 15, 23, 24).

## Problem statement

The core platform is merged, but nothing explains how its parts fit together. Each task added bullets to the README's "Backend conventions" and "Frontend conventions", so the details exist, but as two long lists with no map. A later epic (ML-02 onwards) has no single page that says where a model, a route, a setting or a UI section goes, which direction imports may run, or that a migration is applied to the real database at the next start with no backup.

The README's "Local setup" intro also predates the app. It lists four npm scripts and never says how to start MILES, that the UI must be built first, what the two run modes are, or how `.env` works.

This task writes `docs/architecture.md` and rewrites the intro of "Local setup", so that both describe `main` as it is now (outcome O9 of the scope).

## Requirements

### Functional

1. **New file `docs/architecture.md`** with the content listed under "Proposed implementation". It must cover, at least:
   1. The component diagram and the strict dependency rule (scope §3.2), using the real module names.
   2. Where each kind of code goes.
   3. The conventions later epics must follow: base model, model registry, migrations and never `create_all`, `/api` routers and the session dependency, settings keys and `.env.example`, section registry, API client, test isolation.
   4. The commands.
   5. The hazard that no source directory may be named `state` (hazard 8).
   6. The warning that migrations are applied automatically to the real database on every start, with no backup (hazard 23).
   7. That MILES must run from a source checkout, and that each worktree gets its own default database (hazard 24).
2. **README "Local setup" intro rewritten.** Only the text from the `## Local setup` heading up to, but not including, the `### Backend conventions` heading changes. It must cover:
   1. Prerequisites: uv, Node.js 26, and `jq` for the merge guard. The existing `jq` paragraph is kept word for word.
   2. The first-time flow: `npm run setup`, `npm run build`, `uv run miles`.
   3. The two run modes: `uv run miles` (desktop window) and `uv run miles serve` (server only, open `http://127.0.0.1:8765` in a browser).
   4. The check commands: `npm run check`, plus `npm run lint`, `npm run test`, `npm run format`, and `npm run dev:ui` for UI work.
   5. How `.env` works: optional, start from `.env.example` (`cp .env.example .env`), the three keys `MILES_DB_PATH`, `MILES_PRIVATE_DIR` and `MILES_PORT`, and that environment variables beat `.env`, which beats the defaults.
   6. The warning that both run commands create or upgrade the configured database with no backup, and how to point at another file to try something.
   7. The existing `uv.lock` paragraph (kept).
   8. A link to `docs/architecture.md`.
3. **Fill gaps, don't duplicate.** Where the README's convention bullets, `docs/design.md`, `docs/extract-package.md` or `docs/TESTING_AND_EVALUATION.md` already hold the detail, `docs/architecture.md` states the rule in one or two sentences and links to it. It writes out in full only what is recorded nowhere else (the items the "T12 (#31)" notes in `docs/TODO.md` ask for; see "Design notes").
4. **Remove the answered notes from `docs/TODO.md`.** The seven bullets that start "T12 (#31)" (currently lines 19, 20, 24, 31, 34, 103 and 107) are deleted once their content is in the docs. Nothing else in `docs/TODO.md` changes.
5. **Document `main` only.** Nothing from the unmerged branches for #86, #87 and #88 is described. Nothing that doesn't exist is described: no import command in the `miles` CLI, no API keys, no scheduler, no backup.
6. **Report, don't fix.** If a documented command doesn't work as written, or the code differs from the scope, the docs describe the code and the PR description lists the difference. No file outside `README.md`, `docs/architecture.md` and `docs/TODO.md` changes.

### Non-functional

- **Privacy (hard rule 1).** No personal data, real system or rule definitions, credentials, real file contents from `private/`, or machine-specific paths (user name, home folder) in either doc. Examples use the defaults from `.env.example` or made-up values.
- **Accuracy.** Every command, module, file, function, fixture and script name in the two docs is checked against the code on the branch, not copied from the scope or from this plan.
- **README pipeline sections are byte-for-byte unchanged.** So are the `### Backend conventions` and `### Frontend conventions` subsections (see ASSUMED 1).
- **Fast manual steps (hard rule 7).** The first-time flow is three commands in one copyable block. `.env` is optional, because the defaults work. Nothing known is entered twice. No keyboard-shortcut requirement applies: this task adds no UI.
- **Plain writing.** Short sentences, British spelling, "MILES" as the name, the same style as the existing README bullets. `docs/architecture.md` should be readable in about five minutes: aim for under roughly 200 lines.
- **`npm run check` still passes.** `ruff format --check` also checks Python code blocks in Markdown, so any Python snippet in the docs must already be ruff-formatted. Prefer no Python snippets, or very short ones.

## Proposed implementation

### Files

| File | Change |
|---|---|
| `docs/architecture.md` | New. |
| `README.md` | Rewrite the lines between `## Local setup` and `### Backend conventions` only. |
| `docs/TODO.md` | Delete the seven "T12 (#31)" bullets. |

Not touched: `.claude/`, `plan/MASTER_PLAN.md`, `docs/setup/calendar-credentials.md`, `CLAUDE.md`, any code, test, config or CI file, and the lockfiles.

### `docs/architecture.md` outline

Use these sections, in this order. The facts below were read from `main` at `b3309f4`; confirm each against the code before writing it.

1. **Intro** (two or three sentences). What the page is for, and that the README's ["Backend conventions"](../README.md#backend-conventions) and ["Frontend conventions"](../README.md#frontend-conventions) hold the fine detail.

2. **Components.** The diagram from scope §3.2, redrawn with the real names:
   - One Python process. `miles.cli` (the `miles` command) checks the settings, binds the port with `miles.server.bind_socket`, migrates the database, then runs the uvicorn server built by `miles.server.build_server`.
   - `miles serve` runs that server in the foreground. Bare `miles` runs the same server on a background thread and opens a pywebview window (`miles.desktop.open_window`) on the main thread.
   - The server runs the FastAPI app from `miles.api.create_app(settings)`: `/api/*` JSON routers → session → SQLite, and every other `GET` → the built UI in `frontend/dist`.
   - On start, the app migrates to head and opens its one engine.
   - A pywebview window and a browser tab are two clients of the same HTTP server.

3. **Dependency rule.** `miles.config` ← `miles.db` ← `miles.api` ← `miles.server` ← `miles.cli`. Say what each layer may import:
   - `miles.config` imports nothing from MILES.
   - `miles.db` imports only `miles.config` (enforced by `tests/test_db_imports.py`).
   - `miles.api` imports only `miles.config`, `miles.db` and `miles.__version__` (enforced by `tests/test_api_imports.py`).
   - `miles.server` imports `miles.api` and `miles.config`. It never prints or exits.
   - `miles.desktop` imports nothing from MILES; it's handed the server and socket. It's the only place that imports `webview`, and only inside `open_window` (enforced by `tests/test_no_toplevel_webview.py`).
   - `miles.cli` is the top. It imports `miles.desktop` only inside the window command.
   - Why: the same HTTP API must run with no window for the phone app (ML-14) and the always-on box (ML-15). Core code never imports `miles.desktop`, `miles.cli` or `webview`.
   - `miles.extract` (ML-03) is a separate one-off import package; link to [`docs/extract-package.md`](extract-package.md) and say no more.

4. **Where code goes.** A table of "kind of code → place", covering: settings (`src/miles/config.py` + `.env.example`), table models (a module that subclasses `MilesModel`, imported in `src/miles/db/models.py`), engine and sessions (`src/miles/db/engine.py`, `session.py`), migrations (`src/miles/migrations/versions/`, runner in `src/miles/db/migrate.py`), API routes (a module under `src/miles/api/` exposing an `APIRouter`, registered in `src/miles/api/router.py`), UI serving (`src/miles/api/ui.py`), entry points (`src/miles/cli.py`, `server.py`, `desktop.py`), backend tests (`tests/`, fixtures in `tests/conftest.py`), UI sections (`frontend/src/sections/` + `registry.ts`), shell (`frontend/src/shell/`), API client and response types (`frontend/src/api/`), styles (`frontend/src/styles.css`, rules in [`docs/design.md`](design.md)), frontend tests (next to the file, `*.test.ts(x)`), CI (`.github/workflows/ci.yml`), task runner (root `package.json`).

5. **Conventions for later epics.** One short subsection each. Each gives the rule, the gap-filling facts below, and a link to the README bullet that has the rest.
   - **Tables and the base model.** Subclass `MilesModel` (`id`, `created_at`, `updated_at`). Datetimes are timezone-aware UTC through `UTCDateTime`; a naive value is refused, because guessing a zone would hide bugs in calendar and rule code. Constraint names come from `NAMING_CONVENTION`; a `CheckConstraint` needs an explicit name. Gap facts from the TODO note: `created_at` is set when the object is built, not when it's saved; hand-written SQL doesn't update `updated_at` (the model and SQLAlchemy's `update()` do), so a data migration must set it; no SQLite tuning beyond foreign keys is set (no WAL mode, no busy timeout); test-only tables use a `test_` prefix and `create_all(tables=[...])`.
   - **Model registry.** Import the module that defines a table in `miles.db.models`, or Alembic's autogenerate won't see it. No table is registered yet.
   - **Migrations.** Alembic is the only thing that creates or changes schema; never `create_all` outside tests. New revision: `npm run alembic -- revision --autogenerate -m "..."`, then read it. Put the hazard-23 warning here as a clearly marked block: **migrations run automatically on the configured database at every start (`miles` and `miles serve`), with no backup. In the main checkout that is the real `private/miles.db`. A failed run changes nothing, because all pending revisions share one transaction. A wrong migration that succeeds can't be undone.** Migrations are online only (`--sql` isn't supported). Link to the README's "Migrations" and "Writing a migration" bullets for the rest (foreign keys off, `PRAGMA foreign_key_check`, bound values, `alembic.ini`).
   - **API routes.** Build the app only with `create_app(settings)`. A feature exposes an `APIRouter` and registers it in `src/miles/api/router.py`, nowhere else, without repeating `/api`. Database routes take `SessionDep` from `miles.api.deps`, are plain `def`, and commit explicitly: sessions never commit by themselves, so that it's visible where writes happen. No route outside `/api`; those paths belong to the frontend's router. `GET /api/health` is the one existing route.
   - **Settings.** A new setting is a field on `Settings` plus a line in `.env.example` (a test fails if they drift). Three exist: `db_path`, `private_dir`, `port`. Only entry points call `load_settings()`; everything else takes a `Settings` argument. Order: `MILES_*` environment variables, then the repo root's `.env`, then defaults. Relative paths resolve against the repo root. State hazard 24 here: MILES must run from a source checkout (the root is the nearest `pyproject.toml` above the package), and in a git worktree the default database is that worktree's own `private/miles.db`, not the owner's real one.
   - **UI sections.** One entry in `sections` in `frontend/src/sections/registry.ts` (`id`, `label`, `path`, `component`) adds both the navigation link and the route. Paths match exactly, so a section has no sub-pages yet, and duplicate ids or paths aren't detected. `App` takes an optional `sections` prop so tests can pass their own list. Look and feel: [`docs/design.md`](design.md).
   - **API client.** Every backend call goes through `apiFetch` in `frontend/src/api/client.ts` with a path relative to `/api` (e.g. `"/health"`). A non-2xx status arrives as `ApiError` with a `status`; no answer at all arrives as the browser's own `fetch` error. Each response has one hand-written TypeScript type next to its function (as `Health` in `frontend/src/api/health.ts`), kept in step with the backend by hand.
   - **Test isolation.** The autouse fixture in `tests/conftest.py` clears `MILES_*`, points the database and private folder into `tmp_path`, disables the `.env` lookup, points the UI folder at a missing folder and makes `import webview` fail. Fixtures: `settings`, `engine`, `app`, `client`, `migrations_copy`. Synthetic data only; no fixture file with real data is ever committed. Frontend: vitest in jsdom, globals off.

6. **Commands.** One table: command → what it does. Rows: `npm run setup`, `npm run build`, `uv run miles`, `uv run miles serve`, `npm run check`, `npm run lint`, `npm run test`, `npm run format`, `npm run dev:ui`, `npm run alembic -- <args>`. Under it: `npm run check` runs the same checks as CI (`.github/workflows/ci.yml`, two independent jobs, `backend` and `frontend`); `npm run …` is the interface locally, and CI calls `uv` and the `frontend/` scripts directly. Repeat in one line that the two `miles` commands and `npm run alembic -- upgrade|downgrade` act on the configured database. Link to README "Local setup" for the first-time flow rather than repeating it.

7. **Hazards.** A short list:
   - No directory may be named `state`, anywhere: `.gitignore` ignores `state/` at any depth (it's there for the pipeline's `.claude/state/`), so files in such a folder silently never reach a commit. This applies to `src/`, `tests/` and `frontend/` alike.
   - `.gitignore` also ignores `*.db`, `*.sqlite*`, `*-journal`, `*-wal`, `*-shm` and `coverage/` anywhere.
   - Migrations at startup, no backup (one line, pointing to the block in section 5).
   - `<MILES_PRIVATE_DIR>/webview` is deleted when the window closes (one line, link to the README's "Desktop window" bullet).
   - Never run `miles`, `miles serve` or Alembic's `upgrade`/`downgrade` in the main checkout just to try something, without first setting `MILES_DB_PATH` (and `MILES_PRIVATE_DIR`) to a temporary location.

### README "Local setup" intro

Replace the text between `## Local setup` and `### Backend conventions` with, in this order:

1. The `jq` paragraph, unchanged.
2. The prerequisites paragraph (uv, Node.js 26 from `.node-version`, uv provisions Python 3.15 from `.python-version`). Keep the existing sentence; it's already correct.
3. **First time.** One `powershell` block:
   ```powershell
   npm run setup    # uv sync (creates .venv), then npm ci in frontend/
   npm run build    # builds the UI into frontend/dist, which the backend serves
   uv run miles     # opens the MILES window
   ```
   Then one sentence: without the build, MILES starts but shows a "UI not built" page.
4. **Running MILES.** `uv run miles` opens the desktop window; closing it stops MILES. `uv run miles serve` runs the server only, until Ctrl+C; open `http://127.0.0.1:8765` in a browser. Then the warning in bold: both create or upgrade the configured database with no backup, which in the main checkout is the real `private/miles.db`; set `MILES_DB_PATH` to another file first to try something.
5. **Checks.** One block with `npm run check`, `npm run lint`, `npm run test`, `npm run format` and `npm run dev:ui`, each with a one-line comment. `dev:ui` needs `uv run miles serve` running for `/api` calls to work.
6. **Settings.** `.env` is optional. `cp .env.example .env` and edit. List the three keys with their defaults. Environment variables beat `.env`, which beats the defaults. `.env` is gitignored.
7. The `uv.lock` paragraph, unchanged.
8. One line linking to [`docs/architecture.md`](docs/architecture.md) for how the parts fit and what later work must follow.

Use bold run-in labels or `####`-free plain paragraphs rather than new `###` headings before "Backend conventions", so the section's existing heading structure and anchors stay as they are.

### Order of work

1. Read the code named in the issue's start prompt and confirm every name in the outline above.
2. Run the commands (see "Design notes → Verifying the commands") and note any that fail.
3. Write `docs/architecture.md`.
4. Rewrite the README intro.
5. Delete the seven "T12 (#31)" bullets from `docs/TODO.md`.
6. Run the checks under "Acceptance criteria".
7. Open the PR. Its description lists every place the code differs from the scope (see "Design notes → Known differences from the scope") and any command that didn't work.

### Alternatives considered and rejected

- **Move the README's "Backend conventions" and "Frontend conventions" into `docs/architecture.md`.** It would leave one home for conventions. Rejected: the sessions for #86, #87 and #88 are adding bullets to those lists right now, so moving them would conflict with all three, and the issue names only the "Local setup" rewrite. Recorded as an open question for the epic close-out.
- **Copy the convention bullets into `docs/architecture.md`.** Rejected: two copies drift. The page states each rule briefly and links.
- **Leave the "T12 (#31)" notes in `docs/TODO.md`.** Rejected: they'd be stale the moment this merges, and a stale TODO costs the owner reading time.
- **Add a "Manual … Testing" section to `docs/TESTING_AND_EVALUATION.md`.** Rejected: sections 1 to 15 already cover each command this task documents, and this task adds no behaviour.
- **Link `docs/architecture.md` from `CLAUDE.md`.** Useful, but `CLAUDE.md` isn't in the issue's files. Left as an open question.

## Acceptance criteria

- [ ] `docs/architecture.md` exists and covers every item of functional requirement 1.
- [ ] README "Local setup" covers every item of functional requirement 2, and keeps the `jq` paragraph word for word.
- [ ] O9: every command in README "Local setup" and in `docs/architecture.md` exists and works as written on the branch. Each was run (with the safety settings below for anything that opens the database). Any that failed is reported in the PR, not fixed.
- [ ] `requirements.txt` is mentioned nowhere in `README.md` or `docs/` (`git grep -n "requirements.txt" -- README.md docs` prints nothing).
- [ ] Every module, file, function, fixture and script name in `docs/architecture.md` exists in the code on the branch.
- [ ] The README is byte-for-byte the same as `main` before the `## Local setup` heading and from the `### Backend conventions` heading to the end. Check (Git Bash, from the worktree root); both commands must print nothing:
  ```bash
  diff <(git show main:README.md | sed '/^## Local setup$/,$d') <(sed '/^## Local setup$/,$d' README.md)
  diff <(git show main:README.md | sed -n '/^### Backend conventions$/,$p') <(sed -n '/^### Backend conventions$/,$p' README.md)
  ```
- [ ] `git diff --name-only main...HEAD` lists only `README.md`, `docs/architecture.md`, `docs/TODO.md` and, until finish-cleanup removes it, this plan.
- [ ] `docs/TODO.md` differs from `main` only by the seven deleted "T12 (#31)" bullets.
- [ ] The docs contain no personal data, real system definitions, credentials or machine-specific paths.
- [ ] Nothing in the docs describes a feature that isn't on `main` (no import command in `miles`, API keys, scheduler, backup, or anything from #86, #87, #88).
- [ ] Every relative link in the two docs resolves to a file or heading that exists.
- [ ] Tests written and passing: this task adds no code, so no new test is needed; the existing suites still pass (`npm run check`, which also runs `ruff format --check` over the Markdown).
- [ ] CI green.
- [ ] Permanent documentation updated: this task is that update (`docs/architecture.md`, README "Local setup", `docs/TODO.md`).
- [ ] The PR description lists the differences between the code and the scope.

## Design notes

### Verifying the commands (testing notes)

**Safety rule: never run `miles`, `miles serve`, or `npm run alembic -- upgrade|downgrade` without `MILES_DB_PATH` and `MILES_PRIVATE_DIR` set to a temporary folder first.** Run plain, they create or migrate the checkout's own database, which in the main checkout is the owner's real `private/miles.db`. The same rule is in the "Local verification setup" section of `docs/TESTING_AND_EVALUATION.md`. Work only in the task's worktree, never in the main checkout.

Git Bash, from the worktree root:

```bash
export MILES_DB_PATH="$TEMP/miles-issue-31/miles.db"
export MILES_PRIVATE_DIR="$TEMP/miles-issue-31/private"
export MILES_PORT=8791            # any free port, so a running MILES on 8765 isn't disturbed
```

PowerShell equivalent: `$env:MILES_DB_PATH = "$env:TEMP\miles-issue-31\miles.db"`, and likewise for the other two.

| Command | How to check it |
|---|---|
| `npm run setup` | Exits 0; `.venv` and `frontend/node_modules` exist. |
| `npm run build` | Exits 0; `frontend/dist/index.html` exists. |
| `uv run miles serve` | With the variables set. Prints the address; `GET /api/health` on that port returns 200 with four strings; `GET /` returns the UI. Stop with Ctrl+C; exit code 0. |
| `uv run miles` | With the variables set. Opens a window titled `MILES`; closing it exits with 0. An unattended run can't see the window: use the helpers in section 15 of `docs/TESTING_AND_EVALUATION.md`, or mark the row `human`. The owner's own window check was recorded in T8 and isn't repeated here. |
| `npm run check` | Exits 0. |
| `npm run lint`, `npm run test`, `npm run format` | Exit 0. `format` must leave `git status` clean. |
| `npm run dev:ui` | Vite prints a local address; stop it with Ctrl+C. |
| `npm run alembic -- current` | With the variables set, after a start. Prints the head revision. |
| `cp .env.example .env` | Works in PowerShell and Git Bash. Do it only in the worktree, and delete the `.env` afterwards. It's gitignored either way. |

Delete `$TEMP/miles-issue-31` afterwards.

### Content that exists nowhere else (must be written out in full)

These come from the "T12 (#31)" notes in `docs/TODO.md`. They are the gaps:

- Storage: `created_at` timing, hand-written SQL and `updated_at`, why sessions don't auto-commit, why naive datetimes are refused, no SQLite tuning beyond foreign keys, the `test_` prefix for test-only tables.
- Migrations: applied automatically at every start with no backup; a failed run changes nothing but a successful wrong one can't be undone; online only.
- Section registry: one entry gives link and route; exact-path matching, no sub-pages; duplicates aren't detected; `App`'s `sections` prop.
- API client: `apiFetch`, `ApiError`, the browser's own error on no answer, one hand-written type per response.
- The component diagram, the dependency rule as one statement, and the "where code goes" table.
- First-time flow, the two run modes and `.env` in README "Local setup".

Everything else (startup order and exit codes, shutdown limit, UI serving and caching, desktop window details, ruff and CI pins, dev proxy, lockfile rules) is already in the README bullets. Link to it.

### Known differences from the scope (for the PR description)

Confirm each, then list it:

- Routers are registered in `src/miles/api/router.py`, not in the app factory (scope §3.12 item 2).
- There is a `miles.server` module between `miles.api` and `miles.cli`, which the scope's diagram doesn't show.
- `Settings` has three fields, not two: `private_dir` was added by ML-03.
- The root `package.json` has two scripts the scope's table doesn't list: `format` and `alembic`.
- The package also holds `miles.extract` (ML-03), outside the layer chain.

### Edge cases

- **Markdown and ruff.** `ruff format --check .` reads Python code blocks in Markdown. Label shell blocks `powershell` or `bash`, and the diagram block `text`, so ruff ignores them.
- **Anchors.** Links to README bullets can only target the headings `#backend-conventions` and `#frontend-conventions`, not single bullets. Name the bullet in the link text (e.g. the "Migrations" bullet).
- **Line endings.** `.gitattributes` stores text as LF. Don't let an editor write CRLF, or the byte-for-byte check fails on the untouched parts.
- **The diagram** uses box-drawing characters, as the scope's does. Save the file as UTF-8 without a byte order mark.
- **Parallel sessions.** #86, #87 and #88 may merge before this does and add README convention bullets. That doesn't conflict with this change, which doesn't touch those subsections. If one merges first, the byte-for-byte check compares against the new `main`.
- **`plan/MASTER_PLAN.md`** has an uncommitted human edit in the main working tree (hazard 15). This task never touches, stages or commits it.

### Assumptions

- ASSUMED: "README 'Local setup' rewritten" means only the intro between the `## Local setup` heading and `### Backend conventions`; the "Backend conventions" and "Frontend conventions" subsections stay byte-for-byte unchanged (because earlier tasks wrote them, the brief says to fill gaps only, and the unmerged #86, #87 and #88 are editing those lists, so moving or rewording them would cause conflicts).
- ASSUMED: `docs/architecture.md` states each convention briefly and links to the README bullets for detail, and writes out in full only what is recorded nowhere else (because the brief says to link rather than duplicate, and two copies drift).
- ASSUMED: the seven "T12 (#31)" bullets in `docs/TODO.md` are deleted in this PR, and nothing else in that file changes (because they are notes addressed to this task and are stale once it merges; the issue's "no changes beyond docs" allows a docs file).
- ASSUMED: the docs include the three settings (`MILES_DB_PATH`, `MILES_PRIVATE_DIR`, `MILES_PORT`) and the `miles.server` module, though the scope names neither `private_dir` nor `miles.server` (because the issue says to document the code where it differs from the scope).
- ASSUMED: `miles.extract` gets one line and a link to `docs/extract-package.md`, and `uv run python -m miles.extract` is not listed among the core platform's commands (because it belongs to ML-03 and is already documented there).
- ASSUMED: `npm run format` and `npm run alembic` are documented although the scope's script table doesn't list them (because they exist in `package.json` on `main`).
- ASSUMED: the README's first-time block stays a `powershell` block and uses `cp .env.example .env` (because the existing block is PowerShell, the owner's machine is Windows, and `cp` works in both PowerShell and Git Bash).
- ASSUMED: no new section is added to `docs/TESTING_AND_EVALUATION.md` and its "Local verification setup" is left as it is (because this task changes no behaviour and how the app starts doesn't change).
- ASSUMED: `CLAUDE.md` is not edited to point at `docs/architecture.md` (because it isn't among the issue's files; raised as an open question).
- ASSUMED: the window check for `uv run miles` may be a `human` row if the unattended run can't observe the window (because the issue says the owner's manual window check was recorded in T8 and isn't part of this task).
- ASSUMED: the O9 command check is done on the Windows dev machine only (because CI is Linux-only and can't open the window; the commands in the docs are the owner's local commands).

## Open Questions

None block the work. Each has an assumption above.

1. Should the README's "Backend conventions" and "Frontend conventions" move into `docs/architecture.md` at the epic close-out, once #86 to #88 have merged, leaving the README with only setup? This plan leaves them in place.
2. Should `CLAUDE.md` tell agents to read `docs/architecture.md` before backend or frontend work? This plan doesn't touch `CLAUDE.md`.
3. `docs/TODO.md` line 12 ("Later ML-01 tasks must count three settings") is also stale once this merges, as #31 is the last task it names. This plan leaves it, because it isn't addressed to T12 alone. Delete it at the close-out?
