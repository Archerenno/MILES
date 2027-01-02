# Manual Focus Timer Testing, the whole feature (dev/test-only)

One walk through the focus timer and the productive hours (ML-38, #121), with the keyboard only. It covers everything #121 asks for (PR #402, issue #299). Edge cases are on the pages for each part: [`focus-timer-readout.md`](focus-timer-readout.md), [`focus-timer-shortcuts.md`](focus-timer-shortcuts.md), [`checklist-dialog.md`](checklist-dialog.md), [`checklist-editor.md`](checklist-editor.md), [`hours-section.md`](hours-section.md), [`manual-hours.md`](manual-hours.md) (hours added or corrected by hand) and [`days-off-controls.md`](days-off-controls.md).

**Setup.** Port 8775 must be free. All data is invented and lives in `$TEMP/miles-timer` (`/tmp/miles-timer` without `TEMP`), never in a real database. Run this block once in Git Bash, from the worktree root, after `npm run setup`. It builds the UI, starts MILES and must end with `up`.

```bash
W="$(cygpath -m "${TEMP:-/tmp}" 2>/dev/null || echo "${TEMP:-/tmp}")/miles-timer"
rm -rf "$W" && mkdir -p "$W"

cat > "$W/env.sh" <<EOF
cd "$(cygpath -m "$PWD" 2>/dev/null || pwd)"
W="$W"
EOF

cat >> "$W/env.sh" <<'EOF'
unset VIRTUAL_ENV MILES_ANTHROPIC_API_KEY
[ ! -e .env ] || { echo "STOP: this checkout has a .env file"; return 1; }
export MILES_DB_PATH="$W/miles.db" MILES_PRIVATE_DIR="$W/private" MILES_PORT=8775
BIN=.venv/Scripts; [ -d "$BIN" ] || BIN=.venv/bin
URL=http://127.0.0.1:8775
up() {
  "$BIN/miles" serve > "$W/serve.log" 2>&1 & echo $! > "$W/pid"
  for i in $(seq 60); do curl -sf -o /dev/null "$URL/api/health" && { echo up; return; }; sleep 0.5; done
  echo "did not start"
}
down() { kill "$(cat "$W/pid")"; sleep 1; echo down; }
# skip N: make the open run and its pauses N seconds older.
skip() {
  "$BIN/python" -c '
import os, sqlite3, sys
db = sqlite3.connect(os.environ["MILES_DB_PATH"])
by = f"-{int(sys.argv[1])} seconds"
move = "SET started_at = strftime(\"%Y-%m-%d %H:%M:%f\", started_at, ?1), ended_at = strftime(\"%Y-%m-%d %H:%M:%f\", ended_at, ?1)"
with db:
    db.execute(f"UPDATE work_pause {move} WHERE run_id IN (SELECT id FROM work_run WHERE ended_at IS NULL)", (by,))
    db.execute(f"UPDATE work_run {move} WHERE ended_at IS NULL", (by,))
print("skipped", sys.argv[1], "seconds")
' "$1"
}
# history: the work_run entries in the activity history, newest first.
history() {
  curl -s "$URL/api/activity?kind=work_run" | "$BIN/python" -c '
import json, sys
found = json.load(sys.stdin)["entries"]
print(len(found), "entries:", [(e["item"]["id"], e["duration_seconds"]) for e in found])'
}
# synthetic: replace all runs and days off with a known week, and print what to expect.
synthetic() { "$BIN/python" "$W/synthetic.py" | tr -d '\r'; }
EOF

cat > "$W/synthetic.py" <<'EOF'
"""Three runs and two pauses today, one 2-hour run on Monday, no days off."""
import sys
from datetime import UTC, datetime, time, timedelta

from sqlmodel import Session, delete

from miles.config import load_settings
from miles.db import base
from miles.db.engine import create_db_engine
from miles.db.timer import DayOff, WorkPause, WorkRun

now, local = base.utc_now(), datetime.now()
if local.hour < 5:
    sys.exit("STOP: run this after 05:00, so that the runs all fall today")
ago = lambda minutes: now - timedelta(minutes=minutes)
text = lambda minutes: f"{minutes // 60}h {minutes % 60:02d}m"
done = local.weekday()  # Finished days of this week.

with Session(create_db_engine(load_settings())) as session:
    for table in (WorkPause, WorkRun, DayOff):
        session.exec(delete(table))

    def run(start, end, pause=None):
        row = WorkRun(started_at=start, ended_at=end, end_kind="stopped")
        session.add(row)
        session.flush()
        if pause:
            kind, began, ended = pause
            session.add(WorkPause(run_id=row.id, kind=kind, started_at=began, ended_at=ended))

    run(ago(290), ago(200), ("needs", ago(260), ago(250)))  # 80 minutes on task.
    run(ago(180), ago(120), ("off_task", ago(160), ago(135)))  # 35 minutes.
    run(ago(100), ago(55))  # 45 minutes.
    if done:
        monday = datetime.combine(local.date() - timedelta(days=done), time(12)).astimezone(UTC)
        run(monday, monday + timedelta(hours=2))
    session.commit()

week = 160 + (120 if done else 0)
average = lambda days: text(120 // days) if days > 0 else "–"
print(f"Today {text(160)} | This week {text(week)} | Average per working day {average(done)} | Off task today {text(25)}")
print(f"Yesterday is {local.date() - timedelta(days=1):%A %d %B %Y}. With it off, the average is {average(done - 1)}")
EOF
. "$W/env.sh"; npm run build > "$W/build.log" 2>&1 && up
```

`skip` is how to reach the 15-minute mark and the 4-hour flag without waiting. It moves the stored times of the open run into the past: `skip 880` leaves 20 seconds to the mark, and `skip 15000` puts the run 4 hours 10 minutes back, past the flag. Reload the page (F5) after it.

In a new terminal, run `. "$TEMP/miles-timer/env.sh"` first (`. /tmp/miles-timer/env.sh` without `TEMP`). Open `http://127.0.0.1:8775` in a browser and don't touch the mouse. "The timer line" is the small card at the left of the bar along the bottom. Do the rows in order, as each starts from where the one before ended. When finished, run `down; rm -rf "$W"`.

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | Automated tests | `uv run pytest -q tests/test_api_timer.py tests/test_timer_totals.py tests/test_timer_runs.py && npm --prefix frontend test -- --run src/timer` | Exit code 0, and every test passes | cli |
| 2 | Add checklist items | Press Alt+H. Tab to `Add an item`, then type `Water`, Enter, `Desk`, Enter, `Phone`, Enter | `Water`, `Desk`, `Phone` in that order, with focus still in the empty add field | browser |
| 3 | Change an item, and cancel a change | Shift+Tab until the `Desk` field has focus. Press End, type ` clear`, Enter. Type `x`, then Esc | The field reads `Desk clear` after Enter. `x` shows `Not saved. Enter saves, Esc cancels.`, and Esc takes both away | browser |
| 4 | Reorder items | With focus in `Desk clear`, press Alt+Up, then Alt+Down, then Alt+Up. Reload (F5) | The item moves up, down and up again, with focus on it. After the reload: `Desk clear`, `Water`, `Phone` | browser |
| 5 | Remove an item | Tab to the field `Phone`, then Tab until its `remove` button has focus, and press Enter. Reload | `Phone` is gone, also after the reload | browser |
| 6 | Starting shows the checklist, and Esc starts nothing | Press Alt+S, then Esc | A dialog `Before you start` with unticked `Desk clear` and `Water`. After Esc the timer line says `timer idle` | browser |
| 7 | Items are ticked one by one, and one key starts | Press Alt+S, Space, Down, Space, Space, then Enter | The first box is ticked, then the second is ticked and unticked. Enter closes the dialog, and the timer line shows `0:00` or a little more, and `running` | browser |
| 8 | Both pauses, and resuming shows no checklist | Press Alt+N, Alt+S, Alt+O, Alt+S, about two seconds apart | `paused · need`, `running`, `paused · off task`, `running`. No dialog at any point | browser |
| 9 | The mark shows at 15 minutes on task | Run `skip 880`, reload, and watch until the time passes `15:00` | No mark below `15:00`. From `15:00`, the time and `15 min reached` are green | browser |
| 10 | Paused time doesn't count towards the mark | Press Alt+X, then Alt+S and Enter. Run `skip 300`, reload and press Alt+N. Run `skip 1200`, reload and press Alt+S | About `5:00` and `running`, with no `15 min reached`, although the run began 25 minutes ago | browser |
| 11 | An off-task pause resets the interval, a need doesn't | Press Alt+N, then Alt+S and note the time. Press Alt+O, then Alt+S | After the need the time carries on from about `5:00`. After the off-task pause it starts again from `0:00` | browser |
| 12 | A run survives a restart | Run `curl -s $URL/api/timer` and note `run_id`, `started_at` and `on_task_seconds`. Run `down; up`, reload, and run the `curl` again | The timer line still shows `running`. `run_id` and `started_at` are the same, and `on_task_seconds` has grown by the time that passed | browser |
| 13 | Stop, and one entry for each finished run | Press Alt+X, then run `history` | `timer idle` with `Alt S start`. `history` shows 2 entries, one for each of the two runs stopped so far, with different ids. The newest holds about 300 seconds plus the time spent on rows 10 to 13 | browser |
| 14 | A run left going is flagged and not counted | Press Alt+S and Enter, run `skip 15000` and reload. Press Alt+H. Run `history` and `curl -s $URL/api/hours` | The timer line is orange: `flagged · left going since` and a time 4 hours 10 minutes ago, then `Alt S fix`. Hours says `A run is flagged. It is left out of these totals until it is fixed.` `today_seconds` is only the two stopped runs. `history` still shows 2 entries | browser |
| 15 | The fix | Press Alt+X, type `30`, Enter. Run `history` | A dialog `Fix the timer`, with `Minutes to keep` at `0` and selected. After Enter: `timer idle`, and 3 entries, the new one with 1800 seconds | browser |
| 16 | The hours of a day with three runs and two pauses | Run `synthetic`, then press Alt+H (reload if already there). Run `curl -s $URL/api/hours` | The four tiles show the times that `synthetic` printed, and `curl` gives the same, with `today_seconds` 9600 and `off_task_today_seconds` 1500 | browser |
| 17 | A day off for today, and removing it | Tab to **Start day** and press Enter. Then Tab to `remove` and press Enter | `Marked <today>.` and one row in the list. The average doesn't change, as today is never in it. After removing: `No days off from today.` | browser |
| 18 | A day off leaves the average | Reload (F5), so that the date field takes typing from its first part. Tab to **Start day**, type the date of yesterday that `synthetic` printed, as digits in the order the field shows (`12302026` for 30 December 2026 in a month-first field), and press Enter. Then Tab to `unmark` and press Enter | `Average per working day` changes to the second figure that `synthetic` printed (`–` on a Tuesday; on a Monday both are `–`), while `This week` stays. After `unmark` it is as before | browser |
