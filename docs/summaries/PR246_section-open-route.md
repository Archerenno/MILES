# PR #246: Section-open route (#229)

Task T7 of epic #68 (activity history). Branch `feat/issue-229-section-open-route`, base `main`. Team: solo. One review round, approved.

**Before merging.** `docs/TODO.md` on `main` sets two conditions. Neither is met, so **this PR must not merge automatically**, whatever its rating. Each must be met, or waived by the owner:

1. **PR #126 (the Host check, issue #86) merges first.** It is an open draft with conflicts, and its issue is marked as needing review. Without it, a website open in your browser could use DNS rebinding to reach MILES as if it were MILES's own page. It could then read your activity history, which can hold private notes, and through this PR also add false entries.
2. **Issue #218 (copy the database before an upgrade) merges before a feature first writes `activity_entry`.** It is not started. The activity history is the first data MILES can't rebuild, and the database is upgraded at every start with no copy made first.

## 1. Criticality
Criticality: med

- Technical risk: med. This is normal feature work in one module, and automated tests cover the behaviour the issue asks for. It is the first address that can write to the activity history, which can't be rebuilt. Nothing in MILES calls it yet, so merging it records nothing by itself, and reverting the PR puts the app back as it was. Entries stored in the meantime would stay, but only if something had called the route by hand or from a hostile page (§4.1).
- Design decisions: low. The owner sees no difference yet (§3).
- Considered higher: high, for storing real data for the first time in a format that is costly to change. It doesn't apply: the table's format was settled in #223, and no real use is stored until the frontend hook (T8) calls this route. T8 needs that question asked again.
- Criteria resting only on testing-table rows: none

## 2. What was built

### 2.1 A way to store "the owner opened this section"

MILES doesn't record which sections you open, and use that wasn't recorded can't be recovered later. Epic #68 wants that history, for example to find features that are never used. This PR adds the backend half: an address the UI can call to say "this section was just opened".

The caller sends only the section's id, such as `home`. MILES stores one entry with that id, the current time and the computer's local day, and answers with the new entry's number. The entry then shows up when the activity history is read. (`POST /api/activity/section-opens`, at the end of `src/miles/api/activity.py`.)

It was split from the frontend half (T8) so that the step that starts recording your real use is a small PR by itself.

### 2.2 What it refuses

An id must be 1 to 40 characters, each a lowercase letter `a-z`, a digit or a hyphen. Anything else, or no id, is refused with a 422 error, and nothing is stored. The error never repeats what was sent.

A request sent as plain text is refused too. Browsers let any website send plain text to another address without asking permission first, so accepting it would let an ordinary web page add entries. A test keeps it that way.

### 2.3 Built compared with planned

It matches `plan/issue-229-section-open-route.md`, with no divergence. `docs/architecture.md` and `README.md` already describe the route in this PR.

## 3. Design decisions

None that change how MILES works for the owner: there is no new screen, step or setting, and nothing is recorded until T8. The details below only become visible in the stored history. The first three affect stored data.

1. **Every call is stored.** Opening the same section twice gives two entries. The planner assumed this because the scope leaves the decision on what counts as an open to the T8 hook, which records one only when the section changes.
2. **Odd ids made of allowed characters are accepted**, such as `-`, or an id that starts or ends with a hyphen. The planner assumed this because the scope gives only the characters and the length.
3. **An unknown but well-formed id is stored.** The scope chose this, because the list of sections lives only in the frontend. A typing mistake in a future caller would therefore be stored, not refused.
4. **Extra fields in the request are ignored** and never stored (planner's assumption).
5. **The error text** is `This must be 1 to 40 lowercase letters, digits or hyphens.` (planner's assumption). It appears only in the API's answer; no screen shows it.

The planner also assumed that the two conditions under "Before merging" hold back the merge, not the build.

## 4. Technical notes

1. **False entries can't be removed through MILES.** No route deletes an activity entry. Without the Host check, a hostile page could leave false section opens in the history, and only editing the database would remove them. That is a practical reason for condition 1.
2. **A failure to store is reported, not hidden.** Other features will record through `record`, which never fails visibly, because recording is a side effect for them. Here the entry is the whole action, so the route uses the strict write (`add_entry`) and a storage failure gives an ordinary 500. T8 is meant to drop that error silently, so you would lose one entry and see nothing. No automated test covers the 500; row 6 in §7 does.
3. **A known engine fault now reaches this route.** If the final step of saving fails because another connection is reading, the database can stay locked. Later saves then wait 5 seconds and fail. This was found in #225 and is listed in `docs/TODO.md`. This is the first activity route exposed to it. The fix belongs in the engine, which this task was not allowed to change.
4. **Section ids become permanent.** Once T8 records real use, renaming an id in `frontend/src/sections/registry.ts` would split that section's history in two. T8 adds the warning to the registry.
5. **No new dependency, setting, table or database revision.** Undoing the PR needs no database downgrade.

## 5. What to check before deciding

1. **Decide on the two conditions** under "Before merging": wait for each, or waive it. Waiving #218 is lower risk while nothing calls the route, but #218 must then merge before T8.
2. **Expect conflicts with the sibling PRs** for #227 (lapse route) and #228 (reason route) in `src/miles/api/activity.py`, `docs/architecture.md` and `README.md`. Keep all sides. In `docs/architecture.md`, reword the sentences saying which routes call `add_entry` and which write routes are "to come", so that they match what has merged.
3. **After #126 merges, update this branch and rerun CI.** The new tests use the shared `client` fixture, which #126 updates itself, so they should need no change. The rows in §7 call MILES at `127.0.0.1`.

## 6. Proposed doc changes

Not applied here.

1. **`docs/TESTING_AND_EVALUATION.md`:** add §7 as a new section, "Manual Section-Open Route Testing (dev/test-only)", with its entry in Contents. The next free number is 36 today. It extends section 35 and replaces none of its rows.
2. **`docs/TODO.md`, "Merge #126 before #227 and #229":** remove `and #229` when this merges. If the condition was waived, say so there instead.
3. **`docs/TODO.md`, "Merge #218 before a feature first writes...":** keep it. If the owner waived it for this PR, add: `POST /api/activity/section-opens (#229) can write activity_entry, but nothing calls it until T8, so #218 must merge before T8.`
4. **`docs/TODO.md`, "A commit that fails because another connection is reading...":** add that `POST /api/activity/section-opens` is exposed to it, and that no automated test covers a storage failure on that route.
5. **`docs/architecture.md` and `README.md`:** nothing more for this PR.

## 7. Manual testing for this branch

Run everything in Git Bash on Windows from the worktree root, after `npm run setup`. Each row that needs the app starts the real one on a free port with its own new temporary database, and stops it again. All data is invented and lives in `$TEMP/miles-pr246`, never in the owner's real database. Run this block once; it must end with `ready`. If it doesn't, don't run any row.

```bash
W="$(cygpath -m "$TEMP")/miles-pr246"
rm -rf "$W" && mkdir -p "$W"

cat > "$W/env.sh" <<EOF
cd "$(cygpath -m "$PWD")"
W="$W"
EOF

cat >> "$W/env.sh" <<'EOF'
unset VIRTUAL_ENV
[ ! -e .env ] || { echo "STOP: this checkout has a .env file"; exit 1; }
py() { .venv/Scripts/python "$@" | tr -d '\r'; }
# serve: runs the app on the current database until stop.
serve() {
  .venv/Scripts/miles serve >> "$LOG" 2>&1 & P=$!
  for i in $(seq 60); do curl -s -o /dev/null "$BASE_URL/api/health" && return; sleep 0.5; done
  echo "did not start"
}
# start NAME: a new empty database, and the app on it.
start() {
  export MILES_DB_PATH="$W/$1/miles.db" MILES_PRIVATE_DIR="$W/$1/private"
  export MILES_PORT="$(py -c "import socket; s = socket.socket(); s.bind(('127.0.0.1', 0)); print(s.getsockname()[1])")"
  BASE_URL="http://127.0.0.1:$MILES_PORT"; LOG="$W/$1.log"
  rm -rf "$W/$1" "$LOG"; serve
}
stop() { kill $P; wait $P 2>/dev/null; true; }
# open ID: posts one section open and prints the answer and its status.
open() { curl -s -w " %{http_code}\n" -H "Content-Type: application/json" -d "{\"section\": \"$1\"}" "$BASE_URL/api/activity/section-opens"; }
# list: every stored section open, last stored first.
list() { curl -s "$BASE_URL/api/activity?kind=section_opened" | py "$W/list.py"; }
EOF

cat > "$W/list.py" <<'EOF'
import json, sys
entries = json.load(sys.stdin)["entries"]
print("stored:", *[f"{e['id']}={e['item']['id']}" for e in entries])
EOF

cat > "$W/entry.py" <<'EOF'
# Checks the newest entry against this computer's clock.
import json, sys
from datetime import UTC, datetime
entry = json.load(sys.stdin)["entries"][0]
at = datetime.fromisoformat(entry["occurred_at"])
print(entry["kind"], entry["item"])
print("time is now:", abs((datetime.now(UTC) - at).total_seconds()) < 60)
print("day is the local day:", entry["day"] == at.astimezone().date().isoformat())
print("null:", *sorted(name for name, value in entry.items() if value is None))
EOF

cat > "$W/bad.py" <<'EOF'
# Sends wrong bodies and prints each answer's status, code, place and message.
import json, sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen
MARKER = "zqmarker"
leaked = False
cases = [("empty", {"section": ""}), ("41 characters", {"section": MARKER.ljust(41, "a")}),
         ("capital", {"section": MARKER + "A"}), ("space", {"section": MARKER + " a"}),
         ("underscore", {"section": MARKER + "_a"}), ("slash", {"section": MARKER + "/a"}),
         ("newline", {"section": MARKER + "\n"}), ("accent", {"section": MARKER + "\u00e9"}),
         ("null", {"section": None}), ("number", {"section": 918273645}),
         ("list", {"section": [MARKER]}), ("missing", {})]
for name, sent in cases:
    request = Request(f"{sys.argv[1]}/api/activity/section-opens", json.dumps(sent).encode(),
                      {"Content-Type": "application/json"})
    try:
        answer = urlopen(request)
        status, text = answer.status, answer.read().decode()
    except HTTPError as error:
        status, text = error.code, error.read().decode()
    leaked = leaked or MARKER in text or "918273645" in text
    body = json.loads(text)
    print(f"{name} -> {status} {body.get('code')} {[(e['loc'], e['msg']) for e in body.get('errors', [])]}")
print("repeated a sent value:", leaked)
EOF

cat > "$W/locked.py" <<'EOF'
# Holds the temporary database's write lock while it posts one section open.
import os, sqlite3, sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen
db = sqlite3.connect(os.environ["MILES_DB_PATH"], isolation_level=None)
db.execute("BEGIN IMMEDIATE")
request = Request(f"{sys.argv[1]}/api/activity/section-opens", b'{"section": "zqlocked"}',
                  {"Content-Type": "application/json"})
try:
    print("while locked:", urlopen(request, timeout=60).status)
except HTTPError as error:
    print("while locked:", error.code)
db.execute("ROLLBACK")
EOF

( . "$W/env.sh" ) && echo ready
```

- Each row makes its own database, so the rows can run in any order and be repeated.
- When finished: `rm -rf "$TEMP/miles-pr246"`.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Opening a section stores it, and it reads back | `. "$TEMP/miles-pr246/env.sh"; start one; open home; list; stop` | `{"id":1} 201`, then `stored: 1=home` | cli | pending |
| 2 | The entry has the current time, the local day and nothing it wasn't given | `. "$TEMP/miles-pr246/env.sh"; start entry; open home; curl -s "$BASE_URL/api/activity?kind=section_opened" \| py "$W/entry.py"; stop` | Five lines: `{"id":1} 201`; `section_opened {'type': 'section', 'id': 'home'}`; `time is now: True`; `day is the local day: True`; `null: duration_seconds gear note reason subsystem_uid` | cli | pending |
| 3 | Opening the same section twice stores two entries, and they survive a restart | `. "$TEMP/miles-pr246/env.sh"; start twice; open home; open home; stop; serve; list; stop` | `{"id":1} 201`, `{"id":2} 201`, then `stored: 2=home 1=home` | cli | pending |
| 4 | Any well-formed id is stored as sent: one character, 40 characters, an unknown section, and only a hyphen | `. "$TEMP/miles-pr246/env.sh"; start forms; for s in a "$(printf 'b%.0s' $(seq 40))" made-up-2 -; do open "$s"; done; list; stop` | Four answers, `{"id":1} 201` to `{"id":4} 201`. Then `stored: 4=- 3=made-up-2 2=` followed by 40 `b`s, then ` 1=a` | cli | pending |
| 5 | A badly formed or missing id is refused, stores nothing, and the answer never repeats what was sent | `. "$TEMP/miles-pr246/env.sh"; start bad; py "$W/bad.py" "$BASE_URL"; list; stop` | 14 lines. The first 12 each contain `-> 422 validation_failed` and `['section']`. The first eight of them, `empty` to `accent`, say `This must be 1 to 40 lowercase letters, digits or hyphens.` Then `repeated a sent value: False`, then `stored:` with nothing after it | cli | pending |
| 6 | A storage failure is an error, not a false success, and the route works again afterwards | `. "$TEMP/miles-pr246/env.sh"; start locked; py "$W/locked.py" "$BASE_URL"; open home; list; stop; grep -c zqlocked "$LOG"` | After about 5 seconds, `while locked: 500`. Then `{"id":1} 201`, `stored: 1=home`, and `0` (the id that wasn't stored isn't in the app's log) | cli | pending |
| 7 | A request sent as plain text, as another website could send it, is refused and stores nothing | `. "$TEMP/miles-pr246/env.sh"; start plain; curl -s -o "$W/plain.json" -w "%{http_code}\n" -H "Content-Type: text/plain" -d '{"section": "zqmarker"}' "$BASE_URL/api/activity/section-opens"; grep -c '"code":"validation_failed"' "$W/plain.json"; grep -c zqmarker "$W/plain.json"; list; stop` | Four lines: `422`, `1`, `0`, then `stored:` with nothing after it | cli | pending |
| 8 | The section's id doesn't reach the app's log | `. "$TEMP/miles-pr246/env.sh"; start log; open zqsection; stop; grep -c "POST /api/activity/section-opens" "$LOG"; grep -c zqsection "$LOG"` | `{"id":1} 201`, then `1`, then `0` | cli | pending |
| 9 | Nothing in the UI calls the route yet, so using MILES still records nothing | `git grep -n "section-opens" -- frontend/src; echo done` | Only `done` | cli | pending |
| 10 | The automated cases pass | `. "$TEMP/miles-pr246/env.sh"; uv run pytest -q tests/test_api_activity_section_opens.py tests/test_api_activity.py` | Every test passes and none fail. One warning is normal | cli | pending |

## 8. Ready to merge?

**The code is ready. The merge is not**, until the owner meets or waives both conditions under "Before merging". CI is green and the reviewer approved it with no blocking findings.

Suggested further changes, neither needed for this PR:

1. Add an automated test that a storage failure gives a 500 (§4.2).
2. Fix the engine fault in §4.3 before T8 starts calling this route on every section change.
