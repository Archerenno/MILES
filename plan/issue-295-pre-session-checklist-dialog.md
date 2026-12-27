# #295 (T10): Pre-session checklist dialog before a work block starts

## Source

Issue #295. Scope `plan/epics/issue-121-focus-timer/scope.md`: §2.6, §3.7 (Checklist dialog), NFR 1, 6, 8, A12, A13, A20, hazards 6, 17, 23. `docs/design.md` (Dialog). NFR 7 is left out (CLAUDE.md rule 10).

## Acceptance criteria

- `Alt S` when idle opens the dialog with the items in order. Resuming a paused run never shows it.
- Items are checkboxes. Arrows or `Tab` move and `Space` ticks. `Enter` confirms the whole list at any point, ticked or not, closes the dialog and starts the timer. `Esc` closes it and starts nothing.
- With no items, `Alt S` starts the run at once with no dialog.
- Keys still held from the opening chord, and repeated key events, don't confirm or tick anything. A double `Enter` sends one start.
- Ticks aren't stored or sent, and every opening begins with none ticked.
- If the items can't be loaded, the owner can still start the timer and isn't left with a dead key.
- Focus returns to where it was. The dialog works at 800 x 600 with a long list and long item texts.
- Item text isn't logged. Tests use invented items.
- `npm run check` passes.

## Approach

- `frontend/src/timer/useTimerCommands.ts`: the start step. On `start` it asks for the items beside the state read, so the chord waits for the slower of the two and not their sum. Idle with items opens the dialog; idle with none starts. The confirmed start goes through the same one-at-a-time and failure handling as every other command.
- `frontend/src/timer/ChecklistDialog.tsx`: new native `<dialog>`, reusing `forms/fields` `Checkbox`. Ticks are its own state, so closing it drops them. It handles arrows, `Enter` and repeated keys itself, since registry shortcuts are off while it is open. It closes at once on confirm and leaves the write to the hook. Because the browser then gives focus back, it drops the rest of the closing `Enter` and a quick second one before the opener gets them, and it scrolls the whole row of a focused box into view.
- `frontend/src/styles.css`: the list scrolls inside the dialog so the heading and buttons stay in view; long words wrap.
- `frontend/src/api/presession.ts` is reused unchanged. No backend change.
- Keyboard (rule 7): `Alt S`, then `Enter`.

## Assumptions

- ASSUMED: if the items can't be loaded (network error, error status, an answer with no list, or no answer within 2 seconds), `Alt S` starts the run at once with no dialog and no message (because NFR 8 says to fail quietly, and starting is what the owner asked for).
- ASSUMED: `Enter` with a button focused presses that button, so `Enter` on "Cancel" cancels (because a focused button that does something else would be a surprise).
- ASSUMED: if another dialog has been opened while the items were loading, nothing opens and nothing starts (because the fix dialog behaves this way, and starting would skip the list).
- ASSUMED: the dialog closes on `Enter` without waiting for the server, and a failed start shows the timer line's usual "timer action failed" (because the criterion says `Enter` closes it).
- ASSUMED: arrows stop at the first and last item and do not wrap (because no wrapping is asked for).
- ASSUMED: the heading is "Before you start" and the buttons are "Start" and "Cancel" (because the scope gives no wording, and the Dialog design has a heading and a row of buttons).
- ASSUMED: after an `Enter` closes the dialog, a second `Enter` within 500 ms and the repeats of a held one are dropped, and any other key or a click ends that at once (because 500 ms is what chat already treats as a doubled press, and anything else done shows the next `Enter` is meant).
