# PR #76: Home shows whether the backend is there

Issue #30, task T11 of epic #19. Plan: `plan/issue-30-api-client-home-status.md`. Review: approved in one round.

## 1. Criticality
Criticality: med

- Technical risk: med. This adds the shared module that every later screen will use to call the backend, and some acceptance criteria are checked only by rows in section 6. If the module were wrong, Home would show a wrong or missing status. Nothing is stored, sent outside the machine or deleted, so reverting the PR would put everything right.
- Design decisions: med. Home changes from a fixed greeting to a live status (§3.1), a contained change the owner will notice. The wording and colours (§3.2, §3.3) are small.
- Considered higher: high for design, because this is the first screen that shows live data. It didn't apply: the status line is a small part of Home, no core capability works for the first time, and the real backend route doesn't exist yet.
- Criteria resting only on testing-table rows: 4, 9, 12, 13

## 2. What was built

### 2.1 One way to call the backend

Until now nothing in the UI talked to the backend, and later features had no agreed way to do it. There is now one small function for it, `apiFetch` in `frontend/src/api/client.ts`. A screen gives it a path such as `/health`, and it asks the same machine that served the page for `/api/health` and returns the answer.

When something goes wrong, the calling screen can tell two cases apart. If the backend answered with an error, the screen gets an `ApiError` carrying the HTTP status. If there was no answer at all, it gets the browser's own error.

The health call and the shape of its answer are in `frontend/src/api/health.ts`, written by hand to match the epic's scope.

### 2.2 Home shows the backend's status

Home used to say "Welcome to MILES." whether or not anything was running behind it. It now asks the backend for its status each time it opens, and shows one of three states under the "Home" heading:

- **Loading:** "Checking the backend…" in grey.
- **Connected:** "Connected" in green, then the name, version and database revision.
- **Error:** "Can't reach the backend" in orange, then one grey sentence saying whether there was no answer or an error status.

If the owner leaves Home before the answer arrives, the request is cancelled. In a window up to 500px wide, each value moves under its label so that nothing scrolls sideways.

### 2.3 Compared with the plan

Built as planned, with two small differences:

- **`docs/design.md` isn't changed yet.** The plan put its one-row edit in this PR's code, but the pipeline changes permanent docs only at the merge stage. The edit is drafted in §7.1. Until then, the guide still calls the orange "later" although the stylesheet has it.
- **The plan's Python sample was reformatted**, because `npm run check` also checks code samples in Markdown.

## 3. Design decisions

### 3.1 Home reports on the backend instead of greeting the owner

- **Component:** Home, the first screen. It is core, but still nearly empty.
- **Before:** a fixed line, "Welcome to MILES."
- **After:** a live status each time Home opens. It doesn't update by itself afterwards, and there is no "Try again" button. Reloading the page (`F5`) checks again.
- **Who chose:** the issue asked for the three states. The planner left out the button and repeated checking (ASSUMED), because the issue says only "on load".

### 3.2 Orange is used for the first time

- **Component:** the visual style shared by all screens.
- **Before:** the design guide reserved an orange for warnings, but no screen used it.
- **After:** "Can't reach the backend" is orange (`--color-attention`, `#f08a4b`).
- **Alternative:** grey or white text, which would look too much like the loading line.
- **Who chose:** the planner (ASSUMED, flagged for the owner).

### 3.3 "Connected" is green, and the wording

- **Component:** Home's status text.
- **What the owner sees:** "Connected" uses the same green as the current section's link. The guide's list of uses for green doesn't mention a status line.
- **Who chose:** the planner chose the green and all the wording (ASSUMED, flagged for the owner).

## 4. Technical notes

- **The backend route isn't there yet (#24).** Automated tests use invented answers, and the manual rows use a throwaway stand-in. If the real route answered in a different shape, Home would show blank values, because the shape isn't checked when the answer arrives. The TODO in §7.3 asks for a check against the real backend.
- **An error is the normal state for now.** With no backend, the dev server answers 502. Home shows the error state, and the browser console logs one failed request. That is expected.
- **Two requests appear in development.** React's StrictMode starts each screen twice there, so the network list shows one cancelled `/api/health` request beside the real one. The built app sends one.
- **Some error wording is loose** (reviewer notes 2 and 3). "Can't reach the backend" also heads the case where the backend did answer, but with an error. An answer that succeeds but isn't JSON is reported as "got no answer". The owner could be pointed at the wrong cause, but still sees that something is wrong.
- **One test gap** (reviewer note 1). The tests prove that leaving Home cancels the request, but not that a late result is ignored. If that broke, a false error could flash up in development only.
- **No new dependencies, settings or environment variables.**

## 5. What the human should check

- **The look of the three states** (row 14): the wording, the green "Connected" and the orange error. All three are easy to change later.
- **Not checked by anyone:** Home against the real backend, because the route doesn't exist yet. Whether a screen reader speaks each change was not tried either. Only the markup for it was checked.

## 6. Manual testing for this branch

### 6.1 Before the rows

Start the app as described in `Local verification setup`. Run everything in Git Bash from the worktree root.

Some rows need a stand-in backend, called the stub. Create it once, outside the repo:

```bash
cat > "$TEMP/miles-stub.py" <<'EOF'
import http.server, json, sys, threading, time

DELAY = float(sys.argv[1]) if len(sys.argv) > 1 else 0
HEALTH = {"status": "ok", "name": "MILES", "version": "0.1.0", "db_revision": "abc123def456"}

class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/api/health":
            time.sleep(DELAY)
            self.reply(200, HEALTH)
        elif self.path == "/stop":
            self.reply(200, {"stub": "stopped"})
            threading.Thread(target=self.server.shutdown).start()
        else:
            self.reply(404, {"detail": "Not Found"})

    def reply(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

http.server.ThreadingHTTPServer(("127.0.0.1", 8765), Handler).serve_forever()
EOF
```

- **Start the stub:** `uv run python "$TEMP/miles-stub.py"`, in the background or a second terminal. It's ready when `curl -s http://127.0.0.1:8765/` prints `{"detail": "Not Found"}`.
- **Start the slow stub:** `uv run python "$TEMP/miles-stub.py" 5`. It waits 5 seconds before each health answer.
- **Stop either one:** `curl -s http://127.0.0.1:8765/stop` prints `{"stub": "stopped"}`, and the process ends by itself.
- **Ignore** a `ConnectionAbortedError` traceback in the stub's own output. It comes from the cancelled request described below.

Run the rows in order. Rows 1 to 7 need nothing listening on port 8765.

"Run in the page" means the DevTools console or the browser tool's JavaScript runner. Keep the leading `await` where there is one, because the browser tool doesn't wait for promises.

**Expected in the console and network list:**

- With the stub off, each time Home opens, the console logs one `Failed to load resource` error with status 502 for `/api/health`. This is not a failure.
- In every state, one cancelled `/api/health` request beside the finished one is normal.
- A browser that hasn't visited the app before may also log a 404 for `/favicon.ico`. This isn't from this branch.

### 6.2 Rows

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Home opens in the dark MILES frame | Stub off. Open `/` | The tab title is `MILES`. The page is dark charcoal. Along the top are `miles` in bold monospace followed by a solid green block, then `home` in pale green with a green underline. Below, a slightly lighter rounded card fills the rest of the window and holds the heading `Home` in wide, thin letters, with a status under it. `Welcome to MILES.` is not on the page. The only console errors are those listed as expected in 6.1 | browser | ✅ auto: frame, card, title and heading as described, no `Welcome to MILES.`, only the expected 502 and favicon 404 in the console, gif pr76-row1-home-frame.gif |
| 2 | Home shows a clear error when the backend isn't running | Stub off. Open `/` | Under `Home`: `Can't reach the backend` in orange, then `The request to /api/health failed with status 502.` in grey. No `Connected`, and no `Checking the backend…`. The console logs the 502 for `/api/health` | browser | ✅ auto: orange error and grey 502 sentence only, console logged the 502, gif pr76-row2-backend-error.gif |
| 3 | Home says so when there is no answer at all | Open `/no-such-page`, then run in the page: `await (async () => { window.fetch = () => Promise.reject(new TypeError('Failed to fetch')); [...document.querySelectorAll('nav a')].find(a => a.textContent === 'Home').click(); await new Promise(r => setTimeout(r, 500)); return [...document.querySelectorAll('main h1, main p')].map(e => e.textContent).join(' ; '); })()`. Reload the page afterwards to undo the change | Returns `Home ; Can't reach the backend ; The request to /api/health got no answer.` | browser | ✅ auto: returned exactly the expected text, no uncaught errors, gif pr76-row3-no-answer.gif |
| 4 | The page has the right structure and loads nothing from the internet | Stub off. Open `/`, then run in the page: `[document.querySelectorAll('header').length, document.querySelectorAll('main').length, document.querySelectorAll('h1').length, document.querySelectorAll('nav ul > li > a[href]').length, document.querySelectorAll('img,svg').length, document.querySelector('.wordmark').textContent, [...new Set(performance.getEntriesByType('resource').map(r => new URL(r.name).host))].join()].join(' ; ')` | Returns `1 ; 1 ; 1 ; 1 ; 0 ; MILES ; localhost:5173` | browser | ✅ auto: returned `1 ; 1 ; 1 ; 1 ; 0 ; MILES ; localhost:5173`, gif pr76-row4-structure.gif |
| 5 | Text and links have enough contrast | Stub off. Open `/` and run in the page: `(()=>{const p=c=>c.match(/[\d.]+/g).map(Number);const L=c=>{const[r,g,b]=p(c).map(v=>(v/=255)<=.04045?v/12.92:((v+.055)/1.055)**2.4);return .2126*r+.7152*g+.0722*b};const bg=e=>{for(;e;e=e.parentElement){const c=getComputedStyle(e).backgroundColor;if(p(c)[3]!==0)return c}return 'rgb(255,255,255)'};return [...document.querySelectorAll('header p, nav a, main h1, main p, main dt, main dd')].map(e=>{const a=L(getComputedStyle(e).color),b=L(bg(e));return e.textContent+' '+((Math.max(a,b)+.05)/(Math.min(a,b)+.05)).toFixed(2)}).join(' ; ')})()`. Then open `/no-such-page` and run it again | On `/`: `MILES 14.55 ; Home 8.63 ; Home 12.99 ; Can't reach the backend 6.18 ; The request to /api/health failed with status 502. 6.06`. On `/no-such-page`: `MILES 14.55 ; Home 6.79 ; Page not found 12.99 ; There is nothing at this address. 6.06` | browser | ✅ auto: all ratios on both pages identical to expected, gif pr76-row5-contrast.gif |
| 6 | The fonts load from MILES itself, and each is used where it should be | Open `/`, then run in the page: `await document.fonts.ready.then(() => [...document.fonts].filter(f => f.status === 'loaded').map(f => f.family.replace(/["']/g, '') + ' ' + f.weight).sort().join(' ; '))`. Then run: `['.wordmark', 'nav a', 'h1', 'main p'].map(s => getComputedStyle(document.querySelector(s)).fontFamily.split(',')[0].replace(/["']/g, '')).join(' ; ')` | The first returns `Geist 400 ; JetBrains Mono 400 ; JetBrains Mono 700 ; Michroma 400`. The second returns `JetBrains Mono ; JetBrains Mono ; Michroma ; Geist` | browser | ✅ auto: both results identical to expected, gif pr76-row6-fonts.gif |
| 7 | Links are easy to hit, and a narrow window doesn't scroll sideways | Open `/`, then run in the page: `await (async () => { const f = document.createElement('iframe'); f.style.cssText = 'position:fixed;border:0;width:500px;height:800px'; f.src = '/'; document.body.append(f); await new Promise(r => f.onload = r); await new Promise(r => setTimeout(r, 1000)); const d = f.contentDocument; const out = [d.documentElement.scrollWidth, d.querySelector('nav a').getBoundingClientRect().height >= 44].join(' ; '); f.remove(); return out; })()` | Returns `500 ; true` | browser | ✅ auto: returned `500 ; true`, gif pr76-row7-narrow-links.gif |
| 8 | Home shows the backend's details, and a reload recovers from an error | Stub off. Open `/` and see the error state. Start the stub (no delay), wait until it's ready, then reload the page | After the reload, under `Home`: `Connected` in green, then three rows with a grey label on the left and a near-white value on the right: `Name` `MILES`, `Version` `0.1.0`, `Database revision` `abc123def456`. The orange error is gone, and the reload adds no console error for `/api/health` | browser | ✅ auto: error state, then after reload green `Connected` and the three rows, `/api/health` 200, no console error for it, gif pr76-row8-connected.gif |
| 9 | The connected state uses the guide's colours, sizes and font, inside the card | Stub running (no delay). Open `/`, then run in the page: `[document.querySelector('main .card h1').textContent, ...[...document.querySelectorAll('main .card p, main .card dt, main .card dd')].map(e => { const s = getComputedStyle(e); return [e.textContent, s.color, s.fontSize, s.fontFamily.split(',')[0].replace(/["']/g, '')].join(' '); })].join(' ; ')`. Then run the code from row 5 | The first returns `Home ; Connected rgb(140, 196, 160) 16px Geist ; Name rgb(160, 163, 165) 15px Geist ; MILES rgb(236, 236, 232) 16px Geist ; Version rgb(160, 163, 165) 15px Geist ; 0.1.0 rgb(236, 236, 232) 16px Geist ; Database revision rgb(160, 163, 165) 15px Geist ; abc123def456 rgb(236, 236, 232) 16px Geist`. The second returns `MILES 14.55 ; Home 8.63 ; Home 12.99 ; Connected 7.70 ; Name 6.06 ; MILES 12.99 ; Version 6.06 ; 0.1.0 12.99 ; Database revision 6.06 ; abc123def456 12.99` | browser | ✅ auto: both results identical to expected, gif pr76-row9-connected-style.gif |
| 10 | In a narrow window the values move under their labels | Stub running (no delay). Open `/`, then run in the page: `await (async () => { const out = []; for (const w of [360, 500, 501]) { const f = document.createElement('iframe'); f.style.cssText = 'position:fixed;border:0;height:800px;width:' + w + 'px'; f.src = '/'; document.body.append(f); await new Promise(r => f.onload = r); await new Promise(r => setTimeout(r, 1500)); const d = f.contentDocument; const under = d.querySelector('dd').getBoundingClientRect().top >= d.querySelector('dt').getBoundingClientRect().bottom; out.push(d.documentElement.scrollWidth + ' ' + (under ? 'under' : 'beside')); f.remove(); } return out.join(' ; '); })()` | Returns `360 under ; 500 under ; 501 beside` | browser | ✅ auto: returned `360 under ; 500 under ; 501 beside`, gif pr76-row10-narrow-values.gif |
| 11 | Home shows a loading text until the answer arrives | Stop the stub and start the slow stub. Open `/no-such-page`, then run in the page (it takes about 5 seconds): `await (async () => { [...document.querySelectorAll('nav a')].find(a => a.textContent === 'Home').click(); await new Promise(r => setTimeout(r, 300)); const box = document.querySelector('main [role=status]'); const first = box.textContent; for (let i = 0; i < 100 && box.textContent === first; i++) await new Promise(r => setTimeout(r, 100)); return [first, box.querySelector('p').textContent, box === document.querySelector('main [role=status]')].join(' ; '); })()`. Afterwards, stop the stub | Returns `Checking the backend… ; Connected ; true`. The `true` means the status area stayed in place, which screen readers need in order to announce the change. Stopping the stub prints `{"stub": "stopped"}` | browser | ✅ auto: returned `Checking the backend… ; Connected ; true`, stub stopped as described, gif pr76-row11-loading.gif |
| 12 | Colours come only from the tokens, nothing decorative crept in, and only the API client calls the backend | Run this, typing each `\|` as a plain pipe: `git grep -nE -e '#[0-9a-fA-F]{3,8}\b' -e 'rgba?\(' -e 'hsla?\(' -- frontend/src \| grep -v -e '--color-'; git grep -nE -e 'gradient' -e 'shadow' -e 'prefers-color-scheme' -e 'url\(' -- frontend/src; git grep -lE -e 'fetch\(' -- frontend/src ':!*.test.ts' ':!*.test.tsx'; echo done` | Prints exactly two lines: `frontend/src/api/client.ts` and `done` | cli | ✅ auto: printed exactly those two lines |
| 13 | No dependency changed, and no folder is named `state` | `git diff --stat origin/main...HEAD -- frontend/package.json frontend/package-lock.json; git ls-files '*/state/*' 'state/*'; echo done` | Prints only `done` | cli | ✅ auto: printed only `done` |
| 14 | The three states suit the owner | At your usual window size, open `/` with the stub off (error), with the stub running (connected), and with the slow stub running (loading, for 5 seconds). Stop the stub afterwards | You're happy with the wording, the green `Connected`, the orange error and the spacing | human | 👤 human |

### Verification run
- Commit: 4935408 · Date: 2026-12-14 · Result: PASS
- ✅ 13 · ❌ 0 · 👤 1 (of which 0 were automatable rows that could not run)
- The Chrome extension doesn't list "Failed to load resource" entries, so the console parts of rows 1, 2 and 8 were checked on the same pages in a separate headless Chrome.

### 6.3 How the rows fit the permanent record

- **Rows 1, 5, 6, 7 and 12 replace** the section 9 rows with the same (or, for row 12, a similar) name. §7.2 gives the details.
- **Row 4 is an existing section 9 row**, unchanged and re-run because Home's content changed.
- **Rows 2, 3, 8, 9, 10, 11 and 14 are new**, for a new section 10.
- **Row 13 is for this branch only** and isn't kept.

The section 3 row "Failing UI test fails `npm run test`" also changes. It needs a deliberate edit to the source, so it isn't in the table. It was run while drafting this summary, on a copy outside the repo, with the frontend tests only. The result is in §7.2.

## 7. Proposed doc changes

### 7.1 `docs/design.md`

Delete the row `| Attention (later) | ... |` and add this one directly under the `--color-highlight` row:

```markdown
| `--color-attention` | `#f08a4b` | Warnings and debt only, never decoration |
```

### 7.2 `docs/TESTING_AND_EVALUATION.md`

**Local verification setup.** In the paragraph that starts "This starts only the UI dev server", after "Until one exists, `/api/...` requests return 502", add:

> , so Home shows its error state and the console logs one failed `/api/health` request each time it opens. That is expected. Section 10 has a throwaway stub that stands in for the backend.

**Contents.** Add:

```markdown
10. [Manual Backend Status Testing (dev/test-only)](#10-manual-backend-status-testing-devtest-only)
```

**Section 3**, three rows:

| Row | Change |
|---|---|
| Dev server renders MILES | In "Expected output", replace `No console errors` with: With no backend running, the card shows `Can't reach the backend`, and the only console error is the 502 for `/api/health` (a first visit may also log a 404 for `/favicon.ico`) |
| Backend down doesn't break the UI | In "Expected output", replace `The page still renders the Home card.` with: The page still renders the Home card, which shows `Can't reach the backend` and `The request to /api/health failed with status 502.` |
| Failing UI test fails `npm run test` | In "Expected output", replace the part from `then vitest reports` up to `the main area` (with its closing backtick) with: then vitest reports `4 failed`: `renders the MILES frame with Home in the navigation and the main area` in `App.test.tsx`, and the loading, no-answer and error-status tests in `Home.test.tsx` |

**Section 9.**

- In the intro, after "(PR #52, issue #29)", add: "Home's backend status is in section 10 (PR #76, issue #30). Unless a row says otherwise, run these with no backend and no stub. Each time Home opens, the console then logs one 502 for `/api/health`, which is expected."
- At the end of the paragraph that explains "run in the page", add: "Keep the leading `await` where there is one, because the browser tool doesn't wait for promises."

| Row | Change |
|---|---|
| Home opens in the dark MILES frame | Replace with row 1. Change "those listed as expected in 6.1" to "the 502 for `/api/health` and, on a first visit, a 404 for `/favicon.ico`" |
| Text and links have enough contrast | Replace with row 5. The code now also measures `main dt` and `main dd`, and the expected text has the error state instead of `Welcome to MILES. 6.06` |
| The fonts load from MILES itself… | Replace with row 6. Only the leading `await` is new |
| Links are easy to hit… | Replace with row 7. Only the leading `await` is new |
| Colours come only from the tokens… | Replace with row 12. The old command expected no `fetch(` anywhere in `frontend/src`. The new one allows it in `api/client.ts` and in tests only |
| The look suits the owner | No change. Home's three states have their own row in section 10 |

**New section 10**, at the end of the file, titled `## 10. Manual Backend Status Testing (dev/test-only)`:

- Intro: "Covers the API client and the three states of Home's backend status (PR #76, issue #30). Automated tests use invented answers and don't load the stylesheet, so the dev proxy, colours and layout are checked only here. The stub stands in for the backend until T5 (#24) and T7 (#26) add the real one."
- Then the text of §6.1, with "Rows 1 to 7 need nothing listening on port 8765" changed to "Where a row says the stub is off, nothing may listen on port 8765".
- Then rows 2, 3, 8, 9, 10, 11 and 14, without the `#` and `Verified` columns. In row 9, change "the code from row 5" to "the code from section 9's contrast row".

### 7.3 `docs/TODO.md`

All under "Core platform (ML-01)".

Edit the T6 (#25) item: delete its sentence "T11 (#30) keeps Home's heading and card.", which is done.

Add:

```markdown
- **T12 (#31) docs:** cover the API client. Every backend call goes through `apiFetch` in `frontend/src/api/client.ts` with a path relative to `/api`, an error status arrives as `ApiError`, and each response has one hand-written type. (From PR #76.)
- **T5 (#24) or T7 (#26): check Home against the real backend.** Home has only been tested with invented answers. Re-run the connected row in section 10 of `docs/TESTING_AND_EVALUATION.md` without the stub. (From PR #76.)
- **Home checks the backend only when it opens.** There is no "Try again" button and no repeated check; reloading the page does it. Decide whether it needs either once the backend exists (T5/T7). (From PR #76.)
- **The API client doesn't check response shapes and drops error details.** A missing field shows as blank, and `ApiError` has only the status. Decide both in the first epic whose backend returns real error messages. (From PR #76.)
- **Home's error wording is loose in two cases.** "Can't reach the backend" also appears when the backend answered with an error status, and a successful answer that isn't JSON is reported as "got no answer". Tidy it if the wording is revised. (From PR #76's review.)
- **Test gap: a cancelled health request.** `Home.test.tsx` proves the request is cancelled when Home closes, but not that its late result is ignored. Rendering Home in `StrictMode` would cover it. (From PR #76's review.)
- **Owner to confirm the look of Home's three states**, if not already done: the wording, the green "Connected" and the first use of orange (`--color-attention`). If the green stays, add status lines to the uses of `--color-highlight` in `docs/design.md`. (From PR #76.)
```

### 7.4 No change

The README stays as it is. The epic's docs task, T12 (#31), covers the API client there.

## 8. Ready to merge? / Suggested further changes?

**Ready to merge** once the browser and cli rows pass. No changes are needed first. The loose error wording and the test gap (§4) are small enough to leave in the TODO list, and the look can be refined at any time.
