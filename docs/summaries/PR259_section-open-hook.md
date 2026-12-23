# PR #259: Record section opens from the shell

Issue: #230 (T8 of epic #68, ML-30). Plan: `plan/issue-230-section-open-hook.md`.

## 1. Criticality
Criticality: high

- Technical risk: high. This is the first change that stores the owner's real use in the real database, at every start of MILES. If it recorded the wrong thing (doubles, or a section that wasn't shown), reverting the PR would stop new entries but leave the wrong ones, and no route deletes an entry. The harm is limited to misleading history: nothing existing is changed or deleted, and nothing leaves the machine. No critical criterion is met.
- Design decisions: med. MILES starts keeping a history of what the owner opens (§3.1). It is a new idea, but a contained one: nothing on screen changes and no screen shows the history yet.
- Considered higher: high on the design axis. It doesn't apply because recording opens is one small input to the history, and nothing uses it yet. Critical doesn't apply because no data is exposed or lost.
- Criteria resting only on testing-table rows: none

### 1.1 Formal review checklist

- [ ] **Irreversible: real entries start at merge.** Confirm you're happy for MILES to record `home` at every start and reload from now on, with no way to delete entries in the app.
- [ ] **Irreversible: section ids become permanent.** Confirm `home` is the id you want to keep for the only section so far (`frontend/src/sections/registry.ts`).
- [ ] **Risky hunk: when an open is recorded.** Read `useRecordSectionOpens` in `frontend/src/activity/sectionOpens.ts` (one short effect) and `frontend/src/sections/sectionFor.ts`.
- [ ] **Confirm the two assumptions** in §3.2.
- [ ] **Run rows 1, 2 and 4 of §6** on a temporary database: one entry per load, one more per reload, and no doubles under the dev server.

## 2. What was built

**The problem.** The backend could already store "the owner opened this section" (#229), but nothing told it. The history would have stayed empty.

**Recording an open.** The frame around every screen, the shell, now watches which section is showing. When that differs from the last one it recorded, it sends the section's id to the backend. The first section shown after a start or reload therefore counts, and so does each move to another section. Moving between pages inside one section doesn't. The shell stays in place while sections change, so one call there (`Shell.tsx`) covers every present and future section, and a section needs no code of its own.

**Knowing which section is showing.** `sectionFor` works this out from the address, using the same matching rules as the screens themselves. A different capitalisation, a trailing slash or two overlapping addresses therefore can't record a different section from the one on screen. Where `Page not found` shows, there is no section and nothing is recorded.

**Failing quietly.** The history is an optional extra, so it must never get in the way. The request gives up after 5 seconds, and any failure is dropped, with no message on screen and none from MILES in the console. The browser still logs failed requests itself, which code can't prevent.

**Against the plan.** Built as planned, with no divergence. The issue's "section 26" for the manual tests was taken, so they are section 52. Approved in one review round.

## 3. Design decisions

### 3.1 MILES records which sections the owner opens

- **Component:** the activity history, which later parts of the epic build on. It isn't yet a part the owner uses directly.
- **Before:** using MILES left no trace of what was opened.
- **After:** every start, reload and change of section adds an entry with the section and the time. It looks the same on screen. With only one section today, the history is in effect a list of starts and reloads.
- **Who chose:** the issue and the epic's scope, including recording Home at every start on purpose.

### 3.2 What doesn't count as an open

- **An unknown address below a section records nothing.** The scope's wording would count it as that section. The planner chose otherwise (`ASSUMED:`), because the owner sees `Page not found` and a wrong entry can't be removed.
- **Returning to the last recorded section by way of `Page not found` records nothing** (`ASSUMED:`), because the section hasn't changed. The alternative, counting it again, would turn a mistyped address into an extra open.

Both are small and only matter once there are several sections.

## 4. Technical notes

- **Doubled entries.** React runs effects twice in development. The last recorded id is kept in a ref, so the second run sends nothing. If this broke, the history would overstate use. A test covers it.
- **Lost entries go unnoticed.** Failures are silent by design, so if the backend is down, slow or refuses an id, the owner sees gaps in the history and no reason for them. The last id counts as recorded as soon as it is sent, so a failed open isn't retried.
- **Section ids are now stored data.** Renaming one would split that section's history in two. Reusing one would mix two sections. An id in the wrong form would never be recorded. The rule is written where ids are defined, but no test enforces it.
- **The dev server is kept off the real MILES.** It passes requests to its own setting, `MILES_DEV_API_PORT` (default `8775`), and refuses to start if that is `8765`. The guard goes by port only: a MILES with real data started on the dev port, or on another port the setting points at, would still be recorded. `frontend/src/viteConfig.test.ts` covers the default, a set port and the refused values.
- **Tests.** `App.test.tsx` now gives each request its own answer, because a page load makes two requests and an answer can be read only once.

## 5. Check before merging

- The checklist in §1.1.
- The Verify results in §6. With one real section, moves between sections are covered only by the automated tests, using invented sections.

## 6. Manual testing for this branch

Run the setup block in section 52 of `docs/TESTING_AND_EVALUATION.md` first; it must end with `ready`. Use the same Git Bash terminal, from the worktree root, with a browser beside it. Never run these rows against a plain `miles` or `miles serve`.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Showing the first section records it once, and the screen looks as before | `. "$TEMP/miles-issue230/env.sh"; start first; list`. Open the printed address, wait for `Connected`, then run `list; stop` | The first `list` prints `stored:` with nothing after it. Home shows as usual, with no new text or control. The second prints `stored: 1=home` | browser | ✅ auto: `stored:` then `stored: 1=home`; Home shows `Connected` with no new text or control; POST 201, 0 console errors, gif 259-row1-first-open.gif |
| 2 | A reload records it again, and following the current section's link doesn't | `. "$TEMP/miles-issue230/env.sh"; start reload`. Open the address, click `Home` in the navigation twice, run `list`. Reload the page, run `list; stop` | First `stored: 1=home`, then `stored: 2=home 1=home` | browser | ✅ auto: `stored: 1=home` after two Home clicks, `stored: 2=home 1=home` after F5; 0 console errors, gif 259-row2-reload.gif |
| 3 | The not-found page records nothing, and leaving it for a section records that section | `. "$TEMP/miles-issue230/env.sh"; start lost`. Open the address followed by `/zqnowhere`, run `list`. Click `Home`, run `list; stop` | `Page not found`, then `stored:` with nothing after it. After the click, `stored: 1=home` | browser | ✅ auto: `Page not found` with `stored:` empty, then `stored: 1=home` after clicking Home; 0 console errors, gif 259-row3-not-found.gif |
| 4 | Under the dev server, where React runs effects twice, one load records once | `. "$TEMP/miles-issue230/env.sh"; start dev; MILES_DEV_API_PORT=$MILES_PORT npm run dev:ui`. Open the address Vite prints and wait for `Connected`. Press Ctrl+C, then run `list; stop` | `stored: 1=home`, not two entries | browser | Not re-run since the command changed |
| 5 | A backend that can't be reached changes nothing else on screen | `. "$TEMP/miles-issue230/env.sh"; start gone; stop; MILES_DEV_API_PORT=$MILES_PORT npm run dev:ui`. Open the address Vite prints, then press Ctrl+C | Home shows `Can't reach the backend` and nothing about recording. The browser console shows only the failed requests the browser logs itself, and no message from MILES | browser | Not re-run since the command changed |
| 6 | The automated cases pass | `npm --prefix frontend run test -- sectionOpens App Home` | Every test passes and none fail | cli | ✅ auto: 3 test files passed, 33 tests passed, 0 failed |

### Verification run
- Commit: c1e96aa · Date: 2026-12-23 · Result: PASS
- ✅ 6 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 7. Docs updated

- `docs/TESTING_AND_EVALUATION.md`: section 52 is new, and section 43's "nothing calls the route yet" row is gone. The setup guide and sections 3, 9, 11 and 30 now expect the extra failed request when no backend runs. The setup guide warns about the dev server reaching real history.
- `docs/architecture.md`: the rule for section ids, when an open is recorded, and where the recording code lives.
- `docs/conventions/frontend.md`: the short rule for section ids and the dev proxy rule. `docs/setup/local-setup.md`: the port the dev server needs.
- `docs/TODO.md`: removed the note for #230, which is done; added the two assumptions for the owner to confirm; noted that duplicate ids would share one history, and that no test checks the form of the real ids.

## 8. Ready to merge? / Suggested further changes?

Ready once the owner has gone through §1.1 and Verify passes. No changes needed on this branch.

Optional follow-up, recorded in `docs/TODO.md`: a small test that every id in the real registry has the form the backend accepts, since a bad id would lose its opens silently.
