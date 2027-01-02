# PR #438: park a task, and the flow block

Issue #436. Plan: `plan/issue-436-park-task-flow-block.md`. Reviewed four times: approved at `bb9eb88` and `bec7b25`, declined at `e31519d` by a thorough review, and approved at `3068bfa` after the fix. A second thorough review then approved it at `c2e4b95`. §2.6 says what the two revisions changed.

## 1. Criticality
Criticality: med
Rated: 3068bface237c653f925db4ab7d6b2b3c9affc66

- Technical risk: med. The change spans the database, the timer rules, the API and the shell, and adds two tables without touching existing rows. If the rules are wrong, a parked task may not come back, may come back twice or may cost the wrong debt; focus timer runs are only read, except that a flow block can start one. Reverting puts this right, but only after a database downgrade that deletes the parks, because older code won't start on a newer database (§4.1). It also took four reviews, one of them declined, and both behaviour bugs fixed since the first approval were in how returned and closed parks are treated after a run is fixed, so that is the part most likely to hold another.
- Design decisions: med. Parking a task (§3.1) and the flow block (§3.2) are new, optional actions beside the focus timer. The owner will notice them, but the timer, the hours and everything else work as before.
- Considered higher: high on the design axis, because this is the first time MILES puts a price on something and refuses an action. It didn't apply because this is a small trial version: the debt has no effect on anything yet, and nothing outside these two actions is held back. The rules engine (#7) is where that becomes core. High on the technical axis didn't apply because the new tables start empty and are easy to change later.
- Criteria resting only on testing-table rows: none

## 2. What was built

### 2.1 Parking a task
When the owner is stuck on a task and wants to switch, remembering to come back to it was up to them. Now `Alt P` opens a small dialog that asks for the task's name and one word for why. `Enter` saves it, records 15 minutes of productivity debt and shows the new total. A running timer keeps running, so the owner can go straight on with another job. The dialog is `frontend/src/timer/ParkDialog.tsx`.

### 2.2 The task comes back
At the first start of the timer on a later day, a card under the navigation shows the parked task and counts down 15 minutes of on-task time for it. Pausing the timer holds the countdown. When it runs out, the task is marked as returned and the next one gets its turn. MILES works this out from the stored timer runs whenever it is asked, so time still counts if the window was closed, and nothing has to run in the background (`src/miles/timer/parking.py`).

### 2.3 Parking the same task again
This is where avoidance would otherwise hide. MILES recognises a name it has seen, ignoring case and outer spaces, and refuses until the owner says what changed: split it, defined the next action, asked for help, rescheduled it or dropped it. A dropped task doesn't come back.

### 2.4 The flow block
`Alt B` starts a two-hour countdown of on-task time for work the owner chooses freely, and starts the timer if it is idle. One a day is allowed. At the end a message says so and the timer keeps running.

### 2.5 History and settings
Parks, drops, returns and flow blocks go into the activity history, without the task's name or word. The price, both lengths and the daily limit are four `MILES_` settings.

### 2.6 Compared with the plan
Built as planned. Starting a flow block from an idle timer still shows the pre-session checklist first, as the plan says.

Two revisions followed the first approval. The first changed two things:

- **The database revision follows `main` again.** PR #409 had added a revision after the same one as this branch, and MILES refuses to start with two newest revisions. This branch's `d4ef9a47a572` now follows `688671996607`, so there is one.
- **A dropped or replaced park is never marked as returned.** In two rare cases the history could get a return that didn't happen: when a run left going was fixed afterwards, or when the return time was lowered in the settings. Automated tests now cover both, for a dropped and for a replaced park.

The second revision fixed what the declined review found, and merged `main` (`68fbfc0`), without conflicts:

- **Fixing a run left going no longer delays the next task.** Suppose a task came back during a run that was left going, and the owner then fixed that run to fewer minutes. The on-task time that had earned the return was gone, but MILES still took a full 15 minutes for it. The next task's countdown stuck at 15:00, and it returned after 30 on-task minutes instead of 15. Now a returned task takes only the time that still exists up to its return, at most one full turn. The same holds if it is dropped afterwards, or if the return time is changed in the settings. The task itself stays returned. Automated tests cover all of these, and row 26 tries the first (`_settle` in `src/miles/timer/parking.py`).

## 3. Design decisions

### 3.1 A task can be put off, at a price, and it returns by itself
Touches the focus timer, a core part, but adds to it and changes nothing in it. Before: the owner parked a task in their head. After: MILES holds it, charges for it and brings it back. The issue chose the concept and the numbers. The planner filled in the rest as `ASSUMED:`:

- Returned tasks get their time one after another, oldest first.
- A run carried over midnight brings nothing back. The first start of the new day does.
- A task short of its time at the end of the day comes back with the full time again, not what was left.
- Dropping a task stores no new park and no new debt. Debt already recorded stays.
- A dropped or replaced park that had already had all its time still uses up its turn, so the countdowns of the tasks behind it don't change. This one was added in the revision and is in the PR, not the plan. The reviewer checked it and agrees.
- Parking a task again replaces its earlier pending return, so it comes back once. Each park still costs the full price.
- "One word" means no spaces and at most 40 characters. A name is at most 200.
- The total debt shows in the park dialog and after a park, not permanently.

### 3.2 A limited block of free choice
A new, non-core action on top of the timer. The issue chose the length, the limit of one a day and that stopping the timer ends it. The planner assumed:

- A block started while the timer is paused leaves it paused.
- A block stopped early still uses up the day's block.
- "MILES says so" is a message in the window, with no sound or system notification. If the window is out of sight, the end can go unnoticed.

### 3.3 A card under the navigation
It shows on every screen, only while there is something to say, and pushes the page down when it appears. The implementation chose the place and look without a mockup, so `docs/design.md` marks both as not yet confirmed.

## 4. Technical notes

1. **Undoing this PR takes a step before the revert.** Run `npm run alembic -- downgrade 688671996607` with the newer code first, or MILES refuses to start. This deletes every park, the debt and the flow blocks.
2. **Reading the status also writes.** `GET /api/parking` marks tasks that have had their time. It takes the database's write lock first, so two requests at once can't mark a task twice.
3. **Messages on the card can't be closed.** "No flow blocks are left today." stays until the next park or flow block action, so it can still show after midnight, when it is wrong.
4. **Closing "Flow block over" isn't stored,** so a reload shows it again until the timer stops.
5. **The status read is slow only in an unrealistic case:** 2.6 s with 5,000 closed parks, 1,800 runs and a park waiting for 300 days.
6. The rules are in one module with no route or screen code, and each park is its own row, as the issue asked, so the rules engine (#7) and Tasks (#6) can take over.
7. No new dependency, no Claude call and nothing sent outside the computer.

## 5. Check before deciding to merge

- `Alt P` and `Alt B` haven't been tried in the Windows desktop window (row 22), nor has the browser's drop-down of earlier names been seen (row 21).
- "The next day" was only tried in the running app by moving dates in a temporary database. The automated tests use a fake clock.
- `main` hadn't moved past the merge (`68fbfc0`) when this was written, so the branch merges cleanly, with one newest revision (`d4ef9a47a572`). If another PR with a database revision merges first, this branch's revision must be put after it again, or MILES won't start.
- Confirm the assumptions in §3 and the look of the card and dialog.
- `npm run check` fails on the cloud machine only in 2 iCloud tests, because of its proxy. The reviewer confirmed that they pass with the proxy variables unset, and CI is green on `3068bfa`.

## 6. Docs updated

- `docs/architecture.md`: where the parking code is, the three routes, the four settings, the tables, and a section on why it works this way, now with the rules for closed parks and for returned ones after a fix.
- `docs/conventions/backend.md`: rules for changing the parking code.
- `docs/design.md`: the parking card and the park dialog, as not yet confirmed.
- `docs/TODO.md`: a section with the open points in §4 and §5, the undo command, and the two new shortcuts. The point about wrongly returned parks is gone, because it is fixed.
- `docs/setup/local-setup.md`: the four settings.
- `docs/manual-tests/park-flow-block.md`: new, with the setup and rows 1 to 22, and row 26 as its row 23.
- `docs/manual-tests/command-palette.md`: the two new actions, and `go to systems`, which was missing.
- `docs/TESTING_AND_EVALUATION.md` and `docs/manual-tests/focus-timer-tables.md`: the newest revision, the two tables and the new history kinds in the rows that list them.
- `README.md`: the focus timer's line.

## 7. Manual testing for this branch

Rows 1 to 22 need the setup block in [`docs/manual-tests/park-flow-block.md`](../manual-tests/park-flow-block.md), which also defines "the card", "the timer line" and the commands. They run in order. Rows 23 and 24 use any running MILES, row 25 the setup of §10 in `docs/TESTING_AND_EVALUATION.md`, and row 26 the same setup block as rows 1 to 22.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Automated tests | `uv run pytest -q tests/test_api_parking.py && npm --prefix frontend test -- --run src/timer/Parking.test.tsx` | Exit code 0, and every test passes | cli | ✅ auto: pytest 41 passed, Vitest 13 passed, exit 0 |
| 2 | Parking a task while the timer is idle | Press Alt+P and read the dialog. Type `Synthetic report`, Tab, `Boring`, Enter. Run `parks` | A dialog `Park a task` with the cursor in **Task**, and `Debt from parking: 0 min. This park adds 15 min.` After Enter it closes, and the card says `Parked. Debt from parking: 15 min.` The timer line still says `timer idle`. `parks` prints `Synthetic report \| Boring \| - \| 900 \| out` | browser | ✅ auto: dialog with cursor in Task and the 0/15 min line; card `Parked. Debt from parking: 15 min.`; `timer idle`; `parks` line as expected |
| 3 | A running timer keeps running, and a task parked today doesn't come back today | Press Alt+S. Press Alt+P, type `Synthetic email`, Tab, `Long`, Enter. Do the same with `Synthetic call` and `Scary` | The card says `Debt from parking: 30 min.`, then `45 min.` The timer line shows `running` throughout. No `back today` on the card | browser | ✅ auto: debt 30 min, then 45 min; timer stayed `running`; no `back today` |
| 4 | A name or word that isn't accepted | Press Alt+P, then Enter. Type `Synthetic form`, Tab, `two words`, Enter. Press Esc. Run `parks` | In the dialog, `Give a name of at most 200 characters.`, then `Give one word of at most 40 characters.` It stays open both times. `parks` still prints 3 lines | browser | ✅ auto: both messages shown, dialog stayed open; `parks` still 3 lines |
| 5 | The same task is refused until a change is given | Press Alt+P, type ` synthetic REPORT `, Tab, `Tired`, Enter. Then press `2`, then Enter. Run `parks` | As soon as the name matches, five choices show under `What changed`. The first Enter says `Choose what changed.` and parks nothing. `2` chooses `Defined the next action`. After the second Enter the card says `Debt from parking: 1 h.` The first `parks` line now ends `replaced`, and the last is `synthetic REPORT \| Tired \| next_action \| 900 \| out` | browser | ✅ auto: five choices on match; `Choose what changed.`; `2` chose next action; debt 1 h; `parks` as expected |
| 6 | Dropping a task | Press Alt+P, type `synthetic call`, Enter. Then press `5`, then Enter. Run `parks` | After `5`, the **Why, in one word** field is gone, the text says `Dropping adds none.` and the main button says `drop`. After Enter the card says `Dropped. It won't come back.` The `Synthetic call` line ends `dropped`, and there are still 4 lines | browser | ✅ auto: reason field gone, `Dropping adds none.`, button `drop`; `Dropped. It won't come back.`; 4 lines |
| 7 | Tasks come back at the first start on a later day, oldest first | Run `nextday` and reload (F5). Then press Alt+S | Before Alt+S there is no card. After it: `back today`, a time counting down from `15:00` and `Synthetic email`, and under it `then` and `synthetic REPORT`. `Synthetic call` isn't there | browser | ✅ auto: no card before Alt+S; then `back today` 14:58 `Synthetic email`, then `synthetic REPORT` |
| 8 | Pausing holds the countdown | Press Alt+N and wait 5 seconds. Then press Alt+S | The time stands still, with `waiting for the timer` after the name. After Alt+S it counts down again from the same time | browser | ✅ auto: held at 14:53 with `waiting for the timer`, then counted down from 14:53 |
| 9 | After 15 minutes on task a task is marked as returned, and the next gets its time | Run `skip 880`, reload and wait 30 seconds. Run `parks` | `Synthetic email` leaves the card at `0:00`, without a reload, and `synthetic REPORT` counts down from `15:00`. The `Synthetic email` line ends `returned`, and the last line ends `out` | browser | ✅ auto: `parks` as expected. The first task had already left by the reload screenshot, so leaving at zero without a reload was seen on a second temporary database: 0:28, then gone and the next task at 14:57 |
| 10 | Starting again the same day doesn't bring a returned task back | Run `skip 900` and reload. Run `parks`. Press Alt+X, then Alt+S | No card after the reload, and none after the stop and start. The last `parks` line ends `returned` | browser | ✅ auto: no card after the reload or the stop and start; last line `returned` |
| 11 | A flow block starts an idle timer | Press Alt+X, then Alt+B | The timer line shows `running`. The card shows `flow block` and a time counting down from `120:00` | browser | ✅ auto: `running`; `flow block` 119:58 |
| 12 | Only one at a time, and a pause holds it | Press Alt+B. Then press Alt+N and wait 5 seconds, then Alt+S | The card adds `A flow block is already under way.` in orange. While paused the time stands still, with `waiting for the timer`. After Alt+S it counts down again | browser | ✅ auto: orange `A flow block is already under way.`; held at 119:56 while paused, then counted down |
| 13 | MILES says when it is over, and the timer keeps running | Run `skip 7180`, reload and wait 40 seconds. Tab to **close** and press Enter | At zero, without a reload: `Flow block over. The timer keeps running.` in green with a `close` button. The timer line still shows `running`. Enter on `close` removes the message | browser | ✅ auto: 0:05 became the green message with `close`, with no reload; timer `running`; Enter removed it |
| 14 | A second flow block on the same day is refused | Press Alt+B | The card says `No flow blocks are left today.` in orange. The timer line still shows `running` | browser | ✅ auto: orange `No flow blocks are left today.`; timer `running` |
| 15 | One works the next day, and stopping the timer ends it | Run `nextday` and reload. Press Alt+B, then Alt+X, then Alt+B | The first Alt+B starts a block at `120:00`. After Alt+X the block is gone and the timer line says `timer idle`. The last Alt+B says `No flow blocks are left today.` and the timer stays idle | browser | ✅ auto: block at 120:00; gone after Alt+X with `timer idle`; then refused and stayed idle |
| 16 | The checklist shows before a flow block that starts the timer | Run `nextday; post presession-items '{"text": "Water"}'` and reload. Press Alt+B, then Enter | A dialog `Before you start` with `Water`. After Enter the timer line shows `running` and the card shows the flow block | browser | ✅ auto: `Before you start` with `Water`; after Enter `running` and the flow block |
| 17 | A run left going must be fixed first | Run `nextday` and reload. Press Alt+S, then Enter. Run `skip 15000` and reload. Press Alt+B. Then press Enter | Alt+B opens the dialog `Fix the timer`, and no flow block starts. After Enter the timer line says `timer idle` | browser | ✅ auto: Alt+B opened `Fix the timer`, no block; after Enter `timer idle` |
| 18 | A park that can't be sent stays in the dialog | Run `down`. Press Alt+P, type `Synthetic form`, Tab, `Dull`, Enter. Run `up`. Press Enter in the dialog again | First `The task wasn't parked. Try again.`, with both fields kept. The second Enter closes the dialog, and the card says `Parked.` with a debt 15 minutes higher (`1 h 15 min`) | browser | ✅ auto: `The task wasn't parked. Try again.` with fields kept; retry gave `1 h 15 min` |
| 19 | The history says what happened, without names or words | `curl -s "$URL/api/activity?kind=task_parked&kind=task_dropped&kind=task_returned&kind=flow_block" \| "$BIN/python" -c 'import json, sys; text = sys.stdin.read(); print(sorted(e["kind"] for e in json.loads(text)["entries"]), "ynthetic" in text)'` | `['flow_block', 'flow_block', 'flow_block', 'task_dropped', 'task_parked', 'task_parked', 'task_parked', 'task_parked', 'task_parked', 'task_returned', 'task_returned'] False` | cli | ✅ auto: output matched exactly, ending `False` |
| 20 | The settings change the numbers, with no code change | `down; MILES_PARK_PRICE_MINUTES=25 MILES_PARK_RETURN_MINUTES=5 MILES_FLOW_BLOCK_MINUTES=30 MILES_FLOW_BLOCKS_PER_DAY=2 up; nextday; post timer/start '{}' > /dev/null; for i in 1 2; do post parking/flow-blocks '{}' > /dev/null; curl -s $URL/api/parking; echo; post timer/stop '{}' > /dev/null; post timer/start '{}' > /dev/null; done; post parking/flow-blocks '{}'; down; up` | `down`, `up`, `a day has passed`. Two lines with `"price_seconds":1500`, `Synthetic form` waiting with `"remaining_seconds"` just under 300, and `"flow"` with `"remaining_seconds"` just under 1800. Then `"code":"flow_limit_reached"`, `down` and `up` | cli | ✅ auto: price 1500, remaining 299.6 and 1799.7, then `flow_limit_reached` |
| 21 | Earlier tasks are offered while typing | Press Alt+P, press the down arrow, choose a name with the arrows and press Enter | The browser's own list of earlier tasks opens, without `Synthetic call`, and the chosen name fills **Task** | human | 👤 human |
| 22 | Both shortcuts work in the Windows desktop window | Start the window as in [`command-palette.md`](command-palette.md), on a new temporary database. In it, press Alt+P, then Esc, then Alt+B | The dialog `Park a task` opens and closes. Then the flow block counts down and the timer line shows `running`. No Windows menu opens | human | 👤 human |
| 23 | The palette lists everything, with shortcuts | Open `/` and press Ctrl+K | Fourteen rows in this order: `go to home`, `go to chat`, `go to calendar`, `go to hours` with `Alt H`, `go to systems`, `log a lapse` with `L`, `start or resume the timer` with `Alt S`, `pause the timer for a need` with `Alt N`, `pause the timer off task` with `Alt O`, `stop the timer` with `Alt X`, `park a task` with `Alt P`, `start a flow block` with `Alt B`, `close the timer warning` with `Alt W`, `show keyboard shortcuts` with `?`. The first is outlined | browser | ✅ auto: fourteen rows in the listed order with shortcuts, first outlined |
| 24 | Shortcut help | Open `/` and press `?`. Press Esc. Press `?` again and activate `close` | A dialog headed `Keyboard shortcuts` lists `go to hours` `Alt H`, `log a lapse` `L`, `start or resume the timer` `Alt S`, `pause the timer for a need` `Alt N`, `pause the timer off task` `Alt O`, `stop the timer` `Alt X`, `park a task` `Alt P`, `start a flow block` `Alt B`, `close the timer warning` `Alt W`, `open the command palette` `Ctrl K` and `show keyboard shortcuts` `?`. Esc and `close` both close it | browser | ✅ auto: all eleven shortcuts listed; Esc and `close` both closed it |
| 25 | One step down removes only the park and flow block tables | `. "$TEMP/miles-pr77/env.sh"; export MILES_DB_PATH="$W/down/miles.db"; npm run alembic -- upgrade head; show \| grep "^CREATE TABLE" \| cut -c1-30; npm run alembic -- downgrade -1; show; npm run alembic -- current` | 30 `CREATE TABLE` lines, one of them for `park`. Then SQL with 28 `CREATE TABLE` lines (none for `park` or `flow_block`), the value `688671996607` and `DELETE FROM "sqlite_sequence";`. Then `688671996607` | cli | ✅ auto: 30 tables with `park`; after one step down 28, value `688671996607` |
| 26 | Fixing a run left going doesn't delay the next task | Uses its own database, so it can run at any point after the setup. `. "${TEMP:-/tmp}/miles-park/env.sh"; down; export MILES_DB_PATH="$W/fixed.db"; rm -f "$W"/fixed.db*; up; for n in First Second; do post parking/parks "{\"name\": \"Synthetic $n\", \"reason\": \"Long\"}" > /dev/null; done; nextday; post timer/start '{}' > /dev/null; skip 960; curl -s "$URL/api/parking"; echo; skip 15000; post timer/fix '{"minutes": 0}' > /dev/null; post timer/start '{}' > /dev/null; sleep 20; curl -s "$URL/api/parking"; echo; parks; down; export MILES_DB_PATH="$W/miles.db"; up` | After `down`, `up`, `a day has passed` and `skipped 960 seconds`, only `Synthetic Second` is under `"waiting"`, with `"remaining_seconds"` just under 840. After `skipped 15000 seconds` it is alone there again, with `"remaining_seconds"` between 870 and 885, so it is counting down and not stuck at 900. Then `Synthetic First \| Long \| - \| 900 \| returned`, `Synthetic Second \| Long \| - \| 900 \| out`, `down` and `up` | cli | ✅ auto: 839.8 s left, then 879.7 s; `parks` as expected |

### Verification run
- Commit: ad6350f · Date: 2027-01-02 · Result: PASS
- ✅ 24 · ❌ 0 · 👤 2 (of which 0 were automatable rows that could not run)
- Rows 21 and 22 are for the owner.
- No console errors and no 5xx seen. No GIFs were exported, to avoid downloading files without the owner's permission.
- The setup block in `park-flow-block.md` printed `did not start` on this fresh worktree: the first start took longer than its 30 s wait. MILES was up on the next try.

## 8. Ready to merge? Suggested changes

Ready to merge once the testing table has been run on the laptop. The last thorough review approved it and noted four small gaps that don't block it: a name holding half of a surrogate pair gives a 500 instead of a 422; `Alt B` waits for the parking status with no time limit; if the timer is paused after a flow block has ended, the card still says "The timer keeps running."; and dropping an already dropped task again adds another `task_dropped` history entry. No changes are needed first. Worth considering later, and in `docs/TODO.md`: let the card's messages be closed (§4.3).

## Cloud handoff
Issue: #436
PR: #438
Branch: feat/issue-436-park-task-flow-block
Base: main
Plan: plan/issue-436-park-task-flow-block.md
Reviewed: c2e4b958aea0a697fa1381b02d854355e49075ce
Needs Verify: none
