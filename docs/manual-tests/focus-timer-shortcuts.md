# Manual Focus Timer Shortcuts Testing (dev/test-only)

Covers the timer's four shortcuts and the fix dialog (PR #332, issue #294). The timer line itself is in [`focus-timer-readout.md`](focus-timer-readout.md), and the palette and `?` rows in [`command-palette.md`](command-palette.md) (rows 2 and 8).

**Setup.** Do the whole Setup of [`focus-timer-readout.md`](focus-timer-readout.md): the backend, the UI dev server, and the second terminal with `W` and `t`. Then run this once in that second terminal; it must end with `ready`:

```bash
cat > "$W/last.py" <<'EOF'
"""Prints how many runs and work_run activity entries are stored, and the newest run."""
import sqlite3, sys
from datetime import datetime

db = sqlite3.connect(sys.argv[1])
one = lambda sql, *v: db.execute(sql, v).fetchone()
runs = one("SELECT count(*) FROM work_run")[0]
entries = one("SELECT count(*) FROM activity_entry WHERE kind = 'work_run'")[0]
run = one("SELECT id, started_at, ended_at, end_kind FROM work_run ORDER BY id DESC LIMIT 1")
if run is None:
    sys.exit("runs=0")
kinds = [k for (k,) in db.execute("SELECT kind FROM work_pause WHERE run_id = ? ORDER BY id", run[:1])]
began, ended = (t and datetime.fromisoformat(t) for t in run[1:3])
minutes = round((ended - began).total_seconds() / 60) if ended else "-"
print(f"runs={runs} entries={entries} last={run[3] or 'open'} minutes={minutes} pauses={','.join(kinds) or 'none'}")
EOF
last() { .venv/Scripts/python "$W/last.py" "$W/miles.db"; }
echo ready
```

"The timer line" is the small card at the left of the bar along the bottom. "Break the writes" means running this in the page, and "mend the writes" means reloading the page:

```js
window.real = window.fetch; window.fetch = (url, options) => options?.method === "POST" && String(url).includes("/timer/") ? Promise.reject(new TypeError("Failed to fetch")) : window.real(url, options);
```

All data is invented. Clean up as the other page says.

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | Automated tests | `npm --prefix frontend test -- --run src/timer src/actions src/activity/ReasonPrompt.test.tsx src/sections/CalendarControls.test.tsx && uv run pytest -q tests/test_api_timer.py` | Exit code 0, and every test passes | cli |
| 2 | The four shortcuts, from Chat's text box | Run `t reset`. Open `/chat`, click into the text box and type `ab`. Press Alt+S, Alt+N, Alt+S, Alt+O, Alt+S, Alt+X, about a second apart. Then run `last` | The timer line shows in turn: `running`, `paused · need`, `running`, `paused · off task`, `running`, then `timer idle` with `Alt S start`. The box still has focus and holds only `ab`. `last` ends with `last=stopped minutes=0 pauses=needs,off_task` | browser |
| 3 | They work on every screen | Run `t reset`. On each of `/`, `/calendar`, `/hours` and `/nowhere`, press Alt+S, then Alt+N, then Alt+X | On each screen: `running`, then `paused · need`, then `timer idle`. Calendar stays on the same dates | browser |
| 4 | A shortcut that doesn't fit changes nothing | Run `t reset` and open `/`. Press Alt+N, Alt+O and Alt+X. Press Alt+S twice, two seconds apart. Press Alt+N, then Alt+O. Run `last` | `timer idle` after the first three. `running` after both Alt+S presses, with the time still counting on. `paused · need` after both pause keys. No error text at any point. `last` ends with `last=open minutes=- pauses=needs` | browser |
| 5 | A stale window acts on the real state | Run `t reset`, open `/`, then run `t start 'pause={"kind":"needs"}'`. In the page press Alt+O. Then press Alt+S | After Alt+O: `paused · need`, not `off task`. After Alt+S: `running`. No error text | browser |
| 6 | A double press starts one run | Run `t reset` and `last`. Open `/` and press Alt+S twice as fast as possible. Run `last` again | `running`. `runs` is exactly 1 higher than before | browser |
| 7 | Every shortcut opens the fix dialog while flagged | Run `t reset start back=11400` and reload `/`. Press Alt+S, then Esc. Do the same with Alt+N, Alt+O and Alt+X | Each time a dialog `Fix the timer` opens and says `This stretch began` with the weekday, day, month and time of 3 hours 10 minutes ago, then `and was left going.` It has one field, `Minutes to keep`, holding `0`, selected. After each Esc the timer line is still orange and flagged | browser |
| 8 | Confirming a fix, and focus comes back | Run `t reset start back=11400` and `last`. Open `/chat`, click into the text box, press Alt+S, type `30` and press Enter. Run `last` | The dialog closes, the text box has focus, and the timer line shows `timer idle`. `last` shows the same `runs`, `entries` 1 higher, and `last=fixed minutes=30 pauses=none` | browser |
| 9 | Esc doesn't fix, and focus comes back | Run `t reset start back=11400`. Open `/chat`, click into the text box, press Alt+X, type `30`, press Esc. Press Alt+X again, look, and press Esc. Run `last` | The text box has focus after each Esc. The second time the field holds `0` again. `last` ends with `last=open minutes=- pauses=none` | browser |
| 10 | Only whole minutes up to the limit are accepted | Run `t reset start back=11400` and `curl -s http://127.0.0.1:8775/api/timer`, and note `fix_max_minutes` (180, or 240 once #321 has merged). Reload `/`, press Alt+S, and enter in turn: the limit plus 1, `-1`, `1.5`, and an empty field, pressing Enter after each. Then enter the limit itself and press Enter. Run `last` | Each of the first four keeps the dialog open with `Enter a whole number from 0 to` and the limit. The limit itself closes it, and `last` ends with `last=fixed`, `minutes=` the limit, and `pauses=none` | browser |
| 11 | A held key doesn't confirm the dialog it opened | Run `t reset start back=11400` and reload `/`. Press Ctrl+K, type `stop the`, then press Enter and hold it for 3 seconds. Release it. Press Esc. Then hold Alt+S for 3 seconds | Both times the fix dialog opens and stays open with `0` in the field and no error line, and the run is still flagged | browser |
| 12 | A failed action is quiet and changes nothing | Run `t reset start`. Open `/chat`, break the writes, click into the text box, press Alt+X and type `ab`. Mend the writes and press Alt+X | After the first Alt+X: the time, `running` and a muted `timer action failed`, with no dialog or popup, and `ab` in the box. After the second: `timer idle`, without the note | browser |
| 13 | A failed fix can be retried | Run `t reset start back=11400`. Reload `/`, press Alt+S, break the writes, type `5` and press Enter. Run `t`. Then run `window.fetch = window.real` in the page, put focus back in the field and press Enter | First `The run wasn't fixed. Try again.` in the dialog, which stays open with `5`, and `t` prints `flagged`. Then the dialog closes and the timer line shows `timer idle` | browser |
| 14 | The note fits beside a flagged run at 800 x 600 | Run `t reset start back=11400`. Set the window to 800 x 600 and reload `/`. Run `window.fetch = () => Promise.reject(new TypeError("Failed to fetch"))` in the page, then press Alt+S within 30 seconds | The timer line shows `flagged`, `Alt S fix` and a muted `timer action failed`, all fully readable on one line beside the command line. The date is left out while the note shows | browser |
| 15 | The desktop window | Stop the backend. Run `npm run build`, then the desktop command of [`command-palette.md`](command-palette.md) (row 12's setup). In the window press Alt+S, Alt+N, Alt+S, Alt+X on Home and again from Chat's text box | The same states as in row 2. No window menu opens, no beep sounds and nothing is typed into the box | human |
| 16 | A screen reader hears it | With Narrator or NVDA on, run `t reset start back=11400`, open `/` and press Alt+S. Press Enter. Then press Alt+S to start a run, break the writes and press Alt+X | It reads the dialog's title, when the stretch began, and the field's label. After the failure it reads `Timer action failed` once. A second failure in a row isn't read out (known, see `docs/TODO.md`) | human |
| 17 | The look | Look at the timer line idle, flagged and after a failed action, and at the fix dialog, at 1280 x 800 and 800 x 600 | They fit the MILES style in `docs/design.md`, and the key names read clearly beside the words | human |
