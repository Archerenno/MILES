# Refuse requests from foreign hosts (#86, epic #17 task T1)

## Scope change

The first version of this plan had three protections: a Host check, FastAPI's `/docs` and `/redoc` pages off, and values hidden in database errors. **Owner decision on #86, 2026-12-19: cut PR #126 down to the Host check**, because the other two reached `main` through PR #149 (#109). For those two, `main`'s version is kept everywhere and this branch's is dropped. The decision is about scope. It isn't the owner's approval of the PR or of the Host check.

## Problem statement

A request with a foreign `Host` header is answered today. That leaves a DNS-rebinding route: a website the owner visits can point its own name at `127.0.0.1` and then read from, or post to, the local API. Epic #17 adds private chat history and a route that spends money, so this has to close first.

Scope references: `plan/epics/issue-17-miles-chat-core/scope.md` §3.9, §6.1 item 1, §6.7 item 37.

## Requirements

### Functional

1. Any HTTP request whose `Host` names a host other than `127.0.0.1` or `localhost` is refused before any route runs: `/api` routes, `/openapi.json` and the UI route. Any port is accepted. A missing or unparseable `Host` is refused.
2. The refusal is `400` with the MILES error body from `src/miles/api/errors.py`: `{"detail": "MILES only answers at 127.0.0.1 or localhost.", "code": "host_not_allowed"}`. It never repeats the host that was sent.
3. The allowed hosts are fixed in code, not a setting.
4. Nothing legitimate is refused: the desktop window, `miles serve` in a browser, the Vite dev proxy and every test client.

### Non-functional

- **Security.** No login, token or CORS headers are added. Only the request's own `Host` is used; `X-Forwarded-Host` and similar are ignored.
- **No new dependency.** Starlette ships with FastAPI.
- **Privacy.** Tests use synthetic values only.
- **Manual effort (hard rule 7).** No manual step is added, and there is no UI change, so there is nothing to register for keyboard use.

## Proposed implementation

| File | Change |
|---|---|
| `src/miles/api/host_check.py` (new) | `ALLOWED_HOSTS`, the refusal's code and text, and `HostCheckMiddleware`. |
| `src/miles/api/app.py` | One import, one `add_middleware` call with a comment that it stays outermost, one docstring sentence. Kept small because #93 also edits this file. |
| `src/miles/api/__init__.py` | The Host rule, and the base address for tests. |
| `tests/conftest.py` | `BASE_URL = "http://127.0.0.1"`, used by the `client` fixture. |
| `tests/test_api_app.py` | The Host check tests, and `base_url=BASE_URL` on each client. |
| `tests/test_api_errors.py`, `tests/test_api_session.py`, `tests/test_api_health.py`, `tests/test_api_ui.py`, `tests/test_api_imports.py` | The base address only. |
| `README.md`, `docs/architecture.md` | The Host check, and the base address for tests (README). |
| `docs/TODO.md` | #14 and #16 need a wider host list. The entry about this PR's overlap with #109 is removed, as it asks. |

**How it works.** Starlette's `TrustedHostMiddleware` decides, but its refusal is fixed plain text with no way to change it. `HostCheckMiddleware` runs that check with a stand-in app that only records "allowed", drops the plain-text answer, and then either calls the real app or sends `error_response(...)`. So the host parsing stays Starlette's and the answer is MILES's. An exception handler can't do this, because the refusal isn't an exception and happens before routing. Starting and stopping the app aren't HTTP requests and pass through.

**Who sends what.** The desktop window and its readiness check use `http://127.0.0.1:<port>/`. The Vite proxy doesn't forward the browser's `localhost:5173`: Vite sets `changeOrigin` for a target given as a string, so the backend sees `127.0.0.1:<MILES_PORT>`. Foreign hosts that come through the dev server are stopped by Vite's own host check, with a 403. Tests of the CLI, server and window make real requests to `127.0.0.1`.

### Key decisions

- ASSUMED: **the local API is protected by a Host check alone, with no login or token** (because MILES is single-user and local-only, scope §5). **For the owner to approve.**
- ASSUMED: the refusal uses the MILES error body with a new code, `host_not_allowed`, for UI addresses too (because one fixed answer before routing is simpler than two).
- ASSUMED: Starlette's check is wrapped rather than replaced (because less security code of our own is safer).
- ASSUMED: `[::1]` and `localhost.` with a trailing dot are refused (because the issue lists exactly two hosts and the server binds IPv4 loopback only).

### Alternatives rejected

- **Starlette's stock refusal.** Plain text doesn't fit the error conventions now on `main`.
- **A route dependency.** It wouldn't cover the UI route or `/openapi.json`.
- **Allowed hosts as a setting.** The issue says fixed in code; #14 and #16 decide the wider list.

## Acceptance criteria

- [ ] A foreign `Host` gets the 400 above on an API route, `/openapi.json`, the UI route (with and without a build), a wrong method and an unknown API path.
- [ ] `127.0.0.1` and `localhost`, with or without a port and in any case, are served as before.
- [ ] A `TestClient` with the default `testserver` host starts the app and is refused.
- [ ] Every other `TestClient` in `tests/`, including the subprocess script, uses a `127.0.0.1` base address.
- [ ] The diff against `main` holds only the Host check, its tests, the test base address and its docs (plus this plan and the PR summary until Finish).
- [ ] `uv.lock`, `pyproject.toml`, `src/miles/config.py`, `.env.example` and `.claude/` are unchanged.
- [ ] `npm run check` passes locally and CI is green.
- [ ] The PR description marks the Host check as an `ASSUMED:` choice for the owner to approve.

## Open questions

One, for the owner's approval of the PR: is a Host check with no login enough for now? The phone app (#14) and the always-on box (#16) will need a wider host list, and probably more than a Host check.
