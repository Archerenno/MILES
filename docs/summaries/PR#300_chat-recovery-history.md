# PR #300: Chat recovery and history

Issue #106 (T21 of epic #17). Plan: `plan/issue-106-chat-recovery-history.md`.

## 1. Criticality
Criticality: med

- Technical risk: med. Three review rounds asked for changes, fixed in `0057725`, `45e8342` and `f047201`. The owner approved a further round after the third, and its first review approved `f047201`. The work changes how the Chat screen keeps its messages in step with the server. If that is wrong, the owner sees a missing, doubled or stale message until Chat is reopened; the stored messages are untouched, so reverting the PR puts it right. Deletion is the one action that can't be undone, see "Considered higher".
- Design decisions: med. Chat gains recovery, deletion and history (§3.1 to §3.4). The owner will notice them, but how a chat works is the same.
- Considered higher: high, because "delete conversation" gives the owner a button that permanently removes real messages, and a revert wouldn't bring them back. It didn't apply because the only path to the delete request is pressing "delete" in a dialog that opens on "cancel", tests cover cancelling, Esc and confirming, and the server's delete route already exists and is unchanged. "Try again" can start a paid Claude call, but only one per press, and the server's existing budget checks apply.
- Criteria resting only on testing-table rows: S10, S11, S12 (the visible focus outline; tests cover where the focus is, not that the outline shows)

## 2. What was built

**A failed reply no longer means retyping.** Before, a message that failed showed only "MILES couldn't reply." and stayed that way. Now the line also gives the reason in plain words, such as no internet connection, a rejected key or a used-up budget, with a "try again" button below. Pressing it asks the server to answer the message it already holds. The reply replaces the failure, or the new reason replaces the old one. The wording is in `frontend/src/chat/failures.ts`.

**The conversation can be deleted.** A "delete conversation" button appears beside the heading once there are messages. It opens a confirmation (`frontend/src/chat/DeleteDialog.tsx`). After deleting, the view is empty and the next message starts a new conversation. The server refuses to delete while a reply is being made; the dialog then stays open and says so. A conversation that is already gone counts as deleted.

**Long conversations can be read back.** Chat opens with the newest 50 messages. Reaching the top loads the 50 before them, and what was in view stays put. If that load fails, a line says so, and scrolling up or Page Up at the top asks again.

**A reply that finishes while the owner is elsewhere appears.** Leaving Chat never stopped the server from finishing a reply, but on return the message looked stuck and blocked sending. Now, while a stored message waits for its reply and the window is visible, Chat reads the conversation again every 3 seconds. The timer stops when the reply arrives or the owner leaves the section.

**The view catches up when it was out of date.** The first review round added three cases:

- A waiting message further back than the newest 50 is looked up on its own page, so it resolves too.
- A send refused because another message is being answered makes Chat read the conversation again, so that other message shows.
- If the first load failed, the next successful send brings back the earlier messages and clears the error.

**It works alongside the spend line from #105.** That feature (PR #284) reached main while this one was in review. The thorough review declined with seven changes, made in `45e8342` together with the merge from main. The commit records these results: both features are kept, a retry now updates the spend line as a send does, the heading, spend line and delete button share one row, and the reason for a missing key now reads "MILES has no usable Claude API key", so it is also true of a malformed one. The normal review after that approved it.

**A conversation deleted in another window no longer breaks this one.** The last thorough review found two faults here. If the server answered a request for older messages with an empty page, the messages on screen were wiped. And when another conversation took the old one's place, Chat still used the old one's position for loading older messages. Commit `f047201` fixes both: an empty page leaves the screen as it is, a new conversation brings its own position, and older messages that arrive for a replaced conversation are thrown away. Each case has a regression test.

**Against the plan:** built as planned. The three catch-up cases were added to the plan during the first review, the #105 work came from the merge, and the handling of a replaced conversation was added after the last thorough review. Nothing in the issue is missing.

## 3. Design decisions

Chat is a core component. The issue asked for all of these unless noted.

### 3.1 A failed message can be answered again in place
Before, the owner had to type it again. Now one press (or Shift+Tab and Enter) retries it. `internal_error` and `reply_in_progress` also have wording, which the issue didn't list (`ASSUMED:` by the planner).

### 3.2 The owner can delete the whole conversation
Before, there was no way to do it on screen. It always asks first, and the focus starts on "cancel", so a stray Enter deletes nothing. Questions and recorded spend aren't touched. The button's place, at the far right of the heading row and away from "send", is `ASSUMED:`. So are the dialog's buttons: "delete" then "cancel", neither styled as the main one.

### 3.3 Waiting replies arrive by themselves
Before, Chat had to be reopened. The 3-second interval is `ASSUMED:`; the scope gives no value.

### 3.4 Older messages load on reaching the top
Before, only the newest 50 could be seen.

### 3.5 No shortcuts for the new actions
Neither "try again" nor "delete conversation" is in the command palette (`ASSUMED:`, because neither is frequent and the scope registers nothing). Both are reached with Tab.

## 4. Technical notes

- **Merging by id.** Every read after the first is merged with what is shown, by message id, so a page or re-read can't show a message twice. A mistake here would show as doubled, missing or out-of-order messages.
- **Late answers after a delete are dropped.** A counter goes up on each delete, and a read that began before it is thrown away. Without it, deleted messages could reappear on screen until Chat is reopened.
- **The older-page marker belongs to one conversation.** The marker is the message id where the next older page ends. If a stale one were used, older messages would be missing or the wrong ones requested. The result of a send carries no marker, which is why the first gap in §4.1 exists.
- **A deleted conversation normally answers "not found", not an empty page.** The owner then sees "Couldn't load older messages." (row S20). The empty page needs a delete that lands between two of the server's queries, so it can't be reproduced by hand and only the automated test covers it.
- **Scroll position is held by the code,** and the browser's own scroll anchoring is off for the conversation. jsdom has no layout, so only a browser shows whether it really holds (row S13).
- **Re-reads don't cost money.** They read local storage and never call Claude.
- No new dependency, schema change or backend change.

### 4.1 Known gaps, not blocking
All are in `docs/TODO.md`.

- If another window deleted the conversation and started a new one, a send from this window shows only its own message and reply. The new conversation's earlier messages can't be reached until Chat is reopened, and nothing says so.
- If the conversation is replaced while older messages are loading, the new one can't load its own older messages until that request ends. If the request fails, "Couldn't load older messages." shows against the new conversation until the next such load or a delete.
- A pending message older than the newest 50 isn't noticed when Chat *opens*. It takes retrying an old failed message, then leaving and returning before the reply.
- If another window empties the conversation while the delete dialog is open, the dialog reappears after the next message. Nothing is deleted without confirming.
- A send that fails with `internal_error` may already be stored, so a resend can show the text twice after reopening. This was so before the PR.
- When a reply appears through a re-read, the spend line isn't updated until the next send, retry or reopening of Chat.

## 5. Check before merging

- The look of the failed message, the dialog and the heading button is a proposal the owner hasn't approved (`docs/design.md`, "Chat").
- **Verify hasn't run on the current code.** S8 and S10 to S19 last passed on `1d41d05`, before the latest merge of main (`4725b85`) and the fix (`f047201`). All rows are reset to pending. S20 and S21 are new and have never been run.
- That the spend line follows a retry is covered only by an automated test: the fake replies cost less than a cent, so it can't be seen by hand.
- Main was merged again in `4725b85`, and the branch has everything on main as of this summary.
- On `f047201` the executor reported `npm run check` passing: 3637 backend tests passed and 7 were skipped, and 536 frontend tests passed. That was on Node 22, while the repo pins 26. The reviewer re-ran the frontend tests and the typecheck, and CI passed. None of this was re-run for the summary.

## 6. Docs updated

- `docs/TODO.md`: removed the items this PR resolves, and added the gaps in §4.1.
- `docs/architecture.md`, "The Chat section": when Chat reads the conversation, where the new files are, what happens when another conversation replaces the one shown, and what updates the spend line.
- `docs/TESTING_AND_EVALUATION.md`, "The Chat screen": S8 updated, S10 to S21 added, and the port for the UI dev server corrected. The rows stay in that file because the section already exists there and the issue names it.
- `docs/design.md`: the proposed look of the new parts (done with the code).

## 7. Manual testing for this branch

Setup: run `npm run build`, then start `npm run fake-claude` afresh for each row and open `http://127.0.0.1:8765`. With the UI dev server at `http://localhost:5173`, start the script with `npm run fake-claude -- --port 8775` instead, and use port 8775 in S13's command. For a delay, add `--delay N` after the `--`. Nothing is sent to Claude or billed.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| S8 | A failed reply is marked | On `/chat`, send `please fail` | Under your message: `MILES couldn't reply. Claude couldn't be reached. Check your internet connection.` in orange, then a `try again` button | browser | pending |
| S10 | Try again by keyboard | Send `please fail`, then press Shift+Tab until `try again` has the green outline, and press Enter | The failure and the button go, `MILES is thinking…` may show briefly, then the canned reply appears. Your message wasn't retyped and shows once. The focus is in the text box | browser | pending |
| S11 | Delete asks first | Send `hello`. Tab or Shift+Tab to `delete conversation` and press Enter. Press Enter again. Open the dialog again and press Esc | The dialog opens with the outline on `cancel`. Enter and Esc each close it, the messages stay and the outline is back on `delete conversation` | browser | pending |
| S12 | Delete empties the view | Send `hello`, open the dialog, press Shift+Tab to reach `delete`, then Enter. Send `again` | `delete` has the green outline before you press Enter. Then the conversation empties, the button goes and the focus is in the text box. `again` and its reply are the only messages, also after reloading the page | browser | pending |
| S13 | Older messages load at the top | In a second Git Bash window: `for i in $(seq 30); do curl -s -o /dev/null --json "{\"text\": \"invented $i\", \"client_token\": \"p$i\"}" http://127.0.0.1:8765/api/chat/messages; done`. Reload `/chat`, then scroll to the top (or hold Page Up in the text box) | It opens at `invented 30`, with `invented 6` the oldest. At the top, `invented 1` to `invented 5` are added above, each once, and the message that was at the top stays where it was. Every row is 30 messages and 30 replies in order | browser | pending |
| S14 | A reply that finishes while you're elsewhere appears | Start with `--delay 10`. Send `slow`, click `home` at once, then click `chat` | `slow` shows with `MILES is thinking…`. Within a few seconds of the ten being up, the reply appears without any key press | browser | pending |
| S15 | Delete is refused while a reply is being made | Start with `--delay 30`. Send `slow`, click `home`, click `chat`, then delete and confirm | The dialog stays open with `MILES is still answering. Try again once it has.` in orange, and the message is kept | browser | pending |
| S16 | A failed first load recovers after a send | Needs the UI dev server at `http://localhost:5173`. With the script stopped, open `/chat`. Start `npm run fake-claude -- --port 8775`, then in a second Git Bash window: `curl -s --json '{"text": "earlier", "client_token": "e1"}' http://127.0.0.1:8775/api/chat/messages`. In the open page, without reloading, send `later` | First `Couldn't load the conversation.` and `Couldn't check MILES's status.` in orange. After the send the first line goes (the second stays until Chat is reopened), and `earlier` and its reply show above `later` and its reply, each once | browser | pending |
| S17 | A send refused because another reply is being made catches up | Start with `--delay 20`. Open `/chat` in two tabs. Send `slow` in the first, then at once send `other` in the second and stay there | In the second tab, `Couldn't send the message.` shows in orange and `other` is back in the box. `slow` appears with `MILES is thinking…`, and its reply follows within a few seconds of the twenty being up, without a reload | browser | pending |
| S18 | Older messages that can't be loaded say so | Do S13 up to the reload, but don't scroll. Stop the script with Ctrl+C, then scroll to the top | `Couldn't load older messages.` in orange above the text box. The messages already shown stay | browser | pending |
| S19 | The heading, spend line and delete button share a row | Start with `npm run fake-claude -- --spend 80`. Send `hello`. Look at the top of the card with the window at 1280 x 800, then at 800 x 600 | At both sizes `Chat`, the orange spend line with its bar, and `delete conversation` are in one row in that order, with the button at the far right. Nothing overlaps or is cut off; the spend text may wrap onto more lines | browser | pending |
| S20 | Messages stay when another window deleted the conversation | Seed 30 messages with S13's command. Open `/chat` in two tabs. In the second, delete the conversation and confirm. In the first, scroll to the top | In the first tab, `Couldn't load older messages.` shows in orange above the text box, and `invented 6` to `invented 30` with their replies stay | browser | pending |
| S21 | A new conversation doesn't load the old one's messages | Seed 30 messages with S13's command. Open `/chat` in two tabs. In the second, delete the conversation and confirm. In the first, without scrolling, send `mine`. Then press Page Up in the text box | In the first tab, `mine` and its reply are the only messages, before and after Page Up. `Couldn't load older messages.` doesn't show | browser | pending |

### Verification run
- Skipped (this is a cloud run, and Verify runs later on the laptop)

## 8. Ready to merge?

Yes, once Verify passes on the laptop, S10 to S12 above all. No further changes are needed before merging; the gaps in §4.1 can wait.

## Cloud handoff
Issue: #106
PR: #300
Branch: feat/issue-106-chat-recovery-history
Base: main
Plan: plan/issue-106-chat-recovery-history.md
Reviewed: fb7f97e2da4c58e49c5afbce0459d9bf8370962b
Needs Verify: none
