# PR #123: The architecture page and README "Local setup" for the core platform

Issue #31, task T12 of epic #19 (ML-01 Core platform), the last task of the epic. Plan: `plan/issue-31-core-platform-docs.md`. Review: two rounds. Round 1 approved; Verify then failed testing row 3 because the row's search scope was wrong (the docs were fine), which counts as a declined round. After revision `14db155` (the `*.sqlite` fix) and `c8bd84f` (row 3's scope, approved by the owner), round 2 approved. Documentation only: no code, test, config or CI file changes. Team setting: solo.

## 1. Criticality
Criticality: med

- Technical risk: med. Nothing in MILES can break, because no code changes, and reverting the PR puts everything back. It is above low for two reasons: every acceptance criterion is about documents and commands, and no automated test covers any of them (rubric: "an acceptance criterion that no automated test covers"); and a second review round was needed after Verify failed row 3 (rubric: "more than one review round was needed"). The second round was caused by the test row's own scope, not by a defect in the docs. If a documented command or rule were wrong, a later epic could put code in the wrong place or the owner could run a command that doesn't work. The worst realistic case is the owner running `uv run miles` in the main checkout and so migrating the real database, which is the intended everyday use; the docs warn about it in bold in both places (§2.1, §2.2).
- Design decisions: low. Nothing about how MILES works changes. The page describes the core platform that tasks T1 to T11 already built and that their reviews already explained (§3).
- Considered higher: high on the design axis, because the page is the first single map of the platform. It didn't apply: it adds no concept, it only writes down the existing ones, and the rubric excludes work on a concept that an earlier high review already explained. Low on the technical axis was considered too, because the rubric lists "docs" as low; it didn't fit, because the med criteria about untested acceptance criteria and a second review round clearly apply.
- Criteria resting only on testing-table rows: 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 14, 15

## 2. What was built

### 2.1 A one-page map of the core platform: `docs/architecture.md`

Each core-platform task added bullets to the README's "Backend conventions" and "Frontend conventions". The details existed, but as two long lists with no map, so a later epic (ML-02 onwards) had no single place that said where a table, a route, a setting or a UI section goes, which way imports may run, or that a migration hits the real database at the next start with no backup.

The new page (150 lines, readable in about five minutes) fills that gap. In order:

- **Components.** A text diagram of the one Python process: the `miles` command checks settings, binds the port, migrates the database and builds the server; then either opens the desktop window (bare `miles`) or serves in the foreground (`miles serve`). The FastAPI app answers `/api/*` from SQLite and every other `GET` with the built UI. The window and a browser tab are two clients of the same server.
- **Dependency rule.** Imports run one way: `miles.config` ← `miles.db` ← `miles.api` ← `miles.server` ← `miles.cli`. A table says what each layer may import and which test enforces it. The reason is given: the same HTTP API must later run with no window, for the phone app (ML-14) and the always-on box (ML-15). `miles.extract` (ML-03) is named as outside the chain, with a link to its own doc.
- **Where code goes.** A table from "kind of code" to the folder or file, covering settings, table models, migrations, routes, UI sections, the API client, styles, tests, CI and the task runner.
- **Conventions for later epics.** One short subsection each for tables and the base model, the model registry, migrations, API routes, settings, UI sections, the API client and test isolation. Each states the rule, writes out the facts that existed nowhere else (from the "T12 (#31)" notes in `docs/TODO.md`), and links to the README bullet for the rest. The migrations subsection has a marked warning block: migrations run on the configured database at every start, with no backup; a failed run changes nothing, but a wrong one that succeeds can't be undone.
- **Commands.** One table of every `npm run` script and both `miles` commands.
- **Hazards.** No directory may be named `state` (it's gitignored at any depth, so its files silently never get committed), the other gitignored patterns, the startup migrations, the window's data folder being deleted on close, and never running `miles` or Alembic in the main checkout to try something without temporary settings.

Why it states rules briefly and links rather than copying the README: two copies drift, and three parallel sessions (#86, #87, #88) are adding README convention bullets right now.

### 2.2 README "Local setup" now says how to start MILES

The old intro predated the app: it listed four npm scripts and never said how to start MILES, that the UI must be built first, or how `.env` works. Only the text between `## Local setup` and `### Backend conventions` was rewritten. It now has, in order: the unchanged `jq` and prerequisites paragraphs; a three-command **First time** block (`npm run setup`, `npm run build`, `uv run miles`) with a note that skipping the build shows a "UI not built" page; **Running MILES** (window versus server-only, the browser address, and a bold warning that both commands create or upgrade the configured database with no backup); a **Checks** block (`check`, `lint`, `test`, `format`, `dev:ui`); **Settings** (`.env` is optional, `cp .env.example .env`, the three keys and their defaults, environment beats `.env` beats defaults); the unchanged `uv.lock` paragraph; and a link to the new page. Bold run-in labels were used instead of new `###` headings, so the section's existing anchors don't move.

### 2.3 Answered TODO notes removed

The seven `docs/TODO.md` bullets that began "T12 (#31)" asked this task to document specific things. Their content is now in the two docs, so they were deleted. Nothing else in that file changed (7 lines removed, 0 added).

### 2.4 Compared with the plan

Everything planned is there, and nothing else. The one revision after round 1 fixed the reviewer's non-blocking note: the Hazards list now names `*.sqlite` and `*.sqlite3`, matching `.gitignore` (§4). The PR's own command check (run by the executor with temporary settings) found no documented command that fails. The only point it couldn't observe unattended was the window's title and clean close for `uv run miles`; row 12 below checks that automatically with the section 15 helpers, so it is no longer a `human` row.

Five places where the code differs from the epic scope are listed in the PR description and described as the code has them: routers are registered in `src/miles/api/router.py` rather than in the app factory; there is a `miles.server` layer the scope's diagram lacks; `Settings` has three fields, not two; `package.json` has `format` and `alembic` scripts the scope doesn't list; and the package also holds `miles.extract`.

## 3. Design decisions

None. Nothing about how MILES works for the owner changes; the PR only documents the platform as built. The choices it does make are about documentation (link rather than copy, leave the convention lists in the README), and are covered in §2.1 and §5.

## 4. Technical notes

- **Planner assumptions, all docs scope.** Only the README intro is rewritten; the convention subsections are byte-for-byte unchanged. The page states conventions briefly and links. The seven "T12 (#31)" bullets are deleted. The docs cover the three settings and `miles.server`, which the scope doesn't name. `miles.extract` gets one line and a link. `npm run format` and `npm run alembic` are documented. The first-time block stays PowerShell and uses `cp .env.example .env` (works in PowerShell and Git Bash). No new section in `docs/TESTING_AND_EVALUATION.md`, and `CLAUDE.md` isn't edited. The command check ran on the Windows dev machine only, since CI is Linux.
- **Gitignore patterns, fixed in revision `14db155`.** Round 1's reviewer noted that the Hazards list said `*.sqlite*`, which would suggest files such as `x.sqlite-backup` are ignored when they aren't; relying on that could put such a file in the public repo. The list now names the real `.gitignore` patterns, `*.sqlite` and `*.sqlite3`.
- **Testing row 3's scope, changed in `c8bd84f`.** The row's `git grep` for `requirements.txt` searched all of `docs`, including this summary, which quotes the command and so made the row fail on itself. With the owner's approval it now excludes `docs/summaries/`; the expected output is unchanged, and the two documents under test are still searched.
- **Markdown and ruff.** `ruff format --check` also reads Python code blocks in Markdown. The new docs have none: the diagram is a `text` block and the commands are `powershell`, so `npm run check` is unaffected.
- **Byte-for-byte check base.** Compare the README against `origin/main` (`b3309f4`), not local `main`, which has an unpushed pipeline commit that changes the README's pipeline sections. Row 1 uses the commit hash directly.
- **Parallel sessions.** If #86, #87 or #88 merge first and add README convention bullets, this PR doesn't conflict: it doesn't touch those subsections. The byte-for-byte check would then need the new `main` as its base.
- **Stale facts later.** The docs name the one route (`GET /api/health`), "no table registered yet" and the three settings. Each later epic that adds a table, route or setting should update the page, or it will drift. This is the usual cost of an architecture page, not a risk of this PR.

## 5. Before deciding to merge

- Check that row 3 passes when Verify re-runs it against `c8bd84f`. It is the only row not yet verified on the current revision's scope.
- Skim `docs/architecture.md` once: it is the page every later epic's planner will read first, so its tone and level of detail will be copied.
- The plan's three open questions are still open and can wait for the epic close-out:
  1. Move the README's "Backend conventions" and "Frontend conventions" into `docs/architecture.md` once #86 to #88 have merged?
  2. Should `CLAUDE.md` point agents at `docs/architecture.md` before backend or frontend work?
  3. Delete `docs/TODO.md`'s "Later ML-01 tasks must count three settings" bullet, which is stale once this merges?

## 6. Proposed doc changes

Drafted here, not applied.

- **`docs/TESTING_AND_EVALUATION.md`:** no new section (plan assumption). The rows below are one-off checks that this PR's text matches the code; the commands themselves are already covered by sections 1 to 15 (`miles serve` in section 14, the window in section 15). No existing rows change, and "Local verification setup" doesn't change, because how the app starts doesn't change.
- **`docs/TODO.md` (optional, at the epic close-out):** delete the "Later ML-01 tasks must count three settings" bullet (open question 3).
- **`CLAUDE.md` (optional, owner's decision):** one line pointing to `docs/architecture.md` (open question 2).

## 7. Manual testing for this branch

This branch adds no behaviour. The rows check that the docs say what the plan requires and that every documented command works as written.

**Safety: never run `miles`, `miles serve` or `npm run alembic -- upgrade|downgrade` without `MILES_DB_PATH` and `MILES_PRIVATE_DIR` set to a temporary folder.** Rows 9 to 12 do this by loading an `env.sh` from a temporary folder, which exports both; each of those rows also exports them again in its own command, so it can't reach a real database even if `env.sh` is stale.

Run everything in Git Bash on Windows from the worktree root. Before rows 9 to 12:

- For rows 9 to 11, run the setup block of section 14 ("Manual `miles serve` Testing") in `docs/TESTING_AND_EVALUATION.md` once. It must end with `ready`. It creates `$TEMP/miles-issue26` with `env.sh` (temporary database, private folder and port 8791), the `start` and `stop` helpers and `ctrl_c.py`.
- For row 12, run the setup block of section 15 ("Manual Desktop Window Testing") once, after `npm run build`. It must end with `ready`. It creates `$TEMP/miles-issue27` (port 8792) with the `start_miles` and `close_miles` helpers. Row 12 opens a real window on the desktop and closes it within seconds.
- Afterwards, run the clean-up lines given in each of those sections ("When finished").

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | The README is unchanged outside the "Local setup" intro | `diff <(git show b3309f4:README.md \| sed '/^## Local setup$/,$d') <(sed '/^## Local setup$/,$d' README.md); diff <(git show b3309f4:README.md \| sed -n '/^### Backend conventions$/,$p') <(sed -n '/^### Backend conventions$/,$p' README.md); echo same` | Prints only `same` | cli | ✅ auto: printed only `same` |
| 2 | Only the planned files change, and `docs/TODO.md` only loses the seven "T12 (#31)" bullets | `git diff --name-only b3309f4...HEAD; git diff --numstat b3309f4...HEAD -- docs/TODO.md; grep -c "T12 (#31)" docs/TODO.md` | The four names `README.md`, `docs/TODO.md`, `docs/architecture.md`, `plan/issue-31-core-platform-docs.md` (plus this summary file, `docs/summaries/PR123_core-platform-docs.md`). Then `0	7	docs/TODO.md`, then `0` | cli | ✅ auto: the four planned files plus this summary, `0 7 docs/TODO.md`, `0` |
| 3 | No `requirements.txt` and no machine-specific paths in the docs | `git grep -n "requirements.txt" -- README.md docs ':!docs/summaries'; grep -nEi 'users[\\/]\|/home/\|c:[\\/]' docs/architecture.md README.md; echo done` | Prints only `done` | cli | |
| 4 | Every relative link in the two docs leads somewhere real | `grep -c '^## Local setup$' README.md; grep -c '^### Backend conventions$' README.md; grep -c '^### Frontend conventions$' README.md; grep -c '^### Migrations$' docs/architecture.md; ls docs/design.md docs/extract-package.md docs/architecture.md` | `1`, `1`, `1`, `1`, then the three file names with no error | cli | ✅ auto: `1`, `1`, `1`, `1`, then the three file names, no error |
| 5 | The architecture page has every required part | `grep '^##' docs/architecture.md \| tr '\n' ';'; echo; grep -c 'named `state`' docs/architecture.md; grep -c 'with no backup' docs/architecture.md; grep -c 'source checkout' docs/architecture.md; wc -l < docs/architecture.md` | `## Components;## Dependency rule;## Where code goes;## Conventions for later epics;### Tables and the base model;### Model registry;### Migrations;### API routes;### Settings;### UI sections;### API client;### Test isolation;## Commands;## Hazards;`, then three numbers that are each at least `1`, then a line count under `200` | cli | ✅ auto: exact heading list; counts `1`, `2`, `1`; 150 lines |
| 6 | The README intro covers starting MILES, the settings and the link | `sed -n '/^## Local setup$/,/^### Backend conventions$/p' README.md \| grep -cE 'npm run setup\|npm run build\|uv run miles serve\|MILES_DB_PATH\|MILES_PRIVATE_DIR\|MILES_PORT\|cp .env.example .env\|docs/architecture.md\|no backup'` | A number of at least `9` | cli | ✅ auto: `9` |
| 7 | `.env.example` has exactly the three documented keys and defaults, and `cp .env.example .env` gives a gitignored file | `[ ! -e .env ] \|\| { echo "STOP: .env exists"; exit; }; grep -v '^#' .env.example; cp .env.example .env && git check-ignore .env; rm .env; ls .env` | `MILES_DB_PATH=private/miles.db`, `MILES_PRIVATE_DIR=private`, `MILES_PORT=8765`, then `.env`, then `ls` says `No such file or directory` | cli | ✅ auto: the three keys and defaults, `.env`, then `No such file or directory` |
| 8 | The first two first-time commands work | `npm run setup; echo "exit $?"; npm run build; echo "exit $?"; ls frontend/dist/index.html` | `exit 0` twice (the build ends with `built in` and a time), then `frontend/dist/index.html` | cli | ✅ auto: `exit 0` twice (build `built in 253ms`), `frontend/dist/index.html` |
| 9 | `uv run miles serve`'s server answers the health check and serves the built UI, on a temporary database | `. "$TEMP/miles-issue26/env.sh"; export MILES_DB_PATH="$W/data/miles.db" MILES_PRIVATE_DIR="$W/private" MILES_PORT=8791; start; curl -s http://127.0.0.1:8791/api/health; echo; curl -s -o /dev/null -w "%{http_code} %{content_type}\n" http://127.0.0.1:8791/; head -n 2 "$W/server.log"; stop` | `started`, then `{"status":"ok","name":"MILES","version":"0.1.0","db_revision":"0ce10d6767db"}`, then `200 text/html; charset=utf-8`. The log starts with `MILES database: <temp>\data\miles.db` (inside `miles-issue26`) and `MILES is starting at http://127.0.0.1:8791 (press Ctrl+C to stop)`. Then `port free` | cli | ✅ auto: `started`, health JSON with `db_revision` `0ce10d6767db`, `200 text/html; charset=utf-8`, log lines with the temp `miles-issue26\data\miles.db` and the 8791 start line, `port free` |
| 10 | `uv run miles serve` stops cleanly on Ctrl+C, as the README says | `. "$TEMP/miles-issue26/env.sh"; export MILES_DB_PATH="$W/data/miles.db" MILES_PRIVATE_DIR="$W/private" MILES_PORT=8791; uv run python "$W/ctrl_c.py" uv run miles serve; port` | A log that contains `Application startup complete.`, then `Application shutdown complete.`, and ends with `exited with 0`. No `Traceback`. Then `port free` | cli | ✅ auto: `Application startup complete.`, `Application shutdown complete.`, `exited with 0`, no Traceback, `port free` |
| 11 | `npm run alembic -- current` works and shows the head revision of the temporary database | After row 9: `. "$TEMP/miles-issue26/env.sh"; export MILES_DB_PATH="$W/data/miles.db" MILES_PRIVATE_DIR="$W/private" MILES_PORT=8791; npm run alembic -- current 2>&1 \| tail -n 1` | `0ce10d6767db (head)` | cli | ✅ auto: `0ce10d6767db (head)` |
| 12 | `uv run miles` opens a window titled MILES, and closing it stops MILES with exit 0 | `. "$TEMP/miles-issue27/env.sh"; export MILES_DB_PATH="$W/data/miles.db" MILES_PRIVATE_DIR="$W/private" MILES_PORT=8792; start_miles uv run miles; close_miles` | `window MILES, process python, size 1280x800`, then a clean close: `close sent`, `exit 0`, `port free`, `no processes left` | cli | ✅ auto: `window MILES, process python, size 1280x800`, `close sent`, `exit 0`, `port free`, `no processes left`; 0 Traceback in log |
| 13 | The check commands work and `format` changes nothing | `npm run check; echo "exit $?"; npm run lint; echo "exit $?"; npm run test; echo "exit $?"; npm run format; echo "exit $?"; git status --short -- . ':!docs/summaries'; echo done` | Four times `exit 0` (pytest and vitest report passed tests and no failures; skips and deprecation warnings are fine), then `done` with nothing listed before it | cli | ✅ auto: four times `exit 0` (pytest 647 passed 2 skipped, vitest 19 passed), `done` with nothing listed |
| 14 | `npm run dev:ui` is the frontend's Vite dev server, which Verify's own start command already runs | `grep '"dev:ui"' package.json; grep '"dev"' frontend/package.json` | `"dev:ui": "npm --prefix frontend run dev"`, then a line whose command is `vite` | cli | ✅ auto: `"dev:ui": "npm --prefix frontend run dev"`, then `"dev": "vite",` |
| 15 | Every file, module, function and fixture the architecture page names exists | `for p in src/miles/config.py src/miles/db/models.py src/miles/db/engine.py src/miles/db/session.py src/miles/migrations/versions src/miles/db/migrate.py src/miles/api/router.py src/miles/api/deps.py src/miles/api/ui.py src/miles/cli.py src/miles/server.py src/miles/desktop.py tests/conftest.py tests/test_db_imports.py tests/test_api_imports.py tests/test_no_toplevel_webview.py frontend/src/sections/registry.ts frontend/src/shell frontend/src/api/client.ts frontend/src/api/health.ts frontend/src/styles.css .github/workflows/ci.yml docs/design.md docs/extract-package.md .env.example; do [ -e "$p" ] \|\| echo "MISSING $p"; done; for n in "def bind_socket" "def build_server" "def open_window" "def run" "def create_app" "class MilesModel" "class UTCDateTime" "NAMING_CONVENTION =" "SessionDep =" "def load_settings" "export async function apiFetch" "class ApiError" "def migrations_copy"; do git grep -qF "$n" -- src frontend/src tests \|\| echo "MISSING $n"; done; echo done` | Prints only `done` | cli | ✅ auto: printed only `done` |
| 16 | No real data or repo file was touched | `ls -d private .env; git status --short; echo done` | `ls` says `No such file or directory` for both. `git status` lists nothing, except this summary file if Verify edited it. Then `done` | cli | ✅ auto: `No such file or directory` for both, `git status` empty, `done` |

Acceptance criteria and their rows: architecture page coverage (5), README coverage (6, 7), every command works (8 to 14), no `requirements.txt` (3), every name exists (15), README byte-for-byte (1), only the planned files and TODO deletions (2), privacy (3), links resolve (4), existing suites pass (13, also CI). "Nothing undescribed on `main`" was checked by the reviewer only.

### Verification run
- Commit: c20519e · Date: 2026-12-17 · Result: FAILED
- ✅ 15 · ❌ 1 · 👤 0 (of which 0 were automatable rows that could not run)
- Row 3: expected only `done`; `git grep -- README.md docs` also searches `docs/summaries/`, and this summary's own table and criteria list contain `requirements.txt`, so it printed two hits before `done`. The documents under test (README.md, docs/architecture.md) have no hit; the defect is in the row's search scope, not in the docs.
- Row 3 change (approved by the owner on 2026-12-17): its `git grep` now excludes `docs/summaries/`, because this summary quotes the command and so could never pass. The expected output is unchanged. To be re-run.
- No browser rows, so the UI dev server and Chrome were not used. Rows 9 to 12 ran with `MILES_DB_PATH` and `MILES_PRIVATE_DIR` in `$TEMP/miles-issue26` and `$TEMP/miles-issue27`; both folders were cleaned up afterwards.

## 8. Ready to merge?

Yes, once Verify passes row 3 on the new head. The docs match the plan and the code, the reviewer's one inaccuracy (`*.sqlite*`) is fixed, review approved in round 2, and no documented command failed in the executor's check or in Verify's first run. No further changes suggested.
