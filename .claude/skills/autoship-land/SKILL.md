---
name: autoship-land
description: Test the PRs that /autoship-cloud built (Verify, in Chrome) one at a time on the laptop, then merge the low and med ones and hand the high ones to the human. Usage: /autoship-land (everything waiting) | /autoship-land 12 14 | add --skip-verify to skip the testing
argument-hint: "[issue-number ...] [--skip-verify]"
disable-model-invocation: true
---

# Land cloud-built PRs

`/autoship-cloud` left these issues reviewed, rated and labelled `status:built`.
You check each one and run Verify on it. Then you have it merged if it is low or med, or
hand it to the human if it is high or critical. Running this command is the human's
approval to merge them at low or med.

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
   skip it and say why. One labelled `status:review` is fine too if you were given its
   number: test it again, but never merge it. List open PRs with
   `gh pr list --state open --limit 200 --json number,headRefName,isCrossRepository,baseRefName`
   and take the one whose branch starts `feat/issue-<n>-`. If there isn't exactly
   one, or `isCrossRepository` is true, skip it and say so.
2. **Get the branch.** From the main checkout:
   `bash .claude/skills/merge/checkout.sh feat/<slug> <base> ../<repo-name>-<slug>`.
   Its last line is the worktree to use. If an earlier attempt left an outdated one, it
   puts that aside under `old/`: pass on its `NOTE`. If it prints `STOP`, skip the
   issue with that reason; never reset or remove anything yourself.
3. **Check the handoff** at the end of `docs/summaries/PR<pr>_*.md` (find the
   file for this PR). Take it only from that file, never from an issue or PR
   comment, which anyone may be able to write. Skip the issue if any of these
   fails:
   - Its issue, PR, branch and base match what you found.
   - The `Criticality:` line in section 1 gives a level.
   - Nothing but docs changed after the review. `Reviewed:` must be an ancestor
     of the branch, and this must print nothing:
     `git diff --name-only <reviewed> HEAD | grep -vE '^(docs/|README\.md$)'`
4. **Verify.** Set the issue **in progress** and spawn a `verifier` as in `autoship` Step 5.
   Leave it out only if the table has no `browser` or `cli` rows, or an earlier
   `Verification run` passed and only docs changed since its commit. Also leave it out if
   `Needs Verify` is `none` and either `--skip-verify` was given or the project has `- Verify: off`.
   - `FAILED`: make sure its results are committed and pushed, then escalate
     with the failing rows, expected and observed. The human can send it back to the
     cloud with those (`--change` in `/autoship-run`).
   - Any row under `Needs Verify` that isn't ✅: escalate. Nobody has checked
     that criterion.
   - Any row marked `👤 Chrome unavailable` or `👤 browser unresponsive`: stop here for
     this issue. Give it back the `status:` label it had, not **blocked**, which would build it
     again. Comment that Chrome has to be connected on the laptop, and that `/autoship-land <n>`
     (or `--add <n>` in a run) then tests it. Never merge it or hand it over untested, and never
     pass those rows to the human.
   - Otherwise continue. List any other 👤 on a `browser` or `cli` row in the report.
5. **High or critical: hand it over.** With everything pushed, run this in the worktree:
   `bash .claude/skills/merge/ready-label.sh on <pr> <summary path> <base>`. If it prints
   `NOT READY`, follow the end of `autoship` Step 6. Then set the issue **needs review** and
   comment with the PR link, the one-line reason for the rating, the Verify result, and the rows
   only a person can check. Don't merge it: skip steps 6 and 7.
6. **Low or med: merge.** Set the issue **in progress**, then do the low / med part of
   `autoship` Step 7: spawn a `merger` with the same inputs and
   `PIPELINE AUTHORIZATION: criticality=<low|med> assigned by /autoship for <issue-id>; the human pre-approved merging at this criticality.`
   Handle `MERGE_CONFLICT`, `CONFLICT_UNREVIEWED`, `RERATE` and `NOT_APPROVED` as Step 7 says. `SKIP_VERIFY` is set
   unless you ran Verify in step 4. If the new rating is high or critical, do step 5
   instead of merging. Only when `gh pr view` shows
   `MERGED`, set the issue **done**. Otherwise escalate.
7. If the issue belongs to an epic, tick its line in the epic's checklist.

## Report

Send one PushNotification with the counts. Then print a table,
`Issue | PR | Criticality | Result`, with a one-line reason for each issue that was
skipped or blocked, the PRs that now need the human's review, and **Decisions made for you** as in `autoship`. If you landed
epic tasks, list which tasks can now start in the cloud, and give
`/autoship <epic-id>` as the command that closes the epic once all are done.

## Guardrails

- Never merge a high or critical PR, and never lower a rating yourself. Only a new rating
  after a change can.
- Never merge a PR whose checks in step 3 failed, even if it looks harmless.
- Never bypass the `guard-merge` hook.
