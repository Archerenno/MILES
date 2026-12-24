# PR #154: Shared form parts

Issue #116 (epic #3, task T8). Plan: `plan/issue-116-form-parts.md`.

There were three review rounds in total. The PR was first approved, then a thorough review declined it, because scrolling the wheel over a focused number field silently changed its value. The fix (`3f38bf0`) was approved. After `main` was merged in at `9761b14`, one more round approved the result with documentation fixes, which are now applied (§6).

**Verify hasn't run on the current code.** It runs only on the laptop, and this was a cloud run. The earlier passes were on `2ffbd4e`, before the merge changed the stylesheet, so every row in §7 is back to `pending`.

## 1. Criticality
Criticality: med

- Technical risk: med. Every later Systems page and editor will be built from these parts, so a mistake here would repeat on all of them: focus could jump away while the owner is typing, a row could move in the wrong list, or a number could change unnoticed, as the thorough review found. The PR needed three review rounds. The merge of `main` also changed the shared stylesheet, so a mistake there could alter existing screens (§4.11). Some acceptance criteria, such as control and text size and the preview staying out of the build, have no automated test, and the tests can't prove that a real browser keeps focus when a row moves. Nothing is stored, sent or deleted, and no page uses the parts yet, so reverting the PR would put everything right.
- Design decisions: low. Nothing in the app changes for the owner today. The new look is a first draft of styling (§3).
- Considered higher: no. Nothing would remain broken after a revert, and no concept of the product changes.
- Criteria resting only on testing-table rows: 1, 12, 13, 14 (sizes, preview and build, files left alone, screenshots in the PR). Rows 4, 5, 6 and 9 are also the only check that focus survives a move in a real browser, because the automated tests would pass without that code. Row 17 is the only check in a real browser that the wheel leaves a number alone; the automated test checks only that the browser is told not to change it.

## 2. What was built

### 2.1 Fields, errors and buttons

The app had no shared controls for forms. The lapse log, the reason prompt and Chat, which reached `main` while this PR was open, each have their own fields. The Systems section needs eleven editors, so this PR builds each control once, in `frontend/src/forms/`, for all of them to share.

There are five fields: one line of text, longer text, a number, a choice from a list, and a checkbox (`fields.tsx`). Each has a visible label and space for an error message. The error is orange, sits under its own field and is linked to it, so a screen reader can read it with the field. A separate error line covers problems with the whole form (`FormError.tsx`). The button has a main and an ordinary version, each in two sizes (`Button.tsx`).

Text fields ask the browser not to remember what was typed, because system and rule names are private.

### 2.2 Editing an ordered list without the mouse

Systems contain ordered lists, such as steps, and some contain lists inside lists. `ListEditor.tsx` shows the rows with **up**, **down** and **remove** buttons, and an **add** button below.

While typing in a row, Alt+Up and Alt+Down move that row, and the cursor stays in the same field, so typing can continue. In a nested list, only the innermost row moves, even when it's already at the top or bottom. After an add, the cursor is in the new row. After a removal, it's in the row that took the removed one's place, or on the add button if the last row was removed.

Removing asks for no confirmation, as the epic's scope decided.

### 2.3 A preview page for developers

No page uses the parts yet, so a development-only page shows all of them in every state with invented text. It made the screenshots, and it's where the look can be reworked. It isn't in the built app or its navigation.

### 2.4 Compared with the plan

Everything planned is built, and the permanent docs are now updated (§6). The differences are small:

- **Menu arrow:** drawn by the stylesheet, because the browser's own sat against the rounded edge.
- **List label:** 16px main text instead of 15px muted, because it looked the same as the field labels under it.
- **Add button:** 8px more space above it.
- **Moved rows scroll into view:** in a real browser, a moved row could keep the cursor but leave the screen.
- **Scrolling never changes a number:** browsers step a focused number field when the wheel turns over it. `NumberField` now stops that and keeps focus. The page doesn't scroll while the pointer is over the focused field. Added after the thorough review declined the PR (§4.8).
- **No custom class names:** pages can't restyle a field or button, so the look stays in one place.
- **Wrapper class renamed:** `main` now uses the class `field` for the lapse log's own fields, so the parts use `field-box`. Otherwise each would restyle the other.
- **Button padding:** 20px at the sides, as on `main`, instead of 24px.
- **More docs than planned:** the plan left the frontend conventions and `docs/architecture.md` alone because another PR was editing them. That PR has merged, and issue #116 now asks for the coding rules in `docs/conventions/frontend.md`.
- **Focused screenshots:** the preview takes `?focus=<id>` instead of a `#` address, because the browser clears focus when it jumps to one.

## 3. Design decisions

None that change how the product works. These planner assumptions (`ASSUMED:`) will shape how editing feels once a page uses the parts, and the owner can overturn any of them:

1. **The look is a first draft, built without a mockup.** Fields are 48px high with a darker fill and a thin outline. The owner sees it first in this PR's screenshots. It differs from the unfilled fields already in the lapse log, the reason prompt and Chat, so the app will have two field looks until the owner picks one.
2. **List buttons are smaller** than the 52px buttons in `docs/design.md` (44px), so they don't crowd each row.
3. **After a removal, the cursor goes to the next row's first field**, not its remove button, so a held Enter key can't delete several rows.
4. **Alt+Down moves the row even on a menu**, where it would normally open the menu. Space opens it instead.
5. **The preview page is kept in the repo**, instead of being rebuilt for each look change.

## 4. Technical notes

1. **A half-typed number looks empty to the page.** While the field shows something unfinished such as `-1.5e`, the page is told the value is `null`, the same as for an empty field. If T10 (#118) saved at that moment, the owner's number would silently be stored as empty. T10 must tell the two apart, for example with the control's `validity.badInput`.
2. **Holding Enter on the last row's remove button adds a blank row.** Focus goes to the add button, and the repeating key presses it. Confirmed in headless Edge: the row was removed and one blank row was added. It stops at one, because the cursor then moves into the new row's field. A normal key press is fine.
3. **Focus after a move isn't guarded by a test.** The test environment keeps focus when a row moves, whereas a browser may drop it, and it has no scrolling. Removing either piece of code would fail no test. Rows 4 to 6 and 9 check the real behaviour.
4. **The page owns the list.** It must apply a change straight away, in the same event. If it waits, for example for the server, focus could land in the wrong place.
5. **Rows need a stable id**, never their position, or typed text and focus would stay behind when a row moves.
6. **The style rules are partly tested.** `styles.test.ts` fails on a raw colour outside the token list, a shadow, a gradient or a filled button. Sizes aren't tested.
7. **Nothing new to install.** The keys work only inside a list row; no app-wide shortcut is registered, and none registered today clashes with them.
8. **The wheel guard blocks more than the number change.** While a number field has focus and the pointer is over it, sideways scrolling and Ctrl+wheel zoom do nothing either. Moving the pointer off the field brings them back. Taking focus off the field instead was rejected, because the owner would lose their place while typing.
9. **A menu may show a choice the page doesn't hold.** If a select's value isn't among its options, for example because it refers to something archived, it probably shows the first option while the page keeps the old value. The owner would then see one thing and save another. This comes from reading the code and wasn't confirmed by running it. It matters to T10 (#118).
10. **A moved row can have its focus outline cut off.** When a move scrolls a row into view, the row sits flush with the edge of the screen, so part of the outline is hidden. A `scroll-margin` would fix it.
11. **The merge touched buttons that existing screens use.** The parts' button rules are folded into `main`'s `.button` rules. If they leaked, buttons elsewhere would change size, position or colour. The new rules apply only to buttons with the parts' own attributes or marked `aria-disabled`, and no existing page has either. Home, Chat, Calendar, the lapse log and the command palette were reported pixel-identical to `main` without a backend. The reason prompt, and the timer with live data, weren't checked in a browser.

## 5. Anything the human should check

1. **The look.** The PR description has the screenshots, retaken after the merge. Merging doesn't settle the look; `docs/TODO.md` keeps the review open.
2. **The field outline is faint.** By the plan's calculation it's about 2.7:1 against the card, under the usual 3:1. The label and darker fill also mark the field.
3. **Screen reader announcements.** The links between errors and fields are tested, but nobody has listened to them with a screen reader.
4. **Menus on screen.** That Alt+Down leaves the menu closed and Space opens it (row 15) couldn't be confirmed here, because a headless browser doesn't show the menu.
5. **The reason prompt and the running timer.** Neither was looked at in a browser after the merge (§4.11).
6. **One screenshot shows as text in the PR description.** The cloud session's connection to GitHub changes that line each time it's saved. In GitHub's editor, replace the "Field with an error and focus" line with:
   `![Field with an error and focus](https://raw.githubusercontent.com/Archerenno/MILES/9761b14fbdc466968b98199a46f838a1f0bf6c16/plan/issue-116-form-parts-screenshots/focus-field-error.png)`

What has been checked, and on which commit:

- **`9761b14` (the code as it is now):** the executor reported that `npm run check` passes, on Node 22 instead of the pinned 26. Both CI jobs pass. The six test files for the parts and the stylesheet passed again while this summary was written (63 tests).
- **`2ffbd4e` (before the merge):** Verify passed all 15 `browser` and `cli` rows, the wheel row included. Those results don't vouch for the merged stylesheet.

## 6. Docs updated

- `docs/design.md`: a new "Forms" part, marked as a first draft the owner hasn't seen, which says which field look applies where. Also the outline and line colour rows, the "Buttons" bullet, and a note that "Fields (#68)" covers the lapse log. The advice on "later" tokens is gone, because none is left.
- `docs/conventions/frontend.md`: this PR's coding rules for the form parts, errors, number fields, ordered lists, the preview and the stylesheet test.
- `docs/architecture.md`: one row saying where the form parts are.
- `docs/TODO.md`: a new "Systems framework (ML-02)" section with the open follow-ups. The entry about this PR's duplicate style tokens is removed, because one copy is left.
- `docs/TESTING_AND_EVALUATION.md`: new section 61 with the rows of §7 except 13 and 14, which only make sense on this branch.

### 6.1 Cleanup at merge

Delete the plan, this summary **and the screenshots folder** `plan/issue-116-form-parts-screenshots/` (seven PNG files). The images in the PR description are linked to a fixed commit, so they should keep working.

## 7. Manual testing for this branch

Run from the worktree root. No backend is needed. `cli` rows run in Git Bash.

```bash
npm run setup    # only if frontend/node_modules is missing
npm --prefix frontend run dev -- --strictPort --port 5186
```

Open `http://localhost:5186/forms-preview.html`. If port 5186 is taken, use another free one, but not 8765.

**Reload the page before each row.** "The **List** card" is the card headed `List`; its rows start as `Sweep the floor`, `Dust the shelves`, `Sort the tools`. To press a button by keyboard, move to it with Tab, then press Enter. To see which control has focus, run `document.activeElement` in the page.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Controls are at least 44px high and text at least 15px | Open `/forms-preview.html` at 1280 x 800 and run in the page: `(()=>{const c=[...document.querySelectorAll('input:not([type=checkbox]),select,textarea,button,.checkbox')].map(e=>e.getBoundingClientRect().height);const f=[...document.querySelectorAll('body *')].filter(e=>!['SCRIPT','STYLE'].includes(e.tagName)).map(e=>parseFloat(getComputedStyle(e).fontSize));return JSON.stringify({controls:c.length,minHeight:Math.min(...c),minFont:Math.min(...f)})})()` | Returns `{"controls":69,"minHeight":44,"minFont":15}` | browser | pending |
| 2 | Tab reaches every control in order, with a visible outline | Press Tab from the top of the page to the last button | Focus goes through each card in turn, top to bottom, skipping disabled controls, and ends on `add area`. Each focused control has a green outline. On fields and buttons it has rounded corners | browser | pending |
| 3 | A field's error is tied to it | Run in the page: `(()=>{const i=document.querySelector('#text-field-error input');return i.getAttribute('aria-invalid')+' '+document.getElementById(i.getAttribute('aria-describedby')).textContent})()` | Returns `true Another household already has this name.` On the page that text is orange, under the field, and the field's border is orange | browser | pending |
| 4 | Alt+Down moves the row while typing, and stops at the end | In the **List** card, click at the end of the text in the first **Name** field. Press Alt+Down twice, type `X`, then press Alt+Down again | The names read `Dust the shelves`, `Sort the tools`, `Sweep the floorX`. The cursor is still in that field and the field is on screen. The last Alt+Down changes nothing | browser | pending |
| 5 | Alt+Up moves it back | Directly after row 4, without reloading, press Alt+Up | The names read `Dust the shelves`, `Sweep the floorX`, `Sort the tools`. The cursor is still in `Sweep the floorX` | browser | pending |
| 6 | The move buttons keep focus and stop at the end | In the **List** card, focus the first row's `down` button and press Enter three times | The names read `Dust the shelves`, `Sort the tools`, `Sweep the floor`. Focus is still on the `down` button of `Sweep the floor`, now greyed out. The third press changes nothing | browser | pending |
| 7 | Alt+Down on a number moves the row and leaves the number alone | In the **List** card, click into the first row's **Minutes** field (`15`) and press Alt+Down | `Sweep the floor` is now the second row and its **Minutes** is still `15`, with focus | browser | pending |
| 8 | Removing a row moves focus to the next row, or to the add button | In the **List** card, focus the second row's `remove` button and press Enter once. Note the focus. Then focus the second row's `remove` button again and press Enter once | First: `Dust the shelves` is gone and the cursor is in the **Name** field of `Sort the tools`. Then: only `Sweep the floor` is left and focus is on `add step` | browser | pending |
| 9 | In a nested list, only the inner row moves | In the **Nested list** card, click into the **Job name** field `Kitchen` and press Alt+Down twice. Then click into the **Area name** field `Ground floor` and press Alt+Down once | After the first part: `Hallway` is above `Kitchen`, and `Ground floor` is still above `Outside`. The second press changed nothing. After the second part: `Outside` with `Garden shed` is first, then `Ground floor` with `Hallway` and `Kitchen`, and the cursor is still in `Ground floor` | browser | pending |
| 10 | Adding a row puts the cursor in it | In the **Empty list** card, focus `add step` and press Enter once | A row appears with an empty **Name**, **Room** set to `Kitchen` and an empty **Minutes**. The cursor is in **Name** | browser | pending |
| 11 | Nothing overflows at the window's smallest size | Set the page to 800 x 600 and run: `document.documentElement.scrollWidth <= document.documentElement.clientWidth` | Returns `true` | browser | pending |
| 12 | The preview isn't in the built app | `npm run build >/dev/null 2>&1; echo "exit=$?"; ls frontend/dist; grep -rl "Sample household" frontend/dist \| wc -l` | Prints `exit=0`, then `assets` and `index.html`, then `0` | cli | pending |
| 13 | Dependencies and the files other tasks own are unchanged (this branch only) | `git fetch -q origin; git diff --exit-code --stat origin/main...HEAD -- frontend/package.json frontend/package-lock.json README.md frontend/src/api frontend/src/sections frontend/src/shell frontend/src/App.tsx; echo "exit=$?"` | Prints only `exit=0` | cli | pending |
| 14 | The PR shows the screenshots (this branch only) | `gh pr view 154 --json body --jq .body \| grep -oE '^!\[[^]]*\]\(https://raw[^)]*png\)' \| grep -o 'https://raw[^)]*png' \| while read u; do curl -s -o /dev/null -w '%{http_code}\n' "$u"; done` | Prints `200` seven times | cli | pending |
| 15 | Alt+Down on a menu doesn't open it, and Space does | In the **List** card, focus the first row's **Room** menu with Tab. Press Alt+Down, then Space | Alt+Down moves the row down with the menu closed. Space then opens the menu | human | 👤 human |
| 16 | The look suits the owner | Look through the page at 1280 x 800, or at the screenshots in the PR | The owner approves it or lists changes. This doesn't block the merge | human | 👤 human |
| 17 | Scrolling over a focused number field doesn't change it | In the **List** card, click into the first row's **Minutes** field (`15`). With the pointer still over the field, scroll the wheel down three small steps | **Minutes** is still `15` and still has focus. The page doesn't scroll while the pointer is over the field | browser | pending |

### Verification run

- Skipped (cloud run: Verify runs only on the laptop)

The commands of rows 12 and 13 were run by hand while this summary was written, on the merged code, and printed what the table expects. The thorough review found that six of row 14's seven images show in the PR description. All three rows stay `pending`, because that wasn't a Verify run.

Row 13 no longer lists `docs/architecture.md`, because this PR now changes it on purpose (§2.4). The other expected values still fit: the preview page has 69 controls, 62 of them enabled, counted from its code.

**Thorough review on `cb18b34`:** the reviewer ran rows 1 to 13 and 17 on the merged code, the browser rows in headless Chromium, and all gave the expected result. Row 14 prints `200` six times, not seven, until the line in §5 item 6 is fixed by hand. The reviewer judged that this doesn't block the merge, because the issue's own criterion (screenshots of the parts for the owner) is met. Rows 15 and 16 are still for the human.

## 8. Recommendation

**Ready to merge?** Yes. The code is approved, the docs are done, and the thorough review checked the browser rows on the merged code (§7). The look (row 16) and the one screenshot line in the PR description (§5 item 6) don't block the merge.

**Suggested further changes?** None needed on this branch. The held Enter key (§4.2) and the cut-off outline (§4.10) are small fixes that could go in with T10. T10 also has to handle half-typed numbers (§4.1) and values missing from a menu (§4.9).

## Cloud handoff
Issue: #116
PR: #154
Branch: feat/issue-116-form-parts
Base: main
Plan: plan/issue-116-form-parts.md
Reviewed: cb18b342e73dec4962dd88ad9d5b72b304b4eadb
Needs Verify: none
