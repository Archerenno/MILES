# PR #276: calendar source status, refresh, polling and freshness messages

Issue #175 (T21 of epic #5). [Plan](../../plan/issue-175-calendar-source-status.md). [PR](https://github.com/Archerenno/MILES/pull/276).

## 1. Criticality

Criticality: med

- Technical risk: med. The change replaces how Calendar loads its data and adds timers. If it is wrong, the owner could see old events without knowing it, or the section could keep asking the local server for updates. It stores nothing in the browser, and `refresh` only starts the existing read-only pull, so reverting the PR would put things right. It is above low because it spans several files and needed two review rounds.
- Design decisions: med. Calendar now says how fresh and complete it is, and can be updated on demand (§3.1 to §3.3). The owner will notice this, but doesn't have to rethink how the calendar works.
- Considered higher: high, because the calendar's "nothing connected" and "not fetched" answers change what an empty week means. It didn't apply: the views and the pull are already there, and this only explains them.
- Criteria resting only on testing-table rows: row 2 (press `r` against the fake-provider script and see the update time change). The same behaviour is tested automatically with stubbed answers. The builder also ran it in Edge (18:07 became 18:08).

## 2. What was built

### 2.1 Saying how each calendar stands

Before this, Calendar showed events with no sign of their age, and a broken source looked the same as a working one. Now each source has a small line under the buttons, such as `work · google · updated 08:12`. If something is wrong, the line says what in plain words and turns orange. A source that isn't set up names the missing file or setting and points to the setup guide. The server sends only short codes; the words and the colour rule are in `frontend/src/calendar/status.ts`, and the lines are drawn by `frontend/src/calendar/Sources.tsx`.

### 2.2 Pulling on demand

The owner no longer has to wait for the hourly pull. The `refresh` button or `r` starts one, "Fetching…" shows while it runs, and the events and times update when it ends. Focus stays where it was. If the refresh can't start, an orange line says so and it can be tried again.

### 2.3 Staying up to date by itself

A calendar left open used to go stale, and after midnight it stayed on the old day. Now it loads again when the window or tab comes back into view, and every 5 minutes while visible. While a pull or a Google sign-in is under way, it checks the status every 2 seconds. These timers stop when the tab is hidden or the section closes. Reloads of the same range are quiet, so nothing flickers or is read aloud. All of this is in `frontend/src/calendar/useCalendar.ts`, which leaves `Calendar.tsx` to deal with display.

### 2.4 Not passing off missing data as free time

Two cases used to say "No events" when MILES simply didn't know. If no source is set up, "No calendar is connected" and what is missing now replace the days. If some of the dates shown are outside what has been fetched, a grey line says so and gives the range that MILES pulls.

### 2.5 Compared with the plan

Built as planned, with no divergence. Two items from `docs/TODO.md` were included as the plan said: the unconnected calendar that looked like a free week, and `today` not loading again when the address has no date. Review round 1 was declined because `refresh` lacked the main-action look; that was fixed and round 2 approved. The Google sign-in button is left to T22.

## 3. Design decisions

Calendar is a core section, but each of these adds to it without changing its model. Largest first.

1. **An empty day now means "free" only when MILES has the data.** Before, days that were never fetched, or an unconnected calendar, said "No events". After, a message says the dates weren't fetched, or that nothing is connected. Chosen by the issue. The planner assumed that a source that has never succeeded covers no dates, so the message shows until its first full pull.
2. **The owner can ask for fresh data.** Before, only the automatic pull ran. After, `refresh` or `r` starts one. Chosen by the issue. Planner assumptions: `r` does nothing while a refresh or pull is running, and the button comes after `next`.
3. **Each source always shows its state and last update.** Chosen by the issue. Planner assumptions:
   - The date shows whenever the update wasn't made today. The issue said "more than a day old". This way last night's `23:50` can't pass for today's.
   - A source with a problem still shows when it last worked.
   - A failed sign-in adds a sentence but doesn't change the colour by itself.
4. **A finished pull is announced to screen readers only.** On screen, "Fetching…" disappears and the update time changes. Planner assumption. The alternative was a visible message, which would repeat the source lines.

## 4. Technical notes

- **Order of answers.** Several requests for the status can overlap. Each takes a number when it is sent, and an answer older than one already applied is dropped. Without this, a slow old answer could hide a pull that had just started.
- **Known gap from that rule.** Rarely, a refresh's own answer is the one dropped. "Fetching…" then doesn't show, but the pull still runs and the next reload shows its result. Recorded in `docs/TODO.md`.
- **Events wait for the status.** They show only once a status has arrived, so an unconnected calendar never flashes empty days. If the status request fails, the load counts as failed.
- **States not seen for real.** There are no calendar credentials yet, so apart from "ok" and "not set up" the states were only tested with made-up answers. `signing_in` and `sign_in_failed` arrive with T16. If a real source behaves differently, its line could have the wrong words.
- **Shared style.** `.button-main` in `frontend/src/styles.css` is the main-action look, ready for other sections.
- No new dependency, setting, migration or backend change.

## 5. Check before merging

- **Verification passed** on e230874: 13 rows passed. Row 14, the look, is the owner's to check.
- The hover look of `refresh` isn't covered by an automated test, because the test environment applies no stylesheet. It follows from the CSS, and row 4 checks it.
- The planner's assumptions in §3 are yours to confirm. They can wait until after the merge; the main ones are in `docs/TODO.md`.
- **Remove `plan/issue-175-calendar-source-status-screenshots/` before the merge**, along with the plan and this summary.

## 6. Docs updated

- `docs/TESTING_AND_EVALUATION.md`: new section 57. In sections 55 and 56, four rows' made-up answers now include the source status that Calendar needs, and two rows count the sixth button.
- `docs/architecture.md`: where Calendar's loading and status wording live, and the two rules to keep.
- `docs/TODO.md`: the reviewer's follow-up on an unfollowed refresh, the choices for the owner to confirm, and which source states still need a real check.
- `docs/design.md` was already updated by the builder.

## 7. Manual testing for this branch

Run the UI dev server and the fake-calendar backend on port 8765, both as in "Local verification setup" in `docs/TESTING_AND_EVALUATION.md`. "Run in the page" means the DevTools console or the browser tool's JavaScript runner. "Press" means a real key press. All data is invented. When finished, stop both and delete the `miles-calendar` folder in the temporary folder.

Rows 5 to 8 use this stand-in script, which answers Calendar's requests with invented data and counts them. Rows 5 to 8, 10 and 11 replace `fetch`, so reload the page after each.

```js
window.hits = { status: 0, events: 0, refresh: 0 };
window.src = (source, workspace, more) => ({ source, workspace, state: 'ok', sign_in_failed: false, missing: [], reason: null, last_attempt_at: '2031-04-01T08:12:00+13:00', last_success_at: '2031-04-01T08:12:00+13:00', covered_start: '2031-03-01', covered_end: '2031-10-01', ...more });
window.st = { today: '2031-04-01', pulling: false, window: { start: '2031-03-01', end: '2031-10-01' }, sources: [src('google', 'work'), src('icloud', 'personal')] };
window.fetch = async (u) => {
  const url = new URL(u, location.origin);
  const kind = url.pathname.split('/').pop();
  const q = url.searchParams;
  hits[kind]++;
  return new Response(JSON.stringify(kind === 'events' ? { today: st.today, start: q.get('start'), end: q.get('end'), events: [] } : st));
};
```

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Each source says when it was last updated | Open `/calendar` | Under the buttons, two small grey lines: `work · google · updated HH:MM` and `personal · icloud · updated HH:MM`, with the time of the last pull. No line contains `haven't been fetched` | browser | ✅ auto: two grey lines `updated 19:05` for work and personal, no "haven't been fetched" line, 0 console errors |
| 2 | `r` pulls again and the update time changes | Open `/calendar` and note the time on the two source lines. Wait until the clock shows a later minute. Click the `week` button, press `r` and wait 5 seconds | Both lines show the new time, the week's events are still there, and the focus stays on `week` | browser | ✅ auto: r pressed at 19:06, both lines went 19:05 to 19:06, events still there, focus stayed on `week` |
| 3 | The `refresh` button does the same, and the result is there for a screen reader | Open `/calendar`. Press Tab until `refresh` has the focus outline, press Enter and wait 5 seconds. Then run in the page: `document.querySelector('[role=status]').textContent` | The focus outline is still on `refresh`. The script returns `Finished fetching. work · google: updated HH:MM. personal · icloud: updated HH:MM.` That sentence isn't visible on the page | browser | ✅ auto: outline stayed on `refresh`; status text was `Finished fetching. work · google: updated 19:06. personal · icloud: updated 19:06.` and was not visible on screen |
| 4 | `refresh` looks like the main action, also under the pointer | Open `/calendar`, look at the `refresh` button, then hold the pointer over it | Green outline and green text, with a grey `r`. Both stay green under the pointer | browser | ✅ auto: green outline and text with grey `r`, unchanged under the pointer |
| 5 | A source with a problem says so in orange, and dates an old update | Open `/`, run the stand-in script, then run in the page: `st.sources = [src('google', 'work', { state: 'partial' }), src('icloud', 'personal', { state: 'unreachable', last_success_at: '2031-03-31T23:50:00+13:00' })]`. Click `calendar` | Two orange lines: `work · google · some calendars couldn't be read · updated 08:12` and `personal · icloud · couldn't reach it · updated 31 March 23:50` | browser | ✅ auto: both lines orange with the expected wording, `08:12` and `31 March 23:50` |
| 6 | Waiting for a sign-in isn't a problem, but needing one is | Open `/`, run the stand-in script, then run in the page: `st.sources = [src('google', 'work', { state: 'signing_in' }), src('icloud', 'personal')]`. Click `calendar` and read the first line. Then run `st.sources[0] = src('google', 'work', { state: 'needs_sign_in', sign_in_failed: true })` and wait 5 seconds | First, in grey: `work · google · waiting for the Google sign-in · updated 08:12`. Then, in orange and without reloading: `work · google · needs a Google sign-in · the last sign-in didn't finish · updated 08:12` | browser | ✅ auto: grey "waiting for the Google sign-in" line, then orange "needs a Google sign-in · the last sign-in didn't finish" without a reload |
| 7 | Polling runs about every 2 seconds, and stops while the tab is hidden | Open `/`, run the stand-in script, then run in the page: `st.sources[0] = src('google', 'work', { state: 'signing_in' })`. Click `calendar`, then run: `await (async () => { const wait = ms => new Promise(r => setTimeout(r, ms)); const a = hits.status; await wait(7000); const b = hits.status; Object.defineProperty(document, 'visibilityState', { value: 'hidden', configurable: true }); document.dispatchEvent(new Event('visibilitychange')); await wait(100); const c = hits.status; await wait(7000); return (b - a) + ' ' + (hits.status - c); })()` | Returns `3 0` or `4 0` | browser | ✅ auto: returned `3 0` |
| 8 | Coming back to the window loads again, and a new day moves the default week | Open `/`, run the stand-in script and click `calendar`. Then run in the page: `await (async () => { const a = { ...hits }; st.today = '2031-04-08'; window.dispatchEvent(new Event('focus')); await new Promise(r => setTimeout(r, 1000)); return (hits.status - a.status) + ' ' + (hits.events - a.events); })()` | The heading is `31 March to 6 April 2031` at first. The script returns `1 1`, and the heading becomes `7 to 13 April 2031` | browser | ✅ auto: heading `31 March to 6 April 2031`, script returned `1 1`, heading became `7 to 13 April 2031` |
| 9 | Dates that were never fetched are marked | Open `/calendar?view=week&date=2031-04-01`, then click `today` | Under the source lines, a grey line starts `Some of these dates haven't been fetched. MILES pulls ` and names a first and last date, with today between them. After `today` the line is gone | browser | ✅ auto: grey line "MILES pulls 23 November 2026 to 22 June 2027" (today inside), gone after `today` |
| 10 | A refresh that can't start says so and can be tried again | Open `/calendar`. Run in the page: `window.real = window.fetch; window.fetch = (u, i) => i && i.method === 'POST' ? Promise.reject(new TypeError('offline')) : window.real(u, i)`. Click `refresh`. Then run `window.fetch = window.real` and click `refresh` again | First the orange line `Couldn't start a refresh.`, with the events still there. After the second click it is gone | browser | ✅ auto: orange `Couldn't start a refresh.` with events still shown; gone after the second click |
| 11 | `today` retries a failed load when the address has no date | Open `/calendar`. Run in the page: `window.real = window.fetch; window.fetch = () => Promise.reject(new TypeError('offline'))`. Click `today`. Then run `window.fetch = window.real` and click `today` again | First the orange line `Couldn't refresh the events. These are the last ones loaded.` above the events. After the second click it is gone | browser | ✅ auto: orange `Couldn't refresh the events. These are the last ones loaded.` above events; gone after the second click |
| 12 | With nothing set up, Calendar says so and shows no empty days | Stop the fake-calendar backend and start the real one with the `miles serve` command in Local verification setup. Open `/calendar`. Afterwards stop it and delete the `miles-verify` folder in the temporary folder | `No calendar is connected`, then in orange `work · google · not set up: google_oauth_client.json missing` and `personal · icloud · not set up: MILES_ICLOUD_USERNAME and MILES_ICLOUD_APP_PASSWORD missing`, then `To connect one, follow docs/setup/calendar-credentials.md, then restart MILES.` There are no day headings and no `No events` | browser | ✅ auto: "No calendar is connected", both orange "not set up" lines and the setup sentence, no day headings or `No events` (temp folder `miles-verify-pr276`) |
| 13 | The automated tests pass | `npm --prefix frontend run test -- src/sections/CalendarSources.test.tsx src/sections/Calendar.test.tsx src/sections/CalendarControls.test.tsx; echo "exit $?"` | Every test passes and the last line is `exit 0` | cli | ✅ auto: 3 files, 87 tests passed, `exit 0` |
| 14 | The look suits the owner | Open `/calendar` at your usual window size | You're happy with the green `refresh` button beside the green current view, and with the source lines | human | 👤 human |

### Verification run
- Commit: e230874 · Date: 2026-12-23 · Result: PASS
- ✅ 13 · ❌ 0 · 👤 1 (of which 0 were automatable rows that could not run)
- Row 14 is `human`. No GIFs were exported; rows were checked with screenshots.

## 8. Ready to merge?

Yes, once the screenshots folder is removed. Verify has passed. No further changes are suggested for this PR.
