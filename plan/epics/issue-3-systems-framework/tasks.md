# ML-02 Systems framework: Tasks

Scope: plan/epics/issue-3-systems-framework/scope.md

## T1: API foundations: MILES error shape, settings for routes, /docs and /redoc off, engine hides statement values
- Depends on: none
- Risk: med
- Issue: #109

### Description
Gives every later route in this epic the shared API pieces that don't exist on `main` yet (scope §3.1, §3.2, §3.6). Nothing about systems is built here.

Delivers:
- `src/miles/api/errors.py`: the body `{detail, code, errors?}` and a handler for FastAPI's `RequestValidationError`, installed by `create_app`. Answers 422 `validation_failed`. `loc` drops the leading `body` and a tagged union's tag segment. `input`, `ctx` and `url` are dropped, and no message quotes a value.
- `app.state.settings = settings` in `create_app`, and `SettingsDep` in `src/miles/api/deps.py`, following `EngineDep`.
- `/docs` and `/redoc` turned off; `/openapi.json` stays.
- `hide_parameters=True` in `create_db_engine`.

Acceptance:
- A test route with a body model (including a tagged union) returns the MILES shape on bad input, with no input value anywhere in the answer.
- `health.py`'s existing error answer is unchanged.
- The tests in `tests/test_api_health.py` and `tests/test_api_ui.py` that require `/docs` and `/redoc` now require that they're gone.
- A test shows a database error from the app's engine doesn't contain the statement's values.
- README "Backend conventions" describes the error shape and `SettingsDep`. The matching `docs/TODO.md` entries are closed.

### Start prompt
Plan one PR for the shared API foundations of ML-02 (issue #3). Read `plan/epics/issue-3-systems-framework/scope.md` §2.3, §2.6, §3.1 ("Settings for routes", "Check `main` first"), §3.2 (the engine decision), §3.6 ("Error shape", "API documentation pages"), §6.2 items 9 to 11.

Key files: `src/miles/api/app.py`, `src/miles/api/deps.py`, `src/miles/api/health.py`, `src/miles/db/engine.py`, `tests/test_api_health.py`, `tests/test_api_ui.py`, `tests/test_api_imports.py`, `README.md`, `docs/TODO.md`.

Constraints: first check `main` for an error shape or `SettingsDep` added by #17 or #6, and use it if it exists. `miles.api` may import only `miles.config`, `miles.db` and itself. Routes are plain `def`. No new dependency and no new setting. Synthetic data only; never open `private/` or `.env`. `npm run check` must pass.

Not part of this task: the handler for the systems service's own error type and every other code in the §3.6 table (T4), the frontend `ApiError` (T7), any table (T3), the private file helpers (T2).

## T2: Move the private folder check and atomic write into miles.privatefiles
- Depends on: none
- Risk: med
- Issue: #110

### Description
The export in T24 needs `check_private_dir` and an atomic file write, but both live in `miles.extract`, which the app can't import (scope §2.4, §3.1 "Moving the helpers"). This task moves them, with no change in behaviour.

Delivers `src/miles/privatefiles.py`, importing only `miles.config` from `miles`:
- `check_private_dir(private_dir, repo_root)`, moved from `src/miles/extract/__main__.py`.
- `write_bytes_atomic(path, data) -> "written" | "unchanged"`, the write logic of `write_staging` in `src/miles/extract/staging.py`: temporary file in the same folder, `fsync`, `os.replace`, no write when the bytes are equal, and a failed write keeps the old file and removes the temporary one.

`miles.extract` keeps its current names as thin callers or re-exports.

Acceptance:
- Every existing `tests/test_extract_*.py` test passes unchanged (scope §6.7 item 42).
- New tests cover both helpers directly against `tmp_path`: written, unchanged, a failed replace, an unsafe folder.
- A guard test pins that `miles.privatefiles` imports only `miles.config` from `miles`.
- `docs/extract-package.md` and the `docs/TODO.md` entry about other users of `private_dir` are updated.

### Start prompt
Plan one PR that moves two helpers out of `miles.extract` for ML-02 (issue #3). Read `plan/epics/issue-3-systems-framework/scope.md` §2.4, §3.1 ("Moving the helpers", "Check `main` first"), §6.7 item 42.

Key files: `src/miles/extract/__main__.py` (`check_private_dir`), `src/miles/extract/staging.py` (`write_staging`, `to_json_bytes`), `tests/test_extract_staging.py`, `tests/test_extract_command.py`, `tests/test_extract_guard.py`, `tests/conftest.py` (`imported_names`).

Constraints: check `main` first in case #17 or #6 already moved them. Behaviour of `miles.extract` must not change, and its tests must not be edited to make them pass. Tests write only under `tmp_path`. Synthetic data only; never open `private/` or `.env`. No new dependency. `npm run check` must pass.

Not part of this task: any export or import code, the exports folder, or any route (T24 to T26).

## T3: Storage: the four systems tables and the epic's single Alembic revision
- Depends on: none
- Risk: med
- Issue: #111

### Description
Creates the storage for the whole epic in one revision (scope §3.2), so parallel epics can collide on migration heads only once (§6.5). Tables only: no validation, no logic, no service.

Delivers:
- `src/miles/db/systems.py` with `system`, `system_primitive`, `ledger_entry` and `active_system`, exactly the columns of the §3.2 table. All subclass `MilesModel` and set `sqlite_autoincrement`. `UTCDateTime` for datetimes, JSON columns not nullable, no composite constraints, a named check constraint keeping `active_system` to one row with `id` 1.
- The module imported in `src/miles/db/models.py`.
- One autogenerated revision on top of `main`'s head at that moment, read closely, with a working `downgrade`. Its text is pasted in the PR description.

Acceptance:
- `tests/test_migrations_layout.py` passes unchanged (one head, drift check, full downgrade).
- A test checks the upgraded database's table definitions contain `AUTOINCREMENT`.
- A test checks `src/miles/migrations/env.py` loads `miles.db.models`.
- A test checks a request's session doesn't commit by itself, after a normal answer and after an error.
- `tests/test_db_base.py::test_registry_registers_no_tables` and `tests/test_db_migrate.py::test_second_call_changes_nothing` are changed on purpose.
- README "Backend conventions" covers the first tables. The `docs/TODO.md` entries waiting for "the first table" are closed or updated (§7).

### Start prompt
Plan one PR that adds the four storage tables of ML-02 (issue #3) and their one Alembic revision. Read `plan/epics/issue-3-systems-framework/scope.md` §2.2, §2.6, §3.2, §6.1, §6.5, §6.7 items 34 and 47.

Key files: `src/miles/db/base.py`, `src/miles/db/models.py`, `src/miles/db/migrate.py`, `src/miles/migrations/env.py`, `src/miles/migrations/versions/`, `tests/test_migrations_layout.py`, `tests/test_db_base.py`, `tests/test_db_migrate.py`, `tests/test_db_imports.py`, README "Writing a migration".

Constraints: check `main` for tables with the same names and for a newer migration head before writing the revision; if another revision merges first, re-point this one. `miles.db` may import only `miles.config` and itself. Tests read back through a new session. Checks of the whole metadata run in a subprocess. The revision moves no rows. Synthetic data only; never open `private/` or `.env`. `npm run check` must pass.

Not part of this task: pydantic schemas, compare-and-set updates, any service function or route (T4 onward), and `hide_parameters` on the engine (T1).

## T4: miles.systems service and the systems and active-system routes
- Depends on: T1, T3
- Risk: med
- Issue: #112

### Description
First working slice of the framework: systems, sub-systems, archiving and the active time system, through a Python service and HTTP (scope §3.1, §3.3, §3.6). No primitives yet.

Delivers:
- `src/miles/systems/` (no FastAPI import): the service error type with a status and a `code`, the only code that reads or writes the systems tables, `uid` creation, and compare-and-set writes on `system.version` as one conditional `UPDATE`.
- `src/miles/api/systems.py`, registered in `src/miles/api/router.py`: `GET/POST /systems`, `GET/PUT /systems/{id}`, archive and unarchive, `GET/PUT /active-system`. `GET /systems/{id}` returns `primitives: []` for now.
- A handler in `src/miles/api/errors.py` that answers the service error in the MILES shape.
- Import rules: `tests/test_api_imports.py` allows `miles.systems`. New guard tests: `miles.systems` imports only `miles.config`, `miles.db`, `miles.privatefiles` and itself, never `fastapi`; nothing in `miles.api` imports `miles.db.systems`.
- `frontend/src/api/systems.examples.json` started with one `System` example, and a backend test that validates it and dumps the same JSON (§3.8).
- `docs/systems-framework.md` started (the model and these routes). README "API" bullet about the feature-package layer and compare-and-set writes.

Acceptance: the rules of §3.3 hold (name and description limits, one level of sub-systems, the parent can't change, archived systems refuse writes except unarchive, the active system is top-level and not archived and can't be archived). Codes `not_found`, `stale_write`, `archived`, `system_is_active`, `not_top_level` and `validation_failed` are returned as §3.6 says. Two requests with the same expected version change the row once; the second gets 409. No row is ever deleted.

### Start prompt
Plan one PR that adds the `miles.systems` package with systems and the active-system pointer for ML-02 (issue #3). Read `plan/epics/issue-3-systems-framework/scope.md` §2.3, §3.1, §3.2 (versions), §3.3, §3.6, §3.8, §3.10.

Key files: `src/miles/db/systems.py`, `src/miles/api/errors.py`, `src/miles/api/deps.py`, `src/miles/api/router.py`, `src/miles/api/health.py` (route style), `tests/test_api_imports.py`, `tests/conftest.py`.

Constraints: routes are thin (parse, call the service, commit, shape the answer) and plain `def`. The service takes "now" only from `miles.db.base.utc_now`. Stale-write tests use two sessions. Error messages are fixed texts with no values. Synthetic data only; never open `private/` or `.env`. No new dependency. `npm run check` must pass.

Not part of this task: primitives, schemas for any kind, state actions (T5, T6), export and import (T24, T25), any frontend code beyond the examples file (T7 to T9).

## T5: Primitive API and the rotation definition (create, read, edit, archive)
- Depends on: T4
- Risk: med
- Issue: #113

### Description
Adds primitives to the service and API with the first kind, rotation, as the only member of the definition union (scope §3.4, §3.5, §3.6). This sets the pattern every later kind follows.

Delivers:
- In `miles.systems`: the shared definition rules (strict types, unknown fields rejected, item id pattern and uniqueness across the definition, Label, Text, Clock, at most 200 entries a list), a tagged union on `kind`, and the `rotation` definition and state schemas.
- Service functions and routes: `POST /systems/{id}/primitives`, `GET /primitives/{id}`, `PUT /primitives/{id}`, archive and unarchive. `GET /systems/{id}` now lists primitives.
- Stored JSON is replaced, never changed in place. `definition_version` and `state_version` as compare-and-set; an edit that adjusts state checks and raises both.
- Rotation specifics: a new rotation's cursor is its first item (or `null`); the edit rule for the cursor in the §3.5 table; `derived.next_item_id`.
- A stored row with an unknown `schema_version` or shape answers 500 `stored_data_invalid` with no values.
- `systems.examples.json` gains a rotation definition, state and `Primitive` example, checked by the backend test. `docs/systems-framework.md` gains the shared rules and rotation.

Acceptance: an invalid definition (unknown field, duplicate item id, wrong type, bad `schema_version`) gets 422 with `loc` pointing into `definition` and no tag segment, and nothing is stored. An edit survives a restart. Writes to an archived primitive, or one in an archived system, get 409 `archived`. Every cursor edit case in §3.5 is tested.

### Start prompt
Plan one PR that adds the generic primitive API and the rotation definition for ML-02 (issue #3). Read `plan/epics/issue-3-systems-framework/scope.md` §2.2 (probed JSON behaviour), §3.2, §3.3, §3.4 (shared rules and `rotation`), §3.5 ("Editing a definition that has state"), §3.6, §3.8.

Key files: `src/miles/systems/`, `src/miles/api/systems.py`, `src/miles/api/errors.py`, `src/miles/db/systems.py`, `frontend/src/api/systems.examples.json`, `docs/systems-framework.md`.

Constraints: every rule is checked by the pydantic model so each failure is a 422 in the same shape. State refers to item ids, never positions. Design the union and the per-kind hooks (initial state, state adjustment on edit, derived values) so adding a kind adds a schema and no table. Tests read back through a new session. Synthetic data only; never open `private/` or `.env`. `npm run check` must pass.

Not part of this task: the `advance` and `skip` actions (T6), the other ten kinds (T12 to T23), any UI (T10).

## T6: Rotation state actions: advance and skip
- Depends on: T5
- Risk: low
- Issue: #114

### Description
Makes the rotation usable through the API by adding its two state actions (scope §3.5 "Rotation", §3.6). It also sets the pattern for state actions of later kinds: a pure transition function plus a thin route.

Delivers:
- Pure functions in `miles.systems` (definition, state and request in; new state and result out) for `advance` and `skip`.
- `POST /primitives/{id}/rotation/advance` and `…/rotation/skip`, compare-and-set on `state_version`, answering `{ primitive, result }` as in §3.6.
- 409 `wrong_kind` when the primitive isn't a rotation.
- `docs/systems-framework.md`: the two actions, and which version counter each route takes (§6.7 item 36).

Acceptance (scope §1.4 items 3 and 7):
- Three items advance A, B, C, A, reporting the wrap.
- With B unavailable and the cursor on B, `next_item_id` is C, and advancing leaves the cursor on B with `cursor_moved` false.
- Skipping moves the cursor from B to C, whether or not the item is available.
- No items: 409 `rotation_empty` for both. No available item: 409 `no_available_item` for advance, and skip still works. One item: both leave the cursor and report a wrap.
- Two requests with the same `expected_state_version` change the state once; the second gets 409 `stale_write`.
- A state action doesn't change `definition_version`.

### Start prompt
Plan one PR that adds the rotation's `advance` and `skip` actions for ML-02 (issue #3). Read `plan/epics/issue-3-systems-framework/scope.md` §3.2 (versions), §3.5 ("Rotation" with its edge cases), §3.6 (routes and codes), §6.7 item 37, §1.4 items 3 and 7.

Key files: `src/miles/systems/` (the rotation schema and the compare-and-set helper from T5), `src/miles/api/systems.py`, `docs/systems-framework.md`.

Constraints: the transitions are pure functions tested without a database, plus route tests. No AI and no randomness (CLAUDE.md hard rule 2). The stale-write test uses two sessions. Routes are plain `def`. Synthetic data only; never open `private/` or `.env`. `npm run check` must pass.

Not part of this task: changing availability (it's a definition edit, already in T5), any UI (T11), state actions for other kinds (T14, T17, T20).

## T7: Frontend foundations: error details in ApiError and sub-pages in the section registry
- Depends on: none
- Risk: low
- Issue: #115

### Description
Two small shared changes to the frontend shell that the Systems section needs and other epics will reuse (scope §3.9 "Sub-pages" and "Client").

Delivers:
- `ApiError` in `frontend/src/api/client.ts` gains `code`, `detail` and `errors`. They're filled when the error body is JSON in the MILES shape `{detail, code, errors?}` and left empty otherwise. `apiFetch` gets no other change.
- `Section` in `frontend/src/sections/registry.ts` gains an optional `routes` list of `{ path, component }` for pages below the section's own path. `App` registers them. The section's link in `frontend/src/shell/Shell.tsx` stays current on its sub-pages (no `end` for a section that has `routes`).

Acceptance:
- Client tests cover an error with the MILES body, with a body in FastAPI's old shape, and with a body that isn't JSON.
- An `App` test with a test section that has `routes` shows the sub-page and marks the section's link as current.
- Sections without `routes` behave as today: the existing "not found below a section" test passes unchanged for Home.
- README "Frontend conventions" describes both, and the matching `docs/TODO.md` entries are closed.

### Start prompt
Plan one PR with two frontend shell changes for ML-02 (issue #3). Read `plan/epics/issue-3-systems-framework/scope.md` §2.5, §2.6 (frontend tests), §3.6 ("Error shape"), §3.9 ("Sub-pages", "Client"), §3.1 ("Check `main` first").

Key files: `frontend/src/api/client.ts`, `frontend/src/api/client.test.ts`, `frontend/src/sections/registry.ts`, `frontend/src/App.tsx`, `frontend/src/App.test.tsx`, `frontend/src/shell/Shell.tsx`, `README.md`.

Constraints: check `main` first in case #17 or #6 already added either change, and use it if so. Tests stub `fetch` with `vi.stubGlobal` and import from `vitest`. No new dependency; `package-lock.json` stays out of the diff. `npm run check` must pass.

Not part of this task: the Systems section and its registry entry (T9), form parts and styles (T8), the backend error handlers (T1, T4).

## T8: Shared form parts, their styles and the form part of docs/design.md
- Depends on: none
- Risk: med
- Issue: #116

### Description
The app has no form, field or button building blocks (scope §2.5, §6.6 item 27). This task adds the shared parts every Systems page and editor uses, so the first-draft look lives in one place and can be reworked there after the owner sees it (§6.7 item 46).

Delivers in `frontend/src/forms/`:
- Text field, text area, number field, select and checkbox: native controls, styled, each with a visible label tied to it.
- A field error line tied to its field and announced, and a form error line.
- An outlined button as `docs/design.md` specifies.
- An ordered-list editor with add, remove, move up and move down. Alt+Up and Alt+Down move a row while focus is inside it. Focus follows the moved row; after a removal it goes to the next row or the add button; after an add it goes to the new row's first field. It can nest (the waterfall needs that later).
- In `frontend/src/styles.css`: the outline and line tokens, and the form styles of §3.9 "Look".
- In `docs/design.md`: a new part for forms, marked as a first draft the owner hasn't seen.

Acceptance:
- Component tests cover labels, error association, and every reorder, add and remove path with the focus rules, using the keyboard only.
- Controls are at least 44px high and text at least 15px. No raw colours, shadows or filled buttons.
- The PR includes screenshots of the parts with invented text, for the owner.

### Start prompt
Plan one PR that adds the shared form parts for ML-02 (issue #3). Read `plan/epics/issue-3-systems-framework/scope.md` §2.5 (design rules), §3.9 ("Editors", "Keyboard-first", "Look"), §4 items 6 to 8, §6.6 items 27 and 30, §6.7 item 46. Read `docs/design.md` in full.

Key files: `frontend/src/styles.css`, `frontend/src/fonts.ts`, `docs/design.md`, `frontend/src/sections/Home.tsx` (existing style use), new `frontend/src/forms/`.

Constraints: check `main` first for form styles added by #17 or #6, and build on them if they exist. No drag and drop, no form library, no new dependency. No global shortcut and nothing registered anywhere (#49 isn't built). Plain CSS with custom properties. Stylesheets aren't loaded in tests, so the look is shown by screenshots. Invented text only. `npm run check` must pass.

Not part of this task: any page, any API call, the 422-to-field mapping and the draft store (T10), a dialog component (none is built in this epic).

## T9: Systems section: list page and system page
- Depends on: T4, T7, T8
- Risk: med
- Issue: #117

### Description
The first Systems screens: the owner can create, view, edit and archive systems and sub-systems and set the active time system, with the keyboard alone (scope §3.9). Primitives come in T10.

Delivers:
- `frontend/src/api/systems.ts`: hand-written types and one function per systems and active-system route.
- A Systems entry in the section registry with sub-page routes, in `frontend/src/sections/systems/`.
- List page `/systems`: top-level systems with sub-systems indented, the active one marked, new system (a name and Enter), show archived.
- System page `/systems/:systemId`: edit name and description, set or clear active (top level only), archive or unarchive with the in-place "confirm archive" and "cancel" (focus on cancel), add a sub-system.
- An error boundary around the section's pages, with a plain message and a reload link.
- Opening a page moves focus to its heading. Status messages use a `role="status"` region that stays mounted.
- The UI says "active time system", with the help text of §3.9 "Naming".
- 422 messages shown beside the name or description field; a 409 `stale_write` refetches and tells the owner.

Acceptance: frontend tests, with `fetch` stubbed from `systems.examples.json`, cover each action, error display, the confirm flow, the error boundary and focus. "registers only Home" in `frontend/src/App.test.tsx` is changed on purpose. `docs/TESTING_AND_EVALUATION.md` gains a manual section, numbered after what's on `main` then. The PR includes screenshots with invented names.

### Start prompt
Plan one PR that adds the Systems section's list and system pages for ML-02 (issue #3). Read `plan/epics/issue-3-systems-framework/scope.md` §2.5, §2.7, §2.9 (PR #83 and section numbers), §3.3, §3.6, §3.8, §3.9, §4 items 6 to 8. Read `docs/design.md`.

Key files: `frontend/src/sections/registry.ts`, `frontend/src/sections/Home.tsx` (loading pattern), `frontend/src/api/client.ts`, `frontend/src/api/systems.examples.json`, `frontend/src/forms/`, `frontend/src/App.test.tsx`, `docs/TESTING_AND_EVALUATION.md`.

Constraints: use only the shared form parts and their styles; add none locally. Every action is a focusable native control. The server is the only validator. Types are checked against the examples file. No new dependency. Invented names only; never open `private/` or `.env`. `npm run check` must pass.

Not part of this task: the primitives list, primitive pages and editors (T10), state actions (T11), export and the import list (T26).

## T10: Primitive pages, the editor framework and the rotation editor
- Depends on: T5, T9
- Risk: med
- Issue: #118

### Description
Lets the owner add, view, edit and archive a rotation in the UI, and builds the editor framework that the other ten kinds plug into (scope §3.9).

Delivers:
- Client types and functions for the primitive routes, with a discriminated union on `kind` for definitions.
- System page: the primitives with kind and a one-line summary, and "add a primitive" by choosing a kind (only rotation exists).
- Pages `/systems/:systemId/primitives/new/:kind` and `/systems/:systemId/primitives/:primitiveId`, with archive and unarchive.
- Editor framework: a per-kind registry (editor, summary, empty definition); name and notes fields; save sends the whole definition; a 422 puts each message beside the field its `loc` names, moves focus to the first, and lists unmatched ones at the top; generated item ids that are never shown.
- Drafts in an in-memory store keyed by primitive (or system and kind for a new one), restored after leaving and returning; "unsaved changes"; a prompt before closing or reloading.
- Stale definition save: the draft is kept, a message explains, and the owner chooses "save again" or "load latest".
- The rotation editor: items with label and an available checkbox, using the ordered-list editor.

Acceptance: frontend tests cover save, each error display path, keyboard reordering with focus, draft restore, and both stale-write choices. The examples file is checked against the types. The manual section in `docs/TESTING_AND_EVALUATION.md` is extended. The PR includes screenshots with invented data.

### Start prompt
Plan one PR that adds the primitive pages, the shared editor framework and the rotation editor for ML-02 (issue #3). Read `plan/epics/issue-3-systems-framework/scope.md` §3.4 (shared rules and `rotation`), §3.6, §3.8, §3.9 (all of it), §4 items 6 to 8, §6.6 items 29 to 31, §6.7 items 35, 36 and 45.

Key files: `frontend/src/sections/systems/`, `frontend/src/api/systems.ts`, `frontend/src/api/systems.examples.json`, `frontend/src/forms/`, `docs/design.md`.

Constraints: the framework must let a later kind be added as one editor file plus a registry entry. Drafts stay in memory, never in browser storage. The server is the only validator. Use only the shared form parts. No new dependency. Invented data only; never open `private/` or `.env`. `npm run check` must pass.

Not part of this task: the advance and skip controls and the state panel (T11), editors for other kinds (T12 to T23), export and import (T26).

## T11: Rotation state in the UI: next item, advance and skip
- Depends on: T6, T10
- Risk: low
- Issue: #119

### Description
Completes the rotation end to end, which the issue requires before any other kind is built (scope §1.5). It also adds the state panel pattern the other three stateful kinds reuse.

Delivers:
- Client functions for the advance and skip routes.
- System page: a rotation shows its "next" item with advance and skip in place.
- Primitive page: a state panel showing the cursor item and the next item, with the same two actions.
- After an action, the result is shown in the mounted `role="status"` region (which item was done, whether the rotation wrapped).
- A 409 `stale_write` on a state action refetches and shows the current value with a short message. The action isn't repeated automatically.
- 409 `rotation_empty` and `no_available_item` are shown as plain messages.
- A state action doesn't disturb an open definition draft.

Acceptance:
- Advancing a rotation is one key press from the system page once the control has focus (scope §4 item 6).
- Frontend tests, stubbed from the examples file, cover advance, skip, the held cursor (the cursor item unavailable), the stale path and both 409 messages, with the keyboard only.
- The manual section in `docs/TESTING_AND_EVALUATION.md` covers the A, B, C, A check and the unavailable-item check of scope §1.4 item 3 with invented items.
- The PR includes screenshots.

### Start prompt
Plan one PR that adds the rotation's state controls to the UI for ML-02 (issue #3). Read `plan/epics/issue-3-systems-framework/scope.md` §1.4 item 3, §1.5, §3.5 ("Rotation"), §3.6 (the two routes), §3.9 ("System" and "Primitive" pages, "Stale writes"), §6.7 item 37.

Key files: `frontend/src/sections/systems/` (the system page, primitive page and kind registry from T10), `frontend/src/api/systems.ts`, `frontend/src/api/systems.examples.json`, `docs/TESTING_AND_EVALUATION.md`.

Constraints: build the state panel as a slot in the kind registry so mode, ledger and streak can add theirs. Send `expected_state_version`, not the definition version. Use only the shared form parts. No global shortcut. No new dependency. Invented data only; never open `private/` or `.env`. `npm run check` must pass.

Not part of this task: the backend actions (T6), state panels for other kinds (T15, T18, T20).

## T12: Priority waterfall primitive: schema and nested editor
- Depends on: T11
- Risk: low
- Issue: #120

### Description
Second kind in the required build order (scope §1.5): `waterfall`, definition only, with no state in this epic (§3.4 item 2).

Delivers:
- Backend: the `waterfall` definition schema added to the union. Every item has `id`, `label` and `items`. Sub-lists nest two levels below the top list, and an item at the second level must have empty `items`. Item ids are unique across the whole definition, at every level. State is `{}` and `derived` is `{}`.
- Frontend: the waterfall type, and an editor that nests the ordered-list editor to the allowed depth, with a summary line and a registry entry.
- `systems.examples.json` gains a waterfall definition and state, checked by both test suites. `docs/systems-framework.md` gains the kind.

Acceptance:
- Valid and invalid cases are tested: too deep, a duplicate id across levels, an unknown field, an over-long list. Each failure is a 422 with a `loc` naming the nested field.
- The editor shows such an error beside the right nested row.
- Reordering works by keyboard at every level, and focus follows the moved row.
- A waterfall can be created, edited and archived through the API and the UI.
- The PR includes a screenshot with invented lists.

### Start prompt
Plan one PR that adds the `waterfall` kind (schema and editor) for ML-02 (issue #3). Read `plan/epics/issue-3-systems-framework/scope.md` §3.4 (shared rules and item 2), §3.8, §3.9 ("Editors", "Keyboard-first"), §5 (the daily cursor and "top-most available item" are out of scope), §7 (the depth assumption).

Key files: `src/miles/systems/` (the union and rotation schema as the pattern), `frontend/src/sections/systems/` (kind registry, rotation editor), `frontend/src/forms/` (ordered-list editor), `frontend/src/api/systems.ts`, `frontend/src/api/systems.examples.json`, `docs/systems-framework.md`.

Constraints: no new table, column or revision. No state, no availability flag and no evaluation. Follow the pattern rotation set; don't change shared code beyond what nesting needs. No new dependency. Invented data only; never open `private/` or `.env`. `npm run check` must pass.

Not part of this task: any other kind, and export or import (T24 to T26).

## T13: Schedule template primitive: schema and editor
- Depends on: T12
- Risk: low
- Issue: #127

### Description
Third kind in the build order: `schedule_template`, definition only (scope §3.4 item 3).

Delivers:
- Backend: the schema with `blocks` (`id`, `name`, `start`, `end`) and `importance_order`. `start` is before `end`, and `end` may be `24:00`. Blocks don't overlap (one may start when another ends) and don't cross midnight. `importance_order` lists every block id exactly once. The service stores `blocks` sorted by `start`.
- Frontend: the type, and an editor with a list of blocks (name, start, end) and a second reorderable list for importance that stays in step as blocks are added and removed. A summary line and a registry entry.
- `systems.examples.json` gains the kind, checked by both suites. `docs/systems-framework.md` gains it.

Acceptance:
- Tests cover overlapping blocks, touching blocks (allowed), `end` before `start`, `24:00` as an end, a bad Clock string, and an `importance_order` with a missing, extra or repeated id. Each failure is a 422 with a useful `loc`.
- Stored blocks come back sorted by `start`.
- The editor shows the overlap error beside the block it names, and importance reorders by keyboard.
- The PR includes a screenshot with invented blocks.

### Start prompt
Plan one PR that adds the `schedule_template` kind (schema and editor) for ML-02 (issue #3). Read `plan/epics/issue-3-systems-framework/scope.md` §3.4 (shared rules, Clock, item 3), §3.8, §3.9 ("Editors"), §5, §7 (the importance and overlap assumption).

Key files: `src/miles/systems/` (the union and earlier kinds), `frontend/src/sections/systems/` (kind registry and editors), `frontend/src/forms/`, `frontend/src/api/systems.ts`, `frontend/src/api/systems.examples.json`, `docs/systems-framework.md`.

Constraints: times are local wall-clock strings, stored and compared as given and never turned into datetimes; no time zone. The rules across fields live in the pydantic model. No new table or revision. No new dependency. Invented data only; never open `private/` or `.env`. `npm run check` must pass.

Not part of this task: any other kind, anything that reads a template to plan a day (#18), and export or import (T24 to T26).

## T14: Mode primitive, backend: schema, current state and the set action
- Depends on: T13
- Risk: low
- Issue: #128

### Description
Fourth kind in the build order: `mode`, the second stateful kind (scope §3.4 item 4, §3.5 "Mode"). Backend only; the UI is T15.

Delivers:
- The `mode` definition schema: at least one state, each with `id`, `name`, `entry_triggers` and `rules` (lists of Text, stored and never evaluated).
- State `{ current_state_id, entered_at }`. A new mode starts in its first state, with `entered_at` as the server's time.
- A pure transition function and `POST /primitives/{id}/mode/set` with `{ expected_state_version, state_id }`, answering `{ primitive }`. Setting the state it's already in changes nothing except the version.
- The edit rule: an edit that removes the current state is refused with 409 `current_state_removed`.
- `systems.examples.json` gains the definition and state, checked by the backend test. `docs/systems-framework.md` gains the kind and its action.

Acceptance:
- Tests cover valid and invalid definitions (no states, a duplicate id, an over-long text).
- `set` to a known state, to an unknown state (422), on a primitive of another kind (409 `wrong_kind`), and with a stale version (409 `stale_write`).
- The refused edit stores nothing. An edit that renames or reorders states keeps the current one.
- `entered_at` is checked with a patched clock.

### Start prompt
Plan one PR that adds the `mode` kind to the backend for ML-02 (issue #3). Read `plan/epics/issue-3-systems-framework/scope.md` §3.4 (shared rules and item 4), §3.5 ("Mode" and the edit table), §3.6 (the route and codes), §3.8, §5, §7 (mode assumptions).

Key files: `src/miles/systems/` (the union, the rotation transition functions and per-kind hooks as the pattern), `src/miles/api/systems.py`, `frontend/src/api/systems.examples.json`, `docs/systems-framework.md`.

Constraints: triggers and rules are plain text and nothing evaluates them. The transition is a pure function; "now" comes only from `miles.db.base.utc_now`. Compare-and-set on `state_version`. No new table or revision. Synthetic data only; never open `private/` or `.env`. `npm run check` must pass.

Not part of this task: the mode editor and state panel (T15), cumulative or sticky stages and manual flags (#7), any other kind.

## T15: Mode primitive, UI: editor and current-mode panel
- Depends on: T14
- Risk: low
- Issue: #129

### Description
The UI half of `mode` (scope §3.9): the owner defines a mode's states and sets the current one.

Delivers:
- Client types for the mode definition and state, and a function for `mode/set`.
- The mode editor: a reorderable list of states, each with a name and two nested lists of text (entry triggers, rules). A summary line and a registry entry.
- A state panel on the primitive page, and the current value on the system page: the current state's name, when it was entered, and a control to set another state.
- 409 `current_state_removed` on save is shown as a plain message that tells the owner to set another state first; the draft is kept.
- A stale `set` refetches and shows the current value.

Acceptance:
- Frontend tests, stubbed from the examples file, cover save, 422 display on a nested text, setting the state by keyboard, the stale path and the refused edit.
- The examples file is checked against the types.
- The manual section in `docs/TESTING_AND_EVALUATION.md` gains a mode check.
- The PR includes screenshots with invented states.

### Start prompt
Plan one PR that adds the `mode` editor and state panel for ML-02 (issue #3). Read `plan/epics/issue-3-systems-framework/scope.md` §3.4 item 4, §3.5 ("Mode" and the edit table), §3.6, §3.9 ("Editors", "Keyboard-first", "Stale writes"), §4 items 6 to 8.

Key files: `frontend/src/sections/systems/` (kind registry, the rotation editor and its state panel as the pattern), `frontend/src/forms/`, `frontend/src/api/systems.ts`, `frontend/src/api/systems.examples.json`, `docs/TESTING_AND_EVALUATION.md`.

Constraints: use the state panel slot and the shared form parts; add no local styles for fields. Send `expected_state_version` for `set` and `expected_definition_version` for a save. The server is the only validator. No new dependency. Invented data only; never open `private/` or `.env`. `npm run check` must pass.

Not part of this task: backend changes (T14), evaluating triggers (#7), any other kind.

## T16: Ladder primitive: schema and editor
- Depends on: T15
- Risk: low
- Issue: #130

### Description
Fifth kind in the build order: `ladder`, definition only in this epic (scope §3.4 item 5).

Delivers:
- Backend: the schema with `climb_condition` and `reset_condition` (Text) and `steps` (at least one). Each step has `id`, `label` and `counters`, and each counter has `id`, `label` and `count` (an integer from 1 to 999). Order is the climbing order, lowest first. State is `{}`.
- Frontend: the type, and an editor with the two condition fields and a reorderable list of steps, each with a nested list of counters. A summary line and a registry entry.
- `systems.examples.json` gains the kind, checked by both suites. `docs/systems-framework.md` gains it.

Acceptance:
- Tests cover no steps, a `count` of 0 or 1000 or given as a string, a duplicate id between a step and a counter, and an unknown field. Each failure is a 422 with a `loc` into the nested field.
- The editor shows the error beside the right counter.
- Steps and counters reorder by keyboard with focus following.
- The PR includes a screenshot with invented steps.

### Start prompt
Plan one PR that adds the `ladder` kind (schema and editor) for ML-02 (issue #3). Read `plan/epics/issue-3-systems-framework/scope.md` §3.4 (shared rules and item 5), §3.8, §3.9 ("Editors"), §5 (climbing, resetting, current step and skip counts are out of scope), §7 (the state assumption marked review).

Key files: `src/miles/systems/` (the union and earlier kinds), `frontend/src/sections/systems/` (kind registry and editors), `frontend/src/forms/`, `frontend/src/api/systems.ts`, `frontend/src/api/systems.examples.json`, `docs/systems-framework.md`.

Constraints: no ladder state, no current step and no evaluation of the two conditions. No new table or revision. Follow the established kind pattern. No new dependency. Invented data only; never open `private/` or `.env`. `npm run check` must pass.

Not part of this task: any other kind, and export or import (T24 to T26).

## T17: Ledger primitive, backend: schema, entries, balance and rolling total
- Depends on: T16
- Risk: med
- Issue: #131

### Description
Sixth kind in the build order: `ledger`, whose state is its append-only entries (scope §3.4 item 6, §3.5 "Ledger"). Backend only; the UI is T18. #18 and #46 read this later.

Delivers:
- The `ledger` definition schema: `unit`, `accrual_rules`, `clearing_rules`, `window_days`, `cap`, with the integer ranges of §3.4. Stored state is `{}`.
- `POST /primitives/{id}/ledger/entries` (compare-and-set on `state_version`, 201, `{ primitive, entry }`) and `GET /primitives/{id}/ledger/entries?limit=&before_id=` (newest first, `limit` 1 to 200).
- Entry rules: a non-zero integer `amount` within the limit, `reason` of 1 to 500 characters, an optional `rule_id` that must name a rule of this ledger, and `occurred_at` defaulting to the server's time and never later than it.
- `derived`: `balance`, `rolling_total` and `entry_count`, summed in SQL on every read and never stored.
- Edit rule: changing `unit` while entries exist is refused with 409 `ledger_has_entries`. Removing a rule leaves old entries' `rule_id` as it was.
- `systems.examples.json` gains the definition and a `LedgerEntry`. `docs/systems-framework.md` gains the kind.

Acceptance (scope §1.4 item 4): with a 14-day window and entries 1, 13 and 15 days old, `rolling_total` counts the first two, `balance` all three, and the cap is returned. An entry exactly `window_days` old is outside. `rolling_total` is `null` without a window. Passing the cap refuses nothing. No float is accepted anywhere. Two adds with the same version store one entry. No route changes or removes an entry.

### Start prompt
Plan one PR that adds the `ledger` kind to the backend for ML-02 (issue #3). Read `plan/epics/issue-3-systems-framework/scope.md` §1.4 item 4, §3.2 (`ledger_entry`, versions), §3.4 item 6, §3.5 ("Ledger" and the edit table), §3.6, §4 item 9, §6.4 items 22 and 23, §6.7 item 38.

Key files: `src/miles/systems/`, `src/miles/db/systems.py` (`ledger_entry`), `src/miles/api/systems.py`, `frontend/src/api/systems.examples.json`, `docs/systems-framework.md`.

Constraints: the window is elapsed time (`window_days × 24` hours), with no time zone. Tests control time by patching `miles.db.base.utc_now`. No new table or revision; if a column turns out to be needed, add a new revision and never edit the merged one. Error messages never quote a reason or amount. Synthetic data only; never open `private/` or `.env`. `npm run check` must pass.

Not part of this task: the ledger UI (T18), cap enforcement and automatic accrual or clearing (#7), export of entries (T24).

## T18: Ledger primitive, UI: editor, balance panel and add-entry form
- Depends on: T17
- Risk: low
- Issue: #132

### Description
The UI half of `ledger` (scope §3.9): the owner defines a ledger, adds entries, and sees the balance and rolling total.

Delivers:
- Client types for the ledger definition, `derived` values and `LedgerEntry`, and functions for adding and listing entries.
- The ledger editor: unit, optional window and cap, and two reorderable lists of rules (label and optional usual amount). A summary line and a registry entry.
- A state panel on the primitive page: balance, rolling total (or nothing without a window), the cap, the newest entries with a way to load older ones, and an add-entry form that needs only an amount and a reason. Choosing a rule is optional and fills its usual amount (negative for a clearing rule). `occurred_at` defaults to now.
- The balance on the system page.
- 409 `ledger_has_entries` on save shown as a plain message with the draft kept. A stale add refetches, keeps what was typed and doesn't resend.

Acceptance:
- Frontend tests, stubbed from the examples file, cover save, 422 display, adding an entry by keyboard, a negative entry, paging, the stale path and the refused unit change.
- Orange is used only for errors and warnings.
- The manual section in `docs/TESTING_AND_EVALUATION.md` gains a ledger check with invented entries.
- The PR includes screenshots.

### Start prompt
Plan one PR that adds the `ledger` editor and state panel for ML-02 (issue #3). Read `plan/epics/issue-3-systems-framework/scope.md` §3.4 item 6, §3.5 ("Ledger"), §3.6, §3.9 ("Primitive" page, "Editors", "Stale writes"), §4 items 6 to 9. Read the lists and meters part of `docs/design.md`.

Key files: `frontend/src/sections/systems/` (kind registry, existing editors and state panels), `frontend/src/forms/`, `frontend/src/api/systems.ts`, `frontend/src/api/systems.examples.json`, `docs/TESTING_AND_EVALUATION.md`.

Constraints: whole numbers only; the number field rejects decimals. Amounts are shown with the ledger's unit. No editing or removing of an entry. Use the shared form parts and the state panel slot. No new dependency. Invented data only; never open `private/` or `.env`. `npm run check` must pass.

Not part of this task: backend changes (T17), cap warnings or enforcement (#7), any other kind.

## T19: Constraint primitive: schema and editor
- Depends on: T18
- Risk: low
- Issue: #133

### Description
Seventh kind in the build order: `constraint`, definition only (scope §3.4 item 7).

Delivers:
- Backend: the schema with `effect` (`prohibit` or `permit`), `subject` (Label) and `scope`, a tagged union on `type`:
  - `always`
  - `time`: `days` (a non-empty list of distinct values from `mon` to `sun`, stored in week order), `start` (Clock) and `end` (Clock or `24:00`). They differ. An `end` earlier than `start` means the window runs past midnight.
  - `condition`: a Text.
- Frontend: the type, and an editor with an effect select, a subject field and a scope type select that shows the matching fields (day checkboxes and two times, or a condition text area). A summary line and a registry entry.
- `systems.examples.json` gains the kind, checked by both suites. `docs/systems-framework.md` gains it.

Acceptance:
- Tests cover each scope type, days out of order (stored in week order), a repeated or empty `days`, `start` equal to `end`, an overnight window (allowed), an unknown scope type, and fields from one scope type sent with another.
- Each failure is a 422 whose `loc` has no union tag segment, so the editor can place it.
- Switching scope type in the editor keeps the draft valid and loses no other field.
- The PR includes a screenshot with an invented subject.

### Start prompt
Plan one PR that adds the `constraint` kind (schema and editor) for ML-02 (issue #3). Read `plan/epics/issue-3-systems-framework/scope.md` §3.4 (shared rules, Clock, item 7), §3.6 ("Error shape", the `loc` rule for unions), §3.8, §3.9 ("Editors"), §5.

Key files: `src/miles/systems/` (the union and earlier kinds), `src/miles/api/errors.py` (tag removal from `loc`), `frontend/src/sections/systems/`, `frontend/src/forms/`, `frontend/src/api/systems.ts`, `frontend/src/api/systems.examples.json`, `docs/systems-framework.md`.

Constraints: nothing evaluates a scope or condition, and there's no time zone or "is it active now" value. This is the first nested tagged union inside a definition: check that `loc` cleaning handles it, and fix it in the shared code if not. No new table or revision. No new dependency. Invented data only; never open `private/` or `.env`. `npm run check` must pass.

Not part of this task: enforcing constraints (#7), any other kind, and export or import (T24 to T26).

## T20: Streak primitive: schema, record action, editor and panel
- Depends on: T19
- Risk: low
- Issue: #134

### Description
Eighth kind in the build order: `streak`, the last stateful kind (scope §3.4 item 8, §3.5 "Streak"). Small enough for backend and UI in one PR.

Delivers:
- Backend: the schema (`pass_condition`, a Text) and state `{ current_count, high_score, last_recorded_day, last_result }`, starting at zeros and nulls.
- A pure transition function and `POST /primitives/{id}/streak/record` with `{ expected_state_version, day, result }`. A pass adds 1 to `current_count`; a fail sets it to 0. `high_score` is the larger of itself and `current_count`. `day` must be later than `last_recorded_day`, or the answer is 409 `day_already_recorded`.
- Frontend: the type and client function; an editor with the one field; a state panel on the primitive page and the current count on the system page, with pass and fail controls and a day field that defaults to today in the browser's local date.
- `systems.examples.json` gains the kind, checked by both suites. `docs/systems-framework.md` gains it.

Acceptance:
- Backend tests cover a run of passes, a fail reset with the high score kept, the same day twice, an earlier day, a gap of several days (not interpreted), a bad date string, and a stale version.
- The server never reads its own clock for the day.
- Frontend tests cover recording by keyboard, the default day, the 409 message and the stale path.
- The manual section in `docs/TESTING_AND_EVALUATION.md` gains a streak check.
- The PR includes screenshots.

### Start prompt
Plan one PR that adds the `streak` kind end to end for ML-02 (issue #3). Read `plan/epics/issue-3-systems-framework/scope.md` §3.4 item 8, §3.5 ("Streak"), §3.6, §3.9, §4 item 6, §5, §6.4 item 22, §6.7 item 39, §7 (the two streak assumptions).

Key files: `src/miles/systems/` (the mode transition and route as the pattern), `src/miles/api/systems.py`, `frontend/src/sections/systems/` (state panels), `frontend/src/api/systems.ts`, `frontend/src/api/systems.examples.json`, `docs/systems-framework.md`, `docs/TESTING_AND_EVALUATION.md`.

Constraints: the client supplies the day; no time zone and no calendar logic on the server. A recorded day can't be changed. Whether a missed day breaks a streak isn't decided here. No new table or revision. No new dependency. Invented data only; never open `private/` or `.env`. `npm run check` must pass.

Not part of this task: evening check-ins and overnight grace (#43, #7), any other kind.

## T21: Lookup primitive: schema and editor
- Depends on: T20
- Risk: low
- Issue: #135

### Description
Ninth kind in the build order: `lookup`, definition only (scope §3.4 item 9).

Delivers:
- Backend: the schema with `input_label`, `output_label` and `bands` (at least one). Each band has `id`, `min` (inclusive), `max` (exclusive) and `output` (a Label). `min` and `max` are integers, or `null` for no bound. Where both are set, `min` is below `max`. Bands don't overlap; gaps are allowed. The service stores bands in ascending order.
- Frontend: the type, and an editor with the two labels and a list of bands (optional from, optional to, output). A summary line and a registry entry.
- `systems.examples.json` gains the kind, checked by both suites. `docs/systems-framework.md` gains it.

Acceptance:
- Tests cover touching bands (allowed), overlapping bands, two bands with no lower bound, `min` equal to or above `max`, a float or string bound, a gap (allowed) and no bands. Each failure is a 422 with a `loc` naming the band.
- Stored bands come back in ascending order.
- The editor shows the overlap error beside the band it names, and an empty bound field is sent as `null`.
- The PR includes a screenshot with invented bands.

### Start prompt
Plan one PR that adds the `lookup` kind (schema and editor) for ML-02 (issue #3). Read `plan/epics/issue-3-systems-framework/scope.md` §3.4 (shared rules and item 9), §3.8, §3.9 ("Editors"), §5 (looking a value up is out of scope), §7 (the band assumption).

Key files: `src/miles/systems/` (the union; the schedule template's overlap check as the pattern), `frontend/src/sections/systems/`, `frontend/src/forms/`, `frontend/src/api/systems.ts`, `frontend/src/api/systems.examples.json`, `docs/systems-framework.md`.

Constraints: integers only, with strict types. No function or route that looks a value up. Bands are sorted by the service, so the editor needs no reordering for them. No new table or revision. No new dependency. Invented data only; never open `private/` or `.env`. `npm run check` must pass.

Not part of this task: any other kind, the clothes table of #43, and export or import (T24 to T26).

## T22: Process primitive: schema and editor
- Depends on: T21
- Risk: low
- Issue: #136

### Description
Tenth kind in the build order: `process`, definition only (scope §3.4 item 10).

Delivers:
- Backend: the schema with `steps` (at least one). Each step has `id`, `text` and `decisions`. Each decision has `id`, `condition` (Text) and `then`, which is `{ "action": "stop" }` or `{ "action": "go_to", "step_id": … }`. A `go_to` must name an existing step, which may be an earlier one.
- Frontend: the type, and an editor with a reorderable list of steps, each with a nested list of decisions (a condition, an action select, and for `go_to` a select of the other steps by their text). A summary line and a registry entry.
- `systems.examples.json` gains the kind, checked by both suites. `docs/systems-framework.md` gains it.

Acceptance:
- Tests cover a `go_to` to a missing step, to an earlier step (allowed) and to itself (allowed, since nothing forbids it), an unknown action, `step_id` sent with `stop`, no steps, and duplicate ids between a step and a decision. Each failure is a 422 with a `loc` the editor can place.
- Removing a step that a decision points at leaves the draft editable, and the server's error appears beside that decision on save.
- Steps and decisions reorder by keyboard.
- The PR includes a screenshot with invented steps.

### Start prompt
Plan one PR that adds the `process` kind (schema and editor) for ML-02 (issue #3). Read `plan/epics/issue-3-systems-framework/scope.md` §3.4 (shared rules and item 10), §3.6 (the `loc` rule for unions), §3.8, §3.9 ("Editors", "Keyboard-first"), §5 (running processes is #14).

Key files: `src/miles/systems/` (the union; the constraint's nested union as the pattern), `frontend/src/sections/systems/`, `frontend/src/forms/`, `frontend/src/api/systems.ts`, `frontend/src/api/systems.examples.json`, `docs/systems-framework.md`.

Constraints: conditions are plain text and nothing runs or walks a process. The JSON field is named `then`. The server is the only validator, so the editor doesn't block a dangling `go_to` itself. No new table or revision. No new dependency. Invented data only; never open `private/` or `.env`. `npm run check` must pass.

Not part of this task: any other kind, process execution (#14), and export or import (T24 to T26).

## T23: Inbox primitive: schema and editor with capture and triage
- Depends on: T22
- Risk: low
- Issue: #137

### Description
Eleventh and last kind in the build order: `inbox` (scope §3.4 item 11). Its captured items and ordered lists are part of the definition, so capture and triage are ordinary definition edits.

Delivers:
- Backend: the schema with `captured` (items with `id` and `text`) and `lists` (each with `id`, `name` and `items` of the same shape). Ids are unique across the whole definition. State is `{}`.
- Frontend: the type, and an editor with a capture field (type a text and press Enter to add to `captured`), the captured items, the ordered lists (add, rename, reorder) with their items reorderable, and a keyboard way to move a captured item into a chosen list. A summary line (counts) and a registry entry.
- `systems.examples.json` gains the kind; all eleven kinds are now in it. `docs/systems-framework.md` gains it. The manual section in `docs/TESTING_AND_EVALUATION.md` covers creating one primitive of each kind (scope §1.4 item 1).

Acceptance:
- Tests cover a duplicate id between a captured item and a list item, an empty text, an over-long list and an unknown field, each as a 422 with a useful `loc`.
- Frontend tests cover capture by Enter, triage into a list by keyboard with focus kept sensible, reordering, and save.
- A moved item keeps its id.
- A test creates one primitive of each of the eleven kinds through the API from the examples file, edits each, and reads the change back.
- The PR includes a screenshot with invented items.

### Start prompt
Plan one PR that adds the `inbox` kind (schema and editor) for ML-02 (issue #3). Read `plan/epics/issue-3-systems-framework/scope.md` §1.4 item 1, §3.4 (shared rules and item 11), §3.8, §3.9 ("Editors", "Keyboard-first"), §6.7 item 35, §7 (the inbox assumption).

Key files: `src/miles/systems/` (the union and earlier kinds), `frontend/src/sections/systems/`, `frontend/src/forms/` (ordered-list editor), `frontend/src/api/systems.ts`, `frontend/src/api/systems.examples.json`, `docs/systems-framework.md`, `docs/TESTING_AND_EVALUATION.md`.

Constraints: no capture or triage route; both go through `PUT /primitives/{id}` with the whole definition. No link to tasks (#6 owns the task inbox). No drag and drop. No new table or revision. No new dependency. Invented data only; never open `private/` or `.env`. `npm run check` must pass.

Not part of this task: export or import (T24 to T26), and voice or quick capture from outside the editor.

## T24: Export a system to private/systems/exports/ (service, file format, route)
- Depends on: T2, T23
- Risk: high
- Issue: #138

### Description
The app's first write into the private folder, beside the owner's hand-written documents (scope §3.7, §6.2 items 12 and 13, §6.3). Kept small and separate so its review pauses little else. It lands after all eleven kinds, so it covers every kind (§1.5).

Delivers:
- In `miles.systems`: the export document models (`format`, `export_version`, `active`, `system` with primitives, `ledger_entries` and `sub_systems`), built from the database in `id` order, and bytes in the staging precedent's format.
- `POST /systems/{id}/export`, top-level systems only (409 `not_top_level`), answering `{ file_name, result }`.
- The file is `<private_dir>/systems/exports/<uid>.miles-system.json`.
- Safety before any read or write: resolve `private_dir`, run `check_private_dir` against the repo root, and check the exports folder is inside it. Failure is 409 `private_dir_unsafe` with no path in the message.
- An existing target is replaced only if it has the export marker and the same `uid`; otherwise 409 `export_target_foreign`.
- Writing uses `write_bytes_atomic`. An `OSError` gives 409 `export_write_failed` with advice to close the file.
- `docs/systems-framework.md` gains the format and the folder.

Acceptance (scope §1.4 item 6): tests against `tmp_path` show that exporting twice gives `unchanged` and the same bytes; files beside and above the exports folder are untouched; a foreign file under the target name is kept; an unsafe private folder writes nothing; a failed replace keeps the old file; the file has no integer ids, version counters, `created_at`, `updated_at` or export time. Archived systems and primitives export. One system holding all eleven kinds with state and ledger entries exports. A Windows run, including an export while the target is open in an editor, is recorded in the PR.

### Start prompt
Plan one PR that adds system export for ML-02 (issue #3). Read `plan/epics/issue-3-systems-framework/scope.md` §1.4 items 5 and 6, §2.4, §3.7 ("Where and what", "File format"), §3.6 (codes), §4 items 2, 3 and 10, §6.2 items 12 to 14, §6.3, §6.6 item 32.

Key files: `src/miles/privatefiles.py`, `src/miles/systems/`, `src/miles/api/systems.py`, `src/miles/api/deps.py` (`SettingsDep`), `src/miles/extract/staging.py` (`to_json_bytes` as the byte format precedent), `tests/conftest.py`, `docs/systems-framework.md`.

Constraints: no system name ever becomes part of a path. Never list, read, write or remove anything outside the exports folder. Take `private_dir` from `Settings`; never build `find_repo_root() / "private"`. Tests write only under `tmp_path`, with synthetic data. Never open the real `private/` or `.env`. No new setting or dependency. `npm run check` must pass.

Not part of this task: listing export files and import (T25), the export button and import list in the UI (T26), "export all", automatic export, backups (#40).

## T25: Import a system export file (list, validate, insert) and the byte-identical round trip
- Depends on: T24
- Risk: med
- Issue: #139

### Description
The other half of export: an export file can be brought into a database that doesn't hold that system (scope §3.7 "Import"). Import only inserts; it never changes an existing row.

Delivers:
- `GET /system-exports`: the files in the exports folder whose names match `^[0-9a-f]{32}\.miles-system\.json$`, each with `readable`, `system_uid`, `name` and `already_present`. Every other file is ignored.
- `POST /system-exports/import` with `{ file_name }` (a name matching that pattern and present in the folder, never a path), answering 201 `{ system, warnings }`.
- The whole file is validated first with the same schemas as the API, including state (a cursor must name an item, a current state must exist). Then everything is inserted in one transaction, in file order, with new integer ids and versions of 1.
- Any `uid` in the file that already exists, including an archived one, gives 409 `system_exists`.
- `active: true` sets the pointer only when no system is active and the imported one isn't archived; otherwise the warning `active_not_applied`.
- A bad file gives 422 `import_invalid` with `loc` as a path into the file and no values.
- `systems.examples.json` gains one complete export document using every kind, checked by the backend test. `docs/systems-framework.md` gains import.

Acceptance (scope §1.4 item 5): export, import into an empty database and export again gives a byte-identical file, with the cursor, current mode, streak counts and every ledger entry the same. Tests also cover a wrong `format` or `export_version`, an unknown field, a file name with a path or a wrong pattern, a failure part-way that inserts nothing, both `active` cases, and the same private-folder checks as export.

### Start prompt
Plan one PR that adds system import for ML-02 (issue #3). Read `plan/epics/issue-3-systems-framework/scope.md` §1.4 item 5, §3.7 (all of it), §3.6 (routes and codes), §3.8, §6.4 item 24, §6.7 items 40 and 41.

Key files: `src/miles/systems/` (the export models and folder checks from T24, the schemas of all kinds), `src/miles/api/systems.py`, `src/miles/privatefiles.py`, `frontend/src/api/systems.examples.json`, `docs/systems-framework.md`.

Constraints: reuse the export document models as the reader, so one shape serves both directions. A pydantic error from a file is caught by the service and never becomes a bare 500. No upgrade code for other versions. Import never updates, merges or replaces. Tests use `tmp_path` and synthetic data only. Never open the real `private/` or `.env`. `npm run check` must pass.

Not part of this task: any UI (T26), and import from an uploaded file or a path.

## T26: Export and import in the UI, the sample import for manual checks and the closing docs
- Depends on: T25
- Risk: low
- Issue: #140

### Description
Puts export and import in the owner's hands and closes the epic's documentation (scope §3.9, §3.10).

Delivers:
- Client functions for the three export and import routes.
- System page: an export action on top-level systems, showing the file name and whether it was written or unchanged. 409 `export_write_failed`, `export_target_foreign` and `private_dir_unsafe` are shown as plain messages.
- List page: the export files that can be imported, each with its name and an import action. Files already present or unreadable are shown as such, without the action. After an import, the new system appears, and the `active_not_applied` warning is shown when returned.
- `docs/TESTING_AND_EVALUATION.md`: "Local verification setup" explains copying the export document from `systems.examples.json` into a temporary private folder under its `uid` name and importing it. The manual section gains export, import and the round trip, including the Windows check with the file open in an editor.
- A final pass over `docs/systems-framework.md`, README conventions (including the examples file) and `docs/TODO.md` against §3.10 and §7, closing or adding entries.

Acceptance:
- Frontend tests, stubbed from the examples file, cover export (written, unchanged, each 409), the import list with all three file conditions, import success with and without the warning, and 422 `import_invalid`, all by keyboard.
- No download is used.
- Every documentation item in scope §3.10 exists.
- The PR includes screenshots with invented data.

### Start prompt
Plan one PR that adds export and import to the Systems UI and finishes the docs for ML-02 (issue #3). Read `plan/epics/issue-3-systems-framework/scope.md` §2.7, §2.9 (PR #82 blocks downloads; PR #83 and section numbers), §2.10, §3.7, §3.8, §3.9 ("List" and "System" pages), §3.10, §7.

Key files: `frontend/src/sections/systems/` (list and system pages), `frontend/src/api/systems.ts`, `frontend/src/api/systems.examples.json`, `docs/TESTING_AND_EVALUATION.md`, `docs/systems-framework.md`, `README.md`, `docs/TODO.md`.

Constraints: the UI sends a `file_name` only, never a path, and never shows a full path. Export is a backend file write, never a browser download. Use only the shared form parts. The docs describe the exports folder and never name or describe the owner's documents beside it. No new dependency. Invented data only; never open `private/` or `.env`. `npm run check` must pass.

Not part of this task: backend changes to export or import (T24, T25), "export all", `docs/architecture.md` (#31), any change under `.claude/`.
