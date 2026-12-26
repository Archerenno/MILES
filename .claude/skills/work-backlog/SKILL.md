---
name: work-backlog
description: Keep working through the project's GitHub issues without being given any numbers. Picks ready issues by itself, builds them in cloud sessions, merges low and med PRs, and goes on until stopped. Only for projects with "Backlog: on" in .claude/workflow.md. Usage: /work-backlog [--max steady|speed|<n>] [--skip-verify]
argument-hint: "[--max steady|speed|<n>] [--skip-verify]"
disable-model-invocation: true
---

# Work through the backlog

Read `.claude/skills/autoship-run/SKILL.md` and follow it, with these differences:

- **Start** `RUN --backlog $ARGUMENTS`. There are no issue numbers. If the human gave
  some, stop and point them to `/autoship-run`.
- **If it says backlog mode is off**, stop and tell the human. Never switch it on
  yourself, and never work round it by passing issue numbers to `/autoship-run`.
- **If it says a run is already active**, tell them. It has to be stopped before
  this one can start.
- Every PR is tested on this computer in Chrome before it merges or goes to the human, one at a
  time. Chrome must be open with the extension connected. `--skip-verify` turns this off.
- It paces itself with `--max steady` unless told otherwise.
- **It doesn't end by itself.** When nothing is ready it waits, and starts new issues as
  they are written or unblocked. It ends when the human says stop.

## What it picks

Open issues written by an account on the `- Trusted:` line of `.claude/workflow.md`, labelled `status:brief`, not labelled
`later`, with a `Depends on:` line whose issues are all finished. In this order:
labelled `next`, labelled `bug`, tasks of an epic, then the oldest. It splits large
issues and closes finished epics by itself.

If the human wants something sooner, offer to add the `next` label. To keep
something out, `later`. A blocked or waiting issue holds up only what depends on it.

While CI is failing on the base branch it starts only `next` issues. Help find
the cause, and suggest an issue for the fix with that label.

## While it runs

Report briefly: this can go on for days. Group lines that arrive together, and
don't repeat what an issue is about once it has merged. When asked how it's going, give
what merged, what is building, and what waits for the human, oldest first. High PRs ready for
their review are the open ones labelled `review:ready`: `gh pr list --label review:ready`. The pipeline
sets that label, so never add it yourself.
