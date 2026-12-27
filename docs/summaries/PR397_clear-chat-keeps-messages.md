# PR #397: clearing the chat keeps the messages saved

Issue #325. Plan: `plan/issue-325-clear-chat-keeps-messages.md`. Review: one round, approved.

## 1. Criticality
Criticality: med
Rated: 0dc9542ae13589e9003752de51b02b27e6d70235

- Technical risk: med. The change spans the conversation service, a new route and the Chat screen. If it were wrong, a cleared chat could come back, or old messages could be sent to Claude with the next one (§4). Clearing only adds an empty row and deletes nothing, so no messages can be lost. Reverting the PR would put things right: the old code reads the same tables, and chats already cleared would stay stored.
- Design decisions: med. Emptying the chat no longer destroys the messages (§3.1), and the screen has no way to delete them for good (§3.2). The owner will notice this, but Chat otherwise works as before.
- Considered higher: high on both axes. Technical: it touches the owner's real messages, but only by keeping what used to be deleted. Design: it changes what one button does in a core part, not how Chat works.
- Criteria resting only on testing-table rows: none

## 2. What was built

### 2.1 Emptying the chat without losing it
The only way to get an empty chat was to delete the conversation for good. MILES is meant to look up old messages later (#219), so that would have thrown away what it needs. The button is now **clear chat**. It starts a new, empty conversation and leaves the old one stored. MILES always shows the newest conversation, so the chat is empty at once and still empty after a reload or restart. No database migration was needed.

Claude is only ever sent turns from the current conversation, so the next message starts afresh. The work is in `clear_conversation` (`src/miles/ai/conversation.py`), reached through `POST /api/chat/conversations`.

### 2.2 When clearing does nothing or is refused
Clearing an empty chat adds nothing, so repeated clears don't pile up empty conversations. While MILES is still answering, clearing is refused and the dialog says to try again once it has. The check and the new conversation happen under the same lock that sending uses, so a message can't slip in between.

### 2.3 The confirmation
The dialog stays, reworded: "The messages leave the screen and stay saved." It opens with the focus on `cancel`, so a stray Enter clears nothing, and it works with the keyboard alone. Answered questions leave the screen with the messages. Questions still waiting stay, along with any choice not yet sent.

### 2.4 Compared with the plan
Built as planned. One test was added after the first build: a read of the conversation that began before clearing must not bring the old messages back.

## 3. Design decisions

### 3.1 Clearing hides messages instead of deleting them
Before, the button removed every message for good. Now they leave the screen and stay in the database. This touches Chat, a core part. The owner chose it on 2026-12-25 (in the issue).

### 3.2 No button deletes messages for good
The delete route still exists, but only the API reaches it. The owner can't yet view, restore or search a cleared conversation in MILES either; the issue leaves that to #219. The issue chose this.

### 3.3 Details the planner assumed
- Only a pending reply in the current conversation blocks clearing.
- A window still showing a cleared conversation can retry a failed message in it, as before (§4.2).
- There is no shortcut or palette entry, because clearing isn't frequent. The button is reached with Tab.
- Nothing is announced after clearing.

## 4. Technical notes

1. **Deleting the newest conversation through the API brings the one before it back.** "Current" means the highest id. After a clear, deleting the new conversation would put the old messages back on screen, and the next message would send turns from them. No button does this. It's in `docs/architecture.md`.
2. **A window left open on a cleared chat can still retry a failed message.** The reply goes to the cleared conversation. If the retry can't be carried out, that window re-reads the current conversation and may go empty. Nothing stored is lost. It's in `docs/TODO.md`.
3. **The clear request takes no conversation id.** It always acts on the current conversation, so a stale window clears whatever is current now. Nothing is destroyed by that. It must be sent as JSON, which keeps out a plain form post from another website.
4. There is no new dependency, setting or table.

## 5. Check before deciding to merge

- That you're content with no button to delete messages for good (§3.2).
- The browser rows in §7 haven't been run on this branch, including the look of the button and dialog. They are due in `/autoship-land`. While writing this summary, the commands of rows 14 to 16 gave the expected output on Linux with the fake Claude, and row 17's tests passed.

## 6. Docs updated

- `docs/architecture.md`: clearing beside deleting, the route count, the dialog's name and the hazard in §4.1.
- `docs/conventions/backend.md`: the new route and its refusal.
- `docs/design.md`: the button, the dialog text and the focus rule.
- `docs/TODO.md`: four entries reworded for clearing, and one added for §4.2.
- `docs/TESTING_AND_EVALUATION.md` §51: nine rows reworded, and rows 14 to 17 and Q55 added. S20 now expects the older messages to load, because the old conversation still exists.

## 7. Manual testing for this branch

The setup is in `docs/TESTING_AND_EVALUATION.md` §51. Rows 14 to 16 need its Git Bash block. S rows start `npm run fake-claude` afresh (S13's command is there). Q rows start `npm run fake-claude -- --port 8775 --questions` afresh, unless they say "an empty start", which is explained there with commands A to E.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 14 | Clear: the chat is empty, and the old messages stay stored | `. "$TEMP/miles-chat/env.sh"; start clear; say hello a; post chat/conversations "{}"; get chat/conversations/current; get chat/conversations/1/messages; stop` | A reply and `200`, then `{"cleared":true} 200`, then `{"conversation_id":2,"messages":[],"older_before":null} 200`, then conversation 1 with `hello` and the canned reply, and `200` | cli | pending |
| 15 | Clearing an empty chat adds nothing | `. "$TEMP/miles-chat/env.sh"; start clearempty; post chat/conversations "{}"; get chat/conversations/current; say hello a; post chat/conversations "{}"; post chat/conversations "{}"; get chat/conversations/current; stop` | `{"cleared":true} 200`, then `"conversation_id":null`. After the reply, `{"cleared":true} 200` twice, then `"conversation_id":2` (not 3) with no messages | cli | pending |
| 16 | Clear is refused while a reply is being made | `. "$TEMP/miles-chat/env.sh"; start clearbusy --delay 5; say slow a & S=$!; sleep 2; post chat/conversations "{}"; wait $S; get chat/conversations/current; stop` | `{"detail":"MILES is still answering.","code":"reply_in_progress"} 409`, then the canned reply and `200`, then conversation 1 with both messages | cli | pending |
| 17 | The next message after clearing sends no earlier turns | `uv run --frozen pytest -q tests/test_ai_conversation.py -k clear` | The last line contains `4 passed` and no `failed` or `error` | cli | pending |
| S11 | Clear asks first | Send `hello`. Tab or Shift+Tab to `clear chat` and press Enter. Press Enter again. Open the dialog again and press Esc | The dialog opens with the outline on `cancel`. Enter and Esc each close it, the messages stay and the outline is back on `clear chat` | browser | pending |
| S12 | Clear empties the view | Send `hello`, open the dialog, press Shift+Tab to reach `clear`, then Enter. Send `again` | `clear` has the green outline before you press Enter. Then the conversation empties, the button goes and the focus is in the text box. `again` and its reply are the only messages, also after reloading the page | browser | pending |
| S15 | Clear is refused while a reply is being made | Start with `--delay 30`. Send `slow`, click `home`, click `chat`, then clear the chat and confirm | The dialog stays open with `MILES is still answering. Try again once it has.` in orange, and the message is kept | browser | pending |
| S19 | The heading, spend line and clear button share a row | Start with `npm run fake-claude -- --spend 80`. Send `hello`. Look at the top of the card with the window at 1280 x 800, then at 800 x 600 | At both sizes `Chat`, the orange spend line with its bar, and `clear chat` are in one row in that order, with the button at the far right. Nothing overlaps or is cut off; the spend text may wrap onto more lines | browser | pending |
| S20 | Messages stay when another window cleared the chat | Seed 30 messages with S13's command. Open `/chat` in two tabs. In the second, clear the chat and confirm. In the first, scroll to the top | In the first tab, `invented 1` to `invented 5` are added above, and `invented 6` to `invented 30` with their replies stay. `Couldn't load older messages.` doesn't show | browser | pending |
| S21 | A new conversation doesn't load the old one's messages | Seed 30 messages with S13's command. Open `/chat` in two tabs. In the second, clear the chat and confirm. In the first, without scrolling, send `mine`. Then press Page Up in the text box | In the first tab, `mine` and its reply are the only messages, before and after Page Up. `Couldn't load older messages.` doesn't show | browser | pending |
| Q45 | Clear keeps the waiting questions and picks | Press Esc, type `hello`, press Ctrl+Enter. Press `2`. Click `clear chat`, press Shift+Tab, then Enter. Then press Left | The conversation empties. The panel stays on `question 2 of 3` with the box in the focus, and Left shows question 1 with `[2] One hour` still `picked, not sent` | browser | pending |
| Q46 | The clear dialog's keys are its own | Press Esc, type `hello`, press Ctrl+Enter. Click `clear chat`, press `2`, Down, then Esc | The dialog closes and nothing else changes: `question 1 of 3`, `[1]` marked, nothing `picked, not sent`, and the label still `Choose an answer above` | browser | pending |
| Q47 | A question doesn't take the focus from "clear chat" | An empty start. Type `hello`, press Ctrl+Enter, press Shift+Tab until `clear chat` is outlined, run command B, wait 15 seconds, then press Enter | The outline stays on the button while the panel appears. Enter opens the dialog and answers nothing | browser | pending |
| Q55 | Clear takes the answered question, and a waiting one can still be answered | An empty start. Type `hello`, press Ctrl+Enter, run command B, wait 15 seconds, press `1`. Run command C and wait 15 seconds. Click `clear chat`, press Shift+Tab, then Enter. Wait a second, then press `2` | Before clearing, the conversation shows `hello`, its reply and `Is the lamp lit?` with `Your answer: [1] Yes`. After clearing it is empty, and the panel still shows `Which lamp first?`. After `2` that question is the only row, with `Your answer: [2] Lamp ii` | browser | pending |

### Verification run
- Skipped (--skip-verify)

## 8. Ready to merge? Suggested further changes?

Ready to merge, once the testing table has been run on the laptop. No further changes are needed on this branch.

## Cloud handoff
Issue: #325
PR: #397
Branch: feat/issue-325-clear-chat-keeps-messages
Base: main
Plan: plan/issue-325-clear-chat-keeps-messages.md
Reviewed: 94b6f01ce697d150385ed7ef56d300af3b03cb94
Needs Verify: none
