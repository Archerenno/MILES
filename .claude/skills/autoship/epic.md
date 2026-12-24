# Large-feature flow (part of `/autoship` and `/autoship-parallel`)

You arrive here from `SKILL.md` Step 2, when the executor returned `SIZE: LARGE`,
or from Step 0 with an epic id to resume (skip to E5). Everything
in `SKILL.md` still applies: lean context, no questions, escalate rather
than guess, the agent types and model fallback in its stage table, and every
**tracker action** (in bold below) goes through the Tracker table in
`SKILL.md`: GitHub Issues by default, Orbit on ARRO products.

## E1: Scope (two passes, two agents)

The executor only triaged the issue as large. Build the scope
document at `plan/epics/<slug>/scope.md` in the main working tree
(untracked) with two fresh subagents run in order. Each follows
"Large feature: scope document" in `.claude/skills/plan_feat/SKILL.md`:

1. **Codebase scoping.** Spawn a `planner` (model `opus`), `PASS: CONTEXT`, the
   full issue, and the scope path.
2. **Define done.** Spawn a `planner` with **model `fable`** (Opus fallback),
   `PASS: DONE`, the full issue, the scope path, and the triage
   rationale. It returns its assumptions list.

Keep the path and assumptions only. Don't read the whole document into
your own context. The breakdown agent reads it.

## E2: Breakdown (fresh context)

Spawn a `breakdown` agent. Never continue the planner for this; a new agent keeps the breakdown independent of how the scope was
written. Prompt it to read and follow `.claude/skills/breakdown/SKILL.md`,
giving it **only** the scope path.

`BREAKDOWN_BLOCKED` escalates (see "Epic escalation"). Otherwise check
`tasks.md` yourself:
- every `Depends on:` refers to a task that exists
- the dependency graph has no cycles
- each task's Description plus Start prompt fits in 3,800 characters (an
  Orbit limit; keep it for GitHub too so tasks stay portable)

If any check fails, send the specific failures back to the same breakdown
subagent once (SendMessage) to fix. If they still fail, escalate.

## E3: Tracker setup

Do these in order, and don't create anything until step 1 is done.

1. **Sprint.**
   - GitHub: use the parent issue's milestone, if it has one. Otherwise no
     milestone, and say so in the report.
   - Orbit: `orbit_list_sprints` with `status: active`, and take the newest.
     If none is active, take the newest `planned` sprint and flag it in the
     report. If there are none at all, carry on without a sprint and flag it.
2. **Epic.**
   - GitHub: the parent issue **becomes** the epic, so its link and history
     stay in one place. Create label `epic:<slug>` (`gh label create … --force`),
     then on the parent: remove `status:*` labels, add label `epic`, and
     append to its body:
     ```
     ---
     Epic slug: <slug>
     Scope: plan/epics/<slug>/scope.md
     ```
     The epic id is the parent's issue number. Leave its `Depends on:` line
     as it is: resuming the epic runs the same dependency gate, and issues
     that depend on the parent now wait for the whole epic.
   - Orbit: `orbit_create_epic`: title = the feature name, board `dev`,
     status `active`, and a summary (≤1,200 chars) of scope §1 ending with
     `Scope: plan/epics/<slug>/scope.md`.
3. **Tasks.** Create one issue per task in **dependency order** (a task's
   dependencies first), so each body can cite real ids. Use **Create epic
   task** with the task title, the sprint from step 1, the parent's priority
   (Orbit) or priority label (GitHub, if it has one), and this body:

   ```
   Epic task: T<n>
   Depends on: #31, #32        (Orbit: DEV-031, DEV-032; or: none)
   Scope: plan/epics/<slug>/scope.md

   ## Description
   <from tasks.md>

   ## Start prompt
   <from tasks.md>

   Part of epic <epic-id>.
   ```

   The first three lines are machine-read. Keep them exactly like this.
4. Write each task's id into `tasks.md` (`- Issue: #31` or `- Issue: DEV-031`).
5. **Link tasks to the epic.**
   - GitHub: append a checklist to the epic issue's body, one line per task
     in `T<n>` order: `- [ ] #31 T1 <title>`. GitHub renders the status of
     each linked issue.
   - Orbit: `orbit_add_epic_to_sprint` with the sprint from step 1, if there
     is one.
6. **Close out the parent.**
   - GitHub: nothing to close. It is the epic, and stays open until E6.
     Comment `Split into <k> tasks: #<first>…#<last>.`
   - Orbit: `orbit_update_issue`: append
     `\n\nSplit into epic <EPC-id>: <first-id>…<last-id>.` to its existing
     description, and set status `done`.

## E4: Scope PR (docs only, merged before any task)

1. Create branch `docs/<slug>-scope` from the latest base in worktree
   `../<repo-name>-<slug>-scope`. Move `scope.md` and `tasks.md` into
   `plan/epics/<slug>/` there, commit, push, and open a draft PR titled
   `Epic scope: <feature name> (<epic-id>)`.
2. Spawn a `merger` to follow `.claude/skills/merge/SKILL.md`
   in **epic scope PR** mode with the PR number and this line:
   `PIPELINE AUTHORIZATION: epic-scope-pr for <epic-id>; docs only.`
3. Verify that `gh pr view --json state` shows `MERGED`. Otherwise escalate.

## E5: Execution loop

The loop takes its state from the tracker, not from your memory. That's what
makes it resumable with `/autoship <epic-id>`. When resuming, get the slug from
the `Scope: plan/epics/<slug>/scope.md` line in the epic's body (GitHub) or
summary (Orbit). At
the start and after each task finishes:

1. **List epic tasks.** Parse each body's `Epic task:` and `Depends on:`
   lines.
2. Classify each task by its tracker status:
   - **done**: merged (GitHub: closed; Orbit: `done`).
   - **paused**: **needs review** (rated HIGH or CRITICAL, waiting for review) or
     **blocked**. Don't touch it.
   - **in the cloud**: labelled `status:cloud` (being built) or `status:built`
     (waiting for `/autoship-land`). Don't touch it. Treat it as paused, and
     name the command that lands it in the report.
   - **ready**: **ready** status, and every dependency is done.
   - **in-flight leftover**: **in progress** from an interrupted run.
     Check `gh pr list --head feat/<slug> --state open`. If a PR exists,
     resume at `SKILL.md` Step 3. Otherwise restart at Step 1. Treat it as ready.
   - **waiting**: anything else, meaning a dependency isn't done. This
     covers the "continue with independent tasks" rule: dependents of a
     paused task wait, and everything else keeps going.
3. If nothing is ready, go to E6.

Run each task by following `SKILL.md` Steps 0 to 7 for its issue id,
passing `FORCE_ATOMIC` and the scope path to the `executor`. The issue's
Start prompt is its main brief. Per-task push notifications are
only sent for HIGH, CRITICAL or escalated tasks. Escalations here are per task: set
that task **blocked** and keep looping. Don't stop the epic.

On GitHub, when a task is done, tick its line in the epic's checklist
(`- [x] #31 …`).

### MODE=sequential

Take the ready task with the lowest `T<n>`, run it through Step 7, and go
back to E5.1.

### MODE=parallel

Work in **waves**:

1. A wave is up to **3** ready tasks (lowest `T<n>` first). The cap limits
   cost and merge conflicts.
2. Run Steps 0 to 4 for every task in the wave concurrently. Spawn the
   tasks' next stages together in one message, so they run side by side. Each task has its own branch
   and worktree, so they don't collide.
3. Once every task in the wave has finished Step 4 or escalated, do Steps 5
   to 7 **one task at a time, with no other subagents running**. Verify
   (Step 5) uses the one Chrome browser and the app's fixed local port, so
   two verify runs would collide. The merge guard reads one stage
   marker per session, shared by all of this session's subagents, so a
   concurrent stage would overwrite it mid-merge. (Separate `/autoship`
   sessions have their own markers and don't affect each other.) If a
   task's verify or thorough review fails, finish its revision loop before
   moving on to the next task.
4. Before merging the second and later tasks of a wave, check whether the
   branch still merges cleanly into the updated base
   (`gh pr view --json mergeable`). If it doesn't, don't let finish-cleanup
   resolve it. Send it to an `executor` **revision**: "merge
   origin/<base> into the branch (no rebase), resolve conflicts, re-run tests,
   push". Then do one reviewer round. If the reviewer declines, escalate that
   task. If conflict resolution touched logic, re-run Step 5 (verify,
   unless `SKIP_VERIFY`), raise the rating to at least **med**, and give a
   med task its Step 6 thorough pass again. Then continue to Step 7.
5. Go back to E5.1.

## E6: Close out or pause

**All tasks done:**
1. Create branch `docs/<slug>-closeout` from the latest base in its own
   worktree. Run `git commit --allow-empty -m "docs: close out epic <epic-id>"`
   and push it (a PR needs at least one commit).
2. Open a draft PR from it, titled `Epic close-out: <feature name> (<epic-id>)`.
   Note its number: the merger can't start without it.
3. Spawn a `merger` with **model `sonnet`** (it writes docs), giving it the PR
   number, branch, worktree, epic slug and epic id, to follow
   `.claude/skills/merge/SKILL.md` in **epic close-out** mode, with this line:
`PIPELINE AUTHORIZATION: epic-closeout for <epic-id>; docs only.`
It folds the scope's durable knowledge into `docs/`, deletes
`plan/epics/<slug>/`, and merges. Verify that it merged, then **Complete
epic**.

**Some tasks paused or blocked:** leave the epic open/active and don't close
out. A later `/autoship <epic-id>` resumes it.

## E7: Epic report

1. Reset the stage marker to `idle`, as in `SKILL.md`.
2. Send one PushNotification (under 200 chars), e.g.
   `Epic #40 CSV export: 6/9 merged, #34 HIGH needs review, 2 waiting on it`.
3. Print in the terminal:
   - tracker, epic id, title, sprint/milestone (or the fallback that was
     used), and mode
   - a table: `Task | Issue | Title | Criticality | PR | Status`
   - for each HIGH, CRITICAL or blocked task: the one-line reason, and the
     next step (formal review for HIGH, a second developer's approval for
     CRITICAL, then `/finish-cleanup` or `/execute`; afterwards run
     `/autoship <epic-id>` to resume)
   - **Decisions made for you**: each planner or breakdown assumption that
     changes behaviour or stored data, one plain line each, with its PR
   - any model fallbacks

## Epic escalation

This applies to failures before E5: blocked breakdown, tracker setup errors,
or a failed scope PR. Set the parent issue **blocked**. Report what exists so
far (epic id, created tasks, the scope path on disk), send one push
notification, and stop. Never delete issues, epics or labels you created.
