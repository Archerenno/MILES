# Frontend foundations: error details in `ApiError` and sub-pages in the section registry

Issue #115 (epic #3, task T7). Scope: `plan/epics/issue-3-systems-framework/scope.md` §2.5, §2.6, §3.1 ("Check `main` first"), §3.6 ("Error shape"), §3.9 ("Sub-pages", "Client").

## Problem statement

The Systems section (T9 onwards) needs two things the frontend shell can't do today:

1. **Error details.** `ApiError` in `frontend/src/api/client.ts` carries only the status. The backend's error body is thrown away, so the UI can't tell `stale_write` from `archived`, and can't put a 422 message beside the field it belongs to.
2. **Sub-pages.** A section in `frontend/src/sections/registry.ts` has one exact path. `/systems/:systemId` can't be registered, and `Shell` wouldn't mark the section's link as current there, because every `NavLink` uses `end`.

Both are shared shell changes that other epics (#17, #6) will reuse, so they go in one small PR before any Systems page.

### State of `main` and work in flight (checked 2026-12-17)

- `origin/main` (`3efc81a`) has neither change. `ApiError` has only `status`; `Section` has only `id`, `label`, `path`, `component`.
- No open PR touches `frontend/` (#74, #126, #149, #150, #151 were checked).
- **PR #149** (T1, #109) adds the backend shape `{detail: "<sentence>", code, errors?}` with `errors[]` entries `{loc, msg, type}`. It's approved but not merged: the owner hasn't decided between this shape and epic #17's planned `{detail: {code, message}}` (#93, #102).
- **Epic #17's T17** plans an overlapping change: `ApiError` gains an optional `code` read from `{detail: {code, message}}`, plus a JSON write helper. It hasn't started. Epic #17 plans no sub-pages.

## Requirements

### Functional

1. **`ApiError` fields.** `ApiError` gains three read-only optional fields: `code` (string), `detail` (string) and `errors` (list of `{loc, msg, type}`). `status`, `name` and `message` stay exactly as they are.
2. **Filled from the MILES shape.** When a non-2xx answer's body is JSON, an object, with a string `detail` and a string `code`, then `detail` and `code` are copied. `errors` is copied only when it's a list in which every entry has a list `loc` of strings and numbers, a string `msg` and a string `type`. Only those three keys of each entry are copied.
3. **Empty otherwise.** Any other body leaves all three fields `undefined`: not JSON, empty, JSON that isn't an object, FastAPI's default shapes (`{"detail": "Not Found"}` with no `code`, or `{"detail": [ … ]}`). A malformed `errors` beside a valid `detail` and `code` leaves only `errors` undefined.
4. **Tolerant of epic #17's shape.** A body `{detail: {code, message}}` with both as strings fills `code` from `detail.code` and `detail` from `detail.message`. `errors` stays undefined. This is the only extra shape read.
5. **The error path never throws something else.** Reading or parsing the error body can't fail the call in a new way: whatever the body, the caller gets an `ApiError` with the right `status`.
6. **`apiFetch` gets no other change.** Same signature, same success path (it still always parses JSON), and a network failure still reaches the caller as fetch's own error.
7. **`Section.routes`.** `Section` gains an optional `routes`: a read-only list of `{ path, component }`. `path` is relative to the section's own path, without a leading slash, in react-router syntax (for example `":systemId"` or `":systemId/primitives/new/:kind"`).
8. **`App` registers them.** For each section, `App` registers the section's own route as today, plus one route per entry at `<section path>/<route path>`, all inside the `Shell` layout route.
9. **The link stays current.** In `Shell`, a section with a non-empty `routes` gets a `NavLink` without `end`, so its link has `aria-current="page"` on its own path and on every path below it. A section without `routes` (or with an empty list) keeps `end`.
10. **Sections without `routes` behave as today.** The default registry still holds only Home, with no `routes`. The existing test "shows not-found, with no current link, for a path below a section" passes unchanged.

### Non-functional

- **No new dependency.** `frontend/package.json` and `frontend/package-lock.json` aren't in the diff.
- **Privacy.** `ApiError.message` stays the fixed text `Request failed with status <n>`. The body's text is never put in `message`, so an error that ends up in a console or a stack trace doesn't carry server text. Entries of `errors` are copied key by key, so FastAPI's `input`, `ctx` and `url` can never reach the UI through this class.
- **Tests use synthetic data only**, stub `fetch` with `vi.stubGlobal`, and import from `vitest`. No test makes a real request.
- **Hard rule 7 (manual steps, keyboard-first).** This task adds no screen and no action, so nothing is registered and no manual step is added. It keeps the keyboard path intact: the navigation links stay native links in the same Tab order, and `aria-current` on a sub-page tells a screen reader which section it's in.
- **Hard rule 8 (design).** No visual change. The current-link style already exists and now also applies on sub-pages.
- `npm run check` passes.

## Proposed implementation

### Files

| File | Change |
|---|---|
| `frontend/src/api/client.ts` | `ApiErrorItem` type; `ApiError` gains the three fields and takes the parsed body; a small private reader for the error body; one changed line in `apiFetch`. |
| `frontend/src/api/client.test.ts` | New tests (below). Existing tests unchanged. |
| `frontend/src/sections/registry.ts` | `SectionRoute` type; `routes?` on `Section`, with a doc comment. The `sections` list is unchanged. |
| `frontend/src/App.tsx` | Registers each section's `routes`. |
| `frontend/src/shell/Shell.tsx` | `end` only for a section without `routes`; the comment is updated. |
| `frontend/src/App.test.tsx` | A test section with `routes` and new tests (below). Existing tests unchanged. |
| `README.md` | "Frontend conventions": two new bullets. |
| `docs/architecture.md` | The "section registry" and "API client" paragraphs (lines 117 and 121 on `main`) describe the new fields. |
| `docs/TODO.md` | Close or shorten two entries, add two (below). |

### `client.ts`

```ts
/** One entry of a 422 answer: `loc` is a path into the request's JSON. */
export interface ApiErrorItem {
  loc: readonly (string | number)[];
  msg: string;
  type: string;
}

export class ApiError extends Error {
  readonly status: number;
  readonly code?: string;
  readonly detail?: string;
  readonly errors?: readonly ApiErrorItem[];

  constructor(status: number, body?: unknown) { … }
}
```

- The constructor takes the already-parsed body (`unknown`) and does the shape checks itself, so the class can be built directly in a test (`new ApiError(409, { detail: "…", code: "stale_write" })`) and `new ApiError(404)` still works.
- A private `readErrorBody(response): Promise<unknown>` reads `response.text()` and runs `JSON.parse`, both inside one `try`; any failure returns `undefined`.
- `apiFetch` changes one line: `throw new ApiError(response.status, await readErrorBody(response));`.
- Shape checks are plain `typeof` and `Array.isArray` narrowing from `unknown`. No `any`, no schema library.

Order of checks in the constructor:

1. Body isn't a non-null, non-array object: nothing is set.
2. `detail` and `code` are both strings (the MILES shape): set both; then set `errors` if it passes requirement 2.
3. Otherwise, `detail` is a non-null object whose `code` and `message` are strings (epic #17's shape): set `code` and `detail` from them.
4. Otherwise nothing is set.

### `registry.ts`, `App.tsx`, `Shell.tsx`

```ts
export interface SectionRoute {
  /** Relative to the section's path, no leading slash, e.g. ":systemId". */
  path: string;
  component: ComponentType;
}

export interface Section {
  …
  /** Pages below the section's path. With any, the section's link stays current on all paths below it. */
  routes?: readonly SectionRoute[];
}
```

- `App` keeps its flat list of routes inside the `Shell` layout route. For each section it emits the section's route, then one `<Route>` per entry with `path={`${path}/${route.path}`}` and a key made from the section id and the route path. react-router ranks routes by how specific they are, so `primitives/new/:kind` wins over `primitives/:primitiveId` whatever the order.
- `Shell` passes `end={!routes?.length}` to the `NavLink`.
- A section at `/` must not have `routes`: its link would be current on every page and its sub-paths would start with `//`. This is stated in the doc comment and the README. No runtime check is added, matching today's "duplicate ids or paths aren't detected".

### Tests

`frontend/src/api/client.test.ts`, new cases in the existing `describe`:

- A MILES body with `errors` (status 422): `status`, `code`, `detail` and `errors` all match, and an extra key in an entry (a synthetic `input`) isn't copied.
- A MILES body without `errors` (status 409): `code` and `detail` set, `errors` undefined.
- FastAPI's old shapes, as `it.each`: `{"detail": "Not Found"}` (404) and `{"detail": [{loc, msg, type, input}]}` (422). All three fields undefined, `status` right.
- A body that isn't JSON (`"Internal Server Error"`, 500) and an empty body: all three undefined, still an `ApiError` with the status.
- JSON that isn't an object (`null`, a list, a string), as `it.each`: all three undefined.
- A MILES body whose `errors` is malformed (not a list; an entry missing `msg`): `code` and `detail` set, `errors` undefined.
- Epic #17's shape `{detail: {code, message}}`: `code` and `detail` set, `errors` undefined.
- `message` is `Request failed with status <n>` even when the body has a `detail`.
- `new ApiError(404)` with no body has the three fields undefined.

`frontend/src/App.test.tsx`, with a new `withSubPages` list (Home, plus a test section "Parent" at `/parent` whose `routes` is `[{ path: ":itemId", component }]`, the component showing the `itemId` from `useParams`):

- Opening `/parent/123` shows the sub-page in `main` (with `123`), marks "Parent" as current and Home as not.
- Opening `/parent` shows the section's own component and marks "Parent" as current.
- Opening `/parent/123/extra` shows "Page not found" inside the frame, and "Parent" is still current (see Design notes).
- Unchanged and passing: "shows not-found, with no current link, for a path below a section" (uses `withSynthetic`, which has no `routes`), and "registers only Home". One more assertion is added to "registers only Home": Home has no `routes`.

### Documentation

README "Frontend conventions", two bullets:

- **API errors.** `apiFetch` throws `ApiError`. `status` is always set. `code`, `detail` and `errors` are set only when the backend answered with the MILES error body (link to the backend bullet if PR #149 has merged; otherwise describe the shape in one line). Decide on `code`, show `detail`, match `errors[].loc` to a field. `message` never holds server text. When `code` is undefined, show your own wording.
- **Sub-pages.** A section's optional `routes` holds pages below its path, with relative paths. Its link stays current on them, and on an unknown path below it. A section at `/` can't have `routes`.

`docs/TODO.md`:

- "Section registry limits": remove the sub-pages sentence; keep "Duplicate ids or paths aren't detected", and add that `routes` on a section at `/` isn't detected either.
- "The API client doesn't check response shapes and drops error details": remove the error-details half (`ApiError` has only the status; "decide these in the first epic…"). Keep the response-shape and error-boundary half. PR #149 rewrites the same entry; whichever merges second resolves the text so that only the response-shape half remains.
- "Trailing slash on sections": add that a section with `routes` is current at `/section/` too, because it has no `end`.
- Add: "`ApiError` reads two error shapes." It also reads `{detail: {code, message}}` until the owner settles the error shape (see PR #149); remove the branch the decision makes dead.

### Alternatives considered and rejected

- **Wait for PR #149 to merge.** Rejected: this task has no code dependency on it (the tests stub `fetch`), T8 and T9 are blocked on this one, and the reader costs a few lines either way.
- **Fill each field on its own** (so `{"detail": "Not Found"}` would set `detail`). Rejected: the issue says "left empty otherwise", FastAPI's default texts aren't written for the owner, and a caller could no longer treat "`code` is set" as "this is a MILES error with a sentence I can show".
- **Put the body's `detail` in `Error.message`.** Rejected: it changes an existing field, and server text would reach consoles and stack traces.
- **Keep the raw body on the error.** Rejected: FastAPI's default 422 body contains the input, and nothing needs it.
- **Absolute paths in `routes`.** Rejected: a relative path can't point outside its section, which is what keeps "the link stays current" true.
- **Nested routes with a per-section layout and `<Outlet>`.** Rejected: nothing asks for a shared layout below a section, and the flat list keeps `App` and the not-found route as they are.
- **Add epic #17's JSON write helper here.** Rejected: the issue says `apiFetch` gets no other change, and the helper is #17's T17.
- **A runtime check for `routes` on a section at `/`, or for duplicate paths.** Rejected: not asked for (hard rule 3). It's documented and listed in `docs/TODO.md`.

## Acceptance criteria

- [ ] `ApiError` has `code`, `detail` and `errors`; they're filled from a MILES body and undefined for FastAPI's old shapes, a non-JSON body, an empty body and non-object JSON (client tests above).
- [ ] An entry of `errors` carries only `loc`, `msg` and `type`.
- [ ] `ApiError.message`, `name` and `status` are unchanged, and the existing client tests pass unchanged.
- [ ] `apiFetch`'s signature and success path are unchanged; the only changed line is the `throw`.
- [ ] An `App` test with a test section that has `routes` shows the sub-page and marks the section's link as current.
- [ ] The existing "not found below a section" test passes unchanged, and the default registry still holds only Home, without `routes`.
- [ ] `frontend/package.json` and `frontend/package-lock.json` aren't in the diff.
- [ ] Tests are written and pass; `npm run check` passes; CI is green.
- [ ] Permanent documentation is updated: README "Frontend conventions", `docs/architecture.md`, and the `docs/TODO.md` entries.
- [ ] `origin/main` is checked again before the work starts: if #17 or #6 has added either change, it's used and this plan is adapted to it instead of adding a second.

## Design notes

### What each body gives

| Status and body | `code` | `detail` | `errors` |
|---|---|---|---|
| 422 `{"detail": "The definition isn't valid.", "code": "validation_failed", "errors": [{"loc": ["definition", "items", 1, "id"], "msg": "This id is used twice.", "type": "duplicate_id"}]}` | `validation_failed` | the sentence | one entry |
| 409 `{"detail": "…", "code": "stale_write"}` | `stale_write` | the sentence | undefined |
| 404 `{"detail": "Not Found"}` (FastAPI) | undefined | undefined | undefined |
| 503 `{"detail": "The database is not migrated."}` (health today) | undefined | undefined | undefined |
| 422 `{"detail": [{"loc": …, "msg": …, "type": …, "input": …}]}` (FastAPI) | undefined | undefined | undefined |
| 400 `{"detail": {"code": "no_api_key", "message": "…"}}` (epic #17's plan) | `no_api_key` | the message | undefined |
| 500 `Internal Server Error` (text), or empty | undefined | undefined | undefined |

### Edge cases

- **Health's 503.** It has a sentence but no `code`, so it isn't read. Home only uses `status`, so nothing changes there. PR #149 leaves that body as it is.
- **An empty `errors` list** is copied as an empty list.
- **A `loc` segment that isn't a string or number** makes the whole `errors` undefined, not just that entry, so the UI never shows a partial list as if it were complete.
- **An unknown path below a section with `routes`** (`/parent/123/extra`) shows "Page not found" with the section's link current. That follows from dropping `end` and is what the issue asks for; it also tells the owner which section the bad address was in. A test pins it.
- **A section whose path is a prefix of another's name** (`/sys` and `/systems`): `NavLink` without `end` matches whole segments only, so `/systems` doesn't mark `/sys` as current.
- **A sub-page path that repeats the section's own or another entry's path** isn't detected, like duplicate section paths today.
- **Reading the body twice.** The error path reads the body once as text. The success path is untouched.

### Conflicts to expect

- `frontend/src/sections/registry.ts` and `frontend/src/App.test.tsx` are edited by every epic that adds a section (scope §6.5). This task doesn't touch the `sections` list itself, so conflicts should be textual and small.
- `docs/TODO.md`: PR #149 edits the same "API client" entry.
- Epic #17's T17 will find `code` already on `ApiError`. Its remaining work is the write helper.

## Assumptions

- ASSUMED: the client reads the epic #3 shape `{detail: "<sentence>", code, errors?}` as the main shape, although PR #149 isn't merged (because the issue and scope §3.6 fix this shape, PR #149 is approved, and this task's tests stub `fetch` so nothing depends on the merge).
- ASSUMED: the client also reads epic #17's planned `{detail: {code, message}}` into `code` and `detail` (because the owner hasn't chosen between the two shapes, the branch is a few lines, and it lets either decision land without changing callers); a `docs/TODO.md` entry says to remove the dead branch once the shape is settled.
- ASSUMED: "the MILES shape" means a string `detail` and a string `code` together; a body with only a string `detail`, such as FastAPI's 404 or health's 503, leaves all three fields undefined (because the issue says "left empty otherwise", and FastAPI's default texts aren't written to be shown).
- ASSUMED: "left empty" means `undefined`, including `errors` (because epic #17's T17 says the same for `code`, and it lets a caller tell "no list" from "empty list").
- ASSUMED: a malformed `errors` beside a valid `detail` and `code` drops only `errors` (because the sentence and code are still correct and useful).
- ASSUMED: `ApiError.message` keeps its fixed text and never holds the body's `detail` (because the issue asks only for three new fields, and server text shouldn't reach consoles).
- ASSUMED: the `ApiError` constructor takes the parsed body as an optional second argument (because the body must be read asynchronously in `apiFetch`, and tests and later code can then build the error directly).
- ASSUMED: `routes[].path` is relative to the section's path (because the scope says "pages below the section's own path", and a relative path can't leave the section).
- ASSUMED: sub-page routes are flat siblings of the section's route, with no per-section layout (because the issue says only that `App` registers them).
- ASSUMED: an unknown path below a section with `routes` shows not-found with that section's link current (because the issue says "no `end` for a section that has `routes`").
- ASSUMED: a section at `/` with `routes` is documented as unsupported and not checked at runtime (because Home has no sub-pages and a check isn't asked for).
- ASSUMED: `docs/architecture.md` is updated too, although the issue names only the README and `docs/TODO.md` (because that page describes both parts and `docs/TODO.md` asks for it to be kept current).
- ASSUMED: epic #17's JSON write helper isn't added here (because the issue says `apiFetch` gets no other change).

## Open Questions

None block this task. For the owner or the planning session:

1. **Which error shape wins** (PR #149's open question 1)? Once decided, remove the other branch from `ApiError`. If epic #17's shape wins, `errors` has no source and #3's field-error display needs a new plan.
2. **Epic #17's T17** should be re-scoped to the write helper only, since `ApiError.code` will already exist when it starts.
