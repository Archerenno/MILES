# Manual Focus Timer Readout Testing (dev/test-only)

Covers the focus timer's line in the command dock on every screen (PR #318, issue #293). The shortcuts, the fix dialog and the warning before a run is flagged are in [`focus-timer-shortcuts.md`](focus-timer-shortcuts.md); here a small script still sets up each state through the API. The routes themselves are in [`focus-timer-routes.md`](focus-timer-routes.md).

**Setup.** In Git Bash from the worktree root, after `npm run setup`, start the real backend on port 8775 with its own empty temporary database, and leave it running:

```bash
W="$(cygpath -m "${TEMP:?}")/miles-pr318"; rm -rf "$W"; mkdir -p "$W"
MILES_DB_PATH="$W/miles.db" MILES_PRIVATE_DIR="$W/private" MILES_PORT=8775 uv run miles serve
```

Start the UI dev server as in "Local verification setup" in `docs/TESTING_AND_EVALUATION.md`. In a second Git Bash at the worktree root, run this once; it must end with `ready`:

```bash
W="$(cygpath -m "${TEMP:?}")/miles-pr318"
cat > "$W/timer.py" <<'EOF'
"""Steps, in turn: reset | ACTION | ACTION=JSON | back=SECONDS. Prints the state at the end."""
import json, sqlite3, sys
from datetime import datetime, timedelta
from pathlib import Path
from urllib.request import Request, urlopen

DB = Path(__file__).resolve().parent / "miles.db"


def call(path, body=None):
    request = Request("http://127.0.0.1:8775/api/timer" + path)
    if body is not None:
        request.data = body.encode()
        request.add_header("Content-Type", "application/json")
    with urlopen(request) as answer:
        return json.load(answer)


def sql(statement, *values):
    connection = sqlite3.connect(DB)
    try:
        with connection:
            return connection.execute(statement, values).fetchall()
    finally:
        connection.close()


def back(seconds):
    """Pretend everything so far happened SECONDS earlier."""
    for table in ("work_run", "work_pause"):
        for row, *times in sql(f"SELECT id, started_at, ended_at FROM {table}"):
            moved = [
                t
                and (
                    datetime.fromisoformat(t).replace(tzinfo=None)
                    - timedelta(seconds=seconds)
                ).strftime("%Y-%m-%d %H:%M:%S.%f")
                for t in times
            ]
            sql(f"UPDATE {table} SET started_at = ?, ended_at = ? WHERE id = ?", *moved, row)


for step in sys.argv[1:]:
    name, _, value = step.partition("=")
    if name == "back":
        back(int(value))
    elif name == "reset":
        state = call("")["state"]
        if state == "flagged":
            call("/fix", '{"minutes":0}')
        elif state != "idle":
            call("/stop", "{}")
    else:
        call(f"/{name}", value or "{}")
print(call("")["state"])
EOF
t() { .venv/Scripts/python "$W/timer.py" "$@"; }
echo ready
```

Every `t ...` command below runs in that second terminal (after opening a new one, set `W` and `t` again). All data is invented. "The timer line" is the small card at the left of the bar along the bottom of the window. When finished, stop both servers and delete the `miles-pr318` folder from your temporary folder.

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | Automated tests | `npm --prefix frontend test -- --run src/timer/TimerReadout.test.tsx src/activity/sectionOpens.test.tsx` | Exit code 0, and every test passes | cli |
| 2 | Idle, on every screen | Run `t reset`. Open `/`, `/chat`, `/calendar` and `/nowhere` | Each shows `timer idle` and `Alt S start` in muted grey in the timer line, with no time | browser |
| 3 | A running timer counts | Run `t reset start back=120`, reload `/`, and watch for 10 seconds | About `2:00` (a few seconds more is fine) and `running`. The time goes up by 1 each second, about 10 in all, with no green text in the timer line | browser |
| 4 | A pause for a need stands still | Run `t reset start back=300 'pause={"kind":"needs"}'`, reload `/`, wait 5 seconds | `5:00` (or a second or two more) and `paused · need`. The time doesn't change | browser |
| 5 | An off-task pause has its own words | Run `t reset start back=300 'pause={"kind":"off_task"}'`, reload `/` | `5:00` (or a second or two more) and `paused · off task` | browser |
| 6 | The 15-minute mark appears by itself | Run `t reset start back=880`, reload `/` at once, and watch until the time passes `15:00` | Below `15:00` there is no mark. From `15:00`, `15 min reached` shows and it and the time turn green. `running` stays grey | browser |
| 7 | Paused time doesn't count towards the mark | Run `t reset start back=300 'pause={"kind":"needs"}' back=1200 resume`, reload `/` | About `5:00` and `running`, with no `15 min reached` | browser |
| 8 | A run left going for over 4 hours is flagged | Run `t reset start back=15000`, reload `/` | In orange: `flagged · left going since` with the weekday, day, month and time of 4 hours 10 minutes ago, such as `thu 24 dec, 11:20`, then `Alt S fix`. No ticking time | browser |
| 9 | A change shows without a reload | Run `t reset`, reload `/`, then run `t start`. Keep the page visible and don't touch it | Within about 60 seconds, `timer idle` becomes a time and `running` | browser |
| 10 | Coming back to the window loads at once | Run `t reset`, reload `/`, run `t start`, then at once run `window.dispatchEvent(new Event("focus"))` in the page | The timer line shows `running` within about 2 seconds | browser |
| 11 | Changes are announced once, away from the ticking value | Run `t reset`, reload `/`. In the page run `document.querySelector('.command-dock [aria-live]').textContent`. Run `t start back=890`, dispatch `focus` as in row 10, and read the same text after 3 seconds and again after 20 | First an empty text, then `Timer running`, then `15 minutes reached`. The ticking time is never in it | browser |
| 12 | It never takes focus | Run `t reset start`, open `/`, and press Tab until focus has gone through the whole page | The timer line is never outlined. Focus goes from the page to the command line (`>`) | browser |
| 13 | The reason prompt isn't covered at 800 x 600 | Run `t reset start back=15000`. Set the window to 800 x 600, open `/`, run the console setup from [`reason-prompt.md`](reason-prompt.md), then `ask(7)`. Within 30 seconds run `[document.querySelector('.reason-prompt').getBoundingClientRect().bottom <= document.querySelector('.command-dock').getBoundingClientRect().top, document.documentElement.scrollWidth <= innerWidth]` | `[true, true]`. The whole strip is visible above the bar, and the bar shows the full flagged line and the `>` command line side by side. Don't answer the prompt | browser |
| 14 | A focused control isn't covered at 800 x 600 | With the state of row 13, open `/calendar` at 800 x 600 and press Tab through every control | Each control, when focused, is fully visible above the bar | browser |
| 15 | An unreachable backend shows as unavailable, and recovers | Run `t reset`, open `/`, stop the backend, and dispatch `focus` as in row 10. Then start the backend again **without** the `rm -rf` line, wait until it's ready, and dispatch `focus` again | `timer unavailable` in muted grey while the page and navigation still work, then `timer idle` with `Alt S start` | browser |
| 16 | The look | Look at rows 2, 3, 6 and 8 at 1280 x 800 and 800 x 600 | The line fits the MILES style in `docs/design.md`, reads at a glance and looks clean beside the command line | human |
