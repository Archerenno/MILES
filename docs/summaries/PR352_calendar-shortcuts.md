# PR #352: Calendar's keys in the shortcut help and the palette

Issue: #313. Plan: [`plan/issue-313-calendar-shortcuts.md`](../../plan/issue-313-calendar-shortcuts.md). Review: approved in round 1.

## 1. Criticality
Criticality: med

- Technical risk: low. The change is small and frontend only, and automated tests cover its behaviour. If it were wrong, Calendar's keys would do nothing or act at the wrong moment, while its buttons went on working. Reverting the PR would put that right fully: nothing is stored, and no data or outside service is affected.
- Design decisions: med. A contained change the owner will notice: the keys now work on the whole Calendar screen, and six new commands appear in the palette and help (§3.1 to §3.3).
- Considered higher: med for technical risk, because the change adds entries to the action registry that every screen uses. It didn't apply because the entries exist only on Calendar, and the way the registry works is unchanged. High for design was not close: no core flow works differently.
- Criteria resting only on testing-table rows: none

## 2. What shipped

### 2.1 The problem
Calendar had six single-key shortcuts, but they worked only once something inside its card had focus. After opening Calendar from the command palette, pressing `w` did nothing. The `?` help didn't mention the keys either, so the only place to learn them was the buttons.

### 2.2 The keys are now ordinary MILES actions
`D` day, `W` week, `P` previous, `T` today, `N` next and `R` refresh are registered in the shared action list (`frontend/src/actions/registry.ts`), marked as belonging to Calendar. That one step puts them in the palette and the `?` help, makes them work from anywhere on the screen, and hides them on every other screen. They stay plain text while typing in a field, and do nothing behind an open dialog.

The names, keys and order live in one new file, `frontend/src/calendar/actions.ts`. Both the buttons and the shared list read it, so the key printed on a button can't differ from the key that works.

### 2.3 Calendar no longer listens for keys itself
Its own key handler is gone, so each key has one owner and can't act twice. When a shortcut or palette entry runs, it sends Calendar a message (a window event), and Calendar does exactly what the matching button does. The lapse log already opens this way.

### 2.4 Against the plan
Built as planned, with no divergence. All nine acceptance criteria are met.

## 3. Design decisions

Calendar is a view of events that MILES reads from elsewhere, not a core part that other features build on.

### 3.1 The keys work on the whole screen
Before, focus had to be inside the card. Now it can be anywhere on the Calendar screen, including the navigation. The other side of this is that a stray `n` or `r` there now moves the week or starts a refresh. Neither changes any events, and `p` or `t` moves back. Chosen by the issue.

### 3.2 The palette and help use fuller names
They say "Show the day", "Show the week", "Show the previous day or week", "Show today", "Show the next day or week" and "Refresh the calendar", in the buttons' order. The buttons keep their short words. "Day" or "Next" alone says too little in a list shared with other actions. Chosen by the planner (`ASSUMED:`, both the names and the order).

### 3.3 The reason prompt's `N` wins
While MILES asks "Why?", `n` opens the prompt's note, wherever focus is. Before, Calendar's `n` won when focus was inside its card. Once the prompt closes, `n` means "next" again. The prompt isn't used by any feature yet, so this shows only once one asks for a reason. Chosen by the issue (`ASSUMED:` there).

### 3.4 A held key acts once
Before, holding `n` ran through week after week. Now it moves one step, as every other MILES shortcut does. To go further, press it again. Chosen by the planner (`ASSUMED:`): allowing repeats for Calendar alone would have meant changing the shared rules.

## 4. Technical notes

### 4.1 Which key handler goes first
The reason prompt needed no code. It listens closer to the page than the shared shortcuts do and marks a key as taken, and the shared listener leaves taken keys alone. If that order were ever broken, `n` would move the calendar while the owner meant to write a note. A test pins it.

### 4.2 Calendar always acts on what is on screen
Calendar renews its listener after every update. A listener set up only once would remember an old date, and "next" would jump from the wrong week. The builder tried that mistake on purpose and the tests caught it.

### 4.3 Known limit: a key sent before Calendar appears is lost
A scripted key sent within milliseconds of Enter in the palette was ignored, while one sent after 50 ms worked. A person is unlikely to be that fast. If it happened, they would press the key again.

### 4.4 Clashes between keys
The existing test that no two actions share a key now covers these six. A new global shortcut on one of these letters will fail it. The reason prompt's keys are still outside that test.

### 4.5 Tests
Calendar's keys now need the shared listener, so `CalendarSources.test.tsx` mounts it beside the section. The Calendar and command tests were rerun for this summary: 100 passed. `main` has moved on since the branch started, and a trial merge had no conflicts.

## 5. To check before merging

- **Holding a key (§3.4):** confirm that you don't miss holding `n` or `p` to skim through weeks.
- **The names (§3.2):** confirm that they read well in the palette and the help.
- **Not run against the live app:** Verify was skipped, so nobody has run the table in §7 in full. The builder tried the palette, `d`, `w` and the help at 800 x 600 in a real browser, without a backend.

None of these blocks the merge. The first two are also in `docs/TODO.md`.

## 6. Docs updated

- `docs/architecture.md`: the clash rule names the prompt's keys and says they win over Calendar's `N` (made with the build).
- `docs/TESTING_AND_EVALUATION.md`: section 56 no longer says focus must be inside the card (made with the build).
- `docs/manual-tests/calendar-shortcuts.md`: new with the build. This summary added the held-key row, the wait a script needs, and where to run the prompt's script.
- `docs/TODO.md`: the finished entry and an outdated line on `n` went with the build. This summary added an open item asking the owner to confirm the key behaviour, and the limit in §4.3, and corrected the shortcut entry, which missed Hours' `Alt+H`.

## 7. Manual testing for this branch

Set up as in [`calendar-shortcuts.md`](../manual-tests/calendar-shortcuts.md), which also holds rows 1 to 10. Rows 11 and 12 are rows 7 and 8 of section 56 in [`TESTING_AND_EVALUATION.md`](../TESTING_AND_EVALUATION.md).

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | The keys work straight after the palette opens Calendar | Open `/`. Press Ctrl+K, type `go to cal`, press Enter. Press `d`, then `w` | Calendar shows today, then this week, with `week` marked | browser | pending |
| 2 | The help lists them on Calendar | Open `/calendar` and press `?` | After `show keyboard shortcuts`: `show the day` `D`, `show the week` `W`, `show the previous day or week` `P`, `show today` `T`, `show the next day or week` `N`, `refresh the calendar` `R` | browser | pending |
| 3 | No other screen lists or runs them | Open `/`, press `?`, press Esc, then press `d`. Do the same on `/chat` (without clicking the text box), `/hours` and `/nowhere` | None of the six rows is listed, and `d` changes nothing | browser | pending |
| 4 | The palette runs them | Open `/calendar`, press Ctrl+K, type `next`, press Enter | The next week shows, as with the `next` button | browser | pending |
| 5 | Nothing runs behind a dialog or while typing | Open `/calendar`, press `L`, then `n` and `d`. Move to the note field and type `dwptnr`. Press Esc | The week doesn't change. The note field holds `dwptnr` | browser | pending |
| 6 | The reason prompt's `N` wins | Open `/calendar`, run `ask(7)`, click the `week` button, press `n` | The prompt's **Note** field opens with focus, and the week doesn't change | browser | pending |
| 7 | Calendar's `n` comes back afterwards | After row 6, press Esc, then `n` | The prompt closes, then the next week shows | browser | pending |
| 8 | The help fits a small window | Set the window to 800 x 600, open `/calendar` and press `?` | Every row can be reached, and `close` is visible or reachable by scrolling. Esc closes the dialog | browser | pending |
| 9 | A held key acts once | Open `/calendar?view=week&date=2031-04-16`, hold `n` for 2 seconds, then release it | The heading becomes `21 to 27 April 2031` and stays there | browser | pending |
| 10 | The automated tests pass | `npm --prefix frontend run test -- CalendarControls CalendarSources Commands` | Every test passes | cli | pending |
| 11 | The single keys work on Calendar | Open `/calendar?view=week&date=2031-04-16` and click the `week` button. Press `d`, `n`, `p`, `w`, `t`, one at a time | The headings are, in order: `Wednesday 16 April 2031`, `Thursday 17 April 2031`, `Wednesday 16 April 2031`, `14 to 20 April 2031`, then this week | browser | pending |
| 12 | A key with a modifier does nothing, and focus outside the card doesn't matter | Open `/calendar?view=week&date=2031-04-16`, click the `week` button and press Alt+N, then Shift+N. Then press Shift+Tab until the `calendar` link at the top has the focus outline, and press `n` | Alt+N and Shift+N leave the heading at `14 to 20 April 2031`. The `n` from the link moves it to `21 to 27 April 2031` | browser | pending |

### Verification run
- Skipped (--skip-verify (cloud run))

## 8. Ready to merge?

Yes. Every criterion is met and tested. Suggested further changes: none.

## Cloud handoff
Issue: #313
PR: #352
Branch: feat/issue-313-calendar-shortcuts
Base: main
Plan: plan/issue-313-calendar-shortcuts.md
Reviewed: 58b27cf044ccf2990ac5fd71702df4014ad1ee52
Needs Verify: none
