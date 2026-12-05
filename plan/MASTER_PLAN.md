# MILES — Master Plan

**MILES** (Master Integration Lifestyle & Execution System) is the name of this system as a whole and of the AI built into it.

> Status: **DRAFT — scoping in progress.** Epics will be confirmed, cut or reshaped during scoping.

## Vision

A second brain: one platform that holds all of my personal systems (calendar, work priorities, day scheduling, goals and more over time). The platform understands the rules behind each system, enforces them strictly, and automates the processes that are well defined (e.g. grocery shopping). Once migration is done, everything goes through it. I talk to MILES conversationally, and it helps me improve my systems over time.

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

All Phase 0 output stays private (gitignored). Tracked in issue #1. It's **blocked** until my phone data (Apple Notes via iPhone Shortcut → iCloud Drive → `private/notes/`) is in place, and it runs as an interactive session, not through `/autoship`.

## Stack (approved 2026-12-05)

Python 3.15 (uv) + FastAPI + SQLite (SQLModel/Alembic) backend. React + TypeScript (Vite) UI, served by the backend and shown in a pywebview desktop window. MILES AI on the Claude API (Haiku by default, Sonnet when needed), with voice via local faster-whisper push-to-talk. The same API later serves the iPhone app (ML-14) and an always-on box (ML-15). The working rules for agents are in `CLAUDE.md`.

## Epics

Each epic has a GitHub issue that is written to be launched unattended with `/autoship <issue>`. The issue body holds the full scope (in/out of scope, done-when, dependencies).

| ID | Epic | Summary | Issue | Depends on | Status |
|----|------|---------|-------|------------|--------|
| ML-00 | Dev pipeline: Orbit → GitHub Issues | Move the `/ship` pipeline (skills, epics, tickets) from Orbit onto GitHub Issues. | n/a | none | Done |
| ML-01 | Core platform | Local-first desktop app shell, storage, shared data model, tests and CI. Personal data kept outside the public repo. | #2 | none | **Ready** |
| ML-02 | Systems framework | A generic model for a "system" and its sub-systems: its rules (deterministic), the processes it runs and the data it owns. Adding a new system is a first-class flow. | #3 | ML-01 | Issued |
| ML-03 | One-off data extraction | Get my data out of Apple Notes, Apple Reminders and Structured into a private staging format. Notes come via iPhone Shortcut. No ongoing sync. | #4 | ML-01 | Issued |
| ML-04 | System migration | Turn the extracted data into systems, rules, tasks and plans inside the app. Done one system at a time, in the order Phase 0 sets. | #10 | ML-02, 03, 05, 11, Phase 0 | Issued (needs Phase 0) |
| ML-05 | Tasks | The tasks section, including tasks to add new sub-systems when I think of them. | #6 | ML-01, 02 | Issued |
| ML-06 | Workspaces | Fully separated Work (ARRO) and Personal workspaces. Initially applies to tasks only. | #8 | ML-05 | Issued |
| ML-07 | Calendar | My calendar system across Google Calendar (ARRO work) and iCloud (personal). Starts **read-only**, pulling events from both at least once a day. This is the one exception to "no ongoing sync". Protected time and calendar rules follow once ML-11 exists. | #5 | ML-01 | Issued |
| ML-08 | Day scheduling | Replaces Structured. Builds and adjusts each day's plan from the calendar, priorities, goals and my rules. | #13 | ML-05, 07, 09, 10, 11, Phase 0 | Issued (needs Phase 0) |
| ML-09 | Work priorities | Ranking and triage of work according to my priority system. | #11 | ML-05, 06, 11, Phase 0 | Issued (needs Phase 0) |
| ML-10 | Goals | Goals and how they connect to priorities and daily work. | #12 | ML-05, Phase 0 | Issued (needs Phase 0) |
| ML-11 | Rules & enforcement engine | Executes system rules deterministically. Enforces as hard as is technically possible: whatever can be enforced, will be. Starts in-app; OS-level enforcement is a follow-up. | #7 | ML-02, 05 | Issued |
| ML-12 | Automation engine | Runs well-defined processes end to end without me (example: grocery shopping). | #14 | ML-02, 11, Phase 0 | Issued (needs Phase 0) |
| ML-13 | MILES interface | Voice and conversational interface over everything. It can act on my systems and suggest improvements to them. MVP: push-to-talk toggle on a keybind. Always-listening comes later, only if needed. | #9 | ML-02, 05, 11 | Issued |
| ML-14 | iPhone app | Mobile access. Later phase. | #15 | ML-15 | Later |
| ML-15 | Always-on hosting | Move from the desktop to an always-on box so automation and enforcement keep running 24/7. | #16 | core epics | Later |

## Launch order

`/autoship` doesn't enforce dependencies *between* epics, so I launch an epic only once everything it depends on has merged. When `/autoship` splits an epic, it closes the original issue and opens an `Epic: …` issue. "Merged" means that epic issue is closed.

1. **Now:** ML-01 (#2).
2. **After ML-01:** ML-02 (#3), ML-03 (#4) and ML-07 (#5). These can run in parallel.
3. **After ML-02:** ML-05 (#6).
4. **After ML-05:** ML-11 (#7) and ML-06 (#8).
5. **After ML-11:** ML-13 (#9).
6. **After Phase 0 (#1):** ML-04 (#10), ML-10 (#12) and ML-09 (#11), then ML-08 (#13) and ML-12 (#14).

Never run two `/autoship` sessions in the same local checkout at once: the merge guard reads one stage marker per checkout. Run parallel epics in cloud sessions or separate clones.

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

## Open questions

- None right now.
