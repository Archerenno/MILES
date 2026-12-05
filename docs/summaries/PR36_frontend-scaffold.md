# PR #36 summary: frontend scaffold (issue #28, T9 of epic #19)

Branch: `feat/issue-28-frontend-scaffold`. Plan: `plan/issue-28-frontend-scaffold.md`. Review: approved in round 1 with no declined rounds. CI: `backend` and `frontend` jobs both green on the PR.

## 1. Criticality

Criticality: high

- **It changes CI.** `.github/workflows/ci.yml` gets a second job (`frontend`), and the root `package.json` scripts that every local workflow runs through (`setup`, `lint`, `test`, `check`) now need Node as well as uv. CI and environment configuration is a high trigger on its own.
- **It adds new third-party dependencies.** There are twelve direct npm packages and a 2,300-line lockfile. That alone is a med trigger. Two of them (`@testing-library/user-event`, `@testing-library/jest-dom`) aren't named in the scope and were flagged by both the planner and the reviewer.
- **Some acceptance criteria are verified by hand, not by a test.** The `/api` dev proxy, `npm run setup` from a clean checkout on Windows, the clean `git status` after check and build, and the README content were all checked by hand or by reading the config. That is a high trigger.
- **What keeps the blast radius small:** the PR adds no user-facing product behaviour beyond a page that says "MILES". The `backend` CI job is unchanged (the diff only appends lines), no Python files changed, and the plan was followed with no reported divergence.

## 2. What was built vs. what was planned

All the planned work shipped. The PR reports no deviations, and the diff matches the plan's file list, scripts, config and CI job line by line. TypeScript 7 worked, so the planned fallback to 6.x wasn't needed.

### 2.1 A place for UI code that later tasks can use without touching tooling

**Problem:** T10 (the shell frame) and T11 (data on screen) need to write React components and tests straight away. If each of them also had to add packages, they would each change the lockfile, conflict with each other and possibly break CI's `npm ci`.

**What shipped:** a self-contained `frontend/` directory with its own `package.json` and committed `package-lock.json`. Every dependency the epic's UI needs is declared up front:
- runtime: React 19, React DOM and React Router 8 (the current `react-router` package, not the legacy `react-router-dom`)
- build and dev: Vite 8 with its React plugin, TypeScript 7 in strict mode
- tests: vitest 5 with jsdom as the simulated browser, plus Testing Library (`react`, `dom`, `jest-dom`, `user-event`)
- types: React, React DOM and Node

React Router is declared but not used yet, because T10 owns routing. The lockfile was generated from a clean `node_modules`, so it includes the Linux x64 native binaries (the Rolldown bundler, the native TypeScript compiler and lightningcss) that CI needs even though it was created on Windows.

### 2.2 A minimal app that proves the toolchain works end to end

**Problem:** without some real code, nothing shows that compile, test, bundle and serve all work together.

**What shipped:** the smallest app that exercises every stage. `frontend/index.html` sets the page title to "MILES" and loads `src/main.tsx`, which mounts the `App` component in React's `StrictMode`. `App` (`src/App.tsx`) renders only an `<h1>MILES</h1>`. There's no CSS, layout or router on purpose: T10 owns the shell, and this task only had to prove the tooling. If the `#root` element is missing, `main.tsx` throws a clear error instead of failing silently.

### 2.3 Tests

`frontend/src/App.test.tsx` has two tests:
1. Rendering `App` produces a heading whose accessible name is "MILES".
2. The raw text of `index.html` contains `<title>MILES</title>`. This reads the HTML file rather than checking `document.title`, because jsdom never loads `index.html` and the title is static HTML at this stage. The planned `?raw` import worked, so the `node:fs` fallback wasn't needed.

`src/test-setup.ts` loads jest-dom's matchers (such as `toBeInTheDocument`) and unmounts rendered components after each test. Test files import `describe`, `it` and `expect` from vitest explicitly; vitest's globals mode is off, so no extra type configuration is needed.

### 2.4 Build output and the dev-server proxy

**Production build:** `vite build` writes to `frontend/dist` and empties the folder first, so stale files never linger. A later task (the backend serving the UI) will serve from that folder.

**Dev proxy:** in development the UI runs on Vite's own server, while the API lives on the FastAPI backend. `frontend/vite.config.ts` forwards any `/api/...` request to `http://127.0.0.1:<port>`. The port is `MILES_PORT`, read with the same rule the backend uses: the process environment first, then the repo-root `.env`, then the default `8765`. That way, changing the port in `.env` moves both sides together. The target is `127.0.0.1` rather than `localhost` because the backend binds IPv4 loopback only, and Node may resolve `localhost` to IPv6 `::1`. The bundle itself can't see the repo-root `.env`: Vite's client-side variables still come only from `frontend/` with the `VITE_` prefix, and no such file exists.

### 2.5 Root npm scripts: one command set for both halves

**Problem:** the README makes `npm run …` the interface for local work. Until now those scripts only drove the Python side.

**What shipped:** the root `package.json` (still dependency-free) now chains both toolchains:
- `setup`: `uv sync`, then `npm ci` in `frontend/`
- `lint`: ruff check, ruff format check, then the TypeScript typecheck
- `test`: pytest, then a single vitest run that exits by itself
- `check`: lint, test and build
- new `build` and `dev:ui` scripts
- `format` is unchanged

Each frontend step calls `npm --prefix frontend run <script>`, which works the same in Windows `cmd.exe` and Linux `sh`.

### 2.6 CI: an independent frontend job

`.github/workflows/ci.yml` gains a `frontend` job appended after `backend`. It installs Node from `.node-version` (major 26) using `actions/setup-node@v7`, caches npm on `frontend/package-lock.json`, and runs `npm ci`, typecheck, test and build inside `frontend/`. It calls the `frontend/` scripts directly rather than the root scripts, because the root scripts also run `uv`, which would force the job to install Python. Neither job waits on the other.

### 2.7 README

A "Frontend conventions" list now follows "Backend conventions". It covers the layout, the rule against casual re-locking and how to re-lock safely, the script mapping between the root, `frontend/` and CI, the dev proxy, the `setup-node` pin, and the rule against naming a directory `state`. The existing "npm scripts are the interface" bullet was reworded only to name the `backend` job, now that there are two.

## 3. Key decisions, conventions and gotchas

### 3.1 Decisions made by the planner in pipeline mode (confirm these)

- **`@testing-library/user-event` and `@testing-library/jest-dom` were added without being named in the scope.** The planner and the reviewer both flagged this. The reason was to declare everything T10 (keyboard-navigation tests) and T11 might need now, so neither touches the lockfile. If you'd rather keep strictly to the scope, removing them means re-locking here and rewriting the `toBeInTheDocument` assertion and the setup import.
- **Latest majors everywhere, including TypeScript 7.** TypeScript 7 is the new native compiler and is very recent. It works today, but expect ecosystem rough edges.
- **jsdom as the simulated DOM**, not happy-dom.
- **`react-router` v8**, not `react-router-dom`.
- **`.node-version` contains just `26`.** CI resolves the newest 26.x at run time, so the Node patch version can change between runs.
- **`build` doesn't typecheck.** `vite build` doesn't run `tsc`, so `npm --prefix frontend run build` on its own can succeed with type errors. `check` and CI both run the typecheck separately.
- **The title test reads `index.html`.** It doesn't test a runtime `document.title`. If T10 or later sets the title dynamically, it needs its own test.
- **The README gained "Frontend conventions" ahead of T12.** T12 still owns "Local setup" and `docs/architecture.md`.

### 3.2 Gotchas

- **`npm run check` now needs Node 26 and `npm run setup` first.** A worktree set up only for the backend will fail at the typecheck step until `npm ci` has run in `frontend/`.
- **Vitest reads the repo-root `.env`.** Vitest evaluates `vite.config.ts`, so `loadEnv` reads the repo-root `.env` during tests too. Only `MILES_PORT` is picked up (the `MILES_` prefix filter), and only the proxy uses it, so nothing reaches test code or the bundle. Keep this in mind before adding other `MILES_` keys that might seem harmless to expose here.
- **The root `.gitignore` ignores `state/` anywhere in the tree.** A future `frontend/src/state/` directory would be silently left out of commits. The README records this rule.
- **The README's "Local setup" section is now slightly out of date.** It says Node.js is needed "for the npm task runner" but doesn't say which version, and it doesn't mention that `setup` and `check` now cover the frontend. T12 owns rewriting it, so until then a newcomer has to find the Node 26 pin in "Frontend conventions".
- **There will be a merge conflict with PR #35 (T2).** PR #35 is open in parallel and may edit the same root `package.json` and `ci.yml`. This PR changes only specific script values and appends a CI job. Whichever PR merges second should rebase and re-run `npm run check`.
- **`setup-node@v7` floats within its major**, unlike `setup-uv`, which is pinned to an exact tag. That's consistent with how `actions/checkout` is pinned.

## 4. Check before merging

1. Decide whether `@testing-library/user-event` and `@testing-library/jest-dom` should stay (see 3.1).
2. Confirm you're happy with TypeScript 7 and Node 26 as the baseline.
3. Run `npm run setup` and `npm run check` once on your Windows machine (rows 6.1 and 6.2). The PR says this was verified locally, but only Linux is covered by CI.
4. Decide the merge order with PR #35 and make sure the second PR rebases.

## 5. Proposed doc changes (drafted, not applied)

### 5.1 `README.md`

The PR already adds "Frontend conventions" and rewords one bullet, so no further README change is needed for this task. Optional, if you don't want to wait for T12: change "Node.js (for the npm task runner)" under "Local setup" to "Node.js 26 (see `.node-version`; for the npm task runner and the frontend)", and change the description of `npm run check` there to say it also runs the typecheck, vitest and the build.

### 5.2 `docs/TESTING_AND_EVALUATION.md`

Add a new section 2, "Manual Frontend Scaffold Testing (dev/test-only)", with the table in section 6 below, and add it to the Contents list. Existing section 1 rows are affected in two places:
- **Section 1, "Fresh setup on Windows":** `npm run setup` now also runs `npm ci` in `frontend/`. Replace the row's expected output with: "...installs packages without errors, then `npm ci` installs frontend packages without errors. `git status` shows no change to `uv.lock` or `frontend/package-lock.json`." Also add Node 26 to its prerequisites.
- **Section 1, "Full check passes":** `npm run check` now also runs the typecheck, vitest and the build. Replace the expected output so it also lists `tsc` exiting cleanly, vitest reporting `2 passed`, and Vite reporting a successful build into `frontend/dist`. Also update the intro sentence above the section 1 table, which mentions only the `backend` job.

### 5.3 `docs/TODO.md`

Optional follow-up: "When TypeScript 7's ecosystem settles, revisit whether `build` should run `tsc --noEmit` so a standalone `npm run build` can't ship type errors." This is a suggestion only; nothing needs it now.

## 6. Manual testing for this branch

These are all new rows. Two section 1 rows change as well (see 5.2).

| Functionality | How to simulate/test | Expected output |
|---|---|---|
| 6.1 Fresh setup installs both toolchains (Windows) | On Windows 11 with uv and Node 26 installed, check out the branch, delete `frontend\node_modules` if present, and run `npm run setup` in `cmd.exe` | `uv sync` completes, then `npm ci` in `frontend/` reports `added N packages` with no errors. `git status` shows no change to `frontend/package-lock.json` or `uv.lock` |
| 6.2 Full check runs every step (Windows) | After 6.1, run `npm run check` in `cmd.exe` | In order: ruff prints `All checks passed!`, the format check reports everything already formatted, `tsc --noEmit` prints nothing, pytest reports `4 passed`, vitest reports `2 passed` and exits by itself, and Vite reports a build into `dist/`. Exit code 0 |
| 6.3 Production build has the MILES title | Run `npm run build`, then open `frontend\dist\index.html` in a text editor | The file exists and contains `<title>MILES</title>` and a `<script type="module" ... src="/assets/index-<hash>.js">` tag |
| 6.4 Build clears stale output | Create `frontend\dist\stale.txt`, run `npm run build`, then list `frontend\dist` | `stale.txt` is gone |
| 6.5 Dev server renders MILES | Run `npm run dev:ui` and open the URL Vite prints (normally `http://localhost:5173/`) | The browser tab title is `MILES` and the page shows a large "MILES" heading. No console errors |
| 6.6 Dev proxy targets the default port | With no `MILES_PORT` set and no `.env`, start a dummy server with `uv run python -m http.server 8765 --bind 127.0.0.1`, run `npm run dev:ui`, then `curl -i http://localhost:5173/api/` | The dummy server logs `GET /api/` and curl gets its 404 response (Python's error page), not Vite's HTML |
| 6.7 Dev proxy follows `MILES_PORT` from `.env` | Create a repo-root `.env` with `MILES_PORT=9001`, start the dummy server on port 9001 (as in 6.6), restart `npm run dev:ui`, then `curl -i http://localhost:5173/api/`. Afterwards, delete `.env` | The request reaches the server on 9001. With nothing listening on 9001, the dev server logs an `http proxy error ... ECONNREFUSED 127.0.0.1:9001` instead |
| 6.8 Process env overrides `.env` | Keep `.env` with `MILES_PORT=9001`, run `set MILES_PORT=9002` in the same `cmd.exe`, then `npm run dev:ui` and curl as above | Proxy errors (or hits) name port `9002`, not `9001` |
| 6.9 Backend down doesn't break the UI | With nothing listening on 8765, run `npm run dev:ui`, open the page, then `curl -i http://localhost:5173/api/x` | The page still renders "MILES". The curl gets an error status (500/502) and the terminal logs a proxy `ECONNREFUSED` |
| 6.10 Typecheck catches errors | Change `App.tsx` to `const n: number = "x"; export default function App() { return <h1>MILES</h1>; }`, run `npm run lint`, then revert | ruff passes, then `tsc` reports a `TS2322` "Type 'string' is not assignable to type 'number'" error and the script exits non-zero |
| 6.11 Failing UI test fails `npm run test` | Change the heading text in `App.tsx` to `MILE`, run `npm run test`, then revert | pytest passes, then vitest reports `1 failed` for `renders MILES` and the script exits non-zero |
| 6.12 Generated files stay untracked | After 6.1 to 6.4, run `git status --porcelain` | No output: `frontend/node_modules` and `frontend/dist` are ignored |
| 6.13 CI frontend job on a PR | Open any PR (or look at PR #36's checks) | Two checks appear, `CI / backend` and `CI / frontend`, and they run in parallel. `frontend` runs checkout, setup-node (Node 26.x), `npm ci`, typecheck, test and build, and passes |
| 6.14 CI rejects a stale npm lockfile | On a scratch branch, add a dependency to `frontend/package.json` by hand without re-locking, push, and open a draft PR | The `CI / frontend` job fails at `npm ci` with an error that `package.json` and `package-lock.json` are not in sync. `CI / backend` is unaffected |

## 7. Recommendation

**Ready to merge? Yes, with a human decision.** The rating is high because this PR touches CI and environment configuration and some criteria were checked by hand, not because of a known defect. The code matches the plan exactly, review approved it in round 1, and both CI jobs are green. Before merging, settle the two flagged Testing Library packages and run rows 6.1 and 6.2 on Windows.

**Suggested further changes:** none required. The only optional items are the README prerequisite note in 5.1 (otherwise left to T12) and the TODO in 5.3.
