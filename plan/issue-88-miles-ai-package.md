# The `miles.ai` package, its import rule, and the price table (T3 of epic #17)

Issue: #88. Epic scope: `plan/epics/issue-17-miles-chat-core/scope.md` (§2.2, §2.4, §3.1, §3.4, §4.2, §6.3, §6.7). Branch: `feat/issue-88-miles-ai-package`. Base: `main`.

## Problem statement

Epic #17 (MILES v0 chat core) needs a place for logic that is neither storage nor HTTP: the Claude client, cost tracking, budget, conversation and ask services. Today the enforced import rules leave no such place. `miles.api` may import only `miles.config` and `miles.db`, so a route can't reach a service package, and putting the logic in `miles.api` would tie it to HTTP, which later callers without a window or a request (the phone API, the always-on box, scheduled runs) can't use.

This task creates that layer, `miles.ai`, with a rule enforced by a test, and states the pattern in the docs so that parallel epics (#3, #5) copy it and don't invent their own. It also builds the layer's first module, `miles.ai.pricing`: the price table and the two cost functions every later AI task depends on (the client in T4, the call log in T5, the budget in T6).

It matters for the #1 goal indirectly: MILES's AI has a monthly cap in NZ dollars, and the cap only works if every call's cost is computed correctly and never undercounted.

## Requirements

### Functional

1. A new package `src/miles/ai/` exists with `__init__.py` (a docstring stating the rule in requirement 2, and nothing built at import time) and `pricing.py`.
2. Import rule for `miles.ai`: from MILES it may import only `miles.config`, `miles.db` and `miles.ai` itself. It never imports `fastapi`, `starlette`, `miles.api`, `miles.cli`, `miles.server`, `miles.desktop` or `webview`. Bare `import miles` and `miles.__version__` are not allowed either.
3. A new guard test, `tests/test_ai_imports.py`, enforces requirement 2 in the style of `tests/test_db_imports.py`: a static scan of every import at any depth (including inside functions and relative imports), plus a subprocess check that importing `miles.ai` and `miles.ai.pricing` loads none of the forbidden modules.
4. The guard is proved to work inside the test suite: a temporary module with each kind of forbidden import is reported, and a module with only allowed imports is not.
5. `tests/test_api_imports.py`: the allowed list gains `miles.ai`. Nothing else about `miles.api`'s rule changes. `miles.db`'s rule doesn't change.
6. `README.md` "API" bullet is rewritten to state the general pattern (a service layer between `miles.db` and `miles.api`), with `miles.ai` as its first member. `docs/architecture.md` ("Dependency rule" and "Where code goes") is updated to match.
7. `miles.ai.pricing` holds a price table keyed by model ID with exactly two entries, `claude-haiku-5-5` and `claude-sonnet-5-5`. Each entry has: input and output prices in US dollars per million tokens; for Haiku, a second pair of prices for prompts over 100,000 tokens; a cache-read multiplier; cache-write multipliers for 5 minutes and 1 hour. The module also holds the date the prices were taken.
8. A cost function takes the model ID, five token counts (uncached input, 5-minute cache write, 1-hour cache write, cache read, output) and an NZD-per-USD rate. It computes exactly in decimal and returns USD micros and NZD micros (millionths of a dollar, as integers), each rounded up.
9. A worst-case cost function takes the model ID, the number of characters sent, the output limit and the rate. It counts one input token per three characters, rounded up, plus the full output limit, and prices that with the cost function.
10. An unknown model ID raises `UnknownModel` from both functions. It is never priced as free.

### Non-functional

1. **Exactness.** No float is used anywhere in a price or a cost. Results don't depend on the ambient decimal context.
2. **Over-counting is the safe direction.** Every rounding is upward.
3. **Purity.** `miles.ai.pricing` imports only the standard library. It doesn't read `Settings`; the rate is a parameter. It has no I/O and no global state that changes.
4. **No new dependency.** `pyproject.toml` and `uv.lock` are unchanged. The Claude SDK is not imported (that is T4).
5. **Privacy (hard rule 1).** Tests use invented values only. Nothing is read from `private/` or `.env`.
6. **Manual steps (hard rule 7).** This task adds no step the owner does by hand and no UI, so there is nothing to make keyboard-first. It adds no setting.
7. **Security and accessibility.** Not applicable: no input from outside the process, no network, no UI.

## Proposed implementation

### Files

| File | Change |
|---|---|
| `src/miles/ai/__init__.py` | New. Docstring only: what the package is for and its import rule. No re-exports yet, so later tasks import from the submodule (`miles.ai.pricing`). |
| `src/miles/ai/pricing.py` | New. Price table, `Cost`, `UnknownModel`, `cost`, `worst_case_cost`. |
| `tests/test_ai_imports.py` | New. The guard. |
| `tests/test_ai_pricing.py` | New. Table and cost tests. |
| `tests/conftest.py` | `imported_names` gains an optional root argument (default `SRC`), so the guard can scan a temporary tree. Existing callers are unaffected. |
| `tests/test_api_imports.py` | `"miles.ai"` added to the allowed tuple. Rename `test_api_imports_only_config_and_db_from_miles` to say what it now checks. |
| `README.md` | "API" bullet rewritten (see "Documentation text"). |
| `docs/architecture.md` | Dependency chain, table row for `miles.ai`, one "Where code goes" row. |
| `docs/TESTING_AND_EVALUATION.md` | New section 17 with two short rows (see "Manual check"), and its contents entry. |

Not touched: `miles.db`, `miles.api` source, `miles.config`, `.env.example`, `pyproject.toml`, `uv.lock`, `tests/test_db_imports.py`, anything under `.claude/`.

### The guard test (`tests/test_ai_imports.py`)

Three parts:

1. **Static scan of the real package.** For every `*.py` under `src/miles/ai/`, take `imported_names(path)` and report any name that isn't allowed. A name is allowed when:
   - its first part is not `miles`, and it is not `fastapi`, `starlette` or `webview` or a submodule of one of them; or
   - it is `miles.config`, `miles.db` or `miles.ai`, or starts with one of those plus a dot.

   So `miles`, `miles.__version__`, `miles.api...`, `miles.cli`, `miles.server`, `miles.desktop` and `miles.extract` are all offenders, because the rule is an allow-list for MILES names and a deny-list for the three outside packages. The test asserts the package has files (as the existing guards do) and that the offender list is empty.

2. **Proof that the scan catches offences.** Put the scan in one helper that takes the package folder and the source root. A parametrised test writes a single temporary module to `tmp_path / "miles" / "ai" / "_tmp.py"` and runs the helper on that tree. Cases, each expected to be reported:
   - `import fastapi`, `from fastapi import APIRouter`, `import starlette.requests`, `import webview`
   - `import miles.api`, `from miles.api import deps`, `from miles import api`, `from miles import cli`, `import miles.server`, `from miles.desktop import run`
   - relative forms: `from .. import api`, `from ..api import deps`
   - inside a function: `def f():` followed by an indented `import fastapi`
   - `import miles`, `from miles import __version__`

   One more case with only allowed imports (`from miles.config import Settings`, `from miles.db import MilesModel`, `from miles.ai import pricing`, `from . import pricing`, `from decimal import Decimal`) is expected to report nothing.

   The temporary module lives in `tmp_path`, never in the real `src/`: a file left behind there after a crash would break `tests/test_no_toplevel_webview.py` and could be committed. This is why `imported_names` needs the root argument; it resolves relative imports from the path below the root.

3. **Runtime check in a subprocess**, as `test_importing_db_loads_no_higher_layer` does: run `import miles.ai, miles.ai.pricing`, then assert that no loaded module is, or is under, `fastapi`, `starlette`, `miles.api`, `miles.cli`, `miles.server`, `miles.desktop` or `webview`. This catches an import the static scan can't see (for example through `importlib`).

### `miles.ai.pricing`

Shapes are in "Design notes". The approach:

- Prices are `Decimal` values built from strings. A price in US dollars per million tokens is the same number as micro-dollars per token, so the exact cost in USD micros is the plain sum of `tokens × price` over the five kinds. No division is needed.
- The tier is chosen once per call from the prompt length, which is the sum of the four input-side counts (uncached input, both cache writes, cache read). Over 100,000 selects the higher pair for the whole request, output included. Exactly 100,000 is the lower tier.
- Cache prices are the selected tier's input price times the multiplier.
- NZD micros are the exact USD figure times the rate, then rounded up. USD micros are the exact USD figure rounded up. NZD is not computed from the already-rounded USD figure.
- Arithmetic runs in a local decimal context with enough precision that nothing is rounded before the final step (token counts, prices and a rate with a few decimal places need far fewer than 60 digits). Rounding up is `ROUND_CEILING` to a whole number, then `int`.
- `worst_case_cost` turns characters into tokens with integer arithmetic (`-(-chars // 3)`), then calls `cost` with those as uncached input tokens, zero for the three cache counts, and the output limit as output tokens. The tier rule therefore applies to the estimate too.

### Alternatives rejected

- **Putting the logic in `miles.api`.** No rule change, but it couples AI code to HTTP. Rejected by the epic scope (§3.1).
- **A generic, parametrised guard over a list of service packages.** Would save the next epic a file, but it is an abstraction nobody has asked for (hard rule 3), and the issue asks for a test "in the style of `tests/test_db_imports.py`". The docs tell the next epic to copy the file.
- **Writing the temporary module into the real `src/miles/ai/`.** Simplest reading of the acceptance criterion, but unsafe (see above). The manual row in `docs/TESTING_AND_EVALUATION.md` covers the real-tree case by hand.
- **Monkeypatching `conftest.SRC`** instead of adding an argument. Works, but hides the dependency and breaks if another module has already copied the value.
- **Float arithmetic, or integers in a smaller unit.** Floats can't represent 0.1. Integer nano-dollars would work for today's prices but not for an arbitrary rate; `Decimal` handles both.
- **Storing the three cache prices as dollar amounts per tier.** The issue asks for multipliers, and multipliers keep Haiku's two tiers consistent by construction.
- **A separate `miles.ai.errors` module for `UnknownModel`.** Nothing else needs it yet. See the assumptions.

## Acceptance criteria

- [ ] `src/miles/ai/__init__.py` and `src/miles/ai/pricing.py` exist; `import miles.ai.pricing` works.
- [ ] `tests/test_ai_imports.py` passes on the real package, and its parametrised cases show that each forbidden import (top level, inside a function, relative, bare `import miles`) is reported when added to a temporary `miles/ai` module, and that allowed imports are not.
- [ ] The subprocess check shows that importing `miles.ai` and `miles.ai.pricing` loads none of the seven forbidden modules.
- [ ] `tests/test_api_imports.py` allows `miles.ai`, and still rejects every other MILES name it rejected before.
- [ ] The price table has exactly the two model IDs, and its figures equal the table in "Design notes".
- [ ] Cost tests cover: Haiku's lower tier, Haiku's higher tier, the boundary at exactly 100,000 and at 100,001, the tier being chosen by the sum of all four input-side counts, each of the five token kinds on its own for both models, all five together, rounding up of a fractional micro in USD and in NZD, NZD computed from the exact USD figure, zero tokens giving zero, and `UnknownModel` from both functions.
- [ ] Worst-case tests cover: rounding characters up to tokens (0, 1, 3 and 4 characters), the output limit counted in full, and an estimate that crosses into Haiku's higher tier.
- [ ] Invalid input (a negative count, a rate of zero or less, a rate that isn't a `Decimal`) raises `ValueError` or `TypeError` as in "Design notes".
- [ ] A cost computed under a deliberately tiny ambient decimal precision equals the normal result.
- [ ] `miles.ai.pricing` imports only the standard library; `pyproject.toml` and `uv.lock` are unchanged.
- [ ] `README.md` "API" bullet states the service-layer pattern; `docs/architecture.md` shows `miles.ai` in the dependency rule and in "Where code goes"; `docs/TESTING_AND_EVALUATION.md` has the new section.
- [ ] Tests written and passing; `npm run check` passes locally; CI green.
- [ ] The PR description says where the prices came from and on what date, and whether the executor could re-check them (see "Price check").

## Design notes

### Price table

Checked on 2026-12-17 against `https://platform.claude.com/docs/en/about-claude/pricing` (the Claude API's first-party rates). They agree with scope §2.4. US dollars per million tokens.

| Model ID | Prompt length | Input | Output | Cache read | 5-minute cache write | 1-hour cache write |
|---|---|---|---|---|---|---|
| `claude-haiku-5-5` | up to 100,000 tokens | 0.10 | 0.50 | 0.1x input (0.01) | 1.25x input (0.125) | 2x input (0.20) |
| `claude-haiku-5-5` | over 100,000 tokens | 0.50 | 2.50 | 0.1x input (0.05) | 1.25x input (0.625) | 2x input (1.00) |
| `claude-sonnet-5-5` | any | 2.00 | 10.00 | 0.05x input (0.10) | 1.25x input (2.50) | 2x input (4.00) |

Points that are easy to get wrong:

- **Sonnet's cache-read multiplier is 0.05, not 0.1.** Scope §2.4 lists "0.10" for Sonnet, which is the dollar price per million tokens. Haiku's "0.1x" is a multiplier.
- **Haiku's tier is per request and covers everything in it.** The price page says a request's prompt length counts all of its input tokens, including cache reads and cache writes, and a request over the threshold pays the higher prices for input, output and cache alike.
- "Over 100,000" is strict. A prompt of exactly 100,000 tokens pays the lower prices.
- The 1.1x data-residency multiplier and the batch discount don't apply: MILES sends neither `inference_geo` nor batches. Neither is modelled.

### Shapes

Names are a guide; the behaviour is the requirement.

```text
PRICES_AS_OF: date                     # 2026-12-17, or the executor's re-check date
LONG_PROMPT_THRESHOLD_TOKENS = 100_000

Rates          (frozen dataclass)  input_usd_per_mtok: Decimal, output_usd_per_mtok: Decimal
ModelPrice     (frozen dataclass)  base: Rates
                                   long_prompt: Rates | None      # Haiku only
                                   cache_read_multiplier: Decimal
                                   cache_write_5m_multiplier: Decimal
                                   cache_write_1h_multiplier: Decimal
PRICES: Mapping[str, ModelPrice]       # read-only; exactly two keys

Cost           (frozen dataclass)  usd_micros: int, nzd_micros: int

UnknownModel(Exception)                # .model holds the ID that was asked for

cost(model: str, *, input_tokens: int, cache_write_5m_tokens: int,
     cache_write_1h_tokens: int, cache_read_tokens: int, output_tokens: int,
     nzd_per_usd: Decimal) -> Cost

worst_case_cost(model: str, *, sent_chars: int, max_output_tokens: int,
                nzd_per_usd: Decimal) -> Cost
```

Token counts are keyword-only so that five integers can't be passed in the wrong order. The names follow the API's usage fields: `input_tokens` is uncached input only, as on the response.

### Worked examples (for tests)

Rate 1.80 unless stated. Figures are micros.

| Case | Exact USD | USD | NZD |
|---|---|---|---|
| Haiku, 1,000 input, 500 output | 100 + 250 | 350 | 630 |
| Haiku, 1 input token | 0.1 | 1 | 1 (0.18 rounded up; computing from the rounded USD would give 2) |
| Haiku, 100,000 input | 10,000 | 10,000 | 18,000 |
| Haiku, 100,001 input | 50,000.5 | 50,001 | 90,001 (90,000.9) |
| Haiku, 100,001 input, 1,000 output | 50,000.5 + 2,500 | 52,501 | 94,501 (94,500.9) |
| Haiku, 40,000 input + 30,000 5-minute write + 30,001 cache read (prompt 100,001) | 20,000 + 18,750 + 1,500.05 | 40,251 | 72,451 (72,450.09) |
| Haiku, 1,000 of each of the five kinds | 100 + 125 + 200 + 10 + 500 | 935 | 1,683 |
| Sonnet, 1,000 of each of the five kinds | 2,000 + 2,500 + 4,000 + 100 + 10,000 | 18,600 | 33,480 |
| Sonnet, 200,000 input (no tier) | 400,000 | 400,000 | 720,000 |
| Worst case, Haiku, 10 characters, limit 2,000 | 4 tokens: 0.4 + 1,000 | 1,001 | 1,801 (1,800.72) |
| Worst case, Haiku, 300,003 characters, limit 2,000 | 100,001 tokens: 50,000.5 + 5,000 | 55,001 | 99,001 (99,000.9) |
| Any model, all counts zero | 0 | 0 | 0 |

### Edge cases

- **Unknown model.** `UnknownModel` is raised before anything else is checked or computed. The lookup is an exact string match: no aliases, no date-suffixed IDs, no prefix matching.
- **Negative token count, negative `sent_chars` or `max_output_tokens`:** `ValueError`.
- **Rate of zero or less:** `ValueError`. **Rate that isn't a `Decimal`** (a float, an int, a string): `TypeError`. `Settings` will hold the rate as a decimal (T2), so nothing legitimate passes a float, and refusing one keeps float error out.
- **A `bool` or non-integer token count** is a programming error; rejecting it with `TypeError` is fine but not required beyond what falls out naturally.
- **Very large counts** (billions of tokens) stay exact; the local precision must be chosen so this holds, and a test with large counts and a long rate (for example 1.7391) proves it.
- **Table is read-only.** Expose it so that a caller can't add or change an entry at run time (for example a `MappingProxyType` over frozen dataclasses).

### Documentation text

`README.md`, "API" bullet. Replace the sentence "`miles.api` imports only `miles.config` and `miles.db` from the rest of MILES (a test enforces this)." with the pattern, in the README's own voice. It must say:

- Logic that isn't storage and isn't HTTP lives in a service package between `miles.db` and `miles.api`. Routes stay thin and call it.
- A service package may import, from MILES, only `miles.config`, `miles.db` and itself. It never imports `fastapi`, `starlette`, `miles.api`, `miles.server`, `miles.cli`, `miles.desktop` or `webview`, so it runs with no window and no request. It takes a `Settings` and an `Engine`; it never calls `load_settings()`.
- Table models stay in `miles.db`.
- Each service package has its own guard test, copied from `tests/test_ai_imports.py`, and is added to the allowed list in `tests/test_api_imports.py`. `miles.api` may import `miles.config`, `miles.db` and the service packages on that list.
- `miles.ai` is the first one.

`docs/architecture.md`:

- Chain: `miles.config` ← `miles.db` ← `miles.ai` ← `miles.api` ← `miles.server` ← `miles.cli`, with a sentence that `miles.ai` stands for the service layer and is its first package.
- Table: a row for `miles.ai` (may import `miles.config`, `miles.db`; enforced by `tests/test_ai_imports.py`), and `miles.api`'s row gains `miles.ai`.
- "Where code goes": a row for "Logic that isn't storage or HTTP (a service)" pointing at a service package such as `src/miles/ai/`.
- Don't add component-diagram detail for parts that don't exist yet (client, budget, chat); later tasks add those.

### Manual check

`docs/TESTING_AND_EVALUATION.md`, new section "17. Manual AI Package Testing (dev/test-only)", following the webview guard rows in section 1:

| Functionality | How to simulate/test | Expected output |
|---|---|---|
| Import guard fails on a forbidden import | Create `src/miles/ai/_tmp.py` containing `import fastapi`, run `npm run test`, then delete the file | The static test in `tests/test_ai_imports.py` fails and names `miles/ai/_tmp.py: fastapi`. Nothing else fails. |
| Import guard allows the lower layers | Create `src/miles/ai/_tmp.py` containing `from miles.config import Settings`, run `npm run test`, then delete the file | All tests pass |

Use the Mode column values the file already uses for shell-only rows.

### Price check

The start prompt asks the executor to check §2.4's figures against the current price page. The planner did this on 2026-12-17 (source above) and the table in this plan is the result. The executor should look again if it can reach the page; if the figures differ, use the page's, set `PRICES_AS_OF` to that day and say so in the PR. If it can't reach the page, use this plan's table with `PRICES_AS_OF` 2026-12-17 and say in the PR that the figures come from the planner's check.

### Risks

- **Parallel epics edit the same line.** #3 and #5 may each add a package to the allowed tuple in `tests/test_api_imports.py` and to the same README bullet. The conflicts are one line each and easy to resolve, but a PR that carries one must be brought up to date with `main` before merging.
- **Prices go stale.** They are held in code. `PRICES_AS_OF` records when they were true; nothing checks them. A price rise would make MILES undercount until the table is edited.
- **The worst case can be under the real cost for unusual text.** One token per three characters is high for English prose, but text that is mostly digits, symbols or non-Latin script can exceed it. The scope chose this figure (§3.4 step 3); it is kept as is. If caching is used later, a 1-hour cache write costs twice the input price, which this estimate doesn't allow for.

## Open Questions

None blocks the build. Assumptions made in place of questions:

- ASSUMED: the guard's proof writes its temporary module under `tmp_path`, not the real `src/miles/ai/`, and `imported_names` in `tests/conftest.py` gains an optional root argument to allow it (because a file left in `src/` by a crashed run would break other guards and could be committed; a manual row covers the real tree).
- ASSUMED: `miles.ai` may not import bare `miles` or `miles.__version__`, unlike `miles.api` (because the issue lists only `miles.config`, `miles.db` and itself, and nothing in the layer needs the version).
- ASSUMED: `miles.extract` and any future sibling service package are also forbidden to `miles.ai`, and the documented pattern says a service package imports only `miles.config`, `miles.db` and itself (because the rule is an allow-list; an epic that needs one service to call another changes the rule on purpose).
- ASSUMED: the guard is one test file for `miles.ai`, to be copied by the next service package, not a shared parametrised guard (because the issue asks for the style of `tests/test_db_imports.py` and hard rule 3 rules out an abstraction nobody needs yet).
- ASSUMED: `docs/architecture.md` is updated as well as the README (because it now exists on `main`, says it describes the code on `main`, and holds the dependency rule this task changes).
- ASSUMED: a new section 17 in `docs/TESTING_AND_EVALUATION.md` records the two manual guard rows (because every earlier feature has a section there, and the acceptance criterion about the real package can only be shown by hand).
- ASSUMED: `UnknownModel` is defined in `miles.ai.pricing` and carries the model ID (because pricing is the only module that exists and the one that raises it; a model ID comes from code, not from the owner's text). A later task may move it and re-export it.
- ASSUMED: the five token counts are uncached input, 5-minute cache write, 1-hour cache write, cache read and output (because those are the usage fields in scope §2.4, with cache writes split by duration).
- ASSUMED: Haiku's higher tier applies when uncached input plus both cache writes plus cache read is over 100,000, strictly, and then to every price in the request including output (because the price page says so in those terms).
- ASSUMED: Sonnet's cache-read multiplier is 0.05 (because the price page gives 0.05x and $0.10 per million tokens; scope §2.4's "0.10" is that dollar price).
- ASSUMED: all three cache multipliers are stored per model, although the two write multipliers are the same for both (because the issue lists them as part of the table keyed by model).
- ASSUMED: NZD micros are the exact USD cost times the rate, rounded up once, not the rounded USD micros times the rate (because the issue says "computing exactly in decimal", and rounding twice would inflate tiny calls needlessly).
- ASSUMED: the rate must be a `Decimal` greater than zero, and token counts must not be negative; anything else raises (because a float would break exactness and a negative count would lower recorded spend).
- ASSUMED: the worst-case function takes a character count, not the texts or the messages (because the message shape belongs to T4 and the service in T7, and the count is all the estimate needs). The caller adds up everything it sends.
- ASSUMED: the worst case prices the estimated tokens as uncached input and applies the Haiku tier rule to them (because v0 sends no cache markers, and an estimate over 100,000 tokens would really be billed at the higher prices).
- ASSUMED: `PRICES_AS_OF` is 2026-12-17, the day the planner checked the live price page, unless the executor re-checks on a later day (because the issue asks for the date the prices were taken).
- ASSUMED: `miles/ai/__init__.py` re-exports nothing (because seven more modules are coming and each task would otherwise edit the same list).
