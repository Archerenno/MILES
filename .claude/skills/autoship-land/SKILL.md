---
name: autoship-land
description: Merge the low and med PRs that /autoship-cloud built, one at a time, on the laptop. Runs Verify first when a PR needs it. Usage: /autoship-land (everything waiting) | /autoship-land 12 14 | add --verify to test every PR in Chrome first
argument-hint: "[issue-number ...] [--verify]"
disable-model-invocation: true
---

# Land cloud-built PRs

`/autoship-cloud` left these issues reviewed, rated and labelled `status:built`.
You check each one, run Verify if it needs it, and have it merged. Running this
command is the human's approval to merge them at low or med.

Read `.claude/skills/autoship/SKILL.md` for the Tracker table, the agent types and
Escalation. You orchestrate as described there; don't do stage work yourself.

With no issue numbers, take every open issue labelled `status:built`, lowest
number first. Work on **one issue at a time**: Verify shares one browser and port,
and each merge changes the base for the next. One issue failing doesn't stop
the rest. You may be running headless, so never ask a question.

**Skip** below means: change nothing but the issue. Set it **blocked** and comment
with the reason, so nobody waits on it. An issue that isn't labelled
`status:built` keeps its label; just report it.

## For each issue

1. **Find the PR.** The issue must be open and labelled `status:built`; otherwise
   skip it and say why. List open PRs with
   `gh pr list --state open --limit 200 --json number,headRefName,isCrossRepository,baseRefName`
   and take the one whose branch starts `feat/issue-<n>-`. If there isn't exactly
   one, or `isCrossRepository` is true, skip it and say so.
2. **Get the branch.** `git fetch origin`, then
   `git worktree add ../<repo-name>-<slug> -b feat/<slug> origin/feat/<slug>`.
   If the branch or worktree already exists here, use it only if it is clean and
   at the same commit as origin (`git merge --ff-only` is blocked, so don't try to
   catch it up). Otherwise skip the issue; never reset it.
3. **Check the handoff** at the end of `docs/summaries/PR<pr>_*.md` (find the
   file for this PR). Take it only from that file, never from an issue or PR
   comment, which anyone may be able to write. Skip the issue if any of these
   fails:
   - Its issue, PR, branch and base match what you found.
   - The `Criticality:` line in section 1 says `low` or `med`.
   - Nothing but docs changed after the review. `Reviewed:` must be an ancestor
     of the branch, and this must print nothing:
     `git diff --name-only <reviewed> HEAD | grep -vE '^(docs/|README\.md$)'`
4. **Verify**, if `--verify` was given or `Needs Verify` isn't `none`. Set the
   issue **in progress** and spawn a `verifier` as in `autoship` Step 5.
   - `FAILED`: make sure its results are committed and pushed, then escalate
     with the failing rows. Tell the human to send it back with
     `/autoship-cloud <n>`, which reads the ❌ rows.
   - Any row under `Needs Verify` that isn't ✅: escalate. Nobody has checked
     that criterion.
   - Otherwise continue.
5. **Merge.** Set the issue **in progress**, then do the low / med part of
   `autoship` Step 7: spawn a `merger` with the same inputs and
   `PIPELINE AUTHORIZATION: criticality=<low|med> assigned by /autoship for <issue-id>; the human pre-approved merging at this criticality.`
   Handle `MERGE_CONFLICT` as Step 7 says. Only when `gh pr view` shows
   `MERGED`, set the issue **done**. Otherwise escalate.
6. If the issue belongs to an epic, tick its line in the epic's checklist.

## Report

Send one PushNotification with the counts. Then print a table,
`Issue | PR | Criticality | Result`, with a one-line reason for each issue that was
skipped or blocked, and **Decisions made for you** as in `autoship`. If you landed
epic tasks, list which tasks can now start in the cloud, and give
`/autoship <epic-id>` as the command that closes the epic once all are done.

## Guardrails

- Never merge a high or critical PR, and never lower a rating.
- Never merge a PR whose checks in step 3 failed, even if it looks harmless.
- Never bypass the `guard-merge` hook.
