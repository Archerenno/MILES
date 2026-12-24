# Plan: miles.systems service and the systems and active-system routes (#112)

## Source

- Issue #112 (epic #3, task T4, milestone M1).
- [Scope](epics/issue-3-systems-framework/scope.md): §2.3, §3.1, §3.2 (versions), §3.3, §3.6, §3.8, §3.10.

## Acceptance criteria

From the issue, word for word:

1. The rules of §3.3 hold (name and description limits, one level of sub-systems, the parent can't change, archived systems refuse writes except unarchive, the active system is top-level and not archived and can't be archived).
2. Codes `not_found`, `stale_write`, `archived`, `system_is_active`, `not_top_level` and `validation_failed` are returned as §3.6 says.
3. Two requests with the same expected version change the row once; the second gets 409.
4. No row is ever deleted.

Deliverables the issue also lists:

5. `src/miles/systems/` (no FastAPI import): the service error type with a status and a `code`, the only code that reads or writes the systems tables, `uid` creation, and compare-and-set writes on `system.version` as one conditional `UPDATE`.
6. `src/miles/api/systems.py`, registered in `src/miles/api/router.py`: `GET/POST /systems`, `GET/PUT /systems/{id}`, archive and unarchive, `GET/PUT /active-system`. `GET /systems/{id}` returns `primitives: []` for now.
7. A handler in `src/miles/api/errors.py` that answers the service error in the MILES shape.
8. `tests/test_api_imports.py` allows `miles.systems`. New guard tests: `miles.systems` imports only `miles.config`, `miles.db`, `miles.privatefiles` and itself, never `fastapi`; nothing in `miles.api` imports `miles.db.systems`.
9. `frontend/src/api/systems.examples.json` started with one `System` example, and a backend test that validates it and dumps the same JSON.
10. `docs/systems-framework.md` started (the model and these routes), and the API convention bullet about the feature-package layer and compare-and-set writes.

## Approach

- `miles/systems/`: `errors.py` (`SystemsError` with status, code, detail, field errors), `models.py` (the `System` object, used by the routes and the examples test), `ids.py` (`new_uid`), `service.py`. Functions take the caller's session and never commit, as `miles.timer` does.
- Name and description are validated in the service, not in the route models, so callers without HTTP get the same rules.
- Update, archive and unarchive are each one `UPDATE` whose `WHERE` holds the expected version and the rules (not archived, not active). No check runs before it, so nothing can change between check and write. When it matches no row, the service reads the row to choose the code, under the write lock the `UPDATE` took.
- Creating a sub-system and setting the pointer depend on another row, so they take SQLite's write lock before reading it (the pattern of `miles.timer.items`).
- Routes commit with `guarded_commit`.
- The handler for `SystemsError` sits beside the validation handler in `miles/api/errors.py`.

## Assumptions

- ASSUMED: the API convention bullet goes in `docs/conventions/backend.md`, not the README (because `CLAUDE.md` now puts convention rules there).
- ASSUMED: a stale version is reported as `stale_write` even when a rule would also refuse the write (because the caller's copy is out of date, and it must refetch first).
- ASSUMED: unarchiving a system that isn't archived succeeds and only raises the version (because §3.6 has no code for it, and setting the current mode again behaves the same way in §3.5).
- ASSUMED: unarchiving a sub-system of an archived system is allowed and leaves it hidden by its parent (because §3.3 refuses every write except unarchive).
- ASSUMED: a sub-system under an archived parent is refused with `archived`, under a sub-system with `not_top_level`, and under a missing parent with `not_found` (because these are the §3.6 codes that fit).
- ASSUMED: `GET /systems/{id}` answers for an archived system, and `include_archived` filters only its sub-systems (because the caller needs its version to unarchive it).
- ASSUMED: `archived_at` is the system's own flag, not the parent's (because it's the stored value, and unarchive acts on it).
- ASSUMED: the description is stored as sent, not trimmed, and a name or description with NUL or half a surrogate pair is refused (because §3.3 trims only the name, and SQLite can't store such text faithfully).
- ASSUMED: the examples file is an object keyed by part, starting with `system` (because later tasks add more kinds of example).
