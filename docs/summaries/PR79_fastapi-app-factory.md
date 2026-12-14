# PR #79: The backend app exists and answers its first request

Issue #24, task T5 of epic #19. Plan: `plan/issue-24-fastapi-app-factory.md`. Review: approved in one round.

## 1. Criticality
Criticality: med

- Technical risk: med. Every later feature's routes and database access will go through this code, and some acceptance criteria are checked only by rows in §6. If it were wrong, MILES could fail to start or Home could show a wrong status. Nothing starts the app for the owner until T7 (#26), and it holds no personal data yet, so reverting the PR would put everything right.
- Design decisions: low. The owner sees no difference until T7 adds a way to start the app (§3).
- Considered higher: high for privacy, because the API's documentation pages load scripts from other companies' servers (§4.2). It didn't apply: there is no personal data for those scripts to read yet, and §5 asks for a decision before there is. High for real data, because starting the app now upgrades the database without a backup, also didn't apply: the only upgrade so far creates no tables for data.
- Criteria resting only on testing-table rows: 4, 5, 11, 13

## 2. What was built

### 2.1 A backend that can be started

The UI has been asking a backend for its status since PR #76, but there was no backend to answer. This PR adds it, as the package `miles.api`. The function `create_app(settings)` builds the app from settings it is given. Building it opens nothing and creates no files, so tests and later commands can build it safely.

There is still no command that starts it. T7 (#26) adds that, and T6 (#25) makes the backend serve the UI.

### 2.2 Starting the app prepares the database first

When the app starts, it creates the database if it is missing and applies any waiting upgrades. Only then does it open the database for its own use and accept requests. Starting again on an up-to-date database changes nothing.

If preparing the database fails for any reason, the app doesn't start. This matters because running on a half-prepared database could show wrong data or damage it. When the app stops, it closes the database.

### 2.3 A health check

`GET /api/health` answers with four values: the status `ok`, the name `MILES`, the version, and the id of the database's latest upgrade. The id is read from the database on each request, so it shows the real state. If the database has no such id, the answer is an error (503) that says the database isn't migrated.

With the backend running, Home shows `Connected` and these real values. Until now this had been tried only with invented answers.

### 2.4 One place for later features to plug in

Later features add their addresses in one file, `src/miles/api/router.py`, where the `/api` prefix is written once. A feature that needs the database asks for `SessionDep` and gets a database session for that one request, closed afterwards. It never saves changes by itself; the feature must do that on purpose.

An unknown address under `/api` gets a "Not Found" answer in JSON.

### 2.5 Compared with the plan

Built as planned. There are two small differences:

- **Shared test helpers.** Four helpers moved from two existing test files into `tests/conftest.py`, so the new tests can use them too. The plan allowed this. The existing tests check the same things as before.
- **Permanent docs aren't updated yet.** They are drafted in §7 and applied at the merge stage, so that acceptance criterion is still open.

## 3. Design decisions

None. This is plumbing that the owner doesn't experience until T7 starts the app.

## 4. Technical notes

### 4.1 Choices the planner made

Each of these is marked ASSUMED in the plan.

- **Upgrade errors aren't reworded.** The app stops with the original error and a long technical trace. T7 owns the command the owner will run, so it turns the error into a short message.
- **A database with no upgrade id gives 503.** Answering "ok" with an empty value would break what the UI expects.
- **Sessions don't save by themselves.** Saving automatically would hide where changes happen. The first feature that writes data can reconsider.
- **Starting two copies at once isn't handled.** MILES is one program for one person. The second copy would wait or fail to start.
- **File layout, the `MILES` title in the API documentation and the shared test fixtures** are small choices with no effect on the owner.

No dependencies or settings were added.

### 4.2 Risks for later work

- **The API's documentation pages run other companies' scripts.** `/docs` and `/redoc` load code from `cdn.jsdelivr.net`, an icon from `fastapi.tiangolo.com` and, for `/redoc`, fonts from Google. That code runs at the same address as the API, which has no login. Once MILES serves personal data, a tampered script could read it whenever one of those pages is open. The plan kept FastAPI's defaults, as the issue asked. See §5.
- **FastAPI can send usage traces to an outside server, but doesn't here.** Sending needs the variable `FASTAPI_OTEL_AUTO_CONFIGURE=true` and extra packages that MILES doesn't install. Turning it off in `app.py` would keep it off whatever the computer's settings are.
- **Starting the app upgrades whatever database `MILES_DB_PATH` points at, with no backup.** An upgrade that fails is undone, but one that succeeds and is wrong can't be. This first affects the owner's real database when T7 lands.
- **One database behaviour has no test here.** No API test proves that a request's unsaved changes are dropped, including after an error. The reviewer tried it and it works. The first feature that writes data should add the test.
- **The test tools print a deprecation warning.** Starlette wants `httpx2` instead of `httpx` for its test client. Tests still pass.

## 5. What the human should check

Nothing blocks the merge.

- **Decide before ML-02 (#3) adds real data:** should `/docs` and `/redoc` be turned off, or served from files inside MILES? Turning them off is simplest. Serving the files locally keeps the pages useful during development. Leaving them as they are would conflict with keeping personal data private.
- **Not checked by anyone:** starting the app on the owner's real database, or with the real command, because neither is possible before T7.

## 6. Manual testing for this branch

### 6.1 Before the rows

Run everything in Git Bash on Windows from the worktree root, after `npm run setup`. No command starts the backend until T7 (#26), so a small throwaway script runs it, on a temporary database in `$TEMP/miles-pr79`.

Nothing else may use port 8765, so stop the stub from section 11 first. Run this block once. It must end with `ready`. To repeat any row, run `stop`, run the block again, then run every row in order.

```bash
W="$(cygpath -m "$TEMP")/miles-pr79"
rm -rf "$W" && mkdir -p "$W"

cat > "$W/env.sh" <<EOF
cd "$(cygpath -m "$PWD")"
W="$W"
unset VIRTUAL_ENV MILES_PORT
export MILES_DB_PATH="\$W/data/miles.db"
export MILES_PRIVATE_DIR="\$W/private"
EOF

cat >> "$W/env.sh" <<'EOF'
serve() { uv run python "$W/serve.py"; }
port() { netstat -ano | grep -E '127\.0\.0\.1:8765 .*LISTENING' || echo "port free"; }
start() {
  [ "$(port)" = "port free" ] || { echo "port 8765 is in use"; return 1; }
  serve > "$W/server.log" 2>&1 &
  for _ in $(seq 60); do
    curl -s -o /dev/null http://127.0.0.1:8765/api/health && { echo started; return; }
    sleep 0.5
  done
  echo "did not start"; cat "$W/server.log"; return 1
}
stop() {
  touch "$W/stop"
  for _ in $(seq 20); do [ "$(port)" = "port free" ] && break; sleep 0.5; done
  port
}
EOF

cat > "$W/serve.py" <<'EOF'
# Runs the real MILES app. Settings come from MILES_* variables only, never from .env.
# Creating a file named "stop" next to this script does the same as pressing Ctrl+C.
import signal
import threading
import time
from pathlib import Path

import uvicorn

from miles.api import create_app
from miles.config import Settings

STOP = Path(__file__).with_name("stop")
STOP.unlink(missing_ok=True)


def wait_for_stop():
    while not STOP.exists():
        time.sleep(0.2)
    signal.raise_signal(signal.SIGINT)


threading.Thread(target=wait_for_stop, daemon=True).start()
uvicorn.run(create_app(Settings()), host="127.0.0.1", port=8765)
EOF

cat > "$W/routes.py" <<'EOF'
# Prints the app's title and every address in its API description.
import json, urllib.request
api = json.load(urllib.request.urlopen("http://127.0.0.1:8765/openapi.json"))
print(api["info"]["title"], list(api["paths"]))
EOF

cat > "$W/unstamp.py" <<'EOF'
# Removes the upgrade id from the temporary database.
import os, sqlite3
db = sqlite3.connect(os.environ["MILES_DB_PATH"])
db.execute("DELETE FROM alembic_version")
db.commit()
EOF

echo ready
```

- **Every `cli` row starts by loading `env.sh`.** It goes to the worktree and points MILES at the temporary folder, so no row can touch a real database.
- **`start`** runs the backend in the background and prints `started` when it answers. Its output goes to `server.log` in the temporary folder.
- **`stop`** ends it the way Ctrl+C does, then prints `port free`.
- **`port`** prints `port free`, or the line of whatever is using port 8765.
- **The `browser` rows** also need the UI dev server from `Local verification setup`, and the backend that the rows before them left running.
- **When finished:** `. "$TEMP/miles-pr79/env.sh"; stop; rm -rf "$W"`. It must print `port free`.

### 6.2 Rows

Run them in order.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | The first start creates the missing folder and database, then serves | `. "$TEMP/miles-pr79/env.sh"; port; ls "$W/data"; start; ls "$W/data"; cat "$W/server.log"` | `port free`, then `ls` says `No such file or directory`, then `started`, then `miles.db`. The log contains `Application startup complete.` and `Uvicorn running on http://127.0.0.1:8765` | cli | ✅ auto: `data` folder absent before, `miles.db` there after `started`; log has both expected lines |
| 2 | The health check answers with exactly four values | `. "$TEMP/miles-pr79/env.sh"; curl -s -i http://127.0.0.1:8765/api/health` | `HTTP/1.1 200 OK`, `content-type: application/json`, and the body `{"status":"ok","name":"MILES","version":"0.1.0","db_revision":"0ce10d6767db"}` | cli | ✅ auto: 200, `application/json`, body matches exactly |
| 3 | An unknown API address gets a JSON "Not Found" | `. "$TEMP/miles-pr79/env.sh"; curl -s -i http://127.0.0.1:8765/api/nope; echo; curl -s -i http://127.0.0.1:8765/api/health/extra` | Twice: `HTTP/1.1 404 Not Found`, `content-type: application/json` and the body `{"detail":"Not Found"}` | cli | ✅ auto: both addresses returned 404, `application/json`, `{"detail":"Not Found"}` |
| 4 | The API documentation is at the default addresses, and health is the only route | `. "$TEMP/miles-pr79/env.sh"; for p in docs redoc openapi.json; do curl -s -o /dev/null -w "$p %{http_code}\n" http://127.0.0.1:8765/$p; done; uv run python "$W/routes.py"` | `docs 200`, `redoc 200`, `openapi.json 200`, then `MILES ['/api/health']` | cli | ✅ auto: all three 200, then `MILES ['/api/health']` |
| 5 | Home shows the real backend's details | Backend running from row 1. Open `/` (reload it if it's already open) | Under `Home`: `Connected` in green, then `Name` `MILES`, `Version` `0.1.0` and `Database revision` `0ce10d6767db`. No orange text | browser | ✅ auto: green `Connected`, `MILES`, `0.1.0`, `0ce10d6767db`, no orange; `/api/health` 200, 0 console errors, gif 79-row5-home-connected.gif |
| 6 | Stopping shuts down cleanly and lets go of the database file | `. "$TEMP/miles-pr79/env.sh"; stop; tail -n 3 "$W/server.log"; mv "$W/data/miles.db" "$W/data/moved.db" && mv "$W/data/moved.db" "$W/data/miles.db" && echo released` | `port free`, then log lines that include `Application shutdown complete.`, then `released` (Windows refuses to move a file that is still open) | cli | ✅ auto: `port free`, `Application shutdown complete.`, `released` |
| 7 | Starting again changes nothing in the database | `. "$TEMP/miles-pr79/env.sh"; cp "$MILES_DB_PATH" "$W/copy.db"; start; curl -s http://127.0.0.1:8765/api/health; echo; cmp "$MILES_DB_PATH" "$W/copy.db" && echo identical` | `started`, then the same body as in row 2, then `identical` | cli | ✅ auto: `started`, same body as row 2, `identical` |
| 8 | Health reports an error when the database has no upgrade id | Backend running from row 7. `. "$TEMP/miles-pr79/env.sh"; uv run python "$W/unstamp.py"; curl -s -i http://127.0.0.1:8765/api/health` | `HTTP/1.1 503 Service Unavailable`, `content-type: application/json` and the body `{"detail":"The database is not migrated."}` | cli | ✅ auto: 503, `application/json`, `{"detail":"The database is not migrated."}` |
| 9 | Home shows the backend's error status | Right after row 8, open `/` (reload it if it's already open) | Under `Home`: `Can't reach the backend` in orange, then `The request to /api/health failed with status 503.` in grey. No `Connected` | browser | ✅ auto: orange `Can't reach the backend`, grey status 503 line, no `Connected`; only the expected 503, no uncaught errors, gif 79-row9-home-503.gif |
| 10 | A database that can't be set up stops the app from starting | `. "$TEMP/miles-pr79/env.sh"; stop; mkdir -p "$W/folder"; MILES_DB_PATH="$W/folder" serve; echo "exit $?"; curl -s http://127.0.0.1:8765/api/health; echo "curl exit $?"; port` | `port free`, then a long error trace that contains `DatabaseSetupError: Could not set up the MILES database at`, the folder's path and `the path is a directory, not a file. Check MILES_DB_PATH.`. Then `Application startup failed. Exiting.`, `exit 3`, `curl exit 7` (nothing is listening) and `port free`. `Uvicorn running` doesn't appear | cli | ✅ auto: `DatabaseSetupError` with the folder path and reason, `exit 3`, `curl exit 7`, `port free`, no `Uvicorn running` |
| 11 | All automated checks pass on Windows | `. "$TEMP/miles-pr79/env.sh"; npm run check; echo "exit $?"` | Ruff prints `All checks passed!`, pytest and vitest each report passed tests and no failures, and the last line is `exit 0`. Deprecation warnings are fine | cli | ✅ auto: Ruff passed, pytest 429 passed, vitest 19 passed, `exit 0` |
| 12 | No real data or repo file was touched | `. "$TEMP/miles-pr79/env.sh"; ls -d private .env; git status --short; echo done` | `ls` says `No such file or directory` for both `private` and `.env`. `git status` lists nothing, except this summary file if Verify has edited it. Then `done` | cli | ✅ auto: `private` and `.env` absent, `git status` empty, `done` |
| 13 | This branch adds no dependency and no setting | `. "$TEMP/miles-pr79/env.sh"; git diff --stat origin/main...HEAD -- pyproject.toml uv.lock .env.example src/miles/config.py; echo done` | Only `done` | cli | ✅ auto: only `done` |

Rows 5 and 9 extend the Home rows in section 11 of `docs/TESTING_AND_EVALUATION.md`. Add them alongside. The existing rows still need the stub, because they use a fixed answer, a delay and an off state.

### Verification run

- Commit: de9f0b0 · Date: 2026-12-14 · Result: PASS
- ✅ 13 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 7. Proposed doc changes

Applied at the merge stage, not here.

### 7.1 `docs/TESTING_AND_EVALUATION.md`

**New section.** Add it as section 12, the next free number today. **Merge stage: if `main` has gained a section by then, use the next free number, and update every "section 12" in §7.1 and §7.2 to match.** Contents entry:

> 12. [Manual API App Testing (dev/test-only)](#12-manual-api-app-testing-devtest-only)

Intro, followed by the whole of §6.1 and rows 1 to 12 of §6.2 (without the `#` and `Verified` columns; refer to rows by name instead of number, and leave out row 13, which is about this branch only):

> Covers the app factory, startup and shutdown, the health check and Home on the real backend (PR #79, issue #24). The automated tests cover most of this through a test client. These rows use a real server, and CI runs on Linux only, so they also confirm it on Windows. The expected version and database revision are today's; update them when either changes. T7 (#26) adds the real start command. Replace the throwaway script with it then.

**Local verification setup.** Replace the paragraph that starts "This starts only the UI dev server" with:

> This starts only the UI dev server. The backend app exists (`miles.api`), but no command starts it until T7 (#26), so `/api/...` requests return 502. Home then shows its error state, and the console logs one failed `/api/health` request each time it opens. That is expected. Section 12 has a throwaway script that runs the real backend, and section 11 has a stub that stands in for it. T7 must add the backend's start command here.

**Section 11 intro.** Replace "The stub stands in for the backend until T5 (#24) and T7 (#26) add the real one." with:

> These rows use a stub, because they need a fixed answer, a delay and an off state. Home on the real backend is checked in section 12.

Sections 3 and 9 need no change. Their rows still run with no backend.

### 7.2 `docs/TODO.md`

Under "Core platform (ML-01)".

**Remove:**

- "T5 (#24): stop startup on every migration error." Done here.
- "T5 (#24): calling the migration runner." Done here. The note about two processes moves to the README (§7.3).
- "T5 (#24) or T7 (#26): check Home against the real backend." Remove it only if row 5 passed. Otherwise change its start to "T7 (#26): check Home against the real backend."

**Reword:**

- In "T12 (#31) storage docs", change "T5 or a later epic can add commit-on-success on purpose" to "a later epic can add commit-on-success on purpose".
- In "T12 (#31) migration docs", change "(once T5 is merged)" to "(once T7, #26, adds the start command)".
- In "Home checks the backend only when it opens", change "once the backend exists (T5/T7)" to "once T7 (#26) starts the backend".

**Add:**

> - **Owner to decide before ML-02 (#3) adds real data: the API documentation pages load outside scripts.** `/docs` and `/redoc` load code from `cdn.jsdelivr.net`, an icon from `fastapi.tiangolo.com` and, for `/redoc`, Google Fonts. That code runs on the same origin as an API with no login, so it could read private data once MILES serves any (hard rule 1 in `CLAUDE.md`). Either turn the pages off in `create_app` or serve the files from MILES. (From PR #79.)
> - **Turn FastAPI's telemetry off explicitly.** It exports nothing today, because `FASTAPI_OTEL_AUTO_CONFIGURE` isn't set and the export packages aren't installed. Passing `telemetry={"auto_configure": False, "tracing": False, "metrics": False, "logs": False}` to `FastAPI()` in `src/miles/api/app.py` would keep it off whatever the environment. (From PR #79.)
> - **Test that a request's session never commits by itself.** With the first route that writes, add an API test that unsaved changes are dropped, both after a normal answer and after an error. It was tried by hand and works. (From PR #79's review.)
> - **Starlette's test client wants `httpx2`.** Tests print a deprecation warning about `httpx`. Switch when dependencies are next changed. (From PR #79.)
> - **T6 (#25): keep unknown `/api` addresses as a JSON 404.** Add the catch-all that serves the UI after `api_router` in `create_app`, and make sure it doesn't answer for `/api/...`. `test_unknown_api_path_is_a_json_404` guards this. (From PR #79.)
> - **T7 (#26): friendly startup errors.** A failed migration stops the app with a full traceback and, under `uvicorn.run`, exit code 3. Turn `DatabaseSetupError` into a short message and keep a non-zero exit code. (From PR #79.)
> - **T7 (#26): add the backend's start command** to "Local verification setup" in `docs/TESTING_AND_EVALUATION.md`, and use it in section 12 in place of the throwaway script. (From PR #79.)

### 7.3 `README.md`, "Backend conventions"

Add after the "Writing a migration" bullet:

> - **API.** Build the app only with `create_app(settings)` from `miles.api`; no module creates an app at import time. Starting it runs `migrate_to_head`, then opens the app's one engine. Any error there stops startup. Two copies starting at once isn't handled, because MILES is one process. A feature exposes an `APIRouter` and registers it in `src/miles/api/router.py`, nowhere else, without repeating `/api` in its paths. Routes that use the database take `SessionDep`, commit explicitly, and are plain `def` so they don't block the event loop. `miles.api` imports only `miles.config` and `miles.db` from the rest of MILES (a test enforces this).
> - **API tests.** Use the `client` fixture for a started app, or `app` for one that isn't started. If you create a `TestClient` yourself, use it in a `with` block; otherwise the app never starts and has no database.

## 8. Recommendation

**Ready to merge?** Yes, once the rows in §6.2 pass.

**Suggested further changes?** None for this PR. The decision about the documentation pages (§5) can wait until just before ML-02 (#3).
