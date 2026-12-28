# Plan: focus timer manual test page and final docs (#299)

## Source
- Issue #299 (T14 of epic #121).
- Scope `plan/epics/issue-121-focus-timer/scope.md`: §1 "How anyone can see it works", §2.8, §4 (NFR 10), §7, hazards 11 and 24.

## Acceptance criteria
1. A page in `docs/manual-tests/` walks through every point of the "How anyone can see it works" list against a temporary database: start with the checklist, both pauses, resume, the 15-minute mark, stop, a restart during a run, a flagged run and its fix, the hours, a day off, and every checklist edit, without the mouse.
2. It explains how to reach the 15-minute mark and the 4-hour flag (#321) with synthetic data, without waiting.
3. The steps were carried out once, and the PR says which passed. Small faults found are fixed here; larger ones are reported.
4. An API test covers the whole path with a patched clock: three runs and two pauses give the expected total, the average leaves out a day off, and each finished run has exactly one `work_run` entry. Skip any part that an earlier task's test already covers.
5. The README feature table, `docs/architecture.md`, `docs/conventions/` and `docs/TODO.md` match what was built. `docs/TODO.md` lists the owner's open questions from scope §7 that are still open.
6. `docs/design.md` describes the readout, days-off controls and editor only if the owner has approved their look. Otherwise `docs/TODO.md` says that approval is pending.
7. `npm run check` passes.

## Approach
- `docs/manual-tests/focus-timer.md`: one keyboard-only walk, served by `miles serve` from the built UI (one process, so a restart is one command). Time is skipped by moving the open run's stored instants back. It links the per-task pages for edge cases instead of repeating them.
- `tests/test_api_timer.py`: one test through the routes only (timer, days off, hours, activity). Single-run entries and row-built totals are already covered; the missing part is the chain across three runs.
- Docs: fill gaps only. README status, the two open scope §7 questions and the pending look in `docs/TODO.md`.

## Assumptions
- ASSUMED: this issue may edit the README, TODO and architecture docs during the build (because they are its deliverable, which overrides the execute skill's "no permanent docs" guardrail).
- ASSUMED: the existing `docs/design.md` entries marked "not yet confirmed by the owner" stay (because they are labelled as proposals, not an approved look, and earlier PRs added them on purpose; `docs/TODO.md` says approval is pending).
