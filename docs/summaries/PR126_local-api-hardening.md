# PR #126 summary: refuse requests from foreign hosts (#86)

Task T1 of epic #17 (MILES v0 chat core). Plan: `plan/issue-86-local-api-hardening.md`. Branch: `feat/issue-86-local-api-hardening`. Team setting: solo. Review since the rework: three rounds, all approved; rounds 2 and 3 were only needed because `main` was merged in. The earlier, larger version was approved in one round.

**Other work waits for this PR:** #99 (PR #244), #227 and #229.

By the owner's decision of 2026-12-19, this PR now holds only the Host check. The other two protections it once had (documentation pages off, values hidden in database errors) reached `main` through PR #149.

## 1. Criticality
Criticality: high

- Technical risk: med. Every request passes through this check. If it were too strict, the window and the browser tab would get a refusal instead of MILES; if too loose, a website could still reach the API. `GET /api/activity` can return private notes, and a revert can't recall notes that have leaked. But if the check failed open, exposure would be no worse than on `main` today, which has no check. Nothing is migrated or stored, and the API has no paid route yet (the other routes are health and `GET /api/ai/budget`, which shows this month's Claude spend and cap).
- Design decisions: high, in one sentence: this sets MILES's whole rule for who may use it (being on this computer and using one of two names, with no login), and the owner hasn't approved that rule yet (§3.1).
- Considered higher: technical high, because this is security code. It didn't apply, because this PR only narrows who gets an answer: at worst, things stay as exposed as they are on `main` now. Considered lower: design med, because the PR is smaller now and the owner will notice no difference in daily use. The rating stays high because the removed parts weren't what made it high; the access rule was, and it's still here.
- Criteria resting only on testing-table rows: none

### 1.1 Formal review checklist

1. **Decide:** is a Host check with no login enough for now? This is an `ASSUMED:` choice that needs your approval (§3.1).
2. **Read** `src/miles/api/host_check.py` (44 lines): only `127.0.0.1` and `localhost` are allowed, and a refused request never reaches the app.
3. **Read** the `add_middleware` hunk in `src/miles/api/app.py`. A test keeps the check outermost (§4.1).
4. **Run** the §7.1 setup block first, then rows 1, 2, 4 and 12 of §7: a foreign name is refused everywhere, the local names work, and Home connects.

### 1.2 How it works now

MILES runs a small web server on your own computer. Until now it answered any request that reached it. A website you visit could exploit that: it can point its own name at your computer, then read from MILES or post to it through your browser. Chat history and paid AI calls are coming, so this closes first.

Every request says which address it's meant for. MILES now checks that before doing anything else. If the address is `127.0.0.1` or `localhost`, with any port, the request goes through. Anything else gets a short refusal: "MILES only answers at 127.0.0.1 or localhost."

The desktop window and a browser tab already use those addresses, so you'll see no difference.

There is still no login. Any program on this computer that uses one of the two names can talk to MILES. The check stops websites, not other software on the computer.

What you could adjust: add a login now, or leave it until the phone app or the always-on box needs to reach MILES. Both need a longer list of names, and probably a login too.

## 2. What was built vs. what was planned

### 2.1 Refusing foreign names

A website can make the owner's browser send requests to MILES under the website's own name (DNS rebinding). The browser then treats MILES as part of that website and lets its scripts read the answers. The name is still visible in the request's `Host` header, so that is what MILES checks.

`HostCheckMiddleware` in `src/miles/api/host_check.py` runs before any route, so it covers the API, `/openapi.json`, the UI, wrong methods and unknown addresses. A refused request gets `400` with the standard MILES error body, and the refusal never repeats the name that was sent:

```json
{"detail": "MILES only answers at 127.0.0.1 or localhost.", "code": "host_not_allowed"}
```

Starlette, which comes with FastAPI, already has a tested Host check, but its refusal is fixed plain text. So MILES lets Starlette decide and replaces only the answer. That avoids writing our own header parsing for a security check.

### 2.2 Tests reach the app as 127.0.0.1

The test client calls the app `testserver` by default, which is now refused. `tests/conftest.py` has `BASE_URL = "http://127.0.0.1"`, and every test client uses that address except one, which checks that the default name is refused. A future test that forgets it fails with a 400.

New tests cover ten refused names, seven kinds of request with and without a UI build (`GET /api/ai/budget` included), five accepted names, that the check is the outermost middleware, and the exact list of allowed hosts, so widening the list is always a visible change.

### 2.3 Divergence from the plan

None in the code. One statement in the plan was wrong and is corrected on this branch: the plan said that the Vite proxy forwards `localhost:5173` unchanged. It doesn't (§4.2).

### 2.4 Docs already changed on the branch

README ("API" and "API tests" bullets), `docs/architecture.md` ("Local only"), the `miles.api` docstring, and `docs/TODO.md`: a new entry about the host list for #14 and #16, and the two entries about this PR's overlap with #109 and its conflicts with PR #238 removed. The `miles.api` docstring now also says that the package may import `miles.ai`, which `main` already allowed.

## 3. Design decisions

### 3.1 A Host check is the API's only protection (largest)

- **Component:** the HTTP app that every part of MILES goes through (core).
- **Before:** any request that reached the port was answered. **After:** only requests that name `127.0.0.1` or `localhost` are. The owner sees no difference.
- **Who chose:** the issue asked for the check. Having no login or token is an `ASSUMED:` choice from the epic's scope, because MILES is single-user and local-only. **The owner must approve it.** The scope decision of 2026-12-19 was not that approval.
- **Alternatives:** a login or token; a check on each route, which would miss the UI and the schema; allowed hosts as a setting, which the issue ruled out.
- **Consequence:** the phone app (#14) and the always-on box (#16) can't reach MILES until the list is widened, and will probably need more than this check. It's in `docs/TODO.md`.

### 3.2 Smaller choices, all `ASSUMED:`

- UI addresses get the same JSON refusal as the API, because one fixed answer is simpler than two.
- `[::1]` and `localhost.` (with a trailing dot) are refused, because the issue names exactly two hosts and the server listens on IPv4 only.

## 4. Technical notes

### 4.1 A test keeps the check outermost

The middleware added last runs first. A later task that adds its own below this line would run before the check, and could answer a foreign request. The owner would see nothing wrong. `test_the_host_check_is_the_outermost_middleware` in `tests/test_api_app.py` fails if that happens, and a comment in `create_app` and a README line say why. Row 9 checks it by hand.

### 4.2 The dev server has its own host check

Vite sets `changeOrigin` when a proxy target is given as a plain string, as it is here. It therefore replaces the browser's `Host` with the target's, and the backend always sees `127.0.0.1:<MILES_PORT>`, never `localhost:5173`. This was confirmed with a small server that echoes the header.

So MILES's check can't see a foreign name that comes through the dev server. Vite stops those itself with a `403` (row 11). If someone turned off Vite's check (`server.allowedHosts: true`), a website could reach the API through the dev server while it runs. The window and `miles serve` don't use Vite.

### 4.3 Some refusals don't have the MILES body

Under HTTP/1.1, a request with no `Host`, or with more than one, is refused by uvicorn before it reaches MILES. The answer is still `400`, but its body is the plain text `Invalid HTTP request received.` A browser always sends exactly one, so only hand-made requests see this (row 5). An empty `Host` does get the MILES body (row 6).

### 4.4 Behaviour the suite doesn't test

The reviewer probed three things that have no automated test: a refused websocket, forwarded headers being ignored, and a route's own `400` passing through unchanged. Rows 7 to 9 reproduce them, and §6 item 2 drafts the follow-up. A small gap besides these: `/api/activity` isn't in the path list of `test_the_host_check_runs_before_routing`. The middleware covers every path, so it is protected all the same. uvicorn has no websocket library installed, so the real server treats an upgrade as an ordinary request (row 8); row 9 checks a real websocket route in the test client.

## 5. Check before merging

- The decision in §3.1.
- CI is green on the PR's latest commit. After `main` (`3fd9a67`) was merged in, the full local checks gave 2304 backend tests passed and 4 skipped, and 98 frontend tests passed.
- The verification run in §7 was on commit `89a5860`. `main` was merged in afterwards, twice (`f5bb374`, then `3fd9a67`), with one conflict each in `README.md` and `docs/TODO.md` and no change to this PR's own code.

## 6. Proposed doc changes

Apply these at Finish:

1. `docs/TESTING_AND_EVALUATION.md`: add §7 as a new section **36, "Manual Host Check Testing (dev/test-only)"**, with a Contents entry. Section 35 is the last one on `main` today; other PRs are open, so recheck the number. The rows are new and replace none.
2. `docs/TODO.md`, new entry:
   > **Test gaps in the Host check.** No automated test covers a refused websocket, ignored `X-Forwarded-Host` and `Forwarded` headers, or a route's own 400 passing through unchanged. They were checked by hand. Add the websocket test before the first websocket route. Also add `/api/activity` to the path list of `test_the_host_check_runs_before_routing` in `tests/test_api_app.py`; the middleware already covers every path. (From PR #126's review.)
3. `docs/TODO.md`, new entry:
   > **Owner to approve: a Host check with no login.** Remove this entry if the approval is already on PR #126. (From PR #126.)
4. README, "Dev proxy" bullet, add:
   > Vite replaces the request's `Host` with the target's, so the backend always sees `127.0.0.1:<MILES_PORT>`. Foreign hosts are stopped by Vite's own check (403), so never set `server.allowedHosts` to `true`.
5. README, "API" bullet, add after the Host check sentence:
   > uvicorn itself answers an HTTP/1.1 request with no `Host`, or with several, with a plain-text 400.
6. `src/miles/api/__init__.py` docstring: drop the words "(:mod:`miles.ai` so far)", because `tests/test_api_imports.py` holds the list.
7. `docs/TODO.md`: remove the entry "Merge #126 before #227 and #229" once this PR has merged.

## 7. Manual testing for this branch

Run everything in Git Bash from the worktree root, after `npm run setup`. Nothing else may be running this worktree's dev server, because Vite refuses to start a second one. Run the block in §7.1 once. It uses synthetic data, a temporary database in `$TEMP/miles-pr126` and two free ports, and it must print `ready` twice. It also builds the UI, which row 12 needs.

Every `cli` row loads `env.sh` first. That sets `$A` (the backend, `http://127.0.0.1:<free port>`) and `$D` (the dev server). "The MILES refusal" means exactly this body:

```json
{"detail":"MILES only answers at 127.0.0.1 or localhost.","code":"host_not_allowed"}
```

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | A foreign host is refused with the MILES error body | `. "$TEMP/miles-pr126/env.sh"; curl -s -i -H "Host: evil.example" $A/api/health` | `HTTP/1.1 400 Bad Request`, `content-type: application/json` and the MILES refusal. `evil.example` appears nowhere | cli | ✅ auto: 400, `application/json`, exact MILES refusal, no `evil.example` in the response |
| 2 | The check runs before routing: API, schema, UI, unknown address, wrong method | `. "$TEMP/miles-pr126/env.sh"; for p in /api/health /openapi.json / /some/section /api/no-such-route; do curl -s -w " $p %{http_code}\n" -H "Host: evil.example" $A$p; done; curl -s -w " POST %{http_code}\n" -X POST -H "Host: evil.example" $A/api/health` | Six lines. Each is the MILES refusal, then the path (or `POST`) and `400`. Never 200, 404 or 405 | cli | ✅ auto: six lines, each the MILES refusal and 400 |
| 3 | Lookalike and other local-looking names are refused | `. "$TEMP/miles-pr126/env.sh"; for h in evil.example:8765 127.0.0.1.evil.example localhost.evil.example 127.0.0.2 "[::1]" localhost. testserver :8765; do curl -s -w " $h %{http_code}\n" -H "Host: $h" $A/api/health; done` | Eight lines. Each is the MILES refusal, then the host and `400` | cli | ✅ auto: eight lines, each the MILES refusal and 400 |
| 4 | The two local names are served, with any port and in any case | `. "$TEMP/miles-pr126/env.sh"; for h in 127.0.0.1 127.0.0.1:1 localhost localhost:5173 LOCALHOST:8765; do curl -s -w " $h %{http_code}\n" -H "Host: $h" $A/api/health; done` | Five lines. Each has `"status":"ok","name":"MILES"`, then the host and `200` | cli | ✅ auto: five lines, each `"status":"ok","name":"MILES"` and 200 |
| 5 | A missing or repeated `Host` is refused by uvicorn, without the MILES body | `. "$TEMP/miles-pr126/env.sh"; uv run python "$W/raw.py"` | `missing HTTP/1.1 400 Bad Request \| Invalid HTTP request received.`, then `repeated HTTP/1.1 400 Bad Request \| Invalid HTTP request received.` | cli | ✅ auto: both lines exactly as expected |
| 6 | An empty `Host` is refused with the MILES body | `. "$TEMP/miles-pr126/env.sh"; curl -s -w " %{http_code}\n" -H "Host;" $A/api/health` (the `;` makes curl send the header empty) | The MILES refusal, then `400` | cli | ✅ auto: the MILES refusal and 400 |
| 7 | Forwarded headers are ignored, both ways | `. "$TEMP/miles-pr126/env.sh"; curl -s -w " %{http_code}\n" -H "X-Forwarded-Host: evil.example" -H "Forwarded: host=evil.example" $A/api/health; curl -s -w " %{http_code}\n" -H "Host: evil.example" -H "X-Forwarded-Host: 127.0.0.1" -H "Forwarded: host=127.0.0.1" $A/api/health` | First line: `"name":"MILES"` and `200`. Second line: the MILES refusal and `400` | cli | ✅ auto: first `"name":"MILES"` and 200, second the MILES refusal and 400 |
| 8 | A websocket request for a foreign host is refused by the real server | `. "$TEMP/miles-pr126/env.sh"; curl -s -i --max-time 5 -H "Host: evil.example" -H "Connection: Upgrade" -H "Upgrade: websocket" -H "Sec-WebSocket-Version: 13" -H "Sec-WebSocket-Key: c3ludGhldGljLWtleS0xMg==" $A/api/health` | `HTTP/1.1 400 Bad Request` and the MILES refusal. Never `101 Switching Protocols` | cli | ✅ auto: `HTTP/1.1 400 Bad Request` and the MILES refusal, no 101 |
| 9 | The check is outermost, a route's own 400 is unchanged, and a websocket route is guarded | `. "$TEMP/miles-pr126/env.sh"; uv run python "$W/probe.py"` (adds two throwaway routes to an app in memory) | `outermost HostCheckMiddleware`, `own 400 400 {"detail":"synthetic reason"}`, `ws local open`, `ws foreign 400 host_not_allowed`. A deprecation warning about `httpx` is fine | cli | ✅ auto: all four lines exactly as expected |
| 10 | The dev server still reaches the backend | `. "$TEMP/miles-pr126/env.sh"; curl -s -w " %{http_code}\n" $D/api/health` | `"name":"MILES"` and `200` | cli | ✅ auto: `"name":"MILES"` and 200 |
| 11 | The dev server refuses foreign hosts itself | `. "$TEMP/miles-pr126/env.sh"; curl -s -i -H "Host: evil.example" $D/api/health` | `HTTP/1.1 403 Forbidden` and `Blocked request. This host ("evil.example") is not allowed.` It's Vite's answer, not the MILES refusal | cli | ✅ auto: `HTTP/1.1 403 Forbidden` and Vite's `Blocked request` text, not the MILES refusal |
| 12 | The app opens at `127.0.0.1` and Home connects | Print the address with `. "$TEMP/miles-pr126/env.sh"; echo $A/` and open it in the browser (the backend's own address, not the dev server's) | The heading `Home`, then `Connected`, `Name` `MILES`, and a `Version` and `Database revision`. No `Can't reach the backend`, and no JSON in place of the page | browser | ✅ auto: `Home`, `Connected`, `Name` `MILES`, `Version` `0.1.0`, `Database revision` `a9771580536e`; 0 console errors, every request 200, gif pr126-row12-home-connects.gif |

### Verification run
- Commit: 89a5860 · Date: 2026-12-19 · Result: PASS
- ✅ 12 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

When done, run `. "$TEMP/miles-pr126/env.sh"; stop_all; rm -rf "$W"`. It stops only the two servers that the block started.

### 7.1 Setup block

```bash
W="$(cygpath -m "$TEMP")/miles-pr126"
rm -rf "$W" && mkdir -p "$W"
read -r API UI <<< "$(uv run python -c 'import socket as s; a, b = s.socket(), s.socket(); a.bind(("127.0.0.1", 0)); b.bind(("127.0.0.1", 0)); print(a.getsockname()[1], b.getsockname()[1])' | tr -d '\r')"

cat > "$W/env.sh" <<EOF
cd "$(cygpath -m "$PWD")"
W="$W"
unset VIRTUAL_ENV
export MILES_DB_PATH="$W/miles.db" MILES_PRIVATE_DIR="$W/private" MILES_PORT=$API
A=http://127.0.0.1:$API
D=http://localhost:$UI
EOF

cat >> "$W/env.sh" <<'EOF'
wait_for() { for _ in $(seq 60); do curl -s -o /dev/null "$1" && { echo "ready $1"; return; }; sleep 0.5; done; echo "NOT ready $1"; return 1; }
start_api() { uv run python "$W/run.py" > "$W/api.log" 2>&1 & wait_for "$A/api/health"; }
start_ui() { (cd frontend && exec node node_modules/vite/bin/vite.js --port "${D##*:}" --strictPort) > "$W/ui.log" 2>&1 & wait_for "$D/" && cat "/proc/$!/winpid" > "$W/ui.pid"; }
stop_all() { for f in api ui; do [ -f "$W/$f.pid" ] && taskkill //F //PID "$(cat "$W/$f.pid")"; rm -f "$W/$f.pid"; done; }
EOF

cat > "$W/run.py" <<'EOF'
import os
import sys
from pathlib import Path

from miles.cli import main

Path(__file__).with_name("api.pid").write_text(str(os.getpid()))
sys.exit(main(["serve"]))
EOF

cat > "$W/probe.py" <<'EOF'
"""In-process checks that need a throwaway route, so the real app can't show them."""
import tempfile
from pathlib import Path

from fastapi import HTTPException, WebSocket
from fastapi.testclient import TestClient
from starlette.testclient import WebSocketDenialResponse

from miles.api import create_app
from miles.config import Settings

tmp = Path(tempfile.mkdtemp())
app = create_app(
    Settings(db_path=tmp / "t.db", private_dir=tmp / "p"), ui_dir=tmp / "no-build"
)


@app.get("/api/own-400")
def own_400() -> None:
    raise HTTPException(400, "synthetic reason")


@app.websocket("/api/ws")
async def ws(socket: WebSocket) -> None:
    await socket.accept()
    await socket.send_text("open")
    await socket.close()


# The UI's catch-all route was added first, so move the two test routes ahead of it.
app.router.routes[:] = app.router.routes[-2:] + app.router.routes[:-2]

print("outermost", app.user_middleware[0].cls.__name__)
with TestClient(app, base_url="http://127.0.0.1") as client:
    own = client.get("/api/own-400")
    print("own 400", own.status_code, own.text)
    with client.websocket_connect("ws://127.0.0.1/api/ws") as socket:
        print("ws local", socket.receive_text())
    try:
        with client.websocket_connect("ws://evil.example/api/ws"):
            print("ws foreign OPENED")
    except WebSocketDenialResponse as refused:
        print("ws foreign", refused.status_code, refused.json()["code"])
EOF
cat > "$W/raw.py" <<'EOF'
"""Send Host headers that curl can't: none at all, and two of them."""
import os
import socket

for name, hosts in {
    "missing": "",
    "repeated": "Host: 127.0.0.1\r\nHost: evil.example\r\n",
}.items():
    with socket.create_connection(("127.0.0.1", int(os.environ["MILES_PORT"]))) as s:
        s.sendall(f"GET /api/health HTTP/1.1\r\n{hosts}Connection: close\r\n\r\n".encode())
        answer = b"".join(iter(lambda: s.recv(4096), b"")).decode()
    print(name, answer.split("\r\n")[0], "|", answer.split("\r\n\r\n")[1])
EOF
echo "setup done: API $API, UI $UI"
. "$W/env.sh"
npm run build > "$W/build.log" 2>&1 || cat "$W/build.log"
start_api; start_ui
```

## 8. Ready to merge? / Suggested further changes?

Ready to merge once the owner approves the choice in §3.1 and finishes the checklist in §1.1, and Verify has passed. The code matches the plan and every acceptance criterion is covered. No further code change is needed for this PR.
