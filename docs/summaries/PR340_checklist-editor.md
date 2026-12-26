# PR #340: Checklist editor on the Hours page (issue #298, epic #121 T13)

## 1. Criticality
Criticality: med

- Technical risk: med. Two acceptance criteria are only fully checked in a real browser (last line), and it took three review rounds. Otherwise the change is isolated and well tested: one new card, using routes that already exist. If it were wrong, a checklist item could be lost, doubled or out of order, which the owner would see and could retype. Reverting the PR takes the card away and leaves the stored items intact.
- Design decisions: med. The owner gets a new control on the Hours page (§3.1) that saves each item separately (§3.2). It changes no figure and nothing about how the timer runs yet.
- Considered higher: high on both axes. Technical: the owner's real items can be stored from the app for the first time, but they are short lines of text in a format an earlier task settled, and they are cheap to retype. Design: a checklist before each work block is a real concept, but it first works end to end when the dialog that shows it is built (#295), not here.
- Criteria resting only on testing-table rows: 5 (focus stays on a moved item in a real browser), and 16, 17 and 18 (it works at 800 x 600)

## 2. What was built

### 2.1 A place to write the checklist

The timer is meant to show a short checklist before a work block, such as "phone in the other room". The items could already be stored, but no screen could write them. A card at the bottom of the Hours page now does (`frontend/src/timer/ChecklistEditor.tsx`). With no items, it says that the timer then starts without a checklist. No item is supplied by default.

Everything works from the keyboard:

- **Add:** type and press Enter. The field empties and is ready for the next item.
- **Change:** each item is a text field. Enter saves and Esc goes back to the stored text.
- **Move:** Alt+Up and Alt+Down move the item, and focus goes with it.
- **Remove:** Tab to `remove` and press Enter. Focus goes to a neighbouring item, or to the add field when none is left.

### 2.2 When something goes wrong

Empty text and text over 200 characters are explained under the field, and nothing is sent. If a save fails, the typed text stays and the card says so. If a move is refused, for example because another window added an item, the card loads the stored order, shows it and says so. A list that can't load has a `try again` button.

The command line covers the bottom of every screen, so the card scrolls the add field into view after each add, and an error message at a field when it appears. It doesn't scroll if the owner has moved on to something else in the meantime. Two lines aren't covered by this (§4.2).

### 2.3 Compared with the plan

Built as planned. A later review round found that the add field and error messages could be hidden behind the command line, so they are now scrolled into view while focus is still there. While it was being built, PR #216 merged a shared keyboard grid and a shared status message. The card uses neither, and the plan records why (§4.1).

## 3. Design decisions

### 3.1 The checklist is managed on the Hours page

- **Component:** the Hours section. The card itself is used only now and then.
- **Before:** no screen could write the checklist.
- **After:** the owner keeps it below the hours. Starting the timer doesn't show it until #295 is built.
- **Chosen by:** the issue and the epic's scope.

### 3.2 Each item saves on its own, and an unfinished edit waits

- **Component:** the same card.
- **Experience:** there is no save button for the whole list. An edit left without Enter stays in its field with "Not saved. Enter saves, Esc cancels." under it, though that line can be out of sight (§4.2). The edit is lost if the owner leaves the page.
- **Alternatives:** saving on leaving the field, which nobody asked for, or dropping the text silently.
- **Chosen by:** the issue for Enter and Esc; the planner (`ASSUMED:`) for the waiting edit.

### 3.3 Removing asks for no confirmation

- **Experience:** one press removes the item, and there is no undo. It has to be typed again.
- **Alternative:** a confirmation each time, which is slower.
- **Chosen by:** the planner (`ASSUMED:`), following the rule for list rows in `docs/design.md`.

### 3.4 Every row also has buttons

- **Experience:** `up`, `down` and `remove` on each row and `add` below serve the mouse. They also add Tab stops between items.
- **Chosen by:** the planner (`ASSUMED:`), following `docs/design.md`.

## 4. Technical notes

### 4.1 Choices

- **Its own small editor, not the shared `ListEditor`** (`ASSUMED:`). The shared one has no add field, announces no move and expects every change to apply at once, before the server has answered. The keys and the row layout are the same, so the owner won't notice a difference.
- **Changes are sent one at a time, in the order they were made.** A move shows at once, and its request uses the order on screen at the moment it is sent. Without this, quick moves could overtake each other and the stored order would differ from what the owner saw.
- **The shared row grid and status message aren't used** (`ASSUMED:`). The grid takes over the arrow keys, which doesn't suit text fields. The status message is visible, while a move only needs announcing to a screen reader.
- **The list loads once, when the page opens** (`ASSUMED:`). A change made in another window shows only after opening the page again, or after a refused move.
- **Item text is private.** It is sent only in request bodies, and a test checks that it never reaches a web address or the console.
- No new dependency, migration, setting or route.

### 4.2 Risks and gotchas

The reviewers found the first four and didn't require a fix. All are in `docs/TODO.md`.

- **Misleading advice for an item that is already gone.** If another window removed it, saving an edit says "Press Enter to try again", which can't succeed. Removing the row works.
- **A possible duplicate.** If a new item is stored but the answer is lost, the card says it couldn't save, and Enter adds it again. The owner would see two after opening the page again, and can remove one.
- **Unsaved edits are lost on leaving the page**, without a warning.
- **The message for a refused move can be off screen.** It shows below the last row, so with a long list the owner sees the item go back but not why.
- **The "Not saved" line can be behind the command line.** Found while writing this summary: at 1280 x 800, after tabbing to the third of three items and typing, the line is hidden until the owner scrolls. An edit could then be left unsaved without the owner noticing. The fix in the last revision covers errors but not this line.
- **The move announcement hasn't been tried with a real screen reader.** The tests check only that its text appears in one place.

## 5. Check before merging

- **The look has no approved design**, so the owner settles it: row 24, and the screenshots in `plan/issue-298-checklist-editor-screenshots/`.
- **The planner choices the owner will notice:** §3.2, §3.3 and §3.4.
- **Verify was skipped**, so the results in §7 are pending. Reviewers did check some of it in headless Chromium: focus stays on a moved item (row 5), and at 800 x 600 the add field, the messages and the Tab order stay visible (rows 16 to 18). The thorough review repeated these checks on the revised code at 800 x 600 and 1280 x 800, except the message for a failed removal (row 18d), and they passed.
- **Decide whether the hidden "Not saved" line (§4.2, row 22) should be fixed first.** It breaks no acceptance criterion, but it weakens the choice in §3.2.
- **The screenshots aren't shown in the PR description**, because this cloud session can't save image links there. It links to their folder instead.
- **PR #333 (days off) is merged into this branch.** The conflicts in `Hours.tsx` and in row 9 of `docs/manual-tests/hours-section.md` are resolved with both cards kept, and `DaysOff.test.tsx` leaves the checklist card out. The days off card now sits above the checklist. The browser checks and `hours-1280x800.png` are from before that merge. PR #333 also left a note in `docs/TODO.md` asking this task about the shared status message; §4.1 answers it for this card.

## 6. Docs updated

- `docs/manual-tests/checklist-editor.md`: new page with the table in §7 and its setup.
- `docs/manual-tests/hours-section.md`: row 9 now expects the card's own message when nothing loads.
- `docs/manual-tests/presession-checklist-routes.md`: a screen now uses the routes.
- `docs/architecture.md`: where the editor and its calls are.
- `docs/conventions/frontend.md`: why it isn't a `ListEditor`, the ordering rule to keep, and scrolling messages clear of the command line.
- `docs/design.md`: how a list that saves row by row looks and behaves, marked as unconfirmed.
- `docs/TODO.md`: the owner's review, the gaps in §4.2, the focus test gap and the two list editors.

## 7. Manual testing for this branch

The setup is in `docs/manual-tests/checklist-editor.md`: run its block first. `ENV` stands for `. "$TEMP/miles-pr340/env.sh"`. "Reseed" means running `ENV; seed Water Desk Phone`, then reloading `/hours`.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Items show in order, and several can be added in a row | Reseed. Click into `Add an item`, type `Lamp`, press Enter, type `Notes`, press Enter. Then run `ENV; list` | The fields read `Water`, `Desk`, `Phone`, `Lamp`, `Notes`. After each Enter the add field is empty and still has focus. `stored: Water,Desk,Phone,Lamp,Notes` | browser | pending |
| 2 | With no items, a line says what that means | Run `ENV; seed`, then reload `/hours` | `No items yet. The timer starts without a checklist.` above the add field | browser | pending |
| 3 | Enter saves an edit in place | Reseed. Click at the end of `Desk`, type ` clear`. Look, then press Enter and run `ENV; list` | While typing: `Not saved. Enter saves, Esc cancels.` under the field. After Enter the line is gone, the field keeps focus and `stored: Water,Desk clear,Phone` | browser | pending |
| 4 | Esc cancels an edit | Reseed. Click at the end of `Desk`, type ` clear`, press Esc and run `ENV; list` | The field reads `Desk` again, with no `Not saved` line. `stored: Water,Desk,Phone` | browser | pending |
| 5 | Alt+Down and Alt+Up move the item, and focus stays on it | Reseed. Click into `Water` and press Alt+Down. Run in the page: `document.activeElement.value`. Then press Alt+Up and run it again | After Alt+Down: `Desk`, `Water`, `Phone`. After Alt+Up: `Water`, `Desk`, `Phone`. Both times the script gives `Water` | browser | pending |
| 6 | At either end nothing happens | Reseed. Click into `Water` and press Alt+Up, then click into `Phone` and press Alt+Down. Run `ENV; list` | The order doesn't change, no message shows, and the browser doesn't leave the page. The first `up` and the last `down` look muted. `stored: Water,Desk,Phone` | browser | pending |
| 7 | Quick repeated moves end as shown | Reseed. Click into `Water` and press Alt+Down twice, Alt+Up once and Alt+Down once, as fast as you can. Wait a second and run `ENV; list` | The page shows `Desk`, `Phone`, `Water`, and `stored: Desk,Phone,Water` | browser | pending |
| 8 | Removing from the keyboard moves focus to a neighbour, and at the end to the add field | Reseed. Click into `Desk`, press Tab until its `remove` button has focus, and press Enter. Run in the page: `document.activeElement.value`. Remove the other two the same way, then run `document.activeElement.labels[0].textContent` | No confirmation is asked. The first script gives `Phone`. After the last removal the second gives `Add an item`, and the line from row 2 shows | browser | pending |
| 9 | Empty and too long text are explained at the add field, and nothing is sent | Reseed. In `Add an item`, press Enter. Then paste 201 letters (run `copy('x'.repeat(201))` in DevTools) and press Enter. Run `ENV; list` | First `The item is empty.`, then `The item is longer than 200 characters.`, in orange under the field, which keeps the text. `stored: Water,Desk,Phone` | browser | pending |
| 10 | The same at an existing item | Reseed. Clear `Desk` and press Enter. Paste 201 letters into it and press Enter. Run `ENV; list` | The same two messages, under that field. `stored: Water,Desk,Phone` | browser | pending |
| 11 | A failed save keeps the text | Reseed. Run `ENV; down`. Type `Lamp` in `Add an item` and press Enter. Add ` clear` to `Desk` and press Enter. Then run `ENV; up` and press Enter in both fields again. Run `ENV; list` | While down, both fields keep their text and show `Couldn't save. Your text is still here. Press Enter to try again.` in orange. Afterwards both messages go and `stored: Water,Desk clear,Phone,Lamp` | browser | pending |
| 12 | A refused move shows the stored order | Reseed. Without reloading, run `ENV; add Lamp`. Click into `Water` and press Alt+Down | The list becomes `Water`, `Desk`, `Phone`, `Lamp`, with `Couldn't save the new order. The stored order is shown.` in orange. The next move that works clears the line | browser | pending |
| 13 | A failed removal keeps the item | Reseed. Run `ENV; down`, then click `remove` beside `Desk`. Afterwards run `ENV; up` | `Desk` stays, with `Couldn't remove this item. Try again.` in orange under it | browser | pending |
| 14 | A list that can't load says so and can be tried again | Run `ENV; down` and reload `/hours`. Then run `ENV; up` and click `try again` | First `Couldn't load the checklist.` and a `try again` button, with no fields. Afterwards the items show | browser | pending |
| 15 | Controls have names, and a move is announced in one place | Reseed. Click into `Water`, press Alt+Down and run in the page: `const c = document.querySelector('.checklist'); [[...c.querySelectorAll('input')].map(i => i.labels[0].textContent), [...c.querySelectorAll('ol button')].slice(0, 3).map(b => b.ariaLabel), [...c.querySelectorAll('[role=status],[role=alert]')].map(e => e.textContent).filter(Boolean)]` | `[["Item 1","Item 2","Item 3","Add an item"],["Move item 1 up","Move item 1 down","Remove item 1"],["Moved \"Water\" to position 2 of 3."]]` | browser | pending |
| 16 | It works at 800 x 600 | Reseed. Set the window to 800 x 600 and open `/hours`. Press Tab from the first item to the `add` button. Then run in the page: `document.documentElement.scrollWidth <= innerWidth` | Each control scrolls into view when it gets focus, and none is cut off at the side. The script gives `true` | browser | pending |
| 17 | The add field stays in view after each add | Reseed. Set the window to 800 x 600 and open `/hours`. Click into `Add an item`, type `Lamp` and press Enter, then `Notes` and Enter, then `Socks` and Enter. After each Enter, don't scroll, and run in the page: `[document.activeElement, document.getElementById(document.activeElement.getAttribute('aria-describedby'))].map(e => e.getBoundingClientRect().bottom <= document.querySelector('.command-dock').getBoundingClientRect().top + 1)`. Repeat at 1280 x 800 | Each time the whole add field shows above the command line, empty and with focus. The script gives `[true, true]` each time | browser | pending |
| 18 | Error messages at a field stay in view | At 800 x 600, without scrolling by hand: (a) reseed, click into `Add an item` and press Enter. (b) Reseed, press Tab until `Phone` has focus, clear it and press Enter. (c) Reseed, run `ENV; down`, wait 3 seconds, type `Lamp` in `Add an item` and press Enter, then run `ENV; up`. (d) Reseed, press Tab until the `remove` button beside `Phone` has focus, run `ENV; down`, wait 3 seconds, press Enter, then run `ENV; up`. After (a), (b) and (c) run the script from row 17. Repeat at 1280 x 800 | The whole message shows above the command line each time: (a) and (b) `The item is empty.`, (c) `Couldn't save. Your text is still here. Press Enter to try again.`, (d) `Couldn't remove this item. Try again.` The script gives `[true, true]` | browser | pending |
| 19 | Known limit: an unsaved edit is lost on leaving | Reseed. Add ` clear` to `Desk`, don't press Enter, click `home` in the navigation and press Alt+H | The field reads `Desk`, with no warning on leaving | browser | pending |
| 20 | Known limit: editing an item that was removed elsewhere | Reseed. Without reloading, run `ENV; remove_first`. Add ` full` to `Water` and press Enter, twice. Then click its `remove` button | `Couldn't save. Your text is still here. Press Enter to try again.` both times, though it can't succeed. `remove` takes the row away | browser | pending |
| 21 | Known limit: the message for a refused move can be off screen | Run `ENV; seed A B C D E F G H I J K L`, set the window to 800 x 600 and reload `/hours`. Without reloading again, run `ENV; add Lamp`. Click into `A` and press Alt+Down | `A` goes back to the top. `Couldn't save the new order. The stored order is shown.` is below the last item, `Lamp`, and shows only after scrolling down | browser | pending |
| 22 | Known limit: the "Not saved" line can be behind the command line | Reseed. Set the window to 1280 x 800, reload `/hours`, press Tab until `Phone` has focus and type `x` | The field reads `x`. `Not saved. Enter saves, Esc cancels.` is under it, but shows only after scrolling down | browser | pending |
| 23 | A real screen reader reads a move once | With a screen reader on, reseed, click into `Water` and press Alt+Down | `Moved "Water" to position 2 of 3.` is read once | human | 👤 human |
| 24 | The look | Reseed, then open `/hours` at 1280 x 800 and at 800 x 600 | The owner is happy with the card, the spacing and the messages | human | 👤 human |

### Verification run

- Skipped (--skip-verify)

## 8. Ready to merge?

Yes. The thorough review checked rows 5, 16, 17 and 18 on the revised code in headless Chromium, except row 18d, which the automated tests cover. No acceptance criterion needs a further change. Suggested, now or later: scroll the "Not saved" line into view as the errors are, which is small, then correct the message for an item that is already gone (§4.2).

## Cloud handoff
Issue: #298
PR: #340
Branch: feat/issue-298-checklist-editor
Base: main
Plan: plan/issue-298-checklist-editor.md
Reviewed: 6c1699e7e03c0b453e59440787c051cab0113169
Needs Verify: none
