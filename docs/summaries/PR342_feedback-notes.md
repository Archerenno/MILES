# PR #342: Feedback notes in MILES that become GitHub issues

Issue #329. Plan: `plan/issue-329-feedback-notes.md`.

## 1. Criticality
Criticality: high
Rated: 41c4e97f18bc81f9ffad4d744ec76110c83b1143

- Technical risk: high. This is the first feature that publishes the owner's words. It creates issues in a public repository through the owner's own GitHub sign-in. If it sent the wrong text, sent a note the owner meant to cancel, or made duplicates, reverting the PR wouldn't put things right: the text may already have been read, copied or emailed to watchers, and each issue would need removing by hand on GitHub. A smaller risk is a database that has already run this branch: it can miss `main`'s newer tables without MILES noticing (§5 item 1). That can be repaired without losing data.
- Design decisions: med. It adds a new way to act (a dialog, with a page of past notes behind it) beside the core parts of MILES and changes none of them (§3.1, §3.2).
- Considered higher: critical, because a mistake could expose private text for good. It didn't apply: text goes out only after the owner presses send in a dialog that says it is public, and the sending code is given only the note, the section and the date. A solo project's highest rating is high in any case.
- Criteria resting only on testing-table rows: 2 (getting back to where you were. The browser returns focus by itself when a dialog closes, and the automated tests use a stand-in for that)

### 1.1 Formal review checklist

**Question to answer before merging: has this branch ever been started on your real `private/miles.db`?** If not, there is nothing to do. If it has, or you aren't sure, follow §5 item 1 first. Otherwise Chat can stop working on that database while MILES still reports that all is well.

Irreversible risks to check:

1. **Only the note leaves.** `compose` in `src/miles/feedback/notes.py` builds the whole title and body. Confirm it uses only the text, the section's id and the date.
2. **It goes only to the right place.** `REPOSITORY` in `src/miles/feedback/github.py` is fixed to `Archerenno/MILES`.
3. **One note, one issue.** Read `send_note` in `notes.py`: one send at a time, the attempt recorded before the create call, and the lookup before any second create call (§4.1).
4. **Cancelling works until the send starts.** Read `send` in `frontend/src/feedback/FeedbackDialog.tsx`: after the save it checks that the dialog is still open, and only then asks for the send.
5. **Nothing private in logs.** Read `_api` in `github.py` and `_guarded` in `src/miles/api/feedback.py`: what `gh` prints is dropped, and only an error's class name is logged.
6. **A held key publishes nothing by accident.** Read `guardList` in `frontend/src/feedback/Feedback.tsx`, which is on the whole list of notes, and `onKeyDown` in `FeedbackDialog.tsx` (§4.8).

Decisions to confirm:

- Text left through "Past notes" comes back at the next opening, but `Esc` drops any edits then made to it (§3.3).
- The shortcuts (§3.5) and the lookup's limit (§3.6).

You already confirmed two others on the issue (2026-12-27): a note cancelled during its save stays in MILES, unsent (§3.4), and past notes are reached through the link in the dialog (§3.2).

Rows to run yourself: 11, which only you can judge, and 8, 12, 18 and 19 with the fake `gh`, which cover duplicates and accidental sends. Row 19 matters most, because Verify on the laptop couldn't hold a key down. Run row 2 too unless Verify has passed it on this version: it is the only real check that you get back to where you were. Run O1 only if Verify hasn't. O1 doesn't block merging.

## 2. What was built

### 2.1 Writing a note without leaving what you're doing
Noticing a problem in MILES used to mean opening a Claude Code session to get it recorded. Now `Alt F` works on every screen, also while typing, and "send feedback" is in the command palette. A dialog opens with one text box and says the result will be a public issue. The first line becomes the title and the rest the body. `Ctrl Enter` sends and `Esc` cancels, also while the note is still being saved (§3.4). Afterwards the dialog shows the issue's number as a link, and closing it puts the cursor back where it was. The code is in `frontend/src/feedback/FeedbackDialog.tsx`.

### 2.2 Never losing a note
Saving and sending are two separate requests, so the note is in the local database before anything goes out. If sending fails, the dialog says why in plain words (for example, that `gh` isn't signed in) and offers "send again". If even the save fails, the text is kept and comes back when the dialog is next opened. The kept text is forgotten once it is saved, once the dialog is closed with its box cleared, or when MILES is reloaded. §5 items 4 and 5 are gaps in this.

### 2.3 Turning a note into one issue
MILES runs the GitHub CLI (`gh`), so it holds no GitHub token of its own. It makes sure the `feedback` label exists, then creates the issue with the note, the section that was open and the date. It adds no `status:brief` label, so nothing starts building from a note by itself. The hard case is a reply that gets lost after GitHub has made the issue; §4.1 explains how a second one is avoided.

### 2.4 Looking back at past notes
A note that couldn't be sent needs somewhere to be sent from later. A page at `/feedback` lists every note, newest first, with its text, when it was written, and either a link to its issue or "not sent", with the reason if there is one, and a "send" button (`frontend/src/feedback/Feedback.tsx`). When a note is sent from here, its button is replaced by the issue link, and focus moves to that link if it was still on the button. If you moved it elsewhere, it stays there. §5 item 2 is a rare gap in this. The page is in neither the navigation nor the command palette: the way there is the "Past notes" link in the dialog (`Alt F`, Tab to the link, Enter). Following the link keeps anything already typed. The link is hidden while a note is being saved or sent, so it can't close the dialog midway. In the code, the page is an ordinary section entry marked `unlisted`.

### 2.5 Keeping tests away from the real GitHub
A test that ran the real `gh` could publish something. The tests run a stand-in program (`tests/fake_gh.py`) instead, the test setup points the default command at a program that doesn't exist, and `npm run fake-claude`, `npm run fake-calendar` and `npm run real-claude` use the stand-in too. `real-claude` came from `main` later and at first ran the real `gh`, so a note sent there would have become a real issue. That is fixed and has a test. `miles` and `miles serve` do run the real `gh`, also on a temporary database.

### 2.6 Compared with the plan
Built as the revised plan says, with no divergence. The issue asked for a Feedback section; the owner's later request to take feedback out of the navigation overrides that part, and the plan records it as criteria 12 and 13. The owner then asked for two bugs to be fixed before merging: a late `Esc` (§3.4) and focus after sending from past notes (§2.4). Since then `main` has been merged in several more times, keeping both sides, and its new rule for held keys is followed here (§4.8). At the owner's request, the held-key guard moved from each "send" button to the whole list of notes. The latest merge changed no feedback code. It moved this PR's migration behind `main`'s newest one (§4.6) and brought the older testing rows into line (§6).

There were eleven review rounds:

| Commit | Result | Why |
|---|---|---|
| `4ccf523` | Approved | First version |
| `c98014f` | Declined | Kept text could be published twice, cleared text came back, `main` conflicted |
| `de85e31` | Approved | Fixed |
| `04c8eb7` | Declined | `main` conflicted again |
| `754a091` | Declined | One false sentence in this summary |
| `d21b3c2` | Approved | Corrected |
| `fc4b24e` | Approved | The two bug fixes |
| `54210e6` | Declined | `real-claude` reached the real `gh`, and held keys could publish a note or hide the link |
| `acd9a9e` | Approved | Fixed |
| `5dea54c` | Approved | The guard on the list and the testing rows |
| `41c4e97` | Approved | `main` merged, the migration moved, testing rows corrected |

## 3. Design decisions

- 3.1 **MILES can now publish something.** Before, it only read from outside services and talked to Claude. Now one deliberate action creates public content. The issue chose this, including public issues and the use of `gh`. It touches no core part of MILES, but it is a new kind of action.
- 3.2 **Feedback is there on demand only.** The navigation stays as it was. The owner writes a note with `Alt F` or "send feedback" in the palette, and there is no "go to feedback". The owner chose this, in place of the issue's section. Past notes being one step inside the dialog was the planner's `ASSUMED:`, and the owner has confirmed it. The alternatives were to drop the list, which would leave no way to send a failed note later, or to give it a palette entry, which the owner's request rules out. Notes can't be edited or deleted in MILES (`ASSUMED:`, because neither was asked for).
- 3.3 **Unsent text comes back.** Text left through "Past notes" returns at the next opening, also after `Esc`, just like text that couldn't be saved. If you edit it and press `Esc`, the edits are dropped and the text returns as it was kept. Clearing the box and closing discards it. Text cancelled with `Esc` before any of that, and before `Ctrl Enter`, is simply dropped. Planner's `ASSUMED:`, because losing a note is worse than having to clear one.
- 3.4 **Cancelling during the save means not sending.** If you close the dialog with `Esc` or "Cancel" while the note is still being saved, that press never publishes it. If the save works, the note stays in past notes as "not sent", with "send". Since notes can't be deleted in MILES (§3.2), it stays listed. If the save fails, the text comes back at the next opening (§3.3). Once the send has started it can't be recalled, and the button reads "Close" instead of "Cancel". This was the planner's `ASSUMED:`, because publishing can't be undone, and the owner has confirmed it.
- 3.5 **Keys.** `Alt F` opens the dialog, because a plain letter wouldn't work while typing and `Alt H` already follows this pattern. `Ctrl Enter` sends, because Enter must start a new line. Both are the planner's `ASSUMED:`.
- 3.6 **MILES may read recent issues before trying again.** This happens only for a note MILES has already tried to turn into an issue without getting its number back. Nothing read is shown or stored except the matching number. The match is on exact title and body, so an issue edited on GitHub in between would be created again. The alternative was a hidden id in the issue, which #329 rules out by saying nothing else is added. Planner's `ASSUMED:`.
- 3.7 **Smaller choices**, all the planner's `ASSUMED:`. A note holds at most 10,000 characters. A first line over GitHub's 256 is cut in the title and kept whole in the body. The section is sent as its short id (such as `hours`), and the date is the computer's local day when the note was saved. Saving or sending adds nothing to the activity history, though opening the past notes page is recorded like opening any section.

## 4. Technical notes

- 4.1 **How duplicates are avoided.** A text gets its own token when MILES first tries to save it. The token stays with it if the text is kept for later, so saving it twice stores one note. Changed text gets a new token. Once a text is saved, the kept copy is cleared so it can't be sent again. Only one send runs at a time, and a note already sent is returned as it is. The attempt is recorded before the create call, so MILES knows later that an issue may exist and looks for it first. If the lookup itself fails, nothing is created. This holds within one running MILES; two copies sending the same note at once could make two issues.
- 4.2 **The text never reaches a command line.** `gh` gets a fixed list of arguments with no shell, and the note as data on its standard input. If this were wrong, odd characters in a note could run a command, or other programs could see the text.
- 4.3 **What `gh` says is thrown away.** From a success MILES keeps only the issue's number, and any failure becomes one of six fixed reasons. An unusual failure therefore shows as a general "gh failed", with the advice to run `gh auth status`.
- 4.4 **Waiting.** Each `gh` call may take up to 30 seconds, and a send makes one to three: two the first time, and up to three when it has to look for an earlier issue first. So with a very poor connection the dialog can say "Sending…" for over a minute.
- 4.5 **GitHub's own formatting applies.** An `@name` in a note notifies that person, and `#12` links to that issue, as with any issue. MILES doesn't change the text.
- 4.6 **Storage.** One new table, `feedback_note`, with its own migration (`e5f86ff8fbdb`), which changes no existing table. It now follows `c67db60c36c0`, `main`'s newest. A database from `main` gets the table at the next start, after MILES copies the file. A database that has run this branch before is different (§5 item 1). Undoing the migration deletes the local notes, but not the issues. Reverting the PR without undoing it first stops MILES from starting, because older code refuses a database it doesn't know (`docs/TODO.md` has the general rule).
- 4.7 **No new dependency or setting.** `gh` must be installed and signed in on the computer that runs MILES, which will matter for the always-on box (ML-15).
- 4.8 **Held keys.** A key held down repeats, and closing a dialog moves focus to whatever had it before. So `Enter` held on "Cancel" could press "send" on an old note in the page underneath and publish it. Now the whole list of past notes ignores an `Enter` that is still held, using `main`'s shared `useHeldKeyGuard`. That also covers the issue link, which gets focus after a send: `Enter` held on "send" can't go on to open the issue. For the link this is only a safeguard, because Chromium 159 doesn't repeat clicks on a link for a held key, and no extra tabs opened there before the change either. So row 21 passes in Chromium even without the guard, and the automated test is what protects it. A held `Ctrl Enter` sends once and leaves the dialog open, so the issue's link is seen. `Enter` held on "send feedback" in the palette types no blank lines.
- 4.9 **The dialog has its own code.** `main` now has a shared dialog (`frontend/src/ui/Dialog.tsx`), which this one doesn't use. A later fix to the shared one won't reach it.

## 5. Check before merging

1. **A database that has already run this branch can miss `main`'s newer tables.** MILES records on each database which migration it reached. This PR's migration kept its id while it was moved behind newer ones from `main`, so a database that ran an older version of the branch counts as up to date and never gets what `main` added in between.
   - **What you'd notice:** at first nothing, because `/api/health` still says `ok`. Then Chat fails as soon as it reads or stores a message, because the column `message.skipped_files` is missing. The `system_change` table is missing too, and on the oldest such databases so are all the task and checklist tables.
   - **Who is affected:** only databases this branch was started on before the latest merge (`fca9d4e`, 2026-12-31). Databases that only ran `main` are fine. Throwaway test databases can just be deleted.
   - **Question for you:** has this branch ever been started on the real `private/miles.db`?
   - **Repair, which keeps the notes.** Close MILES, and work on a copy or after a backup. From this branch, with `MILES_DB_PATH` set to that database, run:

     ```bash
     npm run alembic -- stamp eefb818b2246
     npm run alembic -- upgrade c67db60c36c0
     npm run alembic -- stamp e5f86ff8fbdb
     npm run alembic -- check
     ```

     The last command must say `No new upgrade operations detected`. **If the database has no `task` table, use `5a33d614a692` in the first command instead.** That is the case if the branch first ran on it before 2026-12-27, when its migration still followed that older one. With `eefb818b2246` the task tables would stay missing, and `check` would report them.
   - Both versions were tried for this summary on made-up databases with one note: each ended with the same tables as a new database, and the note was kept.
2. **A list reload can overlap a send from the past notes page.** Saving or sending a note in the dialog reloads the list behind it. If that happens while a note is being sent from the page, two things can go wrong. If the reload shows the note as sent first, its button is gone before focus can move to the link, so focus is lost. If an older reload answer arrives last, the row reads "not sent" until the list next loads. Sending it again then returns the same issue, so there is no duplicate. The reviewer found this by reading the code; it hasn't been reproduced.
3. **An old reason can stay on screen.** If sending again from the dialog fails with a 500 after an earlier failure, the dialog shows the earlier reason.
4. **An older save that fails late replaces newer kept text.** It takes sending a note, pressing `Esc` before the save answers, typing something new, and following "Past notes". If the first save then fails, the newer text is lost.
5. **`Esc` drops edits to text that came back** (§3.3). This includes text edited after a failed save, although the dialog says "It's kept here": only the version MILES tried to save is kept.
6. **A second issue is possible after an edit on GitHub** between a lost reply and the next try (§3.6).
7. **The real `gh` create call is unproven** until row O1 is run, by Verify or by you.
8. **You haven't judged the look** of the dialog and the past notes page (row 11).
9. **The dialog doesn't use the shared one** (§4.9).
10. **PR #406 also adds a migration.** If it merges first, this PR's migration must be moved behind it before merging, or MILES won't start. Any database that ran this version would then need the same kind of repair as in item 1.
11. **This version hasn't been through Verify.** It was skipped here and is due next on the laptop. The last run, on `c7dd307`, had 19 passes, no failures and 5 rows not run. It was before the latest merge of `main` (81 commits), so it doesn't count for this version and every row in §7 is reset. The rows not run were 11 (yours), O1 (left to you), and 19, 20 and 21, because Claude in Chrome can't hold a key down and Playwright isn't installed there. Unless that changes, those three will be left over again. Automated tests cover all three.
12. **Some updated testing rows may not have been run as written.** The latest merge changed revision ids, table names and counts in many older rows of `docs/TESTING_AND_EVALUATION.md`. No run is recorded for section 37 row 5, which needs Windows, the desktop window row, or the browser rows that show the database revision on Home. A mistake there would mislead a tester and not affect MILES.

Items 1 to 10 are in `docs/TODO.md`.

## 6. Docs updated

- `README.md`: says that a sent feedback note is public.
- `docs/architecture.md`: the new package, table and routes, `unlisted` pages, the connection to GitHub, why a note makes at most one issue, and that cancelling during the save sends nothing.
- `docs/conventions/backend.md`: how to handle a note's text and `gh`, and the fourth test-only argument of `create_app`.
- `docs/TESTING_AND_EVALUATION.md`: use a fake backend to send a note, except for the one real issue row O1 may make, and the `--gh` option of `fake-claude`. The older rows that name the newest database revision, list or count the tables, or undo a migration now expect `e5f86ff8fbdb` and `feedback_note`, on top of `main`'s `system_change`.
- `docs/manual-tests/focus-timer-tables.md`: the row that names the newest revision expects `e5f86ff8fbdb`.
- `docs/TODO.md`: a "Feedback notes (#329)" section with the open follow-ups and the database repair in §5 item 1. The entry on undoing a migration says that going back further also deletes the notes, and the entry on clashing migrations now names only PR #406. The existing items on held keys and on dialogs that don't use the shared one now name the list of past notes and the feedback dialog.
- `docs/manual-tests/command-palette.md`: rows 2 and 8 list "send feedback".
- `docs/manual-tests/feedback-notes.md`: new, with rows 1 to 21 and row O1, which Verify may run once a run. Row 18 delays the replies with a line in the console, because Verify couldn't use the browser's throttling.

## 7. Manual testing for this branch

Follow the setup in `docs/manual-tests/feedback-notes.md` first. **Except for row O1, never send a test note through `miles` or `miles serve`:** they run the real `gh`. For O1, write exactly the text in the row and send no other note. If the send fails, use `send again` on the same note.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Automated tests | `uv run pytest -q tests/test_api_feedback.py tests/test_feedback_imports.py` and `npm --prefix frontend test -- feedback` | Both end with everything passed | cli | ✅ auto: pytest 48 passed, vitest 46 passed |
| 2 | Send by keyboard while typing | Open `/chat`, click into the message box, press `Alt+F`, type `Lamp flickers`, Enter, `Twice today`, then `Ctrl+Enter`. Then press Enter | A dialog says the issue is public and focus is in its text box. After sending it shows `Sent as issue #101` as a link, with focus on `close`. Enter closes it and the cursor is back in the message box | browser | ✅ auto: public-issue warning, focus in box; `Sent as issue #101` link with focus on close; Enter put focus back in the message box; 0 console errors |
| 3 | Cancel sends nothing | Press `Alt+F`, type `never mind`, press `Esc`, then press `Alt+F`, Tab to `Past notes` and press Enter | The dialog closes. `never mind` isn't listed | browser | ✅ auto: Esc closed the dialog; past notes didn't list `never mind` |
| 4 | From the palette, on every section | On `/`, `/calendar`, `/hours` and `/feedback` press `Ctrl+K`, type `send feedback`, press Enter, then `Esc` | The dialog opens each time, with focus in the text box | browser | ✅ auto: dialog opened with the empty box focused on all four pages |
| 5 | The list | After row 2, press `Alt+F`, Tab to `Past notes` and press Enter | `Lamp flickers` with its second line, the time, `sent` and the link `issue #101`, and no `send` button | browser | ✅ auto: both lines, time, `sent`, `issue #101` link, no send button |
| 6 | Signed out: kept, with the reason | Set the mode to `signed-out`. Press `Alt+F`, type `Second note`, `Ctrl+Enter` | `Saved, not sent. gh isn't signed in. Run gh auth login, then send again.` with `send again` focused. `/feedback` lists it first, `not sent` in orange, with `send` | browser | ✅ auto: exact message with `send again` focused; listed first, `not sent` in orange, with `send` |
| 7 | Sending later works | Set the mode to `offline`, press `send` on that note. Then set it to `ok` and press `send` again | First the reason changes to `GitHub couldn't be reached. Check the internet connection.` Then it shows `sent` and `issue #102`. Focus is on the link | browser | ✅ auto: offline reason shown, then `sent`, `issue #102`, focus on the link (`send` was clicked) |
| 8 | A lost reply makes one issue | Set the mode to `lost`, send a new note, then press `send` on it in `/feedback`. Count the issues | First `not sent`. Then `sent`, and the count went up by exactly 1 | browser | ✅ auto: `not sent` (gh failed), then `sent` as #103; issue count 2 to 3 |
| 9 | `gh` missing | Restart with another folder and `--gh missing`, then send a note | `Saved, not sent. The GitHub CLI (gh) isn't installed, or MILES can't find it.` | browser | ✅ auto: exact `gh` missing message |
| 10 | Only the note, section and date are sent | `python -c "import json,sys; print(json.load(open(sys.argv[1]))['issues'][0])" "$TEMP/miles-feedback/gh/state.json"` after row 2 | Title `Lamp flickers`, body `Twice today`, a blank line, `Section: chat` and `Date:` with today, and labels `['feedback']` | cli | ✅ auto: title `Lamp flickers`, body `Twice today`, blank line, `Section: chat`, `Date: 2027-01-02`, labels `['feedback']` |
| 11 | The look | Open the dialog and, from its `Past notes` link, the past notes page, at 1280 x 800 and 800 x 600 | The owner is happy with both | human | 👤 human |
| 12 | A double press makes one issue | Set the mode to `ok` and count the issues. Press `Alt+F`, type `Pressed twice`, hold `Ctrl` and press Enter twice quickly. Count again | The count went up by exactly 1, and `/feedback` lists `Pressed twice` once | browser | ✅ auto: count 3 to 4; `Pressed twice` listed once |
| 13 | An empty note isn't sent | Press `Alt+F`, type three spaces, press `Ctrl+Enter` | `Write something first.` The dialog stays open, and `/feedback` has no new note | browser | ✅ auto: `Write something first.`, dialog stayed open, no new note |
| 14 | Text that couldn't be saved is kept | With MILES open in the browser, stop the backend with Ctrl+C. Press `Alt+F`, type `Keep me`, press `Ctrl+Enter`, then `Esc`, then `Alt+F` | First `The note wasn't saved. It's kept here: try again.` When the dialog opens again, `Keep me` is still in the box | browser | ✅ auto: exact not-saved message; `Keep me` still in the box on reopening (see the note below) |
| 15 | No link in the navigation | Open `/`, `/chat` and `/feedback` | The navigation reads `home`, `chat`, `calendar`, `hours`, `systems` on each. On `/feedback` the heading is `Feedback` and none of the five is marked current | browser | ✅ auto: the five links on all three pages; on `/feedback` heading `Feedback` and none current |
| 16 | Past notes keeps the typed text | Set the mode to `ok`. On `/`, press `Alt+F`, type `Half a thought`, Tab to `Past notes`, press Enter, then press `Alt+F`. Delete all the text, press `Esc`, then `Alt+F`. Type `Whole thought`, Tab to `Past notes`, press Enter, press `Alt+F`, `Ctrl+Enter`, Enter, then `Alt+F` | The past notes page shows, and `Half a thought` isn't listed. The dialog opens again with `Half a thought` still in the box. After deleting it and `Esc`, the box is empty. `Whole thought` comes back, is sent, and the box is empty at the next opening | browser | ✅ auto: `Half a thought` came back and was never listed; empty after delete and Esc; `Whole thought` came back, sent as #105, then empty |
| 17 | `Esc` drops edits to text that came back | Press `Alt+F`, type `First version`, Tab to `Past notes`, press Enter, then press `Alt+F`. Type ` edited`, press `Esc`, then `Alt+F` | The box holds `First version`, without ` edited` | browser | ✅ auto: box held `First version` without ` edited` |
| 18 | `Esc` during the save sends nothing | Set the mode to `ok` and count the issues. Open `/`. To make every reply 5 seconds late, run `const f = window.fetch; window.fetch = async (...a) => { const r = await f(...a); await new Promise((d) => setTimeout(d, 5000)); return r; };` in the browser's console, then click an empty part of the page. Press `Alt+F`, type `Never mind this`, press `Ctrl+Enter`, then `Esc` at once. Wait 10 seconds, load `/feedback` from the address bar, which ends the delay, and count again | The button reads `cancel` until the dialog closes. `Never mind this` is listed `not sent`, with `send`, and the count is unchanged | browser | ✅ auto: button read Cancel until the dialog closed; listed `not sent` with `send`; count stayed 5 |
| 19 | A held Enter on `Cancel` publishes nothing | Set the mode to `signed-out`, send a note `Old note`, close the dialog, then set the mode to `ok` and count the issues. On `/feedback`, Tab to that note's `send`, press `Alt+F`, type `x`, Tab to `cancel`, then hold Enter for about two seconds. Count again | The dialog closes and focus is back on `send`. `Old note` is still `not sent` and the count is unchanged. A new press of Enter then sends it | browser | 👤 not run: Claude in Chrome can't hold a key down and Playwright isn't installed |
| 20 | A held `Ctrl+Enter` leaves the link in view | Set the mode to `ok`. Press `Alt+F`, type `Held key`, then hold `Ctrl+Enter` for about two seconds | The dialog stays open with `Sent as issue #` and the number as a link. A new press of Enter then closes it | browser | 👤 not run: Claude in Chrome can't hold a key down and Playwright isn't installed |
| 21 | A held Enter on `send` opens no link | Set the mode to `signed-out`, send a note `Unsent note`, close the dialog, then set the mode to `ok`. On `/feedback`, Tab to that note's `send` and hold Enter for about two seconds. Then press Enter once, and close the tab it opens | The note shows `sent`, with focus on its `issue #` link, and holding opens no tab. The new press opens one | browser | 👤 not run: Claude in Chrome can't hold a key down and Playwright isn't installed |
| O1 | One real note becomes one issue | Stop any fake backend and run `npm run build`. Start `miles serve` on a temporary database with the command in "Local verification setup" (the owner can use their own MILES instead) and open `http://127.0.0.1:8775`. Press `Alt+F`, type `Test note from MILES` and press `Ctrl+Enter`. Read the issue with `gh api repos/Archerenno/MILES/issues/NUMBER`, using the number shown. Then close it with `gh api --method PATCH repos/Archerenno/MILES/issues/NUMBER -f state=closed` | The dialog shows `Sent as issue #` and the number as a link. The issue has the title `Test note from MILES`, the label `feedback`, no `status:` label, and a body with only the section and the date. Exactly one new issue was made, and it is closed at the end | browser | ✅ auto: `Sent as issue #504`; title `Test note from MILES`, label `feedback` only, body only `Section: home` and `Date: 2027-01-02`; one new issue, now closed |
| P2 | The palette lists everything, with shortcuts | Open `/` and press Ctrl+K | Thirteen rows in this order: `go to home`, `go to chat`, `go to calendar`, `go to hours` with `Alt H`, `go to systems`, `log a lapse` with `L`, `start or resume the timer` with `Alt S`, `pause the timer for a need` with `Alt N`, `pause the timer off task` with `Alt O`, `stop the timer` with `Alt X`, `close the timer warning` with `Alt W`, `send feedback` with `Alt F`, `show keyboard shortcuts` with `?`. There is no `go to feedback`. The first is outlined | browser | ✅ auto: thirteen rows in order with their shortcuts, first outlined |
| P8 | Shortcut help | Open `/` and press `?`. Press Esc. Press `?` again and activate `close` | A dialog headed `Keyboard shortcuts` lists `go to hours` `Alt H`, `log a lapse` `L`, `start or resume the timer` `Alt S`, `pause the timer for a need` `Alt N`, `pause the timer off task` `Alt O`, `stop the timer` `Alt X`, `close the timer warning` `Alt W`, `send feedback` `Alt F`, `open the command palette` `Ctrl K` and `show keyboard shortcuts` `?`. Esc and `close` both close it | browser | ✅ auto: all listed shortcuts shown; Esc and `close` both closed it |

Rows P2 and P8 are rows 2 and 8 of `docs/manual-tests/command-palette.md`, which has their setup.

### Verification run
- Commit: 45c2417 · Date: 2027-01-02 · Result: PARTIAL
- ✅ 20 · ❌ 0 · 👤 4 (of which 3 were automatable rows that could not run)
- Rows 19, 20 and 21: held keys can't be produced with Claude in Chrome, and Playwright isn't installed. Row 1's automated tests passed.
- Row 14: on the first try, the text typed straight after `Alt+F` never appeared in the box, and `Ctrl+Enter` answered `Write something first.` The row passed when typed again, and three further tries, one just after stopping the backend again, kept the text. Cause unknown.
- No GIFs: exporting one downloads a file, which wasn't asked for.
- `python` isn't on Git Bash's path here, so the issue count and row 10 ran with `uv run python`.

## 8. Ready to merge?

Not yet: Verify on the laptop comes first, then your formal review, which a high rating needs, including your answer to the question in §5 item 1. No code change is required or suggested before merging, unless PR #406 merges first (§5 item 10). The gaps in §5 items 2 to 6, 9 and 12 can wait as follow-ups: none of them publishes a note you cancelled, and only item 6 can make a second issue.

## Cloud handoff
Issue: #329
PR: #342
Branch: feat/issue-329-feedback-notes
Base: main
Plan: plan/issue-329-feedback-notes.md
Reviewed: 41c4e97f18bc81f9ffad4d744ec76110c83b1143
Needs Verify: none
