# PR #216: shared pieces for the Tasks screens (issue #194)

Plan: `plan/issue-194-shared-ui-pieces.md`. Epic: #6 (ML-05, tasks), task T16. Review: declined in round 1, approved in round 2 (§4.1).

## 1. Criticality
Criticality: med

- Technical risk: med. It needed two review rounds, and a few acceptance criteria (file contents, styles and docs) have no automated test. The code is meant to be shared by every Tasks screen, so a mistake would spread to them: focus in the wrong place, or a wrong date. No screen uses it yet, and it stores nothing, so reverting the PR would put everything right.
- Design decisions: low. The owner sees no change in MILES yet (§3).
- Considered higher: high, because the row grid sets how the keyboard will work on every Tasks screen. It doesn't apply: nothing can be used until T20 (#198), and no data, privacy, outside action or money is involved.
- Criteria resting only on testing-table rows: 3, 4, 5

## 2. What was built, compared with the plan

Every Tasks screen will need to move through rows by keyboard, say what just happened, and show dates. This PR builds those three parts once, in `frontend/src/ui/`, so the screens behave alike. The build matches the plan. The one behaviour added during review, a held `Enter` acting once, is recorded in the plan too.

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

Browser date functions can turn a plain date into the day before or after, depending on the time zone. The helpers in `dates.ts` avoid them and use whole-number arithmetic only. One shows a date as `Fri 18 Dec`, adding the year only when it differs from today's. The other counts the days between two dates, for example how overdue a task is. A date that doesn't exist, such as 30 February, causes an error instead of a wrong answer.

## 3. Design decisions

None that the owner can experience yet. The planner made these choices as `ASSUMED:` lines, and they will show once T20 uses the pieces. None changes stored data.

- **Keyboard:** movement doesn't wrap at the edges; the column is remembered across short rows; a held `Enter` ticks one task only, while held arrow keys keep moving.
- **Focus:** it stays where the owner is typing when a row disappears. If the whole list is replaced, the first new row becomes the `Tab` stop.
- **Messages:** they don't disappear on a timer. Confirmations are grey, errors orange.
- **Dates:** `Fri 18 Dec`, always in English.

The message's look is listed in `docs/design.md` as proposed and **not yet confirmed by the owner**.

## 4. Technical notes

### 4.1 The fault found in review

Keyboards repeat a key while it is held. In round 1, each repeat of `Enter` toggled the checkbox again. Because focus moves on when a completed row disappears, holding `Enter` could have completed several tasks in a row. Repeats are now ignored for checkboxes, and two tests cover it.

**Buttons aren't covered.** Browsers also repeat `Enter` on a focused button, and the grid leaves buttons alone. A button that removes its row could therefore still act on several rows. Issues #198 and #200 carry a note to handle this.

### 4.2 Not checked in a real browser

The tests run in a simulated browser with no layout. Focus movement is well tested there, but scrolling is only checked as a call being made. Real focus, scrolling, the look of the message and screen reader announcements have to wait for T20, the first screen to use them.

### 4.3 Rules for the screens that use these pieces

- Give the grid and every control a name, and mark unavailable controls with `aria-disabled`, not `disabled`, which can't hold focus. The grid doesn't enforce this.
- A bad date throws an error. Until T18 adds an error screen, that would blank the page.
- After a click on an empty part of the page, removing the active row can bring focus back into the grid. The plan accepts this.

### 4.4 Merging

No package was added. The branch merges cleanly with `main` at `a7ea0a6`, and the reviewer saw the frontend tests, typecheck and build pass on the merged code. CI is green on the branch. PR #154 also edits `styles.css` and the design docs, so a small text conflict is possible there.

## 5. Check before merging

Nothing has to be decided first. The choices in §3 are easiest to judge on the first real screen (T20), and they can be changed then.

## 6. Proposed doc changes

`README.md`, `docs/architecture.md` and `docs/design.md` are already updated in this PR. For Finish & Cleanup:

- **`docs/conventions/frontend.md`, "Shared UI pieces", `useRowGrid`:** add "A held `Enter` acts once on a checkbox, but repeats on a button, so a button that removes its row or toggles a mode must ignore repeats itself."
- **`docs/TODO.md`, new "Tasks (ML-05)" section, unless it exists by then:**
  - Check the row grid's focus and scrolling, and the status message, in a real browser with the first Tasks screen (#198). (From PR #216.)
  - Owner to confirm the look of the status message in `docs/design.md`. (From PR #216.)
- **`docs/TESTING_AND_EVALUATION.md`:** no new rows, as planned. The rows in §7 check this PR only, and no existing row changes. T20 adds the lasting browser rows.

## 7. Manual testing for this branch

Run the `cli` rows in Git Bash from the root of this branch's worktree, after `npm run setup`. They need no server. Row 6 needs the UI dev server from "Local verification setup", with no backend running. The row grid and the status message can't be tried by hand, because no page shows them.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | The three pieces pass their tests | `cd frontend && npx vitest run src/ui; echo "exit=$?"; cd ..` | `Test Files  3 passed (3)`, `Tests  73 passed (73)` and `exit=0` | cli | pending |
| 2 | Dates show and compare correctly in any time zone, and a date that doesn't exist is refused | `for z in UTC Pacific/Kiritimati Pacific/Pago_Pago; do TZ=$z node -e "import('./frontend/src/ui/dates.ts').then(d=>{console.log(d.formatDate('2026-12-18','2026-12-18'), d.formatDate('2027-12-18','2026-12-18'), d.daysBetween('2026-12-18','2027-01-02'));try{d.formatDate('2026-02-30','2026-12-18')}catch(e){console.log(e.name+': '+e.message)}})"; done` | The same two lines, three times: `Fri 18 Dec Sat 18 Dec 2027 15`, then `RangeError: Not a real YYYY-MM-DD date: "2026-02-30"` | cli | pending |
| 3 | No package was added or changed | `git diff --name-only $(git merge-base origin/main HEAD) HEAD -- frontend/package.json frontend/package-lock.json; echo "exit=$?"` | Only `exit=0`, with no file names | cli | pending |
| 4 | Only the status message's styles were added, using existing colours and sizes | `git diff -U4 $(git merge-base origin/main HEAD) HEAD -- frontend/src/styles.css; grep -nE '^  --(color-muted\|color-attention\|font-size-base\|line-height):' frontend/src/styles.css` (type each `\|` as a plain pipe character) | One block of added lines and no removed lines. Every added selector starts with `.status-message`. The unchanged lines just above end the `.status-line[data-state="error"]` rule. The only values taken from `var(...)` are the four names that `grep` lists, and no added line holds a colour code | cli | pending |
| 5 | The docs name the pieces and don't claim the owner approved the look | `grep -nE 'frontend/src/ui/' docs/conventions/frontend.md docs/architecture.md; grep -nE 'useRowGrid' docs/conventions/frontend.md; grep -nE 'StatusMessage' docs/conventions/frontend.md; grep -nE 'dates.ts' docs/conventions/frontend.md; grep -n -A2 'Proposed in #6' docs/design.md` | `frontend/src/ui/` is found in both files. `useRowGrid`, `StatusMessage` and `dates.ts` are each found in `docs/conventions/frontend.md`. The last command shows the heading `Proposed in #6, not yet confirmed by the owner`, followed by the **Status message** entry | cli | pending |
| 6 | Home looks and works as before | Open `/` | The heading `Home` in a card, then `Can't reach the backend` in orange and `The request to /api/health failed with status 502.` in grey. The only console error is the 502 for `/api/health` (a first visit may also log a 404 for `/favicon.ico`) | browser | pending |
| 7 | The full check passes | `npm run check; echo "exit=$?"` | ruff, the format check and the typecheck pass, pytest and vitest report no failures, Vite builds into `dist/`, and the last line is `exit=0` | cli | pending |

## 8. Ready to merge?

Yes, once the table above has been run. Review approved it, CI is green and the build matches the plan. No further code change is suggested for this PR. The held `Enter` on buttons and the real-browser checks belong to the screen tasks.
