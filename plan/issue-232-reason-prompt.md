# Plan: shared reason prompt (#232)

## Source

Issue #232 (epic #68, task T10). `plan/epics/issue-68-activity-history/scope.md` §2.6, §2.7, §3.5 (reason route), §3.6, §4, hazards 26 to 29, 36 and 37, assumptions 29 to 32, 34 and 35. Look: `docs/design.md`. Also the three #232 entries in `docs/TODO.md`.

## Acceptance criteria

From the issue (frontend tests, keyboard only, with a synthetic section passed to `App` that calls `askReason`):

- A digit answers with exactly one request carrying the reason in the body.
- Typing digits in a text field while it shows sends nothing; a digit with Ctrl, Alt or Meta sends nothing.
- `N`, text, Enter sends a note; Tab reaches the prompt's buttons from a text field.
- Leaving it alone for 30 seconds (fake timers) sends nothing and removes it; `Esc` does the same.
- Focus never moves when the prompt appears.

Added from the description and the TODO entries:

- With no id nothing is shown; a newer prompt replaces the old one; a failed send leaves nothing on screen or console.
- One prompt sends at most once; arrow keys never send.

## Approach

- `frontend/src/activity/reason.ts`: the four reasons, `postReason` (through `apiWrite`), the context and `useAskReason()`.
- `frontend/src/activity/ReasonPrompt.tsx`: the provider and the strip. The strip is keyed per prompt, so a replacement starts with no choice, no note and a full 30 seconds.
- `Shell.tsx`: only wrap `<main>` in the provider, which renders the strip after its children. #233 edits the same file.
- The strip is a form: a digit sends at once; a choice made by arrows, Space or click is sent with Enter or `send`. A typed note goes with either.
- The page listener skips keys another handler has taken (`defaultPrevented`, such as Calendar's `n`), auto-repeats, and keys inside a `<dialog>`; otherwise `shouldIgnoreKey` decides.
- `Esc` from inside the prompt, its note field too, dismisses it through the strip's own handler.
- The strip sticks to the bottom of the window, so long content can't hide it.
- Docs: `docs/design.md`, `docs/conventions/frontend.md` (where README's "Frontend conventions" now live), `docs/architecture.md` (it says the prompt isn't built) and `docs/TODO.md`.

## Assumptions

- ASSUMED: a reason chosen by arrows, Space or click needs Enter or `send` (because arrow keys change a radio group's choice, and each entry gets one answer).
- ASSUMED: `Esc` in the prompt's own note field dismisses it, while `Esc` in any other field is left alone (because the page listener must ignore typing, and `Esc` is how the prompt is dismissed).
- ASSUMED: the prompt's keys do nothing inside a `<dialog>`, or when a section's own handler took the key (because those keys are meant for something else).
- ASSUMED: after the pause, the timer resumes with the time that was left (because the issue says "paused", not restarted).
- ASSUMED: focus isn't moved back when the prompt closes while focus was in it (because the issue doesn't ask for it).
