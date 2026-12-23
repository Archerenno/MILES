# Plan: command palette and keyboard shortcuts (#49, ML-28)

## Source

Issue #49, including its pre-launch notes. `docs/design.md` ("Command line", "Dialog") and `docs/architecture.md` ("UI sections", "Activity history").

## Acceptance criteria

- `Ctrl+K`, a few letters and `Enter` goes to any registered section, with no mouse.
- A synthetic action added in a test as one registry entry appears in the palette, runs from its shortcut and is listed in the shortcut help.
- A section shortcut does nothing outside its section, and a plain-key shortcut does nothing while typing in a text field.
- A duplicate shortcut in the same scope fails the test suite.
- The palette and shortcuts work in the desktop window and in a browser tab.

From "In scope":

- One typed action registry (id, label, run, optional keywords, shortcut, section) feeds the palette, the shortcuts and the help.
- Every section appears as "Go to ...".
- `Ctrl+K` opens the palette from anywhere; typing filters with partial words; arrows move, `Enter` runs, `Esc` closes; shortcuts are shown.
- A command line fixed at the bottom of every screen (green `>`, `Ctrl K` hint) opens the palette.
- `?` opens the shortcuts available on the current screen.
- Focus moves into the palette and returns on close; it works with a screen reader.
- No browser-reserved combinations.
- `docs/architecture.md` describes the registry and conventions.
- "Log a lapse" (#233, already merged) is registered.

## Approach

- `frontend/src/actions/`: `registry.ts` (the list), `shortcuts.ts` (matching, clash check, `shouldIgnoreKey` moved from `activity/keys.ts`), `search.ts`, `Commands.tsx` (the one key listener, command line, palette, help). The shell renders `Commands`; `App` takes an optional `actions` prop, as it does `sections`.
- The listener is on `window`, so a section's own handler and the reason prompt's (`document`) win by calling `preventDefault`.
- Matching: every typed word must start a word of the label or keywords. Predictable, and "ho" doesn't hit "shortcuts".
- "Log a lapse" asks `LapseLog` to open through a window event, so the dialog stays where it is.
- The palette and help are native modal `<dialog>`s, for focus trapping and screen readers.

## Assumptions

- ASSUMED: while a modal dialog is open, no registry shortcut runs, `Ctrl+K` included (its browser default is still blocked) (because an action run behind a dialog would surprise).
- ASSUMED: a section shortcut that equals a global one counts as a clash (because both would be live in that section).
- ASSUMED: "Log a lapse" gets the plain key `L` (because `CLAUDE.md` asks frequent actions to have a shortcut, and no handler uses `L`).
- ASSUMED: Calendar's existing `D W P T N R` keys stay in the Calendar section and are not registered, so `?` doesn't list them (because the issue puts calendar actions out of scope; they are shown on its buttons).
- ASSUMED: the palette and help are not "frequent actions" needing more keys, and sections get no shortcuts of their own (none are asked for).
