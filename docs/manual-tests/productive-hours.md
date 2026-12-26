# Manual Productive Hours Testing (dev/test-only)

Covers `GET /api/hours` (PR #305, issue #290): on-task time today and this week, the average per working day, and today's off-task time. The screen that shows them is in [`hours-section.md`](hours-section.md). How a run itself behaves is in [`focus-timer-runs.md`](focus-timer-runs.md).

Run everything in Git Bash on Windows from the worktree root, after `npm run setup`. All data is invented and lives in `$TEMP/miles-pr305`, never in a real database. Run this block once; it must end with `ready`.

```bash
W="$(cygpath -m "${TEMP:?}")/miles-pr305"
rm -rf "$W" && mkdir -p "$W"

cat > "$W/env.sh" <<EOF
cd "$(cygpath -m "$PWD")"
W="$W"
EOF

cat >> "$W/env.sh" <<'EOF'
unset VIRTUAL_ENV
[ ! -e .env ] || { echo "STOP: this checkout has a .env file"; exit 1; }
export MILES_DB_PATH="$W/h/miles.db" MILES_PRIVATE_DIR="$W/private"
# h ZONE NOW STEP...: a new database, the steps stored, then the route's answer.
h() { rm -rf "$W/h"; .venv/Scripts/python "$W/hours.py" "$@" | tr -d '\r'; }
EOF

cat > "$W/hours.py" <<'EOF'
import sys
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlmodel import Session

from miles.api.activity import local_zone
from miles.api.app import create_app
from miles.config import load_settings
from miles.db import base
from miles.db.timer import DayOff, WorkPause, WorkRun

zone = ZoneInfo(sys.argv[1])


def at(text):
    """A local time such as 2030-01-16T09:00, or None for "open"."""
    if text == "open":
        return None
    return datetime.fromisoformat(text).replace(tzinfo=zone).astimezone(UTC)


now = at(sys.argv[2])
base.utc_now = lambda: now
app = create_app(load_settings(), calendar_auto_pull=False)
app.dependency_overrides[local_zone] = lambda: zone
with TestClient(app, base_url="http://127.0.0.1") as client:
    # Steps: "run START END", "needs START END" and "off_task START END" (a pause
    # in the run before it), "dayoff DATE". END can be "open".
    with Session(app.state.engine) as session:
        for step in sys.argv[3:]:
            name, *args = step.split()
            if name == "dayoff":
                session.add(DayOff(day=date.fromisoformat(args[0])))
                continue
            start, end = map(at, args)
            if name == "run":
                run = WorkRun(
                    started_at=start, ended_at=end, end_kind=end and "stopped"
                )
                session.add(run)
                session.flush()
            else:
                session.add(
                    WorkPause(run_id=run.id, kind=name, started_at=start, ended_at=end)
                )
        session.commit()
    a = client.get("/api/hours").json()
print(f"day={a['day']} week_start={a['week_start']} flagged={a['flagged']}")
print(
    f"today={a['today_seconds']} week={a['week_seconds']}"
    f" working_days={a['working_days']} average={a['average_seconds']}"
    f" off_task={a['off_task_today_seconds']}"
)
EOF
echo ready
```

Rows 2 to 15 and row 17 print two lines each. Row 1 needs port 8775 free. Lengths are in seconds: 3600 is an hour. The average and `working_days` cover finished days only, never today. 16 January 2030 is a Wednesday. When finished, `rm -rf "$TEMP/miles-pr305"`.

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | The running app answers for the computer's own today | `. "$TEMP/miles-pr305/env.sh"; rm -rf "$W/h"; (MILES_PORT=8775 .venv/Scripts/miles serve >"$W/serve.log" 2>&1 & echo $! >"$W/pid"); for i in $(seq 30); do curl -sf http://127.0.0.1:8775/api/health >/dev/null && break; sleep 1; done; curl -s http://127.0.0.1:8775/api/hours; echo; date +%F; kill $(cat "$W/pid")` | JSON with `day` equal to the date printed below it, `week_start` the Monday on or before it, `today_seconds`, `week_seconds` and `off_task_today_seconds` all `0`, `average_seconds` `null` on a Monday and `0` otherwise, `working_days` 0 on a Monday up to 6 on a Sunday, and `flagged` `false` | cli |
| 2 | With nothing stored, every finished day this week is still a working day | `. "$TEMP/miles-pr305/env.sh"; h Pacific/Auckland 2030-01-16T18:00` | `day=2030-01-16 week_start=2030-01-14 flagged=False`, then `today=0 week=0 working_days=2 average=0 off_task=0` | cli |
| 3 | Pauses are left out of a day of three runs and two pauses, and only the off-task pause counts as off task | `. "$TEMP/miles-pr305/env.sh"; h Pacific/Auckland 2030-01-16T18:00 "run 2030-01-16T09:00 2030-01-16T11:00" "needs 2030-01-16T09:30 2030-01-16T09:40" "run 2030-01-16T12:00 2030-01-16T13:00" "off_task 2030-01-16T12:15 2030-01-16T12:35" "run 2030-01-16T14:00 2030-01-16T14:45"` | `day=2030-01-16 week_start=2030-01-14 flagged=False`, then `today=11700 week=11700 working_days=2 average=0 off_task=1200` | cli |
| 4 | A run and a pause across midnight are split between the two days | `. "$TEMP/miles-pr305/env.sh"; h Pacific/Auckland 2030-01-16T18:00 "run 2030-01-15T23:00 2030-01-16T01:00" "off_task 2030-01-15T23:50 2030-01-16T00:10"` | `day=2030-01-16 week_start=2030-01-14 flagged=False`, then `today=3000 week=6000 working_days=2 average=1500 off_task=600` | cli |
| 5 | Only the part of a run after Sunday midnight counts in the new week | `. "$TEMP/miles-pr305/env.sh"; h Europe/London 2030-01-16T18:00 "run 2030-01-13T23:00 2030-01-14T02:00"` | `day=2030-01-16 week_start=2030-01-14 flagged=False`, then `today=0 week=7200 working_days=2 average=3600 off_task=0` | cli |
| 6 | An open run and an open off-task pause count up to now | `. "$TEMP/miles-pr305/env.sh"; h Pacific/Auckland 2030-01-16T18:00 "run 2030-01-16T16:00 open" "off_task 2030-01-16T17:30 open"` | `day=2030-01-16 week_start=2030-01-14 flagged=False`, then `today=5400 week=5400 working_days=2 average=0 off_task=1800` | cli |
| 7 | A run left going for over 4 hours is flagged and adds nothing, its earlier hour included | `. "$TEMP/miles-pr305/env.sh"; h Pacific/Auckland 2030-01-16T18:00 "run 2030-01-16T09:00 2030-01-16T10:00" "run 2030-01-16T11:00 open" "needs 2030-01-16T12:00 2030-01-16T12:10"` | `day=2030-01-16 week_start=2030-01-14 flagged=True`, then `today=3600 week=3600 working_days=2 average=0 off_task=0` (the finished run only) | cli |
| 8 | A run going for exactly 4 hours still counts | `. "$TEMP/miles-pr305/env.sh"; h Pacific/Auckland 2030-01-16T18:00 "run 2030-01-16T14:00 open"` | `day=2030-01-16 week_start=2030-01-14 flagged=False`, then `today=14400 week=14400 working_days=2 average=0 off_task=0` | cli |
| 9 | Work on a day off is in the week's total but not in the average | `. "$TEMP/miles-pr305/env.sh"; h Pacific/Auckland 2030-01-16T18:00 "dayoff 2030-01-15" "run 2030-01-14T09:00 2030-01-14T11:00" "run 2030-01-15T09:00 2030-01-15T12:00"` | `day=2030-01-16 week_start=2030-01-14 flagged=False`, then `today=0 week=18000 working_days=1 average=7200 off_task=0` | cli |
| 10 | On a Monday there is no average, and today's time is still in the totals | `. "$TEMP/miles-pr305/env.sh"; h Pacific/Auckland 2030-01-14T18:00 "run 2030-01-14T09:00 2030-01-14T10:00"` | `day=2030-01-14 week_start=2030-01-14 flagged=False`, then `today=3600 week=3600 working_days=0 average=None off_task=0` | cli |
| 11 | Time covered by two runs counts once | `. "$TEMP/miles-pr305/env.sh"; h Pacific/Auckland 2030-01-16T18:00 "run 2030-01-16T09:00 2030-01-16T11:00" "run 2030-01-16T10:00 2030-01-16T12:00"` | `day=2030-01-16 week_start=2030-01-14 flagged=False`, then `today=10800 week=10800 working_days=2 average=0 off_task=0` (3 hours, not 4) | cli |
| 12 | Time stamped later than today is left out | `. "$TEMP/miles-pr305/env.sh"; h Pacific/Auckland 2030-01-16T18:00 "run 2030-01-16T17:00 2030-01-16T17:30" "run 2030-01-17T09:00 2030-01-17T10:00"` | `day=2030-01-16 week_start=2030-01-14 flagged=False`, then `today=1800 week=1800 working_days=2 average=0 off_task=0` | cli |
| 13 | The day the clocks go forward has 23 hours, and an average is rounded down | `. "$TEMP/miles-pr305/env.sh"; h Pacific/Auckland 2030-09-29T23:30 "run 2030-09-29T00:00 2030-09-30T00:00" "run 2030-09-23T09:00 2030-09-23T10:00:05"` | `day=2030-09-29 week_start=2030-09-23 flagged=False`, then `today=82800 week=86405 working_days=6 average=600 off_task=0` | cli |
| 14 | The day the clocks go back has 25 hours | `. "$TEMP/miles-pr305/env.sh"; h Europe/London 2030-10-27T23:30 "run 2030-10-27T00:00 2030-10-28T00:00"` | `day=2030-10-27 week_start=2030-10-21 flagged=False`, then `today=90000 week=90000 working_days=6 average=0 off_task=0` | cli |
| 15 | With every finished day off there is no average | `. "$TEMP/miles-pr305/env.sh"; h Pacific/Auckland 2030-01-16T18:00 "dayoff 2030-01-14" "dayoff 2030-01-15" "run 2030-01-16T09:00 2030-01-16T10:00"` | `day=2030-01-16 week_start=2030-01-14 flagged=False`, then `today=3600 week=3600 working_days=0 average=None off_task=0` | cli |
| 16 | The architecture doc lists the route | `git grep -c "GET /api/hours" -- docs/architecture.md` | `docs/architecture.md:1` | cli |
| 17 | Marking today as a day off doesn't change the average | `. "$TEMP/miles-pr305/env.sh"; h Pacific/Auckland 2030-01-16T18:00 "dayoff 2030-01-16" "run 2030-01-14T09:00 2030-01-14T11:00" "run 2030-01-16T09:00 2030-01-16T10:00"` | `day=2030-01-16 week_start=2030-01-14 flagged=False`, then `today=3600 week=10800 working_days=2 average=3600 off_task=0` (the same without the `dayoff` step) | cli |
