# AI service: one logged, budget-checked Claude call (issue #92, epic #17 task T7)

## Problem statement

MILES has a Claude client (`miles.ai.client`), a price table (`miles.ai.pricing`), a budget reader (`miles.ai.budget`) and a call log table (`ai_call`), but nothing joins them. Each later feature would have to repeat the same steps, and any one that got them wrong could spend money without logging it or go past the cap unnoticed.

This task builds `miles.ai.service`, the only way MILES makes a Claude call. It checks the budget, logs every call with a worst-case cost before sending, records the real cost afterwards, and gives callers typed failures. It is the first code that makes paid calls, so the section "Risks for the criticality rating" states its risks plainly.

It also applies two owner decisions of 2026-12-19: the default exchange rate becomes NZ$1.90 per US$1, and there is no hard stop at the cap by default.

Scope: `plan/epics/issue-17-miles-chat-core/scope.md` §3.4, §3.5, §4.1 items 1 and 2, §4.2, §4.3 items 2 and 3, §6.3 items 16 and 17, §6.4 item 22, §6.7 item 42.

## Requirements

### Functional

1. **Request.** A frozen `AIRequest` holds `request_type`, `origin` (`owner` or `scheduled`), `essential`, `quality` (`standard` or `high`), `system`, `messages` (a tuple of `miles.ai.client.Turn`) and `max_output_tokens`.
2. **Result.** A frozen `AIResult` holds `text`, `outcome` (`ok`, `truncated` or `refused`), `model`, `downgraded` and `call_id` (the `ai_call` row's id).
3. **Service.** `AIService(settings, engine, client=None, *, zone=None)` with one method, `call(request) -> AIResult`. It imports nothing from FastAPI. `zone` is passed to the budget read so tests can fix the month.
4. **Model choice.** `standard` is `claude-haiku-5-5` and `high` is `claude-sonnet-5-5`, held in one mapping in the service.
5. **The call, in order:**
   1. If there is no client, raise `NoApiKey`. Nothing is read, sent or logged.
   2. Check the request (see Design notes, "Request checks"). A bad request raises `ValueError`. Nothing is sent or logged.
   3. Take the process-wide AI lock.
   4. Read the budget with `budget_status` and ask `decide`. On `refuse`, raise `BudgetRefused(reason)`, where the reason is `hard_stop` or `paused`. Nothing is sent or logged. On `downgrade`, use Haiku and mark the result as downgraded.
   5. Limit the output size to the smaller of the request's `max_output_tokens` and `limits_for(state).max_output_tokens`.
   6. Work out the worst-case cost with `pricing.worst_case_cost`: the characters of the system prompt plus every message, the limited output size, the chosen model and `settings.ai_nzd_per_usd`. A model with no price raises `UnknownModel`. Nothing is sent or logged.
   7. In its own session, insert the `ai_call` row with outcome `started`, the worst-case cost, `cost_is_estimate` true and the rate. Commit and close the session.
   8. Call `client.send`. No session, connection or transaction is open.
   9. In a new session, update the row by id and commit:
      - Reply received: the five token counts, the real cost from `pricing.cost` at the row's rate, `cost_is_estimate` false, and the outcome from the stop reason (`max_tokens` is `truncated`, `refusal` is `refused`, anything else is `ok`).
      - `AIUnavailable` with `may_be_billed` true: outcome `error`, `error_type` set to its `error_class`, worst-case cost kept, `cost_is_estimate` still true.
      - `AIUnavailable` with `may_be_billed` false (`auth`, `rate_limited`, `rejected`): outcome `error`, `error_type` set, both costs 0, `cost_is_estimate` false.
      - Any other `Exception` from the client, or from working out the real cost: treated as the first error case, with the exception's class name as `error_type`. The caller gets `AIUnavailable("unreachable", <class name>, may_be_billed=True)`, raised outside the `except` block.
   10. Release the lock, then return the result or raise the failure.
6. **Failures.** `NoApiKey` and `BudgetRefused` are new and live in the service. `AIUnavailable` and `UnknownModel` are the existing classes, re-exported from the service so callers import from one place. None carries prompt text, reply text, a setting value or an SDK object.
7. **Startup sweep.** `sweep_started_calls(engine) -> int` sets every row still `started` to `unknown` in one `UPDATE`, leaves its cost and `cost_is_estimate` alone, and returns the number of rows changed. It takes the AI lock, so it can't run between a call's insert and its final update in the same process. T8 (#93) calls it at startup; this task doesn't.
8. **Exchange rate default.** `ai_nzd_per_usd` defaults to `1.90` in `Settings`, `.env.example`, and the docs and tests that state the default.
9. **Hard stop default.** `ai_hard_stop` stays `false`. No code change is needed; a service test pins that an owner call past the cap still goes through, on Haiku.

### Requirements from docs/TODO.md and earlier reviews

10. **One lock, held throughout.** The lock is one module-level `threading.Lock`, shared by every `AIService` in the process. It is held from before the budget read until the row's final update has been committed (steps 3 to 10). Today `budget.py` only advises; nothing holds a lock yet.
11. **Whole-number costs.** `pricing.cost` and `worst_case_cost` already return `int`. The service still passes every cost through one helper before writing it: an `int` is kept, anything else is rounded up with `math.ceil`. A test checks `typeof(cost_usd_micros)` and `typeof(cost_nzd_micros)` are `integer` in SQLite for rows from every path.
12. **No SQL on `nzd_per_usd`.** It is stored as text, so SQL would compare it as text. The service only writes it on insert. No `SELECT`, `UPDATE` condition or `ORDER BY` mentions it. A test records every statement during a call and the sweep and checks this.
13. **A failed budget read stops the call.** If `budget_status` raises, the error leaves `call` unchanged, the lock is released, nothing is sent and no row is written. The same holds if the insert in step 7 fails. Tests cover both.
14. **Month boundaries in the system zone.** `tests/test_ai_budget.py` gains tests that compare the default month bounds, and the default "now", with `time.mktime`. CI runs the backend tests under a non-UTC system zone. See "CI change" below.

### Non-functional

- **Privacy.** No prompt or reply text is stored in the database or logged. The service logs nothing at all. `AIRequest` hides `system` and `messages` from its `repr`, and `AIResult` hides `text`.
- **Cost.** At most one request per `call`, with no retry in the service. An unknown cost is always counted at its worst case.
- **Reliability.** No transaction is open during the Claude call (scope §4.3 item 3). A crash mid-call leaves a `started` row with its worst-case cost, which the sweep turns into `unknown`.
- **Layering.** `miles.ai.service` imports only `miles.config`, `miles.db` and `miles.ai`. Only `miles.ai.client` imports `anthropic`.
- **Manual steps (hard rule 7).** None. There is no UI, command or setting to operate. The one changed default needs no action from the owner.
- **No migration.** The `ai_call` table already has every column this task writes. If the executor finds a schema change is needed, it must stop and report, because #97 is adding a migration in parallel.

## Proposed implementation

### Files to create

- `src/miles/ai/service.py`: `AIRequest`, `AIResult`, `NoApiKey`, `BudgetRefused`, `MODELS`, `AIService`, `sweep_started_calls`, and the module-level lock.
- `tests/test_ai_service.py`: all behaviour tests, using `FakeClaudeClient` and small wrappers defined in the test file.

### Files to change

- `src/miles/config.py`: default of `ai_nzd_per_usd` from `1.80` to `1.90`.
- `.env.example`: `MILES_AI_NZD_PER_USD=1.90`.
- `tests/test_config.py`: the default assertion (line 271 today).
- `tests/test_ai_budget.py`: the month-boundary tests in requirement 14.
- `tests/test_ai_imports.py`: add `miles.ai.service` to the modules the subprocess test imports.
- `.github/workflows/ci.yml`: see "CI change".
- `README.md`: the default in the settings list; one or two sentences on the "Calling Claude" bullet saying every call goes through `AIService.call`.
- `docs/setup/claude-api-key.md`: the default in the table.
- `docs/TESTING_AND_EVALUATION.md`: the expected output `None 30 False 1.90` in the AI settings row, and a new short section "Manual AI Service Testing" with the next free number.
- `docs/architecture.md`: a short "AI service" section after "Claude client", and one Hazards bullet (two MILES processes, see risks).
- `docs/TODO.md`: remove the four T7 items this PR does (whole-number costs, no SQL on `nzd_per_usd`, month bounds, failed budget read). In the "Owner to check" item, drop the request to confirm the hard stop default and the 1.80 rate, since the owner settled both.

Tests that use `Decimal("1.80")` as an input rate (`tests/test_ai_pricing.py`, `tests/test_db_ai_call.py`, `tests/test_ai_budget.py`, and the pricing and budget rows in `docs/TESTING_AND_EVALUATION.md`) pass it explicitly and don't state the default. They stay as they are, with their hand-worked expected values.

`tests/fake_claude.py` is not changed. Tests that need to act while the client runs wrap it in the test file.

### Approach

The service is a plain class with one public method and no state beyond what it was given. The lock is module-level, not per instance, so it is process-wide even if two services are built. `call` uses `with _AI_LOCK:` so the lock is released on every path, including `KeyboardInterrupt`.

The two database steps each use `with Session(engine) as session:` and commit before leaving. The failure to raise is kept in a local variable and raised after the `except` block has ended, following the client's rule, so no original error is left on `__context__`.

The sweep is a module function, not a method, because T8 runs it at startup whether or not a client exists.

### CI change

In `.github/workflows/ci.yml`, add `env: TZ: Pacific/Auckland` to the backend job's `pytest` step. Nothing else in the workflow changes. The runner is Ubuntu, where Python's local time follows `TZ`.

A new test fails if this stops working: when the `CI` environment variable is set, the system zone's offset in mid-January 2026 must not be zero. Without it, a runner with no zone data would fall back to UTC and the boundary tests would pass without testing anything.

Existing tests have only ever run in CI under UTC. If one fails under the new zone, fix the test in this PR if it is a one-line zone assumption. Otherwise record it in `docs/TODO.md` and say so in the PR.

### Alternatives rejected

- **A lock per service instance.** Two instances would each let a call through on the same budget reading.
- **A database lock instead of a thread lock.** It would mean a transaction open during the Claude call, which scope §4.3 item 3 forbids.
- **Letting the service build the real client from the key.** T8 owns that wiring. A service that built clients would need the SDK error handling for construction that `docs/TODO.md` still lists as open.
- **Logging a row for a budget refusal or a missing key.** Nothing was sent and nothing was billed, and the issue says "nothing logged" for the missing key. The `refused` outcome in the table means Claude declined to answer.
- **Raising when the caller asks for more output than the state allows.** The state can change between the caller reading the limits and the service's own read. Limiting the size is safe and needs no retry.
- **Running the test suite twice in CI, under UTC and a non-UTC zone.** Double the time for little gain: the fixed-zone tests already cover UTC.

## Acceptance criteria

- [ ] Each call that reaches Claude writes exactly one `ai_call` row with model, token counts, cost, request type, origin and outcome.
- [ ] No prompt or reply text is anywhere in the database: a test puts unique marker strings in the system prompt, messages and reply, then searches every text column of every table and the raw database file.
- [ ] With log capture at `DEBUG` on the root logger during a successful and a failed call, none of the marker strings is logged.
- [ ] A timeout from the fake client leaves outcome `error`, the class name in `error_type`, the worst-case cost and `cost_is_estimate` true. The caller gets `AIUnavailable`.
- [ ] An `auth`, `rate_limited` or `rejected` failure leaves outcome `error` and zero cost.
- [ ] An unexpected exception from the client leaves outcome `error` and the worst-case cost, and the caller gets `AIUnavailable` with no original error on `__cause__` or `__context__`.
- [ ] Stop reasons `max_tokens` and `refusal` give `truncated` and `refused`, in the row and the result, with real token counts and cost.
- [ ] In `degraded`, a `high` request reaches the fake client as `claude-haiku-5-5`, the row's model is Haiku, and the result says downgraded. In `normal`, `high` reaches it as `claude-sonnet-5-5`.
- [ ] In `degraded`, a scheduled non-essential request raises `BudgetRefused` with `paused`. With the hard stop on and the cap reached, every request raises `BudgetRefused` with `hard_stop`. In both cases the fake client received nothing and no row was written.
- [ ] With default settings and spend past the cap, an owner request still goes through.
- [ ] With no client, `call` raises `NoApiKey`, runs no SQL and writes no row.
- [ ] With the model mapping patched to a model that has no price, `call` raises `UnknownModel`; nothing is sent and no row is written.
- [ ] A bad request (empty messages, last turn not from the user, bad `request_type`, owner marked non-essential, output size not a positive int) raises `ValueError`; nothing is sent and no row is written.
- [ ] The output size sent to the client is never above the current state's limit.
- [ ] While the fake client runs: the engine's pool has no connection checked out, a second connection can run `BEGIN IMMEDIATE` and write, and the row is visible as `started` with the worst-case cost.
- [ ] Two concurrent calls run one at a time: the second call's budget read happens only after the first row's final update is committed. Two `AIService` objects on the same engine behave the same way.
- [ ] With the hard stop on and spend one call short of the cap, two concurrent calls result in exactly one request to the fake client and one `BudgetRefused`.
- [ ] If `budget_status` raises, or the insert fails, the fake client received nothing, and the lock is free afterwards (a following call succeeds).
- [ ] Costs in every written row are SQLite integers. The helper rounds a fractional value up.
- [ ] No statement run by `call` or the sweep mentions `nzd_per_usd` except the `INSERT`.
- [ ] The sweep turns every `started` row into `unknown`, keeps its cost and estimate flag, leaves other rows alone, returns the count, and is safe to run twice.
- [ ] `MODELS` holds exactly the two model IDs and both are in `pricing.PRICES`.
- [ ] The default month bounds match `time.mktime` for every month of 2026 and 2027, and the default "now" is local: both tests fail if the bounds or the clock are made UTC while the system zone is not UTC.
- [ ] CI runs the backend tests with `TZ=Pacific/Auckland`, and the guard test fails in CI if the system zone is UTC.
- [ ] `ai_nzd_per_usd` defaults to `1.90` in `Settings` and `.env.example`; `README.md`, `docs/setup/claude-api-key.md` and `docs/TESTING_AND_EVALUATION.md` say `1.90`. `ai_hard_stop` still defaults to `false`.
- [ ] No migration is added, and `tests/test_ai_imports.py` passes with `miles.ai.service` included.
- [ ] No test uses the network or the real client for the service's behaviour.
- [ ] Tests written and passing; `ruff check` and `ruff format --check` clean; CI green.
- [ ] Permanent documentation updated: `README.md`, `docs/architecture.md`, `docs/setup/claude-api-key.md`, `docs/TESTING_AND_EVALUATION.md`, `docs/TODO.md`.

## Design notes

### Shapes

```python
Outcome = Literal["ok", "truncated", "refused"]

MODELS: Mapping[Quality, str] = {
    "standard": "claude-haiku-5-5",
    "high": "claude-sonnet-5-5",
}


@dataclass(frozen=True)
class AIRequest:
    request_type: str
    origin: Origin
    essential: bool
    quality: Quality
    system: str = field(repr=False)
    messages: tuple[Turn, ...] = field(repr=False)
    max_output_tokens: int


@dataclass(frozen=True)
class AIResult:
    text: str = field(repr=False)
    outcome: Outcome
    model: str
    downgraded: bool
    call_id: int


class NoApiKey(Exception): ...


class BudgetRefused(Exception):
    reason: Refusal  # "hard_stop" or "paused"
```

`Origin`, `Quality` and `Refusal` are the existing types in `miles.ai.budget`.

### Request checks (step 2)

Done before the lock, so a caller bug costs nothing and never leaves a `started` row:

- `client.check_request(messages, max_output_tokens)`, the same check the real and fake clients apply.
- `request_type` is non-empty and only `a` to `z` and `_`, matching the table's check.
- `origin` and `quality` are known values, and an owner request is essential. `budget.decide` raises for these too; checking first keeps the failure out of the locked part.

### What each path leaves behind

| Path | Sent to Claude | Row | Cost in the row |
|---|---|---|---|
| No client | No | None | |
| Bad request | No | None | |
| Budget read or insert fails | No | None | |
| Budget refuses | No | None | |
| Model has no price | No | None | |
| Reply | Yes | `ok`, `truncated` or `refused` | Real |
| Failure that may be billed, or unexpected error | Yes | `error` | Worst case |
| Failure that proves nothing was billed | Yes | `error` | 0 |
| Final update fails | Yes | `started`, then `unknown` at next start | Worst case |
| Process ends mid-call | Maybe | `started`, then `unknown` at next start | Worst case |

### Edge cases

- **The final update fails** (for example the database is locked by another program). The database error is raised to the caller and the reply is lost. The row keeps `started` and its worst-case cost, so spend is over-counted, never under-counted.
- **Real cost above the worst case.** Possible for unusual text (an existing hazard in `docs/architecture.md`). The real cost is written as it is.
- **A call that spans midnight on the 1st.** The row counts in the month it was created.
- **Waiting for the lock.** A caller waits with no timeout. The client's 60-second limit bounds each call ahead of it.
- **A refusal with empty text.** Returned as it is, with outcome `refused`.
- **The sweep and updated rows.** The final update finds the row by id and doesn't check its outcome. If another MILES process swept the row to `unknown` mid-call, the real result still replaces it.
- **Threads only.** The service is synchronous and blocks. Routes that use it must be plain `def`, as the repo's route pattern already requires.

### Risks for the criticality rating

This is the code that spends the owner's money. Stated plainly:

1. **Every paid call in MILES passes through `AIService.call`.** A bug here affects all of them. The worst realistic bugs are: sending without a logged row (invisible spend), sending after a refusal, or sending twice.
2. **The cap is not a hard limit by default.** With the hard stop off, which is the owner's choice, owner and essential calls keep spending past the cap for the rest of the month. Only Haiku is used then, and output is limited to 1,000 tokens a call, but nothing bounds the number of calls. The owner watches spend themselves.
3. **The call that crosses the cap goes through at full size**, on Sonnet if `high` was asked for. The overshoot is at most one call's worst case.
4. **Spend is an estimate.** The exchange rate is fixed, the prices are held in code and go stale, and the worst case can be too low for unusual text. If Anthropic raises prices, MILES under-counts until the table is edited.
5. **The lock is per process.** Two MILES processes on one database (two windows, or a script beside the app) can both pass the budget check on the same reading. One's startup sweep can also mark the other's in-flight call `unknown`; the final update then corrects it.
6. **Input size isn't limited here.** The service limits output, not input. A caller bug could send a very large prompt; its cost is counted in the worst case before sending, but it is still spent. Prompt assembly (#96) owns the input limits.
7. **A database failure after sending loses the reply but not the cost.** The owner has paid for an answer they don't see.
8. **No test in this task makes a real call.** The fake client can't show a wrong field name or a refused setting. The first real call happens when chat is wired in a later task; "thinking effort `low` is unproved" stays an open hazard until then.
9. **A changed default changes money figures.** Moving the rate from 1.80 to 1.90 raises every NZ-dollar cost by about 5.6%, so the cap is reached slightly sooner. Rows already written keep the rate they were costed at.
10. **The CI zone change affects every backend test**, not just the budget tests.

### Parallel work

- **#97 (conversation tables)** adds a migration. This task adds none and doesn't touch `miles.db`.
- **#96 (prompt assembly, PR #212)** changes `docs/architecture.md`, `docs/TODO.md`, `src/miles/ai/documents.py` and adds `src/miles/ai/context.py`. This task touches none of its source files. The shared doc edits here are small and in different places; expect at most a trivial conflict in `docs/TODO.md` and in the section number of `docs/TESTING_AND_EVALUATION.md`.
- **T8 (#93)** will build the client, construct `AIService` once, and call `sweep_started_calls` at startup.

### Assumptions

- ASSUMED: the service never builds the real client; no client means `NoApiKey` (because T8 owns building it from the key, and the issue says "takes an optional client").
- ASSUMED: `NoApiKey` is raised before anything else, with no database read (because the issue says nothing is sent and nothing is logged).
- ASSUMED: a budget refusal, a bad request and an unpriced model write no row (because nothing was sent or billed, and the table's `refused` outcome is Claude's own refusal).
- ASSUMED: a bad request raises `ValueError`, not a new failure type (because it is a bug in the caller, and `check_request` and `decide` already use `ValueError`).
- ASSUMED: the service limits the output size to the current state's limit (because this code spends money, the limit already exists in `budget.py`, and a caller could read the limits just before the state changes).
- ASSUMED: the service doesn't limit or shorten the input (because prompt assembly owns that, and cutting text here would change meaning).
- ASSUMED: a failure that proves nothing was billed sets `cost_is_estimate` to false as well as the cost to 0 (because a proven zero is not an estimate).
- ASSUMED: an unexpected exception from the client becomes `AIUnavailable("unreachable", <class name>, may_be_billed=True)` (because callers should only ever see typed failures, and this matches how the client treats an unrecognised error).
- ASSUMED: only `max_tokens` maps to `truncated` and only `refusal` to `refused`; every other stop reason is `ok` (because scope §2.4 names only these two; the executor should check the current stop reason list in the Claude docs and report any other that means a cut-off reply).
- ASSUMED: a database error from the budget read, the insert or the final update is raised unchanged, with no new failure type (because the issue lists four failures and T8 sets the error convention for routes).
- ASSUMED: waiting for the lock has no timeout (because scope §6.7 item 42 accepts one call at a time, and no scheduled runs exist yet).
- ASSUMED: the sweep takes the same lock and is a module function taking only an engine (because T8 runs it at startup even with no key).
- ASSUMED: the service logs nothing (because the client logs nothing, and it is the surest way to keep prompt text out of logs).
- ASSUMED: the worst-case input size is the character count of the system prompt and all message texts (because that is everything the client sends that the caller controls).
- ASSUMED: the CI zone is `Pacific/Auckland`, set on the existing `pytest` step (because it is the owner's zone, is never UTC, and one `env` line is the smallest workflow change).
- ASSUMED: `plan/epics/issue-17-miles-chat-core/scope.md` §3.2 keeps its `1.80` (because it is a planning record that parallel tasks read; the permanent docs carry the new default).
- ASSUMED: tests and doc rows that pass `1.80` as an explicit input rate are left alone (because they don't state the default, and their expected values are worked by hand).
- ASSUMED: the sentence in `docs/setup/claude-api-key.md` that the default rate is "on the high side" stays (because 1.90 is higher than 1.80).
- ASSUMED: no real, paid Claude call is made to verify this task (because the issue says never the network, and chat is not a caller yet).
- ASSUMED: `tests/fake_claude.py` is not changed (because test-local wrappers are enough, and it keeps shared files stable for parallel work).

## Open Questions

None block the work. For the owner or a reviewer to confirm later:

1. Should the service limit output size itself, as assumed, or trust callers to apply `limits_for`?
2. When the final update fails after a reply arrived, is losing the reply acceptable, or should the reply be returned anyway?
3. Is `Pacific/Auckland` the right zone for CI?
