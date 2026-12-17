# PR #143: the `miles.ai` service package, its import rule and the price table

Issue #88, task T3 of epic #17 (MILES v0 chat core). Plan: `plan/issue-88-miles-ai-package.md`. Branch: `feat/issue-88-miles-ai-package` at `08a83da`. Review: approved in round 1. CI: backend and frontend green.

## 1. Criticality
Criticality: med

- Technical risk: med. The change spans several modules: a new package, a shared test helper (`imported_names` in `tests/conftest.py`), and the import rule of `miles.api`. Two acceptance criteria (no new dependency; the docs updated) have no automated test. Nothing here makes a paid call, stores data, or touches anything outside the app. The cost functions aren't called by anything yet, so a wrong price would only matter once T4 to T6 use them. Reverting the PR would put everything right.
- Design decisions: low. Users see no change. The service layer (§3.1) is an architecture rule for later code, and the price table (§3.2) is plumbing the AI budget will build on. By the rubric, plumbing and shared libraries aren't high, and the budget becomes something users notice when it first blocks a call (T6/T7), not here.
- Considered higher: high or critical, because this is pricing code. Neither applies. It computes what MILES's own AI calls cost the owner. It charges nobody, moves no money, persists nothing, and nothing calls it yet. If a figure were wrong, the call log (T5) would record wrong costs later. That is a reason to check the price table in §5, not a harm that would survive a revert.
- Criteria resting only on testing-table rows: 6, 7

## 2. What was built vs. planned

Everything in the plan was built, in the planned files. There are no material divergences. The executor added three small things, all recorded as `ASSUMED:` in the PR description:

- A rate that is `NaN` or `Infinity` raises `ValueError`, along with zero and negative rates. The plan only named zero or less. Neither value could price a call, so refusing them is the safe reading.
- `tests/test_api_imports.py` gained a parametrised test of its `_is_allowed` helper. Without it, the criterion "still rejects every other MILES name it rejected before" had no direct evidence.
- The README, `docs/architecture.md` and `docs/TESTING_AND_EVALUATION.md` were edited in this PR, not left to Finish. The plan requires this (requirement 6 and an acceptance criterion), so that parallel epics #3 and #5 can copy the pattern from `main` straight away.

The executor checked the price page again on 2026-12-17 and found the same figures as the planner, so `PRICES_AS_OF` is 2026-12-17. The PR description says so.

## 3. Design decisions

None that users experience. Both items below shape how later code is built, which is why they're listed. Neither changes how the product behaves for the owner today.

### 3.1 A service layer between storage and HTTP

**Problem.** Epic #17 needs somewhere to put the Claude client, cost tracking, the budget and the chat service. The existing import rules left no such place: `miles.api` could import only `miles.config` and `miles.db`. Putting the logic inside `miles.api` would tie it to HTTP. Later callers with no window or request (the phone API, the always-on box, scheduled runs) couldn't use it.

**What changes.** A new layer of "service packages" sits between `miles.db` and `miles.api`, and `miles.ai` is the first. A service package may import from MILES only `miles.config`, `miles.db` and itself. It never imports the web framework, the window library or any higher MILES layer. It's given a `Settings` and an `Engine` and never loads settings itself. Routes stay thin and call it. Each new service package copies the guard test and is added to `miles.api`'s allowed list.

**Who chose.** The epic scope (§3.1) chose the layer. The planner chose four details as `ASSUMED:`. `miles.ai` may not import bare `miles` or `miles.__version__`. Sibling service packages (such as `miles.extract`) are off limits to it too, because the rule is an allow-list, so an epic that needs one service to call another must change the rule on purpose. Each package gets its own copied guard file, not a shared parametrised guard, because nobody has asked for that abstraction (hard rule 3). The temporary module that proves the guard works is written under pytest's temporary folder, not the real `src/`.

**Component.** The dependency rule is core to the architecture, but it is invisible to the owner.

### 3.2 How the cost of an AI call is counted

**Problem.** MILES's AI has a monthly cap in NZ dollars. The cap only works if every call's cost is computed exactly and never undercounted.

**What changes.** `miles.ai.pricing` holds a price table for the two models MILES uses, `claude-haiku-5-5` and `claude-sonnet-5-5`. It has two functions. `cost` prices a finished call from its five token counts. `worst_case_cost` estimates the most a call could cost before it's sent, at one token per three characters plus the full output limit. Both return whole US and NZ micro-dollars (millionths of a dollar), always rounded up. Nobody calls them yet; T4 to T6 will.

The planner's `ASSUMED:` choices that set the numbers:

- Haiku charges its higher prices when a request's prompt is strictly over 100,000 tokens. The prompt counts uncached input, both kinds of cache write and cache reads. The higher prices then apply to the whole request, output included. Exactly 100,000 pays the lower prices.
- Sonnet's cache-read multiplier is 0.05. Scope §2.4 wrote "0.10", which is the dollar price, not the multiplier.
- NZD is the exact USD figure times the rate, rounded up once. Rounding USD first would overcharge tiny calls: one Haiku input token would show 2 NZD micros instead of 1.
- The rate must be a `Decimal` above zero. A float, an int or a string is refused, and so is a negative count.
- The worst case prices its estimate as uncached input and applies Haiku's tier rule, so a very long message is estimated at the higher prices.

## 4. Technical notes

### 4.1 The guard test

`tests/test_ai_imports.py` works in the same way as the existing `miles.db` guard. It reads every Python file in `src/miles/ai/` and lists each import at any depth, including relative imports and imports inside functions. Any import not allowed by §3.1 fails the test. A separate subprocess test imports `miles.ai` and `miles.ai.pricing` and checks that none of the seven forbidden modules were loaded. This catches imports the file scan can't see.

To prove the scan really catches offences, a parametrised test writes one of 15 forbidden imports into a temporary `miles/ai/_tmp.py` and expects exactly one offender. One more case, with only allowed imports, expects none. That needed the shared `imported_names` helper in `tests/conftest.py` to take an optional root folder, which defaults to the real `src/`. Existing callers are unaffected.

### 4.2 Exact arithmetic

All prices are `Decimal` values built from strings, and no float appears anywhere (a test checks the module's source for float literals). A price in USD per million tokens is the same number as micro-dollars per token, so the cost is a plain sum with no division. The sums run in a private decimal context with 80 digits of precision, so the result doesn't depend on whatever decimal settings the caller has. A test sets the ambient precision to 2 with rounding down and gets the same answer. Another test uses three billion tokens and a four-place rate to show that nothing is rounded early. The table is read-only: the mapping is a `MappingProxyType` over frozen dataclasses.

### 4.3 Gotchas and risks

- **Prices go stale.** They are written in code, and `PRICES_AS_OF` records when they were true. Nothing checks them. If Anthropic raised its prices, MILES would undercount spend, and the owner could go over the monthly cap without being told, until someone edits the table.
- **The worst case can be too low for unusual text.** One token per three characters is generous for English prose. Text that is mostly digits, symbols or non-Latin script can use more tokens than that. The scope chose this figure. The owner would notice only if a budget check let through a call that then went slightly over the cap.
- **`except KeyError, TypeError:`** in `_price` uses the comma form without brackets, which is new syntax in Python 3.14 (PEP 758). It is valid on the project's Python 3.15 and catches both exceptions. It would be a syntax error on older Pythons, but the project doesn't support those.
- **Merge conflicts with parallel epics.** #3 and #5 may each add a package to the same allowed tuple in `tests/test_api_imports.py` and to the same README bullet. Each conflict is one line, but whichever PR merges second must be brought up to date with `main` first.
- **Stray import (reviewer's non-blocking note).** An unneeded `import pytest` was added inside the script string that `test_health_works_without_webview_or_a_higher_layer` runs in a subprocess (`tests/test_api_imports.py`). It's harmless but unintended. See §7.

## 5. Check before merging

- The price table in plan section "Design notes" (Haiku $0.10 / $0.50 up to 100,000 prompt tokens and $0.50 / $2.50 above; Sonnet $2 / $10; cache writes 1.25x and 2x; cache reads 0.1x Haiku, 0.05x Sonnet). Both the planner and the executor checked it against the live price page on 2026-12-17.
- That you're happy for the service-layer rule (§3.1) to become the pattern epics #3 and #5 copy.

## 6. Proposed doc changes

The README, `docs/architecture.md` and `docs/TESTING_AND_EVALUATION.md` were already updated in this PR, as the plan requires (§2). Proposed for Finish:

- `docs/TESTING_AND_EVALUATION.md` section 17: keep the two rows the PR added, and add rows 3 to 6 from §8 alongside them. Rows 1 and 2 below are the existing section 17 rows, so don't add them twice. Row 7 is specific to this PR and doesn't belong in the permanent record.
- No change to `## Local verification setup`: every row runs from the shell in the worktree with no app running.

## 7. Ready to merge? / Suggested further changes

Ready to merge. All acceptance criteria are met, review approved in the first round, and CI is green.

Optional follow-up, which doesn't block this merge: remove the stray `import pytest` from the subprocess script string in `test_health_works_without_webview_or_a_higher_layer` (`tests/test_api_imports.py`). It can go in this branch or the next task that touches the file.

## 8. Manual testing for this branch

Run every row in Git Bash from the worktree root. No app needs to be running. These rows add new rows to section 17 of `docs/TESTING_AND_EVALUATION.md` and don't replace any existing rows elsewhere.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Import guard fails on a forbidden import in the real package | `printf 'import fastapi\n' > src/miles/ai/_tmp.py; uv run pytest -q tests/test_ai_imports.py tests/test_no_toplevel_webview.py; rm src/miles/ai/_tmp.py` | Exactly one test fails: `test_ai_imports_only_config_db_and_itself_from_miles`. Its assertion output contains `miles/ai/_tmp.py: fastapi`. All other tests pass. Afterwards `src/miles/ai/_tmp.py` no longer exists | cli | ✅ auto: 1 failed (test_ai_imports_only_config_db_and_itself_from_miles, `miles/ai/_tmp.py: fastapi`), 19 passed; _tmp.py removed |
| 2 | Import guard allows the lower layers in the real package | `printf 'from miles.config import Settings\n' > src/miles/ai/_tmp.py; uv run pytest -q tests/test_ai_imports.py; rm src/miles/ai/_tmp.py` | All tests pass (`passed`, no `failed`). Afterwards `src/miles/ai/_tmp.py` no longer exists | cli | ✅ auto: 18 passed, 0 failed; _tmp.py removed |
| 3 | A Haiku call is priced in USD and NZD micros | `uv run python -c "from decimal import Decimal as D; from miles.ai.pricing import cost; print(cost('claude-haiku-5-5', input_tokens=1000, cache_write_5m_tokens=0, cache_write_1h_tokens=0, cache_read_tokens=0, output_tokens=500, nzd_per_usd=D('1.80')))"` | Prints `Cost(usd_micros=350, nzd_micros=630)` | cli | ✅ auto: printed `Cost(usd_micros=350, nzd_micros=630)` |
| 4 | The worst-case estimate of a long message uses Haiku's higher prices | `uv run python -c "from decimal import Decimal as D; from miles.ai.pricing import worst_case_cost; print(worst_case_cost('claude-haiku-5-5', sent_chars=300003, max_output_tokens=2000, nzd_per_usd=D('1.80')))"` | Prints `Cost(usd_micros=55001, nzd_micros=99001)` | cli | ✅ auto: printed `Cost(usd_micros=55001, nzd_micros=99001)` |
| 5 | An unknown model is refused, never priced as free | `uv run python -c "from decimal import Decimal as D; from miles.ai.pricing import cost; cost('claude-haiku-4-5', input_tokens=1, cache_write_5m_tokens=0, cache_write_1h_tokens=0, cache_read_tokens=0, output_tokens=0, nzd_per_usd=D('1.80'))" 2>&1 \| tail -1` | Prints `miles.ai.pricing.UnknownModel: no price for model 'claude-haiku-4-5'` | cli | ✅ auto: printed `miles.ai.pricing.UnknownModel: no price for model 'claude-haiku-4-5'` |
| 6 | No new dependency | `git fetch -q origin; git diff --quiet origin/main...HEAD -- pyproject.toml uv.lock && echo unchanged` | Prints `unchanged` | cli | ✅ auto: printed `unchanged` |
| 7 | The docs state the service-layer pattern | `grep -c 'service package' README.md; grep -c 'miles.ai' docs/architecture.md; grep -c '## 17. Manual AI Package Testing' docs/TESTING_AND_EVALUATION.md` | Prints three numbers, each `1` or more | cli | ✅ auto: printed 1, 4, 1 |

### Verification run
- Commit: 4ea3ebd · Date: 2026-12-17 · Result: PASS
- ✅ 7 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)
