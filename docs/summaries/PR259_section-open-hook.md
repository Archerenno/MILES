# PR #259: Record section opens from the shell

Issue: #230 (T8 of epic #68, ML-30). Plan: `plan/issue-230-section-open-hook.md`.

## 1. Criticality
Criticality: high

- Technical risk: high. This is the first change that stores the owner's real use in the real database, at every start of MILES. If it recorded the wrong thing (doubles, or a section that wasn't shown), reverting the PR would stop new entries but leave the wrong ones, and no route deletes an entry. The harm is limited to misleading history: nothing existing is changed or deleted, and nothing leaves the machine. Development was one way wrong entries could get in, and the dev server is now kept off the real MILES (§4). No critical criterion is met.
- Design decisions: med. MILES starts keeping a history of what the owner opens (§3.1). It is a new idea, but a contained one: nothing on screen changes and no screen shows the history yet.
- Considered higher: high on the design axis. It doesn't apply because recording opens is one small input to the history, and nothing uses it yet. Critical doesn't apply because no data is exposed or lost.
- Criteria resting only on testing-table rows: none

### 1.1 Formal review checklist

- [ ] **Irreversible: real entries start at merge.** Confirm you're happy for MILES to record the section shown at every start and reload (usually `home`), and every move between Home and Calendar, from now on, with no way to delete entries in the app.
- [x] **Irreversible: section ids become permanent.** Confirm `home` and `calendar` are the ids you want to keep for the two sections so far (`frontend/src/sections/registry.ts`). `calendar` arrived from main after your approval at e54640b.
- [ ] **Risky hunk: when an open is recorded.** Read `useRecordSectionOpens` in `frontend/src/activity/sectionOpens.ts` (one short effect) and `frontend/src/sections/sectionFor.ts`.
- [ ] **Risky hunk: the dev server's port guard.** Read the port check in `frontend/vite.config.ts`. Confirm you're happy that it goes by port only (§4).
- [ ] **Confirm the two assumptions** in §3.2.
- [ ] **Run rows 1, 2, 4 and 7 of §6:** one entry per load, one more per reload, no doubles under the dev server, and no dev server on port `8765`.

## 2. What was built

**The problem.** The backend could already store "the owner opened this section" (#229), but nothing told it. The history would have stayed empty.

**Recording an open.** The frame around every screen, the shell, now watches which section is showing. When that differs from the last one it recorded, it sends the section's id to the backend. The first section shown after a start or reload therefore counts, and so does each move to another section. Moving between pages inside one section doesn't. The shell stays in place while sections change, so one call there (`Shell.tsx`) covers every present and future section, and a section needs no code of its own.

**Knowing which section is showing.** `sectionFor` works this out from the address, using the same matching rules as the screens themselves. A different capitalisation, a trailing slash or two overlapping addresses therefore can't record a different section from the one on screen. Where `Page not found` shows, there is no section and nothing is recorded.

**Failing quietly.** The history is an optional extra, so it must never get in the way. The request gives up after 5 seconds, and any failure is dropped, with no message on screen and none from MILES in the console. The browser still logs failed requests itself, which code can't prevent.

**Developing while MILES is open.** The UI dev server used to pass its requests to the port the real MILES uses, so opening the dev UI with MILES running would have added false entries to the real history. It now looks for a backend on a port of its own and refuses to start on the real one, so both can be open at once (§4).

**Against the plan.** Built as planned, plus one change the owner asked for afterwards: the UI dev server can't reach the real MILES (§4). The issue's "section 26" for the manual tests was taken, so they are section 58. The second review round asked for changes to the port guard, which were made, and the third approved them. The branch was then merged with main, which brought in Calendar, and that merge was reviewed and approved too.

## 3. Design decisions

### 3.1 MILES records which sections the owner opens

- **Component:** the activity history, which later parts of the epic build on. It isn't yet a part the owner uses directly.
- **Before:** using MILES left no trace of what was opened.
- **After:** every start, reload and change of section adds an entry with the section and the time. It looks the same on screen. With two sections today, Home and Calendar, the history shows starts, reloads and moves between them.
- **Who chose:** the issue and the epic's scope, including recording Home at every start on purpose.

### 3.2 What doesn't count as an open

- **An unknown address below a section records nothing.** The scope's wording would count it as that section. The planner chose otherwise (`ASSUMED:`), because the owner sees `Page not found` and a wrong entry can't be removed.
- **Returning to the last recorded section by way of `Page not found` records nothing** (`ASSUMED:`), because the section hasn't changed. The alternative, counting it again, would turn a mistyped address into an extra open.

Both are small. The first matters only once a section has sub-pages, which none has yet. The second applies now.

## 4. Technical notes

- **Doubled entries.** Under the dev server only, React deliberately runs code like this twice when a screen first appears, to expose mistakes (its `StrictMode`). The built app the owner uses runs it once. The last recorded id is kept in a ref, which survives between the two runs, so the second sends nothing. If this broke, the history would overstate use. A test covers it.
- **Lost entries go unnoticed.** Failures are silent by design, so if the backend is down, slow or refuses an id, the owner sees gaps in the history and no reason for them. The last id counts as recorded as soon as it is sent, so a failed open isn't retried.
- **Section ids are now stored data.** Renaming one would split that section's history in two. Reusing one would mix two sections. An id in the wrong form would never be recorded. The rule is written where ids are defined, but no test enforces it.
- **The dev server is kept off the real MILES.** It passes requests to its own setting, `MILES_DEV_API_PORT` (default `8775`), and refuses to start if that is `8765`. The guard goes by port only: a MILES with real data started on the dev port, or on another port the setting points at, would still be recorded. `frontend/src/viteConfig.test.ts` covers the default, a set port and the refused values. A backend for the dev server must now be started on `8775`; one on the old port isn't found, and Home shows `Can't reach the backend`. A refused value in the repo-root `.env` also makes the tests and the build fail, because they read the same config.
- **Tests.** `App.test.tsx` now gives each request its own answer, because a page load makes two requests and an answer can be read only once.

## 5. Check before merging

- The checklist in §1.1.
- The Verify results in §6. The manual rows use only Home and the not-found page, so moves between sections, such as Home to Calendar, are covered only by the automated tests, using invented sections.

## 6. Manual testing for this branch

Run the setup block in section 58 of `docs/TESTING_AND_EVALUATION.md` first; it must end with `ready`. Use the same Git Bash terminal, from the worktree root, with a browser beside it. Never run these rows against a plain `miles` or `miles serve`. Rows 7 and 8 match rows in section 3 of the guide.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Showing the first section records it once, and the screen looks as before | `. "$TEMP/miles-issue230/env.sh"; start first; list`. Open the printed address, wait for `Connected`, then run `list; stop` | The first `list` prints `stored:` with nothing after it. Home shows as usual, with no new text or control. The second prints `stored: 1=home` | browser | ✅ auto: `stored:` then `stored: 1=home`; Home showed `Connected`, no new control, 0 console errors |
| 2 | A reload records it again, and following the current section's link doesn't | `. "$TEMP/miles-issue230/env.sh"; start reload`. Open the address, click `Home` in the navigation twice, run `list`. Reload the page, run `list; stop` | First `stored: 1=home`, then `stored: 2=home 1=home` | browser | ✅ auto: `stored: 1=home` after two Home clicks, `stored: 2=home 1=home` after reload |
| 3 | The not-found page records nothing, and leaving it for a section records that section | `. "$TEMP/miles-issue230/env.sh"; start lost`. Open the address followed by `/zqnowhere`, run `list`. Click `Home`, run `list; stop` | `Page not found`, then `stored:` with nothing after it. After the click, `stored: 1=home` | browser | ✅ auto: `Page not found` with `stored:` empty; `stored: 1=home` after clicking Home |
| 4 | Under the dev server, where React runs effects twice, one load records once | `. "$TEMP/miles-issue230/env.sh"; start dev; MILES_DEV_API_PORT=$MILES_PORT npm run dev:ui`. Open the address Vite prints and wait for `Connected`. Press Ctrl+C, then run `list; stop` | `stored: 1=home`, not two entries | browser | ✅ auto: under the dev server one POST (201), `stored: 1=home` |
| 5 | A backend that can't be reached changes nothing else on screen | `. "$TEMP/miles-issue230/env.sh"; start gone; stop; MILES_DEV_API_PORT=$MILES_PORT npm run dev:ui`. Open the address Vite prints, then press Ctrl+C | Home shows `Can't reach the backend` and nothing about recording. The browser console shows only the failed requests the browser logs itself, and no message from MILES | browser | ✅ auto: `Can't reach the backend`, nothing about recording; only 502 requests, no MILES console message |
| 6 | The automated cases pass | `npm --prefix frontend run test -- sectionOpens App Home viteConfig` | Every test passes and none fail | cli | ✅ auto: 4 test files, 39 tests passed |
| 7 | The dev server refuses the real MILES's port | `MILES_DEV_API_PORT=8765 npm run dev:ui; echo "exit $?"` | Vite doesn't start and prints no address. The error says `MILES_DEV_API_PORT must be a port from 1 to 65535 other than 8765`, and the last line is `exit` with a number other than 0 | cli | ✅ auto: no address printed, the `MILES_DEV_API_PORT must be a port ... other than 8765` error, `exit 1` |
| 8 | By default the dev server uses its own port, even when `MILES_PORT` names the real one | With nothing listening on port 8775, run `MILES_PORT=8765 npm run dev:ui`. In a second terminal, run `curl -s -o /dev/null -w "%{http_code}\n" <the address Vite prints>api/health`. Press Ctrl+C in the first | curl prints `502`, and the first terminal logs a proxy error naming `127.0.0.1:8775`, not `8765` | cli | ✅ auto: curl printed `502`; proxy error named `127.0.0.1:8775` |

### Verification run
- Commit: c740e2c · Date: 2026-12-23 · Result: PASS
- ✅ 8 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)
- No GIFs were saved for the browser rows: exporting one downloads a file, which was not approved. Screenshots, console and network checks were used instead.

## 7. Docs updated

- `docs/TESTING_AND_EVALUATION.md`: section 58 is new, and section 43's "nothing calls the route yet" row is gone. The setup guide and sections 3, 9, 11 and 30 now expect the extra failed request when no backend runs. The setup guide and the manual rows that use the dev server now use port `8775`, and the guide says never to point the dev server at a MILES with real data. Section 3 has a row for the refused port, and no longer says that no automated test covers the proxy.
- `docs/architecture.md`: the rule for section ids, when an open is recorded, and where the recording code lives.
- `docs/conventions/frontend.md`: the short rule for section ids and the dev proxy rule. `docs/setup/local-setup.md`: the port the dev server needs.
- `docs/TODO.md`: removed the note for #230, which is done; added the two assumptions for the owner to confirm; noted that duplicate ids would share one history, and that no test checks the form of the real ids.

## 8. Ready to merge? / Suggested further changes?

Ready once the owner has gone through §1.1 and Verify passes. No changes needed on this branch.

Optional follow-up, recorded in `docs/TODO.md`: a small test that every id in the real registry has the form the backend accepts, since a bad id would lose its opens silently.
