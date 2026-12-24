# T9: Focus timer: start, pause, resume, stop and fix from the keyboard

## Source

Issue #294 (epic #121). Scope `plan/epics/issue-121-focus-timer/scope.md`: §2.6, §3.3, §3.6, §3.7 (Shortcuts, Readout, Fix dialog), A3, A10, A11, A16, hazards 6, 14, 15, 17, 28, 29, 31.

## Acceptance criteria

- `Alt S` starts or resumes, `Alt N` pauses for a need, `Alt O` pauses off task and `Alt X` stops. Each works on every screen, also while Chat's text box has focus, and is in the palette and the `?` help.
- An action that doesn't fit the state, a double press or a second window changes nothing wrongly: the readout reloads and shows the real state, with no error message. Pressing the other pause key while paused does nothing.
- Any of the four chords while flagged opens the fix dialog. It says when the stretch began and has one number field, "minutes to keep", at 0. `Enter` confirms, `Esc` closes without fixing, and only 0 to 240 is accepted (the limit rises to 4 hours in #321; take it from the backend's constant).
- Keys still held from the opening chord don't act on the dialog. One confirm sends one request. Focus returns to where it was.
- A failed request leaves the timer as it was, is shown quietly, and never blocks typing.
- The readout shows the chords that apply: start when idle, fix when flagged.
- Pinned help rows in `Commands.test.tsx` and `docs/manual-tests/command-palette.md` are updated. `npm run check` passes.

## Approach

- `actions/registry.ts`: four entries, each sending one window event with its command (`timer/commands.ts`). The registry stays static.
- `timer/useTimerCommands.ts`: for each command, read the state from the server first, then decide. This way a stale readout (second window, the cap, a load still out) never decides, and a command that doesn't fit is just a reload. A chord is ignored while the previous one is still in flight. A 409 reloads silently; any other failure shows a muted note in the readout.
- A write's answer takes its place in the answer order when it arrives, so a poll asked while the write was out can't undo it.
- `timer/FixDialog.tsx`: native dialog with the existing classes, which gives focus back itself. Repeated (held) keydowns are refused inside it.
- `miles.api.timer`: the state answer gains `fix_max_minutes` from `rules.FIX_MAX_MINUTES`, so the dialog takes the limit from the backend and #321 changes no UI code.
- `Commands.tsx`, Calendar and the reason prompt are unchanged; tests confirm Calendar and the prompt ignore `Alt` keys.
- Manual test page `docs/manual-tests/focus-timer-readout.md`: only rows this change makes wrong are updated.

## Assumptions

- ASSUMED: the dialog accepts 0 to the backend's `FIX_MAX_MINUTES`, which is 180 until #321 merges and 240 after (because the issue says to take the limit from the backend's constant, and raising it is #321's work; accepting 240 now would send values the backend refuses).
- ASSUMED: the state answer carries the limit as `fix_max_minutes` (because the frontend has no other way to read the backend's constant, and a copy would have to be changed by hand).
- ASSUMED: a chord pressed while the previous chord's request is out is ignored (because it makes a double press send one change, and a local request takes milliseconds).
- ASSUMED: a failed action shows "timer action failed" in muted text on the timer line until the next chord (because "shown quietly" rules out a popup and the attention colour).
- ASSUMED: a fix that fails keeps the dialog open with an error line and can be retried (because that is how the lapse dialog fails, and nothing was stored).
- ASSUMED: the readout words are "Alt S start" when idle and "Alt S fix" when flagged, taken from the registry (because one chord is enough to show, and any of the four opens the fix).
- ASSUMED: while the failed note shows, a flagged line says only "flagged", without "left going since …" (because both don't fit at 800 px, and the fix dialog still says when the stretch began).
