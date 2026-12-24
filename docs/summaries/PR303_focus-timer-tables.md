# PR #303: database tables for the focus timer

Issue #286, task T1 of epic #121. Plan: `plan/issue-286-timer-tables.md`.

## 1. Criticality
Criticality: med

- Technical risk: med. This adds four new, empty tables and changes no existing table or row. It does touch the shared list of tables and the startup migration, so a faulty revision could stop MILES from starting. Reverting the PR before the timer is in use would put that right, because no real data is in the tables yet. A database already upgraded must first be stepped down one revision (§4.3).
- Design decisions: low. Nothing the owner can see or do changes (§3).
- Considered higher: high, because the tables will later hold the owner's real work history in a format that is costly to change. It doesn't apply yet: no code writes to them, so they hold no real data.
- Criteria resting only on testing-table rows: none

## 2. What was built

### 2.1 Storage for the timer
The focus timer needs somewhere to remember work before its service, API and screens can be built. This PR adds only that storage, in `src/miles/db/timer.py`, with one migration (`5a33d614a692`). Later tasks of the epic use it.

- **Work blocks** (`work_run`): when a block started, when it ended, and whether it was stopped normally or its end was fixed afterwards. A block with no end is the one running now.
- **Pauses** (`work_pause`): each break inside a block, marked as a need or as off task. On-task time isn't stored, so it can't disagree with the times it comes from.
- **Days off** (`day_off`): calendar days marked as not working days, each at most once.
- **Checklist items** (`presession_item`): the lines shown before a block starts, and their order.

### 2.2 Rules the database enforces
A bug in later code, or two requests at the same moment, could otherwise leave two timers running and count hours twice. The database itself therefore refuses a second running block and a second unfinished pause in the same block. It also refuses an end before a start, an end time without how it ended (or the reverse), unknown kinds, and bad checklist text. A deleted row's id is never given to a new row.

### 2.3 Compared with the plan
Built as planned, with no divergence. Approved in the first review round.

## 3. Design decisions
None that the owner experiences: nothing reads or writes these tables yet. The structure comes from the epic's scope, §3.2. The planner's assumptions only fill in details; they are in §4.1.

## 4. Technical notes

### 4.1 Assumptions
- ASSUMED: `end_kind` and `kind` also get a named allowed-values check, so a misspelt kind is refused, not silently miscounted.
- ASSUMED: item text is stored already trimmed (spaces, tabs, line breaks) and is 1 to 200 characters.
- ASSUMED: plain indexes on `work_run.started_at` and `work_pause.run_id`, so that the state and hours reads of NFR 9 touch few rows.
- ASSUMED: `position` has no unique or range check, because a unique one would get in the way of reordering.

### 4.2 The "one running block" rule can be lost in a later migration
SQLite treats every empty value as different, so a unique rule on the end time alone would not stop two running blocks. The rule (`uq_work_run_open`) is on the expression "has no end" instead. Alembic can't compare such an index, so `alembic check` skips it with two warnings, and a later migration that rebuilds `work_run` would drop it. The owner could then end up with two timers running. `docs/conventions/backend.md` says to create it again, and the tests fail if it is missing.

### 4.3 Reverting
After a revert, a database already at `5a33d614a692` names a revision the code no longer has, and MILES won't start on it. Run `npm run alembic -- downgrade -1` before reverting. That deletes the four tables, which costs nothing while they are unused.

### 4.4 Text trimming covers ASCII blanks only
The database doesn't recognise other blanks, such as a no-break space, so an item that looks empty could be stored. The checklist service (T7) must trim the text first. This is recorded in `docs/conventions/backend.md`.

### 4.5 PR #217
If this merges first, PR #217 must be changed to follow `5a33d614a692`. Otherwise MILES has two newest revisions and won't start. `docs/TODO.md` says so.

## 5. Check before merging
- Whether PR #217, or another PR with a migration, merged first. If so, this revision must follow the newest one.
- The existing rows in `docs/TESTING_AND_EVALUATION.md` that name the newest revision or list the tables were edited by hand and not re-run. The automated tests check the same table list.

## 6. Docs updated
- `docs/manual-tests/focus-timer-tables.md`: new page with the rows of §7 and their setup.
- `docs/TESTING_AND_EVALUATION.md`: new table lists and revision id (Execute); a note that the `alembic check` warnings are expected.
- `docs/conventions/backend.md`: the focus timer tables and the open-row pattern (Execute); the trimming limit and the free `position`.
- `docs/architecture.md`: the four tables in the model registry (Execute).
- `docs/TODO.md`: the revision PR #217 must follow, and the id reuse decision (Execute).

## 7. Manual testing for this branch

Run the setup block in `docs/manual-tests/focus-timer-tables.md` once first. It also explains the short row commands.

| Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|
| A second open run is refused, and finished runs never block a new one | `. "$TEMP/miles-pr303/env.sh"; try "run '09:00','10:00','stopped'" "run '10:00','11:00','fixed'" "run '11:00',NULL,NULL" "run '12:00',NULL,NULL" "UPDATE work_run SET ended_at='12:00', end_kind='stopped' WHERE id=3" "run '13:00',NULL,NULL"` | `ok` three times, then `refused: UNIQUE constraint failed: index 'uq_work_run_open'`, then `ok` twice | cli | ✅ auto: ok x3, refused uq_work_run_open, ok x2 |
| A second open pause in the same run is refused, and finished pauses never block a new one | `. "$TEMP/miles-pr303/env.sh"; try "run '09:00',NULL,NULL" "pause 1,'needs','09:10','09:15'" "pause 1,'off_task','09:20',NULL" "pause 1,'needs','09:30',NULL"` | `ok` three times, then `refused: UNIQUE constraint failed: work_pause.run_id` | cli | ✅ auto: ok x3, refused UNIQUE work_pause.run_id |
| A run's end time and how it ended are set together | `. "$TEMP/miles-pr303/env.sh"; try "run '09:00','10:00',NULL" "run '09:00',NULL,'stopped'"` | `refused: CHECK constraint failed: ck_work_run_end_together` twice | cli | ✅ auto: refused ck_work_run_end_together twice |
| A run can't end before it starts, but may end at the same moment | `. "$TEMP/miles-pr303/env.sh"; try "run '09:00','08:59','stopped'" "run '09:00','09:00','stopped'"` | `refused: CHECK constraint failed: ck_work_run_end_after_start`, then `ok` | cli | ✅ auto: refused ck_work_run_end_after_start, then ok |
| Unknown kinds, and a pause that ends before it starts or has no run, are refused | `. "$TEMP/miles-pr303/env.sh"; try "run '09:00','10:00','other'" "run '09:00',NULL,NULL" "pause 1,'other','09:10',NULL" "pause 1,'needs','09:10','09:09'" "pause 99,'needs','09:10',NULL"` | In order: `refused: CHECK constraint failed: ck_work_run_end_kind_valid`; `ok`; `refused: CHECK constraint failed: ck_work_pause_kind_valid`; `refused: CHECK constraint failed: ck_work_pause_end_after_start`; `refused: FOREIGN KEY constraint failed` | cli | ✅ auto: end_kind_valid refused, ok, pause kind, pause end and FOREIGN KEY refused, in order |
| A day can be marked off only once | `. "$TEMP/miles-pr303/env.sh"; try "off '2031-04-07'" "off '2031-04-07'" "off '2031-04-08'"` | `ok`, then `refused: UNIQUE constraint failed: day_off.day`, then `ok` | cli | ✅ auto: ok, refused UNIQUE day_off.day, ok |
| Checklist text must be trimmed and 1 to 200 characters | `. "$TEMP/miles-pr303/env.sh"; try "item '',1" "item ' Fill the bottle',1" "item 'Fill the bottle'\|\|char(10),1" "item printf('%.201c','x'),1" "item printf('%.200c','x'),1" "item 'Fill the bottle',1"` | `refused: CHECK constraint failed: ck_presession_item_text_length` four times, then `ok` twice | cli | ✅ auto: refused ck_presession_item_text_length x4, then ok x2 |
| A deleted row's id isn't used again | `. "$TEMP/miles-pr303/env.sh"; try "off '2031-04-07'" "DELETE FROM day_off" "off '2031-04-08'" "SELECT id, day FROM day_off"` | `ok` three times, then `[(2, '2031-04-08')]` | cli | ✅ auto: ok x3, then [(2, '2031-04-08')] |
| The four tables can be removed and created again, and there is one newest revision | `. "$TEMP/miles-pr303/env.sh"; rm -rf "$W/t"; for c in heads "upgrade head" "downgrade -1" current "upgrade head" current; do npm run --silent alembic -- $c; done` | `5a33d614a692 (head)`, then `e21617475b99`, then `5a33d614a692 (head)` | cli | ✅ auto: heads 5a33d614a692, current e21617475b99 after downgrade, 5a33d614a692 after upgrade |

### Verification run
- Commit: c95a8aa · Date: 2026-12-24 · Result: PASS
- ✅ 9 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Ready to merge?
Yes, once Verify has passed and the first check in §5 is done. No further changes suggested.
