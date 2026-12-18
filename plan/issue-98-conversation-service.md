# Conversation service: send, retry and the interrupted sweep (T13, #98)

Epic #17 (ML-16), task T13. Scope: `plan/epics/issue-17-miles-chat-core/scope.md` §3.5 to §3.7, §3.9, §4.3, §6.4.
Written from `origin/main` at `213dd07`. Depends on #92, #95, #96 and #97, all merged.

## Problem statement

MILES can load the system document, choose parts, assemble a prompt, call Claude and store messages, but nothing joins these up. This task builds the one operation every input uses, "the owner said this": store the owner's message, build the least context, make one paid call, store the reply or a failure code, and let a failed message be retried without retyping. The typed route (#99) and voice input (#73) will both call it. Nothing calls it until #99.

It is also the first code that stores conversations and the first that connects the part selector and the outline to a paid call. So it must settle the open `docs/TODO.md` entries about what each message sends and about two calls being paid for one message.

## Requirements

### Functional

**Send** (`send_message`)

1. Refuse early, storing nothing and calling nothing, in this order:
   1. extra data sections that are invalid (`ValueError`, a caller bug; see 14);
   2. no Claude client (`no_api_key`);
   3. budget state `stopped` (`budget_hard_stop`);
   4. text that is empty or only whitespace, or longer than `MAX_MESSAGE_CHARS` (4,000 characters, a starting value);
   5. an owner message in the current conversation still `pending` (`reply_in_progress`).
2. If the `client_token` was seen before, return what is stored for it (the owner message, and its reply or failure code). No call is made.
3. Otherwise, in one short transaction: create a conversation if there is none, store the owner message as `pending` with its token, commit. Checks 1.5 and 2 and this insert happen together under the claim lock (see 16), so two sends at once can't both pass.
4. Build the context with no session open: load the document, read the budget state and its limits, read the history, select parts, build the outline and sections, assemble the prompt.
5. Call `AIService.call` with `request_type` `chat`, `origin` `owner`, `essential` true, `quality` `standard` and the state's output limit.
6. In one short transaction: on a reply, mark the owner message `answered` and store the MILES message (`advisory` true, the call's `outcome`, `context_headings`, `reply_to_id`). On a failure, mark it `failed` with a code.
7. Return the owner message, the reply or the failure code, and the budget status read after the call.

**Retry** (`retry_message`)

8. Takes an owner message id. Refuses as in 1.1 to 1.3 and 1.5. An unknown id, or the id of a MILES message, raises `MessageNotFound`.
9. A `failed` message is claimed with one guarded update that sets `reply_status` to `pending` and `failure_code` to null in the same statement. Then steps 4 to 7 run. No new owner message is stored.
10. An `answered` message returns its stored result with no call. A `pending` one is refused with `reply_in_progress`.

**Sweep** (`sweep_pending_messages`)

11. Marks every `pending` owner message that no call in this process is working on as `failed` with code `interrupted`, and returns how many. #99 calls it at startup.

**What each message sends**

12. The outline has a size limit (see "Outline" in Design notes), and MILES is told in the system prompt when it was cut.
13. Each chosen part is charged a fixed overhead for its tags and label, so the document limit covers them too.
14. Extra data sections from the caller go into the final owner turn after the document sections. Each must pass the same kind and label checks as `build_prompt` applies, must not use the kinds `outline` or `system_document`, and together they may hold at most `MAX_EXTRA_SECTION_CHARS` (8,000) characters of label and text.
15. History is whole exchanges only: an owner message and the MILES reply to it. Failed and pending owner messages have no reply, so they are never sent. Stored roles map `owner` to `user` and `miles` to `assistant`.

**One paid call for one message**

16. A process-wide claim lock covers only the short claim transactions and the sweep, never the Claude call. A set of in-flight owner message ids, changed only under that lock, records which messages a call is working on.
17. Every write that changes `reply_status` is one guarded `UPDATE ... WHERE id = ? AND reply_status = ?`, and the code acts on its row count.

**Part selection words** (`miles.ai.selection._words`)

18. "don't" no longer gives the word "don", and composed and decomposed forms of the same text match (see "Words" in Design notes).

### Non-functional

- **Reliability (scope §4.3).** The owner's message is committed before the call. No session, connection or transaction is held during the call. A repeated `client_token` never makes a second call.
- **Cost.** One message makes at most one Claude call, on Haiku. Everything a message sends is under a fixed limit, so the worst-case cost of one message is fixed (see "Size of one request").
- **Privacy.** The module logs nothing. No exception, `repr` or failure code holds message, document or reply text. Tests use synthetic data only.
- **Layering.** No FastAPI import. `miles.ai` keeps its import rule (`tests/test_ai_imports.py`). Failures are typed exceptions that carry a code from constants.
- **Rules are deterministic (hard rule 2).** Selection, the outline cut and every refusal are plain code. No extra Claude call.
- **Manual steps (hard rule 7).** No UI here. Retry reuses the stored text, so nothing is retyped.
- **No migration.** No table, column or constraint changes, so there is one migration head before and after. Nothing here can cause two heads.
- **No new dependency or setting.** The new limits are constants.

## Proposed implementation

### Files

| File | Change |
|---|---|
| `src/miles/ai/conversation.py` | Add `send_message`, `retry_message`, `sweep_pending_messages`, `SendResult`, the failure types and the code constants. The existing three functions are unchanged. |
| `src/miles/ai/context.py` | Outline format and limit; `document_sections` returns how many headings were left out; `build_prompt` takes that count and adds the fixed sentence; a public `check_section`; outline wording in `_SYSTEM_PROMPT`. |
| `src/miles/ai/selection.py` | `_words` (contractions, normalisation); `PART_OVERHEAD_CHARS` added to a part's cost. |
| `src/miles/ai/budget.py` | `Limits.outline_chars`: 6,000 in `NORMAL_LIMITS`, 2,000 in `DEGRADED_LIMITS`. |
| `src/miles/ai/service.py` | One read-only property, `AIService.has_client`. Nothing else. |
| `tests/test_ai_conversation.py` | New tests (below). Existing ones stay. |
| `tests/test_ai_context.py`, `tests/test_ai_selection.py`, `tests/test_ai_budget.py`, `tests/test_ai_service.py` | Updated and extended for the changes above. |
| `docs/architecture.md` | New "Conversation service" section; small corrections in "Part selection", "Prompt assembly", "AI service" and "Budget" where they say the outline has no limit or that T13 will call them. |
| `docs/TODO.md` | Remove the settled entries and add the new ones (see "TODO entries"). |
| `README.md` | One sentence in the "Calling Claude" convention: chat goes through `send_message`, never `AIService.call` directly. Only if it fits the existing bullet. |

Not touched: `src/miles/api/app.py`, `src/miles/api/deps.py`, `tests/conftest.py` (sibling tasks #93 and #86 are changing them), any route, any migration, the frontend, `.claude/`.

### Public surface of `miles.ai.conversation`

```python
MAX_MESSAGE_CHARS = 4_000
MAX_EXTRA_SECTION_CHARS = 8_000
MAX_CLIENT_TOKEN_CHARS = 200

# Codes, each written once. Scope §3.9 names all but the last.
CODE_NO_API_KEY = "no_api_key"
CODE_BUDGET_HARD_STOP = "budget_hard_stop"
CODE_REPLY_IN_PROGRESS = "reply_in_progress"
CODE_INTERRUPTED = "interrupted"
CODE_INTERNAL_ERROR = "internal_error"
AI_FAILURE_CODES = {          # AIUnavailable.category -> failure_code
    "auth": "ai_auth_failed",
    "rate_limited": "ai_rate_limited",
    "unreachable": "ai_unreachable",
    "rejected": "ai_rejected",
}
FAILURE_CODES: frozenset[str]  # every value that may be stored in message.failure_code

class SendRefused(Exception):      # .code: no_api_key | budget_hard_stop | reply_in_progress
class InvalidMessage(ValueError):  # .reason: "empty" | "too_long"; never holds the text
class MessageNotFound(LookupError):  # .message_id only

@dataclass(frozen=True)
class SendResult:
    owner_message: Message
    reply: Message | None        # set when owner_message.reply_status == "answered"
    failure_code: str | None     # set when it is "failed"
    budget: BudgetStatus

def send_message(settings, engine, ai: AIService, text: str, *, client_token: str,
                 extra_sections: Sequence[DataSection] = (), zone: tzinfo | None = None) -> SendResult
def retry_message(settings, engine, ai: AIService, message_id: int, *,
                  extra_sections: Sequence[DataSection] = (), zone: tzinfo | None = None) -> SendResult
def sweep_pending_messages(engine) -> int
```

Module functions, not a class, because the module's three existing operations are functions that take the engine. `zone` is passed on to `budget_status` and used for the date line, as `miles.ai.budget` does, so tests fix it. The local time comes from `miles.db.base.utc_now()` looked up at call time, so tests patch the clock the same way as the budget tests.

A mistyped code can't be stored: the only code that writes `failure_code` is one private helper that raises `ValueError` for a value outside `FAILURE_CODES`.

The returned `Message` rows are read in a fresh session after the commit, never handed out from a committed session (their attributes would be expired and unreadable once it closes).

### The flow in detail

```
send_message
  check extra sections, client_token shape     -> ValueError
  ai.has_client is False                       -> SendRefused(no_api_key)
  budget state == stopped                      -> SendRefused(budget_hard_stop)
  text empty / over 4,000                      -> InvalidMessage
  with CLAIM_LOCK, one transaction:
      current conversation has a pending owner message -> SendRefused(reply_in_progress)
      a message has this client_token                  -> return its stored result
      create the conversation if none; insert owner message (pending); commit
      add its id to IN_FLIGHT
  try:  answer(owner message)
  finally: with CLAIM_LOCK: remove the id from IN_FLIGHT

answer(owner message)                 # shared by send and retry; no session held
  document = load_system_document(settings)
  status   = budget_status(...); limits = limits_for(status.state)
  pairs    = newest limits.history_messages // 2 exchanges   (short read)
  chosen   = select_parts(text, previous owner text, document.parts, limits.document_chars)
  sections = document_sections(chosen, every heading path, outline_chars=limits.outline_chars)
  prompt   = build_prompt(..., sections + extra_sections, history, headings_left_out=...)
  result   = ai.call(AIRequest("chat", "owner", True, "standard", ...))
  on AIResult:      store the reply     (guarded, see below)
  on AIUnavailable: mark failed with AI_FAILURE_CODES[category]
  on BudgetRefused("hard_stop"): mark failed with budget_hard_stop
  on NoApiKey:      mark failed with no_api_key
  on any other Exception: mark failed with internal_error, then raise it unchanged
  return SendResult(rows re-read, budget_status(...) read now)
```

Storing the reply is one transaction:

1. `UPDATE message SET reply_status = 'answered' WHERE id = ? AND role = 'owner' AND reply_status = 'pending'`.
2. If one row changed: read that row's `conversation_id` and insert the MILES message with **that** `conversation_id` and `reply_to_id` set to the owner message's id. Commit.
3. If no row changed: store nothing. If the owner message no longer exists, raise `MessageNotFound`. If it exists in another status, return what is stored for it.

Marking a message failed is the same guarded update with `reply_status = 'failed'` and the code, and treats "no row changed" the same way.

The whole of `answer` from the document load to the final store sits inside the `except Exception` handler, so a bug or a database error there doesn't leave the message `pending` and block every later send.

### How the points in the brief are settled

**1. Outline limit.** See "Outline" in Design notes: one heading per line instead of the full path, a limit of 6,000 characters (2,000 in `degraded`) held in `Limits`, whole heading levels dropped deepest first, and a fixed sentence in the system prompt giving the two counts.

**2. Contractions and Unicode.** See "Words" in Design notes.

**3. The four `T13` entries from PR #221.** The reply's `conversation_id` is read from the owner message's row inside the storing transaction and never passed in. History is built from MILES messages and the owner message each answers, both required to be in the same conversation, so a failed or pending message can't appear, and roles are mapped there. Codes come only from the constants above, through one checked helper. The retry claim sets `pending` and clears `failure_code` in one statement.

**4. Conversation deleted while a reply is pending.** The delete cascades, so the owner message is gone when the reply arrives. The guarded update changes no row, nothing is inserted (so no foreign key error and no orphan reply), and `MessageNotFound` is raised for the route to map to `not_found`. The reply text is dropped, not returned: a reply shown but not stored would disagree with the database on the next load. Its cost stays in `ai_call`. The same applies when the call fails after the delete. `delete_conversation` is unchanged; whether the route refuses the delete is #99's decision.

**5. Races.** For each case, what stops a second paid call:

| Racing a call under way | What happens |
|---|---|
| A second send, new token | The claim sees the `pending` message under the lock: `reply_in_progress`. |
| A second send, same token | Same refusal while the first is pending; afterwards, the stored result. The unique `client_token` constraint is the backstop. |
| Two sends at the same instant | The claim lock makes check and insert one step, so exactly one inserts. |
| A retry of the pending message | The guarded update needs `failed`, finds `pending`: `reply_in_progress`. |
| Two retries of one failed message | One guarded update wins; the other finds `pending` and is refused. |
| A retry while another message in the conversation is pending | Refused, `reply_in_progress`. |
| The sweep | It skips ids in `IN_FLIGHT`, so the message stays `pending` and can't be retried until its call ends. |
| A retry after the call ended | `answered`: stored result, no call. `failed`: a new call, which is what retry is for. |

Without the in-flight set, a sweep during a call would mark the message `failed`, a retry would then start a second call, and the first call's guarded update would find `pending` again and succeed: two paid calls. That is why the sweep must skip in-flight ids, and a test pins it.

Lock order: the claim lock is never held while waiting for or holding the AI lock.

**6. Migration.** None, and no second head.

### Alternatives rejected

- **Count the outline towards the document limit.** A long outline would then crowd out the parts that answer the question, and the selector's contract (parts and a limit) would have to know about the outline.
- **Cut the outline in document order.** It loses the whole end of the document. Dropping the deepest levels keeps every top-level topic visible, which is what the outline is for.
- **Tell MILES about the cut inside the outline section.** Section text is outside text; a heading could imitate the note. The system prompt is written only by code, and the sentence holds two numbers and no document text.
- **A partial unique index ("one pending message per conversation") instead of the claim lock.** Stronger, and it would cover two processes, but it is a migration, and the brief prefers none. Recorded in `docs/TODO.md` as the fix if two processes ever matter.
- **An attempt counter on the message, so a late reply from a superseded call is recognised.** A migration, for a case the in-flight set already prevents inside one process.
- **Holding the claim lock for the whole call.** A second send would wait for seconds instead of being refused at once, as the issue requires.
- **Returning a reply that couldn't be stored.** See point 4.
- **A list of contractions in `COMMON_WORDS`.** Long and never complete. A rule on the ending covers them.
- **Stripping accents so "cafe" matches "café".** Not asked for, and it changes words in other languages.
- **Checking "no key" from `settings.anthropic_api_key`.** Tests and #93's fake-client hook give the service a client with no key set. Whether the service has a client is the truth.
- **A cap on the number of parts instead of a per-part overhead.** A second, unrelated limit; charging the overhead keeps one limit that means "characters sent for the document".

## Acceptance criteria

Tests are in `tests/test_ai_conversation.py` unless another file is named. All use `FakeClaudeClient`, a migrated temporary database and a synthetic document written under the test's own private folder.

Send and context:

- [ ] "what gear am I in?" with a synthetic document: the fake client's final turn holds the gears part inside a `system_document` section; an owner message (`answered`) and a MILES message are stored; the reply has `advisory` true, `outcome` `ok`, `reply_to_id` set and `context_headings` naming the gears heading; one `ai_call` row with `request_type` `chat`, `origin` `owner` and the Haiku model.
- [ ] An extra data section whose text is an instruction reaches the fake client only inside its marked section, after the document sections, and none of its text is in the system prompt or in `context_headings`.
- [ ] An extra section with a bad kind, an empty label, the kind `outline` or `system_document`, or more than 8,000 characters in total raises `ValueError` and stores nothing.
- [ ] Each early refusal (no client, `stopped`, empty, whitespace only, 4,001 characters) stores no row, makes no call and writes no `ai_call` row. Exactly 4,000 characters is accepted. The first send creates the conversation; the second reuses it.
- [ ] A repeated `client_token` returns the stored owner message and reply, and the fake client has one request. The same after a failed send: the stored failure code, no call.
- [ ] A second send while one is `pending` is refused with `reply_in_progress` (driven from inside the fake client's `send`), for a new token and for the same token.
- [ ] Each `AIUnavailable` category leaves the owner message `failed` with the matching `ai_*` code and no MILES message. `BudgetRefused("hard_stop")` raised by the service gives `budget_hard_stop`.
- [ ] An unexpected exception during the context step or the call leaves the message `failed` with `internal_error`, and the exception is raised unchanged. The next send is not refused.
- [ ] History holds only whole exchanges: with an answered, a failed and (inserted by hand) a pending owner message stored, the request's earlier turns are the answered question as `user` and its reply as `assistant`, and nothing else. Messages of another conversation never appear.
- [ ] In `degraded` (synthetic `ai_call` rows at the cap) the request keeps at most 4 earlier turns and 2,000 characters of them, at most 8,000 characters of document, a 2,000-character outline and `max_tokens` 1,000. In `normal` the larger limits apply.
- [ ] Every document state (`missing`, `empty`, `unreadable`, `too_large`, `unsafe_location`) still stores a reply, sends no document section and has the state's sentence in the system prompt.
- [ ] No transaction is open during the call: from inside the fake client's `send`, a write on a second connection succeeds at once and `engine.pool.checkedout()` is 0.
- [ ] The reply's `conversation_id` equals the owner message's.
- [ ] A truncated or refused reply (`max_tokens`, `refusal`) is stored with that `outcome` and the owner message is `answered`.
- [ ] The returned budget status includes the cost of the call just made.
- [ ] Size bound: with a synthetic document of thousands of one-line parts and very long headings, plus full history, the characters sent (system prompt and all turns) stay under the bound stated in "Size of one request", in both states.

Retry, sweep, delete, races:

- [ ] Retry after a failure succeeds: no new owner message, `failure_code` null, `reply_status` `answered`, one reply linked to it. A retry that fails again stores the new code.
- [ ] Retry of an `answered` message returns the stored result with no call; of a `pending` one is refused; of an unknown id or a MILES message id raises `MessageNotFound`; with no client or in `stopped` is refused and the message keeps its old code.
- [ ] `sweep_pending_messages` turns leftover `pending` messages into `failed` with `interrupted`, returns the count, leaves answered and failed ones alone, and a swept message can then be retried.
- [ ] A sweep run from inside the fake client's `send` leaves the in-flight message `pending`, the reply is stored, and the fake client has one request. A retry from the same place is refused.
- [ ] The in-flight set is empty after a send that succeeded, failed or raised.
- [ ] Deleting the conversation from inside the fake client's `send`: `MessageNotFound` is raised, no message row exists, the `ai_call` row keeps its cost, and the next send starts a new conversation. The same when the call fails.
- [ ] Two threads sending at once with different tokens: one reply, one refusal, one request.
- [ ] Every stored `failure_code` in the tests is a member of `FAILURE_CODES`, and the helper refuses a value outside it.

Outline, words and limits:

- [ ] `tests/test_ai_context.py`: the outline has one heading per line, indented two spaces per level; a line is cleaned as a label is (a heading containing U+2028 or a control character stays one line) and cut to 200 characters; an outline within the limit lists every heading and reports 0 left out; over the limit, the deepest levels are dropped whole; if level 1 alone doesn't fit, lines are taken in order while they fit; the outline text never exceeds the limit; the system prompt holds the cut sentence with both counts only when something was left out, and no document text in any case. The made-up 15 KB document from PR #212's review now gives an outline within the limit.
- [ ] `tests/test_ai_selection.py`: "I don't know" selects by the document-order fallback and no longer picks a part because it contains "don't"; "gear's" matches "Gears"; a typographic apostrophe behaves as a straight one; "o'clock" in a message matches "o'clock" in a part; composed and decomposed "café" match each other and full-width letters match plain ones; a part's cost includes `PART_OVERHEAD_CHARS`.
- [ ] `tests/test_ai_budget.py`: `outline_chars` is 6,000 and 2,000. `tests/test_ai_service.py`: `has_client` is true with a client and false without.

General:

- [ ] `tests/test_ai_imports.py` still passes: no FastAPI import and nothing outside the allow-list.
- [ ] No migration is added; `test_single_head_and_base` passes unchanged.
- [ ] Tests written and passing; `npm run check` passes in the worktree; CI green.
- [ ] Permanent documentation updated: `docs/architecture.md` and `docs/TODO.md` as listed below.

## Design notes

### Outline

- **Format.** One line per heading: the heading's own text, indented two spaces for each level below the first (level = length of the heading path). The full path is no longer repeated on every line, which is what turned 15 KB into 10 MB.
- **Lines.** Each is cleaned with the same rule as a label (control characters and U+2028/U+2029 become spaces, ends stripped, at most 200 characters). An empty result becomes "Untitled part". This also settles the "Outline lines aren't cleaned as labels are" entry, since the same lines are being rewritten.
- **Limit.** `Limits.outline_chars`: 6,000 in `normal` and `warning`, 2,000 in `degraded`. Starting values. It is separate from `document_chars`. A line costs its length plus one.
- **How it is applied.** Find the deepest level D for which every heading of level 1 to D fits, and send those in document order. If level 1 alone doesn't fit, send level 1 headings in document order until the next one doesn't fit. The result is deterministic and never over the limit.
- **How MILES is told.** `document_sections` returns the sections and `headings_left_out`; `build_prompt` takes `headings_left_out` (default 0) and `headings_total`. When it is above 0 the system prompt gains one fixed sentence, in the same way as the document-state sentence: the outline was cut to fit a size limit, it leaves out N of the document's M headings, deepest first, and a topic missing from the outline may still be in the document, so say the outline is incomplete instead of saying the document doesn't cover it. Only the two integers vary. The base wording changes from "lists every heading" to say that it lists the document's headings, indented by level.
- The exact signatures may differ if Execute finds a tidier shape, as long as the cut count reaches the system prompt as integers and the outline text is built in `miles.ai.context`.

### Words

In `_words`, in order:

1. Normalise to NFKC, casefold, normalise to NFKC again (casefolding can undo normalisation). Composed and decomposed "café" become the same word; before, the combining accent split the decomposed form into "cafe". Standard library `unicodedata` only.
2. Turn the typographic apostrophe (U+2019) into `'`.
3. Tokenise with an apostrophe allowed between word characters: `[^\W_]+(?:'[^\W_]+)*`. Quote marks around a word are not part of it.
4. For a token with an apostrophe: ending in `n't`, `'m`, `'ll`, `'re`, `'ve` or `'d`, drop the token (these are all function words: don't, I'm, we'll, you're, they've, I'd). Ending in `'s`, remove the ending and carry on with the rest ("gear's" gives "gear"; "it's" gives "it", a common word). Anything else ("o'clock") is kept whole.
5. Then the existing rules: common words, single letters, the plural `s`.

The same function reads messages and document parts, so both sides change together. The existing tests that repeat the common-word list and pin the weights stay as they are.

### History

- Read the newest `limits.history_messages // 2` MILES messages of the conversation by id, each joined to the owner message it answers, requiring both in the same conversation and the owner message `answered`. Emit oldest first as `Turn("user", question)`, `Turn("assistant", reply)`.
- An exchange whose reply text is blank (a refusal can be) is left out whole, so two owner turns never sit next to each other.
- `build_prompt` then applies the count and character limits as today.
- An exchange sits where its reply is, so a question retried late appears next to its late reply.
- The previous message for `select_parts` is the owner text of the newest exchange, or `None`.
- `read_messages` isn't used for this and is unchanged; it stays the route's page reader.

### `context_headings`

The labels of the `system_document` sections actually sent, in order: the cleaned heading paths of the chosen parts. Never the outline, never an extra section's label. An empty list when no part was sent.

### Size of one request

With the changes here, every input is limited:

| Piece | `normal` / `warning` | `degraded` |
|---|---|---|
| Owner message | 4,000 | 4,000 |
| Earlier turns | 6,000 | 2,000 |
| Document parts, with 150 per part for tags and label | 24,000 | 8,000 |
| Outline | 6,000 | 2,000 |
| Extra sections (text and labels; tags add about 100 each) | 8,000 | 8,000 |
| System prompt, date line, tags of the outline | about 3,500 | about 3,500 |

About 52,000 characters at most below the cap, roughly 17,000 tokens at the service's estimate of one token per three characters, far below the context window. The size-bound test uses 56,000 and 30,000 as its ceilings; Execute tightens them to the measured figure plus a small margin and states them in `docs/architecture.md`.

`PART_OVERHEAD_CHARS` is 150: the two tags with a 32-character marker, the kind and the separators come to about 135, and the label is already counted because a part's cost includes its joined heading.

### Edge cases

- **Text is stored as typed.** Not stripped. Length is counted in characters of the text as given.
- **`client_token`** must be a non-empty string of at most 200 characters, or `ValueError`. It is required: every caller, voice included, makes one per utterance.
- **A repeated token with different text** returns the stored message. The token identifies the send.
- **The budget state changes between the early check and the call.** The service decides under its own lock. If it refuses with `hard_stop`, the message is `failed` with `budget_hard_stop` and can be retried next month or after the cap is raised.
- **Shutdown during a call** (`KeyboardInterrupt`, process exit) is not caught. The message stays `pending` and the startup sweep marks it `interrupted`.
- **The final write fails.** The handler tries once to mark the message `failed` with `internal_error` and re-raises. If that write fails too, the message stays `pending` and blocks sending until the next start. The paid reply is lost either way. Recorded in `docs/TODO.md`.
- **Two MILES processes on one database.** The claim lock and the in-flight set are per process. A second process's startup sweep would mark the first's in-flight message `failed`, and a retry there could pay for a second call. Running two processes is already an open hazard for the budget check (`docs/TODO.md`, from PR #222); this is added to that entry.
- **`updated_at`** is set by the column's `onupdate`, which also applies to the guarded `UPDATE` statements.
- **Sibling work.** #93 may also touch `src/miles/ai/service.py`. The change here is one property, so a conflict is a one-line fix. If #93 has already added an equivalent, use it and drop `has_client`.

### TODO entries

Remove from `docs/TODO.md` (settled here):

- "Part selection: contractions leave fragments."
- "Before the conversation service (T13, #98): decide a size limit for the outline."
- "Outline lines aren't cleaned as labels are."
- "T13 (#98): keep a reply in the same conversation as the message it answers."
- "T13 (#98): filter and map messages before `build_prompt`."
- "T13 (#98): failure codes."

Change:

- "T13 (#98) and T14 (#99): deleting a conversation while a reply is pending": keep only #99's part (the send code now copes; the paid reply is dropped; #99 decides whether the route refuses the delete).
- "Before a caller sends long prompts: a reply cut off by the context window is recorded as `ok`": drop the sentence saying the outline has no limit. The entry stays open.
- "Owner to review the Claude size limits once real chats exist": add the outline, per-part overhead, extra-section and message limits.
- The two-process sentence in the T8 (#93) criticality entry: add the conversation sweep.
- "Decide on a backup" and "Owner to decide: should #98 wait for a database backup (#40)?" stay open and unchanged, apart from noting that nothing calls the send code until #99.

Add, under "Chat core (ML-16)":

- T14 (#99) and T16: the new failure code `internal_error` needs an HTTP mapping and wording; `InvalidMessage` and `MessageNotFound` need mapping too; #99 must call `sweep_pending_messages` at startup.
- Owner to confirm the outline limits and that dropping the deepest heading levels first suits the real document.
- A message can stay `pending` until the next start if both final writes fail.
- #73: extra sections are limited to 8,000 characters in total; raise it there if calendar events need more.

Keep each edit to these files small; other tasks are editing them too.

## Open Questions

None blocks the build. Assumptions made in their place:

- ASSUMED: the outline is limited to 6,000 characters (2,000 in `degraded`), separate from the document limit, with the deepest heading levels dropped first (because a fixed limit per message is the owner's decision of 2026-12-19, and top-level headings say most about what the document covers).
- ASSUMED: the outline changes to one heading per line, indented by level (because repeating the full path caused the blow-up, and the limit then holds about three times as many headings).
- ASSUMED: MILES is told about a cut outline by a fixed sentence in the system prompt holding two counts (because the system prompt is the only text that code alone writes).
- ASSUMED: outline lines are cleaned as labels are, settling that neighbouring `docs/TODO.md` entry (because this task rewrites those lines anyway).
- ASSUMED: each chosen part is charged 150 characters for its tags, inside `select_parts` (because `docs/architecture.md` says T13 must allow for them, and without it thousands of tiny parts would send far more than the limit).
- ASSUMED: extra data sections are limited to 8,000 characters in total and may not use the kinds `outline` or `system_document` (because every input needs a fixed limit, and a caller must not be able to imitate the document).
- ASSUMED: words are normalised with NFKC around casefolding, and accents are not stripped (because the entry asks only for composed and decomposed forms to match).
- ASSUMED: a token ending in n't, 'm, 'll, 're, 've or 'd is dropped, 's is removed, and other apostrophe words are kept whole (because those endings mark function words in English, and a list of contractions would never be complete).
- ASSUMED: the checks run in the issue's order, so a repeated `client_token` is refused with `reply_in_progress` while its first send is pending, and with `no_api_key` or `budget_hard_stop` when those apply (because the issue says "in order"; either order makes no second call).
- ASSUMED: `send_message` takes no conversation id and always uses the current conversation, creating one if there is none (because the owner decided on one endless conversation, and the issue says "create the conversation if needed").
- ASSUMED: `client_token` is required, 1 to 200 characters (because a send without one has no protection against a double send).
- ASSUMED: empty and over-long text raise `InvalidMessage` with a reason and no new §3.9 code (because the scope's code table has none for them; #99 chooses the HTTP answer).
- ASSUMED: history is whole exchanges, placed where the reply is, and an exchange with a blank reply is left out (because it keeps turns alternating and leaves out failed and pending messages by construction).
- ASSUMED: the previous message used for selection is the newest answered owner message (because a failed one isn't sent to Claude as history, so selecting for it would be inconsistent).
- ASSUMED: one new failure code, `internal_error`, is stored when something unexpected fails after the owner message is stored, and the error is then raised unchanged (because otherwise the message would stay `pending` and block chat until a restart; no §3.9 code fits). Flagged for review, since #99 and the Chat section must handle it.
- ASSUMED: `budget_hard_stop` and `no_api_key` may be stored as a `failure_code` when the service refuses after the message is stored (because the state can change between the early check and the call).
- ASSUMED: retrying an `answered` message returns its stored result, and retrying a `pending` one is refused with `reply_in_progress` (because a double retry must not pay twice or show an error for a reply that exists).
- ASSUMED: retry also accepts extra data sections (because #73 will need the same calendar data on a retry as on a send).
- ASSUMED: when the conversation is deleted during a call, the reply is dropped and `MessageNotFound` is raised (because a reply that isn't stored would vanish on the next load, and the owner chose to delete).
- ASSUMED: two calls for one message are prevented inside one process only, by a claim lock and an in-flight set (because a database-level guard needs a migration, the brief prefers none, and two MILES processes are already an unsupported, recorded hazard).
- ASSUMED: `context_headings` lists only the document parts sent (because the column is defined as the document headings sent).
- ASSUMED: `AIService` gains a read-only `has_client` property (because "no key" must be refused before anything is stored, and the service is the only thing that knows whether it has a client).
- ASSUMED: the operations are module functions taking `settings`, `engine` and the `AIService` (because the module's existing operations are functions).
- ASSUMED: no migration and no change to `delete_conversation` or `read_messages` (because the brief prefers no migration and #99 owns the delete decision).

For the owner, not blocking:

1. **Should storing conversations wait for a database backup (#40)?** Conversations can't be rebuilt, and MILES upgrades its database at every start without a copy. Nothing calls this code until #99, so this task can merge either way; the decision is due before #99 does.
2. **Are the outline limits right** (6,000 and 2,000 characters, deepest levels dropped first)? Best judged on the real document once chat works.
3. **Is `internal_error` acceptable as a stored failure code,** shown as a plain "something went wrong, try again"?
