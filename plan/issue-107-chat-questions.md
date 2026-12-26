# Issue #107: questions in Chat (T22 of epic #17)

**Source:** issue #107; scope `plan/epics/issue-17-miles-chat-core/scope.md` §3.8, §3.9, §3.10, §4.4 item 2, §6.4 items 25-26, §6.7 item 43.

## Acceptance criteria

- Backend tests: "2 / 4 / 6" can be asked and typing "2" picks the second choice; equal labels are still refused. The matching entry in `docs/TODO.md` ("Owner to confirm the ask rules", rule 1) is updated.
- Frontend tests: a choice question shows as waiting; typing "2" and Enter posts the answer and shows it resolved; a mismatch shows the choices and posts nothing further; both Esc transitions; a timed-out question shows the default; a question appearing on a later poll is shown; with `no_key`, answering still works.
- PR screenshot with the T18 script: a waiting choice question.
- Manual rows added to `docs/TESTING_AND_EVALUATION.md`; `docs/design.md` proposed section extended.

- Added by the owner: a closed-choice question always includes an extra option where the owner can pick "Other" and write their own text. It is on every choice question. The 15-second re-read is unchanged.

- Added by the owner on 2026-12-25, verbatim: "make the waiting questions in Chat look and behave closer to Claude Code. (a) Show only one waiting question at a time. (b) Choose an answer with the up and down arrows or by typing its number. While the choices are showing, the text box is temporarily disabled. (c) When the owner selects the \"Other\" option, they can start typing free text straight away in the box. (d) If there are several questions, the owner can go back to the previous question, and there is a final confirm step before the answers are sent. Keep the 15-second re-read. Update the tests, the manual test rows and the summary, and push."

- Added by the owner on 2026-12-26, verbatim: "change the Chat text box keys. Ctrl+Enter sends the message. Enter starts a new line. Shift+Enter does nothing special. Update the tests, the manual test rows and the summary, and push."

The owner's criteria override the issue, the scope and earlier assumptions where they conflict. It overrides the epic scope and the earlier tasks (#104, #106), in which Enter sent. Where a criterion above says Enter after typing in the box, it is Ctrl+Enter. So the two frontend criteria above that type an answer into the box are now met by the keys: "2" chooses the second choice, and a mismatch can't be typed. The owner's "Other" criterion also overrides the issue's "one change to the ask service" limit, only as far as "Other" needs.

## Approach

- `src/miles/ai/ask.py`: match a typed number as a position first, then values and labels. `raise_question` compares only values and labels between choices, not numbers.
- "Other": MILES adds it as the position after the caller's choices. It isn't stored in `question.choices`, so there is no migration. The words are sent with `other: true`. `answer_value` holds them, and `ask.own_words` tells a caller that the answer is none of the values. The server's `other_needs_text` rule stays for other callers; Chat never sends the position of "Other".
- `frontend/src/sections/questionSet.ts`: a pure reducer for the set (place, unsent picks, what the box is for). `useQuestionBox.ts` connects it to the box and sends. `QuestionPanel.tsx` is the panel. `Chat.tsx`, shared with #106 (merged as PR #300), holds the box, its keys, the conversation's place and the focus.
- In a small window the conversation gives up its room first, then the choices scroll, so the question and the footer stay in sight. The list is scrolled by itself, never the panel, and focusing it doesn't scroll. Under 700 px high the box is one line while it takes an answer.
- The message draft and each question's words are kept apart, so no text can move from one to another by itself.
- The set is brought up to date while rendering, so no key meets a question that has gone.
- Sending a set uses the answer route once per question, oldest first, with choices sent as their position. No new route or migration.
- `frontend/src/api/questions.ts` and `useQuestions.ts` read as before, with the same 15-second re-read. A pending question that leaves the list is read by id, so its outcome shows. A failed answer is read again before the next send.
- `since` is the time of the oldest loaded message. No backend change is needed.
- `useFocusAfterDialog.ts` watches for a dialog's `open` attribute going, not its `close` event, which can fire after the dialog has left the page. No shell file changes.
- Keyboard-first (hard rule 7): one question needs one key (its number). Several need one key each and Enter. No new global keys and no registry actions, as these keys act only on the panel and the box. Ctrl+Enter in the box is no registry shortcut either, and no registry action uses it.
- `useStrayEnter.ts` keeps an Enter meant for something else (held, or doubled after a choice or a button) from adding a line to the box.

## Assumptions

- ASSUMED: "Other" is refused as a caller's label or value (`ambiguous_choices`), and the API lists it with the value `Other` (because typing it would otherwise name two choices).
- ASSUMED: own words that equal a choice's label or value, ignoring case, count as that choice (because the owner named it, and a caller can then rely on "none of the values" meaning "Other").
- ASSUMED: `other` has no effect on a free-text question (because its text is already the owner's own words).
- ASSUMED: the resolved row reads "Your own answer: ..." for an "Other" answer (because it must not look like a listed choice).
- ASSUMED: a label equal to another choice's value is still refused, as are equal labels and equal values (because typing such a text would name two choices).
- ASSUMED: a set is the waiting questions from the first until none waits. Once it has held two, it ends in the confirm view, also after a send that left some unanswered (because a second press of Enter must not send the next one).
- ASSUMED: after a send, unanswered questions come straight up again, the oldest first (because they still wait, and Esc is there).
- ASSUMED: words count as the answer only after Ctrl+Enter, and changing them needs it again. The confirm view says when words weren't entered (because only what was chosen on purpose may be sent).
- ASSUMED: while a message is being typed, or after Esc, the panel still shows the question with nothing highlighted and a line saying how to get back. A click on a choice answers after Esc and returns the box to the question, but does nothing while a message is in the box (because the box belongs to the message). No click moves the focus to a paused list. The choices stay muted after Esc, though a click works (because the keys don't act on them).
- ASSUMED: Esc from a box holding words takes them to the message, and they leave the question. A numbered pick stays (because Esc has always taken the box's text to MILES).
- ASSUMED: when the question on screen stops waiting, the one that takes its place shows, or else the one before, never the confirm view (because a press of Enter already on its way must not send anything).
- ASSUMED: a line says so when a question stops waiting unanswered, if it was on screen, listed for sending, or had a pick or words. It stays until the next send or Esc.
- ASSUMED: words left in the box from a question that stopped waiting keep the box until emptied or taken by Esc, and the next question takes no keys meanwhile. An empty box is released at once (because there is nothing to misdirect).
- ASSUMED: an answer on its way makes the box read-only and the keys do nothing, Esc included (because late replies then can't meet changed text).
- ASSUMED: a refusal the server shouldn't give (`no_matching_choice`, `other_needs_text`) drops that pick, says so and stops the send (because sending it again would fail again).
- ASSUMED: a failed message waits while the box belongs to a question, also an empty one, and comes back after Esc or once nothing waits (because it must never land in an answer).
- ASSUMED: after Esc and one message sent to MILES, the box returns to the question (confirmed by the owner on 2026-12-25).
- ASSUMED: Ctrl+Enter sends no message until the first read of the questions has finished (because the owner should see what waits before anything is sent).
- ASSUMED: "since the current conversation began" means since its oldest loaded message; a question seen resolving on screen stays until Chat is left (because the API gives no conversation start time).
- ASSUMED: answering is allowed while a reply from MILES is pending (because answers make no Claude call).
- ASSUMED: unsent picks are not stored, so leaving Chat loses them and the questions stay waiting.
- ASSUMED: the check ignores Enter and "send" for 500 ms each time it comes up, also when Esc or a sent message brings it back, with nothing on screen to show it (because a double press must not send answers unread, and a stored outcome can't be changed).
- ASSUMED: a number key that chose a choice is ignored by the box while it stays held; a new press types it (because only the repeats belong to the choosing).
- ASSUMED: a question too long to show (over 3 lines in a window under 700 px high, over 6 otherwise, or less if there is no room) scrolls by itself, from its top. Shift+Tab reaches it and Up and Down then scroll it (because the footer must stay in sight and the rest must be reachable).
- ASSUMED: with words typed the keys line says "at the start: ↑ choices, ← previous · at the end: → next" (because the longer wording didn't fit).
- ASSUMED: for a choice question, "words taken, not sent" is on the line of "Other" (because a line of its own pushed the footer out of sight).
- ASSUMED: when a dialog closes, Chat moves the focus only if nothing usable has it: not from a control, and not while another dialog is open (because the shell decides where a dialog gives it back).
- ASSUMED: after "Try again" or a delete, the focus goes to what the keys act on, and Enter doesn't choose, and Enter or Ctrl+Enter doesn't send an answer, for 500 ms (because a second press would otherwise answer a question).
- ASSUMED: a question arriving or changing doesn't take the focus from "Try again" or "delete conversation", though the number keys then wait for the focus to return (because Enter there means something else).
- ASSUMED: a view scrolled up from the end stays where it is when a question arrives, changes the panel's height, or resolves into a row above the last one (because jumping would lose the owner's place). A question that resolves into the last row takes the view to the end, as a new message does.
- ASSUMED: deleting or replacing the conversation removes every resolved question on screen, including one resolved while Chat was open (because they belonged to it).
- ASSUMED: while the focus is in a conversation squeezed to nothing, it takes 4rem from the choices (because "try again" must be seen to be pressed).
- ASSUMED: Ctrl+Enter also takes and sends the words for "Other" and for a free-text question, and Enter starts a new line in every state of the box (because one box has one rule, and the owner named only "the message"). While an answer is on its way the box is read-only, so Enter adds nothing then.
- ASSUMED: Ctrl is the only key that sends: not Cmd or Meta, and not with Alt or Shift (because the owner said Ctrl+Enter, and AltGr arrives as Ctrl with Alt).
- ASSUMED: a held Enter adds lines only if it was first pressed in the box, and within 500 ms of an Enter elsewhere a new press adds none, unless something was typed or clicked in the box first (because that is a doubled press, not a new line).
- ASSUMED: text of only new lines and spaces counts as empty: it isn't sent or taken, doesn't keep the box from a question and isn't kept from a question that goes (because a new line is now easy to type and can't be seen).
- ASSUMED: under 700 px high the box stays one line while it takes an answer. It scrolls with the caret, so the caret's line is in view (because two lines cut the keys line by 13 px at 800 x 600 with no key, several questions and a question of two lines).
- ASSUMED: Ctrl+Enter is not in the shared action registry or the `?` help (because it acts only inside the text box, like the other keys of Chat).

## Known limits

In `docs/TODO.md`: two presses of Enter on the choices more than half a second apart send the answers; "Log a lapse" run from the palette over a newly arrived question ends on its button; after Esc the box can stay on the message when a later question arrives.
