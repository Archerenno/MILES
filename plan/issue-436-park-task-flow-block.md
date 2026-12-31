# Park a task and flow block: a small first version

## Source

Issue #436. Builds on the focus timer (#121) and the activity history (#68). No
epic scope section.

## Acceptance criteria

From "Done when":

1. Parking a synthetic task by keyboard alone stores the name, the reason and the debt, and the total goes up.
2. Starting the timer the next day shows that task, and 15 on-task minutes later it is marked as returned. Starting it again the same day doesn't show it again.
3. Parking the same task again is refused until a change is given, then works.
4. A second flow block on the same day is refused, and one the next day works.
5. Changing a setting changes the price, a length or the daily limit with no code change.
6. Every action works without the mouse.

Added from "In scope" and "Built to last":

7. A running timer keeps running when a task is parked; an idle or paused one is left as it is.
8. Pausing the timer pauses both countdowns, stopping it ends a flow block, and a flow block starts an idle timer.
9. A dropped task doesn't come back.
10. Parks, returns and flow blocks are recorded in the activity history.
11. Each park is its own stored record, and the rules are in one backend module with no UI or route code.

## Approach

- `miles.db.parking`: tables `park` and `flow_block`, with one Alembic revision.
- `miles.timer.parking`: every rule. It sits in `miles.timer` because it needs the
  runs, pauses and local days, which are private to that package.
- What comes back is worked out from the stored runs when read, as the timer's flag
  is, so nothing hooks the timer's start and nothing runs while MILES is closed.
  A return earned while MILES was closed is still marked, on the right day.
- `miles.api.parking`: `GET /api/parking`, `POST /api/parking/parks`,
  `POST /api/parking/flow-blocks`. Activity entries are recorded after the commit.
- Settings: `MILES_PARK_PRICE_MINUTES`, `MILES_PARK_RETURN_MINUTES`,
  `MILES_FLOW_BLOCK_MINUTES`, `MILES_FLOW_BLOCKS_PER_DAY`.
- UI: two registry actions (park `Alt P`, flow block `Alt B`), a park dialog, and a
  card under the navigation for the returned tasks, the flow block and confirmations.
  The flow block is a timer command, so starting an idle timer still shows the
  pre-session checklist first.
- Non-functional: keyboard only. `Alt P`, type the name (Down arrow offers earlier
  ones), Tab, one word, Enter. `Alt B` starts a flow block. Names are personal: only
  in JSON bodies, never in a URL or log.

## Assumptions

- ASSUMED: parking also works while the timer is idle or paused, and leaves the timer as it is (from the issue).
- ASSUMED: two parks are the same task when the owner picks it from the list, or types the same name ignoring case and outer spaces (from the issue).
- ASSUMED: a parked task that hasn't had its full time by the end of the day comes back on the next day the timer is started (from the issue), and gets the full time again (because the issue says "its full time").
- ASSUMED: the flow block counts on-task time, and stopping the timer ends it (from the issue).
- ASSUMED: days are the computer's local days (from the issue).
- ASSUMED: returned tasks get their time one after another, oldest first (because one person works on one task at a time).
- ASSUMED: a run carried over midnight brings nothing back; the first start of the new day does (because the issue says "starts the timer").
- ASSUMED: "dropped it" stores no new park and no new debt; it stops the task coming back. Debt already recorded stays (because nothing was parked, and clearing debt is out of scope).
- ASSUMED: parking a task again replaces its earlier pending return, so it comes back once (because it is one task).
- ASSUMED: "one word" means no spaces, at most 40 characters; a name is at most 200.
- ASSUMED: the total debt is shown in the park dialog and after a park, not permanently (because the issue names no place).
- ASSUMED: a flow block started while paused leaves the timer paused (because the issue only says it starts an idle one).
- ASSUMED: a block used up counts towards the day's limit even if stopped early (because the limit is on blocks started).
- ASSUMED: "MILES says so" is a message in the MILES window, with no sound or system notification.
