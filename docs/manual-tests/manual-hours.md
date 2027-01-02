# Manual Hours by Hand Testing (dev/test-only)

Covers adding and correcting work time and off-task time by hand (PR #511, issue #509): the two dialogs, what they refuse, and what they change in the totals and the activity history.

**Setup.** Port 8775 must be free. All data is invented and lives in `$TEMP/miles-hand` (`/tmp/miles-hand` without `TEMP`), never in a real database. Run this after 05:00, so that the blocks that end now all fall today. Run this block once in Git Bash, from the worktree root, after `npm run setup`. It builds the UI, starts MILES and must end with `up`.

```bash
W="$(cygpath -m "${TEMP:-/tmp}" 2>/dev/null || echo "${TEMP:-/tmp}")/miles-hand"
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
# reset: remove every run, pause and activity entry.
reset() {
  "$BIN/python" -c '
import os, sqlite3
db = sqlite3.connect(os.environ["MILES_DB_PATH"])
with db:
    for table in ("work_pause", "work_run", "activity_entry"):
        db.execute(f"DELETE FROM {table}")
print("reset")
'
}
# send PATH JSON: POST it, and print the status and the answer.
send() { curl -s -o "$W/answer" -w '%{http_code} ' -H 'Content-Type: application/json' -d "$2" "$URL/api$1"; cat "$W/answer"; echo; }
# figures: the totals, then the work_run entries as (block id, day, seconds).
figures() {
  "$BIN/python" -c '
import json, urllib.request
get = lambda path: json.load(urllib.request.urlopen("http://127.0.0.1:8775/api" + path))
h = get("/hours")
found = get("/activity?kind=work_run")["entries"]
print("today", h["today_seconds"], "week", h["week_seconds"], "off", h["off_task_today_seconds"])
print("entries", [(e["item"]["id"], e["day"], e["duration_seconds"]) for e in found])
' | tr -d '\r'
}
EOF
. "$W/env.sh"; npm run build > "$W/build.log" 2>&1 && up
```

In a new terminal, run `. "$TEMP/miles-hand/env.sh"` first (`. /tmp/miles-hand/env.sh` without `TEMP`). Open `http://127.0.0.1:8775` in a browser and don't touch the mouse. Reload the page (F5) after `reset`. Figures may be a few seconds out where a block ends now. Do the rows in order, as some start from where the one before ended. When finished, run `down; rm -rf "$W"`.

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | Automated tests | `uv run pytest -q tests/test_api_blocks.py tests/test_activity_append_only.py && npm --prefix frontend test -- --run src/timer/ManualWork` | Exit code 0, and every test passes | cli |
| 2 | Add missed work with one number | Run `reset`. Press Alt+H, then Alt+A, type `90`, Enter. Run `figures` | A dialog `Add work` with the cursor in `Minutes worked` and today as the end day. After Enter it closes, `Work added` shows in the header, and `Today` and `This week` read `1h 30m` with no reload (more for `This week` only if other days hold work). `today` is 5400, `off` is 0, and there is one entry of 5400 | browser |
| 3 | Off-task minutes come off the block | Run `reset` and reload. Press Alt+A, type `90`, Tab, type `20`, Enter. Run `figures` | `Today` reads `1h 10m` and `Off task today` `0h 20m`. `today` is 4200, `off` is 1200, and the entry holds 4200 | browser |
| 4 | An overlap is refused and keeps what was typed | Right after row 3, press Alt+A, type `30`, Enter. Then Esc, and run `figures` | `The block wasn't saved. The block overlaps another block.` The dialog stays open and still holds `30`. The figures are as in row 3 | browser |
| 5 | Too much off-task time and a future end are refused | Run `reset`. Then `send /hours/blocks '{"minutes": 10, "off_task_minutes": 20}'; send /hours/blocks "{\"minutes\": 10, \"day\": \"$(date -d tomorrow +%F)\", \"time\": \"09:00\"}"; figures` | `422` twice: the first says `The off-task time is longer than the block has room for.`, the second `The block would end in the future. Check the end and the length.` `today` is 0 and there are no entries | cli |
| 6 | Correct a block by keyboard | Run `reset`, then `send /hours/blocks '{"minutes": 90}'`, and reload. Press Alt+H, then Ctrl+K, type `correct`, Enter. Tab to `Off-task minutes`, replace `0` with `30`, Enter. Run `figures` | A dialog `Correct a block` with focus on the `Block` list, which names the block, `1h 30m on task` and `by hand`. After Enter: `Block corrected`, `Today` `1h 00m` and `Off task today` `0h 30m`. There is still one entry, with the same id, now 3600 | browser |
| 7 | A new end changes the totals and the history | Run `reset`, then `send /hours/blocks '{"minutes": 60, "time": "03:00"}'; figures`. Then, with the id that was answered in place of `ID`, `send /hours/blocks/ID "{\"end\": {\"day\": \"$(date +%F)\", \"time\": \"02:30\"}}"; figures` | `201`, then `today` 3600 and one entry of 3600. After the change: `200`, `today` 1800, and the same entry, now 1800 | cli |
| 8 | A block across midnight is split | Run `reset`, then `send /hours/blocks "{\"minutes\": 60, \"day\": \"$(date +%F)\", \"time\": \"00:30\"}"; figures` | `201`. `today` is 1800, and `week` is 3600 (1800 on a Monday). The one entry is dated yesterday and holds 3600 | cli |
| 9 | A logged lapse is not counted twice | Run `reset`, then `send /activity/lapses '{"cause": "distracted", "minutes": 15}'; send /hours/blocks '{"minutes": 60, "off_task_minutes": 20}'; figures` | `201` twice. `today` is 2400 and `off` is 1200, not 2100 | cli |
| 10 | The running block counts as taken | Run `reset` and reload. Press Alt+S (and Enter if the checklist opens), then Alt+A, type `30`, Enter. Press Esc, then Alt+X | `The block wasn't saved. The block overlaps the one the timer has open.` | browser |
| 11 | The buttons on Hours, and a held Enter | Press Alt+H. Tab to `Add work` and hold Enter for two seconds. Press Esc. Tab to `Correct a block`, press Enter, then Esc | `Add work` shows `Alt A`. One dialog opens, and nothing is sent or refused while Enter is held. After each Esc the dialog closes and focus is back on its button | browser |
| 12 | The look | Open `/hours` at 1280 x 800 and at 800 x 600, and open both dialogs at each size | The owner is happy with the two buttons and the two dialogs | human |
