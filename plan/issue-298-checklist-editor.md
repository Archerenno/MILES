# T13: Checklist editor on the Hours page (#298)

## Source

Issue #298. Scope `plan/epics/issue-121-focus-timer/scope.md`: §2.6, §2.7, §3.6 (item rows), §3.7 (Hours section, Look), §3.8 ("Own list editor"), NFR 1, 5, 6, 7, A15, hazards 21 to 23.

## Acceptance criteria

- Items show in order. Adding takes typing and `Enter`, and the field is then ready for the next item.
- An item is edited in place: `Enter` saves and `Esc` cancels.
- `Alt Up` and `Alt Down` move the focused item, and focus stays on it. At either end nothing happens.
- An item can be removed from the keyboard, and focus moves to a neighbour or the add field.
- Empty text and text over 200 characters are explained next to the field, and nothing is sent.
- A failed save keeps what was typed and says so. After a refused reorder the list shows the stored order.
- Quick repeated moves end in the order shown on screen.
- With no items, a short line says that the timer then starts without a checklist.
- Every control has a name for a screen reader, and a move is announced once.
- It works at 800 x 600. A screenshot with invented items is in the PR for the owner. `npm run check` passes.

## Approach

- `frontend/src/api/presession.ts`: types and the five calls. URLs carry ids only.
- `frontend/src/timer/ChecklistEditor.tsx`: a separate component, one line in `Hours.tsx`. Built from `TextField` and `Button`, with the row classes, keys and button layout of `ListEditor`.
- Writes go through one queue, so they reach the server in the order pressed. A move shows at once and its request reads the ids on screen when it is sent, so the last request always matches the screen. Add, edit and remove change the list only after the server answers, so the ids sent by a reorder are always the stored ones.
- A failed reorder loads the stored list, or falls back to the last answer if that load fails too.
- The field being saved is read-only, not disabled: it keeps focus and a second `Enter` sends nothing.
- `styles.css`: a small block at the end of the file, to stay clear of PR #333's block.

## Assumptions

- ASSUMED: a small editor of its own, not the merged `ListEditor` (because `ListEditor` adds with a button that makes an empty row, needs every change applied at once rather than after the server's answer, reports a whole array instead of which item changed, has no add field to take focus and announces no move; meeting these would mean reworking shared code). It keeps the same keys and look.
- ASSUMED: each item is always a text field, and an edit left unsaved by moving away stays in the field with a "Not saved" line until `Enter` or `Esc` (because saving on leaving wasn't asked for, and silently dropping typed text would lose it).
- ASSUMED: removing asks for no confirmation (because that is the rule for list rows in `docs/design.md`).
- ASSUMED: each row also has `up`, `down` and `remove` buttons, and the add field an `add` button (because `docs/design.md` lists use them and they serve the mouse; the keyboard needs only the keys above and `Tab`).
- ASSUMED: the list loads when the page opens, with a `try again` button if that fails, and isn't polled (because only the owner changes it, and a reorder against a stale list is refused and reloads).
- ASSUMED: `useRowGrid` and `StatusMessage` from `frontend/src/ui/` (merged from PR #216 during the build) aren't used (because a row grid takes the arrow keys and makes the list one `Tab` stop, which doesn't suit text fields and `ListEditor`'s keys, and a move's announcement is for screen readers only, so a visible status line doesn't suit it).
