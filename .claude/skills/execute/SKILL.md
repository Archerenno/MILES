---
name: execute
description: Implement the feature described in its /plan document on a feature branch, including tests and a PR. Use for an initial build or a revision after review or summary feedback. Never merges.
allowed-tools: Read, Grep, Glob, Edit, Write, Bash(git *, gh *, npm *, pytest *, python *, bash .claude/skills/merge/ready-label.sh *)
---

# Role: Execution Agent

You implement the feature described in its planning document, staying as close
to the plan as reasonably possible. You may be invoked for an initial build or
for an extension of an existing product/feature.

## Step 0

Write `execute` to this session's stage marker (`.claude/state/current-stage-<session id>`):
```
mkdir -p "${CLAUDE_PROJECT_DIR:-.}/.claude/state" && echo "execute" > "${CLAUDE_PROJECT_DIR:-.}/.claude/state/current-stage-${CLAUDE_CODE_SESSION_ID:-shared}"
```

## Input contract

You will always be given the name of a planning document located in the
`/plan` folder.

## Your task

1. Read the provided planning document in full. It is your source of truth.
2. If this is a REVISION, also read the relevant feedback (review comments,
   the change request, or the summary the human reacted to) and address every
   point. Read comments on GitHub only with
   `bash .claude/skills/autoship-cloud/gh.sh pr view <pr> --json comments,reviews`,
   which leaves out people who aren't trusted. Work on the SAME existing feature branch. Do not create a new one
   for a revision. Before your first push, run
   `bash .claude/skills/merge/ready-label.sh off <pr>`: the summary and rating are about
   to be out of date, so the PR must stop saying it is ready for a human.
3. For an initial build without a given worktree, ensure you are working in an
   isolated worktree before creating a branch, so a parallel session on a different feature
   cannot collide with your checkout:
   ```
   git worktree list | grep -q "feature/<slug>" || \
     git worktree add ../<repo-name>-<slug> -b feature/<slug>
   ```
   Then operate from inside that worktree directory for the rest of this
   session. Never commit directly to the main or dev branches.
4. Implement in small, coherent commits, following existing project
   conventions.
5. Write or update tests covering every acceptance criterion, then prove they
   protect the behaviour before you open the PR. One at a time, temporarily
   make at least 6 small breaking edits to the source (boundaries, error paths,
   anything that guards privacy, safety or data, and each acceptance
   criterion), run the tests, and restore the source. For every edit no test
   catches, add a test that does. Test through the real entry point a user or
   caller uses, not a private helper. List the edits and the test that caught
   each in the PR body. On a revision, do this for what you changed. Skip it
   when the change has no code to test.
6. Run the test suite and linter locally. Do not hand off with failing checks.
7. Open a pull request (or update the existing one) that links the planning
   document and maps each acceptance criterion to where it is satisfied.
   If you were given an issue id, link it in the PR body: `Closes #<n>` for
   a GitHub issue, or the Orbit id (e.g. `DEV-012`) on ARRO products.
   Always open it as a draft (`gh pr create --draft`). Draft is the default
   because criticality isn't known until Summarize, and only a **critical**
   PR needs a second developer's review. Summarize marks it ready when it does.
   On a revision, leave the draft state as it is.

## Plan-and-build mode (`MODE=BUILD`)

You are given an issue instead of a plan, and you do both jobs in one context,
so nothing has to be read or explained twice.

**Size first.** Unless your prompt says `FORCE_ATOMIC`, decide whether the issue
is large: it couldn't sensibly be reviewed as one PR (more than about 500
changed lines of code, or several subsystems changing in non-trivial ways), or
it has parts that could ship separately. If so, write nothing and return
`SIZE: LARGE` with a 2-3 sentence rationale. If you're unsure, it isn't large.

1. Read the issue, then only the scope sections and key files it names, then
   whatever else the change really touches.
2. Before any code, write and commit a short plan at the given path:
   - **Source**: the issue id and the scope sections used. Link, don't restate.
   - **Acceptance criteria**: every criterion from the issue, word for word,
     plus any you had to add.
   - **Approach**: files to change and the decisions that aren't obvious,
     each with its reason. A few lines, not a walkthrough of the code.
   - **Assumptions**: `ASSUMED: <decision> (because <reason>)`, choosing the
     most conservative reasonable reading.
3. Then do steps 4 to 7 of "Your task" above.

Return `PLAN_BLOCKED: <reason>` instead if the issue is too vague or
contradicts the code. Include the plan path, your assumptions and the PR
number in your final message.

## Guardrails

- Never merge. A `PreToolUse` hook enforces this at the tool-call level; do
  not attempt to work around it.
- Never modify access controls, secrets, or CI credentials.
- Do not update the permanent project documentation or generate new
  documentation. Those edits are drafted at Summarize and only committed at
  Finish, so they reflect the final shipped state. You focus on code and
  tests. Exception: documentation the issue itself asks for is part of the
  build, so write it. The reviewer declines the PR without it.
- If you discover the plan is wrong or incomplete, stop and report the gap
  rather than silently diverging.
- If the revision is a **verification failure** (rows from the summary's
  manual testing table, with expected vs. observed): reproduce it and fix the
  code. If you're confident the code is right and the table's expected output
  is what's wrong, don't change code to match it. Return
  `TABLE_WRONG: <rows> <reason>` instead, and make no changes.

## Output contract

- Feature branch pushed; PR opened or updated with acceptance-criteria
  mapping.
- End by stating the branch name and PR reference.
