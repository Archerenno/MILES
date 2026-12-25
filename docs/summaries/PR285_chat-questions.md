# PR #285: questions in Chat (#107, T22 of epic #17)

## 1. Criticality
Criticality: high

- Technical risk: med. The change spans the ask service, its API and the Chat screen, and needed more than one review round. If it is wrong somewhere, an answer could be stored for a question you didn't mean, a private message could be stored as an answer, or a short answer could be sent to Claude. The faults of that kind found so far are fixed, each with tests (§4.1). No feature raises real questions yet, there is no migration, and reverting the PR would put things right.
- Design decisions: high. This is where MILES asking you something first works end to end on screen, the Chat text box now has two jobs, and every closed question also accepts your own words (§3.1 to §3.3).
- Considered higher: no level above high exists for a solo project, and no critical criterion is met. High was considered for technical risk, because a wrongly stored answer would survive a revert, but no feature raises real questions yet, so there is no real answer to damage. Med was considered for the design axis, because no feature raises a question yet. High was kept because this task completes the ask channel that later features will use without explaining it again.
- Criteria resting only on testing-table rows: none

### 1.1 Formal review checklist

These are your decisions already, so they aren't listed: a waiting question takes the text box; after Esc and one message the box returns to the question; Esc works while the questions load; a typed number means the position; every choice question offers "Other"; the 15-second re-read stays; the stale choices are fixed before merging (done, §4.1).

Decide:

- **The label while the questions load.** Should it be neutral, such as "Loading the questions"? Today it says "Message to MILES", then can change to "Answering: ..." with your text in the box. That is in tension with the rule that nothing arriving redirects typed text (§4.2).

Confirm, for "Other" (§3.3, §3.4):

- For a "2 / 4 / 6" question, typing `4` picks `[4] Other`, not the choice labelled "4".
- Once "Other" is picked, the box stays on that question, even when emptied, until you answer or press Esc. If the question times out meanwhile, nothing is sent, and the box stays on it until you press Esc or delete what you typed. If you press Esc while the pick is on its way, Esc wins.
- Own words that equal a listed choice count as that choice.
- No feature may name one of its own choices "Other".
- The answered row reads `Your own answer: ...`.

Confirm, for the rest:

- Typed text keeps its destination even if its question is resolved or times out; Enter then says so and sends nothing (§3.2).
- Enter does nothing until the questions have been read, or that read has failed (§3.2).
- The line "That isn't one of the choices." goes together with its list when the box moves on, and comes back if the box is aimed at that question again (§3.2).
- While your text still holds the box to a question that timed out, its choices stay listed (§3.2).
- You can answer while MILES is still writing a reply (§3.2).
- Esc pressed while the questions load stays in force if the read fails or finds nothing waiting (§3.2).
- With no usable key, Send is greyed out only while Enter would send a message (§3.6).
- A label equal to another choice's value is refused (§3.4).
- Answered questions can disappear when Chat is reopened (§3.5).

Check:

- Risky code: `target`, `held`, `own`, `left`, `shownNotice`, `change`, `send`, `sendAnswer` and the Esc branch of `onKeyDown` in `frontend/src/sections/Chat.tsx`, and `_answer_value`, `_match` and `own_words` in `src/miles/ai/ask.py`.
- Run rows Q2, Q11, Q12, Q13, Q17, Q18, Q20, Q21, Q23 and Q25 yourself. Q18 shows the label to decide on. Q9 needs a screen reader and is optional: an automated test checks the announced text.

### 1.2 How it works now

MILES can ask you something and get an answer without interrupting you. Questions appear in Chat among the messages. Some take free text. Others offer numbered choices, the last always "Other".

While a question waits, the text box answers the oldest one, and the label above names it. Type a number or a choice's name, or your own text if the question has no choices, and press Enter. If you pick "Other", the box empties and your next words are the answer. Code matches the answer, never Claude. If nothing matches, the choices are shown again and the question stays open.

To talk to MILES instead, press Esc. Your next message goes to MILES, then the box returns to the question. Once the questions have loaded, nothing that arrives or expires changes where typed text goes.

A question may have a time limit with a default. If time runs out, the default is used and Chat says so. Answering never needs a Claude key.

You could adjust how often Chat looks for new questions (15 seconds), what the label says during loading, and whether answered questions stay visible for longer. Notifications and speech come later (#73).

## 2. What was built, compared with the plan

### 2.1 Seeing questions

Until now a feature could store a question, but you had no way to see it. Chat now places questions in the conversation by time (`QuestionRow.tsx`). A waiting one has a green "waiting for your answer" mark and lists choices as `[1] Two hours`, ending with a numbered "Other". A resolved one shows your answer, your own answer after "Other", or the default that was used.

Chat reads questions when it opens, and reads waiting ones again every 15 seconds while the window is visible (`useQuestions.ts`). New ones are announced to screen readers. If a read fails, what is on screen stays and the next read tries again.

### 2.2 Answering

The text you type goes to the server unchanged, and the server decides what it matches. An answer that matches no choice shows the choices above the box and selects your text, so typing replaces it. The choices show only while the box is aimed at their question, so you never see one question's list while answering another. If sending an answer fails, the text stays in the box, and Chat checks the question's state before sending again.

If you change the box while an answer is being sent, the reply leaves what you typed alone: it doesn't clear it, select it or aim it somewhere else. If the question already has an outcome, Chat says so and stores nothing. Rows Q12 and Q23 cover a question that already has an outcome. The late replies need a slow reply at the right moment, so they have automated tests and no manual row.

Esc works even before the questions have loaded, and aims your next message at MILES, whether or not you have started typing. Text typed during loading without Esc goes to the oldest waiting question once they load (§4.2).

You can start an answer while a message to MILES is still being sent. If that message then fails, it isn't mixed into your answer: Chat says it couldn't be sent, and puts it back once the box is empty, or after your own answer if "Other" is picked. An automated test covers this; it needs a failure at the right moment, so it has no manual row.

### 2.3 Choices that are numbers

Previously a question offering "2 / 4 / 6" was refused, because "2" could mean the label or the second choice. The ask service now treats a typed number as a position first, so the question is allowed. Two choices that share a label or value are still refused.

### 2.4 Your own answer to a closed question

A fixed list can miss the answer you want to give. You asked for "Other" on every closed question. MILES adds it on the server after the feature's own choices, so no feature can leave it out, and it also appears on questions stored earlier.

Picking it, by number or by typing "other", stores nothing: the server replies that it needs your words (409 `other_needs_text`). The box empties, its label changes to `Your own answer to: ...`, and what you send next is stored as your answer. Inside that step a number is just text, unless it equals a listed choice. A typo such as `Othr` is still a mismatch, so it never becomes an answer by accident.

### 2.5 Divergence from the plan

"Other" goes beyond the issue, which allowed one change to the ask service. You asked for it, and the plan now includes it.

Seven behaviours are in the code but not in the plan. The issue asked for the first and fourth after the build, and review added the second and third:

- Esc works while the questions load.
- Text typed before the questions have loaded gets its fixed destination as soon as they load.
- A late reply to an answer leaves alone whatever you have typed since (§2.2).
- A mismatch's choices show only while the box is aimed at their question (§2.2).
- A message that fails while you are writing an answer is held back, then returned to the box (§2.2).
- Esc pressed during loading stays in force if the read fails or finds nothing waiting (§3.2).
- Without a key, Send stops messages only (§3.6).

The last two are assumptions, recorded in `docs/TODO.md`.

## 3. Design decisions

### 3.1 MILES can ask, and you answer in Chat

Component: Chat, the core way to talk to MILES. Before, Chat only carried your messages and the replies. Now it also holds questions from other parts of MILES. Chosen by the issue and the epic scope. The scope rejected a marker in the navigation, so you only notice a question while Chat is open, until #73.

### 3.2 One text box with two jobs

Component: the Chat text box. Before, Enter always sent a message to MILES. Now a waiting question takes the box, and the label says so. The issue chose this model and the Esc key. You confirmed on 2026-12-25 that a waiting question takes the box, and that after Esc and one message the box returns to it.

These are still assumptions (`ASSUMED:`):

- The destination is fixed once you type, until you empty the box, send, or press Esc. During the first load it is fixed only when that read ends (§4.2). After you pick "Other", emptying the box doesn't free it (§3.3). The alternative, always following the newest state, could send an answer to the wrong question.
- Enter does nothing until the questions have first been read, or that read has failed. Otherwise a quick "2" could go to Claude.
- You can answer while MILES is still writing a reply.
- Esc pressed while the questions load stays in force if the read then fails or finds nothing waiting, until you send a message, or press Esc again on an empty box, either during loading or with a question waiting. The alternative, forgetting the Esc, could store a private message as an answer.
- The line "That isn't one of the choices." goes with its list when the box moves on, because on its own it would read as being about the question now named. Both come back if the box is aimed at that question again, for example after Esc while the reply was on its way and Esc again.
- While text still holds the box to a question that timed out, its choices stay listed, because the box is still aimed there and the label says nothing is sent.

### 3.3 Every closed question accepts your own words

Component: the ask service and Chat, a core part, because every later feature that asks you something goes through it. Before, a closed question could only end in one of its choices. Now you can always answer something else, and each feature has to cope with that. You asked for "Other" itself. The details are the planner's assumptions:

- "Other" is reserved: a feature can't use it as a label or value of its own, because typing it would then name two choices.
- Own words that equal a listed choice, ignoring case, count as that choice. A feature can then rely on "none of the values" meaning a real own answer.
- Once "Other" is picked, the box stays on that question, also when emptied, until you answer or press Esc. If the question is resolved meanwhile, Enter sends nothing, and deleting what you typed releases the box. A box that was already empty stays on the question until you press Esc, or type and delete something (§4.2). Words meant for one question must never answer the next.
- If you press Esc while the pick is on its way, Esc wins.
- Marking an answer as "Other" changes nothing on a free-text question, which already takes your own words.
- The answered row reads `Your own answer: ...`, so it doesn't look like a listed choice.

### 3.4 A typed number means the position

Component: the ask service. With `[1] 2`, `[2] 4`, `[3] 6`, `[4] Other`, typing `2` picks "4". You decided this on 2026-12-22; the numbers in brackets are there to make it clear.

"Other" has a side effect here: typing `4` picks `[4] Other`, not the choice labelled "4". Nothing is stored by the slip, because the box asks for your words first, and typing `4` there does give the choice labelled "4".

The planner assumed that a label equal to another choice's value is still refused.

### 3.5 Which answered questions stay visible

Component: the conversation view. All waiting questions show. Answered ones show only if they were raised after the oldest loaded message, so with no conversation an answered question is gone after a reload. One that is answered or times out while you watch stays until you leave Chat. The answer itself is still stored. This was a planner assumption, because the API gives no start time for a conversation.

### 3.6 Without a key, only messages stop

Component: the Send button, a small part of Chat. On `main`, an unusable Claude key always greys out Send. With this PR it stays usable while the box is answering a question, and is greyed out when Enter would send a message. This is an assumption made during the build.

## 4. Technical notes

### 4.1 Risk: text going to the wrong place

These faults were found and fixed after the first build, each with tests:

- A second Enter could send an answer to the next question (`1b7f51f`).
- Text typed before the first load had no fixed destination (`1f11420`).
- Esc was ignored during the first load (`dd797b0`).
- A late reply to an answer could redirect, erase or select text typed for another question (`db07afe`).
- After a mismatch, the old question's choices could stay above the box once it had moved to the next question, for example after a timeout, or appear there when the reply came late. A number read from them would have been stored for the new question. You decided to fix this before merging (`15fb607`). Five new tests failed before the fix.

Review rounds, by stage:

- First build: the records disagree. One counted three rounds with the third approving, another one round with no declines.
- Esc during loading, up to `dd797b0`: one round, approved.
- "Other", up to `db07afe`: two rounds. The first declined, for the late "Other" reply and because the guard that keeps a private message out of an answer had no test. The second approved.
- Stale choices, up to `15fb607`: one round, approved. No code has changed since.

Any later change to the text box must keep the rule about where Enter goes, which is in `docs/architecture.md`.

### 4.2 Known gaps

For you to decide:

- **The label is briefly misleading during the first load.** Text typed then, without Esc, shows "Message to MILES" until the read ends. The label then becomes "Answering: ..." and the text is aimed at the oldest waiting question. Enter does nothing until then, so nothing can be sent while the label is wrong. A neutral label, such as "Loading the questions", would remove the misleading moment.

Lesser:

- After you pick "Other", an empty box stays on "No longer waiting" if the question times out before you type anything, until you press Esc, or type and delete something. The same happens if you delete your own answer while it is being sent and the reply is `already_resolved`; that case was found by reading the code, not run.
- "That question already has an outcome." names no question, so it can stay above the box after the box has moved on, until the next Enter or Esc. It lists no choices, so no number can be misread from it. "Couldn't send the answer." can stay in the same way; that was found by reading the code, not run.
- After Esc, the box can stay on "Message to MILES" when a later question arrives, until you press Esc or send a message. This happens if the question you left then times out, or if you pressed Esc during loading and nothing was waiting or the read failed.

All four are in `docs/TODO.md`.

### 4.3 What later features must handle

A feature that asks a closed question can now get back text that is none of its values. If it ignores that, it could misread your answer or fail on it. `own_words(question)` in `src/miles/ai/ask.py` returns your words, or nothing when a listed choice was the outcome. A default is always one of the listed values. This is in `docs/architecture.md`, and `docs/TODO.md` names #18, #43 and #73.

### 4.4 Overlap with sibling PRs

#105 (PR #284) is merged and combined with this branch. #106 (PR #300) is still an open draft, checked on 2026-12-26 at `007794c`. A trial merge of the two branches still conflicts in `frontend/src/sections/Chat.tsx`, `docs/architecture.md` and `docs/design.md`. Whichever merges later has to resolve that and keep the rule in §4.1.

### 4.5 Libraries and data

No new dependency, migration, route or Claude call. "Other" isn't stored with the question. The question routes now list "Other" as the last choice. The answer route accepts one new optional field, `other`, and has one new refusal, `other_needs_text`.

## 5. Check before merging

- The items in §1.1.
- The look of the question rows and the label. It is a proposal in `docs/design.md`. The screenshot in the PR shows the current screen, with "Other".
- `npm run check` passes at `15fb607` (3742 backend tests, 7 skipped; 696 frontend), and so does CI (backend and frontend). Every commit after it changes only docs.
- `main` hasn't been merged in since `1dd4afd`. A throwaway merge with `main` at `8fa88dc` on 2026-12-26 had no conflicts, and `npm run check` passed on the combined code (3854 backend tests, 7 skipped; 733 frontend). `main` has since gained PR #350 (`3faa8bf`). That still merges without conflicts, but the tests haven't run with it.
- Verify has not run on the current code (§7).

## 6. Docs updated

- `docs/architecture.md`: the ask service's number, overlap and "Other" rules, `own_words`, the answer route, how Chat fixes where Enter goes, what a late reply may change, and that a missing key stops only messages.
- `docs/design.md`: the look of questions, answer mode and "Other", when a mismatch's choices show, and when Send is greyed out.
- `docs/TODO.md`: what is left for you to confirm or decide, the gaps in §4.2, and what #18, #43 and #73 must handle. The entry asking #107 to handle a busy database is removed, because this PR does it.
- `docs/TESTING_AND_EVALUATION.md`: rows Q1 to Q25 in §51, and the ask service and question route rows in §34 and §38. The question rows use port 8775, because the script's default port is the one your own MILES uses.

The rows stay in that file rather than in `docs/manual-tests/`, because the issue names it and they extend existing sections.

## 7. Manual testing for this branch

Setup, all in `docs/TESTING_AND_EVALUATION.md`:

- Q rows: "Questions in Chat" in §51, which also has the command for Q7, Q13 and Q25. Unless a row says otherwise, build the UI, start `npm run fake-claude -- --port 8775 --questions` afresh and open `/chat`.
- A rows: the scripts in §34. Create them again, because `probe.py` has changed.
- B rows: the setup block in §38.

Compared with the last verification, at `6eba073`:

- **New:** Q17 to Q25, A4, A5, A6 and B2.
- **Changed:** Q1, Q3, Q8, Q16, A3 and B1. A3 and B1 are older rows that this branch changed, so they weren't in this table before.
- **Same text, but the code under them changed:** Q2, Q4 to Q7, Q9 to Q15, A1 and A2.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| Q1 | A waiting choice question | Open `/chat` | Three rows marked `waiting for your answer` in green. The first lists `[1] Two hours`, `[2] One hour`, `[3] No break`, `[4] Other`. The label above the focused box reads `Answering: How long a break before polishing the lamp?` | browser | pending |
| Q2 | One digit and Enter answers | Type `2`, press Enter | The first row shows `Your answer: [2] One hour`. The box empties and its label names the tide log question | browser | pending |
| Q3 | A mismatch shows the choices | Type `9`, press Enter | Above the box, `That isn't one of the choices.` in orange and the four numbered choices, ending `[4] Other`. The question is still waiting, and `9` is selected in the box | browser | pending |
| Q4 | Esc leaves answer mode and returns | Press Esc, then Esc again | The label reads `Message to MILES`, then `Answering: ...` again. The question stays waiting | browser | pending |
| Q5 | A message after Esc goes to MILES | Press Esc, type `hello`, press Enter | A `you` row and the canned reply appear. The box then answers the waiting question again | browser | pending |
| Q6 | A timeout shows the default | Wait 75 seconds with the page open and visible | The third row shows `Timed out, so the default was used: [2] No` | browser | pending |
| Q7 | A new question appears without a reload | Start with `--folder "$TEMP/miles-q7"` (new or empty) and without `--questions`, open `/chat`, then run the command under the table in §51. Wait 15 seconds | The question appears in the conversation as waiting, with no reload | browser | pending |
| Q8 | Answering needs no key | Start with `--no-key --questions`, type `1`, press Enter | A notice says MILES has no Claude key, and `send` is not greyed out while the box answers. The first row shows `Your answer: [1] Two hours` | browser | pending |
| Q9 | A new question is announced | With a screen reader on, repeat Q7 | It reads `MILES is waiting for your answer:` and the question | human | 👤 human |
| Q10 | A free-text question takes the text as typed | Type `1`, press Enter, type `Invented answer`, press Enter | The second row shows `Your answer: Invented answer` | browser | pending |
| Q11 | A second Enter doesn't answer the next question | Type `1` and press Enter twice quickly | The first row shows `Your answer: [1] Two hours`. The tide log question is still marked `waiting for your answer`, and no `you` row appears | browser | pending |
| Q12 | Text typed for a question that then times out is sent nowhere | Within 50 seconds of the start, answer the first question with `1` and the second with `Invented answer`. Type `1` without pressing Enter, wait until 75 seconds after the start, then press Enter. Then delete the `1` | The label changes to `No longer waiting, so nothing is sent: Water the ferns now? This one times out.` Enter shows `That question already has an outcome.` in orange, and no `you` row appears. The third row shows `Timed out, so the default was used: [2] No`. With the box empty the label reads `Message to MILES` | browser | pending |
| Q13 | A question arriving doesn't redirect a message being typed | Delete the `miles-q7` folder and start as in Q7. Type `hello` without pressing Enter, run the command under the table in §51, wait 15 seconds, then press Enter | The question appears, but the label stays `Message to MILES`. Enter sends `hello` as a `you` row with the canned reply. The label then reads `Answering: Is the lamp lit?` | browser | pending |
| Q14 | Esc aims text already typed at MILES | Type `hello`, press Esc, then press Enter | After Esc the label reads `Message to MILES` and `hello` is still in the box. Enter sends it as a `you` row, and the first question is still waiting | browser | pending |
| Q15 | Reloading keeps waiting questions, not answered ones with no conversation | Send no message. Type `2`, press Enter, then reload the page within 50 seconds of the start | Only the tide log and fern questions show, both waiting. The answered question is no longer listed | browser | pending |
| Q16 | A failed first read is shown | With no fake-Claude running, start only the UI dev server ("Local verification setup") and open `http://localhost:5173/chat` | `Couldn't load the questions.` shows in orange above the box, along with `Couldn't load the conversation.` and `Couldn't check MILES's status.` | browser | pending |
| Q17 | Esc while the questions load aims at MILES | In DevTools, under Network, add a custom throttling profile with 10000 ms latency and select it. Reload `/chat` and, as soon as the text box shows, press Esc. Once the questions show, type `hello` and press Enter. Then start the script afresh, reload, and this time type `hello` before pressing Esc, wait for the questions and press Enter | Both times the label still reads `Message to MILES` when the questions show, and Enter adds a `you` row `hello`, not an answer. The first question is still waiting | human | 👤 human |
| Q18 | Text typed while the questions load goes to the oldest question | Throttle the network as in Q17. Reload `/chat` and, as soon as the text box shows, type `2` and press Enter, without Esc. Wait for the questions, then press Enter again | The label reads `Message to MILES` while loading, and the first Enter does nothing. Once the questions show, the label reads `Answering: How long a break before polishing the lamp?` and `2` is still in the box. The second Enter shows `Your answer: [2] One hour`, and no `you` row appears | human | 👤 human |
| Q19 | With no key, `send` is greyed out only for messages | Start with `--no-key --questions`. Press Esc, type `hello` and press Enter. Then delete `hello` and press Esc again | After Esc the label reads `Message to MILES` and `send` is greyed out. Enter sends nothing: `hello` stays in the box and no `you` row appears. After the second Esc the label reads `Answering: ...` and `send` is no longer greyed out | browser | pending |
| Q20 | "Other" takes the owner's own words | Type `4`, press Enter. Then type `2`, press Enter | After the first Enter the box is empty, its label reads `Your own answer to: How long a break before polishing the lamp?` and the question is still waiting. After the second the first row shows `Your own answer: 2`, and the box moves to the tide log question | browser | pending |
| Q21 | Esc leaves "Other", and returning starts from the choices | Type `other`, press Enter. Press Esc, then Esc again. Type `2`, press Enter | The label reads `Your own answer to: ...`, then `Message to MILES`, then `Answering: ...`. The first row then shows `Your answer: [2] One hour` | browser | pending |
| Q22 | A typo is not an own answer | Type `Othr`, press Enter | `That isn't one of the choices.` with the four choices. The label still reads `Answering: ...` and the question is waiting | browser | pending |
| Q23 | A timeout while writing sends nothing | Within 50 seconds of the start, answer the first question with `1` and the second with `Invented answer`, then type `3` and press Enter. Wait until 75 seconds after the start, type `later` and press Enter | `3` is `Other` for the third question. After the timeout the label reads `No longer waiting, so nothing is sent: Water the ferns now? This one times out.`, Enter shows `That question already has an outcome.`, and no `you` row appears | browser | pending |
| Q24 | A failed own answer keeps the words | Type `4`, press Enter. In DevTools, under Network, select Offline. Type `Invented words`, press Enter. Select No throttling and press Enter again | Offline, `Couldn't send the answer.` shows and the words stay in the box. The second Enter shows `Your own answer: Invented words` | browser | pending |
| Q25 | A mismatch's choices go when the box moves to another question | Delete the `miles-q7` folder and start with `--folder "$TEMP/miles-q7" --questions`. Run the command under the table in §51, then open `/chat`. Within 50 seconds of the start, answer the first question with `1` and the second with `Invented answer`, then type `9` and press Enter. Wait until the label changes, at most 80 seconds after the start. Then delete the `9` | After Enter, `That isn't one of the choices.` shows above the box with `[1] Yes`, `[2] No`, `[3] Other`. The label then changes to `No longer waiting, so nothing is sent: Water the ferns now? This one times out.`, and the line and its choices still show. Once the box is empty the label reads `Answering: Is the lamp lit?`, and neither the line nor any choice shows above the box | browser | pending |
| A1 | Choices may be numbers, and a typed number means the position | `uv run --frozen python "$TEMP/miles-issue100/probe.py" digits` | `stored`, then `answered 4 2 owner`: `2` picked the second choice, "4" | cli | pending |
| A2 | Two equal labels are refused, and nothing is stored | `uv run --frozen python "$TEMP/miles-issue100/probe.py" overlap` | `the question is not valid: ambiguous_choices`, `stored questions: 0` | cli | pending |
| A3 | Text that names no choice leaves the question open | `uv run --frozen python "$TEMP/miles-issue100/probe.py" wrong` | `AnswerRefused question 1: no_matching_choice`, `pending None None None`, `stored`, `answered none  NONE  owner` (the typed text keeps its spaces) | cli | pending |
| A4 | Picking "Other" stores nothing; the words sent next are the answer | `uv run --frozen python "$TEMP/miles-issue100/probe.py" other` | `AnswerRefused question 1: other_needs_text` twice, `pending None None None`, `stored`, `answered Twenty minutes   Twenty minutes  owner` (the typed text keeps its spaces), `own words: Twenty minutes` | cli | pending |
| A5 | With "2 / 4 / 6", `4` is "Other", and `2` written for it means the choice "2" | `uv run --frozen python "$TEMP/miles-issue100/probe.py" listed` | `AnswerRefused question 1: other_needs_text`, `stored`, `answered 2 2 owner`, `own words: None` | cli | pending |
| A6 | A choice can't be called "Other" | `uv run --frozen python "$TEMP/miles-issue100/probe.py" reserved` | `the question is not valid: ambiguous_choices`, `stored questions: 0` | cli | pending |
| B1 | Text that names no choice gets the choices back, and the question stays open | `. "$TEMP/miles-issue101/env.sh"; start wrong; answer 1 later; answer 1 "two HOURS"; stop` | `409 no_matching_choice That isn't one of the choices.`, `choices: 1=Two hours 2=One hour 3=No break 4=Other`, then `200 #1 answered, value long, typed [two HOURS], by owner, matched Two hours` | cli | pending |
| B2 | "Other" is refused until the words are sent, which match no choice | `. "$TEMP/miles-issue101/env.sh"; start other; answer 1 4; answer 1 Other; send 1 '{"text": "2", "other": true}'; stop` | `409 other_needs_text Write your own answer for Other.` twice, then `200 #1 answered, value 2, typed [2], by owner, matched None` | cli | pending |

### Verification run
- Skipped (--skip-verify: this is a cloud run; Verify runs on the laptop)
- An earlier verification passed 17 rows at commit `6eba073`. The code has changed since, so those results no longer count.

## 8. Ready to merge?

Not yet: Verify still has to pass on the laptop, and you have the formal review in §1.1 to do.

No further change is needed before merging: the stale choices are fixed, and no known gap can store an answer for the wrong question. The neutral loading label (§4.2) is optional and can be a follow-up.

## Cloud handoff
Issue: #107
PR: #285
Branch: feat/issue-107-chat-questions
Base: main
Plan: plan/issue-107-chat-questions.md
Reviewed: 15fb60725dade4ef26139c4fb92448e55badb35c
Needs Verify: Q1, Q3, Q8, Q16, Q19, Q20, Q21, Q22, Q23, Q24, Q25, A3, A4, A5, A6, B1, B2
