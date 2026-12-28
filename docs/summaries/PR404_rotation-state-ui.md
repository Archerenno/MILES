# PR #404: rotation next item, advance and skip in the UI

Issue #119, epic #3. Plan: `plan/issue-119-rotation-state-ui.md`. Approved in one review round in each of two cycles, with no declined rounds. The second cycle only merged `main` in, so that the reviewed commit is the current one. No feature code changed.

## 1. Criticality
Criticality: high
Rated: 62b59137644699a168d63717af46dbcc6de09b08

- Technical risk: med. The change spans both Systems pages and adds a part that later kinds will reuse. If it were wrong, a rotation could show the wrong next item or take a turn twice. It adds no migration, stored format, dependency or outside call. Reverting the PR restores the old pages. A turn wrongly taken before that would stay, but the owner can correct it with `skip`.
- Design decisions: high. A rotation, the first building block of the systems framework, works end to end in the app for the first time (§3.1). Until now the owner could define one but not use it.
- Considered higher: high on the technical axis. It doesn't apply because nothing deletes, migrates or exposes data, and a wrong turn is easily corrected.
- Criteria resting only on testing-table rows: none

### 1.1 Formal review checklist
- Confirm that this is how a rotation should work day to day (§1.2, §3.1).
- Decide whether a held turn is right: the same later item can be done repeatedly while an unavailable one keeps its turn (§3.2). Run rows 5 and 6.
- Confirm that the system page may leave out who holds the turn (§3.3).
- Check the one-at-a-time and refusal handling in `frontend/src/sections/systems/stateActions.tsx`. Run rows 3 and 8.
- Judge the look and wording. Run row 12.

### 1.2 How it works now
A rotation shares out turns fairly without the owner remembering whose turn it is. The owner lists the items in order and marks any that are unavailable. MILES remembers which item has the turn.

1. The system's page shows the next available item.
2. When it's done, the owner presses `advance`. The turn moves to the following item, and returns to the first after the last.
3. If the item whose turn it is is unavailable, it keeps its turn. `advance` then does the next available item and can do that same item again.
4. `skip` takes the turn away from the item that holds it, without marking anything as done.

Fixed rules decide all of this, not AI. The owner starts every step: MILES doesn't yet move a rotation by itself, remind about it or record turns in the activity history.

What could be adjusted: whether an unavailable item keeps its turn, what the system page shows, and whether advancing deserves a shortcut from anywhere.

## 2. What was built

### 2.1 Using a rotation from its system's page
The page listed rotations but not whose turn it was, and the actions could only be reached through the API. Each rotation now shows `Next` with `advance` and `skip` beside it. One Enter on the focused button takes a turn. Focus stays there, and the status line says what happened, for example `Sample chores: Item C is done. The rotation wrapped round.` The panel is in `editors/rotationPanel.tsx`.

### 2.2 The rotation's own page
When an item is unavailable, "next" and "whose turn it is" differ. This page therefore shows both, as `Cursor` and `Next`, with the same actions. The panel is separate from the edit form, so taking a turn leaves unsaved edits alone. An archived rotation, or one in an archived system, shows its values without the actions.

### 2.3 When the page is out of date or nothing can be done
A turn could be taken in another tab. MILES then refuses the press, loads the current value and says nothing was done. It never repeats the press, because the owner may no longer want it. An empty rotation, or one with nothing available, gives a plain sentence.

### 2.4 A place for later kinds
Mode, ledger and streak will also have a current value and actions. Each can add its own panel, while `stateActions.tsx` supplies the shared handling of sending, refusals and repeated presses.

### 2.5 Compared with the plan
Built as planned, with no material divergence. The plan named one file with the wrong extension; that is corrected.

## 3. Design decisions

### 3.1 A rotation can be used, not only defined
Rotations are the first of the framework's building blocks, so this touches the core of how MILES holds the owner's systems. Before, the owner could only list items. Now MILES says what is next and moves the turn on. The issue chose this. It sets the design rating.

### 3.2 An unavailable item keeps its turn, and the owner now sees it
The rule came with the backend actions and was chosen by the epic scope, which marked it for the owner's review. With `Item B` unavailable, repeated presses do `Item C` each time until `Item B` is skipped or available again. The message says `Item B keeps its turn.` The alternative is to pass over it for good.

### 3.3 The system page shows only the next item
The planner assumed this, because the issue asks for the next item there. While a turn is held, only the message after a press or the rotation's own page says who holds it. The alternative was to show both everywhere.

### 3.4 Smaller choices by the planner
- Messages name the rotation, because one system can hold several with the same buttons.
- Every refusal because of stored data loads the page again, not only "changed elsewhere", because each can mean the page is old.
- "One key press" means Enter or Space on the focused button. The issue's constraints rule out a global shortcut.

## 4. Technical notes

1. **Double turns.** A second press before the answer is ignored, and a held key counts once. If this failed, one press could use up two turns. Tests cover both.
2. **Lost answers.** If a turn is stored but its answer is lost, the owner is told it may not have been saved. Pressing again is refused as out of date rather than taking a second turn.
3. **Known limitation: archived primitives shown.** With "Show archived primitives" ticked, `Next` can show the old item for a moment after a press. A second press then gets a false "changed elsewhere". Nothing stored is wrong. The fix is in `docs/TODO.md`.
4. **Known limitation: late answers.** If a save's answer arrives after a later turn's answer, the rotation's page shows the old state until the next press, which is safely refused. The reload after a refused press can likewise briefly show an older copy if a save's answer lands first. The version checks stop any wrong write. Both are in `docs/TODO.md`.
5. **Test data.** The invented answers used by the frontend tests are checked against the real backend rules, so they can't drift apart.

## 5. Before deciding to merge

1. The live Verify stage was skipped. The PR description says its author ran rows 1 to 11 with Playwright. Row 8's expected text was corrected after that, and the corrected row hasn't been run again here.
2. `npm run check` did not pass in the cloud session. Two calendar tests fail there, and they fail identically on unmodified `main` (7a160c7), because the session's proxy refuses `caldav.icloud.com`. The other 5026 backend tests passed and 7 were skipped. Lint, typecheck, all 1255 frontend tests and the build passed, and the PR's CI checks passed on the rated commit.
3. The screenshot links in the PR description show as code text. Open the images in the PR's Files tab, under `plan/issue-119-rotation-state-ui-screenshots/`.
4. The owner hasn't yet judged the look and wording (row 12).

## 6. Docs updated

- `docs/systems-framework.md`: state panels, their behaviour and the checked example types.
- `docs/design.md`: the state panel's look.
- `docs/TESTING_AND_EVALUATION.md`: section 68, with row 8 corrected.
- `docs/TODO.md`: the two limitations in §4, and where to review the held turn and the look.

## 7. Manual testing for this branch

Setup and order are in section 68 of `docs/TESTING_AND_EVALUATION.md`. All names are invented. The status line is the line under the page's heading.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | A rotation shows what is next on the system page | Make the system `Sample household`. On its page press `add primitive`, type `Sample chores` in **Name**, add the items `Item A`, `Item B` and `Item C` with `add item`, and press Enter. Follow the `Sample household` link | Under `Sample chores`: `Next` `Item A`, with `advance` and `skip` | browser | pending |
| 2 | Three items take turns A, B, C, A, one key press each | Tab to `advance` and press Enter three times, reading after each | The status line says `Sample chores: Item A is done.`, then `Item B is done.`, then `Item C is done. The rotation wrapped round.` `Next` is `Item B`, `Item C`, then `Item A`. Focus stays on `advance` | browser | pending |
| 3 | A held Enter takes one turn | With focus on `advance`, hold Enter for two seconds. Reload the page | `Item A is done.` shows once, and `Next` is `Item B`, also after the reload | browser | pending |
| 4 | The primitive page shows the cursor and the next item | Follow the `Sample chores` link | Under `State`: `Cursor` `Item B`, `Next` `Item B`, with `advance` and `skip` | browser | pending |
| 5 | An unavailable item keeps its turn | Untick **Available** under `Item B` and press `save`. Then press `advance` | Before `advance`: `Cursor` `Item B (unavailable)`, `Next` `Item C`. After it the status line says `Sample chores: Item C is done. Item B keeps its turn.` and both values are unchanged | browser | pending |
| 6 | Skipping takes the turn from the unavailable item | Press `skip` | `Sample chores: skipped Item B.`, `Cursor` `Item C`, `Next` `Item C` | browser | pending |
| 7 | An open draft isn't disturbed | Add ` later` to the end of **Name**, then press `advance`. Press `save` | After `advance`, `Item C is done. The rotation wrapped round.` shows, **Name** still ends in ` later` and `unsaved changes` is there. `save` gives `Saved.`, and `Cursor` is still `Item A` | browser | pending |
| 8 | A stale action shows the current value and isn't repeated | Open the `Sample household` page in two tabs. In the first press `advance`. In the second press `advance` | The second says `This changed elsewhere, so nothing was done. This is the current value.` and its `Next` matches the first's. Reload: it hasn't moved again. A second press in that tab says `Item C is done. Item B keeps its turn.`, and `Next` stays `Item C` | browser | pending |
| 9 | Nothing available is said plainly | On the primitive page untick all three **Available** boxes, save, and press `advance`. Then press `skip` | `Next` is `none available`. `advance` gives a plain sentence that no item is available, in orange. `skip` still moves the cursor on | browser | pending |
| 10 | An empty rotation is said plainly | Remove all three items, save, and press `advance`, then `skip` | `Cursor` and `Next` say `no items`. Each press gives a plain sentence that the rotation has no items, in orange | browser | pending |
| 11 | An archived rotation can't take turns | Press `archive`, then `confirm archive` | `Cursor` and `Next` still show, with no `advance` or `skip`. `unarchive` brings them back | browser | pending |
| 12 | The panel looks right | Make a second rotation with items again. Look at the system page and the rotation's page at full size and at 800 x 600 | Nothing is cut off or overlaps, and the owner is happy with the look and wording | human | 👤 human |

### Verification run
- Skipped (--skip-verify)

## 8. Recommendation

**Ready to merge?** Yes, after the formal review in §1.1. No blocking problem is known.

**Suggested further changes?** None are needed before merging. The first follow-up should be §4.3, because the owner could meet it in normal use.

## Cloud handoff
Issue: #119
PR: #404
Branch: feat/issue-119-rotation-state-ui
Base: main
Plan: plan/issue-119-rotation-state-ui.md
Reviewed: 62b59137644699a168d63717af46dbcc6de09b08
Needs Verify: none
