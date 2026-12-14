# App shell frame: MILES layout, section registry and not-found view

Issue: #29 (T10 of epic #19, ML-01 Core platform). Depends on #28 (frontend scaffold, already on `main`).
Scope: `plan/epics/issue-2-core-platform/scope.md` §3.8 ("Frame", "Section registry", "Unknown routes"), §3.12 item 4, §4 (Accessibility, Naming), §5.

## Revision 2026-12-14: visual design (owner's request)

The owner reviewed this PR, disliked its look, chose a new one and asked for it to be built here and not as a follow-up. **Where this section and the rest of the plan disagree, this section wins.** In particular it replaces: the left-hand navigation column, the light palette, the system font, "No dependency change" and "Nothing outside `frontend/src/` changes".

Requirements:

- [ ] R1. One dark theme, charcoal and not pure black, with no light theme or toggle. Colours are custom properties on `:root`; no colour value appears elsewhere in `frontend/src`.
- [ ] R2. JetBrains Mono for the wordmark and navigation, Michroma for page headings, Geist for other text (the owner's final choice, replacing IBM Plex Sans). All are bundled (`@fontsource/*` packages, font files only, OFL-1.1) and served locally, in the weights in use. No request to a font service.
- [ ] R3. One header row: the wordmark, then the sections. The current section is pale green and underlined. The wordmark and section names are shown in lower case by CSS only, so the text in the markup stays "MILES" and "Home". A static green block follows the wordmark.
- [ ] R4. Content sits in a rounded card, set apart by space and background colour, with no borders, shadows or gradients.
- [ ] R5. The first paint is already dark: `index.html` sets the background before the stylesheet loads, and a test keeps the two values equal.
- [ ] R6. Text contrast is at least 4.5:1 and the focus outline at least 3:1. Links are at least 44px high. No sideways scrolling at 500px wide.
- [ ] R7. The registry, routing, landmarks, keyboard behaviour and `aria-current` requirements below still hold.

Not included: the timer, tiles and buttons from the approved mockup, because MILES has no data or actions for them yet (their style goes in the drafted `docs/design.md`), and the command line, which belongs to #49.

- The owner approved bundling fonts through Fontsource packages (free, openly licensed font files) on 2026-12-14.

## Problem statement

The frontend scaffold from T9 renders a bare `<h1>MILES</h1>`. Later epics (systems, tasks, calendar, chat) each need somewhere to put a section, and they must be able to add one without touching the layout or the router. This task builds the MILES-branded frame they plug into: a persistent layout, one typed section registry that drives both the navigation and the routes, a Home section, and a not-found view for unknown paths.

## Requirements

### Functional

1. **Frame.** A persistent layout rendered on every route, made of:
   - a `header` containing the text wordmark "MILES" (no image, logo or icon),
   - a `nav` containing a list (`ul`/`li`) with one link per registered section,
   - a `main` containing the current section.
2. **Section registry.** One typed list is the single source for the navigation and the routes. Each entry has `id`, `label`, `path` and `component`. Adding a section means adding one entry to this list and nothing else.
3. **Home.** Exactly one section is registered: Home, at `/`, with simple static content. T11 replaces that content with the backend status.
4. **Routing.** React Router client-side routes are generated from the registry. Navigation uses real links (`<a href>`), with no full page reload.
5. **Not found.** Any path that matches no registered section renders a not-found message inside `main`, with the header and navigation still present.
6. **Current section.** The link of the section being shown carries `aria-current="page"`. No link carries it on the not-found view.
7. **Styling.** Plain CSS in one stylesheet, with a small set of custom properties on `:root` for colours, spacing and type.
8. **Injectable registry.** The root component accepts the registry as an optional prop that defaults to the real one, so a test can pass a synthetic registry. This is the only injection mechanism: no context, provider or runtime registration API.

### Non-functional

- **Accessibility (scope §4).** Semantic landmarks `header`, `nav` (labelled), `main`. Each view has one `h1`. Text and link colours meet WCAG AA contrast (4.5:1) against their background. Keyboard focus is clearly visible (`:focus-visible` outline, never removed).
- **Manual steps are fast (CLAUDE.md hard rule 7).** Everything in the shell works without the mouse: navigation entries are native links, reachable with Tab in visual order (the wordmark is not focusable, so the first Tab stop is the first section link) and activated with Enter. Switching section is one keypress after focus, with no reload and no intermediate step. No shortcuts, command palette or action registry are added here; that is #49 (ML-28), which will read the same registry later.
- **Naming.** The product is called MILES in the shell. The document title stays "MILES" (already set in `frontend/index.html`).
- **Local only.** No web fonts, CDN links or other outbound requests. The font is a system font stack.
- **Maintainability.** TypeScript strict passes. Registry contract §3.12 item 4 is exercised by a test, so a later change that hardcodes navigation or routes fails.
- **No dependency change.** `frontend/package.json` and `frontend/package-lock.json` are not modified.
- **Performance.** No targets beyond the scope's "visible shell in a few seconds". No lazy loading or code splitting.

## Proposed implementation

### Files

All under `frontend/src/`. No directory named `state` is created anywhere (the repo's bare `state/` ignore rule would drop it from commits).

| File | Change | Purpose |
|---|---|---|
| `sections/registry.ts` | new | The `Section` type and the `sections` list (one entry: Home). |
| `sections/Home.tsx` | new | Home section: an `h1` "Home" and one static sentence. |
| `shell/Shell.tsx` | new | The frame: `header` with wordmark, `nav` built from the registry, `main` with the router `Outlet`. Takes `sections` as a prop. |
| `shell/NotFound.tsx` | new | The not-found view: an `h1` "Page not found" and one sentence. |
| `App.tsx` | rewrite | `App({ sections = defaultSections })` returns the `Routes` tree. Contains no router provider. |
| `main.tsx` | edit | Wrap `<App />` in `BrowserRouter`; import `./styles.css`. |
| `styles.css` | new | Custom properties and the layout rules. |
| `App.test.tsx` | rewrite | Shell tests (see "Tests"). Keeps the existing document-title test. |

Nothing outside `frontend/src/` changes: no backend, CI, `package.json`, `vite.config.ts`, `index.html` or docs.

### Approach

- **Registry shape** (`sections/registry.ts`):

  ```ts
  import type { ComponentType } from "react";

  export interface Section {
    id: string;        // stable, unique key
    label: string;     // text shown in the navigation
    path: string;      // absolute client-side path, e.g. "/"
    component: ComponentType;
  }

  export const sections: readonly Section[] = [
    { id: "home", label: "Home", path: "/", component: Home },
  ];
  ```

- **Routes** (`App.tsx`): one pathless layout route whose element is `<Shell sections={sections} />`. Its children are one `<Route>` per registry entry (`key=id`, `path=path`, element `<section.component />`) plus `<Route path="*" element={<NotFound />} />`. Because not-found is a child of the layout route, the frame stays.
- **Navigation** (`Shell.tsx`): `<nav aria-label="Sections"><ul>` with one `<li><NavLink to={path}>{label}</NavLink></li>` per entry. `NavLink` sets `aria-current="page"` on the active link by itself; no hand-written active logic. The active link is styled through the `[aria-current="page"]` selector, so the visual state and the assistive state can't drift apart.
- **Router provider placement:** `BrowserRouter` lives in `main.tsx`, not in `App`. Tests render `<MemoryRouter initialEntries={[path]}><App sections={...} /></MemoryRouter>`. The backend SPA fallback (T6, #25) returns `index.html` for unknown non-API paths, so `BrowserRouter` URLs survive a reload; nothing in this task depends on T6 at test time.
- **Wordmark:** plain text in the `header` (a `<p>` or `<span>` with a class), not a heading and not a link. Each view owns the single `h1`.
- **CSS** (`styles.css`): `:root` custom properties, roughly `--color-bg`, `--color-surface`, `--color-text`, `--color-muted`, `--color-accent`, `--color-border`, `--space-1..4`, `--font-family`, `--font-size-base`, `--line-height`. Layout is a CSS grid: header across the top, navigation as a left column, content to its right. Light scheme only. Class names are plain (`.shell`, `.shell-header`, `.shell-nav`, `.shell-main`, `.wordmark`); no CSS modules.

### React Router version note

The lockfile pins `react-router` 8.5.3, imported from `"react-router"` (there is no `react-router-dom` dependency). The plan relies only on the long-stable declarative API: `BrowserRouter`, `MemoryRouter`, `Routes`, `Route`, `Outlet`, `NavLink`. The executor must confirm these exports and `NavLink`'s automatic `aria-current="page"` against the installed package's types before writing code. If an export has moved (for example DOM routers under `react-router/dom`), use the installed location; this doesn't change the design. Also confirm that `NavLink to="/"` is active only at exactly `/` (documented special case). If it isn't in this version, pass `end` for the `/` entry. The "no link is current on an unknown path" test covers this.

### Tests (`App.test.tsx`, vitest + Testing Library)

A small local helper `renderApp(path, sections?)` wraps `App` in `MemoryRouter`. Synthetic data only.

1. At `/`: the banner landmark contains "MILES"; the navigation (role `navigation`) contains a link named "Home"; the `main` landmark contains the Home heading. (O7, frame half.)
2. With a registry of Home plus a synthetic section (`id: "synthetic"`, `label: "Synthetic"`, `path: "/synthetic"`, a stub component): the navigation shows a "Synthetic" link; clicking it with `user-event` renders the stub in `main`; rendering directly at `/synthetic` does too.
3. At `/`, the Home link has `aria-current="page"`. In test 2, after navigating, the Synthetic link has it and the Home link doesn't.
4. At `/no-such-path`: `main` contains the not-found message; the banner, wordmark and navigation are still present; no link has `aria-current`.
5. The default registry contains exactly one entry, with `id` "home" and `path` "/" (guards against placeholder sections).
6. The existing `index.html` title test is kept unchanged.

The existing "renders MILES as a heading" test is replaced by test 1, because the wordmark is no longer a heading.

### Alternatives considered and rejected

- **Data router (`createBrowserRouter` + `RouterProvider`).** Rejected: no loaders or actions are needed, and building route objects per injected registry makes the test seam heavier than a prop.
- **Registry via React context or a `registerSection()` function.** Rejected: more machinery than "one list". A prop with a default satisfies the injection requirement (rule 3).
- **`BrowserRouter` inside `App`.** Rejected: tests would need to drive `window.history` instead of `MemoryRouter`.
- **Wordmark as `h1` on every page.** Rejected: every view would share the same `h1`, or have two. Section titles are the more useful page heading for screen-reader navigation.
- **Wordmark as a link to `/`.** Rejected: a second Home link adds a Tab stop before the navigation for no gain while Home is in the list.
- **Skip-to-content link.** Rejected for now: with one navigation entry it saves nothing, and it's not in scope §3.8. Worth revisiting when sections are added.
- **CSS modules or a CSS framework.** Rejected by scope §3.8 and §5.
- **Dark mode via `prefers-color-scheme`.** Rejected: scope §5 excludes theming; one light palette is the smallest thing that meets contrast.

## Acceptance criteria

- [ ] The shell renders the MILES name, a navigation containing Home, and the Home section in the main area (test 1).
- [ ] A test that supplies a registry with an extra synthetic section sees it in the navigation and can route to it (test 2). `Shell` and `App` contain no hardcoded section, label or path.
- [ ] The current section's link is marked `aria-current="page"` (test 3).
- [ ] An unknown path renders the not-found message with the frame still present (test 4).
- [ ] Only Home is registered (test 5). No placeholder sections for Systems, Tasks, Calendar, chat or Day plan.
- [ ] The layout uses `header`, `nav` and `main` elements; the navigation is a list of real links.
- [ ] Styling is plain CSS with custom properties; body text and link colours meet 4.5:1 contrast; focus outline is visible. Contrast ratios for the chosen colour pairs are stated in the PR description.
- [ ] No component library, CSS framework, theming option, dark mode toggle, logo or icon asset. No API client or `fetch` call (T11).
- [ ] `frontend/package.json` and `frontend/package-lock.json` are unchanged. No directory named `state` exists in the diff.
- [ ] Tests written and passing; `npm run check` passes locally (lint, typecheck, pytest, vitest, build).
- [ ] CI green (backend and frontend jobs).
- [ ] Permanent documentation: no change in this task. `docs/architecture.md` and the README setup section are T12 (#31), which documents the registry convention. The PR description says so explicitly.

## Design notes

### Rendered structure

```
<div class="shell">
  <header class="shell-header"><p class="wordmark">MILES</p></header>
  <nav class="shell-nav" aria-label="Sections">
    <ul><li><a href="/" aria-current="page">Home</a></li></ul>
  </nav>
  <main class="shell-main"> <!-- Outlet: section component or NotFound --> </main>
</div>
```

DOM order is header, nav, main, so Tab order matches the visual order.

### Edge cases

- **Unknown path:** not-found view, no current link, frame intact. The backend returns HTTP 200 for it (T6 fallback); that is expected for a SPA and out of scope here.
- **Nested paths** (for example `/synthetic/123`): not matched by a section's exact path, so they show not-found. Sections that need sub-routes are a later epic's decision; no `/*` wildcard is added now.
- **Duplicate `id` or `path` in a registry:** not validated at runtime. The list is hand-written and reviewed; a validator would be speculative.
- **Empty registry:** renders the frame with an empty list and not-found at `/`. No special handling.
- **Trailing slash / case:** React Router defaults. Not customised.
- **Focus after navigation:** stays on the activated link (browser/React default). No focus management or route announcer is added.
- **Document title:** stays "MILES" on every route. No per-section titles.
- **Narrow windows:** no responsive breakpoints (mobile is ML-14). The grid must simply not break at the default desktop window size.

### Boundaries with neighbouring tasks

- **T6 (#25):** owns serving `frontend/dist` and the SPA fallback. Untouched.
- **T11 (#30):** owns the API client and Home's loading/connected/error states. It will replace the body of `sections/Home.tsx`; keep that file free of anything T11 would have to unpick.
- **T12 (#31):** owns docs.
- **#49 (ML-28):** will consume the registry for the command palette. No fields, hooks or exports are added for it now.

## Assumptions

- ASSUMED: The layout is a header across the top with the navigation as a left-hand column and content to the right (because the issue names the parts but not their arrangement, and a side list scales to the six or so sections later epics add). **User-visible.**
- ASSUMED: The wordmark is plain text, not a heading and not a link to Home; each view has its own `h1` (because one `h1` per view is the conventional accessible structure and a second Home link adds a Tab stop). **User-visible.** Replaces the scaffold's "MILES heading" test.
- ASSUMED: Home's static content is the heading "Home" and one neutral sentence such as "Welcome to MILES." that makes no claim about backend status (because T11 owns status, and a static "running" message could be false). **User-visible, temporary.**
- ASSUMED: Not-found shows "Page not found" plus one sentence, with no extra "back to Home" link (because the navigation's Home link is already one Tab stop away). **User-visible.**
- ASSUMED: One light colour palette only, system font stack, no `prefers-color-scheme` handling (because scope §5 excludes theming and dark mode, and web fonts would be an outbound call). **User-visible.**
- ASSUMED: `BrowserRouter` (history URLs), not hash routing (because T6's SPA fallback exists for exactly this and scope §3.6 says client routes survive a reload). **User-visible** (URL shape).
- ASSUMED: The registry is injected as an optional `sections` prop on `App` (because it is the smallest seam that satisfies "injectable enough for a test").
- ASSUMED: Section paths match exactly; no nested-route wildcard (because no section needs sub-routes yet).
- ASSUMED: The navigation landmark's accessible name is "Sections" (because a labelled `nav` is good practice and the registry calls its entries sections).
- ASSUMED: The document title stays "MILES" on all routes (because scope §3.8 says "The document title is MILES" and per-section titles aren't asked for).
- ASSUMED: No skip link, focus management on route change, or keyboard shortcuts (because hard rule 7 doesn't license extra features, native links already make the shell fully keyboard-operable, and shortcuts are #49).
- ASSUMED: No runtime validation of the registry for duplicate ids or paths (because it is a short hand-written list).
- ASSUMED: No permanent docs are changed in this task (because the issue assigns docs to T12).
- ASSUMED: Files are grouped as `sections/` and `shell/` under `frontend/src/` (because later epics add section components next to the registry; neither name collides with the ignored `state/`).
- ASSUMED: Hard rule 7 ("Manual steps are fast") applies although it may not be on `main` yet (because the pipeline brief states it is the owner's current rule).

## Open Questions

None blocking. For the owner to confirm at review if desired:

1. Navigation on the left (assumed) or along the top?
2. Should the wordmark link to Home?
