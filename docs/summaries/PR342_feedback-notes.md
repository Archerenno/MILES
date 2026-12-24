# PR #342: Feedback notes in MILES that become GitHub issues

Issue #329. Plan: `plan/issue-329-feedback-notes.md`.

## 1. Criticality
Criticality: high

- Technical risk: high. This is the first feature that publishes the owner's words. It creates issues in a public repository through the owner's own GitHub sign-in. If it sent the wrong text, sent a note the owner meant to cancel, or made duplicates, reverting the PR wouldn't put things right: the text may already have been read, copied or emailed to watchers, and each issue would need removing by hand on GitHub.
- Design decisions: med. It adds a new way to act (a dialog and a section) beside the core parts of MILES and changes none of them (§3.1, §3.2).
- Considered higher: critical, because a mistake could expose private text for good. It didn't apply: text goes out only after the owner presses send in a dialog that says it is public, and the sending code is given only the note, the section and the date. A solo project's highest rating is high in any case.
- Criteria resting only on testing-table rows: none

### 1.1 Formal review checklist

Irreversible risks to check:

1. **Only the note leaves.** `compose` in `src/miles/feedback/notes.py` builds the whole title and body. Confirm it uses only the text, the section's id and the date.
2. **It goes only to the right place.** `REPOSITORY` in `src/miles/feedback/github.py` is fixed to `Archerenno/MILES`.
3. **One note, one issue.** Read `send_note` in `notes.py`: one send at a time, the attempt recorded before the create call, and the lookup before any second try (§4.1).
4. **Nothing private in logs.** Read `_api` in `github.py` and `_guarded` in `src/miles/api/feedback.py`: what `gh` prints is dropped, and only an error's class name is logged.

Decisions to confirm: `Esc` during the save doesn't stop the send (§5, item 1), the shortcuts (§3.3), and the lookup's limit (§3.4).

Rows to run yourself: 2, 8, 11 and 12 with the fake `gh`, then O1 once for real. O1 doesn't block merging.

## 2. What was built

### 2.1 Writing a note without leaving what you're doing
Noticing a problem in MILES used to mean opening a Claude Code session to get it recorded. Now `Alt F` works on every screen, also while typing, and "send feedback" is in the command palette. A dialog opens with one text box and says the result will be a public issue. The first line becomes the title and the rest the body. `Ctrl Enter` sends and `Esc` cancels. Afterwards the dialog shows the issue's number as a link, and closing it puts the cursor back where it was. The code is in `frontend/src/feedback/FeedbackDialog.tsx`.

### 2.2 Never losing a note
Saving and sending are two separate requests, so the note is in the local database before anything goes out. If sending fails, the dialog says why in plain words (for example, that `gh` isn't signed in) and offers "send again". If even the save fails, the text stays in the dialog, also after closing and reopening it, until the page is reloaded.

### 2.3 Turning a note into one issue
MILES runs the GitHub CLI (`gh`), so it holds no GitHub token of its own. It makes sure the `feedback` label exists, then creates the issue with the note, the section that was open and the date. It adds no `status:brief` label, so nothing starts building from a note by itself. The hard case is a reply that gets lost after GitHub has made the issue; §4.1 explains how a second one is avoided.

### 2.4 The Feedback section
A fifth section lists every note, newest first, with its text, when it was written, and either a link to its issue or the reason it wasn't sent and a "send" button (`frontend/src/feedback/Feedback.tsx`).

### 2.5 Keeping tests away from the real GitHub
A test that ran the real `gh` could publish something. The tests run a stand-in program (`tests/fake_gh.py`) instead, the test setup points the default command at a program that doesn't exist, and `npm run fake-claude` and `npm run fake-calendar` use the stand-in too.

### 2.6 Compared with the plan
Built as planned, with no divergence. It was approved in one review round, with four small gaps noted (§5). After a merge from `main`, the section uses the shared status message that arrived there.

## 3. Design decisions

- 3.1 **MILES can now publish something.** Before, it only read from outside services and talked to Claude. Now one deliberate action creates public content. The issue chose this, including public issues and the use of `gh`. It touches no core part of MILES, but it is a new kind of action.
- 3.2 **Feedback is a section of its own.** The owner sees a fifth link in the navigation and keeps a local history of notes. The issue chose this. Notes can't be edited or deleted in MILES (planner's `ASSUMED:`, because neither was asked for).
- 3.3 **Keys.** `Alt F` opens the dialog, because a plain letter wouldn't work while typing and `Alt H` already follows this pattern. `Ctrl Enter` sends, because Enter must start a new line. Both are the planner's `ASSUMED:`.
- 3.4 **MILES may read recent issues before trying again.** This happens only for a note with an earlier attempt that didn't finish. Nothing read is shown or stored except the matching number. The match is on exact title and body, so an issue edited on GitHub in between would be created again. The alternative was a hidden id in the issue, which #329 rules out by saying nothing else is added. Planner's `ASSUMED:`.
- 3.5 **Smaller choices**, all the planner's `ASSUMED:`. A note holds at most 10,000 characters. A first line over GitHub's 256 is cut in the title and kept whole in the body. The section is sent as its short id (such as `hours`), and the date is the computer's local day when the note was saved. Saving or sending adds nothing to the activity history, though opening the section is recorded as for every section.

## 4. Technical notes

- 4.1 **How duplicates are avoided.** Each opening's text has its own token, so saving it twice stores one note. Only one send runs at a time, and a note already sent is returned as it is. The attempt is recorded before the create call, so MILES knows later that an issue may exist and looks for it first. If the lookup itself fails, nothing is created. This holds within one running MILES; two copies sending the same note at once could make two issues.
- 4.2 **The text never reaches a command line.** `gh` gets a fixed list of arguments with no shell, and the note as data on its standard input. If this were wrong, odd characters in a note could run a command, or other programs could see the text.
- 4.3 **What `gh` says is thrown away.** It is read only to choose one of six fixed reasons. An unusual failure therefore shows as a general "gh failed", with the advice to run `gh auth status`.
- 4.4 **Waiting.** Each `gh` call may take up to 30 seconds, and a send makes two or three, so with a very poor connection the dialog can say "Sending…" for over a minute.
- 4.5 **GitHub's own formatting applies.** An `@name` in a note notifies that person, and `#12` links to that issue, as with any issue. MILES doesn't change the text.
- 4.6 **Storage.** One new table, `feedback_note`, with its own migration. It changes no existing table. Undoing the migration deletes the local notes, but not the issues.
- 4.7 **No new dependency or setting.** `gh` must be installed and signed in on the computer that runs MILES, which will matter for the always-on box (ML-15).

## 5. Check before merging

1. **`Esc` can come too late.** Pressing `Esc` after `Ctrl Enter`, while the save is still under way, closes the dialog but the note is still sent. The button still reads "Cancel" during that time. The save is local and normally very quick, but the result is public.
2. **An old reason can stay on screen.** If sending again from the dialog fails with a 500 after an earlier failure, the dialog shows the earlier reason.
3. **The real `gh` create call is unproven** until you run row O1.
4. **The look wasn't checked in a browser:** the dialog, the section and the header with a fifth link (row 11).
5. **The manual rows weren't run for this summary,** because Verify was skipped.

Items 1 to 4 are in `docs/TODO.md`.

## 6. Docs updated

- `docs/architecture.md`: the outbound-calls sentence now includes feedback notes. The implementation had already named the connection.
- `docs/conventions/backend.md`: `create_app` now has four test-only arguments.
- `docs/TESTING_AND_EVALUATION.md`: the navigation in row S1, and the `--gh` option of `fake-claude`.
- `docs/manual-tests/command-palette.md`: rows 2 and 8 list the new entries.
- `docs/manual-tests/feedback-notes.md`: rows 12 to 14 added.
- `docs/TODO.md`: a "Feedback notes" section with the open follow-ups.
- `README.md`: says that a sent feedback note is public.

## 7. Manual testing for this branch

Follow the setup in `docs/manual-tests/feedback-notes.md` first. **Never send a test note through `miles` or `miles serve`:** they run the real `gh`.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Automated tests | `uv run pytest -q tests/test_api_feedback.py tests/test_feedback_imports.py` and `npm --prefix frontend test -- feedback` | Both end with everything passed | cli | pending |
| 2 | Send by keyboard while typing | Open `/chat`, click into the message box, press `Alt+F`, type `Lamp flickers`, Enter, `Twice today`, then `Ctrl+Enter`. Then press Enter | A dialog says the issue is public and focus is in its text box. After sending it shows `Sent as issue #101` as a link, with focus on `close`. Enter closes it and the cursor is back in the message box | browser | pending |
| 3 | Cancel sends nothing | Press `Alt+F`, type `never mind`, press `Esc`, then open `/feedback` | The dialog closes. `never mind` isn't listed | browser | pending |
| 4 | From the palette, on every section | On `/`, `/calendar`, `/hours` and `/feedback` press `Ctrl+K`, type `send feedback`, press Enter, then `Esc` | The dialog opens each time, with focus in the text box | browser | pending |
| 5 | The list | Open `/feedback` after row 2 | `Lamp flickers` with its second line, the time, `sent` and the link `issue #101`, and no `send` button | browser | pending |
| 6 | Signed out: kept, with the reason | Set the mode to `signed-out`. Press `Alt+F`, type `Second note`, `Ctrl+Enter` | `Saved, not sent. gh isn't signed in. Run gh auth login, then send again.` with `send again` focused. `/feedback` lists it first, `not sent` in orange, with `send` | browser | pending |
| 7 | Sending later works | Set the mode to `offline`, press `send` on that note. Then set it to `ok` and press `send` again | First the reason changes to `GitHub couldn't be reached. Check the internet connection.` Then it shows `sent` and `issue #102`, and focus is on the link | browser | pending |
| 8 | A lost reply makes one issue | Set the mode to `lost`, send a new note, then press `send` on it in `/feedback`. Count the issues | First `not sent`. Then `sent`, and the count went up by exactly 1 | browser | pending |
| 9 | `gh` missing | Restart with another folder and `--gh missing`, then send a note | `Saved, not sent. The GitHub CLI (gh) isn't installed, or MILES can't find it.` | browser | pending |
| 10 | Only the note, section and date are sent | `python -c "import json,sys; print(json.load(open(sys.argv[1]))['issues'][0])" "$TEMP/miles-feedback/gh/state.json"` after row 2 | Title `Lamp flickers`, body `Twice today`, a blank line, `Section: chat` and `Date:` with today, and labels `['feedback']` | cli | pending |
| 11 | The look | Open the dialog and `/feedback` at 1280 x 800 and 800 x 600 | The owner is happy with both | human | 👤 human |
| 12 | A double press makes one issue | Set the mode to `ok` and count the issues. Press `Alt+F`, type `Pressed twice`, hold `Ctrl` and press Enter twice quickly. Count again | The count went up by exactly 1, and `/feedback` lists `Pressed twice` once | browser | pending |
| 13 | An empty note isn't sent | Press `Alt+F`, type three spaces, press `Ctrl+Enter` | `Write something first.` The dialog stays open, and `/feedback` has no new note | browser | pending |
| 14 | Text that couldn't be saved is kept | With MILES open in the browser, stop the backend with Ctrl+C. Press `Alt+F`, type `Keep me`, press `Ctrl+Enter`, then `Esc`, then `Alt+F` | First `The note wasn't saved. It's kept here: try again.` When the dialog opens again, `Keep me` is still in the box | browser | pending |
| O1 | One real note becomes one issue | Start your own MILES, press `Alt+F`, type `Test note from MILES`, press `Ctrl+Enter`, then open the link | The link opens the new issue in your browser. It has the label `feedback`, no `status:` label, and only your text, the section and the date. It is the only issue with that title. Close it on GitHub afterwards | human | 👤 human |
| P2 | The palette lists everything, with shortcuts | Open `/` and press Ctrl+K | Eight rows in this order: `go to home`, `go to chat`, `go to calendar`, `go to hours` with `Alt H`, `go to feedback`, `log a lapse` with `L`, `send feedback` with `Alt F`, `show keyboard shortcuts` with `?`. The first is outlined | browser | pending |
| P8 | Shortcut help | Open `/` and press `?`. Press Esc. Press `?` again and activate `close` | A dialog headed `Keyboard shortcuts` lists `go to hours` `Alt H`, `log a lapse` `L`, `send feedback` `Alt F`, `open the command palette` `Ctrl K` and `show keyboard shortcuts` `?`. Esc and `close` both close it | browser | pending |
| S1 | Chat is second and takes the focus | Open `/`, then Tab twice and press Enter | The navigation reads `home`, `chat`, `calendar`, `hours`, `feedback`. Chat opens as one card filling the window, with the heading `Chat`, no messages, and the text box outlined in green with the focus | browser | pending |

Rows P2 and P8 are rows 2 and 8 of `docs/manual-tests/command-palette.md`, and S1 is in section 51 of `docs/TESTING_AND_EVALUATION.md`; each has its setup there.

### Verification run
- Skipped (--skip-verify)

## 8. Ready to merge?

Ready for your formal review, which a high rating needs. No change is required. One is suggested: fix §5 item 1 before or soon after merging, because it is the only known way a note could become public after the owner tried to cancel it.

## Cloud handoff
Issue: #329
PR: #342
Branch: feat/issue-329-feedback-notes
Base: main
Plan: plan/issue-329-feedback-notes.md
Reviewed: 4ccf5230d546e5df34e426718dcb4b09988e5a54
Needs Verify: none
