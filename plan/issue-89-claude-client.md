# Claude client wrapper (issue #89, T4 of epic #17)

Epic scope: `plan/epics/issue-17-miles-chat-core/scope.md` (§2.4, §3.4 "Typed failures" and "Client rules", §4.1 items 1, 2, 5, §4.2 item 4, §6.1 items 2, 3, §6.7 item 48). Depends on #87 (settings) and #88 (`miles.ai`, pricing), both merged.

## Problem statement

MILES has no way to call Claude. Later tasks (the AI service T7, wiring T8) need one small, safe place that does it. That place carries the two biggest risks of the epic:

- **The credential.** The SDK can quietly use a key, token, stored sign-in or address that isn't MILES's, and its error objects carry the request headers, so the key.
- **Hidden spend.** The SDK retries twice and waits 10 minutes by default.

This task adds the `anthropic` SDK and one module, `miles.ai.client`, which is the only code that touches it. Everything else in MILES sees plain data in, plain data out, and one typed failure. Nothing calls the client yet: no budget, call log, lock or model choice (T7), and no wiring into `create_app` (T8).

## Requirements

### Functional

1. **Dependency.** `anthropic` is a runtime dependency in `pyproject.toml`, and `uv.lock` is updated. `uv` is reached only through `npm run <script>` (edit `pyproject.toml` by hand, then `npm run setup`, which re-locks). If it doesn't resolve or install on Python 3.15, stop and report; no other library is substituted.
2. **Interface.** `miles.ai.client` defines one "send" operation behind a small protocol. It takes the model ID, the system prompt, the messages (role and text) and `max_tokens`. It returns the reply text, the stop reason and five usage counts. All of these are plain frozen dataclasses and built-in types; no SDK object crosses the boundary in either direction.
3. **Reply text** is the text of the `text` blocks only, joined in order, picked by block type. `thinking` and any other block type are dropped. A reply with no text block gives an empty string, not an error.
4. **Stop reason** is passed through as the API's string (`end_turn`, `max_tokens`, `refusal` and so on). Turning it into `ok`, `truncated` or `refused` is T7's job.
5. **Usage** is five non-negative ints named exactly as `miles.ai.pricing.cost` takes them: `input_tokens`, `cache_write_5m_tokens`, `cache_write_1h_tokens`, `cache_read_tokens`, `output_tokens`.
6. **The real client is built only from an explicit key and Claude's fixed address** (`https://api.anthropic.com`). `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN`, `ANTHROPIC_BASE_URL`, `ANTHROPIC_PROFILE`, a stored sign-in under the SDK's config folder, and the federation variables change nothing about the outgoing request.
7. **The key argument.** The builder takes the key as an argument and never calls `load_settings()`. Surrounding whitespace is stripped. A key that is then empty, or contains whitespace, a control character or a non-ASCII character, is refused at build time with `InvalidApiKey`, whose message never contains the key.
8. **One request per send.** `max_retries` is 0, so a 429, a 5xx, a timeout or a lost connection each produce exactly one outgoing request.
9. **Timeout** is 60 seconds, set explicitly.
10. **Request body.** Exactly these top-level fields are sent: `model`, `max_tokens`, `messages`, `system` (left out when the system prompt is empty) and `output_config` with `effort` `"low"`. Never sent: `temperature`, `top_p`, `top_k`, `thinking` (so no `budget_tokens`), `tools`, `tool_choice`, `stream`, `metadata`, `fallbacks`, `cache_control`, or any beta header.
11. **No prefilled assistant turn.** `send` refuses, before sending anything, a message list that is empty, doesn't start with a user turn, ends with an assistant turn, or has a role other than `user` or `assistant`; and a `max_tokens` that isn't a positive int. These are caller bugs and raise `ValueError` with a message that quotes no prompt text.
12. **Typed failure.** Anything raised by the SDK call is replaced by `AIUnavailable`, which carries only: a category (`auth`, `rate_limited`, `unreachable`, `rejected`), the original error's class name, and `may_be_billed`. It carries no message from the SDK or the server, and the original error is not reachable from it: `__cause__` and `__context__` are both `None`.
13. **SDK logging stays off.** With `ANTHROPIC_LOG=debug` (or `info`) set before MILES starts, the SDK logs no request, body or header.
14. **A reusable fake client** lives under `tests/` for later tasks. It satisfies the same protocol, records what it was sent, and returns queued replies or raises queued failures.
15. **Only `miles/ai/client.py` imports `anthropic`.** A guard test enforces it.

### Non-functional

- **Privacy and secrets (scope §4.1 items 1, 2).** An invented key appears in no exception, `repr`, traceback or log line, for every SDK error type. No prompt, reply or server error text is logged or put on an exception by the wrapper. The wrapper itself logs nothing.
- **Cost (scope §4.2 item 4).** At most one billed request per `send`.
- **Tests never reach the network.** Every test that uses the real SDK class passes it an `httpx2` mock transport. The fake needs no transport.
- **Layering.** `miles.ai.client` imports nothing from MILES. It imports no `fastapi`, `starlette` or `webview`, so `tests/test_ai_imports.py` keeps passing; the subprocess test there also imports `miles.ai.client`.
- **Synchronous.** The sync SDK client is used, because routes are plain `def`.
- **Manual steps (hard rule 7), accessibility, UI:** not applicable. This task has no UI and no step the owner does by hand.

## Proposed implementation

### Files

| File | Change |
|---|---|
| `pyproject.toml` | add `anthropic>=<the version that resolves, at least 2.20.0>` to `dependencies`; add `httpx2>=<the locked version>` to the `dev` group (tests import it directly; it adds no package to the lock) |
| `uv.lock` | re-locked by `npm run setup`. Check the diff adds only `anthropic` and its own dependencies (scope §2.4 probed eight: `anthropic`, `docstring-parser`, `httpcore2`, `httpx2`, `httpx2-jsfetch`, `jiter`, `sniffio`, `truststore`) and changes no existing version. If it changes more, stop and report. |
| `src/miles/ai/client.py` | new: the interface, the data types, the failures, the real client |
| `src/miles/ai/__init__.py` | docstring only, if it needs a line about the client. Nothing is built at import time. |
| `tests/fake_claude.py` | new: `FakeClaudeClient`, imported by tests as `from fake_claude import ...` (the way `conftest` is imported today) |
| `tests/test_ai_client.py` | new: the real SDK class against an `httpx2.MockTransport` |
| `tests/test_ai_client_secrets.py` | new: the key-redaction and logging tests (may be merged into the file above if it stays readable) |
| `tests/test_fake_claude.py` | new: the fake behaves as the protocol says |
| `tests/test_ai_imports.py` | the subprocess test also imports `miles.ai.client`; new test that no other file under `src/miles` imports `anthropic` |
| `docs/architecture.md`, `README.md`, `docs/TODO.md`, `docs/TESTING_AND_EVALUATION.md` | see "Documentation" |

### `miles.ai.client`: shapes

Names are the decision here; the executor may adjust internals.

```python
CLAUDE_API_URL = "https://api.anthropic.com"
REQUEST_TIMEOUT_SECONDS = 60.0
THINKING_EFFORT = "low"

Role = Literal["user", "assistant"]
Category = Literal["auth", "rate_limited", "unreachable", "rejected"]

@dataclass(frozen=True)
class Turn:
    role: Role
    text: str

@dataclass(frozen=True)
class Usage:
    input_tokens: int
    cache_write_5m_tokens: int
    cache_write_1h_tokens: int
    cache_read_tokens: int
    output_tokens: int

@dataclass(frozen=True)
class Reply:
    text: str
    stop_reason: str
    usage: Usage

class AIUnavailable(Exception):
    category: Category
    error_class: str      # e.g. "RateLimitError"; a class name, never a message
    may_be_billed: bool

class InvalidApiKey(ValueError): ...   # fixed message, never the key

@runtime_checkable
class ClaudeClient(Protocol):
    def send(self, *, model: str, system: str, messages: Sequence[Turn],
             max_tokens: int) -> Reply: ...

class AnthropicClaudeClient:           # the real one
    def __init__(self, api_key: SecretStr, *, http_client: object | None = None) -> None: ...
    def send(...) -> Reply: ...
    def __repr__(self) -> str: ...     # fixed text, no attributes
```

- `http_client` exists so tests can pass `anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(handler))`. Production code leaves it out. It is typed loosely so `src/` doesn't import `httpx2` by name.
- The SDK client is built once in `__init__` with `api_key=<stripped value>`, `base_url=CLAUDE_API_URL`, `max_retries=0`, `timeout=REQUEST_TIMEOUT_SECONDS` and, when given, `http_client`. `api_key.get_secret_value()` is called only there.
- `AIUnavailable.__str__` is built from the category and class name only.

### Sending

`client.messages.create(model=..., max_tokens=..., messages=[{"role": t.role, "content": t.text} ...], output_config={"effort": "low"})`, plus `system=...` when non-empty. Not the beta endpoint, not streaming.

Why `effort: "low"` and no `thinking` field: on both `claude-haiku-5-5` and `claude-sonnet-5-5` thinking is adaptive and on by default, `budget_tokens` is a 400, `{"type": "disabled"}` is a 400 on Sonnet 5.5, and `low` is the lowest effort level both accept (checked against the Claude docs on 2026-12-17). Thinking still counts towards `max_tokens`, so a small limit can end with `stop_reason` `max_tokens` and no text; requirement 3 covers that.

### Reading the response

- Text: `"".join(block.text for block in message.content if block.type == "text")`.
- Usage, from the response's `usage` (field names from the current API reference):

  | `Usage` field | From |
  |---|---|
  | `input_tokens` | `usage.input_tokens` |
  | `output_tokens` | `usage.output_tokens` |
  | `cache_read_tokens` | `usage.cache_read_input_tokens`, `None` as 0 |
  | `cache_write_5m_tokens` | `usage.cache_creation.ephemeral_5m_input_tokens`, missing as 0 |
  | `cache_write_1h_tokens` | `usage.cache_creation.ephemeral_1h_input_tokens`, missing as 0, **plus** any part of `usage.cache_creation_input_tokens` that the breakdown doesn't account for |

  The last rule means cache writes with no breakdown are priced at the dearer 1-hour rate, so spend is never undercounted. v0 sends no `cache_control`, so all three cache counts are normally 0.
- Reading the response happens inside the same guarded block as the call, so a response the SDK can't parse becomes `AIUnavailable` too.

### Mapping errors

Classified most specific first; anything unrecognised falls to the last row, which is the cautious one.

| Raised by the SDK call | Category | `may_be_billed` |
|---|---|---|
| `AuthenticationError` (401), `PermissionDeniedError` (403) | `auth` | false |
| `RateLimitError` (429, including its spend-limit subclasses) | `rate_limited` | false |
| `APIConnectionError`, including `APITimeoutError` | `unreachable` | true |
| `APIStatusError` with status 408 or 500 and above (`InternalServerError`, `GatewayTimeoutError`, `OverloadedError`) | `unreachable` | true |
| any other `APIStatusError` (400, 402, 404, 409, 413, 422, …) | `rejected` | false |
| any other `APIError` (such as a response that fails validation) or any other exception from inside the SDK call | `unreachable` | true |

`error_class` is `type(error).__name__`.

**Dropping the original error.** `raise AIUnavailable(...) from None` is not enough: it hides the original from the printed traceback but leaves it on `__context__`, with its request headers. The failure is built inside the `except` block and raised after it:

```python
failure = None
try:
    message = self._sdk.messages.create(...)
    reply = _to_reply(message)
except Exception as error:
    failure = _classify(error)
if failure is not None:
    raise failure
return reply
```

`KeyboardInterrupt` and `SystemExit` are not caught. Argument checks (requirement 11) run before the `try`, so a caller bug is never reported as "Claude is unavailable".

### Keeping the SDK's logging off

`ANTHROPIC_LOG` is read by the SDK, and at `debug` it logs request bodies (the Claude docs add that debug logs can include credentials). The executor reads the installed SDK's log set-up (`anthropic/_utils/_logs.py` or its current equivalent) and makes `miles.ai.client` undo it, in this order of preference:

1. After `import anthropic`, and again whenever `AnthropicClaudeClient` is built, set the level of the `anthropic` logger, and of any other logger the SDK's set-up raises, to `WARNING`. This also holds if the application later turns the root logger up to `DEBUG`.
2. If the SDK decides per request from the environment instead, use whatever constructor or module switch it documents.

Not allowed: deleting or changing `ANTHROPIC_LOG` in `os.environ`, or patching SDK private functions. If neither route above works, stop and report.

### The fake (`tests/fake_claude.py`)

```python
@dataclass(frozen=True)
class SentRequest:
    model: str
    system: str
    messages: tuple[Turn, ...]
    max_tokens: int

class FakeClaudeClient:
    def __init__(self, replies: Iterable[Reply | AIUnavailable] = ()) -> None: ...
    requests: list[SentRequest]
    def queue(self, *items: Reply | AIUnavailable) -> None: ...
    def send(...) -> Reply: ...
```

Each `send` records the request, then pops the next queued item: a `Reply` is returned, an `AIUnavailable` is raised. With nothing queued it returns a fixed default reply (`"ok"`, `end_turn`, small non-zero usage). It applies the same argument checks as the real client (shared through one small function in `miles.ai.client`), so a later task's test can't pass with a message list the real client would refuse. A helper builds a `Reply` from keyword arguments with defaults. It never imports `anthropic` or `httpx2`.

### Tests

Shared helper in the test module: a handler that records every `httpx2.Request` and returns a canned `httpx2.Response`. Response bodies are written out in full in the shape of the current "Create a Message" reference (not trimmed to the fields the wrapper reads), with invented ids, for example:

```json
{"id": "msg_test_0001", "type": "message", "role": "assistant", "model": "claude-haiku-5-5",
 "content": [{"type": "thinking", "thinking": "", "signature": "sig-invented"},
             {"type": "text", "text": "First part. ", "citations": null},
             {"type": "text", "text": "Second part.", "citations": null}],
 "stop_reason": "end_turn", "stop_sequence": null, "stop_details": null,
 "usage": {"input_tokens": 2095, "output_tokens": 503,
           "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0,
           "cache_creation": {"ephemeral_5m_input_tokens": 0, "ephemeral_1h_input_tokens": 0},
           "output_tokens_details": {"thinking_tokens": 120},
           "server_tool_use": null, "service_tier": "standard", "speed": "standard",
           "inference_geo": "global"}}
```

Error bodies use the real shape: `{"type": "error", "error": {"type": "rate_limit_error", "message": "..."}, "request_id": "req_test_0001"}`.

The invented key is an obviously fake constant such as `sk-ant-invented-miles-000` (as `tests/test_isolation.py` does).

**Real SDK class, happy paths (`tests/test_ai_client.py`):**

1. A reply that starts with a `thinking` block: the text is the two text blocks joined, with nothing from the thinking block.
2. `stop_reason` `refusal` (with a `stop_details` object) and `max_tokens` (thinking block only, no text block): the stop reason is passed through and the text is `""` for the second.
3. Usage: distinct non-zero values in every usage field arrive in the right `Usage` field. Cache total with no `cache_creation` breakdown goes to `cache_write_1h_tokens`. `cache_read_input_tokens: null` and a missing `cache_creation` give 0.
4. The outgoing request: method `POST`, URL exactly `https://api.anthropic.com/v1/messages`, header `x-api-key` equal to the MILES key, **no `authorization` header**, no `anthropic-beta` header, and a JSON body whose set of top-level keys is exactly `{model, max_tokens, messages, system, output_config}` with `output_config == {"effort": "low"}` and the messages as role and string content. With an empty system prompt, `system` is absent.
5. The request's timeout (from `request.extensions["timeout"]`) is 60 seconds in each phase.
6. **Ambient sources, one test per source, parametrised.** With each of these set through `monkeypatch` before the client is built, assertion 4 still holds (MILES key, Claude's address, no `authorization` header):
   - `ANTHROPIC_API_KEY` (a different invented key)
   - `ANTHROPIC_AUTH_TOKEN`
   - `ANTHROPIC_BASE_URL` (`http://127.0.0.1:9`)
   - a stored sign-in: `ANTHROPIC_CONFIG_DIR` pointing at a `tmp_path` folder holding `configs/default.json` (with a `base_url` of `http://127.0.0.1:9`) and `credentials/default.json` with an invented token, built in the test in the SDK's current file format; once on its own and once with `ANTHROPIC_PROFILE=default`
   - the federation variables `ANTHROPIC_FEDERATION_RULE_ID`, `ANTHROPIC_ORGANIZATION_ID` and `ANTHROPIC_IDENTITY_TOKEN`
   - all of the above together
   - every credential variable set to an empty string (the docs say an empty value can still take its place in the order)

   If any of these changes the request and no constructor argument closes it, stop and report; don't reach into SDK private attributes.
7. One request per send: for 429, 500, 529, a transport that raises `httpx2.ConnectError` and one that raises `httpx2.ReadTimeout`, the handler is called exactly once.
8. Key handling at build time: `"  key  "` is sent stripped; empty, whitespace-only, inner space, newline, and non-ASCII keys raise `InvalidApiKey` whose `str`, `repr` and `args` don't contain the key.
9. Argument checks: empty messages, first turn assistant, last turn assistant, unknown role, `max_tokens` 0, negative, `True` and a float each raise `ValueError`, send nothing (the handler isn't called), and the message contains no prompt text.

**Error mapping and redaction (`tests/test_ai_client_secrets.py`):** one parametrised table drives both.

| Case | Expected category, `may_be_billed`, `error_class` |
|---|---|
| 400 | `rejected`, false, `BadRequestError` |
| 401 | `auth`, false, `AuthenticationError` |
| 402 | `rejected`, false, (whatever class the SDK raises) |
| 403 | `auth`, false, `PermissionDeniedError` |
| 404 | `rejected`, false, `NotFoundError` |
| 408 | `unreachable`, true |
| 409 | `rejected`, false, `ConflictError` |
| 413 | `rejected`, false, `ContentTooLargeError` |
| 422 | `rejected`, false, `UnprocessableEntityError` |
| 429 | `rate_limited`, false, `RateLimitError` |
| 429 with `error.details.error_code` `enforced_spend_limit_reached` | `rate_limited`, false |
| 500 | `unreachable`, true, `InternalServerError` |
| 503 | `unreachable`, true |
| 504 | `unreachable`, true |
| 529 | `unreachable`, true |
| transport raises `httpx2.ConnectError` | `unreachable`, true, `APIConnectionError` |
| transport raises `httpx2.ReadTimeout` | `unreachable`, true, `APITimeoutError` |
| 200 with a body that isn't JSON | `unreachable`, true |
| 200 with JSON of the wrong shape (for example `content` is a string) | `unreachable`, true |
| the handler raises a plain `RuntimeError` | `unreachable`, true |

Where the table gives no class name, the test asserts only that `error_class` is a non-empty identifier. A completeness test lists every public exception class the installed `anthropic` exports (subclasses of `anthropic.APIError` found on the package) and fails if `_classify` has no deliberate answer for one built by hand, so a new SDK error type can't slip through to an unintended category.

For every row, with a server error message that contains a marker string and a prompt that contains another marker:

- the raised error is exactly `AIUnavailable`, with `__cause__ is None` and `__context__ is None`;
- the key, the prompt marker and the server-message marker are absent from `str(error)`, `repr(error)`, `error.args`, `vars(error)`, and `"".join(traceback.format_exception(error))`;
- with `caplog` at `DEBUG` on the root logger, no record's formatted text contains the key or either marker.

Plus: `repr()` and `str()` of an `AnthropicClaudeClient` don't contain the key.

**Logging switch.** A subprocess test (in the style of `test_importing_ai_loads_no_http_window_or_higher_layer`) starts Python with `ANTHROPIC_LOG=debug` in its environment, turns the root logger to `DEBUG` with a stream handler, builds the client with a mock transport, sends once successfully and once into a 401, and prints nothing itself. The test asserts that neither the key nor the prompt marker appears in the child's stdout or stderr, and that the child exits 0. A second run with `ANTHROPIC_LOG=info` asserts the same.

**Fake (`tests/test_fake_claude.py`):** it is a `ClaudeClient` (`isinstance`), as is the real one; it records requests in order; it returns queued replies and raises queued failures in order; it returns the default when the queue is empty; it applies the argument checks.

**Guards (`tests/test_ai_imports.py`):** the subprocess import test adds `miles.ai.client`; a new test walks `src/miles` with `imported_names` and asserts that only `miles/ai/client.py` imports `anthropic` (any depth), and that nothing under `src/` imports `httpx2` or `httpx`.

**No network.** No test builds `AnthropicClaudeClient` without `http_client`, except tests that never call `send` (the `repr` and bad-key tests may pass a mock transport anyway). A reviewer can check this by reading the two test modules' one client-building helper.

### Documentation

- `docs/architecture.md`: a "Claude client" subsection after "AI costs" (the interface, the fixed address, explicit key, no retries, 60 seconds, `effort` `low`, what is never sent, the error table, why the original error is dropped, the logging switch, where the fake lives); a line in "Where code goes"; the "Test isolation" paragraph gains the `httpx2` mock-transport rule; the "Local only" decision keeps "MILES makes no outbound network calls" with a note that the client exists but nothing calls it until T8. Hazards gain: thinking effort `low` is unproved until a real call (scope §6.7 item 48), and the SDK's ambient-credential behaviour is pinned by tests that must be re-run when the SDK is upgraded.
- `README.md` "Backend conventions": one bullet (only `miles.ai.client` imports `anthropic`; tests use the fake, or `httpx2` mock transports, never `httpx` ones; never catch or log an SDK exception outside the wrapper). Adjust the "Don't re-lock casually" bullet only if its wording is now wrong.
- `docs/TODO.md`, "Chat core (ML-16)": remove the two entries this task settles ("T4 (#89): decide on a key with surrounding spaces" and "The client task: `CLAUDE_*` variables and stored sign-ins"). Add: the owner-run real call that proves `effort` `low` is accepted (scope §4.6 item 6, due with T8 or later); the proxy question below; the new dependency awaiting the owner's review. Update the "Starlette's test client wants `httpx2`" entry to say `httpx2` is now installed and in the dev group, and the switch is still open.
- `docs/TESTING_AND_EVALUATION.md`: a new dev/test-only section, "Manual Claude Client Testing", in the style of the pricing rows, with shell rows that need no key (for example: the lock holds `anthropic`; a one-line script builds the client with a mock transport under `ANTHROPIC_LOG=debug` and prints nothing sensitive). No row calls Claude.
- PR description: `ASSUMED:` lines from "Design notes", with the new dependency first and marked for review.

### Alternatives rejected

- **Raw HTTP with `httpx2` or `urllib` instead of the SDK.** No new package, and full control over headers. Rejected: the scope and issue choose the official SDK, and the wrapper gets the same control through constructor arguments.
- **`raise ... from None`.** Leaves the SDK error, and so the key, on `__context__`.
- **Returning the SDK's `Message` or accepting its `MessageParam`.** Couples every caller and every fake to the SDK, and lets thinking blocks and SDK reprs leak upward.
- **Leaving `max_retries` at the default and counting retries.** One logical call could be billed three times (scope §4.2 item 4).
- **`thinking: {"type": "disabled"}`.** A 400 on Sonnet 5.5; `effort` is the supported control.
- **Server-side refusal `fallbacks`.** It reruns the request on another model inside one call, on the beta endpoint: a second billed run on a model that isn't in the price table. It also isn't offered for Haiku 5.5.
- **Clearing `ANTHROPIC_*` from `os.environ` at start.** Changes the process for everything else and still wouldn't cover a stored sign-in; explicit constructor arguments do.
- **The async client.** Routes are plain `def`; nothing in v0 awaits.
- **A fake inside `src/`.** The scope says the product has no fake mode (§7.1).
- **Categories as an enum with more values (billing, overloaded).** The scope fixes four; the class name records the detail.

## Acceptance criteria

- [ ] `anthropic` is in `dependencies`, `uv.lock` is updated through `npm run setup`, and the lock diff adds only the SDK and its own dependencies without changing an existing version.
- [ ] `miles.ai.client` exposes the `ClaudeClient` protocol, `Turn`, `Usage`, `Reply`, `AIUnavailable`, `InvalidApiKey` and `AnthropicClaudeClient`; nothing else under `src/` imports `anthropic`, and a test enforces it.
- [ ] Tests run the real SDK class against an `httpx2` mock transport with full, realistic response bodies: a reply starting with a `thinking` block, `stop_reason` `refusal` and `max_tokens`, and every usage field name.
- [ ] With each ambient variable or stored sign-in set (and all together, and as empty strings), the outgoing request carries the MILES key in `x-api-key`, no `authorization` header, and Claude's address.
- [ ] The request body has exactly the allowed fields, `output_config.effort` is `low`, the timeout is 60 seconds, and no failure causes a second request.
- [ ] Every row of the error table maps to the stated category and `may_be_billed`; the completeness test covers every exception class the installed SDK exports.
- [ ] An invented key, a prompt marker and a server-message marker appear in no exception text, `repr`, `args`, traceback or log record, for every row; `__cause__` and `__context__` are `None`.
- [ ] With `ANTHROPIC_LOG=debug` and `info`, a child process that sends through the wrapper prints neither the key nor the prompt.
- [ ] A key with surrounding spaces is stripped; an unusable key raises `InvalidApiKey` without showing it.
- [ ] `tests/fake_claude.py` provides `FakeClaudeClient`, which satisfies the protocol and has its own tests.
- [ ] No test makes a real network request.
- [ ] Tests written and passing; `npm run check` passes locally; CI green (including `uv sync --locked`).
- [ ] Permanent documentation updated: `docs/architecture.md`, `README.md`, `docs/TODO.md`, `docs/TESTING_AND_EVALUATION.md`.
- [ ] The PR description lists the `ASSUMED:` lines, with the new dependency flagged for review.

## Design notes

### Facts checked against the Claude docs (2026-12-17), not memory

- The Python SDK needs Python 3.10 or later and is built on `httpx2`. An `httpx` client or transport passed to it raises `TypeError`. Custom clients should be `anthropic.DefaultHttpxClient(...)`, which accepts `transport=`.
- Credential order: a constructor argument "always overrides everything else"; then `ANTHROPIC_API_KEY` or `ANTHROPIC_AUTH_TOKEN`; then `ANTHROPIC_PROFILE`; then the federation variables; then the active or `default` profile under `$ANTHROPIC_CONFIG_DIR` (`%APPDATA%\Anthropic` on Windows). A profile file can hold a `base_url`. The docs don't say, at header level, whether `ANTHROPIC_AUTH_TOKEN` can add an `Authorization` header beside an explicit key, or whether a profile's `base_url` applies when the key came from the constructor. Test 6 settles both.
- Retries: by default two, on connection errors, timeouts, 408, 409, 429 and 5xx; `max_retries=0` turns them off. Timeout: 10 minutes by default; a float sets it; a timeout raises `APITimeoutError`, a subclass of `APIConnectionError`.
- Errors: `APIError` is the base. `APIStatusError` has `status_code`, `response` and `request_id`; `APIConnectionError` keeps the underlying error on `__cause__`. Status classes: 400 `BadRequestError`, 401 `AuthenticationError`, 403 `PermissionDeniedError`, 404 `NotFoundError`, 409 `ConflictError`, 413 `ContentTooLargeError`, 422 `UnprocessableEntityError`, 429 `RateLimitError`, 504 `GatewayTimeoutError`, 529 `OverloadedError`, other 5xx `InternalServerError`. 402 has no class of its own. Some errors have error-code subclasses (for example `EnforcedSpendLimitReachedError` under `RateLimitError`).
- Logging: `ANTHROPIC_LOG=info` logs a line per request; `debug` also logs request bodies and "can include credentials".
- Response: `stop_reason` is one of `end_turn`, `max_tokens`, `stop_sequence`, `tool_use`, `pause_turn`, `refusal`, `model_context_window_exceeded`, and is never null without streaming. `usage` has `input_tokens`, `output_tokens`, `cache_creation_input_tokens`, `cache_read_input_tokens`, `cache_creation.{ephemeral_5m_input_tokens, ephemeral_1h_input_tokens}` and others; only the first two are always present.
- Haiku 5.5 and Sonnet 5.5: adaptive thinking on by default, `budget_tokens` and non-default sampling parameters are a 400, prefill is a 400, effort levels `low` to `max`.
- The docs don't say whether a failed or timed-out request is billed. The `may_be_billed` column follows the scope's rule (§3.4 step 6): only a rejected key, a rejected request and a rate limit prove nothing was billed.

### Edge cases

- **Refusals and billing.** A refusal is a 200 with usage. Whether it is billed depends on its category; the wrapper passes the usage through as given and T7 counts it, which can only over-count.
- **Unknown stop reasons** pass through untouched. T7 decides what an unlisted one means.
- **The traceback still shows the `send` frame.** A tool that prints local variables would show the message list of the failing call. The wrapper can't prevent that; nothing in MILES prints locals, and the wrapper's own `repr` is fixed text.
- **The SDK client object holds the key** as an attribute. That is unavoidable; the wrapper keeps it in a private attribute and never returns it.
- **Windows.** Tests that pass their own `http_client` close it when done, so no connection pool outlives the test.
- **`npm run setup`** also runs `npm ci` in `frontend/`. That is slow but harmless; it is the only sanctioned way to re-lock.

### Assumptions (pipeline mode)

- ASSUMED: the official `anthropic` SDK counts as part of the approved stack and is added as a runtime dependency (because `CLAUDE.md` approves the Claude API without naming a package; scope §7.3). **Flag for review in the PR.**
- ASSUMED: `httpx2` is also listed in the `dev` group (because tests import it directly for mock transports, and it is already installed through the SDK, so the lock gains no package).
- ASSUMED: the Starlette test client stays on `httpx`; the TODO entry about switching it stays open (because this task's brief doesn't include it and the switch could change every API test).
- ASSUMED: a key with surrounding whitespace is stripped, and a key that is empty or has inner whitespace, control or non-ASCII characters is refused with `InvalidApiKey` (because `docs/TODO.md` asks this task to choose, a pasted space shouldn't cost the owner a debugging session, and an illegal header value could otherwise surface in an HTTP library error that quotes the key).
- ASSUMED: the builder takes the key as a pydantic `SecretStr` (because that is the type `Settings` holds, so T8 passes it straight through and the plain string exists only inside the wrapper).
- ASSUMED: `AIUnavailable` carries `category`, `error_class` and `may_be_billed`, and nothing else (because the issue lists exactly those three).
- ASSUMED: 403 maps to `auth`; 408 and every 5xx map to `unreachable`; every other 4xx, including 402, 404 and 413, maps to `rejected` (because the scope defines only four categories and describes them as "key rejected", "connection, timeout, Claude server error" and "Claude refused the request as invalid").
- ASSUMED: `may_be_billed` is false only for `auth`, `rate_limited` and `rejected`, and true for everything else, including an unparseable 200 and any unexpected exception (because scope §3.4 step 6 names exactly those three as proof of no bill, and the docs don't say more).
- ASSUMED: an unexpected non-SDK exception raised inside the SDK call also becomes `AIUnavailable("unreachable")` (because it may hold the request too, and the service must log a cost for it).
- ASSUMED: caller mistakes (bad roles, a trailing assistant turn, a bad `max_tokens`) raise `ValueError` before anything is sent, not `AIUnavailable` (because they are bugs in MILES, not Claude being unavailable).
- ASSUMED: thinking effort is sent as `output_config: {"effort": "low"}` with no `thinking` field (because `low` is the lowest level both models accept and disabling thinking is refused on Sonnet 5.5).
- ASSUMED: server-side refusal fallbacks are not used, although Claude's guidance suggests them for Sonnet 5.5 (because they rerun the request on another model, which breaks "one billed request per call" and the two-model price table).
- ASSUMED: cache-write tokens with no 5-minute/1-hour breakdown are counted as 1-hour writes (because that is the dearer rate, and spend must never be undercounted).
- ASSUMED: an empty system prompt is left out of the request rather than refused (because the brief doesn't require one and an empty field may be rejected by the API).
- ASSUMED: the wrapper does not check the model against the price table (because `UnknownModel` is listed among the service's failures, which is T7).
- ASSUMED: SDK logging is forced to `WARNING`, so `ANTHROPIC_LOG=info` is ignored as well as `debug` (because the brief says SDK logging stays off, and one rule is simpler to test than two).
- ASSUMED: proxy and certificate variables (`HTTPS_PROXY`, `SSL_CERT_FILE` and similar) are still honoured by the HTTP library (because they are the machine's network set-up, not a credential or an API address, and the issue lists only `ANTHROPIC_*` sources and a stored sign-in). **Flag for review.**
- ASSUMED: `tests/conftest.py` keeps clearing only `MILES_*` and `ANTHROPIC_*` (because the SDK documents no `CLAUDE_*` variable, and the TODO's concern is met by building the client from an explicit key and address).
- ASSUMED: the real client has no `close()` and no connection settings beyond the SDK's defaults (because the issue asks for neither, and T8 can add shutdown handling when it wires the client).
- ASSUMED: the fake applies the real client's argument checks and has no scripting hooks beyond a queue (because later tasks can extend it when they need to, and build-only-what-is-stated applies to test helpers too).

## Open Questions

None blocks the build; each has a working default above.

1. **The new dependency.** `anthropic` (and its seven dependencies) joins the runtime. Confirm it counts as inside the approved stack.
2. **Proxies.** Should MILES ignore `HTTPS_PROXY` and similar variables for Claude calls? Today's plan honours them. Ignoring them is one constructor argument, but would break a machine that needs a proxy.
3. **A badly formed key.** The plan refuses it when the client is built and leaves it to T8 to decide what the owner sees (most likely the same as "no key", with a clearer message). Say if it should stop MILES from starting instead.
4. **Is `low` effort good enough for chat answers?** Only a real call shows it; it is an owner-run row once T8 lands (scope §4.6 item 6).
