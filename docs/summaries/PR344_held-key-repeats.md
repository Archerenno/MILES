# PR #344: a held key acts once

Issue #311. Plan: `plan/issue-311-held-key-repeats.md`. Approved in review round 3.

## 1. Criticality
Criticality: med

- Technical risk: med. One new shared piece now decides, in four places, whether a held key gets through, and it took three review rounds to get right. If it were wrong, a key held to type (such as Backspace) would stop repeating in the lapse dialog, the palette or the reason prompt's note, or a held Tab would get stuck. No stored data, money or privacy is involved, and reverting the PR would put things right.
- Design decisions: low. It restores what the owner already expects: one press does one thing (§3).
- Considered higher: high, on technical risk. It didn't apply, because nothing would remain wrong after a revert.
- Criteria resting only on testing-table rows: none

## 2. What was built

### 2.1 The problem
When a key is held down, the computer sends it again and again. If the first press opens something, the repeats land in what it opened. So holding Enter on "Log a lapse" could also press Save in the new dialog, holding `N` in the reason prompt typed "n"s into the note, and holding `Ctrl+K` could reach the browser's own shortcut.

### 2.2 The shared guard
The guard, `useHeldKeyGuard` in `frontend/src/ui/`, goes on whatever a key press opens. It ignores a repeat unless the key was first pressed in that same place. A key pressed elsewhere and still held therefore does nothing, while Backspace held in a text field keeps deleting. Two keys have their own rule:

- **Enter** never repeats, except in a multi-line text box, because a repeat would press or send again.
- **Tab** and **Shift+Tab** always repeat, because they only move focus. The first version blocked them, so a held Tab got stuck (review round 1).

The guard forgets the key when focus leaves, because the key may be released elsewhere. Without that, `N` held to return to a note ending in "n" still typed (review round 2).

### 2.3 Where it is used
- **Lapse log:** on the dialog, and on the "Log a lapse" button in place of that button's own check, so the Enter that saves doesn't open the dialog again.
- **Reason prompt:** on the note field.
- **Command palette and shortcut help:** on both dialogs, so letting Ctrl go before K doesn't type "k" into the search.

### 2.4 Held shortcuts
A held shortcut such as `Ctrl+K` or `Alt+H` runs once, and its repeats are now kept from the browser too, whether or not a dialog is open. Before, the shortcut listener in `Commands.tsx` gave up on a repeat before blocking it.

### 2.5 Compared with the plan
The first plan had neither the Tab rule nor the forgetting. Both came from review, and the plan was updated to match. There is no other divergence. For the focus timer's checklist dialog (#295), reuse takes one call and one spread on the dialog.

## 3. Design decisions
No conceptual change. The planner settled three details:

1. **A held Enter is ignored everywhere in a guarded place except a multi-line text box**, even if it was first pressed there (`ASSUMED:`).
2. **Two known held-Enter problems stay open**, on the list editor's remove button and on row grid buttons, because the issue names three places (`ASSUMED:`). Their `docs/TODO.md` entries now point at the guard.
3. **Repeats that arrive after a dialog closes aren't covered**, except on the "Log a lapse" button (`ASSUMED:`). See §4.1.

## 4. Technical notes

### 4.1 Known gaps
- **After a dialog closes.** Focus goes back to where it was, and a key still held can act there. A held Enter can press the command line and reopen the palette. A held Esc that closes the palette opened from the reason prompt's note can also dismiss the prompt, and the typed note is lost. Both existed before this PR.
- **Shift during a held letter.** The guard remembers one key, so pressing Shift partway through may stop the letter repeating until it is pressed again. This is new, but only in guarded places.

### 4.2 For developers
- The guard only cancels the browser's default. An element's own key handler still runs, so it must check for repeats itself.
- The test environment has no real key repeat. The tests send repeat events and act out what the browser would do. Nothing was tried in a real browser.

## 5. Anything the human should check
- Hold the keys in rows 1, 5 and 9 once on a real keyboard, because nothing has been tried in a real browser.

## 6. Docs updated
- `docs/architecture.md`: what the shortcut listener does with a held key.
- `docs/conventions/frontend.md`: when and how to use the guard.
- `docs/TODO.md`: three entries closed (in the code commits), two added for §4.1, and two now name the guard as the fix.
- `docs/TESTING_AND_EVALUATION.md`: how to hold a key, by hand and by script.
- `docs/manual-tests/activity-lapse-log.md`, `reason-prompt.md` and `command-palette.md`: the rows in §7.

## 7. Manual testing for this branch

Do the setup in the file each row names first. To hold a key, see "Local verification setup" in `docs/TESTING_AND_EVALUATION.md`.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Holding Enter on the button only opens the dialog | **Setup: `docs/manual-tests/activity-lapse-log.md`.** Open Home. Press Tab until `log a lapse` is outlined, then hold Enter. Read back | The dialog opens and stays open with nothing chosen. `Choose a cause.` doesn't show, and no entry is added | browser | pending |
| 2 | Holding the Enter that saves saves once and doesn't open the dialog again | **Setup: `docs/manual-tests/activity-lapse-log.md`.** Open the dialog, press `6`, then hold Enter. Read back | The dialog closes and stays closed, and `lapse logged` shows. Exactly one new entry, with `reason` `forgot_rule` | browser | pending |
| 3 | A key held to type in the dialog still repeats | **Setup: `docs/manual-tests/activity-lapse-log.md`.** Open the dialog, move to the note field, type `invented note`, then hold Backspace. Press Esc | Several letters are deleted, not just one | browser | pending |
| 4 | A held Tab moves past the button | **Setup: `docs/manual-tests/activity-lapse-log.md`.** Open Home and hold Tab until `log a lapse` has been outlined and left again. Then hold Shift+Tab until the same has happened going back | The outline moves on from `log a lapse` in both directions while the key stays down | browser | pending |
| 5 | Holding `N` opens an empty note | **Setup: `docs/manual-tests/reason-prompt.md`.** Run `ask(7)`, click an empty part of the page and hold `n`. Release it, then type `nn` | The **Note** field opens, has focus and is still empty when `n` is released. After typing it holds `nn` | browser | pending |
| 6 | Holding `N` to go back to the note adds nothing | **Setup: `docs/manual-tests/reason-prompt.md`.** Run `ask(7)`, click an empty part of the page, press `n`, type `plan`, click the option `no time`, then hold `n` | Focus returns to the **Note** field, which still holds `plan`. No reason request is sent | browser | pending |
| 7 | Holding Enter on "add a note" doesn't send | **Setup: `docs/manual-tests/reason-prompt.md`.** Run `ask(7)`, click the option `no time`, press Tab until "add a note" is outlined, then hold Enter | The **Note** field opens empty, the strip stays, and no reason request is sent | browser | pending |
| 8 | A key held to type in the note still repeats | **Setup: `docs/manual-tests/reason-prompt.md`.** Run `ask(7)`, click an empty part of the page, press `n`, then hold `x`. Then hold Backspace | Several `x`s appear, then several are deleted | browser | pending |
| 9 | Holding Ctrl+K opens one palette and stays out of the browser | **Setup: `docs/manual-tests/command-palette.md`.** Open `/` and run `addEventListener("keydown", (e) => setTimeout(() => console.log(e.key, e.repeat, e.defaultPrevented)))` in the console. Click an empty part of the page, then hold Ctrl+K | One palette opens, its field is empty and keeps focus, and the browser's own `Ctrl+K` doesn't happen. The console shows `k false true` once, then only `k true true` for K. Lines starting with `Control` don't matter | browser | pending |
| 10 | Letting Ctrl go before K types nothing | **Setup: `docs/manual-tests/command-palette.md`.** Open `/`, hold Ctrl+K, release only Ctrl, keep K down for two more seconds, then release it. Then type `cal` | The palette's field is empty until `cal` is typed, then holds `cal` | browser | pending |
| 11 | A held Alt shortcut runs once and stays out of the browser | **Setup: `docs/manual-tests/command-palette.md`.** Open `/` and run `addEventListener("keydown", (e) => setTimeout(() => console.log(e.key, e.repeat, e.defaultPrevented)))` in the console. Click an empty part of the page, hold Alt+H, release both, then go back once with the browser's Back button | Hours opens at `/hours`. Every console line for H ends in `true`. Going back once shows Home at `/` | browser | pending |
| 12 | The automated cases pass | From the worktree root: `npm --prefix frontend run test -- useHeldKeyGuard LapseLog ReasonPrompt Commands` | Exit code 0, and every test passes | cli | pending |

### Verification run
- Skipped (this is a cloud run (/autoship-cloud), Verify runs on the laptop)

## 8. Ready to merge?
Yes, once the rows in §7 have passed on the laptop. No further changes are suggested for this PR. The gaps in §4.1 can wait as follow-ups.

## Cloud handoff
Issue: #311
PR: #344
Branch: feat/issue-311-held-key-repeats
Base: main
Plan: plan/issue-311-held-key-repeats.md
Reviewed: cbe043989f4afbf65331bac90bb6099d6df2b528
Needs Verify: none
