# PR #396: pre-session checklist dialog before a work block starts

Issue #295. Plan: `plan/issue-295-pre-session-checklist-dialog.md`. Approved in the third review round, after a revision that keeps a stray Enter from the element that gets focus back and scrolls the whole focused item into view.

## 1. Criticality
Criticality: med
Rated: a7726f52564b48ec15d9eb87ac1edecf10dfb15d

- Technical risk: med. The list now stands in front of every start from idle, in the shared code that runs all the timer's shortcuts. If it's wrong, `Alt S` could do nothing, start a run the owner didn't confirm, or skip the list without saying so (§4.1). Two criteria, the fit at 800 x 600 and the return of focus, have no automated test in a real browser. It also took three review rounds: the second found that a double or held `Enter` could permanently remove or move a checklist item on the Hours page (§2.2), which is now fixed and tested. Reverting the PR restores the old start. It changes no stored format, route or dependency, and a run started by mistake is an ordinary run that can be stopped.
- Design decisions: med. Starting a work block gains a step whenever items are stored (§3.1). It's noticeable every time, but the timer measures and stores work as before.
- Considered higher: high for technical risk, because a revert wouldn't bring back a checklist item removed by a stray `Enter`. It didn't apply because that fault is fixed, covered by automated tests and confirmed in Chromium, and what could be lost is one short line that is quick to retype. Also high for design, because starting a block is a core flow. It didn't apply because this is one extra key in front of the same start, the owner controls it through the items, and with no items nothing changes.
- Criteria resting only on testing-table rows: 12, 17

## 2. What was built

### 2.1 The list appears before the timer starts
The owner could already keep a list of things to get ready before working, on the Hours page, but nothing showed it at the moment it matters. Now `Alt S` with no run open shows those items as checkboxes under the heading "Before you start". `Enter` confirms the whole list, ticked or not, and the timer starts. `Esc` closes it and starts nothing. Resuming a paused run never shows it, because the block has already begun. With no items stored, the timer starts at once as before.

The arrows or `Tab` move between items and `Space` ticks. The dialog handles these keys itself (`frontend/src/timer/ChecklistDialog.tsx`), because MILES switches its normal shortcuts off while a dialog is open. The quickest route is `Alt S`, then `Enter`.

### 2.2 Protection against stray keys
The keys that open the list may still be held when it appears, so repeated key events neither tick nor confirm. A quick double `Enter` starts one run, because the timer accepts one command at a time (`frontend/src/timer/useTimerCommands.ts`). After an `Enter` closes the dialog, the rest of that press and a second `Enter` within 500 ms are dropped, so they can't press the element that gets focus back, such as a "Remove" button on the Hours page (`frontend/src/timer/ChecklistDialog.tsx`).

One gap remains when starting from the command palette (§4, note 6).

### 2.3 Keeping the start fast
MILES asks for the items at the same moment as it asks for the timer's state, so the wait is the slower of the two and not their sum. If the items don't come within 2 seconds, it stops waiting and starts the timer.

### 2.4 Compared with the plan
Built as planned, with no backend change. Checking in Chromium during the build found one fault the tests couldn't show: the browser put the focus on the scrolling list, so `Space` scrolled and ticked nothing. The first box now gets the focus explicitly, and a test covers it.

The second review round found two more, both fixed and confirmed in Chromium in the third: the stray `Enter` (§2.2), and a focused item that was partly cut off at 800 x 600. The whole item now scrolls into view.

## 3. Design decisions

### 3.1 Starting a work block now has a step in front of it
This touches the start of the focus timer, a core part. Before, `Alt S` started the clock straight away. Now it shows the owner's list first, and the clock starts on `Enter`, so time spent getting ready isn't counted as work. The issue chose this, along with letting `Enter` confirm an unfinished list: the list is a reminder, not a gate.

### 3.2 If the list can't be loaded, the timer starts without it
There is no message. The issue asked only that the owner can still start; the planner chose to start at once (`ASSUMED:`), because starting is what the owner asked for. The alternative was a message with a second key press.

### 3.3 Ticks are forgotten
They are never stored or sent, and each opening starts unticked. The scope chose this, because nothing would read them.

### 3.4 Smaller choices by the planner
All are `ASSUMED:`.
- `Enter` on the "Cancel" button cancels, so a focused button does what it says.
- If another dialog was opened while the items were loading, no list opens and nothing starts. Starting would skip the list.
- The dialog closes on `Enter` without waiting for the server. If the start fails, the timer line shows its usual "timer action failed".
- The arrows stop at the first and last item.
- After an `Enter` closes the dialog, a second one within 500 ms is dropped. Any other key or a click ends that at once.
- The heading is "Before you start" and the buttons are "Start" and "Cancel".

## 4. Technical notes

1. **A skipped list is silent.** If loading the items always failed, the owner would see the timer start normally and might not notice that the list had gone. The Hours page would show its own load error for the same items.
2. **A slow answer delays the start.** For up to 2 seconds nothing on screen shows that `Alt S` was received, and other timer shortcuts are ignored meanwhile. The items come from the same computer, so this should be rare.
3. **The 2-second limit covers only the items.** If the timer's own state or start request never returns, its shortcuts still do nothing until the page is reloaded. That was already so, and is in `docs/TODO.md`.
4. **The checklist is only a step in the UI.** The server doesn't know about it, so a start sent straight to the API skips it.
5. **Item text is private.** Failures while loading it are not written to the console, and a test checks that a failed start logs no item.
6. **Known gap: a quick double `Enter` in the command palette.** Starting the timer from the palette with two fast presses of `Enter` could confirm the checklist as soon as it appears, because the second is a new press and not a repeat of a held key. The owner would see the timer start with the list barely shown. Nothing is lost, and the run can be stopped. The thorough review confirmed it in Chromium with the presses 30 to 200 ms apart. It is in `docs/TODO.md`.

## 5. Check before deciding to merge

1. The testing table hasn't been run (§6). Rows 12 and 17 matter most, because no automated test covers what they check. Row 20 repeats, in a real browser, the fault that could remove an item.
2. Whether starting silently without the list is right (§3.2).
3. The look and wording (row 19). There was no mockup.
4. Whether the palette gap (§4, note 6) can wait. It is unfixed, and confirmed in Chromium.

## 6. Manual testing for this branch

These rows match `docs/manual-tests/checklist-dialog.md`, which has the setup and explains "Reset", `ENV` and "the page script". All data is invented.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Automated tests | `npm --prefix frontend test -- --run src/timer/ChecklistDialog.test.tsx src/timer/TimerCommands.test.tsx` | Exit code 0, and every test passes | cli | ✅ auto: exit 0, 2 files and 80 tests passed |
| 2 | The list opens before a start, in order and unticked | Reset, then press Alt+S on `/`. Run in the page: `document.activeElement.labels[0].textContent`. Then run `ENV; runs` | A dialog headed `Before you start` over a dimmed page, with unticked boxes `Water`, `Desk`, `Phone` in that order, then `Start` and `Cancel`. The script gives `Water`. The timer line still says `timer idle`, and `runs` hasn't gone up | browser | ✅ auto: dialog `Before you start`, `Water`, `Desk`, `Phone` unticked, then Start and Cancel (shown lowercase by the app's button style), script gave `Water`, `timer idle`, runs unchanged, gif 396-row2-list-opens.gif |
| 3 | Enter starts the timer with nothing ticked | Reset. Press Alt+S, then Enter. Run `ENV; runs` | The dialog closes, the timer line shows `running`, and `runs` is 1 higher than after the reset | browser | ✅ auto: dialog closed, `running`, runs 0 to 1, 0 console errors, gif 396-row3-enter-starts.gif |
| 4 | Arrows and Tab move, and Space ticks | Reset. Press Alt+S, Down, Space, Down, Down, Up, Up, Up, Tab. After each key look at which box has the focus outline | Focus goes to `Desk`, which Space ticks, then `Phone`, stays on `Phone`, then `Desk`, `Water`, stays on `Water`, then `Desk`. Only `Desk` is ticked, and the timer hasn't started | browser | ✅ auto: focus and outline went Desk, Phone, Phone, Desk, Water, Water, Desk; only `Desk` ticked, no start, gif 396-row4-arrows-space.gif |
| 5 | Enter on a box confirms the list and doesn't tick it | Reset. Press Alt+S, Space, Down, and then Enter | `Water` is ticked by Space. Enter closes the dialog, and the timer line shows `running` | browser | ✅ auto: Space ticked `Water`, Enter on `Desk` closed the dialog without ticking it, `running`, gif 396-row5-enter-on-box.gif |
| 6 | Esc starts nothing, and ticks aren't kept | Reset. Press Alt+S, Space, then Esc. Run `ENV; runs`. Press Alt+S again | After Esc: no dialog, `timer idle`, and `runs` as after the reset. The second time, no box is ticked | browser | ✅ auto: after Esc no dialog, `timer idle`, runs unchanged; reopened with nothing ticked, gif 396-row6-esc.gif |
| 7 | The two buttons | Reset. Press Alt+S, then Tab until `Cancel` has focus, and press Enter. Then press Alt+S and click `Start` | Enter on `Cancel` closes the dialog and leaves `timer idle`. The click on `Start` closes it, and the timer line shows `running` | browser | ✅ auto: Enter on Cancel left `timer idle`; click on Start showed `running`, gif 396-row7-buttons.gif |
| 8 | Resuming never shows the list | Reset. Press Alt+S, Enter, Alt+N, then Alt+S, about a second apart | `running`, then `paused · need`, then `running` with no dialog | browser | ✅ auto: `running`, `paused · need`, `running` with no dialog, gif 396-row8-resume.gif |
| 9 | With no items the timer starts at once | Run `ENV; fresh`, reload `/` and press Alt+S | No dialog. The timer line shows `running` | browser | ✅ auto: no dialog, `running`, gif 396-row9-no-items.gif |
| 10 | Held keys neither confirm nor tick | (a) Reset and hold Alt+S for 3 seconds. (b) Press Esc, press Ctrl+K, type `start or`, then press Enter and hold it for 3 seconds. Release it. Run `ENV; runs` | Both times the dialog opens and stays open with nothing ticked. The timer line says `timer idle`, and `runs` is as after the reset | browser | 👤 the browser tool can't hold a key down, so neither hold was run |
| 11 | A double Enter starts one run | Reset. Press Alt+S, then Enter twice as fast as possible. Run `ENV; runs` | `running`, and `runs` is exactly 1 higher than after the reset | browser | ✅ auto: `running`, runs up by exactly 1, gif 396-row11-double-enter.gif |
| 12 | Focus comes back to where it was | Reset. Open `/chat`, click into the text box and type `ab`. Press Alt+S, then Esc, and type `c`. Press Alt+S, then Enter, and type `d` | The box holds exactly `abcd`, with no extra line, and the timer line shows `running` | browser | ✅ auto: box held exactly `abcd` with focus, `running`, gif 396-row12-focus-return.gif |
| 13 | Items that can't be loaded don't stop the start | Reset. Run the page script with `Promise.reject(new TypeError("Failed to fetch"))` as `ANSWER`, then press Alt+S | No dialog and no message. The timer line shows `running` | browser | ✅ auto: no dialog or message, `running`, 0 console errors, gif 396-row13-load-fails.gif |
| 14 | Items that never come hold the start for 2 seconds | Reset. Run the page script with `new Promise(() => {})` as `ANSWER`, then press Alt+S | The timer line says `timer idle` for about 2 seconds, then `running`. No dialog and no message | browser | ✅ auto: `timer idle`, then `running` 2022 ms after Alt+S, no dialog or message, gif 396-row14-items-hang.gif |
| 15 | Another dialog opened during the wait wins | Reset. Run the page script with `new Promise((go) => setTimeout(go, 1500)).then(() => window.real(url, options))` as `ANSWER`. Press Alt+S, and within a second press Ctrl+K. Wait 3 seconds, then press Esc. Press Alt+S and wait 2 seconds | The command palette opens and stays, with no checklist over it. After Esc the timer line says `timer idle`. The second Alt+S opens the checklist | browser | ✅ auto: Ctrl+K 364 ms after Alt+S, palette stayed with no checklist, then `timer idle`; second Alt+S opened the checklist, gif 396-row15-other-dialog.gif |
| 16 | A start that fails says so quietly | Reset. Press Alt+S. Run in the page: `window.real = window.fetch; window.fetch = (url, options) => String(url).endsWith("/timer/start") ? Promise.reject(new TypeError("Failed to fetch")) : window.real(url, options);`. Click the `Water` box and press Enter. Reload the page | The dialog closes, and the timer line shows `timer idle` with a muted `timer action failed`. After the reload the note is gone and the timer is still idle | browser | ✅ auto: dialog closed, `timer idle` with muted `timer action failed`; gone after reload, still idle, gif 396-row16-start-fails.gif |
| 17 | A long list with long texts fits at 800 x 600 | Run `ENV; fresh $(seq -f 'Item%g' 14) $(printf 'x%.0s' $(seq 200))`, set the window to 800 x 600, reload `/` and press Alt+S. Run in the page: `[[...document.querySelectorAll('dialog[open] h2, dialog[open] button')].every((e) => { const r = e.getBoundingClientRect(); return r.top >= 0 && r.bottom <= innerHeight; }), (() => { const l = document.querySelector('.presession-list'); return l.scrollHeight > l.clientHeight && l.scrollWidth <= l.clientWidth; })()]`. Then press Down 14 times | The heading and both buttons are in view while only the list scrolls. The script gives `[true, true]`. The long text wraps. Each item scrolls into view with its whole focus outline as it gets focus | browser | ✅ auto: in an 800 x 600 frame (the window wouldn't resize), also 784 x 505: script `[true, true]`, heading and buttons in view, long text wrapped, every item in view with its whole outline over 14 Downs, gif 396-row17-long-list.gif |
| 18 | Ticks aren't sent, and item text isn't logged | Reset. Open the browser's network and console panels. Press Alt+S, Space, Down, Space, Enter. Run `ENV; grep -cE "Water\|Desk\|Phone" "$W/serve.log"` | Between the dialog opening and Enter, ticking sends no request. Enter sends one `POST /api/timer/start` whose body is `{}`. No item text is in the console. The command prints `0` | browser | ✅ auto: ticking sent nothing; Enter sent one `POST /api/timer/start` with body `{}`; no item text in the console; grep printed `0`, gif 396-row18-nothing-sent.gif |
| 19 | The look, and the desktop window | Reset. Look at the dialog at 1280 x 800 and at 800 x 600, with one box ticked. Then open it in the desktop window (row 15 of [`focus-timer-shortcuts.md`](../manual-tests/focus-timer-shortcuts.md) says how) and confirm it with Enter | The owner is happy with the heading, the wording and the spacing. In the window the keys work the same, with no beep | human | 👤 human |
| 20 | A stray Enter doesn't reach what had focus | Reset. Open `/hours`, Tab to the button that removes `Water`, press Alt+S, then Enter twice as fast as possible. Then Reset and repeat, holding Enter for 2 seconds instead. Wait a second and press Enter once | After the double and the held Enter the dialog is closed, the timer line shows `running`, and all three items are still there. The last, separate Enter removes `Water` | browser | 👤 the browser tool can't hold a key down, so the held Enter wasn't run. The double Enter part passed: dialog closed, `running`, all three items kept, and the later single Enter removed `Water`, gif 396-row20-stray-enter.gif |

### Verification run
- Commit: 4a1b5d9 · Date: 2026-12-27 · Result: PARTIAL
- ✅ 17 · ❌ 0 · 👤 3 (of which 2 were automatable rows that could not run)
- Row 10: the browser tool presses and releases each key, so it can't hold Alt+S or Enter for 3 seconds.
- Row 20: the same limit for the 2-second held Enter. The double Enter and the later single Enter behaved as expected.
- Row 17 ran in a same-origin frame of the stated size, because Chrome kept the window at its full size.

## 7. Docs updated

- `docs/manual-tests/checklist-dialog.md`: new page with the rows above and their setup.
- `docs/manual-tests/checklist-editor.md` and `focus-timer-shortcuts.md`: links to it. The second also says its rows need a database with no items.
- `docs/architecture.md`: the start step and its 2-second limit, and the dialog's place beside the checklist editor.
- `docs/design.md`: the dialog's look, marked as not yet confirmed by the owner.
- `docs/TODO.md`: the choices to confirm, the browser test gap, the palette gap, and the note about requests that never return.

## 8. Ready to merge? / Suggested further changes?

Ready to merge once the testing table has been run on the laptop and rows 12, 17 and 20 pass. One optional change: close the palette gap (§4, note 6), here or later.

## Cloud handoff
Issue: #295
PR: #396
Branch: feat/issue-295-pre-session-checklist-dialog
Base: main
Plan: plan/issue-295-pre-session-checklist-dialog.md
Reviewed: 09a384491c0c32ae3628a17997a7c1b0fb0e1636
Needs Verify: none
