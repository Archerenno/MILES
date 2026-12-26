# PR #348: date field, dialog and the app-wide error message

Issue #196, part of epic #6. Plan: `plan/issue-196-date-field-dialog.md`.

## 1. Criticality
Criticality: med

- Technical risk: med. The shell, which every screen sits in, now has an error boundary around the section, and two shared parts are added that later Tasks screens will build on. If the boundary were wrong, a section could stay on "Something went wrong" after moving away from it. If the dialog were wrong, a confirmation could lose the keyboard focus. The 44px and 15px criterion has no automated test. No stored data, backend code, dependency or outside service is touched, so reverting the PR would put everything right.
- Design decisions: low. The only change users can meet today is the message in place of a blank window when a section fails (§3.1). The dialog and the date field aren't on any screen yet (§3.2, §3.3).
- Considered higher: high, because the shell is core. It didn't apply: nothing would remain broken after a revert, and how MILES works doesn't change.
- Criteria resting only on testing-table rows: 1, 8, 9 (controls at least 44px high, text at least 15px)

## 2. What was built

### 2.1 A section that fails no longer blanks the window
If a section got data it couldn't draw, React removed the whole app, navigation included. Calendar, Hours and the timer line already guarded against that with a small component, `ErrorBoundary`. The shell (`frontend/src/shell/Shell.tsx`) now puts it around every section. The owner sees a card with "Something went wrong" and a "Reload the page" link, while the navigation, the command line and the timer line keep working. Opening another section clears the message, and coming back tries the failed one again.

### 2.2 A shared dialog
The coming Tasks screens need confirmations and small forms on top of the page. `Dialog` (`frontend/src/ui/Dialog.tsx`) is the browser's own modal dialog with the parts that are easy to get wrong done once: `Esc` closes it, focus goes back to where it was however it closes, `Tab` goes round inside it, and plain keys don't trigger anything on the page behind. The screen that opens it chooses where focus starts, so a confirmation can open on "cancel".

### 2.3 A date field
Due dates need an input. `DateField` (`frontend/src/forms/fields.tsx`) is the browser's date input with the same label, error line and look as the other form fields. It hands over the date as text such as `2031-12-31`, and never turns it into a JavaScript `Date`, which could move it to another day in some time zones. It is on the developer preview page for form parts.

### 2.4 Compared with the plan
Built as planned, with no divergence. The plan itself records one change of approach made while building: the first way of keeping `Tab` inside failed in Chromium (§4.1).

## 3. Design decisions

### 3.1 Every section fails on its own
- **Component:** the shell, which is core, but only its failure case.
- **Before and after:** a section that couldn't be drawn left an empty window, except Calendar and Hours. Now it shows a message and a way out, and the rest keeps working.
- **Who chose:** the issue. The planner assumed that the existing component is the one the issue meant, and that its link counts as the reload button. The alternative was a second component in `ui/`, which would have duplicated it.

### 3.2 Confirmations will open on "cancel"
- **Component:** the shared dialog, not used by a screen yet.
- **Before and after:** nothing changes today. Later, an accidental Enter on a confirmation will cancel instead of confirming.
- **Who chose:** the issue. Each screen has to pass its cancel button; the dialog doesn't enforce it.

### 3.3 Dates use the browser's own input
- **Component:** form parts, not used by a screen yet.
- **Before and after:** nothing changes today. Later, the order of day, month and year and the popup calendar will be the browser's, so they follow its language setting and not a MILES setting.
- **Who chose:** the issue. The width, at most 12rem like a number field, is the planner's assumption.

## 4. Technical notes

### 4.1 Tab uses an invisible stop at each end
A browser lets `Tab` leave a modal dialog for its own toolbar. Catching the key on the first or last control was tried and failed: a date input has several parts but counts as one control, so `Tab` left it part way through. Instead, an invisible stop at each end sends focus to the other end. If this went wrong, a keyboard user could end up outside the dialog. A screen reader may stop on these empty elements; nobody has listened to it.

### 4.2 The tests imitate the browser's dialog
The test environment has no modal dialog, so tests use the stand-in already used for the lapse log. It imitates `Esc` and the return of focus, so those two rest on the browser rows 5 to 7 for real behaviour.

### 4.3 A half-typed date looks empty
The browser reports an unfinished date as empty. A screen that saves it without checking could clear a due date. The frontend conventions tell later screens to check `validity.badInput` first.

### 4.4 When a failed section is tried again
Only when the path changes. Pressing the link of the section that is already open and failed does nothing; the reload link does. Recorded in `docs/TODO.md`.

### 4.5 Three dialogs keep their own code
The lapse log, the command palette and Chat's delete confirmation (`frontend/src/chat/DeleteDialog.tsx`, which arrived with `main`) don't use `Dialog`, because the issue didn't ask to move any. The delete confirmation already opens on "cancel", like §3.2, but nothing in its own code keeps `Tab` inside (§4.1). Recorded in `docs/TODO.md`.

## 5. Anything the human should check

1. The look of the date field, the dialog and the message. It is a proposal that the owner hasn't seen. Screenshots are in the PR.
2. The order of day, month and year in the owner's own window. The screenshots show the American order, because that is the language of the browser that took them.
3. Nothing more about the merge with `main` (1f53a9b). Only two docs files conflicted and both sides were kept. The PR reports `npm run check` passing on the combination: backend 4139 passed and 7 skipped, frontend 775 passed.

## 6. Docs updated

- `docs/architecture.md`: the shell now wraps every section, and the dialog is a shared part.
- `docs/conventions/frontend.md`: removed a reference to #116 as unfinished.
- `docs/TESTING_AND_EVALUATION.md` §61: the new control count and two date field rows.
- `docs/manual-tests/shared-ui-pieces.md`: rows for the dialog and the error message, with a script that shows the dialog. The row about section links now lists the messages of the cards that Hours gained on `main`.
- `docs/TODO.md`: four follow-ups under "Tasks (ML-05)".
- `docs/design.md` was updated by the build and needed nothing more.

## 7. Manual testing for this branch

Start the UI as in "Local verification setup" in `docs/TESTING_AND_EVALUATION.md`. No backend is needed. "The dialog setup" is the script in `docs/manual-tests/shared-ui-pieces.md`; reload the page before each row that uses it.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | §61 row 1: the preview's controls are at least 44px high with text at least 15px, now with the date fields | Open `/forms-preview.html` at 1280 x 800 and run in the page: `(()=>{const c=[...document.querySelectorAll('input:not([type=checkbox]),select,textarea,button,.checkbox')].map(e=>e.getBoundingClientRect().height);const f=[...document.querySelectorAll('body *')].filter(e=>!['SCRIPT','STYLE'].includes(e.tagName)).map(e=>parseFloat(getComputedStyle(e).fontSize));return JSON.stringify({controls:c.length,minHeight:Math.min(...c),minFont:Math.min(...f)})})()` | Returns `{"controls":73,"minHeight":44,"minFont":15}` | browser | pending |
| 2 | A date can be typed, and is kept as year, month, day | Open `/forms-preview.html`. In the **Date field** card, click the first part of the **Filled** field and type the digits of 31 December 2031 in the order the field shows (`12312031` for month, day, year). Run in the page: `document.querySelector('#date-field input').value` | The field shows 31 December 2031, and the script returns `2031-12-31` | browser | pending |
| 3 | A date field's error is tied to it, and the field is no wider than a number field | Open `/forms-preview.html` and run in the page: `(()=>{const i=document.querySelector('#date-field-error input');return i.getAttribute('aria-invalid')+' '+document.getElementById(i.getAttribute('aria-describedby')).textContent+' '+(i.getBoundingClientRect().width<=192)})()` | Returns `true Pick a date after 1 April. true` | browser | pending |
| 4 | The dialog opens on the control the caller chose | Do the dialog setup. Focus **Open it** and press Enter | A dialog headed `Delete this list?` opens over a dimmed page, and **Cancel** has the focus | browser | pending |
| 5 | `Tab` and `Shift+Tab` stay inside the dialog, and every part of the date field is reachable | Do the dialog setup. Focus **Open it**, press Enter, then press Tab seven times. Then press Shift+Tab seven times | Tab: four stops in the **Until** date field (its three parts and the calendar button), then **Delete**, **Cancel**, and the date field again. Shift+Tab gives the same stops backwards, ending on **Cancel**. Focus never reaches the page behind or the browser's toolbar | browser | pending |
| 6 | `Esc` closes the dialog and focus returns | Do the dialog setup. Focus **Open it**, press Enter, then Esc | The dialog is gone and **Open it** has the focus | browser | pending |
| 7 | Closing with a button returns focus too | Do the dialog setup. Focus **Open it**, press Enter, then Enter again on **Cancel** | The dialog is gone and **Open it** has the focus | browser | pending |
| 8 | The dialog's controls are at least 44px high with text at least 15px | Do the dialog setup and open the dialog. Run in the page: `JSON.stringify([...document.querySelectorAll('dialog input, dialog button')].map(e=>[e.getBoundingClientRect().height,parseFloat(getComputedStyle(e).fontSize)]))` | Returns `[[48,16],[52,16],[52,16]]` | browser | pending |
| 9 | A section that can't be shown gives a message, and the rest of the window stays | Open `/chat` at 800 x 600. Run in the page: `window.real = window.fetch; window.fetch = async () => new Response('null')`. Click `home`. Then run: `(()=>{const e=document.querySelector('main .reload-link');return e.getBoundingClientRect().height+' '+getComputedStyle(e).fontSize})()` | In place of Home: `Something went wrong`, `This page couldn't be shown.` and the link `Reload the page`. The navigation and the bottom line are still there. The script returns `44 16px` | browser | pending |
| 10 | The section links still work after a failure, and the failed section is tried again | Directly after the row above, without reloading, run `window.fetch = window.real` in the page. Move to `hours` with Tab and press Enter. Then click `home` | Hours opens with its heading (without a backend also `Couldn't load hours.`, `Couldn't load days off.` and `Couldn't load the checklist.`). Home then shows its card again, without `Something went wrong` | browser | pending |
| 11 | The reload link recovers the page | Do the row before last again, then click `Reload the page` | The page loads again and Home shows its card | browser | pending |
| 12 | The shared pieces pass their tests | `npm --prefix frontend run test -- src/ui; echo "exit $?"` | Every test in 4 files passes (86 at the time of writing) and the last line is `exit 0` | cli | pending |
| 13 | The look suits the owner, and the date order is the one the owner expects | Look at the **Date field** card on `/forms-preview.html` in the desktop window's browser engine (Edge on Windows), and at the screenshots in PR #348 | The owner approves the date field, the dialog and the message, or lists changes. The date shows in the order of the owner's own browser language | human | 👤 human |

### Verification run

- Skipped (--skip-verify (cloud run; the laptop can run Verify later))
- The Verify stage hasn't run, so the rows stay `pending`. While this summary was updated, a script ran rows 1 to 11 in headless Chromium on Linux against the UI dev server, without a backend, on the code merged with `main`. Row 12 was run in a shell. All gave the expected output. Row 10 was run before its text was corrected: the script showed the two extra messages that it now lists. Row 13 needs the owner.

## 8. Ready to merge? / Suggested further changes?

**Ready to merge**, once Verify or the thorough reviewer has confirmed rows 1, 8 and 9. They gave the expected output in the run described under §7, which wasn't a Verify run. No changes are needed on this branch. The follow-ups in §4.4 and §4.5 can wait.

## Cloud handoff
Issue: #196
PR: #348
Branch: feat/issue-196-date-field-dialog
Base: main
Plan: plan/issue-196-date-field-dialog.md
Reviewed: a1a326eda7033b431c873339d831bdd2f8ca2a07
Needs Verify: none
