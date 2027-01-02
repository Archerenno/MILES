# Manual Task Routes Testing (dev/test-only)

Covers the task and list routes of `miles.api.tasks`, and the lock and catch-up that every task request goes through (PR #507, issue #189). No screen uses them yet. The rules behind them are in [`task-ordering-service.md`](task-ordering-service.md), [`task-parents.md`](task-parents.md) and [`recurring-tasks.md`](recurring-tasks.md).

Run everything in Git Bash (or any bash shell) from the worktree root, after `npm run setup`. Each live row starts the real app on a free port with its own new temporary database, and stops it again. All data is made up. Lines from `uv` that start with `warning:` don't matter. Run this block once; it must end with `ready`.

```bash
W="${TEMP:-/tmp}/miles-pr507"
mkdir -p "$W"
cat > "$W/env.sh" <<EOF
cd "$PWD"
W="$W"
EOF
cat >> "$W/env.sh" <<'EOF'
[ ! -e .env ] || { echo "STOP: this checkout has a .env file"; exit 1; }
# start: the real app on a new temporary database and a free port. stop: ends it.
start() {
  T="$(mktemp -d "$W/run.XXXXXX")" || { echo "STOP: no temporary folder"; exit 1; }
  export MILES_DB_PATH="$T/miles.db" MILES_PRIVATE_DIR="$T/private"
  export MILES_PORT="$(uv run python -c "import socket; s = socket.socket(); s.bind(('127.0.0.1', 0)); print(s.getsockname()[1])" | tr -d '\r')"
  BASE_URL="http://127.0.0.1:${MILES_PORT:?}"
  uv run miles serve > "$T/app.log" 2>&1 & P=$!
  for i in $(seq 60); do curl -s -o /dev/null "$BASE_URL/api/health" && return; sleep 0.5; done
  echo "did not start"
}
stop() { kill $P; wait $P 2>/dev/null; true; }
# call METHOD PATH [JSON]: prints the status, then the answer.
call() { curl -s -w '\n%{http_code}\n' -X "$1" -H "Content-Type: application/json" ${3:+-d "$3"} "$BASE_URL/api$2" | uv run python "$W/show.py"; }
add() { call POST /tasks "{\"title\":\"$1\"${2:+,$2}}"; }
# sql QUERY: prints the rows stored in the app's database.
sql() { uv run python -c "import os, sqlite3, sys; print(sqlite3.connect(os.environ['MILES_DB_PATH']).execute(sys.argv[1]).fetchall())" "$1"; }
AGE="select julianday('now', 'localtime', 'start of day') - julianday(due_date) from task"
EOF
cat > "$W/show.py" <<'PY'
# Prints the status, then a short form of the answer: a task without its
# timestamps and empty fields, anything else as it came.
import json, sys
*body, status = sys.stdin.read().strip().split("\n")
data = json.loads("\n".join(body))
def short(x):
    if isinstance(x, list):
        return [short(y) for y in x]
    if isinstance(x, dict) and "is_unit" in x:
        return {k: short(v) for k, v in x.items() if k not in ("created_at", "updated_at") and v not in (None, "", [])}
    return x
print(status, json.dumps(short(data)))
PY
cat > "$W/repeat.py" <<'PY'
# repeat.py AGO: a daily "skip to next" task first due AGO days ago, written
# straight to the app's database, because no route can make one yet.
import sys
from datetime import timedelta
from sqlmodel import Session
from miles.config import load_settings
from miles.db import create_db_engine
from miles.tasks import service
from miles.tasks.clock import Clock, FixedClock
first = Clock().today() - timedelta(days=int(sys.argv[1]))
with Session(create_db_engine(load_settings())) as db:
    task = service.create_inbox_task(db, "Water plants")
    service.update_task(db, task.id, clock=FixedClock(first), due_date=first, recurrence=service.Repeat("day", 1), overdue_policy="skip_to_next")
    db.commit()
PY
cat > "$W/hold.py" <<'PY'
# Keeps the database locked for 12 seconds, as another program could.
import os, sqlite3, time
db = sqlite3.connect(os.environ["MILES_DB_PATH"], isolation_level=None)
db.execute("BEGIN IMMEDIATE")
time.sleep(12)
PY
echo ready
```

`call` prints the status and then the answer. For a task it leaves out the two timestamps and every empty field. A backslash before a `|` in a command is only for the table: leave it out. When finished, `rm -rf "${TEMP:-/tmp}/miles-pr507"`.

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | A title alone makes an inbox task. The title is trimmed; notes are kept as typed, tags are trimmed, lower-cased and sorted, and a due date without a type is `soft` | `. "${TEMP:-/tmp}/miles-pr507/env.sh"; start; add "  Book the hall  "; add Call '"notes":" as typed ","due_date":"2031-06-03","rough_minutes":20,"tags":[" Laptop ","desk"]'; call GET /tasks/2; stop` | `201` with `"title": "Book the hall"`, `"place": "inbox"`, `"position": 0`. Then `201` and `200` with the same task 2: `"notes": " as typed "`, `"position": 1`, `"due_date": "2031-06-03"`, `"deadline_type": "soft"`, `"rough_minutes": 20`, `"tags": ["desk", "laptop"]` | cli |
| 2 | Subtasks are shown under their parent in order, and deleting the parent deletes them | `. "${TEMP:-/tmp}/miles-pr507/env.sh"; start; add Parent; add First '"parent_id":1'; add Second '"parent_id":1'; call GET /tasks/1; call DELETE /tasks/1; call GET /tasks/2; stop` | Three `201`; then `200` with `"is_unit": false` and `subtasks` holding `First` (`"position": 0`) and `Second` (`"position": 1`); `200 {"deleted": 1}`; `404 {"detail": "That task no longer exists.", "code": "not_found"}` | cli |
| 3 | Triage: an inbox task moved to before the second task of a three-task list is second there, and both orders have no gap | `. "${TEMP:-/tmp}/miles-pr507/env.sh"; start; call POST /lists '{"name":"Work"}'; for t in a b c; do add $t; done; for i in 1 2 3; do call POST /tasks/$i/move '{"to":{"place":"list","list_id":1},"before_id":null}'; done; for t in x moved y; do add $t; done; call POST /tasks/5/move '{"to":{"place":"list","list_id":1},"before_id":2}'; sql "select title, place, position from task order by place, position"; stop` | The last two lines are `200` with `"title": "moved"`, `"list_id": 1`, `"position": 1`, and `[('x', 'inbox', 0), ('y', 'inbox', 1), ('a', 'list', 0), ('moved', 'list', 1), ('b', 'list', 2), ('c', 'list', 3)]` | cli |
| 4 | A task moves under a parent and back to the inbox | `. "${TEMP:-/tmp}/miles-pr507/env.sh"; start; add P; add C; call POST /tasks/2/move '{"to":{"place":"subtask","parent_id":1},"before_id":null}'; call POST /tasks/2/move '{"to":{"place":"inbox"},"before_id":1}'; stop` | Two `201`; `200` with `"place": "subtask"`, `"parent_id": 1`, `"position": 0`; `200` with `"place": "inbox"`, `"position": 0` | cli |
| 5 | Lists are created, renamed, moved and deleted | `. "${TEMP:-/tmp}/miles-pr507/env.sh"; start; call POST /lists '{"name":" First "}'; call POST /lists '{"name":"Second"}'; call PATCH /lists/1 '{"name":" Renamed "}'; call POST /lists/2/move '{"before_id":1}'; call POST /lists/2/move '{"before_id":null}'; call DELETE /lists/1; call DELETE /lists/1; stop` | `201 {"id": 1, "name": "First", "position": 0}`, `201 {"id": 2, "name": "Second", "position": 1}`, `200 {"id": 1, "name": "Renamed", "position": 0}`, `200 {"id": 2, "name": "Second", "position": 0}`, `200 {"id": 2, "name": "Second", "position": 1}`, `200 {"deleted": 1}`, `404 {"detail": "That list no longer exists.", "code": "not_found"}` | cli |
| 6 | An outdated order, a list with an open task and a name already used are refused and change nothing | `. "${TEMP:-/tmp}/miles-pr507/env.sh"; start; call POST /lists '{"name":"Work"}'; call POST /lists '{"name":"Home"}'; add Open; call POST /tasks/1/move '{"to":{"place":"list","list_id":1},"before_id":null}'; add Loose; call POST /tasks/2/move '{"to":{"place":"list","list_id":2},"before_id":2}'; call DELETE /lists/1; call POST /lists '{"name":"HOME"}'; sql "select title, list_id, position from task"; sql "select name from task_list"; stop` | After five successful lines: `409` with `stale_order`, `409` with `list_not_empty`, `409` with `list_name_taken`, `[('Open', 1, 0), ('Loose', None, 0)]`, `[('Home',), ('Work',)]` | cli |
| 7 | An invalid request names the field, doesn't repeat what was sent and stores nothing | `. "${TEMP:-/tmp}/miles-pr507/env.sh"; start; for b in '{"title":"  "}' '{"title":"T","colour":"ZQ"}' '{"title":"T","due_date":"2031-06-03T00:00:00Z"}' '{"title":"T","due_date":"1999-12-31"}' '{"title":"T","deadline_type":"hard"}'; do call POST /tasks "$b"; done; add T; call POST /tasks/1/move '{"to":{"place":"ZQ"},"before_id":null}'; call POST /tasks/1/move '{"to":{"place":"inbox"}}'; sql "select count(*) from task"; stop` | Five `422` with `validation_failed`, whose `loc` and `msg` are: `title`, `String should have at least 1 character`; `colour`, `Extra inputs are not permitted`; `due_date`, `This must be a real day, as YYYY-MM-DD.`; `due_date`, `A due date must be between 2000 and 2100.`; `deadline_type`, `A deadline type needs a due date.` Then a `201`, a `422` for `to` (`The place is inbox, list or subtask.`), a `422` for `before_id` (`Field required`), and `[(1,)]`. No answer contains `ZQ` | cli |
| 8 | Reading a missed daily "skip to next" task brings it up to today, stores that, and shows its ten newest missed dates | `. "${TEMP:-/tmp}/miles-pr507/env.sh"; start; uv run python "$W/repeat.py" 12; sql "$AGE"; call GET /tasks/1; sql "$AGE"; stop` | `[(12.0,)]`; `200` with today as `due_date` and ten `occurrences`, all `missed`, from yesterday back to ten days ago, each with `closed_on` one day after its `due_date`; `[(0.0,)]` | cli |
| 9 | Catch-up is kept even when the request itself is refused | `. "${TEMP:-/tmp}/miles-pr507/env.sh"; start; uv run python "$W/repeat.py" 3; call DELETE /tasks/99; sql "select count(*) from task_occurrence"; stop` | `404` with `not_found`, then `[(3,)]` | cli |
| 10 | Twenty moves at the same time leave every position once, with no gap | `. "${TEMP:-/tmp}/miles-pr507/env.sh"; start; call POST /lists '{"name":"Work"}'; for i in $(seq 21); do add t$i; call POST /tasks/$i/move '{"to":{"place":"list","list_id":1},"before_id":null}'; done > /dev/null; for i in $(seq 20); do curl -s -o /dev/null -w '%{http_code}\n' -H "Content-Type: application/json" -d "{\"to\":{\"place\":\"list\",\"list_id\":1},\"before_id\":$((i % 20 + 1))}" "$BASE_URL/api/tasks/$i/move" & done \| sort \| uniq -c; sql "select count(*), count(distinct position), min(position), max(position) from task where list_id = 1"; stop` | A `201` for the list, `20 200`, then `[(21, 21, 0, 20)]` | cli |
| 11 | Sixty creates at the same time all finish | `. "${TEMP:-/tmp}/miles-pr507/env.sh"; start; for i in $(seq 60); do curl -s -m 30 -o /dev/null -w '%{http_code}\n' -H "Content-Type: application/json" -d '{"title":"t"}' "$BASE_URL/api/tasks" & done \| sort \| uniq -c; sql "select count(*), count(distinct position), max(position) from task"; stop` | `60 201` within 30 seconds, then `[(60, 60, 59)]` | cli |
| 12 | A title isn't in the app's log | `. "${TEMP:-/tmp}/miles-pr507/env.sh"; start; add ZQmarker; add T '"due_date":"ZQ"'; grep -c "/api/tasks" "$T/app.log"; grep -c ZQ "$T/app.log"; stop` | A `201`, a `422`, `2`, `0` | cli |
| 13 | While another program holds the database, a create fails without storing anything or logging the title, and the next one works | `. "${TEMP:-/tmp}/miles-pr507/env.sh"; start; uv run python "$W/hold.py" & H=$!; sleep 3; curl -s -w ' %{http_code}\n' -H "Content-Type: application/json" -d '{"title":"ZQmarker"}' "$BASE_URL/api/tasks"; wait $H; add Next; grep -c ZQ "$T/app.log"; stop` | `Internal Server Error 500` after about 5 seconds, then `201` with `"id": 1`, `"title": "Next"`, `"position": 0`, then `0` | cli |
| 14 | The docs hold the write conventions and the routes | `for f in docs/conventions/backend.md:'^- \*\*Write routes' docs/conventions/backend.md:'^- \*\*Task routes' src/miles/api/__init__.py:'never ``204``'; do grep -c "${f#*:}" "${f%%:*}"; done; grep -oE '(POST\|GET\|PATCH\|DELETE) /api/(tasks\|lists)[a-z/{}]*' docs/architecture.md \| wc -l` | `1`, `1`, `1`, `8` | cli |
