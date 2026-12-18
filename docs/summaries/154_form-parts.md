# PR #154: Shared form parts

Issue #116 (epic #3, task T8). Plan: `plan/issue-116-form-parts.md`. Review history: the first review approved it and Verify passed. A deeper second review then declined it, because scrolling the wheel over a focused number field silently changed its value. The fix (`3f38bf0`) was approved.

## 1. Criticality
Criticality: med

- Technical risk: med. Every later Systems page and editor will be built from these parts, so a mistake here would repeat on all of them: focus could jump away while the owner is typing, a row could move in the wrong list, or a number could change unnoticed, as the second review found. That finding also means more than one review round was needed. Two acceptance criteria (control and text size, and the preview staying out of the build) have no automated test, and the tests can't prove that a real browser keeps focus when a row moves. Nothing is stored, sent or deleted, and no page uses the parts yet, so reverting the PR would put everything right.
- Design decisions: low. Nothing in the app changes for the owner today. The new look is a first draft of styling (§3).
- Considered higher: no
- Criteria resting only on testing-table rows: 1, 12, 13, 14 (sizes, preview and build, files left alone, screenshots in the PR). Rows 4, 5, 6 and 9 are also the only check that focus survives a move in a real browser, because the automated tests would pass without that code. Row 17 is the only check in a real browser that the wheel leaves a number alone; the automated test checks only that the browser is told not to change it.

## 2. What was built

### 2.1 Fields, errors and buttons

The app had nowhere to type anything: no text field, menu or styled button. The Systems section needs eleven editors, so this PR builds each control once, in `frontend/src/forms/`, for all of them to share.

There are five fields: one line of text, longer text, a number, a choice from a list, and a checkbox (`fields.tsx`). Each has a visible label and space for an error message. The error is orange, sits under its own field and is linked to it, so a screen reader can read it with the field. A separate error line covers problems with the whole form (`FormError.tsx`). The button has a main and an ordinary version, each in two sizes (`Button.tsx`).

Text fields ask the browser not to remember what was typed, because system and rule names are private.

### 2.2 Editing an ordered list without the mouse

Systems contain ordered lists, such as steps, and some contain lists inside lists. `ListEditor.tsx` shows the rows with **up**, **down** and **remove** buttons, and an **add** button below.

While typing in a row, Alt+Up and Alt+Down move that row, and the cursor stays in the same field, so typing can continue. In a nested list, only the innermost row moves, even when it's already at the top or bottom. After an add, the cursor is in the new row. After a removal, it's in the row that took the removed one's place, or on the add button if the last row was removed.

Removing asks for no confirmation, as the epic's scope decided.

### 2.3 A preview page for developers

No page uses the parts yet, so a development-only page shows all of them in every state with invented text. It made the screenshots, and it's where the look can be reworked. It isn't in the built app or its navigation.

### 2.4 Compared with the plan

Everything planned is built, except the documentation, which is drafted in §6. The differences are small:

- **Menu arrow:** drawn by the stylesheet, because the browser's own sat against the rounded edge.
- **List label:** 16px main text instead of 15px muted, because it looked the same as the field labels under it.
- **Add button:** 8px more space above it.
- **Moved rows scroll into view:** in a real browser, a moved row could keep the cursor but leave the screen.
- **Scrolling never changes a number:** browsers step a focused number field when the wheel turns over it. `NumberField` now stops that and keeps focus. The page doesn't scroll while the pointer is over the focused field. Added after the second review declined the PR (§4.8).
- **No custom class names:** pages can't restyle a field or button, so the look stays in one place.
- **Focused screenshots:** the preview takes `?focus=<id>` instead of a `#` address, because the browser clears focus when it jumps to one.

## 3. Design decisions

None that change how the product works. These planner assumptions (`ASSUMED:`) will shape how editing feels once a page uses the parts, and the owner can overturn any of them:

1. **The look is a first draft, built without a mockup.** Fields are 48px high with a darker fill and a thin outline. The owner sees it first in this PR's screenshots.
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
7. **Nothing new to install.** The keys work only inside a list row; no app-wide shortcut is registered.
8. **The wheel guard blocks more than the number change.** While a number field has focus and the pointer is over it, sideways scrolling and Ctrl+wheel zoom do nothing either. Moving the pointer off the field brings them back. Taking focus off the field instead was rejected, because the owner would lose their place while typing.
9. **A menu may show a choice the page doesn't hold.** If a select's value isn't among its options, for example because it refers to something archived, it probably shows the first option while the page keeps the old value. The owner would then see one thing and save another. This comes from reading the code and wasn't confirmed by running it. It matters to T10 (#118).
10. **A moved row can have its focus outline cut off.** When a move scrolls a row into view, the row sits flush with the edge of the screen, so part of the outline is hidden. A `scroll-margin` would fix it.

## 5. Anything the human should check

1. **The look.** The PR description has the screenshots. In `focus-field-error.png` the card's right edge is cut off, which is a fault in the capture, not the page. Merging doesn't settle the look; §6.2 keeps the review open.
2. **The field outline is faint.** By the plan's calculation it's about 2.7:1 against the card, under the usual 3:1. The label and darker fill also mark the field.
3. **Screen reader announcements.** The links between errors and fields are tested, but nobody has listened to them with a screen reader.
4. **Menus on screen.** That Alt+Down leaves the menu closed and Space opens it (row 15) couldn't be confirmed here, because a headless browser doesn't show the menu.

What has been checked, and on which commit:

- **`3f38bf0` (the code as it is now):** all 81 frontend tests pass, the build succeeds and both CI jobs passed.
- **`5b57b69` (before the wheel fix):** Verify passed the 14 `browser` and `cli` rows in §7 that existed then. Their results are still shown there. Verify has to run the table again on the new commit, including row 17, which has never been run.
- **Merged with `main`:** the second reviewer ran the tests on `370ba15` merged with `main` at `a7ea0a6`, and all passed. The wheel fix came later, so it hasn't been tested merged. The branch merges into `main` at `33d61b0` without conflicts, and no frontend file on `main` has changed since `a7ea0a6`.

## 6. Proposed doc changes

For Finish & Cleanup to apply. PRs #149 and #153 are now merged. These drafts were checked against `main` at `33d61b0` and still fit: `docs/design.md` hasn't changed there since this branch started. Merge `main` first, keep its text, and only change or add what's below.

### 6.1 `docs/design.md`

**Colour table.** Replace the two "(later)" rows:

> | `--color-outline` | `#62676b` | Outline of secondary buttons, field borders. Too faint to be the only sign of a control, so the label stays in main text, or above the field |
> | `--color-line` | `#3a3d40` | Dividers inside cards and between list rows, outlines of disabled controls, empty parts of meters |

In the paragraph above the table, keep "Add a token marked "later" when the first screen needs it" only if a row is still marked "later". After this change none is, so delete that sentence.

**"Parts for later screens", "Buttons" bullet.** Replace with:

> - **Buttons:** a 1px outline with no fill, 12px radius, 52px high, 16px lower-case JetBrains Mono. The main action has a highlight outline and text. Others have the outline colour and main text. Built as `Button` in `frontend/src/forms/`, which also has a small size (44px high, 15px text) for the buttons in list rows.

**New part, placed before "Don't":**

> ## Forms
>
> **First draft, built without a mockup. The owner hasn't seen it yet** (screenshots in PR #154).
>
> Use the parts in `frontend/src/forms/`, and don't style a control anywhere else. `npm run dev:ui` serves every part in every state at `http://localhost:5173/forms-preview.html`. A new kind of control is added there too, with invented text only.
>
> - **Labels:** muted Geist, 15px, 8px above the control.
> - **Text, number and select fields:** at least 48px high, filled with `--color-bg`, a 1px `--color-outline` border, 12px radius, 16px padding at the sides. The text is Geist 16px in the main colour, in the case it was typed. Placeholders are muted. A field fills its container up to 36rem, a number field up to 12rem.
> - **Number fields and the wheel:** scrolling never changes a number. While a number field has focus, the wheel does nothing over it, and it keeps focus.
> - **Text areas:** the same, with 12px padding above and below. Three rows by default, and only the height can be changed.
> - **Selects:** a small muted arrow drawn in CSS, 20px from the right edge. The control and its menu are the browser's own.
> - **Checkboxes:** the browser's own box, 20px, filled with highlight when ticked, in a row at least 44px high. The label is to its right in main text, 16px, and can be clicked.
> - **Focus:** the usual highlight outline. On fields and buttons it follows their 12px corners. On a checkbox it has the usual 2px corners.
> - **Field errors:** orange, Geist 15px, 8px below the control, whose border also turns orange. A checkbox's box doesn't change, and its error sits straight under its row.
> - **Form errors:** orange, Geist 16px, as a bulleted list when there are several.
> - **Disabled:** muted text and a `--color-line` border. An up or down button that can't move its row looks the same but keeps focus.
> - **Ordinary buttons on hover:** the outline takes the text colour.
> - **Lists:** the list's label is 16px main text, so it stands apart from the field labels. Rows have 16px above and below, with a `--color-line` divider between them. The fields are on the left, 16px apart. Small "up", "down" and "remove" buttons sit at the top right and wrap below the fields when the row is narrow. A small add button follows the last row. A nested list is inset by 24px, with no box.
> - **Reordering:** with the row's buttons, or Alt+Up and Alt+Down anywhere inside the row. No drag and drop.

### 6.2 `docs/TODO.md`

`main` has no "Systems framework (ML-02)" heading. Add it between "Data extraction (ML-03)" and "Chat core (ML-16)". If another PR has added it by then, append the entries there. The first five are the plan's; the rest come from the reviews and this summary.

> ## Systems framework (ML-02)
>
> - **Owner to review the form look.** It was built without a mockup. Screenshots are in PR #154. Changes go in `frontend/src/styles.css` and the "Forms" part of `docs/design.md`. (From PR #154.)
> - **The outline colour is faint as a field border.** By calculation it's about 3.0:1 against the field's fill and 2.7:1 against the card. The label and the darker fill also mark a field. Decide with the look whether fields need a lighter border. (From PR #154.)
> - **A moved row isn't announced.** Focus stays on the same control, so a screen reader says nothing after Alt+Up or Alt+Down. Add a status message if it's wanted. (From PR #154.)
> - **Alt+Up and Alt+Down are local to list rows.** When the action registry (#49) is built, check that they don't clash with a global shortcut, and list them in its help. (From PR #154.)
> - **Remove the "first draft" mark** from the "Forms" part of `docs/design.md` once the owner has approved the look. (From PR #154.)
> - **A half-typed number looks empty to the page.** `NumberField` gives `null` for text such as `-1.5e`, the same as for an empty field. The editors (#118) must not save that as empty; `validity.badInput` on the control tells the two apart. (From PR #154's review.)
> - **Holding Enter on the last row's remove button adds a blank row**, because focus goes to the add button and the key repeats. Ignoring repeated key presses on the list's buttons would fix it. (From PR #154's review.)
> - **Test gap: focus and scrolling after a row moves.** jsdom keeps focus when a row moves and has no scrolling, so no test fails if that code in `ListEditor.tsx` is removed. The manual rows in `docs/TESTING_AND_EVALUATION.md` cover it. (From PR #154's review.)
> - **A select whose `value` isn't in its `options` probably shows the first option while the page holds the old value**, for example a reference to something archived. Not confirmed by running it. The editors (#118) must handle it, or the owner could see one choice and save another. (From PR #154's review.)
> - **A moved row's focus outline can be clipped.** A row scrolled into view after a move sits flush with the edge of the screen. A `scroll-margin` in `frontend/src/styles.css` would fix it. (From PR #154's review.)
> - **The wheel guard on number fields also blocks sideways scrolling and Ctrl+wheel zoom** while the field has focus and the pointer is over it. Let those through in `NumberField` if it gets in the way. (From PR #154's review.)

### 6.3 `docs/TESTING_AND_EVALUATION.md`

Add a section "Manual Form Parts Testing (dev/test-only)" with the next free number (24 on `main` at `33d61b0`), plus its Contents entry. Include the setup and all rows from §7 except 13 and 14, which only make sense on this branch. No existing rows need replacing, and `Local verification setup` doesn't change.

### 6.4 Cleanup at merge

Delete **both** the plan and its screenshots folder. The merge skill's list of working files names only the plan and the summary, so the folder must be removed explicitly:

- `plan/issue-116-form-parts.md`
- `plan/issue-116-form-parts-screenshots/` (the whole folder, seven PNG files)
- `docs/summaries/154_form-parts.md`

The images in the PR description are linked to a fixed commit, so they should keep working.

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
| 1 | Controls are at least 44px high and text at least 15px | Open `/forms-preview.html` at 1280 x 800 and run in the page: `(()=>{const c=[...document.querySelectorAll('input:not([type=checkbox]),select,textarea,button,.checkbox')].map(e=>e.getBoundingClientRect().height);const f=[...document.querySelectorAll('body *')].filter(e=>!['SCRIPT','STYLE'].includes(e.tagName)).map(e=>parseFloat(getComputedStyle(e).fontSize));return JSON.stringify({controls:c.length,minHeight:Math.min(...c),minFont:Math.min(...f)})})()` | Returns `{"controls":69,"minHeight":44,"minFont":15}` | browser | ✅ auto: returned `{"controls":69,"minHeight":44,"minFont":15}` in an exact 1280 x 800 viewport (an iframe, because the Chrome window could not be resized), 0 console errors, gif 154-row1-sizes.gif |
| 2 | Tab reaches every control in order, with a visible outline | Press Tab from the top of the page to the last button | Focus goes through each card in turn, top to bottom, skipping disabled controls, and ends on `add area`. Each focused control has a green outline. On fields and buttons it has rounded corners | browser | ✅ auto: 62 Tab presses reached all 62 enabled controls in page order, none disabled, ending on `add area`; each had a solid green 2px outline, rounded on fields and buttons, 0 console errors, gif 154-row2-tab-order.gif |
| 3 | A field's error is tied to it | Run in the page: `(()=>{const i=document.querySelector('#text-field-error input');return i.getAttribute('aria-invalid')+' '+document.getElementById(i.getAttribute('aria-describedby')).textContent})()` | Returns `true Another household already has this name.` On the page that text is orange, under the field, and the field's border is orange | browser | ✅ auto: returned `true Another household already has this name.`; orange text under the field, orange border, 0 console errors, gif 154-row3-field-error.gif |
| 4 | Alt+Down moves the row while typing, and stops at the end | In the **List** card, click at the end of the text in the first **Name** field. Press Alt+Down twice, type `X`, then press Alt+Down again | The names read `Dust the shelves`, `Sort the tools`, `Sweep the floorX`. The cursor is still in that field and the field is on screen. The last Alt+Down changes nothing | browser | ✅ auto: names read as expected; cursor after the X in `Sweep the floorX`, field on screen; last Alt+Down changed nothing, 0 console errors, gif 154-row4-alt-down.gif |
| 5 | Alt+Up moves it back | Directly after row 4, without reloading, press Alt+Up | The names read `Dust the shelves`, `Sweep the floorX`, `Sort the tools`. The cursor is still in `Sweep the floorX` | browser | ✅ auto: `Sweep the floorX` moved to second with the cursor still in it, 0 console errors, gif 154-row5-alt-up.gif |
| 6 | The move buttons keep focus and stop at the end | In the **List** card, focus the first row's `down` button and press Enter three times | The names read `Dust the shelves`, `Sort the tools`, `Sweep the floor`. Focus is still on the `down` button of `Sweep the floor`, now greyed out. The third press changes nothing | browser | ✅ auto: order as expected; focus stayed on the `down` button of `Sweep the floor`, greyed out; third press changed nothing, 0 console errors, gif 154-row6-down-button.gif |
| 7 | Alt+Down on a number moves the row and leaves the number alone | In the **List** card, click into the first row's **Minutes** field (`15`) and press Alt+Down | `Sweep the floor` is now the second row and its **Minutes** is still `15`, with focus | browser | ✅ auto: `Sweep the floor` is second, Minutes still `15` and focused, 0 console errors, gif 154-row7-number.gif |
| 8 | Removing a row moves focus to the next row, or to the add button | In the **List** card, focus the second row's `remove` button and press Enter once. Note the focus. Then focus the second row's `remove` button again and press Enter once | First: `Dust the shelves` is gone and the cursor is in the **Name** field of `Sort the tools`. Then: only `Sweep the floor` is left and focus is on `add step` | browser | ✅ auto: first removal put the cursor in the Name field of `Sort the tools`; second left only `Sweep the floor` with focus on `add step`, 0 console errors, gif 154-row8-remove.gif |
| 9 | In a nested list, only the inner row moves | In the **Nested list** card, click into the **Job name** field `Kitchen` and press Alt+Down twice. Then click into the **Area name** field `Ground floor` and press Alt+Down once | After the first part: `Hallway` is above `Kitchen`, and `Ground floor` is still above `Outside`. The second press changed nothing. After the second part: `Outside` with `Garden shed` is first, then `Ground floor` with `Hallway` and `Kitchen`, and the cursor is still in `Ground floor` | browser | ✅ auto: only the inner row moved and the second press changed nothing; then `Outside` with `Garden shed` was first and the cursor stayed in `Ground floor`, 0 console errors, gif 154-row9-nested.gif |
| 10 | Adding a row puts the cursor in it | In the **Empty list** card, focus `add step` and press Enter once | A row appears with an empty **Name**, **Room** set to `Kitchen` and an empty **Minutes**. The cursor is in **Name** | browser | ✅ auto: row added with empty Name, Room `Kitchen`, empty Minutes; cursor in Name, 0 console errors, gif 154-row10-add.gif |
| 11 | Nothing overflows at the window's smallest size | Set the page to 800 x 600 and run: `document.documentElement.scrollWidth <= document.documentElement.clientWidth` | Returns `true` | browser | ✅ auto: returned `true` in an exact 800 x 600 viewport (an iframe, as in row 1), 0 console errors, gif 154-row11-no-overflow.gif |
| 12 | The preview isn't in the built app | `npm run build >/dev/null 2>&1; echo "exit=$?"; ls frontend/dist; grep -rl "Sample household" frontend/dist \| wc -l` | Prints `exit=0`, then `assets` and `index.html`, then `0` | cli | ✅ auto: printed `exit=0`, `assets`, `index.html`, `0` |
| 13 | Dependencies and the files other tasks own are unchanged (this branch only) | `git fetch -q origin; git diff --exit-code --stat origin/main...HEAD -- frontend/package.json frontend/package-lock.json README.md docs/architecture.md frontend/src/api frontend/src/sections frontend/src/shell frontend/src/App.tsx; echo "exit=$?"` | Prints only `exit=0` | cli | ✅ auto: printed only `exit=0` |
| 14 | The PR shows the screenshots (this branch only) | `gh pr view 154 --json body --jq .body \| grep -o 'https://raw[^)]*png' \| while read u; do curl -s -o /dev/null -w '%{http_code}\n' "$u"; done` | Prints `200` seven times | cli | ✅ auto: printed `200` seven times |
| 15 | Alt+Down on a menu doesn't open it, and Space does | In the **List** card, focus the first row's **Room** menu with Tab. Press Alt+Down, then Space | Alt+Down moves the row down with the menu closed. Space then opens the menu | human | 👤 human |
| 16 | The look suits the owner | Look through the page at 1280 x 800, or at the screenshots in the PR | The owner approves it or lists changes. This doesn't block the merge | human | 👤 human |
| 17 | Scrolling over a focused number field doesn't change it | In the **List** card, click into the first row's **Minutes** field (`15`). With the pointer still over the field, scroll the wheel down three small steps | **Minutes** is still `15` and still has focus. The page doesn't scroll while the pointer is over the field | browser | ✅ auto: after three real wheel steps down, Minutes still `15` and focused, page did not scroll; the same wheel input changed a plain number field from 15 to 14, 0 console errors, gif 154-row17-wheel.gif |

### Verification run

- Commit: 2ffbd4e · Date: 2026-12-18 · Result: PASS
- ✅ 15 · ❌ 0 · 👤 2 (of which 0 were automatable rows that could not run)
- Every `browser` and `cli` row was run again on this commit, which includes the wheel fix (`3f38bf0`). Row 17 ran for the first time, with real wheel input from the browser, not a scripted event.
- Rows 1 and 11 ran in an iframe of the stated size, because Chrome kept its window at 1536 x 825.

## 8. Recommendation

**Ready to merge?** Yes, once Verify has passed the `browser` and `cli` rows in §7 on the new commit, row 17 included, and the doc changes in §6 are applied. Remember the screenshots folder (§6.4).

**Suggested further changes?** None needed on this branch. The held Enter key (§4.2) and the cut-off outline (§4.10) are small fixes that could go in with T10. T10 also has to handle half-typed numbers (§4.1) and values missing from a menu (§4.9).
