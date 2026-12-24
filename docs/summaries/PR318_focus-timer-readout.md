# PR #318: Focus timer readout on every screen

Issue #293 (T8 of epic #121). [Plan](../../plan/issue-293-timer-readout.md).

## 1. Criticality
Criticality: med

- Technical risk: med. The readout is part of the frame around every screen, so a mistake in it would be seen everywhere, and one acceptance criterion (nothing covered at 800 x 600) has no automated test of the real layout. It only reads the timer and stores nothing, so the worst case is a wrong time or a crowded bottom bar, and reverting the PR would put things right.
- Design decisions: med. Every screen gains a permanent timer display (§3.1), but it is a view of data the backend already keeps, and nothing about how the timer works changes.
- Considered higher: high on design, because this is the first time the timer is visible. It doesn't apply: the timer can't be started from the app until T9, so the concept doesn't yet work end to end. The look isn't approved, but styling alone doesn't make a change high.
- Criteria resting only on testing-table rows: 13, 14

## 2. What was built

### 2.1 The timer line
The backend could already time work, but nothing on screen showed it. Now a small card sits in the bar along the bottom of every screen, left of the command line. With nothing running it says "timer idle". During a run it shows the minutes and seconds on task since the last break, and whether the timer is running, paused for a need or paused off task. At 15 minutes it adds "15 min reached" and turns the time green. A run left going for over three hours shows in orange, with when that stretch began (`frontend/src/timer/TimerReadout.tsx`).

### 2.2 Keeping the time right
The app asks the backend for the state when it opens, when the window is seen again, and about once a minute while visible. In between, it works the time out from when the last answer arrived rather than counting seconds, so a hidden window, a slowed browser or a sleeping PC doesn't leave it behind. If answers arrive out of order, an old one can't replace a newer one (`useTimer.ts`).

### 2.3 When something fails
If the backend can't be reached or sends something unusable, the line says "timer unavailable" and tries again at the next load. If the readout itself crashes, only that line is affected.

### 2.4 Accessibility
The line never takes keyboard focus. Screen readers hear each change of state and the 15-minute mark, but not the ticking time.

### 2.5 Compared with the plan
Built as planned, and approved in one review round. Starting, pausing and fixing a run are T9, not part of this PR.

## 3. Design decisions

1. **The timer is always in view.** Component: the frame around every screen, which is core. Before, nothing showed the timer; now its state is visible wherever the owner is. Chosen by the issue.
2. **It sits beside the command line.** The command line becomes narrower to make room. `ASSUMED:` by the planner, because that bar is already on every screen and nothing new gets covered. The look is not yet approved.
3. **Idle reads "timer idle", with no shortcut hint.** `ASSUMED:` by the planner, because the shortcuts arrive in T9.
4. **A flagged run always gives the weekday, date and time** after "left going since". `ASSUMED:` by the planner, because the stretch may have begun on an earlier day.
5. **The first state after opening isn't announced to screen readers.** `ASSUMED:` by the planner, because it isn't a change.

## 4. Technical notes

1. **Clock set forward** (`ASSUMED:` by the planner): the time shown can be too high until the next load, at most about a minute. Accepted because counting sleep matters more. The stored time isn't affected.
2. **Stepping back at 15 minutes:** if a reload lands within milliseconds of 15:00, or after the clock was set forward, the time can drop below 15:00 and the mark is announced twice. Rare, and it corrects itself.
3. **One line only:** the reason prompt and page scrolling rely on the bar's fixed height, so the timer line must not wrap. If it did, the bar could cover the prompt.
4. **Ready for T9:** the loader exposes a way to apply the state an action returns, in the right order (`takeTurn`).
5. **More background requests:** one small local request a minute while visible. App tests now stub it with a shared helper (`frontend/src/test-timer.ts`).
6. No new dependency, setting, route or migration.

## 5. Check before merging

- The look, in the PR's three screenshots. They don't include the reason prompt open above the bar; row 13 covers that.

## 6. Docs updated

- `docs/manual-tests/focus-timer-readout.md`: new, the table below with its setup.
- `docs/manual-tests/focus-timer-routes.md`: a screen now reads the timer.
- `docs/manual-tests/command-palette.md`: row 6 now points at the command line, as it shares the bar.
- `docs/TESTING_AND_EVALUATION.md`: the failed timer requests to expect with no backend.
- `docs/architecture.md`: where the readout lives and what it relies on.
- `docs/design.md`: the timer line, marked as not yet confirmed.
- `docs/TODO.md`: the look to confirm, and the risks in §4.1 and §4.2.
- `docs/conventions/frontend.md`: the shell polling rule, already added by the implementation.

## 7. Manual testing for this branch

The setup and the `t` command are in [`focus-timer-readout.md`](../manual-tests/focus-timer-readout.md).

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Automated tests | `npm --prefix frontend test -- --run src/timer/TimerReadout.test.tsx src/activity/sectionOpens.test.tsx` | Exit code 0, and every test passes | cli | ✅ auto: 2 test files, 40 tests passed, exit 0 |
| 2 | Idle, on every screen | Run `t reset`. Open `/`, `/chat`, `/calendar` and `/nowhere` | Each shows `timer idle` in muted grey in the timer line, with no time and no shortcut | browser | ✅ auto: `timer idle` in muted grey on all four routes, no time or shortcut |
| 3 | A running timer counts | Run `t reset start back=120`, reload `/`, and watch for 10 seconds | About `2:00` (a few seconds more is fine) and `running`. The time goes up by 1 each second, about 10 in all, with no green text in the timer line | browser | ✅ auto: 2:03 to 2:13 over 10 s, `running`, no green |
| 4 | A pause for a need stands still | Run `t reset start back=300 'pause={"kind":"needs"}'`, reload `/`, wait 5 seconds | `5:00` (or a second or two more) and `paused · need`. The time doesn't change | browser | ✅ auto: `5:00 paused · need`, unchanged after 5 s |
| 5 | An off-task pause has its own words | Run `t reset start back=300 'pause={"kind":"off_task"}'`, reload `/` | `5:00` (or a second or two more) and `paused · off task` | browser | ✅ auto: `5:00 paused · off task` |
| 6 | The 15-minute mark appears by itself | Run `t reset start back=880`, reload `/` at once, and watch until the time passes `15:00` | Below `15:00` there is no mark. From `15:00`, `15 min reached` shows and it and the time turn green. `running` stays grey | browser | ✅ auto: no mark at 14:59; at 15:00 `15 min reached` and time green, `running` grey |
| 7 | Paused time doesn't count towards the mark | Run `t reset start back=300 'pause={"kind":"needs"}' back=1200 resume`, reload `/` | About `5:00` and `running`, with no `15 min reached` | browser | ✅ auto: `5:02 running`, no mark |
| 8 | A run left going for over 3 hours is flagged | Run `t reset start back=11400`, reload `/` | In orange: `flagged · left going since` with the weekday, day, month and time of 3 hours 10 minutes ago, such as `thu 24 dec, 11:20`. No ticking time | browser | ✅ auto: orange `flagged · left going since thu 24 dec, 12:38` (3 h 10 min earlier), no ticking time |
| 9 | A change shows without a reload | Run `t reset`, reload `/`, then run `t start`. Keep the page visible and don't touch it | Within about 60 seconds, `timer idle` becomes a time and `running` | browser | ✅ auto: `timer idle` became `running` 57 s after start by the page's own load, no focus event, page visible |
| 10 | Coming back to the window loads at once | Run `t reset`, reload `/`, run `t start`, then at once run `window.dispatchEvent(new Event("focus"))` in the page | The timer line shows `running` within about 2 seconds | browser | ✅ auto: `running` within 2 s of the focus event |
| 11 | Changes are announced once, away from the ticking value | Run `t reset`, reload `/`. In the page run `document.querySelector('.command-dock [aria-live]').textContent`. Run `t start back=890`, dispatch `focus` as in row 10, and read the same text after 3 seconds and again after 20 | First an empty text, then `Timer running`, then `15 minutes reached`. The ticking time is never in it | browser | ✅ auto: empty, then `Timer running`, then `15 minutes reached`; no ticking time |
| 12 | It never takes focus | Run `t reset start`, open `/`, and press Tab until focus has gone through the whole page | The timer line is never outlined. Focus goes from the page to the command line (`>`) | browser | ✅ auto: Tab went nav, log a lapse, `>`; timer line never focused or outlined |
| 13 | The reason prompt isn't covered at 800 x 600 | Run `t reset start back=11400`. Set the window to 800 x 600, open `/`, run the console setup from [`reason-prompt.md`](../manual-tests/reason-prompt.md), then `ask(7)`. Within 30 seconds run `[document.querySelector('.reason-prompt').getBoundingClientRect().bottom <= document.querySelector('.command-dock').getBoundingClientRect().top, document.documentElement.scrollWidth <= innerWidth]` | `[true, true]`. The whole strip is visible above the bar, and the bar shows the full flagged line and the `>` command line side by side. Don't answer the prompt | browser | ✅ auto: `[true, true]` in an 800 x 600 same-origin iframe (maximised window would not resize); strip above bar, full flagged line beside `>` |
| 14 | A focused control isn't covered at 800 x 600 | With the state of row 13, open `/calendar` at 800 x 600 and press Tab through every control | Each control, when focused, is fully visible above the bar | browser | ✅ auto: all 10 page controls on `/calendar` fully above the bar when tabbed to (800 x 600 iframe) |
| 15 | An unreachable backend shows as unavailable, and recovers | Run `t reset`, open `/`, stop the backend, and dispatch `focus` as in row 10. Then start the backend again **without** the `rm -rf` line, wait until it's ready, and dispatch `focus` again | `timer unavailable` in muted grey while the page and navigation still work, then `timer idle` | browser | ✅ auto: `timer unavailable` in grey with navigation working, then `timer idle` after restart |
| 16 | The look | Look at rows 2, 3, 6 and 8 at 1280 x 800 and 800 x 600 | The line fits the MILES style in `docs/design.md`, reads at a glance and looks clean beside the command line | human | 👤 human |

### Verification run
- Commit: fb1cc76 · Date: 2026-12-24 · Result: PASS
- ✅ 15 · ❌ 0 · 👤 1 (of which 0 were automatable rows that could not run)
- Row 16 is the owner's: the look is a judgement call.
- Rows 13 and 14 used an 800 x 600 iframe of the app, as the browser window would not resize.
- Row 9: earlier attempts did not count, as the browser window went hidden while left alone and the app does not poll then.
- No GIFs were exported (it would download files); observations come from screenshots and page reads.

## 8. Ready to merge?

Yes, once Verify passes, rows 13 and 14 above all. No further changes suggested. The owner can adjust the look afterwards.
