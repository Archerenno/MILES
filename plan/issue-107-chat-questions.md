# Issue #107: questions in Chat (T22 of epic #17)

**Source:** issue #107; scope `plan/epics/issue-17-miles-chat-core/scope.md` §3.8, §3.9, §3.10, §4.4 item 2, §6.4 items 25-26, §6.7 item 43.

## Acceptance criteria

- Backend tests: "2 / 4 / 6" can be asked and typing "2" picks the second choice; equal labels are still refused. The matching entry in `docs/TODO.md` ("Owner to confirm the ask rules", rule 1) is updated.
- Frontend tests: a choice question shows as waiting; typing "2" and Enter posts the answer and shows it resolved; a mismatch shows the choices and posts nothing further; both Esc transitions; a timed-out question shows the default; a question appearing on a later poll is shown; with `no_key`, answering still works.
- PR screenshot with the T18 script: a waiting choice question.
- Manual rows added to `docs/TESTING_AND_EVALUATION.md`; `docs/design.md` proposed section extended.

## Approach

- `src/miles/ai/ask.py`: match a typed number as a position first, then values and labels. `raise_question` compares only values and labels between choices, not numbers.
- `frontend/src/api/questions.ts`: types and calls. A mismatch is told apart by `ApiError.code`; the choices come from the question already held (they never change), so `client.ts` is untouched.
- `frontend/src/sections/useQuestions.ts` (loading, 15-second re-read, answering) and `QuestionRow.tsx` (row and choice list), so that `Chat.tsx`, which #105 and #106 also edit, changes little.
- A pending question that leaves the pending list is read by id, so its outcome (including a default) shows.
- `since` is the time of the oldest loaded message. No backend change is needed, and older pages move it back.
- A failed answer keeps the text, and the question is read again before the next send (`database_busy`, `docs/TODO.md`).
- Keyboard-first (hard rule 7): one digit and Enter answers; Esc switches mode and back. No new global keys.

## Assumptions

- ASSUMED: a label equal to another choice's value is still refused, as are equal labels and equal values (because the decision only concerns numbers, and typing such a text would name two choices).
- ASSUMED: the box's target is fixed once text is typed, until the box is emptied or sent. A question arriving or resolving mid-typing never redirects the text (because the owner must always know what Enter does). If the target has since resolved, Enter says so and sends nothing.
- ASSUMED: after Esc and one message sent to MILES, the box returns to answering the waiting question (because the scope says "the next message goes to MILES" and that a waiting question puts the box in answer mode).
- ASSUMED: Enter does nothing until the first read of the questions has finished (because a quick "2" must not be sent to Claude).
- ASSUMED: "since the current conversation began" means since its oldest loaded message; a question seen resolving on screen stays until Chat is left (because the API gives no conversation start time, and an answer must not vanish as it is given).
- ASSUMED: answering is allowed while a reply from MILES is pending (because answers make no Claude call).
