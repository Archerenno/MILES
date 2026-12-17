# AI settings, `ANTHROPIC_*` test isolation and the API key setup guide

Issue #87, task T2 of epic #17 (ML-16 MILES v0 chat core). Epic scope: `plan/epics/issue-17-miles-chat-core/scope.md` (§2.2 "Settings", §2.7, §3.2, §4.1 items 1 and 9, §4.4 item 5, §6.1 items 3 and 4). Depends on no other task. Branch `feat/issue-87-ai-settings`, base `main`.

## Problem statement

Every later task in the epic is given a `Settings`. Today it has three fields and none is about Claude, so there is nowhere to put the API key, the monthly cap, the hard stop or the exchange rate. Three hazards come with adding them:

- A plain string key would be printed by `repr(settings)`.
- The blank `MILES_ANTHROPIC_API_KEY=` line that `.env.example` must carry would load as an empty value, which isn't the default, so the test that keeps `.env.example` and the defaults together would fail (scope §6.1 item 4).
- The test fixture clears only `MILES_*` variables. A developer who has `ANTHROPIC_API_KEY` in their shell would have it visible to every test once the SDK is added (scope §6.1 item 2, §4.1 item 9).

The owner also has no written steps for getting a key into MILES (scope §4.4 item 5).

## Requirements

### Functional

1. `Settings` gains exactly four fields, in this order after `port`:

   | Field | Variable | Type | Default | Rule |
   |---|---|---|---|---|
   | `anthropic_api_key` | `MILES_ANTHROPIC_API_KEY` | `SecretStr \| None` | `None` | Blank or whitespace-only becomes `None` |
   | `ai_monthly_cap_nzd` | `MILES_AI_MONTHLY_CAP_NZD` | `Decimal` | `Decimal("30")` | Greater than 0 |
   | `ai_hard_stop` | `MILES_AI_HARD_STOP` | `bool` | `False` | |
   | `ai_nzd_per_usd` | `MILES_AI_NZD_PER_USD` | `Decimal` | `Decimal("1.80")` | Greater than 0 |

2. A blank `MILES_ANTHROPIC_API_KEY=` (in the environment or in a `.env` file), and one that holds only whitespace, load as `None`, so the result equals the default settings.
3. A non-blank key is kept exactly as given, inside the secret. Only `settings.anthropic_api_key.get_secret_value()` returns it.
4. `repr(settings)` and `str(settings)` never contain the key's value.
5. A cap or rate that is 0, negative, not a number, blank, `NaN` or infinite raises `ValidationError` at load. The error names the field that is wrong and never contains the key's value.
6. `miles serve` and bare `miles` report such a value through the existing path in `src/miles/cli.py`: `MILES could not start: MILES_AI_MONTHLY_CAP_NZD: <problem>`, then `Fix it in .env or in the environment.`, exit code 1. The rejected value and the key are not shown.
7. `.env.example` gains one commented line per new variable. The key line is blank; the other three hold the defaults. Loading the file still equals the defaults.
8. The autouse fixture in `tests/conftest.py` also removes every environment variable whose name starts with `ANTHROPIC_`, compared the same way as `MILES_` (upper-cased, because Windows variable names ignore case).
9. `docs/setup/claude-api-key.md` exists and tells the owner: the variable's name, where to get a key, where to put it, that MILES must be restarted, and what the three other settings do.
10. `README.md` and `docs/architecture.md` list the new settings and the wider isolation.

### Non-functional

- **Privacy (hard rule 1).** Tests, docs and the plan use an invented key only (for example `sk-ant-invented-000`). Nothing reads or prints the real `.env`. No real key shape that could be mistaken for a live one is committed.
- **Security.** The key is a pydantic secret. `Settings` isn't put on `app.state` and no route returns a setting (unchanged; nothing in this task touches `miles.api`).
- **Import cost.** Importing `miles.config` still reads nothing: no environment, no file. The existing subprocess test keeps proving it.
- **Manual effort (hard rule 7).** Setting the key is one step: paste one line into `.env`, restart. All three other settings have working defaults, so the owner enters nothing else. No keyboard or UI surface is added, so there is nothing to register with the action registry.
- **Performance and accessibility.** No effect: four fields read once at start, and no UI.
- **Scope (hard rule 3).** No settings screen, no stored preference, no Claude client, no use of the cap, no change to `check_private_dir`.

## Proposed implementation

### Files to change

| File | Change |
|---|---|
| `src/miles/config.py` | Four fields, one `mode="before"` validator for the blank key, docstrings, imports (`Decimal`, `SecretStr`) |
| `.env.example` | Four commented lines |
| `tests/test_config.py` | Update the two pins on purpose; add tests for the new fields |
| `tests/conftest.py` | Autouse fixture clears `ANTHROPIC_*`; module docstring says so |
| `tests/test_isolation.py` | Simulate outer `ANTHROPIC_*` variables and prove they're gone |
| `tests/test_cli.py` | One test that a bad cap and rate are named and no value or key is shown |
| `docs/setup/claude-api-key.md` | New guide |
| `README.md` | Settings list (seven keys), link to the guide, the two "Backend conventions" bullets that describe the fixture and the settings |
| `docs/architecture.md` | "Settings" paragraph (seven settings) and "Tests" paragraph (`ANTHROPIC_*`) |
| `docs/TESTING_AND_EVALUATION.md` | Four manual rows in the existing settings section |

Not changed: `src/miles/cli.py` (its generic branch already gives the required message), `docs/setup/calendar-credentials.md`, anything under `src/miles/api/`, `pyproject.toml` and `uv.lock` (no new dependency: `SecretStr` and `Decimal` support are already in pydantic).

### `src/miles/config.py`

```python
from decimal import Decimal

from pydantic import Field, SecretStr, field_validator


class Settings(BaseSettings):
    ...
    anthropic_api_key: SecretStr | None = None
    """Claude API key (``MILES_ANTHROPIC_API_KEY``). ``None`` when unset or blank."""

    ai_monthly_cap_nzd: Decimal = Field(default=Decimal("30"), gt=0)
    """Monthly budget cap for Claude calls, NZ dollars (``MILES_AI_MONTHLY_CAP_NZD``)."""

    ai_hard_stop: bool = False
    """Refuse every Claude call once the cap is reached (``MILES_AI_HARD_STOP``)."""

    ai_nzd_per_usd: Decimal = Field(default=Decimal("1.80"), gt=0)
    """Fixed NZ dollars per US dollar, for costing calls (``MILES_AI_NZD_PER_USD``)."""

    @field_validator("anthropic_api_key", mode="before")
    @classmethod
    def _blank_key_is_no_key(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value
```

The module docstring gains one sentence: the key is held as a secret and a blank one counts as none.

Probed on the locked versions (pydantic 2.14.4, pydantic-settings 2.16.4) with a throwaway model of this exact shape:

- Unset, `""`, `"   \t"` and a quoted `"  "` in a `.env` file all load as `None`, and the settings equal the defaults.
- A `.env` file with the four lines planned below equals the defaults (`Decimal("1.80") == Decimal("1.8")`).
- With an invented key set, `repr`, `str`, `model_dump()` rendered as text and `model_dump_json()` don't contain it; `get_secret_value()` returns it.
- `0` and `-1.5` give `Input should be greater than 0`. `NaN` and `Infinity` give `Input should be a finite number` (pydantic refuses them for `Decimal` by default). Blank and `lots` give `Input should be a valid decimal`. `maybe` for the boolean gives `Input should be a valid boolean, unable to interpret input`. None of these messages (`detail["msg"]`, which is all `cli.py` prints) contains a value.
- With a key set and a bad cap, the key is absent from `str(error)`, `repr(error)` and `error.errors()`. `str(error)` does show the bad cap's own input (`input_value='0'`), as it does today for a bad port; `cli.py` never prints it.

### `.env.example`

Appended after `MILES_PORT`:

```text
# Claude API key. Leave blank until you have one: docs/setup/claude-api-key.md.
MILES_ANTHROPIC_API_KEY=
# Monthly budget cap for Claude calls, in NZ dollars. Must be above 0.
MILES_AI_MONTHLY_CAP_NZD=30
# true: refuse every Claude call once the cap is reached.
MILES_AI_HARD_STOP=false
# Fixed exchange rate used to cost Claude calls: NZ dollars per US dollar. Must be above 0.
MILES_AI_NZD_PER_USD=1.80
```

### Tests

`tests/test_config.py` (synthetic values only; the invented key is a module constant such as `FAKE_KEY = "sk-ant-invented-000"`):

- `test_settings_has_exactly_expected_fields`: the set becomes the seven names.
- `test_env_example_matches_settings_defaults`: the key set becomes the seven variable names. Also assert that the file's value for `MILES_ANTHROPIC_API_KEY` is the empty string, so nobody can commit a key there and still pass.
- New: defaults (`None`, `Decimal("30")`, `False`, `Decimal("1.80")`).
- New, parametrised over `""`, `"   "`, `"\t"`: a blank key in the environment loads equal to `load_settings()` with it unset. One more case through a `.env` file (`MILES_ANTHROPIC_API_KEY=`).
- New: a set key is returned unchanged by `get_secret_value()`, and is absent from `repr(settings)` and `str(settings)`.
- New, parametrised over both decimal variables and over `"0"`, `"-1"`, `"-0.01"`, `"NaN"`, `"Infinity"`, `""`, `"lots"`: `ValidationError`, whose `errors()` has exactly one entry with `loc == (field,)`. The key is set to the invented key in the same test, and it is absent from `str(error)` and `repr(error.errors())`.
- New: `"0.01"` and `"45.50"` are accepted for the cap, `"1.65"` for the rate, as exact `Decimal` values (no float rounding).
- New: `MILES_AI_HARD_STOP=true` loads `True`; `maybe` raises `ValidationError`.
- New: the environment beats a `.env` file for the key (one case, to show the secret field follows the same precedence).

`tests/conftest.py`: the loop becomes `if key.upper().startswith(("MILES_", "ANTHROPIC_"))`. The module docstring's first sentence says "no inherited `MILES_*` or `ANTHROPIC_*` environment variables" and gives the reason in a clause (a developer's own Claude key, address or logging switch can't reach a test).

`tests/test_isolation.py`: the module-scoped fixture `_outer_miles_port` is generalised (renamed, for example `_outer_variables`) to set and afterwards restore a small dict by hand: `MILES_PORT=9999`, `ANTHROPIC_API_KEY=<invented>`, `ANTHROPIC_BASE_URL=http://127.0.0.1:9`, `ANTHROPIC_LOG=debug`. It must save and restore whatever each variable held before, as the current one does for `MILES_PORT`, because `monkeypatch` can't be used at module scope. New tests:

- No name in `os.environ` starts with `ANTHROPIC_` when upper-cased.
- `load_settings().anthropic_api_key is None` (the outer `ANTHROPIC_API_KEY` is neither visible nor mistaken for MILES's key).

`tests/test_cli.py`, next to `test_any_other_bad_setting_is_named_but_its_value_is_not_shown`: with `MILES_ANTHROPIC_API_KEY` set to the invented key, `MILES_AI_MONTHLY_CAP_NZD=0` and `MILES_AI_NZD_PER_USD=-7.77`, `main(["serve"])` returns 1; stderr contains `MILES_AI_MONTHLY_CAP_NZD: ` and `MILES_AI_NZD_PER_USD: `, ends with the "Fix it" line, and contains neither `-7.77` nor the key; stdout is empty; `bind_socket` is patched to fail the test if reached, as the port test does.

### `docs/setup/claude-api-key.md`

Same shape as `docs/setup/calendar-credentials.md`: a title with the epic (`# Claude API key (ML-16)`), a short status line, the "everything goes in gitignored locations, never paste the value into chat, issues, PRs, code or tests" line, a what/where table, then numbered steps. Content:

1. Status: MILES reads the key from this task on; nothing calls Claude until the rest of #17 lands. Without a key MILES starts and runs normally.
2. Table: the key → `.env`: `MILES_ANTHROPIC_API_KEY`.
3. Steps: sign in to the Claude Console, add billing credit if the account has none (API use is billed separately from a Claude subscription), create an API key named "MILES", copy it once. If there is no `.env` at the repo root yet, `cp .env.example .env`. Paste the key after `MILES_ANTHROPIC_API_KEY=` (example line with an obviously invented value). Restart MILES: settings are read once at start.
4. A note that MILES reads only this variable: `ANTHROPIC_API_KEY` in the shell is ignored on purpose (scope §4.1 item 1).
5. "The other three settings": a table of `MILES_AI_MONTHLY_CAP_NZD`, `MILES_AI_HARD_STOP` and `MILES_AI_NZD_PER_USD` with default and meaning from scope §3.2, that the cap and the rate must be above 0, that each needs a restart, and that 1.80 is deliberately on the high side so spend is over-counted until the owner sets the real rate.
6. What a wrong value looks like: `MILES could not start: MILES_AI_MONTHLY_CAP_NZD: ...`.

`uv run ruff format --check` also checks Python blocks in Markdown; the guide uses `text` or untagged blocks for `.env` lines, never `python`.

### Other docs

- `README.md` "Settings": "It has three keys" becomes seven, with one bullet per new variable (default in brackets) and a link to the guide on the key's bullet. "Backend conventions": the "Tests never see real data" bullet says the fixture clears `MILES_*` and `ANTHROPIC_*`; the "How settings resolve" bullet gains one sentence (the key is a secret, a blank one means no key, a cap or rate of 0 or below stops the start).
- `docs/architecture.md`: "Three exist: ..." becomes the seven, and the "Tests" paragraph names `ANTHROPIC_*`.
- `docs/TESTING_AND_EVALUATION.md`, settings section, `cli` rows with synthetic values in a clean worktree: `.env.example` copied to `.env` prints the same new defaults as no `.env`; an invented key in `.env` isn't shown by `print(load_settings())`; `MILES_AI_MONTHLY_CAP_NZD=0 uv run miles serve` prints the named message and exits 1 without showing `0` as a value or creating a database; `ANTHROPIC_API_KEY=invented npm run check` passes.

### Key decisions and rejected alternatives

- **Blank key handled by a `mode="before"` field validator.** Rejected: `env_ignore_empty=True` in `model_config`. It would also turn a blank `MILES_PORT=` or `MILES_DB_PATH=` into the default instead of today's behaviour, which is outside this task, and it doesn't cover whitespace-only values.
- **`SecretStr | None`, not `SecretStr` with an empty default.** `None` makes "no key" one check for T4 (`settings.anthropic_api_key is None`), and an empty secret would be a second way of saying the same thing.
- **`Decimal` with `gt=0` and pydantic's default refusal of `NaN` and infinity.** Rejected: `float` (the issue says decimal, and T5/T6 multiply money). No upper bound and no rule on decimal places: the issue gives none.
- **No change to `cli.py`.** Its generic branch prints `MILES_<FIELD>: <pydantic message>`, which names the variable and shows no value. Rejected: hand-written sentences per setting as `MILES_PORT` has (not asked for; hard rule 3).
- **`hide_input_in_errors` not set.** The key can't fail validation from the environment (any string is valid), and a bad cap's error holds only the cap's own input. Setting it would change every existing error's text for no gain.
- **Only `ANTHROPIC_*` is cleared**, as the issue says. Stored sign-ins and other variable families are T4's concern: the client there is built only from an explicit key and address.

## Acceptance criteria

- [ ] `set(Settings.model_fields)` is exactly `db_path`, `private_dir`, `port`, `anthropic_api_key`, `ai_monthly_cap_nzd`, `ai_hard_stop`, `ai_nzd_per_usd`, and the pin test says so.
- [ ] Defaults: no key, cap `Decimal("30")`, hard stop `False`, rate `Decimal("1.80")`.
- [ ] A blank or whitespace-only `MILES_ANTHROPIC_API_KEY`, from the environment or a `.env` file, loads equal to the default settings.
- [ ] With an invented key set, `repr(settings)` and `str(settings)` don't contain it, and `get_secret_value()` returns it unchanged.
- [ ] A cap or rate of `0`, a negative number, `NaN`, `Infinity`, blank or a word raises `ValidationError` naming only that field; with an invented key set at the same time, the key is in neither `str(error)` nor `error.errors()`.
- [ ] `miles serve` with a cap of 0 exits 1 with `MILES could not start: MILES_AI_MONTHLY_CAP_NZD: ...` and shows neither the rejected value nor the key; the port is never bound.
- [ ] `.env.example` has exactly the seven variables, the key line is blank, and loading it equals the defaults.
- [ ] With `ANTHROPIC_API_KEY`, `ANTHROPIC_BASE_URL` and `ANTHROPIC_LOG` set outside a test, no `ANTHROPIC_*` name is in `os.environ` inside it, and they are restored after the module.
- [ ] `import miles.config` still reads nothing (existing subprocess test passes).
- [ ] `docs/setup/claude-api-key.md` exists with the variable's name, where to get a key, the restart and the three other settings; `docs/setup/calendar-credentials.md` is untouched.
- [ ] README settings list, the two README convention bullets, `docs/architecture.md` and the manual rows in `docs/TESTING_AND_EVALUATION.md` are updated.
- [ ] No real key, no content of the real `.env` and no personal data appears in any committed file.
- [ ] `src/miles/cli.py`, `src/miles/api/`, `pyproject.toml` and `uv.lock` are unchanged; no Claude client or use of the cap is added.
- [ ] Tests written and passing; `npm run check` passes locally; CI green.

## Design notes

**Data shape handed to later tasks.**

```text
settings.anthropic_api_key   SecretStr | None   None means "no key": T4 builds no client
settings.ai_monthly_cap_nzd  Decimal > 0, finite
settings.ai_hard_stop        bool
settings.ai_nzd_per_usd      Decimal > 0, finite
```

**Edge cases.**

- A `.env` line with a quoted blank (`MILES_ANTHROPIC_API_KEY="  "`) is whitespace-only after the file is parsed, so it is no key (probed).
- A key with spaces around it is kept as given; see the assumption below.
- `MILES_AI_HARD_STOP` accepts pydantic's usual spellings (`true`/`false`, `1`/`0`, `yes`/`no`, `on`/`off`, any case). The guide shows only `true` and `false`.
- `MILES_AI_MONTHLY_CAP_NZD=1e2` is accepted as 100. Nothing forbids it and the guide doesn't mention it.
- A blank cap or rate is an error, not the default. Only the key has the blank-means-unset rule, because only the key has a blank line in `.env.example`.
- `Settings` equality compares secrets by value, so tests that compare whole settings objects keep working.
- Windows environment names ignore case, so the fixture compares upper-cased names, as it already does for `MILES_`.
- `tests/test_isolation.py` changes `os.environ` by hand at module scope; if a developer really has `ANTHROPIC_API_KEY` set, the fixture must put their value back afterwards and must never print it (no assertion message may include a variable's value).

**Order of work.** Fixture and isolation tests first, then the fields and `.env.example` with the pins, then the CLI test, then docs. One PR.

## Open Questions

None blocks the build. Assumptions made in pipeline mode:

- ASSUMED: a non-blank key is stored exactly as given, without stripping surrounding whitespace (because the issue only says blank or whitespace-only counts as none, and trimming is behaviour nobody asked for).
- ASSUMED: `src/miles/cli.py` is not changed; a bad cap or rate is reported by its existing generic line `MILES_<FIELD>: <pydantic message>` (because that already names the variable and shows no value, and the issue lists `cli.py` only as a file to read).
- ASSUMED: `NaN`, infinite, blank and non-numeric caps and rates are refused along with 0 and below, using pydantic's defaults (because "decimal, > 0" can't hold for them and a cap of `NaN` would make every later comparison false).
- ASSUMED: no upper limit and no decimal-place rule on the cap or the rate (because the issue and scope §3.2 give only "> 0").
- ASSUMED: only variables starting with `ANTHROPIC_` are added to the fixture, not `CLAUDE_*` or others (because the issue and scope §4.1 item 9 name exactly `ANTHROPIC_*`).
- ASSUMED: `docs/architecture.md` and the settings section of `docs/TESTING_AND_EVALUATION.md` are updated as well as the README (because both state the number of settings and what the fixture clears, and would be wrong after this change).
- ASSUMED: the guide says keys come from the Claude Console under "API keys" and that API use is billed separately from a Claude subscription, without a step-by-step of the console's screens (because the console's layout isn't in the repo and changes; the executor should confirm the current address before writing it).
- ASSUMED: the guide carries a status line saying nothing calls Claude until the rest of epic #17 lands (because T2 merges before any client exists, and the calendar guide uses the same kind of status line).
- ASSUMED: the invented key in tests and docs is `sk-ant-invented-000` or similar, plainly fake (because hard rule 1 bans real credentials, and a realistic-looking one could trip secret scanners).
