# Summary: AI service, one logged and budget-checked Claude call

PR #222, issue #92 (task T7 of epic #17). Reviewed head: `a727753`. One review round, APPROVED. CI is green on that commit.

## 1. Criticality
Criticality: med

- Technical risk: med. This is the only code path that will make paid Claude calls. A mistake here could send a call without logging it, send after a refusal, or miscount spend, and reverting the PR would not give that money back. But no such damage can happen from merging this PR: nothing calls the service, no real client is built until #93, and no row is written to the owner's database. Until then, reverting puts everything right. It is med because it is shared code that all later AI features depend on, it changes a setting's default, it changes the time zone of every backend test in CI, and some criteria rest on manual rows.
- Design decisions: low. The owner can't see or use any of it yet. The budget states and the move to Haiku past the cap were settled earlier (PR #210), and this PR only carries them out. The one changed default (§3.1) was the owner's choice.
- Considered higher: high, for money ("automated paid calls without a spending limit"). It does fit what this code will do: by default, owner and essential calls have no hard limit. It doesn't apply to this merge, because no paid call can be made yet. The task that connects the real client (#93) must be rated afresh on this point (§6.2).
- Criteria resting only on testing-table rows: 8, 9

## 2. What was built, compared with the plan

### 2.1 One way to call Claude

MILES already had a Claude client, a price table, a monthly budget and a call log, but nothing joined them. Each feature would have had to repeat the same steps, and one mistake could have spent money without a record. There is now one entry point, `AIService.call` in `src/miles/ai/service.py`, and later features must use it. It works like this:

1. If no API key is set up, it stops with a "no key" failure. A malformed request also stops here.
2. It waits for its turn. Only one Claude call runs at a time in the whole process, so two calls can't both claim the last of the budget.
3. It reads the month's spend. The budget allows the call, moves it to the cheaper Haiku model, or refuses it.
4. It writes a log row with an estimated cost, before anything is sent. If that write fails, nothing is sent.
5. It sends the request once, with no retry. The database isn't held open during the wait.
6. It replaces the estimate with the real cost and returns the reply.

Nothing is sent or logged when the key is missing, the request is malformed, the budget refuses or the model has no known price.

### 2.2 When a call goes wrong

A failure that proves Claude billed nothing (key rejected, request rejected, rate limited) is logged at zero. Any other failure, such as a timeout, may have been billed, so the row keeps the estimate and is marked as one. The caller always gets one of a few known failure types, without prompt text, reply text or the key.

If MILES is closed or crashes during a call, the row is left as "started". A startup sweep, `sweep_started_calls`, marks such rows "unknown" and keeps their estimated cost. Nothing runs the sweep yet; #93 will.

### 2.3 The month boundary is now properly tested

The budget resets at local midnight on the 1st. The old tests would still have passed if that had wrongly become UTC, because CI runs in UTC. New tests compare every month of 2026 and 2027 with the operating system's own clock, and CI now runs the backend tests in `Pacific/Auckland`. Another test fails if CI ever falls back to UTC.

### 2.4 Divergence from the plan

None of substance. The plan asked the executor to look for other stop reasons that mean a cut-off reply; one was found and recorded, not handled (§4.3). There is no migration and no new dependency.

## 3. Design decisions

None that the owner can see yet. Two owner decisions of 2026-12-19 are carried out here.

### 3.1 The default exchange rate is NZ$1.90 per US$1

It was 1.80. Every NZ-dollar cost is now about 5.6% higher, so the cap is reached slightly sooner. A rate set in `.env` still wins.

### 3.2 No hard stop at the cap by default

The default was already off, and the owner confirmed it. Past the cap, the owner still gets answers, from Haiku and at most 1,000 tokens long, and nothing limits how many. Non-essential scheduled calls are paused. The owner watches the spend. Setting `MILES_AI_HARD_STOP=true` refuses every call at the cap instead.

### 3.3 Details the planner filled in

These are `ASSUMED:` lines in the plan:

- The service lowers an over-long output request to the budget's limit instead of refusing it.
- It doesn't limit input. Prompt assembly (#96) does that.
- Refused calls leave no log row.

## 4. Technical notes and risks

### 4.1 The cost estimate is not a true upper bound

Scope §3.4 sets the input estimate at one token per three characters. Emoji, digits, symbols and rarer scripts can use more tokens than that, so a call can cost more than its estimate.

The reviewer found that the estimate never gates a call: the budget decision uses only spend already logged. Real usage replaces the estimate when a reply arrives. It stays only when a reply is lost. At today's size limits, the reviewer put the possible under-count at about 4 US cents for a lost Sonnet reply and about 0.2 US cents for a lost Haiku one. The owner would see a month's spend slightly too low, by that much per lost reply.

### 4.2 Two inaccurate statements

The reviewer found both. Neither changes behaviour.

- The `worst_case_cost` docstring in `src/miles/ai/pricing.py` says "The most a request can cost". §4.1 shows that it isn't. The text predates this PR. A follow-up is drafted in §6.2.
- `docs/architecture.md` says "Unknown bills count high" and doesn't say that a timed-out call can stay under-counted. A correction is drafted in §6.1.

### 4.3 One kind of cut-off reply is recorded as ok

Claude can stop because the conversation filled its context window (`model_context_window_exceeded`). The service records that as `ok`, so the owner could get half an answer with no warning. Today's size limits are far too small to reach it. **It must be fixed before long prompts are allowed.** `docs/TODO.md` already has the entry.

### 4.4 Waiting has no time limit

A call waits for its turn with no timeout. Each call ahead of it is bounded by the client's 60-second timeout, so if Claude is slow, a second request could seem to hang for about a minute per call ahead.

### 4.5 A paid reply can be lost

If the database fails just after the reply arrives, for example because another program has it locked, the reply is lost and the caller gets a database error. The row keeps the worst-case cost, so the spend still counts. The owner would have paid for an answer they never see.

### 4.6 One process only

The "one at a time" rule covers one MILES process. Two windows, or a script beside the app, on the same database could both pass the same budget check. This is in the Hazards list in `docs/architecture.md`.

### 4.7 Not yet proved against the real Claude

Every test uses a stand-in. The first real call comes after #93. Prices are also held in code and go stale if Anthropic changes them.

## 5. Check before merging

- **Section number.** This branch adds manual testing section 27 to `docs/TESTING_AND_EVALUATION.md`. PRs #212 and #221 merged first and took 25 and 26, so it was renumbered from 25, with its Contents entry and link. Recheck it only if another PR merges first.
- **Shared docs.** #212 and #221 also changed `docs/architecture.md` and `docs/TODO.md`. `main` (`5395b6e`) has been merged into this branch and the conflicts are resolved.
- **Owner, not blocking:** is it acceptable to lose a paid reply when the database fails (§4.5), or should the reply be returned anyway?
- **Owner, not blocking:** if your own `.env` sets `MILES_AI_NZD_PER_USD`, the new default doesn't apply. Change or remove that line to use 1.90.

## 6. Proposed doc changes

The branch already updates the README, the architecture page, the key setup guide, the testing record and the TODO list. These are extra. Finish & Cleanup applies them.

### 6.1 docs/architecture.md

In "AI service", replace the "Unknown bills count high" bullet with:

> - **Unknown bills keep the estimate.** A failure that may have been billed, or any unexpected error, keeps the worst-case estimate with `cost_is_estimate` true. The estimate is not a true upper bound (one input token per three characters), so a call that timed out or was cut off can stay slightly under-counted: by about 4 US cents on Sonnet and 0.2 on Haiku at today's size limits. One that proves nothing was billed costs 0. If the final update fails, the reply is lost, the database error is raised and the row stays `started`.

In "Hazards", replace the last sentence of "The worst-case estimate can be too low for unusual text" ("A budget check could then let through a call that goes slightly over the cap.") with:

> The estimate never gates a call, and real usage replaces it when a reply arrives. If the reply is lost, the estimate stays, so the month's spend can be slightly too low.

In the opening paragraph about `miles.ai.pricing`, replace "`worst_case_cost` estimates the most a call could cost before it's sent. Both return whole US and NZ micro-dollars, always rounded up, so spend is never undercounted." with:

> `worst_case_cost` estimates a call's cost before it's sent, assuming the full output limit; it isn't a true upper bound (see Hazards). Both return whole US and NZ micro-dollars, always rounded up.

### 6.2 docs/TODO.md, under "Chat core (ML-16)"

> - **Correct the `worst_case_cost` docstring.** In `src/miles/ai/pricing.py` it says "The most a request can cost", but one token per three characters is an estimate, and unusual text can cost more. Say so there, and check the module docstring's "never undercounted" too. (From PR #222's review.)
> - **T8 (#93): rate its criticality afresh.** It connects the real client to `miles.ai.service`, so it is the first task that can spend money. By default nothing limits owner and essential calls past the cap. (From PR #222.)
> - **Owner to decide: return the reply when its final log update fails?** Today the reply is lost, the caller gets the database error, and the worst-case cost is kept. (From PR #222.)
> - **Waiting for the AI lock has no timeout.** Each call ahead can take up to the client's 60-second timeout. Decide whether a waiting caller should give up, before scheduled calls exist. (From PR #222.)

The entry about `model_context_window_exceeded` is already on the branch. Keep it.

### 6.3 docs/TESTING_AND_EVALUATION.md

Rows 1 to 6 below are already in section 27. Add row 7 to it. Rows 8 to 10 are checks for this PR only and don't need to be kept. The existing AI settings row already expects `1.90` on this branch.

## 7. Manual testing for this branch

No row makes a real Claude call, needs a key or touches the owner's database. Rows 1 to 6 use a stand-in for Claude and a temporary database that is deleted after each run. Row 7 opens no database, and row 10 uses pytest's temporary ones.

Run in Git Bash from the worktree root after `npm run setup`, with no `MILES_*` variables set. Create the script from the testing record once:

```bash
sed -n '/^mkdir -p "$TEMP.miles-issue92"/,/^PROBE$/p' docs/TESTING_AND_EVALUATION.md > "$TEMP/make-issue92.sh"
bash "$TEMP/make-issue92.sh"
```

When finished: `rm -rf "$TEMP/miles-issue92" "$TEMP/make-issue92.sh"`. A `VIRTUAL_ENV` warning from `uv` can be ignored. Costs in the `row` lines are millionths of an NZ dollar; the last number is 1 for an estimate and 0 for a final cost.

| Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|
| 1. A call under the cap uses the model asked for and is logged at its real cost | `uv run python "$TEMP/miles-issue92/probe.py" 0 off ok` | `sent to claude-sonnet-5-5 with output limit 2000`, `result ok claude-sonnet-5-5 downgraded False`, `row claude-sonnet-5-5 ok None 7600 0` | cli | ✅ auto: sent to Sonnet with limit 2000, `downgraded False`, row `ok None 7600 0` |
| 2. Past the cap with the hard stop off, the owner still gets an answer, from Haiku and shorter | `uv run python "$TEMP/miles-issue92/probe.py" 30000000 off ok` | `sent to claude-haiku-5-5 with output limit 1000`, `result ok claude-haiku-5-5 downgraded True`, `row claude-haiku-5-5 ok None 380 0` | cli | ✅ auto: sent to Haiku with limit 1000, `downgraded True`, row `ok None 380 0` |
| 3. With the hard stop on, nothing is sent or logged | `uv run python "$TEMP/miles-issue92/probe.py" 30000000 on ok` | Only `BudgetRefused the Claude budget refused this call (hard_stop)` | cli | ✅ auto: only the `BudgetRefused ... (hard_stop)` line, no `sent` or `row` line |
| 4. A timeout may have been billed, so the estimate is kept | `uv run python "$TEMP/miles-issue92/probe.py" 0 off timeout` | `sent to claude-sonnet-5-5 with output limit 2000`, `AIUnavailable Claude is unavailable (unreachable: APITimeoutError)`, `row claude-sonnet-5-5 error APITimeoutError 38380 1` | cli | ✅ auto: `unreachable: APITimeoutError`, row `error APITimeoutError 38380 1` |
| 5. A rejected key costs nothing | `uv run python "$TEMP/miles-issue92/probe.py" 0 off auth` | `sent to claude-sonnet-5-5 with output limit 2000`, `AIUnavailable Claude is unavailable (auth: AuthenticationError)`, `row claude-sonnet-5-5 error AuthenticationError 0 0` | cli | ✅ auto: `auth: AuthenticationError`, row `error AuthenticationError 0 0` |
| 6. A call cut off halfway is marked unknown by the startup sweep and keeps its estimate | `uv run python "$TEMP/miles-issue92/probe.py" 0 off crash` | `sent to claude-sonnet-5-5 with output limit 2000`, `KeyboardInterrupt`, `swept 1`, `row claude-sonnet-5-5 unknown None 38380 1` | cli | ✅ auto: `KeyboardInterrupt`, `swept 1`, row `unknown None 38380 1` |
| 7. With no key set up, the call fails before it reads a database | `uv run python -c "from miles.ai.service import AIService; AIService(None, None).call(None)"` | A traceback whose last line is `miles.ai.service.NoApiKey: no Claude API key is set` | cli | ✅ auto: last line `miles.ai.service.NoApiKey: no Claude API key is set` |
| 8. The setup files and docs state the new default rate | `grep -c 'NZD_PER_USD.*1\.90' .env.example README.md docs/setup/claude-api-key.md; grep -c 'Both runs print exactly .None 30 False 1\.90' docs/TESTING_AND_EVALUATION.md` | `.env.example:1`, `README.md:1`, `docs/setup/claude-api-key.md:1`, then `1` | cli | ✅ auto: all three files count 1, then `1` |
| 9. No migration or table change is added | `git diff --name-only origin/main...HEAD -- src/miles/db src/miles/migrations; echo done` | Only `done` | cli | ✅ auto: only `done`; `origin/main` matched the remote (`5395b6e`) and both folders exist |
| 10. Calls run one at a time, two calls can't share the last of the budget, and cut-off or declined replies are reported as such | `uv run pytest tests/test_ai_service.py -q -k "one_at_a_time or last_room or stop_reasons"` | The last line starts with `6 passed` and has no `failed` | cli | ✅ auto: `6 passed, 40 deselected, 1 warning`, no failures |

### Verification run
- Commit: a9706a8 · Date: 2026-12-19 · Result: PASS
- ✅ 10 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Recommendation

**Ready to merge?** Yes, once Verify has passed the table and the section number has been rechecked (§5). Nothing found needs a code change on this branch.

**Suggested further changes?** None before merging. Apply the doc corrections in §6 at Finish & Cleanup.
