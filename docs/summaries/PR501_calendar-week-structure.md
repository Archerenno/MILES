# PR #501: a clearer Calendar week view

Issue #394. Plan: `plan/issue-394-calendar-week-structure.md`. Round 1 of the review declined the PR and round 2 approved it (§2.4).

## 1. Criticality
Criticality: med
Rated: 5504037fc1a95751a739e8b499847a76deda975d

- Technical risk: med. The PR needed two review rounds, and no automated test checks how the screen is drawn: the tests read the stylesheet's text, so the match with the approved design rests on testing-table rows. If something is wrong, Calendar is harder to read or an event is drawn on the wrong day's column. The stored events don't change. Reverting the PR restores the old screen completely, because it changes only the frontend and docs.
- Design decisions: low. The same events, buttons, keys and addresses are shown in a new layout and style (§3.1 to §3.4).
- Considered higher: high on technical risk, no, because nothing would remain wrong after a revert. Med on design, because the week now looks very different, but that is layout and styling, and the owner approved it.
- Criteria resting only on testing-table rows: 1, 2, 3, 4, 5, 6, 7, 8, 9, 17, 18 (the drawn layout for "The built screen matches the approved design"; which events go where, and the stylesheet's key values, have automated tests)

## 2. What was built

### 2.1 The week as seven boxes
The owner said the week's text seemed to float. Each day is now an outlined box with its own header, holding the weekday over the day number. Today's header is filled green and its whole box has a green border, so it can be found at a glance. All seven boxes share the same three rows (header, all-day events, timed events), so their dividers line up however long one day is. This is in `frontend/src/sections/Calendar.tsx` and `frontend/src/styles.css`.

### 2.2 All-day events in their own strip
An event over several days used to be repeated in each day's list. It is now one bar across the days it covers, in a strip between the headers and the timed events. Two events that share a day must not be drawn over each other, so each bar goes on the highest line that is free for all its days, and an event that began last week or ends next week stops at the edge of this one. `allDayBars` in `frontend/src/calendar/dates.ts` works this out. A day that has only a bar over it doesn't say "No events".

### 2.3 Timed events, the day view and the source panel
Each timed event is a solid block holding its time, title and marks. One marked free has a dashed outline and no fill. The day view uses the same box, header and blocks, and still shows every detail. The lines saying when each calendar was last updated moved from above the events to a small panel at the bottom left. The buttons moved up beside the page heading.

### 2.4 Compared with the plan
Built as planned. Round 1 of the review found two side effects outside the week view that the PR hadn't mentioned. The "No calendar is connected" heading had become bold and no longer broke long text, and the day view showed the owner's calendar names in lower case. Both are fixed, and each now has a test.

## 3. Design decisions
No decision changes how Calendar works. These are the ones the owner will see, largest first.

### 3.1 The week is always seven columns
- **Component:** the week view, which is Calendar's default screen.
- **Before:** seven columns from 1100px wide, and days stacked under each other below that.
- **After:** seven columns at every size. In a small window the columns are narrow and the page scrolls down when a day doesn't fit.
- **Chosen by:** the issue, with the scrolling detail as an `ASSUMED:` by the planner.

### 3.2 All-day events are bars with less on them
- **Before:** repeated on each day, with `all day` and every mark.
- **After:** one bar with the title, cut if too long, plus `tentative` or `not answered`. Whether it is `work` or `personal` is only in the day view. A free one is dashed.
- **Chosen by:** the issue chose the bar. The planner assumed what it holds, because the design has one cut line and muted text is too faint on the bar's colour. The strip also keeps one bar's height in an empty week (`ASSUMED:`), so timed events don't jump between weeks.

### 3.3 Timed titles are no longer cut, and day headers lose the month
- **Before:** titles stopped after two lines in the week, and a day read "Tuesday 1 April".
- **After:** titles wrap in full, so a busy day is taller. A day reads "Tuesday" over "1", with the month only in the page heading.
- **Chosen by:** the issue. Keeping `free`, `tentative` and `not answered` on the blocks is an `ASSUMED:`, so that a visual change doesn't drop information.

### 3.4 The day view follows the week
- **Before:** one plain list, with "today" above it.
- **After:** one box with the same header, all-day events as grey blocks above a divider, then the timed blocks. Nothing is cut.
- **Chosen by:** the issue asked for it to match. The exact look is an `ASSUMED:`.

"No events" and the line about dates not fetched weren't in the design. Both stay (`ASSUMED:`), the latter above the days.

## 4. Technical notes

### 4.1 Layout
The boxes use CSS subgrid to share rows, as the old wide layout did. The bars are one list laid over the same seven columns, because one bar belongs to several days. If the two grids drifted apart, a bar would sit over the wrong day; rows 4 and 14 would show it.

### 4.2 Tests on the stylesheet
Tests here don't apply CSS. They check that particular rules are in `styles.css`, so they catch a removed rule but not one overridden elsewhere. Round 1's two faults had no such check at all until the fix added them.

### 4.3 Known cosmetic limits
- At 1280px wide, a long week heading pushes the buttons onto the next line.
- At 800px, "Wednesday · today" takes two lines. At 1280px and at 800px, `tentative` or `not answered` can be cut on a one-day bar. The day view shows it.

### 4.4 Checks
CI (backend and frontend) passes on the rated commit. In the cloud container two backend iCloud tests fail on untouched `main` too, because its proxy refuses `caldav.icloud.com`.

There is no new dependency, setting, route or stored data.

## 5. Anything the human should check
- Look at the week and the day view at your usual window size and at 800 x 600 (row 11). The owner hasn't seen the built screen yet, and the mockup is private, so this summary can't confirm the match.
- Decide whether leaving `work` or `personal` off all-day bars is fine (§3.2).
- Verify hasn't run, so the browser rows below are unchecked.

## 6. Docs updated
- `docs/TESTING_AND_EVALUATION.md`: §55 row 2 matches the new marks and wrapping, §55 links to the new test page, and §57 row 1 no longer places the source lines under the buttons.
- `docs/TODO.md`: the look entry reflects the approved design, and two new entries hold the open details and the cosmetic limits.
- Already on the branch from the build: `docs/design.md` ("Calendar"), `docs/manual-tests/calendar-week-view.md` and the changed rows of §55 to §57.

## 7. Manual testing for this branch

Set up as in §55 of `docs/TESTING_AND_EVALUATION.md`: the UI dev server and the fake-calendar backend on port 8775. The last column says where the row is kept in the docs; "week-view" is `docs/manual-tests/calendar-week-view.md`.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified | Kept in |
|---|---|---|---|---|---|---|
| 1 | Each day is its own box with a distinct header | Open `/calendar` | Seven equal columns, Monday to Sunday, 8px apart, each with a thin grey border and rounded corners down to the bottom of the card. Each header has the weekday in grey over the day number in wide letters, above a divider | browser | pending | week-view 1 |
| 2 | Today is clear at a glance | Open `/calendar` | Today's header is filled green with dark text and says `· today`, and its whole box has a green border. No other box is green | browser | pending | week-view 2 |
| 3 | A week without today highlights nothing | Open `/calendar?date=2031-04-01` | No header is filled, no box has a green border and every day says `No events` | browser | pending | week-view 3 |
| 4 | All-day events span their days in a shared strip | On `/calendar`, look between the headers and the timed events | `Harbour inspection visit` is one grey bar from Tuesday to Thursday. Bars that overlap are on separate lines. A divider closes the strip across all seven columns | browser | pending | week-view 4 |
| 5 | Timed events are solid blocks, and free ones are dashed | On `/calendar`, look at `Lamp room stand-up` and `Held for brass polishing` | The first is a dark block holding its time, title and `work`. The second has a dashed outline, no fill and a grey title, and says `free` | browser | pending | week-view 5 |
| 6 | Long titles wrap in a block and are cut in a bar | Set the window to 800 x 600 and open `/calendar` | The title starting `Quarterly review of the lighthouse` wraps in full. A title too long for its bar ends in an ellipsis. Nothing scrolls sideways | browser | pending | week-view 6 |
| 7 | A day that doesn't fit scrolls | At 800 x 600, scroll to the bottom of `/calendar` | Every event can be reached, the boxes grow with the longest day, and the command line stays in view | browser | pending | week-view 7 |
| 8 | The source status has its own panel | Open `/calendar` | A small outlined panel at the bottom left, below the boxes, with one line per source | browser | pending | week-view 8 |
| 9 | The day view matches | Open `/calendar?view=day` | One box with today's green header and border, the all-day events as grey blocks above a divider, then the timed blocks with every detail | browser | pending | week-view 9 |
| 10 | A day opens from anywhere on its header | Open `/calendar`, then press Tab to a day header and press Enter | The focus outline goes around the whole header, today's included, and Enter opens that day | browser | pending | week-view 10 |
| 11 | The look matches the approved design | Open `/calendar` and `/calendar?view=day` at your usual window size and at 800 x 600 | You're happy with the boxes, the today highlight, the bars, the blocks and the panel | human | 👤 human | week-view 11 |
| 12 | Calendar opens on the current week | Open `/` and click `calendar` | The address is `/calendar`. The heading names this week, Monday to Sunday, such as `21 to 27 December 2026`. Below are seven boxes from Monday to Sunday, each headed by the weekday over the day number. Only today's says `· today`, with a filled green header and a green border | browser | pending | §55 row 1 |
| 13 | Events show their time, title and marks | On `/calendar`, find the events named in the next column | Every timed event is marked `work` or `personal`. Thursday: `08:00` `(no title)`, and `Held for brass polishing` with a grey title and the mark `free`. Tuesday: `Fog signal drill (not answered)` with the mark `not answered`. Today: `Tide table planning` with the mark `tentative`. Wednesday: the title starting `Quarterly review of the lighthouse` wraps in full and is not cut | browser | pending | §55 row 2 |
| 14 | All-day events have their own strip, and timed events over midnight show on each day | On `/calendar`, find `Harbour inspection visit` and `Overnight storm watch` | `Harbour inspection visit` is one bar in the strip from Tuesday to Thursday, above every timed event, and not over Friday. `Overnight storm watch` is `22:00` on Friday and `until 01:30` on Saturday, below the bar `Island camping trip` | browser | pending | §55 row 3 |
| 15 | The address picks the week, and an empty day says so | Open `/calendar?view=week&date=2031-04-01` | The heading is `31 March to 6 April 2031`. All seven days say `No events`, and no day heading says `· today` | browser | pending | §55 row 4 |
| 16 | Event text is never treated as HTML | Open `/`. Run in the page: `window.fetch = async () => new Response(JSON.stringify({ pulling: false, window: { start: '2031-03-01', end: '2031-10-01' }, sources: [{ source: 'google', workspace: 'work', state: 'ok', missing: [], last_success_at: null, covered_start: '2031-01-01', covered_end: '2032-01-01' }], today: '2031-04-01', start: '2031-03-31', end: '2031-04-07', events: [{ id: 'x', workspace: 'work', title: '<b>bold</b>', all_day: true, start: '2031-04-01', end: '2031-04-02', shows_as: 'busy', response: 'none' }] }))`. Click `calendar` | In the strip under `Tuesday · today`, the title reads `<b>bold</b>` with the tags visible, not in bold | browser | pending | §55 row 9 |
| 17 | Seven columns at every width, and never a sideways scroll | Open `/calendar`, then run in the page: `await (async () => { const out = []; for (const [w, h] of [[1280, 800], [1100, 800], [1099, 800], [800, 600]]) { const f = document.createElement('iframe'); f.style.cssText = 'position:fixed;border:0;width:' + w + 'px;height:' + h + 'px'; f.src = '/calendar'; document.body.append(f); await new Promise(r => f.onload = r); await new Promise(r => setTimeout(r, 2000)); const d = f.contentDocument; const root = d.documentElement; const columns = f.contentWindow.getComputedStyle(d.querySelector('.calendar-week')).gridTemplateColumns.split(' ').length; out.push([w, columns, root.scrollWidth <= root.clientWidth].join(' ')); f.remove(); } return out.join(' ; '); })()` | Returns `1280 7 true ; 1100 7 true ; 1099 7 true ; 800 7 true` | browser | pending | §55 row 10 |
| 18 | The six buttons show, with the current view marked | Open `/calendar` | At the right of the heading, or under it, one row of outlined buttons: `day d`, `week w`, `previous p`, `today t`, `next n`, `refresh r`. Only `week` and `refresh` have a green outline and green text | browser | pending | §56 row 1 |
| 19 | The day view shows one day in full | Open `/calendar?view=week`, then click the heading of today's column (it says `· today`) | The page heading is today's full date with the year, `day` is the green button, and one box has a green header that says `· today`. The all-day events are in a strip above the timed ones. `Lamp room stand-up` shows `09:00 to 09:30`, `Invented work` and `work`. `Tide table planning` shows `11:00 to 12:30` and `tentative` | browser | pending | §56 row 2 |
| 20 | Nothing is cut off in the day view | Open `/calendar`, click the heading of the Wednesday column, then run in the page: `[...document.querySelectorAll('.calendar-title')].every(e => e.scrollHeight <= e.clientHeight + 1 && e.scrollWidth <= e.clientWidth + 1)` | `Quarterly review of the lighthouse lamp polishing rota` shows its whole title, ending in `while the keeper is away`, with no ellipsis. The script returns `true` | browser | pending | §56 row 3 |
| 21 | Every button works from the keyboard | Open `/calendar?view=week&date=2031-04-16`. Press Tab until `next` has the focus outline and press Enter. Then use Tab or Shift+Tab to reach `previous` and press Space, `day` and Enter, `week` and Space, `today` and Enter | The headings are, in order: `21 to 27 April 2031`, `14 to 20 April 2031`, `Wednesday 16 April 2031`, `14 to 20 April 2031`, then this week. The focus outline stays on the button just pressed | browser | pending | §56 row 6 |
| 22 | The single keys work on Calendar | Open `/calendar?view=week&date=2031-04-16` and click the `week` button. Press `d`, `n`, `p`, `w`, `t`, one at a time | The headings are, in order: `Wednesday 16 April 2031`, `Thursday 17 April 2031`, `Wednesday 16 April 2031`, `14 to 20 April 2031`, then this week | browser | pending | §56 row 7 |
| 23 | A day opens from its heading with Tab and Enter, and the keys go on working | Open `/calendar?view=week&date=2031-04-01`. Press Tab until `Tuesday 1` has the focus outline, press Enter, then press `n` | The heading becomes `Tuesday 1 April 2031`, with the focus outline on `day`. After `n` it is `Wednesday 2 April 2031` | browser | pending | §56 row 9 |
| 24 | Each source says when it was last updated | Open `/calendar` | In a small outlined panel at the bottom left, two small grey lines: `work · google · updated HH:MM` and `personal · icloud · updated HH:MM`, with the time of the last pull. No line contains `haven't been fetched` | browser | pending | §57 row 1 |
| 25 | Dates that were never fetched are marked | Open `/calendar?view=week&date=2031-04-01`, then click `today` | Above the days, a grey line starts `Some of these dates haven't been fetched. MILES pulls ` and names a first and last date, with today between them. After `today` the line is gone | browser | pending | §57 row 9 |
| 26 | The automated tests pass | `npm --prefix frontend run test -- src/sections/CalendarSources.test.tsx src/sections/Calendar.test.tsx src/sections/CalendarControls.test.tsx; echo "exit $?"` | Every test passes and the last line is `exit 0` | cli | pending | §57 row 13 |

### Verification run
- Skipped (--skip-verify: cloud session; the laptop runs Verify during /autoship-land)

## 8. Ready to merge? / Suggested further changes?
Ready to merge once Verify has run the browser and cli rows in §7. No changes are needed first.

## Cloud handoff
Issue: #394
PR: #501
Branch: feat/issue-394-calendar-week-structure
Base: main
Plan: plan/issue-394-calendar-week-structure.md
Reviewed: 813757e418fe370770da46f76838cbcc962c1180
Needs Verify: none
