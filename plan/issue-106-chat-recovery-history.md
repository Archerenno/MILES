# Chat: retry, delete, older pages and pending re-reads

## Source

Issue #106 (T21 of epic #17). Scope `plan/epics/issue-17-miles-chat-core/scope.md`: §3.6, §3.9, §3.10, §4.3, §4.4, §4.5.

## Acceptance criteria

- Frontend tests: each code's wording; retry replaces the failure with the reply; the dialog's focus, Esc and confirm paths; paging appends older messages once; a pending message resolves after a re-read; timers stop on unmount.
- Every action works by keyboard alone with a visible focus outline.
- Manual rows added to `docs/TESTING_AND_EVALUATION.md`.

## Approach

- `frontend/src/api/chat.ts`: `retryMessage`, `deleteConversation`, `getOlderMessages`, `PAGE_SIZE`.
- `frontend/src/chat/`: `failures.ts` (wording per code) and `DeleteDialog.tsx` (native modal, focus set on Cancel).
- `frontend/src/sections/Chat.tsx`: retry, delete, paging, re-reads. Styles in `styles.css`; `docs/design.md` and the testing doc extended.
- Messages from every read are merged by id, so a page or a re-read never shows one twice.
- The older-page marker belongs to one conversation. A send, retry, catch-up or re-read that brings another conversation replaces it: with the read's `older_before`, or none for a send, whose result has no marker (reopening Chat finds it). The same conversation keeps its marker.
- An empty older page leaves the shown messages as they are and still applies `older_before`. An older page of a conversation no longer shown is thrown away.
- The view follows the bottom only when the newest message changes, so a re-read or an older page doesn't move it.
- Re-reads run only for a stored `pending` message. A send of this view's own isn't stored in it yet, so it isn't read for: its response brings the result.
- "Try again" and "Delete conversation" do nothing while this view's own request is in flight, like Send. The server refuses both while a reply is pending.
- A pending message further back than the newest page is read from its own page, and only it is merged.
- A send or retry refused with `reply_in_progress` reads the conversation again. After a failed first load, a successful send does too, which restores the history.
- Nothing in the browser is cancelled for a send or retry on leaving the section.

## Assumptions

- ASSUMED: re-read every 3 seconds (because the scope gives no value for it, and the read is local and cheap).
- ASSUMED: `internal_error` and `reply_in_progress` get wording too (because the retry route can answer with them).
- ASSUMED: "Delete conversation" sits to the right of the page heading, shown only when there are messages (because it keeps it away from Send).
- ASSUMED: neither action is added to the shared action registry (because neither is frequent, and the scope registers nothing).
- ASSUMED: the dialog's buttons read "delete" then "cancel", neither styled as main (because the button is secondary and focus is on Cancel).
