# PR #285: questions in Chat (#107, T22 of epic #17)

## 1. Criticality
Criticality: high

- Technical risk: med. The change spans the ask service and the Chat screen, and two fixes were needed after the first build, each for an answer that could be aimed at the wrong place (§4.1). If it is still wrong somewhere, an answer could be stored for a question you didn't mean, or a short answer could be sent to Claude as a message. No feature raises real questions yet, there is no migration, and reverting the PR would put things right.
- Design decisions: high. This is where MILES asking you something first works end to end on screen, and the Chat text box now has two jobs (§3.1, §3.2).
- Considered higher: no level above high exists for a solo project, and no critical criterion is met. Med was considered for the design axis, because no feature raises a question yet. High was kept because this task completes the ask channel that later features will use without explaining it again.
- Criteria resting only on testing-table rows: none

### 1.1 Formal review checklist

- Confirm the rule for where Enter goes (§3.2), including that the box returns to the waiting question after one message to MILES.
- Confirm that a typed number always means the position, even when the choices are numbers themselves (§3.3).
- Confirm that answered questions can disappear when Chat is reopened (§3.4).
- Risky code: `target`, `held`, `send` and `sendAnswer` in `frontend/src/sections/Chat.tsx`, and `_match` in `src/miles/ai/ask.py`.
- Run rows Q2, Q4, Q11, Q12 and Q13 yourself. Row Q9 needs a screen reader and is optional: an automated test checks the announced text.

### 1.2 How it works now

MILES can ask you something and get a definite answer without interrupting you. Questions appear in Chat among the messages, marked as waiting. Some offer numbered choices and others take free text.

While a question waits, the text box answers the oldest one, and the label above the box names it. Type a number, a choice's name or your own text, and press Enter. Code matches the answer, never Claude. If nothing matches, the choices are shown again and the question stays open. The next waiting question then takes its turn.

To talk to MILES instead, press Esc. Your next message goes to MILES, then the box returns to the question. Text you have started typing never changes destination because something arrived or expired.

A question may have a time limit with a default. If you don't answer in time, the default is used and Chat says so. Answering works without a Claude key and costs nothing.

You could adjust how often Chat looks for new questions (15 seconds), whether a waiting question should claim the box by default, and whether answered questions stay visible for longer. Questions are shown only in Chat; notifications and speech come later (#73).

## 2. What was built, compared with the plan

### 2.1 Seeing questions

Until now a feature could store a question, but you had no way to see it. Chat now places questions in the conversation by time (`QuestionRow.tsx`). A waiting one has a green "waiting for your answer" mark and lists choices as `[1] Two hours`. A resolved one shows either your answer or the default that was used.

Chat reads questions when it opens, and reads waiting ones again every 15 seconds while the window is visible (`useQuestions.ts`). New ones are announced to screen readers. If a read fails, what is on screen stays and the next read tries again.

### 2.2 Answering

The text you type goes to the server unchanged, and the server decides what it matches. An answer that matches no choice shows the choices above the box and selects your text, so typing replaces it. If the connection fails during an answer, the text stays in the box, and Chat checks the question's state before sending again.

You can start an answer while a message to MILES is still being sent. If that message then fails, it isn't mixed into your answer: Chat says it couldn't be sent, and puts it back once the box is empty. An automated test covers this; it needs a failure at the right moment, so it has no manual row.

### 2.3 Choices that are numbers

Previously a question offering "2 / 4 / 6" was refused, because "2" could mean the label or the second choice. The ask service now treats a typed number as a position first, so the question is allowed. Two choices that share a label or value are still refused.

### 2.4 Divergence from the plan

None in scope. Review added one refinement: text typed before the questions have loaded gets its fixed destination as soon as they load.

## 3. Design decisions

### 3.1 MILES can ask, and you answer in Chat

Component: Chat, the core way to talk to MILES. Before, Chat only carried your messages and the replies. Now it also holds questions from other parts of MILES. Chosen by the issue and the epic scope. The scope rejected a marker in the navigation, so you only notice a question while Chat is open, until #73.

### 3.2 One text box with two jobs

Component: the Chat text box. Before, Enter always sent a message to MILES. Now a waiting question takes the box, and the label says so. The issue chose this model and the Esc key. The planner added these as `ASSUMED:`

- The destination is fixed once you type, until you empty the box, send, or press Esc. The alternative, always following the newest state, could send an answer to the wrong question.
- After Esc and one message, the box returns to the waiting question. The alternative is staying with MILES until you press Esc again.
- Enter does nothing until the questions have first been read, or that read has failed.
- You can answer while MILES is still writing a reply.

### 3.3 A typed number means the position

Component: the ask service. With `[1] 2`, `[2] 4`, `[3] 6`, typing `2` picks "4". You decided this on 2026-12-22; the numbers in brackets are there to make it clear. The planner assumed that a label equal to another choice's value is still refused.

### 3.4 Which answered questions stay visible

Component: the conversation view. All waiting questions show. Answered ones show only if they were raised after the oldest loaded message, so with no conversation an answered question is gone after a reload. The answer itself is still stored. This was a planner assumption, because the API gives no start time for a conversation.

## 4. Technical notes

### 4.1 Risk: an answer going to the wrong place

Two faults were fixed after the first build. A second Enter could send an answer to the next question (`1b7f51f`), and text typed before the first load had no fixed destination (`1f11420`). Both have tests. The earlier version of this summary counted three review rounds, the third approving; the latest run reports one round, approved with no declines. Any later change to the text box must keep this rule, which is now in `docs/architecture.md`.

### 4.2 Known lesser gaps, not blocking

- If you replace the text while an answer is being sent and it comes back as a mismatch, your new text is selected, so the next key overwrites it. The window is one local request.
- If you press Esc and the waiting question then times out, the box stays on "Message to MILES" when a later question arrives, until you press Esc or send a message.

Both are in `docs/TODO.md`.

### 4.3 Overlap with sibling PRs

#105 (PR #284) and #106 (PR #300) are still open and edit the same Chat screen and its tests. Whichever merges later has to resolve the conflicts and keep the rule in §4.1.

### 4.4 Libraries and data

No new dependency, migration, route or Claude call.

## 5. Check before merging

- The items in §1.1.
- The look of the question rows and the label. It is a proposal in `docs/design.md`; the screenshot is in the PR.
- CI passes on `6c1f3f3` (backend and frontend). Later commits change only docs. The branch is behind `main` but merges without conflicts as of 2026-12-24.

## 6. Docs updated

- `docs/architecture.md`: the ask service's overlap rule, and how Chat reads questions and fixes where Enter goes.
- `docs/TODO.md`: the box behaviour for you to confirm, and the two gaps in §4.2.
- `docs/TESTING_AND_EVALUATION.md`: rows Q10 to Q16 and the numeric-choices row. The question rows now use port 8775, because the script's default port is the one your own MILES uses.

The rows stay in that file rather than in `docs/manual-tests/`, because the issue names it and they extend the existing Chat section.

## 7. Manual testing for this branch

Setup for Q rows: "Questions in Chat" in §51 of `docs/TESTING_AND_EVALUATION.md`, which also has the command for Q7 and Q13. Unless a row says otherwise, build the UI, start `npm run fake-claude -- --port 8775 --questions` afresh and open `/chat`. Setup for A rows: the scripts in the ask service section of the same file (search for `miles-issue100`).

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| Q1 | A waiting choice question | Open `/chat` | Three rows marked `waiting for your answer` in green. The first lists `[1] Two hours`, `[2] One hour`, `[3] No break`. The label above the focused box reads `Answering: How long a break before polishing the lamp?` | browser | ✅ auto: three green waiting rows, the three numbered choices, focused label names the lamp question; 0 console errors, gif pr285-row-q1-waiting-choice.gif |
| Q2 | One digit and Enter answers | Type `2`, press Enter | The first row shows `Your answer: [2] One hour`. The box empties and its label names the tide log question | browser | ✅ auto: `Your answer: [2] One hour`, box empty, label names the tide log question; gif pr285-row-q2-digit-answer.gif |
| Q3 | A mismatch shows the choices | Type `9`, press Enter | Above the box, `That isn't one of the choices.` in orange and the three numbered choices. The question is still waiting, and `9` is selected in the box | browser | ✅ auto: orange mismatch line and three choices, question still waiting, `9` selected (POST 409); gif pr285-row-q3-mismatch.gif |
| Q4 | Esc leaves answer mode and returns | Press Esc, then Esc again | The label reads `Message to MILES`, then `Answering: ...` again. The question stays waiting | browser | ✅ auto: label `Message to MILES`, then `Answering: ...` again, question still waiting; gif pr285-row-q4-esc.gif |
| Q5 | A message after Esc goes to MILES | Press Esc, type `hello`, press Enter | A `you` row and the canned reply appear. The box then answers the waiting question again | browser | ✅ auto: `you` row `hello` and canned reply, box then answers the lamp question (second run, page confirmed loaded before Esc); gif pr285-row-q5-message-after-esc (1).gif |
| Q6 | A timeout shows the default | Wait 75 seconds with the page open and visible | The third row shows `Timed out, so the default was used: [2] No` | browser | ✅ auto: `Timed out, so the default was used: [2] No` on a visible page; gif pr285-row-q6-timeout.gif |
| Q7 | A new question appears without a reload | Start with `--folder "$TEMP/miles-q7"` (new or empty) and without `--questions`, open `/chat`, then run the command below this table. Wait 15 seconds | The question appears in the conversation as waiting, with no reload | browser | ✅ auto: question appeared as waiting with no reload; gif pr285-row-q7-new-question.gif |
| Q8 | Answering needs no key | Start with `--no-key --questions`, type `1`, press Enter | The first row shows `Your answer: [1] Two hours` | browser | ✅ auto: `Your answer: [1] Two hours` with no key; gif pr285-row-q8-no-key.gif |
| Q9 | A new question is announced | With a screen reader on, repeat Q7 | It reads `MILES is waiting for your answer:` and the question | human | 👤 human |
| Q10 | A free-text question takes the text as typed | Type `1`, press Enter, type `Invented answer`, press Enter | The second row shows `Your answer: Invented answer` | browser | ✅ auto: `Your answer: Invented answer` on the second row; gif pr285-row-q10-free-text.gif |
| Q11 | A second Enter doesn't answer the next question | Type `1` and press Enter twice quickly | The first row shows `Your answer: [1] Two hours`. The tide log question is still marked `waiting for your answer`, and no `you` row appears | browser | ✅ auto: first row `[1] Two hours`, tide log still waiting, no `you` row, one answer POST; gif pr285-row-q11-double-enter.gif |
| Q12 | Text typed for a question that then times out is sent nowhere | Within 50 seconds of the start, answer the first question with `1` and the second with `Invented answer`. Type `1` without pressing Enter, wait until 75 seconds after the start, then press Enter. Then delete the `1` | The label changes to `No longer waiting, so nothing is sent: Water the ferns now? This one times out.` Enter shows `That question already has an outcome.` in orange, and no `you` row appears. The third row shows `Timed out, so the default was used: [2] No`. With the box empty the label reads `Message to MILES` | browser | ✅ auto: `No longer waiting...` label, Enter showed the orange outcome line, no `you` row, default `[2] No`, empty box read `Message to MILES`; gif pr285-row-q12-timeout-typed.gif |
| Q13 | A question arriving doesn't redirect a message being typed | Delete the `miles-q7` folder and start as in Q7. Type `hello` without pressing Enter, run the command below this table, wait 15 seconds, then press Enter | The question appears, but the label stays `Message to MILES`. Enter sends `hello` as a `you` row with the canned reply. The label then reads `Answering: Is the lamp lit?` | browser | ✅ auto: question appeared, label stayed `Message to MILES`, `hello` sent with canned reply, then `Answering: Is the lamp lit?`; gif pr285-row-q13-arriving-question.gif |
| Q14 | Esc aims text already typed at MILES | Type `hello`, press Esc, then press Enter | After Esc the label reads `Message to MILES` and `hello` is still in the box. Enter sends it as a `you` row, and the first question is still waiting | browser | ✅ auto: after Esc `Message to MILES` with `hello` kept; sent as `you` row, first question still waiting; gif pr285-row-q14-esc-typed-text.gif |
| Q15 | Reloading keeps waiting questions, not answered ones with no conversation | Send no message. Type `2`, press Enter, then reload the page within 50 seconds of the start | Only the tide log and fern questions show, both waiting. The answered question is no longer listed | browser | ✅ auto: after reload only the tide log and fern questions, both waiting; gif pr285-row-q15-reload.gif |
| Q16 | A failed first read is shown | With no fake-Claude running, start only the UI dev server ("Local verification setup") and open `http://localhost:5173/chat` | `Couldn't load the questions.` shows in orange above the box | browser | ✅ auto: orange `Couldn't load the questions.` above the box; gif pr285-row-q16-failed-read.gif |
| A1 | Choices may be numbers, and a typed number means the position | `uv run --frozen python "$TEMP/miles-issue100/probe.py" digits` | `stored`, then `answered 4 2 owner`: `2` picked the second choice, "4" | cli | ✅ auto: `stored`, `answered 4 2 owner` |
| A2 | Two equal labels are refused, and nothing is stored | `uv run --frozen python "$TEMP/miles-issue100/probe.py" overlap` | `the question is not valid: ambiguous_choices`, `stored questions: 0` | cli | ✅ auto: `the question is not valid: ambiguous_choices`, `stored questions: 0` |

### Verification run
- Commit: 6eba073 · Date: 2026-12-24 · Result: PASS
- ✅ 17 · ❌ 0 · 👤 1 (of which 0 were automatable rows that could not run)
- Q9 is a `human` row (screen reader).
- Ports: another worktree's app held 8775 and 5173, so Q1 to Q8 and Q10 to Q15 ran on port 8785 with the built UI. Both were free again by Q16, which ran as written.
- Q5 first run: `hello` was sent as an answer (409, mismatch shown). Page requests were still pending when Esc was pressed, so Esc probably landed before the questions had loaded; not confirmed. The rerun on a loaded page passed.

## 8. Ready to merge?

Ready once Verify passes and you have done the formal review in §1.1. No further changes are needed first. The gaps in §4.2 are small enough for a follow-up.
