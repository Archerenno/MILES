# PR #278: The lapse log

Issue [#233](https://github.com/Archerenno/MILES/issues/233), task T11 of epic #68. Plan: `plan/issue-233-lapse-log.md`. Current head: `193164c`, which includes the merge with main. Approved twice: the feature at `1d47cb5`, then the merge alone at `193164c`.

## 1. Criticality
Criticality: med

- Technical risk: med. This is the first screen that saves the owner's real lapses, and a lapse can't be changed or removed in MILES. If the dialog sent the wrong day, the wrong cause or the same lapse twice, those entries would stay in the history after the PR was reverted. Each of these has an automated test, the owner starts every save, and nothing uses lapses yet. The PR also changes the header that every section shares. It adds no migration, dependency or backend code, so reverting it removes the feature cleanly.
- Design decisions: med. The owner can log a lapse in the app for the first time (§3.1), from a button that is always in the header (§3.2).
- Considered higher: high, on both axes. Technical: wrong entries would outlast a revert, but they would be a few rows that the owner had just typed, in a storage format that shipped earlier (#227), and the ways to create them are tested. Design: it is a new capability, but a small, separate one that changes no existing workflow and that nothing else builds on yet.
- Criteria resting only on testing-table rows: 5 (the `Esc` half only). The automated test for `Esc` uses a stand-in that imitates the browser's dialog, so only row 5 checks real `Esc` behaviour. Every other criterion has an automated test.

## 2. What was built

### 2.1 Logging a lapse
Until now a lapse could be stored only by calling the backend directly. A "Log a lapse" button now follows the section links in the header of every section. It opens a small window over the page with six numbered causes, a day (today already filled in), an optional time, an optional note, Save and Cancel. The shortest path is open, one digit, Enter.

A digit only chooses a cause, so a slip can be corrected before Enter saves it. If neither the day nor the time is changed, only the cause is sent and the backend decides what "now" is. An earlier day without a time is stored with no time, because none is known.

The code is `LapseLog.tsx` in `frontend/src/activity/`, and `frontend/src/api/lapses.ts` makes the request. The shell only places the button.

### 2.2 After saving
On success the window closes, keyboard focus returns to the button, and "lapse logged" appears beside it. A screen reader announces it too.

If the save fails, the window stays open with everything that was entered and one fixed message, so trying again takes one key press. If the owner closes the window while a save is still going, the result appears beside the button. MILES never reopens the window by itself.

### 2.3 Protection against wrong entries
Because a lapse can't be removed, the dialog blocks the likely accidents:

- A second Enter during a save sends nothing.
- Holding Enter doesn't reopen the window after a save.
- The browser refuses a future day or a mistyped year such as 0206.
- If midnight passes while the window is open, the day shown is the day sent.

### 2.4 Compared with the plan
Everything in the plan was built, with no material divergence. One behaviour isn't in the plan's list of assumptions: an emptied date (§3.3).

## 3. Design decisions

### 3.1 The owner can record a lapse
- **Component:** the activity history, which later features will learn from. Lapses are one small part of it.
- **Before:** the app had no way to log one. **After:** it takes a few key presses, for now or for an earlier time. It writes one history entry and has no other effect: no debt, no penalty and no list of past lapses.
- **Chosen by:** the issue and the epic's scope.

### 3.2 The button is always in the header
- **Component:** the header, which every section shares.
- **Before:** the header held only the name and the section links. **After:** it also holds this button and its status line, and moving through the page with Tab takes one more press. There is no shortcut until #49.
- **Chosen by:** the issue. The planner chose 44px for the button's height, to match the links beside it, instead of the usual 52px (`ASSUMED:`).

### 3.3 Smaller choices

| Choice | Chosen by |
|---|---|
| The day can be from 2000-01-01 to today | Planner (`ASSUMED:`) |
| Enter with no cause shows "Choose a cause." instead of doing nothing | Planner (`ASSUMED:`) |
| "Lapse logged" stays until the window is next opened | Planner (`ASSUMED:`) |
| Every failed save shows the same text, which suggests checking the day and time. If MILES itself is the problem, that hint is misleading | Planner (`ASSUMED:`) |
| Emptying the date and leaving the time empty logs the lapse for now. The backend route treats a missing day the same way, and a test covers it | Implementation |

## 4. Technical notes

- **Browser features, no new dependency.** The window is the browser's own `<dialog>`, which keeps Tab inside it and handles `Esc`. The test environment has no working version, so the tests imitate one. Keeping Tab inside isn't tested automatically.
- **Keys stay in the dialog.** Plain keys pressed in it don't reach the page. Otherwise a digit could also answer the reason prompt (#232), and the wrong reason would be stored. The prompt ignores keys from any dialog as well. Each side has its own automated test; only row 14 tries the two together.
- **The reason prompt's 30 seconds keep running behind the dialog**, so a prompt can disappear while a lapse is being logged. No feature opens the prompt yet. It is recorded in `docs/TODO.md`.
- **More Tab presses than the tests suggest.** The browser gives each part of a date or time its own Tab stop. Enter saves from any field, so Save rarely needs to be reached.
- **Holding Enter while opening** may show "Choose a cause." straight away. Nothing is stored. It is recorded in `docs/TODO.md`.
- **Privacy.** Nothing about an entry is written to the browser console, and the error never shows text from the server.
- **A second status region.** The header now has one on every page, so a check that looks for "the" status region must look inside `main`. One Calendar test, one reason prompt test (§5.1) and two manual test rows were corrected for this.
- **Manual test location.** It is in its own file, not section 26 as the issue said, because that number now belongs to another feature (`ASSUMED:`).

## 5. Check before merging

### 5.1 The merge with main
PR #279 (the reason prompt, T10) is merged into main, and main is merged into this branch (`193164c`). GitHub reports no conflicts. The merge edits were:

| File | Resolution |
|---|---|
| `frontend/src/shell/Shell.tsx` | Keeps both: the lapse log in the header, and the reason prompt around the page content |
| `frontend/src/sections/CalendarControls.test.tsx` | Both PRs had made the same fix, so only main's comment was added |
| `docs/architecture.md`, `docs/design.md` | Keep both sets of entries |
| `frontend/src/activity/ReasonPrompt.test.tsx` | Not a conflict, but a needed edit. The test finds the prompt's announcement by skipping other status regions, and now skips the header's too. What it checks is unchanged |

The lapse log's own code didn't change in the merge.

### 5.2 The look
The issue asks for the owner's look review. The screenshots are in the PR description, and it is row 13 below.

### 5.3 Clean-up
Remove `plan/issue-233-lapse-log-screenshots/` together with the plan.

## 6. Docs updated

- `docs/manual-tests/activity-lapse-log.md`: six rows added to the builder's file: emptied date, second Enter, MILES stopped, console, look, and the reason prompt behind the dialog.
- `docs/TESTING_AND_EVALUATION.md`: two Calendar rows now read the status region inside `main`, and the choice list section no longer says that no screen shows the list.
- `docs/TODO.md`: the held Enter and the prompt's running time (§4). The builder had already added the shortcut (#49), correcting or removing a lapse, and the route's missing lower limit on the day.
- `docs/design.md` and `docs/architecture.md`: the builder's entries are still correct. The merge put them beside those of #279.

## 7. Manual testing for this branch

Build with `npm run build`, then start the app on a new temporary database, in Git Bash from the worktree root. **Never run these rows against your own MILES**, because a lapse can't be removed.

```bash
rm -rf "$TEMP/miles-lapse-log"
MILES_DB_PATH="$TEMP/miles-lapse-log/miles.db" MILES_PRIVATE_DIR="$TEMP/miles-lapse-log/private" MILES_PORT=8775 uv run miles serve
```

Open `http://127.0.0.1:8775` and use only the keyboard. "Read back" means running `curl -s "http://127.0.0.1:8775/api/activity?kind=lapse"` in a second terminal.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | A lapse for now takes a digit and Enter | Open Home. Press Tab until `log a lapse` is outlined, then Enter, `3`, Enter. Read back | The dialog opens with focus on `1 tired` and nothing chosen. `3 avoiding a task` turns green. Enter closes the dialog, focus is on the button and `lapse logged` shows after it. One new entry: `reason` `avoiding_task`, `day` today, `occurred_at` now, `note` null | browser | ✅ auto: digit and Enter saved one entry (avoiding_task, today, now, note null), focus back on the button, "lapse logged" |
| 2 | A lapse for an earlier day, with no time | Open the dialog, press `1`, Tab into the date field and type an earlier date. Press Enter. Read back | The new entry has that `day` and a null `occurred_at` | browser | ✅ auto: entry with day 2026-12-10 and null occurred_at |
| 3 | A lapse for an earlier day, with a time and a note | Open the dialog, press `2`, set an earlier date, a time and the note `invented note`. Press Enter. Read back | The new entry has that `day`, the time (given in UTC) and `invented note` | browser | ✅ auto: entry with day 2026-12-11, occurred_at 2026-12-10T20:30:00Z (09:30 local) and "invented note" |
| 4 | Nothing is saved without a cause | Open the dialog and press Enter. Read back | `Choose a cause.` appears, the dialog stays and no entry is added | browser | ✅ auto: "Choose a cause." shown, dialog stayed, no entry added |
| 5 | Esc and Cancel save nothing | Open the dialog, press `4`, then Esc. Open it again, press `4`, Tab to `cancel` and press Enter. Read back | Both times the dialog closes and focus is on the button. No entry is added. The next opening has nothing chosen | browser | ✅ auto: Esc and cancel both closed with focus on the button, no entry, nothing chosen on reopening |
| 6 | A future day or a mistyped year is refused | Open the dialog, press `1`, type tomorrow's date and press Enter. Then type the year `0206` and press Enter | The browser says the date is out of range, and nothing is saved | browser | ✅ auto: browser refused 25/12/2026 ("24/12/2026 or earlier") and year 0206 ("01/01/2000 or later"), nothing saved |
| 7 | A refused save keeps what was typed | Open the dialog, press `5`, type the note `invented note`, set the time to one later today and press Enter | The dialog stays with the choice, the time and the note, and says `The lapse wasn't saved. Check the day and time, then try again.` | browser | ✅ auto: 422, dialog kept cause, time and note, with the fixed message |
| 8 | An emptied date with no time means now | Open the dialog, press `1`, Tab into the date field and clear every part with Backspace. Press Enter. Read back | The dialog closes and `lapse logged` shows. The new entry has `day` today and `occurred_at` now | browser | ✅ auto: emptied date saved with day today and occurred_at now |
| 9 | A quick second Enter saves only one lapse | Open the dialog, press `6`, then press Enter twice quickly. If the dialog is open again afterwards, press Esc. Read back | Exactly one new entry, with `reason` `forgot_rule` | browser | ✅ auto: one POST and one forgot_rule entry from two quick Enters |
| 10 | A save with MILES stopped keeps what was typed, and a retry works | Open the dialog, press `4` and type the note `invented retry`. Stop the app with Ctrl+C and press Enter in the dialog. Start the app again with only the `MILES_DB_PATH=...` line (not the `rm` line), wait until it answers, and press Enter in the dialog again. Read back | After the first Enter the dialog stays with the choice and the note, and shows `The lapse wasn't saved. Check the day and time, then try again.` After the second it closes and `lapse logged` shows. Exactly one new entry has the note `invented retry` | browser | ✅ auto: stopped app gave the message and kept the input; after restart, Enter saved exactly one "invented retry" |
| 11 | The browser's console shows nothing about an entry | Open the developer tools' Console and clear it. Log a lapse with `2` and the note `invented marker`. Then open the dialog, press `2`, type the same note, set a time later today and press Enter | No line contains `low_mood` or `invented marker`. For the refused save the browser may add its own line with only the address and the status 422 | browser | ✅ auto: no app console lines for the saved or refused lapse (capture confirmed with a probe line) |
| 12 | The dialog fits the smallest window | Set the window to 800 x 600 and open the dialog | The whole dialog shows, with nothing cut off and no sideways scrolling | browser | 👤 could not resize the browser window (stayed 1550x926) |
| 13 | The dialog and the header button look right | At 1280 x 800 and 800 x 600, open the dialog, choose a cause, and look at the header before and after a save | The owner is happy with the look; the intended style is under "Dialog", "Fields" and "Header button" in `docs/design.md` | human | 👤 human |
| 14 | The dialog's keys don't answer a reason prompt behind it | Load Home afresh and run the script under "Setup" in [`reason-prompt.md`](../manual-tests/reason-prompt.md) in the browser console. Open the Network panel, run `ask(7)`, and within 30 seconds: click `log a lapse`, press `2`, then Esc | `2` chooses `2 low mood` in the dialog. Esc closes only the dialog, and the "Why?" strip is still at the bottom. No request goes to `/api/activity/7/reason` | browser | ✅ auto: 2 chose low mood, Esc closed only the dialog, "Why?" strip stayed, no /reason request |
| 15 | The automated cases pass, also those the merge touched | `npm --prefix frontend run test -- LapseLog ReasonPrompt CalendarControls` | Every test passes | cli | ✅ auto: 3 test files, 97 tests passed |

### Verification run
- Commit: d646f9a · Date: 2026-12-24 · Result: PARTIAL
- ✅ 13 · ❌ 0 · 👤 2 (of which 1 was an automatable row that could not run)
- Row 12: the browser window could not be resized to 800 x 600. As a side check only, the dialog in an 800 x 600 frame showed whole with no sideways scrolling; in a 784 x 505 frame it scrolled vertically by 8px.
- No GIFs were recorded, because exporting one downloads a file in the browser.

## 8. Ready to merge?

Yes, once the pending rows in §7 pass; none has been run on `193164c` yet. No further changes are needed. An optional follow-up is to ignore a held Enter in the dialog (§4).
