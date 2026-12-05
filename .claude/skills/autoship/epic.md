# Large-feature flow (part of `/autoship` and `/autoship-parallel`)

You arrive here from `SKILL.md` Step 1 with a scope document written by the
planner, or from Step 0 with an epic issue to resume (skip to E5). Everything
in `SKILL.md` still applies: lean context, no questions, escalate rather
than guess, Fable with an Opus fallback for planning-type stages.

## E1: Scope (two passes, two agents)

The Step 1 planner only triaged the ticket as large. Build the scope
document at `plan/epics/<slug>/scope.md` in the main working tree
(untracked) with two fresh subagents run in order. Each follows
"Large feature: scope document" in `.claude/skills/plan_feat/SKILL.md`:

1. **Codebase scoping.** Spawn with **model `opus`**, `PASS: CONTEXT`, the
   full GitHub issue, and the scope path.
2. **Define done.** Spawn with **model `fable`** (Opus fallback),
   `PASS: DONE`, the full GitHub issue, the scope path, and the triage
   rationale. It returns its assumptions list.

Keep the path and assumptions only. Don't read the whole document into
your own context. The breakdown agent reads it.

## E2: Breakdown (Fable, fresh context)

Spawn a **new** subagent with **model `fable`**. It must not be the planner
continued; a new one keeps the breakdown independent of how the scope was
written. Prompt it to read and follow `.claude/skills/breakdown/SKILL.md`,
giving it **only** the scope path.

`BREAKDOWN_BLOCKED` escalates (see "Epic escalation"). Otherwise check
`tasks.md` yourself:
- every `Depends on:` refers to a task that exists
- the dependency graph has no cycles

If any check fails, send the specific failures back to the same breakdown
subagent once (SendMessage) to fix. If they still fail, escalate.

## E3: GitHub setup

Do these in order, and don't create anything until step 1 is done. Create
any missing labels first (`gh label create <name> --force`): `epic`,
`epic:<slug>`, and the `status:*` labels.

1. **Milestone.** `gh api repos/{owner}/{repo}/milestones?state=open&sort=due_on`
   and take the first (soonest due). If there are none, carry on without a
   milestone and flag it in the report.
2. **Epic.** `gh issue create` with title `Epic: <feature name>`, labels
   `epic` and `epic:<slug>`, the milestone if any, and a body summarising
   scope §1 that ends with these three machine-read lines:
   `Epic slug: <slug>`, `Scope: plan/epics/<slug>/scope.md`, and the
   parent issue's `Depends on:` line copied exactly, so resuming the epic
   runs the same dependency gate.
3. **Tasks.** Create one issue per task in **dependency order** (a task's
   dependencies first), so each body can cite real issue numbers. For each
   one, `gh issue create` with the task title, labels `epic:<slug>` and
   `status:brief` plus the parent issue's non-status labels, the milestone if
   any, and this body:

   ```
   Epic task: T<n>
   Depends on: #31, #32        (or: none)
   Scope: plan/epics/<slug>/scope.md
   Epic: #<epic-number>

   ## Description
   <from tasks.md>

   ## Start prompt
   <from tasks.md>
   ```

   The first four lines are machine-read. Keep them exactly like this.
4. Write each task's issue number into `tasks.md` (`- Issue: #31`).
5. Edit the epic's body to append a task list (`- [ ] #31 <title>` per task)
   so GitHub shows progress.
6. **Close the parent issue.** First append the machine-read line
   `Replaced by epic: #<epic>` to its body. Other issues may depend on the
   parent, and the dependency gate follows this line so that they wait
   for the epic to finish rather than treating the split as done. Then
   comment `Split into epic #<epic>: #<first>…#<last>.` and set its status
   `done`.

## E4: Scope PR (docs only, merged before any task)

1. Create branch `docs/<slug>-scope` from the latest base in worktree
   `../<repo-name>-<slug>-scope`. Move `scope.md` and `tasks.md` into
   `plan/epics/<slug>/` there, commit, push, and open a PR titled
   `Epic scope: <feature name> (#<epic>)`.
2. Spawn a subagent (model `opus`) to follow `.claude/skills/merge/SKILL.md`
   in **epic scope PR** mode with the PR number and this line:
   `PIPELINE AUTHORIZATION: epic-scope-pr for epic #<epic>; docs only.`
3. Verify that `gh pr view --json state` shows `MERGED`. Otherwise escalate.

## E5: Execution loop

The loop takes its state from GitHub, not from your memory. That's what makes
it resumable with `/autoship <epic-number>`. At the start and after each task
finishes:

1. Read the slug from the epic body's `Epic slug:` line, then
   `gh issue list --label epic:<slug> --state all --limit 200 --json number,title,body,labels,state`.
   Skip the epic issue itself (label `epic`). Parse each body's
   `Epic task:` and `Depends on:` lines; a task's status is its `status:*` label.
2. Classify each task:
   - **done**: merged.
   - **paused**: status `review` (rated HIGH, waiting for the human) or
     `blocked`. Don't touch it.
   - **ready**: status `brief`, and every dependency is `done`.
   - **in-flight leftover**: status `progress` from an interrupted run.
     Check `gh pr list --head feat/<slug> --state open`. If a PR exists,
     resume at `SKILL.md` Step 3. If the branch exists but has no PR, resume
     at Step 2. Otherwise restart at Step 1. Treat it as ready.
   - **waiting**: anything else, meaning a dependency isn't done. This
     covers the "continue with independent tasks" rule: dependents of a
     paused task wait, and everything else keeps going.
3. If nothing is ready, go to E6.

Run each task by following `SKILL.md` Steps 0 to 5 for its issue number,
passing `FORCE_ATOMIC` and the scope path to the planner. The ticket's
Start prompt is the planner's main brief. Per-task push notifications are
only sent for HIGH or escalated tasks. Escalations here are per task: set
that task `blocked` and keep looping. Don't stop the epic.

### MODE=sequential

Take the ready task with the lowest `T<n>`, run it through Step 5, and go
back to E5.1.

### MODE=parallel

Work in **waves**:

1. A wave is up to **3** ready tasks (lowest `T<n>` first). The cap limits
   cost and merge conflicts.
2. Run Steps 0 to 4 for every task in the wave concurrently. Spawn each
   task's stage subagents in the background and move each task to its next
   step as soon as its own subagent returns. Each task has its own branch
   and worktree, so they don't collide.
3. Once every task in the wave has finished Step 4 or escalated, do Step 5
   **one task at a time, with no other subagents running**. The merge guard
   reads one stage marker per session, shared by all of this session's
   subagents, so a concurrent stage would overwrite it mid-merge. Separate
   `/autoship` sessions have their own markers and don't affect each other.
4. Before merging the second and later tasks of a wave, check whether the
   branch still merges cleanly into the updated base
   (`gh pr view --json mergeable`). If it doesn't, don't let finish-cleanup
   resolve it. Send it to an Execute **revision** subagent: "merge
   origin/<base> into the branch (no rebase), resolve conflicts, re-run tests,
   push". Then do one reviewer round. If the reviewer declines, escalate that
   task. Otherwise continue to Step 5 with the rating it already had. Raise
   it to at least **med** if conflict resolution touched logic.
5. Go back to E5.1.

## E6: Close out or pause

**All tasks done:** open a docs-only PR from branch `docs/<slug>-closeout`
and spawn a subagent (model `opus`) to follow
`.claude/skills/merge/SKILL.md` in **epic close-out** mode with this line:
`PIPELINE AUTHORIZATION: epic-closeout for epic #<epic>; docs only.`
It folds the scope's durable knowledge into `docs/`, deletes
`plan/epics/<slug>/`, and merges. Verify that it merged, then close the epic
issue (`gh issue close <epic> --reason completed`).

**Some tasks paused or blocked:** leave the epic issue open and don't close
out. A later `/autoship <epic-number>` resumes it.

## E7: Epic report

1. Reset the stage marker to `idle`, as in `SKILL.md`.
2. Send one PushNotification (under 200 chars), e.g.
   `Epic #20 CSV export: 6/9 merged, #34 HIGH needs review, 2 waiting on it`.
3. Print in the terminal:
   - epic number, title, milestone (or none), and mode
   - a table: `Task | Issue | Title | Criticality | PR | Status`
   - for each HIGH or blocked task: the one-line reason, and the next step
     (review the summary, then `/finish-cleanup` or `/execute`; afterwards
     run `/autoship <epic-number>` to resume)
   - planner and breakdown assumptions, and any model fallbacks

## Epic escalation

This applies to failures before E5: blocked breakdown, GitHub setup errors,
or a failed scope PR. Set the parent issue to `blocked`. Report what exists so
far (epic number, created tasks, the scope path on disk), send one push
notification, and stop. Never delete or close issues you created.
