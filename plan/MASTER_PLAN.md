# My Life — Master Plan

> Status: **DRAFT — scoping in progress.** Epics will be confirmed, cut or reshaped during scoping.

## Vision

A second brain: one platform that holds all of my personal systems (calendar, work priorities, day scheduling, goals and more over time). The platform understands the rules behind each system, enforces them strictly, and automates the processes that are well defined (e.g. grocery shopping). Once migration is done, everything goes through it. I talk to it like Jarvis, and it helps me improve my systems over time.

## Principles

1. **Rules are deterministic.** My rules are strict, and the platform must follow them exactly. Rules live in a structured, executable form. AI helps write, interpret and suggest rules, but it never replaces their deterministic execution.
2. **Automate by default.** Act autonomously and ask for direction only now and then. Constant supervision is a failure mode.
3. **Hard enforcement.** The platform holds me to my systems; it does not just remind me.
4. **Migrate once, then own everything.** Existing tools (Apple Notes, Apple Reminders, Structured) are migrated in a one-off move, with no ongoing sync. After that, this app is the only source of truth.
5. **Single user, local first.** Built only for me and hosted locally. No multi-user, auth-for-others or product generalisation.
6. **Public repo, private data.** The code is public. Personal data, system and rule definitions, and secrets are kept private (local and gitignored) and never committed.
7. **Cheap to run.** Prefer free or low-cost options. The stack is confirmed with me before any build starts.
8. **Build only what is stated.** Nothing goes into scope unless I've said it's needed. New systems are added incrementally as tasks.
9. **Migration is the unlock.** The app's value grows with how many of my systems have migrated into it, so migration is a priority, not an afterthought.

## Phase 0 — Systems discovery (before any build)

1. Read my master rules list in Apple Notes (via Claude in Chrome on iCloud.com, or a manual export), plus the sub-systems scattered across other notes.
2. Produce a private systems inventory: each system, its sub-systems, its rules and where it currently lives.
3. Score each system on hub-ness, frequency, enforcement gap and definability. Recommend which system to migrate and build first. I fill in gaps when asked.
4. Fold the results back into this plan: confirm, reshape or add epics.

All Phase 0 output stays private (gitignored).

## Epics

| ID | Epic | Summary | Status |
|----|------|---------|--------|
| ML-00 | Dev pipeline: Orbit → GitHub Issues | Move the `/ship` pipeline (skills, epics, tickets) from Orbit onto GitHub Issues. | Done |
| ML-01 | Core platform | Local-first desktop app shell, storage and shared data model. Personal data kept outside the public repo. | Proposed |
| ML-02 | Systems framework | A generic model for a "system" and its sub-systems: its rules (deterministic), the processes it runs and the data it owns. Adding a new system is a first-class flow. | Proposed |
| ML-03 | One-off data extraction | Get my data out of Apple Notes, Apple Reminders and Structured, whichever way is easiest (Claude in Chrome on iCloud.com, or manual export). No ongoing sync. | Proposed |
| ML-04 | System migration | Turn the extracted data into systems, rules, tasks and plans inside the app. Done one system at a time, in the order Phase 0 sets. | Proposed |
| ML-05 | Tasks | The tasks section, including tasks to add new sub-systems when I think of them. | Proposed |
| ML-06 | Workspaces | Fully separated Work (ARRO) and Personal workspaces. Initially applies to tasks only. | Proposed |
| ML-07 | Calendar | My calendar system: events, protected time and calendar rules, across Google Calendar (ARRO work) and iCloud (personal). Starts **read-only**, pulling events from both at least once a day. This is the one exception to "no ongoing sync". | Proposed |
| ML-08 | Day scheduling | Replaces Structured. Builds and adjusts each day's plan from the calendar, priorities, goals and my rules. | Proposed |
| ML-09 | Work priorities | Ranking and triage of work according to my priority system. | Proposed |
| ML-10 | Goals | Goals and how they connect to priorities and daily work. | Proposed |
| ML-11 | Rules & enforcement engine | Executes system rules deterministically. Enforces as hard as is technically possible: whatever can be enforced, will be. | Proposed |
| ML-12 | Automation engine | Runs well-defined processes end to end without me (example: grocery shopping). | Proposed |
| ML-13 | Jarvis interface | Voice and conversational interface over everything. It can act on my systems and suggest improvements to them. MVP: push-to-talk toggle on a keybind. Always-listening comes later, only if needed. | Proposed |
| ML-14 | iPhone app | Mobile access. Later phase. | Later |
| ML-15 | Always-on hosting | Move from the desktop to an always-on box so automation and enforcement keep running 24/7. | Later |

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
- 2026-12-05: Jarvis MVP is push-to-talk on a keybind.
- 2026-12-05: No server yet. Keep the app portable so it can move to an always-on box later.
- 2026-12-05: Calendars: Google Calendar for ARRO work, iCloud for personal.
- 2026-12-05: Notes are extracted with an iPhone Shortcut (Find Notes, then save each note as .txt to iCloud Drive) into the gitignored `private/notes/` folder.
- 2026-12-05: Calendar starts read-only, pulling from Google and iCloud at least daily.
- 2026-12-05: Work and personal workspaces must be fully separated (tasks only, for now).
- 2026-12-05: Claude does the Phase 0 scoring after reading the notes. I provide more info when asked.

## Open questions

- Project name (needed ASAP).
