# PR #152: the `anthropic` SDK and the Claude client wrapper

Issue #89, task T4 of epic #17 (MILES v0 chat core). Plan: `plan/issue-89-claude-client.md`. Branch: `feat/issue-89-claude-client` at `9166b5c`. Review: approved in round 1. CI: backend and frontend green. Team: solo.

## 1. Criticality
Criticality: med

- Technical risk: med. The PR adds a new third-party runtime dependency (the `anthropic` SDK and seven packages it pulls in) and the one module that will hold the Claude key and make paid calls. Its risks are a key leaking (to logs, an error message, or another address) and hidden spend (retries). Both are pinned by tests that run the real SDK against a fake in-process server (§4.2, §4.3). Nothing calls the client yet: no setting is read, no route uses it, and no request can leave the machine until T8 wires it in. A mistake here therefore can't expose the key or spend money today, and reverting the PR would put everything right. Two acceptance criteria (the lock adds only the SDK's packages; the permanent docs are updated) have no automated test.
- Design decisions: med. The owner sees nothing yet. But this PR fixes several defaults the chat will run on: Claude thinks at the lowest effort level, a failed call is never retried, a call gives up after 60 seconds, and every failure is reduced to one of four kinds (§3.1 to §3.3). They will shape chat answers and failures once T7 and T8 land. The chat itself first works end to end in T8, which is where a high design review belongs.
- Considered higher: high (a solo project's stand-in for critical), because this code handles a credential and sets up paid AI calls. It didn't apply. Nothing builds or calls the client in the running app, so no key can reach a log, another host or a bill from this PR alone, and no data is stored. The tests pin the risky behaviour against the installed SDK version. The flagged assumptions (the new dependency, proxies, `ANTHROPIC_CUSTOM_HEADERS`) are listed in §5 for the owner to confirm, and they become live risks only in T8, which should be rated on them.
- Criteria resting only on testing-table rows: 2

## 2. What was built vs. planned

Everything in the plan was built in the planned files: the dependency, `src/miles/ai/client.py`, the test fake `tests/fake_claude.py`, and four test modules. The permanent doc edits listed in the plan were deferred to Finish & Cleanup; they are drafted in §6.

The executor found three things in the installed SDK (2.22.0) that the plan didn't expect, and handled each with a public constructor argument rather than SDK internals. All three are `ASSUMED:` lines in the PR description:

- **The SDK sends a key as `Authorization: Bearer <key>`, not `x-api-key`.** The plan's test requires `x-api-key` and no `authorization` header. The client now sets the headers itself: the key goes in `X-Api-Key`, and `Authorization` and `anthropic-beta` are always removed.
- **`ANTHROPIC_CUSTOM_HEADERS`** (not listed in the plan) is read by the SDK and could have replaced the key or added a bearer or beta header. The client's own headers now win over it, and a test case pins that. Other headers named in that variable are still sent (see §5, item 3).
- **OpenTelemetry.** The SDK can put prompts and replies on trace spans and add a trace header when `ANTHROPIC_OPEN_TELEMETRY_*` variables are set. The client turns both off.

The SDK also gives 402 its own class (`PaymentRequiredError`) and exports about 50 error classes, several of them aliases. A completeness test lists every one with its deliberate category.

## 3. Design decisions

None that users experience yet: nothing calls the client. The three below are defaults the owner will feel once the chat is wired (T7, T8), so they're listed here, largest first.

### 3.1 How hard Claude thinks before it answers

**Problem.** Both models MILES uses (Haiku 5.5 and Sonnet 5.5) think before answering by default. Thinking costs output tokens and counts towards the reply's length limit. Turning it off entirely is refused by Sonnet 5.5.

**What changes.** Every call asks for the lowest effort level both models accept (`low`). No other thinking setting is sent. If thinking uses up the whole length limit, the reply comes back with no text and a "max tokens" stop reason, and the client returns an empty string rather than failing. T7 decides what the owner sees then.

**Who chose.** The planner, as an `ASSUMED:` (checked against the Claude docs on 2026-12-17). Whether `low` is accepted by the real API, and whether its answers are good enough for chat, is unproved until the owner makes a real call once T8 lands (scope §4.6 item 6). That is drafted as a TODO in §6.3.

**Component.** The AI chat is core, but this is a default inside it that can be changed with one constant.

### 3.2 One request per call, and 60 seconds at most

**Before.** The SDK on its own retries a failed request twice and waits up to 10 minutes. One message from the owner could be billed three times.

**After.** The client sends exactly one request per call and gives up after 60 seconds. A rate limit, a server error, a timeout or a lost connection each produce one request and then a failure. T7 decides whether to offer a retry. The planner rejected leaving retries on and counting them, because "one billed request per call" (scope §4.2 item 4) is simpler to guarantee and test.

### 3.3 Four kinds of failure

Anything that goes wrong inside a call reaches the rest of MILES as one error type, `AIUnavailable`. It holds only three things: a kind (`auth`, `rate_limited`, `unreachable` or `rejected`), the SDK error's class name (for example `RateLimitError`), and whether the call may have been billed. It never holds a message from the SDK or the server. The mapping, chosen by the planner within the four kinds the scope defines:

| What happened | Kind | May have been billed |
|---|---|---|
| Key refused (401) or forbidden (403) | `auth` | no |
| Rate limited (429, including spend-limit errors) | `rate_limited` | no |
| No connection, a timeout, 408, any 5xx (including "overloaded"), a reply the SDK can't read, or any unexpected error | `unreachable` | yes |
| Any other 4xx (400, 402, 404, 409, 413, 422 and so on) | `rejected` | no |

"May have been billed" is false only where the scope says a failure proves nothing was charged; everything else is treated as possibly charged, so spend is never undercounted. Caller mistakes (an empty message list, a conversation that ends with an assistant turn, a non-positive length limit) are MILES bugs, so they raise `ValueError` before anything is sent rather than looking like "Claude is unavailable".

## 4. Technical notes

### 4.1 The boundary

`miles.ai.client` is the only file in MILES that imports `anthropic`, and a guard test enforces it. Callers hand it the model name, a system prompt, a list of turns (role and text) and a length limit, and get back plain frozen dataclasses: the reply text, the stop reason as the API's own string, and five token counts named exactly as `miles.ai.pricing.cost` takes them. No SDK object crosses the boundary, so later tasks and their tests never depend on the SDK. The reply text is the `text` blocks joined in order; thinking blocks and any other kind are dropped. Cache writes the API reports without a 5-minute/1-hour breakdown are counted as 1-hour writes, the dearer rate. MILES sends no caching instructions, so all cache counts are normally 0.

The module imports nothing from MILES, so the `miles.ai` layering rule still holds. It uses the synchronous SDK client because routes are plain `def`.

### 4.2 Keeping the key MILES's own, and only on its way to Claude

**Problem.** The SDK looks for credentials and an address in many places besides the constructor: `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN`, `ANTHROPIC_BASE_URL`, a stored sign-in or profile under its config folder, federation variables, and (found during build) `ANTHROPIC_CUSTOM_HEADERS`. If any of these changed the request, the owner's key could be sent to another address, or another credential could be billed.

**What the client does.** It is built only from a key passed in (as a pydantic `SecretStr`, the type `Settings` holds) and Claude's fixed address, `https://api.anthropic.com`, and sets the key header itself. A parametrised test sets each of those sources in turn, then all together, then all as empty strings, and checks that the outgoing request still has the MILES key in `x-api-key`, no `authorization` header and Claude's address. The key is stripped of surrounding whitespace; a key that is then empty, or has inner whitespace, control or non-ASCII characters, is refused when the client is built with `InvalidApiKey`, whose message never contains the key. The client's `repr` is fixed text.

**Not closed, flagged:** proxy and certificate variables (`HTTPS_PROXY`, `SSL_CERT_FILE` and similar) are still honoured, because they are the machine's network set-up (§5, item 2).

### 4.3 Keeping the key and prompts out of errors and logs

- **Errors.** SDK errors carry the request, including its headers and so the key. `raise ... from None` would hide the original from a printed traceback but still keep it on `__context__`. So the client builds the `AIUnavailable` inside the `except` block and raises it after the block ends, which leaves both `__cause__` and `__context__` empty. A parametrised test runs 20 failure cases (every status in §3.3, a refused connection, a timeout, a 200 that isn't JSON, a 200 of the wrong shape, an unexpected exception) and checks the key, a prompt marker and a server-message marker are absent from the error's text, `repr`, `args`, attributes, full traceback and every log record at `DEBUG`.
- **Logging.** With `ANTHROPIC_LOG=debug`, the SDK logs request bodies (and, per its docs, possibly credentials). The client holds the SDK's `anthropic` and `httpx2` loggers at `WARNING`, on import and whenever a client is built, without touching the environment or patching SDK internals. A subprocess test with `ANTHROPIC_LOG` at `debug` and at `info`, and the root logger at `DEBUG`, checks that neither the key nor the prompt appears in the child's output. A manual check during this summary confirmed the contrast: the bare SDK under the same settings prints the prompt; through the wrapper it doesn't (testing row 8).

### 4.4 The test fake

`tests/fake_claude.py` provides `FakeClaudeClient` for later tasks. It satisfies the same protocol as the real client, records every request in order, returns queued replies or raises queued `AIUnavailable` failures, and returns a fixed "ok" reply when nothing is queued. It applies the real client's argument checks (shared through one function in `miles.ai.client`), so a later test can't pass with a conversation the real client would refuse. It lives under `tests/` because the scope says the product has no fake mode.

### 4.5 Tests never reach the network

Every test that sends through the real SDK class passes it an `httpx2` mock transport, with response bodies written out in the full shape of the API reference. The SDK is built on `httpx2`, not `httpx`, so `httpx2` is also listed in the dev group (it adds no package to the lock).

### 4.6 Risks and gotchas, in terms of what the owner would experience

- **An SDK upgrade could reopen a credential path.** The ambient-credential and header behaviour is specific to SDK 2.22.0 (the bearer header and `ANTHROPIC_CUSTOM_HEADERS` both surprised the plan). The tests would catch a regression, but only if they're run after the upgrade. Otherwise the owner's key could go somewhere other than Claude. Drafted as a hazard in §6.1.
- **`low` effort is unproved.** If the API refuses it, every chat call would fail as `rejected` once T8 lands, and the owner would see "Claude is unavailable" until the constant is changed.
- **`ANTHROPIC_CUSTOM_HEADERS` can still change non-credential headers** such as `anthropic-version` or `Host` (reviewer note 1). The key and the TLS destination don't change, so the key still goes only to Claude, but a stray value in that variable could make calls fail.
- **`ANTHROPIC_LOG` adds a root log handler.** When it is set, the SDK calls `logging.basicConfig` on import, adding a stderr handler to the root logger (reviewer note 2). Nothing sensitive is logged through it, but MILES's own log output could change format or double up.
- **The `httpcore2` logger isn't held at `WARNING`** and is untested (reviewer note 3). The mock transport used in tests bypasses it, so a real transport in T8 could log connection-level detail under a `DEBUG` root logger. It logs connection events, not bodies, but T8 should check.
- **Two tests build a real client without closing it** (reviewer note 4). They never send, so no connection is opened; at worst a resource warning.
- **A traceback still shows the `send` frame**, so a tool that prints local variables would show the failing call's messages. Nothing in MILES does that.

## 5. Check before merging

1. **The new dependency (flagged by the planner).** `anthropic 2.22.0` and seven packages it needs (`docstring-parser`, `httpcore2`, `httpx2`, `httpx2-jsfetch`, `jiter`, `sniffio`, `truststore`) join the runtime. No existing locked version changed. `CLAUDE.md` approves the Claude API but names no package, so confirm the official SDK counts as inside the approved stack.
2. **Proxies (flagged by the planner).** Should MILES ignore `HTTPS_PROXY`, `SSL_CERT_FILE` and similar for Claude calls? Today they're honoured. Ignoring them is one constructor argument, but would break a machine that needs a proxy.
3. **`ANTHROPIC_CUSTOM_HEADERS` (executor, reviewer note 1).** Credential and beta headers from it are blocked; other headers it names are still sent. Confirm, or ask for the variable to be ignored entirely.
4. **The key now travels in `x-api-key`**, not the SDK's default bearer header. It is the API's documented key header, and a test asserts it, but no real call has confirmed it yet. Drafted as part of the owner-run real-call TODO.
5. **A badly formed key** is refused when the client is built. T8 decides what the owner sees then (most likely the same as "no key", with a clearer message). Say if it should stop MILES from starting instead.

## 6. Proposed doc changes

Drafted here; applied by Finish & Cleanup.

### 6.1 `docs/architecture.md`

**New subsection after "AI costs":**

> ### Claude client
>
> `miles.ai.client` is the only code that talks to Claude and the only importer of `anthropic` (`tests/test_ai_imports.py` enforces both, and that nothing under `src/` imports `httpx` or `httpx2`). Callers pass a model name, a system prompt, a list of `Turn`s (role and text) and `max_tokens` to `send`, and get a `Reply`: the text of the `text` blocks joined in order (thinking blocks dropped; none gives `""`), the API's stop reason string, and a `Usage` with the five counts `miles.ai.pricing.cost` takes. No SDK object crosses the boundary. The `ClaudeClient` protocol is what later code depends on; `AnthropicClaudeClient` is the real one.
>
> - **Built from an explicit key and a fixed address.** The key is a `SecretStr` passed in; the address is `https://api.anthropic.com`. The client sets `X-Api-Key` itself and removes `Authorization` and `anthropic-beta`, so `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN`, `ANTHROPIC_BASE_URL`, stored sign-ins and profiles, the federation variables and `ANTHROPIC_CUSTOM_HEADERS` can't change the credential or the address. Other headers named in `ANTHROPIC_CUSTOM_HEADERS`, and proxy and certificate variables, are still honoured. OpenTelemetry tracing and propagation are off. Surrounding whitespace is stripped from the key; an empty key or one with inner whitespace, control or non-ASCII characters raises `InvalidApiKey`, which never shows it.
> - **One request per call.** No retries, a 60-second timeout.
> - **What is sent.** Exactly `model`, `max_tokens`, `messages`, `system` (left out when empty) and `output_config: {"effort": "low"}`. Never `thinking`, sampling parameters, tools, streaming, metadata, fallbacks, `cache_control` or a beta header. A conversation must start and end with a user turn and use only `user` and `assistant`; anything else, or a non-positive `max_tokens`, raises `ValueError` before sending.
> - **One typed failure.** Anything raised inside the SDK call becomes `AIUnavailable` with only `category` (`auth` for 401 and 403; `rate_limited` for 429; `unreachable` for connection errors, timeouts, 408, 5xx, unreadable replies and unexpected errors; `rejected` for every other 4xx), `error_class` (the SDK class name) and `may_be_billed` (false only for `auth`, `rate_limited` and `rejected`). It is raised after the `except` block, not `from None`, so the SDK error, which holds the request headers and so the key, isn't kept on `__context__`. Never catch or log an SDK exception outside the wrapper.
> - **Cache writes** the API reports without a 5-minute/1-hour breakdown are counted as 1-hour writes, so spend is never undercounted.
> - **SDK logging stays off.** The `anthropic` and `httpx2` loggers are held at `WARNING` on import and on every build, so `ANTHROPIC_LOG=debug` or `info` logs nothing. The wrapper logs nothing itself.
> - **The fake.** Tests use `FakeClaudeClient` from `tests/fake_claude.py`: it records requests, returns or raises queued items in order, returns a default "ok" reply when the queue is empty, and applies the real argument checks (`check_request`).

**"Where code goes" table, new row after the service-package row:**

> | Calls to Claude | only through `miles.ai.client`; tests use `tests/fake_claude.py` |

**"Test isolation", append:**

> Tests that use the real Claude client pass it `anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(...))`, never an `httpx` transport (the SDK refuses it) and never no transport, so no test reaches the network. Other tests use `FakeClaudeClient`.

**"Design decisions", "Local only" bullet: replace the last sentence with:**

> MILES makes no outbound network calls of its own at runtime. `miles.ai.client` can call Claude, but nothing calls it until the chat is wired in (T8 of epic #17).

**"Hazards", add:**

> - **Thinking effort `low` is unproved.** Every Claude call sends `output_config: {"effort": "low"}`, checked against the docs but not yet against the real API (scope §6.7 item 48). If the API refuses it, every call fails as `rejected`.
> - **Re-run the Claude client tests after any `anthropic` upgrade.** Which environment variables, stored sign-ins and headers the SDK consults is pinned by `tests/test_ai_client.py` and `tests/test_ai_client_secrets.py` against SDK 2.22.0. A new SDK version could add a source that changes the key or the address. The completeness test also fails if the SDK exports a new error class.

### 6.2 `README.md`, "Backend conventions"

Add after the "API" bullet:

> - **Calling Claude.** Only `miles.ai.client` imports `anthropic` (a test enforces it). Everything else uses the `ClaudeClient` protocol and catches only `AIUnavailable`; never catch, log or show an SDK exception outside the wrapper, because it carries the key. Tests use `FakeClaudeClient` from `tests/fake_claude.py`, or the real client with an `httpx2` mock transport, never an `httpx` one. Details: "Claude client" in [`docs/architecture.md`](docs/architecture.md#claude-client).

The "Don't re-lock casually" bullet's wording still holds; no change.

### 6.3 `docs/TODO.md`

**Remove** from "Chat core (ML-16)": "T4 (#89): decide on a key with surrounding spaces" and "The client task: `CLAUDE_*` variables and stored sign-ins" (both settled here).

**Replace** the "Starlette's test client wants `httpx2`" entry with:

> - **Starlette's test client wants `httpx2`.** Tests print a deprecation warning about `httpx`. `httpx2` is now installed and in the dev group (PR #152); switching the test client to it is still open. (From PR #79.)

**Add** to "Chat core (ML-16)":

> - **Owner to make one real Claude call once T8 lands** to prove `output_config.effort` `low` is accepted, that the key in `x-api-key` works, and that `low` answers are good enough for chat (scope §4.6 item 6, §6.7 item 48). (From PR #152.)
> - **Owner to confirm the `anthropic` dependency.** `anthropic 2.22.0` and seven packages it needs were added as runtime dependencies on the reading that `CLAUDE.md`'s "Claude API" covers the official SDK. (From PR #152.)
> - **Owner to decide: proxies and `ANTHROPIC_CUSTOM_HEADERS` for Claude calls.** Proxy and certificate variables are honoured. `ANTHROPIC_CUSTOM_HEADERS` can't set the key, `Authorization` or `anthropic-beta`, but can still set other headers such as `anthropic-version` or `Host` (the key and TLS destination don't change). Ignoring either is one constructor argument in `miles.ai.client`. (From PR #152 and its review.)
> - **T8: check the `httpcore2` logger** with a real transport. `miles.ai.client` holds `anthropic` and `httpx2` at `WARNING` but not `httpcore2`, and the mock transport in tests never reaches it. (From PR #152's review.)
> - **`ANTHROPIC_LOG` adds a root log handler.** When it's set, the SDK calls `logging.basicConfig` on import, adding a stderr handler to the root logger. Nothing sensitive goes through it, but MILES's own log output could double up. Decide when MILES sets up its own logging. (From PR #152's review.)
> - **T8: decide what a malformed key shows.** `InvalidApiKey` is raised when the client is built; the owner should probably see the same as "no key", with a clearer message. (From PR #152.)
> - **Close the two unclosed test clients.** Two tests in the Claude client test modules build a real client with a mock transport and never close it. Harmless (they never send); tidy when next touched. (From PR #152's review.)

### 6.4 `docs/TESTING_AND_EVALUATION.md`

**Contents:** add `18. [Manual Claude Client Testing (dev/test-only)](#18-manual-claude-client-testing-devtest-only)`.

**New section 18,** at the end, containing the setup below and the table in §7. Section 17's existing rows stay; its last row ("The AI package adds no dependency") already allows a branch that means to add one, so no change.

No new `Local verification setup` lines are needed: these rows need neither the app nor a Claude key.

## 7. Manual testing for this branch

Covers `miles.ai.client` (issue #89). No row calls Claude or needs a key: each send goes to a fake Claude inside the same Python process. Run everything in Git Bash from the worktree root. First create the probe script once:

```bash
mkdir -p "$TEMP/miles-issue89" && cat > "$TEMP/miles-issue89/probe.py" <<'EOF'
# Sends one message through the real client to a fake Claude inside this
# process (an httpx2 mock transport), so nothing leaves the machine.
# Usage: python probe.py ok|401|429|500|connect [root-debug]
import logging
import sys

if sys.argv[2:] == ["root-debug"]:
    logging.basicConfig(level=logging.DEBUG)

import anthropic
import httpx2
from pydantic import SecretStr

from miles.ai.client import AIUnavailable, AnthropicClaudeClient, Turn

KEY = "sk-ant-invented-miles-000"
MODE = sys.argv[1]
calls = []


def handler(request):
    calls.append(request)
    if MODE == "connect":
        raise httpx2.ConnectError("refused")
    if MODE != "ok":
        error = {"type": "error", "request_id": "req_test",
                 "error": {"type": "api_error", "message": "SERVER-MARKER"}}
        return httpx2.Response(int(MODE), json=error)
    return httpx2.Response(200, json={
        "id": "msg_test", "type": "message", "role": "assistant",
        "model": "claude-haiku-5-5", "stop_reason": "end_turn",
        "stop_sequence": None,
        "content": [{"type": "thinking", "thinking": "", "signature": "s"},
                    {"type": "text", "text": "Hello from the fake."}],
        "usage": {"input_tokens": 12, "output_tokens": 7}})


client = AnthropicClaudeClient(
    SecretStr(KEY),
    http_client=anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(handler)),
)
try:
    reply = client.send(model="claude-haiku-5-5", system="",
                        messages=[Turn("user", "PROMPT-MARKER")], max_tokens=64)
    print(f"reply: {reply.text!r} {reply.stop_reason} in={reply.usage.input_tokens} out={reply.usage.output_tokens}")
except AIUnavailable as error:
    print(f"failure: {error} billed={error.may_be_billed}")
request = calls[0]
print(f"requests: {len(calls)}")
print(f"url: {request.url}")
print(f"x-api-key is the MILES key: {request.headers.get('x-api-key') == KEY}")
print(f"authorization header: {'authorization' in request.headers}")
EOF
```

`uv run` may print a warning about `VIRTUAL_ENV` first if another environment is active; ignore it.

| Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|
| The SDK is locked at the planned version | `grep -A1 '^name = "anthropic"$' uv.lock` | Two lines: `name = "anthropic"` then `version = "2.22.0"` | cli | ✅ auto: two lines, `name = "anthropic"` then `version = "2.22.0"` |
| The lock only adds the SDK and its own packages, changing no existing version | `git fetch -q origin; git diff origin/main...HEAD -- uv.lock \| grep -E '^\+name = ' \| sed 's/+name = //' \| tr '\n' ' '; echo; git diff origin/main...HEAD -- uv.lock \| grep -cE '^-[^-]'` (before merge) | First line exactly `"anthropic" "docstring-parser" "httpcore2" "httpx2" "httpx2-jsfetch" "jiter" "sniffio" "truststore"`, second line `0` (no removed lines) | cli | ✅ auto: exactly the 8 expected names, then `0` |
| A reply comes back as plain text, without the thinking block, sent to Claude's address with the MILES key | `uv run python "$TEMP/miles-issue89/probe.py" ok` | Exactly five lines: `reply: 'Hello from the fake.' end_turn in=12 out=7`, `requests: 1`, `url: https://api.anthropic.com/v1/messages`, `x-api-key is the MILES key: True`, `authorization header: False` | cli | ✅ auto: the five expected lines exactly |
| Other Anthropic variables don't change the key, address or auth header | `ANTHROPIC_API_KEY=sk-ant-invented-other-111 ANTHROPIC_AUTH_TOKEN=invented-token ANTHROPIC_BASE_URL=http://127.0.0.1:9 uv run python "$TEMP/miles-issue89/probe.py" ok` | The same five lines as the row above: URL `https://api.anthropic.com/v1/messages`, `x-api-key is the MILES key: True`, `authorization header: False` | cli | ✅ auto: same five lines; URL api.anthropic.com, key True, authorization False |
| A rate limit is one request, not billed, with no server text | `uv run python "$TEMP/miles-issue89/probe.py" 429` | First two lines: `failure: Claude is unavailable (rate_limited: RateLimitError) billed=False` and `requests: 1`. `SERVER-MARKER` appears nowhere | cli | ✅ auto: `failure: ... (rate_limited: RateLimitError) billed=False`, `requests: 1`, SERVER-MARKER count 0 |
| A server error is one request and may be billed | `uv run python "$TEMP/miles-issue89/probe.py" 500` | First two lines: `failure: Claude is unavailable (unreachable: InternalServerError) billed=True` and `requests: 1` | cli | ✅ auto: `failure: ... (unreachable: InternalServerError) billed=True`, `requests: 1` |
| A lost connection is one request, not retried | `uv run python "$TEMP/miles-issue89/probe.py" connect` | First two lines: `failure: Claude is unavailable (unreachable: APIConnectionError) billed=True` and `requests: 1` | cli | ✅ auto: `failure: ... (unreachable: APIConnectionError) billed=True`, `requests: 1` |
| `ANTHROPIC_LOG=debug` logs no key, prompt or server text, even with the root logger at DEBUG | `ANTHROPIC_LOG=debug uv run python "$TEMP/miles-issue89/probe.py" 401 root-debug > "$TEMP/miles-issue89/debug.txt" 2>&1; grep -c 'auth: AuthenticationError' "$TEMP/miles-issue89/debug.txt"; grep -cE 'sk-ant-invented-miles-000\|PROMPT-MARKER\|SERVER-MARKER' "$TEMP/miles-issue89/debug.txt"` | Two lines: `1` (the call ran and failed as `auth`), then `0` (no key or marker anywhere in the output) | cli | ✅ auto: `1` then `0` |
| A key with an inner space is refused without being shown | `uv run python -c "from pydantic import SecretStr; from miles.ai.client import AnthropicClaudeClient; AnthropicClaudeClient(SecretStr('sk-ant invented'))" 2>&1 \| tail -1` | `miles.ai.client.InvalidApiKey: the Claude API key is empty or contains spaces, control characters or non-ASCII characters` | cli | ✅ auto: exact InvalidApiKey line, key not shown |
| The guard catches another module importing the SDK | Create `src/miles/_tmp.py` containing `import anthropic`, run `uv run pytest -q tests/test_ai_imports.py`, then delete the file | `1 failed`, and the failure is `test_only_the_client_imports_anthropic`, naming `miles/_tmp.py`. After deleting the file, `git status --short` shows nothing new | cli | ✅ auto: `1 failed, 22 passed`, failure test_only_the_client_imports_anthropic naming miles/_tmp.py; status clean after delete |

### Verification run
- Commit: e6dba62 · Date: 2026-12-17 · Result: PASS
- ✅ 10 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Ready to merge?

Yes, once the owner has read §5. Items 1 to 3 are the owner's confirmations that the plan and the PR flagged (the new dependency, proxies, `ANTHROPIC_CUSTOM_HEADERS`); none blocks this task, because nothing calls the client until T8, and each is drafted as a TODO so it isn't lost. No further code changes are suggested for this branch. The reviewer's four non-blocking notes are carried into §6.3 rather than fixed here, because each is either an owner decision or belongs to T8, when a real transport is wired in.
