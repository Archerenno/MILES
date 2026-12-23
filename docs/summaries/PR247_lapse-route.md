# PR #247: the lapse route

Issue #227 (T5 of epic #68). Plan: `plan/issue-227-lapse-route.md`. Approved in review after a fix for failed commits, and again after `main` was merged in. CI is green on `a1fbbed`.

## 1. Criticality
Criticality: med

- Technical risk: med. This is the first route that writes the owner's own history, and an entry can't be corrected or deleted from the app. A lapse stored on the wrong day would stay wrong after a revert. The change adds one service function and one route, has no migration, and automated tests cover every rule. It took more than one review round: earlier runs led to the fix for failed commits, and in this run the first round was declined for merge conflicts with `main` and the second approved the merge. Reverting puts things right today, because no screen calls the route yet, so no real lapses exist. Both merge conditions are met (§5.1).
- Design decisions: low. The owner can't see or reach any of this until the dialog (T11) exists. The choices in §3 are details of the request.
- Considered higher: high, for storing real data for the first time and for privacy. The first doesn't apply because the table's format was settled in #223 and holds no real entries until T11. The second doesn't apply because the notes can already be read through `GET /api/activity`, and #126, now merged, closes the remaining exposure.
- Criteria resting only on testing-table rows: none

## 2. What was built

**The problem.** MILES could store and read back a lapse (a moment when the owner broke one of their own rules), but there was no way to log one. This adds the backend half. The dialog that uses it is T11.

**What a request looks like.** The owner gives a cause and, if they like, a note, a day and a time. The cause alone is enough, so the dialog can save with one digit and Enter. The route is `POST /api/activity/lapses`, and it answers with the stored entry.

**How the day and time are worked out:**

| Given | Stored as |
|---|---|
| Nothing, or only today's date | now |
| A time, with or without today's date | that time today |
| An earlier day and a time | that time on that day |
| An earlier day only | that day, with the time left unknown rather than invented |

A future day or time is refused. "Today" is the computer's local day. The clock is read once per request, so a lapse logged at midnight can't mix two days. This logic is `add_lapse` in `src/miles/activity/lapses.py`, kept apart from the route so it can be tested without HTTP.

**When something is wrong.** A refused request stores nothing, and the answer says what rule was broken without repeating what was sent. If the database itself fails, the answer is a plain 500, so the dialog can tell the owner the lapse wasn't saved. The note doesn't appear in the answer or the log in either case.

**Compared with the plan.** One addition: if a commit fails, the route rolls back on the driver's connection, so a lapse that answered 500 can't be stored by a later request. `docs/architecture.md` is updated, and both #227 notes are gone from `docs/TODO.md`.

## 3. Design decisions

None changes how MILES works for the owner yet. These are the planner's assumptions (`ASSUMED:` in the plan), largest first. They will show through the T11 dialog, or to anything else that calls the route.

### 3.1 An unknown field is refused
If a request misspells `day`, ignoring the mistake would log a lapse for now that can't be corrected. It's refused with a 422 instead.

### 3.2 Empty isn't the same as absent
An empty `day` or `time` is refused as malformed. Leaving it out, or sending `null`, means "not given". T11 must therefore leave out an empty time field or send `null`, not `""`. An empty note is fine and is stored as no note.

### 3.3 A very old day is accepted
A day with no time is stored as given, however long ago, because the scope sets no limit. A mistyped year such as 0206 would be stored. With a time, a day too old to convert is refused.

### 3.4 Times skipped by daylight saving
When clocks go forward, 02:30 doesn't exist and is treated as 03:30. That moved time is the one compared with now, so for up to an hour after the change such a time can be refused as being in the future.

### 3.5 Where some errors point
Errors about the cause, note, time format or a future date carry the rule that was broken, but not which field it was (an empty `loc`, type `invalid_entry`). T11 shows one fixed error text, so it doesn't need the field.

## 4. Technical notes

### 4.1 Conventions
- The service checks the values; the route checks only types, required fields, the day's form and unknown fields. No rule is written twice.
- The route uses an ordinary session and `add_entry`, not `record`. `record` hides failures, and here the owner must learn that a lapse wasn't saved.
- Tests set the time zone by overriding `local_zone` in `src/miles/api/activity.py`, so no setting was added.

### 4.2 Risks and limits
- **Duplicates.** Sending the same request twice stores two lapses. Nobody asked for a duplicate check. T11 should stop a double press of Enter from sending twice, or the owner would see a lapse they can't remove.
- **A locked database.** If saving fails because something else is reading the database at that moment, the owner waits about 5 seconds and gets a 500. The route then rolls back, so that lapse is never stored and later saves work. Other ordinary sessions still have the general problem (in `docs/TODO.md`, from #225).
- **Test gap, from the review.** The test time zone (UTC+13) matches this computer's. If the zone override were lost, the tests would still pass here and fail only where the zone differs, as in CI.
- **A body that isn't valid UTF-8** gets FastAPI's own 400, not the MILES error body. It still stores nothing.

## 5. Before merging

### 5.1 Merge conditions, both met
#126 (the Host check) is merged, and #218 (copy the database before an upgrade) is closed as completed.

### 5.2 Conflicts with PR #248
The conflict with #246 is resolved on this branch. For #248, expect them in `src/miles/api/activity.py`, `docs/architecture.md` and `docs/TODO.md`. Keep every block. Once this PR and #248 are on one branch, run #248's `tests/test_activity_append_only.py` again, because it will then also cover `lapses.py`.

### 5.3 Anything else the human should check
The table in §7 hasn't been run since `main` was merged in, so every row is pending. All 11 rows passed on 2026-12-22 on the earlier commit `d5bdfd5`.

## 6. Docs updated

- `docs/architecture.md`, "Activity history": the route, and what happens when a commit fails.
- `docs/conventions/backend.md`, "Activity route": how to call the route and set the test time zone.
- `docs/TODO.md`: the two #227 notes are gone, the failed-commit entry names what already rolls back, and there are new entries for T11 and the time zone test gap.
- `docs/TESTING_AND_EVALUATION.md`: new section 59, from §7. PR #248 may add a section too, so whichever merges later renumbers its own.

## 7. Manual testing for this branch

Run everything in Git Bash on Windows from the worktree root, after `npm run setup`. Each row starts the real app on a free port with its own new database in `$TEMP/miles-pr247`, and stops it again. All data is invented. The scripts stop with `STOP:` if the database isn't inside that folder, so they can't reach a real one. Run this block once; it must end with `ready`.

```bash
W="$(cygpath -m "$TEMP")/miles-pr247"
rm -rf "$W" && mkdir -p "$W"

cat > "$W/env.sh" <<EOF
cd "$(cygpath -m "$PWD")"
W="$W"
EOF

cat >> "$W/env.sh" <<'EOF'
unset VIRTUAL_ENV MILES_ANTHROPIC_API_KEY
[ ! -e .env ] || { echo "STOP: this checkout has a .env file"; exit 1; }
# Until start runs, the database path is one that can't be opened.
export MILES_DB_PATH="$W/no-such-folder/none.db" MILES_PRIVATE_DIR="$W/private"
py() { .venv/Scripts/python "$@" | tr -d '\r'; }
# start NAME: a new empty database, and the real app on it at a free port.
start() {
  export MILES_DB_PATH="${W:?}/${1:?}/miles.db" MILES_PRIVATE_DIR="$W/$1/private"
  export MILES_PORT="$(py -c "import socket; s = socket.socket(); s.bind(('127.0.0.1', 0)); print(s.getsockname()[1])")"
  export BASE_URL="http://127.0.0.1:$MILES_PORT"; LOG="$W/$1.log"
  rm -rf "$W/$1"; mkdir -p "$W/$1"
  .venv/Scripts/miles serve > "$LOG" 2>&1 & P=$!
  for i in $(seq 60); do
    kill -0 $P 2>/dev/null || break
    curl -s -o /dev/null "$BASE_URL/api/health" && return
    sleep 0.5
  done
  echo "did not start"; exit 1
}
stop() { kill $P; wait $P 2>/dev/null; true; }
EOF

cat > "$W/common.py" <<'EOF'
# Shared by the scripts. Stops unless the database is inside this test's folder.
import json, os, sqlite3, sys
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
DB = Path(os.environ["MILES_DB_PATH"]).resolve()
if HERE not in DB.parents or not DB.is_file():
    sys.exit("STOP: MILES_DB_PATH isn't a database in this test's folder")
BASE_URL = os.environ["BASE_URL"]

def call(path, body=None):
    data = None if body is None else json.dumps(body).encode()
    request = Request(BASE_URL + path, data, {"Content-Type": "application/json"})
    try:
        with urlopen(request) as answer:
            return answer.status, answer.read().decode()
    except HTTPError as error:
        return error.code, error.read().decode()

def log(**body):
    status, text = call("/api/activity/lapses", {"cause": "tired"} | body)
    return status, json.loads(text)

def query(sql):
    db = sqlite3.connect(f"{DB.as_uri()}?mode=rw", uri=True)
    try:
        with db:
            return db.execute(sql).fetchall()
    finally:
        db.close()

def count():
    return query("SELECT count(*) FROM activity_entry")[0][0]
EOF

cat > "$W/cases.py" <<'EOF'
# Logs a lapse in each day and time form, and checks the answer and the read-back.
from datetime import UTC, datetime, timedelta
from common import call, json, log

now = datetime.now().astimezone()
today, earlier = now.date(), now.date() - timedelta(days=3)

def at(day, hour, minute):
    return datetime(day.year, day.month, day.day, hour, minute).astimezone(UTC)

cases = [
    ("cause alone", {}, today, "now"),
    ("day and time null", {"day": None, "time": None}, today, "now"),
    ("time only", {"time": "00:00"}, today, at(today, 0, 0)),
    ("today and time", {"day": str(today), "time": "00:00"}, today, at(today, 0, 0)),
    ("earlier day and time", {"day": str(earlier), "time": "21:05"}, earlier, at(earlier, 21, 5)),
    ("earlier day only", {"day": str(earlier)}, earlier, None),
    ("today only", {"day": str(today)}, today, "now"),
]
for name, body, day, expected in cases:
    status, entry = log(**body)
    got = entry["occurred_at"] and datetime.fromisoformat(entry["occurred_at"])
    if expected == "now":
        right = got is not None and abs(datetime.now(UTC) - got) < timedelta(seconds=10)
    else:
        right = got == expected
    def listed(on):
        return json.loads(call(f"/api/activity?kind=lapse&from={on}&to={on}")[1])["entries"]
    reads = entry in listed(day) and (day == today or entry not in listed(today))
    print(f"{name}: {status}, day right: {entry['day'] == str(day)}, "
          f"time right: {right}, reads back on that day only: {reads}")
EOF

cat > "$W/notes.py" <<'EOF'
# Sends notes and prints what was stored.
from common import log
for name, note in [("spaces around", "  Invented note \n"), ("empty", ""), ("blank", " \t "),
                   ("500 and spaces", "  " + "n" * 500 + "  ")]:
    status, entry = log(note=note)
    stored = entry["note"]
    print(f"{name}: {status}", repr(stored) if stored is None or len(stored) < 30 else f"{len(stored)} characters")
EOF

cat > "$W/bad.py" <<'EOF'
# Sends refused requests, each with a marked note.
from datetime import date, timedelta
from common import call, count, json
MARK = "zq_marker"
tomorrow = str(date.today() + timedelta(days=1))
cases = [
    ("no cause", {"cause": ...}), ("unknown cause", {"cause": MARK}),
    ("a skip reason as cause", {"cause": "no_time"}),
    ("future day", {"day": tomorrow}), ("future day and time", {"day": tomorrow, "time": "00:00"}),
    ("malformed day", {"day": MARK}), ("impossible day", {"day": "2026-02-30"}), ("empty day", {"day": ""}),
    ("malformed time", {"time": MARK}), ("time 24:00", {"time": "24:00"}), ("empty time", {"time": ""}),
    ("note of 501", {"note": MARK.ljust(501, "n")}), ("note with NUL", {"note": MARK + "\x00"}),
    ("misspelt day", {"dya": "2026-01-01"}),
]
leaked = False
for name, change in cases:
    body = {"cause": "tired", "note": MARK} | change
    body = {key: value for key, value in body.items() if value is not ...}
    status, text = call("/api/activity/lapses", body)
    answer = json.loads(text)
    sent = [v for v in change.values() if isinstance(v, str) and len(v) > 3] + [MARK]
    leaked = leaked or any(value in text for value in sent)
    print(f"{name}: {status} {answer['code']} {[(e['loc'], e['msg']) for e in answer['errors']]}")
print("repeated a sent value:", leaked)
print("entries stored:", count())
EOF

cat > "$W/future.py" <<'EOF'
# Sends the next whole minute today, which hasn't come yet.
from datetime import datetime, timedelta
import time
from common import count, log
now = datetime.now()
if now.second > 50:
    time.sleep(61 - now.second)
    now = datetime.now()
soon = now + timedelta(minutes=1)
if soon.date() != now.date():
    raise SystemExit("It's 23:59. Run this again after midnight.")
status, answer = log(time=f"{soon:%H:%M}")
print("next minute:", status, answer["errors"][0]["msg"] if status == 422 else answer)
print("entries stored:", count())
status, answer = log(time=f"{now:%H:%M}")
print("this minute:", status)
print("entries stored:", count())
EOF

cat > "$W/only.py" <<'EOF'
# Logs the same lapse twice and compares every other table.
from common import count, log, query
def others():
    names = [n for [n] in query("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")]
    return {n: query(f'SELECT * FROM "{n}"') for n in names if n not in ("activity_entry", "sqlite_sequence")}
before = others()
print("other tables:", len(before))
for _ in range(2):
    print(log(note="Invented note")[0], "entries stored:", count())
print("other tables unchanged:", others() == before)
EOF

cat > "$W/fail.py" <<'EOF'
# Breaks this test's own database, then tries to log a lapse.
from common import call, query
query("DROP TABLE activity_entry")
status, text = call("/api/activity/lapses", {"cause": "tired", "note": "zq_marker"})
print(status, "note in the answer:", "zq_marker" in text)
EOF

. "$W/env.sh" && echo ready
```

- Each row makes its own database, so the rows can run in any order and be repeated.
- Don't run rows 2, 4 and 5 within a minute of midnight.
- When finished: `rm -rf "$TEMP/miles-pr247"`.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | A cause alone logs a lapse for now | `. "$TEMP/miles-pr247/env.sh"; start plain; curl -s -w " %{http_code}\n" -H "Content-Type: application/json" -d '{"cause":"tired"}' "$BASE_URL/api/activity/lapses"; date -u; stop` | One entry, then `201`: `id` 1, `kind` `lapse`, `reason` `tired`, `day` is the computer's date today, `occurred_at` and `logged_at` are within a few seconds of the UTC time printed below it, and the other five fields (`item`, `gear`, `note`, `duration_seconds`, `subsystem_uid`) are null | cli | ✅ auto: 201, id 1, lapse/tired, day 2026-12-24, both times 17:59:54 UTC matching `date -u`, other five fields null |
| 2 | Every form of day and time is stored as meant, and reads back on the day meant and not on the day it was logged | `. "$TEMP/miles-pr247/env.sh"; start cases; py "$W/cases.py"; stop` | Exactly seven lines: `cause alone`, `day and time null`, `time only`, `today and time`, `earlier day and time`, `earlier day only`, `today only`. Each continues `: 201, day right: True, time right: True, reads back on that day only: True` | cli | ✅ auto: exactly the seven lines, each 201 with day, time and read-back all True |
| 3 | A note is trimmed, an empty one is stored as none, and 500 characters fit | `. "$TEMP/miles-pr247/env.sh"; start notes; py "$W/notes.py"; stop` | Exactly four lines: `spaces around: 201 'Invented note'`, `empty: 201 None`, `blank: 201 None`, `500 and spaces: 201 500 characters` | cli | ✅ auto: exactly the four expected lines |
| 4 | Wrong requests are refused, store nothing and never repeat what was sent | `. "$TEMP/miles-pr247/env.sh"; start bad; py "$W/bad.py"; stop` | 16 lines. The first 14 each contain `: 422 validation_failed` and one message. `future day` and `future day and time` say `A lapse can't be on a future day.`; `misspelt day` names `dya`. The last two are `repeated a sent value: False` and `entries stored: 0` | cli | ✅ auto: 16 lines: 14 with 422 validation_failed and one message each, expected future-day text, `dya` named, False, 0 stored |
| 5 | A time later today is refused, and the current minute is accepted | `. "$TEMP/miles-pr247/env.sh"; start future; py "$W/future.py"; stop` | Exactly four lines: `next minute: 422 A lapse can't be at a future time.`, `entries stored: 0`, `this minute: 201`, `entries stored: 1`. It may wait up to 11 seconds first | cli | ✅ auto: exactly the four expected lines |
| 6 | Each request stores one entry and changes nothing else; repeating it stores a second | `. "$TEMP/miles-pr247/env.sh"; start only; py "$W/only.py"; stop` | `other tables:` and a number above 0, then `201 entries stored: 1`, `201 entries stored: 2`, `other tables unchanged: True` | cli | ✅ auto: 12 other tables, 1 then 2 entries stored, others unchanged True |
| 7 | The app's log shows the requests but no note | `. "$TEMP/miles-pr247/env.sh"; start log; py "$W/notes.py" > /dev/null; stop; grep -c "POST /api/activity/lapses" "$LOG"; grep -c "Invented" "$LOG"` | `4`, then `0`. The exit code 1 comes from the last `grep` finding nothing, which is right | cli | ✅ auto: `4`, then `0`, exit 1 |
| 8 | When saving fails, the sender is told, and the note reaches neither the answer nor the log | `. "$TEMP/miles-pr247/env.sh"; start fail; py "$W/fail.py"; stop; grep -c "no such table: activity_entry" "$LOG"; grep -c "zq_marker" "$LOG"` | `500 note in the answer: False`, then a number above 0 (the failure is in the log), then `0`. Exit code 1 is right here too | cli | ✅ auto: `500 note in the answer: False`, then `2`, then `0`, exit 1 |
| 9 | The scripts refuse to run without this test's own database | `. "$TEMP/miles-pr247/env.sh"; py "$W/notes.py"; py "$W/fail.py"` | `STOP: MILES_DB_PATH isn't a database in this test's folder`, twice, and nothing else | cli | ✅ auto: the STOP line twice and nothing else |
| 10 | The automated cases pass, including clock changes, just after midnight and the import rules | `. "$TEMP/miles-pr247/env.sh"; uv run pytest -q tests/test_activity_lapses.py tests/test_api_activity_lapses.py tests/test_activity_imports.py tests/test_api_imports.py` | `124 passed`; none fail. One warning is normal | cli | ✅ auto: `124 passed`, 1 warning |
| 11 | A lapse that answered 500 because something was reading the database is never stored later, and the next lapse saves | `. "$TEMP/miles-pr247/env.sh"; uv run pytest -q tests/test_api_activity_lapses.py -k never_stored` | `1 passed`, and none fail | cli | ✅ auto: `1 passed`, 49 deselected |

### Verification run
- Commit: 14ce368 · Date: 2026-12-24 · Result: PASS
- ✅ 11 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Ready to merge?

**Yes, once the rows in §7 pass.** Both conditions in §5.1 are met. No further changes to this branch are suggested.
