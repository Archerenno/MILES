# PR #240: Activity service package (#224)

Task T2 of epic #68 (ML-30, activity history). Branch `feat/issue-224-activity-service`, base `main`. One review round, approved.

## 1. Criticality
Criticality: med

- Technical risk: med. This is the one way that every later feature will write the owner's history, and it changes the import rule shared by all service packages. If a rule here were wrong, entries could later be filed under the wrong day, or good entries refused. Reverting this PR puts everything right today, because nothing calls the package and no entry exists. That stops being true once T3 to T6 start recording.
- Design decisions: low. The owner sees no difference. The rules in §3 only take effect when later tasks use them.
- Considered higher: high, for storing real data for the first time in a format that is costly to change. It doesn't apply, because this PR stores nothing and adds no table or column.
- Criteria resting only on testing-table rows: none

## 2. What was built

### 2.1 One checked way to write history

The table for the activity history has existed since PR #236, but the database checks little. It would accept the wrong day, an empty item id or a duration that isn't a number, and such mistakes would quietly spoil the history that later features read.

This PR adds a single function that checks everything first. If any value is wrong, it refuses the whole entry and stores nothing. If all is well, it adds one entry to the work the calling feature is already doing, and that feature decides when to save. An entry and the action it belongs to can therefore be saved together. (`add_entry` in `src/miles/activity/entries.py`.)

### 2.2 The fixed lists

What can be recorded is a short list in code: opening a section, and a lapse. There are four reasons for skipping something and six causes of a lapse, exactly as the epic's scope sets out. A misspelt name is refused, so it can't split the history in two. Later features add their own kinds to the list without a database change.

### 2.3 Which day an entry belongs to

An entry belongs to the owner's local day, not the UTC day, which differs for much of the day in New Zealand. The day is worked out from the time of the event using the computer's time zone. The exception is a lapse logged for a day with no known time: the caller gives the day, and the time stays empty rather than being invented. (`src/miles/activity/localday.py`, used only inside this package.)

### 2.4 Private words stay out of errors

A note can hold the owner's private words. A refusal therefore says only which field broke which rule, never what was sent, and the package logs nothing.

### 2.5 Who may use it

Service packages normally may not import each other, which keeps the code free of loops. Every service needs to record history, so `miles.activity` is now the one exception: any service may import it, and it imports none of them. Automated tests enforce both directions.

### 2.6 Built compared with planned

No material divergence. `docs/architecture.md`, `README.md` and `docs/TODO.md` are already updated in this PR, as the plan asked and the reviewer accepted.

## 3. Design decisions

Nobody experiences any of these yet. They are rules about what the history will hold, chosen by the planner as `ASSUMED:` unless noted. None changes the table. Each can be changed freely until entries are recorded.

### 3.1 Wrong values are refused, never corrected
A date with a time passed as the day, or a duration of `1.5` or `"5"`, is refused rather than converted. Converting would mean guessing which was meant. Durations are whole seconds from 0 up to the largest number SQLite holds.

### 3.2 A lapse always needs a cause
A lapse with no cause is refused. This follows the epic's assumption that a lapse always has one.

### 3.3 The day is given only for a lapse with no time
In every other case it is worked out, so the day and the time can't disagree.

### 3.4 Names and ids are limited to 200 characters
Item types, item ids, the gear and the sub-system id must not be blank and may hold at most 200 characters. No limit was stated anywhere, so 200 is the planner's own number. The 500-character limit on notes comes from the scope.

### 3.5 Text that can't be stored safely is refused
This means a NUL character, or half of a split emoji. SQLite cuts text short at the first. The second fails only while saving, with an error that contains the whole text.

## 4. Technical notes

### 4.1 Conventions
- There is no migration, dependency, setting, route or change to `uv.lock`.
- The item type's stricter check is in the service only. The table's own check is unchanged, because the epic allows exactly one migration. Code that bypassed `add_entry` could still store a malformed type.
- "Only ever add" is also a service rule. The database doesn't prevent a change or a delete.
- All refusals use one error class, `InvalidEntry`, with no error code.
- The local-day helper returns no instant when no time is given, and takes a time only as strict `HH:MM` text.

### 4.2 Gotchas for later tasks
- **Import guards in #214 and #215.** Both PRs are open and add a service package with its own guard. Whichever of #214, #215 and this PR merges later must add `miles.activity` to those guards. Otherwise those packages can't record history: their tests fail when they first try. Users would notice nothing.
- **T5 (#227), dates far away.** A very old or far-future date, such as the year 1500 or 3500, is refused when a time is given, because the computer can't convert it. A lapse with only a day has no such limit.
- **T5 (#227), lists from JSON.** `item` must be a tuple. A list taken straight from JSON is refused, so the route must convert it.
- **T5 (#227), future times.** They aren't refused here. That rule is left to the route.
- **Database errors.** An exception from this table can still carry the note in its `params`, so it must never be logged.

### 4.3 Risks
The main risk is an entry filed under the wrong day, which would make later counts and streaks wrong. Tests cover both sides of local midnight, clock changes and the computer's own time zone. The clock-change tests use an invented zone, because this computer has no time-zone database installed.

## 5. What to check before merging

- Nothing blocks the merge.
- If #214 or #215 has merged by then, add `miles.activity` to its import guard first (§4.2).
- Optional: is 200 characters a sensible limit for names and ids (§3.4)? It is easy to change later.

## 6. Proposed doc changes

- `docs/TESTING_AND_EVALUATION.md`: add a section "Manual Activity Service Testing (dev/test-only)" after the last one, with a contents line, holding §7 without its Verified column. No existing rows change. §28 tests the table directly and stays as it is.
- `docs/TODO.md`: if #214 or #215 is still open at the merge, add: "**Add `miles.activity` to the import guards of `miles.tasks` (#214) and the calendar service (#215).** Whichever merges after #240 does it. (From PR #240.)"
- `docs/TODO.md`: add: "**For #227: `add_entry` takes `item` as a tuple, so convert a JSON list first. It refuses dates too far away to convert (such as 1500 or 3500) when a time is given, but not for a lapse with only a day.** (From PR #240.)"
- `docs/architecture.md` and `README.md`: no further change.

## 7. Manual testing for this branch

Nothing in the app uses the package yet, so a small script calls it. Run everything in Git Bash on Windows from the worktree root, after `npm run setup`. The app doesn't need to be running. Row 8 starts and stops its own copy on port 8840, which must be free. All data is invented and lives in `$TEMP/miles-pr240`, never in a real database. Run this block once; it must end with `ready`.

```bash
W="$(cygpath -m "$TEMP")/miles-pr240"
rm -rf "$W" && mkdir -p "$W"

cat > "$W/env.sh" <<EOF
cd "$(cygpath -m "$PWD")"
W="$W"
unset VIRTUAL_ENV
export MILES_DB_PATH="\$W/db/miles.db" MILES_PRIVATE_DIR="\$W/private" MILES_PORT=8840
py() { .venv/Scripts/python "\$@"; }
EOF

cat > "$W/write.py" <<'EOF'
# Writes invented entries with add_entry.
# Usage: python write.py store|days|today|notes|refuse|commit|clock
import sys
from datetime import UTC, date, datetime, timedelta, timezone
from sqlmodel import Session, select
from miles.activity.entries import add_entry
from miles.activity.errors import InvalidEntry
from miles.activity.localday import local_instant
from miles.config import load_settings
from miles.db import create_db_engine
from miles.db.activity import ActivityEntry
from miles.db.migrate import migrate_to_head

settings = load_settings()
migrate_to_head(settings)
engine = create_db_engine(settings)
AHEAD = timezone(timedelta(hours=13))
NOON = datetime(2031, 1, 2, 12, tzinfo=UTC)
SECRET = "Invented private words"

def write(kind="section_opened", **values):
    with Session(engine) as session:
        add_entry(session, kind, **values)
        session.commit()
    with Session(engine) as session:
        return session.exec(select(ActivityEntry).order_by(ActivityEntry.id.desc())).first()

def count():
    with Session(engine) as session:
        return len(session.exec(select(ActivityEntry)).all())

def store():
    row = write(occurred_at=NOON, item=("section", "home"), gear="Invented gear", reason="no_time",
                note="Invented note", duration_seconds=90, subsystem_uid="s1", zone=UTC)
    print("full:", ", ".join(str(v) for v in (row.day, row.occurred_at, row.kind, row.item_type, row.item_id,
          row.gear, row.reason, row.note, row.duration_seconds, row.subsystem_uid)))
    row = write("lapse", reason="tired", day=date(2031, 1, 5))
    print("lapse with only a day:", row.day, row.occurred_at, row.reason)
    print("entries:", count())

def days():
    midnight = datetime(2031, 1, 1, 11, tzinfo=UTC)
    print("one second before local midnight:", write(occurred_at=midnight - timedelta(seconds=1), zone=AHEAD).day)
    print("local midnight:", write(occurred_at=midnight, zone=AHEAD).day)
    print("same moment, UTC:", write(occurred_at=midnight, zone=UTC).day)

def today():
    before = datetime.now().date()
    row = write()
    print("day is this computer's date:", row.day in (before, datetime.now().date()))
    print("time is now:", abs(datetime.now(UTC) - row.occurred_at) < timedelta(minutes=1))

def notes():
    print("trimmed:", repr(write(note="  first\nsecond  ").note))
    print("only spaces:", write(note="   ").note)
    print("500 characters after trimming:", len(write(note=" " + "n" * 500 + " ").note))

def refuse():
    lapse = {"kind": "lapse", "reason": "tired"}
    cases = [
        ("unknown kind", {"kind": SECRET}),
        ("lapse with no cause", {"kind": "lapse"}),
        ("lapse with a skip reason", {"kind": "lapse", "reason": "no_time"}),
        ("section open with a lapse cause", {"reason": "tired"}),
        ("time with no time zone", {"occurred_at": datetime(2031, 1, 2)}),
        ("day with a section open", {"day": date(2031, 1, 2)}),
        ("day and time together", lapse | {"day": date(2031, 1, 2), "occurred_at": NOON}),
        ("datetime as the day", lapse | {"day": NOON}),
        ("item with no id", {"item": ("task",)}),
        ("item as a list", {"item": ["task", "1"]}),
        ("capital in item type", {"item": ("Task", "1")}),
        ("line break after item type", {"item": ("task\n", "1")}),
        ("blank gear", {"gear": "  "}),
        ("201-character id", {"item": ("task", "x" * 201)}),
        ("501-character note", {"note": SECRET.ljust(501, "n")}),
        ("NUL in note", {"note": SECRET + "\x00"}),
        ("half an emoji in note", {"note": SECRET + "\ud83d"}),
        ("duration as text", {"duration_seconds": "5"}),
        ("duration 1.5", {"duration_seconds": 1.5}),
        ("duration True", {"duration_seconds": True}),
        ("duration -1", {"duration_seconds": -1}),
    ]
    leaked = False
    for label, values in cases:
        try:
            write(**values)
            print(label, "-> SAVED")
        except InvalidEntry as error:
            leaked = leaked or SECRET in repr(error) or error.__context__ is not None
            print(label, "->", error)
    print("entries:", count(), "leaked:", leaked)

def commit():
    with Session(engine) as session:
        add_entry(session, "section_opened")
    print("not committed:", count())
    with Session(engine) as session:
        add_entry(session, "section_opened", gear="kept")
        try:
            add_entry(session, "section_opened", gear="")
        except InvalidEntry as error:
            print("refused:", error)
        session.commit()
    print("committed after a refusal:", count())

def clock():
    print("09:00 at +13:", local_instant(date(2031, 1, 2), "09:00", zone=AHEAD))
    print("no time:", local_instant(date(2031, 1, 2), None, zone=AHEAD))
    for text in ("24:00", "9:00", "09:00:00"):
        try:
            print(text, "->", local_instant(date(2031, 1, 2), text, zone=AHEAD))
        except InvalidEntry as error:
            print(text, "->", error)

{f.__name__: f for f in (store, days, today, notes, refuse, commit, clock)}[sys.argv[1]]()
engine.dispose()
EOF

cat > "$W/rows.py" <<'EOF'
# Prints how many activity entries there are.
import os, sqlite3
db = sqlite3.connect(os.environ["MILES_DB_PATH"])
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
- When finished: `rm -rf "$TEMP/miles-pr240"`.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | A full entry, and a lapse with only a day, are saved and read back | `. "$TEMP/miles-pr240/env.sh"; export MILES_DB_PATH="$W/store/miles.db"; py "$W/write.py" store` | Exactly three lines: `full: 2031-01-02, 2031-01-02 12:00:00+00:00, section_opened, section, home, Invented gear, no_time, Invented note, 90, s1`, `lapse with only a day: 2031-01-05 None tired`, `entries: 2` | cli | ✅ auto: full entry and lapse lines match, entries: 2 |
| 2 | The day changes at local midnight, not UTC midnight | `. "$TEMP/miles-pr240/env.sh"; export MILES_DB_PATH="$W/days/miles.db"; py "$W/write.py" days` | Exactly three lines: `one second before local midnight: 2031-01-01`, `local midnight: 2031-01-02`, `same moment, UTC: 2031-01-01` | cli | ✅ auto: three day lines match |
| 3 | With no time given, an entry is stored as now, on this computer's own date | `. "$TEMP/miles-pr240/env.sh"; export MILES_DB_PATH="$W/today/miles.db"; py "$W/write.py" today` | Exactly two lines: `day is this computer's date: True`, `time is now: True` | cli | ✅ auto: both lines True |
| 4 | Notes are trimmed, an empty one is stored as nothing, and 500 characters fit | `. "$TEMP/miles-pr240/env.sh"; export MILES_DB_PATH="$W/notes/miles.db"; py "$W/write.py" notes` | Exactly three lines: `trimmed: 'first\nsecond'` (with a visible `\n`), `only spaces: None`, `500 characters after trimming: 500` | cli | ✅ auto: three lines match |
| 5 | Every kind of wrong value is refused, nothing is stored, and no error repeats the private text | `. "$TEMP/miles-pr240/env.sh"; export MILES_DB_PATH="$W/refuse/miles.db"; py "$W/write.py" refuse` | 22 lines. The first 21 each name a case, then `->` and the rule it broke, such as `datetime as the day -> day must be a date with no time.` and `duration as text -> duration_seconds must be a whole number, 0 or more.` None says `SAVED` or contains `Invented private words`. The last is `entries: 0 leaked: False` | cli | ✅ auto: 22 lines, 21 refusals, none SAVED, entries: 0 leaked: False |
| 6 | Nothing is stored until the caller saves, and a refusal doesn't harm the caller's other work | `. "$TEMP/miles-pr240/env.sh"; export MILES_DB_PATH="$W/commit/miles.db"; py "$W/write.py" commit` | Exactly three lines: `not committed: 0`, `refused: gear must not be blank.`, `committed after a refusal: 1` | cli | ✅ auto: three lines match |
| 7 | A local day and time become the right moment, no time gives none, and malformed times are refused | `. "$TEMP/miles-pr240/env.sh"; export MILES_DB_PATH="$W/clock/miles.db"; py "$W/write.py" clock` | Exactly five lines: `09:00 at +13: 2031-01-01 20:00:00+00:00`, `no time: None`, then `24:00`, `9:00` and `09:00:00`, each followed by `-> time must be a 24-hour time written as HH:MM.` | cli | ✅ auto: five lines match |
| 8 | The app still starts normally and records nothing by itself | `. "$TEMP/miles-pr240/env.sh"; export MILES_DB_PATH="$W/start/miles.db"; . "$W/start.sh"; py "$W/rows.py"` | `{"status":"ok","name":"MILES","version":"0.1.0","db_revision":"a9771580536e"}`, then `activity entries: 0` | cli | ✅ auto: health ok at revision a9771580536e, activity entries: 0 |
| 9 | The automated cases pass, including clock changes and the import rule in both directions | `. "$TEMP/miles-pr240/env.sh"; uv run pytest -q tests/test_activity_entries.py tests/test_activity_localday.py tests/test_activity_imports.py tests/test_ai_imports.py tests/test_api_imports.py` | `220 passed`; none fail. One warning is normal | cli | ✅ auto: 220 passed, 1 warning |

### Verification run
- Commit: c02482f · Date: 2026-12-19 · Result: PASS
- ✅ 9 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Recommendation

**Ready to merge?** Yes, once the rows in §7 pass.

**Suggested further changes?** None needed on this branch. The follow-ups in §4.2 belong to #214, #215 and #227.
