# PR #342: Feedback notes in MILES that become GitHub issues

Issue #329. Plan: `plan/issue-329-feedback-notes.md`.

## 1. Criticality
Criticality: high
Rated: 522eecd835c697e14ac29a457c902905ae8551b6

- Technical risk: high. MILES publishes your words for the first time: it creates issues in a public repository through your own GitHub sign-in. If it sent the wrong text, sent a note you meant to cancel, or made duplicates, reverting the PR wouldn't put things right. The text may already have been read, copied or emailed to watchers, and each issue would need removing by hand on GitHub. What limits this: only the note, the section's id and the date are sent, always to `Archerenno/MILES`, and only after you press send in a dialog that says it is public (§3.1, §4.1, §4.2). A smaller risk is a database that already ran an older version of this branch, which can be repaired without losing data (§5 item 1).
- Design decisions: med. It adds a new way to act (a dialog, with a page of past notes behind it) beside the core parts of MILES and changes none of them (§3.1, §3.2).
- Considered higher: critical, because a mistake could expose private text for good. It didn't apply: nothing goes out without a deliberate press, and the sending code is given only the note, the section and the date. A solo project's highest rating is high in any case. A high design rating was also considered, because publishing is a new kind of action, but feedback isn't a core part of how MILES works.
- Criteria resting only on testing-table rows: 2 (getting back to where you were. The browser returns focus by itself when a dialog closes, and the automated tests use a stand-in for that)
- Before the change: high. It didn't move: the change fixes where typed text goes and merges `main`, and one real note has now been sent successfully, but a wrongly published note still couldn't be taken back.

## 2. What was built

**What you asked for now.** You asked for this PR to be updated: merge `main` again, fix the conflicts, look into testing row 14, and review the result. `main` is merged, with both sides kept in every conflict. Row 14 had failed once on your laptop: text typed straight after `Alt F` never reached the box. Looking into it found a real fault, which is fixed (§4.10). It matches what was seen on the laptop, but nothing proves it was the same event. Nothing else about feedback changed.

### 2.1 Writing a note without leaving what you're doing
Noticing a problem in MILES used to mean opening a Claude Code session to get it recorded. Now `Alt F` works on every screen, also while typing, and the box takes what you type straight away (§4.10). "Send feedback" is in the command palette too. A dialog opens with one text box and says the result will be a public issue. The first line becomes the title and the rest the body. `Ctrl Enter` sends and `Esc` cancels, also while the note is still being saved (§3.4). Afterwards the dialog shows the issue's number as a link, and closing it puts the cursor back where it was. The code is in `frontend/src/feedback/FeedbackDialog.tsx`.

### 2.2 Never losing a note
Saving and sending are two separate requests, so the note is in the local database before anything goes out. If sending fails, the dialog says why in plain words (for example, that `gh` isn't signed in) and offers "send again". If even the save fails, the text is kept and comes back when the dialog is next opened. The kept text is forgotten once it is saved, once the dialog is closed with its box cleared, or when MILES is reloaded. §5 items 5 and 6 are gaps in this.

### 2.3 Turning a note into one issue
MILES runs the GitHub CLI (`gh`), so it holds no GitHub token of its own. It makes sure the `feedback` label exists, then creates the issue with the note, the section that was open and the date. It adds no `status:brief` label, so nothing starts building from a note by itself. The hard case is a reply that gets lost after GitHub has made the issue; §4.1 explains how a second one is avoided.

### 2.4 Looking back at past notes
A note that couldn't be sent needs somewhere to be sent from later. A page at `/feedback` lists every note, newest first, with its text, when it was written, and either a link to its issue or "not sent", with the reason if there is one, and a "send" button (`frontend/src/feedback/Feedback.tsx`). When a note is sent from here, its button is replaced by the issue link, and focus moves to that link if it was still on the button. If you moved it elsewhere, it stays there. §5 item 3 is a rare gap in this. The page is in neither the navigation nor the command palette: the way there is the "Past notes" link in the dialog (`Alt F`, Tab to the link, Enter). Following the link keeps anything already typed. The link is hidden while a note is being saved or sent, so it can't close the dialog midway. In the code, the page is an ordinary section entry marked `unlisted`.

### 2.5 Keeping tests away from the real GitHub
A test that ran the real `gh` could publish something. The tests run a stand-in program (`tests/fake_gh.py`) instead, the test setup points the default command at a program that doesn't exist, and `npm run fake-claude`, `npm run fake-calendar` and `npm run real-claude` use the stand-in too. `real-claude` came from `main` later and at first ran the real `gh`, so a note sent there would have become a real issue. That is fixed and has a test. `miles` and `miles serve` do run the real `gh`, also on a temporary database.

### 2.6 Compared with the plan
Built as the revised plan says. The one addition is the fix for text typed straight after `Alt F` (§4.10), which the plan doesn't mention but its first criterion needs. The issue asked for a Feedback section; your later request to take feedback out of the navigation overrides that part, and the plan records it as criteria 12 and 13. You then asked for two bugs to be fixed before merging: a late `Esc` (§3.4) and focus after sending from past notes (§2.4). The guard against held keys follows a rule that came from `main` (§4.8).

There were twelve review rounds. Eight approved: `4ccf523`, `de85e31`, `d21b3c2`, `fc4b24e`, `acd9a9e`, `5dea54c`, `41c4e97` and the latest, `522eecd`, with no required changes. Four declined, and each was fixed:

- `c98014f`: kept text could be published twice, cleared text came back, and `main` conflicted.
- `04c8eb7`: `main` conflicted again.
- `754a091`: one false sentence in this summary.
- `54210e6`: `npm run real-claude` reached the real `gh`, and held keys could publish a note or hide the link.

## 3. Design decisions

- 3.1 **MILES can now publish something.** Before, it only read from outside services and talked to Claude. Now one deliberate action creates public content. The issue chose this, including public issues and the use of `gh`. It touches no core part of MILES, but it is a new kind of action.
- 3.2 **Feedback is there on demand only.** The navigation stays as it was. The owner writes a note with `Alt F` or "send feedback" in the palette, and there is no "go to feedback". The owner chose this, in place of the issue's section. Past notes being one step inside the dialog was the planner's `ASSUMED:`, and the owner has confirmed it. The alternatives were to drop the list, which would leave no way to send a failed note later, or to give it a palette entry, which the owner's request rules out. Notes can't be edited or deleted in MILES (`ASSUMED:`, because neither was asked for).
- 3.3 **Unsent text comes back.** Text left through "Past notes" returns at the next opening, also after `Esc`, just like text that couldn't be saved. If you edit it and press `Esc`, the edits are dropped and the text returns as it was kept. Clearing the box and closing discards it. Text cancelled with `Esc` before any of that, and before `Ctrl Enter`, is simply dropped. Planner's `ASSUMED:`, because losing a note is worse than having to clear one.
- 3.4 **Cancelling during the save means not sending.** If you close the dialog with `Esc` or "Cancel" while the note is still being saved, that press never publishes it. If the save works, the note stays in past notes as "not sent", with "send". Since notes can't be deleted in MILES (§3.2), it stays listed. If the save fails, the text comes back at the next opening (§3.3). Once the send has started it can't be recalled, and the button reads "Close" instead of "Cancel". This was the planner's `ASSUMED:`, because publishing can't be undone, and the owner has confirmed it.
- 3.5 **Keys.** `Alt F` opens the dialog, because a plain letter wouldn't work while typing and `Alt H` already follows this pattern. `Ctrl Enter` sends, because Enter must start a new line. Both are the planner's `ASSUMED:`.
- 3.6 **MILES may read recent issues before trying again.** This happens only for a note MILES has already tried to turn into an issue without getting its number back. Nothing read is shown or stored except the matching number. The match is on exact title and body, so an issue edited on GitHub in between would be created again. The alternative was a hidden id in the issue, which #329 rules out by saying nothing else is added. Planner's `ASSUMED:`.
- 3.7 **Smaller choices**, all the planner's `ASSUMED:`. A note holds at most 10,000 characters. A first line over GitHub's 256 is cut in the title and kept whole in the body. The section is sent as its short id (such as `hours`), and the date is the computer's local day when the note was saved. Saving or sending adds nothing to the activity history, though opening the past notes page is recorded like opening any section.

## 4. Technical notes

- 4.1 **How duplicates are avoided.** A text gets its own token when MILES first tries to save it. The token stays with it if the text is kept for later, so saving it twice stores one note. Changed text gets a new token. Once a text is saved, the kept copy is cleared so it can't be sent again. Only one send runs at a time, and a note already sent is returned as it is. The attempt is recorded before the create call, so MILES knows later that an issue may exist and looks for it first. If the lookup itself fails, nothing is created. This holds within one running MILES; two copies sending the same note at once could make two issues. If this protection failed, you'd find the same note twice in the public repository. The lookup has only run against the fake `gh` (§5 item 2).
- 4.2 **The text never reaches a command line.** `gh` gets a fixed list of arguments with no shell, and the note as data on its standard input. If this were wrong, odd characters in a note could run a command, or other programs could see the text.
- 4.3 **What `gh` says is thrown away.** From a success MILES keeps only the issue's number, and any failure becomes one of six fixed reasons. An unusual failure therefore shows as a general "gh failed", with the advice to run `gh auth status`.
- 4.4 **Waiting.** Each `gh` call may take up to 30 seconds, and a send makes one to three: two the first time, and up to three when it has to look for an earlier issue first. So with a very poor connection the dialog can say "Sending…" for over a minute.
- 4.5 **GitHub's own formatting applies.** An `@name` in a note notifies that person, and `#12` links to that issue, as with any issue. MILES doesn't change the text.
- 4.6 **Storage.** One new table, `feedback_note`, with its own migration (`e5f86ff8fbdb`), which changes no existing table. It follows `c67db60c36c0`, still `main`'s newest: the two later merges of `main` brought no migration. A database from `main` gets the table at the next start, after MILES copies the file. A database that has run this branch before is different (§5 item 1). Undoing the migration deletes the local notes, but not the issues. Reverting the PR without undoing it first stops MILES from starting, because older code refuses a database it doesn't know (`docs/TODO.md` has the general rule).
- 4.7 **No new dependency or setting.** `gh` must be installed and signed in on the computer that runs MILES, which will matter for the always-on box (ML-15).
- 4.8 **Held keys.** A key held down repeats, and closing a dialog moves focus to whatever had it before. So `Enter` held on "Cancel" could press "send" on an old note in the page underneath and publish it. Now the whole list of past notes ignores an `Enter` that is still held, using `main`'s shared `useHeldKeyGuard`. That also covers the issue link, which gets focus after a send: `Enter` held on "send" can't go on to open the issue. For the link this is only a safeguard, because Chromium 159 doesn't repeat clicks on a link for a held key, and no extra tabs opened there before the change either. So row 21 passes in Chromium even without the guard, and the automated test is what protects it. A held `Ctrl Enter` sends once and leaves the dialog open, so the issue's link is seen. `Enter` held on "send feedback" in the palette types no blank lines.
- 4.9 **The dialog has its own code.** `main` now has a shared dialog (`frontend/src/ui/Dialog.tsx`), which this one doesn't use. A later fix to the shared one won't reach it.
- 4.10 **Text typed straight after `Alt F`.** The key asks for the dialog through an event in the page, and React drew the dialog a moment later. Anything already typed by then went to whatever had focus before, such as Chat's message box, and the feedback box stayed empty. Now the box is drawn and focused before the next key is handled (`flushSync` in `show`, `FeedbackDialog.tsx`), and an automated test protects that. The builder's hard tries in Chromium (a slowed processor, or keys sent without waiting) kept all the text in 77 of 144 before and in all 144 after. The reviewer's own tries went from 1 of 24 to 24 of 24. The lapse dialog has the same fault with a number typed straight after `L`. It is outside this issue, so it is only recorded in `docs/TODO.md`.

## 5. Check before merging

1. **Did this branch ever run on your real `private/miles.db`?** You believe you only ran the real MILES from `main`. There is a simple way to be sure.
   - **The test:** before merging, start MILES from `main` on your real data, as you normally do. If it starts, this branch never ran on that database and no repair is needed. If the branch did run on it, `main` refuses to start and says `Can't locate revision identified by 'e5f86ff8fbdb'`. This was confirmed on a made-up database. It only works until this PR merges, because `main` then knows that revision.
   - **Why it matters:** this PR's migration kept its id while it was moved behind newer ones from `main`. A database that ran an older version of the branch counts as up to date and never gets what `main` added in between. At first you'd notice nothing, because `/api/health` still says `ok`. Then Chat fails as soon as it reads or stores a message, because the column `message.skipped_files` is missing. The `system_change` table is missing too, and on the oldest such databases so are all the task and checklist tables.
   - **Who is affected:** only databases this branch was started on before its merge of 2026-12-31 (`fca9d4e`). Throwaway test databases can just be deleted.
   - **Repair, only if `main` refuses to start. It keeps the notes.** Close MILES, and work on a copy or after a backup. From this branch, with `MILES_DB_PATH` set to that database, run `npm run alembic -- check` first. If it says `No new upgrade operations detected`, nothing is missing. Otherwise run:

     ```bash
     npm run alembic -- stamp eefb818b2246
     npm run alembic -- upgrade c67db60c36c0
     npm run alembic -- stamp e5f86ff8fbdb
     npm run alembic -- check
     ```

     The last command must say `No new upgrade operations detected`. **If the database has no `task` table, use `5a33d614a692` in the first command instead.** That is the case if the branch first ran on it before 2026-12-27, when its migration still followed that older one. Both versions were tried for an earlier version of this summary, on made-up databases with one note, and the migrations haven't changed since: each ended with the same tables as a new database, and the note was kept.
2. **The lookup after a lost reply hasn't met the real GitHub.** Creating a real issue has worked once: on 2027-01-02 Verify sent one note through the real `gh` and got issue #504, with only the `feedback` label, now closed. The code that saves and sends notes hasn't changed since. But finding an earlier issue before trying again has only run against the fake `gh`. If it failed to match, a second public issue would be made. That needs a lost reply first, so it should be rare.
3. **A list reload can overlap a send from the past notes page.** Saving or sending a note in the dialog reloads the list behind it. If that happens while a note is being sent from the page, two things can go wrong. If the reload shows the note as sent first, its button is gone before focus can move to the link, so focus is lost. If an older reload answer arrives last, the row reads "not sent" until the list next loads. Sending it again then returns the same issue, so there is no duplicate. The reviewer found this by reading the code; it hasn't been reproduced.
4. **An old reason can stay on screen.** If sending again from the dialog fails with a 500 after an earlier failure, the dialog shows the earlier reason.
5. **An older save that fails late replaces newer kept text.** It takes sending a note, pressing `Esc` before the save answers, typing something new, and following "Past notes". If the first save then fails, the newer text is lost.
6. **`Esc` drops edits to text that came back** (§3.3). This includes text edited after a failed save, although the dialog says "It's kept here": only the version MILES tried to save is kept. You may prefer that the edits are kept too.
7. **A second issue is possible after an edit on GitHub** between a lost reply and the next try (§3.6).
8. **You haven't judged the look** of the dialog and the past notes page (row 11).
9. **The dialog doesn't use the shared one** (§4.9).
10. **PR #406 also adds a migration on the same parent.** Whichever of the two merges second must first move its migration behind the other's, or MILES won't start. If that is this PR, any database that ran this version would then need the same kind of repair as in item 1.
11. **This version hasn't been through Verify.** It was skipped here and is due next on the laptop. The last run there, on `45c2417` (2027-01-02), had 20 passes and no failures, but it was before the fix in §4.10 and the latest merges of `main`. It doesn't count for this version, so every row in §7 is reset. It couldn't run rows 19, 20 and 21, because Claude in Chrome can't hold a key down and Playwright isn't installed there, so those may be left over again. Automated tests cover all three. Row 19 matters most, because it guards against publishing an old note by accident.
12. **Some updated testing rows may not have been run as written.** An earlier merge changed revision ids, table names and counts in many older rows of `docs/TESTING_AND_EVALUATION.md`. No run is recorded for section 37 row 5, which needs Windows, the desktop window row, or the browser rows that show the database revision on Home. A mistake there would mislead a tester and not affect MILES.

Items 1 to 10 are in `docs/TODO.md`.

## 6. Docs updated

- `README.md`: says that a sent feedback note is public.
- `docs/architecture.md`: the new package, table and routes, `unlisted` pages, the connection to GitHub, why a note makes at most one issue, and that cancelling during the save sends nothing.
- `docs/conventions/backend.md`: how to handle a note's text and `gh`, and the fourth test-only argument of `create_app`.
- `docs/TESTING_AND_EVALUATION.md`: use a fake backend to send a note, except for the one real issue row O1 may make, and the `--gh` option of `fake-claude`. The older rows that name the newest database revision, list or count the tables, or undo a migration now expect `e5f86ff8fbdb` and `feedback_note`.
- `docs/manual-tests/focus-timer-tables.md`: the row that names the newest revision expects `e5f86ff8fbdb`.
- `docs/manual-tests/command-palette.md`: rows 2 and 8 list "send feedback".
- `docs/manual-tests/feedback-notes.md`: new, with rows 1 to 22 and row O1. New in this update: row 22, for typing straight after `Alt F`, and a note that O1 has passed once.
- `docs/TODO.md`: a "Feedback notes (#329)" section with the open follow-ups and the database repair. New in this update: the simple test for your real database, the real lookup in place of "Send one real note", the lapse dialog's lost number (§4.10), and the migration clash, which now names only PR #406.

## 7. Manual testing for this branch

Follow the setup in `docs/manual-tests/feedback-notes.md` first. **Except for row O1, never send a test note through `miles` or `miles serve`:** they run the real `gh`. For O1, write exactly the text in the row and send no other note. If the send fails, use `send again` on the same note. O1 doesn't block merging and needn't be repeated, because the code that runs `gh` hasn't changed since it passed (§5 item 2).

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Automated tests | `uv run pytest -q tests/test_api_feedback.py tests/test_feedback_imports.py` and `npm --prefix frontend test -- feedback` | Both end with everything passed | cli | pending |
| 2 | Send by keyboard while typing | Open `/chat`, click into the message box, press `Alt+F`, type `Lamp flickers`, Enter, `Twice today`, then `Ctrl+Enter`. Then press Enter | A dialog says the issue is public and focus is in its text box. After sending it shows `Sent as issue #101` as a link, with focus on `close`. Enter closes it and the cursor is back in the message box | browser | pending |
| 3 | Cancel sends nothing | Press `Alt+F`, type `never mind`, press `Esc`, then press `Alt+F`, Tab to `Past notes` and press Enter | The dialog closes. `never mind` isn't listed | browser | pending |
| 4 | From the palette, on every section | On `/`, `/calendar`, `/hours` and `/feedback` press `Ctrl+K`, type `send feedback`, press Enter, then `Esc` | The dialog opens each time, with focus in the text box | browser | pending |
| 5 | The list | After row 2, press `Alt+F`, Tab to `Past notes` and press Enter | `Lamp flickers` with its second line, the time, `sent` and the link `issue #101`, and no `send` button | browser | pending |
| 6 | Signed out: kept, with the reason | Set the mode to `signed-out`. Press `Alt+F`, type `Second note`, `Ctrl+Enter` | `Saved, not sent. gh isn't signed in. Run gh auth login, then send again.` with `send again` focused. `/feedback` lists it first, `not sent` in orange, with `send` | browser | pending |
| 7 | Sending later works | Set the mode to `offline`, press `send` on that note. Then set it to `ok` and press `send` again | First the reason changes to `GitHub couldn't be reached. Check the internet connection.` Then it shows `sent` and `issue #102`. Focus is on the link | browser | pending |
| 8 | A lost reply makes one issue | Set the mode to `lost`, send a new note, then press `send` on it in `/feedback`. Count the issues | First `not sent`. Then `sent`, and the count went up by exactly 1 | browser | pending |
| 9 | `gh` missing | Restart with another folder and `--gh missing`, then send a note | `Saved, not sent. The GitHub CLI (gh) isn't installed, or MILES can't find it.` | browser | pending |
| 10 | Only the note, section and date are sent | `python -c "import json,sys; print(json.load(open(sys.argv[1]))['issues'][0])" "$TEMP/miles-feedback/gh/state.json"` after row 2 | Title `Lamp flickers`, body `Twice today`, a blank line, `Section: chat` and `Date:` with today, and labels `['feedback']` | cli | pending |
| 11 | The look | Open the dialog and, from its `Past notes` link, the past notes page, at 1280 x 800 and 800 x 600 | The owner is happy with both | human | 👤 human |
| 12 | A double press makes one issue | Set the mode to `ok` and count the issues. Press `Alt+F`, type `Pressed twice`, hold `Ctrl` and press Enter twice quickly. Count again | The count went up by exactly 1, and `/feedback` lists `Pressed twice` once | browser | pending |
| 13 | An empty note isn't sent | Press `Alt+F`, type three spaces, press `Ctrl+Enter` | `Write something first.` The dialog stays open, and `/feedback` has no new note | browser | pending |
| 14 | Text that couldn't be saved is kept | With MILES open in the browser, stop the backend with Ctrl+C. Press `Alt+F`, type `Keep me`, press `Ctrl+Enter`, then `Esc`, then `Alt+F` | First `The note wasn't saved. It's kept here: try again.` When the dialog opens again, `Keep me` is still in the box | browser | pending |
| 15 | No link in the navigation | Open `/`, `/chat` and `/feedback` | The navigation reads `home`, `chat`, `calendar`, `hours`, `systems` on each. On `/feedback` the heading is `Feedback` and none of the five is marked current | browser | pending |
| 16 | Past notes keeps the typed text | Set the mode to `ok`. On `/`, press `Alt+F`, type `Half a thought`, Tab to `Past notes`, press Enter, then press `Alt+F`. Delete all the text, press `Esc`, then `Alt+F`. Type `Whole thought`, Tab to `Past notes`, press Enter, press `Alt+F`, `Ctrl+Enter`, Enter, then `Alt+F` | The past notes page shows, and `Half a thought` isn't listed. The dialog opens again with `Half a thought` still in the box. After deleting it and `Esc`, the box is empty. `Whole thought` comes back, is sent, and the box is empty at the next opening | browser | pending |
| 17 | `Esc` drops edits to text that came back | Press `Alt+F`, type `First version`, Tab to `Past notes`, press Enter, then press `Alt+F`. Type ` edited`, press `Esc`, then `Alt+F` | The box holds `First version`, without ` edited` | browser | pending |
| 18 | `Esc` during the save sends nothing | Set the mode to `ok` and count the issues. Open `/`. To make every reply 5 seconds late, run `const f = window.fetch; window.fetch = async (...a) => { const r = await f(...a); await new Promise((d) => setTimeout(d, 5000)); return r; };` in the browser's console, then click an empty part of the page. Press `Alt+F`, type `Never mind this`, press `Ctrl+Enter`, then `Esc` at once. Wait 10 seconds, load `/feedback` from the address bar, which ends the delay, and count again | The button reads `cancel` until the dialog closes. `Never mind this` is listed `not sent`, with `send`, and the count is unchanged | browser | pending |
| 19 | A held Enter on `Cancel` publishes nothing | Set the mode to `signed-out`, send a note `Old note`, close the dialog, then set the mode to `ok` and count the issues. On `/feedback`, Tab to that note's `send`, press `Alt+F`, type `x`, Tab to `cancel`, then hold Enter for about two seconds. Count again | The dialog closes and focus is back on `send`. `Old note` is still `not sent` and the count is unchanged. A new press of Enter then sends it | browser | pending |
| 20 | A held `Ctrl+Enter` leaves the link in view | Set the mode to `ok`. Press `Alt+F`, type `Held key`, then hold `Ctrl+Enter` for about two seconds | The dialog stays open with `Sent as issue #` and the number as a link. A new press of Enter then closes it | browser | pending |
| 21 | A held Enter on `send` opens no link | Set the mode to `signed-out`, send a note `Unsent note`, close the dialog, then set the mode to `ok`. On `/feedback`, Tab to that note's `send` and hold Enter for about two seconds. Then press Enter once, and close the tab it opens | The note shows `sent`, with focus on its `issue #` link, and holding opens no tab. The new press opens one | browser | pending |
| 22 | Text typed straight after `Alt+F` goes in the box | Load `/chat` and leave the message box empty. Run this in the page, for example in the console: `document.querySelector("textarea").focus(); document.activeElement.dispatchEvent(new KeyboardEvent("keydown", { key: "f", code: "KeyF", altKey: true, bubbles: true, cancelable: true })); document.execCommand("insertText", false, "Typed at once");`. It presses `Alt+F` in the message box and types with no wait between them. Then press `Esc` | The dialog opens with `Typed at once` in its box. After `Esc`, Chat's message box is empty | browser | pending |
| O1 | One real note becomes one issue | Stop any fake backend and run `npm run build`. Start `miles serve` on a temporary database with the command in "Local verification setup" (the owner can use their own MILES instead) and open `http://127.0.0.1:8775`. Press `Alt+F`, type `Test note from MILES` and press `Ctrl+Enter`. Read the issue with `gh api repos/Archerenno/MILES/issues/NUMBER`, using the number shown. Then close it with `gh api --method PATCH repos/Archerenno/MILES/issues/NUMBER -f state=closed` | The dialog shows `Sent as issue #` and the number as a link. The issue has the title `Test note from MILES`, the label `feedback`, no `status:` label, and a body with only the section and the date. Exactly one new issue was made, and it is closed at the end | browser | pending |
| P2 | The palette lists everything, with shortcuts | Open `/` and press Ctrl+K | Thirteen rows in this order: `go to home`, `go to chat`, `go to calendar`, `go to hours` with `Alt H`, `go to systems`, `log a lapse` with `L`, `start or resume the timer` with `Alt S`, `pause the timer for a need` with `Alt N`, `pause the timer off task` with `Alt O`, `stop the timer` with `Alt X`, `close the timer warning` with `Alt W`, `send feedback` with `Alt F`, `show keyboard shortcuts` with `?`. There is no `go to feedback`. The first is outlined | browser | pending |
| P8 | Shortcut help | Open `/` and press `?`. Press Esc. Press `?` again and activate `close` | A dialog headed `Keyboard shortcuts` lists `go to hours` `Alt H`, `log a lapse` `L`, `start or resume the timer` `Alt S`, `pause the timer for a need` `Alt N`, `pause the timer off task` `Alt O`, `stop the timer` `Alt X`, `close the timer warning` `Alt W`, `send feedback` `Alt F`, `open the command palette` `Ctrl K` and `show keyboard shortcuts` `?`. Esc and `close` both close it | browser | pending |

Rows P2 and P8 are rows 2 and 8 of `docs/manual-tests/command-palette.md`, which has their setup.

Row 22's script was tried for this summary in Chromium, 8 times on each version: on the old dialog the text always landed in Chat's message box, and on this version always in the feedback box.

### Verification run
- Skipped (--skip-verify)

## 8. Ready to merge?

Not yet. Three things come first: Verify on the laptop, the simple test of your real database in §5 item 1, and your formal review, which a high rating needs. No code change is required or suggested before merging, unless PR #406 merges first (§5 item 10). The gaps in §5 items 2 to 7, 9 and 12 can wait as follow-ups: none of them publishes a note you cancelled, and only items 2 and 7 could make a second issue.

Row 2 is unchecked on this version, and it matters: it is the only real-browser check that closing the dialog puts you back where you were. If Verify can't run it, run it yourself before merging.

## Cloud handoff
Issue: #329
PR: #342
Branch: feat/issue-329-feedback-notes
Base: main
Plan: plan/issue-329-feedback-notes.md
Reviewed: 522eecd835c697e14ac29a457c902905ae8551b6
Needs Verify: none
