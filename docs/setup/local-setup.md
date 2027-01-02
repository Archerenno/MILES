# Local setup

The merge-guard hook needs `jq` (`winget install jqlang.jq`) on Git Bash's PATH, and runs under Git Bash. Without `jq` it fails closed: it blocks every merge.

Requires [uv](https://docs.astral.sh/uv/) and Node.js 26 (see `.node-version`; for the npm task runner and the frontend). uv provisions Python 3.15 from `.python-version`.

**First time.** From the repo root:

```powershell
npm run setup    # uv sync (creates .venv), then npm ci in frontend/
npm run build    # builds the UI into frontend/dist, which the backend serves
uv run miles     # opens the MILES window
```

Without the build, MILES starts but shows a "UI not built" page.

**Running MILES.** `uv run miles` opens the desktop window; closing it stops MILES. `uv run miles serve` runs the server only, until Ctrl+C; open `http://127.0.0.1:8765` in a browser. **Both commands create or upgrade the configured database. Before upgrading an existing one they copy it beside the original (see [Migrations](../architecture.md#migrations)). In the main checkout that is the real `private/miles.db`, so set `MILES_DB_PATH` (and `MILES_PRIVATE_DIR`) to a temporary location first when you only want to try something.**

**One click and start with Windows.** See [`start-with-windows.md`](start-with-windows.md).

**Checks.**

```powershell
npm run check    # lint, test and build: the same checks as CI; run setup first
npm run lint     # ruff check, ruff format check and the TypeScript typecheck
npm run test     # pytest, then vitest
npm run format   # apply ruff formatting
npm run dev:ui   # Vite dev server for the UI; /api calls need a backend on port 8775 (see "Dev proxy" in docs/conventions/frontend.md)
npm run fake-claude   # MILES with a fake Claude on a temporary database; add "-- --help" for the options
npm run fake-calendar   # MILES with invented calendars; first set MILES_DB_PATH and MILES_PRIVATE_DIR to temporary paths
```

**Settings.** A `.env` file is optional: the defaults work. To change a setting, run `cp .env.example .env` and edit the copy. It has eighteen keys:

- `MILES_DB_PATH`: the SQLite database file (default `private/miles.db`).
- `MILES_PRIVATE_DIR`: the folder for personal exports and staging (default `private`).
- `MILES_PORT`: the local port for the HTTP server (default `8765`).
- `MILES_ANTHROPIC_API_KEY`: the Claude API key (default blank: no key). Setup: [`docs/setup/claude-api-key.md`](claude-api-key.md).
- `MILES_AI_MONTHLY_CAP_NZD`: the monthly budget for Claude calls, in NZ dollars (default `30`).
- `MILES_AI_HARD_STOP`: refuse every Claude call once the cap is reached (default `false`).
- `MILES_AI_NZD_PER_USD`: the fixed exchange rate used to cost Claude calls (default `1.90`).
- `MILES_ICLOUD_USERNAME`: the Apple ID email for the iCloud calendar (default blank: not set). Setup: [`docs/setup/calendar-credentials.md`](calendar-credentials.md).
- `MILES_ICLOUD_APP_PASSWORD`: the iCloud app-specific password (default blank: not set). Setup: [`docs/setup/calendar-credentials.md`](calendar-credentials.md).
- `MILES_BACKUP_DIR`: the folder for encrypted backups, as a full path (default blank: not set). Don't put quotes round it: in double quotes, some backslashes change the path.
- `MILES_BACKUP_PASSPHRASE`: the passphrase the backups are encrypted with (default blank: not set). A backup can't be restored without it.
- `MILES_BACKUP_KEEP_DAILY`: daily backups to keep (default `7`, at least 1).
- `MILES_BACKUP_KEEP_WEEKLY`: weekly backups to keep (default `4`).
- `MILES_BACKUP_KEEP_MONTHLY`: monthly backups to keep (default `6`).
- `MILES_VOICE`: turn on the talk key, speech and notifications, on Windows only (default `false`). It has no effect for now.
- `MILES_VOICE_KEY`: the key that starts a recording and, pressed again, sends it: `copilot`, or `ctrl`, `alt` or `win` (`shift` can be added) and one key, such as `ctrl+alt+space` (default `copilot`). A bad value stops MILES at start, even with voice off.
- `MILES_GARMIN_API_KEY`: the Garmin API key (default blank: not set). Not used yet. Setup: [`docs/setup/garmin-key.md`](garmin-key.md).
- `MILES_GARMIN_KEY_EXPIRES`: the day the Garmin key expires, as `YYYY-MM-DD` (optional, default blank). Not used yet.

MILES doesn't make backups yet, so the five backup settings have no effect for now.

Environment variables beat `.env`, which beats the defaults. A relative database or private folder path resolves against the repo root. `.env` is gitignored.

`MILES_DB_PATH` and `MILES_PRIVATE_DIR` can't be empty or blank: remove the line to use the default. Inside this repo, the private folder must be, or be under, a folder named `private`, which Git ignores. Otherwise the desktop window doesn't open. `uv run miles serve` still starts. `~` isn't expanded, so write the full path.

`uv.lock` is committed. Don't regenerate it unless you're intentionally changing dependencies. CI runs `uv sync --locked` and fails if the lock is stale.

How the parts fit together, and what later work must follow: [`docs/architecture.md`](../architecture.md).
