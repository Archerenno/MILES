# PR #153: Frontend foundations (error details and section sub-pages)

Issue #115 (epic #3, task T7). Plan: `plan/issue-115-frontend-foundations.md`. Reviewed in one round: approved, with no declined findings.

## 1. Criticality
Criticality: med

- Technical risk: med. It changes two shared parts of the UI that every later screen uses: the one function that calls the backend, and the navigation and routing. If either were wrong, the owner could see a wrong or missing error message, or the wrong section marked as current. Nothing is stored, sent or deleted, so reverting the PR would put everything right.
- Design decisions: low. No screen, wording or action changes. Both abilities stay unused until the Systems section arrives (§3).
- Considered higher: no
- Criteria resting only on testing-table rows: 8 ("`package.json` and the lockfile aren't in the diff")

## 2. What was built

### 2.1 The UI can now tell what went wrong

Until now, when the backend refused a request, the UI kept only the status number and threw the explanation away. It couldn't tell "someone changed this since you opened it" from "this is archived", and couldn't put a message beside the form field it belongs to.

A failed call now also carries a short machine-readable code, a sentence that can be shown to the owner, and, for invalid input, a list of problems with the location of each. This happens only when the answer has the MILES error shape the owner chose on 2026-12-18: `{detail: "<sentence>", code, errors?}`. For anything else (the web framework's own messages, a plain-text crash page, an empty or unreadable answer), those fields stay empty and the caller still gets the status. A screen can therefore rely on "there is a code" meaning "there is a sentence written for the owner".

If the list of problems is malformed, the whole list is dropped and the sentence and code are kept, so a partial list never looks complete. The code is in `frontend/src/api/client.ts` (`ApiError` and `apiFetch`).

### 2.2 A section can have pages below it

A section in the navigation could have only one address. The Systems section needs a page per system, such as `/systems/12`, and its link should stay highlighted there.

A section can now list extra pages below its own address. The app registers them, and the section's link stays current on all of them. Sections that list none, which today means Home, the only section, behave exactly as before. The format is in `frontend/src/sections/registry.ts`, with the routing in `App.tsx` and the link in `shell/Shell.tsx`.

### 2.3 Compared with the plan

The code matches the amended plan. The first version also read a second error shape, `{detail: {code, message}}`. The plan dropped it before the build, after the owner's decision, and a body in that shape now counts as unknown.

One thing is still owed: the plan's documentation changes (README, `docs/architecture.md`, `docs/TODO.md`). They are drafted in §6 for Finish & Cleanup to apply.

## 3. Design decisions

None that change how the product works today.

One small behaviour will show once a section has sub-pages: an unknown address below it (for example `/systems/12/nonsense`) shows "Page not found" with that section's link still highlighted. For sections without sub-pages, no link is highlighted, as now. The planner chose this as an `ASSUMED:`, because it follows from the issue's wording, and a test pins it.

## 4. Technical notes

1. **A failed call now finishes slightly later.** It used to fail as soon as the status arrived. Now it fails after the error body has been read. If a backend sent an error status and then stalled, the screen would keep showing its loading state until the connection ended. There is no timeout, which was already true for successful calls.
2. **A cancelled call can look like a backend error.** If a request is cancelled while its error body is being read, the caller gets an `ApiError`, not the browser's `AbortError`. A screen that only checks for `AbortError` could show an error for a request it cancelled itself. Callers should check `signal.aborted` first, as Home already does. §6.1 adds this to the README.
3. **Server text stays out of logs.** The error's `message` is still the fixed `Request failed with status <n>`. From each listed problem only `loc`, `msg` and `type` are copied, so the rejected input in the framework's default entries can't reach the UI this way.
4. **Two limits aren't checked by code.** Sub-pages on a section at `/` aren't supported, because its link would be highlighted everywhere. Duplicate paths aren't detected either. Both are documented only.
5. **Links with a trailing slash.** A section with sub-pages is also highlighted at `/section/`. One without still isn't (existing `docs/TODO.md` entry).
6. **No dependency on PR #149's code.** The tests use made-up answers. The shape read here matches the one PR #149's README describes, but the two haven't been run together.

## 5. Anything the human should check

1. **Merge order.** PR #149 is expected to merge first. The drafts in §6 are written on top of its version of the docs. If this PR goes first, the README's reference to the backend's **API errors** bullet points at nothing until #149 lands.
2. **Real backend and UI together.** No one has yet seen a real MILES error from PR #149 arrive in the UI. No screen triggers one today, so the first Systems page is the natural place to check it.
3. **Epic #17's plans (#93, #102)** were written for the dropped shape and need to follow the chosen one. Its task T17 shrinks to the JSON write helper, because `code` already exists here.

Already checked while writing this summary: all 41 frontend tests and the typecheck pass locally, and both CI jobs passed on `009263f`. The error-handling cases in rows 2 to 5 also gave the expected results when `client.ts` was run directly in Node, not yet in a browser.

## 6. Proposed doc changes

For Finish & Cleanup to apply, on top of PR #149's text.

### 6.1 `README.md`, "Frontend conventions"

Add after the **Dev proxy** bullet:

> - **API errors.** Call the backend only through `apiFetch`, which throws `ApiError` on a non-2xx status. `status` is always set. `code`, `detail` and `errors` are set only when the answer has the MILES error body (see **API errors** in the backend conventions above). Decide on `code`, show `detail`, and match `errors[].loc` to a field. When `code` is undefined, show your own wording. `message` never holds server text. The call rejects only after the error body is read, and cancelling during that read gives an `ApiError`, not an `AbortError`, so check `signal.aborted` before showing an error, as `Home.tsx` does.
> - **Sub-pages.** A section's optional `routes` in `frontend/src/sections/registry.ts` lists pages below its path, as `{ path, component }` with a relative path such as `":systemId"`. The section's link stays current on them, and on an unknown path below the section. A section at `/` can't have `routes`.

### 6.2 `docs/architecture.md`

Section registry paragraph: replace "Paths match exactly, so a section has no sub-pages yet. Duplicate ids or paths aren't detected." with:

> An optional `routes` list adds pages below the section's path (`{ path, component }`, with a relative path), and the section's link stays current on all paths below it. Without `routes`, the path matches exactly. A section at `/` can't have `routes`. Neither that nor duplicate ids or paths are detected.

API client paragraph: replace "A non-2xx status arrives as `ApiError`, which has a `status`." with:

> A non-2xx status arrives as `ApiError`, which always has a `status`. It also has `code`, `detail` and, when sent, `errors` if the answer has the MILES error body from `src/miles/api/errors.py`; for any other body they're undefined. Its `message` never holds server text.

### 6.3 `docs/TODO.md`

Replace three entries:

> - **Trailing slash on sections.** `/section/` opens the section but doesn't mark its link as current, because a section without `routes` uses `end` on its `NavLink`. A section with `routes` is marked. Decide how to handle it when the second section is added. (From PR #52.)

> - **Section registry limits.** Duplicate ids or paths aren't detected, and neither is `routes` on a section at `/`, whose link would then be current everywhere. (From PR #52 and PR #153.)

> - **The API client doesn't check response shapes.** On Home, a missing field shows as blank, but a `null` body would crash the page, because there is no error boundary. (From PR #76.)

The last one replaces the entry that starts "The API client doesn't check response shapes and drops error details", including the sentences PR #149 added to it about #109 and #115.

### 6.4 `docs/TESTING_AND_EVALUATION.md`

Add a section "Manual Frontend Foundations Testing (dev/test-only)" with the next free number, plus its Contents entry. Include the setup and rows 1 to 7 from §7, and leave out row 8, which only makes sense on this branch. No existing rows need replacing: sections 9 and 11 still describe Home, navigation and the not-found page correctly. The `Local verification setup` section doesn't change.

## 7. Manual testing for this branch

Start the app as described in `Local verification setup`, with no backend running. `cli` rows run in Git Bash from the worktree root.

Rows 2 to 5 need a helper, because no screen shows these error details yet. Open `/` and run this in the page (DevTools console or the browser tool's JavaScript runner). Run it again after any reload:

```js
window.__client = await import('/src/api/client.ts');
window.__realFetch = window.__realFetch ?? window.fetch;
window.__try = async (fakeFetch, init) => {
  window.fetch = fakeFetch;
  try {
    const e = await window.__client.apiFetch('/x', init).catch((r) => r);
    return JSON.stringify([e.name, e.status ?? null, e.message, e.code ?? null, e.detail ?? null, e.errors ?? null]);
  } finally {
    window.fetch = window.__realFetch;
  }
};
'ready'
```

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Home still reports a failed backend | Open `/` and wait for the status to settle | Under the heading `Home`: `Can't reach the backend` and `The request to /api/health failed with status 502.` The `home` link is highlighted | browser | ✅ auto: both lines shown under `Home`, `home` green and underlined, no uncaught errors, gif 153-row1-home-502.gif |
| 2 | A MILES error gives its code, sentence and problems, without the rejected input | After the helper, run in the page: `await window.__try(async () => new Response('{"detail":"Not valid.","code":"validation_failed","errors":[{"loc":["items",1,"id"],"msg":"Used twice.","type":"duplicate_id","input":"SECRET"}]}', { status: 422 }))` | Returns `["ApiError",422,"Request failed with status 422","validation_failed","Not valid.",[{"loc":["items",1,"id"],"msg":"Used twice.","type":"duplicate_id"}]]`. `SECRET` doesn't appear | browser | ✅ auto: returned exactly the expected string, no `SECRET`, gif 153-row2-miles-error.gif |
| 3 | Any other error body leaves the details empty and still gives the status | After the helper, run in the page: `(await Promise.resolve([['{"detail":"Not Found"}', 404], ['{"detail":{"code":"c","message":"m"}}', 400], ['Internal Server Error', 500], ['', 500]]).then(async (cases) => { const out = []; for (const [b, s] of cases) out.push(await window.__try(async () => new Response(b, { status: s }))); return out; })).join(' ; ')` | Returns `["ApiError",404,"Request failed with status 404",null,null,null] ; ["ApiError",400,"Request failed with status 400",null,null,null] ; ["ApiError",500,"Request failed with status 500",null,null,null] ; ["ApiError",500,"Request failed with status 500",null,null,null]` | browser | ✅ auto: returned exactly the expected four results, gif 153-row3-other-bodies.gif |
| 4 | A network failure is still the browser's own error | After the helper, run in the page: `await window.__try(async () => { throw new TypeError('Failed to fetch'); })` | Returns `["TypeError",null,"Failed to fetch",null,null,null]` | browser | ✅ auto: returned exactly the expected string, gif 153-row4-network-failure.gif |
| 5 | Cancelling while the error body is being read gives an `ApiError`, with the signal marked as aborted | After the helper, run in the page: `await (async () => { const c = new AbortController(); setTimeout(() => c.abort(), 200); const r = await window.__try(async (_u, { signal }) => new Response(new ReadableStream({ start(s) { signal.addEventListener('abort', () => s.error(signal.reason)); } }), { status: 409 }), { signal: c.signal }); return r + ' ' + c.signal.aborted; })()` | Returns `["ApiError",409,"Request failed with status 409",null,null,null] true` | browser | ✅ auto: returned exactly the expected string ending in `true`, gif 153-row5-cancel-mid-body.gif |
| 6 | Sub-pages open, and the section's link stays current on them (no real section has any yet) | `npm --prefix frontend run test -- src/App.test.tsx -t "sub-page" --reporter=verbose` | Three tests pass: `shows a section's sub-page and keeps the section's link current`, `shows a section with sub-pages at its own path`, and `shows not-found, with the link still current, for an unknown path below sub-pages`. None fail | cli | ✅ auto: the three named tests passed, 0 failed, 10 skipped by the filter |
| 7 | An unknown address still highlights no link | Open `/no-such-page/extra` | The heading is `Page not found`, inside the MILES frame. The `home` link is grey with no underline | browser | ✅ auto: `Page not found` inside the frame, `home` grey with no underline, no uncaught errors, gif 153-row7-not-found.gif |
| 8 | No dependency changed (this branch only) | `git fetch -q origin; git diff --exit-code --stat origin/main...HEAD -- frontend/package.json frontend/package-lock.json; echo "exit=$?"` | Prints only `exit=0` | cli | ✅ auto: printed only `exit=0` |

### Verification run
- Commit: f4ae2b7 · Date: 2026-12-18 · Result: PASS
- ✅ 8 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Recommendation

**Ready to merge?** Yes, once the table in §7 passes and the doc changes in §6 are applied at Finish, preferably after PR #149.

**Suggested further changes?** None on this branch.
