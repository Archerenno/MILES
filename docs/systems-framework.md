# Systems framework

How MILES holds the owner's systems as data (ML-02). The package is `miles.systems`, its tables are in `miles.db.systems` and its routes in `miles.api.systems`. Its screens are in `frontend/src/sections/systems/`. The design for what isn't built yet is in the [epic scope](../plan/epics/issue-3-systems-framework/scope.md). Rotation is the only kind of primitive so far. The other kinds, export and import are not built yet.

## Model

- A **system** has a `name` (1 to 120 characters after trimming) and a `description` (up to 2000, kept as sent). Names needn't be unique. Text with NUL or half a surrogate pair is refused, because SQLite can't store it faithfully.
- A **sub-system** is a system with a `parent_id`. There is one level only, and a system's parent never changes.
- Every system has a `uid`, 32 lower-case hex characters made by the server.
- **Archiving** sets `archived_at`. An archived system hides its sub-systems, which keep their own flag. A system that is archived, itself or through its parent, refuses every write except unarchive. That includes adding a sub-system and being made active.
- **Unarchiving** clears only the system's own flag. A sub-system of an archived system can be unarchived, but stays hidden until its parent is. Unarchiving a system that isn't archived succeeds and only raises its version.
- The **active time system** is one pointer. It holds a top-level system that isn't archived, or nothing. The active system can't be archived.
- Order is creation order.
- Nothing is ever deleted. The pointer's table allows only the row with id 1, so that row is changed, never deleted and added again: a new row would get id 2 and be refused.

## Primitives

A **primitive** belongs to one system or sub-system. It has a `uid`, a `name` (1 to 120 characters after trimming), `notes` (up to 2000, kept as sent), a `kind` that never changes, a definition and a state. Primitives are listed in creation order. Archiving works as for systems: an archived primitive, or one in an archived system or sub-system, refuses every write except unarchive, which clears only its own flag.

### Rules every definition follows

- `kind` (the union's tag) and `schema_version` (the integer 1) are at the top. Unknown fields are refused at every level. Types are strict: `"3"` isn't a number, `1` isn't a boolean and `true` isn't a version.
- **Item id:** `^[a-z0-9][a-z0-9_-]{0,39}$`, supplied by the client, unique across the whole definition. State refers to ids, never positions.
- **Label:** 1 to 200 characters after trimming. **Text:** 1 to 2000, kept as sent. **Clock:** `HH:MM`, `00:00` to `23:59`, local time, never evaluated. None may hold NUL or half a surrogate pair.
- A list holds at most 200 entries.

The shared types are in `miles.systems.definitions`. A new kind is a module like `miles.systems.rotation`, an entry in `KINDS` and a member of `AnyDefinition` (both in `miles.systems.kinds`), and no table. The entry gives its definition and state schemas, the first state, whether a stored state fits a definition, how an edit adjusts the state, and the derived values. A kind's definition subclasses `Definition`, types the id of each item it defines as `ItemId` and a reference to one as `ItemRef`, and has no field named like its own tag.

A **state action** of a kind is a pure function in the kind's module that takes the definition and state and returns the new state and a result, or raises a refusal. A function in `miles.systems.service` passes it to `_change_state`, and a thin route calls that. `_change_state` takes the write lock before it reads, because an edit can change the definition, such as an item's availability, without raising `state_version`. It refuses in the order `not_found`, `stale_write`, `archived`, `wrong_kind`, then the kind's own refusals.

### `rotation`

```json
{
  "kind": "rotation",
  "schema_version": 1,
  "items": [{ "id": "item-a", "label": "Item A", "available": true }]
}
```

Every field is required. State is `{ "cursor_item_id": "item-a" }`, the item whose turn it is, or `null` when there are no items. A new rotation's cursor is its first item, available or not. `derived` is `{ "next_item_id" }`: the first available item from the cursor on, wrapping once, or null.

An edit leaves the cursor on its item wherever that moved. If the item was removed, the cursor goes to the first item that followed it in the old order and still exists, wrapping. If none of the old items is left, it goes to the new first item, or `null` without items. Items added to an empty rotation put it on the first.

Two state actions move the cursor. Each is a pure function of the definition and state.

| Action | Effect | `result` |
|---|---|---|
| `advance` | The `next_item_id` item was done. If it is the cursor's item, the cursor moves to the item after it. If it is a later one, because the cursor's item is unavailable, the cursor stays, and each further `advance` does the same item again until that changes or the item is skipped. | `{ done_item_id, cursor_moved, wrapped }` |
| `skip` | The cursor moves to the item after it, whether or not either is available. | `{ skipped_item_id, wrapped }` |

`wrapped` is true when the cursor goes from the last item to the first. With one item, both actions leave the cursor on it, `cursor_moved` is false and `wrapped` is true. Without items both are refused with `rotation_empty`. Without an available item, `advance` is refused with `no_available_item` and `skip` still works.

The action rules take no request argument. The only request field, `expected_state_version`, is checked by the service, not the rules. `wrong_kind` for an action can't happen through the app yet, because rotation is the only kind; the manual test in `docs/manual-tests/rotation-actions.md` (row 12) changes the database by hand to reach it.

## API

All paths are under `/api`. Bodies and answers are JSON, and times are ISO 8601 UTC.

```text
System { id, uid, parent_id, name, description, archived_at, version,
         is_active, created_at, updated_at }
Primitive { id, uid, system_id, kind, name, notes, definition, state, derived,
            definition_version, state_version, archived_at, created_at, updated_at }
```

| Method and path | Body | Answer |
|---|---|---|
| `GET /systems?include_archived=false` | | `{ systems: [System] }`, every level, flat |
| `POST /systems` | `{ name, description?, parent_id? }` | 201, `System` |
| `GET /systems/{id}?include_archived=false` | | `{ system, sub_systems: [System], primitives: [Primitive] }` |
| `PUT /systems/{id}` | `{ expected_version, name, description }` | `System` |
| `POST /systems/{id}/archive` | `{ expected_version }` | `System` |
| `POST /systems/{id}/unarchive` | `{ expected_version }` | `System` |
| `POST /systems/{id}/primitives` | `{ name, notes?, definition }` | 201, `Primitive` |
| `GET /primitives/{id}` | | `Primitive` |
| `PUT /primitives/{id}` | `{ expected_definition_version, name, notes, definition }` | `Primitive` |
| `POST /primitives/{id}/archive` | `{ expected_definition_version }` | `Primitive` |
| `POST /primitives/{id}/unarchive` | `{ expected_definition_version }` | `Primitive` |
| `POST /primitives/{id}/rotation/advance` | `{ expected_state_version }` | `{ primitive, result }` |
| `POST /primitives/{id}/rotation/skip` | `{ expected_state_version }` | `{ primitive, result }` |
| `GET /active-system` | | `{ system_id }`, an id or null |
| `PUT /active-system` | `{ system_id }`, an id or null | `{ system_id }` |

`GET /systems/{id}` answers for an archived system too; `include_archived` filters its sub-systems and primitives. Without it, an archived system lists neither.

**Versions.** A change to a system names the `version` the caller read, as `expected_version`. If the system has changed since, nothing is written and the answer is 409 `stale_write`: read again, then write. An old version is reported as `stale_write` even when another rule would refuse the write too. The active pointer has no version, so the last write wins.

A primitive has two counters. `definition_version` guards its name, notes, definition and archive flag: `PUT /primitives/{id}`, `archive` and `unarchive` take it, as `expected_definition_version`. `state_version` guards its state: `rotation/advance` and `rotation/skip` take it, as `expected_state_version`. A state action raises only `state_version`, also when the cursor stays, so it doesn't make an open edit stale. An edit that has to move the state raises both.

A stored row whose kind, `schema_version` or shape the code doesn't know, or whose state doesn't fit its definition (a cursor that names no item), is answered with 500 `stored_data_invalid`, which repeats no value. Listing a system that holds such a primitive fails too.

**Errors** use the MILES body (`{detail, code, errors?}`) and repeat nothing the caller sent.

| Status | Code | When |
|---|---|---|
| 404 | `not_found` | no system or primitive has the id, a parent's included |
| 409 | `stale_write` | the expected version the route takes isn't the current one |
| 409 | `archived` | a write to an archived system or primitive, or inside an archived system |
| 409 | `wrong_kind` | an edit that names another kind, or an action the primitive's kind doesn't have |
| 409 | `rotation_empty` | `advance` or `skip` on a rotation without items |
| 409 | `no_available_item` | `advance` when no item is available |
| 409 | `system_is_active` | archiving the active system |
| 409 | `not_top_level` | a sub-system as a parent or as the active system |
| 422 | `validation_failed` | a wrong or missing value; `errors` names each field, such as `["definition", "items", 1, "id"]` |
| 500 | `stored_data_invalid` | a stored primitive can't be read |

## Pages

The list page is `/systems` and a system's own page, also for a sub-system, is `/systems/:systemId`. A new primitive is at `/systems/:systemId/primitives/new/:kind` and an existing one at `/systems/:systemId/primitives/:primitiveId`. All are in `frontend/src/sections/systems/`, with their shared heading, archive buttons and error wording in `shared.tsx`. The API's types and calls are in `frontend/src/api/systems.ts`.

- **A system's page lists its primitives**, each with its kind and a one-line summary. If one can't be read, `GET /systems/{id}` answers 500, so the system's page, its sub-systems' pages and its primitives' pages show only the error.
- **The server is the only validator.** A 422 message goes beside the field it names, and one that matches no field goes above the form.
- **One write at a time per page.** Another press while one is on its way is ignored, or it would send a version that has just been used. State actions are the exception: they are held to one at a time for each primitive, so two rotations don't wait for each other, and one can run beside a save.
- **A 409 loads the page again and never repeats the change.** On a system's page, only fields the owner has changed are held on the page; the others follow the server. So after a `stale_write` on a save, typed text stays, the rest takes the newer values, and the owner saves again. If the system or its parent was archived elsewhere, the typed text stays in read-only fields and the message says it's unsaved.
- **A sub-system's page also loads its parent**, because an archived parent refuses every write and the sub-system's own `archived_at` doesn't show it. Such a page offers no change at all, not even unarchive, which would change nothing visible.
- **A system's unsaved name and description edits are dropped** when the page is left, and when the system is archived from that page. A primitive's unsaved edits are kept in memory until they are saved or dropped, or the window is reloaded or closed.
- **Archive asks in place**, with focus on "cancel". The buttons there ignore a held Enter, which could otherwise work the button that focus has just moved to.
- **"Go to Systems" has no shortcut**, because these are setup screens, not frequent actions.
- The active time system's help text says it's separate from the system document, because Chat still answers from that document.

### Primitive editors

`PrimitivePage.tsx` serves new and existing primitives of every kind. It owns the name, notes, saving, errors, drafts and archiving, and shows the kind's editor from `editors/registry.ts`. **To add a kind to the UI**, add its definition type to the `Definition` union in `frontend/src/api/systems.ts`, one file in `editors/` holding a `KindEditor` (label, empty definition, one-line summary, editor, and for a kind with state a `StatePanel`) and an entry in the registry. A `StatePanel` shows the current value and its actions on both the system page and the primitive page; `stateActions.tsx` holds what every panel shares. `editors/rotation.tsx` is the example.

- **A save sends the whole definition**, with the `definition_version` the edits began from.
- **Error placement:** an editor spreads `field("items", item.id, "label")` onto the form part for that path. An item is named by its id, never its position, so a message stays with its row when rows move. The first field with a message takes focus, and a message without a field is listed at the top.
- **Drafts** are in `drafts.ts`, keyed by primitive, or by system and kind for a new one. They are never put in browser storage, because definitions are private. While any draft exists, reloading or closing the page asks first (`beforeunload`). Edits that match what is stored are no draft.
- **Stale edits:** when the stored version is newer than the one a draft began from, the page keeps the draft and swaps "save" for "save again", which replaces the newer version, and "load latest", which drops the draft. Enter still sends the old version, so it can't overwrite by accident.
- **Archiving keeps unsaved edits**, shown read-only until the primitive is unarchived.
- **State actions leave drafts alone**, because they raise only `state_version`. Any 409 on one loads the page again, since each can mean the page is out of date, and the action is never sent again by itself. An action's answer older than what is shown is ignored (`newest` in `stateActions.tsx`).
- **A rotation shows only the next item on the system page**, also while its turn is held by an unavailable item. The message after an action names the primitive and the item, and its own page shows the cursor too.
- **`advance` and `skip` have no global shortcut.** Enter or Space on the focused button works them, focus stays there, and a held key counts once.
- **Editing a primitive isn't in the action registry**, because it's occasional and Enter already saves.

## Examples file

`frontend/src/api/systems.examples.json` holds invented examples of the API's objects. A backend test validates each with the real schema and checks that it dumps the same JSON. The file is an object keyed by part, such as `system`, `rotation_definition` and `primitive`. A new part also needs a line in `SCHEMAS` in `tests/test_systems_examples.py`. `frontend/src/api/systems.test.ts` checks the `System`, `Primitive`, `RotationDefinition`, `RotationState`, `RotationDerived`, `AdvanceAnswer` and `SkipAnswer` types against it for missing and extra keys.
