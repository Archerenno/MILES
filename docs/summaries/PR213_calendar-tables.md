# PR #213: Calendar tables (issue #157, epic #5 task T3)

## 1. Criticality
Criticality: med

- Technical risk: med. It adds a database migration that runs by itself on the owner's real database at the next start, with no backup. The migration only creates three empty tables and their indexes and touches no existing table or row. If it were wrong, the likely harm is that MILES refuses to start, or that a later calendar pull can't save an event. Reverting the code after the migration has run also needs the downgrade in §4.2, but no data would be lost.
- Design decisions: low. Nothing reads or writes the tables yet, so the owner notices no change (§3).
- Considered higher: high, for "storing real data for the first time in a format that is costly to change later". It doesn't apply: the tables stay empty until later tasks, and calendar data can be pulled again from Google and iCloud.
- Criteria resting only on testing-table rows: none

## 2. What was built, compared with the plan

### 2.1 What it's for

MILES will pull the owner's Google and iCloud calendars, read-only. Before anything can be pulled, there has to be somewhere to keep it. This PR adds that storage and nothing else: no pulling, no reading, no settings and no screen.

### 2.2 The three tables

- **How each account's last pull went** (`calendar_source`, one row for Google and one for iCloud). It records when MILES last tried, when it last fully succeeded, how the last try ended (for example fine, sign-in needed or unreachable) and which dates are covered. A later screen can then say "last updated at" or "sign in again" without asking the provider.
- **Which calendars were found** (`calendar`). Each belongs to an account and to the work or personal side. The same calendar can't be recorded twice within an account.
- **The events** (`calendar_event`, one row per occurrence). A weekly class is stored as its separate dates, not as a repeat rule, so later code never has to work out repeats.

No attendees, organiser, guest list, conference link or reminder has a column, as the epic scope requires for privacy.

### 2.3 What the database refuses by itself

The code that fills these tables comes later, so the tables guard against its mistakes:

- An event is either all-day, with two dates, or timed, with two exact times. A mix, half of one, or an "all-day" flag that contradicts the rest is refused. Without this, an event could show on the wrong day or not at all.
- Fields with a fixed set of values accept only those values. `declined` isn't one of them, because declined events are never stored.
- The same occurrence can't be stored twice in one calendar, so a repeated pull can't create duplicates.
- A calendar that still has events can't be deleted, so no event is left pointing at nothing.
- A deleted row's id is never given to a new row.

The models are in `src/miles/db/calendar.py` and the migration is `7353c1d58eb8_calendar_tables.py`.

### 2.4 Differences from the plan

The columns, constraints, names and migration match the plan. There is one deviation, which the reviewer judged necessary: two more existing test files changed than the plan listed, because both assumed no further tables would be added.

- `tests/test_db_systems.py` holds another fixed list of tables, so the three new names were added.
- `tests/test_db_ai_call.py` assumed its migration was the newest. It now undoes any later migration first, then makes the same check as before.

Review took one round and was approved. CI is green on both jobs.

## 3. Design decisions

None that the owner would notice. The epic scope (§3.3) set what is stored, and nothing uses it yet.

## 4. Technical notes

### 4.1 Choices made by the planner

- **Start and end order isn't enforced by the database.** An event that ends before it starts would be accepted. The plan leaves this to the pull service (T5, #159), because a database rule could let one odd event from a provider fail a whole pull. If T5 missed it, such an event could show with a nonsensical length.
- **Text length isn't limited by the database** either. T5 cuts long titles, locations and descriptions before saving.
- **The lists of allowed values are exported** from `miles.db.calendar` (`SOURCES`, `WORKSPACES`, `OUTCOMES`, `SHOWS_AS`, `RESPONSES`), so later tasks use one list. Adding a value later needs a migration, because the database checks them too.
- **The small helper that writes those checks is copied** from `miles.db.ai_call` rather than shared, to avoid changing a file this task doesn't own.
- **Two constraint names are written by hand.** The automatic name for the calendar one would have been `uq_calendar_source`, which reads like another table's.

### 4.2 Risks and gotchas

- **Another migration could merge first.** This one follows `ebd7a3d25ed5`, which is still the newest on `main`, and no other open PR adds a migration (checked 2026-12-18). If one merges first, this one must be re-pointed at it. Otherwise there are two "newest" migrations, a test fails and MILES won't start.
- **Reverting after MILES has started on this version takes two steps.** The older code doesn't recognise the new migration id and refuses to start. Before reverting the code, run `npm run alembic -- downgrade ebd7a3d25ed5`, which removes only the three calendar tables.
- **A later change that rebuilds one of these tables** (`batch_alter_table`) must pass `sqlite_autoincrement=True` again, or ids could be reused. A test catches this.

### 4.3 Reviewer's notes, none blocking

- The downgrade test finds its migration by the word "calendar" in the migration's message. A second calendar migration would make it fail until the search is narrowed.
- The test that saves and reads back an account's status writes the last outcome but doesn't check it on reading. Other tests check that each allowed outcome is accepted.
- The database doesn't enforce start and end order (§4.1).
- The newest migration on `main` must be checked again just before merging (§4.2).

## 5. To check before merging

1. Just before merging, confirm that `ebd7a3d25ed5` is still the newest migration on `origin/main`.
2. Confirm you're happy that start and end order is left to T5 (#159) and not enforced here.

## 6. Proposed doc changes

For Finish & Cleanup to apply. `docs/architecture.md` is already updated in this PR.

### 6.1 `README.md`, Backend conventions

Add after the "Call log table" bullet. The plan left `README.md` out because the issue doesn't list it, but the earlier table groups each have a bullet there:

> - **Calendar tables.** ML-07's three tables (`calendar_source`, `calendar`, `calendar_event`) live in `miles.db.calendar`, which also exports the allowed values of each fixed-value column. An event is one occurrence: all-day with `start_date` and an exclusive `end_date`, or timed with `starts_at` and `ends_at`; the `time_shape` check refuses anything else. The database doesn't check that an end follows its start or limit text length, so the calendar service must. Delete a calendar's events before the calendar. No attendee, organiser, conference link or reminder is stored. A later `batch_alter_table` must pass `sqlite_autoincrement=True` in `table_kwargs` again.

### 6.2 `docs/TODO.md`

- "Decide on id reuse": add that the three calendar tables use `AUTOINCREMENT` too (#157).
- "Composite constraint names": the calendar tables are the first with composite unique constraints, and both are named by hand (#157). The templates themselves are unchanged.
- Add: "**Narrow the calendar migration test when a second calendar migration is added.** `test_revision_downgrades_and_upgrades` in `tests/test_db_calendar.py` finds its revision by 'calendar' in the message and expects exactly one. (From PR #213.)"
- Add: "**Small test gap.** `test_source_round_trip` writes `last_outcome` but doesn't check it on reading back. (From PR #213.)"

### 6.3 `docs/TESTING_AND_EVALUATION.md`

- Add the section in §7 as a new section, "Manual Calendar Storage Testing", and list it in the contents.
- This PR changes the expected output of existing rows. Edit those rows in place rather than adding new ones:
  - **Newest migration id.** Where rows expect the newest id, or `(head)`, change `ebd7a3d25ed5` to `7353c1d58eb8`. This affects sections 10, 12, 14, 15 and 19.
  - **Table lists.** Add `calendar`, `calendar_event` and `calendar_source` to the registry rows in sections 4 and 19, the first-run row in section 10, and the table lists in section 19 (seven lines become ten).
  - **Section 10, "One step down".** One step down now removes the three calendar tables and leaves `ai_call`, at `ebd7a3d25ed5`. There are nine `CREATE TABLE` lines before it, not six.
  - **Section 10, "A database at PR #148's revision".** The final count is 9, not 6.
  - **Section 10, "A new revision is created".** The file list gains `7353c1d58eb8_calendar_tables.py`, and `6 files already formatted` becomes 7.

## 7. Manual testing for this branch

Run everything in Git Bash on Windows from the worktree root, after `npm run setup`. The app doesn't need to be running; row 4 starts and stops its own copy on port 8813, which must be free. All data is invented and lives in `$TEMP/miles-pr213`, never in a real database. Run this block once; it must end with `ready`.

```bash
W="$(cygpath -m "$TEMP")/miles-pr213"
rm -rf "$W" && mkdir -p "$W"

cat > "$W/env.sh" <<EOF
cd "$(cygpath -m "$PWD")"
W="$W"
unset VIRTUAL_ENV
export MILES_DB_PATH="\$W/db/miles.db" MILES_PRIVATE_DIR="\$W/private" MILES_PORT=8813
py() { .venv/Scripts/python "\$@"; }
EOF

cat > "$W/tables.py" <<'EOF'
# Every table in the database, and whether its definition says AUTOINCREMENT.
import os, sqlite3
db = sqlite3.connect(os.environ["MILES_DB_PATH"])
for name, sql in db.execute("SELECT name, sql FROM sqlite_master WHERE type='table' ORDER BY name"):
    print(name, "AUTOINCREMENT" in sql)
EOF

cat > "$W/events.py" <<'EOF'
# Saves invented events through the app's own engine, then tries rows the database must refuse.
from datetime import UTC, date, datetime
from sqlalchemy import text
from sqlmodel import Session
from miles.config import load_settings
from miles.db import create_db_engine
from miles.db.calendar import Calendar, CalendarEvent

engine = create_db_engine(load_settings())
nine, ten = datetime(2031, 3, 4, 9, tzinfo=UTC), datetime(2031, 3, 4, 10, tzinfo=UTC)
day, next_day = date(2031, 3, 4), date(2031, 3, 5)
timed = {"all_day": False, "starts_at": nine, "ends_at": ten}
all_day = {"all_day": True, "start_date": day, "end_date": next_day}

def save(label, row):
    with Session(engine) as session:
        session.add(row)
        try:
            session.commit()
            print(label, "-> saved")
            return row.id
        except Exception as error:
            print(label, "->", error.orig)

def event(key, **values):
    base = {"calendar_id": cal, "external_key": key, "title": "Test event", "shows_as": "busy", "response": "none"}
    return CalendarEvent(**(base | values))

cal = save("calendar", Calendar(source="google", workspace="work", external_id="cal-1", name="Test calendar"))
save("timed event", event("e1", **timed))
save("all-day event", event("e2", **all_day))
save("both shapes", event("e3", **(all_day | timed)))
save("no times", event("e4", all_day=False))
save("declined", event("e5", **(timed | {"response": "declined"})))
save("same key again", event("e1", **timed))
with engine.begin() as connection:
    try:
        connection.execute(text("DELETE FROM calendar"))
        print("delete calendar -> deleted")
    except Exception as error:
        print("delete calendar ->", error.orig)
engine.dispose()
EOF

cat > "$W/seed.py" <<'EOF'
# Puts one invented row in an existing table.
import os, sqlite3
db = sqlite3.connect(os.environ["MILES_DB_PATH"])
now = "2031-01-01 00:00:00"
db.execute("INSERT INTO system (created_at, updated_at, uid, name, description, version) VALUES (?, ?, 's1', 'Synthetic', '', 1)", (now, now))
db.commit()
EOF

cat > "$W/kept.py" <<'EOF'
# Prints the rows of that table.
import os, sqlite3
print(sqlite3.connect(os.environ["MILES_DB_PATH"]).execute("SELECT id, uid, name, created_at FROM system").fetchall())
EOF

cat > "$W/start.sh" <<'EOF'
# Starts the app, prints its health check, then stops it.
.venv/Scripts/miles serve > "$W/serve.log" 2>&1 & P=$!
for i in $(seq 60); do curl -s "http://127.0.0.1:$MILES_PORT/api/health" && break; sleep 0.5; done; echo
kill $P; wait $P 2>/dev/null; true
EOF

. "$W/env.sh" && echo ready
```

`npm` also prints the command it runs, as lines starting with `>`; ignore those. Rows 1 to 3 run in order on the same database; row 4 stands alone. To repeat a row, run the block again first. When finished: `rm -rf "$TEMP/miles-pr213"`.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Upgrading a new database creates the three calendar tables, and the models and migration agree | `. "$TEMP/miles-pr213/env.sh"; npm run alembic -- upgrade head; npm run alembic -- current; npm run alembic -- check; echo "exit $?"; py "$W/tables.py"` | `7353c1d58eb8 (head)`, then `No new upgrade operations detected.` and `exit 0`. Then exactly ten lines: `active_system True`, `ai_call True`, `alembic_version False`, `calendar True`, `calendar_event True`, `calendar_source True`, `ledger_entry True`, `sqlite_sequence False`, `system True`, `system_primitive True` | cli | ✅ auto: `7353c1d58eb8 (head)`, no new upgrade operations, `exit 0`, exactly the ten expected lines |
| 2 | Valid events are saved, and the database refuses bad ones | After row 1: `. "$TEMP/miles-pr213/env.sh"; py "$W/events.py"` | Exactly eight lines: `calendar -> saved`, `timed event -> saved`, `all-day event -> saved`, `both shapes -> CHECK constraint failed: ck_calendar_event_time_shape`, `no times -> CHECK constraint failed: ck_calendar_event_time_shape`, `declined -> CHECK constraint failed: ck_calendar_event_response_valid`, `same key again -> UNIQUE constraint failed: calendar_event.calendar_id, calendar_event.external_key`, `delete calendar -> FOREIGN KEY constraint failed` | cli | ✅ auto: exactly the eight expected lines: 3 saved, 5 refused with the named constraints |
| 3 | Downgrading removes only the calendar tables, even with rows in them, and upgrading restores them | After row 2: `. "$TEMP/miles-pr213/env.sh"; npm run alembic -- downgrade ebd7a3d25ed5; py "$W/tables.py"; npm run alembic -- upgrade head; npm run alembic -- current; py "$W/tables.py" \| grep calendar` | After the downgrade, exactly seven lines: `active_system True`, `ai_call True`, `alembic_version False`, `ledger_entry True`, `sqlite_sequence False`, `system True`, `system_primitive True`. Then `7353c1d58eb8 (head)`, `calendar True`, `calendar_event True`, `calendar_source True` | cli | ✅ auto: seven lines after the downgrade, no calendar tables; head and all three calendar tables back after the upgrade |
| 4 | A normal start upgrades a database from the previous version and keeps its rows | `. "$TEMP/miles-pr213/env.sh"; export MILES_DB_PATH="$W/old/miles.db"; npm run alembic -- upgrade ebd7a3d25ed5; py "$W/seed.py"; py "$W/kept.py"; . "$W/start.sh"; py "$W/tables.py" \| grep calendar; py "$W/kept.py"` | `[(1, 's1', 'Synthetic', '2031-01-01 00:00:00')]`, then `{"status":"ok","name":"MILES","version":"0.1.0","db_revision":"7353c1d58eb8"}`, then `calendar True`, `calendar_event True`, `calendar_source True`, then the same first line again | cli | ✅ auto: seeded row identical before and after; health check returned `db_revision` `7353c1d58eb8`; three calendar tables present; port 8813 no longer listening afterwards |

### Verification run
- Commit: c3872a5 · Date: 2026-12-18 · Result: PASS
- ✅ 4 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Recommendation

**Ready to merge?** Yes, once the rows in §7 pass, the deeper review that a med rating calls for is done, and the newest migration on `main` has been checked again (§5).

**Suggested further changes?** None needed. The two test notes in §4.3 can wait as follow-ups.
