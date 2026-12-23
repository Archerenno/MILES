# PR #268: README intro page

## 1. Criticality
Criticality: low

- Technical risk: low. Docs only: no code, tests, settings or pipeline files change. The worst case is an agent missing a rule because it moved, and reverting the PR would undo that.
- Design decisions: low. MILES itself works exactly as before (§3).
- Considered higher: no.
- Criteria resting only on testing-table rows: none.

## 2. What was built
The README is the first thing visitors see on GitHub, and it was about 43,000 characters, mostly coding rules for the build agents. It is now a short page: a banner, what MILES is, a feature table with honest statuses, how it works, how it's built (including the owner's own paragraph about Conductor) and a quick start.

Everything else moved into `docs/`, with only headings, link paths and one cross-reference changed: the pipeline guide, the local setup guide, and the backend and frontend conventions. `CLAUDE.md`, the architecture guide and the TODO list point to the new files, so agents still find the rules.

There was no planning document or issue. The owner asked for this directly, and later asked for the conventions to move in the same PR.

## 3. Design decisions
None. Nothing about how MILES works changes.

## 4. Technical notes
- **Other open PRs will conflict in the README** if they add convention rules there. The PR description and `docs/TODO.md` say how to resolve it.
- **The banner is a PNG** (`docs/images/banner.png`), because GitHub doesn't load web fonts inside an SVG. It uses the app's fonts and colours.

## 5. Check before merging
- The owner reviewed the PR and approved it. No reviewer agent ran.
- All 49 convention rules were compared with `main` and match. Relative links and anchors resolve.

## 6. Docs updated
- `README.md`: the new intro page.
- `docs/pipeline.md`, `docs/setup/local-setup.md`, `docs/conventions/backend.md`, `docs/conventions/frontend.md`: text moved from the README.
- `CLAUDE.md`, `docs/architecture.md`: links to the new files.
- `docs/TODO.md`: links, and three follow-ups.

## 7. Manual testing for this branch
No rows: the branch changes no behaviour of the app.

### Verification run
- Skipped (docs only, no app behaviour to test)

## 8. Ready to merge?
Yes. No further changes suggested.
