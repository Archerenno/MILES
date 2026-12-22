# PR #256: Events query, a range of local days in the owner's local time (#160)

Plan: `plan/issue-160-events-query.md`. Issue: #160 (T6 of epic #5).

## 1. Criticality
Criticality: med

- Technical risk: med. That lookups go through the database's indexes is a stated criterion that no automated test covers (row 10 checks it). Otherwise the change is isolated: one new module that only reads, with no caller yet. If it were wrong, later screens could show an event on the wrong day or leave one out. Stored data would be untouched, so reverting the PR would put things right.
- Design decisions: low. Nothing the owner sees changes yet (§3).
- Considered higher: no. Low was also considered, but the untested index criterion rules it out.
- Criteria resting only on testing-table rows: 10

## 2. What was built

### 2.1 Asking for the events of some days
Events are stored as moments in UTC, or as plain dates when all-day. The planned calendar screens and other features think in the owner's days instead: "what is on this Thursday?". `list_events` in `src/miles/calendar/events.py` bridges the two. It is given a first day, an end day that isn't included, and a time zone, and returns every event that touches those days.

It works out the exact moments at which the first day begins and the end day begins in that zone, then finds the events that overlap. The 23 and 25 hour days around a daylight-saving change therefore need no special handling. An event over midnight is in both days. One that ends exactly as the range begins, or starts exactly as it ends, is left out.

### 2.2 What comes back
Each event carries its calendar's name, source and workspace with its own details, so a caller needs no second lookup. Timed events have local times with their offset, and all-day events have plain dates. The answer also includes today's date and the range asked for, so the route (T11) only has to pass it on. Today's date is also available alone, as `local_today`, for the status task (T8).

### 2.3 A fixed order
Events are sorted by start, with all-day events first on each day, then by title, then by `id`, so a list never reshuffles between calls. Sorting happens in Python because the database doesn't know where the owner's days begin.

### 2.4 Compared with the plan
No divergence. The review approved it in the first round.

## 3. Design decisions
None that change how the product works: nothing in the app calls this code yet. The rules on which events belong to a day, and their order, come from the issue. The planner filled in three details as `ASSUMED:`

- **Index use:** each lookup is narrowed by the indexed start, and the end is checked on those rows. No new index or migration was added.
- **Empty range:** an end that isn't after the start gives no events and no error, because the route does the validation.
- **Titles:** they sort by plain character order, so capitals come before small letters. This only matters for events with the same start.

## 4. Technical notes
- **Lookups read all earlier events.** The index narrows by start only, so events that began before the range are read and then discarded. With the few thousand events expected (NFR 10) this shouldn't be noticeable. With far more, calendar views would load more slowly.
- **Free events are included.** Whether one counts as busy time is left to the caller. A caller that forgets could treat the owner as busy when they aren't.
- **Range checks belong to T11.** It must add the 62-day limit and refuse bad ranges (now in `docs/TODO.md`).
- **Event order at a repeated hour.** When the clocks go back, timed events sort by the real moment, so the first 02:30 comes before the second even though they read the same.

## 5. Check before merging
Nothing needs a decision. The issue asks for the tests to pass on Linux as well as Windows. The PR reports a pass on Windows, and the CI run on the approved code passed (backend and frontend).

## 6. Docs updated
- `README.md`: the calendar service convention now says how to read events.
- `docs/architecture.md`: a new row in the "where code goes" table.
- `docs/TODO.md`: the range checks T11 must add.
- `docs/TESTING_AND_EVALUATION.md`: new section 46 and its Contents line.

## 7. Manual testing for this branch

Run this once in Git Bash from the worktree root, after `npm run setup`. It must end with `ready`. Run the rows from the worktree root too. All data is invented and lives in `$TEMP/miles-pr256`, never in a real database.

```bash
mkdir -p "$TEMP/miles-pr256"
cat > "$TEMP/miles-pr256/check.py" <<'EOF'
import json
import sys
import tempfile
from dataclasses import asdict
from datetime import UTC, date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy import event
from sqlmodel import Session

from miles.calendar.events import list_events, local_today
from miles.config import Settings
from miles.db import create_db_engine
from miles.db.calendar import Calendar, CalendarEvent
from miles.db.migrate import migrate_to_head

ZONE = ZoneInfo("Pacific/Auckland")
TIMED = [
    ("Night shift", "2031-04-02T22:00+13:00", "2031-04-03T06:00+13:00"),
    ("Review", "2031-04-02T09:00+13:00", "2031-04-02T10:00+13:00"),
    ("Call", "2031-04-02T09:00+13:00", "2031-04-02T09:30+13:00"),
    ("Marker", "2031-04-02T00:00+13:00", "2031-04-02T00:00+13:00"),
    ("Ends at midnight", "2031-04-01T23:00+13:00", "2031-04-02T00:00+13:00"),
    ("Starts at midnight", "2031-04-03T00:00+13:00", "2031-04-03T01:00+13:00"),
    ("Before change", "2031-04-05T09:00+13:00", "2031-04-05T10:00+13:00"),
    ("After change", "2031-04-06T09:00+12:00", "2031-04-06T10:00+12:00"),
]
ALL_DAY = [("Trip", date(2031, 4, 9), date(2031, 4, 12)), ("Holiday", date(2031, 4, 2), date(2031, 4, 3))]


def seed(session):
    work = Calendar(source="google", workspace="work", external_id="w", name="Example team")
    home = Calendar(source="icloud", workspace="personal", external_id="h", name="Home")
    session.add_all([work, home])
    session.commit()
    for title, start, end in TIMED:
        extra = {"shows_as": "busy", "response": "none"}
        if title == "Review":
            extra = {"location": "Room 1", "description": "Bring notes", "shows_as": "free", "response": "tentative"}
        session.add(CalendarEvent(calendar_id=work.id, external_key=title, title=title, all_day=False,
                                  starts_at=datetime.fromisoformat(start), ends_at=datetime.fromisoformat(end), **extra))
    for title, start, end in ALL_DAY:
        session.add(CalendarEvent(calendar_id=home.id, external_key=title, title=title, all_day=True,
                                  start_date=start, end_date=end, shows_as="busy", response="none"))
    session.commit()


def run(session, engine, what, args):
    first, last = date(2031, 4, 2), date(2031, 4, 3)
    if what == "list":
        found = list_events(session, date.fromisoformat(args[1]), date.fromisoformat(args[2]), zone=ZoneInfo(args[0]))
        print(found.start, found.end, len(found.events))
        for e in found.events:
            print(e.title, e.start.isoformat(), e.end.isoformat())
    elif what == "shape":
        for e in list_events(session, first, last, zone=ZONE).events:
            if e.title in ("Holiday", "Review"):
                print(json.dumps(asdict(e), default=lambda value: value.isoformat()))
    elif what == "repeat":
        print(len({list_events(session, date(2031, 4, 1), date(2031, 4, 30), zone=ZONE).events for _ in range(20)}))
    elif what == "today":
        for name in ("Pacific/Kiritimati", "Etc/GMT+12"):
            print(local_today(zone=ZoneInfo(name)) == datetime.now(UTC).astimezone(ZoneInfo(name)).date())
    elif what == "plan":
        seen = []
        event.listen(engine, "before_cursor_execute", lambda c, cur, sql, params, ctx, many: seen.append((sql, params)))
        list_events(session, first, last, zone=ZONE)
        for sql, params in [s for s in seen if "FROM calendar_event" in s[0]]:
            for row in session.connection().exec_driver_sql("EXPLAIN QUERY PLAN " + sql, params):
                print(row[3])


with tempfile.TemporaryDirectory() as folder:
    settings = Settings(_env_file=None, db_path=Path(folder) / "miles.db", private_dir=Path(folder) / "private")
    migrate_to_head(settings)
    engine = create_db_engine(settings)
    with Session(engine) as session:
        seed(session)
        run(session, engine, sys.argv[1], sys.argv[2:])
    engine.dispose()
EOF
cat > "$TEMP/miles-pr256/env.sh" <<'EOF'
check() { uv run --frozen python "$TEMP/miles-pr256/check.py" "$@"; }
EOF
echo ready
```

- **A `VIRTUAL_ENV` warning** from `uv` in a worktree is harmless.
- **When finished,** delete the `miles-pr256` folder in the temporary folder.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | One day's events come back in the fixed order: all-day first, then by start, then by title. An event ending as the day starts, or starting as it ends, is left out, and one with no length at the day's first instant is in | `. "$TEMP/miles-pr256/env.sh"; check list Pacific/Auckland 2031-04-02 2031-04-03` | `2031-04-02 2031-04-03 5`, then five lines whose titles are, in order, `Holiday`, `Marker`, `Call`, `Review`, `Night shift`. `Ends at midnight` and `Starts at midnight` don't appear | cli | 👤 steps not reproducible as written: the setup block writes `miles-pr255` and defines no such `check` command; `miles-pr256/env.sh` is never created |
| 2 | An event that crosses midnight is in the next day's range too, with its full times | `. "$TEMP/miles-pr256/env.sh"; check list Pacific/Auckland 2031-04-03 2031-04-04` | Three lines: `2031-04-03 2031-04-04 2`; Night shift from `2031-04-02T22:00:00+13:00` to `2031-04-03T06:00:00+13:00`; Starts at midnight from `2031-04-03T00:00:00+13:00` to `2031-04-03T01:00:00+13:00`. `Marker` and `Holiday` don't appear | cli | 👤 steps not reproducible as written: the setup block writes `miles-pr255` and defines no such `check` command; `miles-pr256/env.sh` is never created |
| 3 | A three-day all-day event is on its first and last days, and not on the day before or on its exclusive end date | `. "$TEMP/miles-pr256/env.sh"; for d in 08 09 11 12; do check list Pacific/Auckland 2031-04-$d 2031-04-$(printf %02d $((10#$d + 1))); done` | The first lines end in `0`, `1`, `1` and `0`, in that order. The two `1` ranges (9 and 11 April) each list Trip from `2031-04-09` to `2031-04-12` | cli | 👤 steps not reproducible as written: the setup block writes `miles-pr255` and defines no such `check` command; `miles-pr256/env.sh` is never created |
| 4 | A range holding a daylight-saving change gives the right offset on each side | `. "$TEMP/miles-pr256/env.sh"; check list Pacific/Auckland 2031-04-05 2031-04-07` | Three lines: `2031-04-05 2031-04-07 2`; Before change from `2031-04-05T09:00:00+13:00` to `2031-04-05T10:00:00+13:00`; After change from `2031-04-06T09:00:00+12:00` to `2031-04-06T10:00:00+12:00` | cli | 👤 steps not reproducible as written: the setup block writes `miles-pr255` and defines no such `check` command; `miles-pr256/env.sh` is never created |
| 5 | The zone passed in decides the days and times, whatever the computer's zone is | `. "$TEMP/miles-pr256/env.sh"; check list America/Halifax 2031-04-01 2031-04-02` | `2031-04-01 2031-04-02 4`, then `Ends at midnight`, `Marker`, `Call`, `Review` in that order, with every time ending `-03:00`. `Ends at midnight` starts at `2031-04-01T07:00:00-03:00` | cli | 👤 steps not reproducible as written: the setup block writes `miles-pr255` and defines no such `check` command; `miles-pr256/env.sh` is never created |
| 6 | A range with no days gives no events and no error | `. "$TEMP/miles-pr256/env.sh"; check list Pacific/Auckland 2031-04-03 2031-04-03; check list Pacific/Auckland 2031-04-04 2031-04-02` | Two lines: `2031-04-03 2031-04-03 0` and `2031-04-04 2031-04-02 0` | cli | 👤 steps not reproducible as written: the setup block writes `miles-pr255` and defines no such `check` command; `miles-pr256/env.sh` is never created |
| 7 | Each event has all twelve fields, with plain dates when all-day and local times with an offset when timed | `. "$TEMP/miles-pr256/env.sh"; check shape` | Two JSON lines, each with exactly the keys `id`, `source`, `workspace`, `calendar_name`, `title`, `location`, `description`, `all_day`, `start`, `end`, `shows_as`, `response`. Holiday: `icloud`, `personal`, `Home`, `all_day` true, `2031-04-02` to `2031-04-03`, `busy`, `none`. Review: `google`, `work`, `Example team`, `Room 1`, `Bring notes`, `all_day` false, `2031-04-02T09:00:00+13:00` to `2031-04-02T10:00:00+13:00`, `free`, `tentative` | cli | 👤 steps not reproducible as written: the setup block writes `miles-pr255` and defines no such `check` command; `miles-pr256/env.sh` is never created |
| 8 | Repeated calls give the same events in the same order | `. "$TEMP/miles-pr256/env.sh"; check repeat` | `1` (20 calls gave one distinct answer) | cli | 👤 steps not reproducible as written: the setup block writes `miles-pr255` and defines no such `check` command; `miles-pr256/env.sh` is never created |
| 9 | Today is the current date in the zone passed in, checked in two zones 26 hours apart | `. "$TEMP/miles-pr256/env.sh"; check today` | `True` twice | cli | 👤 steps not reproducible as written: the setup block writes `miles-pr255` and defines no such `check` command; `miles-pr256/env.sh` is never created |
| 10 | Both queries find events through an index and never scan the whole event table | `. "$TEMP/miles-pr256/env.sh"; check plan` | Four lines. One contains `SEARCH calendar_event USING INDEX ix_calendar_event_starts_at` and one `SEARCH calendar_event USING INDEX ix_calendar_event_start_date`. No line starts with `SCAN` | cli | 👤 steps not reproducible as written: the setup block writes `miles-pr255` and defines no such `check` command; `miles-pr256/env.sh` is never created |
| 11 | The automated tests for the query pass | `uv run --frozen pytest -q tests/test_calendar_events.py; echo "exit $?"` | Every test passes (13 at the time of writing) and the last line is `exit 0` | cli | ✅ auto: 13 passed, last line `exit 0` |

### Verification run
- Commit: 1ee1362 · Date: 2026-12-23 · Result: PARTIAL
- ✅ 1 · ❌ 0 · 👤 10 (of which 10 were automatable rows that could not run)
- Rows 1-10: not run. The setup block above the table writes `check.py` and `env.sh` into `$TEMP/miles-pr255`, and that script has no `list`, `shape`, `repeat`, `today` or `plan` command. The rows source `$TEMP/miles-pr256/env.sh`, which does not exist (`No such file or directory`). The block was not run.

## 8. Ready to merge?
Yes, once Verify passes, row 10 in particular. No further changes suggested.
