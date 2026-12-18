# PR #210: Budget service (issue #91, epic #17 task T6)

## 1. Criticality
Criticality: med

- Technical risk: med. This is normal feature work in one new file, but every later Claude call will obey its answer. If it were wrong, MILES could keep spending past a hard stop, or refuse calls it should allow. Nothing calls it yet, so merging it can't spend or refuse anything, and reverting the PR would put things right. One gap: no automated test pins the exact start and end of the month in the computer's own time zone, which is the zone MILES will really use (§4.2).
- Design decisions: low. The owner sees no change until the AI service (T7, #92) uses it. The rules it will bring are in §3.
- Considered higher: high, because this is the spending limit for paid calls. It doesn't apply: the PR makes no call, writes nothing and moves no money, so a mistake would leave no damage after a revert. T7, which makes the paid calls, needs that question asked again.
- Criteria resting only on testing-table rows: 8

## 2. What was built

### 2.1 One answer to "may this Claude call go ahead?"

MILES already logs what each Claude call costs, and has a monthly cap (NZ$30 by default) and a hard-stop switch (off by default). Nothing yet turned those into a decision. This PR adds that, in `src/miles/ai/budget.py`, so every later AI feature gets the same answer from one place.

**Spend** is the total NZ dollar cost of the calls logged this calendar month. Calls that failed or whose real cost is unknown count too, at the worst-case cost logged for them, so spend errs high. The month starts and ends at local midnight on the 1st, in the computer's time zone.

**The state** follows from spend, the cap and the switch:

| State | When | Requests | Size limits |
|---|---|---|---|
| `normal` | under 80% of the cap | all go ahead | full |
| `warning` | 80% to under 100% | all go ahead; the UI can warn | full |
| `degraded` | 100% or more, hard stop off | background work that isn't essential is refused as `paused`; the rest go ahead, on Haiku only | reduced |
| `stopped` | 100% or more, hard stop on | all refused as `hard_stop` | reduced, but nothing is sent |

**Size limits** keep calls cheaper once the cap is reached:

| Limit | Full | Reduced |
|---|---|---|
| Earlier messages sent | 12 | 4 |
| Characters of earlier messages | 6,000 | 2,000 |
| Characters of the system document | 24,000 | 8,000 |
| Reply length, in tokens | 2,000 | 1,000 |

**A status for the UI** holds the month, spend, cap, percent used, state and whether the hard stop is on. No screen shows it yet.

### 2.2 Built vs. planned

Everything planned was built. The reviewer approved in one round and accepted two departures:

- **Whole-number arithmetic for the thresholds.** The plan used decimal multiplication and division. The results are the same, and the caller's decimal precision can't change them.
- **One clock reading.** The status and the spend figure share a private helper, so a status read at midnight on the 1st can't show one month's name with another month's spend.

The planned permanent-doc edits are left out of the PR on purpose. They are drafted in §6.

## 3. Design decisions

None takes effect in this PR. These are the money rules the owner will meet once T7 uses them, largest first.

### 3.1 With the hard stop off, the cap doesn't stop spending
Past NZ$30, the owner's own requests and essential background work still run, on Haiku with smaller limits, with no second ceiling. Only the hard stop makes the cap a real limit, and it is off by default. The issue and the epic scope chose this. `docs/TODO.md` already asks the owner to confirm both defaults.

### 3.2 The call that crosses the cap runs in full
The cost is known only after a call, so the cap can be passed by one call even with the hard stop on. The scope accepts this and puts it at about 0.2 US cents for a chat message.

### 3.3 Past the cap, a request for the better model is downgraded, not refused
This applies whoever sent it, including the owner. The planner read it from the scope's "Haiku only" (`ASSUMED:`). The alternative was to refuse, which would leave the owner without an answer.

### 3.4 Percent used is rounded down and can pass 100
The planner chose this (`ASSUMED:`) so the number never shows 80 or 100 before the state changes, and so the owner can see how far over the cap they are. Spend itself isn't rounded. This is an owner question in §6.4.

## 4. Technical notes

### 4.1 Choices that affect the money
- **Uncertainty counts as spend.** A fraction of a millionth of a dollar, which SQLite can store, is rounded up. Every outcome counts, including `unknown`.
- **Bad input raises an error instead of getting a guess.** An unknown state, origin or quality, or an owner request marked non-essential, raises `ValueError`. T7 must pass valid values, or the request fails.
- **The decision is only advice.** Nothing here blocks a call. T7 must ask before each call, use Haiku on `downgrade`, and hold its lock so that two calls can't both pass on the same reading.

### 4.2 Risks
- **The month follows the computer's clock and zone.** A wrong clock, or a move to a machine in another zone, shifts when the budget resets. Spend could then count towards the wrong month.
- **The default zone's exact boundaries have no automated test.** The fixed-zone tests do pin them, and another test covers the default zone mid-month. The reviewer checked the default by running the helper, and row 6 checks it on this computer. If it broke, calls made within hours of the 1st could land in the wrong month.
- **Spend is an estimate.** It depends on the price table and the fixed exchange rate. Claude's Console is the real bill.

### 4.3 Conventions
- It takes a `Settings` and an `Engine`, runs one read query, and writes and logs nothing. There is no new dependency, migration or index.
- Time is read through `miles.db.base.utc_now` at each call, so a test can replace the clock there.

## 5. To check before merging

Nothing needs a human check, and no row in §7 is `human`. The two owner questions in §6.4 don't block the merge, because both are easy to change later.

## 6. Proposed doc changes

For Finish & Cleanup. PRs #211 and #212 also edit `docs/architecture.md` and `docs/TODO.md`, so merge `main` first and keep both sides.

### 6.1 `docs/architecture.md`

Add straight after the `### AI costs` section:

```markdown
### Budget

`miles.ai.budget` decides whether a Claude call may go ahead and how big it may be. `budget_status(settings, engine)` returns the month, spend and cap in NZ dollars, percent used, state and hard-stop flag. `decide(state, origin=..., essential=..., quality=...)` returns go, downgrade (use Haiku) or refuse (`hard_stop` or `paused`), and `limits_for(state)` returns the size limits. It only reads and advises: the caller must ask before each call and obey the answer.

- **States.** `normal` is under 80% of `ai_monthly_cap_nzd`, `warning` is 80% to under 100%, and from 100% it is `degraded`, or `stopped` when `ai_hard_stop` is on. `degraded` refuses scheduled non-essential requests as `paused` and downgrades `high` ones. `stopped` refuses everything. With the hard stop off, owner and essential requests keep spending past the cap.
- **Limits.** `NORMAL_LIMITS` and `DEGRADED_LIMITS` are starting values, defined only here.
- **Spend** sums `cost_nzd_micros` over every `ai_call` row created in the local calendar month, whatever its outcome, so worst-case rows count. A fractional sum is rounded up.
- **Month.** It runs from local midnight on the 1st to the next one, in the computer's time zone, read on each call. Tests pass `zone` and patch `miles.db.base.utc_now`.
- **Exact thresholds.** Whole-number arithmetic only. `percent_used` is rounded down and can pass 100.
- **Overshoot.** Cost is known only after a call, so the call that crosses the cap runs at full size.
- **Bad input.** `decide` raises `ValueError` for an unknown value or an owner request marked non-essential.
```

Add to `## Hazards`, after the worst-case estimate bullet:

```markdown
- **The budget month follows the computer's clock and time zone.** A wrong clock, a zone change or a move to a machine in another zone shifts when the Claude budget resets, so calls near the 1st can count towards the wrong month.
```

### 6.2 `README.md`, "Backend conventions"

1. Correct the service-package rule in the **API** bullet, which leaves out a module that the guard test and `docs/architecture.md` allow. Replace "A service package imports, from MILES, only `miles.config`, `miles.db` and itself" with "A service package imports, from MILES, only `miles.config`, `miles.privatefiles`, `miles.db` and itself".
2. In the **Calling Claude** bullet, add before "Details:": "Take the budget state, the size limits and the go, downgrade or refuse decision from `miles.ai.budget`; never work them out elsewhere."

### 6.3 `docs/TESTING_AND_EVALUATION.md`

Add a section "Manual Budget Service Testing (dev/test-only)" with the next free number, and its Contents line. It holds the §7 script block and rows 1 to 7, without the number and Verified columns. It replaces no existing rows. Row 8 checks this PR once and needn't be kept.

### 6.4 `docs/TODO.md`, "Chat core (ML-16)"

In the entry on `nzd_per_usd`, replace "T6 (#91) and T7 (#92): don't filter" with "T7 (#92): don't filter". Then add:

```markdown
- **Owner to confirm how percent used is shown:** a whole number, rounded down, that can pass 100 (NZ$45.30 of a NZ$30 cap shows 151%). It is `percent_used` in `src/miles/ai/budget.py`. (From PR #210.)
- **Owner to review the Claude size limits once real chats exist.** Below the cap: 12 earlier messages, 6,000 characters of them, 24,000 characters of system document and 2,000 output tokens. Past it: 4, 2,000, 8,000 and 1,000. They are constants in `src/miles/ai/budget.py`. (From PR #210.)
- **Test gap: the budget month's exact start and end in the computer's own time zone.** `tests/test_ai_budget.py` pins both ends for fixed zones, but checks the default zone only mid-month. (From PR #210's review.)
```

## 7. Manual testing for this branch

Run in Git Bash from the worktree root after `npm run setup`. No row needs the app, a key or the internet. All calls are made up, and each run uses its own temporary database. The script sets its clock to 15 December 2026. Create it once:

```bash
mkdir -p "$TEMP/miles-issue91" && cat > "$TEMP/miles-issue91/probe.py" <<'PROBE'
# Runs the budget service on a throwaway database of made-up calls.
# Usage: probe.py status SPEND_MICROS on|off    status with the hard stop on or off, cap NZ$30
#        probe.py month                         which calls count, in the computer's own time zone
import sys
import tempfile
import time
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from sqlmodel import Session

from miles.ai.budget import budget_status, decide, limits_for
from miles.config import Settings
from miles.db import base, create_db_engine
from miles.db.ai_call import AICall
from miles.db.migrate import migrate_to_head

base.utc_now = lambda: datetime(2026, 12, 15, 12, tzinfo=UTC)


def midnight(year, month):
    # Local midnight on the 1st, from the operating system's own clock rules.
    return datetime.fromtimestamp(time.mktime((year, month, 1, 0, 0, 0, 0, 0, -1)), UTC)


with tempfile.TemporaryDirectory() as folder:
    settings = Settings(
        db_path=Path(folder) / "m.db", private_dir=Path(folder) / "private",
        ai_monthly_cap_nzd=Decimal("30"), ai_hard_stop=sys.argv[-1] == "on",
    )
    migrate_to_head(settings)
    engine = create_db_engine(settings)

    def add(micros, when):
        with Session(engine) as session:
            session.add(AICall(
                created_at=when, request_type="chat", origin="owner", essential=True,
                model="made-up", outcome="unknown", cost_usd_micros=0,
                cost_nzd_micros=micros, cost_is_estimate=True, nzd_per_usd=Decimal("1.80"),
            ))
            session.commit()

    if sys.argv[1] == "month":
        tick = timedelta(microseconds=1)
        start, end = midnight(2026, 12), midnight(2027, 1)
        for micros, when in ((1, start - tick), (10, start), (100, end - tick), (1000, end)):
            add(micros, when)
        status = budget_status(settings, engine)
        print(status.month, int(status.spend_nzd * 1_000_000))
    else:
        add(int(sys.argv[2]), base.utc_now())
        status = budget_status(settings, engine)
        print(status.state, f"{status.percent_used}%", f"spend={status.spend_nzd}", f"cap={status.cap_nzd}")
        limits = limits_for(status.state)
        print("limits", limits.history_messages, limits.history_chars, limits.document_chars, limits.max_output_tokens)
        for origin, essential in (("owner", True), ("scheduled", True), ("scheduled", False)):
            for quality in ("standard", "high"):
                d = decide(status.state, origin=origin, essential=essential, quality=quality)
                print(origin, "essential" if essential else "optional", quality, d.action, d.refusal or "")
    engine.dispose()
PROBE
```

`uv run` may first print a warning about `VIRTUAL_ENV`; ignore it. When finished: `rm -rf "$TEMP/miles-issue91"`.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Just under 80% of the cap, everything is allowed at full size | `uv run python "$TEMP/miles-issue91/probe.py" status 23999999 off` | `normal 79% spend=23.999999 cap=30`, then `limits 12 6000 24000 2000`, then six lines that all end in `go` | cli | ✅ auto: `normal 79% spend=23.999999 cap=30`, full limits, all six lines `go` |
| 2 | At exactly 80%, the state is a warning but nothing is restricted | `uv run python "$TEMP/miles-issue91/probe.py" status 24000000 off` | `warning 80% spend=24.000000 cap=30`, then `limits 12 6000 24000 2000`, then six lines that all end in `go` | cli | ✅ auto: `warning 80% spend=24.000000 cap=30`, full limits, all six lines `go` |
| 3 | Past the cap with the hard stop off, calls get smaller and cheaper, and optional background work pauses | `uv run python "$TEMP/miles-issue91/probe.py" status 45300000 off` | `degraded 151% spend=45.300000 cap=30`, `limits 4 2000 8000 1000`, `owner essential standard go`, `owner essential high downgrade`, `scheduled essential standard go`, `scheduled essential high downgrade`, `scheduled optional standard refuse paused`, `scheduled optional high refuse paused` | cli | ✅ auto: `degraded 151% spend=45.300000 cap=30`, `limits 4 2000 8000 1000`, all six decision lines as listed |
| 4 | The hard stop does nothing just under the cap | `uv run python "$TEMP/miles-issue91/probe.py" status 29999999 on` | `warning 99% spend=29.999999 cap=30`, then `limits 12 6000 24000 2000`, then six lines that all end in `go` | cli | ✅ auto: `warning 99% spend=29.999999 cap=30`, full limits, all six lines `go` |
| 5 | At exactly the cap with the hard stop on, everything is refused | `uv run python "$TEMP/miles-issue91/probe.py" status 30000000 on` | `stopped 100% spend=30.000000 cap=30`, then `limits 4 2000 8000 1000`, then six lines that all end in `refuse hard_stop` | cli | ✅ auto: `stopped 100% spend=30.000000 cap=30`, `limits 4 2000 8000 1000`, all six lines `refuse hard_stop` |
| 6 | The month starts and ends at midnight in this computer's own time zone | `uv run python "$TEMP/miles-issue91/probe.py" month` | `2026-12 110`. The script logs four calls: 1 just before the month, 10 at its first instant, 100 at its last and 1000 just after. Only the middle two count | cli | ✅ auto: printed `2026-12 110` |
| 7 | An owner request marked non-essential is an error, not a guess | `uv run python -c "from miles.ai.budget import decide; decide('normal', origin='owner', essential=False, quality='standard')" 2>&1 \| tail -1` | `ValueError: an owner request is always essential` | cli | ✅ auto: printed `ValueError: an owner request is always essential` |
| 8 | The branch changes no shared code, migration or dependency | `git fetch -q origin; git diff --name-only origin/main...HEAD -- src tests pyproject.toml uv.lock` | Exactly two lines: `src/miles/ai/budget.py` and `tests/test_ai_budget.py` | cli | ✅ auto: exactly the two expected files listed |

### Verification run
- Commit: afaaaa2 · Date: 2026-12-18 · Result: PASS
- ✅ 8 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Recommendation

**Ready to merge?** Yes, once Verify has passed the rows in §7. The review is approved, CI is green, and nothing uses the module until T7.

**Suggested further changes?** None needed on this branch. The missing default-zone boundary test is small and is recorded in §6.4.
