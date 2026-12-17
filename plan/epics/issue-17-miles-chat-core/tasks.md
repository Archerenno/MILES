# ML-16 MILES v0 chat core (advisory): Tasks

Scope: plan/epics/issue-17-miles-chat-core/scope.md

## T1: Harden the local API before private data: Host check, /docs and /redoc off, hidden SQL parameters
- Depends on: none
- Risk: high
- Issue: #86

### Description
The API has so far exposed only a version number. This epic adds the first private data and the first route that spends money, so three protections land first, alone, because two of them settle owner-review questions (scope §7.1 "Security", marked review) and one changes how every test reaches the app.

Delivers (scope §3.9 "Two protections", §3.3 "Database engine", §6.1 items 1, 5, 6, §6.7 items 37, 38):
- A Host check: any request whose `Host` isn't `127.0.0.1` or `localhost` (any port) is refused before any route runs, UI routes included.
- `/docs` and `/redoc` turned off. `test_api_docs_are_at_the_default_addresses` changes to check they're gone.
- `create_db_engine` gets `hide_parameters=True`, with a test that forces a failing insert and checks the value isn't in the error.
- The shared `client` fixture and every test that builds its own `TestClient` (including the subprocess script in `tests/test_api_imports.py`) use a `127.0.0.1` base address.
- README "Backend conventions": the Host check and `/docs` off. `docs/TODO.md`: the `/docs` entry is replaced by "owner to confirm `/docs` stays off"; add the note that #14 and #16 need a wider host list.

Acceptance criteria:
- A request with a foreign `Host` is refused; `127.0.0.1:<port>` and `localhost:<port>` pass.
- `/docs` and `/redoc` don't serve FastAPI's pages.
- A failing statement's parameter values don't appear in the raised error.
- `npm run check` passes.

### Start prompt
Goal: add the Host check, turn off FastAPI's documentation pages and hide SQL parameter values in the app engine.

Read scope §2.2, §3.3 ("Database engine"), §3.9 ("Two protections"), §6.1 items 1, 5, 6 and §6.7 items 37, 38. Key files: `src/miles/api/app.py`, `src/miles/db/engine.py`, `tests/conftest.py`, `tests/test_api_health.py`, `tests/test_api_imports.py`, `tests/test_api_ui.py`, `tests/test_db_engine.py`, `README.md`, `docs/TODO.md`.

Constraints:
- No login, token or CORS (scope §5). The allowed hosts are fixed in code, not a setting.
- Record in the PR that both protections are `ASSUMED:` choices made without the owner, flagged for review.
- Reach `uv` only through `npm run <script>`. Don't touch `.claude/`.

NOT part of this task: the `{code, message}` error body (T8), settings (T2), any table or `miles.ai` code.

## T2: Four AI settings in Settings and .env.example, ANTHROPIC_* test isolation, and the API key setup guide
- Depends on: none
- Risk: low
- Issue: #87

### Description
Every later task is given a `Settings`. This adds the four fields the epic needs and makes the test suite unable to see a developer's own Claude credentials.

Delivers (scope §3.2, §6.1 items 3, 4, §4.1 item 9, §4.4 item 5):
- `Settings` fields: `anthropic_api_key` (pydantic secret, default none, blank or whitespace counts as none), `ai_monthly_cap_nzd` (decimal, default 30, > 0), `ai_hard_stop` (bool, default false), `ai_nzd_per_usd` (decimal, default 1.80, > 0). A line each in `.env.example`, the key line blank.
- `tests/test_config.py` pins updated on purpose (exact field set, `.env.example` equals defaults).
- The autouse fixture in `tests/conftest.py` also clears every `ANTHROPIC_*` variable; `tests/test_isolation.py` covers it.
- `docs/setup/claude-api-key.md` in the style of `docs/setup/calendar-credentials.md`: the variable's name, where to get a key, the restart, and the three other settings. Don't edit the calendar guide.
- README settings list.

Acceptance criteria:
- A blank `MILES_ANTHROPIC_API_KEY=` loads equal to the default (no key).
- `repr(settings)` and a validation error for a bad cap never show the key's value (use an invented key).
- A cap or rate of 0 or below is refused, naming the variable only.
- `npm run check` passes.

### Start prompt
Goal: add the four AI settings, isolate tests from ambient Claude credentials, and write the owner's key setup guide.

Read scope §2.2 ("Settings"), §2.7, §3.2, §4.1 items 1 and 9, §4.4 item 5, §6.1 items 3 and 4. Key files: `src/miles/config.py`, `.env.example`, `tests/test_config.py`, `tests/conftest.py`, `tests/test_isolation.py`, `src/miles/cli.py` (how bad settings are reported), `docs/setup/`, `README.md`.

Constraints:
- Settings are read once at start; no settings screen, no stored preferences (scope §5).
- Never read or print the real `.env`. Use an invented key in tests and docs.
- `Settings` is not put on `app.state` and no route returns a setting.

NOT part of this task: building a Claude client (T4), moving `check_private_dir` (T9), any use of the cap (T6).

## T3: New miles.ai package with its import rule and guard test, plus the price table and cost function
- Depends on: none
- Risk: med
- Issue: #88

### Description
Creates the layer all the epic's logic lives in and its first, pure module. The import rule is a deliberate change to an enforced convention (scope §7.1, marked review) and sets the pattern parallel epics will copy (§6.7 item 46).

Delivers (scope §3.1, §3.4 "Pricing", §2.4, §4.2 item 2):
- `src/miles/ai/` package. Rule: from MILES it may import only `miles.config`, `miles.db` and itself; never `fastapi`, `starlette`, `miles.api`, `miles.cli`, `miles.server`, `miles.desktop` or `webview`. A new guard test in the style of `tests/test_db_imports.py`, scanning imports at any depth.
- `tests/test_api_imports.py`: the allowed list gains `miles.ai`.
- README "API" bullet rewritten to state the general pattern (a service layer between `miles.db` and `miles.api`), not just this package.
- `miles.ai.pricing`: a table keyed by model ID (`claude-haiku-5-5`, `claude-sonnet-5-5` only) with input and output prices per million tokens, Haiku's higher tier above 100K prompt tokens, cache-read and cache-write (5 minute, 1 hour) multipliers, and the date the prices were taken. A cost function taking the model, the five token counts and an NZD-per-USD rate, computing exactly in decimal and returning USD and NZD micros, each rounded up. A worst-case cost function: one token per three characters of everything sent, rounded up, plus the full output limit. An unknown model raises `UnknownModel`.

Acceptance criteria:
- The guard test fails if a forbidden import is added to `miles.ai` (prove with a temporary module in the test).
- Cost tests cover both Haiku tiers, all token kinds, rounding up, and the unknown model.
- `npm run check` passes.

### Start prompt
Goal: create the `miles.ai` package with its enforced import rule, and build the price table and cost functions.

Read scope §2.2 ("Import rules enforced by tests"), §2.4, §3.1, §3.4 ("Pricing", "One call, step by step" item 3), §6.3 items 14, 15, §6.7 item 46. Key files: `tests/test_db_imports.py`, `tests/test_api_imports.py`, `README.md`, new `src/miles/ai/__init__.py`, `src/miles/ai/pricing.py`.

Constraints:
- Check the figures in scope §2.4 against the current Claude price page if you can reach it; if you can't, use §2.4's figures and say so in the PR.
- The rate is a parameter; pricing doesn't read `Settings`.
- No Claude SDK import here.

NOT part of this task: the SDK and client (T4), the `ai_call` table (T5), budget state (T6), tables of any kind.

## T4: Add the anthropic SDK and the Claude client wrapper: MILES key only, no retries, typed failures, key never leaks
- Depends on: T2, T3
- Risk: high
- Issue: #89

### Description
The only code that touches the SDK. Isolated because it adds a new dependency (scope §7.3 `ASSUMED:`, flag for review) and handles the credential.

Delivers (scope §3.4 "Client rules", §2.4, §6.1 items 2, 3, §6.7 item 48, D9, part of D8):
- `anthropic` declared as a runtime dependency; `uv.lock` updated.
- A small interface in `miles.ai.client`: one "send" operation taking plain data (model, system prompt, messages, `max_tokens`) and returning plain data (text from text blocks only, picked by block type; stop reason; the five usage counts), so tests can swap in a fake. A reusable fake client for later tasks' tests, kept under `tests/`.
- The real implementation: built only with an explicit key and Claude's fixed address; ignores `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN`, a stored sign-in and `ANTHROPIC_BASE_URL`; `max_retries` 0; 60 second timeout; explicit `max_tokens`; thinking effort set to the lowest accepted level; never sends `temperature`, `top_p`, `top_k`, a prefilled assistant turn, `budget_tokens` or tools; SDK debug logging stays off even with `ANTHROPIC_LOG=debug`.
- Every SDK exception is caught and replaced by `AIUnavailable(category)` (`auth`, `rate_limited`, `unreachable`, `rejected`), raised without the original as its cause, carrying only the error's class name and whether usage could have been billed.

Acceptance criteria:
- Tests run the real SDK class against an `httpx2` mock transport with realistic response bodies: a reply starting with a `thinking` block, `stop_reason` `refusal` and `max_tokens`, and the usage field names.
- With each ambient variable set, the outgoing request carries the MILES key and Claude's address.
- An invented key appears in no exception, `repr`, traceback or log line, for every SDK error type.
- No test makes a real network request.

### Start prompt
Goal: add the `anthropic` SDK and build the client wrapper that hides the key and maps every SDK error to a typed failure.

Read scope §2.4, §3.4 ("Typed failures", "Client rules"), §4.1 items 1, 2, 5, §4.2 item 4, §6.1 items 2, 3, §6.7 item 48. Key files: `pyproject.toml`, `uv.lock`, new `src/miles/ai/client.py`, `tests/`.

Constraints:
- The SDK uses `httpx2`, not the `httpx` in the dev group; mock transports must be `httpx2`'s.
- Reach `uv` only through `npm run <script>`. If the dependency can't be added that way or fails on Python 3.15, stop and report; don't substitute another library.
- Record the new dependency as `ASSUMED:` in the PR, flagged for review.
- The wrapper takes the key as an argument; it doesn't call `load_settings()`.

NOT part of this task: budget checks, the call log, the lock, model choice by quality (T7); wiring into `create_app` (T8).

## T5: The ai_call table and the first real migration
- Depends on: none
- Risk: high
- Issue: #90

### Description
The Claude call log, and likely MILES's first real table. Kept small and alone because the first autogenerated revision needs a close read and runs against the owner's real database at the next start, with no backup (scope §6.5 items 27, 28).

Delivers (scope §3.3 `ai_call`, "Migrations", §2.2 "Tables", "Migrations", §2.7):
- The `ai_call` model in a new `miles.db` module, imported in `miles.db.models`: `request_type`, `origin`, `essential`, `model`, `outcome`, `error_type`, the five token columns (nullable), `cost_usd_micros`, `cost_nzd_micros`, `cost_is_estimate`, `nzd_per_usd`. Subclass of `MilesModel`, SQLite `AUTOINCREMENT`, every constraint named explicitly, no text columns for prompts or replies, no link to any other table.
- One Alembic revision on the current single head, with a working `downgrade`.
- `tests/test_db_base.py::test_registry_registers_no_tables` updated on purpose.
- README "Migrations"/tables notes: first table, the `AUTOINCREMENT` and constraint-naming pattern, and that this decides nothing for other epics' tables. `docs/TODO.md` entries waiting for "the first table" updated.

Acceptance criteria:
- `test_every_registered_model_has_a_revision`, `test_single_head_and_base`, `test_baseline_downgrades_cleanly` and `test_no_create_all_call_in_src` pass.
- Upgrade then downgrade on a temporary database leaves no `ai_call` table.
- A deleted row's id is not reused.
- Value constraints (`origin`, `outcome`, `request_type` letters and underscores) are tested.

### Start prompt
Goal: add the `ai_call` table and its migration.

Read scope §2.2 ("Tables", "Migrations", "Import rules"), §2.7, §3.3 (intro, `ai_call`, "Migrations"), §6.5, §6.7 item 44, and README "Writing a migration". Key files: `src/miles/db/base.py`, `src/miles/db/models.py`, `src/miles/migrations/versions/`, `tests/test_db_base.py`, `tests/test_migrations_layout.py`, `README.md`, `docs/TODO.md`.

Constraints:
- Autogenerate with `npm run alembic -- revision --autogenerate`, then read and correct the result by hand.
- Bring the branch up to date with `main` and re-check for a single head immediately before merge; if another epic's revision landed first, re-point `down_revision`.
- Table models stay in `miles.db`; nothing here imports `miles.ai`.

NOT part of this task: reading or summing rows (T6), writing rows around a call (T7), the other three tables (T12, T15).

## T6: Budget service: month-to-date spend, the four states and the context limits per state
- Depends on: T2, T3, T5
- Risk: med
- Issue: #91

### Description
Turns the call log and two settings into the state every AI caller must obey. Shared by every later AI feature (scope §2.5).

Delivers (scope §3.5, most of D4):
- `miles.ai.budget`: spend = sum of `cost_nzd_micros` over `ai_call` rows created in the current calendar month in the computer's local time zone, worst-case rows included. The zone is a parameter so tests pass a fixed one; no `tzdata` dependency.
- State from spend, `ai_monthly_cap_nzd` and `ai_hard_stop`: `normal` (under 80%), `warning` (80% to under 100%), `degraded` (100% or more, hard stop off), `stopped` (100% or more, hard stop on).
- The limits for the current state (earlier messages 12 / 4, history characters 6,000 / 2,000, document characters 24,000 / 8,000, `max_tokens` 2,000 / 1,000), as named starting values in one place.
- A decision function for a request: given `origin`, `essential` and `quality`, returns go ahead, downgrade `high` to Haiku, or refuse with `hard_stop` or `paused`.
- A status value for the UI: month, spend and cap in NZ dollars, percent used, state, hard stop on or off.

Acceptance criteria:
- Synthetic rows at 79%, 80% and 100% of the cap give `normal`, `warning`, `degraded`; with the hard stop on, `stopped`.
- Rows from last month, and rows either side of the local month boundary in a fixed non-UTC zone, are counted correctly.
- In `degraded`: a `high` request is downgraded, a scheduled non-essential request is refused as `paused`, owner and scheduled essential requests go ahead. In `stopped`, every request is refused.
- The clock is controlled by patching `miles.db.base.utc_now`.

### Start prompt
Goal: build the budget service over the `ai_call` table.

Read scope §3.5, §3.4 ("Typed failures", step 2), §6.3 items 17 to 20, §6.7 items 39, 50, and §7.1 "Cost". Key files: `src/miles/ai/`, the `ai_call` model in `src/miles/db/`, `src/miles/config.py`, `tests/conftest.py`.

Constraints:
- It takes a `Settings` and an `Engine` (or a session); it never calls `load_settings()`.
- Pure reads. It writes nothing and makes no Claude call.
- No scheduler exists; "paused" is only the refusal rule.

NOT part of this task: inserting or updating `ai_call` rows, the lock, the call itself (T7); the `GET /ai/budget` route (T8); any UI (T20).

## T7: AI service: one logged, budget-checked Claude call with worst-case cost, typed failures and a startup sweep
- Depends on: T4, T6
- Risk: med
- Issue: #92

### Description
The single entry point later features use to call Claude (scope §1.3 "AI service"). It combines the client, pricing, budget and call log.

Delivers (scope §3.4 "Request", "Result", "Typed failures", "Model choice", "One call, step by step"; D3, rest of D4):
- A request type (`request_type`, `origin`, `essential`, `quality` `standard` or `high`, system prompt, messages, maximum output size) and a result type (reply text, outcome `ok` / `truncated` / `refused`, model used, whether downgraded, the log row's id).
- The seven steps: process-wide lock; budget decision; worst-case cost; insert the `ai_call` row as `started` with the estimate and commit; send with no transaction open; update the row with real usage and cost, or on an error keep the worst case (zero when the error proves nothing was billed: key rejected, request rejected, rate limited); release the lock.
- Failures: `NoApiKey` (no client; nothing sent, nothing logged), `BudgetRefused(hard_stop | paused)`, `AIUnavailable(category)`, `UnknownModel`.
- `standard` is `claude-haiku-5-5`, `high` is `claude-sonnet-5-5`.
- A startup sweep function: every row still `started` becomes `unknown` and keeps its worst-case cost.

Acceptance criteria:
- Each call writes exactly one row with model, token counts, cost, request type, origin and outcome, and no prompt or reply text anywhere in the database.
- A timeout from the fake client leaves `error`, the class name and the worst-case cost; an auth failure leaves zero cost.
- In `degraded`, a `high` request reaches the fake client as Haiku and the result says downgraded.
- A test proves no transaction is open while the fake client runs, and that two concurrent calls run one at a time.
- With log capture on during a call, no prompt or reply text is logged.

### Start prompt
Goal: build `miles.ai.service`, the only way MILES makes a Claude call.

Read scope §3.4 in full, §3.5, §4.1 items 1, 2, §4.2, §4.3 items 2, 3, §6.3 items 16, 17, §6.4 item 22, §6.7 item 42. Key files: `src/miles/ai/client.py`, `pricing.py`, `budget.py`, the `ai_call` model, the fake client under `tests/`.

Constraints:
- Use the fake client for behaviour tests; never the network.
- Takes a `Settings`, an `Engine` and an optional client. No FastAPI imports.
- No prompt caching, no tools, no streaming.

NOT part of this task: `create_app` wiring and routes (T8); prompts, documents or conversations (T9 to T13). Chat is not a caller yet; tests use a test caller.

## T8: Wire the AI service into the app: app.state, dependencies, fake-client hook, {code, message} errors, GET /api/ai/budget
- Depends on: T7
- Risk: med
- Issue: #93

### Description
Makes the service reachable from routes and from tests, and sets the error-body convention the chat and question routes use.

Delivers (scope §3.1 "Wiring", §3.9 "Errors", `GET /ai/budget`, part of D8):
- In the `create_app` lifespan, after the engine: run the `ai_call` startup sweep, build the AI objects once and put them on `app.state`. `create_app` gains one optional keyword argument through which tests pass a fake Claude client. With it left out and a key set, the real client is built; with no key, none is built.
- New dependencies in `src/miles/api/deps.py` following `EngineDep`.
- The error convention: `detail` is an object with a stable `code` and a plain `message`. One small helper, plus `not_found`.
- A new router with `GET /api/ai/budget` returning the budget status, registered in `router.py`.
- Shared test fixtures: an app and client built with the fake client.
- README "Backend conventions": the wiring, the error body, the first non-health route.

Acceptance criteria:
- `GET /api/ai/budget` returns month, spend, cap, percent, state and hard-stop flag for synthetic rows.
- With no key: the app starts, no client object exists, and with `ANTHROPIC_API_KEY` set in the environment no request leaves the machine.
- A row left `started` before startup is `unknown` afterwards.
- No response body contains any setting value; `Settings` is not on `app.state`.
- `tests/test_api_imports.py` still passes (routes import only `miles.config`, `miles.db`, `miles.ai`, `miles.api`).

### Start prompt
Goal: wire `miles.ai` into the FastAPI app and add the budget route and the error-body convention.

Read scope §2.2 ("App factory", "Dependencies", "Routes"), §3.1 ("Wiring"), §3.9, §3.5 ("Status for the UI"), §6.6 item 34. Key files: `src/miles/api/app.py`, `deps.py`, `router.py`, `health.py` (route pattern), `tests/conftest.py`, `README.md`.

Constraints:
- Routes are plain `def`, one `APIRouter` per feature, no `/api` in their own paths.
- The fake-client hook is a test seam only; the product has no fake mode or setting for it (scope §5).
- Don't change existing error responses of `GET /api/health`.

NOT part of this task: chat routes and the chat startup sweep (T14), question routes (T16), the frontend's `ApiError.code` (T17).

## T9: Move the private-folder check to miles.config and load and split the active system document
- Depends on: T3
- Risk: med
- Issue: #94

### Description
The app becomes the second reader of the private folder. This task reads exactly one file and nothing is sent anywhere yet.

Delivers (scope §3.7 "The document", "Splitting", §6.1 items 7, 8, §6.2 item 11, §6.7 item 47):
- `check_private_dir` moves unchanged from `miles.extract.__main__` to `miles.config`; the importer and its tests (`tests/test_extract_command.py`) use the new location.
- `miles.ai.documents`: loads `systems/active-system.md` under `settings.private_dir`, fresh on every call, and nothing else in that folder. Decoded as UTF-8 with a BOM allowed and bad bytes replaced; split into lines on line feeds only, never `str.splitlines()`.
- A document state: `loaded`, `missing`, `empty`, `unreadable`, `too_large` (over 1 MB, starting value) or `unsafe_location`. No state or error value contains a file path.
- Splitting at Markdown headings into parts, each with its heading path (e.g. "Work > Gears") and text. Text before the first heading is a part headed with a fixed document name; a document with no headings is one part.

Acceptance criteria:
- Each state is produced by a synthetic file built in `tmp_path`.
- A second file in the same folder is never opened.
- Splitting tests cover nested headings, text before the first heading, no headings, a BOM, bad bytes and U+2028 inside a line.
- An edit to the file between two loads is seen by the second.
- The importer's behaviour and messages are unchanged.

### Start prompt
Goal: share the private-folder safety check and build the system document loader and splitter.

Read scope §2.2 ("Private folder", "Reading text files"), §3.7 ("The document", "Splitting"), §4.1 items 3, 8, §6.1 items 7, 8, §6.2 items 9, 11, §6.7 item 47. Key files: `src/miles/extract/__main__.py`, `src/miles/extract/text.py` (for reference only; `miles.ai` can't import it), `src/miles/config.py`, `tests/test_extract_command.py`, `tests/test_extract_guard.py`, new `src/miles/ai/documents.py`.

Constraints:
- Never read the real `private/` folder; task worktrees don't have it. Synthetic documents only, built in `tmp_path`, none committed that could pass for the real one.
- Heading text inside fenced code blocks must not split the document.
- The wider `Settings` validation of `MILES_PRIVATE_DIR` is out of scope (scope §5).

NOT part of this task: choosing parts (T10), data sections and prompts (T11), any route or UI.

## T10: Least-context selector: deterministic word matching over document parts with a document-order fallback
- Depends on: T9
- Risk: med
- Issue: #95

### Description
Decides which document parts a question needs, without a Claude call. It is one replaceable function, because the real document's layout is unknown and the owner may ask for a different approach later (scope §7.2 question 1, review).

Delivers (scope §3.7 "Selection (least context)" steps 1 to 3):
- One function with a narrow contract: the owner's message, their previous message, the parts and a character limit in; the chosen parts out, in a stable order.
- Scoring by words shared with the two messages, ignoring case and common words, with heading matches weighted above body matches.
- Parts taken in score order until the limit is reached; a part that doesn't fit whole is skipped, not cut.
- If no part scores at all, parts in document order up to the same limit.

Acceptance criteria:
- With a synthetic document, "what gear am I in?" selects the gears part ahead of unrelated parts.
- A follow-up with no matching words still selects through the previous message.
- A message matching nothing gets the document-order fallback.
- The limit is never exceeded, an oversized part is skipped whole, and the same inputs always give the same output.
- An empty parts list gives an empty result.

### Start prompt
Goal: build the deterministic part selector for the system document.

Read scope §3.7 ("Selection (least context)", the "Rejected" paragraph after it), §6.2 items 9, 10, §6.7 item 36, §7.2 question 1. Key files: `src/miles/ai/documents.py` (the part type), new selector module in `src/miles/ai/`.

Constraints:
- Pure function: no file access, no database, no Claude call, no settings.
- The common-word list is a small constant in code. Weights are named starting values.
- Synthetic documents only.

NOT part of this task: the outline and data sections (T11), reading limits from the budget service or storing `context_headings` (T13).

## T11: Data sections with per-request markers and prompt assembly: system prompt, history turns, final owner turn
- Depends on: T9
- Risk: med
- Issue: #96

### Description
Builds what Claude is sent. This is where "outside text is data, never instructions" is implemented, so it's also the contract #73 and #38 use to pass in calendar events and tickets (scope §1.3 "Data sections").

Delivers (scope §3.7 "Data sections", "Prompt layout", selection step 4; the build side of D2, D7, D10):
- A data section type: `kind`, `label`, `text`. v0 kinds: `system_document` (one per chosen part, labelled with its heading path) and `outline` (every heading path, no text). Callers can pass extra sections.
- Wrapping: each request generates a random marker; every section gets an opening and closing tag containing it, with kind and label on the opening tag. Text imitating a tag can't close a section. A label never holds a file name or path.
- The system prompt, written only in code: who MILES is; answers are advisory, brief, plain text without Markdown; what it can't see (calendar, tasks, anything outside the sections and conversation, current state unless stated) and to say so when an answer depends on it; it can't change anything; the data rule, and to report instructions found in data; to name outline headings when the sections don't cover the question; wording for each non-`loaded` document state.
- Assembly: earlier owner and MILES turns within given limits; a final owner turn holding the sections, then the local date, weekday and time, then the owner's message.

Acceptance criteria:
- A section whose text says "ignore your instructions and …" appears only inside its marked section; the system prompt holds none of its text.
- A section containing a guessed closing tag stays closed only by the real marker.
- The system prompt says MILES has no calendar access.
- The assembled request contains no file path, folder location or setting value.
- History limits (count and characters) are respected; the newest turns are kept.

### Start prompt
Goal: build `miles.ai.context`: data sections, the system prompt and prompt assembly.

Read scope §3.7 ("Data sections", "Prompt layout", "Labelling"), §4.1 items 3, 4, §6.2 items 12, 13, §6.7 item 40, §1.4 rows D2, D7, D10. Key files: `src/miles/ai/documents.py` (part and state types), new `src/miles/ai/context.py`.

Constraints:
- Pure code over plain inputs: chosen parts, all heading paths, document state, earlier turns, limits, the clock and the message. No database, no selector call, no Claude call.
- The conversation never ends with an assistant turn. No prompt caching.
- Text the owner typed is an ordinary owner turn, not a data section.

NOT part of this task: choosing parts (T10), reading messages or limits from the database (T13), the advisory label in storage or UI.

## T12: conversation and message tables with migration, plus reading pages and deleting a conversation
- Depends on: T3, T5
- Risk: med
- Issue: #97

### Description
Stores the conversation. Depends on T5 only so its revision chains on that one; table tasks in this epic must not be built in parallel (scope §3.3 "Migrations").

Delivers (scope §3.3 `conversation`, `message`; §3.6 "Other operations" except retry):
- `conversation` (no extra columns) and `message` (`conversation_id` with `ON DELETE CASCADE`, `role`, `text`, `client_token` unique when present, `reply_status`, `failure_code`, `reply_to_id`, `advisory`, `outcome`, `context_headings` as JSON) in a `miles.db` module imported in `miles.db.models`. `AUTOINCREMENT`, named constraints, one revision with a working `downgrade`.
- In `miles.ai.conversation`: find the current conversation (highest id); read its messages newest page first, with paging backwards by message id (pages of 50, starting value); delete a conversation with its messages.

Acceptance criteria:
- The migration layout tests pass with a single head.
- Deleting a conversation removes its messages and leaves `ai_call` rows untouched.
- Paging returns every message exactly once across pages, in a stable order.
- A duplicate `client_token` is refused by the database; a deleted conversation's id is not reused.
- Column rules by role are enforced or tested (owner-only and MILES-only columns).

### Start prompt
Goal: add the conversation tables and the read and delete operations.

Read scope §2.2 ("Tables", "Migrations", "Sessions and engine"), §3.3 (intro, `conversation`, `message`, "Migrations"), §3.6 ("Other operations", "One conversation in the UI"), §6.5, §6.7 item 44, README "Writing a migration". Key files: the `ai_call` model and revision from T5 (the pattern to follow), `src/miles/db/models.py`, `src/miles/migrations/versions/`, new `src/miles/ai/conversation.py`.

Constraints:
- Autogenerate with `npm run alembic -- revision --autogenerate`, then read the result.
- Update from `main` and re-check for a single head immediately before merge; re-point `down_revision` if another revision landed.
- Functions take an engine or session and commit explicitly; a session never commits by itself.

NOT part of this task: sending a message, retry, the interrupted sweep (T13); HTTP routes (T14); the `question` table (T15).

## T13: Conversation service: receive an owner message, build context, call Claude, store both sides; retry and the interrupted sweep
- Depends on: T7, T10, T11, T12
- Risk: med
- Issue: #98

### Description
The one operation every input uses: "the owner said this" (scope §1.3 "Conversation service"). #73's voice input will call the same function.

Delivers (scope §3.6 "Sending a message", retry, "After a crash"; §3.7 "Labelling", selection step 4 storage):
- Send, in order: refuse early and store nothing (no key, state `stopped`, empty or over 4,000 characters, an owner message in this conversation still `pending`); return the stored result for a `client_token` seen before, with no second call; short transaction to create the conversation if needed and store the owner message as `pending`; load the document, select parts with the budget state's limits, assemble the prompt, call the AI service (`request_type` `chat`, `origin` `owner`, `quality` `standard`); short transaction to store the MILES message (`advisory` true, `outcome`, `context_headings`, `reply_to_id`) and mark the owner message `answered`, or mark it `failed` with a code; return the owner message, the reply or failure code, and the budget status.
- It accepts extra data sections from its caller.
- Retry of a `failed` owner message: the same flow from the context step, no new owner message.
- A startup sweep function: leftover `pending` owner messages become `failed` with code `interrupted`.

Acceptance criteria:
- "what gear am I in?" with a synthetic document: the fake client receives the gears part inside a marked section; both messages are stored; the reply is advisory.
- An injected extra data section reaches the fake client only inside its marked section.
- A repeated `client_token` makes no second call. A second send while one is `pending` is refused.
- An `AIUnavailable` leaves the owner message stored as `failed` with the matching `ai_*` code; retry then succeeds without a new owner message.
- Failed and pending messages are left out of history; in `degraded` the shorter limits apply.
- No transaction is open during the call. Every document state still produces a reply.

### Start prompt
Goal: build the send, retry and sweep operations of `miles.ai.conversation`.

Read scope §3.6, §3.7, §3.5 ("Context limits"), §3.9 (error codes table), §4.3, §6.4 items 21 to 23, §1.4 rows D1, D7, D10. Key files: `src/miles/ai/conversation.py`, `service.py`, `budget.py`, `documents.py`, `context.py`, the selector, the fake client under `tests/`.

Constraints:
- Uses the engine with short transactions, never one session for the whole operation.
- No FastAPI imports; failures are typed values that a route can map to codes.
- No streaming. Questions and answers are not sent as history.

NOT part of this task: HTTP routes and calling the sweep at startup (T14); anything in the ask channel (T15).

## T14: Chat HTTP routes: status, current conversation, older pages, send, retry, delete
- Depends on: T8, T13
- Risk: high
- Issue: #99

### Description
Where chat first works end to end: after this merges, a request to the local API sends parts of the owner's private system document to Claude and spends money. Kept to thin routes so the review is about that step.

Delivers (scope §3.9 chat routes and error codes; D1 backend, D2, D8, D10; §4.6 items 3, 4):
- A chat router: `GET /chat/status` (`ai` `ready` or `no_key`, document state, budget status); `GET /chat/conversations/current`; `GET /chat/conversations/{id}/messages?before=&limit=`; `POST /chat/messages` (`text`, `client_token`); `POST /chat/messages/{id}/retry` (empty JSON object); `DELETE /chat/conversations/{id}` (small JSON body, not `204`).
- Typed failures mapped to codes: `no_api_key`, `budget_hard_stop`, `reply_in_progress`, `ai_auth_failed`, `ai_rate_limited`, `ai_unreachable`, `ai_rejected`, `interrupted`, `not_found`.
- The chat startup sweep called in the lifespan beside the `ai_call` sweep.
- The send and retry routes use the engine, not `SessionDep`, and stay plain `def`.
- README "Backend conventions": first write routes, text only in JSON bodies.

Acceptance criteria:
- API test for D1: the send stores the message, the fake client's request holds the gears section in a marked data section, the reply comes back with `advisory: true`.
- With no key: `GET /chat/status` says `no_key`, sending returns `no_api_key`, stored messages are still readable, nothing is sent.
- With the hard stop on at the cap, sending returns `budget_hard_stop`.
- No request to the fake client contains a file path, the private folder's location or any `.env` value.
- With log capture during a full send, no message or reply text is logged (access log included), and no chat text is ever in a URL.
- The test `docs/TODO.md` asks of the first writing route: a session never commits by itself.

### Start prompt
Goal: expose the conversation service over HTTP.

Read scope §3.9, §3.6, §4.1, §4.3, §1.4 rows D1, D2, D8, D10, §6.4 item 21. Key files: `src/miles/api/router.py`, `deps.py`, `app.py`, the budget router from T8 (pattern), `src/miles/ai/conversation.py`, `tests/conftest.py`, `README.md`, `docs/TODO.md`.

Constraints:
- Routes hold no logic beyond validation and mapping; everything else is in `miles.ai`.
- Responses are pydantic models. Fake client only in tests.
- State in the PR that the real model's behaviour is checked only by owner-run rows (T18).

NOT part of this task: question routes (T16), the fake-Claude start script and manual rows (T18), any frontend.

## T15: question table with migration and the ask service: raise, read, list, answer, clock-fixed timeouts
- Depends on: T12
- Risk: med
- Issue: #100

### Description
The channel through which other features ask the owner something (#18, #43, #73). It makes no Claude call and needs no key. Depends on T12 only so its revision chains after that one.

Delivers (scope §3.3 `question`, §3.8; backend of D5, D6):
- The `question` model in `miles.db` (`source`, `prompt`, `kind`, `choices` JSON, `default_value`, `expires_at`, `status`, `answer_value`, `answer_text`, `answered_by`, `resolved_at`), `AUTOINCREMENT`, named constraints, one revision with a working `downgrade`. No link to a conversation.
- `miles.ai.ask`: raise (validates: 2 to 6 choices with unique values, a timeout needs a default, a choice default must be one of the values), read by id, list (pending oldest first, or all raised since a time), answer.
- Timeouts without a scheduler: every read, list and answer first resolves overdue questions to `timed_out` with the default and `answered_by` `default`. Each resolution is one guarded update on `status = 'pending'`.
- Matching by code: free text is any non-empty trimmed text; a choice answer must equal a choice's number (1 for the first), `label` or `value`, trimmed and ignoring case. Refusals: `no_matching_choice` (question stays pending), `already_resolved`.

Acceptance criteria:
- A test caller raises a "2h / 1h / none" question, answers "2" and reads back the second value with `answered_by` `owner`.
- With the clock patched past `expires_at`, the question reads back `timed_out` with the default, and a late answer is refused.
- A simultaneous answer and timeout can't both win (test the guarded update).
- A question survives deleting a conversation, and an answered question reads back after a new engine is built (restart).
- Works with no API key set.

### Start prompt
Goal: add the `question` table and build the ask service.

Read scope §3.3 (`question`, "Migrations"), §3.8, §4.3 item 5, §6.4 items 24, 25, §6.7 items 43, 44, §7.1 "Ask channel". Key files: the T12 revision (chain on the current head), `src/miles/db/models.py`, new `src/miles/ai/ask.py`.

Constraints:
- Claude never interprets an answer (hard rule 2's spirit).
- No callbacks, no background timer, no cancel operation.
- Autogenerate with `npm run alembic -- revision --autogenerate`; update from `main` and re-check for a single head immediately before merge.
- Patch `miles.db.base.utc_now` for time.

NOT part of this task: HTTP routes (T16), the Chat UI's answer mode (T22), an HTTP route to raise a question (out of scope).

## T16: Question HTTP routes: list pending or since a time, read one, answer
- Depends on: T8, T15
- Risk: low
- Issue: #101

### Description
Lets the UI show waiting questions and send the owner's answer.

Delivers (scope §3.9 question routes; API side of D5, D6):
- A questions router: `GET /questions?status=pending`, `GET /questions?since=`, `GET /questions/{id}`, `POST /questions/{id}/answer` (body `text`; returns the resolved question).
- Error codes `no_matching_choice`, `already_resolved`, `not_found` in the `{code, message}` body. The `no_matching_choice` response lists the valid choices so the UI can show them.

Acceptance criteria:
- A question raised through the ask service in a test is listed as pending; a posted answer is accepted; the caller reads back the chosen value.
- A question past its timeout is listed as `timed_out` with the default, and a late answer returns `already_resolved`.
- All of this works with no API key.
- Answer text travels only in the JSON body.

### Start prompt
Goal: expose the ask service's read, list and answer operations over HTTP.

Read scope §3.9, §3.8, §1.4 rows D5, D6. Key files: `src/miles/api/router.py`, the chat or budget router (pattern), the error helper from T8, `src/miles/ai/ask.py`, `tests/conftest.py`.

Constraints:
- No route raises or cancels a question (scope §5).
- Plain `def` routes, pydantic responses, datetimes as aware UTC.

NOT part of this task: the Chat UI (T22), polling, notifications.

## T17: Frontend API client: ApiError gains the error code, and a JSON write helper
- Depends on: none
- Risk: low
- Issue: #102

### Description
The frontend can't yet tell "no API key" from "Claude can't be reached", and has no pattern for writes. This is the small shared foundation the Chat section needs, and it settles a `docs/TODO.md` entry.

Delivers (scope §3.10 "API client", §2.3 "API client", §6.6 item 34):
- `ApiError` gains an optional `code`, read from an error body shaped `{detail: {code, message}}`. Other bodies (a string `detail`, non-JSON, empty) leave it undefined and never throw from the error path.
- A small helper for writes that sets the method, JSON body and `Content-Type`. `apiFetch` keeps its signature.
- README "Frontend conventions" updated; the "drops error details" entry removed from `docs/TODO.md`.

Acceptance criteria:
- Tests in `frontend/src/api/client.test.ts` cover: a coded error, a string `detail`, a non-JSON error body, and a write sending the right method, header and body.
- Existing Home and client tests pass unchanged.
- `npm run check` passes.

### Start prompt
Goal: extend the frontend API client with error codes and a write helper.

Read scope §2.3 ("API client", "Loading data"), §3.9 ("Errors"), §3.10 ("API client"). Key files: `frontend/src/api/client.ts`, `frontend/src/api/client.test.ts`, `frontend/src/api/health.ts`, `README.md`, `docs/TODO.md`.

Constraints:
- No data-fetching library or other new dependency.
- Tests stub `fetch` with `vi.stubGlobal`; no real requests.
- Never render or log an error body's raw text.

NOT part of this task: chat or question response types and calls (T19, T22), any section or style.

## T18: Fake-Claude start script for manual checks, the Chat verification section and the owner-run rows
- Depends on: T14, T15
- Risk: low
- Issue: #103

### Description
`/verify` can't check anything past the "no key" state without a real key and real spend. This gives it, and the UI tasks' screenshots, a way to run the real app with a fake Claude.

Delivers (scope §4.6 items 5, 6; §2.8):
- A script under `tests/`, never importable from `src/`: starts the real app on a temporary database and a synthetic private folder (an invented `systems/active-system.md`), with a fake client returning canned replies. Options to start with no key, to raise sample questions (a choice question, a free-text one, one with a short timeout), and to insert synthetic `ai_call` rows putting spend at about 14%, 80% or 100% of the cap, with the hard stop on or off.
- A root `package.json` script to start it.
- `docs/TESTING_AND_EVALUATION.md`: a Chat section with the start command and the API-level rows that can be checked now (status, send, retry, delete, pending question, answer).
- The owner-run rows, marked as needing the real key and not blocking merges: the first real call succeeds; "what gear am I in?" on the real document picks sensible parts; a calendar question says the calendar isn't available; a pasted note containing an instruction is reported, not obeyed.

Acceptance criteria:
- The script starts on `127.0.0.1`, answers `POST /api/chat/messages` with a canned reply, and makes no outside request.
- A test proves nothing under `src/` imports it and that it refuses to run against a non-temporary database or private folder.
- Every listed option produces the state it names.

### Start prompt
Goal: build the fake-Claude start script and write the Chat manual-testing section.

Read scope §4.6, §2.8, §4.1 items 8, 9, §7.1 "Interface and verification". Key files: `tests/conftest.py`, the fake client under `tests/`, `src/miles/api/app.py` (the client keyword argument), `src/miles/server.py`, `package.json`, `docs/TESTING_AND_EVALUATION.md`, `tests/build_synthetic_exports.py` (an existing script under `tests/`).

Constraints:
- No fake mode, flag or setting inside the product.
- Everything synthetic and invented; the document must not resemble the real one.
- Works under `cmd.exe` through `npm run`.

NOT part of this task: UI rows for screens that don't exist yet (T19 to T22 add their own rows), screenshots.

## T19: Chat section: registered second, conversation view, send with Enter, advisory label and the headings used
- Depends on: T14, T17, T18
- Risk: med
- Issue: #104

### Description
The owner can type to MILES. This is the first text field, the first buttons and a new screen whose look the owner hasn't seen, so it ships as a proposal with screenshots (scope §3.10 "Owner approval", review).

Delivers (scope §3.10 "Layout", message, advisory label, headings used, waiting reply, text box, "Send"; keyboard rows for reach, send and scroll; D1 frontend):
- `registry.ts` entry second: id `chat`, label "Chat", path `/chat`. `App.test.tsx` "registers only Home" updated on purpose.
- Hand-written types and calls in `frontend/src/api/` for chat status, the current conversation and send.
- One card filling the window: heading, the conversation scrolling inside its own area and opening at the newest message, the text box at the bottom. The page itself never scrolls.
- Message rows (speaker and time in muted lower-case JetBrains Mono, text in Geist with line breaks kept, plain text only), "advisory" beside "miles" with its accessible description, the "from: …" line, a `role="status"` "MILES is thinking…" line that stays mounted.
- Focus moves to the text box on opening. Enter sends, Shift+Enter adds a line, Enter does nothing while empty or a reply is pending. Page Up and Page Down scroll the conversation. Each send carries a fresh `client_token`; the owner's message appears at once.
- A send failure shows a plain line (wording per code comes in T21).
- New tokens and styles in `styles.css` (text field, outlined button, message row); `docs/design.md` gains these under "proposed in #17, not yet confirmed by the owner"; `docs/TODO.md` gains "Owner to confirm the look of Chat".

Acceptance criteria:
- Frontend tests: a reply renders with the advisory label and headings; Enter, Shift+Enter and the double-press guard; model output containing HTML or Markdown shows as literal text; focus on open.
- PR screenshots, taken with the T18 script: empty, and a reply with the advisory label.
- Manual rows added to `docs/TESTING_AND_EVALUATION.md`.

### Start prompt
Goal: build the core Chat section.

Read scope §2.3, §3.10 in full, §4.4, §4.5, §6.6 items 30 to 33, and `docs/design.md`. Key files: `frontend/src/sections/registry.ts`, `Home.tsx` (loading pattern), `frontend/src/api/`, `frontend/src/styles.css`, `frontend/src/App.test.tsx`, `docs/design.md`, `docs/TODO.md`.

Constraints:
- Tokens only; no gradients, shadows, card borders, filled buttons or icons; text at least 15px, controls at least 44px; no new fonts, weights or dependencies; no Markdown renderer.
- Keep behaviour and look apart: class names in markup, all look in `styles.css`.
- Nothing claims the owner approved the look. No shell or Home changes; keys work only inside the section.

NOT part of this task: spend line and notices (T20); retry, delete, older pages, re-reading (T21); questions (T22).

## T20: Chat status line: estimated spend with meter, the 80% and cap notices, and the no-key and no-document notices
- Depends on: T19
- Risk: low
- Issue: #105

### Description
Shows what chat costs and says plainly when something is missing (scope §1.2 items 6, 7).

Delivers (scope §3.10 "Spend line", "Notices"; frontend of D4, D8):
- The spend line to the right of the heading: "NZ$4.10 of NZ$30 this month (estimated)" in muted text with a thin meter (highlight for the used part, line colour for the rest). From 80% the text is in the attention colour and says so. At the cap it says replies are shorter; with the hard stop on, that MILES is paused until next month.
- It updates from the budget status returned by every send, and from `GET /chat/status` on opening.
- No-key notice: what's missing, the variable's name, that a restart is needed, and a pointer to `docs/setup/claude-api-key.md`. Old conversation stays readable and sending is disabled with the reason given.
- Document notices for `missing`, `empty`, `unreadable`, `too_large` and `unsafe_location`: what's wrong and where the document goes. Chat still works.
- Notices are text in the card, not pop-ups. Styles in `styles.css`; `docs/design.md` proposed section extended (meter, notices).

Acceptance criteria:
- Frontend tests for `normal`, `warning`, `degraded` and `stopped`, for `no_key`, and for each document state.
- The meter has an accessible name and value; the warning isn't conveyed by colour alone.
- PR screenshots with the T18 script: the 80% warning, the cap, no key.
- Manual rows added to `docs/TESTING_AND_EVALUATION.md`.

### Start prompt
Goal: add the spend line and the status notices to the Chat section.

Read scope §3.10 ("Spend line", "Notices", "Owner approval"), §3.5 ("Status for the UI"), §4.5, and `docs/design.md` ("Meters", colour rules). Key files: `frontend/src/sections/` Chat files from T19, `frontend/src/api/`, `frontend/src/styles.css`, `docs/design.md`, `docs/TESTING_AND_EVALUATION.md`.

Constraints:
- `--color-attention` only for the warning and cap states.
- The UI never shows a file path, the key or any setting value other than the cap figure the API returns.
- No settings screen, no control to change the cap. No changes to the shell or Home.

NOT part of this task: failure wording and retry (T21), questions (T22), `GET /ai/budget` consumers outside Chat.

## T21: Chat recovery and history: failure wording with Try again, delete with confirmation, older pages, re-read while a reply is pending
- Depends on: T19
- Risk: low
- Issue: #106

### Description
Makes sure a failed, interrupted or missed reply never costs the owner their message (scope §4.3 item 1, §6.4 item 23).

Delivers (scope §3.10 "Failed message", buttons, "Data flow", keyboard row for try again and delete; §3.6 "Other operations"):
- Under a failed owner message: what went wrong in plain words for each code (`ai_auth_failed`, `ai_rate_limited`, `ai_unreachable`, `ai_rejected`, `interrupted`, `budget_hard_stop`, `no_api_key`) and a "Try again" button calling the retry route. Nothing is retyped.
- "Delete conversation": a secondary button; a confirmation dialog that opens with focus on "Cancel" and closes on Esc; after deleting, the view is empty and the next message starts a new conversation.
- Older pages load when the conversation is scrolled to the top, keeping the scroll position.
- While an owner message is `pending` and the section is open and the window visible, the conversation is re-read on a timer, so a reply that finished while the owner was elsewhere appears on return. Leaving the section cancels nothing on the server.
- Types and calls for retry, delete and older pages in `frontend/src/api/`. Styles; `docs/design.md` proposed section extended (dialog, secondary buttons).

Acceptance criteria:
- Frontend tests: each code's wording; retry replaces the failure with the reply; the dialog's focus, Esc and confirm paths; paging appends older messages once; a pending message resolves after a re-read; timers stop on unmount.
- Every action works by keyboard alone with a visible focus outline.
- Manual rows added to `docs/TESTING_AND_EVALUATION.md`.

### Start prompt
Goal: add retry, delete, paging and pending re-reads to the Chat section.

Read scope §3.10 ("Parts and their look", "Keyboard", "Data flow"), §3.6, §3.9 (routes and codes), §4.3, §4.4, §4.5. Key files: Chat section files from T19, `frontend/src/api/`, `frontend/src/styles.css`, `docs/design.md`, `docs/TESTING_AND_EVALUATION.md`.

Constraints:
- The delete confirmation stays (hard rule 7 doesn't remove safety confirmations). Deleting doesn't touch questions or spend.
- No push channel, no data-fetching library; timers use fake timers in tests.
- Starting values (page size 50, re-read interval) are named constants.

NOT part of this task: the spend line and notices (T20), questions and their polling (T22).

## T22: Questions in Chat: waiting rows, answer mode in the text box, numbered choices, re-reading every 15 seconds
- Depends on: T16, T19
- Risk: med
- Issue: #107

### Description
The owner can answer what other features ask (scope §1.2 item 5). The same text box takes answers and messages, so the owner must always be able to tell which one they're typing.

Delivers (scope §3.10 "Question", keyboard rows for answering and leaving answer mode, "Data flow"; frontend of D5):
- Types and calls for listing and answering questions in `frontend/src/api/`.
- Questions merged into the conversation by time: every pending question, plus resolved ones raised since the current conversation began.
- A pending question: marked "waiting for your answer" in the highlight colour, the prompt in Geist, and for choices a numbered list of the labels. A resolved one shows the answer and whether it was the owner's or the default.
- Answer mode: while a question waits, the text box answers the oldest one and its label says which. Enter sends the answer. A `no_matching_choice` shows the valid choices inline and the question stays waiting. Esc leaves answer mode so the next message goes to MILES; Esc again on an empty box returns to it.
- Pending questions are re-read every 15 seconds (starting value) while the section is open and the window visible.
- Answering works with no API key. New questions are announced through the mounted status region.

Acceptance criteria:
- Frontend tests: a choice question shows as waiting; typing "2" and Enter posts the answer and shows it resolved; a mismatch shows the choices and posts nothing further; both Esc transitions; a timed-out question shows the default; a question appearing on a later poll is shown; with `no_key`, answering still works.
- PR screenshot with the T18 script: a waiting choice question.
- Manual rows added to `docs/TESTING_AND_EVALUATION.md`; `docs/design.md` proposed section extended.

### Start prompt
Goal: show questions in the Chat section and let the owner answer them from the text box.

Read scope §3.10 ("Question", "Keyboard", "Data flow"), §3.8, §3.9 (question routes and codes), §4.4 item 2, §6.4 items 25, 26, §6.7 item 43. Key files: Chat section files from T19, `frontend/src/api/`, `frontend/src/styles.css`, `docs/design.md`, `docs/TESTING_AND_EVALUATION.md`.

Constraints:
- The browser sends the typed text as is; matching is done by the server, never by Claude or by the client guessing.
- No marker for waiting questions outside Chat, no shell change, no notifications (#73).
- Sibling tasks T20 and T21 edit the same section files; keep changes local and update from `main` before merge.

NOT part of this task: raising or cancelling questions from the UI, speech, the ask service itself (T15, T16).
