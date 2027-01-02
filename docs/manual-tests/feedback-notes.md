# Manual Feedback Notes Testing (dev/test-only)

Covers the "Send feedback" dialog, the past notes page and the sending of notes as GitHub issues (#329).

**Except for row O1, never send a test note through `miles` or `miles serve`.** They run the real `gh`, so the note becomes a real, public issue, even on a temporary database. `npm run fake-claude`, `fake-calendar` and `real-claude` use a fake `gh` (`real-claude` still bills Claude). Every row except O1 uses a fake `gh` and invented text.

**Setup.** In Git Bash from the worktree root, after `npm run setup` and `npm run build`:

```bash
npm run fake-claude -- --port 8775 --folder "$TEMP/miles-feedback"
```

Open `http://127.0.0.1:8775`. The folder must not exist yet: delete it, or use another name, to start again. The fake `gh` keeps its made-up issues in `$TEMP/miles-feedback/gh/state.json`. To change how it behaves without restarting, run `echo MODE > "$TEMP/miles-feedback/gh/mode"`, with `ok`, `signed-out`, `offline` or `lost`. To start with `gh` missing, add `--gh missing` to the command above. Count the made-up issues with:

```bash
python -c "import json,sys; print(len(json.load(open(sys.argv[1]))['issues']))" "$TEMP/miles-feedback/gh/state.json"
```

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | Automated tests | `uv run pytest -q tests/test_api_feedback.py tests/test_feedback_imports.py` and `npm --prefix frontend test -- feedback` | Both end with everything passed | cli |
| 2 | Send by keyboard while typing | Open `/chat`, click into the message box, press `Alt+F`, type `Lamp flickers`, Enter, `Twice today`, then `Ctrl+Enter`. Then press Enter | A dialog says the issue is public and focus is in its text box. After sending it shows `Sent as issue #101` as a link, with focus on `close`. Enter closes it and the cursor is back in the message box | browser |
| 3 | Cancel sends nothing | Press `Alt+F`, type `never mind`, press `Esc`, then press `Alt+F`, Tab to `Past notes` and press Enter | The dialog closes. `never mind` isn't listed | browser |
| 4 | From the palette, on every section | On `/`, `/calendar`, `/hours` and `/feedback` press `Ctrl+K`, type `send feedback`, press Enter, then `Esc` | The dialog opens each time, with focus in the text box | browser |
| 5 | The list | After row 2, press `Alt+F`, Tab to `Past notes` and press Enter | `Lamp flickers` with its second line, the time, `sent` and the link `issue #101`, and no `send` button | browser |
| 6 | Signed out: kept, with the reason | Set the mode to `signed-out`. Press `Alt+F`, type `Second note`, `Ctrl+Enter` | `Saved, not sent. gh isn't signed in. Run gh auth login, then send again.` with `send again` focused. `/feedback` lists it first, `not sent` in orange, with `send` | browser |
| 7 | Sending later works | Set the mode to `offline`, press `send` on that note. Then set it to `ok` and press `send` again | First the reason changes to `GitHub couldn't be reached. Check the internet connection.` Then it shows `sent` and `issue #102`. Focus is on the link | browser |
| 8 | A lost reply makes one issue | Set the mode to `lost`, send a new note, then press `send` on it in `/feedback`. Count the issues | First `not sent`. Then `sent`, and the count went up by exactly 1 | browser |
| 9 | `gh` missing | Restart with another folder and `--gh missing`, then send a note | `Saved, not sent. The GitHub CLI (gh) isn't installed, or MILES can't find it.` | browser |
| 10 | Only the note, section and date are sent | `python -c "import json,sys; print(json.load(open(sys.argv[1]))['issues'][0])" "$TEMP/miles-feedback/gh/state.json"` after row 2 | Title `Lamp flickers`, body `Twice today`, a blank line, `Section: chat` and `Date:` with today, and labels `['feedback']` | cli |
| 11 | The look | Open the dialog and, from its `Past notes` link, the past notes page, at 1280 x 800 and 800 x 600 | The owner is happy with both | human |
| 12 | A double press makes one issue | Set the mode to `ok` and count the issues. Press `Alt+F`, type `Pressed twice`, hold `Ctrl` and press Enter twice quickly. Count again | The count went up by exactly 1, and `/feedback` lists `Pressed twice` once | browser |
| 13 | An empty note isn't sent | Press `Alt+F`, type three spaces, press `Ctrl+Enter` | `Write something first.` The dialog stays open, and `/feedback` has no new note | browser |
| 14 | Text that couldn't be saved is kept | With MILES open in the browser, stop the backend with Ctrl+C. Press `Alt+F`, type `Keep me`, press `Ctrl+Enter`, then `Esc`, then `Alt+F` | First `The note wasn't saved. It's kept here: try again.` When the dialog opens again, `Keep me` is still in the box | browser |
| 15 | No link in the navigation | Open `/`, `/chat` and `/feedback` | The navigation reads `home`, `chat`, `calendar`, `hours`, `systems` on each. On `/feedback` the heading is `Feedback` and none of the five is marked current | browser |
| 16 | Past notes keeps the typed text | Set the mode to `ok`. On `/`, press `Alt+F`, type `Half a thought`, Tab to `Past notes`, press Enter, then press `Alt+F`. Delete all the text, press `Esc`, then `Alt+F`. Type `Whole thought`, Tab to `Past notes`, press Enter, press `Alt+F`, `Ctrl+Enter`, Enter, then `Alt+F` | The past notes page shows, and `Half a thought` isn't listed. The dialog opens again with `Half a thought` still in the box. After deleting it and `Esc`, the box is empty. `Whole thought` comes back, is sent, and the box is empty at the next opening | browser |
| 17 | `Esc` drops edits to text that came back | Press `Alt+F`, type `First version`, Tab to `Past notes`, press Enter, then press `Alt+F`. Type ` edited`, press `Esc`, then `Alt+F` | The box holds `First version`, without ` edited` | browser |
| 18 | `Esc` during the save sends nothing | Set the mode to `ok` and count the issues. Open `/`. To make every reply 5 seconds late, run `const f = window.fetch; window.fetch = async (...a) => { const r = await f(...a); await new Promise((d) => setTimeout(d, 5000)); return r; };` in the browser's console, then click an empty part of the page. Press `Alt+F`, type `Never mind this`, press `Ctrl+Enter`, then `Esc` at once. Wait 10 seconds, load `/feedback` from the address bar, which ends the delay, and count again | The button reads `cancel` until the dialog closes. `Never mind this` is listed `not sent`, with `send`, and the count is unchanged | browser |
| 19 | A held Enter on `Cancel` publishes nothing | Set the mode to `signed-out`, send a note `Old note`, close the dialog, then set the mode to `ok` and count the issues. On `/feedback`, Tab to that note's `send`, press `Alt+F`, type `x`, Tab to `cancel`, then hold Enter for about two seconds. Count again | The dialog closes and focus is back on `send`. `Old note` is still `not sent` and the count is unchanged. A new press of Enter then sends it | browser |
| 20 | A held `Ctrl+Enter` leaves the link in view | Set the mode to `ok`. Press `Alt+F`, type `Held key`, then hold `Ctrl+Enter` for about two seconds | The dialog stays open with `Sent as issue #` and the number as a link. A new press of Enter then closes it | browser |
| 21 | A held Enter on `send` opens no link | Set the mode to `signed-out`, send a note `Unsent note`, close the dialog, then set the mode to `ok`. On `/feedback`, Tab to that note's `send` and hold Enter for about two seconds. Then press Enter once, and close the tab it opens | The note shows `sent`, with focus on its `issue #` link, and holding opens no tab. The new press opens one | browser |
| 22 | Text typed straight after `Alt+F` goes in the box | Load `/chat` and leave the message box empty. Run this in the page, for example in the console: `document.querySelector("textarea").focus(); document.activeElement.dispatchEvent(new KeyboardEvent("keydown", { key: "f", code: "KeyF", altKey: true, bubbles: true, cancelable: true })); document.execCommand("insertText", false, "Typed at once");`. It presses `Alt+F` in the message box and types with no wait between them. Then press `Esc` | The dialog opens with `Typed at once` in its box. After `Esc`, Chat's message box is empty | browser |

## One real note (Verify or the owner)

This makes a real, public issue. Verify may run it once a run, as `Real services` in [`TESTING_AND_EVALUATION.md`](../TESTING_AND_EVALUATION.md#local-verification-setup) allows; otherwise the owner runs it. It **doesn't block merging**. It needs `gh` installed and signed in (`gh auth status`). Write exactly the text in the row and send no other note. If the send fails, use `send again` on the same note and don't write a new one. It passed once, on 2027-01-02 (issue #504, closed since), so it only needs repeating if the code that runs `gh` changes.

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| O1 | One real note becomes one issue | Stop any fake backend and run `npm run build`. Start `miles serve` on a temporary database with the command in "Local verification setup" (the owner can use their own MILES instead) and open `http://127.0.0.1:8775`. Press `Alt+F`, type `Test note from MILES` and press `Ctrl+Enter`. Read the issue with `gh api repos/Archerenno/MILES/issues/NUMBER`, using the number shown. Then close it with `gh api --method PATCH repos/Archerenno/MILES/issues/NUMBER -f state=closed` | The dialog shows `Sent as issue #` and the number as a link. The issue has the title `Test note from MILES`, the label `feedback`, no `status:` label, and a body with only the section and the date. Exactly one new issue was made, and it is closed at the end | browser |
