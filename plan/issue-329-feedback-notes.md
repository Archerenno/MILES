# Plan: feedback notes in MILES that become GitHub issues (#329)

## Source

GitHub issue #329. No epic scope section.

## Acceptance criteria

From the issue's "Done when", word for word:

1. From any section, the owner can open the dialog, type, send and get back to where they were with the keyboard alone.
2. A sent note creates exactly one issue, also when the key is pressed twice or the reply is lost.
3. With `gh` missing, signed out or offline, the note is kept, the reason is shown, and sending again later works.
4. The note's text is passed to `gh` safely, never through a shell, and never appears in a log or an error.
5. Tests use a fake `gh` and synthetic notes. No test creates a real issue.
6. `docs/architecture.md` names the new outside connection. A manual test page and an owner-run row for one real note are added.
7. `npm run check` passes.

From the issue's "Change", also required:

8. "Send feedback" is in the shared action registry, with a shortcut. The dialog has one text box. The first line is the title, the rest the body.
9. The note is stored locally before anything is sent. The issue is labelled `feedback` (created if missing), and only the open section and the date are added to the body.
10. The dialog says the issue is public. One key sends and one cancels. After sending it shows the issue's number and a link.
11. A Feedback section lists past notes, newest first: text, whether sent, issue link, and "send" for any not sent. The issue gets no `status:brief`.

## Change asked for by the owner (revision of PR #342)

The owner asked: "feedback must not appear as its own navigation link or section in the navigation. Remove that link. Keep it reachable on demand only, through the keyboard shortcut Alt F and as "send feedback" in the command palette." This overrides criterion 11's "A Feedback section" and the issue's matching line where they differ.

12. The navigation has no feedback link and the palette has no "go to feedback". `Alt F` and "send feedback" are the only ways in from a screen.
13. The list of past notes, with "send" for unsent ones (the rest of criterion 11), is reached from inside the dialog by keyboard alone, and using that link doesn't lose typed text.

## Approach

- `miles.feedback`: a new service package. `github.py` is the only code that runs `gh`; `notes.py` saves, lists and sends.
  - Every call is `gh api` with an argument list and no shell, and all note text goes as JSON on stdin, so it is never on a command line.
  - Failures become a fixed code. `gh`'s output is never stored, logged or returned.
- New `feedback_note` table with its own migration. `client_token` is unique, so a repeated save returns the same note.
- Exactly one issue: one send at a time (a lock), a sent note is returned as it is, and `attempted_at` is committed before the create call. A note with `attempted_at` set is first looked for among the repo's recently updated issues (same title and body, not already another note's), and only created if it isn't there.
  - The lookup uses the REST issues list, not search, because search indexes late.
- `miles.api.feedback`: `GET /api/feedback`, `POST /api/feedback` (save only), `POST /api/feedback/{id}/send`. Saving and sending are two requests, so the dialog knows the note is safe before anything goes out.
- Frontend: `feedback/` holds the dialog (mounted in the shell, opened by a window event, like the lapse log) and the section; `api/feedback.ts`; `Alt F` in the action registry.
- The past notes page stays at `/feedback`, as a section registry entry marked `unlisted`: it keeps its route and its id (a note written there sends `feedback`, and opens are still recorded) but gets no navigation link and no "Go to" action. The dialog's "past notes" link leads there.
- The link is hidden while a note is being saved or sent, so it adds no new way to close the dialog then.
- Closing the dialog (`Esc` or "Cancel") while the note is still being saved stops the send: once the save answers, `send` asks the dialog element whether it is still open. Once the send request has started it can't be recalled, and the button reads "Close".
- After sending from the past notes page, the row is drawn at once (`flushSync`) and focus moves to its link, only if focus was still on that row's "send" button. A timer can run before React has drawn the link.
- Tests run a real child process, `tests/fake_gh.py`, in place of `gh`. An autouse fixture points the default command at a missing program, and `npm run fake-claude`, `fake-calendar` and `real-claude` use the fake too, so no test or manual check can reach the real `gh`.
- Held keys (`useHeldKeyGuard`): on the dialog, so a key held on the way in does nothing in it, and on the past notes list, where `Enter` can still be held when focus returns to a "send" button or moves to the new issue link after a send. The dialog's own `Ctrl Enter` handler ignores repeats, so a held key neither sends twice nor closes the dialog before the link is seen.
- Docs: only what the criteria ask for, plus the table and package lines the architecture doc already lists.

Non-functional (manual steps): from any screen, `Alt F`, type, `Ctrl Enter`, `Enter`. No fields to fill in; section and date are added by MILES. Failed notes are sent again with one button, on the past notes page: `Alt F`, `Tab` to "past notes", `Enter`.

## Assumptions

- ASSUMED: MILES creates the issue by running `gh`, already installed and signed in (from the issue).
- ASSUMED: the repository is the fixed `Archerenno/MILES`, not whatever `gh` infers from a folder (because a public note must never go somewhere unexpected).
- ASSUMED: `Ctrl Enter` sends and `Esc` cancels (because Enter must start a new line in a title-and-body text box).
- ASSUMED: the shortcut is `Alt F` (because a plain letter doesn't work while typing, such as in Chat, and `Alt H` already follows this pattern).
- ASSUMED: after a lost reply, MILES reads recent issues once to find its own before creating (because the issue requires exactly one; nothing read is shown or stored except the matching number). "Reading issues back" being out of scope is read as showing issue state in MILES.
- ASSUMED: that lookup matches title and body exactly, so an issue edited on GitHub between the lost reply and the retry would be created again (because the alternative is adding a hidden id to the issue, and the issue says nothing else is added).
- ASSUMED: a note is at most 10,000 characters; a first line over GitHub's 256 is cut in the title and kept whole in the body.
- ASSUMED: the section is sent as its fixed id (such as `hours`), and the date is the computer's local day when the note was saved.
- ASSUMED: notes can't be edited or deleted in MILES (because neither is asked for).
- ASSUMED: saving or sending a note records no activity entry (because it isn't asked for).
- ASSUMED: past notes are reached by a "past notes" link in the dialog to the `/feedback` page, which is in neither the navigation nor the palette (because the issue still requires the list and the owner only asked for the navigation link to go).
- ASSUMED: text left through that link is kept like text that couldn't be saved: it comes back when the dialog is next opened, also after `Esc`, until it is saved, the dialog is closed with its box cleared, or MILES is reloaded (because losing it is worse than having to clear it).
- ASSUMED: closing the dialog while the note is still being saved means that press never sends it: if the save worked, the note stays stored and unsent, listed in past notes with "send" (because publishing can't be undone, and the button still reads "Cancel").
