# PR #242: read the activity history (#226)

PR: #242. Plan: `plan/issue-226-activity-read-api.md`. Task T4 of epic #68.

## 1. Criticality
Criticality: med

- Technical risk: med. This is normal feature work: one new read function and one new read-only route, and it fixes the response shape that #227, #228 and #229 will reuse. If it's wrong, a later screen would show missing, repeated or misdated history. Reverting the PR would put that right, because the route changes no stored data and there is no migration. The route can return private notes and the API has no login (§4.1), but nothing in the app stores entries yet, so this PR exposes nothing by itself.
- Design decisions: low. Nobody using the app sees a change yet (§3).
- Considered higher: high, for privacy. It didn't apply because there are no real entries to read today, and the damage needs a later PR (#227 or #229) to merge before #126.
- Criteria resting only on testing-table rows: none

## 2. What was built

### 2.1 Reading entries from Python

MILES could store entries in the activity history (what was opened, which lapses happened) but had no way to get them back. Later features, such as reviews and the AI's use of the history, need that. `read_entries` in the new `src/miles/activity/reads.py` returns one page of up to 50 entries, the last stored first, optionally narrowed to certain kinds, a range of days, or both. It also says where the next page starts.

Paging goes by the entry's id, not by a page number. An entry added while someone is paging therefore can't make another entry appear twice or get skipped.

A wrong argument, such as a misspelt kind, raises an error instead of returning nothing, because an empty answer would look like an empty history. The error never repeats the value.

### 2.2 Reading entries over HTTP

The interface and the later phone app can't call Python, so `GET /api/activity` (in the new `src/miles/api/activity.py`) offers the same reading. It takes optional `kind` (may be repeated), `from`, `to` and `before`, and answers with `entries` and `next_before`. `next_before` is null on the last page.

Every entry always has the same eleven fields, with null for anything unset, so a client never has to check whether a field exists. The answer is built by hand in `entry_response`, not taken from the database table, so column names and internal timestamps don't leak into the API. The three write routes will use the same function, so an entry looks the same everywhere.

### 2.3 Compared with the plan

Built as planned, with no material divergence. The review approved it in one round, CI is green, and `docs/architecture.md` and `README.md` are already updated in this PR, as the plan required.

## 3. Design decisions

There is no conceptual change to how the product works for its user: no screen shows the history, and nothing records entries yet. Three planner assumptions (`ASSUMED:`) settle details that later screens will inherit:

- **3.1 A backwards range is empty, not an error.** With `from` later than `to`, the answer is an empty page. The alternative was to refuse it. A later screen that lets someone pick the days the wrong way round would show "nothing found" unless it checks for that itself.
- **3.2 Days must be exactly `YYYY-MM-DD`.** Timestamps and dates with times, which the validation library would accept, are refused, so a wrong value can't silently mean an unexpected day.
- **3.3 The order is the order of storing, not of happening.** This comes from the issue. A lapse logged today for last Monday comes first, though its `day` is last Monday. A screen that wants a timeline must sort by `day` itself.

## 4. Technical notes

### 4.1 Merge #126 before #227 and #229 (security)

The route ships without waiting for PR #126, which makes MILES refuse requests made under a foreign host name. Until #126 merges, a malicious website could point its own name at this computer (DNS rebinding) and read the history, including private notes, through the owner's browser. This is harmless while the history is empty. It becomes real once #227 and #229 store real entries. #126 is still open.

### 4.2 Smaller notes

- **Privacy.** The access log prints URLs, so URLs carry only kinds, days and ids. A refused request never repeats what was sent, and a page printed for debugging leaves the entries out.
- **`before` is slightly lenient.** `before=1.0` and `before=%201` are accepted as 1. This is harmless (reviewer's note, non-blocking).
- **Repeated and unknown parameters.** An unknown query parameter is ignored, so a misspelt filter returns unfiltered entries. A repeated `from`, `to` or `before` uses the last value.
- **No `limit` over HTTP.** A page is always up to 50. In Python, a `limit` over 50 is refused, and an empty collection of kinds matches nothing.
- **Upper bound on `before`.** Without it, a huge id would reach SQLite and cause a server error instead of a 422.
- **Doc wording.** "API routes" in `docs/architecture.md` says database routes take `SessionDep`. This route correctly takes `EngineDep`, as `api/ai.py` does, because `read_entries` opens its own session. §6.1 proposes the fix.

## 5. What to check before merging

- **5.1** Keep the merge order in §4.1: #126 before #227 and #229.
- **5.2** PR #243 (#225, the recorder) is open and changes `docs/architecture.md` and `README.md` too. Whichever merges second will probably have conflicts there: keep both sides.
- **5.3** The automated tests use a test client, not a running server. The rows in §7 cover the running app.

## 6. Proposed doc changes

`docs/architecture.md` and `README.md` already describe the route. Still to apply in Finish & Cleanup:

- **6.1** `docs/architecture.md`, "API routes": change "Routes that use the database take `SessionDep` from `miles.api.deps` and are plain `def`" to "Routes that use the database take `SessionDep` from `miles.api.deps`, or `EngineDep` when they call a service that opens its own session, and are plain `def`".
- **6.2** `docs/TESTING_AND_EVALUATION.md`: add §7 as a new section, "Manual Activity Reading Testing (dev/test-only)", with the next free number, and add it to the contents list. It extends §32 and replaces no rows. The local verification setup needs no change.
- **6.3** `docs/TODO.md`: add "**Merge #126 before #227 and #229.** `GET /api/activity` can return private notes, and without the Host check a website using DNS rebinding could read them. (From PR #242.)"

## 7. Manual testing for this branch

These rows are new. They don't change any existing row in `docs/TESTING_AND_EVALUATION.md`.

Run everything in Git Bash on Windows from the worktree root, after `npm run setup`. Each row starts the real app on a free port with its own temporary database, and stops it again. All data is invented and lives in `$TEMP/miles-pr242`, never in a real database. Run this block once; it must end with `ready`.

```bash
W="$(cygpath -m "$TEMP")/miles-pr242"
rm -rf "$W" && mkdir -p "$W"

cat > "$W/env.sh" <<EOF
cd "$(cygpath -m "$PWD")"
W="$W"
EOF

cat >> "$W/env.sh" <<'EOF'
unset VIRTUAL_ENV
[ ! -e .env ] || { echo "STOP: this checkout has a .env file"; exit 1; }
py() { .venv/Scripts/python "$@" | tr -d '\r'; }
# start NAME few|many|none: a new database with invented entries, and the app on it.
start() {
  export MILES_DB_PATH="$W/$1/miles.db" MILES_PRIVATE_DIR="$W/$1/private"
  export MILES_PORT="$(py -c "import socket; s = socket.socket(); s.bind(('127.0.0.1', 0)); print(s.getsockname()[1])")"
  BASE_URL="http://127.0.0.1:$MILES_PORT"; LOG="$W/$1.log"
  rm -rf "$W/$1"; py "$W/seed.py" "$2"
  .venv/Scripts/miles serve > "$LOG" 2>&1 & P=$!
  for i in $(seq 60); do curl -s -o /dev/null "$BASE_URL/api/health" && return; sleep 0.5; done
  echo "did not start"
}
stop() { kill $P; wait $P 2>/dev/null; true; }
# list QUERY: the ids of one page, and next_before.
list() { curl -s "$BASE_URL/api/activity?$1" | py "$W/ids.py"; }
EOF

cat > "$W/seed.py" <<'EOF'
# Stores invented entries, all logged at 2031-01-10 03:00 UTC.
import sys
from datetime import UTC, date, datetime, timedelta, timezone
from sqlmodel import Session
from miles.activity.entries import add_entry
from miles.config import load_settings
from miles.db import base, create_db_engine
from miles.db.migrate import migrate_to_head

settings = load_settings()
migrate_to_head(settings)
base.utc_now = lambda: datetime(2031, 1, 10, 3, tzinfo=UTC)
engine = create_db_engine(settings)
with Session(engine) as session:
    def add(kind, **values):
        add_entry(session, kind, zone=timezone(timedelta(hours=13)), **values)
        session.flush()
    if sys.argv[1] == "few":
        add("section_opened", occurred_at=datetime(2031, 1, 1, 11, 30, tzinfo=UTC),
            item=("section", "invented-item"), gear="Invented gear", reason="no_time",
            note="Invented private note", duration_seconds=90, subsystem_uid="invented-uid")
        add("lapse", reason="tired", day=date(2031, 1, 3))
        add("section_opened", occurred_at=datetime(2031, 1, 3, 3, tzinfo=UTC))
        add("lapse", reason="distracted", day=date(2031, 1, 1))
    if sys.argv[1] == "many":
        for number in range(240):
            if number % 2:
                add("lapse", reason="tired", day=date(2031, 1, 2))
            else:
                add("section_opened")
    session.commit()
engine.dispose()
EOF

cat > "$W/ids.py" <<'EOF'
import json, sys
page = json.load(sys.stdin)
print("ids:", *[entry["id"] for entry in page["entries"]], "| next_before:", page["next_before"])
EOF

cat > "$W/pages.py" <<'EOF'
# Follows next_before to the end, through the running app.
import json, sys
from urllib.request import urlopen
ids, before = [], ""
while True:
    page = json.load(urlopen(f"{sys.argv[1]}/api/activity?kind=lapse{before}"))
    ids += [entry["id"] for entry in page["entries"]]
    print(len(page["entries"]), "entries, next_before:", page["next_before"])
    if page["next_before"] is None:
        break
    before = f"&before={page['next_before']}"
print("every lapse once, highest id first:", ids == list(range(240, 0, -2)))
EOF

cat > "$W/bad.py" <<'EOF'
# Sends wrong values and prints each answer's status, place and message.
import json, sys
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen
MARKER = "zq_marker"
leaked = False
cases = [("kind", MARKER), ("kind", ""), ("from", MARKER), ("from", "1893456000"),
         ("from", "2031-02-30"), ("to", "2031-1-2"), ("to", "2031-01-02T00:00:00"),
         ("before", MARKER), ("before", "0"), ("before", str(2**63)), ("before", "9" * 5000)]
for name, value in cases:
    try:
        status, text = 200, urlopen(f"{sys.argv[1]}/api/activity?{urlencode({name: value})}").read().decode()
    except HTTPError as error:
        status, text = error.code, error.read().decode()
    leaked = leaked or (len(value) > 2 and value in text)
    body = json.loads(text)
    shown = value if len(value) < 30 else f"{len(value)} digits"
    print(f"{name}={shown} -> {status} {body.get('code')} {[(e['loc'], e['msg']) for e in body.get('errors', [])]}")
print("repeated a sent value:", leaked)
EOF

cat > "$W/rows.py" <<'EOF'
# Prints a fingerprint of every stored entry.
import hashlib, os, sqlite3
rows = sqlite3.connect(os.environ["MILES_DB_PATH"]).execute("SELECT * FROM activity_entry ORDER BY id").fetchall()
print(len(rows), "entries", hashlib.sha256(repr(rows).encode()).hexdigest()[:12])
EOF

. "$W/env.sh" && echo ready
```

- Each row makes its own database, so the rows can run in any order and be repeated.
- When finished: `rm -rf "$TEMP/miles-pr242"`.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | An empty history answers with an empty page, not an error | `. "$TEMP/miles-pr242/env.sh"; start empty none; curl -s -w "\n%{http_code}\n" "$BASE_URL/api/activity"; stop` | `{"entries":[],"next_before":null}`, then `200` | cli | ✅ auto: output matched exactly |
| 2 | A fully filled entry comes back with every value | `. "$TEMP/miles-pr242/env.sh"; start full few; curl -s "$BASE_URL/api/activity?kind=section_opened&to=2031-01-02" \| py -m json.tool; stop` | One entry with exactly eleven fields, in this order: `id` 1, `kind` `section_opened`, `day` `2031-01-02`, `occurred_at` `2031-01-01T11:30:00Z`, `logged_at` `2031-01-10T03:00:00Z`, `item` `{type: section, id: invented-item}`, `gear` `Invented gear`, `reason` `no_time`, `note` `Invented private note`, `duration_seconds` 90, `subsystem_uid` `invented-uid`. Then `next_before` null | cli | ✅ auto: output matched exactly |
| 3 | A back-dated lapse is found on its own day, not the day it was logged, and unset fields are null | `. "$TEMP/miles-pr242/env.sh"; start minimal few; curl -s "$BASE_URL/api/activity?from=2031-01-01&to=2031-01-01"; echo; stop` | `{"entries":[{"id":4,"kind":"lapse","day":"2031-01-01","occurred_at":null,"logged_at":"2031-01-10T03:00:00Z","item":null,"gear":null,"reason":"distracted","note":null,"duration_seconds":null,"subsystem_uid":null}],"next_before":null}` | cli | ✅ auto: output matched exactly |
| 4 | Entries can be filtered by one kind, several kinds, days (both included) and all together | `. "$TEMP/miles-pr242/env.sh"; start filters few; for q in "" kind=lapse "kind=lapse&kind=section_opened" from=2031-01-02 to=2031-01-02 "from=2031-01-03&to=2031-01-03" "kind=lapse&from=2031-01-03&before=4"; do list "$q"; done; stop` | Exactly seven lines, each ending in `\| next_before: None`. In order, the ids are `4 3 2 1`, `4 2`, `4 3 2 1`, `3 2 1`, `4 1`, `3 2` and `2` | cli | ✅ auto: output matched exactly |
| 5 | `from` later than `to` gives an empty page, not an error | `. "$TEMP/miles-pr242/env.sh"; start backwards few; curl -s -w " %{http_code}\n" "$BASE_URL/api/activity?from=2031-01-03&to=2031-01-01"; stop` | `{"entries":[],"next_before":null} 200` | cli | ✅ auto: output matched exactly |
| 6 | A long history is read page by page, with nothing missing or repeated | `. "$TEMP/miles-pr242/env.sh"; start paging many; py "$W/pages.py" "$BASE_URL"; stop` | Exactly four lines: `50 entries, next_before: 142`, `50 entries, next_before: 42`, `20 entries, next_before: None`, `every lapse once, highest id first: True` | cli | ✅ auto: output matched exactly |
| 7 | A wrong kind, day or `before` is refused, and the answer never repeats what was sent | `. "$TEMP/miles-pr242/env.sh"; start bad few; py "$W/bad.py" "$BASE_URL"; stop` | 12 lines. The first 11 each contain `-> 422 validation_failed` and name the parameter that was wrong. The two `kind` lines say `This isn't a known kind of entry.`, and the five `from` and `to` lines say `This must be a real day, as YYYY-MM-DD.` The last line is `repeated a sent value: False` | cli | ✅ auto: 11 lines 422 validation_failed with expected messages, repeated a sent value: False |
| 8 | Reading changes nothing stored, and the app's log shows no private text | `. "$TEMP/miles-pr242/env.sh"; start log few; py "$W/rows.py"; list kind=lapse; curl -s "$BASE_URL/api/activity" \| grep -c "Invented private note"; py "$W/rows.py"; stop; grep -c "GET /api/activity" "$LOG"; grep -c "Invented" "$LOG"` | Six lines: `4 entries` and a 12-character code; `ids: 4 2 \| next_before: None`; `1` (the note was in the answer); the same `4 entries` line with the same code; `2` (both reads are in the log); `0` (no private text is) | cli | ✅ auto: output matched exactly |
| 9 | The automated cases pass, including the import rules | `. "$TEMP/miles-pr242/env.sh"; uv run pytest -q tests/test_activity_reads.py tests/test_api_activity.py tests/test_activity_imports.py tests/test_api_imports.py` | `95 passed`; none fail. One warning is normal | cli | ✅ auto: 95 passed, 1 warning |

### Verification run
- Commit: c22fb13 · Date: 2026-12-19 · Result: PASS
- ✅ 9 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Ready to merge? / Suggested further changes?

Ready to merge once the rows in §7 pass. No further changes to this branch are needed. Keep the merge order in §4.1 (#126 before #227 and #229).
