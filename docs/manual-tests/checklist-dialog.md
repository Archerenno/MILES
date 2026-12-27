# Manual Checklist Dialog Testing (dev/test-only)

Covers the checklist shown when a work block starts (PR #396, issue #295). Adding and changing its items is in [`checklist-editor.md`](checklist-editor.md), and the timer's other shortcuts are in [`focus-timer-shortcuts.md`](focus-timer-shortcuts.md).

**Setup.** Do the whole Setup of [`checklist-editor.md`](checklist-editor.md): the UI dev server, then its block, which starts the backend on invented data and ends with `ready`. Then run this once in the same terminal. It must end with `ready`:

```bash
cat >> "$W/env.sh" <<'EOF'
# runs: how many runs are stored.
runs() { "$BIN/python" -c "import os, sqlite3; print('runs:', sqlite3.connect(os.environ['MILES_DB_PATH']).execute('SELECT count(*) FROM work_run').fetchone()[0])"; }
# fresh A B: stop any run, and replace all items with these.
fresh() { curl -s -o /dev/null -H "Content-Type: application/json" -d '{}' http://127.0.0.1:8775/api/timer/stop; seed "$@"; runs; }
EOF
. "$W/env.sh"; echo ready
```

As on that page, `ENV` is short for `. "$TEMP/miles-pr340/env.sh"`. "Reset" means running `ENV; fresh Water Desk Phone`, which prints `stored: Water,Desk,Phone` and the number of runs, and then loading `/` again. "The timer line" is the small card at the left of the bar along the bottom.

"The page script" is this, run in the page with the row's text in place of `ANSWER`. Reloading the page undoes it:

```js
window.real = window.fetch; window.fetch = (url, options) => String(url).endsWith("/presession-items") ? ANSWER : window.real(url, options);
```

When finished, clean up as the other page says.

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | Automated tests | `npm --prefix frontend test -- --run src/timer/ChecklistDialog.test.tsx src/timer/TimerCommands.test.tsx` | Exit code 0, and every test passes | cli |
| 2 | The list opens before a start, in order and unticked | Reset, then press Alt+S on `/`. Run in the page: `document.activeElement.labels[0].textContent`. Then run `ENV; runs` | A dialog headed `Before you start` over a dimmed page, with unticked boxes `Water`, `Desk`, `Phone` in that order, then `Start` and `Cancel`. The script gives `Water`. The timer line still says `timer idle`, and `runs` hasn't gone up | browser |
| 3 | Enter starts the timer with nothing ticked | Reset. Press Alt+S, then Enter. Run `ENV; runs` | The dialog closes, the timer line shows `running`, and `runs` is 1 higher than after the reset | browser |
| 4 | Arrows and Tab move, and Space ticks | Reset. Press Alt+S, Down, Space, Down, Down, Up, Up, Up, Tab. After each key look at which box has the focus outline | Focus goes to `Desk`, which Space ticks, then `Phone`, stays on `Phone`, then `Desk`, `Water`, stays on `Water`, then `Desk`. Only `Desk` is ticked, and the timer hasn't started | browser |
| 5 | Enter on a box confirms the list and doesn't tick it | Reset. Press Alt+S, Space, Down, and then Enter | `Water` is ticked by Space. Enter closes the dialog, and the timer line shows `running` | browser |
| 6 | Esc starts nothing, and ticks aren't kept | Reset. Press Alt+S, Space, then Esc. Run `ENV; runs`. Press Alt+S again | After Esc: no dialog, `timer idle`, and `runs` as after the reset. The second time, no box is ticked | browser |
| 7 | The two buttons | Reset. Press Alt+S, then Tab until `Cancel` has focus, and press Enter. Then press Alt+S and click `Start` | Enter on `Cancel` closes the dialog and leaves `timer idle`. The click on `Start` closes it, and the timer line shows `running` | browser |
| 8 | Resuming never shows the list | Reset. Press Alt+S, Enter, Alt+N, then Alt+S, about a second apart | `running`, then `paused · need`, then `running` with no dialog | browser |
| 9 | With no items the timer starts at once | Run `ENV; fresh`, reload `/` and press Alt+S | No dialog. The timer line shows `running` | browser |
| 10 | Held keys neither confirm nor tick | (a) Reset and hold Alt+S for 3 seconds. (b) Press Esc, press Ctrl+K, type `start or`, then press Enter and hold it for 3 seconds. Release it. Run `ENV; runs` | Both times the dialog opens and stays open with nothing ticked. The timer line says `timer idle`, and `runs` is as after the reset | browser |
| 11 | A double Enter starts one run | Reset. Press Alt+S, then Enter twice as fast as possible. Run `ENV; runs` | `running`, and `runs` is exactly 1 higher than after the reset | browser |
| 12 | Focus comes back to where it was | Reset. Open `/chat`, click into the text box and type `ab`. Press Alt+S, then Esc, and type `c`. Press Alt+S, then Enter, and type `d` | The box holds exactly `abcd`, with no extra line, and the timer line shows `running` | browser |
| 13 | Items that can't be loaded don't stop the start | Reset. Run the page script with `Promise.reject(new TypeError("Failed to fetch"))` as `ANSWER`, then press Alt+S | No dialog and no message. The timer line shows `running` | browser |
| 14 | Items that never come hold the start for 2 seconds | Reset. Run the page script with `new Promise(() => {})` as `ANSWER`, then press Alt+S | The timer line says `timer idle` for about 2 seconds, then `running`. No dialog and no message | browser |
| 15 | Another dialog opened during the wait wins | Reset. Run the page script with `new Promise((go) => setTimeout(go, 1500)).then(() => window.real(url, options))` as `ANSWER`. Press Alt+S, and within a second press Ctrl+K. Wait 3 seconds, then press Esc. Press Alt+S and wait 2 seconds | The command palette opens and stays, with no checklist over it. After Esc the timer line says `timer idle`. The second Alt+S opens the checklist | browser |
| 16 | A start that fails says so quietly | Reset. Press Alt+S. Run in the page: `window.real = window.fetch; window.fetch = (url, options) => String(url).endsWith("/timer/start") ? Promise.reject(new TypeError("Failed to fetch")) : window.real(url, options);`. Click the `Water` box and press Enter. Reload the page | The dialog closes, and the timer line shows `timer idle` with a muted `timer action failed`. After the reload the note is gone and the timer is still idle | browser |
| 17 | A long list with long texts fits at 800 x 600 | Run `ENV; fresh $(seq -f 'Item%g' 14) $(printf 'x%.0s' $(seq 200))`, set the window to 800 x 600, reload `/` and press Alt+S. Run in the page: `[[...document.querySelectorAll('dialog[open] h2, dialog[open] button')].every((e) => { const r = e.getBoundingClientRect(); return r.top >= 0 && r.bottom <= innerHeight; }), (() => { const l = document.querySelector('.presession-list'); return l.scrollHeight > l.clientHeight && l.scrollWidth <= l.clientWidth; })()]`. Then press Down 14 times | The heading and both buttons are in view while only the list scrolls. The script gives `[true, true]`. The long text wraps. Each item scrolls into view with its whole focus outline as it gets focus | browser |
| 18 | Ticks aren't sent, and item text isn't logged | Reset. Open the browser's network and console panels. Press Alt+S, Space, Down, Space, Enter. Run `ENV; grep -cE "Water\|Desk\|Phone" "$W/serve.log"` | Between the dialog opening and Enter, ticking sends no request. Enter sends one `POST /api/timer/start` whose body is `{}`. No item text is in the console. The command prints `0` | browser |
| 19 | The look, and the desktop window | Reset. Look at the dialog at 1280 x 800 and at 800 x 600, with one box ticked. Then open it in the desktop window (row 15 of [`focus-timer-shortcuts.md`](focus-timer-shortcuts.md) says how) and confirm it with Enter | The owner is happy with the heading, the wording and the spacing. In the window the keys work the same, with no beep | human |
| 20 | A stray Enter doesn't reach what had focus | Reset. Open `/hours`, Tab to the button that removes `Water`, press Alt+S, then Enter twice as fast as possible. Then Reset and repeat, holding Enter for 2 seconds instead. Wait a second and press Enter once | After the double and the held Enter the dialog is closed, the timer line shows `running`, and all three items are still there. The last, separate Enter removes `Water` | browser |

**Notes for the design.** The ticks are never stored or sent, and each opening starts unticked (row 18 and row 6). The server doesn't know about the checklist, so a start sent straight to the API skips it. The dialog is only a step in the UI. Starting from the command palette has the gap in [`docs/TODO.md`](../TODO.md).
