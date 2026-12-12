# MILES — Planning Backlog

> Owned by the planning session (the only planning and issues agent). Purpose: stay well ahead of the executors. Each planning session starts here, works top-down, and updates this file before closing.
> Last updated: 2026-12-12.

## ▶ Resume here (as of 2026-12-12)

**Full handoff:** `private/planning/2026-12-12-session-4-handoff.md` (private). It holds every open question for Archie, with space for answers.

1. **Reminders:** the export has landed in `private/reminders/` and been analysed. Get Archie's answers to Part A of the handoff, then apply them to the private systems and to #4, #6 and #7.
2. **Place #41 and #42** (system designer, typed and conversational): they need a milestone and rows in the master plan. Planning agent recommends M4 for both.
3. **Domain systems draft** (item 3): five priority questions are in Part C of the handoff.
4. **Build:** ML-01 is at 1 of 12 tasks. Archie is handling PRs #35 and #36 directly, so the planning session leaves them alone. M1 is due 2027-01-31; flag slippage.

## How to resume a planning session

1. Read `plan/MASTER_PLAN.md` and this file. Personal context is in `private/SYSTEMS_INVENTORY.md` and `private/systems/`.
2. Run the **Start-of-session check** below.
3. Work through the **Agenda**, top-down. Items marked 🗣 need Archie's input. Items marked 🤖 the planning agent can prep alone first.
4. Before closing: update this file (move done items to the log at the bottom) and the master plan's decisions log.

## Start-of-session check (every time, ~5 min)

- `gh issue list --state all` for anything closed, newly split into an `Epic:` issue, or newly created by executors since last time.
  - New `Epic:` issues: copy the M1–M6 milestone across (`/autoship` doesn't).
  - Closed epics: check the next issues in the launch order are still accurate against what was actually built (data model, API conventions, naming). Refresh their bodies **before** they're launched.
- Executor questions or blocked issues (`status:blocked` labels, PR comments) that need a scope decision.
- Milestone dates vs progress. Flag slippage early.

## Agenda (in priority order)

### 0. 🗣🤖 Reminders export for planning context (landed 2026-12-12, awaiting answers)
**Status:** the export is one text file per reminder, with lists, subtasks, tags, notes and dates. It has no repeat settings, so those must come from Archie.

**Why:** Archie wants all their Apple Reminders in the repo, so the planning agent can see how the systems link up and how often things recur. This is a one-off planning dump, separate from (but ideally reused by) ML-03 (#4).

**Archie's step:** build an iPhone Shortcut **Export Reminders**:
1. **Find Reminders**: filter **Is Completed is false** (open reminders only; the ~10k completed history isn't needed, decided 2026-12-11), Limit off. Frequency comes from the repeat setting, so check that Shortcuts exposes it (step 3); if it doesn't, add Archie's repeat info by hand for the recurring ones.
2. **Repeat with Each** over the results.
3. Inside it, a **Text** action, with each field taken from *Repeat Item*:
   ```
   === REMINDER
   List: [List]
   Title: [Title]
   Due: [Due Date]
   Completed: [Is Completed]
   Completed on: [Completion Date]
   Created: [Creation Date]
   Priority: [Priority]
   Flagged: [Is Flagged]
   Tags: [Tags]
   Parent: [Parent Reminder]
   Notes: [Notes]
   ```
   Add `Repeats: […]` if Shortcuts exposes a recurrence property (unconfirmed). If it doesn't, infer frequency from creation and completion dates.
4. **End Repeat**, then **Combine Text** with New Lines.
5. **Save File** to iCloud Drive as `reminders-export.txt` (Ask Where to Save off, Overwrite on). Then move it into `private/reminders/` the same way as the Notes export.

This is plain text, not CSV, because notes often contain commas and line breaks.

**Planning agent, once it lands (🤖):**
- Map lists to systems (Today inbox → triage → to-do lists, device/tool tags, diary as second inbox), and recurrence and frequency from the dates.
- Fold the findings into `private/SYSTEMS_INVENTORY.md` and `private/systems/rule-register.md`. Recurring items likely feed item 4 (routines) and the ML-05 (#6) task design.
- Decide whether ML-03 (#4) should parse this text format instead of the CSV it currently expects. If yes, update #4, so this Shortcut becomes the real import procedure.
- Keep all reminder content private: generic wording only in issues and committed docs.

### 1. 🤖 Pre-launch refresh of the M1 issues, once ML-01 (epic #19) closes
Re-read #3, #4, #5 and #17 against the merged core platform, and fix any mismatches in naming, models or conventions. These are the next issues to launch, so the impact is highest.

### 2. ✅ Rule enforceability pass: done 2026-12-07 (see log)

### 3. 🗣 Pre-translate domain systems into primitives (for #10): drafted 2026-12-11, needs Archie's review
Draft private definitions for the rotation and lookup systems (food, snacks, takeaways, media, people to catch up with, clothes by temperature, training options, etc.) in the primitive shapes from #3. Migration (ML-04) then becomes mostly an import. Archie only reviews.

### 4. 🗣 Routines and day-template gaps (feeds #18, #13)
Capture the recurring routines that only live in Structured or in Archie's head: morning routine, get-ready-for-bed/wind-down, end-of-day life admin, journal. Ask for screenshots of the recurring Structured items and convert them into template blocks and checklists.

### 5. ✅ New feature proposals: decided 2026-12-11 (see log)

<details><summary>Original proposals</summary>

These came out of Phase 0 and fill gaps that no epic covers yet:
- **Focus mode / work-block runtime:** a live work-block timer with the 15-minute interval stopwatch (pausing for non-work), a "losing focus" button or voice command that serves the next burnout-ladder step, skip counters and resets. The active system revolves around this, and today no epic owns the *in-the-moment* experience (#7 only has the logic).
- **Evening review agent:** one guided voice/text session that runs the journal template prompts, streak check-ins (habit tracker), debt logging, and then "plan tomorrow" (#18). This replaces several separate nightly habits.
- **Morning briefing:** at wake-up, MILES gives today's plan, the current gear, debt, and a clothes recommendation from the weather. The clothes system is a lookup table that needs a free weather API.
- **Sick mode:** "MILES, I'm on a single dose" switches to that sick stage, adjusts bed times and the plan, and records dose times.
- **Purchase permission requests:** "should I buy X?", answered from the purchase rules (price vs hourly rate, budget, sale/second-hand rules), like the social permission requests in #9.
- **Milestone review dashboard:** a small view of the success measures (planning adherence, debt trend, streaks, capture coverage, API spend) for milestone reviews.

</details>

### 6. 🗣🤖 Grocery automation definition (for #14, before M4)
Which store, whether ordering is online, delivery or click & collect, and whether the store's site can be automated or has an API. Research feasibility first (🤖), then confirm the process with Archie (🗣). Turn it into the process definition #14 needs.

### 7. ✅ Security and safety review of MILES's AI surface: done 2026-12-11 (see log)
MILES will read text written by other people (Orbit tickets by teammates, imported notes) and has tools that act on Archie's data. Add a constraint to the relevant issues: external text is data, never instructions; write tools need confirmation thresholds; the API key and budget stay safe. Also check that `private/` never leaks through logs, exports or the AI context sent to the API beyond what's needed.

### 8. 🗣 Post-uni system draft, early thinking (#37)
Start sketching work-life equivalents now: an ARRO day template, work deadlines driving gears, and what replaces the course checklist. It's cheap to think about early, and it keeps principle 10 honest while the engine is being built.

### 9. Pipeline and process improvements (raise with Archie; small issues)
- `guard-merge.sh` false positive: it matches "rm " followed later by "plan/" anywhere in a command, including issue or PR text. Tighten it to real `rm` invocations.
- `/autoship` epic split: carry the milestone (and labels) over to the new `Epic:` issue automatically.
- Consider how many `/autoship` sessions to run in parallel per milestone, to hit the dates without merge churn.

## Watch list (events that should trigger a planning session)

- Any epic closing, especially #19 (ML-01), #5 (ML-07) and #17 (ML-16 = M1 reached, so run the M1 review).
- An executor marking an issue blocked or asking a scope question.
- Archie introducing a new system, tool or idea. Add it to the inventory, then decide: epic, parked idea, or system definition only.
- Claude API spend nearing the NZ$30 cap.
- Calendar credentials set up (unblocks the live calendar for MILES v0).

## Log

- 2026-12-05: Session 1. Scoping, Phase 0, issues #1–#40, milestones M1–M6, budget, backups, phone bridge, goals, ARRO/Orbit. Backlog created.
- 2026-12-07: Session 2. Start-of-session check clean (ML-01 at 1 of 12 tasks; PRs #35 and #36 awaiting review). Rule register drafted and settled with Archie (`private/systems/rule-register.md`). #7 and #18 scope updated. The B (check-in) rules strengthen the evening review, morning briefing and focus mode proposals (item 5).
- 2026-12-07: Session 2 (cont.). Archie chose to pull all Reminders into `private/` next, for context on links and frequency. Shortcut recipe added as agenda item 0. Waiting on the export.
- 2026-12-11: Session 3. Build idle since 12-05 (PRs #35/#36 unreviewed). Reminders export scoped to open reminders only. Feature proposals: evening review → #43 (ML-24, M3), morning briefing → #44 (ML-25, M3, ASSUMED Open-Meteo weather), sick mode → #45 (ML-26, M4), purchase permission → #46 (ML-27, M4). Focus mode and milestone dashboard parked. Safety sections added to #17, #9 and #38. Domain systems drafted privately (`private/systems/domain-systems.md`).
- 2026-12-12: Session 4. Archie is actioning PRs #35/#36. Open-Meteo approved for #44, with city-level coordinates only. Planning branch pushed for merge to `main`. Found #41 and #42 missing from the plan. Reminders export landed and analysed; questions are in the private session 4 handoff.
