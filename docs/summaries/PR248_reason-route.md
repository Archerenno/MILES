# PR #248: answer why, once, on a stored activity entry

[PR #248](https://github.com/Archerenno/My-Life---A-personal-system-manager/pull/248), issue #228 (T6 of epic #68). Branch `feat/issue-228-reason-route`, base `main`. Approved on `76a718c`, after a review of `bd30eaa` declined it because the route used a plain `session.commit()`. Before `main` was merged in, `3d105d2` had been approved; an earlier thorough review had declined the PR for merge conflicts and CI only.

## 1. Criticality
Criticality: med

- Technical risk: med. This is the first code that changes a stored activity entry, and an answer can be given only once. If it were wrong, the owner could lose an answer, or an entry's only answer could be used up (§4.2). The update can fill only an empty reason and note, so it can't overwrite anything the owner wrote. `main` now stores an entry each time a section is opened (#229, #230), so real entries exist, but nothing in the app sends an answer yet. Reverting the PR would put things right. There is no migration, dependency or setting. The PR also needed more than one review round.
- Design decisions: low. Nothing the owner can see uses this yet: there is no prompt (T10, #232). The rules it fixes for later are in §3.
- Considered higher: high on technical risk, because the notes are private and an answer can't be corrected. It didn't apply: nothing sends answers yet, the update can't overwrite an answer, the note stays out of URLs, logs and errors (tested), and a revert leaves no damage. Med on design, for the "only once" rule (§3.1). It didn't apply, because the epic's scope already set that rule and nobody experiences it until T10.
- Criteria resting only on testing-table rows: none

## 2. What was built

### 2.1 Storing the answer
After a skip or an override, MILES will ask the owner why. The answer arrives after the entry was stored, but the activity history is otherwise add-only. So there is now one exception: an entry with neither a reason nor a note can be given them, together, once. Nothing else about the entry changes except its "last updated" time.

Two answers could arrive at the same moment. Checking first and saving afterwards would let the second overwrite the first. Instead, the check and the save are one database statement, so exactly one answer is stored and the other is refused. This is `set_reason` in `src/miles/activity/reasons.py`.

### 2.2 Answering over HTTP
`POST /api/activity/{id}/reason` takes a reason, a note or both, and returns the whole entry. The reason must be one of the four known ones. The note is trimmed and can be up to 500 characters; a blank note counts as none.

| Case | Answer |
|---|---|
| stored | 200, the entry |
| the body or id isn't valid | 422 `validation_failed` |
| no such entry | 404 `not_found` |
| the entry already has a reason or a note, which every lapse does | 409 `already_answered` |

The body is checked first, so a bad body for an unknown id is a 422. No error repeats a value that was sent. The route is in `src/miles/api/activity.py`.

### 2.3 Keeping the history add-only
The database itself doesn't stop changes or deletions. `tests/test_activity_append_only.py` therefore reads the source of `miles.activity` and fails if it finds any other update, or any delete. It also tests itself on made-up modules that break the rule.

### 2.4 Compared with the plan
Built as planned, with no material divergence. There are two small differences. The route saves with `_commit`, the helper that came with the lapse route (#247), instead of a plain `session.commit()` (§4.2). And after the update, the code always looks the entry up, and only then decides between 404 and 409. The plan did the lookup in two separate places. The results are the same.

## 3. Design decisions

All of these concern the activity history, which later features build on. None is visible to the owner until the prompt exists (T10).

1. **An answer is final.** Before, a stored entry could never change. Now it can be answered once, and the answer can't be corrected or removed. The issue and the epic's scope chose this.
2. **An answer can't be completed later.** An entry with only a reason, or only a note, can't get the other one. `ASSUMED:` by the planner, because the scope sets the two as a pair. The prompt should therefore collect both before it sends anything.
3. **A lapse can't be answered.** Its cause already counts as its reason, so a lapse logged without a note can't get one later. `ASSUMED:` by the planner, following the scope's 409 rule.
4. **Repeating the same answer is refused too.** If the first reply is lost on the way, a retry gets a 409 although the answer was saved. `ASSUMED:` by the planner. The prompt should treat that 409 as "already answered", not as a failure.

## 4. Technical notes

### 4.1 Choices
- `ASSUMED:` an unknown field in the body is a 422 that names the field but not its value. A misspelt `note` would otherwise use up the only answer and lose the owner's words.
- `ASSUMED:` an id that is out of range or not a number is a 422, as for `before` on the same router. An unknown id is a 404.
- `ASSUMED:` the 409's code is `already_answered`; the scope names none.
- `ASSUMED:` the source guard covers `miles.activity` only. It catches mistakes and isn't a database guarantee.
- Whoever calls `set_reason` commits, or rolls back when it's refused. An update that matches nothing still holds the database's write lock, so without the rollback other saves in MILES could stall or fail. The route does this, and a test covers it.
- `_clean_note` is now `clean_note`, so adding and answering share one rule for notes.

### 4.2 Risks
- **An answer saved, but reported as failed.** The owner would see an error and couldn't send the answer again. To avoid this, the route builds its reply before it commits. No test covers that order (recorded in `docs/TODO.md`); a comment in the code explains it.
- **A malicious website.** #126 (the Host check) is in this branch, so a request that names a foreign host is refused before it reaches this route.
- **A locked database.** A save that fails because another connection is reading can leave a connection locked, and the unsaved row could be stored by a later request. This route commits with `_commit`, which rolls back, so an answer that got a 500 isn't stored and can be sent again (tested). Other ordinary sessions still have the limit (`docs/TODO.md`, from #225).

## 5. Check before merging

1. `main` is already merged into this branch (`bd30eaa`). Items 2 to 5 record how the conflicts were to be resolved.
2. **`README.md` needs more than that.** `main` moved the backend conventions out of it, into `docs/conventions/backend.md`. Take `main`'s `README.md`, and carry this branch's changes to two bullets over to `docs/conventions/backend.md`:
   - "Activity history": replace "Entries are only ever added." with this branch's text on `set_reason`, from "Entries are only added and never deleted." to "holds no other update."
   - "Activity route": add this branch's two sentences on `POST /api/activity/{id}/reason`.
3. In `docs/architecture.md`, keep `main`'s "How to record" guide and add this branch's sentence on `set_reason`. Drop this branch's "Nothing calls either yet", which is out of date. For "Reading", keep this branch's line, and keep `main`'s "Section opens" bullet after it.
4. Step 6 of "How to record" says the route that stores the prompt's answer isn't built. Correct that half, and shorten the matching `docs/TODO.md` item ("For #228 and #232: update the recording guide") to #232.
5. In `src/miles/api/activity.py`, merge the imports too.
6. CI was green on `76a718c`, which includes `main`. It must also be green on the PR's latest commit.
7. #247 (#227, the lapse route) is merged and included in this branch. `tests/test_activity_append_only.py` passes with `lapses.py` covered.

## 6. Docs updated

- `docs/architecture.md`: the route, `set_reason`, the one exception to add-only, and that an answer that got a 500 isn't stored. Step 6 of "How to record" now names the route.
- `docs/conventions/backend.md`: the "Activity history" and "Activity route" bullets.
- `docs/TODO.md`: two follow-ups, one for the prompt (#232) and one on the missing test (§4.2). The locked-database item now names this route as handled, and the recording guide item is left for #232 only.
- `docs/manual-tests/activity-reason.md`: new, the table in §7 with its setup.
- `docs/TESTING_AND_EVALUATION.md`: one line pointing to `docs/manual-tests/`. The local setup needs no change.

## 7. Manual testing for this branch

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

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | A reason alone is stored, returned and read back | `. "$TEMP/miles-pr248/env.sh"; start reason; answer 3 '{"reason":"no_time"}'; curl -s "$BASE_URL/api/activity?before=4" \| py -c "import json, sys; e = json.load(sys.stdin)['entries'][0]; print(e['id'], e['reason'], e['note'])"; stop` | One JSON entry with `"id":3`, `"kind":"section_opened"`, `"reason":"no_time"` and `"note":null`, followed by ` 200`. Then `3 no_time None` | cli | ✅ auto: reply with id 3, reason no_time, note null, 200; read back `3 no_time None` |
| 2 | A note alone is stored, without the spaces around it | `. "$TEMP/miles-pr248/env.sh"; start note; answer 3 '{"note":"  Invented note  "}'; rows \| tail -1 \| grep -o "note=.*"; stop` | JSON with `"reason":null` and `"note":"Invented note"`, followed by ` 200`. Then `note=Invented note` | cli | ✅ auto: reason null, note "Invented note", 200; `note=Invented note` |
| 3 | Answering changes only the reason, the note and the update time, and no other entry | `. "$TEMP/miles-pr248/env.sh"; start both; rows > "$W/before.txt"; answer 1 '{"reason":"rule_wrong","note":"Invented note"}' > /dev/null; rows > "$W/after.txt"; diff <(tr ' ' '\n' < "$W/before.txt") <(tr ' ' '\n' < "$W/after.txt"); stop` | The only `<` line is `< updated_at=same`. The only `>` lines are `> updated_at=MOVED`, `> reason=rule_wrong`, `> note=Invented` and `> note` (the note's two words) | cli | ✅ auto: diff showed only updated_at same to MOVED, plus reason=rule_wrong and the two words of the note |
| 4 | A blank note sent with a reason is stored as no note | `. "$TEMP/miles-pr248/env.sh"; start blank; answer 3 '{"reason":"wrong_timing","note":"   "}'; stop` | JSON with `"reason":"wrong_timing"` and `"note":null`, followed by ` 200` | cli | ✅ auto: reason wrong_timing, note null, 200 |
| 5 | A note of exactly 500 characters, with spaces around it, is accepted | `. "$TEMP/miles-pr248/env.sh"; start long; answer 3 "{\"note\":\" $(printf 'x%.0s' $(seq 500)) \"}" \| grep -o '"note":"x*"' \| tr -cd x \| wc -c; stop` | `500` | cli | ✅ auto: `500` |
| 6 | A second answer is refused and changes nothing, even when it's the same one or only adds the missing note | `. "$TEMP/miles-pr248/env.sh"; start twice; answer 1 '{"reason":"no_time"}' > /dev/null; rows > "$W/before.txt"; answer 1 '{"reason":"no_time"}'; answer 1 '{"note":"Invented note"}'; answer 1 '{"reason":"rule_wrong"}'; rows \| diff "$W/before.txt" - && echo unchanged; stop` | Three times `{"detail":"This entry already has a reason or a note.","code":"already_answered"} 409`, then `unchanged` | cli | ✅ auto: three 409 already_answered replies, then `unchanged` |
| 7 | A lapse can't be answered | `. "$TEMP/miles-pr248/env.sh"; start lapse; answer 2 '{"note":"Invented note"}'; rows \| sed -n 2p; stop` | `{"detail":"This entry already has a reason or a note.","code":"already_answered"} 409`. Then the lapse, with `reason=tired`, `updated_at=same` and no `note=` | cli | ✅ auto: 409 already_answered; lapse still reason=tired, updated_at=same, no note |
| 8 | An unknown entry is a 404 | `. "$TEMP/miles-pr248/env.sh"; start unknown; answer 99 '{"reason":"no_time"}'; stop` | `{"detail":"There is no such activity entry.","code":"not_found"} 404` | cli | ✅ auto: 404 not_found with the expected detail |
| 9 | Wrong bodies and ids are refused, no reply repeats what was sent, and nothing is stored | `. "$TEMP/miles-pr248/env.sh"; start bad; py "$W/bad.py" bad "$BASE_URL"; rows \| grep -c "updated_at=same"; stop` | 16 lines. The first 14 each contain `-> 422 validation_failed`. `unknown reason` and `lapse cause` say `This isn't a known reason.`; `empty body`, `both null` and `blank note` say `Give a reason or a note.`; `misspelt note` names `notes`. Then `repeated a sent value: False` and `3` | cli | ✅ auto: 16 lines, 14 of them 422 validation_failed with the expected messages; `repeated a sent value: False`, `3` |
| 10 | Of eight answers sent at the same moment, exactly one is stored | `. "$TEMP/miles-pr248/env.sh"; start race; py "$W/race.py" race "$BASE_URL"; stop` | `statuses: 200 409 409 409 409 409 409 409`, then `the stored note is the winner's: True` | cli | ✅ auto: one 200 and seven 409; `the stored note is the winner's: True` |
| 11 | A refused answer doesn't keep the database locked | `. "$TEMP/miles-pr248/env.sh"; start lock; answer 99 '{"reason":"no_time"}' > /dev/null; py "$W/lock.py" lock; answer 2 '{"reason":"no_time"}' > /dev/null; py "$W/lock.py" lock; stop` | `another program can write`, twice | cli | ✅ auto: `another program can write` twice |
| 12 | An answer survives a restart and still can't be changed | `. "$TEMP/miles-pr248/env.sh"; start restart; answer 1 '{"note":"Invented note"}' > /dev/null; stop; serve; curl -s "$BASE_URL/api/activity" \| grep -c "Invented note"; answer 1 '{"reason":"no_time"}'; stop` | `1`, then `{"detail":"This entry already has a reason or a note.","code":"already_answered"} 409` | cli | ✅ auto: `1`, then 409 already_answered after restart |
| 13 | The app's log shows the request, but no reason or note | `. "$TEMP/miles-pr248/env.sh"; rm -f "$W/log.log"; start log; answer 1 '{"reason":"rule_wrong","note":"Invented note"}' > /dev/null; answer 1 '{"note":"Invented note"}' > /dev/null; answer 1 '{"notes":"Invented note"}' > /dev/null; stop; grep -c "POST /api/activity/1/reason" "$LOG"; grep -cE "Invented\|rule_wrong" "$LOG"` | `3`, then `0` | cli | ✅ auto: `3`, then `0` |
| 14 | The automated cases pass, including the guard that allows no other update and no delete | `. "$TEMP/miles-pr248/env.sh"; uv run pytest -q tests/test_activity_reasons.py tests/test_api_activity_reason.py tests/test_activity_append_only.py` | `152 passed`; none fail. One warning is normal | cli | ✅ auto: `152 passed, 1 warning` |
| 15 | An answer that got a 500, because another program was reading, isn't stored by a later save and can be sent again | `. "$TEMP/miles-pr248/env.sh"; start busy; py "$W/busy.py" busy "$BASE_URL"; stop` (takes about 5 seconds) | `while reading: 500`, then `another save: 201 stored: (None, None)`, then `sent again: 200 stored: ('no_time', 'Invented note')` | cli | ✅ auto: `while reading: 500`, `another save: 201 stored: (None, None)`, `sent again: 200 stored: ('no_time', 'Invented note')` |

### Verification run
- Commit: e22d9a7 · Date: 2026-12-24 · Result: PASS
- ✅ 15 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Ready to merge? / Suggested further changes?

**Ready to merge** once checks pass on the latest commit and Verify has run the table above. One optional follow-up: a test that the reply is built before the commit (§4.2).
