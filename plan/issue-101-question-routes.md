# Question HTTP routes (T16, issue #101)

Issue: [#101](https://github.com/Archerenno/MILES/issues/101). Epic #17, task T16. Depends on #93 and #100, both merged.
Scope: `plan/epics/issue-17-miles-chat-core/scope.md`.

**Execute must read:** scope §3.8, §3.9 (routes; its "Errors" paragraph is replaced by the body in `src/miles/api/errors.py`), §1.4 rows D5 and D6, §4.1 item 2, §5; `src/miles/ai/ask.py` whole; `src/miles/api/errors.py` whole; `src/miles/api/ai.py` (the pattern); README "Backend conventions" bullets "API", "API errors" and "API tests"; "Ask service" in `docs/architecture.md`; the four `docs/TODO.md` entries listed under "docs/TODO.md entries" below.

## MERGE GATE: an owner decision is open

**This PR must not merge until the owner has answered the `docs/TODO.md` entry "Owner to decide before #101 and #107: how to stop a number in a label being confused with the choice's position."** This plan does not decide it. Execute, the reviewer and the summary stage must not decide it either, and must not edit, reword, shorten or remove that entry. The PR description and the summary must repeat this gate in their first lines.

The problem: a bare number means the position in the list, so with "2 blocks / 4 blocks / 6 blocks", typing `2` stores "4 blocks". The entry gives two options. The routes below are built so that either works. See "What each answer changes" in Design notes.

## Problem statement

The ask service (#100) stores questions and resolves them, but nothing outside Python can reach it. This task puts its read, list and answer operations behind four HTTP routes so that the Chat section (T22, #107) can show waiting questions and send the owner's answer. No route raises or cancels a question.

## Requirements

### Functional

1. A router `miles.api.questions` with prefix `/questions`, registered in `src/miles/api/router.py`, with exactly these routes (all under `/api`):

   | Route | Answer (200) |
   |---|---|
   | `GET /questions?status=pending` | `{"questions": [...], "truncated": false}`: every pending question, oldest first |
   | `GET /questions?since=<time>` | Same body: questions raised at or after `since`, whatever their status, oldest first, at most `MAX_LISTED` (200) |
   | `GET /questions/{question_id}` | One question |
   | `POST /questions/{question_id}/answer` | Body `{"text": "..."}`. Answer: the resolved question |

2. One question is sent as the shape in Design notes, "Question shape". It includes `matched_choice`, which says which choice the stored outcome is.
3. Every failure has one HTTP answer (Design notes, "Failure mapping"). All use the error body of `src/miles/api/errors.py`: `detail`, `code` and, with 422 only, `errors`. The `no_matching_choice` answer also has `choices`.
4. The list route needs exactly one of `status` and `since`. Neither, or both, is a 422.
5. `questions_since` in `src/miles/ai/ask.py` gains a row limit (D5).
6. Bounds: `question_id` is 1 to 9223372036854775807 (2^63 - 1). `status` accepts only `pending`. `since` must have a time zone and lie from 2000-01-01T00:00:00Z to 2100-01-01T00:00:00Z inclusive. `text` is 1 to `MAX_ANSWER_CHARS` characters, not only whitespace, with no lone surrogate. Outside any of these is a 422, and the service isn't called.
7. A database that stays locked past SQLite's wait answers 503 `database_busy` on all four routes (D6).
8. No route raises, cancels, edits or deletes a question.

### Non-functional

1. **No text in logs, URLs or exception text.** No log line, traceback, URL, exception message or 422 body holds a prompt, a choice's value or label, a default, or an answer. No exception leaves a route function (D4). Question text appears only in 200 bodies and in `choices` of the `no_matching_choice` answer.
2. **Text travels only in the JSON body.** Path and query parameters are an integer, a time and the fixed word `pending`. A test reads the router and fails if a parameter of any other type is added.
3. **No key, no Claude call.** Every route works with no `MILES_ANTHROPIC_API_KEY`. The module imports nothing from `miles.ai.service`, `miles.ai.client` or `miles.ai.conversation`, and never `AIServiceDep` or `SettingsDep`. A test enforces it, as `test_the_budget_module_cannot_reach_a_client` does for the budget route.
4. **Plain `def`** routes. They take `EngineDep` only, never `SessionDep`: the service opens its own short sessions.
5. **Thin routes.** Validation and mapping only. Matching an answer stays in `miles.ai.ask`, done by code (hard rule 2).
6. **Pydantic responses.** Every model in the module sets `hide_input_in_errors=True`. The request model also sets `extra="forbid"`. Response models are built inside the route function, so a failure to build one is caught there.
7. **Datetimes are aware UTC** in every answer.
8. **Synthetic text only** in tests. No test needs a key or builds the real SDK client.
9. **Hard rule 7 (manual steps).** No UI here. For T22: one digit and Enter answers a choice question (scope §4.3); one request lists what is waiting; a wrong answer returns the valid choices in the same response, so nothing is fetched again or retyped.
10. **Small shared edits.** `src/miles/api/router.py`: one import name and one `include_router` line. `src/miles/api/app.py`, `src/miles/api/errors.py`, `src/miles/api/deps.py`, `src/miles/db/engine.py` and `tests/conftest.py`: no change. Nothing under `.claude/`.
11. **Independent of open PRs.** Don't import, copy or depend on anything from PR #244 (`src/miles/api/chat.py`) or PR #126 (Host check). Tests create their clients with `base_url="http://127.0.0.1"`, so they pass before and after #126.

## Proposed implementation

1. **`src/miles/api/questions.py` (new).**
   - Response models: `ChoiceOut` (`number`, `value`, `label`), `QuestionOut`, `QuestionList` (`questions`, `truncated`). `kind`, `status` and `answered_by` are `Literal`s of the tuples in `miles.db.question`; a test compares the two.
   - Request model `AnswerBody`: `text`, 1 to `MAX_ANSWER_CHARS` (imported from `miles.ai.ask`, never repeated). A `mode="before"` validator refuses any character from U+D800 to U+DFFF with `PydanticCustomError("lone_surrogate", "The text holds a broken character.")`. A second validator refuses text that is only whitespace with type `answer_empty`. `text` is never stripped or changed: the service stores it as typed.
   - `question_id` is `Annotated[int, Path(ge=1, le=MAX_ID)]`, with `MAX_ID = 2**63 - 1` defined in this module.
   - One private decorator on all four routes does the failure mapping (D4).
   - The list route calls `pending_questions` or `questions_since(engine, since, limit=MAX_LISTED)`. The read route calls `read_question`. The answer route calls `answer_question`.
2. **`src/miles/ai/ask.py`.** `questions_since` gains a keyword `limit: int | None = None` (D5). Nothing else changes: no change to matching, to `raise_question` or to `_check_choices`.
3. **`src/miles/api/router.py`.** Include `questions.router`.
4. **Tests:** `tests/test_api_questions.py` (new) and additions to `tests/test_ai_ask.py`.
5. **Docs:** see "Permanent docs" under Acceptance criteria.

### Key decisions

- **D1. Error body.** The one in `src/miles/api/errors.py`, built with `error_response` and `not_found`. Scope §3.9's "`detail` becomes an object" was replaced by #109. `errors` appears only with 422, as that module's docstring says.
- **D2. Refusals are 409, bad input is 422.** `already_resolved` and `no_matching_choice` answer 409 with their own `code` and no `errors`. 422 always means `code` `validation_failed` with `errors`. Rejected: 422 for `no_matching_choice` (it would break "422 is `validation_failed`", which the frontend's `ApiError` handling relies on); 200 with a flag (the question wasn't resolved, and the issue names these as error codes).
- **D3. `choices` on the `no_matching_choice` answer.** The body is `{detail, code, choices}`, where `choices` is the same list as in the question shape. It is built by a response model in `questions.py` that adds one field to `detail` and `code`; `errors.py` isn't changed. The frontend's `ApiError` still reads `detail` and `code`; T22 reads `choices`. Rejected: putting the choices in `errors` (those entries are `loc`, `msg`, `type` for 422 only); making the UI call `GET` again (a second request for something the server already holds, against hard rule 7).
  - To list them, the route calls `read_question` after the refusal, as the TODO entry says. If that read finds the question no longer pending, the answer is 409 `already_resolved`. If it finds no question, 404. If the question has no choices (can't happen today), 500 `internal_error`.
- **D4. No exception leaves a route.** A decorator private to `questions.py` wraps each route function. It maps the service's own failures and a locked database, and turns anything else into 500 `internal_error` ("Something went wrong. Try again."). It logs one line with the route's name and the exception's class name only: never the exception, its text, its `params` or a traceback. Reason: the server logs the traceback of any exception that leaves a route, and `docs/architecture.md` warns that a database error carries values in `params`. `internal_error` is a constant in this module. Rejected: sharing the decorator in PR #244's `chat.py` (not merged; this task must not depend on it); adding handlers to `errors.py` (a shared file, and an app-level handler still lets the server log the traceback).
- **D5. `questions_since` gets a row limit. Decision: yes.** Questions are never deleted, so "everything since an old time" grows without end, and T22 re-reads on a timer. With `limit=n` the service returns the newest `n` matching questions, still oldest first, by selecting `n + 1` rows newest first. The route passes `MAX_LISTED = 200` and sets `truncated` to true when a row was left out. With `limit=None` (the default) the function behaves as today, so no caller changes. A `limit` that isn't an integer of 1 or more raises `ValueError`. How the service reports that a row was left out is Execute's choice, as long as existing callers see no change. Rejected: the oldest `n` (the UI would never see the newest); a `limit` query parameter (not asked for); limiting in the route by slicing (still loads every row).
  - `pending_questions` is not limited: see the assumptions.
- **D6. Locked database: 503 `database_busy`.** Every operation first runs `_resolve_overdue`, an `UPDATE`, so even a `GET` needs SQLite's write lock. If another connection holds it past the driver's 5-second wait, SQLAlchemy raises `OperationalError`. The decorator recognises it by the driver's error code (`SQLITE_BUSY` or `SQLITE_LOCKED`, primary code only; never by matching message text) and answers 503 with code `database_busy` and detail "The database is busy. Try again." Any other database error is 500 `internal_error`. The log line is the class name only.
  - The request waits up to about 5 seconds per write (an answer has two) and holds one worker thread meanwhile. No retry inside the route. No change to `src/miles/db/engine.py`: SQLite tuning is out of scope (§5).
  - After 503 on a `GET`, nothing changed. After 503 on an answer, almost always nothing was stored, but the answer may have been stored if the lock came between the write and the final read. So the client reads the question again before sending the answer again. A repeated answer can never write twice: the second gets `already_resolved`.
  - Rejected: reading without resolving overdue questions when locked (an overdue question would show as pending, against §3.8); 500 (the UI couldn't tell "try again" from a fault); 409 (nothing about the question is in conflict).
- **D7. The list needs exactly one filter.** `status=pending` or `since`, never both, never neither: 422 with one entry, `loc` `["query"]`, type `filter_required`, a fixed sentence. Reason: the issue defines only those two lists, and a bare `GET /questions` would mean "all questions ever".
- **D8. `matched_choice` on every question.** For a choice question with an outcome, it is the choice whose `value` equals `answer_value`, with its `number` and `label`. Values are unique (`duplicate_values`), so the lookup is exact, done by code. It is `null` for free text and while pending, and also if no choice has that value. A timed-out choice question shows its default's choice. This is what lets either owner answer work (see below).

## Acceptance criteria

Tests are in `tests/test_api_questions.py` unless noted. Each starts the real app with `TestClient(..., base_url="http://127.0.0.1")` inside `with`, on the isolated database, and raises questions through `raise_question` on the test's `engine`. The clock is patched through `miles.db.base.utc_now`.

Issue criteria:

- [ ] **D5.** A choice question raised through the ask service is in `GET /api/questions?status=pending`. Posting `{"text": "2"}` answers 200 with `status` `answered`, `answered_by` `owner`, the second choice's value as `answer_value`, `answer_text` `"2"` and `matched_choice` the second choice. `read_question` then returns the same value, and the pending list is empty.
- [ ] The same works by label and by value in another case, and for a free-text question (`answer_value` trimmed, `answer_text` as typed, `matched_choice` null).
- [ ] **D6.** A question with a timeout and default, read after the clock passes `expires_at`, is `timed_out` with `answer_value` the default, `answered_by` `default`, `resolved_at` equal to `expires_at`, and `matched_choice` the default's choice. It is no longer in the pending list. An answer then gets 409 `already_resolved` and changes nothing.
- [ ] An answer at exactly `expires_at` gets `already_resolved`.
- [ ] Everything above passes on an app with no key, and on an app whose fake client fails the test if `send` is called. Afterwards the `ai_call` table is empty.
- [ ] The import test of non-functional requirement 3.
- [ ] The parameter-type test of non-functional requirement 2.

Lists:

- [ ] `status=pending` and `since` both return oldest first. `since` includes a question raised exactly at `since`, includes resolved ones, and excludes older ones.
- [ ] `since` given as `Z` and as an offset (`%2B13:00`) mean the same instant.
- [ ] With 201 questions, `since` returns the newest 200, oldest first, with `truncated` true; with 200, `truncated` false. (Lower `MAX_LISTED` by monkeypatch to keep the test fast.)
- [ ] In `tests/test_ai_ask.py`: `questions_since` with `limit`, without it (unchanged), and with a bad `limit`.
- [ ] No filter, both filters, `status=answered`, and `status=` followed by a marker word: each 422, with no marker in the body.
- [ ] `since`: no time zone, a date only, a bare number, a marker word, the parameter given twice, below and above the bounds, `0001-01-01T00:00:00+14:00` and `9999-12-31T23:59:59-14:00`. Each is 422, never 500, and echoes nothing.

Failures (each also asserts that the stored row is unchanged, read by plain SQL):

- [ ] Unknown id on read and on answer: 404, code `not_found`, detail "No question has this id."
- [ ] `question_id` of 0, -1, 2^63, a 30-digit number and a word: 422 on read and on answer.
- [ ] A second answer: 409 `already_resolved`, and the first outcome stays.
- [ ] Text that names no choice: 409 `no_matching_choice` with `choices` equal to the question's own list; the question stays pending and a correct answer then succeeds. Covered for a wrong word, `02`, and `7` on a three-choice question.
- [ ] The "2 blocks / 4 blocks / 6 blocks" case: posting `"2"` answers 200 with `answer_value` and `matched_choice.label` "4 blocks" and `answer_text` `"2"`. The test's comment says this is today's behaviour, kept on purpose until the owner decides, and points at the TODO entry.
- [ ] `no_matching_choice` where the follow-up read finds the question resolved (service function patched): 409 `already_resolved`. Where it finds none: 404.
- [ ] `InvalidAnswer` raised by the service (patched, each of `empty`, `too_long`, `not_text`): 422 with one entry at `loc` `["text"]`.
- [ ] Body validation, each 422 with a marker string in the request and none in the answer: missing `text`, `text` a number, a list, `null`; an extra field; empty; only spaces (also for a choice question); 4,001 characters; exactly 4,000 passes; a lone surrogate sent as `"\ud83d"` alone and inside other text; invalid JSON; a JSON array; a form-encoded body; `text/plain`; no body.
- [ ] A body of bytes that aren't UTF-8: the answer is 4xx, echoes nothing, logs no traceback and stores nothing. If it isn't the MILES body, add a `docs/TODO.md` entry; don't change `errors.py`.
- [ ] `POST /api/questions`, `DELETE /api/questions/1`, `PUT /api/questions/1` and `GET /api/questions/1/answer` answer 405 or 404 and change nothing.

Locked database (D6). The lock is a second connection that ran `BEGIN IMMEDIATE`. The tests shorten the wait themselves (for example a `connect` listener on `app.state.engine` that sets `PRAGMA busy_timeout`, then `dispose()`), with no product change:

- [ ] Each of the four routes answers 503 `database_busy` while the lock is held, and the row is unchanged.
- [ ] After the lock is released, the same four requests succeed on the same app. This shows no connection was left holding a lock.
- [ ] The log has one line naming the exception class and none of the question's text.
- [ ] In `tests/test_ai_ask.py`: each of the five service functions raises `OperationalError` under the lock and changes nothing, and works after release.

Privacy:

- [ ] With logging at DEBUG, `caplog` and `capfd` hold none of the marker strings used as prompt, value, label, default and answer, across: a successful list, read and answer; every failure above; the locked database; and a service function patched to raise an exception whose text and `params` hold a marker (answer 500 `internal_error`, body without the marker).
- [ ] No 422 body holds any part of what was sent.
- [ ] Every datetime in every answer parses as aware UTC.

General:

- [ ] Tests written and passing: `npm run test`.
- [ ] `npm run lint` and the type check pass; CI green.
- [ ] `/api/health` and `/api/ai/budget` answer as before.
- [ ] The diff to `router.py` is one import name and one line. No diff to `app.py`, `errors.py`, `deps.py`, `engine.py` or `conftest.py`.
- [ ] The `docs/TODO.md` entry on the label-number decision is byte-for-byte unchanged.
- [ ] The PR description starts with the merge gate.

Permanent docs (updated in this PR):

- [ ] `docs/architecture.md`: "API routes" lists the four routes; "Ask service" says the routes call it, describes `limit` on `questions_since`, and replaces "Nothing calls it yet". The bullet "A bare number is always the position in the list" stays as it is.
- [ ] `README.md` "Backend conventions": one sentence under "API errors" on `database_busy` (503) and `internal_error` (500) for the question routes, and that a refusal is 409.
- [ ] `docs/TESTING_AND_EVALUATION.md`: a new section "Manual Question Routes Testing (dev/test-only)" with `curl` rows against the running app on a temporary database, a script that raises invented questions, and rows for: pending list, answer by number, `no_matching_choice` with its choices, `already_resolved`, timeout, unknown id, an over-long body, and `database_busy`. Add it to the contents list.
- [ ] `docs/TODO.md`: see the next section.

### docs/TODO.md entries

| Entry on main | What this PR does |
|---|---|
| "T16 (#101): turn the ask service's failures into HTTP answers." | Settled by "Failure mapping", D3 and D5. Remove the entry. |
| "Owner to decide before #101 and #107: how to stop a number in a label being confused with the choice's position." | **Not decided here. Leave it exactly as it is.** It gates the merge. |
| "Test gap: the ask service with a locked database." | Settled by D6 and its tests. Replace it with one entry for #107: "the question routes answer 503 `database_busy` after a 5-second wait; the Chat section must keep its list, try again at the next re-read, and read a question again before re-sending an answer." |
| "T14 (#99) and T16: show the conversation service's failures." | Nothing for T16: these routes never call the conversation service or the startup sweeps. Leave the entry for PR #244. |

New entries to add:

- `pending_questions` has no row limit (see assumptions).
- `questions.py` and `chat.py` (PR #244) each have their own catch-all decorator and `internal_error` constant. Once both are merged, move one copy into `src/miles/api/errors.py`.
- A question read holds a worker thread for up to 5 seconds when the database is locked; a general fix (a shorter wait, or the engine fix in the entry from #225) belongs in the engine.
- PR #244 and this PR both add a line to `router.py` and edit the same sentences of `docs/architecture.md`; whichever merges second resolves the text conflict.

## Design notes

### Question shape

| Field | Type | Notes |
|---|---|---|
| `id` | int | |
| `source` | string | The feature that asked |
| `prompt` | string | |
| `kind` | `choice` or `free_text` | |
| `choices` | list or null | Each `{number, value, label}`; `number` is the position, from 1. Null for free text |
| `default_value` | string or null | |
| `expires_at` | datetime or null | |
| `status` | `pending`, `answered` or `timed_out` | |
| `answer_value` | string or null | What the caller reads back |
| `answer_text` | string or null | What the owner typed. Null after a timeout |
| `answered_by` | `owner`, `default` or null | |
| `resolved_at` | datetime or null | |
| `created_at` | datetime | When it was raised |
| `matched_choice` | `{number, value, label}` or null | D8 |

`updated_at` isn't sent.

### Failure mapping

| Failure | Status | `code` | `detail` | Extra |
|---|---|---|---|---|
| `QuestionNotFound` | 404 | `not_found` | "No question has this id." | |
| `AnswerRefused`, `already_resolved` | 409 | `already_resolved` | "This question already has an outcome." | |
| `AnswerRefused`, `no_matching_choice` | 409 | `no_matching_choice` | "That isn't one of the choices." | `choices` |
| `InvalidAnswer` `empty` | 422 | `validation_failed` | the standard one | `errors`: `loc` `["text"]`, type `answer_empty`, "The answer is empty." |
| `InvalidAnswer` `too_long` | 422 | `validation_failed` | | type `answer_too_long`, "The answer is longer than 4000 characters." (built from `MAX_ANSWER_CHARS`) |
| `InvalidAnswer` `not_text` | 422 | `validation_failed` | | type `lone_surrogate`, "The text holds a broken character." |
| Request fails validation | 422 | `validation_failed` | | From the existing handler in `errors.py` |
| Database locked past the wait | 503 | `database_busy` | "The database is busy. Try again." | |
| Anything else | 500 | `internal_error` | "Something went wrong. Try again." | |

Body validation normally refuses empty, over-long and broken text before the service runs, so the `InvalidAnswer` rows are a second line. An over-long text refused by body validation has pydantic's own type `string_too_long`; the other two use the same types and sentences on both lines.

### What each answer to the open decision changes

Neither is built here. Both leave the four routes, their status codes and the question shape as they are.

- **If the owner chooses "refuse labels that start with another choice's number":** the change is in `raise_question` (`_check_choices` in `src/miles/ai/ask.py`): one more `InvalidQuestion` reason, its tests, and the "A bare number" bullet in `docs/architecture.md`. In this PR, only one thing changes: the "2 blocks / 4 blocks / 6 blocks" route test has to store its question by plain SQL, because `raise_question` would refuse it, or be dropped. `matched_choice` stays; it is then only a display aid. No route or model changes.
- **If the owner chooses "the UI shows and confirms the matched label":** the outcome of a question is written once and can't be undone, so confirming before storing needs a way to ask "what would this text match?" without storing. That means: a public matching function in `miles.ai.ask` (today `_match` is private), and either an optional body field on the answer route or a fifth route that returns the would-be `matched_choice` and stores nothing. `AnswerBody` forbids extra fields, so adding an optional field later breaks no client. The response side is already there: `matched_choice` and `answer_text` are what the UI shows. The confirm step itself is T22's (#107). If the owner only wants the match shown after storing, nothing changes here at all.

If the decision arrives before Execute starts, the plan is revised first; Execute doesn't fold either option in by itself.

### Edge cases

- A `+` in a query string is read as a space, so `since=...+13:00` unencoded is a 422. Clients send `Z` or encode it. Note this in the architecture doc for T22.
- Extra query parameters are ignored by FastAPI. No route asks for one, so a client has no reason to put text there.
- A choice question given only spaces gets 422 `answer_empty` from body validation, where the service alone would say `no_matching_choice`. Both leave the question pending.
- The id `True` (`docs/TODO.md`, "Minor: `read_question(engine, True)`") can't arrive over HTTP: a path segment is parsed as an integer.
- A question deleted by plain SQL between the steps of an answer gives 404.
- Two answers at once: the service's guarded update lets one win; the other gets 409 `already_resolved`. One route-level test with two threads is enough; the service's own tests cover the rest.
- `docs/TODO.md` says to merge #218 (a database copy before upgrades) before a feature first writes `question`. These routes write only outcomes of questions that some feature raised, and no feature raises one yet, so the routes alone store nothing new. That entry stays.
- These routes answer any local caller, as every MILES route does until the Host check (PR #126) merges. They cost no money. They do return question text.

## Open Questions

1. **The merge gate above** (owner). Which option: refuse such labels, or show and confirm the match?
2. Is 200 the right most-recent limit for `since`, and should the pending list have one too?
3. Should `database_busy` also be given to the chat routes (PR #244) so the UI handles one code everywhere?

## Assumptions

- ASSUMED: errors use the body in `src/miles/api/errors.py`, not scope §3.9's object-shaped `detail` (because #109 replaced it and the issue names that body).
- ASSUMED: `already_resolved` and `no_matching_choice` answer 409 (because 422 is reserved for `validation_failed` with `errors`, and the chat routes in PR #244 use 409 for refusals).
- ASSUMED: the valid choices are a `choices` field next to `detail` and `code`, built in `questions.py` (because `errors` entries have a fixed meaning and `errors.py` is shared).
- ASSUMED: `questions_since` is limited to the newest 200 with a `truncated` flag, and there is no `limit` query parameter (because questions are never deleted, the UI needs the newest, and no paging was asked for).
- ASSUMED: `pending_questions` stays unlimited (because the TODO entry asks only about `questions_since`, a pending question that is left out could never be answered, and only MILES code raises them).
- ASSUMED: the list route refuses a request with no filter or both (because the issue defines only the two lists).
- ASSUMED: `status` accepts only `pending` (because that is the only value the issue names).
- ASSUMED: `since` is bounded to 2000-01-01 through 2100-01-01 UTC (because a time near year 1 or 9999 overflows when converted to UTC, and no question can be older than MILES).
- ASSUMED: a locked database answers 503 `database_busy` with no retry in the route and no change to the 5-second wait (because SQLite tuning is out of scope and the client can simply try again).
- ASSUMED: blank text is refused by body validation for both kinds of question (because no blank text can ever be a valid answer).
- ASSUMED: the answer response is the whole question plus `matched_choice` (because the issue says "returns the resolved question" and the open decision needs the matched choice visible).
- ASSUMED: `answer_text`, `value` and `source` are sent (because the UI shows what was typed and what was stored, and they are the owner's own data on a local-only API).
- ASSUMED: the catch-all decorator and the `internal_error` and `database_busy` codes live in `questions.py` (because PR #244 isn't merged and shared files should change little).
- ASSUMED: the lone-surrogate type name and sentence match PR #244's (because the UI should show one wording), written out here, not imported.
- ASSUMED: nothing for T16 follows from the TODO entry on the conversation service's failures (because these routes never call that service).
- ASSUMED: the merge gate is enforced by the PR description, the summary and this plan, not by code (because the pipeline has no other gate, and the entry must stay untouched).
