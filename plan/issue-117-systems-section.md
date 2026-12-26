# Systems section: list page and system page

## Source

Issue #117 (ML-02 T9). Scope: `plan/epics/issue-3-systems-framework/scope.md` §2.5, §2.7, §2.9, §3.3, §3.6, §3.8, §3.9 and §4 items 6 to 8.

## Acceptance criteria

From the issue, word for word:

- `frontend/src/api/systems.ts`: hand-written types and one function per systems and active-system route.
- A Systems entry in the section registry with sub-page routes, in `frontend/src/sections/systems/`.
- List page `/systems`: top-level systems with sub-systems indented, the active one marked, new system (a name and Enter), show archived.
- System page `/systems/:systemId`: edit name and description, set or clear active (top level only), archive or unarchive with the in-place "confirm archive" and "cancel" (focus on cancel), add a sub-system.
- An error boundary around the section's pages, with a plain message and a reload link.
- Opening a page moves focus to its heading. Status messages use a `role="status"` region that stays mounted.
- The UI says "active time system", with the help text of §3.9 "Naming".
- 422 messages shown beside the name or description field; a 409 `stale_write` refetches and tells the owner.
- Frontend tests, with `fetch` stubbed from `systems.examples.json`, cover each action, error display, the confirm flow, the error boundary and focus.
- "registers only Home" in `frontend/src/App.test.tsx` is changed on purpose.
- `docs/TESTING_AND_EVALUATION.md` gains a manual section, numbered after what's on `main` then.
- The PR includes screenshots with invented names.

Constraints from the issue: only the shared form parts and their styles, no local ones; every action is a focusable native control; the server is the only validator; types are checked against the examples file; no new dependency; `npm run check` passes.

## Approach

- `api/systems.ts` covers the systems and active-system routes. A test checks `System` against the examples file in both directions (missing and extra keys).
- `sections/systems/`: `SystemsList.tsx`, `SystemPage.tsx` and `shared.tsx` (focused heading, error texts). Each page is wrapped in the existing `shell/ErrorBoundary`. `Shell.tsx` isn't touched, to stay clear of PR #348.
- The system page is keyed by id, so moving between systems remounts it: focus, drafts and confirm state start again.
- Edits are held as an overlay on the server's values, so a refetch updates untouched fields and keeps typed ones.
- A sub-system's page also loads its parent: an archived parent refuses every write, and the sub-system's own `archived_at` doesn't show that.
- One write at a time per page, so a double `Enter` can't send a second request with a used version.
- CSS added for the pages is layout, lists and links only.
- The status line stays at the top of the window while the page scrolls (seen at 800 x 600: the answer to `archive` was otherwise off screen).
- The registry test, the command palette test's list of real sections and the manual test section change with it.

Non-functional (hard rule 7): every action is a link, button, checkbox or form field, so `Tab`, `Enter` and `Space` do all of it. A new system is heading, `Tab`, name, `Enter`. The section gets its "Go to Systems" palette action from the registry.

## Assumptions

- ASSUMED: after a new system or sub-system is made, the page stays where it is, clears the field and says so (because several can then be added in a row, and the new one is one link away).
- ASSUMED: "Go to Systems" has no shortcut of its own (because these are setup screens, not frequent actions, and the issue asks for none).
- ASSUMED: unsaved name or description edits are dropped when the page is left (because the draft store of scope §3.9 is for the primitive editors, T10).
- ASSUMED: after a `stale_write` on save, typed fields are kept, untouched fields take the newer values and the owner saves again by hand (because nothing typed is lost and nothing is repeated automatically).
- ASSUMED: an archived system's fields are read-only, and a sub-system under an archived parent offers no archive or unarchive until the parent is unarchived (because the server refuses writes there, and unarchiving the sub-system would change nothing visible).
- ASSUMED: the focused page heading shows no focus outline (because it can't be operated, and a box around the title on every page would look like a control).
- ASSUMED: the help text reads "The active time system is the one you're working under now. It's separate from the system document MILES answers from." (because §3.9 gives its content, not its words).
