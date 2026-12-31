# Manual Lapse Log Testing (dev/test-only)

Covers the "Log a lapse" button and dialog (#233). Extends "Manual Lapse Route Testing" in `docs/TESTING_AND_EVALUATION.md` and replaces none of its rows.

Build once with `npm run build`, then start the real app on a new temporary database, in Git Bash from the worktree root. All data is invented. A lapse can't be removed, so **never run these rows against your own MILES**.

```bash
rm -rf "$TEMP/miles-lapse-log"
MILES_DB_PATH="$TEMP/miles-lapse-log/miles.db" MILES_PRIVATE_DIR="$TEMP/miles-lapse-log/private" MILES_PORT=8775 uv run miles serve
```

Open `http://127.0.0.1:8775` in a browser and use only the keyboard. To read back what was stored, run `curl -s "http://127.0.0.1:8775/api/activity?kind=lapse"` in a second terminal. Ctrl+C stops the app. When finished, `rm -rf "$TEMP/miles-lapse-log"`.

| Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|
| A lapse for now takes a digit and Enter | Open Home. Press Tab until `log a lapse` is outlined, then Enter, `3`, Enter. Read back | The dialog opens with focus on `1 tired` and nothing chosen. `3 avoiding a task` turns green. Enter closes the dialog, focus is on the button and `lapse logged` shows after it. One new entry: `reason` `avoiding_task`, `day` today, `occurred_at` now, `note` null | browser |
| A lapse for an earlier day, with no time | Open the dialog, press `1`, Tab into the date field and type an earlier date. Press Enter. Read back | The new entry has that `day` and a null `occurred_at` | browser |
| A lapse for an earlier day, with a time and a note | Open the dialog, press `2`, set an earlier date, a time and the note `invented note`. Press Enter. Read back | The new entry has that `day`, the time (given in UTC) and `invented note` | browser |
| Nothing is saved without a cause | Open the dialog and press Enter. Read back | `Choose a cause.` appears, the dialog stays and no entry is added | browser |
| Esc and Cancel save nothing | Open the dialog, press `4`, then Esc. Open it again, press `4`, Tab to `cancel` and press Enter. Read back | Both times the dialog closes and focus is on the button. No entry is added. The next opening has nothing chosen | browser |
| A future day or a mistyped year is refused | Open the dialog, press `1`, type tomorrow's date and press Enter. Then type the year `0206` and press Enter | The browser says the date is out of range, and nothing is saved | browser |
| A refused save keeps what was typed | Open the dialog, press `5`, type the note `invented note`, set the time to one later today and press Enter | The dialog stays with the choice, the time and the note, and says `The lapse wasn't saved. A lapse can't be at a future time.` | browser |
| An emptied date with no time means now | Open the dialog, press `1`, Tab into the date field and clear every part with Backspace. Press Enter. Read back | The dialog closes and `lapse logged` shows. The new entry has `day` today and `occurred_at` now | browser |
| A quick second Enter saves only one lapse | Open the dialog, press `6`, then press Enter twice quickly. If the dialog is open again afterwards, press Esc. Read back | Exactly one new entry, with `reason` `forgot_rule` | browser |
| Holding Enter on the button only opens the dialog | Open Home. Press Tab until `log a lapse` is outlined, then hold Enter. Read back | The dialog opens and stays open with nothing chosen. `Choose a cause.` doesn't show, and no entry is added | browser |
| Holding the Enter that saves saves once and doesn't open the dialog again | Open the dialog, press `6`, then hold Enter. Read back | The dialog closes and stays closed, and `lapse logged` shows. Exactly one new entry, with `reason` `forgot_rule` | browser |
| A key held to type in the dialog still repeats | Open the dialog, move to the note field, type `invented note`, then hold Backspace. Press Esc | Several letters are deleted, not just one | browser |
| A held Tab moves past the button | Open Home and hold Tab until `log a lapse` has been outlined and left again. Then hold Shift+Tab until the same has happened going back | The outline moves on from `log a lapse` in both directions while the key stays down | browser |
| A save with MILES stopped keeps what was typed, and a retry works | Open the dialog, press `4` and type the note `invented retry`. Stop the app with Ctrl+C and press Enter in the dialog. Start the app again with only the `MILES_DB_PATH=...` line (not the `rm` line), wait until it answers, and press Enter in the dialog again. Read back | After the first Enter the dialog stays with the choice and the note, and shows `The lapse wasn't saved. Check the day and time, then try again.` After the second it closes and `lapse logged` shows. Exactly one new entry has the note `invented retry` | browser |
| The browser's console shows nothing about an entry | Open the developer tools' Console and clear it. Log a lapse with `2` and the note `invented marker`. Then open the dialog, press `2`, type the same note, set a time later today and press Enter | No line contains `low_mood` or `invented marker`. For the refused save the browser may add its own line with only the address and the status 422 | browser |
| The dialog fits the smallest window | Set the window to 800 x 600 and open the dialog | The whole dialog shows, with nothing cut off and no sideways scrolling | browser |
| The dialog and the header button look right | At 1280 x 800 and 800 x 600, open the dialog, choose a cause, and look at the header before and after a save | The owner is happy with the look; the intended style is under "Dialog", "Fields" and "Header button" in `docs/design.md` | human |
| The dialog's keys don't answer a reason prompt behind it | Load Home afresh and run the script under "Setup" in [`reason-prompt.md`](reason-prompt.md) in the browser console. Open the Network panel, run `ask(7)`, and within 30 seconds: click `log a lapse`, press `2`, then Esc | `2` chooses `2 low mood` in the dialog. Esc closes only the dialog, and the "Why?" strip is still at the bottom. No request goes to `/api/activity/7/reason` | browser |
| The automated cases pass | `npm --prefix frontend run test -- LapseLog ReasonPrompt CalendarControls` | Every test passes | cli |

## Minutes lost

Covers the `Minutes lost (optional)` field and what it does to the hours (PR #437, issue #434). It uses the setup in [`focus-timer.md`](focus-timer.md): run its block once, then this line in the same terminal. `fresh` starts MILES on a new empty database.

```bash
fresh() { down; rm -f "${W:?}"/miles.db*; up; }
```

Open `http://127.0.0.1:8775` and use only the keyboard. Reload after every `fresh`. Don't run these rows before 02:00, so that the runs fall today. `skip` makes the open run older. When finished, run `down; rm -rf "$W"`.

| Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|
| Minutes lost during a run move to off task | Run `fresh`. Press Alt+H, then Alt+S. Run `skip 3600` and reload. Press `L`, `3`, Tab, type `20`, press Enter. Don't reload | The dialog closes. Within about a second `Today` is `0h 40m` and `Off task today` is `0h 20m`, and the timer line starts again from about `0:00` | browser |
| The same lapse after the run has ended gives the same totals | Run `fresh`. Press Alt+H, then Alt+S. Run `skip 3600`, reload and press Alt+X. Within a minute press `L`, `3`, Tab, type `20`, press Enter | `Today` is `0h 40m` and `Off task today` is `0h 20m`. The timer line says `timer idle` | browser |
| Time shared with an off-task pause counts once | Run `fresh`. Press Alt+H, then Alt+S. Run `skip 1800`, reload and press Alt+O. Run `skip 1800` and reload. Press `L`, `1`, Tab, type `40`, press Enter | `Today` is `0h 20m` and `Off task today` is `0h 40m` | browser |
| A lapse with no minutes changes no totals | Run `fresh`. Press Alt+H, then Alt+S. Run `skip 3600` and reload. Press `L`, `1`, Enter | `Today` is still `1h 00m` and `Off task today` `0h 00m`. The time on the timer line carries on and doesn't restart | browser |
| A lapse outside any run adds only to off task | Run `fresh`. Press Alt+H, then `L`, `1`, Tab, type `20`, press Enter | `Today` is `0h 00m` and `Off task today` is `0h 20m` | browser |
| An earlier day with no time keeps the length and changes no hours | Run `fresh`. Press Alt+H, then `L`, `1`, Tab, type `20`, Tab, type yesterday's date, press Enter. Run `curl -s "$URL/api/activity?kind=lapse"` | All the tiles stay as they were. The entry has `"occurred_at":null` and `"duration_seconds":1200` | browser |
| A lapse that would end in the future is refused, and what was typed is kept | Press `L`, `1`, Tab, type `30`. Tab to `Time (optional)`, type the time five minutes ago and press Enter | The dialog stays with the cause, `30` and the time, and says `The lapse wasn't saved. The lapse would end in the future. Check the time and minutes lost.` | browser |
| Only whole minutes from 1 to 240 are taken | Press `L`, `1`, Tab, then type `0` and press Enter. Do the same with `241` and `1.5` | Each time the browser shows its own message at the field, the dialog stays and nothing is saved | browser |
| The wheel doesn't change the minutes | Press `L`, `1`, Tab and type `20`. With the pointer over `Minutes lost (optional)`, turn the mouse wheel a few steps each way | The field still shows `20` and still has focus | browser |
| The route refuses minutes outside the range | `curl -s -w " %{http_code}\n" -H "Content-Type: application/json" -d '{"cause":"tired","minutes":241}' "$URL/api/activity/lapses"` | `The minutes lost must be a whole number from 1 to 240.` in the answer, then `422` | cli |
| The dialog fits the smallest window | Set the window to 800 x 600 and press `L` | The whole dialog shows, with nothing cut off and no sideways scrolling | browser |
| The new field looks right | At 1280 x 800 and 800 x 600, press `L` and choose a cause | The owner is happy with how `Minutes lost (optional)` sits in one row with the day and the time | human |
| The automated cases pass | `uv run pytest -q tests/test_lapse_minutes.py && npm --prefix frontend run test -- LapseLog TimerReadout Hours` | Every test passes | cli |
