# PR #270: the core Chat section (issue #104)

## 1. Criticality
Criticality: high

- Technical risk: med. The change is frontend only, with no migration or new dependency, and stores nothing in a new format, so reverting it would put things right. It is med because it took two review rounds and one criterion rests on a browser check. The main risk is paying twice for a message: a double press is blocked, and each send has its own token. Messages go to Claude through the existing route, which has the spend tracking and cap behaviour.
- Design decisions: high. The owner can talk to MILES in the app for the first time (§3.1), which is a core capability working end to end. Nothing about it is hard to undo.
- Look: **unconfirmed**. The owner hasn't approved it (`docs/design.md` and `docs/TODO.md` say so), but decided on 2026-12-23 that it can merge as a proposal. Styling alone doesn't raise the rating.
- Considered higher: no. Med was considered for design, because the chat API was already merged, but until now the owner had no screen to use it from.
- Criteria resting only on testing-table rows: S5 (the card fills the window and the page never scrolls; the automated test only reads the stylesheet)

### 1.1 Formal review checklist

- Confirm the design decisions in §3, above all that a reply is marked "advisory" and never presented as a rules result.
- Run S2 (send and advisory reply), S5 (only the conversation scrolls) and S7 (a failed send keeps the text).
- S9 passed in Chrome on 2026-12-24, with the fake Claude's 5-second reply delay instead of a throttled network.
- Look at the screenshots in the PR. The look can be adjusted after merging.

### 1.2 How it works now

You can ask MILES about your own system in the app. Open Chat, second in the navigation, and the cursor is already in the text box. Type and press Enter. Your message appears at once, and a line says MILES is thinking.

MILES picks the parts of your system document that seem relevant and sends them to Claude with your message and some recent conversation. The reply is stored and shown under your message.

Each such reply is marked "advisory": it is reasoned from the text of your rules, not checked by the rules engine. A line under it names the parts of the document used, so you can judge the answer.

There is one conversation, and it is still there when you come back. One message is answered at a time. If a message can't be sent, its text returns to the box. If MILES can't reply, the message is marked, but you can't retry it from the screen yet.

Still to come are the spend line, retry, delete, older messages, and answering MILES's questions.

You could adjust the look, the wording of the advisory label, how the document parts are named, and whether cut-off replies are marked.

## 2. What was built

### 2.1 The Chat screen

MILES could already answer messages, but only through its API. This PR adds the screen (`frontend/src/sections/Chat.tsx`): one card that fills the window, with the conversation above and the text box fixed below. Only the conversation scrolls, and it opens at the newest message.

It works without the mouse. Enter sends, Shift+Enter adds a line, and Page Up and Page Down scroll the conversation from the text box. Enter does nothing while the box is empty or a reply is pending.

### 2.2 When something goes wrong

If the request fails, "Couldn't send the message." appears and the text goes back in the box, ahead of anything typed since. If the message was stored but Claude couldn't answer, the message is marked "MILES couldn't reply." If the conversation can't be loaded, a line says so and sending still works.

### 2.3 Compared with the plan

Built as planned. Round 1 of the review found that the page itself scrolled once several replies overflowed, because hidden screen-reader text stretched it. The fix is one CSS line, now required by a test. A browser measurement at 800 x 600 gave a page height of 600 px, down from 1656. Round 2 approved.

## 3. Design decisions

### 3.1 The owner can talk to MILES in the app
Core. Before, there was only Home. Now Chat is the second section. Chosen by the issue.

### 3.2 Replies are labelled as advice, with their sources
Core, because rules are meant to be decided by code, not AI. The label and the "from:" line keep that visible. Chosen by the scope. Headings show their full path, which is long but can't be misread (planner, `ASSUMED:`).

### 3.3 One message at a time
Sending waits for the conversation to load and for any pending reply. A reply still pending when Chat opens blocks sending until Chat is reopened, because re-reading is T21 (planner, `ASSUMED:`).

### 3.4 Details left plain
Times have no date, failures have one general wording each, and cut-off or refused replies aren't marked (planner, `ASSUMED:`).

## 4. Technical notes

- **Model text is never interpreted.** It is rendered as plain text, so a reply can't inject HTML into the page. A test covers this.
- **The page height depends on two CSS rules** that jsdom can't check. If they broke, the text box would scroll out of view. `docs/architecture.md` ("The Chat section") explains them.
- **The status call has no user yet.** `getChatStatus` in `frontend/src/api/chat.ts` is there for T20.

## 5. Check before merging

- After a failed load, "Couldn't load the conversation." stays on screen even after a later send succeeds. Suggested for T21.
- The browser's default scroll bar, with arrows, shows inside the card. This is for the owner's look review.
- No test covers converting UTC to local time. If it were wrong, message times would be hours off.
- Remove `plan/issue-104-chat-section-screenshots/` with the plan at merge.

## 6. Docs updated

- `docs/architecture.md`: new "The Chat section", for the loading and page-height rules.
- `docs/TESTING_AND_EVALUATION.md` §51: rows S3, S5, S6 and S7 made easier to follow literally, plus the dev server option.
- `docs/TODO.md`: follow-ups from the review and the plan's assumptions; the failure-wording entry now names T20 and T21.
- `docs/design.md` already has the proposed look, from the build.

## 7. Manual testing for this branch

Before the rows: run `npm run build`, then start `npm run fake-claude` afresh for each row, and open `http://127.0.0.1:8765`. Stop it with Ctrl+C. The dev server at `http://localhost:5173` works too, with the script running on port 8765. Use only invented text.

| Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|
| S1: Chat is second and takes the focus | Open `/`, then Tab twice and press Enter | The navigation reads `home`, `chat`. Chat opens as one card filling the window, with the heading `Chat`, no messages, and the text box outlined in green with the focus | browser | ❌ auto: expected the navigation to read `home`, `chat`; saw `home`, `chat`, `calendar` (Calendar came with `main`). The rest matched: two Tabs then Enter opened Chat as one card, no messages, box outlined green with focus |
| S2: Enter sends; the reply is marked advisory | Type `what gear am I in?` and press Enter | The box empties. A `you` row with the time appears, then a `miles` row with `advisory` beside the name, the canned reply and a `from:` line naming `Gears`. The focus stays in the box. The advisory label's description reads `Reasoned from your rules text, not checked by the rules engine.` | browser | ✅ auto: box emptied, `you` and `miles` `advisory` rows with the time, canned reply, `from:` naming Gears, focus kept, description text matches |
| S3: Shift+Enter adds a line; an empty Enter does nothing | Press Enter on the empty box. Then type `one`, Shift+Enter, `two`, Enter | Nothing happens on the first Enter: no message row appears. Then one `you` row appears, with `one` and `two` on separate lines | browser | ✅ auto: empty Enter added no row; one `you` row with `one` and `two` on separate lines |
| S4: HTML and Markdown show as typed | Send `<b>bold</b> **stars**` | The row shows exactly those characters, with nothing bold | browser | ✅ auto: row shows `<b>bold</b> **stars**` as typed, nothing bold |
| S5: Only the conversation scrolls | Set the window to 800 x 600, send eight messages, then press Page Up and Page Down in the text box | The card fills the window below the navigation. The page has no scroll bar (`document.documentElement.scrollHeight` equals `clientHeight`) and the text box never moves. The newest message is in view after each send. Page Up and Page Down move the conversation | browser | ✅ auto: 800x600 viewport (same-origin iframe): `scrollHeight` 600 = `clientHeight` 600 and the box at the same place after all 8 sends, newest in view each time, Page Up/Down moved the conversation |
| S6: Reopening opens at the newest message | Set the window to 800 x 600 and send eight messages. Click `home`, then `chat` | The conversation is still there, scrolled to the newest message, with the focus in the box | browser | ✅ auto: 800x600 viewport (iframe), continued from the eight messages of S5: home then chat kept 16 rows, scrolled to newest, box focused |
| S7: A send that gets no answer keeps the text | Open `/chat`. Stop the script with Ctrl+C, then type `hello` in the open page and press Enter | `Couldn't send the message.` shows in orange above the box, and `hello` is back in the box | browser | ✅ auto: `Couldn't send the message.` in orange above the box, `hello` back in the box |
| S8: A failed reply is marked | Send `please fail` | Under your message: `MILES couldn't reply.` in orange | browser | ✅ auto: `MILES couldn't reply.` in orange under the message |
| S9: The waiting line and the double press | With the browser's network throttled to a slow setting, type `slow`, press Enter twice, then type `more` and press Enter | `MILES is thinking…` shows until the reply arrives. Only one `slow` message is sent, and `more` stays in the box | human | ✅ Claude in Chrome, `--delay 5` instead of throttling: one `slow` row after two Enters, `MILES is thinking…` until the reply, `more` stayed in the box unsent |

### Verification run
- Commit: a1b51d3 (the merge of `main`) · Date: 2026-12-24 · Result: FAILED, on S1's outdated wording only
- ✅ 7 · ❌ 1 · 👤 0 (S9 is counted under the separate run below)
- S1: the row expects the navigation to read `home`, `chat`, but `main` has since added `calendar` after them. Chat is still second and takes the focus, so the row's text needs updating, not the app.
- S9 is a `human` row and was not repeated on this commit. It passed on 2026-12-24 at 61445e4: Claude in Chrome against `npm run fake-claude -- --delay 5`. The network itself was not throttled, and messages were counted by the rows on screen.
- The run was made by the session that resolved the merge conflict, not by a tester who hadn't seen the code. Tested on the built UI, one fresh fake Claude per row on ports 8781 to 8788, except S6.
- S5 and S6 used a same-origin 800x600 iframe because the Chrome window would not resize. No GIFs were exported.

## 8. Recommendation

Ready to merge once the rows pass Verify, S5 above all, and the owner has done the formal review. No further changes are needed on this branch.
