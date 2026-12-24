# A held key acts once (#311)

## Source

GitHub issue #311. No epic scope section. Related: `docs/design.md` (dialog, prompt strip) is unchanged.

## Acceptance criteria

From the issue, word for word:

- One press does one thing, however long the key is held. Holding a key to type normally, such as Backspace in a text field, still repeats.
- A test for each of the three sends repeated key events and shows a single effect.
- A held chord that MILES handles is always kept from the browser.
- The fix is easy to reuse, because the focus timer's checklist dialog (#295) has the same risk.

The three: a held Enter on "Log a lapse", a held `N` in the reason prompt, and a held `Ctrl+K`.

## Approach

- New `frontend/src/ui/useHeldKeyGuard.ts`, props (`onKeyDownCapture`, `onBlurCapture`) to spread on whatever a key press opens. It drops a repeat unless the same element saw that key's first press, so typing still repeats. It also drops every repeated Enter outside a textarea, because a repeat there would press or submit again. It never drops a repeated `Tab` or `Shift+Tab`: that only moves focus, so it can't type, press or submit, and dropping it would stop a held `Tab` on the first guarded element it reaches. It forgets the key when focus leaves the element (not when it moves between the element's own controls), because the key can be released elsewhere and a stale one would let a later hold type. One line to reuse, no `keyup` tracking, no global listener (a global one would break held arrows that move focus).
- `LapseLog.tsx`: the guard on the dialog, and on the opener button in place of its own check.
- `ReasonPrompt.tsx`: the guard on the note field.
- `Commands.tsx`: find the action before looking at `repeat`, so a held chord is prevented and runs nothing. The guard on the palette and help dialogs, so releasing Ctrl before K doesn't type into the search.
- Remove the three `docs/TODO.md` entries this closes.

## Assumptions

- ASSUMED: a repeated Enter is dropped everywhere inside a guarded element except a textarea, also when its first press was there (because a repeat would submit or press again, which is not typing).
- ASSUMED: the other TODO entries about a held Enter (the list editor's remove button, row grid buttons) stay open (because the issue names three places).
- ASSUMED: repeats that arrive after a dialog closes, on the element that gets focus back, are not covered beyond the existing "Log a lapse" button case (because the issue is about what the first press opened).
