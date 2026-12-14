# PR #52: App shell, section registry and the MILES look

Issue #29 (T10 of epic #19) · Branch `feat/issue-29-app-shell-frame` · Plan `plan/issue-29-app-shell-frame.md` · Review: approved at `4c4d7b6`; only wording in this summary changed after it

This replaces the earlier summary. The owner reviewed the first version, disliked its look, and asked for the new design to be built in this PR.

## 1. Criticality
Criticality: high

- Technical risk: med. Every later screen sits inside this frame, so a mistake here shows up everywhere. It handles no data and contacts no server, and a revert fully undoes it. It adds three packages that contain only font files.
- Design decisions: high. It sets the look of the whole product and how you move around it. The owner approved a final mockup, but should see the built version before it merges.
- Criteria resting only on testing-table rows: 2, 3, 6, 7, 8, 10, 11. The automated tests don't load the stylesheet, so they can't see colours, fonts, contrast or layout.

## 2. What was built

### 2.1 The frame

Every page has a header row with the MILES name and the list of sections, and the current section below it in a large rounded card. Switching section changes only the card, with no page reload. It works without the mouse: the first Tab lands on the first section, with a clear green outline, and Enter opens it. The frame is `frontend/src/shell/Shell.tsx`.

### 2.2 One list of sections

`frontend/src/sections/registry.ts` holds a single list, and both the navigation and the page addresses are built from it. Adding a section means adding one entry. Only Home is listed. `App` accepts another list, which is how the tests add a made-up section.

### 2.3 Home and unknown addresses

Home shows "Home" and "Welcome to MILES." T11 (#30) replaces this with the backend's status. An address that matches no section shows "Page not found" inside the frame, with no section marked as current.

### 2.4 The look

- **Colour:** dark charcoal, with a slightly lighter card. Pale green marks only the current section, the block after the name and the focus outline.
- **Type:** JetBrains Mono for the name and sections, Michroma (wide and thin) for page headings, Geist for other text. All three come bundled with MILES, so they work offline.
- **Lower case:** the name and sections are shown in lower case by styling only. Screen readers, tests and the window title still get "MILES" and "Home".
- **No white flash:** `index.html` sets the dark background before anything else loads. A test fails if it drifts from the stylesheet.

## 3. Design decisions

The owner chose the dark charcoal and green palette, the three fonts, the card style and sections along the top, and approved a final mockup of a full Home screen. Its timer, tiles and buttons aren't built here, because MILES has nothing to show in them yet. Their style is in the design guide (§6).

The builder chose these, and they are easy to change:

- **The card fills the window**, even with little in it. The alternative was a card only as tall as its text.
- **The MILES name isn't clickable.** Home is already first in the list, and a link would add a Tab press.
- **The green block after the name doesn't blink.**

## 4. Technical notes

- **A trailing slash loses the current-section marker.** `/tasks/` would open a section at `/tasks` without highlighting it. Navigation links never add the slash.
- **Sections can't have sub-pages yet.** The first epic that needs them extends the list's format.
- **Duplicate ids or addresses in the list aren't detected.**
- **Focus stays on the link after switching section**, with no screen reader announcement and no skip link. Revisit once there are several sections.
- **The build output contains every language subset of the fonts**, in two file formats. The browser downloads only the ones a page needs.
- **Handoffs:** T6 (#25) must return the UI for unknown non-API addresses. T11 (#30) should keep Home's heading and card. T12 (#31) documents the section list. #49 (ML-28) adds the command line and reads the same list.

## 5. Check before merging

1. Look at Home and the not-found page (row 13) and say whether you like them.

The owner has already approved bundling the fonts as packages.

## 6. Proposed doc changes

For Finish & Cleanup to apply. Nothing here is applied yet.

1. **New `docs/design.md`**, with this content:

   > # MILES visual design
   >
   > Dark, technical and very clean, with lots of empty space. The owner cares a lot about this: polish is worth extra work. Every screen follows these rules. Show the owner a mockup or screenshot before settling a new screen's look.
   >
   > ## Colour
   >
   > One dark theme. Use the custom properties in `frontend/src/styles.css`, never raw values. Add a token marked "later" when the first screen needs it.
   >
   > | Token | Value | Use |
   > |---|---|---|
   > | `--color-bg` | `#1a1b1d` | The page. Repeated in `frontend/index.html` |
   > | `--color-card` | `#232527` | Cards, and the command line |
   > | `--color-text` | `#ecece8` | Main text |
   > | `--color-muted` | `#a0a3a5` | Secondary text, labels, times, inactive sections |
   > | `--color-highlight` | `#8cc4a0` | Current section, the block after the wordmark, progress, main button, focus outline, prompt |
   > | Outline (later) | `#62676b` | Outline of secondary buttons. Too faint to be the only sign of a control, so the label stays in main text |
   > | Line (later) | `#3a3d40` | Dividers inside cards, empty parts of meters |
   > | Attention (later) | `#f08a4b` | Warnings and debt only, never decoration |
   >
   > Text needs a contrast ratio of at least 4.5:1, and focus outlines 3:1.
   >
   > ## Type
   >
   > - **JetBrains Mono, lower case:** what the owner operates: the wordmark, navigation, buttons and command line. Also clock times standing on their own, so digits line up, and the timer's label. Key names such as `Ctrl K` keep their capitals.
   > - **Michroma:** what MILES says: page headings, tile headings and big numbers. It has one weight and is very wide, so never use it for lists of task names or running text.
   > - **Geist:** everything else, including task names in lists.
   > - Body is 16px and nothing is under 15px. Page headings are 24 to 34px, tile headings 15px, big numbers 42px or more. Import only the weights in use, in `frontend/src/fonts.ts`.
   > - Lower case is CSS only. Write "MILES", "Home" and "Mark done" in the markup.
   >
   > ## Layout
   >
   > - Sections run along the top. Content sits in cards (`.card`) with a 16px radius.
   > - 24px around the page, 16px between cards, 24 to 40px inside them. When in doubt, leave more space.
   > - Controls are at least 44px high.
   >
   > ## Parts for later screens
   >
   > From the mockup the owner approved on 2026-12-14. The owner called it a first draft, so expect small refinements.
   >
   > - **Main card:** a small highlight line in Geist, such as "Now, until 11:00", then the current task as a page heading in Michroma.
   > - **Buttons:** a 1px outline with no fill, 12px radius, 52px high, 16px lower-case JetBrains Mono. The main action has a highlight outline and text. Others have the outline colour and main text.
   > - **Tiles:** a muted Michroma heading, then a big Michroma number, then an optional small meter or note.
   > - **Timer:** a ring of 60 thin ticks, with the time left in highlight and the rest in the line colour. The minutes sit in the middle in Michroma (64px), with a muted JetBrains Mono label below.
   > - **Lists:** a muted JetBrains Mono time, then the task name in Geist, with line-coloured dividers.
   > - **Command line (#49):** a slim card along the bottom, with a green `>` prompt and a muted `Ctrl K` hint.
   >
   > ## Don't
   >
   > - No gradients, glows, shadows, card borders, filled buttons, decorative icons or extra accent colours.

2. **`CLAUDE.md`**: add a hard rule 8: "**UI work follows `docs/design.md`.** The look matters to the owner, so visual polish isn't optional."
3. **`docs/TESTING_AND_EVALUATION.md`**
   - Add the §7 table as a new section, "Manual App Shell Testing", using the next free number, with its intro and a Contents entry. Drop the `#` and `Verified` columns. Drop row 11, which only makes sense on this branch, and row 12, which repeats "Full check runs every step (Windows)" in section 3.
   - In section 3, replace the expected output of **"Dev server renders MILES"** with: "The browser tab title is `MILES`. The page is dark, with `miles` and `home` along the top and a "Home" heading in a card. No console errors".
   - In section 3, change **"Backend down doesn't break the UI"** to expect that the page still renders the Home card, not "MILES".
   - In section 3, replace the row **"Failing UI test fails `npm run test`"**:

     | Functionality | How to simulate/test | Expected output | Mode |
     |---|---|---|---|
     | Failing UI test fails `npm run test` | In `frontend/src/sections/Home.tsx`, change `<h1>Home</h1>` to `<h1>Hom</h1>`, run `npm run test`, then revert | pytest passes, then vitest reports `1 failed` for `renders the MILES frame with Home in the navigation and the main area` and the script exits non-zero | cli |

   - In section 3, change the steps of **"Typecheck catches errors"** to: "Add the line `const n: number = "x";` to the end of `frontend/src/App.tsx`, run `npm run lint`, then revert". The expected output stays the same.
4. **`docs/TODO.md`**, under "Core platform (ML-01)", each marked "(From PR #52.)":
   - **Trailing slash on sections.** `/section/` opens the section but doesn't mark its link as current, because every `NavLink` uses `end`. Decide how to handle it when the second section is added.
   - **Keyboard and screen reader follow-ups.** Reconsider a skip link, and moving focus or announcing the page after switching section, once there are several sections.
   - **Styling has no automated tests** beyond the first-paint colour. A regression in fonts, contrast, link height or layout would pass CI, so it rests on the manual rows.
   - **T12 (#31) docs:** cover the section registry (one entry adds both the link and the route), exact-path matching with no sub-pages, and `App`'s `sections` prop for tests.
5. **README**: no change here; it belongs to T12.

## 7. Manual testing for this branch

Start the app as described in `Local verification setup`. `browser` rows use paths relative to the base URL. Where a row says "run in the page", run the JavaScript in the page's DevTools console or with the browser tool's JavaScript runner. Run `cli` rows in Git Bash from the worktree root.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Home opens in the dark MILES frame | Open `/` | The tab title is `MILES`. The page is dark charcoal. Along the top are `miles` in bold monospace followed by a solid green block, then `home` in pale green with a green underline. Below, a slightly lighter rounded card fills the rest of the window and holds the heading `Home` in wide, thin letters and the grey text `Welcome to MILES.` No console errors | browser | ✅ auto: title `MILES`; dark frame, green `home` and card as described; 0 console errors |
| 2 | The page has the right structure and loads nothing from the internet | Open `/`, then run in the page: `[document.querySelectorAll('header').length, document.querySelectorAll('main').length, document.querySelectorAll('h1').length, document.querySelectorAll('nav ul > li > a[href]').length, document.querySelectorAll('img,svg').length, document.querySelector('.wordmark').textContent, [...new Set(performance.getEntriesByType('resource').map(r => new URL(r.name).host))].join()].join(' ; ')` | Returns `1 ; 1 ; 1 ; 1 ; 0 ; MILES ; localhost:5173` | browser | ✅ auto: returned `1 ; 1 ; 1 ; 1 ; 0 ; MILES ; localhost:5173` |
| 3 | Text and links have enough contrast | Open `/` and run in the page: `(()=>{const p=c=>c.match(/[\d.]+/g).map(Number);const L=c=>{const[r,g,b]=p(c).map(v=>(v/=255)<=.04045?v/12.92:((v+.055)/1.055)**2.4);return .2126*r+.7152*g+.0722*b};const bg=e=>{for(;e;e=e.parentElement){const c=getComputedStyle(e).backgroundColor;if(p(c)[3]!==0)return c}return 'rgb(255,255,255)'};return [...document.querySelectorAll('header p, nav a, main h1, main p')].map(e=>{const a=L(getComputedStyle(e).color),b=L(bg(e));return e.textContent+' '+((Math.max(a,b)+.05)/(Math.min(a,b)+.05)).toFixed(2)}).join(' ; ')})()`. Then open `/no-such-page` and run it again | On `/`: `MILES 14.55 ; Home 8.63 ; Home 12.99 ; Welcome to MILES. 6.06`. On `/no-such-page`: `MILES 14.55 ; Home 6.79 ; Page not found 12.99 ; There is nothing at this address. 6.06` | browser | ✅ auto: both pages returned exactly the expected ratios, lowest 6.06 |
| 4 | An unknown address shows a not-found page inside the frame, and survives a reload | Open `/no-such-page`, then reload the page | Both times, the card shows the heading `Page not found` and the text `There is nothing at this address.` The header is still there, and `home` is grey with no underline. The address is still `/no-such-page` | browser | ✅ auto: `Page not found` in the card before and after reload, `home` grey with no underline |
| 5 | Switching page doesn't reload the app, and Back works | Open `/no-such-page` and run in the page: `window.__kept = 'yes'`. Click the `home` link and run in the page: `location.pathname + ' ' + window.__kept`. Then press the browser's Back button | After the click, the heading is `Home`, the `home` link is green and underlined, and the code returns `/ yes` (a full reload would give `/ undefined`). After Back, the address is `/no-such-page` and the heading is `Page not found` | browser | ✅ auto: returned `/ yes`; Back gave `/no-such-page` and `Page not found` |
| 6 | The navigation works by keyboard, with a visible focus outline | Open `/no-such-page`. Without clicking in the page, press Tab once and look at the `home` link. Then press Enter | After one Tab, a solid pale green outline surrounds the `home` link. After Enter, the address is `/` and the heading is `Home` | browser | ✅ auto: one Tab drew a solid 2px green outline around `home`; Enter went to `/` with heading `Home` |
| 7 | The fonts load from MILES itself, and each is used where it should be | Open `/`, then run in the page: `document.fonts.ready.then(() => [...document.fonts].filter(f => f.status === 'loaded').map(f => f.family.replace(/["']/g, '') + ' ' + f.weight).sort().join(' ; '))`. Then run: `['.wordmark', 'nav a', 'h1', 'main p'].map(s => getComputedStyle(document.querySelector(s)).fontFamily.split(',')[0].replace(/["']/g, '')).join(' ; ')` | The first returns `Geist 400 ; JetBrains Mono 400 ; JetBrains Mono 700 ; Michroma 400`. The second returns `JetBrains Mono ; JetBrains Mono ; Michroma ; Geist` | browser | ✅ auto: both returned exactly the expected lists |
| 8 | Links are easy to hit, and a narrow window doesn't scroll sideways | Open `/`, then run in the page: `(async () => { const f = document.createElement('iframe'); f.style.cssText = 'position:fixed;border:0;width:500px;height:800px'; f.src = '/'; document.body.append(f); await new Promise(r => f.onload = r); await new Promise(r => setTimeout(r, 1000)); const d = f.contentDocument; const out = [d.documentElement.scrollWidth, d.querySelector('nav a').getBoundingClientRect().height >= 44].join(' ; '); f.remove(); return out; })()` | Returns `500 ; true` | browser | ✅ auto: returned `500 ; true` |
| 9 | The background is dark before the stylesheet loads | `curl -s http://localhost:5173/ \| grep -c 'background: #1a1b1d;'` | Prints `1` | cli | ✅ auto: printed `1` |
| 10 | Colours come only from the tokens, and nothing decorative crept in | `git grep -nE -e '#[0-9a-fA-F]{3,8}\b' -e 'rgba?\(' -e 'hsla?\(' -- frontend/src \| grep -v -e '--color-'; git grep -nE -e 'gradient' -e 'shadow' -e 'prefers-color-scheme' -e 'url\(' -e 'fetch\(' -- frontend/src; echo done` | Prints only `done` | cli | ✅ auto: printed only `done` |
| 11 | The three font packages are the only new dependencies, and permanent docs are unchanged | `git diff origin/main...HEAD -- frontend/package.json \| grep -E '^[+-] '; git diff --name-only origin/main...HEAD -- README.md CLAUDE.md docs ':!docs/summaries'; git ls-files 'state/*' '*/state/*'; echo done` | Prints one added line each for `@fontsource/geist`, `@fontsource/jetbrains-mono` and `@fontsource/michroma`, then `done` | cli | ✅ auto: the three font packages, then `done` |
| 12 | The full check passes on Windows | On Windows 11, after `npm run setup`: `npm run check; echo "exit $?"` | ruff prints `All checks passed!`, pytest prints `24 passed`, vitest reports `9 passed` tests, Vite reports a build into `dist/`, and the last line is `exit 0` | cli | ✅ auto: ruff `All checks passed!`, pytest `24 passed`, vitest `9 passed`, Vite built, `exit 0` |
| 13 | The look suits the owner | Open `/` and `/no-such-page` at your usual window size | You're happy with the colours, fonts, spacing and card | human | 👤 human |

### Verification run
- Commit: 6012a8d (rows 1 to 10 and 12 ran on the same files just before they were committed) · Date: 2026-12-14 · Result: PASS
- ✅ 12 · ❌ 0 · 👤 1 (of which 0 were automatable rows that could not run)
- Run by the session that built the restyle, not by a fresh tester. Evidence was screenshots, not GIFs.

## 8. Ready to merge?

Not yet. The independent review is done. It needs the owner's look at row 13 and their formal approval.
