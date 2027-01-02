# Tasks API foundation (T11)

## Source

GitHub issue #189, a task of epic #6. Scope: [`plan/epics/issue-6-tasks-core/scope.md`](epics/issue-6-tasks-core/scope.md) §1.4, §2.3, §3.1 ("Wiring"), §3.3 points 4 and 5, §3.4, §3.6, §3.9, §4.2, §4.3 and §6.7 items 33 and 34.

## Acceptance criteria

From the issue, word for word:

1. Scope §1.4 items 1 and 2 through HTTP, and item 3: twenty overlapping move requests from threads leave every position dense and unique.
2. Create answers `201`; delete answers `200` with `{"deleted": id}`; `404 not_found`, `409 stale_order`, `409 list_not_empty` and `422 validation_failed` each have a test. A failed request changes nothing.
3. README "Backend conventions" gains the write-route conventions; `docs/architecture.md` "API routes" and the `src/miles/api/__init__.py` docstring are brought up to date.

From the issue's "Delivers" list:

4. `create_app(settings, *, ui_dir=None, clock=None)`: one `TasksRuntime` built in the lifespan and put on `app.state`; a dependency in `deps.py` takes the lock, runs `catch_up` and commits it, hands the request its session and `today`, and releases the lock after the route's commit.
5. One handler for the `miles.tasks` error type in `install_error_handlers`, through `error_response`.
6. The eight routes, with the full task object of §3.9.
7. Request models refuse unknown fields, trim before length checks and take `YYYY-MM-DD` only; `PydanticCustomError` where the fixed messages aren't clear enough.
8. A guard test: no tasks or checklists route declares `204`.

## Approach

- `miles/api/deps.py`: the lock is taken by an `async` dependency that waits on a thread outside the route thread pool. A plain `def` dependency would hold one of the pool's 40 threads per waiting request, and the request holding the lock could then never get a thread to run on. It rolls back before it releases, so a refused request leaves no open transaction behind. `scope="function"` releases before the response is sent.
- `miles/tasks/queries.py` (new): reads one task with its tags, subtasks and newest occurrences, so routes hold no logic.
- `miles/api/tasks.py` (new): request and response models and the eight routes. Each builds its response, then commits once.
- `miles/api/app.py`, `router.py`, `errors.py`: wiring.
- `miles/tasks/service.py`: `_get_task` becomes public `get_task`, for the read.
- Docs: `docs/conventions/backend.md`, `docs/architecture.md`, the `miles.api` docstring.

## Assumptions

- ASSUMED: the write-route conventions go in `docs/conventions/backend.md`, not README "Backend conventions" (because `CLAUDE.md` now says conventions live there).
- ASSUMED: `GET /api/tasks/{id}` adds `occurrences` to the task object: at most ten `{due_date, outcome, closed_on}`, latest due date first, empty for a task that doesn't repeat (because §3.9 asks for them and names no shape).
- ASSUMED: the list routes answer with `{id, name, position}`, and a task move with the moved task object (because the scope names no shape).
- ASSUMED: `before_id` must be sent, as an id or `null`, and `PATCH /lists/{id}` needs `name` (because a forgotten field shouldn't move or change anything).
- ASSUMED: `blocked.tag` is `null` for `purchase` and `waiting` (because the object keeps one shape).
- ASSUMED: catch-up stays committed when the request itself is refused (because §3.4 makes it a separate step).
