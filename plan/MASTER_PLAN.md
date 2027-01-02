# MILES — Master Plan

**MILES** (Master Integration Lifestyle & Execution System) is the name of this system as a whole and of the AI built into it.

> Status: **Scoped. Build in progress.** Upcoming planning work, feature ideas and the session checklist are in [`plan/PLANNING_BACKLOG.md`](PLANNING_BACKLOG.md).

## The #1 goal: make me more productive

This is the most important thing about the project. Everything else in this plan serves it.

MILES exists to maximise the time I spend working, studying and on other productive things, over the long term. Rest and all other activities are kept to a minimum to make room for it.

**The balance:** the minimum is the least rest that keeps my productivity high over the long term, not the least possible on any one day. Cutting too far costs more productive time later than it gains now. MILES is designed to help me find that balance and hold to it, in both directions: no more rest than I need, and no less.

MILES does this in four ways:

1. **Enforce my existing systems.** They only work if I follow them, so MILES holds me to them.
2. **Keep developing my systems.** This is the crucial one. MILES keeps finding ways to improve my systems, so that my productivity keeps rising over the years. Rebuilding what I already have is only the starting point.
3. **Get rid of bad habits** that hold my productivity back today.
4. **Cut the time my systems take to run.** This matters, but it's only one part of the goal.

**Using it to decide:** when priorities, scope or designs compete, choose what adds the most productive time over the long term. A feature can earn its place by winning back time for work, not only by saving admin time (principle 12).

## Objective: help me reach my goals

MILES also exists to help me reach my own long-term goals. They're written down in `private/goals.txt`, which stays private: never commit or quote it. The #1 goal above still decides when priorities compete. Goals (ML-10, #12) is the epic that brings them into MILES.

## Vision

A second brain: one platform that holds all of my personal systems (calendar, work priorities, day scheduling, goals and more over time). The platform understands the rules behind each system, enforces them strictly, and automates the processes that are well defined (e.g. grocery shopping). Once migration is done, everything goes through it. I talk to MILES conversationally, and it helps me improve my systems over time.

## Principles

1. **Rules are deterministic.** My rules are strict, and the platform must follow them exactly. Rules live in a structured, executable form. AI helps write, interpret and suggest rules, but it never replaces their deterministic execution.
2. **Automate by default.** Act autonomously and ask for direction only now and then. Constant supervision is a failure mode.
3. **Hard enforcement.** The platform holds me to my systems; it does not just remind me.
4. **Migrate once, then own everything.** Existing tools (Apple Notes, Apple Reminders, Structured) are migrated in a one-off move, with no ongoing sync. After that, this app is the only source of truth.
5. **Single user, local first.** Built only for me and hosted locally. No multi-user, auth-for-others or product generalisation.
6. **Public repo, private data.** The code is public. Personal data, system and rule definitions, and secrets are kept private (local and gitignored) and never committed.
7. **Cheap to run.** Prefer free or low-cost options. The stack is confirmed with me before any build starts. **Claude API budget: NZ$30/month cap to start.** It's tracked in-app, with a warning at 80% and degraded mode at the cap.
8. **Build only what is stated.** Nothing goes into scope unless I've said it's needed. New systems are added incrementally as tasks.
9. **Migration is the unlock.** The app's value grows with how many of my systems have migrated into it, so migration is a priority, not an afterthought.
10. **Life-stage agnostic.** I have about 1 more year of uni (until late 2027). Nothing in MILES may be hard-wired to uni. Deadlines, workload modes, checklists and day templates must work equally well for work life (ARRO and beyond). Uni is one source of deadlines and checklists among several.
11. **Manual steps are fast.** Automate first (principle 2). Where I still have to do something by hand, optimise it for the least time and effort: few steps, sensible defaults, no re-entering what MILES already knows. The desktop UI is a keyboard-first GUI, with shortcuts for frequent actions and a command palette (ML-28). Deliberate friction (enforcement, approvals, safety confirmations) stays, but is itself quick to complete.
12. **Worth its upkeep.** A feature or system must save me more time than it takes to keep up. This applies to what's already planned as well as to new ideas. If something doesn't pass, simplify it or drop it.

## Phase 0 — Systems discovery (before any build)

1. Read my master rules list in Apple Notes (via Claude in Chrome on iCloud.com, or a manual export), plus the sub-systems scattered across other notes.
2. Produce a private systems inventory: each system, its sub-systems, its rules and where it currently lives.
3. Score each system on hub-ness, frequency, enforcement gap and definability. Recommend which system to migrate and build first. I fill in gaps when asked.
4. Fold the results back into this plan: confirm, reshape or add epics.

All Phase 0 output stays private (gitignored).

**Status (2026-12-05): complete. Issue #1 is closed.** The output is private: `private/SYSTEMS_INVENTORY.md` (inventory, scores, answers) and `private/systems/active-system.md` (the single merged active system). Findings:
- About 60 systems were identified. Almost all of them are instances of a small set of rule primitives: **Rotation** (ordered list with an "up to" cursor), **Priority waterfall**, **Ladder/escalation**, **Mode** (state machine with triggers and rule sets), **Ledger**, **Streak**, **Lookup table**, **Constraint**, **Schedule template**, **Process** and **Inbox/list**. ML-02 is built around these, with Rotation first.
- The hub is the time system: a day template, a work-priority waterfall over task lists, modes, constraints and ledgers.
- Only **one time system is active at a time**. It's kept as a single merged document, so ML-02 needs no inheritance between systems.
- Punishment through a productivity-debt ledger is part of the active system, so ML-11 implements it.

## Stack (approved 2026-12-05)

Python 3.15 (uv) + FastAPI + SQLite (SQLModel/Alembic) backend. React + TypeScript (Vite) UI, served by the backend and shown in a pywebview desktop window. MILES AI on the Claude API (Haiku by default, Sonnet when needed), with voice via local faster-whisper push-to-talk. The same API later serves the iPhone app (ML-14) and an always-on box (ML-15). The working rules for agents are in `CLAUDE.md`.

## Epics

Each epic has a GitHub issue that is written to be launched unattended with `/autoship <issue>`. The issue body holds the full scope (in/out of scope, done-when, dependencies).

| ID | Epic | Summary | Issue | Depends on | Status |
|----|------|---------|-------|------------|--------|
| ML-00 | Dev pipeline: Orbit → GitHub Issues | Move the `/ship` pipeline (skills, epics, tickets) from Orbit onto GitHub Issues. | n/a | none | Done |
| ML-01 | Core platform | Local-first desktop app shell, storage, shared data model, tests and CI. Personal data kept outside the public repo. | #2 → epic #19 | none | Done (2026-12-17) |
| ML-02 | Systems framework | A generic model for a "system" and its sub-systems, built from the rule primitives found in Phase 0 (rotation, priority waterfall, ladder, mode, ledger, streak, lookup, constraint, schedule template, process, inbox). Rotation is built first. One active time system at a time; no inheritance. Adding a new system means composing primitives. No hand-editing screens: I design and change systems by talking to MILES. | #3 | ML-01 (part: #24, #30) | In progress |
| ML-03 | One-off data extraction | Get my data out of Apple Notes, Apple Reminders and Structured into a private staging format. Notes come via iPhone Shortcut. No ongoing sync. | #4 | ML-01 (part: #21) | Done (2026-12-17) |
| ML-04 | System migration | Turn the extracted data into systems, rules, tasks and plans inside the app. Done one system at a time, in the order Phase 0 sets. | #10 | ML-02, 03, 05, 11, 21, 34, Phase 0 | Issued (needs Phase 0) |
| ML-05 | Tasks core | Replaces Apple Reminders. An inbox, then triage into ordered lists, with subtasks, due dates, repeating tasks, overdue settings, device/tool tags and checklist templates. | #6 | ML-01 (part: #24, #30) | In progress |
| ML-34 | Tasks extras | Voice capture ("MILES, remind me to…"), suggested deadline types, suggested length and place for new tasks, links to systems, shortcuts and history. | #72 | ML-02, 05, 16, 28, 30, 35 | Issued |
| ML-06 | Workspaces | Fully separated Work (ARRO) and Personal workspaces. Replaced by an ordinary `arro` tag on tasks. | #8 | ML-05 | Dropped (2026-12-24) |
| ML-07 | Calendar | My calendar system across Google Calendar (ARRO work) and iCloud (personal). Starts **read-only**, pulling events from both at least once a day. This is the one exception to "no ongoing sync". Protected time and calendar rules follow once ML-11 exists. | #5 | ML-01 (part: #24, #30) | In progress |
| ML-08 | Day scheduling | Replaces Structured. A deterministic scheduler that takes over from the daily plan agent (ML-17): builds and adjusts each day's plan from the calendar, priorities, goals and my rules. | #13 | ML-05, 07, 09, 10, 11, 17 | Issued |
| ML-09 | Work priorities | Ranking and triage of work according to my priority system. | #11 | ML-05, 11 | Issued |
| ML-10 | Goals | My goals: numeric targets with trajectories, pathways, recurring commitments, one-offs, checklists, and principles/values. Progress is logged by voice and on-track status is computed deterministically. Goals link to tasks and habits, and MILES uses them when advising on big decisions. | #12 | ML-02, 05, 16 | Issued |
| ML-11 | Rules & enforcement engine | Executes system rules deterministically: modes (gears), ledgers (productivity debt), ladders (burnout list), constraints and the priority waterfall. Enforces as hard as is technically possible. Starts in-app. OS-level enforcement is added case by case. | #7 | ML-02, 05, 30 | Issued |
| ML-12 | Automation engine | Runs well-defined processes end to end without me. The first process is chosen from real data on how long each sub-system takes me. | #14 | ML-02, 11, 30, 32 | Issued (waits for a few weeks of data) |
| ML-13 | MILES v1 | MILES moves from advisory to acting: tool use over the API, rule answers from the deterministic engine, and suggestions for improving my systems. Always-listening comes later, only if needed. | #9 | ML-02, 05, 11, 16, 34 | Issued |
| ML-16 | MILES v0 chat core (advisory) | **Early value.** Typed chat that reads my active system document and answers "what gear / how much debt / what's next". Advisory and read-only. Includes the **ask channel** (MILES can ask me questions) and the API cost cap. | #17 | ML-01 (part: #24, #30) | Done (2026-12-27) |
| ML-35 | MILES v0 voice & calendar | **Early value.** Push-to-talk, spoken replies, questions out loud, desktop notifications, and answers that know my calendar. | #73 | ML-01 (part: #27), 07, 16, 30 | Issued |
| ML-17 | Daily plan agent | **Early value.** First automation agent: drafts tomorrow's plan from the calendar, tasks and active system (nightly or "plan tomorrow"). Applies the midday exercise/rest allocation, asks me about subjective choices, logs debt by voice or text, and schedules debt clearing. I approve each plan. Advisory until ML-08 takes over. | #18 | ML-02, 05, 07, 16, 30 | Issued |
| ML-19 | ARRO work via Orbit | Read-only live pull of my ARRO tickets from Orbit, tagged `arro`. Orbit deadlines drive gears, and MILES answers "what's next at ARRO?" using my private ARRO work order. Key to life after uni. | #38 | ML-02, 05, 16 | Issued |
| ML-18 | Debt auto-detection | Detects lost time from desktop activity and proposes debt entries for me to confirm. | #34 | ML-11, 17 | Later |
| ML-14 | iPhone app | Mobile access. Later phase. | #15 | ML-15 | Later |
| ML-15 | Always-on hosting | Move from the desktop to an always-on box so automation and enforcement keep running 24/7. | #16 | core epics | Later |
| ML-20 | Phone capture bridge | Closes the phone gap: an iPhone Shortcut (Siri, share sheet) drops captures into an iCloud Drive folder, and MILES on the PC imports them into the inbox. No server needed, so Reminders can be retired before the iPhone app exists. | #39 | ML-05 | Issued |
| ML-21 | Encrypted backups & restore | Nightly encrypted snapshots to a cloud-synced folder, with retention and an automatically tested restore. Must land before real data is migrated (ML-04). | #40 | ML-01 | In progress |
| ML-24 | Evening review agent | I write my journal outside MILES; MILES prepares the rest on one screen (habits, debt, loose ends, tomorrow's plan, clothes) and asks only about exceptions. Under five minutes plus the journal. Adds a small weather service (Open-Meteo, free; approved 2026-12-12). | #43 | ML-02, 05, 16, 17, 35 | Issued |
| ML-25 | Morning briefing | Today's plan, gear, debt and weather. | #44 | ML-16, 17, 24 | Issued |
| ML-26 | Sick mode | Declare a sick stage by voice; the engine's cumulative sick mode applies for the day, today's plan is re-drafted, and doses are logged. | #45 | ML-11, 13, 17 | Issued |
| ML-27 | Purchase permission requests | "Can I buy X?" answered deterministically from wage and spending-money rules, with a manually updated spending ledger. | #46 | ML-11, 13 | Later |
| ML-28 | Command palette & keyboard shortcuts | `Ctrl+K` opens a searchable list of every section and action. One shared action registry drives the palette, the shortcuts and the shortcut help, and later epics add their actions to it. | #49 | ML-01 | Done (2026-12-24) |
| ML-30 | Activity history | Records what I do in MILES (done, skipped, edited, overridden), with an optional one-key reason. Built early, because missed history can't be recovered. | #68 | ML-01 (part: #24, #30) | Done (2026-12-24) |
| ML-31 | What MILES knows about me | A short, correctable profile of my habits and preferences, learned from the history and conversations. Used in answers and suggestions, and summarised for planning sessions. | #69 | ML-30, 16, 24 | Issued |
| ML-32 | "Now" card & gap filling | Home shows exactly what to work on right now and why. A first version of Home, with the timer, hours and today's calendar, comes earlier (#440). "I've got 15 minutes and only my phone" returns a task that fits. | #70 | ML-05, 11, 17, 30, 34 | Issued |
| ML-33 | Personal CRM | Friends and family: how often to be in touch, last contact, notes, and who to catch up with next. | #71 | ML-02, 05, 11, 16 | Later |
| ML-36 | Quiet email check | MILES checks my ARRO and personal inboxes daily, read-only, and tells me only when something needs me. | #84 | ML-07, 16, 35 | Issued |
| ML-37 | Paper journal photos | I photograph my paper work journal (tasks only); MILES turns them into sorted tasks for me to approve at once. The journal stays on paper. | #85 | ML-05, 16, 20, 34 | Issued |
| ML-38 | Focus timer & productive hours | MILES runs my work stopwatch (start, pause, the 15-minute interval), so my real productive hours are measured for the first time. | #121 | ML-01 (part: #30), 28, 30 | Done (2026-12-28) |
| ML-39 | "Losing focus" button & off-task debt | One key serves the next burnout-list step from the engine, respecting the 15-minute rule and skips, and pauses the timer for the break. Off-task time (e.g. chats) past the buffer is proposed as debt. | #122 | ML-38, 11 | Issued |
| ML-40 | System changes by request | I tell MILES a change to my systems in plain words; it drafts the edit to my system documents, I approve it with one key, and every change is recorded. After the same-day pull (#355), MILES is the one place my systems live. | #146 | ML-16, 30 | In progress |
| ML-41 | Chat looks up older messages | The endless chat sends only its most recent messages. This finds older ones that match my question and sends just those, so MILES remembers without the cost growing. | #219 | ML-16 | Issued |
| ML-42 | Design a system in chat | **Early value.** I type a goal; MILES asks a few questions, drafts a new system in the style of my existing ones, and saves it as a document once I approve it. The small, early version of ML-22. | #220 | ML-16 | In progress |
| ML-43 | Orbit tickets in the chat | **Early value.** MILES reads my Orbit tickets (read-only), works out my ARRO order in code, and answers "what's next at ARRO?" in the chat. The small, early version of ML-19. | #260 | ML-16 | Issued |
| ML-44 | Learning mode | I pick a topic and ask layers of follow-up questions. MILES saves my spot and my open questions, and asks me about old topics days and weeks later. | #261 | ML-16, 42 | Issued |
| ML-45 | Compare AI models | A one-off test of Claude Haiku against cheaper and local models on real questions, so each job gets the right one. | #269 | ML-16 | Issued |
| ML-46 | IRL stat tracker | Stats on as much of my life as MILES can capture automatically, for fun. No manual logging at all. Needs scoping first. | #385 | to be decided | Later |
| ML-47 | Personal budgeting tool | My personal budget lives in MILES. Needs scoping first. | #386 | to be decided | Later |
| ML-48 | Gear-based sessions | MILES works out whether a regular session (e.g. studying a subject) is due today, from the gear and what I've done this week, puts it in its slot and tells me. | #403 | ML-02, 07 (part: #169) | Issued |
| ML-49 | Next run | Works out how far, what kind and how fast my next run should be, from my runs so far. I only correct its guesses. | #408 | ML-02, 50 | Issued |
| ML-50 | Garmin runs (read-only pull) | Pulls my own runs from Garmin's official API, so I never type them in. | #411 | ML-01 | In progress |
| ML-51 | Security audit | Once Notes and Reminders have moved in, the whole application is checked against a list of realistic threats, and I decide on every finding. Findings stay private until they're fixed. | #494 | #51 | Issued |
| ML-52 | Move my reminders into Tasks | One day, one approval: every open reminder becomes a task in MILES. Split out of ML-04 so that Reminders can be retired early. | #495 | ML-05 (part), 21 | Issued |
| ML-22 | System designer | Type a goal in the chat and MILES drafts a new sub-system from the rule primitives, in the style of my existing systems. Nothing is created until I approve it. Adds a read-only view of a system. | #41 | ML-02, 16, 42 | Issued |
| ML-23 | Ask MILES to design a system | The voice and chat version of ML-22, using the same designer service. | #42 | ML-22, 13 | Issued |

## Milestones

These are dated GitHub milestones, and every epic issue belongs to one. When `/autoship` replaces an issue with an `Epic:` issue, the planning agent moves the milestone onto the new issue.

| Milestone | Due | Epics | Test (how I know it's real) |
|---|---|---|---|
| **M1: Talk to MILES** | 2027-01-31 | ML-01, 16, 42, 43, 07, 02, 03, 30, 35 | I use MILES v0 daily for "what now / what gear / what next". |
| **M2: MILES is my inbox** | 2027-03-15 | ML-05, 28, 34, 20, 21, 38, 40, 41, 44, 45, 48, 52 | All new tasks are captured in MILES (desktop or phone). Reminders is frozen. Backups are verified. |
| **M3: Reminders & Structured retired** | 2027-05-31 | ML-17, 11, 32, 19, 36, 37, 39, 04, 10, 24, 25, 49, 50, 51, #51 | Every day is planned in MILES. Reminders and Structured are no longer used. Debt and gears are tracked in-app. The final Reminders catch-up (#51) is done. Notes was retired earlier (#355). |
| **M4: Fully rules-driven** | 2027-07-31 | ML-13, 09, 08, 12, 22, 23, 26, 31 | Rule answers come from the engine, not advisory reasoning. The first automation, chosen from real time data, runs end to end. |
| **M5: Post-uni trial** | 2027-09-30 | #37 steps 3–4 | A post-uni system is defined and trialled. |
| **M6: Post-uni cut-over** | 2027-11-30 | #37 | The post-uni system is active when uni ends. |

### Success measures (reviewed at each milestone)
The point is that MILES improves how I follow my systems, not just that features ship. We review these with the planning session at each milestone, using MILES's own data where it exists and my habit tracker as the baseline:
- **Productive hours (the main measure):** actual hours worked or studied per week, and the average per day, from the focus timer (#121). Every day counts, days off included. My planned time today is about 8–10 hours a day, but that includes time off task and burnout rest, so there is no real baseline until the timer has run for a few weeks.
- **Planning adherence:** % of days with an approved plan for tomorrow.
- **Time lost:** weekly productivity-debt accrued, and the debt balance trend (should fall).
- **Habit streaks:** current vs previous high scores for core habits (e.g. bed time, morning no-screens).
- **Capture coverage:** share of tasks captured in MILES rather than in old tools (should reach 100% by M2).
- **Cost:** monthly Claude spend vs the NZ$30 cap.
- **Time spent on my systems:** hours a week on life admin, closing steps and recurring tasks (should fall). Estimated from each task's rough length (#6) and what I completed (#68). I set a weekly limit once there's a baseline. It's a signal and never enforced, because some weeks are worse than others: going over it regularly means more needs automating or simplifying.

## Launch order

Every issue carries a machine-read `Depends on:` line, and `/autoship` always checks it first: it refuses to start (and changes nothing) until every dependency is closed as completed. When `/autoship` splits an issue into an epic, the original gets a `Replaced by epic: #N` line, and dependents wait for that epic to close. Launching early is safe; it just reports what it's waiting on.

The order balances rebuilding existing systems against early value (voice, agents, automation).

1. **Done (2026-12-17):** ML-01 (epic #19) and ML-03 Extraction (#4).
1b. **Also after ML-01:** ML-21 Backups (#40). It must land before ML-04 Migration.
1c. **Also after ML-01:** ML-28 Command palette & shortcuts (#49). It must land before ML-34 Tasks extras (#72).
1g. **Straight after ML-16 (2026-12-19):** ML-42 Design a system in chat (#220), ahead of everything else not yet finished. ← first time MILES can create a system for me
1h. **Straight after ML-42 (2026-12-23):** ML-43 Orbit tickets in the chat (#260), then ML-44 Learning mode (#261).
1e. **Brought forward (2026-12-19), after ML-42:** ML-30 Activity history (#68), then ML-28 Command palette (#49), then ML-38 Focus timer (#121), because productive hours that weren't recorded can't be recovered. They keep their milestones. **After ML-38 and ML-11:** ML-39 "Losing focus" button (#122).
1f. **After ML-16 and ML-30:** ML-40 System changes by request (#146), so it's ready before Notes is retired. **Then, once ML-21 backups (#40) is in too (manual, me and the planning session):** export Notes and Reminders on the same day, update my system documents, and stop using Notes (#355).
1d. **After ML-05:** ML-20 Phone capture bridge (#39).
2. **After ML-01's API and app shell tasks (#24 and #30), without waiting for the rest of ML-01:** ML-16 Chat core (#17), ML-02 Framework (#3), ML-05 Tasks core (#6), ML-07 Calendar (#5) and ML-30 Activity history (#68). Order set on 2026-12-19: chat (#17) first, then calendar (#5), with tasks (#6) later. Updated the same day: chat, then ML-42 (#220), then 1e, then calendar, then the rest. ← first time I can type to MILES
3. **After ML-07, ML-16, ML-30 and desktop mode (#27):** ML-35 Voice & calendar (#73). ← first time I can talk to MILES
4. **After ML-02 + ML-05 + ML-28 + ML-35:** ML-34 Tasks extras (#72), with voice capture.
5. **After ML-02 + ML-05:** ML-11 Enforcement (#7), once ML-30 is in, and ML-17 Daily plan agent (#18), once ML-16 is in.
5b. **After ML-02, ML-05 and ML-43:** ML-19 ARRO via Orbit (#38).
5c. **After ML-17:** ML-24 Evening review (#43), then ML-25 Morning briefing (#44).
5d. **After ML-35:** ML-36 Quiet email check (#84). **After ML-20 and ML-34:** ML-37 Paper journal photos (#85).
6. **After ML-11:** ML-13 MILES v1 (#9), and ML-09 Work priorities (#11). ML-12 Automation (#14) waits for a few weeks of real durations from #68 and #70. Also ML-10 Goals (#12), which can start any time after ML-02, ML-05 and ML-16.
6a. **After ML-11 and ML-17:** ML-32 "Now" card (#70). **In M4:** ML-31 Learned profile (#69) once there are about two months of history.
6b. **After ML-13:** ML-26 Sick mode (#45). ML-27 Purchase permission (#46) and ML-33 Personal CRM (#71) are Later.
6c. **In M4:** ML-22 System designer (#41), best after ML-04 so it has my real systems to copy the style of, then ML-23 (#42) after ML-13.
7. **Then:** ML-08 Day scheduling (#13) and ML-04 Migration (#10).
8. **Retiring Reminders (manual, me; no longer waits for ML-04):** once my reminders can be moved (#495), phone capture (#39) works and Notes is retired (#355), I export Reminders once, MILES moves them, and I stop using it (#51).
9. **After the final Reminders catch-up (#51):** ML-51 Security audit (#494), on the laptop.

Several `/autoship` sessions can run at once in the same checkout: each issue gets its own branch and worktree, and the merge guard keeps a separate stage marker per session.

## Parked ideas (welcome later, not scheduled)

I'm open to these long term. They aren't in any epic yet. Each becomes an issue only when I ask for it (principle 8).

- **Bank and brokerage integrations:** automatic portfolio and contribution tracking for financial goals (ML-10).
- **Health-app integrations:** e.g. body weight and exercise data feeding goals and the training rotation.
- **Financial analysis and advice:** MILES commenting on investing progress and options.
- **Goal-driven scheduling:** the daily plan and day scheduler allocating time towards goals automatically.
- **Energy score and readiness:** a 1 to 5 rating each morning, then later a readiness score from heart data, building on Anchor, a model from an old project of mine. The score helps find my rest balance and never reorders my work. Wanted long term (2026-12-23). The rating waits for the focus timer's data (#121). The heart data needs a watch that records it overnight.
- **Orbit write-back:** self-assign and status changes from MILES (ML-19 is read-only).
- **OS-level enforcement:** blocking apps or sites, focus locks, etc. Added case by case.
- **Always-listening wake word** for MILES voice.
- **Phone activity detection** for productivity debt (after ML-14).
- **Structured history import** (the export is archived privately).
- **One-key show/hide:** a single key press, from anywhere in Windows, brings MILES up instantly, and the same key hides it again. Wanted, for later (2026-12-14). To feel instant, MILES has to keep running in the background, so the key hides the window instead of quitting; that probably means starting with Windows too. Needs the desktop window (#27), and is best done after ML-35 (#73), which builds the first system-wide hotkey (push-to-talk). Which key is still to be chosen.
- **Pocket voice recorder:** a small device I carry for when I don't have my phone or laptop, or don't want to use my phone. Wanted, as a fun project for much later (2026-12-14), because it's only useful once most of the software is built. Only a physical device like this, separate from my phone and laptop, could ever replace my paper journal, so it would have to cause as little focus shift as paper does.
  - **V1, capture only:** push-to-talk. It saves audio clips, then sends them to MILES over home Wi-Fi to be transcribed into the inbox. Needs voice transcription (ML-35), the task inbox (ML-05) and ideally always-on hosting (ML-15). Possible cheap trial first: carry an ordinary USB voice recorder for a couple of weeks, to see whether I'd use it.
  - **V2, MILES answers back:** research only once V1 has proved useful. Main questions: whether MILES runs on the device or the device talks to MILES on the always-on box, how it connects away from home without my phone, and battery life, size and cost.
- **Knowledge base with a graph view:** my complete knowledge base in one place, shown as a graph. Wanted, for later (2026-12-14). It's in OneNote today, mostly PDFs and typed text.
  - **Purpose:** above all, spotting connections between topics. Also finding forgotten notes, navigating, and looking good.
  - **Needs:** notes as Markdown, with images and diagrams supported; scales to thousands of pages; MILES establishes the links between notes. Ideally the graph also covers MILES's own data (goals, systems, tasks, journal), and MILES can answer questions from the notes.
  - **OneNote:** I'd leave it completely if the replacement is good enough. I don't need pen input, phone access or sharing.
  - **Still to decide:** the platform. Current lean, not a decision: a private folder of Markdown files that Obsidian opens and MILES reads, versus a graph built into MILES. Also whether I approve MILES's links, how PDFs are converted, and how linking thousands of pages stays within the API budget.
  - **Possible cheap trial first:** convert one notebook, link it and open it in Obsidian, to see whether the graph shows useful connections.

## Out of scope

- Multi-user, sharing, or productising the app.
- Ongoing sync with Apple Notes, Apple Reminders or Structured (they're migrated once, then retired).
- Any feature not explicitly requested (see principle 8).

## Decisions log

- 2026-12-05: Orbit replaced by GitHub Issues. ML-00 is complete.
- 2026-12-05: Desktop first, iPhone later.
- 2026-12-05: Stack to be proposed and approved before any build (cost-conscious).
- 2026-12-05: No Mac; iPhone only. Apple data is extracted once via Claude in Chrome (iCloud.com) or manual export, whichever is easier.
- 2026-12-05: No ongoing sync with old tools. After migration, this app is the single source of truth. (This replaces the earlier "integrate first" approach and the native-replacements epic.)
- 2026-12-05: Structured (day-planner app) is the current day-scheduling system, and ML-08 replaces it.
- 2026-12-05: System and rule definitions are private.
- 2026-12-05: MILES voice MVP is push-to-talk on a keybind.
- 2026-12-05: No server yet. Keep the app portable so it can move to an always-on box later.
- 2026-12-05: Calendars: Google Calendar for ARRO work, iCloud for personal.
- 2026-12-05: Notes are extracted with an iPhone Shortcut (Find Notes, then save each note as .txt to iCloud Drive) into the gitignored `private/notes/` folder.
- 2026-12-05: Calendar starts read-only, pulling from Google and iCloud at least daily.
- 2026-12-05: Work and personal workspaces must be fully separated (tasks only, for now).
- 2026-12-05: The system and its built-in AI are named MILES (Master Integration Lifestyle & Execution System).
- 2026-12-05: Stack approved: Python/FastAPI/SQLite + React/TS in a pywebview window, Claude API for MILES, local faster-whisper for voice.
- 2026-12-05: Each epic is a GitHub issue (#2–#16), launched with `/autoship`. Phase 0 is tracked in #1 and runs manually.
- 2026-12-05: Claude does the Phase 0 scoring after reading the notes. I provide more info when asked.
- 2026-12-05: Phase 0 complete (#1 closed).
- 2026-12-05: One time system is active at a time (currently Black Stone). It's kept as a single merged document, so there's no inheritance.
- 2026-12-05: Punishment via productivity debt is in use and in scope for ML-11.
- 2026-12-05: Order rebalanced for early value. Added ML-16 MILES v0 (#17) and ML-17 Daily plan agent (#18). ML-13 becomes MILES v1.
- 2026-12-05: MILES v0 and the daily plan agent are **advisory**: they reason over rules text until the engine covers each area. This is an approved, temporary exception to principle 1.
- 2026-12-05: This planning session is the only planning and issues agent. Other sessions only execute issues.
- 2026-12-05: ARRO has its own large sub-system, with tasks in a partner app. An integration epic will follow once it's introduced.

- 2026-12-05: MILES can start a question (voice plus text) whenever it's unsure, and I can reply by voice or text. Text must always work, for quiet places.
- 2026-12-05: Deadlines are hard (can't be actioned after the due date) or soft. MILES classifies them and I can override. The stored type is then used deterministically.
- 2026-12-05: Extraction sources decided. Import Notes, Reminders (iPhone Shortcut; text files, see 2026-12-12) and the latest semester of the course-checklist sheet. The Structured history is archived privately but not imported.
- 2026-12-05: The course checklist becomes **checklist templates** in Tasks (ML-05), generated per class. Gear 4's "behind on checklist" trigger is computed from them.
- 2026-12-05: About 1 year of uni remains. MILES must be life-stage agnostic (principle 10). The post-uni transition is tracked in #37 (manual): draft, trial and cut over to a work-life active system before uni ends.
- 2026-12-05: ARRO's tasking lives in Orbit, which is ARRO's team app and separate from this repo's dev pipeline. MILES reads it live and read-only (the second exception to "no ongoing sync", after the calendar). My ARRO work order is private (`private/systems/arro-work-system.md`). Tracked in ML-19 (#38).
- 2026-12-05: OS-level hard enforcement (blocking apps or sites, etc.) is decided case by case as needs come up. There's no blanket enforcement epic.
- 2026-12-05: Goals source is `private/goals.txt` (private). ML-10 is scoped from it. Progress is logged manually; no bank or health integrations.
- 2026-12-05: Phone gap: phone capture goes through an iCloud Drive file-drop bridge (ML-20). The iPhone app (ML-14) stays a PWA first. It needs MILES reachable from the phone (ML-15 always-on hosting, or a private network such as a free personal VPN mesh while the PC is on). That choice is made when ML-14 is re-scoped.
- 2026-12-05: Backups (ML-21) are required before real data is migrated.
- 2026-12-05: Dated milestones M1–M6 added, with success measures reviewed at each milestone.
- 2026-12-05: Claude API budget cap: NZ$30/month to start, enforced in-app (#17).
- 2026-12-05: This session stays at high-level planning, direction and issue prep. Implementation detail goes in the issues and to executors.
- 2026-12-05: Debt is logged manually first. Auto-detection comes later (ML-18). The daily plan clears debt automatically.
- 2026-12-07: Rule enforceability pass done. Every rule is classed as enforce (deterministic), check-in (honour system) or reference/retired, in a private rule register. Outdated global rules are retired, and the newer active system wins on conflicts. Small scope additions were made to #7 (cumulative/sticky modes, manual mode flags, unavailable days) and #18 (making up time).
- 2026-12-07: My day times recently shifted by about 1h, so older notes may show stale times. The planning session flags clashes for me to check rather than fixing them silently.

- 2026-12-11: Feature proposals decided. Evening review (ML-24, #43), morning briefing (ML-25, #44), sick mode (ML-26, #45) and purchase permission (ML-27, #46) are issued. Focus mode and the milestone dashboard are parked.
- 2026-12-11: AI safety pass. #17, #9 and #38 now require: outside text (calendar, Orbit, imported notes) is data, never instructions; confirmation thresholds and an audit log for tool writes; no prompt text in logs; API key and tokens redacted.
- 2026-12-11: The Reminders planning export leaves out completed reminders (about 10k of them). Frequency comes from the repeat settings on open reminders.
- 2026-12-12: Open-Meteo approved as the weather service for ML-25 (#44). Only city-level coordinates are sent, and they're kept in private config.
- 2026-12-12: Task model settled from the Reminders export. Each task or subtask is one unit task, parents are categories, and skips count in unit tasks. The work waterfall goes back to the top each day, and blocked tasks are passed for free. Scope added to #6 and #7.
- 2026-12-12: The Reminders export is one text file per reminder, not a CSV (#4 updated). It has no repeat settings, so I confirm those by hand.
- 2026-12-13: Efficiency of manual steps added as a system-wide non-functional requirement (principle 11, and hard rule 7 in `CLAUDE.md`). It applies to every epic with a user-facing step.
- 2026-12-13: #3, #4 and #5 no longer wait for all of ML-01, only for the tasks they use: #21 for #4, and #24 and #30 for #3 and #5. ML-21 (#40) still waits for the whole epic.
- 2026-12-13: ML-22 (#41) and ML-23 (#42) placed in M4. My real systems migrate in M3, so the designer will have them to learn from.
- 2026-12-13: Ladder and skip rules settled. Skips last until used or the day ends, and a step can restart the ladder with a larger step size for the rest of the day. #7 updated.
- 2026-12-13: The UI stays a GUI, not a CLI, and is keyboard-first. Command palette and shared shortcuts issued as ML-28 (#49, M2). ML-05 (#6) now depends on it.
- 2026-12-13: Final Notes & Reminders catch-up added as a manual step (#51, M3), because I keep editing both during the handover. It's a single catch-up, not a sync. #10 gains the catch-up import that supports it.
- 2026-12-14: The evening has no fixed routine; its shape depends on the current gear (#18). Habits are updated only in the evening review (#43), so the morning briefing (#44) has no check-in.
- 2026-12-14: Grocery automation (#14): MILES builds my shopping list and a browser agent (Claude in Chrome, my idea) adds the items to the online cart. It never places the order or pays; I take it from there. If the site blocks the agent, MILES just gives me the list.
- 2026-12-14: Clothes are picked the night before, from tomorrow's forecast. The clothes pick and weather service moved from #44 to #43, and #44 now depends on #43. I plan tomorrow and update the gear every night, at every gear.
- 2026-12-14: UI look chosen: dark charcoal, racing green with a pale green highlight, JetBrains Mono for navigation, buttons and the command line, Michroma for headings and big numbers, Geist for other text, rounded cards, sections along the top and a command line at the bottom (the last in ML-28). Built into the app shell (#29, PR #52), with the rules in `docs/design.md`. Appearance matters enough to me to justify extra work. I approved a Home mockup with a circular timer, stat tiles and thin outlined buttons as a first draft; small refinements may follow.
- 2026-12-14: Brainstorm. Issued: activity history (ML-30, #68), learned profile (ML-31, #69), "Now" card and gap filling (ML-32, #70) and personal CRM (ML-33, #71, friends and family only). MILES may learn from everything inside it, but it only suggests changes. "What if" questions were dropped, and so was a separate weekly review: a single insight in the evening review replaces it.
- 2026-12-14: Each recurring task gets an overdue setting: must do, skip to next, or low gears only. Overdue must-do tasks go to the top of Deadlines but never raise the gear (#6, #7).
- 2026-12-14: Tasks split into a core (ML-05, #6) and extras (ML-34, #72), so the core can start right after #24 and #30 and stop holding up about ten other issues. Dependencies that only worked through #6 are now listed directly (#7, #9, #10, #38).
- 2026-12-14: MILES v0 split into a chat core (ML-16, #17) and voice and calendar (ML-35, #73), so I can type to MILES right after #24 and #30. M1 still needs both.
- 2026-12-14: My biggest annoyance is how long my systems take to run and maintain. Added principle 12 (worth its upkeep) and a weekly measure of time spent on my systems, with a limit that signals but never enforces. My systems get a keep, simplify or drop pass before migration (#10).
- 2026-12-14: Keep, simplify or drop pass done. Recurring tasks are combined and duplicates removed; my systems aren't simplified, and a few unused ones are dropped. Details are private.
- 2026-12-14: Quiet email check issued (ML-36, #84): MILES checks my ARRO and personal inboxes so I don't have to, and stays silent unless something needs me. Reading them, read-only, is another approved exception to "no ongoing sync".
- 2026-12-14: The evening review (#43) is redesigned to take under five minutes on top of the journal. MILES fills in the rest and I approve it once. My work journal, which holds only tasks, stays on paper, because it lets me capture something without picking up a screen and losing focus: MILES reads photos of it (ML-37, #85) and never replaces it, unless one day with a physical device of its own. Life admin stays a real block of work, and the "Now" card (#70) feeds me its jobs one at a time.
- 2026-12-14: Life admin overruns because my time estimates are off, and doing a task on the spot is easier than filing it. So MILES suggests a length and a place for every new task, filed with one key (#72), learns from how long things really take, offers to file a task that runs over, and keeps time back for messages and emails (#70).
- 2026-12-16: The #1 goal is written down at the top of this plan: make me more productive over the long term, by enforcing my systems, continually developing them, getting rid of bad habits and cutting upkeep. Saving time on my systems is only one part of it. Rest is kept to the least that sustains productivity over the long term, and MILES helps me find and hold that balance.
- 2026-12-17: Rest has a lower limit on sleep now: a cap on short nights in a row (details private), which gear 7 overrides. Long stretches in gear 3 and up get no cap, because months of them didn't burn me out; the burnout list and the productive-hours trend handle it. No Garmin data: the limit starts from my experience and is tuned later from MILES's own data.
- 2026-12-17: Focus mode taken out of the parked ideas, because nothing measured my real productive hours. Issued as the focus timer (ML-38, #121, M2), which makes productive hours per week the main success measure, and the "losing focus" button (ML-39, #122, M3).
- 2026-12-17: Bad habits started (details private). Short-form video is blocked outside MILES with free tools. In-person chats during work count as debt past a buffer, so the timer (#121) has two kinds of pause, and #122 turns off-task time into debt.
- 2026-12-17: I tweak my systems at least twice a week, from ideas noted in my journal or reminders, and each edit takes 5–15 minutes in Apple Notes. After the final catch-up (#51), my system documents in MILES are the one place my systems live, and I change them by request (ML-40, #146). This is the early version of "keep developing my systems": MILES applies my ideas first, and suggests its own later (#9, #69). Editing structured definitions after migration (#10) gets scoped when #10 lands.
- 2026-12-17: Epics checked against the #1 goal. Personal CRM (ML-33, #71) and purchase permission (ML-27, #46) moved to Later: they don't add productive time. Grocery shopping is no longer the first automation (#14). Instead, the planning session ranks every sub-system as an automation candidate, and the top one goes first.
- 2026-12-18: Automation (#14) waits for data. A first ranking showed that my big time costs already have their own issues, and the rest can only be guessed at. MILES will record how long I spend on each sub-system, and the first process is chosen from that.
- 2026-12-18: A task waiting on an AI job counts as blocked, so moving on costs no skip (#6, #7). I work on several things at once and use short waits to switch.
- 2026-12-18: The "Now" card (#70) also lists the tasks I'm waiting on, longest wait first, with one key to jump back.
- 2026-12-18: Calendar events marked "free" are shown, but MILES plans over them (#5, #18).
- 2026-12-18: Days roll over at midnight.
- 2026-12-18: ML-02 (#3) stays in M1 and carries on, because it's well under way.
- 2026-12-18: The AI model isn't settled. Other providers, open-source and local models get a proper comparison before I commit. Claude stays in use while the chat is built, because only one file talks to it.
- 2026-12-18: One error format across MILES, `{detail, code, errors?}`, as built in PR #149 (#109).
- 2026-12-19: The focus timer (#121) is brought forward, with activity history (#68) and the command palette (#49) before it. It gains a pre-session checklist of things to get ready before a work block (my idea).
- 2026-12-19: A recurring task must have a due date. MILES refuses to save one without it and never fills one in (#185, #203).
- 2026-12-19: The calendar shows time-ordered lists, not an hour grid (#173).
- 2026-12-19: Claude costs are converted at NZ$1.90 per US$1 (#92). No hard stop at the NZ$30 cap; I watch the spend myself.
- 2026-12-19: The calendar packages are approved, including two under the LGPL (#156).
- 2026-12-19: Build order: chat (#17), then calendar (#5), with tasks (#6) later.
- 2026-12-19: The chat is one endless conversation. Each message sends only a limited amount of recent chat, so its cost doesn't grow with the length of the conversation.
- 2026-12-19: MILES copies its database before an upgrade changes it (#218), and this lands before my first real tasks (#198). Encrypted backups stay in #40.
- 2026-12-19: A late night no longer moves my wake-up time (#18).
- 2026-12-19: The chat looks up older messages with a local search (ML-41, #219), instead of writing daily summaries.
- 2026-12-19: Creating new systems is most of what I want MILES for, so a small version comes straight after the chat (ML-42, #220). It writes system documents, so it doesn't wait for the framework (#3). The full designer (#41) stays in M4 and adds structured systems. New build order: chat (#17), #220, activity history (#68), command palette (#49), focus timer (#121), calendar (#5), then the rest. Actioning saved reels automatically was raised and left out for now.
- 2026-12-19: My general rules are now part of the active system document, so the chat can use them.
- 2026-12-19: Helping me reach my goals is a stated objective of MILES. The goals are in `private/goals.txt`, and ML-10 (#12) brings them in.
- 2026-12-22: MILES has no login for now. It only answers requests made to this computer's own address (#86), which is enough until the phone app.
- 2026-12-22: Claude credit reloads automatically, up to a monthly spend limit in the Claude Console. The limit is a backstop above the NZ$30 cap. There is still no hard stop inside MILES.
- 2026-12-22: The database copy (#218) lands before MILES stores chats or activity history, and is enough until the encrypted backups (#40).
- 2026-12-22: In MILES's questions, a typed number always means the choice's position. Choices are shown as `[1] 2 blocks` to make that clear (#107).
- 2026-12-22: The command palette (#49) isn't brought forward to run alongside the chat. The build order stays as it is.
- 2026-12-22: Habit check-ins run every evening, at every gear (#43). The first email check doesn't look back (#84). Push-to-talk uses the laptop's Copilot key, if holding it can be detected (#73).
- 2026-12-22: Only the systems and learning lists come out of OneNote for now. Whether to replace OneNote is decided later.
- 2026-12-22: The AI model comparison is Claude Haiku against models from other companies, open-weight models and local models. (This corrects an earlier note from the same day that limited it to Claude's own models.) The hosted models are reached through one OpenRouter account, for the comparison only.
- 2026-12-23: Merge conflicts that are only in docs never block a build, and all manual tests go in one folder, `docs/manual-tests/`, one file per feature. The change is made in Conductor first.
- 2026-12-23: The first chat screen (#104) merges as a proposal, and I adjust the look after using it.
- 2026-12-23: The systems framework (#3) stays in M1.
- 2026-12-23: MILES reads Orbit with its own code and a read-only token, not through the AI. Claude only sees a few short lines, and only when a question needs them. A small version comes straight after #220 (ML-43, #260), and #38 builds on it.
- 2026-12-23: No MILES-only settings are added to Orbit, because it's a shared team tool.
- 2026-12-23: The chat gets a learning mode with layered follow-ups and spaced review (ML-44, #261).
- 2026-12-23: MILES splits a big task into smaller ones only when I ask (#72).
- 2026-12-23: A 1 to 5 morning energy score is wanted long term, and so is a readiness score from heart data. Neither is in an epic yet. This softens the 2026-12-17 note on Garmin data, which still holds for now.
- 2026-12-23: A Claude key that looks wrong gets its own message, MILES keeps 3 copies of its database from before upgrades, and it only replies in the chat, apart from its own questions, until voice is built (#73).
- 2026-12-23: Every deadline moves the gear, soft ones and Orbit due dates included. An overdue soft deadline counts as more urgent than an upcoming one (#7).
- 2026-12-23: Anchor is rebuilt from scratch when its time comes, on a stronger, longer-term base, instead of reusing the old project's code.
- 2026-12-23: When a deadline passes, MILES asks once in the evening review: finish it, re-date it or drop it (#43).
- 2026-12-23: MILES doesn't show what would get me to a lower gear. I like being surprised when I drop one. When it happens, a short animation and a line from MILES mark it (#7).
- 2026-12-23: Learning mode (#261) keeps a short summary and the open questions. It starts without web search, which may come sooner if I miss it.
- 2026-12-23: A repeating Orbit ticket counts towards the gear earlier the less often it repeats. Doing it, or moving it to its next date, stops it counting until its next turn (#7, #38).
- 2026-12-23: Planned features stay at least a week ahead of what's being built. Picking AI models is a build task, not a planning one (#269).
- 2026-12-24: Encrypted backups go to a folder in my OneDrive, and I keep the passphrase in my password manager (#40).
- 2026-12-24: MILES starts with Windows, and opens from the taskbar with one click and no terminal (#280).
- 2026-12-24: Focus timer: an off-task pause restarts the 15 minutes before the next break, and a needs pause doesn't. Fixing a forgotten run keeps 0 minutes unless I enter more. The weekly average leaves today out (#316).
- 2026-12-24: A forgotten timer is flagged after 4 hours, the longest I normally work without a break (#321).
- 2026-12-24: Learning mode (ML-44, #261) is built after the focus timer (#121).
- 2026-12-24: The systems and learning lists copied from OneNote are imported once, the same way as Notes and Reminders, with a fresh copy just before (#10).
- 2026-12-24: Workspaces (ML-06, #8) is dropped, which replaces the 2026-12-05 decision to separate work and personal fully. ARRO tasks get an `arro` tag, because the plan, priorities and "Now" card need to see everything together.
- 2026-12-24: Planning keeps at least 5 days of work that isn't stuck ready to build, and at most 14 days, or 6 weeks including features not yet split. Over the maximum, new feature planning pauses. This replaces the 7-day minimum of 2026-12-23.
- 2026-12-26: Notes and Reminders are exported on the same day, because some reminders hold system changes that haven't been made yet, but they're retired at different times. Notes goes first (#355), after #146 and backups (#40). Reminders goes once tasks and phone capture exist (#51). One note I read only on my phone stays in Notes until MILES works on the phone.
- 2026-12-26: The focus timer flags a run after 4 hours, as decided on 2026-12-24, and warns me at 3 h 30 min (#294). This replaces the 3 hours and 2 h 30 min in #341.
- 2026-12-27: The dev pipeline never merges an outside contributor's PR by itself, but I can review and merge one (#357). A pipeline sync mustn't overwrite the trusted accounts protection (#356, #347).
- 2026-12-27: Once the iCloud code merges (#169), I create the Apple app-specific password, so MILES shows my real personal calendar.
- 2026-12-28: MILES avoids manual input wherever it can. It pulls the data in, or fills in a guess that I confirm or correct (hard rule 7, PR #413).
- 2026-12-28: MILES pulls my own runs from Garmin, read-only (ML-50, #411). This is another approved exception to "no ongoing sync", and replaces the 2026-12-17 decision to skip Garmin data, for runs only. The running programme that uses them is ML-49 (#408).
- 2026-12-28: MILES pulls my runs from Garmin's official Personal API, read-only, as a second pull beside the calendar (ML-50, #411). This replaces "No Garmin data" of 2026-12-17, and the 2026-12-23 note that it still holds, for runs only. Sleep and other health data stay out.
- 2026-12-28: Regular sessions that depend on the gear are worked out by MILES, not remembered by me (ML-48, #403).
- 2026-12-28: iCloud works, so MILES shows my real personal calendar. Google sign-in stays on hold.
- 2026-12-31: Home gets a useful first version now, from what already works: the timer ring, the hours and today's calendar (#440). The Hours page folds into it. The connection status shows only when something is wrong, and backups never show on Home, only as a strip when one fails (#374, #375). The "Now" card (#70) takes the main place later.
- 2026-12-31: Marking days off is removed, because I never used it, so a holiday lowers that week's average. Zero-hour days aren't skipped automatically, because that would hide days I write off. The pre-session checklist can no longer be reordered (#439).
- 2026-12-31: No screens for editing systems by hand. I much prefer talking to an agent to design a system (#220, #146, #41). The Systems page leaves the navigation until there is a read-only view worth opening (#41). The rule definitions behind it are still built, because the rules engine (#7) needs them. Four screen-only tasks (#119, #129, #132, #140) and PR #404 were closed, and eight more lost their screen half.
- 2027-01-02: Voice (#73) is built ahead of Garmin runs (#411), because M1 is due on 2027-01-31. Orbit tickets in the chat (#260) stay in M1: I expect the token in January.
- 2027-01-02: The calendar's week view gets seven boxed columns with today filled in (#394). Next run (#408) shares one section with the run list (#465).
- 2027-01-02: Voice uses Windows' built-in voice, microphone and notifications to start with. I change it after using it. The talk key is a toggle, one press to start and one to stop, not a hold, on the Copilot key. The speech engine is faster-whisper without its silence filter, which has no Python 3.15 version yet (#489).
- 2027-01-02: Gear-based sessions (#403) use the iCloud calendar that already works, and no longer wait for the rest of the calendar epic (#5).
- 2027-01-02: Getting off Notes and Reminders comes first, so that my systems run on as few apps as possible. Backups (#40), system changes (#146) and the tasks work that Reminders needs are built before voice. Moving the reminders is its own issue (#495), and #51 no longer waits for the rules engine, the framework or the migration epic (#10).
- 2027-01-02: After Reminders, the daily plan agent (#18) comes next, ahead of Garmin runs, so that I can drop Structured. Voice can come later.
- 2027-01-02: Issues wait only for the tasks they use, not for whole epics. Changed: #18, #43, #51, #72, #84, #355, #403 and #495. Voice is no longer a dependency of #43, #72 or #84. The debt ledger (#131) is built straight after the waterfall (#120). The issues' `Depends on:` lines are the current truth, and the "Depends on" column above is only a guide.
- 2027-01-02: I rely on no phone alerts from Reminders, so retiring it needs none.
- 2027-01-02: MILES may store a short one-way mark of the Garmin key, to notice when I replace it (#462).
- 2027-01-02: The milestone review dashboard is dropped, because Home shows my hours and the monthly review covers the rest. Blocking apps and the knowledge base stay parked.
- 2027-01-03: When a built PR only needs a clash with newer code fixed, or its database migration re-pointed, it is sent back without asking me. It still gets a new review and its tests, and high-rated PRs still need my approval.
- 2027-01-03: The bigger parking feature (#436) waits until the parking trial ends on 2027-01-10. Until then, MILES reads and adds to the parking journal through the chat (#512).
- 2027-01-03: Adding and correcting hours by hand (#509) is the next database change to merge, so that missing hours don't skew the trial.

## Open questions

- **Which AI models MILES uses** (planning backlog, item 13).
- Google Calendar sign-in (#170) is on hold at my request. iCloud has worked since 2026-12-28.
