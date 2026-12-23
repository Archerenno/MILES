# Record section opens from the shell (#230)

## Source

Issue #230 (T8 of epic #68). [Scope](epics/issue-68-activity-history/scope.md) §2.6, §3.8, §4 (privacy, tests), hazards 5, 10, 23 to 25, 27, 40 and assumptions 32, 33, 35.

## Acceptance criteria

From the issue, word for word:

- One request for the first section shown, one per change of section, none for a move between a section's sub-pages, none for the not-found page.
- Under `StrictMode` the first open is posted once.
- A rejected or hanging request changes nothing in the UI and writes nothing to the console.
- `App.test.tsx` and `Home.test.tsx` still pass with the extra request on load (hazard 25).

Also delivered, as the issue lists: the id rule in the registry comment, `docs/architecture.md` and README, and a manual testing section.

## Approach

- `frontend/src/activity/sectionOpens.ts`: the post (through `apiWrite`, which has merged) and the hook. The timeout is an `AbortController` with `setTimeout`, so tests can drive it with fake timers.
- `frontend/src/sections/sectionFor.ts`: maps a pathname to its section with React Router's `matchRoutes` over the same paths `App` renders, so ranking, case and trailing slashes agree with what's on screen.
- `frontend/src/shell/Shell.tsx`: one hook call.
- The last recorded id lives in a ref, so doubled effects and a visit to the not-found page don't post again.
- `App.test.tsx` answers each `fetch` with its own `Response`, so it doesn't depend on which request reads first.
- Docs: registry comment, `docs/architecture.md`, README, and `docs/TESTING_AND_EVALUATION.md` as a new section 58 (the issue's "section 26" number is taken). Section 43's "nothing calls the route yet" row goes.
- Owner's revision request: the dev server must never reach the real MILES; default `MILES_DEV_API_PORT` 8775; no opt-in for 8765.

## Assumptions

- ASSUMED: an unknown path below a section with `routes` records nothing, although scope §3.8's helper wording would count it as that section (because it shows the not-found page, which records nothing, and a stored row can't be removed).
- ASSUMED: returning to the last recorded section by way of the not-found page records nothing (because the section id hasn't changed).
