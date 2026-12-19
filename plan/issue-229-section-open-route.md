# Section-open route (ML-30 T7)

Issue: [#229](https://github.com/Archerenno/My-Life---A-personal-system-manager/issues/229), part of epic #68. Planned against `origin/main` at `3fd9a67`.

Execute must read: the issue; `plan/epics/issue-68-activity-history/scope.md` §3.5 (the "Section open" row and rule), §3.3 (the strict write), and in §6 hazards 10 and 14; `src/miles/api/activity.py`; `add_entry` in `src/miles/activity/entries.py`; the "API", "API errors" and "Activity route" bullets in `README.md`.

## Problem statement

Nothing records which sections the owner opens, and history that wasn't recorded can't be recovered. This adds the backend route that stores one section open. The frontend hook that calls it is T8, so merging this alone records nothing by itself.

## Requirements

Functional:

1. `POST /api/activity/section-opens` with the JSON body `{"section": "<id>"}` stores one entry and answers 201 with exactly `{"id": <entry id>}`.
2. The entry has kind `section_opened`, item type `section`, item id the sent id, `occurred_at` now and `day` the computer's local day. Every other optional field is null.
3. `section` is 1 to 40 characters, each `a-z`, `0-9` or `-`. Anything else, or a missing field, is the standard 422 and stores nothing.

Non-functional:

- **Privacy:** no answer repeats a sent value, the id travels only in the body, and the route logs nothing.
- **Errors reach the client.** The entry is the action, so a storage failure is an ordinary 500. T8 drops it silently (scope assumption 32).
- **Keyboard and upkeep (`CLAUDE.md` rule 7):** no manual step and no UI.
- No new dependency, setting, table, revision, worker or engine change.

## Proposed implementation

| File | Change |
|---|---|
| `src/miles/api/activity.py` | One self-contained block at the end of the file: a compiled id pattern, its validator and annotated type, the request and response models, and the route. Import `add_entry` and `SessionDep` |
| `tests/test_api_activity_section_opens.py` (new) | All tests for this task. Don't edit `tests/test_api_activity.py` or `tests/conftest.py` |
| `docs/architecture.md` | One line in "The routes so far". In "Activity history", change "Nothing calls either yet" so that it says which route calls `add_entry` and that nothing calls `record` yet, and add one bullet for the route, with the id rule |
| `README.md` | One new bullet after "Activity route" for this route |

Decisions:

- **The route** is a plain `def` with `SessionDep` and `status_code=201`. It calls `add_entry(session, "section_opened", item=("section", ...))`, commits, then returns the id, which is `None` until the commit.
- **Format check:** an `AfterValidator` using `fullmatch` on `[a-z0-9-]{1,40}`, raising `PydanticCustomError("section_format", <fixed text>)`, as `_known_kind` and `_parse_day` do in the same file. Use `[a-z0-9]` and not `\w` or `\d`, which accept other scripts. Rejected: pydantic's `pattern`, because its error type isn't in `SAFE_TYPES`, so the client would get only the generic message.
- **No list of sections on the backend.** A well-formed but unknown id is stored.
- **Don't catch `InvalidEntry`.** A valid `section` can't cause it, so it would be a bug and should be a 500.
- Rejected: calling `record`, which hides failures; a general "write any entry" route; answering with the whole entry, because the scope says `{id}`.

## Acceptance criteria

- [ ] A valid id gives 201 and exactly `{"id": n}` as JSON. `GET /api/activity?kind=section_opened` then returns one entry with that id and `item` `{"type": "section", "id": ...}`.
- [ ] With `miles.db.base.utc_now` patched, `occurred_at` is that instant and `day` is its local day. Work the expected day out from the instant with `astimezone()`, so the test passes in any time zone. `gear`, `reason`, `note`, `duration_seconds` and `subsystem_uid` are null.
- [ ] Accepted: `home`, one character, exactly 40 characters, and an id with digits and hyphens that isn't in the registry.
- [ ] Opening the same section twice stores two entries with different ids.
- [ ] Refused with 422, code `validation_failed`, `loc` `["section"]`, and no row stored: empty, 41 characters, a capital, a space, an underscore, a slash, a trailing newline, a non-ASCII letter, a non-ASCII digit, `null`, a number, a list and a missing field.
- [ ] Every refused non-empty value contains a marker, where its type allows one, and the marker isn't in the answer.
- [ ] A body sent as `text/plain` is a 422 and stores nothing. FastAPI's default does this; the test pins it, because it stops another website from posting without a browser preflight.
- [ ] A test fails if the commit is removed: the read-back goes through a separate request or session.
- [ ] Tests are written and passing, `npm run check` passes and CI is green.
- [ ] `docs/architecture.md` and `README.md` describe the route.

## Design notes

- **Host check (#126).** Use the shared `client` fixture, which #126 updates itself. Any `TestClient` built in the new file needs `base_url="http://127.0.0.1"`.
- **Merge conflicts are likely** with #227 and #228 in `src/miles/api/activity.py` (the imports and the end of the file), `docs/architecture.md` (the route list, the "Nothing calls either yet" sentence and the bullets) and `README.md` (around "Activity route"). Keep all sides. #126 also touches the docs.
- **Paths don't clash:** `/section-opens` has one segment and #228's `/{id}/reason` has two.
- **Known limit, not fixed here:** a commit that fails because another connection is reading can leave the database locked (`docs/TODO.md`, from #225). This is the first activity route to write through an ordinary session, so it's exposed to that. The fix belongs in the engine, which this task may not change.
- **Out of scope:** any frontend change, the registry comment about stable ids, and the lapse and reason routes.

### Before merging

`docs/TODO.md` on `main` sets two conditions. Both were unmet when this was planned, and neither stops the build:

1. **"Merge #126 before #227 and #229."** PR #126 (Host check) is an open draft with conflicts.
2. **"Merge #218 before a feature first writes `activity_entry`."** Issue #218 (copy the database before an upgrade) is open and not started. This route is one of the first that can write the table.

Leave both entries in `docs/TODO.md` unless their condition has been met by then.

### Assumptions

- ASSUMED: an id made only of hyphens, or one that starts or ends with a hyphen, is accepted (because the scope gives only the allowed characters and the length). **Affects stored data.**
- ASSUMED: repeated opens are all stored, with no de-duplication on the backend (because the scope gives that decision to the frontend hook). **Affects stored data.**
- ASSUMED: unknown extra fields in the body are ignored, which is pydantic's default (because the issue doesn't ask for them to be refused, and they are never stored).
- ASSUMED: the fixed error text is "This must be 1 to 40 lowercase letters, digits or hyphens." (because the issue sets no wording). **User-visible only in the API answer;** no screen shows it.
- ASSUMED: the two merge conditions above hold back the merge, not the build (because `docs/TODO.md` words them as merge order). **Affects security and stored data.**

## Open Questions

None for the build. Before merging, the owner or the coordinator must either meet the two conditions above or waive them.
