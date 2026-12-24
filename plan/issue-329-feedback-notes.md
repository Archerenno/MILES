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

## Approach

- `miles.feedback`: a new service package. `github.py` is the only code that runs `gh`; `notes.py` saves, lists and sends.
  - Every call is `gh api` with an argument list and no shell, and all note text goes as JSON on stdin, so it is never on a command line.
  - Failures become a fixed code. `gh`'s output is never stored, logged or returned.
- New `feedback_note` table with its own migration. `client_token` is unique, so a repeated save returns the same note.
- Exactly one issue: one send at a time (a lock), a sent note is returned as it is, and `attempted_at` is committed before the create call. A note with `attempted_at` set is first looked for among the repo's recently updated issues (same title and body, not already another note's), and only created if it isn't there.
  - The lookup uses the REST issues list, not search, because search indexes late.
- `miles.api.feedback`: `GET /api/feedback`, `POST /api/feedback` (save only), `POST /api/feedback/{id}/send`. Saving and sending are two requests, so the dialog knows the note is safe before anything goes out.
- Frontend: `feedback/` holds the dialog (mounted in the shell, opened by a window event, like the lapse log) and the section; `api/feedback.ts`; `Alt F` in the action registry; a `feedback` section.
- Tests run a real child process, `tests/fake_gh.py`, in place of `gh`. An autouse fixture points the default command at a missing program, and `npm run fake-claude` and `fake-calendar` use the fake too, so no test or manual check can reach the real `gh`.
- Docs: only what the criteria ask for, plus the table and package lines the architecture doc already lists.

Non-functional (manual steps): from any screen, `Alt F`, type, `Ctrl Enter`, `Enter`. No fields to fill in; section and date are added by MILES. Failed notes are sent again with one button.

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
