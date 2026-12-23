# Google sign-in (#170, T16)

## Source
Issue #170. [ML-07 scope](epics/issue-5-calendar/scope.md) §2.7, §3.2 (last paragraph),
§3.7, §3.10, §3.14, §6.5, §6.8 items 44 and 45, NFR 2 and 3. `docs/TODO.md` notes for T16.

## Acceptance criteria
From the issue:
- Success writes the token and starts one Google pull; the scheduler's stop on `needs_sign_in` is cleared.
- Timeout and failure leave no thread waiting and no token file; `sign_in_failed` is reported, then cleared by the next attempt.
- A double start runs one flow. Shutdown during a waiting flow doesn't hang.
- No test opens a browser or a listener. Nothing opens a browser unless the route is called.
- A token is never written into an unsafe private folder. Marker token text appears in no log or answer.
- Owner-run rows (real consent) are listed; they don't block merging.

Added:
- A pull that refreshes the old token never writes over a new sign-in's token.
- A sign-in that ends while another pull runs still pulls Google afterwards.
- The token is for exactly the read-only calendar scope and holds a refresh token.
- `POST /api/calendar/google/sign-in`: 202 with the status body; 409 `calendar_not_configured`; JSON only.

## Approach
- `calendar/sign_in.py` (new): the daemon thread, its `signing_in` / `failed` flags, the
  guarded token write and the pull afterwards. No Google library, so fakes test it all.
- The flow is `Callable[[Path], bytes]`: private folder in, token file contents out. The
  real one is in `calendar/google/provider.py`; `create_app` takes a fake as a test seam.
- A pull after sign-in goes through the coordinator's `start` (what `refresh` uses), Google
  only, retried while another pull holds the thread. `signing_in` lasts until it starts.
- `TOKEN_LOCK` in `calendar/sources.py` guards every read and write of the token. The
  provider saves a refreshed token only if the file still holds what it loaded.
- The status reads the sign-in flags before `pulling`, so it never shows neither.
- `State` gains `signing_in`; the route is in `api/calendar.py`.

## Assumptions
ASSUMED: the listener is on `127.0.0.1`, not the name `localhost` (because it can only mean loopback).
ASSUMED: a connection to the listener that sends nothing is dropped after 30 seconds, by setting a timeout on the library's private request handler (because the library's limit only covers waiting for a connection, so such a connection would hold the thread for ever).
ASSUMED: the code-for-token exchange gets a 30-second timeout by wrapping `flow.fetch_token` (because the library sets none; NFR 3).
ASSUMED: a sign-in that finishes while MILES is shutting down is dropped (because a pull left behind also writes nothing).
ASSUMED: with fake providers and no fake flow, the route answers 409 (because a test app must never open a browser).

## Owner-run checks (real credentials, not run by the pipeline)
- The browser opens on the button's request, consent finishes and no address is printed.
- `google_token.json` appears under `private/secrets`, and Google is pulled at once.
- A real pull and a real token refresh work (scope §6.8 item 34).
