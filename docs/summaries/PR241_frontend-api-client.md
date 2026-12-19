# PR #241: a shared way for the UI to send changes to the backend

Issue #102, task T17 of epic #17 (MILES chat core). Branch `feat/issue-102-frontend-api-client`, reviewed at bb4d547: approved in one round. Plan: `plan/issue-102-frontend-api-client.md`.

## 1. Criticality
Criticality: low

- Technical risk: low. The PR adds one small function that no screen uses yet, and changes no existing code path. If it were wrong, a later screen's save or send would fail or be refused. Nothing is stored or sent today, so reverting the PR would put things right completely. Every acceptance criterion has an automated test or is visible in the diff.
- Design decisions: low. Users experience nothing new (§3).
- Considered higher: med, because the function sits in the API client that every screen shares. It didn't apply: the change only adds to that file, and reads behave exactly as before.
- Criteria resting only on testing-table rows: none

## 2. What was built

### 2.1 The problem and the result

Until now the UI only read from the backend. The Chat section will also send messages, retry them, delete conversations and answer questions. Each of those requests has to say what kind of change it is, turn its data into JSON and label it as JSON. Repeating that in every screen invites a mistake in one of them.

There is now one shared function for this, `apiWrite` in `frontend/src/api/client.ts`. A screen says which kind of change it wants, where, and with what data. The function prepares the request and hands it to `apiFetch`, the existing way to call the backend. Failures therefore look the same for a change as for a read: a refusal arrives with its status and MILES error code, and a lost connection arrives as the browser's own error.

If no data is given, as when deleting something, none is sent. Values such as `null`, `0`, `false` and empty text count as data and are sent. A screen can still cancel a request or add headers of its own.

### 2.2 Compared with the plan

Built as planned, with no divergence. Error codes, the other half of the original task, had already arrived with #115. The README's "Frontend conventions" and the "API client" part of `docs/architecture.md` are updated on this branch.

## 3. Design decisions

None. No screen, wording, action or default changes.

## 4. Technical notes

### 4.1 Choices

- **One function for all four kinds of change**, instead of one each, because four would be almost identical. The name and shape are the planner's (`ASSUMED:`), since the issue asked only for "a small helper".
- **The JSON label always wins when there is data**, even if a caller sets another `Content-Type`, because the data is always JSON. Otherwise the backend could refuse a correct request. (`ASSUMED:`)
- **Every answer must be JSON.** A backend route that answers a change with an empty `204` would look like a failure in the UI although the change was made. The chat routes are planned to answer with a small JSON body, and the README states the rule. (`ASSUMED:`)

### 4.2 Reviewer's notes, none blocking

- **Header forms.** The committed tests pass a caller's headers only as a plain object. A `Headers` object, a list of pairs, and leaving the caller's own headers unchanged have no automated test. The reviewer checked all three by hand and they work. No `docs/TODO.md` entry is proposed: no caller passes headers today, and testing row 3 keeps the check on record.
- **A caller's own `Content-Type` with no data.** It's still sent. This fits requirement 4 (caller headers pass through), while requirement 3 read literally says none is sent. The function itself never adds one, and no caller does this, so nothing needs to change.

## 5. Before merging

- Nothing needs a human decision.
- `main` has moved since the branch was built (PR #240). A trial merge is clean. CI passed on bb4d547, not on the merged result.

## 6. Proposed doc changes

- **`docs/TESTING_AND_EVALUATION.md`**: add to the existing section "Manual Frontend Foundations Testing" (21 today), which already covers this file's errors. No new section or Contents entry is needed. PRs #126, #99 and #100 also draft sections there, so find it by title at merge.
  - In its introduction, change "(PR #153, issue #115)" to "(PR #153, issue #115), and JSON writes (PR #241, issue #102)".
  - Add the write helper from §7 and its rows, without the Verified column, after the existing ones. No existing row is replaced.
- **`docs/TODO.md`**: no change.
- **`README.md` and `docs/architecture.md`**: already updated on this branch.

## 7. Manual testing for this branch

Start the app as in "Local verification setup" in `docs/TESTING_AND_EVALUATION.md`, with no backend running. No screen uses the function yet, so the rows call it through a write helper. Open `/` and run this in the page (DevTools console or the browser tool's JavaScript runner). Run it again after any reload. Nothing reaches a backend: the helper replaces the browser's request function during each call.

```js
window.__client = await import('/src/api/client.ts');
window.__realFetch = window.__realFetch ?? window.fetch;
window.__write = async (args, fakeFetch = async () => new Response('{"id":7}')) => {
  let sent = null;
  window.fetch = async (url, init) => {
    sent = [url, init.method, init.body ?? null, new Headers(init.headers).get('Content-Type'), new Headers(init.headers).get('X-Sample')];
    return fakeFetch();
  };
  try {
    const r = await window.__client.apiWrite(...args).catch((e) => [e.name, e.status ?? null, e.code ?? null, e.message]);
    return JSON.stringify([sent, r]);
  } finally {
    window.fetch = window.__realFetch;
  }
};
'ready'
```

Each result lists what was sent (address, method, body, `Content-Type`, `X-Sample` header), then what came back.

| Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|
| Each write method sends the method, the JSON body and `Content-Type`, and returns the answer | After the write helper, run in the page: `(await ['POST', 'PUT', 'PATCH', 'DELETE'].reduce(async (out, m) => [...(await out), await window.__write([m, '/things', { name: 'Sample' }])], [])).join(' ; ')` | Returns `[["/api/things","POST","{\"name\":\"Sample\"}","application/json",null],{"id":7}] ; [["/api/things","PUT","{\"name\":\"Sample\"}","application/json",null],{"id":7}] ; [["/api/things","PATCH","{\"name\":\"Sample\"}","application/json",null],{"id":7}] ; [["/api/things","DELETE","{\"name\":\"Sample\"}","application/json",null],{"id":7}]` | browser | ✅ auto: all four methods returned exactly the expected string, 0 console errors, gif pr241-row1-write-methods.gif |
| With no body, no body and no `Content-Type` are sent | After the write helper, run in the page: `await window.__write(['DELETE', '/things/7'])` | Returns `[["/api/things/7","DELETE",null,null,null],{"id":7}]` | browser | ✅ auto: returned exactly the expected string, with no body and no Content-Type, 0 console errors, gif pr241-row2-no-body.gif |
| A caller's headers are passed on as a `Headers` object or a list of pairs, the JSON `Content-Type` wins, and the caller's own object isn't changed | After the write helper, run in the page: `await (async () => { const h = new Headers({ 'Content-Type': 'text/plain', 'X-Sample': 'yes' }); const a = await window.__write(['POST', '/things', {}, { headers: h }]); const b = await window.__write(['POST', '/things', {}, { headers: [['content-type', 'text/plain'], ['X-Sample', 'yes']] }]); return [a, b, h.get('Content-Type')].join(' ; '); })()` | Returns `[["/api/things","POST","{}","application/json","yes"],{"id":7}] ; [["/api/things","POST","{}","application/json","yes"],{"id":7}] ; text/plain` | browser | ✅ auto: returned exactly the expected string, caller's object still text/plain, 0 console errors, gif pr241-row3-caller-headers.gif |
| A refused write gives the status and the MILES error code | After the write helper, run in the page: `await window.__write(['POST', '/things', {}], async () => new Response('{"detail":"Synthetic sentence.","code":"some_code"}', { status: 409 }))` | Returns `[["/api/things","POST","{}","application/json",null],["ApiError",409,"some_code","Request failed with status 409"]]` | browser | ✅ auto: returned exactly the expected string, ApiError 409 some_code, 0 console errors, gif pr241-row4-refused-write.gif |
| A network failure on a write is still the browser's own error | After the write helper, run in the page: `await window.__write(['POST', '/things', {}], async () => { throw new TypeError('Failed to fetch'); })` | Returns `[["/api/things","POST","{}","application/json",null],["TypeError",null,null,"Failed to fetch"]]` | browser | ✅ auto: returned exactly the expected string, TypeError "Failed to fetch", 0 console errors, gif pr241-row5-network-failure.gif |

### Verification run
- Commit: 0131fde · Date: 2026-12-19 · Result: PASS
- ✅ 5 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)
- The GIFs show only the static Home page, since the rows have no visible effect. The evidence is the returned strings, which matched the table character for character.

## 8. Recommendation

Ready to merge once Verify has passed the rows in §7. No further changes suggested.
