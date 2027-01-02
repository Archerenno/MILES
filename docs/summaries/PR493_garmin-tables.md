# PR #493: Garmin run, correction and pull state tables

Issue #454, task T5 of epic #411 (ML-50). Plan: `plan/issue-454-garmin-tables.md`. Approved in the first review round, at commit 99a0746, then by the thorough review at b3a0c7e, and again at f841894 after `main` was merged in (conflicts only in `docs/`).

## 1. Criticality
Criticality: med
Rated: 99a074621f34ae5edd1567a204b29c27fddbc861

- Technical risk: med. This is an additive migration: it creates three empty tables and touches no existing row. It does run by itself on the owner's real database at the next start, so a fault, or a second revision on the same parent, would stop MILES opening (§4.1, §4.2). Reverting the PR puts things right if the database is stepped back first; no existing data is lost either way.
- Design decisions: low. Nothing reads or writes the tables yet, so the owner experiences no change (§3).
- Considered higher: high for technical risk, because these tables will hold corrections that exist nowhere else. It doesn't apply yet: they hold no real data, and their format can still change freely until T6 and T7 write to them.
- Criteria resting only on testing-table rows: none

## 2. What was built

### 2.1 A place for what Garmin says
MILES will pull the owner's runs from Garmin, and needs to recognise a run it has already stored. `garmin_run` keeps one row per Garmin activity, found by Garmin's own id, with the start time, distance, times, speed, climb and heart rates as Garmin gave them, unrounded. The start is stored both as an instant and as the clock time where the run happened. When Garmin no longer has a run, the row can be marked as removed instead of being deleted.

### 2.2 A separate place for the owner's corrections
If a correction were written over Garmin's value, the next pull would erase it. `garmin_run_correction` therefore keeps the owner's values in their own table, at most one row per run, where an empty value means "use Garmin's". The database refuses impossible values, such as a distance of 0 or a heart rate over 300, and refuses to delete a run that has a correction.

### 2.3 One record of how pulls went
To show a status and to wait longer after failures, MILES has to remember its last attempt, last success, last error and next attempt across restarts. `garmin_pull_state` holds that in a single row; the database refuses a second one and any error outside the four listed. It also has places for the dates used to guess when the Garmin key expires and for a short one-way mark of the key. The key itself is never stored.

### 2.4 Compared with the plan
Built as planned, with no divergence in the product code. One extra test file, `tests/test_db_systems.py`, also pinned the table list and was updated.

## 3. Design decisions
None: no one using MILES can notice this change. Keeping corrections apart from Garmin's values was decided in the epic's scope (§3.4), and will first be felt when T6 and T7 use the tables.

## 4. Technical notes

### 4.1 The upgrade runs by itself
The next start on `main` upgrades the real database, after copying it. To undo the PR later, run `npm run alembic -- downgrade c67db60c36c0` with this code still in place, then revert. Without that step MILES refuses to start. Once runs are stored, the downgrade deletes them and the corrections.

### 4.2 Other open PRs add revisions
PRs #342, #406 and #438 also add one. Two revisions on the same parent mean MILES won't start, so whichever merges later must be pointed at the newest. `test_single_head_and_base` fails if this is missed on an up-to-date branch.

### 4.3 What the database doesn't check
It checks the form of a start time, not that it is real: `2031-99-99T99:99:99` is accepted. It sets no limits on Garmin's own values. If T6 and T7 don't check these, the owner could see a run with a nonsense date. This is recorded in `docs/TODO.md`.

### 4.4 Assumptions made by the planner
- ASSUMED: `garmin_run` and `garmin_run_correction` use `sqlite_autoincrement` and `garmin_pull_state` doesn't (because run ids will go in URLs and corrections can be deleted, while the state row's id must be able to be 1 again).
- ASSUMED: `key_expiry_seen` is a UTC instant (because §3.8 fills it from a token's `exp`).
- ASSUMED: `last_partial` and `failure_count` are not null, defaulting to false and 0 (because §3.4 gives neither a "no value" meaning).
- ASSUMED: The database checks only what §3.4 lists (because the issue says "exactly"). The reading and writing tasks validate the rest.

### 4.5 A fragile test
`test_revision_keeps_existing_rows_both_ways` finds its revision by the word "garmin" in the title and expects one match. A second Garmin revision makes it fail visibly. This is recorded in `docs/TODO.md`.

### 4.6 Checks
The reviewers report that CI passes for backend and frontend on 99a0746, b3a0c7e and f841894. `npm run check` fails in the cloud session only on two iCloud tests whose network access the session's proxy refuses; both also fail there on a clean `main`.

## 5. Anything the human should check
1. **Merge order (§4.2).** If #342, #406 or #438 merges first, this PR's `down_revision` must be re-pointed before it merges.
2. **Undoing it (§4.1).** Step the database back before reverting.

## 6. Docs updated
- `docs/manual-tests/garmin-tables.md` (new) and `docs/TESTING_AND_EVALUATION.md` §72: the rows in §7.
- `docs/TESTING_AND_EVALUATION.md`, existing rows: the new revision id, table lists, counts and downgrade steps, including the upgrade-copy rows (§37), which need a database one revision behind.
- `docs/manual-tests/focus-timer-tables.md`: the new revision id.
- `docs/conventions/backend.md`: the rules for using the Garmin tables.
- `docs/TODO.md`: the revision clash entry, how to undo this revision, and the follow-ups in §4.3 and §4.5.
- `docs/architecture.md`, "Model registry": already updated by the implementation.

## 7. Manual testing for this branch

Run the setup block in `docs/manual-tests/garmin-tables.md` first. It must print `ready`.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Upgrading adds only the three Garmin tables and changes no existing row, and the revision can be undone | `uv run python "$W/check.py" upgrade` | Six lines: `ok`, `[]`, `['garmin_pull_state', 'garmin_run', 'garmin_run_correction']`, `[(1, '2031-03-04', '2031-01-01 00:00:00')]`, `[]`, then `[(1, '2031-03-04', '2031-01-01 00:00:00')]` again | cli | pending |
| 2 | The largest 64-bit activity id is stored exactly. The same activity twice, and a start time in another form, are refused | `uv run python "$W/check.py" runs` | Four lines: `ok`, `[(9223372036854775807, 'integer')]`, `refused: UNIQUE constraint failed: garmin_run.activity_id`, `refused: CHECK constraint failed: ck_garmin_run_started_local_form` | cli | pending |
| 3 | A corrected value outside its limits is refused, but a climb of 0 and heart rates of 1 and 300 are accepted | `uv run python "$W/check.py" limits` | Eleven lines: `ok`, nine starting `refused: CHECK constraint failed: ck_garmin_run_correction_` and ending, in order, `distance_m_positive`, `duration_s_positive`, `pace_s_per_km_positive`, `elevation_gain_m_not_negative`, `average_hr_range` twice, `max_hr_range` twice and `started_local_form`, then `ok` | cli | pending |
| 4 | A run has at most one correction, and a run with a correction can't be deleted | `uv run python "$W/check.py" one` | Five lines: `ok` twice, `refused: UNIQUE constraint failed: garmin_run_correction.garmin_run_id`, `refused: FOREIGN KEY constraint failed`, `[(1, 5000.0, None)]` | cli | pending |
| 5 | The pull state holds one row and only the listed errors, and can be made again after it is deleted | `uv run python "$W/check.py" state` | Six lines: `refused: CHECK constraint failed: ck_garmin_pull_state_last_error_valid`, `ok`, `refused: CHECK constraint failed: ck_garmin_pull_state_single_row`, `ok` twice, `[(1, None)]` | cli | pending |
| 6 | Known limit: the database accepts a start time in the right form that isn't a real date | `uv run python "$W/check.py" loose` | One line: `ok` | cli | pending |

### Verification run
- Skipped (cloud session; the laptop runs Verify in `/autoship-land`)

## 8. Recommendation
Ready to merge, once the merge order in §5 item 1 has been checked. No further changes suggested.

## Cloud handoff
Issue: #454
PR: #493
Branch: feat/issue-454-garmin-tables
Base: main
Plan: plan/issue-454-garmin-tables.md
Reviewed: f841894ea8c55f71d8f9ca37088d3a1227d1bb70
Needs Verify: none
