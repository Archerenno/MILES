# Plan: issue #104, the core Chat section (T19)

## Source

Issue #104, epic #17. Scope `plan/epics/issue-17-miles-chat-core/scope.md`: §2.3, §3.10, §4.4, §4.5, §6.6 items 30 to 33. Also `docs/design.md`.

## Acceptance criteria

- Frontend tests: a reply renders with the advisory label and headings; Enter, Shift+Enter and the double-press guard; model output containing HTML or Markdown shows as literal text; focus on open.
- PR screenshots, taken with the T18 script: empty, and a reply with the advisory label.
- Manual rows added to `docs/TESTING_AND_EVALUATION.md`.

Added from the issue's "Delivers" list:

- Chat is registered second (`chat`, "Chat", `/chat`).
- One card fills the window; the conversation scrolls inside it, opens at the newest message, and the page never scrolls.
- Page Up and Page Down in the text box scroll the conversation; Enter does nothing while the box is empty or a reply is pending.
- Each send has a fresh `client_token`; the owner's message appears at once; a send failure shows a plain line.
- `docs/design.md` records the look as proposed and unconfirmed; `docs/TODO.md` gains the owner's review.

## Approach

- `api/chat.ts`: types and calls for status, current conversation and send. The status call has no user yet (T20 shows it).
- `sections/Chat.tsx`: the whole section. No shared state, no timer.
- `styles.css`: the height limit is `.shell:has(.chat)`, so the shell's markup and the other sections are untouched.
- A send request that fails puts the text back in the box, ahead of anything typed since, so nothing is retyped.
- Verification: manual rows extend §51, and screenshots use `npm run fake-claude` with headless Edge (no new dependency).

## Assumptions

- ASSUMED: Enter and Send do nothing until the conversation has loaded or failed to load (because a late load could overwrite or double a message just sent).
- ASSUMED: a loaded message still `pending` counts as a pending reply, shown until the section is reopened (because re-reading is T21).
- ASSUMED: a stored failed message shows "MILES couldn't reply." and a failed request "Couldn't send the message." (because wording per code is T21).
- ASSUMED: times show as 24-hour `HH:MM` with no date (because the issue asks for the time only).
- ASSUMED: a reply's `truncated` or `refused` outcome is not marked (because neither the issue nor the scope asks for it).
- ASSUMED: each heading under a reply is shown as the backend stores it, its full path ("Document > Gears"), not shortened (because cutting the text apart could misread a heading that holds ">").
