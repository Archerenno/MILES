# Manual Focus Timer Routes Testing (dev/test-only)

Covers `/api/timer` and the activity entry for a finished run (PR #307, issue #289). The timer line and its shortcuts call these routes ([`focus-timer-readout.md`](focus-timer-readout.md)). The timer's own rules are in [`focus-timer-runs.md`](focus-timer-runs.md), and the commit guard in [`commit-guard.md`](commit-guard.md).

Run everything in Git Bash on Windows from the worktree root, after `npm run setup`. Each row starts the real app on a free port with its own new database in `$TEMP/miles-pr307`, and stops it again. All data is invented. Run this block once; it must end with `ready`.

```bash
W="$(cygpath -m "${TEMP:?}")/miles-pr307"
mkdir -p "$W"

cat > "$W/env.sh" <<EOF
cd "$(cygpath -m "$PWD")"
W="$W"
EOF

cat >> "$W/env.sh" <<'EOF'
unset VIRTUAL_ENV MILES_ANTHROPIC_API_KEY
[ ! -e .env ] || { echo "STOP: this checkout has a .env file"; exit 1; }
# Until new runs, the database path is one that can't be opened.
export MILES_DB_PATH="$W/no-such-folder/none.db" MILES_PRIVATE_DIR="$W/private"
# new NAME: a new folder and empty database, and the app on it.
# again: the app on the same database.
new() {
  D="$(cygpath -m "$(mktemp -d "$W/$1.XXXXXX")")"
  export MILES_DB_PATH="$D/miles.db" MILES_PRIVATE_DIR="$D/private"
  LOG="$D/log.txt"; again
}
again() {
  export MILES_PORT="$(.venv/Scripts/python -c "import socket; s = socket.socket(); s.bind(('127.0.0.1', 0)); print(s.getsockname()[1])" | tr -d '\r')"
  export BASE_URL="http://127.0.0.1:$MILES_PORT"
  .venv/Scripts/miles serve >> "$LOG" 2>&1 & P=$!
  for i in $(seq 60); do
    kill -0 $P 2>/dev/null || break
    curl -s -o /dev/null "$BASE_URL/api/health" && return
    sleep 0.5
  done
  echo "did not start"; exit 1
}
stop() { kill $P; wait $P 2>/dev/null; true; }
# t STEP...: each step in turn, one printed line per step.
t() { .venv/Scripts/python "$W/timer.py" "$@" | tr -d '\r'; }
EOF

cat > "$W/timer.py" <<'EOF'
"""Steps: get | keys | ACTION | ACTION=JSON | back=MINUTES | entries | rows | drop."""
import json, os, sqlite3, sys
from datetime import datetime, timedelta
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

DB = Path(os.environ["MILES_DB_PATH"]).resolve()
if Path(__file__).resolve().parent not in DB.parents:
    sys.exit("STOP: the database isn't in this test's folder")


def call(path, body=None):
    request = Request(os.environ["BASE_URL"] + path)
    if body is not None:
        request.data = body.encode()
        request.add_header("Content-Type", "application/json")
    try:
        with urlopen(request) as answer:
            return answer.status, json.load(answer)
    except HTTPError as error:
        return error.code, json.load(error)


def minutes(seconds):
    return None if seconds is None else seconds // 60


def show(status, body):
    if status != 200:
        problems = [f"{e['loc']} {e['type']}" for e in body.get("errors", [])]
        print(status, body["code"], *problems)
        return
    print(
        f"{body['state']} run={body['run_id']} pause={body['pause_kind']}"
        f" on_task={minutes(body['on_task_seconds'])}"
        f" interval={minutes(body['interval_seconds'])}"
    )


def sql(statement, *values):
    connection = sqlite3.connect(DB)
    try:
        with connection:
            return connection.execute(statement, values).fetchall()
    finally:
        connection.close()


def plain(value):
    return datetime.fromisoformat(value).replace(tzinfo=None)


def back(amount):
    """Pretend everything so far happened AMOUNT minutes earlier."""
    for table in ("work_run", "work_pause"):
        for row, start, end in sql(f"SELECT id, started_at, ended_at FROM {table}"):
            moved = [
                value
                and (plain(value) - timedelta(minutes=amount)).strftime(
                    "%Y-%m-%d %H:%M:%S.%f"
                )
                for value in (start, end)
            ]
            sql(f"UPDATE {table} SET started_at = ?, ended_at = ? WHERE id = ?", *moved, row)


def entries():
    found = call("/api/activity?kind=work_run")[1]["entries"]
    starts = {str(i): plain(s) for i, s in sql("SELECT id, started_at FROM work_run")}
    print("entries", len(found), *(
        f"item={e['item']['type']}/{e['item']['id']}"
        f" minutes={minutes(e['duration_seconds'])}"
        f" at_start={plain(e['occurred_at']) == starts[e['item']['id']]}"
        for e in found
    ))


for step in sys.argv[1:]:
    name, _, value = step.partition("=")
    if name == "get":
        show(*call("/api/timer"))
    elif name == "keys":
        print(*call("/api/timer")[1])
    elif name == "back":
        back(int(value))
        print("back", value)
    elif name == "drop":
        sql("DROP TABLE activity_entry")
        print("dropped")
    elif name == "rows":
        runs = sql("SELECT id, end_kind FROM work_run ORDER BY id")
        print("runs", runs, "pauses", sql("SELECT count(*) FROM work_pause")[0][0])
    elif name == "entries":
        entries()
    else:
        show(*call(f"/api/timer/{name}", value or "{}"))
EOF
echo ready
```

In the commands, each quoted step prints one line. `back=10` moves the stored times 10 minutes into the past, as if 10 minutes had gone by. `on_task` and `interval` are whole minutes. A semicolon under "Expected output" separates lines. When finished, delete the `miles-pr307` folder from your temporary folder.

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | With nothing running, the timer is idle and still gives every field | `. "$TEMP/miles-pr307/env.sh"; new idle; t get keys; stop` | `idle run=None pause=None on_task=None interval=None`; `state as_of run_id started_at pause_kind stretch_started_at on_task_seconds interval_seconds warn_in_seconds flag_in_seconds fix_max_minutes` | cli |
| 2 | A run goes from start to stop. Only the stop adds an activity entry, with the time on task and the run's start | `. "$TEMP/miles-pr307/env.sh"; new run; t start back=10 'pause={"kind":"off_task"}' back=5 resume entries back=7 stop entries get; stop` | `running run=1 pause=None on_task=0 interval=0`; `back 10`; `paused run=1 pause=off_task on_task=10 interval=10`; `back 5`; `running run=1 pause=None on_task=10 interval=0`; `entries 0`; `back 7`; `idle run=None pause=None on_task=None interval=None`; `entries 1 item=work_run/1 minutes=17 at_start=True`; the same `idle` line | cli |
| 3 | A needs pause doesn't restart the 15-minute interval | `. "$TEMP/miles-pr307/env.sh"; new needs; t start back=10 'pause={"kind":"needs"}' back=5 resume; stop` | The last line is `running run=1 pause=None on_task=10 interval=10` | cli |
| 4 | An action that doesn't fit is a 409 with a fixed code, and stores nothing | `. "$TEMP/miles-pr307/env.sh"; new refused; t stop resume 'pause={"kind":"needs"}' 'fix={"minutes":0}' rows start start resume 'fix={"minutes":0}' 'pause={"kind":"needs"}' 'pause={"kind":"needs"}' rows entries; stop` | Four times `409 timer_not_running`; `runs [] pauses 0`; `running run=1 pause=None on_task=0 interval=0`; `409 timer_already_running`; `409 timer_not_paused`; `409 timer_not_flagged`; `paused run=1 pause=needs on_task=0 interval=0`; `409 timer_already_paused`; `runs [(1, None)] pauses 1`; `entries 0` | cli |
| 5 | A run left going for over 4 hours is flagged, refuses everything but a fix, and adds no entry until then | `. "$TEMP/miles-pr307/env.sh"; new flagged; t start back=241 get start 'pause={"kind":"needs"}' resume stop entries 'fix={"minutes":25}' entries rows; stop` | `running run=1 pause=None on_task=0 interval=0`; `back 241`; `flagged run=1 pause=None on_task=0 interval=0`; four times `409 timer_needs_fix`; `entries 0`; `idle run=None pause=None on_task=None interval=None`; `entries 1 item=work_run/1 minutes=25 at_start=True`; `runs [(1, 'fixed')] pauses 0` | cli |
| 6 | A run fixed days later is still recorded | `. "$TEMP/miles-pr307/env.sh"; new late; t start back=4320 'fix={"minutes":0}' entries; stop` | The last two lines are `idle run=None pause=None on_task=None interval=None` and `entries 1 item=work_run/1 minutes=0 at_start=True` | cli |
| 7 | A body with an extra field, or a wrong or missing value, is refused, stores nothing and repeats nothing sent | `. "$TEMP/miles-pr307/env.sh"; new bodies; t 'start={"at":"zebra"}' 'pause={}' 'pause={"kind":"zebra"}' 'fix={}' 'fix={"minutes":"5"}' 'fix={"minutes":241}' rows; curl -s -X POST -H "Content-Type: application/json" -d '{"kind":"zebra"}' "$BASE_URL/api/timer/pause" \| grep -c zebra; stop` | Six times `422 validation_failed`, with `['at'] extra_forbidden`, `['kind'] missing`, `['kind'] literal_error`, `['minutes'] missing`, `['minutes'] int_type` and `['minutes'] less_than_equal`; `runs [] pauses 0`; `0` | cli |
| 8 | An open run is still open after the app restarts | `. "$TEMP/miles-pr307/env.sh"; new restart; t start back=20; stop; again; t get stop entries; stop` | `running run=1 pause=None on_task=0 interval=0`; `back 20`; `running run=1 pause=None on_task=20 interval=20`; `idle run=None pause=None on_task=None interval=None`; `entries 1 item=work_run/1 minutes=20 at_start=True` | cli |
| 9 | If the activity entry can't be stored, the stop still works | `. "$TEMP/miles-pr307/env.sh"; new lost; t start drop stop rows; stop; grep -c "An activity entry was not stored" "$LOG"` | `running run=1 pause=None on_task=0 interval=0`; `dropped`; `idle run=None pause=None on_task=None interval=None`; `runs [(1, 'stopped')] pauses 0`; `1` | cli |
| 10 | The automated cases pass, including the failed commit and the released lock | `. "$TEMP/miles-pr307/env.sh"; uv run pytest -q tests/test_api_timer.py tests/test_activity_entries.py` | The last line contains `passed` and no `failed` or `error` | cli |
| 11 | The docs describe the routes and the entry, and the old statements are gone | `grep -c "GET /api/timer" docs/architecture.md; grep -c "nothing calls .record. yet" docs/architecture.md; grep -c "one .work_run. entry per finished run" docs/TODO.md; grep -c "one entry per run and per pause" docs/TODO.md` | `1`; `0`; `1`; `0` | cli |
