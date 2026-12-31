# PR #437: minutes lost on a lapse

Issue #434. Plan: `plan/issue-434-lapse-minutes-lost.md`. Approved after one round of changes (the mouse wheel on `Minutes lost`, and the dialog's fit at 800 x 600).

## 1. Criticality
Criticality: med
Rated: 7a35941e36c5e1aab9d407cfc8cf0c810763d5d1

- Technical risk: med. It changes how the main measure, productive hours, is worked out, and it touches the timer, the totals, the lapse log and two screens. If it's wrong, the owner sees too much or too little on-task time. The hours are worked out afresh on every read, so reverting the PR gives the old figures back. No stored data is changed and there is no migration. Lapses logged with minutes would keep their length and start time, which do no harm after a revert. The wheel guard that all number fields use was also moved into a shared hook without changing what it does; if that broke, scrolling could change a number unnoticed. It took more than one review round.
- Design decisions: med. A logged lapse can now correct the hours (§3.1) and restart the 15-minute interval (§3.2). The owner will notice both, but the timer, the pauses and the totals keep their meaning, and a lapse without minutes works as before.
- Considered higher: high on both axes. Technical: lapses are real data that can't be edited, but the length goes in a field that already existed, and nothing is lost or rewritten. Design: productive hours are a core measure, but this is an optional extra way to record off-task time, not a new model of it.
- Criteria resting only on testing-table rows: none

## 2. What was built

### 2.1 Saying how long a lapse lasted
If the timer kept running through a lapse, that time counted as work, and nothing could put it right afterwards. The "Log a lapse" dialog now has an optional `Minutes lost` field, a whole number from 1 to 240, one Tab after the causes. The whole entry is a digit, Tab, the minutes and Enter. The minutes are stored on the lapse in the history's existing duration field (`src/miles/activity/lapses.py`, `frontend/src/activity/LapseLog.tsx`). The field shares a row with the day and the time. Scrolling the wheel over it doesn't change the number: the guard from `NumberField` is now a shared hook, `frontend/src/forms/useKeepValueOnWheel.ts`.

### 2.2 Correcting the hours
The part of a lapse that falls inside a work run stops counting as on task and counts as off task. This applies to the timer, today, the week and the average. Minutes that were already paused, or that another lapse covers, are taken off only once. The correction isn't stored: each read of the timer or the hours looks up the lapses again. That is why it works the same for a run in progress and for one that has ended (`src/miles/timer/lapses.py`, `rules.py` and `totals.py`).

### 2.3 Seeing it at once, and clear refusals
After a save, the timer line and the Hours tiles load again without waiting for the next minute. A lapse that would end in the future is refused. The dialog now shows the backend's own reason instead of always saying "Check the day and time", and keeps what was typed.

### 2.4 Compared with the plan
Built as planned, with no divergence.

## 3. Design decisions

### 3.1 A lapse can change the hours
**Component:** productive hours, a core measure. **Before:** a lapse was only a note in the history, and only pausing the timer took time off. **After:** a lapse with minutes moves that time to off task, during or after the run. A lapse outside any run adds to off task and leaves on task alone. **Chosen by:** the issue.

### 3.2 A lapse restarts the 15 minutes
**Component:** the focus timer's interval, a core rule. **Before:** only an off-task pause restarted it. **After:** a lapse with minutes does too, counted from the lapse's end. **Chosen by:** the issue, as an assumption.

### 3.3 What the time of a lapse means
**Component:** the lapse log. With minutes, the time is when the lapse **started**. With no time, the lapse has just ended, so the minutes count back from now. **Chosen by:** the issue, as assumptions. The planner added that the start is what gets stored, so a lapse counted back across midnight is listed on the day it started.

### 3.4 When minutes don't change the hours
**Component:** productive hours. A lapse on an earlier day with no time keeps its length, but its place in the day isn't known, so the hours stay (the issue). Lapse time during a "need" pause stays a need and isn't added to off task (the planner).

### 3.5 What a lapse leaves alone
**Component:** the focus timer. The 3 h 30 min warning and the 4-hour flag don't move, because they watch for a forgotten timer. The history entry for a finished run still holds the run less its pauses, so it can be longer than the on-task time in Hours. **Chosen by:** the planner.

## 4. Technical notes

1. **Start, pause and resume now need the history.** They read the lapses before they save. If the history couldn't be read, those buttons would fail. It is in the same database as the timer, so the practical risk is small. Stop and fix don't depend on it, so a run can always be ended.
2. **A lapse inside a flagged run still counts as off task**, while the run itself is left out of the totals until it is fixed. Until then the day can show off-task time without the work around it.
3. **Whole minutes only.** The route refuses `"20"`, `20.0` and `true`, not only numbers out of range.
4. **No new library, table or migration.**

## 5. Check before merging

1. **A mistyped number can't be corrected.** A lapse can't be edited or removed (out of scope in the issue). A wrong number of minutes now also changes the hours for good. `docs/TODO.md` has the follow-up.
2. **The rows in §6 haven't been run**, because verification was skipped. The reviewer checked the dialog in Chrome at 800 x 600: it fits without scrolling, also with the refusal showing. No automated test checks that.
3. **The planner's own choices** are in §3.3 (the stored start), §3.4 (needs pauses) and §3.5.
4. **Two tests fail in the cloud session, on `main` too**, because its network blocks iCloud's calendar address: `test_without_the_stand_in_the_suite_guard_stops_the_real_client` and `test_configured_icloud_is_pulled_by_the_real_provider`. CI is green on the reviewed commit.
5. **The "Fix the timer" dialog still has the wheel problem.** Scrolling can change its "Minutes to keep" while the field has focus. This branch didn't cause it; `docs/TODO.md` has the follow-up.

## 6. Manual testing for this branch

Rows 1 to 9 and 11 to 13 use the setup under "Minutes lost" in `docs/manual-tests/activity-lapse-log.md`.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Minutes lost during a run move to off task | Run `fresh`. Press Alt+H, then Alt+S. Run `skip 3600` and reload. Press `L`, `3`, Tab, type `20`, press Enter. Don't reload | The dialog closes. Within about a second `Today` is `0h 40m` and `Off task today` is `0h 20m`, and the timer line starts again from about `0:00` | browser | ✅ auto: Today `0h 40m`, off task `0h 20m`, timer line restarted at `0:02`, no reload, no console errors, gif 437-row1-minutes-lost-running.gif |
| 2 | The same lapse after the run has ended gives the same totals | Run `fresh`. Press Alt+H, then Alt+S. Run `skip 3600`, reload and press Alt+X. Within a minute press `L`, `3`, Tab, type `20`, press Enter | `Today` is `0h 40m` and `Off task today` is `0h 20m`. The timer line says `timer idle` | browser | ✅ auto: Today `0h 40m`, off task `0h 20m`, `timer idle`, gif 437-row2-run-ended.gif |
| 3 | Time shared with an off-task pause counts once | Run `fresh`. Press Alt+H, then Alt+S. Run `skip 1800`, reload and press Alt+O. Run `skip 1800` and reload. Press `L`, `1`, Tab, type `40`, press Enter | `Today` is `0h 20m` and `Off task today` is `0h 40m` | browser | ✅ auto: Today `0h 20m`, off task `0h 40m`, gif 437-row3-shared-pause.gif |
| 4 | A lapse with no minutes changes no totals | Run `fresh`. Press Alt+H, then Alt+S. Run `skip 3600` and reload. Press `L`, `1`, Enter | `Today` is still `1h 00m` and `Off task today` `0h 00m`. The time on the timer line carries on and doesn't restart | browser | ✅ auto: Today `1h 00m`, off task `0h 00m`, timer went on from `60:09` to `60:15`, gif 437-row4-no-minutes.gif |
| 5 | A lapse outside any run adds only to off task | Run `fresh`. Press Alt+H, then `L`, `1`, Tab, type `20`, press Enter | `Today` is `0h 00m` and `Off task today` is `0h 20m` | browser | ✅ auto: Today `0h 00m`, off task `0h 20m`, gif 437-row5-outside-run.gif |
| 6 | An earlier day with no time keeps the length and changes no hours | Run `fresh`. Press Alt+H, then `L`, `1`, Tab, type `20`, Tab, type yesterday's date, press Enter. Run `curl -s "$URL/api/activity?kind=lapse"` | All the tiles stay as they were. The entry has `"occurred_at":null` and `"duration_seconds":1200` | browser | ✅ auto: tiles unchanged; entry has `"occurred_at":null` and `"duration_seconds":1200`, gif 437-row6-earlier-day.gif |
| 7 | A lapse that would end in the future is refused, and what was typed is kept | Press `L`, `1`, Tab, type `30`. Tab to `Time (optional)`, type the time five minutes ago and press Enter | The dialog stays with the cause, `30` and the time, and says `The lapse wasn't saved. The lapse would end in the future. Check the time and minutes lost.` | browser | ✅ auto: POST 422, dialog kept the cause, `30` and the time and showed the expected message, gif 437-row7-future-refused.gif |
| 8 | Only whole minutes from 1 to 240 are taken | Press `L`, `1`, Tab, then type `0` and press Enter. Do the same with `241` and `1.5` | Each time the browser shows its own message at the field, the dialog stays and nothing is saved | browser | ✅ auto: browser message at the field for `0`, `241` and `1.5`, no request sent, dialog stayed (closed with Esc after row 7 first), gif 437-row8-minutes-range.gif |
| 9 | The route refuses minutes outside the range | `curl -s -w " %{http_code}\n" -H "Content-Type: application/json" -d '{"cause":"tired","minutes":241}' "$URL/api/activity/lapses"` | `The minutes lost must be a whole number from 1 to 240.` in the answer, then `422` | cli | ✅ auto: `The minutes lost must be a whole number from 1 to 240.` and `422` |
| 10 | The automated cases pass | `uv run pytest -q tests/test_lapse_minutes.py && npm --prefix frontend run test -- LapseLog TimerReadout Hours` | Every test passes | cli | ✅ auto: pytest 26 passed; vitest 81 passed in 3 files |
| 11 | The dialog fits the smallest window | Set the window to 800 x 600 and press `L` | The whole dialog shows, with nothing cut off and no sideways scrolling | browser | ✅ auto: in an 800 x 600 frame (the maximised Chrome window couldn't be resized) the dialog is 672 x 475, all showing, no overflow, gif 437-row11-800x600.gif |
| 12 | The new field looks right | At 1280 x 800 and 800 x 600, press `L` and choose a cause | The owner is happy with how `Minutes lost (optional)` sits in one row with the day and the time | human | 👤 human |
| 13 | The wheel doesn't change the minutes | Press `L`, `1`, Tab and type `20`. With the pointer over `Minutes lost (optional)`, turn the mouse wheel a few steps each way | The field still shows `20` and still has focus | browser | ✅ auto: 2 wheel events reached the focused field; it still shows `20` with focus, gif 437-row13-wheel.gif |

### Verification run
- Commit: 64d5bba · Date: 2026-12-31 · Result: PASS
- ✅ 12 · ❌ 0 · 👤 1 (of which 0 were automatable rows that could not run)

## 7. Docs updated

- `docs/architecture.md`: the timer, hours and lapse descriptions, the reload after a save, and the decisions in §3 and §4.
- `docs/conventions/backend.md`: the new route field, what counts as a block that has just started, and where totals get lapses.
- `docs/conventions/frontend.md`: when a number input needs the shared wheel guard.
- `docs/manual-tests/activity-lapse-log.md`: a "Minutes lost" section, with a row for the wheel, and the new message for a time later today.
- `docs/TODO.md`: a lapse logged by mistake now also affects the hours, where the wheel guard now lives, and the wheel in the "Fix the timer" dialog.

## 8. Recommendation

Ready to merge. No changes suggested.

## Cloud handoff
Issue: #434
PR: #437
Branch: feat/issue-434-lapse-minutes-lost
Base: main
Plan: plan/issue-434-lapse-minutes-lost.md
Reviewed: 1474374964652bc377174e27a6faf267024b034a
Needs Verify: none
