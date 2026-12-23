# PR #274: Calendar section with the week view

Issue #173, task T19 of epic #5. Plan: `plan/issue-173-calendar-week-view.md`. One review round, approved in round 1.

## 1. Criticality
Criticality: med

- Technical risk: med. If this is wrong, the Calendar page shows an event on the wrong day, leaves one out or shows an error. It only reads events and stores nothing, so reverting the PR would put everything right. It is med rather than low because it adds a new section and a shared error boundary, and because no automated test covers "no sideways scroll at 800 x 600".
- Design decisions: med. Calendar is a new screen for events MILES already stores (§3.1), and the owner hasn't confirmed its look (§3.2).
- Considered higher: high on design, because this is the first time the calendar can be seen. It didn't apply: there is no Google sign-in on `main` yet, and no buttons, day view or source status, so the calendar doesn't yet work end to end for the owner. A read-only list of a week also doesn't change how the rest of MILES works.
- Criteria resting only on testing-table rows: 10 (no sideways scroll at 800 x 600, from the issue's "Delivers" list)

## 2. What was built

### 2.1 The week on one page
MILES could already pull and store calendar events, but nothing showed them. There is now a **calendar** link next to **home**. It opens the current week as seven lists, Monday to Sunday, headed by the week's dates. Each day lists its all-day events first, then the timed ones in order, or says "No events". The code is in `frontend/src/sections/Calendar.tsx`.

Each event shows its start time, its title and small written marks: `work` or `personal`, and where they apply `free`, `tentative` or `not answered`. An event over several days appears on each of them. One that runs past midnight shows "until 01:30" on the later day. Long titles stop after two lines.

In a window at least 1100px wide the days are seven columns. In a narrower one they stack.

### 2.2 Which week it shows
The week comes from the date in the page's address. With no date, or one that isn't real, the page asks the server what today is, because the browser must never work that out itself (its time zone could differ).

### 2.3 When something goes wrong
- **The first load fails:** an orange line says "Couldn't load the calendar."
- **A later load fails:** the last events stay, with an orange line saying they couldn't be refreshed. The heading comes from the events on screen, not the address, so old events never appear under a new week's dates.
- **The data can't be shown at all:** a plain message and a reload link replace the page, and the navigation stays. This is a new shared part, `frontend/src/shell/ErrorBoundary.tsx`. Only Calendar uses it so far.

### 2.4 Compared with the plan
No divergence. All the plan's assumptions hold in the code.

## 3. Design decisions

### 3.1 The calendar is visible in MILES
- **Component:** a new section. It isn't yet a core part, because nothing else depends on this screen.
- **Before:** events could be pulled and stored but not seen. **After:** the week can be read inside MILES, read-only.
- **Chosen by:** the issue and scope §3.11. They chose lists over an hour grid.

### 3.2 The look is a proposal
- No approved design covers a calendar, so this follows the general rules in `docs/design.md`. That file now has a "Calendar" part marked as not yet confirmed by the owner.
- Work and personal differ only by a written mark, because the design rules allow no extra accent colour.
- **Chosen by the planner (`ASSUMED:`):** day headings read "Tuesday 1 April", without the year, in Geist, because Michroma is too wide for seven columns. The two-line cut on titles also applies when the days are stacked.

### 3.3 Limits until the next tasks
All are planner assumptions (`ASSUMED:`) that follow the split between tasks:
- Asking for the day view shows the week, and day headings aren't links (T20).
- There are no previous, next or refresh buttons, so in the desktop window only the current week can be reached (T20, T21).
- Events load again only when the date in the address changes (T21).

## 4. Technical notes

- **Stale answers are dropped.** Leaving a week cancels its request, so a slow answer can't replace the newer week.
- **All-day events are moved first in the page.** The server sorts by start, so an event continuing from the day before would otherwise come above them.
- **Event text is always plain text.** A title containing HTML shows its tags and can't run anything. A test covers it.
- **New shared styles:** the line colour (`--color-line`) and list rows with dividers. No new dependency.
- **Risk: an unconnected calendar looks like a free week.** Until T21 adds the source status, a week with no source set up, or no successful pull, says "No events" every day. Don't rely on the page to show you're free until then.

## 5. Anything the human should check

- **The look** (row 12). The screenshots are in the PR description.
- **Day headings wrap unevenly.** At 1280px most take two lines, while "Friday 25 December" fits on one. The dividers still line up.
- **No sign of loading between weeks.** While another week loads, the old one stays on screen. It will matter more once T20 adds the buttons.
- **`readQuery` in `frontend/src/calendar/dates.ts` is unused** outside its tests. T20 should use it or remove it.

All four are recorded in `docs/TODO.md`.

**Before merging:** remove `plan/issue-173-calendar-week-view-screenshots/` (4 PNGs) along with the plan. The PR description links to the images at a fixed commit.

## 6. Docs updated

- `docs/TESTING_AND_EVALUATION.md`: new section 55. The builder had already updated sections 9 and 11 for the new link.
- `docs/TODO.md`: the reviewer's correction about the error boundary, follow-ups for T20 and T21, and three calendar entries brought up to date.
- `docs/architecture.md`: where the error boundary is and when to use it.
- `README.md`: the window no longer shows only Home.
- `docs/design.md`: the proposed Calendar look and the line colour, written by the builder.

## 7. Manual testing for this branch

Setup is in `docs/TESTING_AND_EVALUATION.md` section 55: the UI dev server plus `npm run fake-calendar` on port 8765, with temporary folders. Rows 6 to 9 replace `fetch` in the page; reload the page after each.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Calendar opens on the current week | Open `/` and click `calendar` | The address is `/calendar`. The heading names this week, Monday to Sunday, such as `21 to 27 December 2026`. Below are seven day headings from Monday to Sunday, such as `Monday 21 December`. Only today's ends in `· today`, and it is brighter than the others | browser | ✅ auto: `/calendar`, heading `21 to 27 December 2026`, seven days, only Wednesday ends `· today` and is brighter; 0 console errors |
| 2 | Events show their time, title and marks | On `/calendar`, find the events named in the next column | Every event is marked `work` or `personal`. Thursday: `08:00` `(no title)`, and `Held for brass polishing` with a grey title and the mark `free`. Tuesday: `Fog signal drill (not answered)` with the mark `not answered`. Today: `Tide table planning` with the mark `tentative`. Wednesday: the title starting `Quarterly review of the lighthouse` stops after at most two lines, ending in an ellipsis if cut | browser | ✅ auto: all 18 entries marked work/personal; `(no title)`, grey `free` entry, `not answered`, `tentative` as described; long title cut to two lines with ellipsis |
| 3 | Events over several days show on each day, and all-day events come first | On `/calendar`, find `Harbour inspection visit` and `Overnight storm watch` | `Harbour inspection visit` is `all day` on Tuesday, Wednesday and Thursday, above every timed event, and not on Friday. `Overnight storm watch` is `22:00` on Friday and `until 01:30` on Saturday, where it is below `Island camping trip` (`all day`) | browser | ✅ auto: inspection visit `all day` Tue to Thu above timed events, not Fri; storm watch `22:00` Fri, `until 01:30` Sat below camping trip |
| 4 | The address picks the week, and an empty day says so | Open `/calendar?view=week&date=2031-04-01` | The heading is `31 March to 6 April 2031`. All seven days say `No events`, and none says `today` | browser | ✅ auto: `31 March to 6 April 2031`, seven `No events`, no `today` |
| 5 | A date that isn't real, or the day view that isn't built yet, shows a week | Open `/calendar?date=2031-02-30`, then `/calendar?view=day&date=2031-04-01` | First this week, as in row 1. Then the week `31 March to 6 April 2031`, not one day | browser | ✅ auto: `?date=2031-02-30` showed this week; `view=day` showed the week 31 March to 6 April 2031 |
| 6 | A failed reload keeps the events | Open `/calendar?date=YYYY-MM-DD` with today's date. Run in the page: `window.fetch = () => Promise.reject(new TypeError('offline'))`. Click `calendar` | The heading and events stay. Above them is the orange line `Couldn't refresh the events. These are the last ones loaded.` | browser | ✅ auto: heading and events stayed, orange `Couldn't refresh the events` line above them |
| 7 | The first load says it is loading | Open `/`. Run in the page: `window.fetch = () => new Promise(() => {})`. Click `calendar` | The heading `Calendar` and the text `Loading the calendar…`, with no days | browser | ✅ auto: `Calendar` and `Loading the calendar…`, no days |
| 8 | Data that can't be shown gives a message, not a blank app | Open `/`. Run in the page: `window.fetch = async () => new Response(JSON.stringify({ today: '2031-04-01', start: '2031-03-31', end: '2031-04-07', events: null }))`. Click `calendar`, then click `Reload the page` | First the heading `Something went wrong`, the text `This page couldn't be shown.` and the link `Reload the page`, with the navigation still at the top. After the link, this week's events show as in row 1 | browser | ✅ auto: `Something went wrong` message and link with navigation at top (React logs the caught TypeError, as expected); link brought back this week |
| 9 | Event text is never treated as HTML | Open `/`. Run in the page: `window.fetch = async () => new Response(JSON.stringify({ today: '2031-04-01', start: '2031-03-31', end: '2031-04-07', events: [{ id: 'x', workspace: 'work', title: '<b>bold</b>', all_day: true, start: '2031-04-01', end: '2031-04-02', shows_as: 'busy', response: 'none' }] }))`. Click `calendar` | Under `Tuesday 1 April · today`, the title reads `<b>bold</b>` with the tags visible, not in bold | browser | ✅ auto: title shows `<b>bold</b>` literally under `Tuesday 1 April · today`, no `b` element |
| 10 | Seven columns from 1100px, stacked below, and never a sideways scroll | Open `/calendar`, then run in the page: `await (async () => { const out = []; for (const [w, h] of [[1280, 800], [1100, 800], [1099, 800], [800, 600]]) { const f = document.createElement('iframe'); f.style.cssText = 'position:fixed;border:0;width:' + w + 'px;height:' + h + 'px'; f.src = '/calendar'; document.body.append(f); await new Promise(r => f.onload = r); await new Promise(r => setTimeout(r, 2000)); const d = f.contentDocument; const root = d.documentElement; const columns = f.contentWindow.getComputedStyle(d.querySelector('.calendar-week')).gridTemplateColumns.split(' ').length; out.push([w, columns, root.scrollWidth <= root.clientWidth].join(' ')); f.remove(); } return out.join(' ; '); })()` | Returns `1280 7 true ; 1100 7 true ; 1099 1 true ; 800 1 true` | browser | ✅ auto: returned `1280 7 true ; 1100 7 true ; 1099 1 true ; 800 1 true` |
| 11 | The automated tests pass | `npm --prefix frontend run test -- src/sections/Calendar.test.tsx src/App.test.tsx; echo "exit $?"` | Every test passes and the last line is `exit 0` | cli | ✅ auto: 2 files, 33 tests passed, `exit 0` |
| 12 | The look suits the owner | Open `/calendar` at your usual window size, then in a window narrower than 1100px | You're happy with the columns, the headings that wrap, the marks and the spacing | human | 👤 human |

### Verification run
- Commit: 909fe68 · Date: 2026-12-23 · Result: PASS
- ✅ 11 · ❌ 0 · 👤 1 (of which 0 were automatable rows that could not run)
- Row 12 is for the owner (the look).
- No GIFs were exported (exporting downloads a file); rows were checked with screenshots and page reads.

## 8. Ready to merge? / Suggested further changes?

Ready to merge once Verify passes, row 10 in particular, and the screenshots folder is removed. No changes are needed on this branch. The open points in §5 can go to T20 and T21, or to a follow-up if the owner wants a different look.
