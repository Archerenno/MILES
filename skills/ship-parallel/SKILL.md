---
name: ship-parallel
description: Same as /ship, but tasks inside a large-feature epic that don't depend on each other run concurrently, in waves of up to 3. Atomic issues behave exactly like /ship. Usage: /ship-parallel 12 | /ship-parallel 20
argument-hint: <issue-number | epic-issue-number>
disable-model-invocation: true
model: opus
---

Read `.claude/skills/ship/SKILL.md` and follow it exactly with
`MODE=parallel`. Wherever it or `.claude/skills/ship/epic.md` branches on
mode, take the parallel path. `$ARGUMENTS` is the GitHub issue number to pass through.
