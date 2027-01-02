# PR #442: remove days off, checklist reordering and the Systems link

Issue #439. Plan: `plan/issue-439-remove-days-off.md`. The first review took three rounds: rounds 1 and 2 declined it only for three lines of documentation that still described what was removed, and round 3 approved it. After `main` was merged in, a fresh review of the merged branch approved it in one round at `ef9e151`. One more merge followed, which brought in planning documents only.

## 1. Criticality
Criticality: med
Rated: afd267def58253857da001246b228a7a7014c88b

- Technical risk: med. The change spans the timer service, its API, the Hours page and the navigation, and its first review took more than one round. If it's wrong, the average on the Hours page could be off, or a checklist item could be hard to add, edit or remove. No stored data is deleted or rewritten and there is no migration, so reverting the PR puts everything back, including any days once marked as off (§4.1).
- Design decisions: med. The weekly average now counts every finished day (§3.1), and two parts of the UI are gone or out of sight (§3.2, §3.3). The timer, the checklist and the totals work as before.
- Considered higher: high on design, because the average belongs to the main success measure and days off are removed. It doesn't apply: the owner never marked a day off, so the figure they see is worked out as before, and the idea of an average over the week's finished days stays. Nothing meets a high technical criterion.
- Criteria resting only on testing-table rows: 7, 10, 11 (row 7 for an existing database opening unchanged, row 10 for no code calling the removed routes, row 11 for the docs)

## 2. What was built

### 2.1 Hours without days off
The Hours page had a card for marking holidays, so that they didn't lower the weekly average. The owner never used it and wants days they write off to count. The card is gone, along with everything behind it: its client code, the `/api/days-off` routes, the `miles.timer.days_off` service and their tests. The page now shows the four tiles and the checklist.

The average divides the on-task time from Monday to yesterday by the number of those days, whether or not any work was done on them. Two hours on Monday and one on Wednesday give an average of one hour on Thursday. Today is still left out, because an unfinished day would make the figure read low, so a Monday shows a dash. The tile is now called "Average per day" (`read_hours` in `src/miles/timer/totals.py`).

### 2.2 A checklist with a fixed order
The checklist shown before a work block could be rearranged with buttons and keys. That needed extra code to keep the focus, the screen and the stored order in step. All of it is gone. Items stay in the order they are stored in, and a new one goes at the end. Adding, editing and removing work as before, and are still sent one at a time so that they are stored in the order they were made (`frontend/src/timer/ChecklistEditor.tsx`). An order the owner set earlier is kept.

### 2.3 Systems out of the navigation
The owner changes their systems by talking to an agent, so the link to the Systems pages only took up space. It is gone from the header, the command palette and the shortcut help. The pages still open at `/systems`, because a read-only view is planned (#41). One optional field on the section's registry entry, `unlinked`, does this, so bringing the link back means deleting one line (`frontend/src/sections/registry.ts`).

### 2.4 Compared with the plan
Built as planned, with one difference. The plan first had the page's loading helper lose its "reload now" function, which only the days off card used. Meanwhile `main` gained a way to log a lapse, which reloads the tiles through that function, so it stays (`frontend/src/timer/useReloaded.ts`). The plan now says so.

## 3. Design decisions

### 3.1 Every finished day counts in the average
This touches the Hours page's main figure, which is also the main success measure in `plan/MASTER_PLAN.md`. Before, a day marked as off was left out. Now a holiday or sick day counts as zero and lowers the average, and there is no way to exclude it. The issue chose this, and also ruled out skipping days without work automatically. The planner assumed that days already marked are ignored, so a week that had one now counts it.

### 3.2 The checklist can't be rearranged
This is a small part of starting a work block. Before, an item could be moved up or down. Now the only way to change the order is to remove items and add them again, which puts them at the end, or to retype their text. The issue chose this.

### 3.3 Systems is hidden, not deleted
Before, Systems was one of five links. Now it opens only by its address. The desktop window has no address bar, so in practice the pages are reached from a browser tab. The issue chose this over deleting the pages. The systems data and its API are unchanged.

## 4. Technical notes

1. **The `day_off` table stays, unused.** Other open PRs add migrations, and one more would only cause an ordering problem. A note beside the model says so, and `docs/TODO.md` has the task to drop it. The owner sees no effect.
2. **An item id that isn't digits is now a 404, not a 422.** Without this, a request to the removed order route would have matched the "one item" route and answered 405. The app only ever sends real ids, so the owner sees no effect.
3. **`GET /api/hours` keeps the field name `working_days`,** although it now means every finished day of the week. Renaming it wasn't asked for. Someone reading only the name could misunderstand it; `docs/conventions/backend.md` explains it.
4. **An outdated copy of the page would show errors.** If a MILES window stays open while the backend is updated, its old days off card and move buttons call routes that no longer exist. They fail with a message and nothing is lost. Reloading fixes it.
5. There is no new dependency, setting, table or route.

## 5. Check before deciding to merge

1. **Verify hasn't run on the current code.** All 11 rows in §7 passed on the owner's laptop at `5fbef1a`, but two merges of `main` followed, so the rows are reset to pending. Between that commit and the rated one, the only application code that changed is a new file for AI-drafted edits, `src/miles/ai/drafted_edit.py`, with its tests. While writing this summary, the searches in rows 10 and 11 gave the expected output again, and the branch still adds no migration (the first part of row 7).
2. **Two calendar tests fail in the cloud session only,** because its proxy blocks `caldav.icloud.com`. The other 5479 backend tests pass there (7 skipped), and so do the 1216 frontend tests, the typecheck and the build. In CI, both the backend and frontend checks passed at `ef9e151`. They were still running on the merge after it when this was written, so check that they are green.
3. **One test comment is out of date.** In `tests/test_db_timer.py`, line 244 still gives reordering as the reason two items may share a position. It has no effect.

## 6. Docs updated

The implementation already updated the architecture, design, convention and manual test pages. This stage changed:

- `README.md`: no longer lists the Systems pages among what the window shows.
- `docs/TODO.md`: an item about refused checklist moves is gone, because moves no longer exist. The item about an open Hours page now names the reload after a lapse.
- `docs/architecture.md`: the Hours tiles also reload after a lapse is logged.
- `docs/manual-tests/command-palette.md`: row 17, for the missing Systems link.
- `docs/manual-tests/presession-checklist-routes.md`: row 9, for the removed order route.
- `docs/manual-tests/productive-hours.md`: row 16, for the removed days off routes.

`plan/MASTER_PLAN.md` isn't changed by this PR. PR #441 already recorded the removal and the new average there.

## 7. Manual testing for this branch

Browser rows name the page in `docs/manual-tests/` whose setup block to run first. Run `cli` rows in Git Bash from the worktree root, after `npm run setup`. All data is invented.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Hours shows only the tiles and the checklist | Do the setup of `hours-section.md`. Run `. "$TEMP/miles-pr317/env.sh"; seed work`, then open `/hours` | Four tiles: `Today`, `This week`, `Average per day`, `Off task today`, with the times the command printed. Below them the checklist card and nothing else. No text about days off | browser | ✅ auto: tiles Today 2h 45m, This week 2h 45m, Average per day 0h 00m, Off task today 0h 25m, then the checklist card only, no days off text, 0 console errors, gif 442-row1-hours-tiles.gif |
| 2 | A finished day without work counts in the average | Do the setup of `productive-hours.md`. Run `. "$TEMP/miles-pr305/env.sh"; h Pacific/Auckland 2030-01-17T18:00 "run 2030-01-14T09:00 2030-01-14T11:00" "run 2030-01-16T09:00 2030-01-16T10:00"` | `day=2030-01-17 week_start=2030-01-14 flagged=False`, then `today=0 week=10800 working_days=3 average=3600 off_task=0` | cli | ✅ auto: `today=0 week=10800 working_days=3 average=3600 off_task=0` |
| 3 | A Monday has no average | Same setup. Run `. "$TEMP/miles-pr305/env.sh"; h Pacific/Auckland 2030-01-14T18:00 "run 2030-01-14T09:00 2030-01-14T10:00"` | The second line is `today=3600 week=3600 working_days=0 average=None off_task=0` | cli | ✅ auto: `today=3600 week=3600 working_days=0 average=None off_task=0` |
| 4 | The checklist adds, edits and removes by keyboard, can't be rearranged, and the dialog keeps its order | Do the setup of `checklist-editor.md`. Run `. "$TEMP/miles-pr340/env.sh"; seed Water Desk Phone` and open `/hours`. Click into `Add an item`, type `Lamp`, press Enter. Click at the end of `Desk`, type ` clear`, press Enter, then press Alt+Up. Click into `Phone`, press Tab until its `remove` button has focus, press Enter. Press Alt+S. Afterwards press Esc | Each row has a `remove` button and no `up` or `down`. Alt+Up moves nothing. The fields end as `Water`, `Desk clear`, `Lamp`, and the `Before you start` dialog lists the same three in that order | browser | ✅ auto: only `remove` buttons, Alt+Up moved nothing, fields and dialog read Water, Desk clear, Lamp, 0 console errors, gif 442-row4-checklist-keyboard.gif |
| 5 | The order route is gone, and an id that isn't digits is a 404 | Do the setup of `presession-checklist-routes.md`. Run `. "$TEMP/miles-pr319/env.sh"; start; add Water; add Phone; call POST /order '{"ids":[2,1]}'; remove -1; list; stop` | Two `200` answers, then twice `{"detail":"Not Found"} 404`, then `{"items":[{"id":1,"text":"Water"},{"id":2,"text":"Phone"}]} 200` | cli | ✅ auto: two 200, two `{"detail":"Not Found"} 404`, then both items unchanged 200 |
| 6 | The days off routes are gone | Do the setup of `productive-hours.md`, then run the command in its row 16 | `{"detail":"Not Found"} 404` three times | cli | ✅ auto: `{"detail":"Not Found"} 404` three times |
| 7 | An existing database needs no migration and keeps its items | Do the setup of `presession-checklist-routes.md`. Run `git diff --name-only origin/main...HEAD -- src/miles/migrations; . "$TEMP/miles-pr319/env.sh"; start; add Water; add Phone; stop; npm run alembic -- check; again; list; stop` | The `git` command prints nothing. After the two `200` answers, `No new upgrade operations detected.` (with two warnings each about `uq_work_run_open` and `uq_system_change_open`), then `{"items":[{"id":1,"text":"Water"},{"id":2,"text":"Phone"}]} 200` | cli | ✅ auto: git printed nothing, two 200, `No new upgrade operations detected.` with two warnings per index, both items listed 200 |
| 8 | Systems isn't in the header, the palette or the shortcut help | Start the UI dev server from "Local verification setup". Open `/`. Press Ctrl+K, type `systems`, press Enter. Press Esc, then `?` | The navigation reads `home`, `chat`, `calendar`, `hours`. The palette shows `No matching action` and stays open. The help has no `go to systems` row | browser | ✅ auto: navigation home, chat, calendar, hours; palette shows `No matching action` and stays open; no `go to systems` in the help; 0 console errors, gif 442-row8-no-systems-link.gif |
| 9 | The Systems pages still open by address | With the same server, open `/systems` | The heading `Systems` shows. Without a backend, a load error below it is expected | browser | ✅ auto: heading `Systems` with `Couldn't load this (status 502).` (no backend), 0 console errors, gif 442-row9-systems-by-address.gif |
| 10 | Nothing in the code calls the removed routes | `git grep -nE "api/days-off\|presession-items/order\|orderPresession\|reorder_items\|dayRanges" -- src frontend/src; echo "exit $?"` | `exit 1` and no other line | cli | ✅ auto: `exit 1` and no other line |
| 11 | The docs no longer describe what was removed | `git grep -niE "days[- ]off\|DaysOff\|dayRanges\|Average per working day" -- docs/architecture.md docs/design.md docs/conventions docs/manual-tests \| cut -d: -f1,2` | Only lines that say days off are gone: one in `docs/conventions/backend.md`, and row 16 in `docs/manual-tests/productive-hours.md` | cli | ✅ auto: only `docs/conventions/backend.md:21` (says days off were removed) and `docs/manual-tests/productive-hours.md:100` (row 16) |

### Verification run
- Commit: 224d4b8 · Date: 2027-01-03 · Result: PASS
- ✅ 11 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Ready to merge? / Suggested further changes?

Ready to merge once Verify has passed on the current code and CI is green on the last commit. The code was judged to meet the issue in every review round. No changes are suggested before the merge. The outdated test comment (§5.3) can be fixed whenever that file is next changed.

## Cloud handoff
Issue: #439
PR: #442
Branch: feat/issue-439-remove-days-off
Base: main
Plan: plan/issue-439-remove-days-off.md
Reviewed: 86c87a98d658d11aa737b8529b1e064855ecb3d7
Needs Verify: none
