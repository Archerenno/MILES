# PR #285: questions in Chat (#107, T22 of epic #17)

## 1. Criticality
Criticality: high

- Technical risk: med. The change spans the ask service, its API and the Chat screen, which it shares with #106, and it needed more than one review round. If it is subtly wrong, an answer could be stored for a question you didn't mean, words meant as an answer could go to Claude, or a key press could send too early or not at all (§4.1). A stored answer can't be changed. But no feature raises real questions yet, there is no migration, and reverting the PR would put things right.
- Design decisions: high. This is where MILES asking you something first works end to end on screen (§3.1). Every Chat message is now sent with Ctrl+Enter (§3.2). A waiting question takes over the text box (§3.3), several answers are checked before they are sent (§3.4), and every closed question also accepts your own words (§3.5).
- Considered higher: high for technical risk, because a wrongly stored answer would survive a revert. It doesn't apply while no feature raises real questions, so there is no real answer to damage. No critical criterion is met.
- Criteria resting only on testing-table rows: none

### 1.1 Formal review checklist

Your own decisions aren't listed: Ctrl+Enter to send a message, with Enter for a new line and nothing special on Shift+Enter, one question at a time, arrows or numbers, the box off while choices show, "Other" on every choice question, going back, the check before several answers are sent, the 15-second re-read, a typed number meaning the position, a waiting question taking over, and its return after Esc and one message.

Decide, most consequential first:

1. **With one question waiting, one press sends the answer for good.** That is a number key or Enter on a choice, or Ctrl+Enter on words you typed. There is no check, and a stored answer can't be changed (§3.4).
2. **Ctrl+Enter also takes and sends your words for a question, not only messages.** Enter starts a new line in every state of the box. You named only the message, so confirm this (§3.2).
3. **Picks you haven't confirmed are lost when you leave Chat, and a question that times out before the check is sent takes its default,** even if you had picked something else (§3.4).
4. **Esc turns words written for "Other", or for a free-text question, into a message to MILES.** The next Ctrl+Enter then sends them to Claude (§3.3).
5. **With no question waiting, nothing on screen names Ctrl+Enter.** If you are used to Enter, you just get a new line. Decide whether you want a small hint beside `send`, as a follow-up (§4.2).
6. **A large question leaves almost no conversation in sight,** even at 1280 x 800. Accept this for now, or ask for a change (§4.2).
7. **For 500 ms after the check opens, Enter doesn't send it, and for 500 ms after "try again" or a delete, neither Enter nor Ctrl+Enter answers a question.** Nothing on screen says so. A later second press can still send (§3.4, §4.2).
8. **Only Ctrl sends.** Cmd or Meta with Enter doesn't, and neither does Ctrl with Shift or Alt (§3.2).
9. **Text typed while the questions load stays a message to MILES,** and Ctrl+Enter does nothing until they have been read or the read has failed (§3.3).
10. **Once a set has held two questions, it ends in the check,** even if only one is left. Questions you skipped come straight up again after the send (§3.4).

Check:

- Risky code: `sync`, `remove`, `choose` and `leave` in `frontend/src/sections/questionSet.ts`; `send`, `answerWith` and `confirm` in `useQuestionBox.ts`; `send`, `escape`, `onKeyDown` and the focus effect in `Chat.tsx`; `isStray` in `useStrayEnter.ts`; `_answer_value`, `_match` and `own_words` in `src/miles/ai/ask.py`.
- Run these rows yourself: S2 and S3 for the keys, then Q14, Q15, Q18, Q27, Q30, Q34, Q36, Q38, Q44, Q51 and Q52. S9, Q17 and Q18 need a person, and Q9 needs a screen reader.

### 1.2 How it works now

In the text box, Ctrl+Enter sends and Enter starts a new line.

MILES can also ask you something. While a question waits, it shows in Chat directly above the box, one at a time, oldest first.

If it has choices, the box is off. Move with the up and down arrows and press Enter, or press the choice's number. The last choice is always "Other": pick it and type your own answer. A question without choices takes your words in the box.

A single question is answered at once. With several, your answers are held while you move between questions with the left and right arrows. A final list shows them, and Enter there sends them. Skipped questions stay waiting.

To message MILES instead, press Esc. After one message the question returns.

Code matches the answers, never Claude, and no Claude key is needed. If a question's time limit runs out, its default is used and Chat says so.

You could adjust how often Chat looks for questions (15 seconds), whether a single question needs a check, whether unsent picks are kept, whether the box names its send key, and how much room the conversation keeps. Notifications come later (#73).

## 2. What was built, compared with the plan

### 2.1 Seeing questions

A feature could already store a question, but you had no way to see it. Chat now has a panel between the conversation and the text box (`QuestionPanel.tsx`). It reads `waiting for your answer` in green, with `question 1 of 3` when there are several, then the question and its choices as `[1] Two hours`. No other waiting question shows anywhere. The last line lists the keys that work at that moment.

An answered question becomes a row in the conversation, placed by the time it was asked (`QuestionRow.tsx`): `Your answer: ...`, `Your own answer: ...` for "Other", or `Timed out, so the default was used: ...`.

Chat reads the questions when it opens, and the waiting ones again every 15 seconds while the window is visible (`useQuestions.ts`). A new one appears by itself and is announced to screen readers. It joins the end of the line and doesn't move you from the question you are on. If a read fails, what is on screen stays and the next read tries again.

### 2.2 Choosing and writing

While choices show, the text box is one dashed line that can't be typed in, `send` is greyed out, and the label reads `Choose an answer above`. The highlighted choice has a `›` and a green outline. A click also chooses.

Moving onto "Other", or pressing its number, turns the box on with the focus in it, labelled `Your own answer to: ...`. Up from the very start of the box goes back to the choices and keeps your words. A free-text question uses the box in the same way, labelled `Answering: ...`.

In the box, Ctrl+Enter or the button enters your words: it sends them if this is the only question, and holds them if there are several. Enter starts a new line, and the lines are kept in the check and in the conversation. The keys line reads `Ctrl+Enter sends` or `Ctrl+Enter takes your words`.

On the choices and the check, a held key chooses, moves or sends only once, so one long press can't answer two questions. Keys pressed while an answer is being sent, and the second click of a double click, do nothing.

### 2.3 Several questions

Each pick is marked `picked, not sent` and Chat goes on to the next question. Words count only once Ctrl+Enter, or the `next` button, takes them (`words taken, not sent`), and changing them needs it again. Left and Right move between questions, in the box only when the caret can't go further that way. There are buttons for the same moves.

After the last question comes `check your answers before they're sent`, which lists every question with its answer or `No answer, so it stays waiting.` Words you typed but didn't enter read `No answer: your words weren't entered with Ctrl+Enter. It stays waiting.` On this list, Enter or the `send 3 answers` button sends exactly that list, one at a time, oldest first. A question that arrives meanwhile isn't added to the send, and the panel says so. If a send fails, it stops there: stored answers show in the conversation, the rest stay listed, and Enter on the list tries again. Chat first reads the uncertain question again, so nothing is stored twice.

### 2.4 Messages, retry and delete beside a question

Esc leaves the question, and the panel then says how to get back. The next message goes to MILES, and the question returns. A message that fails while the box belongs to a question waits outside it and comes back when the box is free.

#106 added "try again", deleting the conversation and loading older messages to the same screen. Both features are kept in full. Deleting removes answered questions from the screen, but waiting ones and your picks stay. A question that arrives doesn't take the focus from those two buttons or from an open dialog. If you have scrolled up to read, an arriving question doesn't move the conversation.

### 2.5 The keys of the text box

The keys are the same whether the box holds a message or an answer. Ctrl+Enter does what the button beside the box does. Enter starts a new line, and Shift+Enter is left to the browser, which also starts one. Only new lines and spaces count as an empty box, so they are never sent.

Outside the box, Enter still chooses, sends from the check and works buttons. As such a press can put the focus into the box, an Enter still held, or a second press within half a second, adds no line there (`useStrayEnter.ts`). Typing or clicking in the box ends that wait.

### 2.6 Small windows

The conversation gives up its room first, then the list of choices scrolls, so the question, the buttons, the keys line and the box stay in sight at 800 x 600. In a window under 700 px high the box is one line while it takes an answer, and scrolls with the caret. A question too long to show scrolls by itself: Shift+Tab reaches it, and the keys line says so. The cost is in §4.2.

### 2.7 The ask service

A question offering "2 / 4 / 6" used to be refused, because `2` could mean the label or the second choice. A typed number now means the position first, so it is allowed. Two choices that share a label or value are still refused.

MILES adds "Other" on the server, so no feature can leave it out, and questions stored earlier have it too.

### 2.8 Divergence from the plan

None found: the plan holds your later requests and matches the code. Those requests go beyond the issue. They replace its typed answers and its list of valid choices after a mismatch, which can't happen in Chat any more, and "Other" adds to its "one change to the ask service".

The scope and tasks files of epic #17 still say that Enter sends. The plan records that your request overrides them.

## 3. Design decisions

The planner's assumptions are marked `ASSUMED:` in the plan. The ones that matter most are below.

### 3.1 MILES can ask, and you answer in Chat

Component: Chat, the core way to talk to MILES. Before, Chat carried only your messages and the replies. Now other parts of MILES can ask you something there. Chosen by the issue and the epic's scope, which rejected a marker outside Chat. So you notice a question only while Chat is open, until #73.

### 3.2 Ctrl+Enter sends, and Enter starts a new line

Component: the Chat text box, which every message goes through, also when no question waits. Before, Enter sent and Shift+Enter added a line. Now Ctrl+Enter sends and Enter adds a line. A message of several lines is easier to write, and one can't be sent by an early Enter, but each send takes two keys. You chose these keys.

Assumed:

- Ctrl+Enter also takes or sends your words for "Other" and for a free-text question, so the box has one rule. The alternative, Enter for answers and Ctrl+Enter for messages, would give the same box two rules.
- Ctrl alone sends: not Cmd or Meta, and not Ctrl with Shift or Alt.
- An Enter held or pressed twice quickly outside the box adds no line to it.

### 3.3 A waiting question takes over the text box

Component: the Chat text box. Before, whatever you sent from it was a message to MILES. Now a waiting question comes first, and the label says what the box is for. You chose this, with one question at a time, the arrow and number keys, and the box being off while choices show.

Assumed:

- Esc takes words written for a question along as a message to MILES. A numbered pick stays.
- Text you were already typing, also while the questions load, stays a message and keeps the box until it is sent or emptied. The alternative, giving it to the question that arrives, could store a private message as an answer.
- Ctrl+Enter sends no message until the questions have been read, or that read has failed.
- After Esc, a click on a choice still answers, unless a message is in the box.
- If a question stops waiting while you write its answer, your words stay in the box, labelled `No longer waiting, so nothing is sent: ...`. Nothing is sent until you empty the box or press Esc.

### 3.4 One question is sent at once, several are checked first

Component: answering, the core of this feature. You asked for the check when there are several questions. Assumed:

- A single question has no check: its number, Enter on a choice, or Ctrl+Enter on your words stores the answer for good. The alternative is a second key press for every question.
- A set that has held two questions always ends in the check, until nothing waits, so that a second press can't send the next one unread.
- Unsent picks are only on screen. Leaving Chat loses them, and the questions stay waiting. A time limit keeps running, and the default is used if it ends before you send.
- The check ignores Enter and its send button for 500 ms each time it comes up. For 500 ms after "try again" or a delete, Enter doesn't choose and Ctrl+Enter doesn't take or send words for a question. Number keys and messages don't wait.

### 3.5 Every closed question accepts your own words

Component: the ask service, which every later feature that asks you something goes through. Before, a closed question could end only in one of its choices. You asked for "Other". Assumed:

- A feature can't use "Other" as a label or value of its own.
- Own words that equal a listed choice, ignoring case, count as that choice. A feature can then rely on "none of the values" meaning a real own answer.

### 3.6 A typed number means the position

Component: the ask service. With `[1] 2`, `[2] 4`, `[3] 6`, `[4] Other`, pressing `2` picks "4", and pressing `4` opens "Other". You decided on positions on 2026-12-22, and the brackets are there to make it clear.

### 3.7 Which answered questions stay visible

Component: the conversation, a small part. Answered questions show if they were asked after the oldest message on screen, so older ones come in with older messages. One that is answered while you watch stays until you leave Chat or delete the conversation. With no conversation, answered questions are gone when Chat is reopened. The answers are still stored. Assumed, because the API gives no start time for a conversation.

## 4. Technical notes

### 4.1 Risk: text or a key press going to the wrong place

One box serves messages and answers, so the danger is a private answer sent to Claude, or an answer stored for the wrong question. The message and each question's words are kept apart in the code, and only your Esc moves words from one to the other. The box's keys are handled apart from the panel's, so Ctrl+Enter does nothing on the choices or the check. The set of questions is a pure reducer (`questionSet.ts`) with its own tests. Later changes to the box must keep this rule, which is in `docs/architecture.md`.

Review history:

- Up to the one-question panel, the rounds found the same kind of fault: a second key press, or a late reply, reaching the wrong question. All were fixed with tests.
- Panel: declined twice, for a click after Esc that could send your words to Claude, a stranded focus, a double press that skipped the check (`ea229ad`), and lines out of sight at 800 x 600 (`42a13fa`). Approved at `33d5276`, with PR #300 (#106) merged in.
- Keys of the text box: one round, approved at `fdb5f29`.

### 4.2 Known gaps

All are in `docs/TODO.md`. The reviewer judged none of them blocking.

**For your attention:**

- With no question waiting, nothing on screen names Ctrl+Enter, so Enter just gives a new line. The keys line names it only while the box holds an answer. A small hint beside `send` is a possible follow-up, for you to decide.
- Under a large question, such as one with six choices, the conversation shrinks to about 16 px, even at 1280 x 800. You can hardly read it until you answer or Tab into it, which gives it at least 64 px. From the box or the panel, Page Up and Page Down then move it only about 14 px. A fixed share for the conversation would take choices off a small window.

Lesser:

- While the focus is on "try again" or "delete conversation", the panel still says a number chooses, but it doesn't until the focus is back in the panel.
- If a question asked after the last message times out while you are scrolled up, the conversation jumps to its end.
- An arriving question takes the focus from the conversation area.
- If the desktop window's 800 x 600 includes its title bar, a very long question with six choices and no key loses a few pixels of the buttons and the keys line. This is the reviewer's estimate, not measured on Windows.
- If a question arrives while the command palette is open, and the lapse dialog is then opened from the palette, closing it leaves the focus on "log a lapse".
- On the last of several questions, two presses of Enter more than half a second apart send the answers if the first one chose a choice or pressed the `next` button. If you entered words with Ctrl+Enter, pressing Ctrl+Enter again sends nothing, because the check takes only Enter alone. A plain Enter after it does send.
- After Esc, the box can stay on "Message to MILES" when a later question arrives. This happens if the question you left times out, or if you pressed Esc during loading and nothing was waiting or the read failed. Another Esc or a sent message brings the question back.
- In a window under 700 px high the box stays one line while it takes an answer, so you see one line of a longer answer at a time. Two lines would cut the keys line by 13 px in the tightest state.
- After Ctrl+Enter takes your words, a quick plain Enter acts on the next question: it adds an empty line to its box, or picks its highlighted choice, unsent. Harmless, as the check still follows.
- A message that starts with blank lines is stored with them. Cosmetic.

### 4.3 What later features must handle

A closed question can now return text that is none of its values. A feature that ignores this could misread your answer or fail on it. `own_words(question)` in `src/miles/ai/ask.py` returns your words, or nothing when a listed choice was the outcome. A default is always a listed value. `docs/TODO.md` names #18, #43 and #73.

### 4.4 Libraries and data

No new dependency, migration, route or Claude call. Ctrl+Enter isn't in the shared action registry or the `?` help, because it acts only inside the box, like Chat's other keys. "Other" isn't stored with the question. The answer route has one new optional field, `other`, and one new refusal, `other_needs_text`.

## 5. Check before merging

- The items in §1.1.
- The look, a proposal in `docs/design.md`. The PR has screenshots of the panel and the check, neither of which shows the box's keys line.
- Nobody has run this on Windows, with a screen reader, or followed rows Q44 to Q54 as written. No row has been verified on the current code (§7).
- CI passes at `fdb5f29`; only docs have changed since. `main` is merged in up to `2364e7b`. It has since gained three merged PRs (#349, #361 and #376), which merge cleanly in a trial merge but haven't been tested together with this branch.

## 6. Docs updated

- `docs/architecture.md`: the parts of the Chat section and the rules for the box, its keys, focus, scrolling and sending; the ask service's number and "Other" rules; the answer route.
- `docs/design.md`: the text field's keys, the panel, choices, keys, check, labels, answered rows and small windows.
- `docs/TODO.md`: the gaps in §4.2, what is left for you to confirm, and what #18, #43 and #73 must handle.
- `docs/TESTING_AND_EVALUATION.md`: "Questions in Chat" in §51, the rows of "The Chat screen" and the notices that send from the box, and the ask service and question route rows in §34 and §38.
- `docs/manual-tests/chat-short-answers.md`: its messages are sent with Ctrl+Enter.

## 7. Manual testing for this branch

Setup, all in `docs/TESTING_AND_EVALUATION.md`:

- Q rows: "Questions in Chat" in §51. Build the UI (`npm run build`), start `npm run fake-claude -- --port 8775 --questions` afresh for each row and open `http://127.0.0.1:8775/chat`. The third question times out 60 seconds after the start, so do each row's first steps within 50 seconds. "The panel" is the block directly above the text box.
- "An empty start" means: delete the `miles-q7` folder in the temporary folder, start with `--folder "$TEMP/miles-q7"` and without `--questions`, and open `/chat`. Commands A to E are below the table.
- S rows: "The Chat screen" in §51. Start `npm run fake-claude` afresh for each row and open `http://127.0.0.1:8765`. N rows: "The spend line and notices" in §51, with the options in the row, at `http://127.0.0.1:8765/chat`. Stop each with Ctrl+C.
- In the Chat box, Ctrl+Enter sends and Enter starts a new line. Where a row says to send something, type it and press Ctrl+Enter.
- A rows: create the scripts in §34 again, because `probe.py` has changed.
- B rows: the setup block in §38.

Every row needs verifying: none has been run on the current code. Q3, Q22 and Q23 don't exist.

Rows S5, S10, S11, S12, S13, S17, S18, S20 and S21 of "The Chat screen" (§51) expect the same as before, but this branch changed the code under them (sending, scrolling, focus and failed messages). They are worth running again and aren't repeated here.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| S2 | Ctrl+Enter sends; the reply is marked advisory | Type `what gear am I in?` and press Ctrl+Enter | The box empties. A `you` row with the time appears, then a `miles` row with `advisory` beside the name, the canned reply and a `from:` line naming `Gears`. The focus stays in the box. The advisory label's description reads `Reasoned from your rules text, not checked by the rules engine.` | browser | pending |
| S3 | Enter starts a new line; only new lines send nothing | On the empty box press Enter twice, then Ctrl+Enter. Delete the two lines. Type `one`, press Enter, type `two`, press Shift+Enter, type `three`, then press Ctrl+Enter | The first two Enters only add lines, and Ctrl+Enter then adds no message row. Each later Enter starts a new line. Then one `you` row appears, with `one`, `two` and `three` on separate lines | browser | pending |
| S7 | A send that gets no answer keeps the text | Open `/chat`. Stop the script with Ctrl+C, then type `hello` in the open page and press Ctrl+Enter | `Couldn't send the message.` shows in orange above the box, and `hello` is back in the box | browser | pending |
| S9 | The waiting line and the double press | With the browser's network throttled to a slow setting, type `slow`, press Ctrl+Enter twice, then type `more` and press Ctrl+Enter | `MILES is thinking…` shows until the reply arrives. Only one `slow` message is sent, and `more` stays in the box | human | 👤 human |
| N4 | No key | `npm run fake-claude -- --no-key`. Type `hello` and press Ctrl+Enter | A notice above the box says MILES has no Claude key, names `MILES_ANTHROPIC_API_KEY`, says to restart and points to `docs/setup/claude-api-key.md`. `send` is greyed out, nothing is sent and `hello` stays in the box | browser | pending |
| N5 | A key that looks wrong | `npm run fake-claude -- --bad-key`. Type `hello` and press Ctrl+Enter | As N4, but the notice starts `The Claude key looks wrong`. No part of any key shows | browser | pending |
| Q1 | One waiting question, with its choices | Open `/chat` | Above the box, the panel reads `waiting for your answer` in green and `question 1 of 3`, then the first question and `[1] Two hours`, `[2] One hour`, `[3] No break`, `[4] Other`. `[1]` has a `›` and a green outline. The other two questions show nowhere. The box is one dashed line that can't be typed in, `send` is greyed out, and the label reads `Choose an answer above` | browser | pending |
| Q2 | A number chooses, and nothing is sent yet | Press `2` | The panel reads `question 2 of 3` with `What should the tide log say today?`. The box is two lines, has the focus and is labelled `Answering: What should the tide log say today?`. No row appears in the conversation | browser | pending |
| Q4 | Esc leaves the question and returns | Press Esc, then Esc again | First the label reads `Message to MILES`, the box can be typed in, no choice has a `›`, and the panel ends `Writing to MILES. Esc on an empty box returns to the question.` Then the label reads `Choose an answer above` and `[1]` has the `›` again | browser | pending |
| Q5 | A message after Esc goes to MILES | Press Esc, type `hello`, press Ctrl+Enter | A `you` row and the canned reply appear. The label then reads `Choose an answer above` again | browser | pending |
| Q6 | A timeout shows the default | Wait 75 seconds with the page open and visible | The conversation shows the fern question with `Timed out, so the default was used: [2] No`. The panel reads `question 1 of 2` | browser | pending |
| Q7 | A new question appears without a reload | An empty start, then run command A. Wait 15 seconds | The panel appears with `Is the lamp lit?`, with no reload and no `question 1 of` count. The box has the focus and is labelled `Answering: Is the lamp lit?` | browser | pending |
| Q8 | Answering needs no key | Start with `--no-key --questions`. Press `1`, type `Invented answer`, press Ctrl+Enter, press `1`, wait a second, then press Enter | A notice says MILES has no Claude key. The last Enter shows `3 answers saved.` to a screen reader, and three resolved questions appear in the conversation | browser | pending |
| Q9 | A new question is announced | With a screen reader on, repeat Q7 | It reads `MILES is waiting for your answer:` and the question | human | 👤 human |
| Q10 | A single free-text question is sent by Ctrl+Enter | An empty start, run command A, wait 15 seconds, type `1`, press Ctrl+Enter | The conversation shows `Is the lamp lit?` with `Your answer: 1`. The panel goes and the label reads `Message to MILES` | browser | pending |
| Q11 | A held key doesn't answer the next question | Hold Enter down for two seconds | The panel reads `question 2 of 3`, the box is empty, and no row appears in the conversation. Press Left: `[1] Two hours` reads `picked, not sent` | browser | pending |
| Q12 | Words for a question that times out are sent nowhere | Press Right twice, press `3`, type `later`. Wait until 75 seconds after the start, press Ctrl+Enter, then delete `later` | The label changes to `No longer waiting, so nothing is sent: Water the ferns now? This one times out.`, `later` stays in the box, and a line above reads `Timed out, so the default was used and nothing of yours was sent: Water the ferns now? This one times out.`. Ctrl+Enter adds `That question already has an outcome.` in orange and no `you` row. With the box empty the label reads `Answering: What should the tide log say today?` | browser | pending |
| Q13 | A question arriving doesn't redirect a message being typed | An empty start. Type `hello` without sending it, run command A, wait 15 seconds, then press Ctrl+Enter | The panel appears ending `Writing to MILES. Send or empty the box to answer.`, and the label stays `Message to MILES`. Ctrl+Enter sends `hello` as a `you` row with the canned reply. The label then reads `Answering: Is the lamp lit?` | browser | pending |
| Q14 | Esc takes words already typed to MILES | Press Right, type `hello`, press Esc, then press Ctrl+Enter | After Esc the label reads `Message to MILES` and `hello` is still in the box. Ctrl+Enter sends it as a `you` row. The box then answers the tide log question, empty | browser | pending |
| Q15 | Leaving Chat loses unsent picks | Press `2`, click `home`, then `chat` | The panel reads `question 1 of 3`, no choice reads `picked, not sent`, and no question is resolved | browser | pending |
| Q16 | A failed first read is shown | With no fake-Claude running, start only the UI dev server ("Local verification setup") and open `http://localhost:5173/chat` | `Couldn't load the questions.` shows in orange above the box, along with the lines saying the conversation and MILES's status couldn't be read | browser | pending |
| Q17 | Esc while the questions load aims at MILES | In DevTools, under Network, add a custom throttling profile with 10000 ms latency and select it. Reload `/chat` and, as soon as the text box shows, press Esc. Once the questions show, type `hello` and press Ctrl+Enter | The label reads `Message to MILES` while loading and still does when the panel shows. Ctrl+Enter adds a `you` row `hello`. No question is resolved | human | 👤 human |
| Q18 | Text typed while the questions load stays a message | Throttle the network as in Q17. Reload `/chat` and, as soon as the text box shows, type `2` and press Ctrl+Enter. Wait for the panel, then delete the `2` | The label reads `Message to MILES` while loading, and Ctrl+Enter does nothing. When the panel shows, the label still reads `Message to MILES` and `2` is still in the box. Once it is deleted the label reads `Choose an answer above` | human | 👤 human |
| Q19 | With no key, only messages are blocked | Start with `--no-key --questions`. Press Right. Press Esc, type `hello` and press Ctrl+Enter. Delete `hello` and press Esc | On the tide log question the `next` button is not greyed out. After the first Esc `send` is greyed out, and Ctrl+Enter leaves `hello` in the box with no `you` row. After the second Esc the label reads `Answering: ...` and `next` is not greyed out | browser | pending |
| Q20 | "Other" takes the owner's own words | Press `4`. Then type `2`, press Ctrl+Enter, press Left | After `4` the box is empty, has the focus and is labelled `Your own answer to: How long a break before polishing the lamp?`, with `[4] Other` marked. After Ctrl+Enter the panel reads `question 2 of 3`. After Left the box holds `2` and the panel reads `words taken, not sent` | browser | pending |
| Q21 | Up leaves "Other" and keeps the words | Press `4`, type `Seven`, press Home, press Up, then press Down | After Up, `[3] No break` is marked and the box is dashed and empty. After Down, `[4] Other` is marked and the box holds `Seven` and has the focus | browser | pending |
| Q24 | A failed send keeps the answers, and Enter tries again | Within 50 seconds of the start: press `1`, type `Invented words`, press Ctrl+Enter, press Right. In DevTools, under Network, select Offline and press Enter. Select No throttling and press Enter again | Offline, `Couldn't send the answer.` shows and the list still has both answers. The second Enter resolves both questions in the conversation, and the panel then shows the fern question | browser | pending |
| Q25 | A timed-out question's choices go | Press Right twice and wait 75 seconds after the start | `[1] Yes` and `[2] No` are gone from above the box. The panel shows `What should the tide log say today?` as `question 2 of 2`, and a line reads `Timed out, so the default was used and nothing of yours was sent: Water the ferns now? This one times out.` | browser | pending |
| Q26 | Arrows and Enter choose, and Left goes back | Press Down twice, press Enter, press Left | The `›` moves down with each press and Enter goes to `question 2 of 3`. Left (the box is empty) shows question 1 with `[3] No break` marked and reading `picked, not sent` | browser | pending |
| Q27 | Several answers are checked, then sent | Press `2`, type `Calm seas`, press Ctrl+Enter, press `1`. Read the list, then press Enter | The panel lists the three questions with `Your answer: [2] One hour`, `Your answer: Calm seas` and `Your answer: [1] Yes`, a `send 3 answers` button and `back`. Nothing is in the conversation until the last Enter, which adds all three with those answers | browser | pending |
| Q28 | Unanswered questions can be passed and stay waiting | Press Right three times, press Enter, then press Left | The list reads `No answer, so it stays waiting.` three times and `Nothing to send. Go back to answer.` Enter does nothing. Left shows question 3 | browser | pending |
| Q29 | In the box, Left and Right move the caret first | Press Right, type `abc`, press Left, press Right, press Right again | The first Left and Right only move the caret. The last Right, with the caret at the end, shows `question 3 of 3` | browser | pending |
| Q30 | A single choice question is sent at once | An empty start, run command B, wait 15 seconds, press `2` | With no other key, the conversation shows `Is the lamp lit?` with `Your answer: [2] No` and the panel goes | browser | pending |
| Q31 | A question arriving at the check isn't sent | Start with `--folder "$TEMP/miles-q7" --questions` (delete the folder first). Press `2`, Right, Right, run command A, wait 15 seconds, then press Enter | The list keeps three questions and adds `Another question has arrived. It isn't part of this send and comes up afterwards.` Enter resolves only the first question. The panel then shows `What should the tide log say today?` | browser | pending |
| Q32 | A double click chooses once | Double-click `[2] One hour` | The panel reads `question 2 of 3`, not 3 of 3 | browser | pending |
| Q33 | A failed message waits outside the question | Press Esc. In DevTools, under Network, select Offline. Type `hello`, press Ctrl+Enter. Then press Esc | After Ctrl+Enter the box is the question's again and a line reads `Couldn't send the message. It comes back when the box is free for a message: press Esc.` After Esc `hello` is in the box, labelled `Message to MILES` | browser | pending |
| Q34 | It fits the smallest window | Set the window to 800 x 600, then do Q27 up to the last Enter. Then start afresh, press `4`, look, and type `Seven`. Then an empty start, run command C, wait 15 seconds, press Down six times, then type `Seven` | The page has no scroll bar. Every time, `waiting for your answer` (or `check your answers before they're sent`), the question, the buttons if there are any, the whole keys line and the box can be seen, and the highlighted choice is whole, also with `Other` empty and typed. Only the list of choices or answers scrolls | browser | pending |
| Q35 | Focus isn't taken from a dialog | An empty start. Click `log a lapse`, run command B, wait 15 seconds, then press Esc | While the dialog is open the focus stays in it. The panel is there behind it | browser | pending |
| Q36 | A click after Esc returns the box to the question | Press Esc, click `[4] Other`, type `my own words`, press Ctrl+Enter | After the click the label reads `Your own answer to: How long a break before polishing the lamp?`. Ctrl+Enter adds no `you` row and the panel reads `question 2 of 3` | browser | pending |
| Q37 | A click leaves a typed message alone | Press Esc, type `private`, click `[2] One hour`, then type `!` | The panel stays on `question 1 of 3`, nothing reads `picked, not sent` and no row appears. The box reads `private!` | browser | pending |
| Q38 | A double press doesn't skip the check | Press `2`, type `Calm seas`, press Ctrl+Enter, press `1`, then at once press Enter. Wait a second and press Enter again | The first Enter does nothing: the list of answers stays and nothing is added to the conversation. The second adds all three | browser | pending |
| Q39 | A held number types nothing | Hold `2` down for two seconds, let go, then press `2` | While held, the panel reads `question 2 of 3` and the box stays empty. The new press types `2` | browser | pending |
| Q40 | The keys line with words typed | Press `4`, then type `Seven` | At first the line has `↑ back to the choices · ← → other questions`. With the word typed it has `at the start: ↑ choices, ← previous · at the end: → next` | browser | pending |
| Q41 | Closing the palette over a new question | An empty start. With the focus in the box, press Ctrl+K, run command B, wait 15 seconds, press Esc, then press `2` | After Esc `[1] Yes` has the thicker outline of the focused list. `2` adds `Your answer: [2] No` to the conversation | browser | pending |
| Q42 | Closing the lapse dialog over a new question | As Q41, but after Ctrl+K type `lapse` and press Enter before running the command | As Q41 | browser | pending |
| Q43 | A long question can all be read | Window at 800 x 600, an empty start, run command D, wait 15 seconds. Press Shift+Tab, then Down until the text ends at `END?`, then press Tab | At first the question shows from its start, with the choices and the keys line, which includes `Shift+Tab to read the whole question`. With the question focused the line starts `↑ ↓ scroll the question` and `[1]` stays highlighted. After Tab the choices have the focus again | browser | pending |
| Q44 | "Try again" under a waiting question | Press Esc, type `please fail`, press Ctrl+Enter. When the question has the box again, press Shift+Tab once, then press Enter twice quickly | Shift+Tab gives the conversation some room, with `try again` outlined. The first Enter retries and puts the focus back on the choices. The second does nothing: no question is answered or picked | browser | pending |
| Q45 | Delete keeps the waiting questions and picks | Press Esc, type `hello`, press Ctrl+Enter. Press `2`. Click `delete conversation`, press Shift+Tab, then Enter. Then press Left | The conversation empties. The panel stays on `question 2 of 3` with the box in the focus, and Left shows question 1 with `[2] One hour` still `picked, not sent` | browser | pending |
| Q46 | The delete dialog's keys are its own | Press Esc, type `hello`, press Ctrl+Enter. Click `delete conversation`, press `2`, Down, then Esc | The dialog closes and nothing else changes: `question 1 of 3`, `[1]` marked, nothing `picked, not sent`, and the label still `Choose an answer above` | browser | pending |
| Q47 | A question doesn't take the focus from "delete conversation" | An empty start. Type `hello`, press Ctrl+Enter, press Shift+Tab until `delete conversation` is outlined, run command B, wait 15 seconds, then press Enter | The outline stays on the button while the panel appears. Enter opens the dialog and answers nothing | browser | pending |
| Q48 | A paused long question says how to read it | Window at 800 x 600, an empty start, run command D, wait 15 seconds, press Esc | The panel ends `Writing to MILES. Esc on an empty box returns to the question. Shift+Tab reads the question.` and all of that line shows | browser | pending |
| Q49 | An older resolved question arrives with its page | An empty start. Type `one`, press Ctrl+Enter, run command B, wait 15 seconds, press `1`. Then run command E and reload. Scroll to the top | `one`, its reply and `Is the lamp lit?` are not there at first. At the top they are added above, with the question after `one`'s reply, and the message that was at the top stays where it was | browser | pending |
| Q50 | Reading back isn't interrupted | An empty start. Run command E, reload, scroll up to the middle, run command B and wait 15 seconds | The panel appears and the lines at the top of the conversation stay where they were | browser | pending |
| Q51 | Several lines in an answer are kept | Press `4`, type `one`, press Enter, type `two`, press Ctrl+Enter. Type `calm`, press Enter, type `seas`, press Ctrl+Enter. Press `1`, wait a second, then press Enter | Each Enter starts a new line and sends nothing. The list of answers, and then the conversation, show `one` above `two` and `calm` above `seas` | browser | pending |
| Q52 | A held or doubled Enter adds no line to the next box | Hold Enter down for two seconds, let go, and wait a second. Press Left, then press Enter twice quickly | Each time the panel reads `question 2 of 3` and the box stays empty, with the caret at its start | browser | pending |
| Q53 | Ctrl+Enter held on the last words doesn't send them | An empty start, run command A twice, wait 15 seconds. Type `aa`, press Ctrl+Enter, type `bb`, then hold Ctrl+Enter for two seconds, let go of Ctrl first and then of Enter | The list of both answers shows and nothing is added to the conversation | browser | pending |
| Q54 | The caret's line stays in view in a small window | Window at 800 x 600. Press `4`, type `one`, press Enter, `two`, Enter, `three`, then press Up twice and Down | The line with the caret can always be seen whole, and the keys line stays in sight | browser | pending |
| A1 | Choices may be numbers, and a typed number means the position | `uv run --frozen python "$TEMP/miles-issue100/probe.py" digits` | `stored`, then `answered 4 2 owner`: `2` picked the second choice, "4" | cli | pending |
| A2 | Two equal labels are refused, and nothing is stored | `uv run --frozen python "$TEMP/miles-issue100/probe.py" overlap` | `the question is not valid: ambiguous_choices`, `stored questions: 0` | cli | pending |
| A3 | Text that names no choice leaves the question open | `uv run --frozen python "$TEMP/miles-issue100/probe.py" wrong` | `AnswerRefused question 1: no_matching_choice`, `pending None None None`, `stored`, `answered none  NONE  owner` (the typed text keeps its spaces) | cli | pending |
| A4 | Picking "Other" stores nothing; the words sent next are the answer | `uv run --frozen python "$TEMP/miles-issue100/probe.py" other` | `AnswerRefused question 1: other_needs_text` twice, `pending None None None`, `stored`, `answered Twenty minutes   Twenty minutes  owner` (the typed text keeps its spaces), `own words: Twenty minutes` | cli | pending |
| A5 | With "2 / 4 / 6", `4` is "Other", and `2` written for it means the choice "2" | `uv run --frozen python "$TEMP/miles-issue100/probe.py" listed` | `AnswerRefused question 1: other_needs_text`, `stored`, `answered 2 2 owner`, `own words: None` | cli | pending |
| A6 | A choice can't be called "Other" | `uv run --frozen python "$TEMP/miles-issue100/probe.py" reserved` | `the question is not valid: ambiguous_choices`, `stored questions: 0` | cli | pending |
| B1 | Text that names no choice gets the choices back, and the question stays open | `. "$TEMP/miles-issue101/env.sh"; start wrong; answer 1 later; answer 1 "two HOURS"; stop` | `409 no_matching_choice That isn't one of the choices.`, `choices: 1=Two hours 2=One hour 3=No break 4=Other`, then `200 #1 answered, value long, typed [two HOURS], by owner, matched Two hours` | cli | pending |
| B2 | "Other" is refused until the words are sent, which match no choice | `. "$TEMP/miles-issue101/env.sh"; start other; answer 1 4; answer 1 Other; send 1 '{"text": "2", "other": true}'; stop` | `409 other_needs_text Write your own answer for Other.` twice, then `200 #1 answered, value 2, typed [2], by owner, matched None` | cli | pending |

The commands, from the worktree root in Git Bash. A raises a free-text question, B a choice question, C one with six choices, D one with a long question and E sends 30 messages:

```bash
export MILES_DB_PATH="$(cygpath -m "$TEMP")/miles-q7/miles.db"
# A
uv run python -c "from miles.ai.ask import raise_question; from miles.config import Settings; from miles.db import create_db_engine; raise_question(create_db_engine(Settings()), source='made_up', prompt='Is the lamp lit?')"
# B
uv run python -c "from miles.ai.ask import Choice, raise_question; from miles.config import Settings; from miles.db import create_db_engine; raise_question(create_db_engine(Settings()), source='made_up', prompt='Is the lamp lit?', choices=[Choice('y', 'Yes'), Choice('n', 'No')])"
# C
uv run python -c "from miles.ai.ask import Choice, raise_question; from miles.config import Settings; from miles.db import create_db_engine; raise_question(create_db_engine(Settings()), source='made_up', prompt='Which lamp first?', choices=[Choice(str(n), 'Lamp ' + 'i' * n) for n in range(1, 7)])"
# D
uv run python -c "from miles.ai.ask import Choice, raise_question; from miles.config import Settings; from miles.db import create_db_engine; raise_question(create_db_engine(Settings()), source='made_up', prompt='The lamp is being polished. ' * 40 + 'END?', choices=[Choice('y', 'Yes'), Choice('n', 'No')])"
# E
for i in $(seq 30); do curl -s -o /dev/null --json "{\"text\": \"invented $i\", \"client_token\": \"q$i\"}" http://127.0.0.1:8775/api/chat/messages; done
unset MILES_DB_PATH
```

### Verification run
- Skipped (--skip-verify: this is a cloud run; Verify runs on the laptop)

## 8. Ready to merge?

Not yet. Verify still has to pass on the laptop, and you have the formal review in §1.1 to do.

Suggested further changes: none are needed before merging, unless you decide otherwise on an item in §1.1. The two most worth a follow-up are a hint that names Ctrl+Enter beside `send`, and the conversation's room under a large question (§4.2).

## Cloud handoff
Issue: #107
PR: #285
Branch: feat/issue-107-chat-questions
Base: main
Plan: plan/issue-107-chat-questions.md
Reviewed: fdb5f29d7916c8b826aff450e5fda62e3452b88c
Needs Verify: S2, S3, S7, N4, N5, Q1, Q2, Q4, Q5, Q6, Q7, Q8, Q10, Q11, Q12, Q13, Q14, Q15, Q16, Q19, Q20, Q21, Q24, Q25, Q26, Q27, Q28, Q29, Q30, Q31, Q32, Q33, Q34, Q35, Q36, Q37, Q38, Q39, Q40, Q41, Q42, Q43, Q44, Q45, Q46, Q47, Q48, Q49, Q50, Q51, Q52, Q53, Q54, A1, A2, A3, A4, A5, A6, B1, B2
