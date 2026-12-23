# PR #275: Calendar day view, controls and single-key navigation

Issue #174, task T20 of epic #5. Plan: `plan/issue-174-calendar-day-view.md`.

## 1. Criticality
Criticality: med

- Technical risk: med. It took two review rounds: the first found that the day view gave a misleading end time on the middle days of a long event (fixed and tested). It also changes the shared error boundary, though only for callers that opt in. Calendar only reads here, so nothing is stored, sent or deleted, and reverting the PR would put everything right.
- Design decisions: med. A new view of data the week view already showed, plus the first way to move between dates on screen (§3.1, §3.2).
- Considered higher: high on design, because Calendar becomes navigable. It didn't apply: what the calendar is and where its events come from are unchanged.
- Criteria resting only on testing-table rows: 3 (nothing cut off), 14 (button size, corners and fit at both window sizes)

## 2. What was built

### 2.1 Seeing one day in full
The week view has seven narrow columns, so it cuts long titles and leaves out end times and locations. The new day view shows one day as a single list, all-day events first. Each event has its start and end, whole title, location, calendar name, workspace and marks such as `tentative`. When an event starts or ends on another day, the row names that day, so "until 14:00" can't be mistaken for today. It is `DetailRow` in `frontend/src/sections/Calendar.tsx`.

### 2.2 Moving around
Before, the only way to see another week was to edit the address. Now one row of buttons does it: `day`, `week`, `previous`, `today`, `next`. Each shows its key (`d`, `w`, `p`, `t`, `n`), and each week day's heading opens that day. The address holds the view and date, so a reload or Back returns to the same place. `today` removes the date, so the server decides what today is, not the browser.

### 2.3 Keeping your place
Keyboard use breaks if focus disappears when the data changes. The buttons therefore sit outside the data and never reload, and a focused day heading stays focused when the week changes. While a new range loads, the old one stays under a "Loading…" line. Screen readers then hear the new range.

### 2.4 Recovering from bad data
In the review of #173, an answer that couldn't be shown left Calendar stuck on an error message. Now the message replaces only the days, the buttons still work, and the next range that loads clears it. The shared `ErrorBoundary` gained an optional `resetKey` for this.

### 2.5 Compared with the plan
Everything planned was built. The one change came from the first review: the plan's wording for long events now adds the end's date on every day before the last. An all-day event with an unreadable date is now left out, which closes an item in `docs/TODO.md`.

## 3. Design decisions

### 3.1 Calendar has a day view
Calendar is one section of MILES, not its core. Before, `?view=day` showed the week. After, it shows one detailed day. The issue asked for this.

### 3.2 Buttons and single keys, active only inside the section
Before, there were no controls. After, there are five buttons with keys. The issue chose keys that act only while focus is inside Calendar, to keep global shortcuts for #49. In practice, right after clicking `calendar` in the navigation the keys do nothing until you Tab or click into the card.

### 3.3 Smaller choices by the planner (`ASSUMED:`)
- After Enter on a day heading, or `d` or `w` while on one, focus goes to the `day` or `week` button, because the heading no longer exists.
- The current view's button has a 2px highlight outline and highlight text, like a chosen option in the choice list.
- The day view adds the end's date when an event ends on a later day than the one shown, such as "until 14:00 on Thursday 3 April". The last day keeps the bare "until".
- Each button press adds a step to the browser's Back history, the router's default.
- The range is announced only after a change, not when the section opens.

## 4. Technical notes

- **First outlined button.** `main` had none, so `.button` in `frontend/src/styles.css` is now the shared style that later screens should reuse. A mistake there would show on each of them.
- **Date fallback moved.** `readQuery` no longer takes today as an argument. It returns no date when the address has none, and Calendar asks the server. If this went wrong, Calendar would open on the wrong week.
- **Before the first load finishes,** `previous` and `next` do nothing if the address has no date, because today isn't known yet.
- **No new dependency,** and no backend change.

## 5. Check before merging

1. **Screenshots:** `plan/issue-174-calendar-day-view-screenshots/` must be removed before the merge. The PR description links to them by commit.
2. **Verification** passed on fd85c4f (§7). Only row 16, the owner's check of the look, is left.
3. Known gaps, none blocking, all in `docs/TODO.md`:
   - The first range shown after a failed or interrupted first load isn't announced to screen readers.
   - `today` doesn't reload when the address has no date, so after midnight it stays on the old day and it doesn't retry a failed load. T21 is to cover this.
   - The week view still says a bare "until 14:00" on the middle days of a long event.
4. The invented calendars have no locations, so a location has only been shown from made-up answers (row 5), not from a real calendar.

## 6. Docs updated

- `docs/design.md`: how each view words an event's times (the reviewer's fix).
- `docs/TODO.md`: the reviewer's two follow-ups, two choices for the owner to confirm, and what is still unchecked about `location`.
- `docs/architecture.md`: the error boundary's `resetKey`.
- `docs/TESTING_AND_EVALUATION.md`: new section 56. Corrected section 40 (`readQuery` changed) and section 55 rows 4, 5 and 8 (the day view and buttons now exist).
- `README.md`: the calendar now has week and day views.

## 7. Manual testing for this branch

Start the UI dev server and the fake-calendar backend on port 8765, both as in "Local verification setup" in `docs/TESTING_AND_EVALUATION.md`. All events are invented. "Run in the page" means the DevTools console or the browser tool's JavaScript runner, and "press" means a real key press. The keys work only while focus is inside Calendar's card.

| Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|
| 1. The five buttons show, with the current view marked | Open `/calendar` | Under the heading, one row of outlined buttons: `day d`, `week w`, `previous p`, `today t`, `next n`. Only `week` has a green outline and green text | browser | ✅ auto: five outlined buttons with key hints, only week green; 0 console errors |
| 2. The day view shows one day in full | Open `/calendar?view=week`, then click the heading of today's column (it ends in `· today`) | The page heading is today's full date with the year, `day` is the green button, and `today` stands above a single list. The all-day events come first. `Lamp room stand-up` shows `09:00 to 09:30`, `Invented work` and `work`. `Tide table planning` shows `11:00 to 12:30` and `tentative` | browser | ✅ auto: Wed 23 December 2026 with day green, today above one list, all-day first, stated times, calendar, workspace and tentative shown |
| 3. Nothing is cut off in the day view | Open `/calendar`, click the heading of the Wednesday column, then run in the page: `[...document.querySelectorAll('.calendar-title')].every(e => e.scrollHeight <= e.clientHeight + 1 && e.scrollWidth <= e.clientWidth + 1)` | `Quarterly review of the lighthouse lamp polishing rota` shows its whole title, ending in `while the keeper is away`, with no ellipsis. The script returns `true` | browser | ✅ auto: long title shown whole on one line, script returned true |
| 4. An event that runs past midnight names the other day | Open `/calendar`, click the heading of the Friday column, then press `n` | On Friday, `Overnight storm watch` shows `22:00 to 01:30 on Saturday` and that Saturday's day and month. On Saturday it shows `until 01:30`, and `from 22:00 on Friday` with that Friday's day and month | browser | ✅ auto: Friday 22:00 to 01:30 on Saturday 26 December; Saturday until 01:30 and from 22:00 on Friday 25 December |
| 5. A middle day of a long event names the day it ends, and location shows | Open `/`. Run in the page: `window.fetch = async (u) => { const q = new URL(u, location.origin).searchParams; return new Response(JSON.stringify({ today: '2031-04-02', start: q.get('start'), end: q.get('end'), events: [{ id: 1, workspace: 'work', calendar_name: 'Made-up team', title: 'Retreat', location: 'Made-up hall', all_day: false, start: '2031-04-01T10:00:00+13:00', end: '2031-04-03T14:00:00+13:00', shows_as: 'busy', response: 'none' }] })) }`. Click `calendar`, click the `day` button, then press `n`. Reload the page afterwards | On `Wednesday 2 April 2031`: `until 14:00 on Thursday 3 April`, `Retreat`, `from 10:00 on Tuesday 1 April`, `Made-up hall`, `Made-up team` and `work`. After `n`, on `Thursday 3 April 2031`: `until 14:00` with no date after it | browser | ✅ auto: 2 April shows every listed text; 3 April shows bare until 14:00 |
| 6. Every button works from the keyboard | Open `/calendar?view=week&date=2031-04-16`. Press Tab until `next` has the focus outline and press Enter. Then use Tab or Shift+Tab to reach `previous` and press Space, `day` and Enter, `week` and Space, `today` and Enter | The headings are, in order: `21 to 27 April 2031`, `14 to 20 April 2031`, `Wednesday 16 April 2031`, `14 to 20 April 2031`, then this week. The focus outline stays on the button just pressed | browser | ✅ auto: real Tab/Enter/Space gave the five headings in order, outline stayed on the pressed button |
| 7. The single keys work inside Calendar | Open `/calendar?view=week&date=2031-04-16` and click the `week` button. Press `d`, `n`, `p`, `w`, `t`, one at a time | The headings are, in order: `Wednesday 16 April 2031`, `Thursday 17 April 2031`, `Wednesday 16 April 2031`, `14 to 20 April 2031`, then this week | browser | ✅ auto: d, n, p, w, t gave the five headings in order |
| 8. A key with a modifier, or pressed outside Calendar's card, does nothing | Open `/calendar?view=week&date=2031-04-16`, click the `week` button and press Alt+N, then Shift+N. Then press Shift+Tab until the `calendar` link at the top has the focus outline, and press `n` | The heading stays `14 to 20 April 2031` and the address doesn't change | browser | ✅ auto: Alt+N, Shift+N and n on the calendar link left heading and address unchanged |
| 9. A day opens from its heading with Tab and Enter, and the keys go on working | Open `/calendar?view=week&date=2031-04-01`. Press Tab until `Tuesday 1 April` has the focus outline, press Enter, then press `n` | The heading becomes `Tuesday 1 April 2031`, with the focus outline on `day`. After `n` it is `Wednesday 2 April 2031` | browser | ✅ auto: Tuesday 1 April 2031 with outline on day, then Wednesday 2 April 2031 |
| 10. Moving across a month end and a year end | Open `/calendar?view=day&date=2031-04-30` and click `next`. Then open `/calendar?view=week&date=2031-12-31` and click `next`, then `previous` | `Thursday 1 May 2031`. Then `5 to 11 January 2032`, then `29 December 2031 to 4 January 2032` | browser | ✅ auto: 1 May 2031; 5 to 11 January 2032; 29 December 2031 to 4 January 2032 |
| 11. Reloading, and the browser's Back, keep the view and date | Open `/calendar?view=day&date=2031-04-30`, click `next`, reload the page, then go back once in the browser | After the reload the address is `/calendar?view=day&date=2031-05-01` and the heading `Thursday 1 May 2031`. After Back, `Wednesday 30 April 2031` | browser | ✅ auto: after reload view=day date=2031-05-01 and Thursday 1 May 2031; Back gave Wednesday 30 April 2031 |
| 12. The old range stays while the next loads, then the new one is announced | Open `/calendar?view=week&date=2031-04-01`. Run in the page: `window.real = window.fetch; window.fetch = (...a) => new Promise(r => setTimeout(r, 5000)).then(() => window.real(...a))`. Click `next`, and run `document.querySelector('[role=status]').textContent` at once and again after 6 seconds. Reload the page afterwards | At once: `Loading…` shows above the old days, the heading is still `31 March to 6 April 2031`, and the script returns `Loading…`. Later the heading is `7 to 13 April 2031`, no loading line shows, and the script returns `7 to 13 April 2031` | browser | ✅ auto: Loading… over old days and in status; later 7 to 13 April 2031 in heading and status, no loading line |
| 13. The buttons still work after data that can't be shown | Open `/`. Run in the page: `window.real = window.fetch; window.fetch = async () => new Response(JSON.stringify({ today: '2031-04-01', start: '2031-03-31', end: '2031-04-07', events: null }))`. Click `calendar`. Then run `window.fetch = window.real` and click `next` | First `Something went wrong` below the buttons. After `next`, the heading is `7 to 13 April 2031` and seven days say `No events` | browser | ✅ auto: Something went wrong under the buttons (the only console error, the expected caught one); next gave 7 to 13 April 2031 with seven No events |
| 14. The buttons are 52px high with 12px corners, and the day view never scrolls sideways | Open `/calendar`, then run in the page: `await (async () => { const out = []; for (const [w, h] of [[1280, 800], [800, 600]]) { const f = document.createElement('iframe'); f.style.cssText = 'position:fixed;border:0;width:' + w + 'px;height:' + h + 'px'; f.src = '/calendar?view=day'; document.body.append(f); await new Promise(r => f.onload = r); await new Promise(r => setTimeout(r, 2000)); const d = f.contentDocument; const root = d.documentElement; const b = [...d.querySelectorAll('.calendar-controls button')]; out.push([w, b.length, b.every(x => x.offsetHeight === 52), f.contentWindow.getComputedStyle(b[0]).borderRadius, root.scrollWidth <= root.clientWidth].join(' ')); f.remove(); } return out.join(' ; '); })()` | Returns `1280 5 true 12px true ; 800 5 true 12px true` | browser | ✅ auto: returned 1280 5 true 12px true ; 800 5 true 12px true |
| 15. The automated tests pass | `npm --prefix frontend run test -- src/sections/CalendarControls.test.tsx src/sections/Calendar.test.tsx src/calendar/dates.test.ts; echo "exit $?"` | Every test passes and the last line is `exit 0` | cli | ✅ auto: 3 files, 133 tests passed, exit 0 |
| 16. The look suits the owner | Open `/calendar` and `/calendar?view=day` at your usual window size | You're happy with the buttons, the key hints, the wide time column and the spacing | human | 👤 human |

### Verification run
- Commit: fd85c4f · Date: 2026-12-23 · Result: PASS
- ✅ 15 · ❌ 0 · 👤 1 (of which 0 were automatable rows that could not run)
- No GIFs were exported, because that downloads files through the browser; rows were checked with screenshots.

## 8. Ready to merge?

Yes, once the screenshots folder is removed. Verify passed, including rows 3 and 14. No further changes suggested for this PR; the gaps in §5 can wait for T21 and later work.
