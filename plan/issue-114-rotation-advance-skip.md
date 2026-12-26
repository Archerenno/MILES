# T6: Rotation state actions, advance and skip (#114)

## Source

Issue #114 (ML-02, #3). [Epic scope](epics/issue-3-systems-framework/scope.md) §3.2 (versions), §3.5 ("Rotation"), §3.6 (routes and codes), §6.7 items 36 and 37, §1.4 items 3 and 7.

## Acceptance criteria

1. Three items advance A, B, C, A, reporting the wrap.
2. With B unavailable and the cursor on B, `next_item_id` is C, and advancing leaves the cursor on B with `cursor_moved` false.
3. Skipping moves the cursor from B to C, whether or not the item is available.
4. No items: 409 `rotation_empty` for both. No available item: 409 `no_available_item` for advance, and skip still works. One item: both leave the cursor and report a wrap.
5. Two requests with the same `expected_state_version` change the state once; the second gets 409 `stale_write`.
6. A state action doesn't change `definition_version`.

Also delivered: pure functions in `miles.systems`, the two routes answering `{ primitive, result }`, 409 `wrong_kind` for a primitive that isn't a rotation, and the two actions in `docs/systems-framework.md` with the version counter each route takes.

## Approach

- `systems/rotation.py`: pure `advance` and `skip`, each taking definition and state and returning the new state and a result model. They raise the edge-case refusals, as `adjust_state` may.
- `systems/errors.py`: `rotation_empty`, `no_available_item`, and a `wrong_kind` text for actions (the edit's "kind can't change" would be wrong here).
- `systems/service.py`: one private helper for state actions, for later kinds to reuse. It takes the write lock first, because an availability edit changes the definition without raising `state_version`, so the definition read must still be current at the write. The write is one conditional `UPDATE` on `state_version`, which is always raised, also when the cursor stays.
- Refusals come in the order of the existing writes: `not_found`, `stale_write`, `archived`, `wrong_kind`, then the rotation's own.
- `api/systems.py`: two plain `def` routes that call the service and `guarded_commit`.
- No table, migration or dependency.

## Non-functional

API only, so there is no manual step or shortcut to add; the UI is T11.

## Assumptions

- ASSUMED: `wrapped` is true only when the cursor itself moved past the end (or stayed on a lone item), so it is false whenever an unavailable item holds the cursor (because §3.5 describes wrapping as the cursor's movement).
- ASSUMED: with one item, `cursor_moved` is false and `wrapped` is true when that item is done (because the issue says the cursor stays and a wrap is reported).
- ASSUMED: the transitions take no request argument (because the only request field, the expected version, is checked by the service).
- ASSUMED: `docs/systems-framework.md` is updated in this PR, not at Summarize (because the issue lists it as a deliverable).
