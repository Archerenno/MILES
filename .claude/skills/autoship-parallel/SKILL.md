---
name: autoship-parallel
description: Same as /autoship, but tasks inside a large-feature epic that don't depend on each other run concurrently, in waves of up to 3. Atomic issues behave exactly like /autoship. Usage: /autoship-parallel 12 | /autoship-parallel 40 (epic) | /autoship-parallel DEV-012 | /autoship-parallel EPC-07
argument-hint: <issue-number | epic-issue-number | orbit-id> [--skip-verify]
disable-model-invocation: true
model: opus
---

Read `.claude/skills/autoship/SKILL.md` and follow it exactly with
`MODE=parallel`. Wherever it or `.claude/skills/autoship/epic.md` branches on
mode, take the parallel path. `$ARGUMENTS` is the GitHub issue number (or, on ARRO products, the Orbit
id) to pass through, including `--skip-verify` if present.
