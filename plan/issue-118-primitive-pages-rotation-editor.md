# Primitive pages, the editor framework and the rotation editor (#118)

## Source

Issue #118 (epic #3, task T10). Scope: `plan/epics/issue-3-systems-framework/scope.md` §3.4 (shared rules and `rotation`), §3.6, §3.8, §3.9, §4 items 6 to 8, §6.6 items 29 to 31, §6.7 items 35, 36 and 45.

## Acceptance criteria

From the issue, word for word:

- "Client types and functions for the primitive routes, with a discriminated union on `kind` for definitions."
- "System page: the primitives with kind and a one-line summary, and "add a primitive" by choosing a kind (only rotation exists)."
- "Pages `/systems/:systemId/primitives/new/:kind` and `/systems/:systemId/primitives/:primitiveId`, with archive and unarchive."
- "Editor framework: a per-kind registry (editor, summary, empty definition); name and notes fields; save sends the whole definition; a 422 puts each message beside the field its `loc` names, moves focus to the first, and lists unmatched ones at the top; generated item ids that are never shown."
- "Drafts in an in-memory store keyed by primitive (or system and kind for a new one), restored after leaving and returning; "unsaved changes"; a prompt before closing or reloading."
- "Stale definition save: the draft is kept, a message explains, and the owner chooses "save again" or "load latest"."
- "The rotation editor: items with label and an available checkbox, using the ordered-list editor."
- "Frontend tests cover save, each error display path, keyboard reordering with focus, draft restore, and both stale-write choices."
- "The examples file is checked against the types."
- "The manual section in `docs/TESTING_AND_EVALUATION.md` is extended."
- "The PR includes screenshots with invented data."

Constraints: a later kind is one editor file plus a registry entry; drafts stay in memory; the server is the only validator; shared form parts only; no new dependency; `npm run check` passes.

## Approach

- `api/systems.ts`: `Definition` union, `Primitive`, and get, create, update, archive and unarchive.
- `sections/systems/editors/`: `types.ts` (the editor contract), `registry.ts`, `rotation.tsx`.
- `sections/systems/drafts.ts`: a module-level store read with `useSyncExternalStore`. It also holds the "saving" flag and owns the `beforeunload` listener, so both outlive a page.
- A draft remembers the `definition_version` it was based on. "Changed elsewhere" is derived from that differing from the loaded one, so it also shows for a draft restored later, and a save can't silently overwrite.
- Error placement is generic: an editor spreads `field(...path)` onto a form part, which tags the control with a key. Focus, order and unmatched messages are read from those tags. Item indexes in a `loc` become item ids, so a message stays with its row after a reorder.
- `PrimitivePage.tsx` serves both routes. Read-only is a disabled `fieldset` around the kind's editor, so list editor buttons need no new prop.
- The archive buttons move from `SystemPage` into `shared.tsx`, used by both pages.

## Assumptions

- ASSUMED: the client gets the five definition routes only; advance and skip come with their controls in T11 (because the issue puts them there).
- ASSUMED: the system page has its own "Show archived" box for primitives (because without it an archived primitive can't be reached to unarchive it).
- ASSUMED: nothing is added to the action registry (because editing a primitive is occasional and Enter already saves; the frequent actions, advance and skip, are T11).
- ASSUMED: archiving a primitive with unsaved changes keeps them, shown read-only until it is unarchived (because it loses nothing).
- ASSUMED: the prompt before closing or reloading is the browser's `beforeunload` one, with no change to the desktop window (because the issue names no desktop change; closing the native window may not raise it, which is flagged in the PR).
- ASSUMED: the UI calls them "primitives" (because the issue does).
