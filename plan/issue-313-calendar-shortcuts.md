# Calendar's keys in the shortcut help and the palette

**Source:** GitHub issue #313 (milestone M1). Rules: `CLAUDE.md` rule 7, "Actions and shortcuts" in `docs/architecture.md`.

## Acceptance criteria

From the issue, word for word:

1. Register the six as actions of the Calendar section in `frontend/src/actions/registry.ts`, using its `section` field. They then show in `?` and the palette while Calendar is open, and work wherever focus is on that screen, except in a text field.
2. Remove the section's own key handler, so each key has one owner.
3. `ASSUMED:` while the reason prompt shows, its own keys win, `N` included. Today Calendar's `n` wins when focus is inside it. Update the docs that say so.
4. The clash test covers these keys too.
5. Opening Calendar from the palette and pressing `w` straight away shows the week.
6. `?` lists the six keys on Calendar and on no other screen.
7. Buttons, focus and announcements behave as before.
8. `docs/manual-tests/` is updated.
9. Remove the `docs/TODO.md` entries this closes.

## Approach

- `frontend/src/calendar/actions.ts` (new): the one list of the six (action, button label, palette label, key), plus a window event to ask the section to act, as `openLapseLog` does. The buttons and the registry both read it, so a shown key can't drift from the real one.
- `frontend/src/actions/registry.ts`: one entry for each, with `section: "calendar"`.
- `frontend/src/sections/Calendar.tsx`: listen for the event instead of `keydown`. `act` is unchanged, so buttons, focus and announcements are too.
- The reason prompt needs no code. It listens on `document` and calls `preventDefault`, which the registry's `window` listener respects.
- Docs: `docs/manual-tests/calendar-shortcuts.md` (new), and the now wrong lines in `docs/architecture.md`, `docs/TESTING_AND_EVALUATION.md` section 56 and `docs/TODO.md`.

## Assumptions

- `ASSUMED:` while the reason prompt shows, its own keys win, `N` included (stated in the issue).
- `ASSUMED:` a held Calendar key now acts once, not repeatedly (because the registry ignores held keys for every shortcut, and the issue asks for one owner).
- `ASSUMED:` the palette and help call them "Show the day", "Show the week", "Show today", "Show the previous day or week", "Show the next day or week" and "Refresh the calendar", while the buttons keep their words (because "Day" or "Next" alone says too little in a list shared with other actions).
- `ASSUMED:` they are listed in the buttons' order, `D W P T N R` (because that matches the screen).
