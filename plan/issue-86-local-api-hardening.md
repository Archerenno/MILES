# Harden the local API before private data (#86, epic #17 task T1)

## Problem statement

Until now the MILES API has exposed one thing: a version number at `GET /api/health`. Epic #17 (MILES v0 chat core) adds the first private data (chat history) and the first route that spends money (a Claude call). Three gaps have to close before that lands (scope §6.1 items 1, 5 and 6):

1. **A request with a foreign `Host` header is answered.** That leaves a DNS-rebinding route: a website the owner visits can point its own name at `127.0.0.1` and then read from, or post to, the local API.
2. **`/docs` and `/redoc` load scripts from outside sites** (`cdn.jsdelivr.net` and others) on the same origin as an API with no login. `docs/TODO.md` asks for a decision before MILES serves private data.
3. **A database error on the app's engine prints the statement's values.** With chat tables, an unhandled error would put the owner's message text in the server's traceback. Only the migration engine hides them today.

This task lands alone and first because the Host check changes how every test reaches the app, and because two of the three settle questions that were left for the owner.

Scope references: `plan/epics/issue-17-miles-chat-core/scope.md` §2.2, §3.3 ("Database engine"), §3.9 ("Two protections"), §6.1 items 1, 5, 6, §6.7 items 37, 38.

## Requirements

### Functional

1. **Host check.** Any HTTP request whose `Host` header names a host other than `127.0.0.1` or `localhost` is refused before any route runs. This covers `/api` routes, `/openapi.json` and the UI route. Any port is accepted. A missing or unparseable `Host` is refused.
2. The allowed hosts are fixed in code. They aren't a setting.
3. **Documentation pages off.** `/docs` and `/redoc` no longer serve FastAPI's pages.
4. **Hidden SQL values.** `create_db_engine` builds its engine with `hide_parameters=True`, so the text of a database error doesn't contain bound values.
5. **Tests reach the app as `127.0.0.1`.** The shared `client` fixture, every test that builds its own `TestClient`, and the subprocess script in `tests/test_api_imports.py` use a `127.0.0.1` base address.
6. **Docs.** README "Backend conventions" states the Host check and that `/docs` is off. `docs/TODO.md` replaces the `/docs` entry with "owner to confirm `/docs` stays off" and notes that #14 and #16 need a wider host list.

### Non-functional

- **Security.** No login, token or CORS headers are added (scope §5). The check uses only the request's own `Host` header; `X-Forwarded-Host` and similar are ignored.
- **No new dependency.** The check uses Starlette's `TrustedHostMiddleware`, which ships with FastAPI.
- **Privacy.** Tests use synthetic values only. Nothing reads `private/` or `.env`.
- **Manual effort (hard rule 7).** No manual step is added for the owner. The window (`http://127.0.0.1:<port>/`), `miles serve` in a browser and the Vite dev proxy (`localhost:5173`) all keep working with no change. There is no UI change, so nothing to register for keyboard use.
- **Performance.** One header comparison per request. Not measurable.
- **Tooling.** `uv` is reached only through `npm run <script>`. `.claude/` isn't touched. `uv.lock` must not change.

## Proposed implementation

### Files to change

| File | Change |
|---|---|
| `src/miles/api/app.py` | Add a module constant `ALLOWED_HOSTS = ("127.0.0.1", "localhost")`. In `create_app`, build `FastAPI(..., docs_url=None, redoc_url=None)` and call `app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(ALLOWED_HOSTS), www_redirect=False)`. Update the comment above `add_ui_route` ("FastAPI's own pages" is now only `/openapi.json`). Extend the `create_app` docstring with one line on each protection. |
| `src/miles/api/__init__.py` | Add two lines to the conventions docstring: requests must come with a `127.0.0.1` or `localhost` host, and `/docs` and `/redoc` are off. Extend the last sentence about `TestClient` with the base address. |
| `src/miles/db/engine.py` | `create_engine(url, connect_args=..., hide_parameters=True)`, with a short comment saying why (errors must never print personal values), matching `src/miles/db/migrate.py`. |
| `tests/conftest.py` | Add `BASE_URL = "http://127.0.0.1"` next to `SRC`. The `client` fixture becomes `TestClient(app, base_url=BASE_URL)`. Extend its docstring: without the base address the Host check refuses every request. |
| `tests/test_api_app.py` | Every `TestClient(...)` gets `base_url=BASE_URL` (10 call sites), imported from `conftest`. Add the Host check tests (below). |
| `tests/test_api_health.py` | The one hand-built `TestClient` gets `base_url=BASE_URL`. Replace `test_api_docs_are_at_the_default_addresses` (below). |
| `tests/test_api_ui.py` | Every `TestClient(...)` gets `base_url=BASE_URL` (the `ui_client` fixture and 5 others). Replace `test_the_api_docs_win_over_the_ui` (below). |
| `tests/test_api_imports.py` | In the subprocess script, `TestClient(create_app(settings), base_url="http://127.0.0.1")`. The literal is written out, because the script can't import `conftest`. |
| `tests/test_db_engine.py` | Add the hidden-values test (below). |
| `README.md` | "Backend conventions": add the Host check and `/docs` off to the **API** bullet; add the base address to the **API tests** bullet; in **UI route details**, remove the oddity about `/docs/` with a trailing slash, which no longer exists. |
| `docs/TODO.md` | Replace the "Owner to decide before ML-02 (#3)... documentation pages" entry with "Owner to confirm `/docs` and `/redoc` stay off" (they were turned off in #86 without the owner, as the cautious choice; the other option is serving the files from MILES). Add an entry: the phone app (#14) and the always-on box (#16) need a wider host list than `ALLOWED_HOSTS` in `src/miles/api/app.py`. |
| `docs/TESTING_AND_EVALUATION.md` | In the PR #79 section, the row "The API documentation is at the default addresses, and health is the only route" expects `/docs` and `/redoc` to answer with FastAPI's pages. Update its expected result. The manual rows for this task are added by the pipeline's Summarize stage as usual; candidates are in "Design notes". |

No file is created other than this plan. No setting, table, migration, route or frontend file changes.

### Approach

**Host check.** `TrustedHostMiddleware` (Starlette, already installed) is added in `create_app`. It parses the `Host` header, lowercases it, drops the port and compares the host to the list exactly. Anything else gets `400` with the plain-text body `Invalid host header`. It wraps the whole app, so it runs before routing, for the API and the UI route alike. The lifespan (start and stop) isn't an HTTP request and passes through. Because it lives in `create_app`, it applies however MILES is started: `miles`, `miles serve`, tests, and later the always-on box.

**Documentation pages.** `docs_url=None` and `redoc_url=None` remove both pages and the `/docs/oauth2-redirect` helper. Those addresses then fall through to the UI route, like any other unknown path: the app's `index.html` with a build, the 503 "UI not built" page without one (scope §6.7 item 38).

**Engine.** One keyword argument. SQLAlchemy then replaces the values in an error's text with a fixed notice.

**Tests reach the app by a constant.** `BASE_URL` in `tests/conftest.py`, passed as `base_url=` at each call site. A forgotten one fails loudly with a 400 on the first request, so no guard test is needed.

### Tests to write

In `tests/test_api_app.py` (Host check):

- Refused: parametrised over hosts `evil.example`, `evil.example:8765`, `127.0.0.1.evil.example`, `localhost.evil.example`, `127.0.0.2`, `[::1]`, `testserver`, each sent as a `Host` header to `/api/health`. Expect 400 and no health JSON in the body.
- Refused on every kind of route: with a foreign `Host`, `GET /api/health`, `GET /openapi.json`, `GET /` (with a fake build and with none), `POST /api/health` and `GET /api/no-such-route` all give the same 400, not their usual 200, 503, 405 or 404. This is what shows the check runs before routing.
- Allowed: `127.0.0.1`, `127.0.0.1:8765`, `localhost`, `localhost:5173`, `LOCALHOST:8765` give 200 from `/api/health`.
- A `TestClient` built without `base_url` (so `Host: testserver`) still starts the app, and its requests get 400. This pins scope §6.7 item 37.
- `ALLOWED_HOSTS == ("127.0.0.1", "localhost")`, so widening it is a deliberate, visible change.

In `tests/test_api_health.py`, `test_api_docs_are_at_the_default_addresses` becomes `test_api_docs_pages_are_off`: `/docs`, `/redoc` and `/docs/oauth2-redirect` don't serve FastAPI's pages (with the `client` fixture, which has no build, each gives the 503 "UI not built" page, and the body contains neither `swagger` nor `redoc` nor `openapi.json`); `/openapi.json` still gives 200 and lists `/api/health`.

In `tests/test_api_ui.py`, `test_the_api_docs_win_over_the_ui` becomes `test_the_api_docs_addresses_belong_to_the_ui`: with the fake build, `/docs` and `/redoc` return the index; with no build, the "UI not built" page; `/openapi.json` still gives 200 with exactly `["/api/health"]`.

In `tests/test_db_engine.py`, `test_a_failing_statement_hides_its_values`: a new test-only table with a unique text column (added to `TABLES`); insert the same synthetic value twice through a `Session`; expect `IntegrityError`; assert the value isn't in `str(error)`, and that the hidden-parameters notice is. The test must fail if `hide_parameters=True` is removed (check that by hand once).

### Key decisions

- ASSUMED: the check is Starlette's `TrustedHostMiddleware`, not hand-written middleware (because it's already in the stack, handles ports and bracketed IPv6 addresses, and less security code of our own is safer).
- ASSUMED: a refused request gets Starlette's stock answer, `400` with the text `Invalid host header` (because the `{code, message}` error body is T8's work, and a refused request comes from another site or a wrong setup, not from MILES's own UI).
- ASSUMED: `/openapi.json` stays on (because the issue names only `/docs` and `/redoc`, the schema is plain JSON that loads no outside script, it lists only route shapes, never data, and existing tests use it to pin the route list). It's behind the Host check like everything else.
- ASSUMED: `[::1]` is refused (because the issue lists exactly two hosts, and the server binds IPv4 loopback only, so nothing legitimate arrives that way).
- ASSUMED: `www_redirect=False` is passed (because the default would redirect to a `www.` name in some setups, and MILES never wants that).
- ASSUMED: with the pages off, `/docs` and `/redoc` are ordinary UI addresses, not a 404 (because scope §6.7 item 38 says so, and reserving them would mean a route outside `/api`, which the README forbids).
- ASSUMED: the stale PR #79 row in `docs/TESTING_AND_EVALUATION.md` is corrected (because that file is the record `/verify` and people rerun, and a row that now fails by design would mislead).
- ASSUMED: both protections are recorded in the PR description as `ASSUMED:` choices made without the owner, flagged for review (the issue's constraint): turning `/docs` off, and having a Host check with no login.

### Alternatives rejected

- **A login or token.** Single user, local only (hard rule 4). The Host check, JSON-only bodies and absent CORS headers already stop other websites (scope §3.9).
- **Serving the documentation scripts from MILES.** More work for pages nothing uses. Off is smaller and easy to reverse.
- **Allowed hosts as a setting.** The issue says fixed in code. A setting is also T2's file (`config.py`), and #14 and #16 will decide what the wider list is.
- **A `local_client(app)` helper or a patched `TestClient` default** in place of `base_url=` at each call site. A helper hides the one fact a reader needs, and patching the default would also hide a real regression in the test that pins `testserver` being refused.
- **Checking the host in a route dependency.** It wouldn't cover the UI route or `/openapi.json`, and every new router would have to remember it.

## Acceptance criteria

- [ ] A request with a foreign `Host` gets 400 on an API route, on `/openapi.json` and on the UI route, with and without a build.
- [ ] `Host: 127.0.0.1:<port>` and `Host: localhost:<port>` are served as before, with and without a port.
- [ ] `/docs` and `/redoc` don't serve FastAPI's pages; `/openapi.json` still works.
- [ ] A failing statement's values don't appear in the raised error's text, and the new test fails when `hide_parameters=True` is removed.
- [ ] Every `TestClient` in `tests/`, including the subprocess script, uses a `127.0.0.1` base address.
- [ ] The tests listed above are written and passing. No existing test is deleted other than the two that are replaced.
- [ ] `npm run check` passes locally, and CI is green.
- [ ] `uv.lock`, `pyproject.toml`, `src/miles/config.py`, `.env.example` and `.claude/` are unchanged.
- [ ] Permanent documentation updated: README "Backend conventions" (API, API tests, UI route details), `docs/TODO.md` (both entries), the `miles.api` docstring, and the stale row in `docs/TESTING_AND_EVALUATION.md`.
- [ ] The PR description records both protections as `ASSUMED:` choices made without the owner, flagged for review.

## Design notes

**What the check sees.**

| `Host` header | Result |
|---|---|
| `127.0.0.1`, `127.0.0.1:8765` | served |
| `localhost`, `localhost:5173`, `LOCALHOST:8765` | served |
| `evil.example`, `evil.example:8765` | 400 |
| `127.0.0.1.evil.example`, `localhost.evil.example` | 400 (exact match, no suffix or prefix matching) |
| `127.0.0.2`, `[::1]`, `localhost.` (trailing dot) | 400 |
| `testserver` (the test client's default) | 400 |
| missing or unparseable | 400 |

**Who sends what today.** The desktop window opens `http://127.0.0.1:<port>/`. Its readiness check and the tests in `tests/test_cli.py`, `tests/test_desktop.py` and `tests/test_server.py` use real HTTP requests to `127.0.0.1:<port>`, so they need no change. The Vite dev proxy forwards to `127.0.0.1` without rewriting the header, so the backend sees `localhost:5173` (or `127.0.0.1:5173`); both pass. `curl http://127.0.0.1:8765/...` in the manual tables passes.

**Middleware order.** This is the first middleware in the app. It must stay the outermost one, so when T8 or later tasks add others, they are added before it in code (`add_middleware` puts the last one added on the outside). Say so in a comment.

**Hidden values, exactly.** `hide_parameters=True` changes the error's text and SQLAlchemy's own logging. The exception object still carries the values in its `params` attribute, so later code must never print or log `error.params`. SQLite's own message (for example `UNIQUE constraint failed: table.column`) names the column, not the value. Values written into the SQL text itself aren't hidden, which is why the README already says to pass data as bound values.

**The `/docs/` oddity goes away.** The README notes that `/docs/` with a trailing slash gets the UI instead of a redirect. With the pages off, `/docs` and `/docs/` behave the same, so the note is removed.

**Candidate manual rows** (for the Summarize stage; all `cli`, with the backend started on a temporary database as in "Local verification setup"):

- `curl -s -i -H "Host: evil.example" http://127.0.0.1:8765/api/health` gives `400` and `Invalid host header`.
- The same with `http://127.0.0.1:8765/` gives 400, not the UI.
- `curl -s -i http://127.0.0.1:8765/api/health` and `curl -s -i http://localhost:8765/api/health` give 200. (If `localhost` resolves to IPv6 first, curl falls back to IPv4 by itself.)
- `curl -s http://127.0.0.1:8765/docs` and `/redoc` return the app's page (or "UI not built"), with no `swagger` or `redoc` in it.
- Through the dev server: `curl -s -i http://localhost:5173/api/health` gives 200.

**Overlap with other work.**

- **PR #82 (#27, desktop window) merged into `main` on 2026-12-14**, before this branch was cut, so this branch already contains it. It changed `tests/conftest.py` (the `webview` block, `SlowServer`, `lose_connections`), `src/miles/server.py` and `src/miles/cli.py`. This task edits only the `client` fixture and adds one constant in `conftest.py`, and doesn't touch `server.py`, `cli.py` or `desktop.py`. The window's address and its readiness check use `127.0.0.1`, so they pass the Host check.
- **#87 (T2, settings), in parallel,** also edits `tests/conftest.py` (the autouse fixture, to clear `ANTHROPIC_*`), `README.md` (the settings bullets) and possibly `docs/TODO.md`. Different lines from this task's, so at worst a simple textual conflict for whichever merges second.
- **#88 (T3, `miles.ai` package), in parallel,** rewrites the README **API** bullet and edits `_is_allowed` in `tests/test_api_imports.py`. This task adds a sentence to the same README bullet and changes one line in the subprocess script of the same test file. Keep this task's README addition as its own sentence at the end of the bullet so the merge stays simple.
- **T8 and T14** add routes, error bodies and further `TestClient` use later. They inherit `BASE_URL` and the middleware-order comment.

**Out of scope here** (from the issue): the `{code, message}` error body (T8), settings (T2), any table or `miles.ai` code. Also not done: turning FastAPI's telemetry off (a separate `docs/TODO.md` entry), and any change to `miles.server`.

## Open Questions

None block the work. Two decisions were made without the owner and are flagged for review in the PR and in `docs/TODO.md`:

1. `/docs` and `/redoc` are off. Keep them off, or serve them from MILES? (Scope §7.2 question 5.)
2. The API is protected by a Host check with no login or token. The phone app (#14) and the always-on box (#16) will need a wider host list, and probably more than a Host check.
