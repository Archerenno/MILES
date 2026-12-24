# Manual Focus Timer Runs Testing (dev/test-only)

Covers the rules for a work run in `miles.timer` (PR #304, issue #288): start, pause, resume, stop, the 3-hour flag and the fix. The routes over them are in [`focus-timer-routes.md`](focus-timer-routes.md); here every row goes through a small script with a clock you set. What the database itself refuses is in [`focus-timer-tables.md`](focus-timer-tables.md).

Run everything in Git Bash on Windows from the worktree root, after `npm run setup`. All data is invented and lives in `$TEMP/miles-pr304`, never in a real database. Run this block once; it must end with `ready`.

```bash
W="$(cygpath -m "${TEMP:?}")/miles-pr304"
rm -rf "$W" && mkdir -p "$W"

cat > "$W/env.sh" <<EOF
cd "$(cygpath -m "$PWD")"
W="$W"
EOF

cat >> "$W/env.sh" <<'EOF'
unset VIRTUAL_ENV
[ ! -e .env ] || { echo "STOP: this checkout has a .env file"; exit 1; }
export MILES_DB_PATH="$W/t/miles.db" MILES_PRIVATE_DIR="$W/private"
# t STEP...: a new database, then each step in turn, one printed line per step.
t() { rm -rf "$W/t"; .venv/Scripts/python "$W/timer.py" "$@" | tr -d '\r'; }
EOF

cat > "$W/timer.py" <<'EOF'
import sys
import threading
import time
from datetime import UTC, datetime

from sqlmodel import Session, select

from miles.config import load_settings
from miles.db import base
from miles.db.engine import create_db_engine
from miles.db.migrate import migrate_to_head
from miles.db.timer import WorkPause, WorkRun
from miles.timer import runs
from miles.timer.errors import InvalidTimerValue, TimerRefused

settings = load_settings()
migrate_to_head(settings)
engine = create_db_engine(settings)


def show(result):
    if isinstance(result, runs.TimerState):
        if result.state == "idle":
            return "idle"
        return (
            f"{result.state} on_task={result.on_task_seconds}"
            f" interval={result.interval_seconds}"
        )
    if isinstance(result, runs.FinishedRun):
        return f"finished {result.ended_at:%H:%M} on_task={result.on_task_seconds}"
    return str(result)


def act(name, args, hold=0):
    with Session(engine) as session:
        try:
            result = getattr(runs, name)(session, *args)
            time.sleep(hold)
            session.commit()
            return show(result)
        except TimerRefused as error:
            return f"refused: {error.code}"
        except InvalidTimerValue:
            return "refused: invalid value"


def rows():
    def at(value):
        return f"{value:%H:%M}" if value else "open"

    with Session(engine) as session:
        for r in session.exec(select(WorkRun)):
            print(f"run {at(r.started_at)}-{at(r.ended_at)} {r.end_kind}")
        for p in session.exec(select(WorkPause)):
            print(f"pause {at(p.started_at)}-{at(p.ended_at)} {p.kind}")


# A step is "HH:MM action [argument]". "rows" prints what is stored. "race A B"
# starts B while A has not committed yet.
for step in sys.argv[1:]:
    clock, name, *args = step.split()
    hour, minute = map(int, clock.split(":"))
    now = datetime(2031, 4, 7, hour, minute, tzinfo=UTC)
    base.utc_now = lambda now=now: now
    args = [int(a) if a.lstrip("-").isdigit() else a for a in args]
    if name == "rows":
        rows()
    elif name == "race":
        out = {}
        pairs = [a.split(":") for a in args]
        threads = [
            threading.Thread(
                target=lambda i=i, p=p: out.update({i: act(p[0], p[1:], 0.5 - i / 2)})
            )
            for i, p in enumerate(pairs)
        ]
        for thread in threads:
            thread.start()
            time.sleep(0.2)
        for thread in threads:
            thread.join()
        print(out[0], "|", out[1])
    else:
        print(act(name, args))
EOF

. "$W/env.sh" && echo ready
```

In the commands, each quoted step is a time, an action and its argument, and prints its own line or lines. `read_state` shows the timer. `on_task` and `interval` are seconds. A semicolon under "Expected output" separates lines. When finished: `rm -rf "$TEMP/miles-pr304"`.

| Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|
| A run can be started, paused, resumed and stopped, and paused time doesn't count | `. "$TEMP/miles-pr304/env.sh"; t "09:00 read_state" "09:00 start" "09:20 pause needs" "09:30 resume" "09:50 stop" "09:50 read_state" "09:50 rows"` | `idle`; `running on_task=0 interval=0`; `paused on_task=1200 interval=1200`; `running on_task=1200 interval=1200`; `finished 09:50 on_task=2400`; `idle`; `run 09:00-09:50 stopped`; `pause 09:20-09:30 needs` | cli |
| Stopping while paused ends the pause at the same moment | `. "$TEMP/miles-pr304/env.sh"; t "09:00 start" "09:20 pause off_task" "09:30 stop" "09:30 rows"` | The last three lines are `finished 09:30 on_task=1200`, `run 09:00-09:30 stopped` and `pause 09:20-09:30 off_task` | cli |
| An action that doesn't fit the timer's state is refused and stores nothing | `. "$TEMP/miles-pr304/env.sh"; t "09:00 pause needs" "09:00 resume" "09:00 stop" "09:00 fix" "09:00 start" "09:01 start" "09:01 resume" "09:01 fix" "09:02 pause needs" "09:03 pause off_task" "09:03 start" "09:03 rows"` | `refused: timer_not_running` four times; `running on_task=0 interval=0`; `refused: timer_already_running`; `refused: timer_not_paused`; `refused: timer_not_flagged`; `paused on_task=120 interval=120`; `refused: timer_already_paused`; `refused: timer_already_running`; `run 09:00-open None`; `pause 09:02-open needs` | cli |
| A run left going for more than 3 hours is flagged, and then only a fix is allowed | `. "$TEMP/miles-pr304/env.sh"; t "09:00 start" "12:00 read_state" "12:01 read_state" "12:01 start" "12:01 pause needs" "12:01 resume" "12:01 stop" "12:01 rows"` | `running on_task=0 interval=0`; `running on_task=10800 interval=10800`; `flagged on_task=0 interval=0`; `refused: timer_needs_fix` four times; `run 09:00-open None` | cli |
| A pause left going for more than 3 hours is flagged too, and the time before it still counts | `. "$TEMP/miles-pr304/env.sh"; t "09:00 start" "09:20 pause needs" "12:20 read_state" "12:21 read_state"` | The last two lines are `paused on_task=1200 interval=1200` and `flagged on_task=1200 interval=1200` | cli |
| A fix with no number keeps none of the time left going | `. "$TEMP/miles-pr304/env.sh"; t "09:00 start" "13:00 fix" "13:00 rows"` | `running on_task=0 interval=0`; `finished 09:00 on_task=0`; `run 09:00-09:00 fixed` | cli |
| Fixing a forgotten pause ends the pause and the run together | `. "$TEMP/miles-pr304/env.sh"; t "09:00 start" "09:20 pause off_task" "13:00 fix 45" "13:00 rows"` | The last three lines are `finished 10:05 on_task=1200`, `run 09:00-10:05 fixed` and `pause 09:20-10:05 off_task` | cli |
| A fix keeps 0 to 180 minutes and refuses any other number | `. "$TEMP/miles-pr304/env.sh"; t "09:00 start" "13:00 fix 181" "13:00 fix -1" "13:00 fix 180"` | `running on_task=0 interval=0`; `refused: invalid value` twice; `finished 12:00 on_task=10800` | cli |
| An off-task pause starts the interval again, and a needs pause doesn't | `. "$TEMP/miles-pr304/env.sh"; t "09:00 start" "09:10 pause needs" "09:15 resume" "09:20 read_state" "09:20 pause off_task" "09:30 resume" "09:35 read_state"` | `running on_task=0 interval=0`; `paused on_task=600 interval=600`; `running on_task=600 interval=600`; `running on_task=900 interval=900`; `paused on_task=900 interval=900`; `running on_task=900 interval=0`; `running on_task=1200 interval=300` | cli |
| If the computer's clock goes back, no length is negative | `. "$TEMP/miles-pr304/env.sh"; t "09:00 start" "08:50 read_state" "08:50 stop" "08:50 rows"` | `running on_task=0 interval=0` twice; `finished 09:00 on_task=0`; `run 09:00-09:00 stopped` | cli |
| The answers for the off-task prompts (#122): just started, the interval, and the length of an off-task pause | `. "$TEMP/miles-pr304/env.sh"; t "09:00 just_started" "09:00 start" "09:14 just_started" "09:15 just_started" "09:20 interval" "09:20 pause off_task" "09:30 off_task_pause_seconds 1" "09:30 resume" "09:30 off_task_pause_seconds 1" "13:00 interval"` | `False`; `running on_task=0 interval=0`; `True`; `False`; `1200`; `paused on_task=1200 interval=1200`; `None`; `running on_task=1200 interval=0`; `600`; `None` | cli |
| Of two actions sent at the same moment, only the first one wins | `. "$TEMP/miles-pr304/env.sh"; t "09:00 race start start" "09:10 race stop pause:needs" "09:10 rows"` | `running on_task=0 interval=0`, a bar, `refused: timer_already_running`; then `finished 09:10 on_task=600`, a bar, `refused: timer_not_running`; then `run 09:00-09:10 stopped` and no pause line | cli |
| The timer's rules load no web or window code | `. "$TEMP/miles-pr304/env.sh"; .venv/Scripts/python -c 'import sys, miles.timer.runs; print([m for m in ("fastapi", "starlette", "webview", "miles.api") if m in sys.modules])'` | `[]` | cli |
| The architecture doc lists the package | `. "$TEMP/miles-pr304/env.sh"; grep -c "^. .miles.timer. ." docs/architecture.md` | `1` | cli |
