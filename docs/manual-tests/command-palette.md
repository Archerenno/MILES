# Manual Command Palette and Shortcut Testing (dev/test-only)

Covers the command line, the `Ctrl+K` palette, the shortcuts and the `?` help (#49).

Rows 1 to 11 and 14 to 17 use the UI dev server from "Local verification setup" in `docs/TESTING_AND_EVALUATION.md` (`$BASE_URL` is `http://localhost:5173`). They need no backend, so the pages show their error states and failed `/api` requests in the console are expected. Use only the keyboard unless a row says to click. Don't save a lapse.

Row 12 opens the desktop window. In Git Bash, from the worktree root, run `npm run build`, then the command below. It uses a new temporary database and also opens a debugging port on the window, so a script can press keys in it (for example Playwright's `chromium.connectOverCDP("http://127.0.0.1:9333")`). **Never leave out the two folder variables.**

```bash
MILES_DB_PATH="$TEMP/miles-palette/miles.db" MILES_PRIVATE_DIR="$TEMP/miles-palette/private" MILES_PORT=8775 uv run python -c "import webview; webview.settings['REMOTE_DEBUGGING_PORT'] = 9333; from miles.cli import main; main([])"
```

Close the window when finished, then run `rm -rf "$TEMP/miles-palette"`.

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | Go to a section without the mouse | Open `/`. Press Ctrl+K, type `cal`, press Enter. Then press Ctrl+K, type `go hom`, press Enter | The palette opens with the cursor in its field. The first Enter shows Calendar at `/calendar`, the second shows Home at `/`. The palette is closed both times | browser |
| 2 | The palette lists everything, with shortcuts | Open `/` and press Ctrl+K | Eleven rows in this order: `go to home`, `go to chat`, `go to calendar`, `go to hours` with `Alt H`, `log a lapse` with `L`, `start or resume the timer` with `Alt S`, `pause the timer for a need` with `Alt N`, `pause the timer off task` with `Alt O`, `stop the timer` with `Alt X`, `close the timer warning` with `Alt W`, `show keyboard shortcuts` with `?`. The first is outlined | browser |
| 3 | Arrows move and wrap | Open `/`, press Ctrl+K, then the up arrow, then the down arrow | The outline goes to the last row, then back to the first | browser |
| 4 | Nothing matches | Open `/`, press Ctrl+K, type `zzz`, press Enter | `No matching action` shows. Enter does nothing and the palette stays open | browser |
| 5 | Esc closes and gives focus back | Open `/`, press Tab until `calendar` in the navigation is outlined, press Ctrl+K, type `cal`, press Esc | The palette closes, the page is still Home, and `calendar` in the navigation has focus | browser |
| 6 | The command line opens the palette on every screen | Open `/`, `/calendar` and `/nowhere`. On each, click the command line in the bar along the bottom, right of the focus timer's line | Each screen has the command line, with a green `>` at its left and `Ctrl K` at its right. A click opens the palette | browser |
| 7 | The command line stays in view | Set the window to 800 x 600, open `/calendar` and scroll to the end. Then press Ctrl+K | The bar stays at the bottom while scrolling, and the end of the page isn't hidden behind it. The whole palette fits in the window | browser |
| 8 | Shortcut help | Open `/` and press `?`. Press Esc. Press `?` again and activate `close` | A dialog headed `Keyboard shortcuts` lists `go to hours` `Alt H`, `log a lapse` `L`, `start or resume the timer` `Alt S`, `pause the timer for a need` `Alt N`, `pause the timer off task` `Alt O`, `stop the timer` `Alt X`, `close the timer warning` `Alt W`, `open the command palette` `Ctrl K` and `show keyboard shortcuts` `?`. Esc and `close` both close it | browser |
| 9 | `L` opens the lapse log | Open `/`, press Tab until `calendar` in the navigation is outlined, press `L`, then Esc | The lapse dialog opens with nothing chosen. After Esc, `calendar` has focus again | browser |
| 10 | Plain keys are text while typing | Open `/`, press `L`, move to the note field and type `l?`. Press Esc. Then press Ctrl+K and type `l?` | Both fields contain `l?`, and no other dialog opens | browser |
| 11 | No shortcut runs behind a dialog | Open `/`, press `L`, then Ctrl+K. Press Esc, then `?`, then `L` | While the lapse dialog is open, Ctrl+K opens nothing, in MILES or the browser. While the help is open, `L` does nothing | browser |
| 12 | The palette and shortcuts work in the desktop window | Start the window as above. In it, press Ctrl+K, type `cal`, press Enter. Press `?`, then Esc. Press `L`, then Esc. By script: connect to `http://127.0.0.1:9333`, press the same keys on its page and read the page after each | The window shows Calendar, then the `Keyboard shortcuts` dialog, then the lapse dialog. Each Esc closes the open dialog | cli |
| 14 | Holding Ctrl+K opens one palette and stays out of the browser | Open `/` and run `addEventListener("keydown", (e) => setTimeout(() => console.log(e.key, e.repeat, e.defaultPrevented)))` in the console. Click an empty part of the page, then hold Ctrl+K | One palette opens, its field is empty and keeps focus, and the browser's own `Ctrl+K` doesn't happen. The console shows `k false true` once, then only `k true true` for K. Lines starting with `Control` don't matter | browser |
| 15 | Letting Ctrl go before K types nothing | Open `/`, hold Ctrl+K, release only Ctrl, keep K down for two more seconds, then release it. Then type `cal` | The palette's field is empty until `cal` is typed, then holds `cal` | browser |
| 16 | A held Alt shortcut runs once and stays out of the browser | Open `/` and run `addEventListener("keydown", (e) => setTimeout(() => console.log(e.key, e.repeat, e.defaultPrevented)))` in the console. Click an empty part of the page, hold Alt+H, release both, then go back once with the browser's Back button | Hours opens at `/hours`. Every console line for H ends in `true`. Going back once shows Home at `/` | browser |
| 17 | Systems has no link, and its page still opens | Open `/`. Press Ctrl+K, type `systems` and press Enter. Press Esc, then `?`. Press Esc, then open `/systems` | The navigation reads `home`, `chat`, `calendar`, `hours`. The palette shows `No matching action` and stays open. The help has no `go to systems` row. `/systems` shows the heading `Systems` | browser |
