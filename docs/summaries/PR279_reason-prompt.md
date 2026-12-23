# PR #279: the shared reason prompt

Issue #232 (task T10 of epic #68). Plan: `plan/issue-232-reason-prompt.md`. Reviewed at `0d78af4`: approved in one round.

## 1. Criticality
Criticality: med

- Technical risk: med. The prompt is mounted in the shell around every section and is the first page-level key handling, so a fault could reach every page: a key could be taken from a section, or a stray key could send an answer that can't be changed (§4.1). Nothing calls the prompt yet, so its key listener never runs today, and reverting the PR puts everything right.
- Design decisions: med. It adds a new, contained way for MILES to ask something (§3.1), but the owner won't see it until a later feature uses it.
- Considered higher: high on design, because this is a new kind of interaction in the whole app. It doesn't apply, because nothing shows it yet: the first feature to call it (#7 or #70) is where the concept first works end to end.
- Criteria resting only on testing-table rows: none

## 2. What was built

### 2.1 The prompt
When the owner skips something or overrides a rule, MILES should learn why without interrupting. This PR adds a slim strip along the bottom of the window that asks "Why?" and offers four reasons: no time, not feeling it, wrong timing, the rule is wrong. Pressing `1` to `4` answers at once. `N` opens a note, and Enter sends it, alone or with a reason. `Esc` dismisses.

The strip never takes focus, and it goes away after 30 seconds, except while the owner is inside it. Screen readers hear it announced. It lives outside the section, so it stays when the owner changes section, and a newer question replaces an older one. (`ReasonPrompt.tsx` in `frontend/src/activity/`, mounted by `Shell.tsx`.)

### 2.2 How a feature uses it
A section passes the id of the history entry it just stored to `askReason`, from the `useAskReason()` hook in `reason.ts`. The prompt does the rest and reports nothing back. If storing the entry failed there is no id, and nothing shows. If sending the answer fails, the entry just keeps no reason: an optional question shouldn't produce an error message.

### 2.3 Compared with the plan
Built as planned. Two additions came from the work itself: the strip sticks to the bottom of the window so that long content can't hide it, and one Calendar test now looks for its status text inside the section, because the shell has a status region too.

## 3. Design decisions

### 3.1 MILES asks why in a strip, not a dialog
- **Component:** the shell, which is core, though the prompt itself is an optional extra step.
- **Before and after:** before, MILES had no way to ask. After, a feature can ask, and the owner can answer with one key or ignore it.
- **Chosen by:** the issue and the epic's scope.

### 3.2 A digit sends at once, other choices need confirming
Arrow keys move through the options, so sending on every change would record the first one reached. A reason chosen by arrows, Space or click therefore waits for Enter or `send`. `ASSUMED:` by the planner.

### 3.3 Smaller behaviours
All `ASSUMED:` by the planner, and listed in `docs/TODO.md` for the owner to confirm:
- `Esc` in the prompt's note field dismisses it and drops the note. `Esc` in any other field is left alone.
- The prompt's keys do nothing inside a dialog, or when the section already used the key.
- After a pause, the timer runs on with the time left.
- When the prompt closes with focus inside it, focus isn't put back where it was.

## 4. Technical notes

### 4.1 Risks and gotchas
- **An answer is final.** The backend accepts one answer per entry. While the strip shows, a stray `1` to `4` outside a text field is stored as the reason and can't be corrected. The prompt sends at most once, and ignores held keys and keys with Ctrl, Alt or Meta.
- **A section's own keys win only if it marks them as handled** (`preventDefault`). Calendar does this for `n`, so there `N` moves to the next range and the note is reached with Tab.
- **Holding `N`** can type extra "n"s into the note. Minor, found in review, in `docs/TODO.md`.
- **At 800 x 600 the strip covers the bottom of long content.** The page scrolls, but a focused control can sit behind it. In `docs/TODO.md`.
- **Tests that look for a bare status region** through the whole app now find two, and must search inside the section.

### 4.2 Conventions
No new dependency, setting or migration. The reason and note travel only in the request body, and the app never logs them. The key listener exists only while the strip shows, until #49 takes over its keys.

## 5. Check before merging

- **Merge order:** merge this PR first, then #278 (T11, the lapse log). Both edit `Shell.tsx` and `CalendarControls.test.tsx`, so #278 must then be updated from `main`, keeping both changes.
- **The look:** the screenshots are in the PR description. Nothing shows the strip yet, so it can also change later.
- **Cleanup:** remove `plan/issue-232-reason-prompt-screenshots/` together with the plan.
- **Verify has not run.** Every row in §7 is pending. The browser rows open the prompt from the console. That method was tried on a small stand-in React page, not on the app itself.

## 6. Docs updated

By this summary:
- `docs/manual-tests/reason-prompt.md`: new, the testing table with its setup.
- `docs/TODO.md`: the held `N` key, and the behaviours for the owner to confirm.

Already in the branch: `docs/design.md`, `docs/architecture.md`, `docs/conventions/frontend.md` and `docs/TODO.md`.

## 7. Manual testing for this branch

Setup, including the console snippet that defines `ask`, is in `docs/manual-tests/reason-prompt.md`.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Automated tests | `npm --prefix frontend test -- --run src/activity/ReasonPrompt.test.tsx` | Exit code 0, and every test passes | cli | ✅ auto: exit 0, 1 file and 39 tests passed |
| 2 | Nothing shows until asked | Load `/`, wait for the page, then press `1` and `n` | No "Why?" strip appears, and no reason request is sent | browser | ✅ auto: no strip after `1` and `n`, no reason request |
| 3 | The prompt appears without taking focus | Click into **Test box**, then run `setTimeout(() => ask(7), 3000)` in the console and click back into **Test box** within 3 seconds | A strip appears at the bottom: "Why?", options 1 no time, 2 not feeling it, 3 wrong timing, 4 the rule is wrong, then the buttons "add a note" and "dismiss". **Test box** still has focus | browser | ✅ auto: strip with "Why?", the four options, "add a note" and "dismiss"; focus stayed on Test box |
| 4 | A digit answers at once | Run `ask(7)`, click an empty part of the page, press `2` | The strip closes. Exactly one reason request, to `/api/activity/7/reason`, with body `{"reason":"not_feeling_it"}` | browser | ✅ auto: strip closed; one POST `/api/activity/7/reason` with `{"reason":"not_feeling_it"}` |
| 5 | A failed send is silent | Look at the page and console after row 4 | The request failed with 502. The page shows no error, and the console holds only the browser's own network error, with no reason in it | browser | ✅ auto: request got 502; no error on the page, and no app console messages |
| 6 | Typing is left alone | Run `ask(7)`, click into **Test box**, type `12n` | **Test box** holds `12n`, the strip stays, and no reason request is sent | browser | ✅ auto: Test box held `12n`, strip stayed, no reason request |
| 7 | Modifiers are left alone | Run `ask(7)`, click an empty part of the page, press `Alt+1` | The strip stays, and no reason request is sent | browser | ✅ auto: Alt+1 reached the page, strip stayed, no reason request |
| 8 | A note alone | Run `ask(7)`, click an empty part of the page, press `n`, type `Too tired`, press Enter | `n` opens an empty **Note** field with focus. Enter closes the strip and sends one reason request with body `{"note":"Too tired"}` | browser | ✅ auto: `n` focused an empty Note field; Enter closed the strip; one request with `{"note":"Too tired"}` |
| 9 | Arrow keys choose but don't send | Run `ask(7)`, click into **Test box**, press Tab until an option has focus, press the right arrow, then Enter | The arrow outlines an option and shows the "send" button, with no request yet. Enter closes the strip and sends one reason request with the outlined reason | browser | ✅ auto: right arrow outlined "not feeling it" and showed "send" with no request; Enter closed the strip and sent `not_feeling_it` |
| 10 | `Esc` dismisses | Run `ask(7)`, click an empty part of the page, press `Esc`. Repeat, but press `n` and type `x` before `Esc` | The strip closes both times, and no reason request is sent | browser | ✅ auto: strip closed both times, no reason request |
| 11 | The 30-second limit | Run `ask(7)`, click an empty part of the page and wait 31 seconds | The strip disappears by itself, and no reason request is sent | browser | ✅ auto: strip removed itself after 30.0 s, no reason request |
| 12 | The time stops while focus is inside | Run `ask(7)`, click an empty part of the page, press `n` and wait 40 seconds | The strip is still there | browser | ✅ auto: strip and Note field still there after 40 s |
| 13 | A newer prompt replaces the old one | Run `ask(7)`, click **add a note**, type `old`, then run `ask(8)`, click an empty part of the page and press `1` | One strip shows, with no note field. One reason request, to `/api/activity/8/reason`, with body `{"reason":"no_time"}` | browser | ✅ auto: one strip, no note field; one POST `/api/activity/8/reason` with `{"reason":"no_time"}` |
| 14 | No id, no prompt | Run `ask(null)` | No strip appears | browser | ✅ auto: no strip after `ask(null)` |
| 15 | It outlives a section change | Run `ask(7)`, then click **Calendar** in the navigation | Calendar opens, and the strip is still at the bottom | browser | ✅ auto: Calendar opened and the strip stayed at the bottom |
| 16 | The look | Run `ask(7)` at 1280 x 800 and 800 x 600, then press `n` | The strip fits the MILES style in `docs/design.md` and looks clean, with and without the note | human | 👤 human |

### Verification run
- Commit: 1f9d246 · Date: 2026-12-24 · Result: PASS
- ✅ 15 · ❌ 0 · 👤 1 (of which 0 were automatable rows that could not run)
- No GIFs were exported: that downloads files through the browser. Request bodies were read by wrapping `fetch` in the page, after running the setup snippet.

## 8. Recommendation

Ready to merge once Verify passes, ahead of #278. No further changes are needed first. The held `N` key is a small fix that can wait.
