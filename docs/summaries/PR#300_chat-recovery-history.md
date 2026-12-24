# PR #300: Chat recovery and history

Issue #106 (T21 of epic #17). Plan: `plan/issue-106-chat-recovery-history.md`.

## 1. Criticality
Criticality: med

- Technical risk: med. The latest review approved it with no declines, but the PR description records fixes from an earlier round (commit `0057725`). The work changes how the Chat screen keeps its messages in step with the server. If that is wrong, the owner sees a missing, doubled or stale message until Chat is reopened; the stored messages are untouched, so reverting the PR puts it right. Deletion is the one action that can't be undone, see "Considered higher".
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

**Against the plan:** built as planned. The three cases above were added to the plan during the review. Nothing in the issue is missing.

## 3. Design decisions

Chat is a core component. The issue asked for all of these unless noted.

### 3.1 A failed message can be answered again in place
Before, the owner had to type it again. Now one press (or Shift+Tab and Enter) retries it. `internal_error` and `reply_in_progress` also have wording, which the issue didn't list (`ASSUMED:` by the planner).

### 3.2 The owner can delete the whole conversation
Before, there was no way to do it on screen. It always asks first, and the focus starts on "cancel", so a stray Enter deletes nothing. Questions and recorded spend aren't touched. The button's place, right of the heading and away from "send", is `ASSUMED:`.

### 3.3 Waiting replies arrive by themselves
Before, Chat had to be reopened. The 3-second interval is `ASSUMED:`; the scope gives no value.

### 3.4 Older messages load on reaching the top
Before, only the newest 50 could be seen.

### 3.5 No shortcuts for the new actions
Neither "try again" nor "delete conversation" is in the command palette (`ASSUMED:`, because neither is frequent and the scope registers nothing). Both are reached with Tab.

## 4. Technical notes

- **Merging by id.** Every read after the first is merged with what is shown, by message id, so a page or re-read can't show a message twice. A mistake here would show as doubled, missing or out-of-order messages.
- **Late answers after a delete are dropped.** A counter goes up on each delete, and a read that began before it is thrown away. Without it, deleted messages could reappear on screen until Chat is reopened.
- **Scroll position is held by the code,** and the browser's own scroll anchoring is off for the conversation. jsdom has no layout, so only a browser shows whether it really holds (row S13).
- **Re-reads don't cost money.** They read local storage and never call Claude.
- No new dependency, schema change or backend change.

### 4.1 Known gaps, not blocking
All three are in `docs/TODO.md`.

- A pending message older than the newest 50 isn't noticed when Chat *opens*. It takes retrying an old failed message, then leaving and returning before the reply.
- If another window empties the conversation while the delete dialog is open, the dialog reappears after the next message. Nothing is deleted without confirming.
- A send that fails with `internal_error` may already be stored, so a resend can show the text twice after reopening. This was so before the PR.

## 5. Check before merging

- The look of the failed message, the dialog and the heading button is a proposal the owner hasn't approved (`docs/design.md`, "Chat").
- Rows S16 to S18 were written for this summary and haven't been run by anyone yet.
- `origin/main`, including #105 (PR #284), was merged into this branch. The conflicts in `Chat.tsx`, `styles.css`, `docs/design.md` and `docs/TODO.md` were resolved by keeping both features, and the checks were run on the merged result.

## 6. Docs updated

- `docs/TODO.md`: removed the three items this PR resolves, and added the gaps in §4.1.
- `docs/architecture.md`, "The Chat section": when Chat reads the conversation, and where the new files are.
- `docs/TESTING_AND_EVALUATION.md`, "The Chat screen": S16 to S18 added, the outline added to S12, and the port for the UI dev server corrected. The rows stay in that file because the section already exists there and the issue names it.
- `docs/design.md`: the proposed look of the new parts (done with the code).

## 7. Manual testing for this branch

Setup: run `npm run build`, then start `npm run fake-claude` afresh for each row and open `http://127.0.0.1:8765`. With the UI dev server at `http://localhost:5173`, start the script with `npm run fake-claude -- --port 8775` instead, and use port 8775 in S13's command. For a delay, add `--delay N` after the `--`. Nothing is sent to Claude or billed.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| S8 | A failed reply is marked | On `/chat`, send `please fail` | Under your message: `MILES couldn't reply. Claude couldn't be reached. Check your internet connection.` in orange, then a `try again` button | browser | ✅ auto: failure line in orange with the expected wording, `try again` below; 0 console errors, gif 300-row1-failed-reply.gif |
| S10 | Try again by keyboard | Send `please fail`, then press Shift+Tab until `try again` has the green outline, and press Enter | The failure and the button go, `MILES is thinking…` may show briefly, then the canned reply appears. Your message wasn't retyped and shows once. The focus is in the text box | browser | ✅ auto: green outline on `try again`; Enter removed failure and button, canned reply appeared, `please fail` shown once, focus in text box; gif 300-row2-try-again.gif |
| S11 | Delete asks first | Send `hello`. Tab or Shift+Tab to `delete conversation` and press Enter. Press Enter again. Open the dialog again and press Esc | The dialog opens with the outline on `cancel`. Enter and Esc each close it, the messages stay and the outline is back on `delete conversation` | browser | ✅ auto: dialog opened with outline on `cancel`; Enter and Esc each closed it, messages stayed, outline back on `delete conversation`, no DELETE sent; gif 300-row3-delete-asks.gif |
| S12 | Delete empties the view | Send `hello`, open the dialog, press Shift+Tab to reach `delete`, then Enter. Send `again` | `delete` has the green outline before you press Enter. Then the conversation empties, the button goes and the focus is in the text box. `again` and its reply are the only messages, also after reloading the page | browser | ✅ auto: green outline on `delete`; conversation emptied, button gone, focus in text box; only `again` and its reply, also after reload; gif 300-row4-delete-empties.gif |
| S13 | Older messages load at the top | In a second Git Bash window: `for i in $(seq 30); do curl -s -o /dev/null --json "{\"text\": \"invented $i\", \"client_token\": \"p$i\"}" http://127.0.0.1:8765/api/chat/messages; done`. Reload `/chat`, then scroll to the top (or hold Page Up in the text box) | It opens at `invented 30`, with `invented 6` the oldest. At the top, `invented 1` to `invented 5` are added above, each once, and the message that was at the top stays where it was. Every row is 30 messages and 30 replies in order | browser | ✅ auto: opened at `invented 30` with `invented 6` oldest; 1 to 5 added above with `invented 6` still at the top of the view; 30 messages and 30 replies in order; gif 300-row5-older-pages.gif |
| S14 | A reply that finishes while you're elsewhere appears | Start with `--delay 10`. Send `slow`, click `home` at once, then click `chat` | `slow` shows with `MILES is thinking…`. Within a few seconds of the ten being up, the reply appears without any key press | browser | ✅ auto: `slow` shown with `MILES is thinking…`; reply appeared with no key press; gif 300-row6-reply-while-away.gif |
| S15 | Delete is refused while a reply is being made | Start with `--delay 30`. Send `slow`, click `home`, click `chat`, then delete and confirm | The dialog stays open with `MILES is still answering. Try again once it has.` in orange, and the message is kept | browser | ✅ auto: dialog stayed open with `MILES is still answering. Try again once it has.` in orange (DELETE 409), message kept; gif 300-row7-delete-refused.gif |
| S16 | A failed first load recovers after a send | Needs the UI dev server at `http://localhost:5173`. With the script stopped, open `/chat`. Start `npm run fake-claude -- --port 8775`, then in a second Git Bash window: `curl -s --json '{"text": "earlier", "client_token": "e1"}' http://127.0.0.1:8775/api/chat/messages`. In the open page, without reloading, send `later` | First `Couldn't load the conversation.` in orange. After the send that line goes, and `earlier` and its reply show above `later` and its reply, each once | browser | ✅ auto: `Couldn't load the conversation.` in orange, gone after the send; `earlier` and `later` with replies, each once; gif 300-row8-first-load-recovers.gif |
| S17 | A send refused because another reply is being made catches up | Start with `--delay 20`. Open `/chat` in two tabs. Send `slow` in the first, then at once send `other` in the second and stay there | In the second tab, `Couldn't send the message.` shows in orange and `other` is back in the box. `slow` appears with `MILES is thinking…`, and its reply follows within a few seconds of the twenty being up, without a reload | browser | ✅ auto: `Couldn't send the message.` in orange, `other` back in the box, `slow` with `MILES is thinking…`, reply followed without reload; gif 300-row9-refused-send-catches-up.gif |
| S18 | Older messages that can't be loaded say so | Do S13 up to the reload, but don't scroll. Stop the script with Ctrl+C, then scroll to the top | `Couldn't load older messages.` in orange above the text box. The messages already shown stay | browser | ✅ auto: `Couldn't load older messages.` in orange above the text box, shown messages stayed; gif 300-row10-older-load-fails.gif |
### Verification run
- Commit: 16bea42 · Date: 2026-12-24 · Result: PASS
- ✅ 10 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)
- Run against the UI dev server at `http://localhost:5173` with the fake-Claude backend on port 8775.

## 8. Ready to merge?

Yes, once Verify passes, S10 to S12 above all. No further changes are needed before merging; the gaps in §4.1 can wait.
