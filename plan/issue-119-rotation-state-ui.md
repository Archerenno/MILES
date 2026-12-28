# Rotation state in the UI: next item, advance and skip (#119)

## Source

Issue #119 (T11, epic #3). [Scope](epics/issue-3-systems-framework/scope.md) §1.4 item 3, §1.5,
§3.5 ("Rotation"), §3.6 (the two routes), §3.9 ("System" and "Primitive" pages, "Stale writes"),
§6.7 item 37.

## Acceptance criteria

From the issue, "Delivers":

1. Client functions for the advance and skip routes.
2. System page: a rotation shows its "next" item with advance and skip in place.
3. Primitive page: a state panel showing the cursor item and the next item, with the same two actions.
4. After an action, the result is shown in the mounted `role="status"` region (which item was done, whether the rotation wrapped).
5. A 409 `stale_write` on a state action refetches and shows the current value with a short message. The action isn't repeated automatically.
6. 409 `rotation_empty` and `no_available_item` are shown as plain messages.
7. A state action doesn't disturb an open definition draft.

From the issue, "Acceptance":

8. Advancing a rotation is one key press from the system page once the control has focus (scope §4 item 6).
9. Frontend tests, stubbed from the examples file, cover advance, skip, the held cursor (the cursor item unavailable), the stale path and both 409 messages, with the keyboard only.
10. The manual section in `docs/TESTING_AND_EVALUATION.md` covers the A, B, C, A check and the unavailable-item check of scope §1.4 item 3 with invented items.
11. The PR includes screenshots.

Added:

12. A held Enter does one action, not one per key repeat (scope §1.4 item 7).
13. An archived primitive, or one in an archived system, shows its value without the actions.

## Approach

- `api/systems.ts`: `advanceRotation` and `skipRotation`, sending `expected_state_version`, with the
  answer types. `systems.examples.json` gains one answer of each, checked against the real response
  schemas by `tests/test_systems_examples.py`, so the stubs can't drift.
- Kind registry slot: `KindEditor.StatePanel`, optional. A panel only draws its kind's values and
  builds its own messages; mode, ledger and streak add theirs the same way.
- `sections/systems/stateActions.tsx`: the part every panel shares, used by both pages. One action at
  a time per primitive, a refetch after any 409 (the page may be out of date), the stale message, and
  an answer never replaces a newer one.
- The panel sits outside the definition form and never touches the draft store. A draft is tied to
  `definition_version`, which a state action doesn't change.
- A held key is stopped with the existing `useHeldKeyGuard`.

## Assumptions

- ASSUMED: on the system page a rotation shows only the next item, also while the cursor is held on an unavailable one (because the issue names the next item there; the message after an action says which item was done or skipped, and the primitive page shows both).
- ASSUMED: the result message names the primitive (because a system can hold several rotations with the same button names).
- ASSUMED: any 409 on a state action refetches, not only `stale_write` (because `rotation_empty`, `no_available_item` and `archived` can all mean the page is out of date).
- ASSUMED: "one key press" means Enter or Space on the focused advance button, with focus staying on it afterwards (because no global shortcut is allowed).
