# PR #285: questions in Chat (#107, T22 of epic #17)

## 1. Criticality
Criticality: high

- Technical risk: med. The change spans the ask service and the Chat screen, and the PR has had more than one review round. Three faults that could aim text at the wrong place were fixed after the first build (§4.1). If it is still wrong somewhere, an answer could be stored for a question you didn't mean, a private message could be stored as an answer, or a short answer could be sent to Claude. No feature raises real questions yet, there is no migration, and reverting the PR would put things right.
- Design decisions: high. This is where MILES asking you something first works end to end on screen, and the Chat text box now has two jobs (§3.1, §3.2).
- Considered higher: no level above high exists for a solo project, and no critical criterion is met. Med was considered for the design axis, because no feature raises a question yet. High was kept because this task completes the ask channel that later features will use without explaining it again.
- Criteria resting only on testing-table rows: none

### 1.1 Formal review checklist

You confirmed two decisions on 2026-12-25, so they aren't listed: a waiting question takes the text box, and after Esc and one message the box returns to the question.

Decide:

- **The label while the questions load** (§4.2). Should it be neutral, such as "Loading the questions"? Today it says "Message to MILES", then can change to "Answering: ..." with your text in the box. That is in tension with the rule that nothing arriving redirects typed text.

Confirm:

- Typed text keeps its destination even if its question is resolved or times out; Enter then says so and sends nothing (§3.2).
- Enter does nothing until the questions have been read, or that read has failed (§3.2).
- You can answer while MILES is still writing a reply (§3.2).
- Esc pressed while the questions load stays in force if the read fails or finds nothing waiting (§3.2).
- With no usable key, Send is greyed out only while Enter would send a message (§3.5).
- A label equal to another choice's value is refused (§3.3). That a typed number means the position is already your decision.
- Answered questions can disappear when Chat is reopened (§3.4).

Check:

- Risky code: `target`, `held`, `left`, `send`, `sendAnswer` and the Esc branch of `onKeyDown` in `frontend/src/sections/Chat.tsx`, and `_match` in `src/miles/ai/ask.py`.
- Run rows Q2, Q4, Q11, Q12, Q13, Q17 and Q18 yourself. Q18 shows the label to decide on. Q9 needs a screen reader and is optional: an automated test checks the announced text.

### 1.2 How it works now

MILES can ask you something and get a definite answer without interrupting you. Questions appear in Chat among the messages, marked as waiting. Some offer numbered choices; others take free text.

While a question waits, the text box answers the oldest one, and the label above the box names it. Type a number, a choice's name or your own text, and press Enter. Code matches the answer, never Claude. If nothing matches, the choices are shown again and the question stays open. Then the next waiting question takes its turn.

To talk to MILES instead, press Esc, even while the questions are still loading. Your next message goes to MILES, then the box returns to the question. Once the questions have loaded, nothing that arrives or expires changes where typed text goes.

A question may have a time limit with a default. If time runs out, the default is used and Chat says so. Answering works without a Claude key and costs nothing.

You could adjust how often Chat looks for new questions (15 seconds), what the label says during loading, and whether answered questions stay visible for longer. Questions show only in Chat; notifications and speech come later (#73).

## 2. What was built, compared with the plan

### 2.1 Seeing questions

Until now a feature could store a question, but you had no way to see it. Chat now places questions in the conversation by time (`QuestionRow.tsx`). A waiting one has a green "waiting for your answer" mark and lists choices as `[1] Two hours`. A resolved one shows either your answer or the default that was used.

Chat reads questions when it opens, and reads waiting ones again every 15 seconds while the window is visible (`useQuestions.ts`). New ones are announced to screen readers. If a read fails, what is on screen stays and the next read tries again.

### 2.2 Answering

The text you type goes to the server unchanged, and the server decides what it matches. An answer that matches no choice shows the choices above the box and selects your text, so typing replaces it. If the connection fails during an answer, the text stays in the box, and Chat checks the question's state before sending again.

You can start an answer while a message to MILES is still being sent. If that message then fails, it isn't mixed into your answer: Chat says it couldn't be sent, and puts it back once the box is empty. An automated test covers this; it needs a failure at the right moment, so it has no manual row.

### 2.3 Choices that are numbers

Previously a question offering "2 / 4 / 6" was refused, because "2" could mean the label or the second choice. The ask service now treats a typed number as a position first, so the question is allowed. Two choices that share a label or value are still refused.

### 2.4 Changes in this revision

- **`main` is merged in (`470d82c`).** Chat now also has the spend line and the notices about the Claude key and system document from #105 (PR #284). The two features met at the Send button: #105 greyed it out whenever the key was unusable, which would have blocked answers that need no key. It is now greyed out only for messages (§3.5).
- **Esc during loading is fixed (`dd797b0`).** Esc used to be ignored until a question was known, so a message typed next was aimed at the waiting question. This probably explains the first run of row Q5 in the earlier verification, where `hello` was sent as an answer. Esc now counts from the moment Chat opens, with eight new tests.

### 2.5 Divergence from the plan

None in scope. Review added two refinements: text typed before the questions have loaded gets its fixed destination as soon as they load, and Esc works during loading. The two assumptions from this revision are in the PR body, not the plan (§3.2, §3.5).

## 3. Design decisions

### 3.1 MILES can ask, and you answer in Chat

Component: Chat, the core way to talk to MILES. Before, Chat only carried your messages and the replies. Now it also holds questions from other parts of MILES. Chosen by the issue and the epic scope. The scope rejected a marker in the navigation, so you only notice a question while Chat is open, until #73.

### 3.2 One text box with two jobs

Component: the Chat text box. Before, Enter always sent a message to MILES. Now a waiting question takes the box, and the label says so. The issue chose this model and the Esc key. You confirmed on 2026-12-25 that a waiting question takes the box, and that after Esc and one message the box returns to it.

These are still assumptions (`ASSUMED:`):

- The destination is fixed once you type, until you empty the box, send, or press Esc. The alternative, always following the newest state, could send an answer to the wrong question.
- Enter does nothing until the questions have first been read, or that read has failed. Otherwise a quick "2" could go to Claude.
- You can answer while MILES is still writing a reply.
- Esc pressed while the questions load stays in force if the read then fails or finds nothing waiting, until you send a message, or press Esc again on an empty box with a question waiting. The alternative, forgetting the Esc, could store a private message as an answer.

### 3.3 A typed number means the position

Component: the ask service. With `[1] 2`, `[2] 4`, `[3] 6`, typing `2` picks "4". You decided this on 2026-12-22; the numbers in brackets are there to make it clear. The planner assumed that a label equal to another choice's value is still refused.

### 3.4 Which answered questions stay visible

Component: the conversation view. All waiting questions show. Answered ones show only if they were raised after the oldest loaded message, so with no conversation an answered question is gone after a reload. The answer itself is still stored. This was a planner assumption, because the API gives no start time for a conversation.

### 3.5 Without a key, only messages stop

Component: the Send button, a small part of Chat. On `main`, an unusable Claude key always greys out Send. With this PR it stays usable while the box is answering a question, and is greyed out when Enter would send a message. This is an assumption from this revision.

## 4. Technical notes

### 4.1 Risk: text going to the wrong place

Three faults were fixed after the first build, each with tests:

- A second Enter could send an answer to the next question (`1b7f51f`).
- Text typed before the first load had no fixed destination (`1f11420`).
- Esc was ignored during the first load (`dd797b0`, §2.4).

Review history: an earlier version of this summary counted three rounds, the third approving. A later refresh reported one round, approved with no declines. Nothing more is known about those. This revision had one round, approved with no declines.

Any later change to the text box must keep the rule about where Enter goes, which is in `docs/architecture.md`.

### 4.2 Known lesser gaps, not blocking

- **The label is briefly misleading during the first load.** Text typed then, without Esc, shows "Message to MILES" until the read ends. The label then becomes "Answering: ..." and the text is aimed at the oldest waiting question. Enter does nothing until then, so nothing can be sent while the label is wrong. A neutral label, such as "Loading the questions", would remove the misleading moment. This is the reviewer's non-blocking point, for you to decide (§1.1).
- If you replace the text while an answer is being sent and it comes back as a mismatch, your new text is selected, so the next key overwrites it. The window is one local request.
- After Esc, the box can stay on "Message to MILES" when a later question arrives, until you press Esc or send a message. This happens if the question you left then times out, or if you pressed Esc during loading and nothing was waiting or the read failed.

All three are in `docs/TODO.md`.

### 4.3 Overlap with sibling PRs

#105 (PR #284) is merged, and its changes are combined with this branch (§2.4). #106 (PR #300) is still open and edits the same Chat screen and its tests. Whichever of the two merges later has to resolve the conflicts and keep the rule in §4.1.

### 4.4 Libraries and data

No new dependency, migration, route or Claude call.

## 5. Check before merging

- The items in §1.1.
- The look of the question rows and the label. It is a proposal in `docs/design.md`. The screenshot in the PR was taken before `main` was merged in, so it doesn't show the spend line.
- CI passed on `dd797b0` (backend and frontend). The commit after it changes only docs. The branch contains all of `main` as of 2026-12-24, so there is nothing to conflict with.
- Verify has not run on the current code (§7).

## 6. Docs updated

- `docs/architecture.md`: the ask service's overlap rule, how Chat reads questions and fixes where Enter goes, including during loading, and that a missing key stops only messages.
- `docs/design.md`: the look of questions and answer mode, and when Send is greyed out.
- `docs/TODO.md`: the box behaviour you confirmed and what is left to confirm, the loading label to decide, and the other gaps in §4.2.
- `docs/TESTING_AND_EVALUATION.md`: rows Q1 to Q19 and the numeric-choices row. New in this revision: Q17 to Q19, with Q8 and Q16 updated for the notices from #105. The question rows use port 8775, because the script's default port is the one your own MILES uses.

The rows stay in that file rather than in `docs/manual-tests/`, because the issue names it and they extend the existing Chat section.

## 7. Manual testing for this branch

Setup for Q rows: "Questions in Chat" in §51 of `docs/TESTING_AND_EVALUATION.md`, which also has the command for Q7 and Q13. Unless a row says otherwise, build the UI, start `npm run fake-claude -- --port 8775 --questions` afresh and open `/chat`. Setup for A rows: the scripts in the ask service section of the same file (search for `miles-issue100`).

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| Q1 | A waiting choice question | Open `/chat` | Three rows marked `waiting for your answer` in green. The first lists `[1] Two hours`, `[2] One hour`, `[3] No break`. The label above the focused box reads `Answering: How long a break before polishing the lamp?` | browser | pending |
| Q2 | One digit and Enter answers | Type `2`, press Enter | The first row shows `Your answer: [2] One hour`. The box empties and its label names the tide log question | browser | pending |
| Q3 | A mismatch shows the choices | Type `9`, press Enter | Above the box, `That isn't one of the choices.` in orange and the three numbered choices. The question is still waiting, and `9` is selected in the box | browser | pending |
| Q4 | Esc leaves answer mode and returns | Press Esc, then Esc again | The label reads `Message to MILES`, then `Answering: ...` again. The question stays waiting | browser | pending |
| Q5 | A message after Esc goes to MILES | Press Esc, type `hello`, press Enter | A `you` row and the canned reply appear. The box then answers the waiting question again | browser | pending |
| Q6 | A timeout shows the default | Wait 75 seconds with the page open and visible | The third row shows `Timed out, so the default was used: [2] No` | browser | pending |
| Q7 | A new question appears without a reload | Start with `--folder "$TEMP/miles-q7"` (new or empty) and without `--questions`, open `/chat`, then run the command below this table. Wait 15 seconds | The question appears in the conversation as waiting, with no reload | browser | pending |
| Q8 | Answering needs no key | Start with `--no-key --questions`, type `1`, press Enter | A notice says MILES has no Claude key, and `send` is not greyed out while the box answers. The first row shows `Your answer: [1] Two hours` | browser | pending |
| Q9 | A new question is announced | With a screen reader on, repeat Q7 | It reads `MILES is waiting for your answer:` and the question | human | 👤 human |
| Q10 | A free-text question takes the text as typed | Type `1`, press Enter, type `Invented answer`, press Enter | The second row shows `Your answer: Invented answer` | browser | pending |
| Q11 | A second Enter doesn't answer the next question | Type `1` and press Enter twice quickly | The first row shows `Your answer: [1] Two hours`. The tide log question is still marked `waiting for your answer`, and no `you` row appears | browser | pending |
| Q12 | Text typed for a question that then times out is sent nowhere | Within 50 seconds of the start, answer the first question with `1` and the second with `Invented answer`. Type `1` without pressing Enter, wait until 75 seconds after the start, then press Enter. Then delete the `1` | The label changes to `No longer waiting, so nothing is sent: Water the ferns now? This one times out.` Enter shows `That question already has an outcome.` in orange, and no `you` row appears. The third row shows `Timed out, so the default was used: [2] No`. With the box empty the label reads `Message to MILES` | browser | pending |
| Q13 | A question arriving doesn't redirect a message being typed | Delete the `miles-q7` folder and start as in Q7. Type `hello` without pressing Enter, run the command below this table, wait 15 seconds, then press Enter | The question appears, but the label stays `Message to MILES`. Enter sends `hello` as a `you` row with the canned reply. The label then reads `Answering: Is the lamp lit?` | browser | pending |
| Q14 | Esc aims text already typed at MILES | Type `hello`, press Esc, then press Enter | After Esc the label reads `Message to MILES` and `hello` is still in the box. Enter sends it as a `you` row, and the first question is still waiting | browser | pending |
| Q15 | Reloading keeps waiting questions, not answered ones with no conversation | Send no message. Type `2`, press Enter, then reload the page within 50 seconds of the start | Only the tide log and fern questions show, both waiting. The answered question is no longer listed | browser | pending |
| Q16 | A failed first read is shown | With no fake-Claude running, start only the UI dev server ("Local verification setup") and open `http://localhost:5173/chat` | `Couldn't load the questions.` shows in orange above the box, along with the lines saying the conversation and MILES's status couldn't be read | browser | pending |
| Q17 | Esc while the questions load aims at MILES | In DevTools, under Network, add a custom throttling profile with 10000 ms latency and select it. Reload `/chat` and, as soon as the text box shows, press Esc. Once the questions show, type `hello` and press Enter. Then start the script afresh, reload, and this time type `hello` before pressing Esc, wait for the questions and press Enter | Both times the label still reads `Message to MILES` when the questions show, and Enter adds a `you` row `hello`, not an answer. The first question is still waiting | human | 👤 human |
| Q18 | Text typed while the questions load goes to the oldest question | Throttle the network as in Q17. Reload `/chat` and, as soon as the text box shows, type `2` and press Enter, without Esc. Wait for the questions, then press Enter again | The label reads `Message to MILES` while loading, and the first Enter does nothing. Once the questions show, the label reads `Answering: How long a break before polishing the lamp?` and `2` is still in the box. The second Enter shows `Your answer: [2] One hour`, and no `you` row appears | human | 👤 human |
| Q19 | With no key, `send` is greyed out only for messages | Start with `--no-key --questions`. Press Esc, type `hello` and press Enter. Then delete `hello` and press Esc again | After Esc the label reads `Message to MILES` and `send` is greyed out. Enter sends nothing: `hello` stays in the box and no `you` row appears. After the second Esc the label reads `Answering: ...` and `send` is no longer greyed out | browser | pending |
| A1 | Choices may be numbers, and a typed number means the position | `uv run --frozen python "$TEMP/miles-issue100/probe.py" digits` | `stored`, then `answered 4 2 owner`: `2` picked the second choice, "4" | cli | pending |
| A2 | Two equal labels are refused, and nothing is stored | `uv run --frozen python "$TEMP/miles-issue100/probe.py" overlap` | `the question is not valid: ambiguous_choices`, `stored questions: 0` | cli | pending |

### Verification run
- Skipped (--skip-verify: this is a cloud run; Verify runs on the laptop)
- An earlier verification passed 17 rows at commit `6eba073`, before this revision, so those results no longer count for the current code.

## 8. Ready to merge?

Not yet: Verify still has to pass on the laptop, and you have the formal review in §1.1 to do. No further code changes are needed first. Suggested change, if you want it: the neutral loading label in §4.2. It and the other gaps there are small enough for a follow-up.

## Cloud handoff
Issue: #107
PR: #285
Branch: feat/issue-107-chat-questions
Base: main
Plan: plan/issue-107-chat-questions.md
Reviewed: dd797b0e16b8f4054cf80c66070667b41080ee1b
Needs Verify: Q8, Q16, Q19
