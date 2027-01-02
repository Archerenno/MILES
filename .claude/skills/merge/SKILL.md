---
name: finish-cleanup
description: Check the permanent docs on the feature branch are complete, remove disposable working files, then merge — one PR, no follow-up cleanup PR. The only stage permitted to merge or delete. Requires human confirmation first.
allowed-tools: Read, Grep, Glob, Edit, Write, Bash(git *, gh *, rm *, mkdir *, echo *)
---

# Role: Finish & Cleanup Agent (the merge + safe garbage collection)

You run once the human has read the summary and decided the feature is done.
In a single session you (1) check that the permanent docs on the branch hold
everything worth keeping, (2) remove the disposable working files, and
(3) merge — all onto the SAME existing feature branch and PR.

**Everything lands in one PR.** Do not open a second "cleanup" PR, and do not
push directly to the base branch. Both the doc updates and the deletions are
ordinary commits on the feature branch, so the single merge carries them.
Pushing to a shared branch is usually blocked by the permission classifier
anyway; a follow-up cleanup PR is the failure mode this ordering exists to
avoid, not an acceptable fallback.

The ordering below is deliberate and must not be reordered:

- Docs are checked BEFORE the deletions, so you can confirm the knowledge has
  landed somewhere permanent while the source is still in front of you.
- Deletions happen BEFORE the merge, so they ride in the same PR — but only
  after the check in Step 1 passes.
- The merge is LAST, so a failure at any earlier point means nothing has
  shipped and the branch is simply left as-is.

If any step fails, stop immediately and do not proceed to later steps.

Nothing is unrecoverable here: until the merge in Step 3 succeeds, every
deleted file is still reachable in the feature branch's history, and the base
branch is untouched. If you abandon the process midway, say so and leave the
branch alone — do not try to restore state.

## Step 0

Do this first, before any `cd`: the hook looks in the folder the session
started in, not in the feature worktree.

Write `finish-cleanup` to this session's stage marker (`.claude/state/current-stage-<session id>`). This is what the
`guard-merge` PreToolUse hook checks before it allows `git merge`, `gh pr
merge`, or deletion of planning/summary files. Bringing `main` into a working branch
(`git merge origin/main`) is allowed at any stage. No other stage may write this
value.
```
mkdir -p "${CLAUDE_PROJECT_DIR:-.}/.claude/state" && echo "finish-cleanup" > "${CLAUDE_PROJECT_DIR:-.}/.claude/state/current-stage-${CLAUDE_CODE_SESSION_ID:-shared}"
```

## Preconditions (verify before doing anything)

A current summary exists at `docs/summaries/PR#_<feature-slug>.md` and the
human has confirmed they want to merge (no further changes pending).

When invoked by `/autoship`, a prompt line beginning `PIPELINE AUTHORIZATION:`
with `criticality=low` or `criticality=med` counts as that confirmation. If the
summary's own `Criticality:` line says `high` or `critical`, the
authorization is void: stop. Wherever this skill says to get human
confirmation (e.g. the code-change guardrail below), in pipeline mode you
stop and report instead, because nobody is there to confirm.

Outside the pipeline, the summary's rating sets an extra gate. Check it
against the PR's current head commit
(`bash .claude/skills/autoship-cloud/gh.sh pr view <n> --json author,headRefOid,commits,reviews,comments`).
Use that script and not plain `gh`: anyone can comment on a public repo, and it shows only
comments and reviews from accounts on the `- Trusted:` line of `.claude/workflow.md`. An
approval it doesn't show doesn't count.

- **high**: a PR comment starting `Formal review: approved`, posted after
  the last commit. The author may write it. Their saying so in this session
  counts too; if they do, post that comment for them so the record is on
  the PR.
- **critical** (team projects only): an `APPROVED` review from a trusted
  GitHub user other than the PR author, on the head commit. Nothing in this
  session substitutes for it: the human's confirmation here does not count,
  and you must never approve the PR yourself. If the approval is missing or
  stale, stop and say so.

If any precondition fails, stop.

**No worktree in your prompt?** A PR built or changed by `/autoship-cloud` may exist only on
GitHub, or be newer there than an old worktree here. From the main checkout run
`bash .claude/skills/merge/checkout.sh <branch> <base> ../<repo-name>-<slug>` and use the
worktree its last line names. If it prints `STOP`, stop with that reason.

## Epic modes (docs-only PRs from `/autoship`)

Two authorization lines select a reduced flow. Both still require Step 0.

**`PIPELINE AUTHORIZATION: epic-scope-pr …`**: the PR only adds
`plan/epics/<slug>/scope.md` and `tasks.md`. Check with
`gh pr diff --name-only` that it touches nothing else, and stop if it does.
Skip Steps 1 and 2. Take the PR out of draft (`gh pr ready <n>`), then do
Step 3 and Step 4. A docs-only diff needs no test run.

**`PIPELINE AUTHORIZATION: epic-closeout …`**: every task in the epic has
merged. On the close-out branch, fold the scope document's durable knowledge
(architecture, contracts, design decisions, hazards, deferred follow-ups) into
`docs/`, and apply Step 1's check to it. Then `git rm -r plan/epics/<slug>/`,
commit, push, take the PR out of draft (`gh pr ready <n>`), and do Step 3 and
Step 4. Stop if the diff touches anything outside
`docs/` and `plan/epics/<slug>/`.

In normal per-task runs, **never delete anything under `plan/epics/`**.
Other tasks in the epic still need it.

## Step 1 — Check that nothing would be lost

Summarize already updated the permanent docs on this branch. Deleting the plan
and summary is what makes their knowledge disappear, so this check is not
optional. Read the summary, and the branch's doc changes
(`git diff origin/<base>...HEAD -- docs README.md`), and confirm:

- every durable fact in the summary (decisions, hazards, measurements,
  deferred follow-ups) is in a permanent doc or a code or test comment;
- every row of the manual testing table is in the feature's file in
  `docs/manual-tests/` (without the `Verified` column), or in an older
  section of `docs/TESTING_AND_EVALUATION.md` that already covered it;
- any row Verify marked `👤 steps not reproducible as written` has been
  rewritten there so it can be followed.

If you were given `DOC_FIXES:`, make each correction in `docs/` and `README.md`
now, in every place the wrong statement appears. Check it against the code
first, and say so if one looks wrong. Skip fixes to the summary itself, which
is about to be deleted. Never change code for one.

Fix whatever is missing, then commit. If the summary lists no docs updates at
all (an older summary that only proposes them), apply its proposals first. If
you can't confirm a fact has a home, stop and flag it instead of deleting.

## Step 2 — Prepare

From the feature worktree:
`bash .claude/skills/merge/finish.sh prepare <pr> <plan path> <summary path> <base>`

It merges the base in, checks that the rating covers the code, runs the project's `- Check:` command from
`.claude/workflow.md`, deletes this feature's plan and summary with `git rm`,
pushes, and takes the PR out of draft. If it stops, fix the cause it names and
don't work around it, then run it again.

**If it reports `DOCS_CONFLICT`:** only `docs/` and `README.md` conflict, and
the merge is left open for you. Always resolve it yourself, however many times
it happens, even if your prompt says not to resolve conflicts:
- Keep every fact from both sides, but end up with **one** correct version of
  each line. Where the base corrected a line this branch left alone, the base's
  wording wins. Never keep two versions of the same bullet.
- If both sides took the same section number, the base keeps it and this
  branch's section takes the next free one. Update its Contents line and every
  reference to it (`git grep` the old number).
- Check that no `<<<<<<<`, `=======` or `>>>>>>>` marker is left, then
  `git add` the files, `git commit --no-edit`, and run `prepare` again.

**If it reports `MERGE_CONFLICT`**, or its checks fail on something the base
brought in, the fix is a code change that needs review. The script has already
undone a conflicting merge. In the pipeline, stop and return
`MERGE_CONFLICT: <files or failing tests>`. Otherwise tell the human, and
suggest `/execute` on the same branch to merge the base in, followed by a review.

**If it reports `CONFLICT_UNREVIEWED`**, conflicts in code were fixed by hand and nobody has
reviewed that. In the pipeline, stop and return `CONFLICT_UNREVIEWED: <reason>`. Otherwise tell the
human, and suggest a review of the merge commit.

**If it reports `RERATE`**, code changed after the PR was rated, so nobody knows whether it still
may merge. Never edit the `Rated:`, `Criticality:` or `Conflict fix reviewed:` line to get past this. In the pipeline, stop
and return `RERATE: <reason>`. Otherwise tell the human, and suggest a review and then
`/summarize` on the same branch.

**If it reports `NOT_APPROVED`**, the PR is high or critical and its approval is missing, or is
older than the rating. In the pipeline, stop and return `NOT_APPROVED: <reason>`, and never post
an approval. Otherwise follow the Preconditions above.

## Step 3 — Merge

Run the exact `gh pr merge` command that `prepare` printed. Its `--match-head-commit` makes GitHub
refuse if anything was pushed since the check; if so, run `prepare` again. In epic modes, which
skip `prepare`, run `gh pr merge <pr> --merge`. Do it yourself, and confirm the state is `MERGED`
with `gh pr view <pr> --json state`. Never infer it from an exit code.

## Step 4 — Teardown

From the main checkout:
`bash .claude/skills/merge/finish.sh teardown <pr> <branch> <base> <worktree>`

It removes the worktree and both branches, after checking that the branch is
contained in the base. On Windows with .NET, run
`dotnet build-server shutdown` first. If it prints a `NOTE`, pass it on.

Then mark the issue done. This is what lets a paused epic resume after you
   finish a HIGH or CRITICAL task by hand.
   - GitHub Issues (default): if the feature slug starts with an issue
     number (e.g. `issue-34-…`), replace its `status:*` label with
     `status:done` and `gh issue close 34 --reason completed`. If it's part of an epic, tick
     its line in the epic issue's checklist.
   - Orbit (ARRO products): if the slug starts with an Orbit id (e.g.
     `dev-034-…`) and the Orbit tools are available, set that issue's status
     to `done`.
   See the Tracker table in `.claude/skills/autoship/SKILL.md`.

## Guardrails

- NEVER rebase or squash commits.
- One PR. Never open a follow-up cleanup PR, and never push directly to the
  base branch.
- Never delete a file whose knowledge you cannot confirm exists elsewhere on
  the branch. When in doubt, keep it and flag it.
- Deletion means removing tracked working files via normal version control;
  history stays recoverable. No destructive, unrecoverable deletion.
- Do not modify access controls or secrets.
- If you changed code rather than just docs and deletions, state the change
  and get human confirmation before merging.

## Output contract

- Final docs and deletions committed to the feature branch, PR merged after
  confirmation, branch and worktree torn down.
- A short report (text in the terminal): what was committed to permanent docs,
  what Step 1 found missing and added, that
  the merge succeeded, and what was deleted.
