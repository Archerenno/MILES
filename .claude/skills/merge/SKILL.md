---
name: finish-cleanup
description: Commit final permanent docs and remove disposable working files onto the feature branch, then merge — one PR, no follow-up cleanup PR. The only stage permitted to merge or delete. Requires human confirmation first.
allowed-tools: Read, Grep, Glob, Edit, Write, Bash(git *, gh *, rm *, mkdir *, echo *)
---

# Role: Finish & Cleanup Agent (the merge + safe garbage collection)

You run once the human has read the summary and decided the feature is done.
In a single session you (1) commit the final permanent-documentation updates,
(2) remove the disposable working files, and (3) merge — all three onto the
SAME existing feature branch and PR.

**Everything lands in one PR.** Do not open a second "cleanup" PR, and do not
push directly to the base branch. Both the doc updates and the deletions are
ordinary commits on the feature branch, so the single merge carries them.
Pushing to a shared branch is usually blocked by the permission classifier
anyway; a follow-up cleanup PR is the failure mode this ordering exists to
avoid, not an acceptable fallback.

The ordering below is deliberate and must not be reordered:

- Docs are committed BEFORE the deletions, so you can verify the knowledge has
  landed somewhere permanent while the source is still in front of you.
- Deletions happen BEFORE the merge, so they ride in the same PR — but only
  after the verification in Step 2.1 passes.
- The merge is LAST, so a failure at any earlier point means nothing has
  shipped and the branch is simply left as-is.

If any step fails, stop immediately and do not proceed to later steps.

Nothing is unrecoverable here: until the merge in Step 3 succeeds, every
deleted file is still reachable in the feature branch's history, and the base
branch is untouched. If you abandon the process midway, say so and leave the
branch alone — do not try to restore state.

## Step 0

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
(`gh pr view <n> --json author,headRefOid,commits,reviews,comments`):

- **high**: a PR comment starting `Formal review: approved`, posted after
  the last commit. The author may write it. Their saying so in this session
  counts too; if they do, post that comment for them so the record is on
  the PR.
- **critical** (team projects only): an `APPROVED` review from a GitHub
  user other than the PR author, on the head commit. Nothing in this
  session substitutes for it: the human's confirmation here does not count,
  and you must never approve the PR yourself. If the approval is missing or
  stale, stop and say so.

If any precondition fails, stop.

## Epic modes (docs-only PRs from `/autoship`)

Two authorization lines select a reduced flow. Both still require Step 0.

**`PIPELINE AUTHORIZATION: epic-scope-pr …`**: the PR only adds
`plan/epics/<slug>/scope.md` and `tasks.md`. Check with
`gh pr diff --name-only` that it touches nothing else, and stop if it does.
Skip Steps 1 and 2, do Step 3 (no test run is needed for a docs-only diff),
then Step 4.

**`PIPELINE AUTHORIZATION: epic-closeout …`**: every task in the epic has
merged. On the close-out branch, apply Step 1 to the scope document instead
of a summary: fold its durable knowledge (architecture, contracts, design
decisions, hazards, deferred follow-ups) into `docs/`. Apply Step 2.1's
verification to it. Then `git rm -r plan/epics/<slug>/`, and continue with
Step 2.3, Step 3 and Step 4. Stop if the diff touches anything outside
`docs/` and `plan/epics/<slug>/`.

In normal per-task runs, **never delete anything under `plan/epics/`**.
Other tasks in the epic still need it.

## Step 1 — Commit final permanent docs

1. Update all files in `docs/` to reflect the changes introduced in this
   specific branch, applying the changes drafted in the summary's
   proposed-doc-changes section.
2. Verify each drafted change against the file's CURRENT text before editing —
   line numbers in the summary may have drifted.
3. Search the WHOLE repo for stale references, not just `docs/` and not just
   the backend. Frontend, Terraform, and Postman collections carry documented
   values too.
4. Fold the summary's manual testing table into
   `docs/TESTING_AND_EVALUATION.md` — this is the one running record of how
   every feature in the repo is manually verified, and it must never regress
   to being incomplete just because a branch merged:
   - If this branch is a new, distinct piece of functionality, add its table
     as its own new numbered section (`## N. Manual <Feature> Testing
     (dev/test-only)`), following the existing sections' pattern, and add it
     to the Contents list at the top of the file.
   - If this branch changed or extended something that already has a
     section/table there, update the existing rows in place (or add new rows
     to that section's table) rather than creating a duplicate section —
     check what the summary said about this (see that skill's guidance) before
     choosing.
   - Use the columns `Functionality | How to simulate/test | Expected output
     | Mode`; do not compress them into prose. Keep `Mode` so future
     verification runs know which rows can be automated. Drop the summary's
     `Verified` column and its "Verification run" subsection: they record one
     run against one commit, and that record stays in the PR history.
     If an existing section has no `Mode` column, add one and fill it for the
     rows you add or change. Leave `—` for untouched older rows.
   - If the summary proposed additions to `## Local verification setup`
     (new test accounts, seed data, dev-only flags, a changed start command),
     apply them, so the next Verify run can still start the app.
5. Commit them onto the feature branch.

## Step 2 — Remove the disposable working files (still pre-merge)

### 2.1 Verify before deleting — this is the load-bearing step

The ordering no longer protects you here, so this check is not optional and
must not be reduced to a glance. Go through the summary section by section and
confirm every durable fact in it is present either in a permanent doc on this
branch, or in a code/test comment on this branch.

Expect to find facts that live ONLY in the summary and have no home in the
permanent docs — measurements, hazards discovered during review, follow-ups
that were deferred rather than fixed. **Write those into the permanent docs
(or `docs/TODO.md` for open follow-ups) before deleting anything.** Deleting
the summary is what makes them disappear; the summary is not itself a durable
record. This includes the manual testing table from Step 1.4 — confirm every
row the summary drafted actually landed in
`docs/TESTING_AND_EVALUATION.md` before deleting the summary that contained it.
The `Verified` results are the exception: they don't need a permanent home
(see Step 1.4). But any row Verify marked `👤 steps not reproducible as
written` must be rewritten so it can be reproduced before it lands in the
permanent doc.

If you cannot confirm a fact has a home, keep the file and flag it. Never
delete knowledge you have not confirmed is preserved somewhere else.

### 2.2 Delete

- `plan/<feature-slug>.md`
- `docs/summaries/PR#_<feature-slug>.md`
- any temporary implementation notes for this feature

Delete only this feature's files. List the directories first and confirm you
are not touching another feature's plan or summary. Use `git rm` — normal
version control, so history stays recoverable.

### 2.3 Commit and push

Commit onto the feature branch (this may be combined with Step 1's commit if
nothing was added in 2.1) and push, so the PR now contains docs plus
deletions.

## Step 3 — Merge

Run the test suite locally first — this repo has no PR-gating CI, so a green
PR proves nothing.

PRs are kept in draft unless they're rated critical, and GitHub refuses to merge
a draft, so run `gh pr ready <n>` first if `gh pr view <n> --json isDraft`
says it is one.

Merge the PR into its base branch and verify the merge actually succeeded by
re-querying the PR state; do not infer success from a command's exit code.
Do NOT rebase or squash commits. Handle any merge conflicts yourself by reading
the summary and the PR diff, determining code semantics and then editing the
files to resolve the conflicts. Commit the merge.

## Step 4 — Post-merge teardown (no commits)

Proceed only if Step 3 merged successfully. This step touches branches and
worktrees only — there is nothing left to commit, which is the point.

1. Confirm the merge commit is present on the base branch and that the
   deletions and doc updates landed as expected.
2. Delete the merged feature branch, local and remote, after confirming it is
   an ancestor of the base branch.
3. Remove its worktree if one was created for it. Two caveats:
   - On Windows, run `dotnet build-server shutdown` first; MSBuild node-reuse
     locks otherwise make `git worktree remove` fail.
   - Never remove the worktree the session is currently running in — that
     deletes the working directory out from under you. `ExitWorktree` handles
     this correctly but ONLY for worktrees created by `EnterWorktree` in the
     same session; for anything older it is a no-op. If the worktree is the
     current directory, leave it and give the human the exact command.
4. Leave the repository clean; only documentation that remains useful now
   that the feature is complete.
5. Mark the issue done. This is what lets a paused epic resume after you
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
  what was written in during Step 2.1 that would otherwise have been lost, that
  the merge succeeded, and what was deleted.
