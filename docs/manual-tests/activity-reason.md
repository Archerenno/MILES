# Manual Activity Reason Testing (dev/test-only)

Covers `POST /api/activity/{id}/reason` and `set_reason` (PR #248, issue #228). Extends "Manual Activity Reading Testing" in `docs/TESTING_AND_EVALUATION.md` and replaces none of its rows.

Run everything in Git Bash on Windows from the worktree root, after `npm run setup`. Each row starts the real app on a free port with its own new temporary database, and stops it again. All data is invented and lives in `$TEMP/miles-pr248`, never in a real database. Every script sets its own database path inside that folder and stops if it can't. Run this block once; it must end with `ready`.

```bash
W="$(cygpath -m "${TEMP:?}")/miles-pr248"
rm -rf "$W" && mkdir -p "$W"

cat > "$W/env.sh" <<EOF
cd "$(cygpath -m "$PWD")"
W="$W"
EOF

cat >> "$W/env.sh" <<'EOF'
unset VIRTUAL_ENV
[ ! -e .env ] || { echo "STOP: this checkout has a .env file"; exit 1; }
export MILES_DB_PATH="$W/unused/miles.db" MILES_PRIVATE_DIR="$W/unused/private"
py() { .venv/Scripts/python "$@" | tr -d '\r'; }
# start NAME: a new database with three invented entries, and the app on it.
# Entries 1 and 3 have no answer. Entry 2 is a lapse.
start() {
  NAME="${1:?start needs a name}"; rm -rf "$W/$NAME"
  py "$W/seed.py" "$NAME"; serve
}
# serve: the app on the database that start made.
serve() {
  export MILES_DB_PATH="$W/${NAME:?}/miles.db" MILES_PRIVATE_DIR="$W/${NAME:?}/private"
  [ -f "$MILES_DB_PATH" ] || { echo "STOP: no temporary database"; exit 1; }
  export MILES_PORT="$(py -c "import socket; s = socket.socket(); s.bind(('127.0.0.1', 0)); print(s.getsockname()[1])")"
  BASE_URL="http://127.0.0.1:${MILES_PORT:?}"; LOG="$W/$NAME.log"
  .venv/Scripts/miles serve >> "$LOG" 2>&1 & P=$!
  for i in $(seq 60); do curl -s -o /dev/null "$BASE_URL/api/health" && return; sleep 0.5; done
  echo "did not start"
}
stop() { kill $P; wait $P 2>/dev/null; true; }
# answer ID JSON: sends an answer, and prints the reply and its status.
answer() { curl -s -w " %{http_code}\n" -H "Content-Type: application/json" -d "$2" "$BASE_URL/api/activity/$1/reason"; }
# rows: every column of every stored entry, one line each.
rows() { py "$W/rows.py" "$NAME"; }
EOF

cat > "$W/tempdb.py" <<'EOF'
# The temporary database called NAME, next to this script. Never any other one.
import os, re, sys
from pathlib import Path

if len(sys.argv) < 2 or not re.fullmatch(r"[a-z]+", sys.argv[1]):
    sys.exit("STOP: give the name of a temporary database")
FOLDER = Path(__file__).resolve().parent / sys.argv[1]
DB = FOLDER / "miles.db"
os.environ["MILES_DB_PATH"] = str(DB)
os.environ["MILES_PRIVATE_DIR"] = str(FOLDER / "private")
EOF

cat > "$W/seed.py" <<'EOF'
# Stores three invented entries, all logged at 2031-01-10 03:00 UTC.
from tempdb import DB
from datetime import UTC, date, datetime, timedelta, timezone
from sqlmodel import Session
from miles.activity.entries import add_entry
from miles.config import Settings
from miles.db import base, create_db_engine
from miles.db.migrate import migrate_to_head

settings = Settings()
assert settings.db_path == DB
migrate_to_head(settings)
base.utc_now = lambda: datetime(2031, 1, 10, 3, tzinfo=UTC)
engine = create_db_engine(settings)
zone = timezone(timedelta(hours=13))
with Session(engine) as session:
    add_entry(session, "section_opened", zone=zone, item=("section", "invented-item"), duration_seconds=90)
    session.flush()
    add_entry(session, "lapse", reason="tired", day=date(2031, 1, 2))
    session.flush()
    add_entry(session, "section_opened", zone=zone)
    session.commit()
engine.dispose()
EOF

cat > "$W/rows.py" <<'EOF'
# Prints every stored entry. An updated_at that moved from the seeded time shows as MOVED.
from tempdb import DB
import sqlite3
db = sqlite3.connect(f"{DB.as_uri()}?mode=ro", uri=True)
db.row_factory = sqlite3.Row
for row in db.execute("SELECT * FROM activity_entry ORDER BY id"):
    values = dict(row)
    values["updated_at"] = "same" if values["updated_at"] == values["created_at"] else "MOVED"
    print(*[f"{name}={value}" for name, value in values.items() if value is not None])
EOF

cat > "$W/bad.py" <<'EOF'
# Usage: bad.py NAME BASE_URL. Sends wrong bodies and ids, and prints each reply.
from tempdb import DB
import json, sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen
MARKER = "zq_marker"
leaked = False
good = {"reason": "no_time"}
cases = [
    ("empty body", 1, {}), ("both null", 1, {"reason": None, "note": None}),
    ("blank note", 1, {"note": "  "}), ("unknown reason", 1, {"reason": MARKER}),
    ("lapse cause", 1, {"reason": "tired"}), ("501 characters", 1, {"note": MARKER + "x" * 492}),
    ("NUL in note", 1, {"note": MARKER + "\x00"}), ("half a character", 1, {"note": MARKER + "\ud800"}),
    ("number as note", 1, {"note": 987654}), ("misspelt note", 1, {"reason": "no_time", "notes": MARKER}),
    ("a list", 1, [MARKER]), ("id 0", 0, good), ("id too large", 2**63, good), ("id not a number", MARKER, good),
]
for label, entry, body in cases:
    request = Request(f"{sys.argv[2]}/api/activity/{entry}/reason", json.dumps(body).encode(),
                      {"Content-Type": "application/json"})
    try:
        status, text = 200, urlopen(request).read().decode()
    except HTTPError as error:
        status, text = error.code, error.read().decode()
    leaked = leaked or any(value in text for value in (MARKER, "tired", "987654", str(2**63)))
    reply = json.loads(text)
    print(f"{label} -> {status} {reply.get('code')} {[(e['loc'], e['msg']) for e in reply.get('errors', [])]}")
print("repeated a sent value:", leaked)
EOF

cat > "$W/race.py" <<'EOF'
# Usage: race.py NAME BASE_URL. Sends eight different answers to entry 1 at the same moment.
from tempdb import DB
import json, sqlite3, sys
from threading import Barrier, Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen
barrier, replies = Barrier(8), {}
def send(number):
    request = Request(f"{sys.argv[2]}/api/activity/1/reason", json.dumps({"note": f"Invented {number}"}).encode(),
                      {"Content-Type": "application/json"})
    barrier.wait()
    try:
        replies[number] = urlopen(request).status
    except HTTPError as error:
        replies[number] = error.code
threads = [Thread(target=send, args=(number,)) for number in range(8)]
for thread in threads: thread.start()
for thread in threads: thread.join()
print("statuses:", *sorted(replies.values()))
db = sqlite3.connect(f"{DB.as_uri()}?mode=ro", uri=True)
stored = db.execute("SELECT note FROM activity_entry WHERE id = 1").fetchone()[0]
print("the stored note is the winner's:", [f"Invented {n}" for n, status in replies.items() if status == 200] == [stored])
EOF

cat > "$W/lock.py" <<'EOF'
# Takes the write lock without waiting, then lets go. Changes nothing.
from tempdb import DB
import sqlite3
db = sqlite3.connect(f"{DB.as_uri()}?mode=rw", uri=True, timeout=0, isolation_level=None)
db.execute("BEGIN IMMEDIATE")
db.execute("ROLLBACK")
print("another program can write")
EOF

cat > "$W/busy.py" <<'EOF'
# Usage: busy.py NAME BASE_URL. Answers entry 1 while another program is reading, then again after it stops.
from tempdb import DB
import json, sqlite3, sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen
def send(path, body):
    request = Request(f"{sys.argv[2]}/api/activity/{path}", json.dumps(body).encode(), {"Content-Type": "application/json"})
    try:
        return urlopen(request).status
    except HTTPError as error:
        return error.code
def stored():
    db = sqlite3.connect(f"{DB.as_uri()}?mode=ro", uri=True)
    return db.execute("SELECT reason, note FROM activity_entry WHERE id = 1").fetchone()
answer = {"reason": "no_time", "note": "Invented note"}
reader = sqlite3.connect(f"{DB.as_uri()}?mode=ro", uri=True, isolation_level=None)
reader.execute("BEGIN")
reader.execute("SELECT * FROM activity_entry").fetchall()
print("while reading:", send("1/reason", answer))
reader.close()
print("another save:", send("section-opens", {"section": "invented"}), "stored:", stored())
print("sent again:", send("1/reason", answer), "stored:", stored())
EOF

. "$W/env.sh" && echo ready
```

- Each row makes its own database, so the rows can run in any order and be repeated.
- `rows` prints only the columns that are set. `updated_at=same` means the entry hasn't changed since it was stored.
- When finished: `rm -rf "$TEMP/miles-pr248"`.

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | A reason alone is stored, returned and read back | `. "$TEMP/miles-pr248/env.sh"; start reason; answer 3 '{"reason":"no_time"}'; curl -s "$BASE_URL/api/activity?before=4" \| py -c "import json, sys; e = json.load(sys.stdin)['entries'][0]; print(e['id'], e['reason'], e['note'])"; stop` | One JSON entry with `"id":3`, `"kind":"section_opened"`, `"reason":"no_time"` and `"note":null`, followed by ` 200`. Then `3 no_time None` | cli |
| 2 | A note alone is stored, without the spaces around it | `. "$TEMP/miles-pr248/env.sh"; start note; answer 3 '{"note":"  Invented note  "}'; rows \| tail -1 \| grep -o "note=.*"; stop` | JSON with `"reason":null` and `"note":"Invented note"`, followed by ` 200`. Then `note=Invented note` | cli |
| 3 | Answering changes only the reason, the note and the update time, and no other entry | `. "$TEMP/miles-pr248/env.sh"; start both; rows > "$W/before.txt"; answer 1 '{"reason":"rule_wrong","note":"Invented note"}' > /dev/null; rows > "$W/after.txt"; diff <(tr ' ' '\n' < "$W/before.txt") <(tr ' ' '\n' < "$W/after.txt"); stop` | The only `<` line is `< updated_at=same`. The only `>` lines are `> updated_at=MOVED`, `> reason=rule_wrong`, `> note=Invented` and `> note` (the note's two words) | cli |
| 4 | A blank note sent with a reason is stored as no note | `. "$TEMP/miles-pr248/env.sh"; start blank; answer 3 '{"reason":"wrong_timing","note":"   "}'; stop` | JSON with `"reason":"wrong_timing"` and `"note":null`, followed by ` 200` | cli |
| 5 | A note of exactly 500 characters, with spaces around it, is accepted | `. "$TEMP/miles-pr248/env.sh"; start long; answer 3 "{\"note\":\" $(printf 'x%.0s' $(seq 500)) \"}" \| grep -o '"note":"x*"' \| tr -cd x \| wc -c; stop` | `500` | cli |
| 6 | A second answer is refused and changes nothing, even when it's the same one or only adds the missing note | `. "$TEMP/miles-pr248/env.sh"; start twice; answer 1 '{"reason":"no_time"}' > /dev/null; rows > "$W/before.txt"; answer 1 '{"reason":"no_time"}'; answer 1 '{"note":"Invented note"}'; answer 1 '{"reason":"rule_wrong"}'; rows \| diff "$W/before.txt" - && echo unchanged; stop` | Three times `{"detail":"This entry already has a reason or a note.","code":"already_answered"} 409`, then `unchanged` | cli |
| 7 | A lapse can't be answered | `. "$TEMP/miles-pr248/env.sh"; start lapse; answer 2 '{"note":"Invented note"}'; rows \| sed -n 2p; stop` | `{"detail":"This entry already has a reason or a note.","code":"already_answered"} 409`. Then the lapse, with `reason=tired`, `updated_at=same` and no `note=` | cli |
| 8 | An unknown entry is a 404 | `. "$TEMP/miles-pr248/env.sh"; start unknown; answer 99 '{"reason":"no_time"}'; stop` | `{"detail":"There is no such activity entry.","code":"not_found"} 404` | cli |
| 9 | Wrong bodies and ids are refused, no reply repeats what was sent, and nothing is stored | `. "$TEMP/miles-pr248/env.sh"; start bad; py "$W/bad.py" bad "$BASE_URL"; rows \| grep -c "updated_at=same"; stop` | 16 lines. The first 14 each contain `-> 422 validation_failed`. `unknown reason` and `lapse cause` say `This isn't a known reason.`; `empty body`, `both null` and `blank note` say `Give a reason or a note.`; `misspelt note` names `notes`. Then `repeated a sent value: False` and `3` | cli |
| 10 | Of eight answers sent at the same moment, exactly one is stored | `. "$TEMP/miles-pr248/env.sh"; start race; py "$W/race.py" race "$BASE_URL"; stop` | `statuses: 200 409 409 409 409 409 409 409`, then `the stored note is the winner's: True` | cli |
| 11 | A refused answer doesn't keep the database locked | `. "$TEMP/miles-pr248/env.sh"; start lock; answer 99 '{"reason":"no_time"}' > /dev/null; py "$W/lock.py" lock; answer 2 '{"reason":"no_time"}' > /dev/null; py "$W/lock.py" lock; stop` | `another program can write`, twice | cli |
| 12 | An answer survives a restart and still can't be changed | `. "$TEMP/miles-pr248/env.sh"; start restart; answer 1 '{"note":"Invented note"}' > /dev/null; stop; serve; curl -s "$BASE_URL/api/activity" \| grep -c "Invented note"; answer 1 '{"reason":"no_time"}'; stop` | `1`, then `{"detail":"This entry already has a reason or a note.","code":"already_answered"} 409` | cli |
| 13 | The app's log shows the request, but no reason or note | `. "$TEMP/miles-pr248/env.sh"; rm -f "$W/log.log"; start log; answer 1 '{"reason":"rule_wrong","note":"Invented note"}' > /dev/null; answer 1 '{"note":"Invented note"}' > /dev/null; answer 1 '{"notes":"Invented note"}' > /dev/null; stop; grep -c "POST /api/activity/1/reason" "$LOG"; grep -cE "Invented\|rule_wrong" "$LOG"` | `3`, then `0` | cli |
| 14 | The automated cases pass, including the guard that allows no other update and no delete | `. "$TEMP/miles-pr248/env.sh"; uv run pytest -q tests/test_activity_reasons.py tests/test_api_activity_reason.py tests/test_activity_append_only.py` | `152 passed`; none fail. One warning is normal | cli |
| 15 | An answer that got a 500, because another program was reading, isn't stored by a later save and can be sent again | `. "$TEMP/miles-pr248/env.sh"; start busy; py "$W/busy.py" busy "$BASE_URL"; stop` (takes about 5 seconds) | `while reading: 500`, then `another save: 201 stored: (None, None)`, then `sent again: 200 stored: ('no_time', 'Invented note')` | cli |
