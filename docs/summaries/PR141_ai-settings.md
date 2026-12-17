# PR #141 summary: Claude API key, monthly cap, hard stop and exchange rate settings (#87)

Task T2 of epic #17 (ML-16, MILES v0 chat core). Plan: `plan/issue-87-ai-settings.md`. Branch: `feat/issue-87-ai-settings`. Review: approved in round 1, no declined rounds. Team setting: solo.

## 1. Criticality
Criticality: med

- Technical risk: med. The change edits `Settings`, which every entry point and every later task in the epic receives, and the suite-wide test fixture, so it spans shared core code. It is also the first place MILES holds a real credential (the Claude API key). The specific risk is the key leaking: if it were held as a plain string, any `print`, log line or error message that showed the settings would show the key, and a leaked key outlives a revert (it has to be rotated in the Claude Console). This PR closes that path rather than opening it: the key is a pydantic secret, `repr`/`str` show `**********`, a bad cap or rate at start names only the setting, and automated tests pin all three with an invented key. Nothing reads, sends or logs the key yet; no Claude client exists, and no paid call can be made, so there is no money risk. The cap and rate are only stored, not enforced. Reverting the PR restores the previous behaviour exactly. Two acceptance criteria have no automated test (docs content, and the isolation fixture restoring a developer's own `ANTHROPIC_*` values after its module), which is a med criterion on its own.
- Design decisions: med. It adds four new settings that later tasks build the budget on (§3.1), and fixes the defaults the owner will live with: NZ$30 a month, hard stop off, 1.80 NZD per USD (§3.2). These are new options in `.env`, not a change to how any existing part of MILES works, and they came straight from the issue and epic scope. The cost model itself (degraded vs stopped at the cap) is built and explained in later tasks of #17. Ignoring a shell `ANTHROPIC_API_KEY` (§3.3) is a small, deliberate rule.
- Considered higher: high/critical on the technical axis, because "how secrets are handled, including a credential that could reach logs" is a critical criterion and a leaked key isn't undone by a revert. It didn't apply: I can't name a way this code exposes the key. It is read from the gitignored `.env` or the environment, wrapped as a secret on load, never sent anywhere, and its absence from `repr`, `str` and validation errors is tested. On the fence, so the lower level. High on the design axis was also weighed (the budget defaults are a rule the owner will rely on), but nothing uses them yet; the task that first enforces the cap is the one where that concept works end to end.
- Criteria resting only on testing-table rows: none

## 2. What was built vs. what was planned

Everything in the plan was built as written, file for file. `src/miles/cli.py`, `src/miles/api/`, `pyproject.toml` and `uv.lock` are untouched; no dependency was added. Small differences, all in the direction of stricter tests:

- The CLI test also asserts that nothing at all is created in the test's folder (no database), which is stronger than "the port is never bound".
- The blank-key `.env` test covers both `MILES_ANTHROPIC_API_KEY=` and a quoted blank `"  "`.
- The guide gives the Console address as `https://platform.claude.com` (the plan asked the executor to confirm the current address).

### 2.1 Where the Claude settings live

Problem: every later task in #17 is handed a `Settings` object, and it had nowhere to put the API key, the monthly budget, the hard stop or the exchange rate. `Settings` in `src/miles/config.py` now has four more fields after `port`, each read from a `MILES_*` variable in the environment or the repo root's `.env`, like the existing three:

| Setting | Variable | Default | Allowed |
|---|---|---|---|
| Claude API key | `MILES_ANTHROPIC_API_KEY` | none | any text; blank means none |
| Monthly cap, NZ$ | `MILES_AI_MONTHLY_CAP_NZD` | 30 | a finite number above 0 |
| Hard stop | `MILES_AI_HARD_STOP` | false | true/false (and pydantic's usual spellings) |
| NZ$ per US$ | `MILES_AI_NZD_PER_USD` | 1.80 | a finite number above 0 |

The cap and the rate are exact decimals, not floats, because later tasks multiply money with them. Nothing in this PR uses any of the four: they are stored and validated so the next tasks can rely on them.

### 2.2 Keeping the key out of sight

Problem: a key held as plain text is printed whenever the settings object is printed or logged. The key is now a pydantic secret: printing the settings shows `anthropic_api_key=SecretStr('**********')`, and only an explicit `get_secret_value()` call returns the real text. A blank or whitespace-only value (which is what `.env.example` ships with, and what a careless edit leaves behind) is turned into "no key" by a small validator, so "no key" is always just `None` and later code needs one check. A non-blank key is kept exactly as typed, spaces included.

### 2.3 A wrong cap or rate stops MILES from starting

Problem: a cap of 0, a negative number, `NaN` or a typo would make every later budget comparison meaningless. Those values now fail at load, and `miles serve` (or bare `miles`) prints the existing startup error, for example `MILES could not start: MILES_AI_MONTHLY_CAP_NZD: Input should be greater than 0`, then `Fix it in .env or in the environment.`, and exits 1 before binding the port or touching the database. The message comes from the CLI's existing generic branch, which prints the variable's name and pydantic's message but never the rejected value or any other setting, so the key can't appear in it even when it is set.

### 2.4 Tests can't see the developer's own Claude variables

Problem: once the Anthropic SDK arrives (later in #17), it reads `ANTHROPIC_API_KEY`, `ANTHROPIC_BASE_URL` and similar from the environment by itself. A developer with those set in their shell would have their real key visible to every test. The autouse fixture in `tests/conftest.py` now removes every `ANTHROPIC_*` variable as well as `MILES_*` (compared upper-cased, because Windows variable names ignore case). `tests/test_isolation.py` simulates a developer shell with an invented `ANTHROPIC_API_KEY`, a base URL and a log switch, and proves none of them is visible inside a test and that the outer key isn't taken as MILES's key. Its module fixture puts each variable's previous value back afterwards, because `monkeypatch` can't work at module scope.

### 2.5 `.env.example` and the docs

`.env.example` has four new commented lines: the key line is blank, the others hold the defaults, and the existing drift test now also asserts the key line stays blank, so nobody can commit a key there and still pass. A new guide, `docs/setup/claude-api-key.md`, walks the owner from the Claude Console to a working `.env` line and a restart, explains the other three settings, and has a status line saying nothing calls Claude yet. As the plan specified, the executor also updated `README.md` (settings list and two convention bullets), `docs/architecture.md` (settings and test isolation paragraphs) and four rows in the settings section of `docs/TESTING_AND_EVALUATION.md`, on this branch.

## 3. Design decisions

### 3.1 The AI budget is configured in `.env`, with four settings
Component: settings, which every part of MILES reads; core, but this only adds to it. Before: MILES had no notion of a Claude key or budget. After: the owner sets the key with one line in `.env` and a restart, and can adjust the cap, the hard stop and the exchange rate the same way. There is no settings screen. Chosen by: the issue and epic scope §3.2 (a settings screen with a stored preference was rejected there).

### 3.2 Budget defaults: NZ$30 a month, hard stop off, 1.80 NZD per USD
Component: the budget, which later tasks in #17 build. Before: none. After: out of the box, MILES will spend up to NZ$30 a month; at the cap it will keep answering the owner in a cheaper, shorter form rather than refuse (hard stop off); and US-dollar prices are converted at 1.80, deliberately high so spend is over-counted until the owner sets the real rate. Chosen by: the issue and scope. This PR only stores them.

### 3.3 MILES ignores `ANTHROPIC_API_KEY`
Component: the key setting. MILES reads only `MILES_ANTHROPIC_API_KEY`, so a key the owner has for other tools never pays for MILES and the other way round. The guide says so. Chosen by: scope §4.1 item 1.

## 4. Technical notes

### 4.1 Choices
- **Blank-key handling is a field validator, not `env_ignore_empty`.** That model-wide option would also change how a blank `MILES_PORT=` or `MILES_DB_PATH=` behaves today, and doesn't catch whitespace-only values.
- **`SecretStr | None`, not an empty secret.** One way to say "no key" means one check for the task that builds the client.
- **`Decimal` with `gt=0`.** Pydantic refuses `NaN` and infinity for `Decimal` by default, which the tests pin. No upper limit and no decimal-place rule: the issue gives none.
- **`hide_input_in_errors` not set.** A key can't fail validation (any text is valid), and a bad cap's error holds only the cap's own input. Setting it would change every existing error message for no gain.
- **Only `ANTHROPIC_*` is cleared in tests,** as the issue says. `CLAUDE_*` and stored sign-ins are left to the task that builds the client from an explicit key and address.

### 4.2 Gotchas and risks
- `str(ValidationError)` from a bad cap does include the cap's own input (`input_value='0'`), as it already does for a bad port. The CLI never prints `str(error)`, only the per-field message. If later code logs a raw `ValidationError`, the rejected value would show; the key still would not. User impact: none today.
- `tests/test_isolation.py` changes the real `os.environ` for the length of its module. If a developer has a real `ANTHROPIC_API_KEY`, it is overwritten with the invented one during that module and restored afterwards; no assertion prints a variable's value. If the restore were wrong, the only effect is on that one pytest process. No automated test checks the restore itself (it would have to run after the module); the reviewer read it.
- Settings equality compares secrets by value, so whole-settings comparisons in tests keep working.
- `MILES_AI_MONTHLY_CAP_NZD=1e2` is accepted as 100, and the hard stop accepts `yes`/`on`/`1`. Neither is documented; both are pydantic defaults.
- The guide describes behaviour that doesn't exist yet (what happens at the cap). Its status line says so; it will become true as #17 lands.

## 5. Check before merging

1. The Console address `https://platform.claude.com` and the "API keys" wording in `docs/setup/claude-api-key.md` match what you see when you sign in.
2. You're happy with the defaults in §3.2, especially hard stop off (MILES keeps spending past NZ$30 on your own requests) and the 1.80 rate.
3. The README's one-line summary says "a cap or rate of 0 or below stops the start"; `NaN`, blank and words do too. The guide says "0, negative or not a number", which is complete enough.

## 6. Proposed doc changes

The permanent docs (`README.md`, `docs/architecture.md`, `docs/setup/claude-api-key.md`, and the settings section of `docs/TESTING_AND_EVALUATION.md`) were already updated on this branch, as the plan required, and match the code. Finish & Cleanup should **not** add the four AI rows to `docs/TESTING_AND_EVALUATION.md` §2 again. Optionally, it can replace them with rows 1 to 9 of the table below, which cover more cases (blank key, NaN rate, hard stop, the shell `ANTHROPIC_API_KEY` at runtime); rows 1, 2, 5 and 9 correspond to the four already there.

No change to `## Local verification setup` is needed: every row below is `cli` and runs from the repo root after `npm run setup`.

## 7. Manual testing for this branch

Run in Git Bash from the worktree root, after `npm run setup`, in a clean worktree: `ls .env` must report that no `.env` exists, and `env | grep -E '^(MILES|ANTHROPIC)_'` must print nothing. Delete any `.env` a row creates before the next row. All values are invented. A `VIRTUAL_ENV` warning from uv can be ignored.

This extends `docs/TESTING_AND_EVALUATION.md` §2 (settings and test isolation); see §6 for replace vs add.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Defaults are the same with no `.env` and with `.env.example` copied | Run `uv run python -c "from miles.config import load_settings as l; s=l(); print(s.anthropic_api_key, s.ai_monthly_cap_nzd, s.ai_hard_stop, s.ai_nzd_per_usd)"`. Then `cp .env.example .env`, run the same command again, then `rm .env` | Both runs print exactly `None 30 False 1.80` | cli | ✅ auto: both runs printed `None 30 False 1.80` |
| 2 | Printing the settings never shows the key | `printf 'MILES_ANTHROPIC_API_KEY=sk-ant-invented-000\n' > .env; uv run python -c "from miles.config import load_settings; print(load_settings())"; rm .env` | Output contains `anthropic_api_key=SecretStr('**********')` and does not contain `sk-ant-invented-000` | cli | ✅ auto: output had `anthropic_api_key=SecretStr('**********')`, no `sk-ant-invented-000` |
| 3 | The key from `.env` is read exactly | `printf 'MILES_ANTHROPIC_API_KEY=sk-ant-invented-000\n' > .env; uv run python -c "from miles.config import load_settings; print(load_settings().anthropic_api_key.get_secret_value())"; rm .env` | Prints exactly `sk-ant-invented-000` | cli | ✅ auto: printed `sk-ant-invented-000` |
| 4 | A whitespace-only key counts as no key | `MILES_ANTHROPIC_API_KEY="   " uv run python -c "from miles.config import load_settings; print(load_settings().anthropic_api_key)"` | Prints `None`, no error | cli | ✅ auto: printed `None`, exit 0 |
| 5 | A cap of 0 stops the start, without creating a database | `MILES_DB_PATH="$TEMP/miles-cap/m.db" MILES_AI_MONTHLY_CAP_NZD=0 uv run miles serve; echo "exit=$?"; ls "$TEMP/miles-cap"` | stderr is exactly two lines: `MILES could not start: MILES_AI_MONTHLY_CAP_NZD: Input should be greater than 0` and `Fix it in .env or in the environment.` Then `exit=1`. Then `ls` reports that `$TEMP/miles-cap` doesn't exist. MILES does not start serving | cli | ✅ auto: the two expected stderr lines (plus the uv VIRTUAL_ENV warning), `exit=1`, `$TEMP/miles-cap` absent |
| 6 | A `NaN` rate stops the start, and neither the value nor the key is shown | `MILES_DB_PATH="$TEMP/miles-rate/m.db" MILES_ANTHROPIC_API_KEY=sk-ant-invented-000 MILES_AI_NZD_PER_USD=NaN uv run miles serve; echo "exit=$?"` | stderr is exactly `MILES could not start: MILES_AI_NZD_PER_USD: Input should be a finite number` then `Fix it in .env or in the environment.`, then `exit=1`. `sk-ant-invented-000` does not appear | cli | ✅ auto: the two expected stderr lines, `exit=1`, key absent from output |
| 7 | The hard stop can be turned on, and a non-boolean is refused | Run `MILES_AI_HARD_STOP=true uv run python -c "from miles.config import load_settings; print(load_settings().ai_hard_stop)"`. Then `MILES_DB_PATH="$TEMP/miles-hs/m.db" MILES_AI_HARD_STOP=maybe uv run miles serve; echo "exit=$?"` | The first prints `True`. The second prints `MILES could not start: MILES_AI_HARD_STOP: Input should be a valid boolean, unable to interpret input`, then `Fix it in .env or in the environment.`, then `exit=1` | cli | ✅ auto: `True`; then the expected two lines and `exit=1` |
| 8 | A shell `ANTHROPIC_API_KEY` is not taken as MILES's key | `ANTHROPIC_API_KEY=sk-ant-invented-000 uv run python -c "from miles.config import load_settings; print(load_settings().anthropic_api_key)"` | Prints `None` | cli | ✅ auto: printed `None` |
| 9 | Tests don't see the developer's Claude variables | `ANTHROPIC_API_KEY=sk-ant-invented-000 ANTHROPIC_BASE_URL=http://127.0.0.1:9 ANTHROPIC_LOG=debug npm run check; echo "exit=$?"` | ruff, the format check and the typecheck pass, pytest and vitest report all tests passed, the frontend builds, and the last line is `exit=0` | cli | ✅ auto: ruff, format check, tsc passed; pytest 677 passed, 2 skipped; vitest 19 passed; build ok; `exit=0` |

### Verification run
- Commit: 9f60fd8 · Date: 2026-12-17 · Result: PASS
- ✅ 9 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Ready to merge? / Suggested further changes?

Ready to merge, once Verify has run the table. The build matches the plan, review approved it in one round, and every acceptance criterion except the docs and the fixture's restore step has an automated test. No changes are suggested. Optional: run through §5 item 1 against the real Console the first time you create a key, and correct the guide in a later PR if the wording differs.
