# PR #249: Question HTTP routes (issue #101, T16 of epic #17)

**The merge gate is answered.** The plan and the PR description say not to merge until the owner decides how a number in a choice's label is kept apart from the choice's position. The owner decided on 2026-12-22, and the decision is on `main` in `plan/MASTER_PLAN.md`: a typed number always means the position, and choices are shown as `[1] 2 blocks` (#107). That is how this PR already behaves, so no code change follows from it.

**Before merging:** the branch conflicts with `main` in two docs files (§5.1).

## 1. Criticality
Criticality: med

- Technical risk: med. The new routes come with a change to the shared ask service, in how it stores an answer or a timeout, which the plan didn't foresee (§4.1). If that were wrong, an answer could be lost or stored after the owner was told it had failed. Reverting the PR would put things right: no feature raises questions yet, so there are no real questions or answers to damage. There is no migration, new dependency or paid call.
- Design decisions: med. Owner-visible rules for answering are now fixed in the API (§3), but nothing shows them until the Chat section (#107) is built.
- Considered higher: high, for privacy, because questions and answers are private text that could reach a log. It didn't apply: tests send marker text through successes and failures and check the logs, including a real server's access log. The logs also stay on this computer. High on design didn't apply either, because questions first work end to end for the owner in #107.
- Criteria resting only on testing-table rows: none

## 2. What was built

### 2.1 The problem

MILES could already store a question for the owner, match an answer and apply a default after a timeout. Only Python code inside MILES could reach that, so no screen could show a question or send an answer. This PR adds the HTTP routes that the Chat section will use.

### 2.2 Seeing what is waiting

The UI can ask for every pending question, or for every question raised since a given time, whatever its outcome. Both lists are oldest first. Questions are never deleted, so the "since" list stops at the newest 200 and says when older ones were left out. The pending list has no limit, because a question left out could never be answered. A request must use exactly one of the two filters. A single question can also be read by its id. (`GET /api/questions` and `GET /api/questions/{question_id}` in `src/miles/api/questions.py`.)

### 2.3 Answering

The UI sends the owner's typed text, and the existing service matches it by code: position, label or value for a choice, any text for a free-text question. The reply is the whole question, including which choice was matched, so a wrong match is visible at once. If the text names no choice, the refusal carries the valid choices and the question stays open, so the owner can correct it without another request. (`POST /api/questions/{question_id}/answer`.)

### 2.4 When something goes wrong

Each failure has its own status and code, so the UI can tell them apart:

| Situation | Answer |
|---|---|
| No such question | 404 `not_found` |
| It already has an outcome, or the answer came after the timeout | 409 `already_resolved` |
| The text names no choice | 409 `no_matching_choice`, with the choices |
| The request is malformed, empty or too long | 422 `validation_failed` |
| The database stayed locked for about 5 seconds | 503 `database_busy` |
| Anything else | 500 `internal_error` |

No route raises, cancels, edits or deletes a question. None needs a Claude key or can call Claude.

### 2.5 Compared with the plan

All four routes were built as planned, with two differences:

1. The fix to the ask service in §4.1 was added. The plan had said that only the list limit would change there.
2. The route asks for 201 rows to learn whether any were left out. The plan had the service fetch the extra row. The result is the same.

## 3. Design decisions

The component is MILES's way of asking the owner something, which later features will build on. Before this PR it had no way out to a screen. Nothing changes for the owner until #107.

1. **A typed number is the position, and the reply shows the match.** With "2 blocks / 4 blocks / 6 blocks", typing `2` stores "4 blocks". Chosen by the owner on 2026-12-22, with no confirm step. The alternative was to refuse such labels. #107 must show the bracketed positions, because an outcome can't be changed once stored.
2. **A wrong answer returns the choices** (`ASSUMED:` by the planner). The alternative was a second request to fetch them.
3. **A busy database says "try again"** (`ASSUMED:` by the planner). The owner may wait about 5 seconds first. The alternative was a general error, which wouldn't say that trying again helps.
4. **The "since" list shows only the newest 200** (`ASSUMED:` by the planner). There is no way to page further back.

The planner's other assumptions fill in details, such as accepting `since` only from 2000 to 2100 and refusing blank answers before they reach the service.

## 4. Technical notes

### 4.1 An answer reported as failed could be stored later

If another connection was reading the database when an answer was saved, the save failed and the owner was told so. The unfinished write stayed on a reused connection, though, and the next request could save it. The owner would have seen "try again" and then found the question already answered. Answers and timeouts now undo a failed write at once (`_writing` in `src/miles/ai/ask.py`). A service test and a route test cover it.

Raising a question has the same weakness and wasn't changed: a question reported as not stored could appear later. It is recorded in `docs/TODO.md`, and should be settled before a feature starts raising questions.

### 4.2 Private text

Text travels only in JSON bodies, because the access log prints URLs. Every exception is caught inside the route, because the server would otherwise log a traceback, and database errors carry the text. The log gets only the route's name and the kind of error.

### 4.3 Smaller points

- After `database_busy` on an answer, the UI must read the question before sending again, because in a rare case the answer was stored. Sending it twice can't store it twice.
- Even reading a question can hit a locked database, because overdue questions are given their default first.
- A body that isn't valid UTF-8 gets FastAPI's own 400 instead of the MILES error body. Nothing is echoed or stored.
- PR #244 (chat routes) has its own copy of the catch-all error handling, and edits some of the same lines. Both points are in `docs/TODO.md`.

## 5. Check before merging

1. **Conflicts with `main`.** `README.md` and `docs/TESTING_AND_EVALUATION.md` conflict, and both sides of the testing doc add a section 36. `main`'s section 36 is the Host check. The merge step resolves both.
2. **Host check.** `main` now refuses requests that don't name `127.0.0.1` or `localhost` (PR #126). The new route tests use `127.0.0.1`, so they should pass, but CI last ran without that change. Run `npm run check` after merging `main` in.
3. **Outdated wording.** The PR description still opens with "MERGE GATE". A comment in `test_a_bare_number_is_the_position_and_the_answer_shows_the_match` (`tests/test_api_questions.py`) says the owner hasn't decided and points at the TODO entry that §6 removes. Neither affects behaviour.
4. **Plan criterion replaced.** The plan required the TODO entry on number labels to stay unchanged. That applied only while the decision was open.

## 6. Proposed doc changes

The branch already updates the permanent docs for the routes. These are the reviewer's remaining fixes, for Finish & Cleanup to apply:

1. `docs/TODO.md`: remove the whole bullet starting "**Owner to decide before #101 and #107: how to stop a number in a label being confused with the choice's position.**" Replacement: nothing.
2. `docs/architecture.md`, "Ask service". Replace the sentence "Nothing guards against this yet, so don't start a label with a number that is another choice's position. The fix is an open owner question in [`TODO.md`](TODO.md), due before #101 and #107." with: "This is the owner's decision (2026-12-22): labels may contain numbers and there is no confirm step. The UI makes the position clear by showing it in brackets, such as `[1] 2 blocks` (#107)."
3. `docs/TESTING_AND_EVALUATION.md`: renumber the question routes section 36 to 37 (contents entry, heading, anchor) and change "section 36 covers its HTTP routes" to "section 37 covers its HTTP routes". This section number may clash with `main` after the merge; the merge step will resolve it.

From this summary: add rows 12 to 15 of §7 to that same question routes section. Rows 1 to 11 are already there.

## 7. Manual testing for this branch

Run everything in Git Bash on Windows from the worktree root, after `npm run setup`. First run the setup block in "Manual Question Routes Testing" in `docs/TESTING_AND_EVALUATION.md` once. It must end with `ready`. Each row then starts the real app on a free port, with its own temporary database, three invented questions and no key. `$URL` is set by `start` and replaces `$BASE_URL`. When finished: `rm -rf "$TEMP/miles-issue101"`.

These rows extend the "Manual Ask Service Testing" section and replace none of its rows.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Waiting questions are listed oldest first, without the one that timed out | `. "$TEMP/miles-issue101/env.sh"; start list; get "?status=pending"; stop` | `200 truncated: False`, then `#1 pending, value None, typed [None], by None, matched None` and the same for `#2` | cli | ✅ auto: 200 truncated False, only #1 and #2 pending |
| 2 | A choice is answered by its number, and the answer shows which choice was matched | `. "$TEMP/miles-issue101/env.sh"; start number; answer 1 2; get /1; get "?status=pending"; stop` | `200 #1 answered, value short, typed [2], by owner, matched One hour` twice, then `200 truncated: False` and only `#2 pending, ...` | cli | ✅ auto: #1 answered short / One hour shown twice, then only #2 pending |
| 3 | Text that names no choice gets the choices back, and the question stays open | `. "$TEMP/miles-issue101/env.sh"; start wrong; answer 1 later; answer 1 "two HOURS"; stop` | `409 no_matching_choice That isn't one of the choices.`, `choices: 1=Two hours 2=One hour 3=No break`, then `200 #1 answered, value long, typed [two HOURS], by owner, matched Two hours` | cli | ✅ auto: 409 no_matching_choice with 3 choices, then answered long / Two hours |
| 4 | A second answer is refused and the first one stays | `. "$TEMP/miles-issue101/env.sh"; start twice; answer 2 "  Invented answer"; answer 2 other; get /2; stop` | `200 #2 answered, value Invented answer, typed [  Invented answer], by owner, matched None`, `409 already_resolved This question already has an outcome.`, then the first line again | cli | ✅ auto: 409 already_resolved, first answer unchanged |
| 5 | After its timeout a question has its default, and a late answer is refused | `. "$TEMP/miles-issue101/env.sh"; start timeout; get "?since=2020-01-01T00:00:00Z"; answer 3 1; stop` | `200 truncated: False`, `#1 pending, ...`, `#2 pending, ...`, `#3 timed_out, value none, typed [None], by default, matched No break`, then `409 already_resolved This question already has an outcome.` | cli | ✅ auto: #3 timed_out with default No break, late answer 409 already_resolved |
| 6 | An unknown id is not found, and an impossible one is refused | `. "$TEMP/miles-issue101/env.sh"; start ids; get /99; answer 99 1; get /0; get /invented; stop` | `404 not_found No question has this id.` twice, then `422 validation_failed The request isn't valid.` twice, each with `['path', 'question_id']`: first `greater_than_equal`, then `int_parsing` | cli | ✅ auto: 404 twice, then 422 greater_than_equal and int_parsing |
| 7 | A wrong body is refused and the question stays open | `. "$TEMP/miles-issue101/env.sh"; start bodies; answer 2 "$(printf "z%.0s" $(seq 4001))"; answer 2 "   "; send 2 '{"text": "a", "more": 1}'; send 2 "{"; get /2; stop` | Four times `422 validation_failed The request isn't valid.`, with `['text'] string_too_long`, `['text'] answer_empty`, `['more'] extra_forbidden` and `[] json_invalid`. Then `200 #2 pending, ...` | cli | ✅ auto: four 422s with the stated types, then #2 still pending |
| 8 | A list needs exactly one filter, and a time needs a time zone | `. "$TEMP/miles-issue101/env.sh"; start filters; get ""; get "?status=pending&since=2030-01-01T00:00:00Z"; get "?status=answered"; get "?since=2030-01-01T00:00:00"; get "?since=2030-01-01T00:00:00%2B13:00"; stop` | Four times `422 validation_failed The request isn't valid.`, with `['query'] filter_required` twice, `['query', 'status'] literal_error` and `['query', 'since'] time_format`. Then `200 truncated: False` and no question | cli | ✅ auto: four 422s with the stated types, then 200 with no question |
| 9 | A locked database gives 503 on every route after about 5 seconds, stores nothing, and works again afterwards | `. "$TEMP/miles-issue101/env.sh"; start locked; py "$W/lock.py" "$URL"; grep -c "OperationalError" "$LOG"; grep -c "sqlite3.OperationalError" "$LOG"; stop` | `locked: ['503 True', '503 True', '503 True', '503 True'] pending`, `free: [200, 200, 200, 200] answered`, `4`, `0` | cli | ✅ auto: four 503 True and pending, then four 200 and answered, log counts 4 and 0 |
| 10 | The log shows the requests but no question or answer text | `. "$TEMP/miles-issue101/env.sh"; start log; answer 2 "Invented answer"; answer 2 "Invented again"; stop; grep -c "POST /api/questions/2/answer" "$LOG"; grep -ci "invented" "$LOG"` | `200 #2 answered, value Invented answer, ...`, `409 already_resolved ...`, `2`, `0` | cli | ✅ auto: 200 then 409, log counts 2 and 0 |
| 11 | The automated cases pass, including the import rules and the fix in §4.1 | `. "$TEMP/miles-issue101/env.sh"; uv run pytest -q tests/test_api_questions.py tests/test_ai_ask.py tests/test_api_imports.py` | The last line contains `passed` and no `failed` or `error` | cli | ✅ auto: 265 passed, 1 deprecation warning, no failures |
| 12 | A typed number is the position, even when a label starts with that number | `. "$TEMP/miles-issue101/env.sh"; start labels; py -c "from miles.ai.ask import Choice, raise_question; from miles.config import load_settings; from miles.db import create_db_engine; raise_question(create_db_engine(load_settings()), source='made_up', prompt='Invented?', choices=[Choice(x, x) for x in ('2 blocks', '4 blocks', '6 blocks')])"; answer 4 2; stop` | `200 #4 answered, value 4 blocks, typed [2], by owner, matched 4 blocks` | cli | ✅ auto: 200 #4 answered, value 4 blocks, typed [2] |
| 13 | A long "since" list holds the newest 200 and says older ones were left out | `. "$TEMP/miles-issue101/env.sh"; start many; py -c "from miles.ai.ask import raise_question; from miles.config import load_settings; from miles.db import create_db_engine; e = create_db_engine(load_settings()); [raise_question(e, source='made_up', prompt='Invented?') for _ in range(201)]"; get "?since=2020-01-01T00:00:00Z" > "$W/many.txt"; stop; head -2 "$W/many.txt"; tail -1 "$W/many.txt"; grep -c "#" "$W/many.txt"` | `200 truncated: True`, `#5 pending, ...`, `#204 pending, ...`, `200` | cli | ✅ auto: truncated True, first #5, last #204, 200 questions |
| 14 | No route raises or deletes a question | `. "$TEMP/miles-issue101/env.sh"; start methods; curl -s -o /dev/null -w "%{http_code}\n" -X POST "$URL"; curl -s -o /dev/null -w "%{http_code}\n" -X DELETE "$URL/1"; get "?status=pending"; stop` | Two lines, each `404` or `405`. Then `200 truncated: False` and only `#1 pending, ...` and `#2 pending, ...` | cli | ✅ auto: 405 and 405, only #1 and #2 pending |
| 15 | The health and budget routes still answer | `. "$TEMP/miles-issue101/env.sh"; start others; for p in health ai/budget; do curl -s -o /dev/null -w "%{http_code}\n" "http://127.0.0.1:$MILES_PORT/api/$p"; done; stop` | `200` twice | cli | ✅ auto: 200 twice |

### Verification run
- Commit: f8771cc · Date: 2026-12-22 · Result: PASS
- ✅ 15 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Recommendation

**Ready to merge?** Yes, once `main` is merged in, `npm run check` passes on the result, the table above is verified, and the deeper second review that a med rating needs is done.

**Suggested further changes?** None that block the merge. The outdated test comment (§5, item 3) can be corrected the next time this branch is edited.
