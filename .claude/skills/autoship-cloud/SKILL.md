---
name: autoship-cloud
description: Run /autoship for one issue inside a Claude Code cloud session, up to a reviewed and rated PR. Never merges; /autoship-land does that on the laptop. Usage: /autoship-cloud 12
argument-hint: <issue-number> [--resume] [--change, followed by the request]
disable-model-invocation: true
---

# Autoship in a cloud session

Read `.claude/skills/autoship/SKILL.md` and follow it with `MODE=cloud` and
`SKIP_VERIFY` set, except where this file says otherwise. You take one issue from
plan to a rated PR. **You never merge**: `/autoship-land` tests it and does that on the
human's laptop.

If `CLAUDE_CODE_REMOTE` isn't `true`, this isn't a cloud session. Stop, and tell
the human to use `/autoship` or to start this from a terminal (see the README).

## What is different here

- **GitHub.** `gh issue`, `gh pr` and `gh label` are blocked in cloud sessions.
  Wherever a skill uses one, run `bash .claude/skills/autoship-cloud/gh.sh`
  with the same arguments instead, e.g.
  `bash .claude/skills/autoship-cloud/gh.sh issue view 12 --json title,body`.
- **Every agent you spawn needs to know this.** They can't see this file, so start
  each prompt with this paragraph:
  > You are in a cloud session. `gh issue`, `gh pr` and `gh label` are blocked:
  > run `bash .claude/skills/autoship-cloud/gh.sh` with the same arguments
  > instead. Push after every commit, because this machine can be reclaimed and
  > unpushed work is lost.
- **Nobody is watching.** Never ask a question, with a tool or in your reply: it would wait
  forever. Make a safe, reversible choice and record it as an `ASSUMED:` line, or follow
  "If only the human can decide" below. If `- Team:` is missing, assume
  `team`. If there is no PushNotification tool, skip the notification.
- **Don't end your turn while work remains**, except to wait for a running agent.

## Changes to the steps

**First**, once Step 0 has passed, comment on the issue so the human can find you, with
`--change` too: a change runs in a new session, so an older link is the wrong one. Use the output of
`echo "Cloud session: https://claude.ai/code/${CLAUDE_CODE_REMOTE_SESSION_ID/#cse_/session_}"`.

**Step 0.** After the fetch, stop without changing anything if:
- the issue is labelled `epic`: epics run on the laptop. Its tasks can each be
  run here once their dependencies are done.
- it is labelled `status:built` or `status:review`: it is waiting for the human.
- it is labelled `status:cloud` or `status:progress` and `$ARGUMENTS` has no
  `--resume`: another session may be working on it.

Fetch every branch first, because a cloud clone may hold only one:
`git fetch origin '+refs/heads/*:refs/remotes/origin/*'`.

Also ensure the labels `status:cloud` and `status:built`. Wherever a step sets
**in progress**, set `status:cloud` instead (remove other `status:*`). If the
issue has a `Scope:` line, it is an epic task: pass `FORCE_ATOMIC` and that path.

**`--change`.** The human wants something changed, and the request follows the arguments.
It is from them. You are usually not the session that built this, and don't need to be:
everything is on the branch. After Step 0, find the open PR whose branch starts
`feat/issue-<n>-`, and take the slug and branch from it.
- **There is one:** make its worktree from `origin/feat/<slug>`, then follow "If the human
  asks for changes" below, not Steps 1 and 2.
- **There is none** (it was blocked before anything was built): do the normal run, and
  give the request to the `executor` along with the issue. It settles what the issue left open.

**Step 1.** If `origin/feat/<slug>` already exists, use it instead of a new branch.
If it also has an open PR, go to Step 3. But if its summary has ❌ rows, the
laptop's Verify failed: send those rows to an `executor` as a verification
failure first, as in Step 5.3.

**Step 2, `SIZE: LARGE`.** Splitting an issue needs merges between steps, so don't
read `epic.md`. Remove the empty branch and worktree, set the issue to
`status:brief`, comment `Too large for one PR: run /autoship <n> on the laptop to
split it. Its tasks can then run in the cloud.` and stop.

**Step 3.** When the reviewer approves, note the commit it reviewed:
`git rev-parse HEAD` in the worktree. Do the same after a thorough review. The
latest one is `<reviewed>` below.

**Step 5** never runs here.

**Step 6, `CANNOT_CHECK`.** Don't escalate. Verify can still check these on the
laptop, so put the table rows behind them under `Needs Verify` below. If a
criterion has no `browser` or `cli` row, escalate as usual.

**Step 6, labels.** Run `ready-label.sh` with `rate` instead of `on`. The PR isn't ready for the
human until the laptop has tested it, and `/autoship-land` adds `review:ready` then.

**Step 7** is replaced by this:

1. Append this to the end of the summary, then commit and push it:
   ```
   ## Cloud handoff
   Issue: #<n>
   PR: #<pr>
   Branch: feat/<slug>
   Base: <base>
   Plan: plan/<slug>.md
   Reviewed: <reviewed>
   Needs Verify: none        (or the row numbers, e.g. 2, 5)
   ```
   If the section is already there, replace it.
2. **low / med:** set the issue to `status:built` (remove other `status:*`) and
   comment `Built in the cloud, rated <level>: PR #<pr>. Run /autoship-land <n> to
   merge it.`
3. **high / critical:** also set the issue to `status:built`, so that the laptop tests it before
   the human spends time on it. Comment `Built in the cloud, rated <level>: PR #<pr>. Run
   /autoship-land <n> to test it on the laptop. Then it needs your review.`, with the one-line reason.
4. Confirm that `git status` is clean and the branch matches `origin/feat/<slug>`.

**If the human asks for changes**, with `--change` or later in this session, or answers what
blocked the issue:
1. Set it to `status:cloud`, and run `bash .claude/skills/merge/ready-label.sh off <pr>` if there is
   a PR, so nobody reviews it while it changes. Fetch, and bring the worktree up to `origin/feat/<slug>`:
   another session may have worked on it since.
2. If the plan or summary is missing from the branch, a merge got part-way. Restore it from
   the commit before the one that removed it, and push. If there never was a plan (the PR
   wasn't built by this pipeline), escalate.
3. Have an `executor` make the change as a revision, with the request word for word. If the
   branch conflicts with `origin/<base>`, it merges that in first (no rebase).
4. Repeat Steps 3, 4, 6 and 7. It starts a new count of 3 review rounds. **Always rate the
   PR again**, however small the change: never skip Step 4 or keep the old rating. Pass the
   summarizer `RE-RATE: changed after it was rated <old level>` and `CHANGE REQUESTED: <the request>`.
   It rewrites the summary for the PR as it now stands. If any code changes after that, run
   Step 4 again, so the summary never describes an older build. The new rating can be higher
   or lower, and Step 7 follows the new one. Step 6's floor for more than one review round
   counts every round the PR has had, including those before this change.
   **Only a conflict to fix, and nothing else asked for?** Then do "Review the conflict fix" in
   `autoship` Step 7 instead. On `CONFLICT_ONLY` the summary and rating stay as they are.
5. Replace the handoff section, or add it if a laptop build left none, so `Reviewed` is the
   new commit. In the Step 7 comment, give both ratings, e.g. `Rated med (was high): <why>`.

**If only the human can decide**, e.g. the issue contradicts itself, or every choice is costly
to undo:
1. Push every commit.
2. Comment on the issue, starting with `Question:`. The human sees only this text, in another
   chat, so give the background in a sentence or two, the choices, and which one you'd pick.
   Make it your last comment on the issue.
3. Then set the issue **blocked** and stop. The answer comes as a `--change`, to a new session.

If it can't be reproduced here (e.g. tests that fail only on the laptop), don't guess at a fix:
escalate, and say what you ran and what passed.

Never approve or merge the PR here, even if asked: say that it is done from the laptop.

**Escalation** is unchanged, but push every commit first.

**Final report** is unchanged, except that the PR is never merged. Say what to run
next: `/autoship-land <n>`. For high or critical, a formal review and then
`/finish-cleanup` come after that.
