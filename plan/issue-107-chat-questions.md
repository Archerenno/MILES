# Issue #107: questions in Chat (T22 of epic #17)

**Source:** issue #107; scope `plan/epics/issue-17-miles-chat-core/scope.md` §3.8, §3.9, §3.10, §4.4 item 2, §6.4 items 25-26, §6.7 item 43.

## Acceptance criteria

- Backend tests: "2 / 4 / 6" can be asked and typing "2" picks the second choice; equal labels are still refused. The matching entry in `docs/TODO.md` ("Owner to confirm the ask rules", rule 1) is updated.
- Frontend tests: a choice question shows as waiting; typing "2" and Enter posts the answer and shows it resolved; a mismatch shows the choices and posts nothing further; both Esc transitions; a timed-out question shows the default; a question appearing on a later poll is shown; with `no_key`, answering still works.
- PR screenshot with the T18 script: a waiting choice question.
- Manual rows added to `docs/TESTING_AND_EVALUATION.md`; `docs/design.md` proposed section extended.

- Added by the owner: a closed-choice question always includes an extra option where the owner can pick "Other" and write their own text. It is on every choice question. The 15-second re-read is unchanged.

The owner's criterion overrides the issue's "one change to the ask service" limit, only as far as "Other" needs.

## Approach

- `src/miles/ai/ask.py`: match a typed number as a position first, then values and labels. `raise_question` compares only values and labels between choices, not numbers.
- `frontend/src/api/questions.ts`: types and calls. A mismatch is told apart by `ApiError.code`; the choices come from the question already held (they never change), so `client.ts` is untouched.
- `frontend/src/sections/useQuestions.ts` (loading, 15-second re-read, answering) and `QuestionRow.tsx` (row and choice list), so that `Chat.tsx`, which #105 and #106 also edit, changes little.
- A pending question that leaves the pending list is read by id, so its outcome (including a default) shows.
- `since` is the time of the oldest loaded message. No backend change is needed, and older pages move it back.
- A failed answer keeps the text, and the question is read again before the next send (`database_busy`, `docs/TODO.md`).
- "Other": MILES adds it as the position after the caller's choices. It isn't stored in `question.choices`, so questions already stored have it too, and there is no migration. Picking it (number or name) is refused with `other_needs_text`; the words are then sent with `other: true`. `answer_value` holds them, and `ask.own_words` tells a caller that the answer is none of the values.
- Keyboard-first (hard rule 7): one digit and Enter answers; Esc switches mode and back. No new global keys.

## Assumptions

- ASSUMED: "Other" is refused as a caller's label or value (`ambiguous_choices`), and the API lists it with the value `Other` (because typing it would otherwise name two choices).
- ASSUMED: own words that equal a choice's label or value, ignoring case, count as that choice (because the owner named it, and a caller can then rely on "none of the values" meaning "Other").
- ASSUMED: once "Other" is picked, the box stays on that question, also when emptied, until the answer is sent or Esc is pressed. If the question resolves meanwhile, Enter sends nothing, and emptying the box releases it (because words meant for one question must never answer the next).
- ASSUMED: a reply asking for own words is ignored if Esc was pressed while it was on its way (because Esc is the owner's later choice).
- ASSUMED: `other` has no effect on a free-text question (because its text is already the owner's own words).
- ASSUMED: the resolved row reads "Your own answer: ..." for an "Other" answer (because it must not look like a listed choice).
- ASSUMED: a label equal to another choice's value is still refused, as are equal labels and equal values (because the decision only concerns numbers, and typing such a text would name two choices).
- ASSUMED: the box's target is fixed once text is typed, until the box is emptied or sent. A question arriving or resolving mid-typing never redirects the text (because the owner must always know what Enter does). If the target has since resolved, Enter says so and sends nothing.
- ASSUMED: after Esc and one message sent to MILES, the box returns to answering the waiting question (because the scope says "the next message goes to MILES" and that a waiting question puts the box in answer mode).
- ASSUMED: Enter does nothing until the first read of the questions has finished (because a quick "2" must not be sent to Claude).
- ASSUMED: "since the current conversation began" means since its oldest loaded message; a question seen resolving on screen stays until Chat is left (because the API gives no conversation start time, and an answer must not vanish as it is given).
- ASSUMED: answering is allowed while a reply from MILES is pending (because answers make no Claude call).
