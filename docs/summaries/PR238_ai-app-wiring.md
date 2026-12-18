# PR #238: the AI service in the running app, and the budget address (#93)

Task T8 of epic #17. Head reviewed: `d3cd187`. Plan: `plan/issue-93-ai-app-wiring.md`. Review: approved in one round, with nothing declined. CI is green.

## 1. Criticality

Criticality: med

- Technical risk: med. With a key set, the running app now holds a live Claude client, and no hard spending limit applies by default (the owner's decision of 2026-12-19). But nothing in the product asks it to make a call, so this PR can't spend anything, and reverting it fully undoes it: no migration, no charge to reclaim. It is med rather than low because it changes how every start of MILES runs: a fault in the new startup steps would stop the app from opening until the PR is reverted.
- Design decisions: low. The owner sees no new screen and no chat yet. The choices in §3 fill in details of a budget and a service that were already designed.
- Considered higher: high, for "automated paid calls without a spending limit". That level needs damage that would remain after a revert, and with no caller there are no paid calls. The question isn't closed. **It passes to #98, which adds the first code that calls the service, and #99, which adds the first route that reaches it.** #99 must be rated against high (§6.1).
- Criteria resting only on testing-table rows: none

The three weaknesses that `docs/TODO.md` asked to have weighed don't change this, because each needs a call to happen first: two MILES processes can pass the same budget check, the wait for the AI lock has no timeout, and a paid reply is lost if its final log update fails. They stay recorded for #98 and #99.

## 2. What was built

### 2.1 MILES gets its Claude connection ready when it starts

The parts that check the budget, log a call and talk to Claude already existed, but the running app never put them together. Now each start does two more things after upgrading and opening the database. First it looks for calls that were cut off by a crash and marks them `unknown`, keeping their estimated cost so that spend isn't under-counted. Then it builds one AI service for the whole app (`build_ai_service` in `src/miles/ai/service.py`, called from `src/miles/api/app.py`).

What the service holds depends on the key:

| Key in `.env` | Result |
|---|---|
| Missing or blank | MILES starts with no Claude client. An `ANTHROPIC_API_KEY` meant for other tools is ignored |
| Usable | MILES starts with a live client, which sends nothing by itself |
| Malformed, for example with a space inside | Same as missing |
| Usable, but the client can't be built, for example because of a bad proxy setting | MILES doesn't start, and shows only the kind of error |

Later routes get the service through `AIServiceDep`, and can ask whether it has a client (`has_client`).

### 2.2 An address that reports the month's Claude spend

Chat will need to show how much of the budget is used. `GET /api/ai/budget` (`src/miles/api/ai.py`) returns the month, spend, cap, percentage used, state (`normal`, `warning`, `degraded` or `stopped`) and whether the hard stop is on. It only reads the database. Its code has no access to the AI service, and a test keeps it that way, so checking the budget can never cost money.

### 2.3 Tests can't reach the owner's key

While planning, a gap was found: one test starts a real `miles serve` in a separate process, which reads the checkout's own `.env`. After this PR, that process in the main checkout would have held the owner's real key. It would have sent nothing, but no test should hold it. The test now passes a blank key, which wins over `.env`, and another test proves it. Tests that need Claude get a shared fake client instead.

### 2.4 Smaller pieces

- `not_found` gives later routes one standard "doesn't exist" answer in the existing error format.
- The Claude library's lowest network layer (`httpcore2`) can no longer write request details to the log.
- A test now fails if the setting that turns off the library's usage tracing is removed.

### 2.5 Differences from the plan

Nothing material. `tests/test_api_ui.py` expected the health check to be the only API address, so it now accepts others under `/api/`. The plan file was reformatted, because the formatter checks Python blocks in Markdown.

## 3. Design decisions

None changes how MILES works for the owner today. In order of size, all chosen by the planner as assumptions:

1. **A malformed key counts as no key.** It touches the start, which is core. Before, the key was never used, so a typing mistake had no effect. Now MILES still starts, but Claude will be unavailable, and **the app doesn't tell the owner why yet**. The alternative was to refuse to start, which would block all of MILES over one chat setting. The gap is recorded in `docs/TODO.md`, "Chat core (ML-16)", as "Owner to decide: should a malformed key get its own wording in Chat?", for #99 and T20. `docs/setup/claude-api-key.md` also describes the behaviour.
2. **Any other failure to build the client stops the start.** The alternative was to start without Claude, which would make a real fault look like a missing key. `docs/TODO.md` lists this for the owner.
3. **Money is sent as text, such as `"24.150000"`,** so that nothing is rounded on the way to the screen. `docs/TODO.md` asks the owner to confirm it.

## 4. Technical notes and risks

1. **From here on, merging a caller is enough to spend money.** Nothing else has to be switched on if a key is set. The NZ$30 cap makes answers cheaper and shorter but doesn't stop the owner's calls. The only hard limits are `MILES_AI_HARD_STOP=true` and a limit set in the Claude Console. `docs/architecture.md`, "Hazards", says so.
2. **No app-level test covers a failure while marking cut-off calls.** If it went wrong, MILES wouldn't open. The reviewer forced one by hand and the start stopped cleanly. Row 10 in §7 repeats that.
3. **A bad proxy setting prints an extra error.** Besides MILES's own message, the Claude library prints a clean-up traceback ending in `AttributeError`. It is harmless and shows neither the key nor the proxy's credentials. Row 11 checks this.
4. **The `httpcore2` logging limit was never seen on a real connection,** because no test may open one. A test checks only that the level is `WARNING`.
5. **A comment in `src/miles/api/ai.py` is wrong.** It says `str()` writes `Decimal("0e-6")` as `0E-6`, but the result is `0.000000`. The code is right, because `format` is still needed for a cap such as `1e2`, which `str()` writes as `1E+2`. §6.1 drafts the follow-up.
6. **Importing `miles.api` now also loads the Claude library.** It makes no connection.

### 4.1 Expected merge conflicts

With PR #126 (#86), if it merges first. A trial merge on 2026-12-19 gave conflicts in three files:

- `src/miles/api/app.py`, in the `create_app` docstring: keep both paragraphs.
- `docs/architecture.md`, in the "Local only" bullet: keep both additions, in one bullet.
- `README.md`, in the "API", "API errors", "Calling Claude" and "API tests" bullets: keep one copy of each bullet with both sides' additions.

#126 also refuses requests without a local address. The new tests already use `http://127.0.0.1`, but update the branch from `main` and run `npm run check` just before merging. #98's branch adds an identical `has_client` property, so keep one copy.

## 5. Check before merging

1. Whether PR #126 has merged. If so, follow §4.1 and recheck the section number in §6.2.
2. Nothing in §3 has to be decided before the merge. The owner questions are already in `docs/TODO.md`.
3. **Before #99 merges,** the owner should set a spend limit in the Claude Console or turn on `MILES_AI_HARD_STOP`, or confirm that neither is wanted.

## 6. Proposed doc changes

`README.md`, `docs/architecture.md` and `docs/setup/claude-api-key.md` are already updated in this PR and need nothing more.

### 6.1 `docs/TODO.md`, "Chat core (ML-16)"

Replace the entry "**T8 (#93): rate its criticality afresh.**" with:

> - **T14 (#99): rate its criticality against HIGH.** It adds the first route through which MILES can make paid Claude calls, and by default nothing limits owner and essential calls past the cap. #93 was rated med only because nothing called the service yet. Weigh these too: two MILES processes can pass the same budget check, the wait for the AI lock has no timeout, and a paid reply is lost if the final row update fails. T13 (#98) adds the first caller of `AIService.call`, so its rating must answer the same question. (From PR #222 and PR #238.)

Add:

> - **Correct a comment in `src/miles/api/ai.py`.** It says `str()` writes `Decimal("0e-6")` as `0E-6`, but it gives `0.000000`. `format(value, "f")` is still needed, because `str()` writes a cap set as `1e2` as `1E+2`. Change the comment only. (From PR #238's review.)
> - **Test gap: a failing startup sweep.** No app-level test makes `sweep_started_calls` fail at start. Forced by hand, the start stops cleanly and lets go of the database. Add a case to `tests/test_api_ai.py`. (From PR #238's review.)

Add to the end of "**An unexpected error while building the Claude client stops the start**", before its source note:

> A bad proxy setting also prints a traceback from the SDK's own clean-up, ending in `AttributeError`. It is harmless and shows neither the key nor the proxy's credentials.

Add to the end of "**Importing `miles.ai.client` changes global loggers.**", before its source note:

> The `httpcore2` level is pinned by a test but was never observed on a real connection.

### 6.2 `docs/TESTING_AND_EVALUATION.md`

Add a section "28. Manual AI App Wiring Testing (dev/test-only)" and its line in "Contents", holding the setup and table from §7 without the Verified column. PR #126 also drafts section 28, so recheck the number at merge. Two existing rows go out of date, because health is no longer the only API route. Update them in place:

- Section 12, "The API documentation pages are off, and health is the only route": drop "and health is the only route" from the name, and expect `MILES ['/api/health', '/api/ai/budget']`, in either order.
- Section 20, "The API schema is still served and lists only health": rename it to "The API schema is still served and lists every route", and expect `['/api/ai/budget', '/api/health']`.

## 7. Manual testing for this branch

Every row runs the real app on a temporary database and a free port. No row needs a real key: the keys are invented. Nothing can reach Anthropic, because the helper sends any outgoing https request to a listener on this computer and counts it as an `outside connection`. (The last row uses an unusable proxy instead.)

Run in Git Bash on Windows from the worktree root, after `npm run setup`. The worktree must have no `.env`. Run this block once; it must end with `ready`:

```bash
export T="$(cygpath -m "$TEMP")/miles-issue93"
rm -rf "$T" && mkdir -p "$T"

cat > "$T/env.sh" <<EOF
cd "$(cygpath -m "$PWD")"
T="$T"
export MILES_PORT=$(.venv/Scripts/python.exe -c "import socket; s = socket.socket(); s.bind(('127.0.0.1', 0)); print(s.getsockname()[1])" | tr -d '\r')
EOF

cat >> "$T/env.sh" <<'EOF'
unset VIRTUAL_ENV MILES_ANTHROPIC_API_KEY MILES_AI_NZD_PER_USD
unset HTTP_PROXY HTTPS_PROXY ALL_PROXY NO_PROXY http_proxy https_proxy all_proxy no_proxy
for v in $(env | grep -o '^ANTHROPIC_[A-Z_]*'); do unset "$v"; done
export MILES_DB_PATH="$T/data/miles.db" MILES_PRIVATE_DIR="$T/private"
export MILES_AI_MONTHLY_CAP_NZD=30 MILES_AI_HARD_STOP=false
PY=.venv/Scripts/python.exe
URL="http://127.0.0.1:$MILES_PORT"
[ ! -e .env ] || { echo "STOP: this checkout has a .env file"; exit 1; }
db() { "$PY" "$T/db.py" "$@" | tr -d '\r'; }
fresh() { rm -rf "$T/data" "$T/stop" && db create; }
start() {
  rm -f "$T/stop"; "$PY" "$T/run.py" > "$T/server.log" 2>&1 &
  RUNNER=$!
  until curl -s -o /dev/null "$URL/api/health"; do
    kill -0 $RUNNER 2> /dev/null || { echo "did not start"; return; }
    sleep 0.2
  done
  echo started
}
stop() { touch "$T/stop"; wait $RUNNER; grep -E "^(miles serve exited|outside connections)" "$T/server.log" | tr -d '\r'; }
# The lines of the log that say how a start ended.
why() { grep -E "^(miles.ai.service.ClientBuildFailed|sqlalchemy.exc.IntegrityError|AttributeError|MILES could not start|miles serve exited)" "$T/server.log" | tr -d '\r'; }
# How many log lines show the made-up key or proxy password.
leaks() { echo "leaks: $(grep -cE "invented|made-up-pass" "$T/server.log")"; }
budget() { curl -s "$URL/api/ai/budget"; echo; }
EOF

cat > "$T/run.py" <<'EOF'
# Runs the real "miles serve" until a file named "stop" appears, then interrupts
# it. Every https request MILES could make is pointed at a listener in this
# script, which answers nothing and counts the attempts.
import os, signal, socket, subprocess, time
from pathlib import Path

stop = Path(__file__).with_name("stop")
listener = socket.create_server(("127.0.0.1", 0))
listener.setblocking(False)
os.environ.setdefault("HTTPS_PROXY", f"http://127.0.0.1:{listener.getsockname()[1]}")
server = subprocess.Popen(
    [str(Path(".venv/Scripts/miles.exe").resolve()), "serve"],
    creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
)
attempts = 0
while server.poll() is None:
    if stop.exists():
        server.send_signal(signal.CTRL_BREAK_EVENT)
        server.wait(30)
    time.sleep(0.1)
    try:
        listener.accept()[0].close()
        attempts += 1
    except BlockingIOError:
        pass
print(f"miles serve exited with {server.returncode}", flush=True)
print(f"outside connections: {attempts}", flush=True)
EOF

cat > "$T/db.py" <<'EOF'
# create | add COST_NZD_MICROS OUTCOME | show | block  (on the temporary database)
import sys
from decimal import Decimal

from sqlalchemy import text
from sqlmodel import Session

from miles.config import load_settings
from miles.db import create_db_engine
from miles.db.ai_call import AICall
from miles.db.migrate import migrate_to_head

settings = load_settings()
assert "miles-issue93" in str(settings.db_path)
command = sys.argv[1]
if command == "create":
    migrate_to_head(settings)
engine = create_db_engine(settings)
with Session(engine) as session:
    if command == "add":
        session.add(AICall(
            request_type="made_up", origin="owner", essential=True, model="made-up",
            outcome=sys.argv[3], cost_usd_micros=0, cost_nzd_micros=int(sys.argv[2]),
            cost_is_estimate=False, nzd_per_usd=Decimal("1.90"),
        ))
    elif command == "block":  # makes the startup sweep's UPDATE fail
        session.execute(text(
            "CREATE TRIGGER blocked BEFORE UPDATE ON ai_call "
            "BEGIN SELECT RAISE(ABORT, 'made-up failure'); END"
        ))
    elif command == "show":
        rows = session.execute(text(
            "SELECT outcome, cost_nzd_micros FROM ai_call ORDER BY id")).all()
        print("rows:", "; ".join(f"{o} {c}" for o, c in rows) or "none")
    session.commit()
engine.dispose()
EOF

cat > "$T/client.py" <<'EOF'
# Starts the app in this process and says whether it holds a Claude client.
import os

from fastapi.testclient import TestClient

from miles.api import create_app
from miles.config import load_settings

os.environ["HTTPS_PROXY"] = "http://127.0.0.1:9"  # nothing could get out
app = create_app(load_settings())
with TestClient(app, base_url="http://127.0.0.1"):
    print("has a client:", app.state.ai_service.has_client)
EOF

. "$T/env.sh" && echo ready
```

Run one row at a time. Each starts from an empty database, so the order doesn't matter. `db add` takes a cost in millionths of a NZ dollar. `<this month>` is the current month, such as `2026-12`. When finished: `rm -rf "$TEMP/miles-issue93"`.

| Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|
| With no MILES key, MILES starts without a Claude client, even with an `ANTHROPIC_API_KEY` in the shell, and reports an empty budget | `. "$TEMP/miles-issue93/env.sh"; export ANTHROPIC_API_KEY=sk-ant-invented-000; fresh; start; budget; "$PY" "$T/client.py"; stop; db show` | `started`, `{"month":"<this month>","spend_nzd":"0.000000","cap_nzd":"30","percent_used":0,"state":"normal","hard_stop":false}`, `has a client: False`, `miles serve exited with 0`, `outside connections: 0`, `rows: none` | cli | ✅ auto: started; budget 0.000000 of 30, `normal`; no client; 0 outside connections; no rows |
| With an invented key, MILES holds a Claude client, but starting it and asking for the budget sends and logs nothing, and the key is never shown | `. "$TEMP/miles-issue93/env.sh"; export MILES_ANTHROPIC_API_KEY=sk-ant-invented-000; fresh; start; budget; "$PY" "$T/client.py"; stop; db show; leaks` | `started`, `{"month":"<this month>","spend_nzd":"0.000000","cap_nzd":"30","percent_used":0,"state":"normal","hard_stop":false}`, `has a client: True`, `miles serve exited with 0`, `outside connections: 0`, `rows: none`, `leaks: 0` | cli | ✅ auto: started; client held; same empty budget; 0 outside connections; no rows; 0 leaks |
| A malformed key (a space inside it) is treated as no key and never shown | `. "$TEMP/miles-issue93/env.sh"; export MILES_ANTHROPIC_API_KEY="sk-ant invented-000"; fresh; start; budget; "$PY" "$T/client.py"; stop; leaks` | `started`, the same budget line as the first row, `has a client: False`, `miles serve exited with 0`, `outside connections: 0`, `leaks: 0` | cli | ✅ auto: started; no client; same empty budget; 0 outside connections; 0 leaks |
| From 80% of the cap the budget says `warning` | `. "$TEMP/miles-issue93/env.sh"; fresh; db add 24150000 ok; start; budget; stop` | `started`, `{"month":"<this month>","spend_nzd":"24.150000","cap_nzd":"30","percent_used":80,"state":"warning","hard_stop":false}`, `miles serve exited with 0`, `outside connections: 0` | cli | ✅ auto: 24.150000, 80%, `warning`; exit 0; 0 outside connections |
| At the cap, with the hard stop off (the default), it says `degraded` | `. "$TEMP/miles-issue93/env.sh"; fresh; db add 30000000 ok; start; budget; stop` | `started`, `{"month":"<this month>","spend_nzd":"30.000000","cap_nzd":"30","percent_used":100,"state":"degraded","hard_stop":false}`, `miles serve exited with 0`, `outside connections: 0` | cli | ✅ auto: 30.000000, 100%, `degraded`; exit 0; 0 outside connections |
| Past the cap with the hard stop on, it says `stopped`, and the percentage passes 100 | `. "$TEMP/miles-issue93/env.sh"; export MILES_AI_HARD_STOP=true; fresh; db add 45300000 ok; start; budget; stop` | `started`, `{"month":"<this month>","spend_nzd":"45.300000","cap_nzd":"30","percent_used":151,"state":"stopped","hard_stop":true}`, `miles serve exited with 0`, `outside connections: 0` | cli | ✅ auto: 45.300000, 151%, `stopped`, hard stop true; exit 0; 0 outside connections |
| A cap typed as `1e2` is sent as plain digits | `. "$TEMP/miles-issue93/env.sh"; export MILES_AI_MONTHLY_CAP_NZD=1e2; fresh; start; budget; stop` | `started`, `{"month":"<this month>","spend_nzd":"0.000000","cap_nzd":"100","percent_used":0,"state":"normal","hard_stop":false}` (not `1E+2`), `miles serve exited with 0`, `outside connections: 0` | cli | ✅ auto: `cap_nzd` is `"100"`; exit 0; 0 outside connections |
| The budget can only be read, and the health check answers as before | `. "$TEMP/miles-issue93/env.sh"; fresh; start; curl -s -X POST -w " %{http_code}\n" "$URL/api/ai/budget"; curl -s -w " %{http_code}\n" "$URL/api/health"; stop; db show` | `started`, `{"detail":"Method Not Allowed"} 405`, `{"status":"ok","name":"MILES","version":"0.1.0","db_revision":"fcd812f39f71"} 200` (the version and revision are those of 2026-12-19), `miles serve exited with 0`, `outside connections: 0`, `rows: none` | cli | ✅ auto: POST gave 405; health gave 200 with revision `fcd812f39f71`; no rows; 0 outside connections |
| A call cut off before the start is marked `unknown` and keeps its cost; a finished one is untouched | `. "$TEMP/miles-issue93/env.sh"; fresh; db add 38380 started; db add 7600 ok; db show; start; db show; stop` | `rows: started 38380; ok 7600`, `started`, `rows: unknown 38380; ok 7600`, `miles serve exited with 0`, `outside connections: 0` | cli | ✅ auto: `started 38380` became `unknown 38380`, `ok 7600` unchanged; 0 outside connections |
| If marking cut-off calls fails, MILES doesn't start, and it lets go of the database file | `. "$TEMP/miles-issue93/env.sh"; fresh; db add 38380 started; db block; start; why; db show; mv "$T/data/miles.db" "$T/data/moved.db" && echo released` | `did not start`, `sqlalchemy.exc.IntegrityError: (sqlite3.IntegrityError) made-up failure`, `MILES could not start: the server failed during startup. The error is above.`, `miles serve exited with 1`, `rows: started 38380`, `released` | cli | ✅ auto: did not start; `IntegrityError` shown; exit 1; row still `started 38380`; file released |
| With an unusable proxy setting, MILES doesn't start. It names only the kind of error, and shows neither the key nor the proxy password | `. "$TEMP/miles-issue93/env.sh"; export MILES_ANTHROPIC_API_KEY=sk-ant-invented-000 HTTPS_PROXY=ftp://someone:made-up-pass@127.0.0.1:9; fresh; start; why; leaks` | `did not start`, `AttributeError: 'SyncHttpxClientWrapper' object has no attribute '_state'` (the SDK's harmless clean-up message), `miles.ai.service.ClientBuildFailed: the Claude client could not be built (ValueError)`, `MILES could not start: the server failed during startup. The error is above.`, `miles serve exited with 1`, `leaks: 0` | cli | ✅ auto: did not start; `ClientBuildFailed (ValueError)` and the clean-up `AttributeError` shown; exit 1; 0 leaks |

### Verification run

- Commit: 6ec2eaa · Date: 2026-12-19 · Result: PASS
- ✅ 11 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Recommendation

**Ready to merge** once Verify has run §7. No further changes are needed on this branch; the follow-ups in §6.1 can wait.
