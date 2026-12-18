# PR #236: the `activity_entry` table

Issue [#223](https://github.com/Archerenno/MILES/issues/223), T1 of epic #68 (activity history). Plan: `plan/issue-223-activity-entry-table.md`. Review: approved in round 1.

## 1. Criticality
Criticality: med

- Technical risk: med. This is an additive migration: it creates one empty table and changes no existing table, row or setting (§4.1). Nothing writes to the table yet, so a wrong column or check can still be corrected without touching real data. The main way to get hurt is merging while another new revision is already on `main`: MILES then refuses to start until the chain is fixed, with no data lost (§4.2). Reverting the PR puts the code right, but a database that has already been upgraded must be downgraded first (§4.3).
- Design decisions: low. The owner sees no change (§3).
- Considered higher: high, because this format will hold data that can't be rebuilt and is costly to change later. It didn't apply because the table holds no real data yet. The first task that records real entries is where that risk starts (§4.4).
- Criteria resting only on testing-table rows: none

## 2. What was built

### 2.1 A place to keep the history
MILES keeps no record of what the owner does, and history that isn't recorded can't be recovered later. The rest of epic #68 needs one store to write to and read from. This PR adds that store and nothing else: no screen, no API route, and no code that records anything.

One row is one thing that happened. It can say:

- **When:** the owner's calendar day, the moment it happened, and the moment it was logged. These are separate, so something can be logged late and still count for the right day.
- **What:** the kind of event and, optionally, the item it concerned.
- **Context:** optionally the gear, a reason, how long it took, the sub-system it belongs to, and a free-text note.

The links to items and sub-systems are plain text, so an entry stays readable after the thing it points at is gone. The model is `ActivityEntry` in `src/miles/db/activity.py`.

### 2.2 What the database refuses
Six checks stop malformed rows whatever code writes them:

| Check (stored with the prefix `ck_activity_entry_`) | Refuses |
|---|---|
| `kind_format`, `item_type_format`, `reason_format` | a name that is empty or has anything but `a-z` and `_` |
| `item_link_together` | an item type without an item id, or the reverse |
| `duration_not_negative` | a duration below 0 |
| `occurred_at_unless_lapse` | a missing time, except on a lapse, which may be logged for a day with no time |

The checks cover how names are written, not which names are valid. The lists of kinds, reasons and lapse causes come with T2 in code, so adding a kind later needs no migration.

### 2.3 The migration
Revision `a9771580536e` creates the table, its checks and two indexes (by day, and by kind and day). It is the epic's only planned revision. It runs by itself the next time MILES starts, and its downgrade removes only this table.

### 2.4 Compared with the plan
No divergence found. The columns, names, checks, indexes, tests and doc notes match the plan.

## 3. Design decisions
None. Nothing the owner can see or do changes.

## 4. Technical notes

### 4.1 Choices the planner made about stored data
The issue left these open. All are cheap to change now and costlier once real entries exist.

1. **Names of the checks** (§2.2). They follow the pattern of `ai_call`.
2. **The two-column index is named by hand**, `ix_activity_entry_kind_day`. The automatic name would mention only `kind`, which would mislead a later migration.
3. **`item_id`, `gear`, `subsystem_uid` and `note` have no database check**, not even for empty text or length. T2's service has to validate them. If it doesn't, the history could hold blank links or very long notes.
4. **The database doesn't prevent changing or deleting entries.** "Only ever add" is a rule for the service in T2. Until that exists, nothing enforces it, so a careless later feature could rewrite history.
5. **`day` is never compared with `occurred_at`.** The local day can't be worked out from a UTC time inside the database. A caller that passes the wrong day files the entry under that day, with no error.

### 4.2 Risk: two newest revisions
This revision follows `fcd812f39f71`, the newest on `main` when checked. PR #217 also adds a revision. If it merges first, the two compete and MILES won't start. The fix is to point `down_revision` and the `Revises:` line in this PR's revision at the new head, not to add a merge revision. CI shows the clash only after the branch contains the latest `main`.

### 4.3 Risk: undoing it after a start
Once a start has upgraded a database, older code doesn't recognise its version and refuses to start. To go back, run `npm run alembic -- downgrade fcd812f39f71` with this code **before** reverting. The downgrade deletes the table and every entry in it. That is harmless today because it is empty.

### 4.4 Risk: no copy before an upgrade
Upgrades run at every start without copying the database first. Once real entries exist, a bad later upgrade could lose history for good. #218 adds the copy, and `docs/TODO.md` now says to merge it before the next revision after this one. The plan doesn't make this PR wait for it.

### 4.5 Privacy
`note` will hold the owner's private words, so the module says never to log it or put it in an error. Database errors hide the values sent (row 5 in §6). The exception object still carries them internally, so later code must not log its `params`.

### 4.6 Small test fragility
`test_revision_downgrades_and_upgrades` finds its revision by the text `activity_entry` in the revision's title. A later revision with that text in its title would make the test fail visibly. It can't hide a fault.

## 5. Check before merging

1. Bring the branch up to date with `main` and run `npm run alembic -- heads`. It must print one line (§4.2).
2. If the revision was re-pointed, run `npm run check` again and replace `fcd812f39f71` in rows 6 and 7 of §6.
3. Never run MILES or Alembic from this branch against the owner's real database as a test. The rows below use a temporary one.

## 6. Manual testing for this branch

These rows are new. They extend §4, §10 and §26 of `docs/TESTING_AND_EVALUATION.md`; §7.2 lists the existing rows whose expected output changes.

Run everything in Git Bash on Windows from the worktree root, after `npm run setup`. The app doesn't need to be running. Row 7 starts and stops its own copy on port 8836, which must be free. All data is invented and lives in `$TEMP/miles-pr236`, never in a real database. Run this block once; it must end with `ready`.

```bash
W="$(cygpath -m "$TEMP")/miles-pr236"
rm -rf "$W" && mkdir -p "$W"

cat > "$W/env.sh" <<EOF
cd "$(cygpath -m "$PWD")"
W="$W"
unset VIRTUAL_ENV
export MILES_DB_PATH="\$W/db/miles.db" MILES_PRIVATE_DIR="\$W/private" MILES_PORT=8836
py() { .venv/Scripts/python "\$@"; }
EOF

cat > "$W/tables.py" <<'EOF'
# Every table in the database, and whether its definition says AUTOINCREMENT.
import os, sqlite3
db = sqlite3.connect(os.environ["MILES_DB_PATH"])
for name, sql in db.execute("SELECT name, sql FROM sqlite_master WHERE type='table' ORDER BY name"):
    print(name, "AUTOINCREMENT" in sql)
EOF

cat > "$W/entries.py" <<'EOF'
# Stores invented entries through the app's own engine.
# Usage: python entries.py store|refuse|ids
import sys
from datetime import UTC, date, datetime, timedelta, timezone
from sqlalchemy import text
from sqlmodel import Session
from miles.config import load_settings
from miles.db import create_db_engine
from miles.db.activity import ActivityEntry
from miles.db.migrate import migrate_to_head

settings = load_settings()
migrate_to_head(settings)
engine = create_db_engine(settings)
NOTE = "Invented private note"
errors = []

def add(**values):
    base = {"day": date(2031, 1, 2), "occurred_at": datetime(2031, 1, 2, 3, 4, 5, tzinfo=UTC), "kind": "made_up"}
    with Session(engine) as session:
        row = ActivityEntry(**(base | values))
        session.add(row)
        session.commit()
        return row.id

def attempt(label, **values):
    try:
        add(**values)
        print(label, "-> saved")
    except Exception as error:
        errors.append(str(error))
        print(label, "->", getattr(error, "orig", None) or type(error).__name__)

def count():
    with engine.connect() as connection:
        return connection.scalar(text("SELECT count(*) FROM activity_entry"))

def store():
    local = datetime(2031, 1, 2, 9, 0, tzinfo=timezone(timedelta(hours=13)))
    full = add(occurred_at=local, item_type="made_up_item", item_id="1", gear="Invented gear",
               reason="made_up_reason", note=NOTE, duration_seconds=0, subsystem_uid="s1")
    with Session(engine) as session:
        row = session.get(ActivityEntry, full)
        print("full:", ", ".join(str(value) for value in (row.day, row.occurred_at, row.kind, row.item_type,
              row.item_id, row.gear, row.reason, row.note, row.duration_seconds, row.subsystem_uid)))
    attempt("only day, time and kind")
    attempt("lapse without a time", kind="lapse", occurred_at=None)
    attempt("lapse with a time", kind="lapse")
    attempt("logged for an earlier day", day=date(2030, 12, 30))
    print("entries:", count())

def refuse():
    attempt("capital in kind", kind="Section", note=NOTE)
    attempt("empty kind", kind="", note=NOTE)
    attempt("hyphen in reason", reason="too-tired", note=NOTE)
    attempt("digit in item type", item_type="item1", item_id="1", note=NOTE)
    attempt("item type without id", item_type="made_up_item", note=NOTE)
    attempt("item id without type", item_id="1", note=NOTE)
    attempt("negative duration", duration_seconds=-1, note=NOTE)
    attempt("no time, not a lapse", occurred_at=None, note=NOTE)
    attempt("no day", day=None, note=NOTE)
    print("entries:", count(), "refused:", len(errors))
    print("note in an error:", any(NOTE in error for error in errors))

def ids():
    add()
    gone = add()
    with engine.begin() as connection:
        connection.execute(text("DELETE FROM activity_entry WHERE id = :id"), {"id": gone})
    print("deleted id:", gone, "next id:", add())

{"store": store, "refuse": refuse, "ids": ids}[sys.argv[1]]()
engine.dispose()
EOF

cat > "$W/seed.py" <<'EOF'
# Puts one invented row in a table that existed before this branch.
import os, sqlite3
db = sqlite3.connect(os.environ["MILES_DB_PATH"])
now = "2031-01-01 00:00:00"
db.execute("INSERT INTO system (created_at, updated_at, uid, name, description, version) VALUES (?, ?, 's1', 'Synthetic', '', 1)", (now, now))
db.commit()
EOF

cat > "$W/rows.py" <<'EOF'
# Prints that row, and how many activity entries there are.
import os, sqlite3
db = sqlite3.connect(os.environ["MILES_DB_PATH"])
print("system:", db.execute("SELECT id, uid, name FROM system").fetchall())
print("activity entries:", db.execute("SELECT count(*) FROM activity_entry").fetchone()[0])
EOF

cat > "$W/start.sh" <<'EOF'
# Starts the app, prints its health check, then stops it.
.venv/Scripts/miles serve > "$W/serve.log" 2>&1 & P=$!
for i in $(seq 60); do curl -s "http://127.0.0.1:$MILES_PORT/api/health" && break; sleep 0.5; done; echo
kill $P; wait $P 2>/dev/null; true
EOF

. "$W/env.sh" && echo ready
```

- Every row that needs a database uses its own, so the rows can run in any order. To repeat a row, run the block again first.
- `npm` also prints the command it runs, as lines starting with `>`. Ignore those and blank lines.
- When finished: `rm -rf "$TEMP/miles-pr236"`.

| Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|
| 1. Exactly one newest revision, so MILES can start | `. "$TEMP/miles-pr236/env.sh"; npm run alembic -- heads` | Exactly one revision line: `a9771580536e (head)` | cli | ✅ auto: one line, `a9771580536e (head)` |
| 2. A new database gets the activity table, and the models and migration agree | `. "$TEMP/miles-pr236/env.sh"; npm run alembic -- upgrade head; npm run alembic -- current; npm run alembic -- check; echo "exit $?"; py "$W/tables.py"` | `a9771580536e (head)`, then `No new upgrade operations detected.` and `exit 0`. Then exactly thirteen lines: `active_system True`, `activity_entry True`, `ai_call True`, `alembic_version False`, `calendar True`, `calendar_event True`, `calendar_source True`, `conversation True`, `ledger_entry True`, `message True`, `sqlite_sequence False`, `system True`, `system_primitive True` | cli | ✅ auto: head `a9771580536e`, no new operations, exit 0, the thirteen expected table lines |
| 3. Valid entries are saved and read back, including a lapse with no time and an entry logged for an earlier day | `. "$TEMP/miles-pr236/env.sh"; export MILES_DB_PATH="$W/store/miles.db"; py "$W/entries.py" store` | Exactly six lines. The first is the full entry, with its time converted to UTC: `full: 2031-01-02, 2031-01-01 20:00:00+00:00, made_up, made_up_item, 1, Invented gear, made_up_reason, Invented private note, 0, s1`. Then `only day, time and kind -> saved`, `lapse without a time -> saved`, `lapse with a time -> saved`, `logged for an earlier day -> saved`, `entries: 5` | cli | ✅ auto: the six expected lines, time read back as 2031-01-01 20:00 UTC, `entries: 5` |
| 4. A deleted entry's id isn't given to a new entry | `. "$TEMP/miles-pr236/env.sh"; export MILES_DB_PATH="$W/ids/miles.db"; py "$W/entries.py" ids` | Exactly one line: `deleted id: 2 next id: 3` | cli | ✅ auto: `deleted id: 2 next id: 3` |
| 5. Malformed entries are refused by the right check, nothing is stored, and no error shows the note | `. "$TEMP/miles-pr236/env.sh"; export MILES_DB_PATH="$W/refuse/miles.db"; py "$W/entries.py" refuse` | Exactly eleven lines: `capital in kind -> CHECK constraint failed: ck_activity_entry_kind_format`, `empty kind -> CHECK constraint failed: ck_activity_entry_kind_format`, `hyphen in reason -> CHECK constraint failed: ck_activity_entry_reason_format`, `digit in item type -> CHECK constraint failed: ck_activity_entry_item_type_format`, `item type without id -> CHECK constraint failed: ck_activity_entry_item_link_together`, `item id without type -> CHECK constraint failed: ck_activity_entry_item_link_together`, `negative duration -> CHECK constraint failed: ck_activity_entry_duration_not_negative`, `no time, not a lapse -> CHECK constraint failed: ck_activity_entry_occurred_at_unless_lapse`, `no day -> NOT NULL constraint failed: activity_entry.day`, `entries: 0 refused: 9`, `note in an error: False` | cli | ✅ auto: the eleven expected lines, `entries: 0 refused: 9`, `note in an error: False` |
| 6. Undoing the revision removes only the activity table, even with entries in it, and upgrading brings it back empty | `. "$TEMP/miles-pr236/env.sh"; export MILES_DB_PATH="$W/down/miles.db"; py "$W/entries.py" ids; py "$W/seed.py"; npm run alembic -- downgrade fcd812f39f71; py "$W/tables.py"; npm run alembic -- upgrade head; npm run alembic -- current; py "$W/rows.py"` | `deleted id: 2 next id: 3`. After the downgrade, exactly twelve lines: `active_system True`, `ai_call True`, `alembic_version False`, `calendar True`, `calendar_event True`, `calendar_source True`, `conversation True`, `ledger_entry True`, `message True`, `sqlite_sequence False`, `system True`, `system_primitive True`. Then `a9771580536e (head)`, `system: [(1, 's1', 'Synthetic')]`, `activity entries: 0` | cli | ✅ auto: twelve tables after the downgrade, then head again, system row kept, 0 activity entries |
| 7. A normal start upgrades a database from the previous version, keeps its rows and records nothing | `. "$TEMP/miles-pr236/env.sh"; export MILES_DB_PATH="$W/old/miles.db"; npm run alembic -- upgrade fcd812f39f71; py "$W/seed.py"; . "$W/start.sh"; py "$W/rows.py"` | `{"status":"ok","name":"MILES","version":"0.1.0","db_revision":"a9771580536e"}`, then `system: [(1, 's1', 'Synthetic')]` and `activity entries: 0` | cli | ✅ auto: health `ok` at `a9771580536e`, system row kept, 0 activity entries; nothing left listening on 8836 |

### Verification run
- Commit: 10db044 · Date: 2026-12-19 · Result: PASS
- ✅ 7 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 7. Proposed doc changes
Drafted here, applied at Finish & Cleanup.

### 7.1 New testing section
Add "Manual Activity Storage Testing (dev/test-only)" to `docs/TESTING_AND_EVALUATION.md` under the next free number, with a contents entry, §6's setup block and its rows. No change to "Local verification setup" is needed.

### 7.2 Existing testing rows that go stale
Edit these rows in place. If another revision merges first, use the newest revision's id and tables instead.

- **§10, §12, §14, §15, §19, §23 and §26:** where `fcd812f39f71` is the expected *newest* revision (`current`, `heads`, the health check, Home's "Database revision"), change it to `a9771580536e`. Keep it where it names the conversation tables' own revision or file: §26's opening sentence and §10's migration file list.
- **§10, sentence above the setup:** the latest revision adds `activity_entry` (#223).
- **§10, first run:** add `activity_entry` to the `CREATE TABLE` list.
- **§10, "One step down removes only the two conversation tables":** one step down now removes `activity_entry`. Retitle it, expect twelve `CREATE TABLE` lines at first, then the same list with `conversation` and `message` still present, and the value `fcd812f39f71`.
- **§10, upgrade from PR #148's revision:** the count `11` becomes `12`.
- **§10, new revision in a copy:** add `a9771580536e_activity_entry_table.py` to the file list; `8 files already formatted` becomes `9`.
- **§19, §23 and §26, full table lists after an upgrade to the newest revision:** twelve lines become thirteen, with `activity_entry True` after `active_system True`. The lists after a downgrade stay as they are.
- **§4 and §19, model registry rows:** add `'activity_entry'` after `'active_system'`. §4's row was already out of date: it also lacks `'conversation'` and `'message'`.

### 7.3 Other docs
- `docs/architecture.md` and `docs/TODO.md` are already updated in this PR.
- `docs/TODO.md`, "Composite constraint names": add "The `ix` template has the same limit, so `activity_entry`'s two-column index (#223) is named by hand." This fact is otherwise only in the plan and a code comment.
- `docs/architecture.md`, when T2 adds the service: state that append-only and the validation in §4.1 belong to `miles.activity`, not the database.

## 8. Ready to merge? / Suggested further changes?
Ready to merge once the rows in §6 pass and the single-head check in §5 is repeated. No further changes suggested.
