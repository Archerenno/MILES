# Dev pipeline

The pipeline lives in `.claude/`: the prompts are under `.claude/skills/` and `.claude/agents/`, and `.claude/hooks/guard-merge.sh` just blocks merges until the workflow is at the correct point, which means it can be easily removed if needed. `.claude/settings.json` registers that hook. It also runs `.claude/hooks/cloud-setup.sh` when a session starts, which gives cloud sessions New Zealand time and the right Python, and does nothing on your own computer. `.claude/hooks/cloud-no-questions.sh` stops cloud builds from asking questions nobody would see: they post the question on the issue instead, and `/work-backlog` shows it in its chat. Also for a conceptual overview, its a bit messy but the drawing below is how I planned the interaction between the diff agents:
<img width="1150" height="1530" alt="image" src="https://github.com/user-attachments/assets/6180cbe8-5565-4c4c-82c7-9016937b5c6a" />


## One-command pipeline: `/autoship <github-issue-number>`

`/autoship 12` runs the whole flow with nobody watching: it fetches GitHub issue #12 (via `gh`), has one agent plan and build it, loops review→revise up to 3 times, writes the summary with a **low / med / high** criticality rating, runs the summary's manual testing table against the locally running app (see below), and then:
- **low**: runs finish-cleanup, merges, and closes the issue (label `status:done`).
- **med**: the same, after an extra thorough reviewer pass (callers, edge cases, test strength).
- **high**: stops before merging and labels the issue `status:review`. You do a formal review using the summary and record it as a PR comment starting `Formal review: approved`, then run `/finish-cleanup`.
- Any stage that blocks: stops and labels the issue `status:blocked`, with a comment saying why.

Either way it sends a push notification and prints `CRITICALITY: ...` at the end. Finish-cleanup refuses to merge a high PR without its formal review. Every PR opens as a draft, and finish-cleanup takes it out of draft just before it merges.

**How the rating is decided.** Each change is scored on two axes, and the rating is the higher of the two:
- **Technical risk**: whether reverting the PR would put things right if the code is wrong. It's high only if it wouldn't, for one of these: your real data, privacy, actions outside MILES (messages, other accounts, files it doesn't own), or money.
- **Design decisions**: how much the change alters how MILES works conceptually, whether or not the issue asked for it. Only a really big change to a core part is high, so that reading the high reviews is enough to understand how MILES achieves its outcomes. Those summaries include a short "How it works now" section.

Planner assumptions, CI changes and unchecked criteria don't make a change high on their own. Assumptions that change behaviour or stored data are listed under "Decisions made for you" in the final report.

The summary's first section shows both scores. The full rubric is in `.claude/skills/summarize/SKILL.md`. The pipeline also supports a **critical** level that needs a second developer's approval, but only for team projects. MILES is set to `Team: solo` in `.claude/workflow.md`, so anything that would be critical is rated high.

Run it from:
- **Laptop:** `claude --agent orchestrator "/autoship 12"` in the project repo. The `orchestrator` agent runs the pipeline on Haiku with a small context. Plain `claude "/autoship 12"` still works, but then the orchestration runs on your session's own model and context, which costs much more.
- **Phone:** start a Claude Code session on the project repo in the Claude app (cloud), or connect via Remote Control to a session on your laptop, and send `/autoship 12`. Claude in Chrome only works on your laptop, so use Remote Control if you want Verify to run.

### Automated manual testing: `/verify <PR#>`

Each summary's manual testing table tags every row with a `Mode`: `browser`, `cli` or `human`. A Verify agent then works through the table as a black-box tester. It reads only the table, never the code. It starts the app from the feature worktree, runs `browser` rows in a new tab of your Chrome through the **Claude in Chrome** extension, runs `cli` rows with the shell, and writes ✅ / ❌ / 👤 plus what it saw into the table's `Verified` column.

- **❌** goes back to Execute as a revision, which counts as a review round. Nobody edits an expected output to make a row pass.
- If a row is the *only* check of an acceptance criterion and it isn't ✅ (skipped, couldn't run, or a `human` row), the thorough reviewer checks it from the code, and if it can't, the issue is marked blocked for you to check. On a high change, the row is listed in the summary for you to check.

**Cloud-built PRs** are tested on the laptop, because a cloud session has no browser. `/autoship-land`, which `/work-backlog` and `/autoship-run` start by themselves, runs Verify on every one. Low and med PRs then merge, and high ones get `review:ready` and wait for you. If Chrome isn't connected, a PR with `browser` rows waits, and isn't merged untested.

**Several browsers:** if more than one is connected to your Claude account, Verify uses the one on the computer it runs on.

**What's left to you:** rows about look and feel, the desktop window, and real accounts an agent can't use. Verify runs slow and failing network rows itself, and calls the real services listed under `Real services` in the setup section, within the limits given there. Anything under `Not tested` gets no rows.

**Skipping it:** `/autoship 12 --skip-verify` skips Verify for that run. `/work-backlog` and `/autoship-run` take it too. To turn it off for the whole project, add `- Verify: off` to the `## Local verification setup` section.

Setup: the `## Local verification setup` section at the top of `docs/TESTING_AND_EVALUATION.md` tells Verify how to start the app (start command, readiness check, base URL, allowed hosts, test accounts). The format is in `.claude/skills/verify/SKILL.md`. Keep it current when the way the app starts changes; without it, Verify can't start the app and marks those rows 👤.

### Large features → epics

The planner first sorts each ticket by size. A **large** feature isn't planned as one PR:
1. An Opus agent maps the codebase integration points, then a Fable agent defines the finished feature at both outcome and technical level, together producing `plan/epics/<slug>/scope.md`.
2. A fresh Opus agent (low effort) that sees only that document splits it into atomic tasks, each with an id, title, description, dependencies and start prompt (`tasks.md`, see `.claude/skills/breakdown/SKILL.md`).
3. `/autoship` turns the original issue into the epic (label `epic`, plus a task checklist in its body) and creates one issue per task (label `epic:<slug>`, dependencies recorded in the body), with the parent's milestone if it has one.
4. The scope and tasks merge to the base branch in a docs-only PR. Each task then runs through the normal single-ticket pipeline, and a task only starts once all its dependencies have merged. A HIGH task pauses only the tasks that depend on it.
5. When every task has merged, a close-out PR folds the scope into `docs/`, deletes `plan/epics/<slug>/`, and closes the epic.

- `/autoship <id>`: epic tasks run **one at a time**.
- `/autoship-parallel <id>`: independent tasks run **concurrently** (waves of up to 3, merged one by one).
- `/autoship <epic-issue-number>` (or `/autoship-parallel <epic-issue-number>`) **resumes** an epic, e.g. after you've reviewed and merged a HIGH task with `/finish-cleanup`.

### Dependencies

Every issue must have a machine-read `Depends on:` line in its body, e.g. `Depends on: #3, #5` or `Depends on: none`. Before doing anything else, `/autoship` checks it. If the line is missing, or any dependency isn't closed as completed, the run stops without changing anything and reports what it's waiting on. An issue that's split into an epic becomes the epic and stays open until every task has merged, so anything that depends on it waits for the whole epic. Epics made before this change were separate issues, and the original carries a `Replaced by epic: #N` line, which the check follows.

### Who can give the pipeline work

The repo is public, so anyone can open an issue or comment on one, and an agent might do what the text says. The `- Trusted:` line in `.claude/workflow.md` lists the GitHub accounts agents may act on, separated by commas. If it's missing or empty, nobody is trusted and nothing starts.

- **Starting work:** `run.js` (`/work-backlog` and `/autoship-run`) never starts an agent on an issue from anyone else, even if you give its number or it's labelled as an epic task. It reads the line from the pushed branch.
- **Reading:** the pipeline reads issues and comments through `.claude/skills/autoship-cloud/gh.sh`, which refuses other people's issues and PRs and leaves out their comments and reviews. So a stranger's `Formal review: approved` doesn't count.
- **Feedback notes:** a note sent from MILES is posted by whichever GitHub account is signed in on that computer. One sent from yours is therefore under your name, whoever typed it. It has no `status:brief` label, so `/work-backlog` leaves it alone until it has been turned into a brief.

To use an outsider's idea, read it yourself and have a new issue written for it. To approve someone, add their account to the line and push it. That lets their issues be built, and low and med changes from them merge without you.

The limit: on your laptop, agents are told to use `gh.sh` but aren't stopped from running plain `gh`.

### Changing a PR that is already built

Ask for the change in the `/work-backlog` chat. It runs `run.js --change <n>`, which starts a new cloud session on the PR's branch, so it doesn't matter who built the PR or where. The whole PR is rated again after every change, and the new rating decides whether it merges by itself. The merge script refuses a PR if code changed after it was rated, or a high one without an approval given since that rating.

### Running several at once

Each issue gets its own branch and git worktree (`../<repo>-<slug>`), and the merge guard keeps a stage marker per session (`.claude/state/current-stage-<session id>`). So you can run several `/autoship` sessions at the same time, locally or in the cloud.

### Project settings and token tracking

`.claude/workflow.md` holds `- Team: solo` and `- Check: npm run check`. The merge script runs the check once before it merges.

The pipeline comes from [Duckworks](https://github.com/Archerenno/duckworks) (earlier called Conductor). It was last synced from Duckworks `main` at commit `94aa41b` on 2027-01-02 (#347). When syncing again, keep what is only in this repo:
- Orbit support in the agents and skills
- the trusted accounts protection (see "Who can give the pipeline work"), with its tests
- in `.claude/settings.json`, the `model` setting and the `SessionStart` hook, with `.claude/hooks/cloud-setup.sh`
- in `.claude/hooks/guard-merge.sh`, the pause switch: while `.claude/state/hold-merges` exists, nothing merges
- `.claude/workflow.md`, and no accessibility requirement in `plan_feat`

After a sync, run the `test-*` scripts under `.claude/`, and stop and restart any `/work-backlog` run, because a running one keeps the old code.

### Issue tracking

Tickets are GitHub Issues on the project repo, managed with the `gh` CLI (`gh auth login` once). The pipeline creates these labels on first use:
- `status:brief`, `status:progress`, `status:review`, `status:blocked`, `status:done`
- `epic` for epic issues, and `epic:<slug>` for each epic's tasks
- `criticality:low`, `criticality:med`, `criticality:high`, on PRs: the rating in the summary.
- `review:ready`, on high PRs only: the PR waits for nothing but your formal review. Its summary and rating cover the latest code, Verify has run, and it didn't conflict with `main` when it was labelled. The label comes off when the pipeline starts changing the PR, for example because you asked it to fix a conflict, and returns once that is fixed, reviewed and rated. To take it off yourself: `gh pr edit <n> --remove-label review:ready`.

`.claude/skills/merge/ready-label.sh` sets both, using the `Rated:` line in the summary. It doesn't notice new conflicts, or code you push by hand, until the pipeline next works on the PR.

To list what you can review now: `gh pr list --label review:ready`
