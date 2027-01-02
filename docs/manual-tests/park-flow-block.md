# Manual Park and Flow Block Testing (dev/test-only)

Covers parking a task and the flow block (PR #438, issue #436), with the keyboard only. The timer itself is in [`focus-timer.md`](focus-timer.md).

**Setup.** Port 8775 must be free, and the local time must be after 05:00, because some rows move the start of a run hours back within today. All data is invented and lives in `$TEMP/miles-park` (`/tmp/miles-park` without `TEMP`), never in a real database. Run this block once in Git Bash, from the worktree root, after `npm run setup`. It builds the UI, starts MILES and must end with `up`.

```bash
W="$(cygpath -m "${TEMP:-/tmp}" 2>/dev/null || echo "${TEMP:-/tmp}")/miles-park"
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
post() { curl -s -H "Content-Type: application/json" -d "$2" "$URL/api/$1"; echo; }
# skip N: make the open run, its pauses and its flow block N seconds older.
skip() { "$BIN/python" "$W/move.py" skip "$1" | tr -d '\r'; }
# nextday: stop the timer, then make everything stored a day older, as if a night had passed.
nextday() { curl -s -o /dev/null -H "Content-Type: application/json" -d '{}' "$URL/api/timer/stop"; "$BIN/python" "$W/move.py" nextday | tr -d '\r'; }
# parks: what is stored about each park, oldest first.
parks() { "$BIN/python" "$W/move.py" parks | tr -d '\r'; }
EOF

cat > "$W/move.py" <<'EOF'
import os, sqlite3, sys

db = sqlite3.connect(os.environ["MILES_DB_PATH"])
what = sys.argv[1]


def older(table, columns, by, where="1"):
    for column in columns:
        db.execute(
            f"UPDATE {table} SET {column} = strftime('%Y-%m-%d %H:%M:%f', {column}, ?) WHERE {where}", (by,)
        )


with db:
    if what == "skip":
        by, its = f"-{int(sys.argv[2])} seconds", "run_id IN (SELECT id FROM work_run WHERE ended_at IS NULL)"
        older("work_pause", ["started_at", "ended_at"], by, its)
        older("flow_block", ["started_at"], by, its)
        older("work_run", ["started_at"], by, "ended_at IS NULL")
        print("skipped", sys.argv[2], "seconds")
    elif what == "nextday":
        older("work_pause", ["started_at", "ended_at"], "-1 day")
        older("work_run", ["started_at", "ended_at"], "-1 day")
        older("flow_block", ["started_at"], "-1 day")
        older("park", ["parked_at", "returned_at", "closed_at"], "-1 day")
        db.execute("UPDATE flow_block SET day = date(day, '-1 day')")
        db.execute("UPDATE park SET parked_day = date(parked_day, '-1 day'), returned_day = date(returned_day, '-1 day')")
        print("a day has passed")
    else:
        rows = db.execute("SELECT name, reason, change, price_seconds, returned_at, closed_as FROM park ORDER BY id")
        for name, reason, change, price, returned, closed in rows:
            state = "returned" if returned else closed or "out"
            print(f"{name} | {reason} | {change or '-'} | {price} | {state}")
EOF
. "$W/env.sh"; npm run build > "$W/build.log" 2>&1 && up
```

In a new terminal, run `. "$TEMP/miles-park/env.sh"` first (`. /tmp/miles-park/env.sh` without `TEMP`). Open `http://127.0.0.1:8775` and don't touch the mouse. "The timer line" is the small card at the left of the bar along the bottom. "The card" is the one that appears under the navigation. Do the rows in order, as each starts from where the one before ended. When finished, run `down; rm -rf "$W"`.

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | Automated tests | `uv run pytest -q tests/test_api_parking.py && npm --prefix frontend test -- --run src/timer/Parking.test.tsx` | Exit code 0, and every test passes | cli |
| 2 | Parking a task while the timer is idle | Press Alt+P and read the dialog. Type `Synthetic report`, Tab, `Boring`, Enter. Run `parks` | A dialog `Park a task` with the cursor in **Task**, and `Debt from parking: 0 min. This park adds 15 min.` After Enter it closes, and the card says `Parked. Debt from parking: 15 min.` The timer line still says `timer idle`. `parks` prints `Synthetic report \| Boring \| - \| 900 \| out` | browser |
| 3 | A running timer keeps running, and a task parked today doesn't come back today | Press Alt+S. Press Alt+P, type `Synthetic email`, Tab, `Long`, Enter. Do the same with `Synthetic call` and `Scary` | The card says `Debt from parking: 30 min.`, then `45 min.` The timer line shows `running` throughout. No `back today` on the card | browser |
| 4 | A name or word that isn't accepted | Press Alt+P, then Enter. Type `Synthetic form`, Tab, `two words`, Enter. Press Esc. Run `parks` | In the dialog, `Give a name of at most 200 characters.`, then `Give one word of at most 40 characters.` It stays open both times. `parks` still prints 3 lines | browser |
| 5 | The same task is refused until a change is given | Press Alt+P, type ` synthetic REPORT `, Tab, `Tired`, Enter. Then press `2`, then Enter. Run `parks` | As soon as the name matches, five choices show under `What changed`. The first Enter says `Choose what changed.` and parks nothing. `2` chooses `Defined the next action`. After the second Enter the card says `Debt from parking: 1 h.` The first `parks` line now ends `replaced`, and the last is `synthetic REPORT \| Tired \| next_action \| 900 \| out` | browser |
| 6 | Dropping a task | Press Alt+P, type `synthetic call`, Enter. Then press `5`, then Enter. Run `parks` | After `5`, the **Why, in one word** field is gone, the text says `Dropping adds none.` and the main button says `drop`. After Enter the card says `Dropped. It won't come back.` The `Synthetic call` line ends `dropped`, and there are still 4 lines | browser |
| 7 | Tasks come back at the first start on a later day, oldest first | Run `nextday` and reload (F5). Then press Alt+S | Before Alt+S there is no card. After it: `back today`, a time counting down from `15:00` and `Synthetic email`, and under it `then` and `synthetic REPORT`. `Synthetic call` isn't there | browser |
| 8 | Pausing holds the countdown | Press Alt+N and wait 5 seconds. Then press Alt+S | The time stands still, with `waiting for the timer` after the name. After Alt+S it counts down again from the same time | browser |
| 9 | After 15 minutes on task a task is marked as returned, and the next gets its time | Run `skip 880`, reload and wait 30 seconds. Run `parks` | `Synthetic email` leaves the card at `0:00`, without a reload, and `synthetic REPORT` counts down from `15:00`. The `Synthetic email` line ends `returned`, and the last line ends `out` | browser |
| 10 | Starting again the same day doesn't bring a returned task back | Run `skip 900` and reload. Run `parks`. Press Alt+X, then Alt+S | No card after the reload, and none after the stop and start. The last `parks` line ends `returned` | browser |
| 11 | A flow block starts an idle timer | Press Alt+X, then Alt+B | The timer line shows `running`. The card shows `flow block` and a time counting down from `120:00` | browser |
| 12 | Only one at a time, and a pause holds it | Press Alt+B. Then press Alt+N and wait 5 seconds, then Alt+S | The card adds `A flow block is already under way.` in orange. While paused the time stands still, with `waiting for the timer`. After Alt+S it counts down again | browser |
| 13 | MILES says when it is over, and the timer keeps running | Run `skip 7180`, reload and wait 40 seconds. Tab to **close** and press Enter | At zero, without a reload: `Flow block over. The timer keeps running.` in green with a `close` button. The timer line still shows `running`. Enter on `close` removes the message | browser |
| 14 | A second flow block on the same day is refused | Press Alt+B | The card says `No flow blocks are left today.` in orange. The timer line still shows `running` | browser |
| 15 | One works the next day, and stopping the timer ends it | Run `nextday` and reload. Press Alt+B, then Alt+X, then Alt+B | The first Alt+B starts a block at `120:00`. After Alt+X the block is gone and the timer line says `timer idle`. The last Alt+B says `No flow blocks are left today.` and the timer stays idle | browser |
| 16 | The checklist shows before a flow block that starts the timer | Run `nextday; post presession-items '{"text": "Water"}'` and reload. Press Alt+B, then Enter | A dialog `Before you start` with `Water`. After Enter the timer line shows `running` and the card shows the flow block | browser |
| 17 | A run left going must be fixed first | Run `nextday` and reload. Press Alt+S, then Enter. Run `skip 15000` and reload. Press Alt+B. Then press Enter | Alt+B opens the dialog `Fix the timer`, and no flow block starts. After Enter the timer line says `timer idle` | browser |
| 18 | A park that can't be sent stays in the dialog | Run `down`. Press Alt+P, type `Synthetic form`, Tab, `Dull`, Enter. Run `up`. Press Enter in the dialog again | First `The task wasn't parked. Try again.`, with both fields kept. The second Enter closes the dialog, and the card says `Parked.` with a debt 15 minutes higher (`1 h 15 min`) | browser |
| 19 | The history says what happened, without names or words | `curl -s "$URL/api/activity?kind=task_parked&kind=task_dropped&kind=task_returned&kind=flow_block" \| "$BIN/python" -c 'import json, sys; text = sys.stdin.read(); print(sorted(e["kind"] for e in json.loads(text)["entries"]), "ynthetic" in text)'` | `['flow_block', 'flow_block', 'flow_block', 'task_dropped', 'task_parked', 'task_parked', 'task_parked', 'task_parked', 'task_parked', 'task_returned', 'task_returned'] False` | cli |
| 20 | The settings change the numbers, with no code change | `down; MILES_PARK_PRICE_MINUTES=25 MILES_PARK_RETURN_MINUTES=5 MILES_FLOW_BLOCK_MINUTES=30 MILES_FLOW_BLOCKS_PER_DAY=2 up; nextday; post timer/start '{}' > /dev/null; for i in 1 2; do post parking/flow-blocks '{}' > /dev/null; curl -s $URL/api/parking; echo; post timer/stop '{}' > /dev/null; post timer/start '{}' > /dev/null; done; post parking/flow-blocks '{}'; down; up` | `down`, `up`, `a day has passed`. Two lines with `"price_seconds":1500`, `Synthetic form` waiting with `"remaining_seconds"` just under 300, and `"flow"` with `"remaining_seconds"` just under 1800. Then `"code":"flow_limit_reached"`, `down` and `up` | cli |
| 21 | Earlier tasks are offered while typing | Press Alt+P, press the down arrow, choose a name with the arrows and press Enter | The browser's own list of earlier tasks opens, without `Synthetic call`, and the chosen name fills **Task** | human |
| 22 | Both shortcuts work in the Windows desktop window | Start the window as in [`command-palette.md`](command-palette.md), on a new temporary database. In it, press Alt+P, then Esc, then Alt+B | The dialog `Park a task` opens and closes. Then the flow block counts down and the timer line shows `running`. No Windows menu opens | human |
| 23 | Fixing a run left going doesn't delay the next task | Uses its own database, so it can run at any point after the setup. `. "${TEMP:-/tmp}/miles-park/env.sh"; down; export MILES_DB_PATH="$W/fixed.db"; rm -f "$W"/fixed.db*; up; for n in First Second; do post parking/parks "{\"name\": \"Synthetic $n\", \"reason\": \"Long\"}" > /dev/null; done; nextday; post timer/start '{}' > /dev/null; skip 960; curl -s "$URL/api/parking"; echo; skip 15000; post timer/fix '{"minutes": 0}' > /dev/null; post timer/start '{}' > /dev/null; sleep 20; curl -s "$URL/api/parking"; echo; parks; down; export MILES_DB_PATH="$W/miles.db"; up` | After `down`, `up`, `a day has passed` and `skipped 960 seconds`, only `Synthetic Second` is under `"waiting"`, with `"remaining_seconds"` just under 840. After `skipped 15000 seconds` it is alone there again, with `"remaining_seconds"` between 870 and 885, so it is counting down and not stuck at 900. Then `Synthetic First \| Long \| - \| 900 \| returned`, `Synthetic Second \| Long \| - \| 900 \| out`, `down` and `up` | cli |
