# PR #52: App shell frame, section registry and not-found view

Issue #29 (T10 of epic #19) · Branch `feat/issue-29-app-shell-frame` · Plan `plan/issue-29-app-shell-frame.md` · Summarises code at `51a59bc` · Review: approved in round 1

## 1. Criticality
Criticality: high

- Raised from med to high by /autoship: several planner assumptions change what the user sees (navigation on the left, a MILES name that isn't a link, the Home and not-found wording, light palette only), which the pipeline rates at least high. The axis scores below are the summary's own. Verify passed rows 1 to 9; row 10 is for the owner.
- Technical risk: med. Every later screen will sit inside this frame, so a mistake here would show up everywhere: a section missing from the navigation, the wrong one marked as current, or a blank window. It handles no data and contacts no server, and a revert fully undoes it. It adds no dependencies and took one review round.
- Design decisions: med. It sets how you move around MILES: a permanent list of sections on the left, with one section shown at a time (§3.1). Navigation is a core part, but this is a conventional layout with one section in it, replacing a page that only said "MILES".
- Considered higher: high on design, because this is the first version of MILES's navigation. It doesn't apply, because there is no existing way of working to relearn, and the arrangement can be changed in one component and one stylesheet.
- Criteria resting only on testing-table rows: 2, 3, 6, 7, 8, 9

Row 2 checks that the navigation is a list. Row 3 checks contrast and row 6 the visible focus outline, which the automated tests can't see because they don't load the stylesheet. Rows 7 and 8 check what the branch must not contain or change. Row 9 checks that the full check passes on Windows; CI runs only on Linux. Automated tests or CI itself cover the other criteria.

## 2. What was built

### 2.1 The problem

MILES's UI was a blank page with a large "MILES" heading. Later epics (systems, tasks, calendar, chat) each need a place to put their screen. Without a shared frame, each would have to edit the layout and the routing, and the navigation could drift out of step with the pages that exist.

### 2.2 The frame

Every page now has the same three parts: a bar across the top with the name MILES, a column on the left listing the sections, and the current section on the right. The frame stays put when you switch section; only the right-hand part changes, with no page reload. The section you're in is blue and bold with a bar beside it, and screen readers are told it is the current page. The frame is `frontend/src/shell/Shell.tsx`, and its look is in `frontend/src/styles.css`.

It works without the mouse. The first press of Tab lands on the first section, with a clear blue outline, and Enter opens it.

### 2.3 One list of sections

`frontend/src/sections/registry.ts` holds a single list. Each entry gives a section's id, its label, its address and the component to show. Both the navigation and the page addresses are built from that list, so adding a section means adding one entry, and the two can't disagree. Only Home is listed; there are no placeholders for future sections.

`App` (`frontend/src/App.tsx`) normally uses this list but accepts another one. That is how the tests add a made-up section and prove that it appears in the navigation and opens.

### 2.4 Home and unknown addresses

Home (`frontend/src/sections/Home.tsx`) shows "Home" and "Welcome to MILES." It says nothing about whether the backend is running, because nothing checks that yet. T11 (#30) replaces this text with the real status.

An address that matches no section shows "Page not found" inside the frame (`frontend/src/shell/NotFound.tsx`). The navigation stays available and no section is marked as current.

### 2.5 Built vs. planned

The build matches the plan, with two small differences that the reviewer accepted:

- **Sections match their exact address when marked as current.** The plan considered this only for Home. Without it, an address below a section, such as `/synthetic/123`, would show "Page not found" while still marking that section as current. It has one side effect (§4.1).
- **Two extra tests**: one for that case, and one for switching section with Tab and Enter.

## 3. Design decisions

The issue asked for the frame, the list of sections and the not-found page. It didn't say how they should look or be arranged, so the planner made the choices below. The first two are the plan's open questions for you.

### 3.1 Sections are listed down the left side

- **Component:** the main navigation, which is core to every later feature.
- **Before and after:** before, there was no navigation. Now every page has a permanent left-hand column, currently with one entry.
- **Alternative:** a row along the top. The planner chose the left because a vertical list has room for the six or so sections that later epics add.

### 3.2 The MILES name isn't clickable

- **Component:** the top bar.
- **Before and after:** the large "MILES" heading becomes a small name in the top bar, and each page has its own heading. Clicking the name does nothing, although many apps use it as a way home.
- **Alternative:** link it to Home. The planner left this out because Home is already in the list and a second link adds a Tab press before the first section.

### 3.3 Smaller choices by the planner

- **No "back to Home" link on the not-found page.** Home is one Tab press away.
- **One light colour scheme and the system font.** The scope excludes theming and dark mode. MILES stays light when Windows is in dark mode.
- **Ordinary addresses** such as `/tasks`, with no `#`. The production server must support this (§4.2).
- **The browser tab or window title stays "MILES"** on every page.

## 4. Technical notes

### 4.1 Behaviour to know about

- **A trailing slash loses the current-section marker.** Typing `/tasks/` for a future section at `/tasks` would open it, but the navigation wouldn't mark it. Home is the only section today, so nothing is affected. Links in the navigation never add the slash. I confirmed the cause in the installed React Router's link-matching code.
- **Sections can't have sub-pages yet.** `/tasks/123` would show "Page not found". The first epic that needs sub-pages has to extend the list's format.
- **Two sections with the same id or address aren't detected.** The list is short and written by hand, so the plan accepts this.
- **Focus stays on the link you activated** after switching section, and screen readers get no announcement. There is also no "skip to content" link. Both are worth revisiting once there are several sections.
- **There is no narrow-window layout.** The left column has a fixed width. Mobile is ML-14.

### 4.2 Handoffs to other tasks

- **T6 (#25)** must return the UI for unknown non-API addresses. The development server already does. Without it, reloading any page other than Home would fail in the real app.
- **T11 (#30)** replaces the content of `Home.tsx`. Keeping its "Home" heading keeps the current test valid.
- **T12 (#31)** documents the section list convention in `docs/architecture.md`.
- **#49 (ML-28)** will read the same list for the command palette. Nothing was added for it here.

### 4.3 Branch state

`main` has moved on since this branch started, but only in `CLAUDE.md` and planning documents, and GitHub reports no conflicts. One of those changes adds hard rule 7 ("Manual steps are fast"). The plan already applied it.

## 5. Check before merging

1. Decide whether the navigation should stay on the left (§3.1).
2. Decide whether the MILES name should link to Home (§3.2).
3. Look at the page and say whether you like it (row 10). I can confirm it renders cleanly, not whether it suits you.

None of these blocks the merge; each is easy to change later.

I ran `npm run check` on Windows at `51a59bc` and it passed (24 backend and 8 frontend tests). CI's backend and frontend jobs also passed. While writing rows 1 to 8 I tried them in Chrome and Git Bash, except the reload in row 4 and the mouse click in row 5 (I used the keyboard). Verify still has to run the table independently.

## 6. Proposed doc changes

For Finish & Cleanup to apply. Nothing here is applied yet.

1. **`docs/TESTING_AND_EVALUATION.md`**
   - Add the §7 table as a new section, "Manual App Shell Testing", using the next free section number, with its intro and a Contents entry. Drop the `#` and `Verified` columns to match the other sections. Drop rows 7 and 8, which only make sense on this branch, and row 9, which repeats "Full check runs every step (Windows)" in section 3.
   - In section 3, replace the expected output of **"Dev server renders MILES"** (it expects a large "MILES" heading) with: "The browser tab title is `MILES`. The page shows MILES in the top bar, Home in the left-hand navigation and a "Home" heading. No console errors".
   - In section 3, replace the row **"Failing UI test fails `npm run test`"** (it names a heading and a test that no longer exist):

     | Functionality | How to simulate/test | Expected output | Mode |
     |---|---|---|---|
     | Failing UI test fails `npm run test` | In `frontend/src/sections/Home.tsx`, change `<h1>Home</h1>` to `<h1>Hom</h1>`, run `npm run test`, then revert | pytest passes, then vitest reports `1 failed` for `renders the MILES frame with Home in the navigation and the main area` and the script exits non-zero | cli |

   - In section 3, change the steps of **"Typecheck catches errors"** to: "Add the line `const n: number = "x";` to the end of `frontend/src/App.tsx`, run `npm run lint`, then revert". The expected output stays the same. The old steps replace the whole file, which now causes a second, unrelated type error.
   - The `Local verification setup` section needs no change.
2. **`docs/TODO.md`**, under "Core platform (ML-01)", each marked "(From PR #52.)":
   - **Trailing slash on sections.** `/section/` opens the section but doesn't mark its link as current, because every `NavLink` uses `end`. Decide how to handle it when the second section is added.
   - **Keyboard and screen reader follow-ups.** Reconsider a skip link, and moving focus or announcing the page after switching section, once there are several sections.
   - **T12 (#31) docs:** cover the section registry (one entry in `frontend/src/sections/registry.ts` adds both the link and the route), exact-path matching with no sub-pages, and `App`'s `sections` prop for tests.
3. **README and `docs/architecture.md`**: no change here; they belong to T12.

## 7. Manual testing for this branch

Start the app as described in `Local verification setup`. `browser` rows use paths relative to the base URL. Where a row says "run in the page", run the JavaScript in the page's DevTools console or with the browser tool's JavaScript runner. Run `cli` rows in Git Bash from the worktree root.

Row 1 covers the same page as the existing "Dev server renders MILES" row in section 3 of `docs/TESTING_AND_EVALUATION.md`; §6 updates that row. The other behaviours are new.

Adding a second section isn't in the table, because it would mean editing the code. The automated tests cover it with a made-up section.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Home opens inside the MILES frame | Open `/` | The tab title is `MILES`. A white bar across the top shows `MILES` as text, with no logo. A column on the left has one link, `Home`, in blue bold text with a blue bar at its left edge. To its right are the heading `Home` and the text `Welcome to MILES.` No console errors | browser | ✅ auto: title `MILES`, frame, blue bold `Home` with blue bar, heading and text as described; 0 console errors; gif pr52-row1-home-frame.gif |
| 2 | The page has the right structure and loads nothing from the internet | Open `/`, then run in the page: `[document.querySelectorAll('header').length, document.querySelectorAll('main').length, document.querySelectorAll('h1').length, document.querySelectorAll('nav ul > li > a[href]').length, document.querySelectorAll('img,svg').length, [...new Set(performance.getEntriesByType('resource').map(r => new URL(r.name).host))].join()].join(' ; ')` | Returns `1 ; 1 ; 1 ; 1 ; 0 ; localhost:5173`: one header, one main area, one main heading, one link inside a navigation list, no images, and every file loaded from the local server | browser | ✅ auto: returned `1 ; 1 ; 1 ; 1 ; 0 ; localhost:5173`; 0 console errors; gif pr52-row2-structure.gif |
| 3 | Text and links have enough contrast | Open `/` and run in the page: `(()=>{const p=c=>c.match(/[\d.]+/g).map(Number);const L=c=>{const[r,g,b]=p(c).map(v=>(v/=255)<=.04045?v/12.92:((v+.055)/1.055)**2.4);return .2126*r+.7152*g+.0722*b};const bg=e=>{for(;e;e=e.parentElement){const c=getComputedStyle(e).backgroundColor;if(p(c)[3]!==0)return c}return 'rgb(255,255,255)'};return [...document.querySelectorAll('header p, nav a, main h1, main p')].map(e=>{const a=L(getComputedStyle(e).color),b=L(bg(e));return e.textContent+' '+((Math.max(a,b)+.05)/(Math.min(a,b)+.05)).toFixed(2)}).join(' ; ')})()`. Then open `/no-such-page` and run it again | On `/`: `MILES 14.76 ; Home 6.70 ; Home 13.89 ; Welcome to MILES. 13.89`. On `/no-such-page`: `MILES 14.76 ; Home 6.46 ; Page not found 13.89 ; There is nothing at this address. 13.89`. Every number is at least 4.5 | browser | ✅ auto: both pages returned exactly the expected ratios, lowest 6.46; 0 console errors; gif pr52-row3-contrast.gif |
| 4 | An unknown address shows a not-found page inside the frame, and survives a reload | Open `/no-such-page`, then reload the page | Both times, the main area shows the heading `Page not found` and the text `There is nothing at this address.` The `MILES` bar and the `Home` link are still there. `Home` is grey, not bold, and has no blue bar at its left edge. The address is still `/no-such-page` | browser | ✅ auto: `Page not found` inside the frame before and after reload, `Home` grey with no bar, address unchanged; 0 console errors; gif pr52-row4-not-found.gif |
| 5 | Switching page doesn't reload the app, and Back works | Open `/no-such-page` and run in the page: `window.__kept = 'yes'`. Click the `Home` link and run in the page: `location.pathname + ' ' + window.__kept`. Then press the browser's Back button | After the click, the heading is `Home`, the `Home` link is blue and bold, and the code returns `/ yes` (a full reload would give `/ undefined`). After Back, the address is `/no-such-page` and the heading is `Page not found` | browser | ✅ auto: returned `/ yes` with `Home` blue and bold; Back gave `/no-such-page` and `Page not found`; 0 console errors; gif pr52-row5-no-reload-back.gif |
| 6 | The navigation works by keyboard, with a visible focus outline | Open `/no-such-page`. Without clicking in the page, press Tab once and look at the `Home` link. Then press Enter | After one Tab, a solid blue outline surrounds the `Home` link. After Enter, the address is `/` and the heading is `Home` | browser | ✅ auto: one Tab drew a solid 2px blue outline around `Home`; Enter went to `/` with heading `Home`; 0 console errors; gif pr52-row6-keyboard.gif |
| 7 | Dependencies and permanent docs are unchanged, and no folder is named `state` | `git diff --name-only origin/main...HEAD -- frontend/package.json frontend/package-lock.json README.md CLAUDE.md docs ":!docs/summaries"; git ls-files "state/*" "*/state/*"; echo done` | Prints only `done` | cli | ✅ auto: printed only `done` |
| 8 | No component library, theming, web font, image, server call or hardcoded section was added | `git grep -hoE 'from "[^."][^"]*"' -- "frontend/src/*.ts" "frontend/src/*.tsx" ":!*.test.tsx" ":!*test-setup.ts"; echo "--"; git grep -nE -e "prefers-color-scheme" -e "fetch\(" -e "@import" -e "url\(" -- frontend/src; git grep -nE -e "Home" -e 'path="/' -- frontend/src/App.tsx frontend/src/shell; git ls-files "frontend/*.svg" "frontend/*.png" "frontend/*.ico" "frontend/*.jpg"; echo done` | Before `--`, every line names `react`, `react-dom/client` or `react-router` and nothing else. After `--`, the only line is `done` | cli | ✅ auto: 6 import lines, only `react`, `react-dom/client` and `react-router`; after `--` only `done` |
| 9 | The full check passes on Windows | On Windows 11, after `npm run setup`: `npm run check; echo "exit $?"` | ruff prints `All checks passed!`, pytest prints `24 passed`, vitest reports `8 passed` tests, Vite reports a build into `dist/`, and the last line is `exit 0` | cli | ✅ auto: ruff `All checks passed!`, pytest `24 passed`, vitest `8 passed`, Vite built `dist/`, `exit 0` |
| 10 | The look suits the owner | Open `/` and `/no-such-page` at your usual window size | You're happy with the left-hand navigation, the plain MILES name, the spacing and the colours | human | 👤 human |

### Verification run
- Commit: 6d647c1 · Date: 2026-12-13 · Result: PASS
- ✅ 9 · ❌ 0 · 👤 1 (of which 0 were automatable rows that could not run)

## 8. Ready to merge?

**Yes, once Verify passes.** The branch does what the issue asked, and I suggest no code changes before merging. The two layout questions in §5 are yours to settle now or later.
