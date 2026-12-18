# Budget service: month-to-date spend, the four states and the limits per state

Issue #91, task T6 of epic #17. Scope: `plan/epics/issue-17-miles-chat-core/scope.md` §3.5, §3.4 (step 2 and "Typed failures"), §6.3 items 17 to 20, §6.7 items 39 and 50, §7.1 "Cost".

## Problem statement

MILES logs every Claude call and its cost in `ai_call` (#90), and has a monthly cap and a hard-stop switch in `Settings` (#87). Nothing yet turns those into an answer to "may this call go ahead, and how big may it be?". Every later AI caller needs the same answer, so it is worked out in one place: `miles.ai.budget`.

This task builds that module as pure reads. The AI service (T7, #92) calls it before each Claude call, the budget route (T8, #93) returns its status, and the context builders (T10, T11) take their size limits from it.

## Requirements

### Functional

1. **Month.** The current month is the calendar month, in a given time zone, that holds the current time. The current time comes from `miles.db.base.utc_now`, looked up on each call so a test can patch it. The zone is a parameter; left out, it is the computer's local zone as the operating system reports it. No `tzdata` dependency and no time zone setting.
2. **Spend.** Month-to-date spend is the sum of `cost_nzd_micros` over every `ai_call` row whose `created_at` falls in the current month: from the month's first local midnight (inclusive) to the next month's first local midnight (exclusive). Every row counts, whatever its outcome and whether or not `cost_is_estimate` is set, so worst-case rows are included. No rows gives 0.
3. **State**, from spend, `ai_monthly_cap_nzd` and `ai_hard_stop` only:
   - `normal`: spend under 80% of the cap.
   - `warning`: 80% or more, under 100%.
   - `degraded`: 100% or more, hard stop off.
   - `stopped`: 100% or more, hard stop on.
   The comparison is exact (integers and `Decimal`), never floating point. The hard stop has no effect under 100%.
4. **Limits.** One frozen value per state, defined as named starting values in one place:

   | Limit | `normal` / `warning` | `degraded` |
   |---|---|---|
   | Earlier messages sent | 12 | 4 |
   | Characters of earlier messages | 6,000 | 2,000 |
   | Characters of system document | 24,000 | 8,000 |
   | Output limit (`max_tokens`) | 2,000 | 1,000 |

5. **Decision.** A pure function of the state and a request's `origin` (`owner` or `scheduled`), `essential` and `quality` (`standard` or `high`):

   | State | Request | Decision |
   |---|---|---|
   | `normal`, `warning` | any | go ahead |
   | `degraded` | scheduled, not essential | refuse, `paused` |
   | `degraded` | owner, or scheduled essential; `high` | downgrade (use Haiku) |
   | `degraded` | owner, or scheduled essential; `standard` | go ahead |
   | `stopped` | any | refuse, `hard_stop` |

6. **Status for the UI.** One value holding: the month, spend in NZ dollars, the cap in NZ dollars, percent used, the state, and whether the hard stop is on.
7. **Pure reads.** The module writes nothing to the database, makes no Claude call, and never calls `load_settings()`. It takes a `Settings` and an `Engine`.

### Non-functional

- **Never undercount.** If the database sum isn't a whole number (SQLite stores a fractional `cost_nzd_micros` unchanged, `docs/TODO.md`), it is rounded up.
- **No SQL on `nzd_per_usd`.** The module doesn't read, filter or order by that column at all (`DecimalText` compares as text in SQL).
- **Privacy.** Nothing is logged. The module reads only cost and time columns.
- **Speed.** One aggregate query per status read. No index is added (the table is small; an index is a migration and isn't asked for).
- **Layering.** Imports from MILES only `miles.config` and `miles.db`; `tests/test_ai_imports.py` already checks every file in the package. No import of `miles.ai.client` or `anthropic`.
- **Manual steps (hard rule 7), accessibility:** none. This task has no UI, command or setting.
- **Tests use synthetic data only**, on the isolated database from `tests/conftest.py`.

## Proposed implementation

### Files

| File | Change |
|---|---|
| `src/miles/ai/budget.py` | New. The whole feature. |
| `tests/test_ai_budget.py` | New. All tests for it. |
| `docs/architecture.md` | New `### Budget` subsection under "Conventions for later epics", placed straight after `### AI costs`. One line added to hazards (month follows the computer's clock and zone). |
| `README.md` | One sentence in "Backend conventions" pointing callers at `miles.ai.budget` for the state and limits. |
| `docs/TODO.md` | In the `nzd_per_usd` entry, drop "T6 (#91) and" so it names T7 only. Add any new owner decisions from "Open questions" below. |

No other file changes. In particular, **no edit to `src/miles/ai/__init__.py`, `tests/test_ai_imports.py`, `tests/conftest.py`, `src/miles/db/` or `pyproject.toml`**: #95 and #96 are working in `src/miles/ai/` at the same time, and none of these edits is needed. The doc edits are each one self-contained block.

### `miles.ai.budget` (names are binding for T7 and T8; internals are a guide)

```python
State = Literal["normal", "warning", "degraded", "stopped"]
Origin = Literal["owner", "scheduled"]
Quality = Literal["standard", "high"]
Action = Literal["go", "downgrade", "refuse"]
Refusal = Literal["hard_stop", "paused"]

WARNING_PERCENT = 80


@dataclass(frozen=True)
class Limits:
    history_messages: int
    history_chars: int
    document_chars: int
    max_output_tokens: int


NORMAL_LIMITS = Limits(12, 6_000, 24_000, 2_000)
DEGRADED_LIMITS = Limits(4, 2_000, 8_000, 1_000)


@dataclass(frozen=True)
class Decision:
    action: Action
    refusal: Refusal | None  # set only when action is "refuse"


@dataclass(frozen=True)
class BudgetStatus:
    month: str  # "2026-12", the local calendar month
    spend_nzd: Decimal  # exact: micros / 1_000_000
    cap_nzd: Decimal  # as configured
    percent_used: int  # rounded down; can pass 100
    state: State
    hard_stop: bool


def state_for(spend_nzd_micros: int, cap_nzd: Decimal, hard_stop: bool) -> State: ...
def limits_for(state: State) -> Limits: ...
def decide(
    state: State, *, origin: Origin, essential: bool, quality: Quality
) -> Decision: ...
def month_spend_nzd_micros(engine: Engine, *, zone: tzinfo | None = None) -> int: ...
def budget_status(
    settings: Settings, engine: Engine, *, zone: tzinfo | None = None
) -> BudgetStatus: ...
```

Approach:

- **Clock.** `from miles.db import base`, then `base.utc_now()` inside the function. Not `from miles.db import utc_now`: that binds the function at import, so patching `miles.db.base.utc_now` would have no effect.
- **Month bounds.** `local = now.astimezone(zone)` (with `zone=None`, `astimezone()` uses the system zone). The month label is `f"{local.year:04d}-{local.month:02d}"`. Start is local midnight on the 1st; end is local midnight on the 1st of the next month (December rolls to January of the next year). With a zone given, each is `datetime(y, m, 1, tzinfo=zone)`; with none, a naive `datetime(y, m, 1).astimezone()`, which Python reads as system local time. Each bound gets its own offset this way, so a daylight-saving change inside the month is handled. Both are then aware datetimes, which `UTCDateTime` requires when binding.
- **Query.** One statement in a short `Session(engine)` that is closed before returning and never committed: `select(func.sum(AICall.cost_nzd_micros)).where(AICall.created_at >= start, AICall.created_at < end)`. `None` becomes 0; a non-integer result is rounded up with `math.ceil`.
- **State.** `cap_micros = cap_nzd * 1_000_000` as a `Decimal`. `spend >= cap_micros` gives `stopped` or `degraded`; else `spend * 100 >= WARNING_PERCENT * cap_micros` gives `warning`; else `normal`.
- **Percent.** `int(spend * 100 / cap_micros)` rounded down in `Decimal`, not capped at 100. Rounding down means the number shown is 80 or more exactly when the state is `warning` or beyond, and 100 or more exactly when the cap is reached. The state is always taken from the exact comparison, never from this number.
- **Limits.** `normal` and `warning` give `NORMAL_LIMITS`; `degraded` and `stopped` give `DEGRADED_LIMITS`.
- **Decision.** As the table in requirement 5. `decide` raises `ValueError` for an unknown `state`, `origin` or `quality`, and for `origin="owner"` with `essential=False` (the `ai_call` table's `owner_is_essential` check refuses that row anyway).
- `budget_status` reads `settings.ai_monthly_cap_nzd` and `settings.ai_hard_stop`, calls `month_spend_nzd_micros`, and builds the status. T7 gets the state from `budget_status(...).state`, then calls `decide` and `limits_for`.

### Tests (`tests/test_ai_budget.py`)

A `db` fixture as in `tests/test_db_ai_call.py` (`migrate_to_head`, then the `engine` fixture), a row helper like that file's `_call` taking `created_at` and `cost_nzd_micros`, and `monkeypatch.setattr("miles.db.base.utc_now", ...)` for the clock. `Settings(ai_monthly_cap_nzd=..., ai_hard_stop=...)` is built directly. Fixed zones are `timezone(timedelta(hours=13))` and one negative offset.

1. Cap NZ$30: rows totalling 79% (23,700,000 micros), 80% and 100% give `normal`, `warning`, `degraded`; one micro under 80% and under 100% stay `normal` and `warning`; over 100% is `degraded`. With the hard stop on: `stopped` at 100% and above, `warning` just under.
2. Month boundary at UTC+13 with the clock mid-December: rows one microsecond before and exactly at `2026-11-30T11:00:00Z` (excluded, included); a row at `2026-12-31T10:59:59Z` (included). With the clock moved to `2026-12-31T12:00:00Z`, the month is `2027-01` and only rows from `2026-12-31T11:00:00Z` count. The same shape at a negative offset. Rows from the month before and the same month a year earlier don't count.
3. Every outcome in `OUTCOMES` and both values of `cost_is_estimate` count towards spend.
4. An empty table gives spend 0, `normal`, percent 0.
5. A fractional `cost_nzd_micros` (written with raw SQL) is rounded up.
6. With `zone` left out, the status's month equals the patched time's month in the system zone (clock set mid-month so the result is the same in every zone).
7. `decide`, parametrised over every state, origin, `essential` and quality: the table in requirement 5, including the three cases the issue names for `degraded` and "everything refused" for `stopped`. `ValueError` for bad values and for a non-essential owner request.
8. `limits_for` gives the eight figures above; `Limits`, `Decision` and `BudgetStatus` are frozen.
9. `budget_status` fields: month label, `spend_nzd` as an exact `Decimal`, `cap_nzd`, `percent_used` rounded down (79.99% shows 79) and above 100 when over the cap, `hard_stop` from the settings.
10. Pure reads: after `budget_status`, every `ai_call` row (including `updated_at`) is unchanged and the count is the same; `load_settings` patched to raise is never hit; `imported_names` for `budget.py` holds no `miles.ai.client`, `anthropic` or `miles.privatefiles`.

### Alternatives rejected

- **Filtering the month in Python** (read all rows, convert each `created_at`): reads the whole table on every call for nothing; two UTC bounds give the same answer in SQL.
- **SQLite date functions with `'localtime'`:** can't take a test zone, and ties the result to SQLite's own zone handling.
- **`zoneinfo` named zones:** needs `tzdata` on Windows (scope §6.3 item 18).
- **A `Budget` class holding settings and engine:** nothing here has state; plain functions are easier for T7 and T8 to call and to test. T8 can still put whatever it likes on `app.state`.
- **Taking a `Session`:** T7 must have no transaction open while Claude is called; an engine-taking function opens and closes its own read, so it can't leave one open.
- **`decide` raising `BudgetRefused`:** the issue says the function returns the decision; the typed failure belongs to T7's service (scope §3.4).
- **Returning a model ID from `decide`:** the model mapping (`standard` is Haiku, `high` is Sonnet) is T7's; the decision only says "downgrade".
- **Percent as a float or capped at 100:** a float can show 80 while the state is still `normal`; a cap hides how far over the owner is.
- **Adding `miles.ai.budget` to the subprocess import test in `tests/test_ai_imports.py`:** a shared line that #95 and #96 may also touch; the file-scanning guard in the same test file already covers the new module.

## Acceptance criteria

- [ ] `src/miles/ai/budget.py` exists with the names in "Proposed implementation"; the eight limit figures and the 80% threshold are named constants in that one file.
- [ ] Synthetic rows at 79%, 80% and 100% of the cap give `normal`, `warning`, `degraded`; with the hard stop on, 100% gives `stopped`.
- [ ] Rows from last month aren't counted; rows either side of the local month boundary in a fixed non-UTC zone are counted correctly, at both ends of the month.
- [ ] Worst-case rows (`cost_is_estimate` true, any outcome) are counted.
- [ ] In `degraded`: a `high` request is downgraded, a scheduled non-essential request is refused as `paused`, owner and scheduled essential requests go ahead. In `stopped`, every request is refused as `hard_stop`.
- [ ] The status holds month, spend and cap in NZ dollars, percent used, state and the hard-stop flag.
- [ ] Every test controls the clock by patching `miles.db.base.utc_now`.
- [ ] The module writes nothing, calls nothing outside the database, never calls `load_settings()`, and never touches `nzd_per_usd`.
- [ ] No change to `src/miles/ai/__init__.py`, `tests/test_ai_imports.py`, `tests/conftest.py`, any migration or `pyproject.toml`; no new dependency.
- [ ] Tests written and passing (`npm run test`); `npm run lint` clean; CI green.
- [ ] Permanent docs updated: `docs/architecture.md` (Budget subsection, hazard line), `README.md` (one sentence), `docs/TODO.md` (entry narrowed to T7; owner decisions added).

## Design notes

- **Worked boundary (UTC+13).** Local December 2026 runs from `2026-11-30T11:00:00Z` (inclusive) to `2026-12-31T11:00:00Z` (exclusive).
- **Units.** `cost_nzd_micros` is millionths of an NZ dollar. NZ$30 is 30,000,000 micros; 80% is 24,000,000.
- **The crossing call.** The state is read before a call and cost is known after, so the call that crosses the cap runs at full size (scope §3.5). Nothing here tries to predict it.
- **Stored datetimes.** `UTCDateTime` stores naive UTC in one fixed text format, so `>=` and `<` on `created_at` compare correctly in SQLite. Bounds must be timezone-aware or the type raises.
- **System zone edge cases (documented, not handled).** A wrong system clock, a zone change, or a move to a box in another zone (#16) shifts the month boundary (scope §6.7 item 50). On Windows, Python applies the current daylight-saving rules to past dates. A zone whose daylight-saving change falls at midnight on the 1st would move the boundary by an hour; New Zealand's doesn't.
- **A clock set backwards** can leave rows dated after the current month's end; the upper bound leaves them out of this month, and they count in their own month.
- **Read while T7 writes.** T7 holds a process-wide lock around read-then-insert, so the budget read needs no locking of its own.

### Where main differs from the scope text

- Scope §3.1 says `miles.ai` may import only `miles.config`, `miles.db` and itself. Main's guard (`tests/test_ai_imports.py`) and `docs/architecture.md` also allow `miles.privatefiles`. Main wins; this module doesn't need it.
- `README.md` "Backend conventions" still says a service package imports only `miles.config`, `miles.db` and itself, which disagrees with the guard and `docs/architecture.md`. Not changed here (unrelated to this task); reported for a later tidy.
- Scope §3.4 lists `BudgetRefused` among the service's typed failures. It doesn't exist on main, and this task doesn't add it: `decide` returns the refusal and T7 raises the failure.

### Assumptions

- ASSUMED: the functions take an `Engine`, not a `Session` (because the package convention on main is "takes a `Settings` and an `Engine`", and it keeps T7's "no transaction open while sending" rule safe).
- ASSUMED: plain module functions, no class (because nothing holds state and hard rule 3 says no extra abstractions).
- ASSUMED: the month is bounded at both ends (because the issue says "created in the current calendar month", and a clock set backwards could leave later rows).
- ASSUMED: a non-integer sum is rounded up (because SQLite keeps a fractional cost unchanged and spend must never be undercounted).
- ASSUMED: `percent_used` is a whole number rounded down and not capped at 100 (because it then never shows 80 or 100 before the state changes, and the owner should see how far over the cap they are).
- ASSUMED: `spend_nzd` is the exact `Decimal`, unrounded, and `month` is a `"YYYY-MM"` string (because rounding for display belongs to the route and UI in T8 and T20, and a string needs no further conversion to JSON).
- ASSUMED: `limits_for("stopped")` gives the degraded limits (because every call is refused there anyway, and the smaller figures are the safe answer if a caller asks).
- ASSUMED: in `degraded`, a `high` request that is allowed is always downgraded, whoever sent it (because scope §3.5 says "Haiku only").
- ASSUMED: `decide` raises `ValueError` for an owner request marked non-essential and for unknown values (because the table's own check refuses that row, and guessing a decision for bad input could let a call through).
- ASSUMED: `decide` returns a decision and never raises `BudgetRefused`, and returns no model ID (because the issue says "returns", and both the typed failure and the model mapping are T7's).
- ASSUMED: the system zone is read on every call, not once at start (because it costs nothing and follows a zone change without a restart).
- ASSUMED: no index on `ai_call.created_at` (because it needs a migration, the table is small, and the issue doesn't ask for one).
- ASSUMED: `tests/test_ai_imports.py` is left alone (because its file scan already covers the new module, and #95 and #96 may edit the same lines).
- ASSUMED: base branch is `origin/main`, not `dev` (because the pipeline brief says so and the repo has no `dev` flow for this epic).

## Open questions

None block the work. For the owner to confirm later (to be added to `docs/TODO.md`):

1. Is a whole-number percent, rounded down and allowed to pass 100, what the spend line should show?
2. Are the starting limits (12 / 4 messages, 6,000 / 2,000 and 24,000 / 8,000 characters, 2,000 / 1,000 output tokens) right once real chats exist? They are constants in `src/miles/ai/budget.py`.
