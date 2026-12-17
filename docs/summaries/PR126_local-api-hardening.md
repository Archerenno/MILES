# PR #126 summary: harden the local API before private data (#86)

Task T1 of epic #17 (MILES v0 chat core). Plan: `plan/issue-86-local-api-hardening.md`. Branch: `feat/issue-86-local-api-hardening`. Review: approved in round 1, no declined rounds. Team setting: solo.

## 1. Criticality
Criticality: high

- Technical risk: med. The change sits in the app factory that every request passes through, and it touches several modules (`miles.api`, `miles.db`, every API test file), so a mistake shows up everywhere at once: a too-strict Host check would make the window, `miles serve` or the dev server answer every request with 400; a too-loose one would leave the DNS-rebinding route open. Neither does damage that outlives a revert. There is no private data or paid route behind the API yet (health is the only route), nothing is migrated, and reverting the PR restores exactly the previous behaviour. All acceptance criteria are covered by automated tests, one review round was needed, and the build matches the plan apart from three extra refused hosts that the plan's own design notes already listed.
- Design decisions: high. This sets, for the first time, how MILES decides who may talk to it: a request is accepted only if it names `127.0.0.1` or `localhost`, and there is no login, token or CORS (§3.1). That is the product's whole access model until the phone app (#14) and the always-on box (#16), which will have to reopen it. It also removes the API documentation pages (§3.2). Both were decided without the owner, as the issue required, and are flagged for the owner's confirmation. The engine hiding SQL values (§3.3) is plumbing and doesn't add to the rating.
- Considered higher: technical high, because this is security code. It didn't apply: reverting puts things back exactly, there is no real data or outside action behind the API yet, and no credential is involved. Critical (permissions logic) was also weighed and rejected for the same reason: no harm would survive a rollback, and the project is solo, so critical isn't available anyway.
- Criteria resting only on testing-table rows: none

### 1.1 Formal review checklist

1. Confirm the two owner decisions (§3.1 and §3.2): a Host check with no login is the API's only protection, and `/docs` and `/redoc` stay off rather than being served from MILES. Both are recorded in `docs/TODO.md`.
2. Read the hunk in `src/miles/api/app.py`: `ALLOWED_HOSTS`, `docs_url=None, redoc_url=None`, and the `TrustedHostMiddleware` call with `www_redirect=False`. Check the comment that it must stay the outermost middleware.
3. Read the one-line change in `src/miles/db/engine.py` (`hide_parameters=True`).
4. Check that `tests/test_api_app.py::test_a_client_with_the_default_host_starts_but_is_refused` is the only `TestClient` without `base_url` (it is meant to be).
5. Run rows 1, 4, 5, 8 and 9 of the manual testing table yourself: a foreign host is refused, local hosts are served, and the dev server and Home still work.

### 1.2 How it works now

MILES runs a small web server on the owner's own computer. Until now it answered any request that reached that address. A website the owner visits could exploit that by pointing one of its own names at the computer's local address and then reading from, or posting to, MILES through the owner's browser. With chat history and paid AI calls about to arrive, that had to close.

Now every request is checked before anything else happens. The request has to say it is addressed to `127.0.0.1` or `localhost`; the port doesn't matter. The desktop window, a browser tab on the local address and the frontend dev server all already do this, so nothing changes for the owner. Anything else, including lookalike names, gets a plain "Invalid host header" refusal. There is still no login: being on the same computer and using one of those two names is the whole permission.

The built-in API documentation pages, which pulled scripts from outside websites, are switched off. Their addresses now show the MILES app like any other unknown address.

What the owner could adjust: keep the pages off or host them locally, and later, when the phone or an always-on box needs to reach MILES, widen the list of names and probably add a login.

## 2. What was built vs. what was planned

Everything in the plan was built as written. The one addition is three more refused hosts in the tests.

### 2.1 Refusing requests from other websites' names

Problem: the API answered requests whatever `Host` header they carried, which leaves a DNS-rebinding route. Now `create_app` in `src/miles/api/app.py` adds Starlette's `TrustedHostMiddleware` (it ships with FastAPI, so nothing new is installed). It reads the request's `Host` header, lowercases it, drops the port and compares it exactly against `ALLOWED_HOSTS = ("127.0.0.1", "localhost")`. A mismatch gets `400` with the body `Invalid host header` before any routing happens, so the API, `/openapi.json` and the UI route are all covered, built or not. The list is a constant in code, not a setting, as the issue asked. `www_redirect=False` stops the middleware from ever redirecting to a `www.` name. A comment says any later middleware must be added above this line, so the check stays outermost.

The app's start and stop aren't HTTP requests, so they pass through untouched: an app can start even if nothing ever reaches it.

### 2.2 Documentation pages off

`/docs` and `/redoc` loaded scripts and fonts from `cdn.jsdelivr.net`, `fastapi.tiangolo.com` and Google Fonts on the same origin as an API with no login. They're now off (`docs_url=None, redoc_url=None`), which also removes `/docs/oauth2-redirect`. Those addresses fall through to the UI route like any other unknown path: the app's page with a build, the 503 "UI not built" page without one. `/openapi.json` stays: it's plain JSON, loads no scripts, lists only route shapes, and tests use it to pin the route list.

### 2.3 Database errors no longer print values

`create_db_engine` in `src/miles/db/engine.py` now passes `hide_parameters=True`, the same as the migration engine already did. When a statement fails, the error's text says the parameters are hidden instead of listing them, so an unhandled error on a future chat table won't put the owner's message text in a traceback. A new test inserts the same synthetic value twice into a unique column and checks the value is absent from the error and the "parameters hidden" notice is present; the executor checked by hand that it fails without the flag.

### 2.4 Tests reach the app as 127.0.0.1

`TestClient` addresses the app as `testserver` by default, which the check now refuses. `tests/conftest.py` gains `BASE_URL = "http://127.0.0.1"`, and every `TestClient` in `tests/` passes `base_url=BASE_URL`; the subprocess script in `tests/test_api_imports.py` writes the address out because it can't import `conftest`. A forgotten one fails loudly with 400. One test deliberately builds a client without it to pin that `testserver` is refused while the app still starts.

New Host check tests in `tests/test_api_app.py`: ten refused hosts, six kinds of request (API, schema, UI root, a UI sub-path, wrong method, unknown API path) each refused with and without a build, five accepted hosts including `LOCALHOST:8765` and `localhost:5173`, and a test pinning `ALLOWED_HOSTS` so widening it is a visible change. Two existing tests that expected the documentation pages were replaced, as planned; nothing else was removed.

### 2.5 Divergence from the plan

The executor added `localhost.` (trailing dot), an empty `Host` and `:8765` (a port with no host) to the refused-host tests. The plan's design notes already said a trailing dot and a missing or unparseable host are refused; this only pins it. It's recorded in the PR description as an `ASSUMED:`.

### 2.6 Docs changed on the branch

README "Backend conventions" (the **API** bullet states the Host check and that `/docs` is off; **API tests** says to pass `base_url=BASE_URL`; **UI route details** drops the `/docs/` trailing-slash oddity, which no longer exists), the `miles.api` package docstring, two entries in `docs/TODO.md`, and the PR #79 row in `docs/TESTING_AND_EVALUATION.md` §12 that expected the documentation pages to answer.

## 3. Design decisions

### 3.1 The API's only protection is a Host check (largest)

- Component: the HTTP app every part of MILES goes through (core).
- Before: any request that reached `127.0.0.1:<port>` was answered, whatever name it used. After: only requests naming `127.0.0.1` or `localhost` (any port) are answered; everything else gets 400. The owner sees no difference in the window, a browser tab on the local address, or the dev server.
- Alternatives: a login or token (rejected: single user, local only); a check per route (rejected: misses the UI and schema, and every new router would have to remember it); allowed hosts as a setting (rejected: the issue says fixed in code, and #14 and #16 will decide the wider list).
- Who chose: the issue asked for the Host check; that no login is added comes from the epic scope (§5) and is flagged as made without the owner. `[::1]` being refused, the stock 400 body and `www_redirect=False` are planner `ASSUMED:` details.
- Consequence: the phone app (#14) and the always-on box (#16) cannot reach MILES until this list is widened, and will likely need a login too (recorded in `docs/TODO.md`).

### 3.2 `/docs` and `/redoc` are off, and their addresses belong to the UI

- Component: developer-facing API documentation (not core; the owner never uses it).
- Before: FastAPI's interactive pages at `/docs` and `/redoc`. After: those addresses show the MILES app (or "UI not built"). `/openapi.json` still answers.
- Alternative: serve the pages' scripts from MILES itself. Rejected as more work for pages nothing uses; off is easy to reverse.
- Who chose: the issue's cautious default, flagged for the owner (`docs/TODO.md`, scope §7.2 question 5). Keeping `/openapi.json` and making the addresses ordinary UI paths are planner `ASSUMED:` choices.

## 4. Technical notes

### 4.1 Middleware order

`add_middleware` puts the last-added middleware outermost. The Host check is the only middleware today; later tasks (T8's error bodies and any others) must add theirs above it in `create_app`, or a later middleware could run, and answer, before the check. A comment in the code says so.

### 4.2 What "hidden" covers

`hide_parameters=True` changes the error's text and SQLAlchemy's own logging only. The exception object still carries the values in `error.params`, so later code must never log or print that attribute. SQLite's own message names the column, not the value. Values written into the SQL text itself aren't hidden, which is why the README already says to use bound values.

### 4.3 The real servers still pass

The desktop window and `miles serve` connect to `http://127.0.0.1:<port>`, and their readiness checks and tests (`tests/test_cli.py`, `tests/test_desktop.py`, `tests/test_server.py`) make real HTTP requests to that address, so they pass the check unchanged. The Vite dev proxy forwards `/api` to `127.0.0.1` without rewriting the header (no `changeOrigin`), so the backend sees `localhost:5173`, which is allowed. No automated test covers that proxy path; rows 8 and 9 below do.

### 4.4 Risks, in terms of what the owner would see

- If a future task adds a proxy setting such as `changeOrigin: true`, or a way of starting MILES that uses another name, every request through it gets "Invalid host header" and Home shows its error state. Visible at once and fixed by adding the name or reverting.
- If someone widens `ALLOWED_HOSTS` without adding a login, the API becomes reachable by that name with no other protection. The pinning test makes that a deliberate change.
- Parallel tasks #87 (T2) and #88 (T3) edit `tests/conftest.py`, the README **API** bullet and `tests/test_api_imports.py`. Expect simple textual conflicts for whichever merges second, and any new `TestClient` they add will need `base_url=BASE_URL` or it fails with 400.

## 5. Check before merging

- That you're happy with both owner decisions in §3 (or say which to change).
- CI is green on the PR (the PR reports `npm run check`: 679 passed, 2 skipped; frontend 19 passed; build OK).
- `uv.lock`, `pyproject.toml`, `src/miles/config.py`, `.env.example` and `.claude/` are not in the diff (confirmed from the diff stat).

## 6. Proposed doc changes

The branch already updates README, `docs/TODO.md`, the `miles.api` docstring and the PR #79 row. Still to apply at Finish:

1. `docs/TESTING_AND_EVALUATION.md` §13, row "The API keeps its addresses when the build has a folder named `api`": its last check, `status $U/docs`, still expects `200`, which still passes because a build is present, but the reason is now the UI's page, not FastAPI's. Add to its expected output: "(`/docs` is the app's page since #86, not FastAPI's)".
2. `docs/TESTING_AND_EVALUATION.md`: add the table in §7 as a new section, "Manual Local API Hardening Testing (dev/test-only)", after §16, with the script in §7.1. These rows extend §12 (PR #79) and §13 (PR #80) rather than replacing them; §12's documentation row was already updated on this branch.
3. `docs/architecture.md`: if it describes how requests reach the API, add one sentence: every request must name `127.0.0.1` or `localhost`, and there is no login.

No change to "Local verification setup" is needed: rows use the backend start command already documented there.

## 7. Manual testing for this branch

Setup: run from the worktree root in Git Bash. Start the backend with the command under "Local verification setup" in `docs/TESTING_AND_EVALUATION.md` (port 8765, temporary database), and wait until `http://127.0.0.1:8765/api/health` returns 200. Rows 8 and 9 also need the dev server from that section (`$BASE_URL` is `http://localhost:5173`). Remove any `frontend/dist` folder first, or read the "with a build" expectations.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | A foreign host is refused on an API route | `curl -s -i -H "Host: evil.example" http://127.0.0.1:8765/api/health` | `HTTP/1.1 400 Bad Request`, and the body is exactly `Invalid host header` (no JSON, no `MILES`) | cli | ✅ auto: `HTTP/1.1 400 Bad Request`, text/plain body exactly `Invalid host header` |
| 2 | A foreign host is refused on the UI route and the schema | `for p in / /some/section /openapi.json; do curl -s -o /dev/null -w "$p %{http_code}\n" -H "Host: evil.example" http://127.0.0.1:8765$p; done` | `/ 400`, `/some/section 400`, `/openapi.json 400` (not 503, 200) | cli | ✅ auto: `/ 400`, `/some/section 400`, `/openapi.json 400` |
| 3 | Lookalike and other local-looking names are refused | `for h in evil.example:8765 127.0.0.1.evil.example localhost.evil.example 127.0.0.2 "[::1]" localhost. testserver; do curl -s -o /dev/null -w "$h %{http_code}\n" -H "Host: $h" http://127.0.0.1:8765/api/health; done` | Every line ends in `400` | cli | ✅ auto: all 7 hosts returned 400 |
| 4 | The two local names are served, with any port and any case | `curl -s -i http://127.0.0.1:8765/api/health; echo; for h in localhost localhost:8765 localhost:5173 LOCALHOST:8765 127.0.0.1; do curl -s -o /dev/null -w "$h %{http_code}\n" -H "Host: $h" http://127.0.0.1:8765/api/health; done` | First `HTTP/1.1 200 OK` with a JSON body containing `"name":"MILES"`, then every line ends in `200` | cli | ✅ auto: `HTTP/1.1 200 OK`, JSON with `"name":"MILES"`; all 5 hosts 200 |
| 5 | The documentation pages are off and their addresses belong to the UI | `for p in docs redoc docs/oauth2-redirect; do curl -s -o "$TEMP/p.html" -w "$p %{http_code} " http://127.0.0.1:8765/$p; grep -ciE 'swagger\|redoc\|openapi.json' "$TEMP/p.html"; done` (type `\|` as a plain pipe) | With no `frontend/dist`: each line is `<path> 503 0`. With a build: `<path> 200 0`. Never FastAPI's pages | cli | ✅ auto: build present (`frontend/dist`), so used "with a build": `docs 200 0`, `redoc 200 0`, `docs/oauth2-redirect 200 0` |
| 6 | The schema still answers and lists only health | `curl -s -i http://127.0.0.1:8765/openapi.json` | `HTTP/1.1 200 OK`, `content-type: application/json`, and a body whose `paths` holds only `/api/health` | cli | ✅ auto: 200, `content-type: application/json`, `paths` holds only `/api/health` |
| 7 | A failing database statement doesn't print its values | Run the script in §7.1 | Prints exactly `False True` (the value is absent from the error, the "parameters hidden" notice is present) | cli | ✅ auto: printed `False True` |
| 8 | The dev server's proxy still reaches the backend | Backend and dev server both running. `curl -s -i $BASE_URL/api/health` | `HTTP/1.1 200 OK` and a JSON body containing `"name":"MILES"` (not `400 Invalid host header`) | cli | ✅ auto: `HTTP/1.1 200 OK` via localhost:5173, JSON with `"name":"MILES"` |
| 9 | Home still connects through the dev server | Backend and dev server both running. Open `/` (reload if already open) | Under `Home`: `Connected` in green, then `Name` `MILES`. No orange text, and no `Invalid host header` anywhere | browser | ✅ auto: `Connected` in green, `Name` `MILES`, no orange text or `Invalid host header`; 0 console errors, `/api/health` 200 (one StrictMode-cancelled duplicate, no 5xx); gif 126-row9-home-dev-proxy.gif |

### Verification run
- Commit: de136b7 · Date: 2026-12-17 · Result: PASS
- ✅ 9 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)
- Note: `frontend/dist` was present in the worktree, so rows 2 and 5 were judged against the "with a build" expectations.

### 7.1 Script for row 7

```bash
uv run python - <<'EOF'
import tempfile
from pathlib import Path
from sqlalchemy import text
from miles.config import Settings
from miles.db import create_db_engine
d = Path(tempfile.mkdtemp())
e = create_db_engine(Settings(db_path=d / "t.db", private_dir=d / "p"))
with e.connect() as c:
    c.execute(text("create table t (x text unique)"))
    c.execute(text("insert into t values (:v)"), {"v": "synthetic-secret"})
    try:
        c.execute(text("insert into t values (:v)"), {"v": "synthetic-secret"})
    except Exception as err:
        print("synthetic-secret" in str(err), "parameters hidden" in str(err).lower())
e.dispose()
EOF
```

## 8. Ready to merge? / Suggested further changes?

Ready to merge once the owner confirms the two decisions in §3 (Host check with no login; documentation pages off) and the formal review in §1.1 is done. The code matches the plan, every acceptance criterion has an automated test, and the review approved it in one round. No further code changes are suggested. The doc additions in §6 are applied at Finish.
