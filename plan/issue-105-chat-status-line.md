# Chat spend line and status notices (issue #105)

## Source

Issue #105 (T20 of #17), including its "Owner decision (2026-12-23)". Scope
`plan/epics/issue-17-miles-chat-core/scope.md` §3.5 ("Status for the UI"), §3.10
("Spend line", "Notices", "Owner approval") and §4.5. `docs/design.md`.

## Acceptance criteria

From the issue:

- Frontend tests for `normal`, `warning`, `degraded` and `stopped`, for `no_key`, and for each document state.
- The meter has an accessible name and value; the warning isn't conveyed by colour alone.
- PR screenshots with the T18 script: the 80% warning, the cap, no key.
- Manual rows added to `docs/TESTING_AND_EVALUATION.md`.

Added from the owner decision:

- A Claude key that looks wrong gets its own message, separate from "no key". It says the key looks wrong, names the variable, says a restart is needed after fixing it, and points to `docs/setup/claude-api-key.md`. It never shows the key or any part of it.
- If the status API can't tell the two apart, it is added, with a backend test.
- The "Owner to decide" item about this in `docs/TODO.md` is removed.

## Approach

- `src/miles/ai/service.py`: `AIService` records that a key is set but unusable
  (the existing `InvalidApiKey` path in `build_ai_service`). Only a yes/no is
  kept, never the key or why.
- `src/miles/api/chat.py`: `GET /chat/status` reports `ai` as `ready`, `no_key`
  or `bad_key`. Send and retry are unchanged.
- `frontend/src/sections/ChatSpend.tsx` (new): the spend line and meter.
  `Chat.tsx` reads `GET /chat/status` on opening, takes the budget from each
  send, and shows the notices.
- Notices sit in the existing status region above the text box, so they are
  announced and the reason is next to the disabled button.
- A status answer that arrives after a send doesn't replace that send's budget,
  which is newer.
- `tests/fake_claude_server.py`: a `--bad-key` option, so the new notice can be
  checked by hand like the other states.

## Assumptions

- `ASSUMED: "looks wrong" means a key MILES can't use at all (a space or odd character in it), not one Claude rejects (because that is what the TODO item meant, and rejected-key wording is failure wording, T21).`
- `ASSUMED: the document notices say where it goes in words ("active-system.md, in the systems folder of MILES's private folder"), not as a path (because the issue forbids showing a file path).`
- `ASSUMED: with the hard stop on at the cap, sending stays enabled and the server refuses (because the issue asks for disabling only with an unusable key).`
- `ASSUMED: if the status can't be read, Chat says so and sending stays enabled (because the server still refuses what it must).`
