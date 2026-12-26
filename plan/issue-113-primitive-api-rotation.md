# T5: Primitive API and the rotation definition (#113)

## Source

Issue #113 (epic #3). Scope [`scope.md`](epics/issue-3-systems-framework/scope.md) §2.2, §3.2, §3.3, §3.4 (shared rules, `rotation`), §3.5 ("Editing a definition that has state"), §3.6, §3.8.

## Acceptance criteria

From the issue:

- an invalid definition (unknown field, duplicate item id, wrong type, bad `schema_version`) gets 422 with `loc` pointing into `definition` and no tag segment, and nothing is stored.
- An edit survives a restart.
- Writes to an archived primitive, or one in an archived system, get 409 `archived`.
- Every cursor edit case in §3.5 is tested.

Delivered items from the issue's description, checked the same way:

- In `miles.systems`: the shared definition rules (strict types, unknown fields rejected, item id pattern and uniqueness across the definition, Label, Text, Clock, at most 200 entries a list), a tagged union on `kind`, and the `rotation` definition and state schemas.
- Service functions and routes: `POST /systems/{id}/primitives`, `GET /primitives/{id}`, `PUT /primitives/{id}`, archive and unarchive. `GET /systems/{id}` now lists primitives.
- Stored JSON is replaced, never changed in place. `definition_version` and `state_version` as compare-and-set; an edit that adjusts state checks and raises both.
- Rotation specifics: a new rotation's cursor is its first item (or `null`); the edit rule for the cursor in the §3.5 table; `derived.next_item_id`.
- A stored row with an unknown `schema_version` or shape answers 500 `stored_data_invalid` with no values.
- `systems.examples.json` gains a rotation definition, state and `Primitive` example, checked by the backend test. `docs/systems-framework.md` gains the shared rules and rotation.

## Approach

- `miles/systems/definitions.py`: the shared types. Uniqueness is checked as each `ItemId` is validated, against a set the definition opens, so the error's `loc` is the repeated id itself and later kinds (nested lists) need no code for it. References to an item use a plain string type, so they aren't counted.
- `miles/systems/rotation.py`: schemas and pure functions. `miles/systems/kinds.py`: the union and one registry entry per kind (definition, state, initial state, state check, adjustment on edit, derived values). A new kind is a module, a registry entry and a union member; no table.
- `miles/systems/service.py`: the primitive functions, beside the system ones, because it is the one module that touches the tables. A change takes the write lock first, so the cursor adjustment is computed from the state the update replaces.
- `miles/api/systems.py`: thin routes. `models.py`: `Primitive`. `errors.py`: the new codes.
- `docs/systems-framework.md` is updated here because the issue delivers it.

## Assumptions

- ASSUMED: `schema_version` is a strict integer limited to 1, not `Literal[1]` (because `Literal[1]` also accepts `true` and `1.0`, and types must be strict).
- ASSUMED: Label is trimmed, Text is stored as sent, and both refuse NUL (because the scope says "after trimming" for Label only, and systems already refuse NUL).
- ASSUMED: every field of a rotation definition and item is required, `available` included (because the scope gives no default).
- ASSUMED: when an edit removes every old item but adds others, the cursor goes to the first new item (because the cursor is `null` only when no items remain).
- ASSUMED: a stored cursor that names no item, or is `null` while there are items, is `stored_data_invalid` (because the scope says a cursor must name an item).
- ASSUMED: an edit raises `state_version` only when the stored state actually changes (because the scope raises both only when an edit "has to adjust the state").
- ASSUMED: an edit that names another kind gets 409 `wrong_kind` (because a kind never changes and §3.6 has that code).
- ASSUMED: unarchiving a primitive is allowed inside an archived system and clears only its own flag (because §3.3 refuses every write "except unarchive", as for sub-systems).
- ASSUMED: without `include_archived`, `GET /systems/{id}` lists no primitives of an archived system (because it already lists none of its sub-systems).
