# PR #216: shared pieces for the Tasks screens (issue #194)

Plan: `plan/issue-194-shared-ui-pieces.md`. Epic: #6 (ML-05, tasks), task T16. This summary covers the branch after its latest revision, at `2cbf05b`.

## 1. Criticality
Criticality: med

- Technical risk: med. The live Calendar now takes its date arithmetic from code shared with the coming Tasks screens. A mistake there would put events under the wrong day or show the wrong week. The code was moved unchanged, Calendar's own tests pass unedited, and nothing here stores data, so reverting the PR would put everything right. Two other reasons for med: the original build needed two review rounds, and three acceptance criteria have no automated test.
- Design decisions: low. The owner sees no change in MILES yet (§3).
- Considered higher: high, because Calendar depends on this code and the row grid sets how the keyboard will work on every Tasks screen. It doesn't apply: a revert undoes any harm, and no one can use the grid until the first Tasks screen (#198).
- Criteria resting only on testing-table rows: 3, 4, 5

## 2. What was built, compared with the plan

Every Tasks screen will need to move through rows by keyboard, say what just happened, and show dates. This PR builds those three parts once, in `frontend/src/ui/`, so the screens behave alike. No screen uses the first two yet. The build matches the plan, including its section "Revision after merging `main`".

### 2.1 Moving through rows by keyboard

A list with several controls per row would normally take dozens of `Tab` presses to cross. With the row grid (`useRowGrid`), the whole list is one `Tab` stop and these keys work inside it:

| Key | What it does |
|---|---|
| `Up` / `Down` | Previous or next row, in the same column |
| `Left` / `Right` | Between the controls of a row |
| `Home` / `End` | First or last row, in the same column |
| `Enter` | Ticks or unticks a checkbox, which browsers only do with `Space` |

Movement stops at the edges. If a row has fewer controls, focus goes to its last one, and the original column comes back on the next row that has it.

When a completed task leaves the list, its control disappears and the browser would drop focus. The grid moves focus to the next remaining row, else the previous one, else a place the screen names, such as the quick-add field. If the owner is already typing elsewhere, focus isn't taken away. The grid also keeps the focused row in view and describes its rows and controls to screen readers.

### 2.2 Saying what just happened

`StatusMessage` is one line for confirmations ("Added to inbox") and errors. It is always present, even when empty, so screen readers notice each message and the rows below don't jump. A message stays until the screen replaces or clears it. Repeating the same text creates a new message, so adding two tasks in a row should be announced twice.

### 2.3 Dates that can't shift by a day

Browser date functions can turn a plain date into the day before or after, depending on the time zone. MILES avoids them and uses whole-number arithmetic. While this PR waited, Calendar gained its own version of that arithmetic. Two copies could drift apart, so there is now one, in `frontend/src/ui/dates.ts`, and Calendar uses it. Calendar's version was the one kept, because it could already add days to a date.

Two helpers for the Tasks screens sit on top. `shortDate` shows a date as `Fri 18 Dec`, adding the year only when it differs from today's. `daysBetween` counts the days between two dates, for example how overdue a task is. A date that doesn't exist, such as 30 February, causes an error instead of a wrong answer.

## 3. Design decisions

None that the owner can experience yet. The planner made these choices as `ASSUMED:` lines, and they will show once #198 uses the pieces. None changes stored data.

- **Keyboard:** movement doesn't wrap at the edges; the column is remembered across short rows; a held `Enter` ticks one task only, while held arrow keys keep moving.
- **Focus:** it stays where the owner is typing when a row disappears. If the whole list is replaced, the first new row becomes the `Tab` stop.
- **Messages:** they don't disappear on a timer. Confirmations are grey, errors orange.
- **Dates:** `Fri 18 Dec`, always in English.

The message's look is listed in `docs/design.md` as proposed and **not yet confirmed by the owner**.

## 4. Technical notes

### 4.1 Reviews

There were three rounds. Round 1 of the original build was declined: keyboards repeat a held key, and each repeat of `Enter` toggled the checkbox again. As focus moves on when a completed row disappears, holding `Enter` could have completed several tasks. Repeats are now ignored for checkboxes, with tests, and round 2 approved it. The revision was approved in its first round.

**Buttons aren't covered.** Browsers also repeat `Enter` on a focused button, so a button that removes its row could act on several rows. Issues #198 and #200 carry a note to handle this.

### 4.2 What the revision changed

- **Calendar's date code moved** (§2.3). Calendar's behaviour should be identical.
- **The date display helper is called `shortDate`,** because Calendar already has a `formatDate` that writes `2026-12-18`.
- **The grid uses the app's shared check for keys to ignore** (`shouldIgnoreKey`, from the command palette work) instead of its own copy. One side effect: the arrows now move on from a colour or file picker inside a grid. No planned task row has one.
- **No existing screen was moved onto the new pieces.** Calendar, Chat, Home and Hours keep their own status lines.

### 4.3 Not checked in a real browser

The grid and message tests run in a simulated browser with no layout, so scrolling is only checked as a call being made. Real focus, scrolling, the look of the message and screen reader announcements have to wait for #198.

### 4.4 Rules for the screens that use these pieces

- Give the grid and every control a name, and mark unavailable controls with `aria-disabled`, not `disabled`, which can't hold focus. The grid doesn't enforce this.
- A bad date throws an error. The page must sit inside the existing `ErrorBoundary`, or the error would blank the app.
- After a click on an empty part of the page, removing the active row can bring focus back into the grid. The plan accepts this.

### 4.5 Merging

No package was added. The branch contains all of `main` as of `a647ef2`, so it merges cleanly. The open PR #154 (form parts) will conflict with this one in `docs/architecture.md` and `docs/design.md`; whichever merges second should keep both texts.

## 5. Check before merging

- **Calendar:** rows 6 to 10 in §7 matter most, because Calendar is the only live screen this PR can affect.
- Nothing has to be decided first. The choices in §3 are easiest to judge on the first real screen (#198), and they can be changed then.

## 6. Docs updated

- `docs/conventions/frontend.md`: the shared pieces and their rules, now including held `Enter` on buttons, no nested grids, and bad dates.
- `docs/architecture.md`: where shared pieces live, and that Calendar's date code builds on them.
- `docs/design.md`: the proposed look of the status message.
- `docs/TODO.md`: a new "Tasks (ML-05)" section with the three follow-ups from §3, §4.1 and §4.3.
- `docs/manual-tests/shared-ui-pieces.md`: new, with rows 1 and 2 of §7. Rows 3 to 5 check only this PR's diff, so they aren't kept.
- `docs/TESTING_AND_EVALUATION.md`: section 40 says where the arithmetic now is, and section 56 row 10 also crosses a leap day.

For Finish & Cleanup to apply, from the thorough review (`DOC_FIXES:`):

- `docs/TODO.md` (line 29, already stale before this PR). Wrong text: ``which only Calendar uses so far``. Replacement: ``which Calendar, Hours and the timer line use so far``

## 7. Manual testing for this branch

Run the `cli` rows in Git Bash from the root of this branch's worktree, after `npm run setup`. They need no server. The `browser` rows need the UI dev server and the fake-calendar backend on port 8775, both as in "Local verification setup" in `docs/TESTING_AND_EVALUATION.md`. All events are invented. The row grid and the status message can't be tried by hand, because no page shows them.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | The three pieces pass their tests | `npm --prefix frontend run test -- src/ui; echo "exit $?"` | `Test Files  3 passed (3)`, `Tests  74 passed (74)` and, last, `exit 0` | cli | pending |
| 2 | Dates show and compare the same in any time zone, and a date that doesn't exist is refused | `for z in UTC Pacific/Kiritimati Pacific/Pago_Pago; do ZONE=$z node -e "process.env.TZ=process.env.ZONE;import('./frontend/src/ui/dates.ts').then(d=>{console.log(d.shortDate('2026-12-18','2026-12-18'), d.shortDate('2027-12-18','2026-12-18'), d.daysBetween('2026-12-18','2027-01-02'));try{d.shortDate('2026-02-30','2026-12-18')}catch(e){console.log(e.name+': '+e.message)}})"; done` | The same two lines, three times: `Fri 18 Dec Sat 18 Dec 2027 15`, then `RangeError: Not a real YYYY-MM-DD date: "2026-02-30"` | cli | pending |
| 3 | No package was added or changed | `git diff --name-only $(git merge-base origin/main HEAD) HEAD -- frontend/package.json frontend/package-lock.json; echo "exit $?"` | Only `exit 0`, with no file names | cli | pending |
| 4 | Only the status message's styles were added, using existing colours and sizes | `git diff -U4 $(git merge-base origin/main HEAD) HEAD -- frontend/src/styles.css; grep -n -e '^  --color-muted:' -e '^  --color-attention:' -e '^  --font-size-base:' -e '^  --line-height:' frontend/src/styles.css` | One block of added lines and no removed lines. Every added selector starts with `.status-message`. The unchanged lines just above end the `.status-line[data-state="error"]` rule. The only names inside `var(...)` are the four that `grep` lists, and no added line holds a colour code | cli | pending |
| 5 | The docs name the pieces and don't claim the owner approved the look | `grep -n 'frontend/src/ui/' docs/conventions/frontend.md docs/architecture.md; grep -n -e 'useRowGrid' -e 'StatusMessage' -e 'dates.ts' docs/conventions/frontend.md; grep -n -A2 'Proposed in #6' docs/design.md` | `frontend/src/ui/` is found in both files. The second command shows one line each for `useRowGrid`, `StatusMessage` and `dates.ts`. The last shows the heading `Proposed in #6, not yet confirmed by the owner`, followed by the **Status message** entry | cli | pending |
| 6 | Calendar opens on the current week | Open `/` and click `calendar` | The heading names this week, Monday to Sunday, such as `21 to 27 December 2026`. Below are seven day headings from Monday to Sunday with the right dates. Only today's ends in `· today` | browser | pending |
| 7 | Events are under the right days | On `/calendar`, find `Harbour inspection visit` and `Overnight storm watch` | `Harbour inspection visit` is `all day` on Tuesday, Wednesday and Thursday, and not on Friday. `Overnight storm watch` is `22:00` on Friday and `until 01:30` on Saturday | browser | pending |
| 8 | A date in the address picks the week, and one that isn't real gives this week | Open `/calendar?view=week&date=2031-04-01`, then `/calendar?date=2031-02-30` | First the heading `31 March to 6 April 2031`, with days from `Monday 31 March` to `Sunday 6 April`. Then this week, as in row 6 | browser | pending |
| 9 | Moving across a month end and a leap day | Open `/calendar?view=day&date=2031-04-30` and click `next`. Then open `/calendar?view=day&date=2032-02-28` and click `next` twice | `Thursday 1 May 2031`. Then `Sunday 29 February 2032`, then `Monday 1 March 2032` | browser | pending |
| 10 | Moving across a year end | Open `/calendar?view=week&date=2031-12-31`, click `next`, then `previous` | `29 December 2031 to 4 January 2032`, then `5 to 11 January 2032`, then `29 December 2031 to 4 January 2032` | browser | pending |
| 11 | Calendar's automated tests pass | `npm --prefix frontend run test -- src/sections/CalendarControls.test.tsx src/sections/Calendar.test.tsx src/calendar/dates.test.ts; echo "exit $?"` | `Test Files  3 passed (3)`, `Tests  134 passed (134)` and, last, `exit 0` | cli | pending |
| 12 | The full check passes | `npm run check; echo "exit $?"` | ruff, the format check and the typecheck pass, pytest and vitest report no failures (565 vitest tests pass), Vite builds, and the last line is `exit 0` | cli | pending |

### Verification run

- Skipped (cloud session: `/autoship-cloud` always sets SKIP_VERIFY; `/autoship-land 194 --verify` runs the table on the laptop)

## 8. Ready to merge?

Yes. Review and the thorough review approved it, and the thorough review checked the criteria behind rows 3, 4 and 5 itself. The rows above haven't been run by Verify and the build matches the plan. No further code change is suggested for this PR. The held `Enter` on buttons and the real-browser checks of the new pieces belong to the screen tasks.

## Cloud handoff
Issue: #194
PR: #216
Branch: feat/issue-194-shared-ui-pieces
Base: main
Plan: plan/issue-194-shared-ui-pieces.md
Reviewed: 963b19eb23f827beb46ed71c2f47995b1ec794a7
Needs Verify: none
