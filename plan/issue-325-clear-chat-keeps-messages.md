# Plan: clearing the chat keeps the messages saved (#325)

## Source

Issue #325. Builds on #106 (delete conversation) and #107 (questions in chat).

## Acceptance criteria

From the issue's "Done when", word for word:

- After clearing, a reload still shows an empty chat, and the old messages are still in the database.
- A waiting question is still shown and can be answered after clearing. An answered one is gone from the screen.
- The next message sends no turns from the old conversation.
- Clearing works with the keyboard alone, and is refused while a reply is pending.
- `docs/architecture.md`, `docs/design.md` and the manual test rows that mention deleting the conversation match.
- `npm run check` passes.

Added from the issue's "Change":

- Clearing an empty chat changes nothing.
- The confirmation is kept, reworded: the messages leave the screen and stay saved.
- The existing delete route stays, with no button.

## Approach

- `ai/conversation.py`: `clear_conversation` adds a new `conversation` row, under the claim lock, so
  no message can be claimed between the pending check and the insert. It adds nothing when there is
  no conversation or the current one has no messages. No migration.
- `api/chat.py`: `POST /api/chat/conversations` with an empty JSON object, as retry has, so a plain
  cross-site form post can't clear. No id: it always acts on the current conversation, and it
  destroys nothing, so a stale window can't do harm with it.
- Frontend: `DeleteDialog` becomes `ClearDialog` and the button "Clear chat". The unused
  `deleteConversation` client function goes. `useQuestions` already drops resolved questions when the
  conversation on screen goes, and keeps waiting ones.
- Docs: Summarize drafts the permanent doc and manual test row edits, as the pipeline has it.

## Assumptions

- ASSUMED: "a reply is pending" means in the current conversation (because that is what delete checks,
  for the conversation it deletes).
- ASSUMED: a window that still shows a cleared conversation may retry a failed message in it, as
  before (because the issue doesn't ask to change retry, and the reply stays with its own
  conversation).
- ASSUMED: no palette entry or shortcut (because the issue asks only that the keyboard alone works,
  and clearing isn't a frequent action).
- ASSUMED: nothing is announced after clearing (because CLAUDE.md rule 10 rules out new
  screen-reader text).
