# PR #507: tasks API foundation

Issue #189, task T11 of epic #6. Plan: `plan/issue-189-tasks-api-foundation.md`. Two review rounds: the first declined it (§2.4), the second approved commit 730976c.

## 1. Criticality
Criticality: med
Rated: 730976cdefabf5a3c509d76100869f33171ed26f

- Technical risk: med. Every later task and checklist screen will go through the lock and catch-up added here (§4.1, §4.2). If the lock were wrong, tasks could end up in the wrong order or every task request could hang; if catch-up were wrong, a repeating task could be marked missed wrongly. The change also spans several modules and needed two review rounds. Reverting the PR puts things right: it has no migration, no screen uses the routes yet, and there is no real task data.
- Design decisions: low. The owner sees no difference yet. The behaviour comes from the approved epic scope, and the choices made here (§3) only fill in details of the HTTP answers.
- Considered higher: high, for technical risk, because these are the first routes that store and delete the owner's tasks. It doesn't apply: the table format was merged earlier (#179), and there is no real task data that a mistake could damage. High for design also doesn't apply, because nothing works end to end for the owner until the first Tasks screen (#198).
- Criteria resting only on testing-table rows: 14 (the documentation criterion)

## 2. What was built

### 2.1 Reaching tasks from outside the service code
The rules for tasks and lists already existed, but only Python code could call them. A screen can now use them over HTTP. Eight routes create a task in the inbox or under a parent, read one task, delete it and move it, and create, rename, delete and reorder lists (`src/miles/api/tasks.py`). A task comes back as one complete object with its tags, block, repeat rule and subtasks. For a repeating task, a read adds its ten newest closed dates. The reads are in a new module, `src/miles/tasks/queries.py`, so the routes hold no logic.

### 2.2 One request at a time, always up to date
Two moves that overlap could each renumber a list from an old view of it and leave gaps or duplicates. So every task request waits for one lock. While it holds the lock it first closes any "skip to next" dates that have passed and saves that, and only then does its own work. The owner therefore never sees an out-of-date repeating task, and no background scheduler is needed (`src/miles/api/deps.py`; `src/miles/api/app.py` creates the one lock and clock when MILES starts).

### 2.3 Refusals a screen can use
A request that breaks a rule gets the standard MILES error: a sentence, a code and, for invalid input, the field at fault. What was sent is never repeated. Unknown fields are refused, so a misspelt field can't be silently ignored. A refused request changes nothing, apart from the catch-up in §2.2.

### 2.4 Compared with the plan
Built as planned. The first review found that a task which no longer repeats still showed its old closed dates. It now shows none, and the stored rows are kept. A test was also added for ending a refused request's transaction before the lock is freed.

The issue asked for the write conventions in the README. They are in `docs/conventions/backend.md`, because `CLAUDE.md` now says conventions live there.

## 3. Design decisions
None changes how the product works for the owner today. These details become the contract for the Tasks screens. The planner chose all of them, as `ASSUMED:` entries, where the scope was silent.

1. **Closed dates on a task.** `occurrences` holds at most ten `{due_date, outcome, closed_on}`, latest due date first, and is empty for a task that doesn't repeat.
2. **Answers to list changes and moves.** List routes answer `{id, name, position}`; moving a task answers with the moved task. A screen that shows a whole list must work out the other positions itself or read again.
3. **Fields that must be sent.** A move must say `before_id`, with `null` for the end, and a rename must send `name`. A forgotten field is refused instead of moving something.
4. **Block tag.** `blocked.tag` is `null` when the reason is `purchase` or `waiting`, so the object always has the same shape.
5. **Catch-up survives a refusal.** If a request is refused, the dates it closed on the way stay closed. They had passed anyway.

## 4. Technical notes

### 4.1 Waiting for the lock
Routes run on a pool of 40 threads. If waiting requests used those threads, enough of them would leave none for the request that holds the lock, and MILES would hang. The wait therefore happens on a separate thread. Sixty requests at once are tested, and the plain version was confirmed to hang. Later task routes must take `TasksDep` and never lock again, because a second attempt in the same request would hang every task request.

### 4.2 A read can write
Because of catch-up, a `GET` can change the database. An old due date on a daily task can write many rows on the first read (already in `docs/TODO.md`).

### 4.3 Speed
With 20,000 tasks in both the inbox and one list, the reviewer measured about 0.01 s to read a task, about 0.5 s to create or delete an inbox task, 0.7 to 1.6 s to move one and about 1 s to delete a list of that size. With 5,000 in each, a move took 0.2 to 0.4 s. Other task requests wait meanwhile. At a realistic size the owner won't notice.

### 4.4 A database failure gives a plain error
If another program holds the database for more than about 5 seconds, a task request answers the plain text `Internal Server Error`, not the MILES error body, so a screen would have no sentence to show. Chat and the pre-session checklist handle this; these routes don't, and the issue didn't ask for it. Nothing is stored, the title isn't logged and the next request works (row 13). It is in `docs/TODO.md`, to settle before #198.

### 4.5 Text that can't be stored
An open item asked for half of a surrogate pair to be refused before the first task route. The request models do that with a 422. A NUL character is still accepted. The open item now says so.

## 5. Check before merging

1. `main` has been merged in. The one conflict, in `docs/conventions/backend.md`, was wording only (the Garmin package, PR #491, edited the same bullets), and both changes are kept.
2. Lint, typecheck, all backend and frontend tests and the build passed after that merge, but only with `.icloud.com` added to `NO_PROXY`. Without it, two iCloud tests fail on the cloud machine because of its outbound proxy.
3. Verify was skipped. The rows in §7 were run once, on Linux, while this summary was written, and gave the expected output. They haven't been run on Windows.

## 6. Docs updated

- `docs/manual-tests/task-routes.md`: new, the testing table with its setup.
- `docs/architecture.md`: the shape of the closed dates, the fields a move needs and the block tag.
- `docs/conventions/backend.md`: which older routes differ from the new write conventions.
- `docs/TODO.md`: removed the two items this PR settles, corrected the one on text that can't be stored, added §4.3 and §4.4.
- `docs/manual-tests/` (`task-ordering-service.md`, `task-parents.md`, `recurring-tasks.md`, `tasks-package.md`, `recurrence-arithmetic.md`): no longer say that nothing in the app uses this code.

## 7. Manual testing for this branch

Run the setup block in [`docs/manual-tests/task-routes.md`](../manual-tests/task-routes.md) once first. A backslash before a `|` in a command is only for the table: leave it out.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | A title alone makes an inbox task. The title is trimmed; notes are kept as typed, tags are trimmed, lower-cased and sorted, and a due date without a type is `soft` | `. "${TEMP:-/tmp}/miles-pr507/env.sh"; start; add "  Book the hall  "; add Call '"notes":" as typed ","due_date":"2031-06-03","rough_minutes":20,"tags":[" Laptop ","desk"]'; call GET /tasks/2; stop` | `201` with `"title": "Book the hall"`, `"place": "inbox"`, `"position": 0`. Then `201` and `200` with the same task 2: `"notes": " as typed "`, `"position": 1`, `"due_date": "2031-06-03"`, `"deadline_type": "soft"`, `"rough_minutes": 20`, `"tags": ["desk", "laptop"]` | cli | pending |
| 2 | Subtasks are shown under their parent in order, and deleting the parent deletes them | `. "${TEMP:-/tmp}/miles-pr507/env.sh"; start; add Parent; add First '"parent_id":1'; add Second '"parent_id":1'; call GET /tasks/1; call DELETE /tasks/1; call GET /tasks/2; stop` | Three `201`; then `200` with `"is_unit": false` and `subtasks` holding `First` (`"position": 0`) and `Second` (`"position": 1`); `200 {"deleted": 1}`; `404 {"detail": "That task no longer exists.", "code": "not_found"}` | cli | pending |
| 3 | Triage: an inbox task moved to before the second task of a three-task list is second there, and both orders have no gap | `. "${TEMP:-/tmp}/miles-pr507/env.sh"; start; call POST /lists '{"name":"Work"}'; for t in a b c; do add $t; done; for i in 1 2 3; do call POST /tasks/$i/move '{"to":{"place":"list","list_id":1},"before_id":null}'; done; for t in x moved y; do add $t; done; call POST /tasks/5/move '{"to":{"place":"list","list_id":1},"before_id":2}'; sql "select title, place, position from task order by place, position"; stop` | The last two lines are `200` with `"title": "moved"`, `"list_id": 1`, `"position": 1`, and `[('x', 'inbox', 0), ('y', 'inbox', 1), ('a', 'list', 0), ('moved', 'list', 1), ('b', 'list', 2), ('c', 'list', 3)]` | cli | pending |
| 4 | A task moves under a parent and back to the inbox | `. "${TEMP:-/tmp}/miles-pr507/env.sh"; start; add P; add C; call POST /tasks/2/move '{"to":{"place":"subtask","parent_id":1},"before_id":null}'; call POST /tasks/2/move '{"to":{"place":"inbox"},"before_id":1}'; stop` | Two `201`; `200` with `"place": "subtask"`, `"parent_id": 1`, `"position": 0`; `200` with `"place": "inbox"`, `"position": 0` | cli | pending |
| 5 | Lists are created, renamed, moved and deleted | `. "${TEMP:-/tmp}/miles-pr507/env.sh"; start; call POST /lists '{"name":" First "}'; call POST /lists '{"name":"Second"}'; call PATCH /lists/1 '{"name":" Renamed "}'; call POST /lists/2/move '{"before_id":1}'; call POST /lists/2/move '{"before_id":null}'; call DELETE /lists/1; call DELETE /lists/1; stop` | `201 {"id": 1, "name": "First", "position": 0}`, `201 {"id": 2, "name": "Second", "position": 1}`, `200 {"id": 1, "name": "Renamed", "position": 0}`, `200 {"id": 2, "name": "Second", "position": 0}`, `200 {"id": 2, "name": "Second", "position": 1}`, `200 {"deleted": 1}`, `404 {"detail": "That list no longer exists.", "code": "not_found"}` | cli | pending |
| 6 | An outdated order, a list with an open task and a name already used are refused and change nothing | `. "${TEMP:-/tmp}/miles-pr507/env.sh"; start; call POST /lists '{"name":"Work"}'; call POST /lists '{"name":"Home"}'; add Open; call POST /tasks/1/move '{"to":{"place":"list","list_id":1},"before_id":null}'; add Loose; call POST /tasks/2/move '{"to":{"place":"list","list_id":2},"before_id":2}'; call DELETE /lists/1; call POST /lists '{"name":"HOME"}'; sql "select title, list_id, position from task"; sql "select name from task_list"; stop` | After five successful lines: `409` with `stale_order`, `409` with `list_not_empty`, `409` with `list_name_taken`, `[('Open', 1, 0), ('Loose', None, 0)]`, `[('Home',), ('Work',)]` | cli | pending |
| 7 | An invalid request names the field, doesn't repeat what was sent and stores nothing | `. "${TEMP:-/tmp}/miles-pr507/env.sh"; start; for b in '{"title":"  "}' '{"title":"T","colour":"ZQ"}' '{"title":"T","due_date":"2031-06-03T00:00:00Z"}' '{"title":"T","due_date":"1999-12-31"}' '{"title":"T","deadline_type":"hard"}'; do call POST /tasks "$b"; done; add T; call POST /tasks/1/move '{"to":{"place":"ZQ"},"before_id":null}'; call POST /tasks/1/move '{"to":{"place":"inbox"}}'; sql "select count(*) from task"; stop` | Five `422` with `validation_failed`, whose `loc` and `msg` are: `title`, `String should have at least 1 character`; `colour`, `Extra inputs are not permitted`; `due_date`, `This must be a real day, as YYYY-MM-DD.`; `due_date`, `A due date must be between 2000 and 2100.`; `deadline_type`, `A deadline type needs a due date.` Then a `201`, a `422` for `to` (`The place is inbox, list or subtask.`), a `422` for `before_id` (`Field required`), and `[(1,)]`. No answer contains `ZQ` | cli | pending |
| 8 | Reading a missed daily "skip to next" task brings it up to today, stores that, and shows its ten newest missed dates | `. "${TEMP:-/tmp}/miles-pr507/env.sh"; start; uv run python "$W/repeat.py" 12; sql "$AGE"; call GET /tasks/1; sql "$AGE"; stop` | `[(12.0,)]`; `200` with today as `due_date` and ten `occurrences`, all `missed`, from yesterday back to ten days ago, each with `closed_on` one day after its `due_date`; `[(0.0,)]` | cli | pending |
| 9 | Catch-up is kept even when the request itself is refused | `. "${TEMP:-/tmp}/miles-pr507/env.sh"; start; uv run python "$W/repeat.py" 3; call DELETE /tasks/99; sql "select count(*) from task_occurrence"; stop` | `404` with `not_found`, then `[(3,)]` | cli | pending |
| 10 | Twenty moves at the same time leave every position once, with no gap | `. "${TEMP:-/tmp}/miles-pr507/env.sh"; start; call POST /lists '{"name":"Work"}'; for i in $(seq 21); do add t$i; call POST /tasks/$i/move '{"to":{"place":"list","list_id":1},"before_id":null}'; done > /dev/null; for i in $(seq 20); do curl -s -o /dev/null -w '%{http_code}\n' -H "Content-Type: application/json" -d "{\"to\":{\"place\":\"list\",\"list_id\":1},\"before_id\":$((i % 20 + 1))}" "$BASE_URL/api/tasks/$i/move" & done \| sort \| uniq -c; sql "select count(*), count(distinct position), min(position), max(position) from task where list_id = 1"; stop` | A `201` for the list, `20 200`, then `[(21, 21, 0, 20)]` | cli | pending |
| 11 | Sixty creates at the same time all finish | `. "${TEMP:-/tmp}/miles-pr507/env.sh"; start; for i in $(seq 60); do curl -s -m 30 -o /dev/null -w '%{http_code}\n' -H "Content-Type: application/json" -d '{"title":"t"}' "$BASE_URL/api/tasks" & done \| sort \| uniq -c; sql "select count(*), count(distinct position), max(position) from task"; stop` | `60 201` within 30 seconds, then `[(60, 60, 59)]` | cli | pending |
| 12 | A title isn't in the app's log | `. "${TEMP:-/tmp}/miles-pr507/env.sh"; start; add ZQmarker; add T '"due_date":"ZQ"'; grep -c "/api/tasks" "$T/app.log"; grep -c ZQ "$T/app.log"; stop` | A `201`, a `422`, `2`, `0` | cli | pending |
| 13 | While another program holds the database, a create fails without storing anything or logging the title, and the next one works | `. "${TEMP:-/tmp}/miles-pr507/env.sh"; start; uv run python "$W/hold.py" & H=$!; sleep 3; curl -s -w ' %{http_code}\n' -H "Content-Type: application/json" -d '{"title":"ZQmarker"}' "$BASE_URL/api/tasks"; wait $H; add Next; grep -c ZQ "$T/app.log"; stop` | `Internal Server Error 500` after about 5 seconds, then `201` with `"id": 1`, `"title": "Next"`, `"position": 0`, then `0` | cli | pending |
| 14 | The docs hold the write conventions and the routes | `for f in docs/conventions/backend.md:'^- \*\*Write routes' docs/conventions/backend.md:'^- \*\*Task routes' src/miles/api/__init__.py:'never ``204``'; do grep -c "${f#*:}" "${f%%:*}"; done; grep -oE '(POST\|GET\|PATCH\|DELETE) /api/(tasks\|lists)[a-z/{}]*' docs/architecture.md \| wc -l` | `1`, `1`, `1`, `8` | cli | pending |
### Verification run
- Skipped (--skip-verify: this is a cloud run; the laptop runs Verify later through /autoship-land)

## 8. Ready to merge?
Yes, once Verify has run. Suggested for later, not for this PR: give the task routes the MILES error body for database failures (§4.4) before the first Tasks screen.

## Cloud handoff
Issue: #189
PR: #507
Branch: feat/issue-189-tasks-api-foundation
Base: main
Plan: plan/issue-189-tasks-api-foundation.md
Reviewed: 3721463
Needs Verify: none
