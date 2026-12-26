# Systems framework

How MILES holds the owner's systems as data (ML-02). The package is `miles.systems`, its tables are in `miles.db.systems` and its routes in `miles.api.systems`. Its screens are in `frontend/src/sections/systems/`. The design for what isn't built yet is in the [epic scope](../plan/epics/issue-3-systems-framework/scope.md). Primitives, state actions, export and import are not built yet.

## Model

- A **system** has a `name` (1 to 120 characters after trimming) and a `description` (up to 2000, kept as sent). Names needn't be unique. Text with NUL or half a surrogate pair is refused, because SQLite can't store it faithfully.
- A **sub-system** is a system with a `parent_id`. There is one level only, and a system's parent never changes.
- Every system has a `uid`, 32 lower-case hex characters made by the server.
- **Archiving** sets `archived_at`. An archived system hides its sub-systems, which keep their own flag. A system that is archived, itself or through its parent, refuses every write except unarchive. That includes adding a sub-system and being made active.
- **Unarchiving** clears only the system's own flag. A sub-system of an archived system can be unarchived, but stays hidden until its parent is. Unarchiving a system that isn't archived succeeds and only raises its version.
- The **active time system** is one pointer. It holds a top-level system that isn't archived, or nothing. The active system can't be archived.
- Order is creation order.
- Nothing is ever deleted. The pointer's table allows only the row with id 1, so that row is changed, never deleted and added again: a new row would get id 2 and be refused.

## API

All paths are under `/api`. Bodies and answers are JSON, and times are ISO 8601 UTC.

```text
System { id, uid, parent_id, name, description, archived_at, version,
         is_active, created_at, updated_at }
```

| Method and path | Body | Answer |
|---|---|---|
| `GET /systems?include_archived=false` | | `{ systems: [System] }`, every level, flat |
| `POST /systems` | `{ name, description?, parent_id? }` | 201, `System` |
| `GET /systems/{id}?include_archived=false` | | `{ system, sub_systems: [System], primitives: [] }` |
| `PUT /systems/{id}` | `{ expected_version, name, description }` | `System` |
| `POST /systems/{id}/archive` | `{ expected_version }` | `System` |
| `POST /systems/{id}/unarchive` | `{ expected_version }` | `System` |
| `GET /active-system` | | `{ system_id }`, an id or null |
| `PUT /active-system` | `{ system_id }`, an id or null | `{ system_id }` |

`GET /systems/{id}` answers for an archived system too; `include_archived` filters only its sub-systems.

**Versions.** A change to a system names the `version` the caller read, as `expected_version`. If the system has changed since, nothing is written and the answer is 409 `stale_write`: read again, then write. An old version is reported as `stale_write` even when another rule would refuse the write too. The active pointer has no version, so the last write wins.

**Errors** use the MILES body (`{detail, code, errors?}`) and repeat nothing the caller sent.

| Status | Code | When |
|---|---|---|
| 404 | `not_found` | no system has the id, the parent's included |
| 409 | `stale_write` | `expected_version` isn't the current one |
| 409 | `archived` | a write to an archived system |
| 409 | `system_is_active` | archiving the active system |
| 409 | `not_top_level` | a sub-system as a parent or as the active system |
| 422 | `validation_failed` | a wrong or missing value; `errors` names each field |

## Pages

The list page is `/systems` and a system's own page, also for a sub-system, is `/systems/:systemId`. Both are in `frontend/src/sections/systems/`, with their shared heading and error wording in `shared.tsx`. The API's types and calls are in `frontend/src/api/systems.ts`.

- **The server is the only validator.** A 422 message goes beside the field it names, and one that matches no field goes above the form.
- **One write at a time per page.** Another press while one is on its way is ignored, or it would send a version that has just been used.
- **A 409 loads the page again and never repeats the change.** Only fields the owner has changed are held on the page; the others follow the server. So after a `stale_write` on a save, typed text stays, the rest takes the newer values, and the owner saves again. If the system or its parent was archived elsewhere, the typed text stays in read-only fields and the message says it's unsaved.
- **A sub-system's page also loads its parent**, because an archived parent refuses every write and the sub-system's own `archived_at` doesn't show it. Such a page offers no change at all, not even unarchive, which would change nothing visible.
- **Unsaved name and description edits are dropped** when the page is left, and when the system is archived from that page.
- **Archive asks in place**, with focus on "cancel". The buttons there ignore a held Enter, which could otherwise work the button that focus has just moved to.
- **"Go to Systems" has no shortcut**, because these are setup screens, not frequent actions.
- The active time system's help text says it's separate from the system document, because Chat still answers from that document.

## Examples file

`frontend/src/api/systems.examples.json` holds invented examples of the API's objects. A backend test validates each with the real schema and checks that it dumps the same JSON. The file is an object keyed by part, starting with `system`. A new part also needs a line in `SCHEMAS` in `tests/test_systems_examples.py`. `frontend/src/api/systems.test.ts` checks the `System` type against it for missing and extra keys.
