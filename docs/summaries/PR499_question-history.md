# PR #499: history of questions asked, answered and timed out

Issue #471, task T4 of epic #73. Plan: `plan/issue-471-question-history.md`. One review round, approved at 790e663.

## 1. Criticality
Criticality: med
Rated: 790e663b4651837214603fa43eef5253554e5962

- Technical risk: med. It changes the ask service, the shared path that every question and answer goes through, and the list of kinds in the activity history. If it were wrong, the history could hold a missing, doubled or misleading entry, or a question's private words could end up in a note. The questions and answers themselves are stored first and aren't at risk. Reverting the PR stops new entries. Entries already written would stay, because the history is append-only, but they hold only ids and fixed words, and they can still be read.
- Design decisions: low. The owner sees nothing new: no screen shows the activity history, and asking and answering work as before (§3.1).
- Considered higher: high for technical risk, because this stores a new sort of real data in a fixed note format. It didn't apply because no feature raises real questions yet, so the format holds no real data and can still change cheaply. Privacy didn't apply either: the notes stay in the local database and a test checks that they hold none of the words.
- Criteria resting only on testing-table rows: none

## 2. What was built

### 2.1 A record of what MILES asked and what came of it
MILES can ask the owner questions, but until now only the question itself was stored, and nothing in the activity history showed that one was asked or how it ended. Now each question leaves one entry when it is asked and one when it ends, whether the owner answered or the time ran out and the default applied. Each entry links to the question by its id. The work is in `src/miles/ai/ask.py`, with the three new kinds in `src/miles/activity/entries.py`.

The entry's note says which feature asked, whether the question had choices, and for an answer whether it was typed or spoken and whether it was a listed choice, the owner's own words under "Other", or free text. It never holds the question, a choice's label or the answer.

### 2.2 Typed or spoken
The code that stores an answer now takes how it was given: text (the default) or voice. Anything else is refused before anything is read or stored. Typed answers in Chat are recorded as text with no change to Chat. Nothing sends "voice" yet; task T12 of the epic will.

### 2.3 One entry for each timeout
Overdue questions get their default the next time anything looks at the questions, and two parts of MILES may look at the same moment. The database update that applies the default now reports which questions it changed, and only those are recorded, so each timeout is recorded once. It is dated when the question expired, not when MILES noticed.

### 2.4 Compared with the plan
Built as planned, with no divergence.

## 3. Design decisions

### 3.1 The history now covers questions
This touches the activity history, a supporting part of MILES. Before, it held section opens, lapses and focus timer runs; now it also holds questions. The owner won't notice until something shows or uses the history. The issue and the epic's scope chose the three kinds and the note's format. There is no "dismissed" entry, and nothing says whether an answer was acted on, because neither is known today (scope 7.1).

The planner filled in three details:
- ASSUMED: a wrong value for typed or spoken raises a plain `ValueError`, because only a programming mistake can cause it.
- ASSUMED: "asked" and "answered" entries carry the times stored on the question itself.
- ASSUMED: questions raised before this change get no "asked" entry. One that was still waiting does get an entry for its outcome.

## 4. Technical notes

1. **A history entry can be lost, by design.** It is written after the question or answer is stored. If that write fails, or MILES stops between the two, the question is unaffected and the entry is missing. The only sign is one line in the log, without any of the words. This is the activity history's existing trade-off, already in `docs/TODO.md` for the owner to confirm.
2. **A busy database can add a short wait.** Each entry may wait about a third of a second if another program holds the database at that moment. A read that finds many overdue questions waits for each in turn, so Chat's questions could appear late once. With the few questions expected, this is small.
3. **The answer is recorded before it is read back.** If the read-back fails, the owner can see an error although the answer is stored, as before, and the history has it too.
4. There is no migration, dependency, setting or route change.

## 5. Check before deciding to merge

1. The local `npm run check` had 2 failing tests, both about iCloud, because this cloud session's proxy blocks that host. The diff touches no calendar code, and both GitHub checks pass.
2. The rows in §7 were written for Git Bash on Windows. While writing them, the script rows (1 to 4), row 6 and row 7 were run on Linux and gave the expected output. For row 5, only its two requests were run, against the real app on Linux, not the exact command. This doesn't replace Verify.

## 6. Docs updated

- `docs/architecture.md`: the activity history names the ask service as a caller; the ask service's history entry adds the wait and the older questions. The main text came with the code.
- `docs/TESTING_AND_EVALUATION.md`: a third script and four rows in section 34, whose last row now runs the new tests too; row 13 in section 38; the six kinds in section 39, row 2 (the reviewer's doc fix).
- `docs/TODO.md`: corrected the item that said no feature records its own actions yet.

## 7. Manual testing for this branch

Run the setup of section 34 in `docs/TESTING_AND_EVALUATION.md` for rows 1 to 4 and of section 38 for row 5.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Asked and answered questions are in the history, with how they were answered but none of the words | `uv run --frozen python "$TEMP/miles-issue100/probe3.py" answers` | `answered` three times, then six lines: `question_asked question 1 source=made_up kind=choice`, the same for `question 2`, `question_asked question 3 source=made_up kind=free_text`, `question_answered question 1 source=made_up kind=choice via=text answer=choice`, `question_answered question 2 source=made_up kind=choice via=text answer=other`, `question_answered question 3 source=made_up kind=free_text via=voice answer=free_text` | cli | pending |
| 2 | Refused and repeated answers, and an unknown `via`, add nothing to the history | `uv run --frozen python "$TEMP/miles-issue100/probe3.py" refused` | `AnswerRefused question 1: no_matching_choice`, `ValueError via must be text or voice`, `answered`, `AnswerRefused question 1: already_resolved`, then only `question_asked question 1 source=made_up kind=choice` and `question_answered question 1 source=made_up kind=choice via=text answer=choice` | cli | pending |
| 3 | A timeout is in the history once, dated when it expired, however often the question is read | `uv run --frozen python "$TEMP/miles-issue100/probe3.py" timeout` | After about two seconds `timed_out` twice, `question_asked question 1 source=made_up kind=choice`, `question_timed_out question 1 source=made_up kind=choice answer=default` (once), `dated at expiry: 1` | cli | pending |
| 4 | When the history can't be written, the question and its answer are still stored | `uv run --frozen python "$TEMP/miles-issue100/probe3.py" broken 2>&1` | `An activity entry was not stored: OperationalError` twice, `answered` and `1h`, in any order, and no traceback | cli | pending |
| 5 | An answer typed in the app is in the history as text, without its words | `. "$TEMP/miles-issue101/env.sh"; start history; answer 2 "Invented answer"; curl -s "http://127.0.0.1:$MILES_PORT/api/activity?kind=question_answered"; stop` | `200 #2 answered, value Invented answer, ...`, then JSON with one entry: `"kind":"question_answered"`, `"item":{"type":"question","id":"2"}` and `"note":"source=made_up kind=free_text via=text answer=free_text"`. "Invented answer" isn't in the JSON | cli | pending |
| 6 | The app ships only the six kinds | `uv run python -c "from miles.activity.entries import KINDS; print(KINDS)"` | `('section_opened', 'lapse', 'work_run', 'question_asked', 'question_answered', 'question_timed_out')` | cli | pending |
| 7 | All automated cases pass, including an answer and a timeout at once, no private text in logs or errors, and the database's own checks | `uv run --frozen pytest -q tests/test_ai_ask.py tests/test_ai_ask_history.py tests/test_db_question.py` | The last line contains `passed` and no `failed` or `error` | cli | pending |

### Verification run
- Skipped (cloud session, `/autoship-land` runs Verify on the laptop)

## 8. Recommendation

Ready to merge, once Verify has run on the laptop. No further changes suggested.

## Cloud handoff
Issue: #471
PR: #499
Branch: feat/issue-471-question-history
Base: main
Plan: plan/issue-471-question-history.md
Reviewed: eadd01cbe9030d728f73ff96d283d7b463e56242
Needs Verify: none
