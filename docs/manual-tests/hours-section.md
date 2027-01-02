# Manual Hours Section Testing (dev/test-only)

Covers the Hours section at `/hours` (PR #317, issue #296): the four tiles, `Alt H`, reloading, and what shows when a load fails. The `Add work` and `Correct a block` buttons under the tiles are checked in [`manual-hours.md`](manual-hours.md). The days off card below them is checked in [`days-off-controls.md`](days-off-controls.md). The figures themselves are checked in [`productive-hours.md`](productive-hours.md), and the palette in [`command-palette.md`](command-palette.md).

Start the UI dev server from "Local verification setup" in `docs/TESTING_AND_EVALUATION.md` (`$BASE_URL` is `http://localhost:5173`). Port 8775 must be free. All data is invented and lives in `$TEMP/miles-pr317`, never in a real database. Then run this block once in Git Bash on Windows, from the worktree root. It must end with `ready`.

```bash
W="$(cygpath -m "${TEMP:?}")/miles-pr317"
rm -rf "$W" && mkdir -p "$W"

cat > "$W/env.sh" <<EOF
cd "$(cygpath -m "$PWD")"
W="$W"
EOF

cat >> "$W/env.sh" <<'EOF'
unset VIRTUAL_ENV MILES_ANTHROPIC_API_KEY
[ ! -e .env ] || { echo "STOP: this checkout has a .env file"; exit 1; }
export MILES_DB_PATH="$W/miles.db" MILES_PRIVATE_DIR="$W/private" MILES_PORT=8775
up() {
  .venv/Scripts/miles serve > "$W/serve.log" 2>&1 & echo $! > "$W/pid"
  for i in $(seq 60); do curl -sf -o /dev/null http://127.0.0.1:8775/api/health && { echo up; return; }; sleep 0.5; done
  echo "did not start"
}
down() { kill "$(cat "$W/pid")"; echo down; }
seed() { .venv/Scripts/python "$W/seed.py" "$1" | tr -d '\r'; }
EOF

cat > "$W/seed.py" <<'EOF'
"""Replace all runs and days off with one invented case, and print the tiles to expect."""
import sys
from datetime import datetime, timedelta

from sqlmodel import Session, delete

from miles.config import load_settings
from miles.db import base
from miles.db.engine import create_db_engine
from miles.db.timer import DayOff, WorkPause, WorkRun

case = sys.argv[1]
now = base.utc_now()
local = datetime.now()
if local.hour < 5:
    sys.exit("STOP: run this after 05:00, so that the runs all fall today")
ago = lambda minutes: now - timedelta(minutes=minutes)
text = lambda minutes: f"{minutes // 60}h {minutes % 60:02d}m"
days = local.weekday() + 1

with Session(create_db_engine(load_settings())) as session:
    for table in (WorkPause, WorkRun, DayOff):
        session.exec(delete(table))
    if case == "running":
        # Open for 30 minutes and 5 seconds.
        session.add(WorkRun(started_at=ago(30) - timedelta(seconds=5)))
        print("Today 0h 30m, then 0h 31m after the next reload")
    else:
        # 190 minutes, 25 of them off task.
        run = WorkRun(started_at=ago(290), ended_at=ago(100), end_kind="stopped")
        session.add(run)
        session.flush()
        session.add(WorkPause(run_id=run.id, kind="off_task", started_at=ago(200), ended_at=ago(175)))
        if case == "flagged":
            session.add(WorkRun(started_at=ago(250)))
        if case == "daysoff":
            for n in range(days):
                session.add(DayOff(day=local.date() - timedelta(days=n)))
        average = "–" if case == "daysoff" or days == 1 else text(0)
        print(f"Today {text(165)} | This week {text(165)} | Average per working day {average} | Off task today {text(25)}")
    session.commit()
EOF
. "$W/env.sh"; up; echo ready
```

`seed CASE` replaces the invented runs and prints the tiles to expect. All the runs are today, which the average leaves out, so it is `0h 00m`, or `–` on a Monday. The cases are `work`, `flagged`, `daysoff` and `running`. "Count the loads" means running this in the page: `performance.getEntriesByType('resource').filter(e => e.name.endsWith('/api/hours')).length`. When finished, run `. "$TEMP/miles-pr317/env.sh"; down; rm -rf "$W"`.

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | Four tiles show the hours | `. "$TEMP/miles-pr317/env.sh"; seed work`, then open `/hours` | The heading `Hours`, then four tiles in this order, with the times the command printed: `Today`, `This week`, `Average per working day`, `Off task today`. No line about a flagged run | browser |
| 2 | No working day gives a dash | `. "$TEMP/miles-pr317/env.sh"; seed daysoff`, then open `/hours` | `Average per working day` shows `–`. The other three tiles show times | browser |
| 3 | A flagged run is said in words | `. "$TEMP/miles-pr317/env.sh"; seed flagged`, then open `/hours` | Above the tiles, in orange: `A run is flagged. It is left out of these totals until it is fixed.` The tiles show the printed times, without the flagged run | browser |
| 4 | `Alt H` opens it from any screen, also while typing | Open `/chat`, click into the text box and press Alt+H. Then open `/calendar` and press Alt+H | Both times Hours opens at `/hours`, and `hours` in the navigation is marked as the current page | browser |
| 5 | A running block shows in today's total by itself | `. "$TEMP/miles-pr317/env.sh"; seed running`, open `/hours` straight away and wait 70 seconds without touching the page | `Today` goes up by at least a minute, with no reload of the page | browser |
| 6 | It doesn't load each second | Open `/hours`, count the loads, wait 30 seconds without touching the page, and count again | The second count is the same as the first, or 1 higher | browser |
| 7 | It loads again when the window is seen | Open `/hours`, count the loads, run `window.dispatchEvent(new Event('focus'))` in the page and count again after a second | The second count is 1 higher (2 if the minute's own reload fell in between) | browser |
| 8 | A failed reload keeps the numbers | `. "$TEMP/miles-pr317/env.sh"; seed work`, open `/hours`, then `. "$TEMP/miles-pr317/env.sh"; down` and wait 65 seconds. Afterwards run `. "$TEMP/miles-pr317/env.sh"; up` and wait 65 seconds | After `down`: `Couldn't refresh. These numbers may be out of date.` in grey, and the tiles unchanged. After `up`, the line goes away by itself | browser |
| 9 | A failed first load is quiet, and the rest still works | `. "$TEMP/miles-pr317/env.sh"; down`, then open `/hours`. Click `home` in the navigation. Afterwards run `. "$TEMP/miles-pr317/env.sh"; up` | Hours shows its heading and `Couldn't load hours.` in grey, with no tiles. The days off card below says `Couldn't load days off.` The checklist card below says `Couldn't load the checklist.`, with a `try again` button. `home` opens Home | browser |
| 10 | Everything fits at 800 x 600 | `. "$TEMP/miles-pr317/env.sh"; seed flagged`, set the window to 800 x 600 and open `/hours`. Then run in the page: `document.querySelectorAll('.tile-number').forEach(e => e.textContent = '37h 45m'); [document.documentElement.scrollWidth <= innerWidth, [...document.querySelectorAll('.tile-number')].every(e => e.scrollWidth <= e.clientWidth && e.clientHeight < 80)]` | `home`, `chat`, `calendar`, `hours`, `systems` and `log a lapse` are on one line in the header. The tiles are two by two, all above the command line. The script gives `[true, true]` | browser |
| 11 | The look | `. "$TEMP/miles-pr317/env.sh"; seed flagged`, then open `/hours` at 1280 x 800 and at 800 x 600 | The owner is happy with the tiles, the orange line and the spacing | human |
