# MILES — Planning Backlog

> Owned by the planning session (the only planning and issues agent). Purpose: stay well ahead of the executors. Each planning session starts here, works top-down, and updates this file before closing.
> Last updated: 2027-01-03.

## ▶ Resume here (as of 2027-01-03, session 18)

0. **Lead time (2027-01-03):** about 15.3 days of work that isn't stuck (70 tasks at 4.6 closed a day over 7 days; 17.5 on 2027-01-02). Another 28 are stuck: 12 framework tasks behind the docs clash on #120, 5 Garmin tasks behind #452, 3 calendar tasks on Google sign-in, #371 and #372 on a failing Windows test, #219, #220 and #329 on testing or review, #436 and #509 paused partway, and #392, which has no status. Including the 25 features not yet split (about 18 tasks each), about 16 weeks as a rough guess. **Over both maximums: don't plan new features.** The limit now is merging, not planning: 16 tasks are built and waiting, see item 11.
1. **State of the builds:** the chat (#17) and focus timer (#121) are finished. Left: calendar (#5) 4 of 24, backups (#40) 8 of 13, tasks (#6) 20 of 30, the framework (#3) 12 of 26 (backend only), system changes (#146) 10 of 12, Garmin runs (#411) 17 of 17, voice (#73) 22 of 22.
2. **`/work-backlog`:** paused on the evening of 2027-01-02 and restarted by Archie at 08:10 on 2027-01-03, from the `MILES-cloud-mode` folder. #512 (chat reads the parking journal) is built first, by itself. It starts issues that are labelled `status:brief`, aren't labelled `later`, and have every dependency closed, in this order: `next`, `bug`, epic tasks, then the oldest. It ignores `status:progress` and `status:blocked`. Verify needs Chrome connected on the laptop.
3. **#406 (#219):** has Archie's change (don't take back an earlier answer), and now needs its laptop test, with row M13 against the real Claude, before Archie's review. #410 (#220) needs its laptop test again too. #342 is labelled ready for review, but clashes with `main`, so it goes back first.
4. **On hold at Archie's request (2026-12-24):** Google sign-in (#170, PR #272). Leave it alone and don't ask again until Archie raises it. #176 and #177 wait on it, so epic #5 can't close, and #84 and #13 wait on #5.
5. **Build order (2027-01-02):** getting off Notes, then Reminders, then Structured. **Notes (#355):** 14 tasks: system changes up to #428, and backups up to #370, #372 and #373. **Reminders (#51):** 14 tasks of #6 (#185, #186, #189 to #191, #193, #197 to #203 and #205), phone capture (#39) and the move itself (#495), which can be built early. **Structured (#18):** the ledger (#131, after #120) and the first Tasks screen (#198). Then voice (#73), Garmin runs and the rest. The run takes the lowest number first within `next`, so voice only fills free slots. Can wait: the checklist tasks (#187, #188, #192, #207, #208), the filters (#206), and the backup dialog and strip (#374, #375).
6. **Voice (#73):** split into 22 tasks on 2027-01-02 (#468 to #489). The speech engine is decided (#489). Trial on 2027-01-02: faster-whisper 1.2.1 installs and transcribes on Python 3.15 with `onnxruntime` left out, when it is given raw audio samples. Giving it an audio file fails with the newest `av` (19.2.0).
7. **Orbit (2027-01-02):** Archie expects the token in January, so #260 stays in M1. It is `status:blocked` until then, and #38 waits on it. The chat reads `private/orbit/`, so the daily `/orbit-sync` can be used.
8. **Retiring Notes, then Reminders, then Structured:** #355 exports Notes and Reminders on the same day and retires Notes. #51 then moves the reminders once, from a fresh export, and retires Reminders. No phone alerts are needed. #18 then replaces Structured.
9. **Mockups:** both picked on 2027-01-02 and described on their issues: week view A (#394) and Runs B (#465). **Owner steps for Garmin:** make the key and run `miles garmin check` once #450 and #453 have merged, then post the output on #411 (#466).
10. **Next agenda items:** 14 (done, apart from Archie's edits in OneNote) and 10 (OneNote). Items 11 and 12 wait for data. 8 is parked, and 6 is deprioritised.
11. **Merge order for the waiting PRs (dry-run merges, 2027-01-03).** When a PR clashes in code, the run marks its issue blocked. Since 2027-01-03 such PRs are sent back without asking Archie (master plan, decisions log).
    - **No code clash with `main` or each other, so any order:** #446, #502, #503, #506, #443, #442, #501, #497, #510. Most clash in docs, which the merge step fixes itself.
    - **After one of those:** #507 after #506, #508 after #507, #499 after #502, #496 after #503, and #447 after #446.
    - **One at a time, #511 first (Archie, 2027-01-03):** #511, #500, #493, #406, #342 and #438 each add a database migration after `c67db60c36c0`. After the first merges, each of the others must be re-pointed just before its own merge. Git reports no clash for #500 and #511, but MILES would refuse to start; `tests/test_migrations_layout.py` catches it.
    - **#438 (#436) is on hold** until the parking trial is reviewed after 2027-01-10. #342 no longer waits for it.
    - **Already clash with `main` in code:** #498 and #438 (settings), #410 (`ai/files.py`) and #342 (tests).
    - **#410 and #406** clash with each other in the chat screen, budget and context code, so finish one before testing the other.

## How to resume a planning session

1. Read `plan/MASTER_PLAN.md` and this file. Before suggesting ideas, read `private/planning/idea-feedback.md` (what Archie liked and dropped) and keep it updated. Personal context is in `private/SYSTEMS_INVENTORY.md` and `private/systems/`.
2. Run the **Start-of-session check** below.
3. Work through the **Agenda**, top-down. Items marked 🗣 need Archie's input. Items marked 🤖 the planning agent can prep alone first.
4. Before closing: update this file (move done items to the log at the bottom) and the master plan's decisions log.

## Start-of-session check (every time, ~5 min)

- `gh issue list --state all` for anything closed, newly split into an `Epic:` issue, or newly created by executors since last time.
  - New `Epic:` issues: copy the M1–M6 milestone across (`/autoship` doesn't).
  - Closed epics: check the next issues in the launch order are still accurate against what was actually built (data model, API conventions, naming). Refresh their bodies **before** they're launched.
- Executor questions or blocked issues (`status:blocked` labels, PR comments) that need a scope decision.
- Milestone dates vs progress. Flag slippage early.
- **Planning buffer (Archie, 2026-12-24, replaces the 7-day rule):** at least 5 days of work that isn't stuck, and at most 14 days, or 6 weeks including features not yet split. Under the minimum, unblock stuck work before planning more. Over the maximum, pause new feature planning and tell Archie. The `miles-planning` skill says how to count.
- **`/work-backlog` supply (2026-12-24):** count the issues it could start now (see "Resume here"). If there are fewer than about 8, find what's blocking the rest first, then write up clear fixes from `docs/TODO.md`. Put `next` on whatever the build order says comes first, and never give `status:brief` to an issue that needs Archie or `private/`.

## Agenda (in priority order)

### 0. ✅ Reminders export: done 2026-12-12, repeat settings confirmed 2026-12-13
The export is in `private/reminders/` (one text file per open reminder) and its findings are applied to the private systems and to #4, #6 and #7. The export has no repeat settings, so the planning agent drafted guesses for Archie to correct. Once corrected, use them for item 4 (routines) and for migration (#10).

### 1. 🤖 Pre-launch refresh of the M1 issues, as their ML-01 tasks merge
#4 has launched. Refresh #17, #3, #6, #5 and #68 once #24 and #30 have merged, and #73 before it launches. Re-read each against the merged core platform, and fix any mismatches in naming, models or conventions. These are the next issues to launch, so the impact is highest.
Done early for #3 (2026-12-14): rolling totals with a cap, and skipping a rotation item with or without it losing its turn.

### 2. ✅ Rule enforceability pass: done 2026-12-07 (see log)

### 3. 🗣 Pre-translate domain systems into primitives (for #10): main questions answered 2026-12-13, smaller ones left
Draft private definitions for the rotation and lookup systems (food, snacks, takeaways, media, people to catch up with, clothes by temperature, training options, etc.) in the primitive shapes from #3. Migration (ML-04) then becomes mostly an import. Archie only reviews.

### 4. ✅ Routines and day-template gaps (feeds #18, #13): morning and evening done 2026-12-14
Both are in the private active system, the evening one by gear. Original scope: capture the recurring routines that only live in Structured or in Archie's head: morning routine, get-ready-for-bed/wind-down, end-of-day life admin, journal. Ask for screenshots of the recurring Structured items and convert them into template blocks and checklists.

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

### 6. ⏸ Grocery automation definition: deprioritised 2026-12-17 (see item 12)
Process confirmed 2026-12-14 (private details in `private/systems/domain-systems.md`): products are chosen on the supermarket's website at home, then bought in person. The minimum output is an exact shopping list. #14 updated.
Feasibility so far: no official API found. `robots.txt` disallows the shop's search pages, and the online shop's terms page returned a 403 to an automated fetch, so those terms are **unread**. MILES must not work around blocks.
Decided 2026-12-14: a Claude in Chrome agent adds the items to the cart and stops there. It never orders. Archie chose not to chase the unread terms. If the site blocks the agent, MILES falls back to the plain list.
🤖 Still to check before #14 launches: how MILES can start the agent, and what it costs against the API cap.

### 7. ✅ Security and safety review of MILES's AI surface: done 2026-12-11 (see log)
MILES will read text written by other people (Orbit tickets by teammates, imported notes) and has tools that act on Archie's data. Add a constraint to the relevant issues: external text is data, never instructions; write tools need confirmation thresholds; the API key and budget stay safe. Also check that `private/` never leaks through logs, exports or the AI context sent to the API beyond what's needed.

### 8. ⏸ Post-uni system draft (#37): parked 2026-12-14
Archie doesn't know yet what work will look like after uni, so detailed planning is premature. Don't raise it again until he knows, or until #37's trial step comes up (second half of 2027). Until then, only keep new issues free of uni-specific assumptions (principle 10).
For later: gear 4 can't become "overdue Orbit tasks", because an overdue task already counts as due and triggers a higher gear. It needs a different trigger.

### 9. Pipeline and process improvements (raise with Archie; small issues)
- ✅ `guard-merge.sh` fixed 2026-12-14: it reads commands instead of matching words anywhere, and merging `main` into a working branch is allowed. Tests: `.claude/hooks/test-guard-merge.sh`.
- `/autoship` epic split: carry the milestone (and labels) over to the new `Epic:` issue automatically.
- **Merge conflicts (found 2026-12-23):** 5 of the 7 open PRs conflict with `main`, and for #247 and #248 the docs are the only cause. Every PR adds to the same places in `README.md`, `docs/architecture.md`, `docs/TODO.md` and `docs/TESTING_AND_EVALUATION.md`, and `/autoship` blocks a task on its second conflict. **Decided 2026-12-23:** docs-only conflicts never block, and all manual tests go in one folder, `docs/manual-tests/`, with one unnumbered file per feature. Filed as issue 1 in the Conductor repo. Git's union merge was tested and rejected, because it left duplicated and outdated lines. Still to do once Conductor has it and #247 and #248 have merged: sync the pipeline here and move the existing sections into the folder.
- Consider how many `/autoship` sessions to run in parallel per milestone, to hit the dates without merge churn.

### 10. 🗣 OneNote content: plan what integration looks like (no rush)
Some systems content also lives in Archie's OneNote notebooks, which no epic covers (#4 only extracts Notes, Reminders and Structured). Not all of it is worth bringing into MILES. To decide:
- Which notebooks or sections hold systems content, and which of those are worth bringing in. The rest stays in OneNote.
- What integration means for the parts that matter: a one-off import like the other sources (the default under principle 4), or something else.
- How to get the content out, and where the work goes: added to #4/#10, or its own issue. Best settled before migration (#10) is finished, so it can share that import.
- **Decided 2026-12-22:** bring in only the systems and learning lists for now. The rest stays in OneNote, uni notebooks included, and replacing OneNote is decided later. The learning lists, project ideas and finance to-do lists were copied to `private/onenote/` that day, read-only. Decided 2026-12-24: migration (#10) imports that copy the same way as the other sources, after a fresh copy just before.
- How this fits the parked **knowledge base with a graph view** idea (master plan, 2026-12-14). That covers all of the OneNote content, not just systems, and Archie would leave OneNote for a good enough replacement. So "the rest stays in OneNote" may only be temporary, and one export could serve both.

### 11. 🗣🤖 Work out what the #1 goal needs (do this first)
Archie stated the #1 goal on 2026-12-16 (top of the master plan) and left the features and changes that support it to the next planning sessions. Nothing below is decided. Private details and the open question are in `private/planning/2026-12-16-number-one-goal-handoff.md`.
- ✅ **Measure it** (2026-12-17): productive hours per week is the main success measure, fed by the focus timer (#121). The "losing focus" button is #122.
- **Find the rest balance:** compare sleep and rest with later output. Not before the timer (#121) and bed times (#68) have a few weeks of data. Then tune the short-night limit.
- ✅ **Hold the balance** (2026-12-17): a cap on short nights in a row added privately, and gear 7 overrides it. No cap on long gear 3+ stretches.
- ✅ **Develop the systems sooner** (2026-12-17): system changes by request (#146, M2). When #10 lands, scope the same flow for structured definitions.
- ✅ **Bad habits** (2026-12-17): listed privately. Short-form video blocked outside MILES; chats count as debt (#121, #122); invites parked as Archie's call.
- ✅ **Check the existing epics** (2026-12-17): #71 and #46 moved to Later; #14's first process now comes from item 12.

### 12. ⏸ Rank automation candidates (for #14): first draft done 2026-12-18, waits for data
Archie agreed to hold #14 until MILES has a few weeks of real durations (#68, #70). The draft, based on guessed times, is in `private/planning/2026-12-18-automation-ranking.md`. Redo it from real data, then write the first process into #14. #68 now stores a duration and a sub-system for each entry; check that #70 fills in both before it launches.

Original item: Archie asked for this on 2026-12-17: grocery shopping isn't important enough to go first. Go through every sub-system in `private/systems/` and the inventory, and rank each one as a candidate to automate, by productive time won back over the long term (the #1 goal), then by how well defined it is and how feasible. The planning agent drafts the ranking alone; Archie reviews it. Write the top candidate's process into #14 before it launches. Not urgent: #14 waits for #7.

### 13. ✅ Compare AI models: handed to a build session 2026-12-23 (#269, ML-45)
Archie: choosing models is too low level for planning sessions. The agreed scope and setup are in the issue. Only a change of provider would come back here.

### 14. 🗣 Clear out what AI has made not worth learning by hand (added 2026-12-19)
Archie's idea: some learning tasks date from before agents wrote the code. Drop the ones whose only value was producing something by hand, turn others into "understand how it works", and keep what builds judgement or is for fun.
- ✅ **First pass drafted 2026-12-19** (private): `private/planning/2026-12-19-ai-learning-audit.md` covers the learning tasks in Reminders and the to-read list. Nothing is changed yet.
- **Answered 2026-12-22** for every learning task in Reminders and the coding books; the verdicts are in the file.
- ✅ **Project ideas from OneNote:** answered 2026-12-23 (private, same file).
- ✅ **The rest of the systems (2026-12-24):** checked. Only the finance to-do list had anything; five suggestions are in the same file, waiting for Archie.
- **Where it lands:** Archie edits the lists, or the confirmed result arrives with the import (#10).

### 15. 🤖🗣 Connect to Orbit (added 2026-12-23)
Archie's due dates all live in Orbit, so MILES can't answer "what's next?" without it. First design is private: `private/planning/2026-12-23-orbit-connection.md`.
- ✅ **Decided 2026-12-23:** MILES's own code reads Orbit with a read-only token, with no AI involved. A small version comes straight after #220 (#260), and #38 builds on it. The token is a ticket in Orbit, and #260's real connection waits for it.
- ✅ **Decided 2026-12-23:** every Orbit due date moves the gear like any other deadline, with nothing added to Orbit (#7). Ties on a board go by priority, due date, then ticket number (#260).
- ✅ **Decided 2026-12-23:** Orbit tickets aren't copied into the Deadlines list. Its marker tasks ("due today", "in the next 3 days", "in the next week") cover them.
- **Decided 2026-12-23:** a repeating ticket counts towards the gear earlier the less often it repeats, and moving it on stops it counting until its next turn. The numbers are in the private design. Added to #7 and #38.

### 16. ✅ Is Workspaces (#8) still needed? Dropped 2026-12-24
ARRO tasks get an `arro` tag instead, and the tag filter in #206 covers finding them. #8 is closed as not planned, and #10, #11 and #38 no longer depend on it.

## Watch list (events that should trigger a planning session)

- Any epic closing, especially #5 (ML-07) and #73 (ML-35 = M1 reached, so run the M1 review).
- An executor marking an issue blocked or asking a scope question.
- Archie introducing a new system, tool or idea. Add it to the inventory, then decide: epic, parked idea, or system definition only.
- Claude API spend nearing the NZ$30 cap.
- The first `/work-backlog` run: check what it merged by itself, what it stopped on, and whether the order was right.
- **From 2027-01-11:** the focus timer has two weeks of data (it has been in use since 2026-12-28). Look at productive hours a week, then start on the rest balance (item 11) and the energy rating (parked ideas).
- **2027-01-31:** if the Orbit token still doesn't exist, ask whether #260 leaves M1.
- **#205 closing:** label #18 `next`. Not before, because its low number would put it ahead of the Reminders work.
- **#51 closing:** run the security audit (#494).
- **Before the rules engine (#7) is split:** it still waits for all of #3 and #6. Check whether gears, debt and the burnout list can start without the rest.
- **After 2027-01-10:** the parking and flow block trial ends. Compare its journal notes and the timer with the days before, then keep, change or drop it with Archie (private: `private/journal.md`). #436 (PR #438) is on hold until then: merge it, change it to fit the final rules, or close it. Settle at the same time whether `/park` (#512) and #436 share one record.

## Log

- 2026-12-05: Session 1. Scoping, Phase 0, issues #1–#40, milestones M1–M6, budget, backups, phone bridge, goals, ARRO/Orbit. Backlog created.
- 2026-12-07: Session 2. Start-of-session check clean (ML-01 at 1 of 12 tasks; PRs #35 and #36 awaiting review). Rule register drafted and settled with Archie (`private/systems/rule-register.md`). #7 and #18 scope updated. The B (check-in) rules strengthen the evening review, morning briefing and focus mode proposals (item 5).
- 2026-12-07: Session 2 (cont.). Archie chose to pull all Reminders into `private/` next, for context on links and frequency. Shortcut recipe added as agenda item 0. Waiting on the export.
- 2026-12-11: Session 3. Build idle since 12-05 (PRs #35/#36 unreviewed). Reminders export scoped to open reminders only. Feature proposals: evening review → #43 (ML-24, M3), morning briefing → #44 (ML-25, M3, ASSUMED Open-Meteo weather), sick mode → #45 (ML-26, M4), purchase permission → #46 (ML-27, M4). Focus mode and milestone dashboard parked. Safety sections added to #17, #9 and #38. Domain systems drafted privately (`private/systems/domain-systems.md`).
- 2026-12-12: Session 4. Archie is actioning PRs #35/#36. Open-Meteo approved for #44, with city-level coordinates only. Planning branch pushed for merge to `main`. Found #41 and #42 missing from the plan. Reminders export landed and reviewed with Archie: new list order, unit-task, skip and due-reminder rules recorded privately; #4, #6 and #7 updated.
- 2026-12-13: Session 5. Session 4 handoff questions answered and applied to the private systems. #41 and #42 placed in M4. #7 updated (skip expiry, ladder restart with a larger step size). M1 flagged as at risk.
- 2026-12-14: Archie flagged systems content in OneNote. Added as agenda item 10; nothing scoped yet.
- 2026-12-14: Session 6. #4 found split into #53–#60. PR #50 merged; #52 and #63 waiting for review. #3 updated with rolling ledger totals and the two kinds of rotation skip. The evening turned out to depend on the gear: drafted privately per gear, and #18 updated. Habits are updated in the evening only (#43 and #44 updated). Grocery process confirmed and #14 updated: the agent fills the cart and never orders. Clothes pick and weather service moved from #44 to #43.
- 2026-12-14: Archie asked for a one-key way to open and close MILES. Added to the master plan's parked ideas; make it an issue once #17 has merged, if Archie says go.
- 2026-12-14: Archie proposed a pocket voice recorder (V1 push-to-talk capture, V2 MILES answers back). Added to the master plan's parked ideas. Don't raise it before ML-15 is done; V2 research waits until V1 has proved useful.
- 2026-12-14: Archie proposed a knowledge base with a graph view, replacing OneNote, with MILES establishing the links. Added to the master plan's parked ideas and linked to agenda item 10. The platform (Obsidian or built in) is still to be discussed.
- 2026-12-14: Session 6 (cont.). Brainstorm: issued #68 (activity history, M1), #69 (learned profile, M4), #70 ("Now" card and gap filling, M3) and #71 (personal CRM, M4). Tasks split into core (#6) and extras (#72). Post-uni draft parked.
- 2026-12-14: Session 6 (cont.). Archie's biggest annoyance is the time their systems take. Added principle 12 and a weekly time measure, did the keep, simplify or drop pass, and issued #84 (quiet email check, M3). #17, #3, #6, #5 and #68 refreshed against the built code; the credential names in #5 now start with `MILES_`.
- 2026-12-14: Five-minute evening scoped into #43 (one prepared summary; journaling stays outside MILES) and #85 (paper work journal photos to tasks, M3). Personal email added to #84. Also changed: #70 (life admin jobs one at a time, with reserved time and an overrun prompt) and #72 (suggested length and place). #18 needed no change.
- 2026-12-14: MILES v0 split into chat core (#17) and voice and calendar (#73, M1).
- 2026-12-16: Archie stated the #1 goal: long-term productivity. Added to the top of the master plan, `CLAUDE.md` and the README. Rest has a minimum: the least that sustains productivity over the long term, which MILES helps Archie find and hold. Still to settle: the actual sleep and rest minimums (private), which bad habits to target, and a success measure for productive hours (there isn't one yet).
- 2026-12-17: Session 7. Start-of-session check clean (nothing closed or created since 12-14). Item 11: sleep limit added privately (gear 7 overrides it), no cap on gear 3+ stretches, Garmin data skipped. Focus mode un-parked: #121 (focus timer and productive hours, M2) and #122 ("losing focus" button, M3). Productive hours per week is now the main success measure. Bad habits listed and handled (Shorts and Reels blocked, chats count as debt). #146 (system changes by request, M2) issued. Epics checked: #71 and #46 to Later, and #14's first process to come from a ranking of automation candidates (new item 12).
- 2026-12-18: Session 8. Questions now come in batches (Archie's request). Decisions: error format settled and #109 unblocked (#93, #101, #102 updated), #94 corrected to use the merged helper, #3 stays in M1, #14 waits for real durations, waiting on an AI job counts as blocked (#6, #7), days roll over at midnight. Model choice reopened as item 13. Day walkthrough mostly answered (private map). #70 gains a list of waiting tasks; "free" calendar events are shown but planned over. #68 gains a lapse log that only Archie starts, and #18 re-drafts today on request. Model shortlist drafted. Planning sessions now start with `/miles-planning`. Ended with a batch of questions open (see the handoff).
- 2026-12-19: Session 9. Nothing blocked. Fixed stale lines in #17, #18 and #49. Decisions: focus timer brought forward with a pre-session checklist (#121), PR #126 cut down to the Host check, calendar packages approved, list view for the calendar, a due date required for recurring tasks, NZ$1.90 per US$1. OneDrive suggested for backups (#40). Build order: chat, then calendar, with tasks later. #218 created (database copy before an upgrade). One endless chat confirmed. The general rules are in the active system. #219 created (chat looks up older messages). Planning batches now hold at least 8 questions. Ended with a batch of questions open (see the handoff).
- 2026-12-19: System creation moved up. Issued #220 (ML-42, design a system in chat, M1), straight after the chat. #41 stays in M4 as the structured version.
- 2026-12-22: Session 10. Nothing had merged since 12-19. Pre-launch notes added to #220, #49, #121, #146 and #18 after checking them against the code: features keep their own data, and the activity history only links to it. Wrote an example of a designed system by hand (private), to test #220 before it's built. Archie answered the first batch: see the master plan's decisions log. Issues #6, #43, #73, #84, #99, #101, #107, #218, #227 and #229 updated. Archie liked the example system, and it is now a real private system, run by hand for now. Second and third batches: learning audit mostly answered, comparison scope corrected, habit check-ins at every gear (#43), new learning topics added to the final catch-up (#51).
- 2026-12-23: Session 11. Start-of-session check: #218, #99, #101, #158, #172 and #234 closed, and PR #74 merged. #107 now also stops MILES refusing questions with number choices, to match the 2026-12-22 decision. Found why builds stall on merge conflicts (item 9). Drafted a sample learning session and verdicts on the project ideas (private). Archie answered the first batch: #227 and #228 unblocked, the pipeline change filed in Conductor, #104 merges without a look approval, and the framework stays in M1. Learning system and project list updated (private). Started on the Orbit connection (item 15) and compared Deep Focus, an old uni project, with MILES (private). Second batch: issued #260 (Orbit in the chat, M1) and #261 (learning mode, M2), added splitting tasks on request to #72, and updated #38.
- 2026-12-24: Session 12. Start-of-session check: 37 issues closed since 12-22, #49 and #68 among them, and nothing labelled blocked. Set up for `/work-backlog` at Archie's request: added the `next` label, labelled the focus timer tasks, which had no status, and wrote seven fixes from `docs/TODO.md` as issues (#308 to #314). Took `status:brief` off #269, because it needs Archie. Added what's left to the four stalled tasks (#116, #179, #180, #194) and pre-launch notes to #40. Finished the learning audit pass over the systems. Questioned Workspaces (#8), item 16.
- 2026-12-24: Session 12 (cont.). First answers applied: OneDrive and a password manager for backups (#40), MILES starts with Windows (#280 scoped and ready), today left out of the weekly average (#316), focus timer keys and pause rules kept, and Google sign-in on hold. Planning sessions now open with the lead time.
- 2026-12-24: Session 12 (second run). No answers were waiting. Added pre-launch notes to #260, #261 and #73 after checking them against `main`. Tested the chat's rule selection on the real system document and drafted a fix. Found that 43 of the 74 ready tasks wait on the four stalled PRs. Answers applied: the timer limit is 4 hours (#321), learning mode comes after the timer, and #10 imports the OneNote copy. The merged chat was started from `main` with a test database and works.
- 2026-12-25: Session 13. Nothing had merged since late afternoon on 2026-12-24, and none of the five unblocked tasks had been picked up. #169 and #292 stopped partway with `status:progress`, which `/work-backlog` skips. Checked the open question on PR #285 in the code: `Esc` is ignored while the questions are still loading, so text typed next is aimed at the waiting question. New feature planning stays paused. Archie confirmed how a waiting question takes the text box. #107, #292 and #169 are ready again. The app was started from the latest `main` on a copy of the database and works. Clearing the chat empties the screen but keeps the messages saved, and waiting questions stay (#325, which #219 now waits for).
- 2026-12-26: Session 13 (cont.). Split the final catch-up: #355 exports Notes and Reminders together and retires Notes, and #51 is the last Reminders catch-up. #106 is unblocked and back in the merge queue. The focus timer flags a run at 4 hours and warns at 3 h 30 min, which replaces the 3 hours in #341.
- 2026-12-27: Session 14. Nine issues closed since 12-25, #106, #112, #113 and #280 among them. Labelled the 11 unlabelled backup tasks. #220 and #146 now also depend on #326, because its reader (`miles.ai.files`) covers what both need; notes added, including that it skips subfolders, where designed systems would be saved. #385 (stat tracker) and #386 (budgeting), written on 2026-12-26, added to the master plan as ML-46 and ML-47, both Later. Archie's answers applied the same day: the review decisions recorded on the issues, #357 and #347 updated, the Orbit copy paused, and the write-off trial still unused.
- 2026-12-29: Session 15. #17 and #121 closed since session 14. Archie paused the builds on the evening of 12-28. #418 to #429 had no status label, so they are now ready. #220 and #411 had stopped partway and are ready again. Merge order for three clashing migrations noted on the issues. ML-48 to ML-50 (#403, #408, #411), written on 12-28, added to the master plan. Two designs for the calendar's week view drafted for #394.
- 2026-12-31: Session 16. Nothing closed since 2026-12-28 and session 15's questions were unanswered, so the ones that still matter were asked again. #220's cloud session had stopped on a subscription error, so it is ready again. M1 (due 2027-01-31) is at risk: 26 issues are open, voice (#73) isn't split yet, and #260 has no Orbit token.
- 2027-01-02: Session 17. Ten issues closed on 2026-12-31, and the run started again on 2027-01-02. The session 15 and 16 notes were never committed, and PR #441 was written without them, so the versions were combined. Tried the speech engine on Python 3.15 in a throwaway folder: it works from raw audio. Drew two designs for the Runs screen. Archie answered the first batch the same day: see the decisions log. Issued #494 (security audit, ML-51). Parked ideas reviewed: blocking apps and the knowledge base stay parked, and the milestone dashboard is dropped.
- 2027-01-03: Session 18. Three tasks closed since session 17 (#185, #450, #451). Archie paused the builds overnight and restarted them in the morning. Tried merging all 22 active PRs against `main` and each other without changing anything: the results are in "Resume here", item 11. #509 and #512 put in M2. Archie answered the same day: clashing PRs go back without asking, #436 waits for the end of the trial, and #509 is the next database change.
