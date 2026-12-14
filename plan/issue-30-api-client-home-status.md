# Typed API client and Home backend status (issue #30, T11 of epic #19)

## Problem statement

The MILES shell (T10, PR #52) renders a frame and a static Home card. Nothing in the UI talks to the backend yet, so the window isn't shown to be "backed by the API" (scope §1, observation O7), and later epics have no agreed way to call the backend.

This task adds the one typed API client that every later call goes through (scope §3.8, §3.12 item 4), and makes Home call `GET /api/health` on load and show one of three states: loading, connected, or a clear error.

The backend route doesn't exist yet (T5, #24). It is built to the same contract (scope §3.5), so this task is tested with `fetch` mocked.

## Requirements

### Functional

1. **API client.** One module wraps `fetch`. It prefixes `/api` to the path it is given, so every request goes to a relative `/api/...` URL. There is no base URL setting and no environment variable.
2. On a 2xx response the client parses the body as JSON and returns it typed as the caller's type parameter.
3. On a non-2xx response the client throws a typed error (`ApiError`) that carries the HTTP status.
4. A network failure (the `fetch` promise rejects) reaches the caller as a thrown error that is not an `ApiError`.
5. **Health type.** A hand-written type `{ status: string; name: string; version: string; db_revision: string }`, and a small function that fetches it through the client.
6. **Home.** On load, Home calls `GET /api/health` once through the client and shows:
   - **Loading**, until the request settles.
   - **Connected**, with the name, version and database revision from the response.
   - **Error**, when the request rejects or returns a non-2xx status. The message is plain words, and says whether the backend gave no answer or answered with an error status.
7. Home keeps the "Home" heading (`h1`) and the card (`.card`). The static "Welcome to MILES." line is replaced by the status.

### Non-functional

- **Design (CLAUDE.md rule 8).** The status follows `docs/design.md`: existing tokens, Geist text, no icons, borders, shadows or filled shapes, nothing under 15px, lots of empty space. One "later" token is added, `--color-attention`, for the error line (see Design notes).
- **Accessibility.** The status sits in one live region (`role="status"`) that stays mounted across the three states, so a screen reader hears the change. All text has a contrast ratio of at least 4.5:1 on the card.
- **Keyboard-first / manual steps (rule 7).** Home has no new control. The status loads by itself when Home opens; the owner does nothing. Trying again after an error is a page reload (`F5` or `Ctrl R`), which needs no mouse. No shortcut is registered because there is no action.
- **No new dependency.** `frontend/package.json` and the lockfile don't change. No data-fetching library and no OpenAPI type generation.
- **Privacy.** Tests and docs use the synthetic health payload only. No outbound request leaves the machine: the only URL is relative.
- **No directory named `state`** (the root `.gitignore` ignores it).
- **Tests don't need the backend.** `fetch` is mocked in every test that renders Home.

## Proposed implementation

All paths are under `frontend/src/`.

### New files

| File | Purpose |
|---|---|
| `api/client.ts` | `ApiError` and `apiFetch` |
| `api/health.ts` | `Health` type and `getHealth` |
| `api/client.test.ts` | Client tests |
| `sections/Home.test.tsx` | Home's three states |

### Changed files

| File | Change |
|---|---|
| `sections/Home.tsx` | Fetch on load, render the three states |
| `styles.css` | `--color-attention` token and the status styles |
| `App.test.tsx` | Stub `fetch` so the existing tests never touch the network |
| `docs/design.md` | The "Attention (later)" row becomes the `--color-attention` token |

### `api/client.ts`

```ts
export class ApiError extends Error {
  readonly status: number;
  constructor(status: number) { /* message: `Request failed with status ${status}`, name: "ApiError" */ }
}

/** `path` starts with "/" and is relative to /api, e.g. "/health". */
export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T>
```

- Calls `fetch(`/api${path}`, init)`. If `!response.ok`, throws `new ApiError(response.status)`. Otherwise returns `(await response.json()) as T`.
- `init` is passed straight through. Home uses it for an `AbortSignal`; later epics use it for the method and body. Nothing else (headers, retries, timeouts, error body parsing) is added.
- A rejected `fetch` and a body that isn't valid JSON are not caught: they reach the caller as they are.

### `api/health.ts`

```ts
export interface Health { status: string; name: string; version: string; db_revision: string }
export function getHealth(signal?: AbortSignal): Promise<Health>   // apiFetch<Health>("/health", { signal })
```

### `sections/Home.tsx`

- State is a discriminated union: `{ kind: "loading" } | { kind: "connected"; health: Health } | { kind: "error"; status: number | null }`. `status` is the HTTP status from `ApiError`, or `null` for any other error.
- One `useEffect` with an empty dependency list creates an `AbortController`, calls `getHealth(controller.signal)`, sets the state when it settles, and aborts in its cleanup. After an abort, the result is ignored (check `controller.signal.aborted` before setting state). This keeps React StrictMode's double run in development (see `main.tsx`) and a quick section switch from setting state on an unmounted component or showing an abort as an error.
- Markup (text is written in normal case; no lower-casing here):

```tsx
<div className="card">
  <h1>Home</h1>
  <div role="status" className="status">
    {/* loading */   <p>Checking the backend…</p>}
    {/* connected */ <>
      <p className="status-line" data-state="connected">Connected</p>
      <dl className="status-details">
        <div><dt>Name</dt><dd>{health.name}</dd></div>
        <div><dt>Version</dt><dd>{health.version}</dd></div>
        <div><dt>Database revision</dt><dd>{health.db_revision}</dd></div>
      </dl>
    </>}
    {/* error */     <>
      <p className="status-line" data-state="error">Can't reach the backend</p>
      <p>{status === null ? "The request to /api/health got no answer." : `The request to /api/health failed with status ${status}.`}</p>
    </>}
  </div>
</div>
```

The exact wording may be tightened in execution, but the tests pin whatever is chosen, and the three states must stay told apart by words, not only by colour.

### `styles.css`

- Add `--color-attention: #f08a4b;` to `:root`, after `--color-highlight`.
- Add styles for `.status`, `.status-line` and `.status-details` (see Design notes). Colours and spacing come from tokens only; no raw values outside `:root`.

### Tests

`api/client.test.ts` (`fetch` replaced with `vi.stubGlobal("fetch", vi.fn())`, restored with `vi.unstubAllGlobals()` after each test):
- `apiFetch("/health")` calls `fetch` with the URL `/api/health` exactly (relative, no host).
- `init` (for example a signal) is passed to `fetch`.
- A 200 JSON response resolves to the parsed object.
- A 404 and a 500 each reject with an `ApiError` (`instanceof`) whose `status` is the response's.
- A rejected `fetch` (`new TypeError("Failed to fetch")`) rejects with that error, and it is not an `ApiError`.

Build responses with the real `Response` class (`new Response(JSON.stringify(body), { status })`), which Node 26 provides.

`sections/Home.test.tsx`:
- With a `fetch` that hasn't resolved yet, Home shows the heading "Home" and the loading text, and `fetch` was called once with `/api/health`.
- After it resolves with the synthetic payload `{ status: "ok", name: "MILES", version: "0.1.0", db_revision: "abc123def456" }`, Home shows "Connected", the name, the version and the revision, and the loading text is gone.
- When `fetch` rejects, Home shows the error state with the "no answer" wording.
- When `fetch` resolves with a 500, Home shows the error state with the status in the text.
- In each state the "Home" heading is still there and the status is inside the `role="status"` element.
- Unmounting before the request settles aborts it (the signal passed to `fetch` is aborted) and causes no state update warning.

`App.test.tsx`:
- Add a `beforeEach` that stubs `fetch` with a promise that never settles, and an `afterEach` that unstubs. Without this, every existing test that renders Home would make a real request from the test run. The existing assertions don't change.
- Add one test: with `fetch` resolving to the synthetic payload, opening `/` shows the version inside `main`. This covers O7's Home half through the whole frame.

### Alternatives considered and rejected

- **A data-fetching library (TanStack Query, SWR).** Ruled out by the issue: no new dependency.
- **Types generated from OpenAPI.** Ruled out by the issue; there is one response type.
- **`apiGet` only, with no `init`.** Home needs to pass an abort signal, and the scope says later epics' calls (which will include writes) go through this one wrapper. Passing `RequestInit` through costs one parameter and avoids a second wrapper later.
- **A `useApi`/`useHealth` hook.** One caller exists. A hook is an abstraction nobody asked for (rule 3).
- **Checking the response's shape at run time.** The contract is fixed in scope §3.5 and T5 has a backend test for it. Not asked for.
- **A "Try again" button.** Not in the issue. It would be a new control with design and keyboard work of its own. Reload does the job.
- **Error line in muted or main text, with no new token.** The error wouldn't stand out from the loading text at a glance, and the issue asks for a clear error. The guide already reserves Attention for warnings, so this is its intended first use.
- **Polling or re-checking the backend.** Not asked for; the issue says "on load".

## Acceptance criteria

- [ ] `api/client.ts` exports `apiFetch` and `ApiError`; requests go to a relative `/api/...` URL; a 2xx JSON response is returned typed; a non-2xx response throws `ApiError` with the status; a network failure surfaces as an error. Each is covered by a vitest test with `fetch` mocked.
- [ ] `api/health.ts` holds the hand-written `Health` type matching scope §3.5.
- [ ] Home shows loading first, then name, version and database revision from the mocked response (O7, Home half).
- [ ] Home shows a clear error state when `fetch` rejects and when it returns a non-2xx status (O7).
- [ ] Home still has the "Home" `h1` inside `.card`. The registry still holds only Home.
- [ ] No test makes a real network request; the existing `App.test.tsx` tests still pass unchanged apart from the `fetch` stub.
- [ ] `frontend/package.json` and `frontend/package-lock.json` are unchanged. No directory is named `state`. `fetch(` appears in `frontend/src` only in `api/client.ts` (tests aside).
- [ ] Styling uses tokens only: `git grep -nE -e '#[0-9a-fA-F]{3,8}\b' -e 'rgba?\(' -- frontend/src | grep -v -e '--color-'` prints nothing. No gradients, shadows, borders or icons.
- [ ] `docs/design.md` lists `--color-attention` as a token (no longer "later").
- [ ] Tests written and passing; `npm run check` passes locally (lint, typecheck, pytest, vitest, build) and CI is green.
- [ ] The PR description shows how the three states look (a screenshot of each, or failing that an exact description: text, colour token, font and size per line) and says the owner can refine them, as `docs/design.md` asks for a new screen's look.
- [ ] Permanent documentation is updated through the summary: `docs/TESTING_AND_EVALUATION.md` and `docs/TODO.md`, as listed under "Documentation changes" below.

## Design notes

### How the three states look

The card and heading are as today. The status sits under the heading, at the card's existing 16px gap. Everything is Geist.

| State | Line 1 | Below it |
|---|---|---|
| Loading | "Checking the backend…", muted, 16px | nothing |
| Connected | "Connected", `--color-highlight`, 16px | Three rows: a muted 15px label, then the value in main text at 16px |
| Error | "Can't reach the backend", `--color-attention`, 16px | One muted 16px sentence saying what happened |

- "Connected" in highlight follows the guide's "small highlight line in Geist" pattern. The guide's list of highlight uses doesn't name a status line, so this is flagged for the owner (see Assumptions).
- The three rows are a `dl`. Each `div` is a two-column grid: a fixed label column (wide enough for "Database revision", for example `12rem`) and the value. Rows are `--space-1` apart, and the block is `--space-2` below line 1. No dividers (that would need the "Line" token, which this screen doesn't need). Below about 500px the rows may stack label over value; the page must not scroll sideways. Values use `overflow-wrap: anywhere` so a long revision id can't widen the card.
- Values are Geist, not JetBrains Mono: the guide keeps mono for what the owner operates.
- `.card p` already sets muted text. The `.status-line[data-state]` rules are more specific and override it; `dt` is muted and `dd` is main text, with `margin: 0`.
- Contrast on the card (`#232527`): attention `#f08a4b` is about 6.2:1, highlight about 8:1, muted 6.06:1 (measured in PR #52), all above 4.5:1.
- Nothing animates. No spinner (it would be a decorative icon). On the owner's machine loading shows for a few milliseconds; the text is there for a slow start and for screen readers.

### Data shape

`GET /api/health` → `200` `{ "status": "ok", "name": "MILES", "version": "0.1.0", "db_revision": "<alembic head id>" }`. Test payloads use `db_revision: "abc123def456"`.

### Edge cases

- **Dev server with no backend (today's normal case).** Vite's proxy answers `/api/health` with 500 or 502, so Home shows the error state with that status. The browser console also logs the failed request; that is expected and not a bug.
- **2xx with a body that isn't JSON.** `response.json()` rejects; Home shows the "no answer" error. Acceptable: it can't happen against the real backend.
- **2xx JSON with fields missing.** Not checked; a missing field renders as empty. See the rejected alternative.
- **`status` other than `"ok"` on a 200.** The contract defines only `"ok"`. Home doesn't show or branch on `status`.
- **Unmount or StrictMode re-run while loading.** The request is aborted and its result ignored.
- **Trailing or missing slash in `path`.** Callers pass a path starting with `/`. The client doesn't normalise it.

### Seeing all three states by hand (no product code)

The worktree has no backend to start. The dev proxy targets `http://127.0.0.1:8765` (no `.env` in the worktree), so:

- **Error:** start the dev server as in `Local verification setup` with nothing listening on 8765, and open `/`.
- **Connected and loading:** run a throwaway stub on 8765, then reload `/`. Save this outside the repo (for example in a temp folder) as `stub.py` and don't commit it:

```python
import http.server, json, os, time

BODY = {
    "status": "ok",
    "name": "MILES",
    "version": "0.1.0",
    "db_revision": "abc123def456",
}


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        time.sleep(float(os.environ.get("STUB_DELAY", "0")))
        ok = self.path == "/api/health"
        data = json.dumps(BODY if ok else {"detail": "Not Found"}).encode()
        self.send_response(200 if ok else 404)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


http.server.ThreadingHTTPServer(("127.0.0.1", 8765), Handler).serve_forever()
```

  - Connected: `uv run python <path>/stub.py`, reload `/`.
  - Loading: `STUB_DELAY=5 uv run python <path>/stub.py`, reload `/`; the loading text shows for five seconds, then Connected.
  - Stop the stub afterwards (only the process you started), so later rows that expect nothing on 8765 still hold.

The summary's manual table should use these as its rows, plus a `human` row asking the owner whether the three states look right.

### Documentation changes (through the summary)

`docs/design.md` changes with the code in this PR (one table row). The rest is drafted by the summary stage:

`docs/TESTING_AND_EVALUATION.md`
- **New section** for this feature: the rows above (error, connected, loading), a contrast check of the new lines, a narrow-window check, and the owner's look check.
- **Section 3**, rows that describe Home with no backend:
  - "Dev server renders MILES": Home now shows the error state when no backend runs, and the console logs one failed `/api/health` request, so "No console errors" no longer holds as written.
  - "Backend down doesn't break the UI": say that the Home card shows the error state.
  - "Failing UI test fails `npm run test`": more than one test now asserts the "Home" heading, so the expected `1 failed` count and test name need re-checking.
- **Section 9**, rows that pin Home's old content:
  - "Home opens in the dark MILES frame": the text `Welcome to MILES.` is gone, and "No console errors" as above.
  - "The page has the right structure and loads nothing from the internet": still expected to pass (one `h1`, no images, one host); re-run it.
  - "Text and links have enough contrast": the expected string names `Welcome to MILES.`; re-measure with Home's new lines, and include `dt`/`dd` in the selector.
  - "The fonts load from MILES itself…": `main p` still exists in every state and is Geist; re-run it.
  - "Colours come only from the tokens, and nothing decorative crept in": its second `git grep` looks for `fetch\(` anywhere in `frontend/src` and will now match. Change it to allow only `frontend/src/api/client.ts` and test files, which also checks contract §3.12 item 4.
  - "The look suits the owner": add the three Home states.
- **Local verification setup**: unchanged (it already says `/api/...` returns 502 until a backend exists). Optionally mention the stub.

`docs/TODO.md`
- In the T6 (#25) item, drop the sentence "T11 (#30) keeps Home's heading and card." (done).
- Add: T12 (#31) docs cover the API client (`apiFetch`, `ApiError`, relative `/api` paths, one hand-written type per response).
- Add: Home has no "Try again" and doesn't re-check the backend; decide when the backend exists (T5/T7) whether it needs one.
- Add: the client doesn't check response shapes at run time and reads no error body; the first epic with a real error response decides both.
- Add: owner to confirm the look of the three Home states and the first use of `--color-attention`, if not confirmed on the PR.
- Add: T5 (#24) or T7 (#26) should re-run Home's connected row against the real backend.

## Assumptions

- ASSUMED: The client is one function, `apiFetch<T>(path, init?)`, that passes `RequestInit` through, with no per-method helpers (because the issue asks for "one small typed wrapper" that later calls go through, and Home needs to pass an abort signal).
- ASSUMED: `ApiError` carries only the HTTP status, not the response body (because the issue says "carrying the status" and scope §3.5 defines no error envelope).
- ASSUMED: A network failure is rethrown as the browser's own error, not wrapped in a second error class (because the issue says only that it "surfaces as an error").
- ASSUMED: The files live in `frontend/src/api/` (because later epics add one response type per feature area, and the folder keeps them beside the client; the name isn't `state`).
- ASSUMED: The error line uses a new `--color-attention` token with the guide's value `#f08a4b` (because the issue asks for a clear error, the guide reserves Attention for warnings, and tells us to add a "later" token when the first screen needs it). **Flag for review.**
- ASSUMED: "Connected" is shown in `--color-highlight` (because it matches the guide's "small highlight line" pattern, though the guide's list of highlight uses doesn't name a status line). **Flag for review.**
- ASSUMED: The status wording is "Checking the backend…", "Connected" and "Can't reach the backend", with labels "Name", "Version" and "Database revision" (because the issue names the three states and three fields but not the words). **Flag for review** with the look.
- ASSUMED: The owner reviews the three states on the PR, from screenshots or an exact description, and no separate mockup is made first (because pipeline mode can't ask, the screen is three lines of text in an approved card, and the guide allows a screenshot).
- ASSUMED: There is no "Try again" button, polling or automatic retry (because the issue says "on load" and rule 3 says build only what is stated; reload works from the keyboard).
- ASSUMED: The response's `status` field isn't shown and the response shape isn't checked at run time (because the issue lists name, version and database revision for the connected state, and the contract is fixed by scope §3.5).
- ASSUMED: The README isn't changed (because the issue puts docs in T12, #31); a TODO line hands the API client to T12.
- ASSUMED: `docs/design.md` is edited in this PR, one table row (because the token table must match `styles.css`, and rule 8 makes the guide the source for UI work).

## Open Questions

None blocking. For the owner on the PR: do the three states look right (wording, highlight for "Connected", the new attention colour for the error)?
