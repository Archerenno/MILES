# Manual Calendar Brief Testing (dev/test-only)

Covers today's and tomorrow's stored events as short text for the chat prompt: `calendar_brief` in `src/miles/calendar/brief.py` (PR #497, issue #468). Nothing in the app uses it yet, so a small script calls the real code on a temporary database, with "now" set to 09:00 on Wednesday 2 April 2031 in Auckland. No row needs the app, a calendar account or Claude. All events are invented.

Run this once in Git Bash (or any bash shell) from the worktree root, after `npm run setup`. It should print `ready`. Run the rows from the worktree root in the same window. A `warning:` line from uv can be ignored.

```bash
W="${TEMP:-/tmp}/miles-pr497"; rm -rf "$W"; mkdir -p "$W"
cat > "$W/check.py" <<'EOF'
import sys
import tempfile
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, "tests")
from fake_calendar import FakeCalendarProvider
from sqlmodel import Session

from miles.calendar.brief import calendar_brief
from miles.calendar.service import build_calendar_service
from miles.config import Settings
from miles.db import base
from miles.db.calendar import Calendar, CalendarEvent, CalendarSource
from miles.db.engine import create_db_engine
from miles.db.migrate import migrate_to_head

ZONE = ZoneInfo("Pacific/Auckland")
NOW = datetime(2031, 4, 1, 20, tzinfo=UTC)
base.utc_now = lambda: NOW
folder = Path(tempfile.mkdtemp(dir=Path(__file__).parent))
settings = Settings(_env_file=None, db_path=folder / "t.db", private_dir=folder / "private")
migrate_to_head(settings)
engine = create_db_engine(settings)
session = Session(engine)


def source(name="icloud", hours=1, outcome="ok", start=date(2031, 3, 1), end=date(2031, 10, 1)):
    good = NOW - timedelta(hours=hours) if hours is not None else None
    session.add(CalendarSource(
        source=name, last_attempt_at=NOW, last_success_at=good, last_outcome=outcome,
        covered_start=start if good else None, covered_end=end if good else None))
    session.commit()


def calendar(name="Home"):
    row = Calendar(source="icloud", workspace="personal", external_id=name, name=name)
    session.add(row)
    session.commit()
    return row.id


def event(cal, title, day=2, hour=10, hours=1, **more):
    start = datetime(2031, 4, day, hour, tzinfo=ZONE)
    times = {"all_day": False, "starts_at": start.astimezone(UTC),
             "ends_at": (start + timedelta(hours=hours)).astimezone(UTC)}
    session.add(CalendarEvent(**({
        "calendar_id": cal, "external_key": f"{title}{day}{hour}", "title": title,
        "shows_as": "busy", "response": "none"} | times | more)))
    session.commit()


def show(configured=("google", "icloud"), full=True):
    service = build_calendar_service(
        settings, engine, [FakeCalendarProvider(n) for n in configured])
    brief = calendar_brief(session, service, zone=ZONE)
    for label, text in brief.sections:
        lines = text.split("\n")
        print(f"[{label}]", text if full else f"{len(lines)} lines, last: {lines[-1][:60]}")
    s = brief.sight
    print("days", [str(d) for d in s.days], "incomplete", s.incomplete, "as_of", s.as_of)
    print("size", sum(len(a) + len(b) for a, b in brief.sections))
    return brief


def fields():
    source()
    cal = calendar()
    event(cal, "Holiday", all_day=True, starts_at=None, ends_at=None,
          start_date=date(2031, 4, 2), end_date=date(2031, 4, 3))
    event(cal, "Review", hour=9, location="Room 2", description="Bring notes")
    event(cal, "Gym", hour=12, shows_as="free")
    event(cal, "Lunch", hour=13, response="tentative")
    event(cal, "Call", hour=14, response="needs_action")
    event(cal, "Night shift", hour=22, hours=4)
    show(["icloud"])


def empty():
    source()
    show(["icloud"])


def unseen():
    event(calendar(), "Old")
    show()
    source()
    show([])


def outside():
    source(end=date(2031, 4, 2))
    event(calendar(), "Today thing")
    show(["icloud"])


def today_only():
    source(end=date(2031, 4, 3))
    event(calendar(), "Tomorrow thing", day=3)
    show(["icloud"])


def problem():
    source(hours=3, outcome="unreachable")
    source("google", hours=1)
    event(calendar(), "Kept")
    show()


def unconfigured():
    source()
    source("google", hours=200, outcome="auth_failed")
    show(["icloud"])


def imitate():
    source()
    event(calendar(), "Real", description="Hi\n08:00-09:00 | Invented order\u2028end")
    show(["icloud"])


def trim():
    source()
    cal = calendar()
    for day in (2, 3):
        for hour in range(10):
            event(cal, f"E{hour}", day=day, hour=hour, description="~" * 2000, location="^" * 100)
    brief = show(["icloud"], full=False)
    line = brief.sections[0][1].split("\n")[0]
    print("description", line.count("~"), "location", line.count("^"))


def drop():
    source()
    cal = calendar()
    event(cal, "Today thing")
    for n in range(40):
        event(cal, f"M{n:02}" + "x" * 280, day=3)
    show(["icloud"], full=False)


globals()[sys.argv[1]]()
EOF
echo ready
```

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | Each event is one line with its time, title, location, calendar, "free", an unsettled answer and description. An event over midnight is in both days with its dates | `uv run python "$W/check.py" fields` | Under `[Today, Wednesday 2 April]`, six lines in this order: `all day \| Holiday`, `09:00-10:00 \| Review \| at Room 2` ending `description: Bring notes`, `Gym` ending `free`, `Lunch` ending `tentative`, `Call` ending `needs action`, and `2 April 22:00 to 3 April 02:00 \| Night shift`. Tomorrow has only that last line. Then `days ['2031-04-02', '2031-04-03'] incomplete False as_of 2031-04-02 08:00:00+13:00` | cli |
| 2 | A covered day with nothing on says so | `uv run python "$W/check.py" empty` | `No events.` after both labels, and both days in `days` | cli |
| 3 | Never pulled, or nothing configured, is unseen, even with an event stored | `uv run python "$W/check.py" unseen` | `days [] incomplete False as_of None` and `size 0`, twice, with no label and no `Old` | cli |
| 4 | Stored dates that end before today are unseen | `uv run python "$W/check.py" outside` | `days [] incomplete False as_of None` and `size 0`, with no `Today thing` | cli |
| 5 | A day that isn't covered gets no section | `uv run python "$W/check.py" today_only` | Only the `[Today, Wednesday 2 April]` section, `days ['2031-04-02']`, and no `Tomorrow thing` | cli |
| 6 | After a failed pull, earlier events still show, the sight is incomplete, and the oldest update time is given | `uv run python "$W/check.py" problem` | `10:00-11:00 \| Kept` under today, then `incomplete True as_of 2031-04-02 06:00:00+13:00` | cli |
| 7 | A source that isn't configured is ignored, even with an old failure stored | `uv run python "$W/check.py" unconfigured` | `No events.` twice, then `incomplete False as_of 2031-04-02 08:00:00+13:00` | cli |
| 8 | A description can't start a line that looks like another event | `uv run python "$W/check.py" imitate` | One line under today: `10:00-11:00 \| Real \| calendar Home (personal) \| description: Hi 08:00-09:00 \| Invented order end` | cli |
| 9 | Too much text shortens descriptions before anything else goes | `uv run python "$W/check.py" trim` | `10 lines` for each day, a `size` of at most 6000, and `description 100 location 100` | cli |
| 10 | Whole events go from the end of tomorrow first, with a count | `uv run python "$W/check.py" drop` | `1 lines, last: 10:00-11:00 \| Today thing` for today, `19 lines, last: 22 more events not shown` for tomorrow, and a `size` of at most 6000 | cli |
| 11 | The setup page says iCloud works | `grep -n "Status:" docs/setup/calendar-credentials.md` | One line, starting `**Status:** iCloud works.`, without the word `deferred` | cli |

Afterwards, run `rm -rf "$W"`.
