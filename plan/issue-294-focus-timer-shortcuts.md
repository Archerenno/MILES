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

Main has since raised the limit: the dialog now accepts 0 to 240 (see the note under #341 below).

- ASSUMED: the dialog accepts 0 to the backend's `FIX_MAX_MINUTES`, which is 180 until #321 merges and 240 after (because the issue says to take the limit from the backend's constant, and raising it is #321's work; accepting 240 now would send values the backend refuses).
- ASSUMED: the state answer carries the limit as `fix_max_minutes` (because the frontend has no other way to read the backend's constant, and a copy would have to be changed by hand).
- ASSUMED: a chord pressed while the previous chord's request is out is ignored (because it makes a double press send one change, and a local request takes milliseconds).
- ASSUMED: a failed action shows "timer action failed" in muted text on the timer line until the next chord (because "shown quietly" rules out a popup and the attention colour).
- ASSUMED: a fix that fails keeps the dialog open with an error line and can be retried (because that is how the lapse dialog fails, and nothing was stored).
- ASSUMED: the readout words are "Alt S start" when idle and "Alt S fix" when flagged, taken from the registry (because one chord is enough to show, and any of the four opens the fix).
- ASSUMED: while the failed note shows, a flagged line says only "flagged", without "left going since …" (because both don't fit at 800 px, and the fix dialog still says when the stretch began).

## Added at the human's request: the warning before the flag (#341)

Added after the first build, at the human's request, from issue #341. #341 is built in this PR (`Closes #341`). The 3-hour limit and the default of 0 are unchanged; #321 is not part of this.

Since then main has merged #321: the limit is now 4 hours and a fix keeps at most 240 minutes, both merged into this PR. Where this plan says 3 hours or 180 about what this PR does, that was before the merge.

- ASSUMED: after merging main the limit is main's 4 hours and the warning stays at 2 h 30 min, so it comes 90 minutes before the flag (because this PR never set the limit, the owner named 2 h 30 min, and the owner hasn't said yet whether the warning should move). **Settled by the owner:** see below.

The owner has since moved the warning point to 3 h 30 min and accepts the 4-hour flag, so the warning comes 30 minutes before it. In the request's words: "move the warning from 2 h 30 min to 3 h 30 min, so it comes before the 4-hour flag". `WARN_AFTER` is 3 h 30 min. The criteria below keep the wording of the time they were written; read "2 hours 30 minutes" as 3 hours 30 minutes and "3-hour limit" as 4-hour limit.

### Acceptance criteria

- When a focus run goes 2 hours 30 minutes without a start, pause, resume or stop, MILES shows a warning before the 3-hour limit flags the run. The warning shows the time left before the flag.
- The warning is a pop-up that stays until the owner clicks its close button. Esc and clicking outside it do not dismiss it.
- Closing the warning changes nothing about the run. The 3-hour limit and the default of 0 for "Minutes to keep" stay as they are.
- The 2 hour 30 minute point is the starting value and can be adjusted.
- The close button also works from the keyboard, and keys being typed when the pop-up appears neither close it nor get lost (added, CLAUDE.md rule 7).

### Approach

- The point is `WARN_AFTER` in `miles.timer.rules`, beside `CAP`. To adjust it, edit that line and restart MILES. No setting and no screen.
- The state answer gains `warn_in_seconds` and `flag_in_seconds`, counted from `as_of`, for a running or paused run. The UI holds no copy of either limit and never compares its clock with the server's.
- `timer/useFlagWarning.ts` opens the warning only from an answer that says it is due. When a countdown runs out it asks the server again, so a stopped or changed run is never warned about from an old answer. It says "flagged" only when the server does.
- `timer/WarningPopup.tsx` is a fixed card with `role="dialog"`, not a modal `<dialog>`. It takes no focus, so Chat loses no keys; there is nothing for Esc to cancel (a modal one closes in Chromium on a second Esc); and the timer's shortcuts keep running.
- A registry action, "Close the timer warning" (`Alt W`), does what the close button does.
- A paused run is warned about too, because `stretch_start` counts a pause, so a pause left 3 hours is flagged.

### Assumptions

- ASSUMED: the warning point is a constant in the backend's rules, adjusted by editing it (because "can be adjusted" asks for no screen, and the 3-hour limit is adjusted the same way).
- ASSUMED: the warning is not a modal dialog, unlike `docs/design.md`'s Dialog, and it opens without the owner asking (because a modal one would take the keys being typed, switch off pause and stop, and close on a second Esc).
- ASSUMED: it shows once for each stretch, and again after a page reload while that stretch is still past the point and not flagged (because nothing about the closing is stored, and showing it again is safer than losing it).
- ASSUMED: with another dialog open, the warning appears behind it and can be used once that dialog closes (because interrupting a dialog would lose what is being typed).
- ASSUMED: the timer's shortcuts work while the warning is up (because pausing or stopping is what the owner would do on seeing it).
- ASSUMED: `Alt W` closes it, as well as Tab to its button (because manual steps must be fast, and nothing else uses the chord).
- ASSUMED: if it is still open when its stretch is over, it drops the countdown and says that the run was flagged, has ended, or has been started, paused or resumed since; a new stretch that reaches the point takes its place (because it may not vanish by itself and must not say something false).
- ASSUMED: it appears only inside MILES, with no system notification or sound, and a window that was hidden shows it on return if the run is not yet flagged (because neither was asked for).
- ASSUMED: it is shown near the top of the window and may cover the navigation until closed (because the text box, the reason prompt and the command dock are at the bottom).

Screenshot (synthetic): `issue-294-focus-timer-shortcuts-screenshots/warning.png`.

