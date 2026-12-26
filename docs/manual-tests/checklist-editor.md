# Manual Checklist Editor Testing (dev/test-only)

Covers the checklist card at the bottom of `/hours` (PR #340, issue #298): adding, editing, moving and removing the items shown before a work block, and what it says when something fails. The routes behind it are checked in [`presession-checklist-routes.md`](presession-checklist-routes.md), and the rest of the page in [`hours-section.md`](hours-section.md).

Start the UI dev server from "Local verification setup" in `docs/TESTING_AND_EVALUATION.md` (`$BASE_URL` is `http://localhost:5173`). Port 8775 must be free. All items are invented and live in `$TEMP/miles-pr340`, never in a real database. Then run this block once in Git Bash, from the worktree root. It must end with `ready`.

```bash
W="$(cygpath -m "${TEMP:?}" 2>/dev/null || echo "$TEMP")/miles-pr340"
rm -rf "$W" && mkdir -p "$W"

cat > "$W/env.sh" <<EOF
cd "$(cygpath -m "$PWD" 2>/dev/null || pwd)"
W="$W"
EOF

cat >> "$W/env.sh" <<'EOF'
unset VIRTUAL_ENV MILES_ANTHROPIC_API_KEY
[ ! -e .env ] || { echo "STOP: this checkout has a .env file"; exit 1; }
export MILES_DB_PATH="$W/miles.db" MILES_PRIVATE_DIR="$W/private" MILES_PORT=8775
BIN=.venv/Scripts; [ -d "$BIN" ] || BIN=.venv/bin
API=http://127.0.0.1:8775/api/presession-items
up() {
  "$BIN/miles" serve > "$W/serve.log" 2>&1 & echo $! > "$W/pid"
  for i in $(seq 60); do curl -sf -o /dev/null http://127.0.0.1:8775/api/health && { echo up; return; }; sleep 0.5; done
  echo "did not start"
}
down() { kill "$(cat "$W/pid")"; echo down; }
ids() { curl -s "$API" | grep -oE '"id":[0-9]+' | grep -oE '[0-9]+'; }
add() { curl -s -o /dev/null -H "Content-Type: application/json" -d "{\"text\":\"$1\"}" "$API"; }
remove_first() { curl -s -o /dev/null -X DELETE "$API/$(ids | head -1)"; }
# seed A B: replace all stored items with these.
seed() { for i in $(ids); do curl -s -o /dev/null -X DELETE "$API/$i"; done; for t in "$@"; do add "$t"; done; list; }
# list: the stored items, in order, on one line.
list() { echo "stored: $(curl -s "$API" | grep -oE '"text":"[^"]*"' | cut -d'"' -f4 | paste -sd, -)"; }
EOF
. "$W/env.sh"; up; echo ready
```

Each command below starts with `. "$TEMP/miles-pr340/env.sh"`, shortened to `ENV`. "Reseed" means running `ENV; seed Water Desk Phone`, which prints `stored: Water,Desk,Phone`, and then reloading `/hours`. The card shows each item in a field, with the buttons `up`, `down` and `remove`, and a field labelled `Add an item` below. When finished, run `ENV; down; rm -rf "$W"`.

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | Items show in order, and several can be added in a row | Reseed. Click into `Add an item`, type `Lamp`, press Enter, type `Notes`, press Enter. Then run `ENV; list` | The fields read `Water`, `Desk`, `Phone`, `Lamp`, `Notes`. After each Enter the add field is empty and still has focus. `stored: Water,Desk,Phone,Lamp,Notes` | browser |
| 2 | With no items, a line says what that means | Run `ENV; seed`, then reload `/hours` | `No items yet. The timer starts without a checklist.` above the add field | browser |
| 3 | Enter saves an edit in place | Reseed. Click at the end of `Desk`, type ` clear`. Look, then press Enter and run `ENV; list` | While typing: `Not saved. Enter saves, Esc cancels.` under the field. After Enter the line is gone, the field keeps focus and `stored: Water,Desk clear,Phone` | browser |
| 4 | Esc cancels an edit | Reseed. Click at the end of `Desk`, type ` clear`, press Esc and run `ENV; list` | The field reads `Desk` again, with no `Not saved` line. `stored: Water,Desk,Phone` | browser |
| 5 | Alt+Down and Alt+Up move the item, and focus stays on it | Reseed. Click into `Water` and press Alt+Down. Run in the page: `document.activeElement.value`. Then press Alt+Up and run it again | After Alt+Down: `Desk`, `Water`, `Phone`. After Alt+Up: `Water`, `Desk`, `Phone`. Both times the script gives `Water` | browser |
| 6 | At either end nothing happens | Reseed. Click into `Water` and press Alt+Up, then click into `Phone` and press Alt+Down. Run `ENV; list` | The order doesn't change, no message shows, and the browser doesn't leave the page. The first `up` and the last `down` look muted. `stored: Water,Desk,Phone` | browser |
| 7 | Quick repeated moves end as shown | Reseed. Click into `Water` and press Alt+Down twice, Alt+Up once and Alt+Down once, as fast as you can. Wait a second and run `ENV; list` | The page shows `Desk`, `Phone`, `Water`, and `stored: Desk,Phone,Water` | browser |
| 8 | Removing from the keyboard moves focus to a neighbour, and at the end to the add field | Reseed. Click into `Desk`, press Tab until its `remove` button has focus, and press Enter. Run in the page: `document.activeElement.value`. Remove the other two the same way, then run `document.activeElement.labels[0].textContent` | No confirmation is asked. The first script gives `Phone`. After the last removal the second gives `Add an item`, and the line from row 2 shows | browser |
| 9 | Empty and too long text are explained at the add field, and nothing is sent | Reseed. In `Add an item`, press Enter. Then paste 201 letters (run `copy('x'.repeat(201))` in DevTools) and press Enter. Run `ENV; list` | First `The item is empty.`, then `The item is longer than 200 characters.`, in orange under the field, which keeps the text. `stored: Water,Desk,Phone` | browser |
| 10 | The same at an existing item | Reseed. Clear `Desk` and press Enter. Paste 201 letters into it and press Enter. Run `ENV; list` | The same two messages, under that field. `stored: Water,Desk,Phone` | browser |
| 11 | A failed save keeps the text | Reseed. Run `ENV; down`. Type `Lamp` in `Add an item` and press Enter. Add ` clear` to `Desk` and press Enter. Then run `ENV; up` and press Enter in both fields again. Run `ENV; list` | While down, both fields keep their text and show `Couldn't save. Your text is still here. Press Enter to try again.` in orange. Afterwards both messages go and `stored: Water,Desk clear,Phone,Lamp` | browser |
| 12 | A refused move shows the stored order | Reseed. Without reloading, run `ENV; add Lamp`. Click into `Water` and press Alt+Down | The list becomes `Water`, `Desk`, `Phone`, `Lamp`, with `Couldn't save the new order. The stored order is shown.` in orange. The next move that works clears the line | browser |
| 13 | A failed removal keeps the item | Reseed. Run `ENV; down`, then click `remove` beside `Desk`. Afterwards run `ENV; up` | `Desk` stays, with `Couldn't remove this item. Try again.` in orange under it | browser |
| 14 | A list that can't load says so and can be tried again | Run `ENV; down` and reload `/hours`. Then run `ENV; up` and click `try again` | First `Couldn't load the checklist.` and a `try again` button, with no fields. Afterwards the items show | browser |
| 15 | Controls have names, and a move is announced in one place | Reseed. Click into `Water`, press Alt+Down and run in the page: `const c = document.querySelector('.checklist'); [[...c.querySelectorAll('input')].map(i => i.labels[0].textContent), [...c.querySelectorAll('ol button')].slice(0, 3).map(b => b.ariaLabel), [...c.querySelectorAll('[role=status],[role=alert]')].map(e => e.textContent).filter(Boolean)]` | `[["Item 1","Item 2","Item 3","Add an item"],["Move item 1 up","Move item 1 down","Remove item 1"],["Moved \"Water\" to position 2 of 3."]]` | browser |
| 16 | It works at 800 x 600 | Reseed. Set the window to 800 x 600 and open `/hours`. Press Tab from the first item to the `add` button. Then run in the page: `document.documentElement.scrollWidth <= innerWidth` | Each control scrolls into view when it gets focus, and none is cut off at the side. The script gives `true` | browser |
| 17 | The add field stays in view after each add | Reseed. Set the window to 800 x 600 and open `/hours`. Click into `Add an item`, type `Lamp` and press Enter, then `Notes` and Enter, then `Socks` and Enter. After each Enter, don't scroll, and run in the page: `[document.activeElement, document.getElementById(document.activeElement.getAttribute('aria-describedby'))].map(e => e.getBoundingClientRect().bottom <= document.querySelector('.command-dock').getBoundingClientRect().top + 1)`. Repeat at 1280 x 800 | Each time the whole add field shows above the command line, empty and with focus. The script gives `[true, true]` each time | browser |
| 18 | Error messages at a field stay in view | At 800 x 600, without scrolling by hand: (a) reseed, click into `Add an item` and press Enter. (b) Reseed, press Tab until `Phone` has focus, clear it and press Enter. (c) Reseed, run `ENV; down`, wait 3 seconds, type `Lamp` in `Add an item` and press Enter, then run `ENV; up`. (d) Reseed, press Tab until the `remove` button beside `Phone` has focus, run `ENV; down`, wait 3 seconds, press Enter, then run `ENV; up`. After (a), (b) and (c) run the script from row 17. Repeat at 1280 x 800 | The whole message shows above the command line each time: (a) and (b) `The item is empty.`, (c) `Couldn't save. Your text is still here. Press Enter to try again.`, (d) `Couldn't remove this item. Try again.` The script gives `[true, true]` | browser |
| 19 | Known limit: an unsaved edit is lost on leaving | Reseed. Add ` clear` to `Desk`, don't press Enter, click `home` in the navigation and press Alt+H | The field reads `Desk`, with no warning on leaving | browser |
| 20 | Known limit: editing an item that was removed elsewhere | Reseed. Without reloading, run `ENV; remove_first`. Add ` full` to `Water` and press Enter, twice. Then click its `remove` button | `Couldn't save. Your text is still here. Press Enter to try again.` both times, though it can't succeed. `remove` takes the row away | browser |
| 21 | Known limit: the message for a refused move can be off screen | Run `ENV; seed A B C D E F G H I J K L`, set the window to 800 x 600 and reload `/hours`. Without reloading again, run `ENV; add Lamp`. Click into `A` and press Alt+Down | `A` goes back to the top. `Couldn't save the new order. The stored order is shown.` is below the last item, `Lamp`, and shows only after scrolling down | browser |
| 22 | The "Not saved" line stays in view | Reseed. Set the window to 1280 x 800, reload `/hours`, press Tab until `Phone` has focus and type `x`. Don't scroll. Repeat at 800 x 600 | The field reads `x`, and the whole of `Not saved. Enter saves, Esc cancels.` shows under it, above the command line | browser |
| 23 | A real screen reader reads a move once | With a screen reader on, reseed, click into `Water` and press Alt+Down | `Moved "Water" to position 2 of 3.` is read once | human |
| 24 | The look | Reseed, then open `/hours` at 1280 x 800 and at 800 x 600 | The owner is happy with the card, the spacing and the messages | human |
