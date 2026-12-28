# PR #402: focus timer manual test page and final docs

Issue #299, the last task (T14) of epic #121. Plan: `plan/issue-299-focus-timer-manual-tests.md`. One review round, approved with no declines.

## 1. Criticality
Criticality: med
Rated: 3f766b31c1326d5f1df4a61c27b416d2c0e30626

Raised from low by the pipeline's floors: testing-table rows 2 to 18 are the only check that the page works as written, and Verify hasn't run them. The items in §5 also need the owner. The two axes below are unchanged.

- Technical risk: low. The PR adds one test and changes documents. No source code, stored data or setting changes, so the app behaves the same with or without it. The worst case is a wrong step in the test page or a gap in the new test, which could hide a later timer fault. Reverting the PR removes all of it.
- Design decisions: low. There are none (§3).
- Considered higher: med, because no automated test checks that the page's own steps work (criteria 1 to 3 of the plan). It doesn't apply, because the rubric rates docs and test-only changes low, and the timer code the steps exercise is unchanged and has its own tests.
- Criteria resting only on testing-table rows: 2 to 18 (that the page works as written, including reaching the 15-minute mark and the 4-hour flag without waiting). The implementer carried them out once (§2.1). Both reviewers repeated them in Chromium with the same results. Verify has not run them.

## 2. What was built

### 2.1 One walk through the whole timer
Each part of the focus timer already had its own test page, but nothing showed that the parts work together. `docs/manual-tests/focus-timer.md` is now a single walk, using only the keyboard: editing the checklist, starting, both pauses, the 15-minute mark, a restart of MILES during a run, stopping, a forgotten run and its fix, the hours and a day off. Edge cases stay on the pages for each part.

It runs on a temporary database with invented data. Two small helpers in its setup avoid waiting for hours. `skip` moves the open run's stored times into the past, which reaches the 15-minute mark and the 4-hour flag at once. `synthetic` replaces the runs with a known week and prints the totals to expect. Neither adds anything to the app.

The implementer reports that all 18 rows passed in Chromium on Linux, and that no fault was found in the app. That day was a Monday, when the average is always a dash, so rows 16 to 18 were repeated with the clocks moved to a Thursday to see it change.

### 2.2 One test over the whole path
Earlier tests covered single runs, and totals from rows written straight into the database. The missing part was the chain. `test_three_runs_reach_the_hours_and_the_history` in `tests/test_api_timer.py` works three runs and two pauses through the API with a controlled clock. It checks the day's on-task and off-task totals, that a day off leaves the average, and that each run has exactly one history entry of the right length. The implementer broke the code in eight ways, and the test caught each one.

### 2.3 Documents that match
The README now lists the focus timer as built. `docs/TODO.md` says that the owner hasn't approved the timer's look, and lists the question about the shortcuts that is still open. The architecture and convention guides were checked and needed no change.

### 2.4 Compared with the plan
Built as planned, with one correction made with this summary. The plan and the build listed "should an off-task pause reset the 15 minutes?" as open. The owner answered it on 2026-12-24 (yes, and a pause for a need doesn't), as the decision log in `plan/MASTER_PLAN.md` records, and the code does that. The question is removed from `docs/TODO.md`.

## 3. Design decisions
None. Nothing changes in how MILES works.

## 4. Technical notes

1. **`npm run check` did not pass locally.** Two iCloud tests fail in the build container, because its network proxy refuses `caldav.icloud.com`: `test_configured_icloud_is_pulled_by_the_real_provider` in `tests/test_calendar_service.py` and `test_without_the_stand_in_the_suite_guard_stops_the_real_client` in `tests/test_calendar_icloud_provider.py`. This PR doesn't touch them or the code they cover. CI is green for backend and frontend.
2. **`skip` and `synthetic` write straight to the database.** They use the timer's table and column names, so a change to those tables must update the page. The setup points at a temporary folder and stops if the checkout has a `.env` file. `synthetic` deletes all runs and days off in the database it is given, so it must never be pointed at a real one.
3. **Not tried on Windows.** The setup is written for Git Bash too, but nobody has run it there or in the desktop window.
4. **Assumptions by the planner.** This issue may edit the README, TODO and architecture documents during the build, because they are its deliverable. The `docs/design.md` entries marked "not yet confirmed by the owner" stay, because they are labelled as proposals. A strict reading of the issue would remove them.

## 5. Check before deciding to merge

- Accept that the unapproved look stays in `docs/design.md` as labelled proposals (§4.4), or ask for it to be removed.
- `plan/MASTER_PLAN.md` still has ML-38 as "In progress", while the README now says "Built". The epic's close-out should update it.
- Optional: run the page once on the laptop, in Git Bash and in the desktop window (§4.3).

## 6. Manual testing for this branch

The rows are those of `docs/manual-tests/focus-timer.md`. Run that page's setup block first, and do the rows in order.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Automated tests | `uv run pytest -q tests/test_api_timer.py tests/test_timer_totals.py tests/test_timer_runs.py && npm --prefix frontend test -- --run src/timer` | Exit code 0, and every test passes | cli | ✅ auto: exit 0; 159 pytest and 215 vitest tests passed |
| 2 | Add checklist items | Press Alt+H. Tab to `Add an item`, then type `Water`, Enter, `Desk`, Enter, `Phone`, Enter | `Water`, `Desk`, `Phone` in that order, with focus still in the empty add field | browser | ✅ auto: `Water`, `Desk`, `Phone` in order, focus in the empty add field, 0 console errors, gif 402-row2-add-items.gif |
| 3 | Change an item, and cancel a change | Shift+Tab until the `Desk` field has focus. Press End, type ` clear`, Enter. Type `x`, then Esc | The field reads `Desk clear` after Enter. `x` shows `Not saved. Enter saves, Esc cancels.`, and Esc takes both away | browser | ✅ auto: `Desk clear` after Enter; `x` showed the not-saved text and Esc removed both, 0 console errors, gif 402-row3-change-item.gif |
| 4 | Reorder items | With focus in `Desk clear`, press Alt+Up, then Alt+Down, then Alt+Up. Reload (F5) | The item moves up, down and up again, with focus on it. After the reload: `Desk clear`, `Water`, `Phone` | browser | ✅ auto: moved up, down, up with focus on it; after reload `Desk clear`, `Water`, `Phone`, 0 console errors, gif 402-row4-reorder.gif |
| 5 | Remove an item | Tab to the field `Phone`, then Tab until its `remove` button has focus, and press Enter. Reload | `Phone` is gone, also after the reload | browser | ✅ auto: `Phone` gone, also after reload, 0 console errors, gif 402-row5-remove.gif |
| 6 | Starting shows the checklist, and Esc starts nothing | Press Alt+S, then Esc | A dialog `Before you start` with unticked `Desk clear` and `Water`. After Esc the timer line says `timer idle` | browser | ✅ auto: `Before you start` with both unticked; `timer idle` after Esc, 0 console errors, gif 402-row6-esc.gif |
| 7 | Items are ticked one by one, and one key starts | Press Alt+S, Space, Down, Space, Space, then Enter | The first box is ticked, then the second is ticked and unticked. Enter closes the dialog, and the timer line shows `0:00` or a little more, and `running` | browser | ✅ auto: first ticked, second ticked then unticked; Enter started, `0:03 running`, 0 console errors, gif 402-row7-tick-start.gif |
| 8 | Both pauses, and resuming shows no checklist | Press Alt+N, Alt+S, Alt+O, Alt+S, about two seconds apart | `paused · need`, `running`, `paused · off task`, `running`. No dialog at any point | browser | ✅ auto: `paused · need`, `running`, `paused · off task`, `running`; no dialog, 0 console errors, gif 402-row8-pauses.gif |
| 9 | The mark shows at 15 minutes on task | Run `skip 880`, reload, and watch until the time passes `15:00` | No mark below `15:00`. From `15:00`, the time and `15 min reached` are green | browser | ✅ auto: no mark at `14:57`; at `15:18` time and `15 min reached` green, 0 console errors, gif 402-row9-mark.gif |
| 10 | Paused time doesn't count towards the mark | Press Alt+X, then Alt+S and Enter. Run `skip 300`, reload and press Alt+N. Run `skip 1200`, reload and press Alt+S | About `5:00` and `running`, with no `15 min reached`, although the run began 25 minutes ago | browser | ✅ auto: `5:13 running`, no `15 min reached`, 0 console errors, gif 402-row10-paused-time.gif |
| 11 | An off-task pause resets the interval, a need doesn't | Press Alt+N, then Alt+S and note the time. Press Alt+O, then Alt+S | After the need the time carries on from about `5:00`. After the off-task pause it starts again from `0:00` | browser | ✅ auto: `5:25` after the need, `0:02` after the off-task pause, 0 console errors, gif 402-row11-interval-reset.gif |
| 12 | A run survives a restart | Run `curl -s $URL/api/timer` and note `run_id`, `started_at` and `on_task_seconds`. Run `down; up`, reload, and run the `curl` again | The timer line still shows `running`. `run_id` and `started_at` are the same, and `on_task_seconds` has grown by the time that passed | browser | ✅ auto: `running`; same `run_id` and `started_at`, `on_task_seconds` 334 to 349, 0 console errors, gif 402-row12-restart.gif |
| 13 | Stop, and one entry for each finished run | Press Alt+X, then run `history` | `timer idle` with `Alt S start`. `history` shows 2 entries, one for each of the two runs stopped so far, with different ids. The newest holds about 300 seconds plus the time spent on rows 10 to 13 | browser | ✅ auto: `timer idle`, `Alt S start`; 2 entries, ids 2 (353 s) and 1 (940 s), 0 console errors, gif 402-row13-stop.gif |
| 14 | A run left going is flagged and not counted | Press Alt+S and Enter, run `skip 15000` and reload. Press Alt+H. Run `history` and `curl -s $URL/api/hours` | The timer line is orange: `flagged · left going since` and a time 4 hours 10 minutes ago, then `Alt S fix`. Hours says `A run is flagged. It is left out of these totals until it is fixed.` `today_seconds` is only the two stopped runs. `history` still shows 2 entries | browser | ✅ auto: orange `flagged · left going since mon 28 dec, 15:32`, `Alt S fix`, flagged text on Hours; `today_seconds` 1293, 2 entries, 0 console errors, gif 402-row14-flagged.gif |
| 15 | The fix | Press Alt+X, type `30`, Enter. Run `history` | A dialog `Fix the timer`, with `Minutes to keep` at `0` and selected. After Enter: `timer idle`, and 3 entries, the new one with 1800 seconds | browser | ✅ auto: `Fix the timer`, `0` selected; after Enter `timer idle`, 3 entries, newest 1800 s, 0 console errors, gif 402-row15-fix.gif |
| 16 | The hours of a day with three runs and two pauses | Run `synthetic`, then press Alt+H (reload if already there). Run `curl -s $URL/api/hours` | The four tiles show the times that `synthetic` printed, and `curl` gives the same, with `today_seconds` 9600 and `off_task_today_seconds` 1500 | browser | ✅ auto: tiles 2h 40m, 2h 40m, –, 0h 25m as printed; `today_seconds` 9600, off task 1500, 0 console errors, gif 402-row16-hours.gif |
| 17 | A day off for today, and removing it | Tab to **Start day** and press Enter. Then Tab to `remove` and press Enter | `Marked <today>.` and one row in the list. The average doesn't change, as today is never in it. After removing: `No days off from today.` | browser | ✅ auto: `Marked Monday 28 December 2026.`, one row, average unchanged; then `No days off from today.`, 0 console errors, gif 402-row17-day-off-today.gif |
| 18 | A day off leaves the average | Reload (F5), so that the date field takes typing from its first part. Tab to **Start day**, type the date of yesterday that `synthetic` printed, as digits in the order the field shows (`12302026` for 30 December 2026 in a month-first field), and press Enter. Then Tab to `unmark` and press Enter | `Average per working day` changes to the second figure that `synthetic` printed (`–` on a Tuesday; on a Monday both are `–`), while `This week` stays. After `unmark` it is as before | browser | ✅ auto: Monday, so average `–` before, during and after; `This week` stayed 2h 40m; marked and unmarked 27 Dec, 0 console errors, gif 402-row18-day-off-average.gif |

### Verification run
- Commit: 79f9f3b · Date: 2026-12-28 · Result: PASS
- ✅ 18 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)
- Run on Windows in Git Bash and Chrome, on a Monday, so row 18 could not show the average change.
- Seen outside the expected outputs: on the fresh worktree the setup block's first `up` printed `did not start`; the server answered less than a minute later.
- Seen outside the expected outputs: after the fix in row 15, the open Hours page still showed the flagged text and the old totals until it was reloaded.

## 7. Docs updated

- `README.md`: the sentence on what the window shows now names the focus timer.
- `docs/TODO.md`: the answered question is removed (§2.4), and two source notes no longer point at the epic's scope document, which is deleted when the epic closes.
- `docs/manual-tests/focus-timer.md`: the link to that scope document is replaced by the PR and issue numbers, for the same reason.
- `docs/TESTING_AND_EVALUATION.md`: no change. It sends readers to `docs/manual-tests/` for newer features, and the page carries its own setup.

## 8. Ready to merge?

Yes. No further changes are suggested for this PR.

## Cloud handoff
Issue: #299
PR: #402
Branch: feat/issue-299-focus-timer-manual-tests
Base: main
Plan: plan/issue-299-focus-timer-manual-tests.md
Reviewed: 9ce44e99762b3ca78dc127a28cdaf0b5c775a779
Needs Verify: none
