# PR #405: edit, tag, complete and block a task (issue #183)

## 1. Criticality
Criticality: med
Raised from low by /autoship: some `ASSUMED:` choices (§3.3, §3.4) decide what is stored for a task, such as a cleared deadline type being saved as soft.
Rated: be1b5dbb7c726a509293232e03a7ab1a5098f5c9

- Technical risk: low. All the code is in one module, no route, screen or other part of MILES calls it yet, and there is no migration or dependency. A mistake would first show when the task screens arrive: a wrong due date, a lost tag or a task that stays blocked. No real tasks exist yet, so reverting the PR puts everything right.
- Design decisions: low. These are the rules for one task that the issue asked for (§3.1 to §3.4), and the owner can't experience them until later tasks add routes and screens.
- Considered higher: med, on both axes. On technical risk, the code deletes data by itself (unused tags), but it touches one module, every acceptance criterion has an automated test, and one review round was enough. On design, blocking and tags will be noticed once they have a screen, but nothing is noticeable in this PR.
- Criteria resting only on testing-table rows: none

## 2. What was built

### 2.1 Changing a task after it is made
Until now a task could be created, moved and deleted, but not corrected. `update_task` changes its title, notes, due date, deadline type, rough length and tags. The caller passes only what changed: a field left out stays as it was, and an empty value clears it. Everything is checked before anything is changed, so one bad field refuses the whole edit. This suits the later web route, which will receive only the edited fields.

### 2.2 Tags
A task's tags are given as a list of names that replaces its old set. Names are trimmed and lower-cased, so "Library" and " library " are one tag, shared between tasks. A new name creates the tag. When the last task using a tag loses it, or is deleted (alone, as a subtask or with its list), the tag is deleted too, so there is never a tag list to tidy. New inbox tasks can be given tags straight away.

### 2.3 Completing and reopening
`complete_task` marks a task done and stores the time from the shared clock. The task keeps its place, so `reopen_task` finds it exactly where it was. Completing a done task keeps the first completion time.

### 2.4 Blocking
`block_task` records why an open task can't be done now: something is unavailable (naming one of the task's own tags, such as "laptop"), something must be bought, or it waits on something. It changes nothing else about the task. `unblock_task` clears it, and so do completing the task and taking off the tag it was blocked on. That last rule is also what stops the database from refusing to delete the tag.

### 2.5 Compared with the plan
No divergence. The random long-run test from the previous task now also completes, reopens, tags, blocks and unblocks, and checks those results after every step.

## 3. Design decisions

These touch tasks, a core part of MILES, but nobody can see them yet. Before this PR none of these actions existed.

### 3.1 A tag lives only as long as a task uses it
Chosen by the issue. The owner will never manage tags, but a tag that drops out of use won't be remembered as a suggestion.

### 3.2 A block ends by itself
Chosen by the issue: finishing the task, or removing the tag it was blocked on, clears the block. Reopening the task doesn't bring the block back.

### 3.3 Repeating tasks can't be completed or reopened yet
Chosen by the planner (`ASSUMED:`). The request is refused, because marking the task done here would corrupt its schedule. T7 adds the real behaviour. A repeating task also can't lose its due date.

### 3.4 How edits and blocks fill in what wasn't said
Chosen by the planner (`ASSUMED:`):
- Changing only the date keeps a hard deadline hard. Clearing the type of a dated task makes it soft.
- Clearing notes or tags is allowed. Clearing the title is refused.
- A new block replaces the old one. A done task can't be blocked.
- Unblocking or reopening a task with nothing to undo does nothing, rather than giving an error.
- A tag given with a reason that takes none is refused, not ignored.
- A task with subtasks can be completed or blocked like any other, until T6 adds the parent rules.

## 4. Technical notes

### 4.1 Order of clean-up
One helper deletes every tag that no task has, after the task changes are written. If later code deleted tasks without calling it, unused tags would linger in the owner's tag list. If it ran too early, the action would fail with a database error. The rule is now in the backend conventions.

### 4.2 Speed with very many tags
Two columns that point at tags have no index. Deleting a list whose tasks held the last use of 1,000 different tags took the reviewer 7.3 s, with 30,000 tasks stored. With one person's tasks the owner is unlikely to notice. The issue rules out a migration, so the index is noted in `docs/TODO.md`.

### 4.3 Text that can't be stored
A tag name holding half of a surrogate pair fails with an encoding error instead of a clear refusal, as titles and notes already do. Nothing is stored. The existing TODO entry for T11 now covers tags too.

### 4.4 Refusal codes
New codes: `recurring_needs_due_date`, `task_recurring`, `task_done` and `tag_not_on_task` (409), and `unknown_blocked_reason` (422). The later routes and screens will rely on these names.

## 5. Check before merging

- Verify did not run in this cloud session. `/autoship-land` runs it on the laptop. The commands in rows 1 to 17 of §7 were run here once while writing them, and printed the expected output.
- In the cloud session `npm run check` stopped on 2 iCloud tests (`tests/test_calendar_icloud_provider.py` and `tests/test_calendar_service.py`), because its proxy blocks `caldav.icloud.com`. The other 4,928 backend tests and all 1,217 frontend tests passed there, and CI passes for both.
- The planner's choices in §3.3 and §3.4 are cheap to change now and dearer once screens rely on them.

## 6. Docs updated

- `docs/architecture.md`: the "where code goes" row now names all the task and list actions.
- `docs/conventions/backend.md`: the new refusal codes, how an edit treats missing and empty fields, and the tag clean-up rule.
- `docs/TODO.md`: rules now enforced were taken off the list; added the T6 and T7 gaps and the missing indexes; the unstorable-text entry covers tags.
- `docs/manual-tests/task-editing.md`: new, with the script and rows 1 to 17 of §7.
- `docs/manual-tests/task-ordering-service.md`: row 14 describes the longer random test, and the intro links to the new file.

## 7. Manual testing for this branch

Run the setup block in [`docs/manual-tests/task-editing.md`](../manual-tests/task-editing.md) first, in Git Bash from the worktree root. It defines `run`. No row needs the app running. Row 18 is row 14 of [`task-ordering-service.md`](../manual-tests/task-ordering-service.md).

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | An edit changes only the fields it is given. The title is trimmed and notes are kept as typed | `run $'t = add("old", notes="n", rough_minutes=5, tags=["desk"])\ns.update_task(db, t.id, title="  new  ", rough_minutes=30)\nprint(repr(t.title), repr(t.notes), t.rough_minutes, names(t))\ns.update_task(db, t.id, notes=" as typed ")\nprint(repr(t.title), repr(t.notes), t.rough_minutes, names(t))'` | 2 lines: `'new' 'n' 30 ['desk']`, `'new' ' as typed ' 30 ['desk']` | cli | ✅ auto: both lines matched: title trimmed, notes kept as typed, tag kept |
| 2 | `None` clears notes, rough length and tags, but a title can't be cleared | `run $'t = add("a", notes="n", rough_minutes=5, tags=["desk"])\ns.update_task(db, t.id, notes=None, rough_minutes=None, tags=None)\nprint(repr(t.notes), t.rough_minutes, names(t), names())\nno(s.update_task, t.id, title=None)\nprint(t.title)'` | 3 lines: `'' None [] []`, `422 validation_failed A title needs 1 to 200 characters.`, `a` | cli | ✅ auto: notes, length and tags cleared; None title refused with 422, title stayed a |
| 3 | A date without a type is soft, a new date keeps a hard type, clearing the type makes it soft, and clearing the date clears both | `run $'t = add("a")\nfor f in ({"due_date": DAY}, {"deadline_type": "hard"}, {"due_date": date(2031, 7, 1)}, {"deadline_type": None}, {"due_date": None}):\n    s.update_task(db, t.id, **f)\n    print(t.due_date, t.deadline_type)'` | 5 lines: `2031-06-09 soft`, `2031-06-09 hard`, `2031-07-01 hard`, `2031-07-01 soft`, `None None` | cli | ✅ auto: all 5 date and type lines matched |
| 4 | The first and last allowed dates are accepted and the days outside them are refused | `run $'t = add("a")\nfor d in (date(2000, 1, 1), date(2100, 12, 31)):\n    s.update_task(db, t.id, due_date=d)\n    print(t.due_date)\nfor d in (date(1999, 12, 31), date(2101, 1, 1)):\n    no(s.update_task, t.id, due_date=d)\nprint(t.due_date)'` | 5 lines: `2000-01-01`, `2100-12-31`, `422 validation_failed A due date must be between 2000 and 2100.`, `422 validation_failed A due date must be between 2000 and 2100.`, `2100-12-31` | cli | ✅ auto: 2000-01-01 and 2100-12-31 accepted, the days outside refused with 422 |
| 5 | One bad field refuses the whole edit, good fields included | `run $'t = add("a", tags=["desk"])\nno(s.update_task, t.id, title="b", tags=["phone"], rough_minutes=0)\nno(s.update_task, t.id, title="b", tags=[" "])\nno(s.update_task, t.id, title="b", tags=["x" * 41])\nno(s.update_task, t.id, title="b", deadline_type="hard")\nprint(t.title, names())'` | 5 lines: `422 validation_failed A rough length is 1 to 1440 minutes.`, `422 validation_failed A tag needs 1 to 40 characters.`, `422 validation_failed A tag needs 1 to 40 characters.`, `422 validation_failed A deadline type needs a due date.`, `a ['desk']` | cli | ✅ auto: all 4 bad edits refused with 422; task stayed a ['desk'] |
| 6 | Tags are trimmed, lower-case and shared between tasks, and a new list replaces the old set. A tag nobody uses any more is deleted | `run $'a = add("a", tags=["  Library ", "LIBRARY", "Desk"])\nb = add("b", tags=["library"])\nprint(names(a), names(b), names())\ns.update_task(db, a.id, tags=["Phone"])\nprint(names(a), names(b), names())'` | 2 lines: `['desk', 'library'] ['library'] ['desk', 'library']`, `['phone'] ['library'] ['library', 'phone']` | cli | ✅ auto: both lines matched: tags lower-cased and shared, unused desk deleted |
| 7 | Deleting a task deletes the last use of its tags and its subtask's, even while both are blocked on them. A shared tag stays | `run $'a = add("a", tags=["desk", "laptop"])\nadd("b", tags=["desk"])\nk = sub("kid", a)\ns.update_task(db, k.id, tags=["phone"])\ns.block_task(db, a.id, "unavailable", tag="laptop")\ns.block_task(db, k.id, "unavailable", tag="phone")\nprint(names())\ns.delete_task(db, a.id)\nprint(names())'` | 2 lines: `['desk', 'laptop', 'phone']`, `['desk']` | cli | ✅ auto: desk, laptop, phone before the delete; only desk after |
| 8 | Deleting a list deletes the tags only its done tasks had | `run $'l = s.create_list(db, "L")\na = add("a", tags=["desk", "laptop"])\nadd("b", tags=["desk"])\ns.move_task(db, a.id, place="list", list_id=l.id)\ns.complete_task(db, a.id, clock=clock)\nprint(s.delete_list(db, l.id), names())'` | `1 ['desk']` | cli | ✅ auto: printed 1 ['desk'] |
| 9 | Completing stores the clock's time and keeps the place. Reopening puts the task back at its old position | `run $'a, b, c = (add(x) for x in "abc")\nshow = lambda: print(b.status, b.completed_at, [t.position for t in (a, b, c)])\ns.complete_task(db, b.id, clock=clock)\nshow()\ns.reopen_task(db, b.id)\nshow()'` | 2 lines: `done 2031-06-09 08:30:00+00:00 [0, 1, 2]`, `open None [0, 1, 2]` | cli | ✅ auto: done with the clock's time, then open with no time; positions [0, 1, 2] both times |
| 10 | Completing a done task again keeps the first time, and reopening an open one does nothing | `run $'a = add("a")\ns.reopen_task(db, a.id)\nprint(a.status, a.completed_at)\ns.complete_task(db, a.id, clock=clock)\ns.complete_task(db, a.id, clock=FixedClock(date(2031, 7, 1), datetime(2031, 7, 1, tzinfo=UTC)))\nprint(a.status, a.completed_at)'` | 2 lines: `open None`, `done 2031-06-09 08:30:00+00:00` | cli | ✅ auto: reopening an open task changed nothing; second completion kept the first time |
| 11 | Each reason blocks a task, a new block replaces the old one, and unblocking clears it without touching the rest | `run $'a = add("a", due_date=DAY, tags=["laptop"])\nfor reason, tag in (("unavailable", " LapTop "), ("purchase", None), ("waiting", None)):\n    s.block_task(db, a.id, reason, tag=tag)\n    print(block(a))\ns.unblock_task(db, a.id)\ns.unblock_task(db, a.id)\nprint(block(a), a.status, a.position, a.due_date, names(a))'` | 4 lines: `unavailable/laptop`, `purchase/None`, `waiting/None`, `None/None open 0 2031-06-09 ['laptop']` | cli | ✅ auto: all 3 reasons shown, then unblocked with position, due date and tag unchanged |
| 12 | A tag the task doesn't have, an unknown reason, and a missing or extra tag are each refused, and the task stays unblocked | `run $'a = add("a", tags=["laptop"])\nadd("b", tags=["phone"])\nno(s.block_task, a.id, "unavailable", tag="phone")\nno(s.block_task, a.id, "tired")\nno(s.block_task, a.id, "unavailable")\nno(s.block_task, a.id, "purchase", tag="laptop")\nprint(block(a))'` | 5 lines: `409 tag_not_on_task The task doesn't have that tag.`, `422 unknown_blocked_reason A task is blocked as unavailable, purchase or waiting.`, `422 validation_failed Name a tag when, and only when, something is unavailable.`, `422 validation_failed Name a tag when, and only when, something is unavailable.`, `None/None` | cli | ✅ auto: 4 refusals with the expected codes and text; task stayed None/None |
| 13 | Completing a blocked task clears the block, reopening doesn't bring it back, and a done task can't be blocked | `run $'a = add("a", tags=["laptop"])\ns.block_task(db, a.id, "unavailable", tag="laptop")\ns.complete_task(db, a.id, clock=clock)\nprint(a.status, block(a), names(a))\nno(s.block_task, a.id, "waiting")\ns.reopen_task(db, a.id)\nprint(a.status, block(a))'` | 3 lines: `done None/None ['laptop']`, `409 task_done A done task can't be blocked.`, `open None/None` | cli | ✅ auto: completion cleared the block, done task refused with 409 task_done, reopen stayed unblocked |
| 14 | Taking off the tag a task is blocked on clears the block. Taking off a tag leaves any other reason | `run $'a = add("a", tags=["desk", "laptop"])\ns.block_task(db, a.id, "unavailable", tag="laptop")\ns.update_task(db, a.id, tags=["laptop"])\nprint(block(a), names())\ns.update_task(db, a.id, tags=["desk"])\nprint(block(a), names())\ns.block_task(db, a.id, "purchase")\ns.update_task(db, a.id, tags=[])\nprint(block(a), names())'` | 3 lines: `unavailable/laptop ['laptop']`, `None/None ['desk']`, `purchase/None []` | cli | ✅ auto: all 3 lines matched: block cleared only with its tag, purchase block kept |
| 15 | A repeating task can't be completed, reopened or left without a due date here, but its other fields can be edited | `run $'r = repeat("r")\nno(s.complete_task, r.id, clock=clock)\nno(s.reopen_task, r.id)\nno(s.update_task, r.id, due_date=None)\ns.update_task(db, r.id, title="renamed")\nprint(r.title, r.status, r.due_date)'` | 4 lines: `409 task_recurring A repeating task can't be completed this way.`, `409 task_recurring A repeating task can't be completed this way.`, `409 recurring_needs_due_date A repeating task needs a due date.`, `renamed open 2031-06-09` | cli | ✅ auto: 3 refusals with 409; title edit kept it open and dated 2031-06-09 |
| 16 | An unknown task is not found by any of the five actions | `run $'no(s.update_task, 999, title="x")\nno(s.complete_task, 999, clock=clock)\nno(s.reopen_task, 999)\nno(s.block_task, 999, "waiting")\nno(s.unblock_task, 999)'` | 5 lines, each `404 not_found That task no longer exists.` | cli | ✅ auto: 404 not_found printed 5 times |
| 17 | Nothing is committed: a rollback undoes an edit, its tags and a completion | `run $'a = add("a", tags=["desk"])\ndb.commit()\ns.update_task(db, a.id, title="b", tags=["phone"])\ns.complete_task(db, a.id, clock=clock)\nprint(a.title, a.status, names())\ndb.rollback()\nprint(a.title, a.status, names())'` | 2 lines: `b done ['phone']`, `a open ['desk']` | cli | ✅ auto: rollback restored a open ['desk'] |
| 18 | 1,200 random actions, now including completions, reopens, tag changes, blocks and unblocks, keep every container in order from 0 and leave no unused tag | `uv run pytest -q tests/test_tasks_ordering_property.py` | The summary line says `3 passed` and nothing failed | cli | ✅ auto: 3 passed, nothing failed (1 deprecation warning) |

### Verification run
- Commit: 512f55f · Date: 2026-12-28 · Result: PASS
- ✅ 18 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Ready to merge?

Yes, once Verify has passed on the laptop. No further changes are suggested on this branch. The indexes in §4.2 belong with the next change to the task tables.

## Cloud handoff
Issue: #183
PR: #405
Branch: feat/issue-183-task-editing-tags-blocking
Base: main
Plan: plan/issue-183-task-editing-tags-blocking.md
Reviewed: d64be31b2def6e1b6807caf43b66466222a27f2e
Needs Verify: none
