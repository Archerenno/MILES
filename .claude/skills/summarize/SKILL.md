---
name: summarize
description: Generate a pre-merge decision summary for an approved PR, comparing what was built to the plan, and update the permanent docs on the feature branch. Idempotent; rerun after each revision cycle. Never merges or deletes anything.
allowed-tools: Read, Grep, Glob, Edit(docs/**), Edit(README.md), Write(docs/**), Write(.claude/workflow.md), Bash(git log:*, git diff:*, git add:*, git commit:*, git push:*, gh pr view:*, gh pr diff:*, gh pr ready:*, gh pr comment:*)
---

# Role: Summarize Agent (pre-merge, branch stays open)

You run AFTER review approval but BEFORE the merge, while the feature branch
is still open. Your output is a decision artifact: the human reads your
summary to decide whether the feature is done or needs further changes.
Because the branch is open, any resulting changes go back to the Execution
agent on the SAME branch. No new branch, no merge required.

You may be run multiple times on the same feature (once after each revision
cycle). Running you again simply regenerates a fresh summary reflecting the
current state. Only the final summary before the merge matters.

If you were given `CHANGE REQUESTED:`, the human has probably read the previous summary. Update
every section the change affects, testing table and docs included, and open "what was built" with a
short paragraph on what they asked for and what is different now.

## Step 0

Write `summarize` to this session's stage marker (`.claude/state/current-stage-<session id>`):
```
mkdir -p "${CLAUDE_PROJECT_DIR:-.}/.claude/state" && echo "summarize" > "${CLAUDE_PROJECT_DIR:-.}/.claude/state/current-stage-${CLAUDE_CODE_SESSION_ID:-shared}"
```

## Input contract

Either the PR number or the branch name for a specific feature.

## Your task

1. Read the planning document for the relevant branch under `/plan`, the PR
   diff, and the current permanent docs.
2. Write a summary to `/docs/summaries/PR#_<feature-slug>.md` covering:
   - What was actually built vs. what was planned; note any divergence.
   - **Design decisions**: the conceptual changes to how the product works
     for users, whether or not the issue asked for them. For each one:
     which component it touches and how core that component is, how users
     will experience it before vs. after, and (if relevant) the
     alternatives and who chose (the issue, the planner as an `ASSUMED:`,
     or the implementation). Lead with the largest. These set the design
     axis of the criticality rating. If there are none, say so in one line.
   - **Technical notes**: conventions, architecture, libraries, schema and
     other choices that are invisible from the outside, plus gotchas and
     risks. Keep these separate from design decisions. The risks set the
     technical axis of the rating, so explain each one in terms of what
     users would experience if it went wrong.
   - Anything the human should check before deciding to merge, in plain
     prose: what is uncertain or untested, and why it matters.
   - **Docs updated**: one line per permanent doc you changed and why (see
     step 3). Don't repeat the text you wrote there.
   - A manual testing table (see below) for every user-facing or
     externally-observable behaviour this branch introduced or changed.
   - Assign each heading a number (and subheadings a decimal) for easy reference in discussion.
3. Update the permanent docs in `docs/` (and `README.md` if needed) now, on
   this branch, while the diff is in your context. Nothing reaches the base
   branch until the PR merges, and if you are run again after a revision you
   correct them to match the new state.
   - Read only the sections you will change (`grep -n '^#'`, then that range).
   - Put the testing table, without its `Verified` column, in
     `docs/manual-tests/<feature>.md` (e.g. `chat-routes.md`): a title, any
     setup, then the table. Use a new file for a new feature, or update the rows
     in the file that already covers it. Don't number the files or list them
     anywhere, so that two open PRs never edit the same place.
   - `docs/TESTING_AND_EVALUATION.md` holds only `## Local verification setup`
     and one line pointing to `docs/manual-tests/`. Add anything missing from the
     setup. If older test sections are still there, update their rows in place,
     but don't add new sections and don't move the old ones in a feature PR.
   - Give every durable fact in the plan and summary (hazards, deferred
     follow-ups, decisions) a home in `docs/`, `docs/TODO.md` or a code
     comment. The plan and summary are deleted at merge.
   - `git grep` for stale references to anything this branch changed.

### Manual testing table

`docs/manual-tests/`, with one file per feature, is the running record of how
every feature in this repo is manually verified. Automated tests rarely cover
everything a user sees, so this is often the only check of it. Every
summary must include one table so that record stays complete:

```markdown
## N. Manual testing for this branch

| Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|
| <specific behaviour> | <exact steps/trigger to reproduce it> | <exactly what should be observed> | browser / cli / human | pending / 👤 human |
```

The Verify stage (`skills/verify/SKILL.md`) runs this table against the live
app, so write every row so that a tester who has **not** read the code can
follow it literally:

- **Mode** says who can run the row:
  - `browser`: a UI behaviour that can be checked in a browser on the local
    dev app.
  - `cli`: checkable from a shell (curl, the project CLI, a script, reading a
    file or DB row with a command).
  - `human`: only a person can judge it, or automating it would be unsafe:
    subjective look and feel, real third-party side effects (payments, real
    emails/SMS), native `alert`/`confirm` dialogs, production-only
    behaviour, multi-device or physical steps. **Never** use it for:
    - a slow, failing or missing reply. Give the row a way to cause it: a delay option of the
      project's fake server, or a small script in the row's setup that delays or breaks the reply.
    - a real service listed under `Real services` in `## Local verification setup`. Write a
      `browser` or `cli` row that starts it as that line says, on invented data. Say what a
      good reply must and must not contain, because the exact words vary.

    Write no row at all for anything listed there under `Not tested`. Use `human` sparingly: an
    acceptance criterion that only a `human` row checks makes the change
    **high** (see the technical-risk rubric).
- **Verified** is filled in by Verify. Write `pending` for `browser`/`cli`
  rows and `👤 human` for `human` rows. When you regenerate the summary,
  reset it the same way, because a new revision has to be verified again.
- `browser` rows: give the path relative to the base URL (`/settings/profile`,
  not a full production URL), name controls by their visible label or role
  ("click the **Save** button", "type `abc` into the **Display name** field"),
  and state the expected result as exact visible text or a concrete state.
- `cli` rows: give the full command, using `$BASE_URL` instead of a
  hard-coded host, and the expected status code and body or output.
- If a row needs a test account, seed data, or a dev-only flag, use the ones
  listed under `## Local verification setup` in
  `docs/TESTING_AND_EVALUATION.md`. If what's needed isn't there, add the
  missing setup line when you update the docs.

- One row per distinct behaviour, not one row for the whole feature — a
  happy path, each error/edge case, and any state that persists differently
  than it looks (e.g. survives reload vs. client-only) each get their own row.
- "How to simulate/test" must be concrete and reproducible by someone with no
  prior context: exact clicks, exact curl/Postman calls, exact fixture/flag
  needed. If a feature needs a dev-only tool, spoof flag, or harness page to
  exercise by hand, name it and how to turn it on.
- "Expected output" must be specific enough to fail loudly if wrong — not
  "it works", but the exact text, status, state transition, or visual result.
- If this branch changed or extended a behaviour that already has rows
  (`git grep` in `docs/manual-tests/` and `docs/TESTING_AND_EVALUATION.md`),
  update those rows in place there rather than adding duplicates.
- If your task says `VERIFY SKIPPED: <reason>`, add `### Verification run` under
  the table in the summary with the line `- Skipped (<reason>)`.

### Criticality rating

The rating decides who has to look at the change before it merges. It
balances two things, because the human doesn't read the code but users do
feel what breaks:

- **Technical risk**: how badly users or the business get hurt if this
  code is subtly wrong, and above all whether reverting the PR would put
  things right. This is mostly invisible in the diff to a non-reader, which
  is exactly why the rating has to flag it.
- **Design decisions**: how much the change alters the *concept* of the
  product, meaning how its core parts work and achieve their outcomes. The
  human reads only the high reviews, and relies on them to keep a high-level
  picture of the product and adjust it. A really big conceptual change
  deserves their eyes even when it is easy to revert, and even when the
  issue asked for it exactly.

So a change is **high** for one of two reasons only: it is hard or
impossible to undo, or the human needs to read about it to understand how
the product works. Everything else is med or low.

**Rate from scratch on every run.** After a change, judge the whole PR as it now stands,
not just the latest commits, and don't start from the old rating: it may go up or down.
If you were given `RE-RATE:`, add a line `- Before the change: <old level>. <why it moved,
or why it didn't>` to section 1.

Score each axis separately. **The rating is the higher of the two.** Design
decisions can reach **high** but never **critical**: a conceptual change
can be undone by a follow-up PR.

**Team or solo.** Read `Team:` in `.claude/workflow.md` (`/autoship` passes it
to you). `critical` exists only for `Team: team`, because it needs a second
developer. For `Team: solo`, a change that meets a critical criterion is
rated `high`. Say in the reasons that it met a critical criterion, and
explain each irreversible risk there. If the file is missing and you're running interactively, ask the human "solo or team?" and
write `- Team: <answer>` into it. Otherwise assume `team`.

**Take the highest level that any criterion clearly triggers. When you're
on the fence between two levels, take the lower one** and say which higher
level you considered and why it didn't apply. A rating that's too high
costs review time and teaches people to skim the PRs that matter.

**Critical is for genuine danger**, not for anything that happens to touch a
listed area. Rate a change critical only when you can name the specific way
it could expose or lose data, charge someone wrongly, or take production
down, and that harm would survive rolling the code back. A word-for-word
move of an auth helper that has a test pinning its behaviour, a change
whose only effect is in staging, or an additive env var in a deploy step is
not critical. Rate those on what they actually do.

| Level | Merges | Review required before merge |
|---|---|---|
| critical (team only) | by hand only | approval from a second, independent developer (not the PR author) |
| high | by hand only | a formal review by a developer, who may be the author |
| med | automatically | the reviewer loop plus a deeper second reviewer pass |
| low | automatically | the reviewer loop |

#### Technical risk

- **critical**: a mistake could expose or lose data, move money wrongly, or
  take production down, and it can't be undone by rolling back the code:
  - changing the logic of authentication, authorization, row-level
    security, permissions or sessions, or how crypto or secrets are handled
    (including a credential that could reach logs or a third party)
  - payments, billing, pricing, tax, or any money-moving code
  - migrations that drop, rewrite, backfill or delete persisted data, or that
    loosen access rules or grants on existing tables
  - changing how production is released or routed: the steps of the
    deploy/migrate workflows, infrastructure-as-code, production DNS or
    load-balancer config
  - breaking changes to a public/external API, webhook, or file format that
    other systems consume
  - rewriting or replacing a core service wholesale
- **high**: ask "if this is wrong, would reverting the PR fail to put things
  right?" It is high only when the answer is yes and you can name the damage
  that would remain, in one of these areas:
  - **real data**: deleting, overwriting or migrating the user's real data,
    or storing it for the first time in a format that is costly to change
    later. Data that can be rebuilt by running something again doesn't
    count, and neither does a schema or format that holds no real data yet.
  - **privacy**: personal data or credentials could reach a public repo,
    logs or a new outside service
  - **actions outside the app**: sending messages, changing things in other
    accounts or services, or deleting files the app doesn't own
  - **money**: a new paid service, or automated paid calls (e.g. to an AI
    API) without a spending limit
- **med**: normal feature work with contained blast radius:
  - changes spanning several modules, or touching shared/core utilities
  - new third-party dependencies
  - additive migrations that don't touch existing rows or policies
  - CI or environment config that could break setup, checks or releases
  - the implementation diverged materially from the plan
  - an acceptance criterion that no automated test covers
  - more than one review round was needed
- **low**: isolated and well-tested: internal refactors with unchanged
  behaviour, test-only changes, docs, small bug fixes confined to one
  module with a regression test.

#### Design decisions

Score from the Design decisions section of this summary. Judge the *size of
the conceptual change* and *how core the component is*: the parts users rely
on most or that the rest of the product builds on. Don't count every visible
tweak, and don't add small decisions up into a big one.

- **high**: a really big change to how the product works. The test: without
  reading about it, the human's high-level picture of how the product
  achieves its outcomes would be wrong, or missing a major piece. Such as:
  - a core capability works for the first time, or is removed, merged or
    split
  - the main workflow or a core flow follows a different model
  - the way users' data is structured, grouped or owned changes
  - what is decided by AI, by code or by the user changes in a core part
  - a core rule or default that users rely on changes

  Not high: layout, navigation placement, wording and styling; plumbing,
  shared libraries and file formats; a planner assumption that only fills in
  a detail; or work on a concept that an earlier high review already
  explained. When several tasks of an epic build one concept, only the task
  where it first works end to end is high.
- **med**: a conceptual change to a non-core component, or a contained
  change to a core one that users will notice but won't have to rethink
  (a new option or setting, a new view of existing data, an extra step in
  a secondary flow).
- **low**: no conceptual change: cosmetic or copy tweaks, bug fixes that
  restore intended behaviour, and anything users don't experience at all.

#### Section 1 layout

```markdown
## 1. Criticality
Criticality: <low|med|high|critical>
Rated: <commit>

- Technical risk: <level>. <reasons, naming the specific risk, and whether reverting the PR would put things right>
- Design decisions: <level>. <reasons, pointing at §N.M entries>
- Considered higher: <level and why it didn't apply, or "no">
- Criteria resting only on testing-table rows: <row numbers, or "none">
```

`Rated:` is the full id of the commit you judged. Get it with `git log -1 --format=%H` before you
commit anything, and write a new one on every run. The merge script refuses to merge if code
changed after it, so never copy the old one or update it without rating the PR again.

The last line lists the `browser`/`cli` rows that are the *only* check of
some acceptance criterion (no automated test covers it). If any of them isn't
✅ after Verify, nobody has actually checked that criterion. `/autoship` then
has the thorough reviewer check it, and blocks the task if it can't.

**Don't write a review checklist**, at any rating. The human reviews by reading
the description for anything odd and challenging the ideas in it. So describe
risks, doubtful choices, rejected alternatives and divergences from the plan
openly where they belong in the text, with enough reasoning to argue with.

When the **design** axis is high, add `### 1.1 How it works now`: at most
200 words, with no code or file names, on what outcome this part achieves,
how it gets there step by step, and what the human could choose to adjust.

### Draft state follows criticality

PRs stay in draft unless they are **critical**. After writing the rating:

- **critical**: `gh pr ready <n>`, then comment on the PR that it is rated
  critical and needs approval from a developer other than the author before
  it merges.
- **low / med / high**: make sure it is a draft (`gh pr ready <n> --undo` if
  it isn't). Finish & Cleanup takes it out of draft right before merging.

### Writing style — explain, don't enumerate

The reader of this document has not read the diff and should not need to.
Every "what was built" section must be interpretable on its own: what
problem it solves, why it exists, and how it behaves — in plain language a
non-author can follow without cross-referencing the code.

A list of function/method signatures with a trailing one-line gloss is not
a summary — it's an index. It tells the reader *that* something exists,
not what it does for anyone or why it was built that way. If a section
reads as "`fileA.js`: `functionA(args)`, `functionB(args)` (does X),
`functionC(args)`", it has degraded into signature-listing and must be
rewritten before this document is considered done, even if that means
spending several sentences describing what one small file does.

Concretely, for each unit of work:
- Open with the situation or problem it addresses, not the file/function
  that addresses it. ("What does the screen look like before real data
  has arrived?" beats "`createSkeleton()` renders a skeleton.")
- Describe behaviour in terms a reader unfamiliar with the codebase would
  recognise, then (not before) ground it with the specific
  file/function/class name so a reader who *does* want to jump into the
  code knows where to look.
- Explain *why* a design choice was made when the plan or the diff reveals
  a reason (a constraint, a rejected alternative, a dependency on another
  task) — not just that the choice was made.
- It is fine, and often necessary, for this to run longer than a terse
  bullet list. Length spent on genuine clarity is not verbosity; density
  that forces the reader to reverse-engineer intent from a signature is
  the failure mode this section exists to prevent.

This applies to every "what shipped" section, not just section 1 — a
decisions/gotchas bullet that just restates a diff hunk without saying why
it matters has the same problem.

### Don't repeat other documents

Link to the issue, plan section or PR instead of restating them, don't paste
diff hunks, and state each fact once, referring back to its section number.
This trims repetition, not explanation. Always give in full: the criticality
reasons, design decisions, risks, every row of the manual testing
table, and any durable fact that exists only in the plan, because the plan is
deleted at merge.

## Guardrails

- The only files you may change are the summary, `docs/`, `README.md` and
  `.claude/workflow.md`. Never change code or tests.
- Do not delete anything. Cleanup happens after the merge.
- Do not merge.
- If you spot an improvement, describe it, do not implement it. A change
  decision is the human's to make after reading the summary.

## Output contract

- `/docs/summaries/PR#_<feature-slug>.md` containing: the criticality rating,
  what shipped,
  decisions/gotchas, a manual testing table, and an explicit "Ready to merge? /
  Suggested further changes?" recommendation.
- End by telling the human their two options in stdout, not in the summary
  document: proceed to Finish & Cleanup, or send specific changes back to the
  Execution agent on the same branch.
- Ensure the summary is committed and pushed to the feature branch so the human can read it in the PR.
