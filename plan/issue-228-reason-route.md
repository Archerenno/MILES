# Reason route: set a reason and note once (T6, issue #228)

## Problem statement

After a skip or an override, the owner answers a short prompt saying why. That answer arrives after the entry was stored, so it needs the one update the activity history allows. This task adds that update, its route, and a test showing the package holds no other update and no delete.

Execute must read: [issue #228](https://github.com/Archerenno/My-Life---A-personal-system-manager/issues/228); `plan/epics/issue-68-activity-history/scope.md` §3.2 ("What append-only means"), §3.5 (reason row and rules), §2.12, hazards 17, 19 and 33; `docs/architecture.md`, "Activity history" and "API routes".

## Requirements

Functional:

1. A service function sets `reason` and `note` together, once, on an entry that has neither. It works on the caller's session, and the caller commits.
2. `POST /api/activity/{id}/reason` takes `{reason?, note?}` and answers as in the table under Design notes.
3. `reason` must be in `REASONS`. The note is trimmed and at most 500 characters after trimming. An empty or blank note counts as absent, and so does an explicit `null`. At least one value must remain.
4. Two answers racing for the same entry: exactly one succeeds. The other gets 409 and changes nothing.
5. Only `reason`, `note` and `updated_at` change.

Non-functional:

- **Privacy.** Reason and note travel only in the JSON body. No error, log line or exception text holds a sent value. The new code logs nothing and never catches a database exception to print, log or wrap it.
- **Manual effort (`CLAUDE.md` rule 7).** This is the backend half of a one-key answer; the keyboard part is T10. One request carries the whole answer, and either field alone is enough.
- No new dependency, setting, worker, migration or engine change.

## Proposed implementation

### `src/miles/activity/reasons.py` (new)

`set_reason(session, entry_id, *, reason=None, note=None) -> ActivityEntry`:

1. Check the values first, before any SQL. `reason` is null or a `str` in `REASONS`; the note goes through `clean_note`; if both end up null, refuse. A refusal raises `InvalidEntry` with fixed text.
2. Run **one conditional `UPDATE` as the first statement**: `WHERE id = :id AND reason IS NULL AND note IS NULL`, setting exactly `reason` and `note`. `updated_at` follows from the model's `onupdate`. Use `synchronize_session=False`.
3. `rowcount` 1: return the row with `session.get(ActivityEntry, entry_id, populate_existing=True)`, so a copy the session loaded earlier isn't stale.
4. `rowcount` 0: look the id up. Raise `EntryNotFound` if there is none, otherwise `AlreadyAnswered`.

It never commits or rolls back; the docstring says the caller does both. It must not read the row before the update. The `UPDATE` takes SQLite's write lock, so a second writer waits, then tests its `WHERE` against the first one's committed answer.

I checked steps 2 and 3 with a throwaway script: `updated_at` moves, `populate_existing` refreshes a loaded copy, and an answer committed just before the `UPDATE` gives `rowcount` 0.

Rejected:
- *Read, check, then assign on the ORM object.* Two requests can both read null, and the second overwrites the first.
- *An in-process lock.* It doesn't cover a second process, and the conditional update needs none.
- *Putting it in `entries.py`.* A module of its own makes the source guard simple.

### `src/miles/activity/errors.py`

Add `EntryNotFound` and `AlreadyAnswered`, with fixed text and no id or value. Neither subclasses `InvalidEntry`, because the route tells them apart.

### `src/miles/activity/entries.py` and `__init__.py`

- Rename `_clean_note` to `clean_note` (the definition and one call), so the route and `reasons.py` share one rule. No behaviour change.
- Correct the docstrings that say entries are only ever added and that there is one way to write: name `set_reason` as the one exception.

### `src/miles/api/activity.py`

One self-contained block at the end of the file, plus imports:

- `ReasonRequest`, with `extra="forbid"` and two nullable fields. Field validators turn an unknown reason and an `InvalidEntry` from `clean_note` into a `PydanticCustomError` with fixed text. An "after" model validator refuses a body with neither value.
- The route `POST /{entry_id}/reason`: plain `def`, `SessionDep`, and `entry_id` bounded to 1..`MAX_ID` like `before`.
- On success, build the answer with `entry_response` **before** `session.commit()`, then return it. The row and its id are already loaded. Building it afterwards would run another read, and if that failed the client would see an error for an answer that was saved and can't be sent again.
- On `EntryNotFound` or `AlreadyAnswered`, call `session.rollback()` before answering, because an `UPDATE` that matches nothing still holds the write lock. Then use `not_found(...)` or `error_response(409, "already_answered", ...)`.
- Any other failure, such as a locked database, stays a plain 500. The engine's `hide_parameters=True` keeps the note out of that traceback.

Update the `entry_response` docstring: the entry needs its id, so flush or commit first.

### Tests (new files only)

- `tests/test_activity_reasons.py`: the service.
- `tests/test_api_activity_reason.py`: the route. Use the `client` fixture. A `TestClient` built by hand needs `base_url="http://127.0.0.1"`, because #126 is still open.
- `tests/test_activity_append_only.py`: the source guard. It walks the AST of every module in `src/miles/activity` and reports:
  - an import, name or attribute called `update`, `delete`, `merge`, `text`, `setattr` or `bulk_*`, looking at an import's original name so an alias can't hide it
  - an assignment to, or `del` of, an attribute, which is how an ORM row is changed
  - a string outside docstrings that starts with `UPDATE`, `DELETE`, `REPLACE` or `INSERT`, in any case, including the fixed parts of f-strings

  The only exception is in `reasons.py`: the `update` import and exactly one `update(...)` call, whose `.values(...)` keywords are exactly `reason` and `note`. Like `tests/test_activity_imports.py`, it tests itself on made-up modules, one for each forbidden form and one allowed.

### Documentation

- `docs/architecture.md`: the route in "The routes so far"; the one exception in "Write only through `record` or `add_entry`"; `set_reason` (caller commits, or rolls back on refusal); 409 for a lapse; and in "Reading", #228 is no longer "to come".
- `README.md`: the "Activity history" and "Activity route" bullets.
- `docs/TODO.md`: extend the text of the "Merge #126 before #227 and #229" item, without adding #228 to its list (see Open Questions).
- `docs/TESTING_AND_EVALUATION.md`: a new manual section, if the pipeline's later stage doesn't add it.

### Likely conflicts with #227 and #229

| File | Why | How to resolve |
|---|---|---|
| `src/miles/api/activity.py` | each task adds imports and a block at the end | keep every block; merge the imports |
| `docs/architecture.md`, `README.md`, `docs/TODO.md` | the same bullets | keep each task's text |
| `docs/TESTING_AND_EVALUATION.md` | section numbers | renumber the later one |

#227's plan adds `src/miles/activity/lapses.py` and doesn't edit `entries.py`. The source guard also covers that new module, so run it again after merging `main`.

## Acceptance criteria

- [ ] Reason alone, note alone, and both each answer 200 with the full entry and read back the same through `GET /api/activity`. `updated_at` then differs from `created_at` (with a patched clock).
- [ ] A note of 500 characters plus surrounding spaces is stored trimmed. A blank note with a reason stores a null note.
- [ ] A second answer is 409 `already_answered` and leaves the whole row unchanged, including `updated_at`. Covered for a first answer that was a reason only, a note only, and both, and for an identical repeat.
- [ ] A `lapse` entry answers 409 and is unchanged, with and without a note.
- [ ] An unknown id is 404 `not_found`.
- [ ] Each of these is a 422 in the MILES error body, repeats no sent value (tested with a marker) and changes nothing: an empty body object, both values null, a blank note alone, an unknown reason, a lapse cause as a reason, a 501-character note, a note with a NUL or a lone surrogate, a non-string value, an extra field, a body that isn't an object, and an id that is 0, too large or not a number.
- [ ] Comparing the full row before and after, only `reason`, `note` and `updated_at` differ. Other rows are untouched.
- [ ] Race, deterministic: another connection commits an answer just before the `UPDATE` runs (a `before_cursor_execute` listener). The result is `AlreadyAnswered`, and the first answer survives.
- [ ] Race, concurrent: several threads, each with its own session and released by a barrier, answer one entry. Exactly one succeeds, and the stored values are the winner's.
- [ ] `set_reason` doesn't commit: after a rollback the entry has neither value. It returns fresh values when the session had already loaded the entry.
- [ ] After a 404 or 409, another connection with no lock wait can write straight away.
- [ ] When the database refuses the update (a made-up trigger), the formatted traceback and the captured logs don't hold the marker note.
- [ ] The source guard passes on the package and reports every forbidden form in its own tests.
- [ ] Existing tests pass unchanged, `npm run check` passes and CI is green.
- [ ] Permanent docs are updated as listed above.

## Design notes

| Case | Answer |
|---|---|
| stored | 200, the entry (same eleven fields as `GET`) |
| body or id not valid | 422 `validation_failed` |
| no such entry | 404 `not_found` |
| entry has a reason or a note, including every lapse | 409 `already_answered` |

The 422 check comes first, so a bad body for an unknown id is 422. The 409 body says only that the entry already has a reason or a note; it doesn't include the stored answer.

Known limit, unchanged here: a commit that fails because another connection is reading can leave a pooled connection locked (`docs/TODO.md`, from #225). The fix belongs in the engine.

## Assumptions

1. **[behaviour]** ASSUMED: a lapse always answers 409 (because its cause already fills `reason`, and §3.5 gives 409 for that). A lapse logged without a note therefore can't get one later.
2. **[behaviour] [data]** ASSUMED: an entry recorded with only a reason, or only a note, can't have the other added (because the scope allows the pair to be set once, on an entry with neither).
3. **[behaviour]** ASSUMED: repeating the identical answer is a 409, not a 200 (because the issue says a second answer is a 409). A client whose first reply was lost sees a 409 although its answer was saved.
4. **[behaviour]** ASSUMED: an unknown field in the body is a 422 (because an answer can be given only once, so a misspelt `note` would otherwise lose the owner's words for good). The error's `loc` names the unknown field, as the existing error rules do, but never its value.
5. **[behaviour]** ASSUMED: an id outside 1 to SQLite's largest integer, or not a number, is a 422 and not a 404 (because `before` on the same router works that way).
6. **[behaviour]** ASSUMED: the 409 code is `already_answered` (because the scope names none).
7. ASSUMED: the source guard covers `miles.activity` only (because the issue and hazard 33 name that package). It is a source check, not a database guarantee.

## Open Questions

None. One was decided before the build:

1. **[security]** #126 (the Host check) is still open. Without it, a website using DNS rebinding could read an answer back, or use up an entry's only answer. Should this PR wait for it to merge? **Decided by the orchestrator: no.** #227 and #229, which create entries over HTTP, are held until #126 merges, so until then there is no entry for this route to expose or answer. The "Merge #126 before #227 and #229" item in `docs/TODO.md` doesn't gain #228. Its text now says that #126 also protects this route's one-time answers.
