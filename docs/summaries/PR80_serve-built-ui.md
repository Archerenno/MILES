# PR #80: The backend serves the UI

Issue #25, task T6 of epic #19. Plan: `plan/issue-25-serve-built-ui.md`. Review: approved in one round.

## 1. Criticality
Criticality: med

- Technical risk: med. It adds an address rule to the one app that every later feature and the desktop window use, and it reads files named by a web address. If it were wrong, MILES could show a blank window, hide an API error behind a web page, or hand out a file from outside the build folder. It stores nothing and changes no data, so reverting the PR would put everything right.
- Design decisions: low. The owner sees no difference until T7 (#26) adds a way to start the backend (§3).
- Considered higher: high for privacy, because a mistake in the file checks could expose personal files. It didn't apply: nothing can start the backend yet, the files would be readable only on this computer, and no personal data would reach a public repo, a log or an outside service. The checks also have many automated tests (§2.4).
- Criteria resting only on testing-table rows: 1 to 17, because one criterion is that these rows pass on Windows. Automated tests also cover most of what they check. Only rows 6 and 7 (the real UI in a real browser) and 16 (the full check on Windows) have no automated equivalent.

## 2. What was built

### 2.1 One address for the UI and the API

Until now, the UI could be seen only through the development server, and the backend answered only under `/api`. The desktop window and an ordinary browser tab had no page to open. Now the backend also serves the built UI, the files that `npm run build` writes to `frontend/dist`. The page and the API it calls come from the same address.

Opening or reloading any address that isn't a file, such as a section of MILES, returns the UI's main page. The UI then works out what to show. Without this, reloading a section would give "Not Found".

The code is in `src/miles/api/ui.py`, and `create_app` adds it after all API addresses.

### 2.2 A clear page when the UI hasn't been built

On a fresh checkout there is nothing to serve. Instead of an error, MILES shows a page in its own style that says the UI isn't built, gives the command `npm run build`, and says to reload afterwards. The backend and its API work normally in the meantime.

Whether the UI is built is checked on each request, so building it needs only a reload, not a restart. The page uses the computer's own fonts and loads nothing, because MILES's fonts and styles are part of the missing build.

### 2.3 The API's answers don't change

An unknown address under `/api` still gets a JSON "Not Found", with or without a build, even if the build contains a file with that name. Otherwise a typing mistake in later code could look like a successful answer that contains a web page. FastAPI's own pages, such as `/docs`, also still work.

### 2.4 Only files from the build can be read

A web address could try to climb out of the build folder, for example with `..`, a drive letter or a link. Suspicious addresses are refused before the disk is touched. This matters on Windows, where only looking up a network path can contact another computer. Anything left must really be inside the build folder.

### 2.5 Updates show up straight away

The browser checks the main page for changes on each load, so a new build appears after a reload. The scripts, styles and fonts in `/assets/` have names that change with their content, so the browser keeps them for a year. If an old tab asks for a file from an earlier build, it gets "Not Found" rather than a web page in place of a script.

### 2.6 Compared with the plan

Built as planned, with three small differences:

- **A main page that is a link to somewhere else counts as "not built".** The plan checked every other file for this, but not that one.
- **One extra test** uses a linked folder, because the plan's test with a linked file is skipped on Windows without a special permission.
- **Spacing on the "UI not built" page** was adjusted after looking at it.

Two criteria are still open. The permanent docs are drafted in §6 and applied at the merge stage. The plan also asked for a screenshot of the new page in this summary. It isn't embedded here; the owner was given its location separately, and row 18 shows the page itself.

## 3. Design decisions

None that the owner will experience yet. Serving the UI and the API from one address was already decided in the epic's scope, and it becomes visible when T7 (#26) and the desktop window (T8) arrive. The only new screen is the "UI not built" page. The planner chose its look and wording, following `docs/design.md`.

## 4. Technical notes

### 4.1 Choices the planner made

Each of these is marked ASSUMED in the plan.

- **The "UI not built" page has status 503, not 200,** so a program that checks whether MILES is ready isn't misled. People see the page either way.
- **The page appears at every address outside `/api`,** not only at `/`, so reloading a section explains itself too.
- **A missing file under `/assets/` is a "Not Found".** The issue asked for the main page at every unknown address, so this is slightly narrower.
- **Browser storage times** are as described in §2.5. The "UI not built" page is never stored.
- **File types come from a fixed list in the code.** Windows can be set up to report scripts as plain text, and browsers then refuse to run them. A new kind of file in the build may need an entry.
- **The folder is passed to `create_app` as `ui_dir`.** There is no new setting. Tests never read a real build.
- **The page repeats the design's colour values.** A test fails if they stop matching `styles.css`.
- **No compression and no extra caching,** because nobody asked for them.

No dependencies or settings were added.

### 4.2 Small things to know

- **No feature may add an address outside `/api`.** Those addresses belong to the UI.
- **During a rebuild** there is a short moment when the old files are gone. A request then can get the "UI not built" page or a "Not Found". Reloading fixes it.
- **An address that contains an encoded line break** gets a JSON "Not Found" instead of the UI. Nobody types one, so this is harmless.
- **`/docs/` with a slash at the end** now shows the UI. Before, it redirected to `/docs`.

## 5. What the human should check

Nothing blocks the merge.

- **The look and wording of the "UI not built" page** (row 18). The owner hasn't confirmed it yet. It can also be changed later.
- **Not checked by anyone:** the UI in the desktop window, or with the real start command. Neither exists yet (T7 and T8).

## 6. Proposed doc changes

For the merge stage. PR #26 changes the same files, so each edit below stands on its own. If an anchor has moved or changed, keep the other PR's text and apply only this edit.

### 6.1 `README.md`, "Backend conventions"

Insert a new bullet directly after the bullet that starts with `- **Health check.**` and ends with `which would break that type.`:

```markdown
- **Serving the UI.** The backend serves `frontend/dist` for every `GET` outside `/api` (`miles.api.ui`). An unknown path gets `index.html`, so the frontend's router handles it, but a missing file under `/assets/` is a 404. With no build, every such path gets a 503 "UI not built" page. Whether there is a build is checked on each request, so `npm run build` needs a reload and no restart. Never add a route outside `/api`. In tests, pass a folder with `create_app(settings, ui_dir=...)`; an autouse fixture points the default at a missing temporary folder, so no test depends on a real build. Content types come from a table in `miles.api.ui`, because the Windows registry can give `.js` a type that browsers refuse, so add an entry for a new kind of asset. The page repeats the colour values of `frontend/src/styles.css`, and a test fails if they differ.
```

### 6.2 `docs/design.md`, "Colour"

Insert a new paragraph directly before the line `Text needs a contrast ratio of at least 4.5:1, and focus outlines 3:1.`:

```markdown
The "UI not built" page in `src/miles/api/ui.py` is the exception: it repeats the values and uses system fonts, because the stylesheet and the bundled fonts are in the missing build. A backend test fails if its colours aren't in `styles.css`.
```

### 6.3 `docs/TODO.md`, "Core platform (ML-01)"

Remove these two items, which this PR completes:

```markdown
- **T6 (#25) must return the UI for unknown non-API addresses**, so that opening or reloading a section's address works once the backend serves the UI. (From PR #52.)
```

```markdown
- **T6 (#25): keep unknown `/api` addresses as a JSON 404.** Add the catch-all that serves the UI after `api_router` in `create_app`, and make sure it doesn't answer for `/api/...`. `test_unknown_api_path_is_a_json_404` guards this. (From PR #79.)
```

Add these at the end of the same section, directly before the heading `## Data extraction (ML-03)`:

```markdown
- **Owner to confirm the "UI not built" page**, if not already done: its look and wording. The choices behind it are easy to change too: it has status 503, it appears at every address outside `/api`, and a missing file under `/assets/` is a "Not Found" instead of the UI. (From PR #80.)
- **T12 (#31) docs:** cover the "Serving the UI" bullet in the README's "Backend conventions". (From PR #80.)
- **Once T7 (#26) adds a start command, decide what Verify should test.** "Local verification setup" in `docs/TESTING_AND_EVALUATION.md` starts the Vite dev server. The UI built and served by the backend is closer to what the owner uses. (From PR #80.)
```

If the owner confirms the page before the merge, leave out the first item.

### 6.4 `docs/TESTING_AND_EVALUATION.md`

**Local verification setup.** Insert a new paragraph directly before the paragraph that starts with `Use synthetic data only. Run from the feature worktree`:

```markdown
The backend also serves the built UI at its own address. "Manual Built UI Serving Testing" below checks that, and doesn't use the dev server.
```

**Contents.** Add this line after the last entry. 13 is the next free number today. If `main` has moved and 13 is taken, use the next free number here, in the link and in the section heading.

```markdown
13. [Manual Built UI Serving Testing (dev/test-only)](#13-manual-built-ui-serving-testing-devtest-only)
```

**New section at the end of the file.** Use this heading and introduction:

```markdown
## 13. Manual Built UI Serving Testing (dev/test-only)

Covers the UI served by the backend, the "UI not built" page and the limits on which files can be read (PR #80, issue #25). The automated tests cover most of this with made-up files. These rows use a real build, a real server and a real browser, and CI runs on Linux only, so they also confirm it on Windows.
```

Then copy §7.1 and the table in §7.2 from this summary, without the `#` and `Verified` columns and without the headings. Change "row 1" in the text to "the first row", and "row 18" to "the last row".

No existing row becomes wrong. The rows in section 12 still pass as written, because the API's answers didn't change.

## 7. Manual testing for this branch

### 7.1 Before the rows

Run everything in Git Bash on Windows from the worktree root, after `npm run setup`. A small throwaway script runs the backend on port 8766, with a temporary database in `$TEMP/miles-pr80`. The UI dev server isn't needed, and the `browser` rows give full addresses because they don't use the base URL.

Run this block once. It must end with `ready`. To repeat any row, run `stop`, run the block again, then run every row in order.

```bash
W="$(cygpath -m "$TEMP")/miles-pr80"
rm -rf "$W" && mkdir -p "$W"

cat > "$W/env.sh" <<EOF
cd "$(cygpath -m "$PWD")"
W="$W"
U=http://127.0.0.1:8766
unset VIRTUAL_ENV MILES_PORT
export MILES_DB_PATH="\$W/data/miles.db"
export MILES_PRIVATE_DIR="\$W/private"
EOF

cat >> "$W/env.sh" <<'EOF'
port() { netstat -ano | grep -E '127\.0\.0\.1:8766 .*LISTENING' || echo "port free"; }
start() {
  [ "$(port)" = "port free" ] || { echo "port 8766 is in use"; return 1; }
  uv run python "$W/serve.py" > "$W/server.log" 2>&1 &
  for _ in $(seq 60); do
    curl -s -o /dev/null $U/api/health && { echo started; return; }
    sleep 0.5
  done
  echo "did not start"; cat "$W/server.log"; return 1
}
stop() {
  touch "$W/stop"
  for _ in $(seq 20); do [ "$(port)" = "port free" ] && break; sleep 0.5; done
  port
}
# Status line, content type and cache header of a GET. -a because fonts are binary.
head3() { curl -s -i "$1" | grep -a -i -E '^(HTTP|content-type|cache-control)'; }
# Status line and content length of a HEAD.
headlen() { curl -s -I "$1" | grep -i -E '^(HTTP|content-length)'; }
# Status code only. Extra arguments go to curl, e.g. status -X POST <url>.
status() { curl -s -o /dev/null -w "%{http_code}\n" "$@"; }
# How many lines of the answer contain the text.
count() { curl -s "$1" | grep -c -F -- "$2"; }
# Name of the first built asset with this extension.
asset() { basename "$(ls frontend/dist/assets/*."$1" | head -n 1)"; }
# Asks for files outside the build folder in nine ways. Prints 0 for each that leaks nothing.
escapes() {
  local root; root="$(cygpath -m "$PWD")"
  for p in "/../package.json" "/../../pyproject.toml" "/%2e%2e/%2e%2e/pyproject.toml" \
    "/..%5C..%5Cpyproject.toml" "/assets/..%5C..%5C..%5Cpyproject.toml" \
    "/assets/../../../pyproject.toml" "/$root/pyproject.toml" "/C:/Windows/win.ini" \
    '/%5C%5C127.0.0.1%5CC$%5CWindows%5Cwin.ini'; do
    curl -s --path-as-is "$U$p" | grep -a -c -i -E 'miles-frontend|\[project\]|\[fonts\]'
  done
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
uvicorn.run(create_app(Settings()), host="127.0.0.1", port=8766)
EOF

echo ready
```

- **Every `cli` row starts by loading `env.sh`.** It goes to the worktree and points MILES at the temporary folder, so no row can touch a real database.
- **`start`** runs the backend in the background and prints `started` when it answers. If it prints `port 8766 is in use`, something else has the port. Report it, and don't end that process.
- **`stop`** ends the backend the way Ctrl+C does, then prints `port free`.
- **`port`** prints `port free`, or the line of whatever is using port 8766.
- **The backend keeps running** from row 1 until the row that stops it.
- **When finished**, run `. "$TEMP/miles-pr80/env.sh"; stop; rm -rf "$W"`. It must print `port free`.

### 7.2 Rows

Run the rows in order.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | The app starts with no build | `. "$TEMP/miles-pr80/env.sh"; rm -rf frontend/dist; start; head3 $U/; count $U/ "npm run build"; curl -s $U/api/health` | `started`, then `HTTP/1.1 503 Service Unavailable`, `cache-control: no-store` and `content-type: text/html; charset=utf-8` (the order of the headers doesn't matter in any row), then `1`, then one line of JSON that contains `"status":"ok"` | cli | ✅ auto: `started`, 503 with `no-store` and `text/html; charset=utf-8`, `1`, health JSON `"status":"ok"` |
| 2 | The "UI not built" page looks right and loads nothing | Open `http://127.0.0.1:8766/` and take a screenshot. Then run in the page: `JSON.stringify([document.title, document.querySelector('pre').innerText, performance.getEntriesByType('resource').filter(e => e.name.startsWith('http')).map(e => new URL(e.name).host).filter(h => h !== '127.0.0.1:8766')])` | A dark page. At the top left, `miles` in lower-case monospace with a green block after it. Below, one slightly lighter rounded card fills the window. It holds the heading `The UI isn't built yet`, grey text, `> npm run build` in a darker block with a green `>`, `Then reload this page. MILES doesn't need a restart.` and a note about `npm run setup`. No orange, no borders, no shadows. The script returns `["MILES: UI not built","npm run build",[]]`. The empty list means nothing came from another host | browser | ✅ auto: page as described, script returned `["MILES: UI not built","npm run build",[]]`, 0 console errors, gif pr80-row2-not-built-page.gif |
| 3 | A section address shows the same page when there is no build | Open `http://127.0.0.1:8766/tasks/today` | The same page as in the row above | browser | ✅ auto: same page at `/tasks/today`, 0 console errors, gif pr80-row3-section-not-built.gif |
| 4 | Unknown API addresses stay JSON when there is no build | `. "$TEMP/miles-pr80/env.sh"; head3 $U/api/nope; curl -s $U/api/nope` | `HTTP/1.1 404 Not Found`, `content-type: application/json`, then `{"detail":"Not Found"}` | cli | ✅ auto: 404, `application/json`, `{"detail":"Not Found"}` |
| 5 | Building the UI needs no restart | `. "$TEMP/miles-pr80/env.sh"; npm run build; head3 $U/; count $U/ 'id="root"'` | The build ends with `built in` and a time. Then `HTTP/1.1 200 OK`, `cache-control: no-cache`, `content-type: text/html; charset=utf-8`, then `1` | cli | ✅ auto: `built in 243ms`, then 200 with `no-cache` and `text/html; charset=utf-8`, `1`, same server process |
| 6 | The real UI loads from the backend | Open `http://127.0.0.1:8766/` (reload it if it's already open) and wait for `Connected`. Then run in the page: `await (async () => { await document.fonts.ready; const all = performance.getEntriesByType('resource').filter(e => e.name.startsWith('http')); return JSON.stringify({ fonts: [...new Set([...document.fonts].filter(f => f.status === 'loaded').map(f => f.family.replace(/"/g, '')))].sort(), badFonts: all.filter(e => e.name.includes('.woff2') && e.responseStatus !== 200).length, otherHosts: all.filter(e => new URL(e.name).host !== '127.0.0.1:8766').length }); })()` | The MILES page: `miles` and `home` along the top, then a card with the heading `Home`, `Connected` in green, `Name` `MILES`, a `Version` and a `Database revision`. The script returns the three MILES fonts (Geist, JetBrains Mono and Michroma), `"badFonts":0` and `"otherHosts":0` | browser | ✅ auto: Home with green `Connected`, version 0.1.0, all three fonts, `badFonts` 0, `otherHosts` 0, 0 console errors, gif pr80-row6-real-ui.gif |
| 7 | Opening or reloading an unknown address keeps the UI, and the keyboard gets you home | Open `http://127.0.0.1:8766/no/such/page`, then reload it. Then press Tab until `home` has a green outline, and press Enter | Both times the MILES page with `Page not found` and `There is nothing at this address.` Enter opens Home, the address becomes `http://127.0.0.1:8766/`, and `Connected` appears | browser | ✅ auto: `Page not found` on open and after reload, one Tab outlined `home` in green, Enter opened Home at `/` with `Connected`, 0 console errors, gif pr80-row7-unknown-address.gif |
| 8 | Assets have the right type and are kept by the browser | `. "$TEMP/miles-pr80/env.sh"; head3 $U/assets/$(asset js); head3 $U/assets/$(asset css); head3 $U/assets/$(asset woff2)` | Three times `HTTP/1.1 200 OK` and `cache-control: public, max-age=31536000, immutable`. The content types are `text/javascript; charset=utf-8`, then `text/css; charset=utf-8`, then `font/woff2` | cli | ✅ auto: three 200s with the immutable one-year cache header, types as listed |
| 9 | `HEAD` requests work | `. "$TEMP/miles-pr80/env.sh"; headlen $U/; wc -c < frontend/dist/index.html; headlen $U/some/section` | `HTTP/1.1 200 OK` and a `content-length`, then the same number from `wc`, then the same two lines again | cli | ✅ auto: 200 and `content-length: 536` both times, `wc` 536 |
| 10 | A missing asset is "Not Found", not the UI | `. "$TEMP/miles-pr80/env.sh"; head3 $U/assets/missing-abc.js` | `HTTP/1.1 404 Not Found` and `content-type: application/json` | cli | ✅ auto: 404, `application/json` |
| 11 | The API keeps its addresses when the build has a folder named `api` | `. "$TEMP/miles-pr80/env.sh"; mkdir -p frontend/dist/api; echo fake > frontend/dist/api/health; echo fake > frontend/dist/api/nope.json; curl -s $U/api/health; echo; head3 $U/api/nope.json; status -X POST $U/api/nope.json; status -X POST $U/api/health; status $U/docs` | JSON that contains `"status":"ok"` (not `fake`), then `HTTP/1.1 404 Not Found` and `content-type: application/json`, then `404`, `405`, `200` | cli | ✅ auto: real health JSON, 404 `application/json`, then 404, 405, 200 |
| 12 | No request gets a file from outside the build folder | `. "$TEMP/miles-pr80/env.sh"; escapes` | Nine lines, each `0` | cli | ✅ auto: nine lines, each `0` |
| 13 | A changed main page is served at once | `. "$TEMP/miles-pr80/env.sh"; echo "<!-- marker-25 -->" >> frontend/dist/index.html; count $U/ marker-25; count $U/any/route marker-25` | `1`, then `1` | cli | ✅ auto: `1`, then `1` |
| 14 | Losing the build brings the "UI not built" page back, and a new build brings the UI back | `. "$TEMP/miles-pr80/env.sh"; rm frontend/dist/index.html; status $U/; npm run build > /dev/null; status $U/; ls frontend/dist/api` | `503`, then `200`, then `No such file or directory` (the build emptied the folder). Other lines from the build are fine | cli | ✅ auto: 503, 200, `No such file or directory` |
| 15 | The server stops cleanly and frees the port | `. "$TEMP/miles-pr80/env.sh"; stop; tail -n 4 "$W/server.log"` | `port free`, then log lines that include `Application shutdown complete.` | cli | ✅ auto: `port free`, log has `Application shutdown complete.` |
| 16 | All automated checks pass on Windows | `. "$TEMP/miles-pr80/env.sh"; npm run check; echo "exit $?"` | Ruff prints `All checks passed!`, pytest and vitest each report passed tests and no failures, and the last line is `exit 0`. Skipped tests and deprecation warnings are fine | cli | ✅ auto: ruff passed, pytest 503 passed and 2 skipped, vitest 19 passed, `exit 0` |
| 17 | No real data or repo file was touched | `. "$TEMP/miles-pr80/env.sh"; ls -d private .env; git status --short; echo done` | `No such file or directory` for both `private` and `.env`. `git status` lists nothing, except a PR summary file that Verify has edited. Then `done` | cli | ✅ auto: neither `private` nor `.env` exists, `git status` empty, `done` |
| 18 | The "UI not built" page suits the owner | Run the block above, then `. "$TEMP/miles-pr80/env.sh"; rm -rf frontend/dist; start`. Open `http://127.0.0.1:8766/` at your usual window size. Afterwards, run `stop; rm -rf "$W"; npm run build` in the same terminal | You're happy with the wording, the layout and the spacing | human | 👤 human |

### Verification run
- Commit: 519126c · Date: 2026-12-14 · Result: PASS
- ✅ 17 · ❌ 0 · 👤 1 (of which 0 were automatable rows that could not run)

## 8. Recommendation

**Ready to merge** once the rows in §7.2 have passed. No further changes suggested. The owner can confirm the look of the "UI not built" page before or after the merge.
