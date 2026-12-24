# PR #284: Chat spend line and status notices (issue #105, T20 of #17)

## 1. Criticality
Criticality: med

- Technical risk: med. The change spans the AI service, the chat status route, the Chat screen and a shared button style. If it were wrong, the owner could see a misleading figure or notice, or find `send` disabled when it should work. It stores nothing, sends nothing new and doesn't change how a call is budgeted or refused, so reverting the PR puts everything right. The key is touched only as a yes/no ("set but malformed"); a test checks that no part of it reaches the status answer.
- Design decisions: med. Chat now shows its running cost and explains why it can't send or is answering without the rules (§3.1 to §3.3). The owner will notice this but won't have to rethink how Chat works.
- Considered higher: high, because it concerns the Claude key and spending. It didn't apply: no key is stored, logged or shown, and the cap and hard stop are enforced by the server exactly as before.
- Criteria resting only on testing-table rows: none

## 2. What was built

It matches the [plan](../../plan/issue-105-chat-status-line.md), with no material divergence, and was approved in the first review round.

### 2.1 Seeing what Chat costs
Until now the monthly Claude budget was tracked but invisible in Chat, so shorter replies at the cap would have come without explanation. A small line to the right of the heading now reads, for example, "NZ$4.20 of NZ$30 this month (estimated)", over a thin bar that fills as the budget is used. From 80% it turns orange and adds "Close to the cap: 80% used." At the cap it says replies are shorter or, with the hard stop on, that MILES is paused until next month. The state is always in words as well as colour, and the bar has a name and value for screen readers.

The figure is read when Chat opens, then replaced by the one each send returns. If the opening read is slow and finishes after a send, the send's newer figure stays. (`ChatSpend.tsx`, used by `Chat.tsx`.)

### 2.2 Knowing why Chat can't send
Without a usable key, a message used to fail with only a general "Couldn't send the message." Now a notice above the text box says what is wrong, names `MILES_ANTHROPIC_API_KEY`, says to restart and points to the setup guide. `send` is disabled, Enter does nothing, typed text stays in the box and old conversation stays readable. The notice is attached to both the box and the button, so a screen reader reads the reason there.

A mistyped key gets different wording from a missing one, as the owner decided. The status route could not tell them apart, so the AI service now remembers that a key was set but malformed (`key_unusable`), and the route answers `bad_key`.

### 2.3 Knowing when MILES answers without the rules
If the system document is missing, empty, unreadable, too large or in an unsafe place, Chat still answers, but without the owner's rules. That was silent before. Each case now has its own sentence saying what is wrong and where the document belongs.

### 2.4 Trying it by hand
`npm run fake-claude -- --bad-key` starts the test app as if the key were malformed, next to the existing `--no-key`.

## 3. Design decisions

Chat is a core screen. All three change what it tells the owner, not how it answers.

### 3.1 Chat shows its cost all the time
- **Before:** no cost shown. **After:** always visible, quiet below 80% and orange from there.
- **Chosen by:** the issue. The look is a proposal the owner hasn't approved; screenshots are in the PR.

### 3.2 An unusable key blocks sending, and nothing else does
- **Before:** the owner could type and send, then got a failure. **After:** sending is disabled with the reason beside it, and a malformed key has its own message.
- **Chosen by:** the issue and the owner's decision of 2026-12-23. Three details are the planner's:
  - `ASSUMED:` "looks wrong" means a key MILES can't use at all (a space or odd character in it), not one Claude rejects. A rejected key is failure wording, which is T21.
  - `ASSUMED:` at the cap with the hard stop on, sending stays enabled and the server refuses. The alternative is to disable `send` there too.
  - `ASSUMED:` if the status can't be read, Chat says so and sending stays enabled, because the server still refuses what it must.

### 3.3 Chat says when it answers without the rules
- **Before:** silent. **After:** a plain line above the text box, with Chat still working.
- **Chosen by:** the issue. `ASSUMED:` the place is given in words ("active-system.md, in the systems folder of MILES's private folder"), because the issue forbids showing a path.

## 4. Technical notes

1. **The status is read once, on opening.** After fixing the document, reopen Chat to clear its notice. A key fix needs a restart as well.
2. **Sending before the status arrives.** If the owner sends in that short moment without a usable key, the server refuses and the text goes back in the box, with the general failure line. Nothing is lost or billed.
3. **The send route doesn't tell the two key problems apart.** It still answers `no_api_key` for a malformed key; only the status route says `bad_key`. The owner sees the right notice either way.
4. **Hard stop.** A refused send still shows only "Couldn't send the message.", though the spend line says MILES is paused. Failure wording is T21.
5. **Unsafe folder notice (reviewer, not blocking).** It always blames a folder inside the repository. In rare failures, such as when the safety check itself can't run, that may be the wrong cause. Users would be sent to check the wrong thing; nothing is exposed.
6. **Colour of "Couldn't check MILES's status." (reviewer, not blocking).** It uses the existing error style, so it is orange, although the issue keeps that colour for the warning and cap states. Chat's other failure lines already do the same.
7. **Shared style.** Any disabled button in the app now has a grey outline and muted text, not only `send`.

## 5. Check before merging

- The look, from the screenshots in the PR: the 80% warning, the cap and no key.
- Whether the three assumptions in §3.2 suit you. They are listed in `docs/TODO.md` to confirm, and none is costly to change later.

## 6. Docs updated

- `docs/setup/claude-api-key.md`: the status line was out of date, and a malformed key no longer looks like a missing one (reviewer's fixes 1 and 2).
- `docs/architecture.md`: `key_unusable` and `bad_key` (reviewer's fix 3), and how Chat uses the status.
- `docs/TODO.md`: assumptions for the owner to confirm, the unsafe-folder wording, and the chat failure wording now assigned to T21 alone. The branch had already removed the settled malformed-key question.
- `docs/TESTING_AND_EVALUATION.md` §51: rows N9 and N10 added, `--bad-key` added to row 12. The rows stay in this section because it already covers Chat and the issue asks for them there.
- `docs/design.md`: updated by the implementation (spend line, meter, notices, disabled button).

## 7. Manual testing for this branch

Rows N1 to N9 run in Git Bash from the worktree root, after `npm run setup`. For N1 to N7, build the UI (`npm run build`), start the script as the row says, and open `/chat` on **`http://127.0.0.1:8765`**, the script's own address. Stop it with Ctrl+C between rows. To use the UI dev server instead, add `--port 8775` to the script and open `/chat` on `http://localhost:5173`. N9 needs the setup block in `docs/TESTING_AND_EVALUATION.md` §51 first.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| N1 | The spend line when little is spent | `npm run fake-claude -- --spend 14`, open `/chat` | To the right of `Chat`: `NZ$4.20 of NZ$30 this month (estimated)` in muted text, over a thin bar with a short green part. No notice above the text box | browser | ✅ auto: muted `NZ$4.20 of NZ$30 this month (estimated)` right of the heading, short green bar, no notice, 0 console errors, gif 284-rowN1-spend-little.gif |
| N2 | The warning from 80% | `npm run fake-claude -- --spend 80`, open `/chat` | The line reads `NZ$24.00 of NZ$30 this month (estimated). Close to the cap: 80% used.` in orange. The meter is named `Claude spend this month` with the value 80 | browser | ✅ auto: expected line shown in orange; meter named `Claude spend this month`, value 80 of 100 (bar fill stays green), gif 284-rowN2-warning-80.gif |
| N3 | The cap, then the hard stop | `npm run fake-claude -- --spend 100`, open `/chat`. Then again with `--hard-stop` added | Orange, with a full bar: first ending `Cap reached: replies are shorter.`, then `Cap reached: MILES is paused until next month.` | browser | ✅ auto: orange line with a full bar (bar itself green), `Cap reached: replies are shorter.` then `Cap reached: MILES is paused until next month.`, gif 284-rowN3-cap-hardstop.gif |
| N4 | No key | `npm run fake-claude -- --no-key`, open `/chat`. Type `hello` and press Enter | A notice above the box says MILES has no Claude key, names `MILES_ANTHROPIC_API_KEY`, says to restart and points to `docs/setup/claude-api-key.md`. `send` is greyed out, nothing is sent and `hello` stays in the box | browser | ✅ auto: no-key notice with the variable, restart and guide; `send` disabled; Enter sent no request and `hello` stayed, gif 284-rowN4-no-key.gif |
| N5 | A key that looks wrong | `npm run fake-claude -- --bad-key`, open `/chat`. Type `hello` and press Enter | As N4, but the notice starts `The Claude key looks wrong`. No part of any key shows | browser | ✅ auto: notice starts `The Claude key looks wrong`, no key text on the page, `send` disabled, nothing sent, gif 284-rowN5-bad-key.gif |
| N6 | No document, or an empty one | `npm run fake-claude -- --folder "$TEMP/miles-doc"` (the folder must not exist yet), open `/chat`. In a second window delete `$TEMP/miles-doc/private/systems/active-system.md` and reload. Then `touch` it and reload | First `MILES has no system document`, then `Your system document is empty`. Both name `active-system.md` and the `systems` folder, with no path. A message still gets the canned reply | browser | ✅ auto: `MILES has no system document` then `Your system document is empty`, both naming the file and folder with no path; canned reply in both, gif 284-rowN6-no-doc-empty-doc.gif |
| N7 | A document that is too large, or can't be read | With N6's script running: `head -c 1048577 /dev/zero > "$TEMP/miles-doc/private/systems/active-system.md"` and reload. Then `rm` it, `mkdir` a folder with that name and reload | First `Your system document is too large`, then `MILES can't read your system document` | browser | ✅ auto: `Your system document is too large` then `MILES can't read your system document`, 0 console errors, gif 284-rowN7-too-large-unreadable.gif |
| N8 | The automated cases pass | `npm --prefix frontend test -- Chat` and `uv run pytest -q tests/test_api_chat.py tests/test_fake_claude_server.py` | Both end with everything passed and nothing failed | cli | ✅ auto: frontend 37 passed; pytest 122 passed (1 deprecation warning), 0 failed |
| N9 | The API tells a malformed key from no key | `. "$TEMP/miles-chat/env.sh"; start badkey --bad-key; get chat/status; say hello a; stop` | `"ai":"bad_key"` and `200`, with no part of a key, then `"code":"no_api_key"` and `409` | cli | ✅ auto: `"ai":"bad_key"` 200 with no key text, then `"code":"no_api_key"` 409 |
| N10 | The status can't be read | Start only the UI dev server (`npm --prefix frontend run dev -- --strictPort`), with no backend on port 8775, and open `/chat` on `http://localhost:5173` | `Couldn't check MILES's status.` in orange above the text box, no spend line, and `send` is not greyed out | browser | ✅ auto: orange `Couldn't check MILES's status.` above the box, no spend line, `send` enabled; 502s expected with no backend, gif 284-rowN10-status-unreadable.gif |

### Verification run
- Commit: b43f8c6 · Date: 2026-12-24 · Result: PASS
- ✅ 10 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

Covered by automated tests only: the spend line moving after a send (canned replies cost too little to show), the unsafe-folder notice (the script refuses such a folder), and old messages staying readable without a key.

## 8. Ready to merge? / Suggested further changes?

Ready to merge once Verify passes. No changes are needed on this branch. Possible follow-ups, both small: say why a send was refused at the hard stop (T21), and make the unsafe-folder notice less specific about the cause.
