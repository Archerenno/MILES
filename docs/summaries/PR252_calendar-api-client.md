# PR #252: calendar API client and date helpers (#172)

## 1. Criticality
Criticality: MED

- Technical risk: low. All the code is new, no screen uses it yet, and it stores nothing and adds no dependency. If a helper were wrong, a later calendar screen would show an event on the wrong day or a wrong heading. Reverting the PR would put that right. The review took one round, and automated tests cover every acceptance criterion.
- Design decisions: low. Nothing changes for the user yet. The choices in §3 are display details that first appear with the calendar views (T19, T20).
- Considered higher: med, because later calendar tasks build on these helpers. It didn't apply: nothing depends on them today, and they sit in two new files with thorough tests.
- Criteria resting only on testing-table rows: none

## 2. What was built

It matches the plan, with one small exception (§4.1). No screen, style or navigation entry was added.

### 2.1 Talking to the calendar part of the backend

The calendar screens will need to fetch events, see how each calendar source is doing, ask for a fresh pull and start the Google sign-in. `frontend/src/api/calendar.ts` provides those four calls and describes the shape of each answer. The calls use the same shared client as the rest of the UI, so errors arrive the same way. The backend routes don't exist on `main` yet, so the shapes were copied by hand from §3.10 of the epic scope.

### 2.2 Working out days without the computer's clock settings

A browser's built-in date type converts times to the computer's time zone, which can move an event to the wrong day. The server already sends times as the owner's local time, so `frontend/src/calendar/dates.ts` reads the day and time as written and does its own day arithmetic. It finds the Monday-to-Sunday week holding a date, moves a day or week back or forward, writes the headings, and reads the view and date from the page address. An unknown view or impossible date falls back to the week holding today.

### 2.3 Placing events on days

An event can cover several days, so the views need to know what each day shows. An all-day event is on every day it covers. A timed event shows its start time on its first day and "until" its end time on later days. One that ends exactly at midnight isn't on the day that begins then, which matches the server's rule. Events keep the order the server sent.

## 3. Design decisions

There are no conceptual changes to the product.

### 3.1 Decisions made for you

The planner assumed these three details. All are easy to change:

- A week inside one month reads "7 to 13 April 2031", and one crossing a year names both years. The scope only gave the form for a week crossing a month.
- Every day after a timed event's first shows "until" with its end time, including the middle days of a longer event.
- An event whose times can't be read is left out of the day lists, so one bad entry can't break the screen. Nothing tells the user it was left out. §4.1 has an exception.

## 4. Technical notes and risks

### 4.1 Unreadable all-day dates aren't left out

This is the reviewer's one non-blocking note. All-day dates are compared as text without being checked (`entryOn` in `dates.ts`), so the third assumption in §3.1 holds only for timed events. An all-day event with the end date "later" would show on every day from its start. The server is expected to send plain dates, so this is unlikely. If T19 or T20 touches the file, parse both values through `parseDate`.

### 4.2 Hand-copied answer shapes

Nothing checks the copied shapes against the backend. If the routes end up different, a calendar screen could show blanks or fail. Check them when T19 first uses the real API.

## 5. Check before merging

Nothing needs a decision before merging. The choices in §3.1 are easier to judge once a screen shows them.

## 6. Docs updated

- `docs/architecture.md`: where the date helpers live, and the rule against using JavaScript's `Date` for event times.
- `docs/TODO.md`: the follow-ups from §3.1, §4.1 and §4.2.
- `docs/TESTING_AND_EVALUATION.md`: new section 40 with the setup script and the rows below.

## 7. Manual testing for this branch

First run the setup script in section 40 of `docs/TESTING_AND_EVALUATION.md`. Run every row in Git Bash from the worktree root. No backend or dev server is needed.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Only real dates written as `YYYY-MM-DD` are accepted, leap years included | `. "$TEMP/miles-pr252/env.sh"; check parse 2032-02-29 2000-02-29 2031-02-29 2100-02-29 2031-04-31 2031-4-1` | `2032-02-29 2000-02-29 null null null null` | cli | ✅ auto: two real dates kept, four others `null` |
| 2 | Adding days crosses month ends, year ends and leap days | `. "$TEMP/miles-pr252/env.sh"; check add 2031-12-31 1; check add 2032-02-28 1; check add 2031-03-01 -1` | `2032-01-01`, `2032-02-29`, `2031-02-28`, one per line | cli | ✅ auto: `2032-01-01`, `2032-02-29`, `2031-02-28` |
| 3 | A week runs Monday to Sunday, also across a year boundary | `. "$TEMP/miles-pr252/env.sh"; check week 2032-01-01` | `2031-12-29 2031-12-30 2031-12-31 2032-01-01 2032-01-02 2032-01-03 2032-01-04` | cli | ✅ auto: seven days 2031-12-29 to 2032-01-04 |
| 4 | Headings name the month and year only where needed | `. "$TEMP/miles-pr252/env.sh"; check headings 2031-04-01; check headings 2031-04-09; check headings 2032-01-01` | `31 March to 6 April 2031 / Tuesday 1 April 2031`, then `7 to 13 April 2031 / Wednesday 9 April 2031`, then `29 December 2031 to 4 January 2032 / Thursday 1 January 2032` | cli | ✅ auto: all three heading lines match exactly |
| 5 | Previous and next move by one day or one week | `. "$TEMP/miles-pr252/env.sh"; check step day 2031-04-01; check step week 2031-04-01` | `2031-03-31 2031-04-02`, then `2031-03-25 2031-04-08` | cli | ✅ auto: `2031-03-31 2031-04-02`, then `2031-03-25 2031-04-08` |
| 6 | The view and date are read from the address; anything unknown falls back to the week holding today (2031-04-01 here) | `. "$TEMP/miles-pr252/env.sh"; check query "view=day&date=2031-04-09"; check query "view=month&date=2031-02-30"; check query ""` | `day 2031-04-09`, then `week 2031-04-01` twice | cli | ✅ auto: `day 2031-04-09`, then `week 2031-04-01` twice |
| 7 | An all-day event is on every day it covers, not on its end date | `. "$TEMP/miles-pr252/env.sh"; check split all-day 2031-04-01 2031-04-03` | `2031-04-01[-,-] 2031-04-02[-,-]` | cli | ✅ auto: on 1 and 2 April only |
| 8 | A timed event over several days shows its start time on the first day and its end time on every later day | `. "$TEMP/miles-pr252/env.sh"; check split timed 2031-04-01T22:00:00+13:00 2031-04-03T01:30:00+13:00` | `2031-04-01[22:00,-] 2031-04-02[-,01:30] 2031-04-03[-,01:30]` | cli | ✅ auto: `[22:00,-]`, then `[-,01:30]` on both later days |
| 9 | A timed event ending at midnight isn't on the day that begins then | `. "$TEMP/miles-pr252/env.sh"; check split timed 2031-04-01T22:00:00+13:00 2031-04-02T00:00:00+13:00` | `2031-04-01[22:00,-]` | cli | ✅ auto: `2031-04-01[22:00,-]` only |
| 10 | A timed event whose times can't be read is left out | `. "$TEMP/miles-pr252/env.sh"; check split timed soon later` | `none` | cli | ✅ auto: `none` |
| 11 | The computer's time zone changes nothing | `. "$TEMP/miles-pr252/env.sh"; for z in UTC Pacific/Auckland America/Los_Angeles; do ZONE=$z check headings 2031-04-06; ZONE=$z check split timed 2031-04-05T23:30:00+13:00 2031-04-06T04:00:00+12:00; done` | Three times, the same two lines: `31 March to 6 April 2031 / Sunday 6 April 2031` and `2031-04-05[23:30,-] 2031-04-06[-,04:00]` | cli | ✅ auto: same two lines three times. Git Bash dropped the non-UTC `TZ` values before Node, so also rerun with the zone set inside Node (offsets 0, -720, +420 confirmed): same output |
| 12 | Refresh and Google sign-in send `{}` as JSON and accept a 202 JSON answer | `. "$TEMP/miles-pr252/env.sh"; check api refresh; check api signInToGoogle` | `POST /api/calendar/refresh application/json {}` and `answer {"made_up":true}`, then `POST /api/calendar/google/sign-in application/json {}` and `answer {"made_up":true}` | cli | ✅ auto: both POSTs sent `application/json {}`, both answers parsed |
| 13 | Events and status are fetched from the right addresses | `. "$TEMP/miles-pr252/env.sh"; check api getStatus; check api getEvents 2031-03-31 2031-04-07` | `GET /api/calendar/status - -` and `answer {"made_up":true}`, then `GET /api/calendar/events?start=2031-03-31&end=2031-04-07 - -` and `answer {"made_up":true}` | cli | ✅ auto: both GET addresses and answers match |

### Verification run
- Commit: 8c431b4 · Date: 2026-12-22 · Result: PASS
- ✅ 13 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Recommendation

Ready to merge once Verify passes. No further changes suggested on this branch.

Raised to MED by /autoship Step 6: the planner assumptions about how dates and "until" times show are user-visible once a screen uses them.
