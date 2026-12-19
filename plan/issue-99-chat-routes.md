# Chat HTTP routes (T14, issue #99)

Issue: [#99](https://github.com/Archerenno/MILES/issues/99). Epic #17, task T14. Depends on #93 and #98, both merged.
Scope: `plan/epics/issue-17-miles-chat-core/scope.md`.

**Execute must read:** scope §3.9 (routes; its "Errors" paragraph is replaced, see D1), §3.6, §4.1, §4.3, §1.4 rows D1, D2, D8, D10, §6.4 item 21; `src/miles/ai/conversation.py` whole; `src/miles/api/errors.py` whole; README "Backend conventions" bullets "API", "API errors", "Calling Claude", "API tests"; the #17 entries of `docs/TODO.md`.

## Problem statement

The conversation service (#98) works but nothing calls it. This task puts it behind six HTTP routes and calls the chat startup sweep. After it merges, one local HTTP request sends parts of the owner's private system document to Claude and spends money. The routes are kept thin so that the review is about that step.

## Criticality: to be rated against HIGH

The summary stage rates this PR against HIGH on technical risk. Reverting the PR undoes none of the following.

1. **Money.** `POST /api/chat/messages` and the retry route are the first way to make a paid Claude call. With `MILES_AI_HARD_STOP` off (the default) nothing in MILES stops owner calls past the cap: the cap only shrinks them. The only limits are one call at a time and the size limits. Any program on this computer that can reach `127.0.0.1:<port>` can send messages: there is no login.
2. **Privacy.** Each send posts chosen parts of `private/systems/active-system.md`, the outline and recent history to Anthropic. Messages and replies are stored in the database in plain text, and the read routes return them to any local caller.
3. **The Host check isn't merged.** PR #126 (#86) is still a draft waiting for the owner. Until it merges, a web page can reach these routes by DNS rebinding: read the stored conversation and send paid messages. JSON-only bodies stop a plain cross-site form post but not rebinding. See Open Questions, item 3.
4. **Data that can't be rebuilt.** Conversations are the first such data, and MILES upgrades the database at every start with no copy (#40).
5. **Paying twice or for nothing.** Known and unchanged here; each has a `docs/TODO.md` entry that stays. Two MILES processes on one database can both pass the budget check, and one's sweep can fail a message the other is answering. A paid reply is lost if storing it fails, or if MILES closes mid-reply (2-second stop limit). Waiting for the AI lock has no timeout, so queued sends each hold a worker thread.
6. **The real model is untested.** Every automated test uses the fake client. Whether the real model obeys the data rule and the calendar wording is checked only by the owner-run rows of T18. The PR description must say so.
7. **No limit on request size.** A very large body is parsed before it's refused. Local callers only; recorded in `docs/TODO.md`, not built.

## Requirements

### Functional

1. A router `miles.api.chat` with prefix `/chat`, registered in `src/miles/api/router.py`, with exactly these routes (all under `/api`):

   | Route | Answer (200) |
   |---|---|
   | `GET /chat/status` | `ai` (`ready` or `no_key`, from `AIService.has_client`), `document` (the `DocumentState` value from `load_system_document`), `budget` (same fields as `GET /api/ai/budget`) |
   | `GET /chat/conversations/current` | `conversation_id` (null if none), `messages` (newest page, oldest first), `older_before` (null if no older page) |
   | `GET /chat/conversations/{conversation_id}/messages?before=&limit=` | Same body as above |
   | `POST /chat/messages` | Body `text`, `client_token`. Answer: `owner_message`, `reply` (or null), `failure_code` (or null), `budget` |
   | `POST /chat/messages/{message_id}/retry` | Body: an empty JSON object, required. Same answer as a send |
   | `DELETE /chat/conversations/{conversation_id}` | No request body. Answer `{"deleted": true}` |

2. Every failure the service can store or raise has one HTTP answer (full table in Design notes, "Failure mapping"). Raised failures use the error body of `src/miles/api/errors.py`: `{detail, code, errors?}`.
3. `sweep_pending_messages(engine)` runs in the lifespan directly after `sweep_started_calls(engine)`, before `build_ai_service` and before `yield`, so both sweeps finish before any request is served. An error in either stops the start.
4. Text with a lone surrogate (half of a surrogate pair) in `text` or `client_token` is refused with 422 before the service is called.
5. Path and query ids are bounded: `conversation_id`, `message_id` and `before` are 1 to 9223372036854775807 (2^63 - 1); `limit` is 1 to `PAGE_SIZE`, default `PAGE_SIZE`. Outside that is a 422.
6. A conversation can't be deleted while one of its messages is `pending`: the delete answers 409 `reply_in_progress` and deletes nothing.
7. Three small changes in `src/miles/ai/conversation.py` (Proposed implementation, step 2).

### Non-functional

1. **No text in errors or logs.** No error body, validation error, log line or traceback holds message text, reply text, document text or a `client_token`. No chat route lets an exception leave it (D4).
2. **No text in a URL.** Chat text travels only in JSON bodies. Paths and queries hold integers only.
3. **No session across a call.** No chat route takes `SessionDep`. They take `EngineDep`, `SettingsDep` and `AIServiceDep`. No connection is checked out while Claude is answering.
4. **Plain `def`.** Every chat route is a plain function, never `async def`.
5. **Thin routes.** Validation and mapping only. Anything else goes in `miles.ai`.
6. **Responses are pydantic models.** Every model in the module sets `hide_input_in_errors=True`; request models also set `extra="forbid"`.
7. **Fake client only in tests.** No test builds the real SDK client or needs a key. Synthetic text only.
8. **Hard rule 7 (manual steps).** No UI here. For the later UI: retry needs no retyping (empty body), a repeated `client_token` never pays twice, and one call (`current`) loads the conversation.
9. **Small edit to `src/miles/api/app.py`:** one more imported name and one call. Don't touch the `create_app` docstring, which PR #126 also edits.
10. **Don't touch** the question table, `miles.ai.ask` or anything for #100, and nothing under `.claude/`.

## Proposed implementation

1. **`src/miles/api/chat.py` (new).**
   - Response models: `ChatMessage` (`id`, `conversation_id`, `role`, `text`, `created_at`, `reply_status`, `failure_code`, `reply_to_id`, `advisory`, `outcome`, `context_headings`), `MessagesResponse`, `SendResponse`, `StatusResponse`, `DeletedResponse`. `failure_code` is a `Literal` of every value in `FAILURE_CODES`; `role`, `reply_status`, `outcome` and `document` are `Literal`s too.
   - Request models: `SendBody` (`text`: 1 to `MAX_MESSAGE_CHARS` characters; `client_token`: 1 to `MAX_CLIENT_TOKEN_CHARS`) and `RetryBody` (no fields). Limits are imported from the service, never repeated.
   - Validators on `SendBody`: a `mode="before"` check on both fields that refuses any character from U+D800 to U+DFFF, and a check that refuses a `text` of only whitespace. Each raises `PydanticCustomError` with a fixed text and its own type (`lone_surrogate`, `message_empty`). The before mode matters: the check must not depend on what pydantic does with such a string. `text` is never stripped or changed.
   - Ids use `Annotated[int, Path(ge=1, le=MAX_ID)]`, and `Query` likewise, with `MAX_ID = 2**63 - 1` defined once.
   - One decorator, used on all six routes, does the whole failure mapping (D4). Each route calls one service function and builds its response model inside the decorated function.
2. **`src/miles/ai/conversation.py`.**
   - `SendRefused` docstring: say that this request made no call, and that with `reply_in_progress` the message may already be stored (an overtaken send), so the caller should read the conversation again.
   - `_stored_result`: when the reply row is gone (a delete between the two reads), raise `MessageNotFound`, not `NoResultFound`.
   - `delete_conversation`: take `_CLAIM_LOCK`, and raise `SendRefused(CODE_REPLY_IN_PROGRESS)` if a message of that conversation is `pending`. An unknown id still raises `ConversationNotFound`. Update its docstring.
3. **`src/miles/api/app.py`.** Import `sweep_pending_messages` and call it on the line after `sweep_started_calls(engine)`. Nothing else.
4. **`src/miles/api/router.py`.** Include `chat.router`.
5. **`src/miles/api/ai.py`.** Move the part of `get_budget` that builds `BudgetResponse` into a function `budget_response(status)`, which chat reuses. Fix the comment there as its `docs/TODO.md` entry asks. The module still must not import the service or a client.
6. **Tests:** `tests/test_api_chat.py` (new), additions to `tests/test_ai_conversation.py` and `tests/test_api_ai.py`.
7. **Docs:** see "Permanent docs" under Acceptance criteria.

### Key decisions

- **D1. Error body.** The one in `src/miles/api/errors.py`, built with `error_response` and `not_found`. The scope's "`detail` becomes an object" paragraph is out of date and isn't followed.
- **D2. A stored failure is a 200, a refusal is an error.** When the message is stored and its call failed, the answer is 200 with `reply: null` and a `failure_code`, as `SendResult` has it and scope §3.9 says. Only a request that wasn't carried out gets an error status.
- **D3. Both owner decisions need no code.** `budget_hard_stop` is mapped whether it's raised before storing (409) or stored during the call (200 with the code), and a test runs with the hard stop on at the cap and another with it off. A Claude Console limit reaches MILES as an `AIUnavailable`, whose four codes are all mapped. The backup question (#40) only changes merge order. Nothing here reads or depends on either answer.
- **D4. No exception leaves a chat route.** uvicorn logs an unhandled exception with its traceback, and Starlette re-raises it even when a 500 handler is installed, so an app-level handler can't stop that. A `UnicodeEncodeError` holds the whole text in `.object` and in its `repr`, and a pydantic `ValidationError` prints its input. So the decorator catches `Exception` last, logs one line with only the route's name and `type(error).__name__` (never `exc_info`, `logger.exception`, `str(error)` or `repr(error)`), and answers 500 `internal_error`. Rejected: an exception handler in `app.py` (doesn't stop the log, and grows the file PR #126 edits); letting FastAPI answer 500 (logs the traceback).
- **D5. Delete while a reply is pending is refused, in the service.** Under the claim lock a claim can't start between the check and the delete, so in one process a delete never drops a paid reply. Rejected: allowing it (the reply is paid for and thrown away, and the send answers 404); checking in the route (logic in a route, and a claim could start in between).
- **D6. Retrying an answered message while another is pending stays `reply_in_progress`.** No call is made either way, and the UI reads the conversation again after that code. A test pins it. Rejected: changing `retry_message` (a behaviour change to reviewed code for a case only a double click reaches).
- **D7. Out-of-range ids are a 422, not a 404.** They can never name a row, the existing handler answers them without echoing the value, and they never reach the database driver.

## Acceptance criteria

All in `tests/test_api_chat.py` unless another file is named. Every test uses `ai_client`, `ai_app` and `fake_claude`, or the plain `client`, and synthetic text with unique marker strings.

**Issue criteria**

- [ ] D1: with a synthetic document that has a gears section, `POST /api/chat/messages` with "what gear am I in?" stores the owner message; the fake client's one request holds the gears section inside a marked data section; the answer has the reply with `advisory: true`, `failure_code: null` and the budget; `GET current` then returns both messages.
- [ ] D2: that request's system prompt says MILES can't see the calendar.
- [ ] D8, no key (plain `client`): `GET /api/chat/status` has `ai: "no_key"`; a send answers 409 `no_api_key` and stores nothing; messages stored earlier (inserted by the test) are still returned by both read routes. With the fake client, `ai` is `ready`.
- [ ] Hard stop on and spend at the cap: a send answers 409 `budget_hard_stop`, nothing is stored, the fake client got nothing, and `status` shows `state: "stopped"`. With the hard stop off at the cap, the send succeeds.
- [ ] D10: across a full send, no request to the fake client contains the private folder's path, the document's path, the database path, the repo root or the value of any setting.
- [ ] Logs: a full send through a real uvicorn server (bound to `127.0.0.1` on `free_port`, app built with the fake client, run the way `tests/test_server.py` runs one) with every logger captured at `DEBUG`, including `uvicorn.access`, `uvicorn.error` and `sqlalchemy`: no record holds the message marker, the reply marker, the document marker or the `client_token`. The access record for `POST /api/chat/messages` is present, which proves the capture works.
- [ ] No chat text in a URL: every chat route's path and query parameters are `int` (read from the app's routes), and only the two `POST` routes take a body.
- [ ] Session rule: `miles.api.chat` never names `SessionDep` or `get_session` (source check); every chat endpoint is a plain function (`inspect.iscoroutinefunction` is false); a fake client whose `send` checks `engine.pool.checkedout() == 0` passes; after a send that ends in 500 the pool has nothing checked out. `tests/test_api_session.py` already holds the test that a request session never commits by itself, and stays unchanged.

**Startup (point 2)**

- [ ] A database seeded before the start with one `started` `ai_call` and one `pending` owner message: the very first request (`GET current`) already shows `reply_status: "failed"` and `failure_code: "interrupted"`, and the call is `unknown`.
- [ ] `test_startup_order` in `tests/test_api_ai.py` lists `migrate_to_head`, `create_db_engine`, `sweep_started_calls`, `sweep_pending_messages`, `build_ai_service`.
- [ ] Either sweep raising stops the start, and the engine is disposed (parametrised over both sweeps; this also closes the "failing startup sweep" test gap in `docs/TODO.md`).

**Failure mapping (point 3)**

- [ ] One parametrised case per row of the "Failure mapping" table.
- [ ] Each `AIUnavailable` category queued in the fake client gives 200 with its `ai_*` code; the message then reads back as failed with that code; a retry with a queued reply gives 200 with the reply and no second owner message.
- [ ] `internal_error`: the test patches the service's storing step to raise an error whose text and `repr` hold a marker. The answer is 500 `internal_error` in the MILES body, without the marker; captured logs hold the class name and no marker; `GET current` shows the message failed with `internal_error`; a retry then works.
- [ ] A guard test: the `failure_code` `Literal` equals `conversation.FAILURE_CODES`, and the raised codes the route words equal `{no_api_key, budget_hard_stop, reply_in_progress}`, so a new code fails a test until it's mapped.
- [ ] Overtaken send: with `send_message` patched to raise `SendRefused("reply_in_progress")` the route answers 409; and with a `pending` message in the conversation a send answers 409 and the fake client gets nothing. `tests/test_ai_conversation.py` keeps its overtaken-send case.
- [ ] A repeated `client_token` returns the stored result, and the fake client has one request.
- [ ] Retry: an unknown id and a MILES message's id give 404; an answered message returns the stored result with no call; an answered message while another is pending gives 409 (D6).
- [ ] `tests/test_ai_conversation.py`: `_stored_result` raises `MessageNotFound` when the reply row is gone between its reads.

**Text safety (point 4)**

- [ ] `text` and `client_token` holding half of a surrogate pair (sent as the JSON escape `"\ud83d"`, with marker text around it) each give 422 `validation_failed` with `type: "lone_surrogate"` and `loc` `["text"]` or `["client_token"]`; `send_message` isn't called (patched to fail the test); nothing is stored; the answer and the captured logs don't hold the marker.
- [ ] Empty, whitespace-only and 4,001-character text, a missing or 201-character token, an extra field, a body that isn't an object, a retry body with a field, a retry with no body, and valid JSON sent as `text/plain`: each is refused, stores nothing, sends nothing and echoes no marker.
- [ ] A body that isn't valid UTF-8: whatever status FastAPI gives (400 expected), the answer and the logs hold none of its bytes. Pin the status found.
- [ ] Every 422 from a chat route follows the existing no-echo rule: a marker in each field never appears in the answer.

**Ids (point 5)**

- [ ] For each of `conversation_id`, `message_id` and `before`: 0, -1, 2^63, a 30-digit number and `abc` give 422, and the service isn't called. 2^63 - 1 gives 404 for the two ids, and as `before` on a real conversation it gives the newest page. `limit` 0 and `PAGE_SIZE + 1` give 422; no `limit` gives `PAGE_SIZE`.
- [ ] Paging: with more than `PAGE_SIZE` messages, `current` returns the newest page and an `older_before`; following it returns the rest, oldest first, with `older_before: null`. An unknown conversation gives 404.

**Delete (point 6)**

- [ ] With a fake client that blocks inside `send` until released: while the send waits, `DELETE` answers 409 `reply_in_progress` and `GET current` still shows the `pending` message; a second send answers 409; after release the first send answers 200 with its reply; `DELETE` then answers 200 `{"deleted": true}`, `current` has `conversation_id: null`, the `ai_call` rows remain, and the next send starts a new conversation with a higher id.
- [ ] `tests/test_ai_conversation.py`: `delete_conversation` raises `SendRefused` for a conversation with a `pending` message and deletes nothing; an unknown id still raises `ConversationNotFound`.
- [ ] Deleting an unknown conversation gives 404. `MessageNotFound` raised by a send (patched) gives 404.

**Whole change**

- [ ] The guard in `tests/test_api_ai.py` that `miles.api.ai` imports no service or client still passes, and `GET /api/ai/budget` answers exactly as before.
- [ ] Tests written and passing; `npm run check` passes in the worktree; CI green.
- [ ] No diff under `.claude/`, in `uv.lock`, in any migration, in the question table or `miles.ai.ask`. The `app.py` diff is two lines.
- [ ] The PR description states: the HIGH rating and the risks above; that the real model's behaviour is checked only by owner-run rows (T18); and, at the top, that the owner's answers to Open Questions 1 and 2 are due before merge.
- [ ] Permanent docs updated:
  - `README.md` "Backend conventions": in "API", the start now also marks cut-off chat messages failed, and a route whose work includes a Claude call takes the engine, not `SessionDep`; a new "Chat routes" bullet (the six routes, the first write routes, text only in JSON bodies and never in a URL, the failure mapping, why no exception leaves a chat route, the id bound, delete refused while pending).
  - `docs/architecture.md`: "API routes" (the route list) and "Conversation service" ("Nothing calls them yet" goes; the startup sweep is called; delete is refused while pending; `SendRefused` after an overtaken send).
  - `docs/TESTING_AND_EVALUATION.md`: a new section with the next free number, with rows that need no Claude: `miles serve` on a temporary database with no key (status `no_key`, send refused, 422 for a bad body and an out-of-range id, 404 for an unknown conversation, nothing of the body in the server's output). Rows that need a reply are T18's.
  - `docs/TODO.md`: see "TODO entries".

## Design notes

### Failure mapping

| From the service | Status | `code` | `detail` |
|---|---|---|---|
| `SendResult` with a reply | 200 | none | |
| `SendResult` with `failure_code` `ai_auth_failed`, `ai_rate_limited`, `ai_unreachable`, `ai_rejected`, `interrupted`, `internal_error`, `no_api_key` or `budget_hard_stop` | 200 | none; the code is in `failure_code` and `owner_message.failure_code` | |
| `SendRefused("no_api_key")` | 409 | `no_api_key` | "No Claude API key is set." |
| `SendRefused("budget_hard_stop")` | 409 | `budget_hard_stop` | "This month's Claude budget is used up." |
| `SendRefused("reply_in_progress")` from send, retry or delete, including an overtaken send | 409 | `reply_in_progress` | "MILES is still answering." |
| `InvalidMessage` (reached only if route validation is bypassed) | 422 | `validation_failed` | the existing sentence, with one `errors` item: `loc` `["text"]`, type `message_empty` or `message_too_long`, fixed text |
| `MessageNotFound` | 404 | `not_found` | "No message has this id." |
| `ConversationNotFound` from the paged read or the delete | 404 | `not_found` | "No conversation has this id." |
| `ConversationNotFound` inside `GET current` (deleted between its two reads) | 200 | none | the empty answer |
| Anything else, including `ValueError`, `UnicodeEncodeError`, a database error and `BudgetRefused("paused")` | 500 | `internal_error` | "Something went wrong. Try again." |
| Request validation | 422 | `validation_failed` | existing handler |

`interrupted` is only ever stored (by the sweep), so it's seen through the read routes. `no_api_key` and `budget_hard_stop` can be stored too, if the state changes between the first check and the call.

### Edge cases

- **Overtaken send.** A retry starts just as the failed send finishes: the send answers 409 although its message is stored. A second request with the same `client_token` then returns the stored result. The UI must read the conversation again after `reply_in_progress` (recorded in `docs/TODO.md` for the UI tasks).
- **500 after the message was stored.** The message is failed with `internal_error`, so the conversation isn't blocked. If the error came before storing, nothing is stored and the same `client_token` is safe to send again.
- **The client goes away mid-send.** The route runs to the end in its worker thread and the reply is stored; `GET current` shows it.
- **MILES closes mid-send.** The next start's two sweeps mark the call `unknown` and the message `interrupted`.
- **A reply holding a lone surrogate** can't be stored: 500, `internal_error`, nothing logged. The reply is paid for and lost. Not handled further, because the API is very unlikely to send one.
- **A stuck `pending` message** (marking it failed also failed) refuses sends and the delete until the next start. Unchanged; it has its TODO entry.
- **Stored text can't hold a lone surrogate** (SQLite refuses it), so encoding a response can't fail on one.
- **`GET /chat/status` reads the document file on each call** to get its state. It's at most 1 MB.
- **A malformed key** shows as `no_key`, as the service has it. Its own wording is the owner's open question for T20.
- **A second MILES process** is unprotected, as today.

### TODO entries (`docs/TODO.md` on main)

Remove, settled here: "T14 (#99): rate its criticality against HIGH" (its risks go in the PR description; the separate entries for two processes, the lock timeout and lost replies stay); "deleting a conversation while a reply is pending"; "bound path and query ids"; "run both startup sweeps before serving requests"; "`internal_error` can be stored after an exception"; "an overtaken send raises `SendRefused` although its message is stored"; "reject text with a lone surrogate"; "a delete between the two reads in `_stored_result`"; "retrying an answered message while another is pending"; "Test gap: a failing startup sweep"; "Correct a comment in `src/miles/api/ai.py`".

Change: "show the conversation service's failures" becomes T16-only, plus a line for the UI tasks (T19 to T21): word each stored failure code, `internal_error` as "something went wrong, try again", and read the conversation again after `reply_in_progress`. "Malformed key wording" names T20 only. "Owner to make one real Claude call" says the send route now exists.

Keep unchanged, the owner's: "what limits Claude spending", "Decide on a backup", "should #98 wait for a database backup (#40)", "confirm `internal_error` as a stored failure code".

Add: owner to confirm the assumptions that change behaviour (409 for refusals, the delete refused while a reply is pending, 422 for out-of-range ids); chat requests have no size limit; a body that isn't UTF-8 gets FastAPI's own error shape; PR #126 must add its `base_url` to any `TestClient` that `tests/test_api_chat.py` builds itself.

### Assumptions

- ASSUMED: all three `SendRefused` codes answer 409 (because the scope gives codes but no statuses, the frontend's `ApiError` reads the code, and one status for "not now" is the smallest rule).
- ASSUMED: a stored failure answers 200 with `failure_code` (because scope §3.9 says the send returns "the reply or failure code", and the message was stored).
- ASSUMED: an unexpected error answers 500 with `code` `internal_error`, and only its class name is logged (because a traceback could hold private text, and the TODO asks for a safe answer).
- ASSUMED: all six routes get that protection, not only send and retry (because the read routes return message text too, and one rule is easier to review).
- ASSUMED: the delete is refused with 409 `reply_in_progress` while a reply is pending, checked in the service under the claim lock (because dropping a paid reply is the worse outcome, and the wait is at most one call).
- ASSUMED: `delete_conversation` reuses `SendRefused` instead of a new exception class (because the code and the HTTP answer are the same, and it adds no new type).
- ASSUMED: retrying an answered message while another is pending keeps answering `reply_in_progress` (because no call is made either way, and it avoids changing reviewed service behaviour).
- ASSUMED: out-of-range ids, and `before` and `limit` outside their bounds, are 422, not 404 (because the existing handler answers them safely and they never reach the database).
- ASSUMED: the upper bound is 2^63 - 1 (because that is the largest integer SQLite stores).
- ASSUMED: a lone surrogate is refused in `client_token` as well as `text` (because the token is stored in the same row and would raise the same error).
- ASSUMED: whitespace-only text is refused at the route with 422 before the key and budget checks (because the route validates first; the service's own order is unchanged).
- ASSUMED: the three service changes belong to this task (because the TODO entries assign them to T14, routes may hold no logic, and #100 doesn't touch `miles.ai.conversation`).
- ASSUMED: `ChatMessage` leaves out `client_token` and `updated_at` (because nothing stated needs them).
- ASSUMED: `GET current` answers the empty shape if the conversation is deleted between its two reads (because a 404 for "current" means nothing to the UI).
- ASSUMED: the budget in chat answers is built by a function shared with `GET /api/ai/budget`, kept in `src/miles/api/ai.py` (because two copies of the money formatting could drift).
- ASSUMED: `GET /chat/status` reports only `ready` or `no_key` (because that is the scope's contract, and the malformed-key wording is an open owner question).
- ASSUMED: the manual section has only no-key rows (because the fake-Claude start script and the Chat rows are T18).
- ASSUMED: the existing `tests/test_api_session.py` satisfies "a session never commits by itself", with new tests that chat routes hold no session (because chat routes don't use `SessionDep` at all).
- ASSUMED: the "failing startup sweep" test gap and the `ai.py` comment are fixed here (because this task edits both places and each is a few lines).
- ASSUMED: no request size limit, Host check or login is added here (because none is in the issue, and #126 owns the Host check).

## Open Questions

Owner decisions. None blocks writing the code. Items 1 and 2 are due before this PR merges, and neither answer needs a code change (D3).

1. **What limits Claude spending?** A spend limit in the Claude Console, `MILES_AI_HARD_STOP` on, or neither. While the hard stop is off, a Console limit is the only hard limit on what MILES can spend.
2. **Does a database backup (#40) come first?** After this merges, conversations that can't be rebuilt are stored, and every start upgrades the database with no copy.
3. **Should PR #126 (Host check) merge before this?** It isn't in `docs/TODO.md` as a decision, but until it merges a web page can reach these routes by DNS rebinding (risk 3).
4. Still open from earlier tasks and unchanged here: confirm `internal_error` as a stored code; own wording for a malformed key (T20).
5. Confirm the behaviour-changing assumptions: 409 for refusals, the delete refused while a reply is pending, 422 for out-of-range ids.
