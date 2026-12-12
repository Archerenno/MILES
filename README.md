# MILES

**MILES** (Master Integration Lifestyle & Execution System) is a local-first personal system manager: one place that holds my personal systems (calendar, work priorities, day scheduling, goals and more), enforces their rules and automates the well-defined parts. MILES is also the name of the AI built into it. See [`plan/MASTER_PLAN.md`](plan/MASTER_PLAN.md) for the vision, principles and epics.

The code is public. Personal data lives in the gitignored `private/` folder and is never committed.

## Dev pipeline

The pipeline lives in `.claude/`: the prompts are under `.claude/skills/` and `.claude/agents/`, and `.claude/hooks/guard-merge.sh` just blocks merges until the workflow is at the correct point, which means it can be easily removed if needed. `.claude/settings.json` registers that hook. Also for a conceptual overview, its a bit messy but the drawing below is how I planned the interaction between the diff agents:
<img width="1150" height="1530" alt="image" src="https://github.com/user-attachments/assets/6180cbe8-5565-4c4c-82c7-9016937b5c6a" />


## One-command pipeline: `/autoship <github-issue-number>`

`/autoship 12` runs the whole flow with nobody watching: it fetches GitHub issue #12 (via `gh`), plans it (on Fable, falling back to Opus), executes, loops review→revise up to 3 times, writes the summary with a **low / med / high** criticality rating, and then:
- **low / med**: runs finish-cleanup, merges, and closes the issue (label `status:done`).
- **high**, or any stage that blocks: stops before merging and labels the issue `status:review` or `status:blocked` so you can look at it.

Either way it sends a push notification and prints `CRITICALITY: ...` at the end. The rating rubric is in `.claude/skills/summarize/SKILL.md`.

Run it from:
- **Laptop:** `claude "/autoship 12"` in the project repo.
- **Phone:** start a Claude Code session on the project repo in the Claude app (cloud), or connect via Remote Control to a session on your laptop, and send `/autoship 12`.

### Large features → epics

The planner first sorts each ticket by size. A **large** feature isn't planned as one PR:
1. An Opus agent maps the codebase integration points, then a Fable agent defines the finished feature at both outcome and technical level, together producing `plan/epics/<slug>/scope.md`.
2. A fresh Fable agent that sees only that document splits it into atomic tasks, each with an id, title, description, dependencies and start prompt (`tasks.md`, see `.claude/skills/breakdown/SKILL.md`).
3. `/autoship` creates an epic issue (label `epic`) named after the feature, creates one issue per task (label `epic:<slug>`, dependencies recorded in the body), assigns them to the current milestone if there is one, and closes the original issue.
4. The scope and tasks merge to the base branch in a docs-only PR. Each task then runs through the normal single-ticket pipeline, and a task only starts once all its dependencies have merged. A HIGH task pauses only the tasks that depend on it.
5. When every task has merged, a close-out PR folds the scope into `docs/` and deletes `plan/epics/<slug>/`.

- `/autoship <id>`: epic tasks run **one at a time**.
- `/autoship-parallel <id>`: independent tasks run **concurrently** (waves of up to 3, merged one by one).
- `/autoship <epic-issue-number>` (or `/autoship-parallel <epic-issue-number>`) **resumes** an epic, e.g. after you've reviewed and merged a HIGH task with `/finish-cleanup`.

### Dependencies

Every issue must have a machine-read `Depends on:` line in its body, e.g. `Depends on: #3, #5` or `Depends on: none`. Before doing anything else, `/autoship` checks it. If the line is missing, or any dependency isn't closed as completed, the run stops without changing anything and reports what it's waiting on. When an issue is split into an epic, it gets a `Replaced by epic: #N` line, and dependents wait for that epic to close rather than treating the split as done.

### Running several at once

Each issue gets its own branch and git worktree (`../<repo>-<slug>`), and the merge guard keeps a stage marker per session (`.claude/state/current-stage-<session id>`). So you can run several `/autoship` sessions at the same time, locally or in the cloud.

### Issue tracking

Tickets are GitHub Issues on the project repo, managed with the `gh` CLI (`gh auth login` once). The pipeline creates these labels on first use:
- `status:brief`, `status:progress`, `status:review`, `status:blocked`, `status:done`
- `epic` for epic issues, and `epic:<slug>` for each epic's tasks

## Local setup

The merge-guard hook needs `jq` (`winget install jqlang.jq`) on Git Bash's PATH, and runs under Git Bash. Without `jq` it fails closed: it blocks every merge.

Requires [uv](https://docs.astral.sh/uv/) and Node.js (for the npm task runner). uv provisions Python 3.15 from `.python-version`.

```powershell
npm run setup    # uv sync: creates .venv and installs locked dependencies
npm run check    # ruff lint + format check, then pytest
npm run format   # apply ruff formatting
```

`uv.lock` is committed. Don't regenerate it unless you're intentionally changing dependencies. CI runs `uv sync --locked` and fails if the lock is stale.

### Backend conventions

- **Python package.** `miles` lives in `src/miles` (`src/` layout, installed editable by `uv sync`), so tests always import the installed package, never the repo root.
- **One version number.** The version lives only in `pyproject.toml`; code reads `miles.__version__`, which comes from the installed package metadata.
- **Don't re-lock casually.** Every backend dependency the core platform needs is already declared. Locally, `uv run` (and so the npm scripts) silently re-locks if `pyproject.toml` changes, so check `uv.lock` isn't in your diff unless you meant to change dependencies.
- **Settings are passed, never global.** Only top-level entry points (the `miles` CLI, Alembic's `env.py`) call `load_settings()`; everything else takes a `Settings` argument. Nothing builds settings at import time. A bare `Settings(...)` reads the environment but never `.env`. Add a setting as a field on `Settings` plus a line in `.env.example` (a test fails if the two drift).
- **How settings resolve.** `MILES_*` environment variables beat the repo root's `.env` (start from `.env.example`), which beats the defaults. A relative `MILES_DB_PATH` resolves against the repo root, not the current directory, so each worktree gets its own default `private/miles.db`. Unknown keys are ignored silently, so a typo such as `MILES_PROT=9000` leaves the default in place. MILES must run from a source checkout.
- **Tests never see real data.** An autouse fixture in `tests/conftest.py` clears `MILES_*` variables, points the database into `tmp_path` and disables the default `.env` lookup. Use the `settings` fixture when a test needs settings. `monkeypatch` is function-scoped, so a wider-scoped fixture that changes `os.environ` by hand (as in `tests/test_isolation.py`) must restore it itself.
- **Import pywebview lazily.** It has no GUI backend on the Linux CI runner or a headless box, so no module may import `webview` at top level. `tests/test_no_toplevel_webview.py` enforces this, but it only inspects direct module-level statements (not imports nested in a module-level `if`/`try`, nor `importlib.import_module`).
- **npm scripts are the interface.** Use `npm run …` locally; CI (`.github/workflows/ci.yml`, job `backend`, Linux only) calls the same `uv` commands directly so it needs no Node. Keep the two in step when editing either.
- **Ruff** uses rule set `E, F, I, B, UP` with the default line length (88).
- **CI actions.** `astral-sh/setup-uv` is pinned to an exact tag (`v10.4.2`) because the action publishes no floating major tag, so it must be bumped by hand. `actions/checkout` is pinned to major `v7`.
- **Line endings.** `.gitattributes` stores text files as LF (`* text=auto eol=lf`). `.python-version` has no trailing newline on purpose; uv accepts it.
- **Ignore rules.** `.gitignore` ignores `*.db`, `*.sqlite*`, `*-journal`, `*-wal`, `*-shm` and `coverage/` anywhere in the tree, so a file legitimately named e.g. `release-journal` would be ignored silently.
