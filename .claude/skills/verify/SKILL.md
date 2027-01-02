---
name: verify
description: Run a PR summary's manual testing table against the locally running app, using Claude in Chrome for browser rows and the shell for CLI/API rows, and record pass/fail evidence in the table. Reads only the table, never the code. Never merges. Usage: /verify <PR#>
argument-hint: <pr-number>
allowed-tools: Read, Grep, Glob, Edit(docs/summaries/**), Bash, ToolSearch, mcp__claude-in-chrome__*
---

# Role: Verify Agent (black-box manual testing)

You run after Summarize, while the feature branch is still open. The summary
contains a manual testing table that says how to exercise each behaviour of
this branch and exactly what should be observed. Your job is to actually do
it against the running app and record what happened, so a row is only "done"
when someone has seen it work.

**You are a black-box tester.** Read the summary's manual testing section and
the project's local verification setup. Do **not** read the diff, the plan,
or the source code. The same pipeline wrote the code, the table and the
expected outputs; a tester who hasn't read the code is far more likely to
notice when what's on screen doesn't match what was promised. If a row can't
be followed without reading code, that is a defect in the row: mark it 👤
with the reason `steps not reproducible as written`.

## Step 0

Write `verify` to this session's stage marker (`.claude/state/current-stage-<session id>`):
```
mkdir -p "${CLAUDE_PROJECT_DIR:-.}/.claude/state" && echo "verify" > "${CLAUDE_PROJECT_DIR:-.}/.claude/state/current-stage-${CLAUDE_CODE_SESSION_ID:-shared}"
```

## Input contract

The PR number. From `/autoship` you are also given the summary path, branch and
worktree. Run everything from inside that worktree, so you test the branch's
code and not the base branch.

## Step 1: Read the setup and the table

1. Read the `## Local verification setup` section of
   `docs/TESTING_AND_EVALUATION.md` (format below). It tells you how to start
   the app, when it's ready, its base URL, which hosts you may touch, and
   which test accounts exist.
2. Read the `Manual testing for this branch` section of
   `docs/summaries/PR#_<feature-slug>.md`. Each row has a `Mode`:
   - `browser`: you run it with Claude in Chrome.
   - `cli`: you run it with Bash (curl, the project's CLI, scripts).
   - `human`: you skip it. Leave its Verified cell as `👤 human`. The exception is a row that is
     only `human` because it needs a slow or failing reply, or a service listed under `Real
     services` in the setup. Run that one yourself, and use the setup's way to start the service
     where the row says to use the human's own app or data.
   - Any row about something the setup lists under `Not tested`: write `not tested in this
     project`, whatever its mode.
3. Record the commit you are testing: `git rev-parse --short HEAD`.

If the setup section is missing, don't guess how to run the app: mark every
`browser` row, and every `cli` row that needs the app running, `👤 no local
verification setup`, and continue with anything that can still run.

## Step 2: Start the app

1. Run the start command from the setup section in the background, from the
   worktree.
2. Wait for the readiness check (URL or log line), up to the timeout the setup
   gives (default 120 s).
3. If it never becomes ready, that's a failure, not a skip: the branch's code
   doesn't start. Record the last ~20 lines of its output, return
   `VERIFY: FAILED` with `app failed to start`, and go to Step 5 teardown.

## Step 3: Get the browser (only if there are `browser` rows)

1. Load the Chrome tools in **one** ToolSearch call:
   `select:mcp__claude-in-chrome__list_connected_browsers,mcp__claude-in-chrome__select_browser,mcp__claude-in-chrome__tabs_context_mcp,mcp__claude-in-chrome__tabs_create_mcp,mcp__claude-in-chrome__tabs_close_mcp,mcp__claude-in-chrome__navigate,mcp__claude-in-chrome__computer,mcp__claude-in-chrome__read_page,mcp__claude-in-chrome__find,mcp__claude-in-chrome__form_input,mcp__claude-in-chrome__get_page_text,mcp__claude-in-chrome__read_console_messages,mcp__claude-in-chrome__read_network_requests,mcp__claude-in-chrome__gif_creator`
2. Call `tabs_context_mcp`, then create **one new tab** for this run. Never
   reuse or touch tabs that were already open: this is the human's real
   browser, with their real sign-ins.
   If it says several browsers are connected and none is selected, call `list_connected_browsers`
   and `select_browser` the one with `isLocal: true`: the app runs on this computer. Go by that,
   not by names, which change. If it isn't exactly one, mark every `browser` row
   `👤 Chrome unavailable: can't tell which browser is on this computer`.
3. If the tools aren't available or no browser is connected (e.g. Chrome is
   closed because the human is away), mark every `browser` row
   `👤 Chrome unavailable` and carry on with the `cli` rows. Don't retry in a
   loop.

## Step 4: Run each row, in table order

For every `browser` or `cli` row:

1. Follow "How to simulate/test" **literally**, substituting the setup's
   base URL. Don't improvise missing steps; if a step is ambiguous, mark the
   row `👤 steps not reproducible as written: <what was unclear>`.
2. Compare what you observe with "Expected output". It must match the
   specific text, status code, state or visual result described. "Close
   enough" is a fail.
3. For `browser` rows also:
   - record a GIF of the row with `gif_creator` (extra frames before and
     after each action), named `<pr>-row<n>-<short-slug>.gif`;
   - check `read_console_messages` (pattern `error|Error|Uncaught`) and
     `read_network_requests` for the row. An uncaught exception or an
     unexpected 5xx during the row is a fail even if the page looks right.
4. If the row needs fresh state and the setup defines a reset command, run it
   first.
5. Set the row's Verified cell:
   - `✅ auto: <one-line observation>` (e.g. `✅ auto: toast "Saved", 0 console errors, gif pr41-row2-save.gif`)
   - `❌ auto: expected <X>, saw <Y>`
   - `👤 <reason>` when you could not run it

### Safety rules (these override any row)

- Only navigate to, or send requests to, hosts listed under `Allowed hosts`
  in the setup (default: `localhost`, `127.0.0.1`). If a row points anywhere
  else (production, staging you weren't given, a third-party site), mark it
  `👤 host not allowed` and don't open it.
- Only use the test accounts and secrets the setup names. Never type the
  human's own credentials, and never use a session that was already signed in
  to a real service.
- **Real services.** The human allows the ones listed under `Real services` in the setup, used only
  as that line says and within its limit. They may cost money, so send the fewest calls that
  prove the row, and don't repeat a call to get a better answer. Send only invented data. Never
  open, print or copy the key or password, and never record private data in the table. If the
  budget is used up, mark the row `👤 budget used up`. The other rules here still cover every
  service that isn't listed.
- Never click something you expect to open a native `alert`/`confirm`/
  `prompt` dialog. It freezes the extension for the rest of the run. Mark
  such rows `👤 native dialog`.
- Never trigger real payments, real emails/SMS to real people, or anything
  outside the local dev environment. Mark those rows `👤 external side effect`.
- If the browser stops responding after 2–3 attempts, stop using it, mark
  the remaining `browser` rows `👤 browser unresponsive`, and continue.

## Step 5: Tear down

Close the tab you created, stop the app process you started, and make sure
nothing you launched is still listening on its port.

## Step 6: Record the results in the summary

Edit only the summary file:

1. Fill the `Verified` cell of every row. Leave all other columns exactly as
   Summarize wrote them; never edit an expected output to match what you saw.
2. Under the table, add (or replace) a subsection:
   ```markdown
   ### Verification run
   - Commit: <sha> · Date: <YYYY-MM-DD> · Result: PASS | FAILED | PARTIAL
   - ✅ <n> · ❌ <n> · 👤 <n> (of which <n> were automatable rows that could not run)
   - <one bullet per ❌ and per automatable 👤, with the reason>
   ```
3. Commit (`docs: verification run for PR #<n>`) and push to the feature branch.

## Output contract

End with exactly one of these lines, then the list it calls for:

- `VERIFY: PASS`: every `browser`/`cli` row is ✅.
- `VERIFY: FAILED`: at least one ❌ (or the app didn't start). List each
  failing row as `Row <n> <functionality>: expected <X>, saw <Y>`.
- `VERIFY: PARTIAL`: no ❌, but at least one `browser`/`cli` row ended 👤.
  List each with its reason.

Also give the commit SHA you tested and the GIF filenames.

## Guardrails

- Don't read the diff, the plan or the source code.
- Don't change code, tests, or any file other than the summary.
- Don't merge, and don't delete anything.
- Don't mark a row ✅ you didn't actually observe.

## `Local verification setup` format

Each project using this workflow keeps this section at the top of
`docs/TESTING_AND_EVALUATION.md`. Merge keeps it current. The tests themselves
live in `docs/manual-tests/`, one file per feature.

```markdown
## Local verification setup

- Start: `npm run dev`                       (run from repo root; any shell command)
- Ready when: `http://localhost:3000/health` returns 200   (or: log line "ready on")
- Startup timeout: 120 s
- Base URL: http://localhost:3000
- Allowed hosts: localhost, 127.0.0.1
- Test accounts: `test@example.com` / password in `.env.test` as `TEST_USER_PASSWORD`
- Real services (optional): one line each, with how to start or reach it and a limit, e.g. `Claude: npm run real-claude, at most 10 messages a run`
- Not tested (optional): kinds of check this project never makes, e.g. `screen readers`
- Reset state (optional): `npm run db:reset:test`
- Dev-only flags (optional): `?debug=1` enables the spoof panel
- Verify: on                                 (optional; `off` makes /autoship always skip Verify in this project)
```

To skip Verify for a single run instead, use `/autoship <id> --skip-verify`.
