# Wire the AI service into the app (#93, epic #17 task T8)

Base: `origin/main` at `213dd07` (2026-12-19). Scope: `plan/epics/issue-17-miles-chat-core/scope.md` §2.2, §3.1 "Wiring", §3.5 "Status for the UI", §3.9, §6.6 item 34.

## Problem statement

`miles.ai` can check the budget, log a call and talk to Claude, but nothing in the running app builds it. No route can reach the AI service, no test can start an app with a fake Claude client, and the budget the owner will see in Chat has no route. T13 (#98), T14 (#99) and T16 all wait on this.

This task connects the pieces: at startup the app sweeps cut-off calls, builds one AI service and puts it on `app.state`. It adds the dependency routes use to reach it, the test seam for a fake client, and `GET /api/ai/budget`.

**It is also the task that makes real spending possible.** Until now nothing in the product built the real Claude client. After it, a key in `.env` produces a live client behind `AIService.call`. See "Risks for the criticality rating".

## Requirements

### Functional

1. **Startup.** In the `create_app` lifespan, after the engine is created, in this order: run `sweep_started_calls(engine)`, build one `AIService`, put it on `app.state.ai_service`. An error in either step stops startup and the engine is still disposed.
2. **Which client.** `create_app` gains one optional keyword argument, `claude_client`.
   - Given: that client is used, whatever the key setting says.
   - Left out, key set: the real `AnthropicClaudeClient` is built from `settings.anthropic_api_key`.
   - Left out, no key (unset or blank): no client is built. `AIService.call` raises `NoApiKey`.
   - Left out, key malformed (`InvalidApiKey`): no client is built, the app starts, and it behaves as "no key".
   - Left out, the real client can't be built for any other reason: startup stops with an error that holds only the original error's class name.
3. **Dependency.** `get_ai_service` and `AIServiceDep` in `src/miles/api/deps.py`, following `EngineDep`.
4. **Ready or not.** `AIService.has_client` (read-only `bool`) says whether a client exists. No route or test reads a private attribute to find out.
5. **Budget route.** `GET /api/ai/budget` returns the budget status: `month`, `spend_nzd`, `cap_nzd`, `percent_used`, `state`, `hard_stop`. It is a pure read and can never cause a Claude call.
6. **Errors.** The MILES error body from `src/miles/api/errors.py` stays the only shape. Add one helper, `not_found(detail)`, with code `not_found` and status 404. No second shape, no new exception handler. `GET /api/health` answers exactly as before.
7. **Test fixtures.** Shared fixtures for a fake client, an app built with it and a started test client.
8. **Follow-ups named for T8 in `docs/TODO.md`** are settled or left as the table in "TODO entries" says. This includes a test that pins the OpenTelemetry constructor setting and holding the `httpcore2` logger at `WARNING`.
9. **Docs.** README "Backend conventions", `docs/architecture.md`, `docs/setup/claude-api-key.md` and `docs/TODO.md` describe the wiring, the budget route and the first non-health route.

### Non-functional

- **Money.** No code path added here calls `AIService.call` or `ClaudeClient.send`. The budget route's module imports neither `miles.ai.service` nor `miles.ai.client`. Building the real client sends nothing.
- **Secrets.** No response body, log line, error or `repr` holds the key. No response holds any setting value except the two the budget status exists to show (the cap and the hard-stop flag). No route returns `Settings`.
- **Tests never spend.** No test uses a real key or the network, and none can pick up a key from the owner's `.env` or environment (see "Test safety").
- **Import rules.** `tests/test_api_imports.py` and `tests/test_ai_imports.py` pass unchanged. `miles.api` imports only `miles.config`, `miles.db`, `miles.ai` and itself.
- **Small footprint next to sibling tasks.** #86 (PR #126) edits `src/miles/api/app.py` and `tests/conftest.py`; #98 edits `src/miles/ai/conversation.py`. See "Working beside #86 and #98".
- **Manual effort (hard rule 7).** No manual step is added. There is no UI change, so nothing to make keyboard-first or to register with #49. The owner sets the key once in `.env`, as today.
- **No new dependency, setting, table or migration.** `uv.lock` and `.env.example` don't change. `uv` runs only through `npm run <script>`. `.claude/` isn't touched.
- **Performance.** The budget route runs one `SUM` over the month's rows. Startup adds one `UPDATE` and, with a key, one object construction.

## Proposed implementation

### Files

| File | Change |
|---|---|
| `src/miles/ai/service.py` | Add `build_ai_service(settings, engine, client=None) -> AIService`, `ClientBuildFailed` and the `AIService.has_client` property. Add all three names to `__all__`. |
| `src/miles/ai/client.py` | Add `"httpcore2"` to `_SDK_LOGGERS` and name it in the module docstring. Nothing else. |
| `src/miles/api/app.py` | New keyword argument, two lifespan lines, one docstring paragraph, two imports. See "Working beside #86 and #98" for exactly where. |
| `src/miles/api/deps.py` | `get_ai_service` and `AIServiceDep`, placed after `SettingsDep`. |
| `src/miles/api/ai.py` (new) | `router = APIRouter(prefix="/ai")`, `BudgetResponse`, `GET /budget`. |
| `src/miles/api/router.py` | Register `ai.router`. |
| `src/miles/api/errors.py` | `NOT_FOUND = "not_found"` and `not_found(detail: str) -> JSONResponse`, built on `error_response`. |
| `src/miles/api/__init__.py` | Not edited (#86 edits its docstring; the README carries the conventions). |
| `tests/conftest.py` | Three fixtures appended at the end of the file: `fake_claude`, `ai_app`, `ai_client`. One import (`from fake_claude import FakeClaudeClient`). Nothing existing is changed. |
| `tests/test_api_ai.py` (new) | Wiring, dependency, budget route and "no paid call" tests. A new file, so `tests/test_api_app.py` (which #86 rewrites) isn't touched. |
| `tests/test_ai_service.py` | Tests for `build_ai_service`, `ClientBuildFailed` and `has_client`. |
| `tests/test_ai_client.py` | The OpenTelemetry pin and the `httpcore2` logger test. |
| `tests/test_api_errors.py` | `not_found` test. |
| `tests/test_isolation.py` | Add an invented `MILES_ANTHROPIC_API_KEY` to `_OUTER_VARIABLES` and one test that the shared `client` fixture's app has no Claude client. |
| `tests/test_cli.py` | The child process that runs a real `miles serve` gets `MILES_ANTHROPIC_API_KEY=""` in its environment, plus one test. See "Test safety". |
| `README.md`, `docs/architecture.md`, `docs/setup/claude-api-key.md`, `docs/TODO.md` | See "Docs". |

Not touched: `src/miles/ai/conversation.py`, `src/miles/ai/budget.py`, `src/miles/cli.py`, `src/miles/server.py`, `tests/test_api_app.py`, `tests/test_api_imports.py`, `tests/fake_claude.py`, the frontend, migrations.

### `miles.ai.service`

```python
class ClientBuildFailed(Exception):
    """The real Claude client couldn't be built. Holds only an error class name."""

def build_ai_service(
    settings: Settings, engine: Engine, client: ClaudeClient | None = None
) -> AIService:
    """The one AI service of an app or a script.

    With ``client`` given, it is used. Otherwise the real client is built when a
    usable key is set, and none when the key is unset, blank or malformed.
    """
```

- No `client` and `settings.anthropic_api_key is None`: `AIService(settings, engine, None)`.
- No `client` and a key: `AnthropicClaudeClient(settings.anthropic_api_key)`. The key is passed as the `SecretStr`; this function never calls `get_secret_value()`.
- `InvalidApiKey`: caught, no client.
- Any other exception from the constructor: replaced by `ClientBuildFailed(type(error).__name__)`, raised **after** the `except` block, as the client wrapper does, so the SDK's error isn't kept on `__context__`. Message: `the Claude client could not be built (<ClassName>)`.
- `has_client` is `self._client is not None`.

It lives in `miles.ai`, not in `app.py`, because the choice needs no HTTP, a later non-HTTP caller (#18) needs the same rule, and it keeps the edit to `app.py` to two lines.

Rejected:
- **Putting the client on `app.state` too.** Routes must never call `send` themselves (README "Calling Claude"); one object on the state leaves one way in.
- **A fake mode or setting.** Scope §5 forbids it. The keyword argument is the only seam, and a test proves nothing under `src/` passes it.
- **Stopping the start on a malformed key.** A typing mistake in one chat setting would then block all of MILES. Scope §4.3 item 6 says a missing key never stops the start.
- **Swallowing every build error as "no key".** A real fault (for example an unusable proxy variable) would look like a missing key with nothing to show why.
- **Adding `close()` to the client.** The process ends right after the lifespan; nothing needs it yet.

### `src/miles/api/app.py`

```python
def create_app(
    settings: Settings,
    *,
    ui_dir: Path | None = None,
    claude_client: ClaudeClient | None = None,
) -> FastAPI:
    ...
        engine = create_db_engine(settings)
        app.state.engine = engine
        try:
            sweep_started_calls(engine)
            app.state.ai_service = build_ai_service(settings, engine, claude_client)
            yield
        finally:
            engine.dispose()
```

Both new lines sit inside the existing `try`, so a failure disposes the engine (Windows can't delete an open database file). Building the app still creates nothing: the client is built at start, not in `create_app` itself. `server.build_server` keeps calling `create_app(settings)`.

### `src/miles/api/ai.py`

```python
router = APIRouter(prefix="/ai")

class BudgetResponse(BaseModel):
    month: str            # "2026-12"
    spend_nzd: str        # "12.345678"
    cap_nzd: str          # "30"
    percent_used: int     # rounded down, can pass 100
    state: Literal["normal", "warning", "degraded", "stopped"]
    hard_stop: bool

@router.get("/budget")
def get_budget(settings: SettingsDep, engine: EngineDep) -> BudgetResponse: ...
```

- Plain `def`, no `/api` in its path, registered only in `router.py`.
- It calls `miles.ai.budget.budget_status(settings, engine)` and copies the six fields. It takes `EngineDep` and not `SessionDep` because `budget_status` opens its own short session. It does **not** take `AIServiceDep`.
- Money is sent as a string in plain fixed-point form, written with `format(value, "f")`. `str()` won't do: `Decimal("0e-6")` prints as `0E-6`, and a cap typed as `1e2` prints as `1E+2`. Spend always has six places (`0.000000`); the cap is as configured (`30`, `100`).
- The field names are `BudgetStatus`'s own, so T14's chat status can embed the same model.
- No error of its own. A database error is an unhandled 500, as for health.

Rejected: JSON numbers for money (floats lose exactness, and the UI only displays them); rounding to cents in the backend (the UI decides how to show an estimate); a `Cache-Control` header (nothing asked for it).

### `src/miles/api/deps.py`

```python
def get_ai_service(request: Request) -> AIService:
    """Return the app's one AI service, built when the app started."""
    return request.app.state.ai_service

AIServiceDep = Annotated[AIService, Depends(get_ai_service)]
```

Nothing in this task's routes uses it; T14 does. It is tested with a throwaway router, as `SettingsDep` is. Side effect to note in the PR: importing `miles.api` now imports `miles.ai.client`, and so `anthropic`, at import time.

### Working beside #86 and #98

- **`conversation.py` isn't opened.** No caller of `AIService.call` is added here.
- **`app.py`, four places only:** (1) two imports, `from miles.ai.client import ClaudeClient` and `from miles.ai.service import build_ai_service, sweep_started_calls`, between `from miles import __version__` and `from miles.api import ui`; (2) the signature; (3) one docstring paragraph about `claude_client` placed directly after the `ui_dir` paragraph; (4) the two lifespan lines. Don't touch the last docstring paragraph, the `FastAPI(...)` call, or anything below it: #86 adds its constant above `create_app`, a sentence to the last paragraph and `add_middleware` below the `FastAPI(...)` call. At most the signature line may conflict with #86's constant; keep both.
- **`conftest.py`, append only.** #86 adds `BASE_URL` near the top and changes the `client` fixture's body.
- **The one thing that can't be kept apart:** once #86 is on `main`, every `TestClient` needs `base_url=BASE_URL` or it gets 400. Whichever of the two PRs merges second adds it to `ai_client` and to each `TestClient(...)` in `tests/test_api_ai.py`, `tests/test_isolation.py` and the new test in `tests/test_cli.py` if it uses one. The failure is loud (every request 400). So: update this branch from `main` and run `npm run check` immediately before merging, and say so in the PR description. If #86 has already merged when Execute starts, use `BASE_URL` from the start.
- `docs/TODO.md` and `README.md` are edited by both siblings. Edit only the entries and bullets named below.

### Tests

All in-process, with the `settings` fixture or an explicit `Settings(...)`, a `FakeClaudeClient` or a stand-in class, and invented keys of the form `sk-ant-invented-...`.

`tests/test_api_ai.py`, startup and wiring:

1. Order: migrate, engine, sweep, build (spies on the names in `miles.api.app`).
2. A row inserted as `started` on a migrated database before the app starts is `unknown` afterwards with its cost unchanged; an `ok` row is untouched.
3. Building the app (not starting it) creates nothing and builds no client.
4. No key: the app starts, `app.state.ai_service.has_client` is false, and a call through the service raises `NoApiKey` and writes no row. Run with `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN` and `ANTHROPIC_BASE_URL` set to invented values, and with `miles.ai.service.AnthropicClaudeClient` and `anthropic.Anthropic` both patched to fail if constructed. Neither is.
5. A whitespace-only `MILES_ANTHROPIC_API_KEY`: the same.
6. A malformed key: the app starts, `has_client` is false, and the key appears in no captured log or output.
7. A key and no `claude_client`: the stand-in for `AnthropicClaudeClient` is built exactly once, receives the `SecretStr`, and is the client the service holds. The real SDK class is never constructed in this file.
8. A key and a fake: the fake is used and the stand-in is never built.
9. The stand-in raising `RuntimeError("<marker>")`: startup stops with `ClientBuildFailed`, whose text has the class name and not the marker, `__cause__` and `__context__` are `None`, `app.state` has no `ai_service`, and the database file can be deleted afterwards.
10. `AIServiceDep` gives `app.state.ai_service`; two apps have two services.
11. Nothing under `src/` passes `claude_client` (AST scan with the helpers in `conftest.py`), and `server.build_server`'s app has no fake.
12. With the shared `app` and `client` fixtures, the service has no client; with `ai_app` and `ai_client` it is the `FakeClaudeClient`. None is ever an `AnthropicClaudeClient`.

`tests/test_api_ai.py`, budget route:

13. With synthetic `ai_call` rows and a patched clock: the six fields, at 0 spend (`"0.000000"`, `normal`), 79%, 80% (`warning`), 100% (`degraded`), 100% with the hard stop on (`stopped`, `hard_stop: true`) and over the cap (`percent_used` above 100). The body has exactly those six keys.
14. A cap given as `Decimal("1e2")` is sent as `"100"`.
15. **Never a paid call.** In every state, with a fake client and again with a client whose `send` fails the test: after `GET /api/ai/budget` the fake recorded no request and the number of `ai_call` rows is unchanged. With no key the route answers the same.
16. `imported_names(src/miles/api/ai.py)` holds no `miles.ai.service` and no `miles.ai.client` name.
17. `POST /api/ai/budget` is 405 and writes nothing.
18. **No setting leaks.** With settings holding an invented key, a distinctive rate (`1.2345`), port and paths: the bodies of `GET /api/ai/budget`, `GET /api/health`, an unknown `/api` path and the 405 contain none of them. The cap and the hard-stop flag are the stated exception.
19. `GET /api/health` answers exactly as before, with and without a fake client.

Other files:

20. `tests/test_ai_service.py`: `build_ai_service` in each of its five cases without the app; `has_client` both ways; `ClientBuildFailed` shows only a class name.
21. `tests/test_ai_client.py`, **OpenTelemetry pin**: with `anthropic.Anthropic` replaced by a recorder, `AnthropicClaudeClient` passes `open_telemetry={"traces": False, "propagation": False}`. A second test builds the real client on a mock transport with the `TELEMETRY` variables set and checks the SDK's public `open_telemetry` reading has `propagation` false. Execute confirms by hand that removing the constructor argument makes the first test fail, and says so in the PR.
22. `tests/test_ai_client.py`, **`httpcore2`**: with the root logger at `DEBUG` and `ANTHROPIC_LOG=debug`, after building a client the effective level of `httpcore2.http11` and `httpcore2.connection` is `WARNING` or above.
23. `tests/test_api_errors.py`: `not_found("...")` is 404 with exactly `{"detail": ..., "code": "not_found"}`.
24. `tests/test_isolation.py`: with `MILES_ANTHROPIC_API_KEY` set in the outer shell, the `client` fixture's app has no client.
25. `tests/test_cli.py`: see below.

### Test safety

What already holds: the autouse fixture clears every `MILES_*` and `ANTHROPIC_*` variable and disables the `.env` lookup, so the `settings` fixture never has a key and the shared `app` and `client` fixtures never build a client.

What this task adds:

- **A found gap.** `tests/test_cli.py` starts a real `miles serve` in a child process, outside the autouse isolation. It passes three `MILES_*` variables, and its own comment says the environment wins over the repo root's `.env`. So in the main checkout the child reads the owner's `.env`, and after this task it would build a real client from the owner's real key. It would send nothing, but a test would be holding the key. Fix: add `"MILES_ANTHROPIC_API_KEY": ""` to that child's environment (blank means no key, and the environment beats `.env`), with a comment. Test: the child's `setup` code points `miles.config.default_env_file` at a temporary `.env` holding an invented key and patches `miles.ai.service.AnthropicClaudeClient` to write a marker file when built; the marker file must not exist after the run.
- No new test starts a child process except that one. No new test calls `load_settings` with a path.
- API tests never construct the real SDK client; they patch the name `build_ai_service` uses. The client-level tests keep using `anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(...))`.
- Tests 4, 12 and 24 are the standing guards.
- This doesn't depend on the network guard in PR #215. If that lands first, it is a second layer.
- Manual rows for `/verify` run in the worktree, which has no `.env`, with `MILES_DB_PATH` and `MILES_PRIVATE_DIR` set to a temporary place, and with either no key or an invented one. No row may need a real key.

### Docs

- **README "Backend conventions".** *API* bullet: the start order (migrate, engine, sweep, AI service), `app.state.ai_service`, `AIServiceDep`, and that `claude_client` is a test seam with no product switch. A new *AI budget route* bullet: `GET /api/ai/budget`, its six fields, money as fixed-point strings, the first route after health, and that it never calls Claude. *API errors*: `not_found`. *API tests*: `fake_claude`, `ai_app`, `ai_client`. *Calling Claude*: routes reach the service through `AIServiceDep`.
- **`docs/architecture.md`.** The start line in "Components"; "API routes" (two routes now); "Test isolation" (new fixtures, the `miles serve` child); "Claude client" (`httpcore2` held, no `close()` by decision); "AI service" (who builds it, `build_ai_service`, the malformed-key rule, replacing both "T8" sentences); "Design decisions → Local only" (a key now builds a live client at start; nothing calls the service until #98); "Hazards": a new entry that a key in `.env` makes every merged caller spend real money.
- **`docs/setup/claude-api-key.md`.** Status line: the key now builds the client at start, and nothing sends until chat lands. One line: a key with spaces or odd characters is treated as no key.
- **`docs/TODO.md`.** As the next section says.
- **`docs/TESTING_AND_EVALUATION.md`.** The Summarize stage adds the manual rows. Candidates are in "Design notes".

## TODO entries that name T8 or #93

From `docs/TODO.md` on `main`, "Chat core (ML-16)".

| Entry | Outcome | Why |
|---|---|---|
| **Pin the OpenTelemetry constructor setting in T8 (#93)** | **Settled.** Test 21. Remove the entry. | The entry asks for exactly this test. |
| **T8: check the `httpcore2` logger with a real transport** | **Settled another way.** `httpcore2` joins `_SDK_LOGGERS` and test 22 pins it. Remove the entry; extend the entry "Importing `miles.ai.client` changes global loggers" to name `httpcore2`. | A real transport means a real network call, which no test may make. Holding the logger at `WARNING` makes what it would log at `DEBUG` irrelevant. Say plainly in the PR that it was not observed on a real connection. |
| **T8: decide what a malformed key shows** | **Settled:** the same as no key; the app starts. Remove the entry and add "Owner to decide: should a malformed key get its own wording in Chat?" for T14 (#99) and T20. | This task has no screen to word it on. Stopping the start is worse for the owner, and no client is the safe side for money. |
| **T8 (#93): rate its criticality afresh** | **Settled by this plan's risk section plus the Summarize stage's rating.** Remove the entry once the PR summary records the rating. | The rating belongs to Summarize; this plan supplies the facts. |
| ...its three points: **two processes pass the same budget check**, **the lock wait has no timeout**, **a paid reply is lost if the final update fails** | **All three left.** Their own entries and the architecture hazard stay unchanged. | No code path here calls the service, so none can occur through this task. Each needs an owner decision or a design change in `miles.ai.service`, which belongs with the first caller (#98, #99) or the first scheduled run (#18). They are weighed below. |
| **Owner to make one real Claude call once T8 lands** | **Left, and now possible.** Reword to say #93 has landed, that no route sends yet, and that T18 writes the owner-run rows. | Only the owner's key can prove it, and the pipeline must never hold that key. |

Not named for T8 but touched by it:

- **"`anthropic.Anthropic(...)` is built outside the guarded block"**: left open for `send`-time construction, but the startup path is made safe by `ClientBuildFailed`. Add that sentence to the entry.
- **"Remove a stray `import pytest`" in `tests/test_api_imports.py`** and **"Close the two unclosed test clients"**: left. Neither file needs opening here, and #86 edits the first.

New entries to add: the malformed-key wording question; "owner to set a spend limit in the Claude Console, the only hard limit while `MILES_AI_HARD_STOP` is off"; "owner to confirm money is sent as strings by `GET /api/ai/budget`"; "an unexpected client build error stops the start, showing only a class name".

## Risks for the criticality rating

Stated plainly so the rating can be made afresh against HIGH. The owner decided on 2026-12-19 that there is no hard limit by default (`MILES_AI_HARD_STOP=false`).

**What changes.** Before: nothing in the product could build the real client, so no key could be spent however the code was called from the app. After: starting MILES with `MILES_ANTHROPIC_API_KEY` set builds a live client inside the app's one `AIService`.

**Code paths that could cause a paid call after this task:**

| Path | Reachable after this task? |
|---|---|
| `AnthropicClaudeClient.send` | Called only by `AIService._call_locked`. |
| `AIService.call` | **No caller under `src/`.** Checked on `main` at `213dd07`: `miles.ai.conversation` has only reading and deleting. #98 adds the first caller and #99 the first route to it. |
| `GET /api/health`, the UI route | No. They don't take the service. |
| `GET /api/ai/budget` | **No, by construction.** Its module imports only `miles.ai.budget`, it doesn't take `AIServiceDep`, and tests 15 and 16 pin both. |
| Startup (sweep, build) | No. The sweep is one `UPDATE`. Building the SDK client opens no connection. |
| A script written by hand that calls `AIService.call` with real settings | Yes, as before this task. `build_ai_service` makes it one line shorter. |
| Tests, CI, `/verify` | No. See "Test safety". |

So merging this task alone spends nothing. What it does is remove the last barrier: from here on, every merged caller of `AIService.call` spends the owner's money as soon as a key is set.

**What limits spending once a caller exists, by default:**

- The NZ$30 cap is not a limit. At 100% MILES becomes `degraded`: Haiku only, 1,000 output tokens, smaller inputs, and scheduled non-essential calls refused. Owner calls and scheduled essential calls go on with no ceiling.
- One call at a time, one request per call, a 60-second timeout, no retries. This bounds the rate, not the total.
- One call's worst case is about 4 US cents on Sonnet and 0.2 on Haiku at today's size limits, more with a very long outline, which has no limit (already in `docs/TODO.md`).
- Nothing counts or slows repeated calls. A caller bug that loops would spend until the process stops or the Claude account runs out of credit. The only hard limits are `MILES_AI_HARD_STOP=true` and whatever limit the owner sets in the Claude Console.

**Known weaknesses, weighed:**

- **Two MILES processes can pass the same budget check**, and one's startup sweep can mark the other's running call `unknown` until it finishes. With the hard stop off the check stops nothing anyway. With it on, the overshoot is one call per extra process. `miles` and `miles serve` bind the port before opening the database, so a second copy on the same port can't start; a second port or a script can.
- **The wait for the AI lock has no timeout.** No request can wait on it after this task, because no route calls the service. The startup sweep takes the lock, but in a fresh process nothing holds it.
- **A paid reply is lost if the final row update fails.** The money is spent, the row keeps its worst-case cost and stays `started`, and the next start marks it `unknown`. Spend is not undercounted; the answer is gone. Not reachable until a caller exists.
- **Prices are a table in code**, and the worst-case estimate is not a true upper bound. Both can undercount spend (architecture "Hazards").
- **Thinking effort `low` is unproved** against the real API. If it's refused, every call fails as `rejected` at no cost.
- **The key is now held by a long-lived object** (the SDK client inside the service on `app.state`), as well as in `Settings`. Its `repr` hides it and no route returns either.
- **Proxy and certificate variables, and other headers in `ANTHROPIC_CUSTOM_HEADERS`, are honoured** by the real client (an open owner decision). They can't change the key or the address.

**Undoing it.** Reverting the PR returns MILES to building no client. There is no migration and no stored-data change apart from the sweep relabelling `started` rows as `unknown`, which is what the design intends.

**Recommendation to the rater.** At least MED on the money floor. It meets HIGH if the rubric counts "turns on real spending with no default hard limit" on its own. If it is rated below HIGH because no caller exists yet, the summary must say that the same question passes unchanged to #98 and #99, where the first paid path is added.

## Acceptance criteria

- [ ] `GET /api/ai/budget` returns `month`, `spend_nzd`, `cap_nzd`, `percent_used`, `state` and `hard_stop` for synthetic rows, in each of the four states.
- [ ] `GET /api/ai/budget` never causes a Claude call or an `ai_call` row (tests 15 to 17).
- [ ] With no key the app starts, no client object exists, and with `ANTHROPIC_API_KEY` set in the environment neither the wrapper nor the SDK client is ever constructed.
- [ ] With a key and no `claude_client`, the real client class is built once from the key. With a `claude_client`, it is used instead.
- [ ] A malformed key starts the app with no client and shows the key nowhere. Any other build failure stops the start showing only a class name.
- [ ] A row left `started` before startup is `unknown` afterwards.
- [ ] `AIServiceDep` gives routes the app's one service; nothing under `src/` passes `claude_client`.
- [ ] No response body contains a setting value other than the cap and hard-stop flag in the budget status. `Settings` is reached only through `SettingsDep`; no route returns it or a secret.
- [ ] `GET /api/health` is unchanged, including its 503.
- [ ] `not_found` gives the MILES error body; there is still one error shape.
- [ ] The OpenTelemetry constructor setting and the `httpcore2` logger level are each pinned by a test that fails when the setting is removed.
- [ ] No test uses a real key or the network; the `miles serve` child process can't read a key from `.env` (test 25); the isolation guards pass.
- [ ] `tests/test_api_imports.py` and `tests/test_ai_imports.py` pass unchanged.
- [ ] `src/miles/ai/conversation.py` is unchanged. In `app.py` and `conftest.py` only the edits listed above are made.
- [ ] `uv.lock`, `.env.example` and `.claude/` are unchanged.
- [ ] Tests written and passing; `npm run check` green locally; CI green.
- [ ] The branch was updated from `main` and re-checked immediately before merging (the `BASE_URL` point).
- [ ] Permanent documentation updated: `README.md`, `docs/architecture.md`, `docs/setup/claude-api-key.md`, `docs/TODO.md` (entries above removed, reworded or added).
- [ ] The PR summary records a fresh criticality rating using "Risks for the criticality rating".

## Design notes

**Budget response, invented values:**

```json
{
  "month": "2026-12",
  "spend_nzd": "24.150000",
  "cap_nzd": "30",
  "percent_used": 80,
  "state": "warning",
  "hard_stop": false
}
```

**Startup, in order:** `migrate_to_head` → `create_db_engine` → `sweep_started_calls` → `build_ai_service` → serve → `engine.dispose()`.

**Which client:**

| `claude_client` | Key | Result |
|---|---|---|
| given | any | that client |
| left out | usable | real client |
| left out | unset or blank | none (`NoApiKey` on a call) |
| left out | malformed | none (`NoApiKey` on a call) |
| left out | usable, but building fails | startup stops, `ClientBuildFailed` |

**Edge cases:**

- Two apps in one process (tests) share the process-wide AI lock but have separate services and engines.
- The sweep at one app's start can relabel a `started` row that another process on the same database is still working on; that process's final update then corrects it. Existing hazard, unchanged.
- A month with no rows gives spend `"0.000000"` and `normal`.
- `percent_used` can pass 100, as `budget_status` already returns it.
- The budget route reads the clock on each request, so it rolls over at local midnight on the 1st with no restart.
- `claude_client` given and a malformed key: the fake is used and the key is never looked at.

**Candidate manual rows** (worktree, temporary database, no real key):

1. `miles serve` with no key: it starts, and `/api/ai/budget` shows this month, `0.000000`, the cap and `normal`.
2. With made-up `ai_call` rows at 80% and 100%: `warning`, then `degraded`; with `MILES_AI_HARD_STOP=true`, `stopped`.
3. With an invented key: it starts and the budget answers. Nothing is sent, because nothing calls the service.
4. With a key containing a space: it starts, and no output shows the key.
5. With a row left `started` in the database: after a start it is `unknown`.
6. `/api/health` answers as before.

## Open Questions

None blocks the build. Pipeline mode: each was settled as an assumption.

- ASSUMED: the keyword argument is named `claude_client` and takes a `ClaudeClient` (because the issue asks for one optional argument that passes a fake Claude client).
- ASSUMED: one object, `app.state.ai_service`, is the "AI objects" on the state; the client isn't there separately (because routes must never call `send` themselves).
- ASSUMED: `AIService` gains a read-only `has_client` (because "no client object exists" must be checkable without reading a private attribute, and T14's status needs the same fact).
- ASSUMED: the choice of client lives in `miles.ai.service.build_ai_service` (because it needs no HTTP and keeps the edit to `app.py` small beside #86).
- ASSUMED: a malformed key is treated as no key and the app starts (because scope §4.3 says a missing key never stops the start, and no client is the safe side for money).
- ASSUMED: any other failure to build the real client stops the start with only a class name (because silently showing "no key" would hide a real fault, and the SDK's own error text must not be printed).
- ASSUMED: the budget route lives in a new `src/miles/api/ai.py` with the prefix `/ai` (because routers are one per feature and the path is `/api/ai/budget`).
- ASSUMED: the budget route takes `SettingsDep` and `EngineDep`, not the AI service (because `budget_status` needs only those, and it keeps the route unable to call Claude).
- ASSUMED: money is sent as fixed-point strings, spend with six places (because floats aren't exact and `str()` of a `Decimal` can give an exponent).
- ASSUMED: the response uses `BudgetStatus`'s field names unchanged (because the issue lists the same six facts and T14 embeds the same status).
- ASSUMED: "no response body contains any setting value" excepts the cap and the hard-stop flag in the budget status (because the same issue requires the route to return them).
- ASSUMED: only `not_found` is added to `errors.py`; the AI failure codes are left to T14 (because the issue says to add only what's missing and names this helper, and the budget route raises no error of its own).
- ASSUMED: no `close()` is added to the client and nothing is closed at shutdown (because the process ends right after, and `docs/architecture.md` leaves it to T8 "if it needs it").
- ASSUMED: `httpcore2` is held at `WARNING` instead of being checked on a real transport (because no test may use the network).
- ASSUMED: the OpenTelemetry setting is pinned mainly by checking the constructor argument (because without an OpenTelemetry SDK installed, removing it changes no request).
- ASSUMED: the `miles serve` child process in `tests/test_cli.py` gets a blank key (because it is the one test path that reads the repo root's `.env`).
- ASSUMED: new API tests go in a new `tests/test_api_ai.py` and new fixtures are appended to `conftest.py` (because #86 rewrites `tests/test_api_app.py` and the top of `conftest.py`).
- ASSUMED: `src/miles/api/__init__.py`'s docstring isn't updated (because #86 edits it, and the README holds the conventions).
- ASSUMED: the owner's first real call stays an owner step written up by T18 (because the pipeline must never hold a real key).
- ASSUMED: the three weaknesses in the criticality entry are left as they are (because no code path here reaches them, and each needs an owner decision).
- ASSUMED: the plan doesn't set the criticality; it recommends at least MED and gives the case for HIGH (because the rating belongs to the Summarize stage).
