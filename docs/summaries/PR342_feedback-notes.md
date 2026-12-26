# PR #342: Feedback notes in MILES that become GitHub issues

Issue #329. Plan: `plan/issue-329-feedback-notes.md`.

## 1. Criticality
Criticality: high

- Technical risk: high. This is the first feature that publishes the owner's words. It creates issues in a public repository through the owner's own GitHub sign-in. If it sent the wrong text, sent a note the owner meant to cancel, or made duplicates, reverting the PR wouldn't put things right: the text may already have been read, copied or emailed to watchers, and each issue would need removing by hand on GitHub.
- Design decisions: med. It adds a new way to act (a dialog, with a page of past notes behind it) beside the core parts of MILES and changes none of them (§3.1, §3.2).
- Considered higher: critical, because a mistake could expose private text for good. It didn't apply: text goes out only after the owner presses send in a dialog that says it is public, and the sending code is given only the note, the section and the date. A solo project's highest rating is high in any case.
- Criteria resting only on testing-table rows: none

### 1.1 Formal review checklist

Irreversible risks to check:

1. **Only the note leaves.** `compose` in `src/miles/feedback/notes.py` builds the whole title and body. Confirm it uses only the text, the section's id and the date.
2. **It goes only to the right place.** `REPOSITORY` in `src/miles/feedback/github.py` is fixed to `Archerenno/MILES`.
3. **One note, one issue.** Read `send_note` in `notes.py`: one send at a time, the attempt recorded before the create call, and the lookup before any second create call (§4.1).
4. **Cancelling works until the send starts.** Read `send` in `frontend/src/feedback/FeedbackDialog.tsx`: after the save it checks that the dialog is still open, and only then asks for the send.
5. **Nothing private in logs.** Read `_api` in `github.py` and `_guarded` in `src/miles/api/feedback.py`: what `gh` prints is dropped, and only an error's class name is logged.

Decisions to confirm:

- **`Esc` or "Cancel" during the save stops the send** (§3.4). The note stays in MILES, unsent, and is listed in past notes with "send". Confirm you want it kept there, not deleted.
- **Past notes are reached through a "Past notes" link inside the dialog** (§3.2). You asked for `Alt F` and "send feedback" to be the only ways to feedback. You didn't ask for this link: it is an assumption, made because the issue requires the list.
- Text left through that link comes back at the next opening, but `Esc` drops any edits then made to it (§3.3).
- The shortcuts (§3.5) and the lookup's limit (§3.6).

Rows to run yourself: 2, 7, 8, 11, 12, 15, 16 and 18 with the fake `gh`, then O1 once for real. O1 doesn't block merging.

## 2. What was built

### 2.1 Writing a note without leaving what you're doing
Noticing a problem in MILES used to mean opening a Claude Code session to get it recorded. Now `Alt F` works on every screen, also while typing, and "send feedback" is in the command palette. A dialog opens with one text box and says the result will be a public issue. The first line becomes the title and the rest the body. `Ctrl Enter` sends and `Esc` cancels, also while the note is still being saved (§3.4). Afterwards the dialog shows the issue's number as a link, and closing it puts the cursor back where it was. The code is in `frontend/src/feedback/FeedbackDialog.tsx`.

### 2.2 Never losing a note
Saving and sending are two separate requests, so the note is in the local database before anything goes out. If sending fails, the dialog says why in plain words (for example, that `gh` isn't signed in) and offers "send again". If even the save fails, the text is kept and comes back when the dialog is next opened. The kept text is forgotten once it is saved, once the dialog is closed with its box cleared, or when MILES is reloaded. §5 items 3 and 4 are gaps in this.

### 2.3 Turning a note into one issue
MILES runs the GitHub CLI (`gh`), so it holds no GitHub token of its own. It makes sure the `feedback` label exists, then creates the issue with the note, the section that was open and the date. It adds no `status:brief` label, so nothing starts building from a note by itself. The hard case is a reply that gets lost after GitHub has made the issue; §4.1 explains how a second one is avoided.

### 2.4 Looking back at past notes
A note that couldn't be sent needs somewhere to be sent from later. A page at `/feedback` lists every note, newest first, with its text, when it was written, and either a link to its issue or "not sent", with the reason if there is one, and a "send" button (`frontend/src/feedback/Feedback.tsx`). When a note is sent from here, its button is replaced by the issue link, and focus moves to that link if it was still on the button. If you moved it elsewhere, it stays there. §5 item 1 is a rare gap in this. The page is in neither the navigation nor the command palette: the way there is the "Past notes" link in the dialog (`Alt F`, Tab to the link, Enter). Following the link keeps anything already typed. The link is hidden while a note is being saved or sent, so it can't close the dialog midway. In the code, the page is an ordinary section entry marked `unlisted`.

### 2.5 Keeping tests away from the real GitHub
A test that ran the real `gh` could publish something. The tests run a stand-in program (`tests/fake_gh.py`) instead, the test setup points the default command at a program that doesn't exist, and `npm run fake-claude` and `npm run fake-calendar` use the stand-in too.

### 2.6 Compared with the plan
Built as the revised plan says, with no divergence. The issue asked for a Feedback section; the owner's later request to take feedback out of the navigation overrides that part, and the plan records it as criteria 12 and 13. The owner then asked for two bugs to be fixed before merging: a late `Esc` (§3.4) and focus after sending from past notes (§2.4).

There were seven review rounds:

| Commit | Result | Why |
|---|---|---|
| `4ccf523` | Approved | First version |
| `c98014f` | Declined | After the navigation change: kept text could be published twice, cleared text came back, and `main` conflicted, so there was no CI result |
| `de85e31` | Approved | All of that fixed |
| `04c8eb7` | Declined | `main` conflicted again |
| `754a091` | Declined | One false sentence in this summary |
| `d21b3c2` | Approved | Corrected |
| `fc4b24e` | Approved | The two bug fixes, and two merges of `main` that kept both sides |

## 3. Design decisions

- 3.1 **MILES can now publish something.** Before, it only read from outside services and talked to Claude. Now one deliberate action creates public content. The issue chose this, including public issues and the use of `gh`. It touches no core part of MILES, but it is a new kind of action.
- 3.2 **Feedback is there on demand only.** The navigation stays as it was. The owner writes a note with `Alt F` or "send feedback" in the palette, and there is no "go to feedback". The owner chose this, in place of the issue's section. Past notes being one step inside the dialog is the planner's `ASSUMED:`. The alternatives were to drop the list, which would leave no way to send a failed note later, or to give it a palette entry, which the owner's request rules out. Notes can't be edited or deleted in MILES (`ASSUMED:`, because neither was asked for).
- 3.3 **Unsent text comes back.** Text left through "Past notes" returns at the next opening, also after `Esc`, just like text that couldn't be saved. If you edit it and press `Esc`, the edits are dropped and the text returns as it was kept. Clearing the box and closing discards it. Text cancelled with `Esc` before any of that, and before `Ctrl Enter`, is simply dropped. Planner's `ASSUMED:`, because losing a note is worse than having to clear one.
- 3.4 **Cancelling during the save means not sending.** If you close the dialog with `Esc` or "Cancel" while the note is still being saved, that press never publishes it. If the save works, the note stays in past notes as "not sent", with "send". Since notes can't be deleted in MILES (§3.2), it stays listed. If the save fails, the text comes back at the next opening (§3.3). Once the send has started it can't be recalled, and the button reads "Close" instead of "Cancel". Planner's `ASSUMED:`, because publishing can't be undone.
- 3.5 **Keys.** `Alt F` opens the dialog, because a plain letter wouldn't work while typing and `Alt H` already follows this pattern. `Ctrl Enter` sends, because Enter must start a new line. Both are the planner's `ASSUMED:`.
- 3.6 **MILES may read recent issues before trying again.** This happens only for a note with an earlier attempt that didn't finish. Nothing read is shown or stored except the matching number. The match is on exact title and body, so an issue edited on GitHub in between would be created again. The alternative was a hidden id in the issue, which #329 rules out by saying nothing else is added. Planner's `ASSUMED:`.
- 3.7 **Smaller choices**, all the planner's `ASSUMED:`. A note holds at most 10,000 characters. A first line over GitHub's 256 is cut in the title and kept whole in the body. The section is sent as its short id (such as `hours`), and the date is the computer's local day when the note was saved. Saving or sending adds nothing to the activity history, though opening the past notes page is recorded like opening any section.

## 4. Technical notes

- 4.1 **How duplicates are avoided.** A text gets its own token when MILES first tries to save it. The token stays with it if the text is kept for later, so saving it twice stores one note. Changed text gets a new token. Once a text is saved, the kept copy is cleared so it can't be sent again. Only one send runs at a time, and a note already sent is returned as it is. The attempt is recorded before the create call, so MILES knows later that an issue may exist and looks for it first. If the lookup itself fails, nothing is created. This holds within one running MILES; two copies sending the same note at once could make two issues.
- 4.2 **The text never reaches a command line.** `gh` gets a fixed list of arguments with no shell, and the note as data on its standard input. If this were wrong, odd characters in a note could run a command, or other programs could see the text.
- 4.3 **What `gh` says is thrown away.** From a success MILES keeps only the issue's number, and any failure becomes one of six fixed reasons. An unusual failure therefore shows as a general "gh failed", with the advice to run `gh auth status`.
- 4.4 **Waiting.** Each `gh` call may take up to 30 seconds, and a send makes one to three: two the first time, and up to three when it has to look for an earlier issue first. So with a very poor connection the dialog can say "Sending…" for over a minute.
- 4.5 **GitHub's own formatting applies.** An `@name` in a note notifies that person, and `#12` links to that issue, as with any issue. MILES doesn't change the text.
- 4.6 **Storage.** One new table, `feedback_note`, with its own migration. It changes no existing table. Undoing the migration deletes the local notes, but not the issues.
- 4.7 **No new dependency or setting.** `gh` must be installed and signed in on the computer that runs MILES, which will matter for the always-on box (ML-15).

## 5. Check before merging

1. **A list reload can overlap a send from the past notes page.** Saving or sending a note in the dialog reloads the list behind it. If that happens while a note is being sent from the page, two things can go wrong. If the reload shows the note as sent first, its button is gone before focus can move to the link, so focus is lost. If an older reload answer arrives last, the row reads "not sent" until the list next loads. Sending it again then returns the same issue, so there is no duplicate. The reviewer found this by reading the code; it hasn't been reproduced.
2. **An old reason can stay on screen.** If sending again from the dialog fails with a 500 after an earlier failure, the dialog shows the earlier reason.
3. **An older save that fails late replaces newer kept text.** It takes sending a note, pressing `Esc` before the save answers, typing something new, and following "Past notes". If the first save then fails, the newer text is lost.
4. **`Esc` drops edits to text that came back** (§3.3). This includes text edited after a failed save, although the dialog says "It's kept here": only the version MILES tried to save is kept.
5. **A second issue is possible after an edit on GitHub** between a lost reply and the next try (§3.6).
6. **The real `gh` create call is unproven** until you run row O1.
7. **You haven't judged the look** of the dialog and the past notes page (row 11).
8. **Verify was skipped,** so the rows in §7 are unverified at this version. The builder checked the two fixes in Chromium with the fake `gh`: late `Esc` and late "Cancel" sent nothing in 10 of 10 tries each, and focus reached the link in 10 of 10 single sends and 10 of 10 pairs of sends. The reviewer didn't repeat that. Rows 2 to 6, 8, 10, 12 to 17, P2 and P8 behaved as written when tried by script in Chromium, but that was before the fixes and the last merges of `main`.

Items 1 to 7 are in `docs/TODO.md`.

## 6. Docs updated

- `README.md`: says that a sent feedback note is public.
- `docs/architecture.md`: the new package, table and routes, `unlisted` pages, the connection to GitHub, why a note makes at most one issue, and that cancelling during the save sends nothing.
- `docs/conventions/backend.md`: how to handle a note's text and `gh`, and the fourth test-only argument of `create_app`.
- `docs/TESTING_AND_EVALUATION.md`: use a fake backend for anything that sends a note, and the `--gh` option of `fake-claude`.
- `docs/TODO.md`: a "Feedback notes (#329)" section with the open follow-ups.
- `docs/manual-tests/command-palette.md`: rows 2 and 8 list "send feedback".
- `docs/manual-tests/feedback-notes.md`: new, with rows 1 to 18 and the owner-run row O1.

## 7. Manual testing for this branch

Follow the setup in `docs/manual-tests/feedback-notes.md` first. **Never send a test note through `miles` or `miles serve`:** they run the real `gh`.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Automated tests | `uv run pytest -q tests/test_api_feedback.py tests/test_feedback_imports.py` and `npm --prefix frontend test -- feedback` | Both end with everything passed | cli | ✅ auto: 48 pytest and 38 vitest tests passed |
| 2 | Send by keyboard while typing | Open `/chat`, click into the message box, press `Alt+F`, type `Lamp flickers`, Enter, `Twice today`, then `Ctrl+Enter`. Then press Enter | A dialog says the issue is public and focus is in its text box. After sending it shows `Sent as issue #101` as a link, with focus on `close`. Enter closes it and the cursor is back in the message box | browser | ✅ auto: public warning shown, `Sent as issue #101` with `close` focused, focus back in the message box; 342-merged-row2-send-by-keyboard-clean.gif |
| 3 | Cancel sends nothing | Press `Alt+F`, type `never mind`, press `Esc`, then press `Alt+F`, Tab to `Past notes` and press Enter | The dialog closes. `never mind` isn't listed | browser | ✅ auto: dialog closed, `never mind` not listed; 342-merged-row3-and-5-cancel-and-list-clean.gif |
| 4 | From the palette, on every section | On `/`, `/calendar`, `/hours` and `/feedback` press `Ctrl+K`, type `send feedback`, press Enter, then `Esc` | The dialog opens each time, with focus in the text box | browser | ✅ auto: opened with focus in the text box on all four pages; 342-merged-row4-palette-every-section.gif,  |
| 5 | The list | After row 2, press `Alt+F`, Tab to `Past notes` and press Enter | `Lamp flickers` with its second line, the time, `sent` and the link `issue #101`, and no `send` button | browser | ✅ auto: both lines, time, `sent`, `issue #101`, no `send` button; 342-merged-row3-and-5-cancel-and-list-clean.gif |
| 6 | Signed out: kept, with the reason | Set the mode to `signed-out`. Press `Alt+F`, type `Second note`, `Ctrl+Enter` | `Saved, not sent. gh isn't signed in. Run gh auth login, then send again.` with `send again` focused. `/feedback` lists it first, `not sent` in orange, with `send` | browser | ✅ auto: exact message, `send again` focused, listed first in orange with `send`; 342-merged-row6-signed-out.gif |
| 7 | Sending later works | Set the mode to `offline`, press `send` on that note. Then set it to `ok` and press `send` again | First the reason changes to `GitHub couldn't be reached. Check the internet connection.` Then it shows `sent` and `issue #102`. Focus is on the link | browser | ✅ auto: reason changed, then `sent` and `issue #102` with the link focused; 342-merged-row7-sending-later.gif |
| 8 | A lost reply makes one issue | Set the mode to `lost`, send a new note, then press `send` on it in `/feedback`. Count the issues | First `not sent`. Then `sent`, and the count went up by exactly 1 | browser | ✅ auto: `not sent`, then `sent` as #103; count 2 to 3; 342-merged-row8-lost-reply.gif |
| 9 | `gh` missing | Restart with another folder and `--gh missing`, then send a note | `Saved, not sent. The GitHub CLI (gh) isn't installed, or MILES can't find it.` | browser | ✅ auto: exact message shown; 342-merged-row9-gh-missing.gif |
| 10 | Only the note, section and date are sent | `python -c "import json,sys; print(json.load(open(sys.argv[1]))['issues'][0])" "$TEMP/miles-feedback/gh/state.json"` after row 2 | Title `Lamp flickers`, body `Twice today`, a blank line, `Section: chat` and `Date:` with today, and labels `['feedback']` | cli | ✅ auto: title, body, `Section: chat`, `Date: 2026-12-27`, labels `['feedback']` (run with `uv run python`: no `python` on PATH) |
| 11 | The look | Open the dialog and, from its `Past notes` link, the past notes page, at 1280 x 800 and 800 x 600 | The owner is happy with both | human | 👤 human |
| 12 | A double press makes one issue | Set the mode to `ok` and count the issues. Press `Alt+F`, type `Pressed twice`, hold `Ctrl` and press Enter twice quickly. Count again | The count went up by exactly 1, and `/feedback` lists `Pressed twice` once | browser | ✅ auto: count 3 to 4, listed once; 342-merged-row12-double-press.gif |
| 13 | An empty note isn't sent | Press `Alt+F`, type three spaces, press `Ctrl+Enter` | `Write something first.` The dialog stays open, and `/feedback` has no new note | browser | ✅ auto: `Write something first.`, dialog stayed open, no new note; 342-merged-row13-empty-note.gif |
| 14 | Text that couldn't be saved is kept | With MILES open in the browser, stop the backend with Ctrl+C. Press `Alt+F`, type `Keep me`, press `Ctrl+Enter`, then `Esc`, then `Alt+F` | First `The note wasn't saved. It's kept here: try again.` When the dialog opens again, `Keep me` is still in the box | browser | ✅ auto: exact message, `Keep me` still in the box; 342-merged-row14-text-kept.gif |
| 15 | No link in the navigation | Open `/`, `/chat` and `/feedback` | The navigation reads `home`, `chat`, `calendar`, `hours`, `systems` on each. On `/feedback` the heading is `Feedback` and none of the five is marked current | browser | ✅ auto: same five links on each page, none current on `/feedback`; 342-merged-row15-navigation.gif |
| 16 | Past notes keeps the typed text | Set the mode to `ok`. On `/`, press `Alt+F`, type `Half a thought`, Tab to `Past notes`, press Enter, then press `Alt+F`. Delete all the text, press `Esc`, then `Alt+F`. Type `Whole thought`, Tab to `Past notes`, press Enter, press `Alt+F`, `Ctrl+Enter`, Enter, then `Alt+F` | The past notes page shows, and `Half a thought` isn't listed. The dialog opens again with `Half a thought` still in the box. After deleting it and `Esc`, the box is empty. `Whole thought` comes back, is sent, and the box is empty at the next opening | browser | ✅ auto: every step as described, `Whole thought` sent as #105; 342-merged-row16-typed-text-kept.gif |
| 17 | `Esc` drops edits to text that came back | Press `Alt+F`, type `First version`, Tab to `Past notes`, press Enter, then press `Alt+F`. Type ` edited`, press `Esc`, then `Alt+F` | The box holds `First version`, without ` edited` | browser | ✅ auto: box held `First version`; 342-merged-row17-esc-drops-edits.gif |
| 18 | `Esc` during the save sends nothing | Set the mode to `ok` and count the issues. Open `/`, then in the browser's developer tools (F12, Network) add and choose a throttling profile with 5000 ms latency. Press `Alt+F`, type `Never mind this`, press `Ctrl+Enter`, then `Esc` at once. Wait 10 seconds, choose `No throttling`, open `/feedback` and count again | The button reads `cancel` until the dialog closes. `Never mind this` is listed `not sent`, with `send`, and the count is unchanged | browser | 👤 DevTools network throttling can't be driven by the browser extension |
| O1 | One real note becomes one issue | Start your own MILES, press `Alt+F`, type `Test note from MILES`, press `Ctrl+Enter`, then open the link | The link opens the new issue in your browser. It has the label `feedback`, no `status:` label, and only your text, the section and the date. It is the only issue with that title. Close it on GitHub afterwards | human | 👤 human |
| P2 | The palette lists everything, with shortcuts | Open `/` and press Ctrl+K | Eight rows in this order: `go to home`, `go to chat`, `go to calendar`, `go to hours` with `Alt H`, `go to systems`, `log a lapse` with `L`, `send feedback` with `Alt F`, `show keyboard shortcuts` with `?`. There is no `go to feedback`. The first is outlined | browser | ✅ auto: eight rows in order, first outlined; on the built UI, not the dev server; 342-merged-rowP2-palette.gif |
| P8 | Shortcut help | Open `/` and press `?`. Press Esc. Press `?` again and activate `close` | A dialog headed `Keyboard shortcuts` lists `go to hours` `Alt H`, `log a lapse` `L`, `send feedback` `Alt F`, `open the command palette` `Ctrl K` and `show keyboard shortcuts` `?`. Esc and `close` both close it | browser | ✅ auto: five shortcuts listed, Esc and `close` both closed it; on the built UI, not the dev server; 342-merged-rowP8-shortcut-help.gif |

Rows P2 and P8 are rows 2 and 8 of `docs/manual-tests/command-palette.md`, which has their setup.

### Verification run
- Commit: 6161a19 (tested just before it was committed) · Date: 2026-12-27 · Result: PARTIAL
- ✅ 18 · ❌ 0 · 👤 3 (of which 1 was an automatable row that could not run)
- Row 18 could not run as written: DevTools network throttling can't be driven by the browser extension. A simulation that delayed each response by 5 seconds inside the page did match the expected output (`cancel` while saving, listed `not sent` with `send`, count unchanged at 5): 342-merged-row18-esc-during-save-simulated.gif.
- This replaces the run on 4a8c100, which had the same results. The expected text of rows 15 and P2 was updated before this run, because `main` added the Systems section to the navigation and the palette.
- The fake backend ran on port 8776, because another worktree was using 8775. Rows P2 and P8 used its built UI, because Chrome did not permit `localhost:5173`.
- The tester had seen parts of the diff and resolved the merge, so the run was not black-box.

## 8. Ready to merge?

Ready for your formal review, which a high rating needs. No change is required or suggested before merging. The gaps in §5 items 1 to 5 can wait as follow-ups: none of them publishes a note you cancelled, and only item 5 can make a second issue.

## Cloud handoff
Issue: #329
PR: #342
Branch: feat/issue-329-feedback-notes
Base: main
Plan: plan/issue-329-feedback-notes.md
Reviewed: fc4b24e98b626025e33f428042195266a76ab009
Needs Verify: none
