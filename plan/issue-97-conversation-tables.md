# Conversation and message tables, reading pages and deleting (issue #97, epic #17 task T12)

## Problem statement

MILES chat (ML-16, epic #17) has nowhere to keep what the owner and MILES say. The conversation service (T13, #98), the chat routes (T14, #99) and the Chat section all read or write a stored conversation, and none of it exists yet.

This PR adds the storage and the two operations that need no Claude call:

- two tables, `conversation` and `message`, with one Alembic revision;
- in `miles.ai.conversation`: find the current conversation, read its messages a page at a time, and delete a conversation with its messages.

Nothing calls these yet and nothing writes a row outside tests, so the change is additive.

The source of truth is `plan/epics/issue-17-miles-chat-core/scope.md` §3.3 (`conversation`, `message`, "Migrations") and §3.6 ("Other operations", "One conversation in the UI"). Where this plan and the scope disagree on a column, the scope wins. Where the scope's description of the code is older than `main` (it was written at `d2b2549`, before any table existed), the code on `main` wins: this plan follows `src/miles/db/ai_call.py`, `src/miles/db/calendar.py`, `src/miles/db/systems.py` and their tests as they are today.

**Owner decision, 2026-12-19: there is one endless conversation.** This plan stores and deletes exactly what the issue and scope say. It adds no list of past conversations, no titles and no "new conversation" operation.

## Requirements

### Functional

1. A new module `src/miles/db/conversation.py` defines two table models, `Conversation` (`conversation`) and `Message` (`message`), with exactly the columns in "Design notes".
2. Both subclass `MilesModel`, give `__tablename__`, and set `{"sqlite_autoincrement": True}` in `__table_args__`, so a deleted row's id is never given to a new row.
3. `conversation` has no columns beyond the base ones.
4. `message.conversation_id` is a foreign key to `conversation.id` with `ON DELETE CASCADE`.
5. `message.client_token` is unique when present: any number of rows may have none, and no two rows may share one.
6. Fixed-value columns (`role`, `reply_status`, `outcome`) are plain text with a named `CHECK` each (the `_one_of` pattern). The allowed values are module-level tuples that T13 and T14 import.
7. The column rules by role are enforced by named `CHECK` constraints (see "Design notes"): owner-only columns are empty on a MILES message, MILES-only columns are empty on an owner message.
8. `context_headings` is a JSON list of strings.
9. `miles.db.conversation` is imported in `src/miles/db/models.py`.
10. One Alembic revision, chained on the single head of `origin/main` when it is written (`7353c1d58eb8`, "calendar tables", confirmed on 2026-12-19 at `450e246`), creates the two tables and their indexes. Its `downgrade` removes exactly those.
11. A new module `src/miles/ai/conversation.py` provides:
    - `current_conversation_id(engine)`: the highest conversation id, or `None` when there is none.
    - `read_messages(engine, conversation_id, *, before=None, limit=PAGE_SIZE)`: one page of that conversation's messages. With no `before` it is the newest page. `before` is a message id; the page then holds the newest messages with a smaller id. `PAGE_SIZE` is 50 (starting value).
    - `delete_conversation(engine, conversation_id)`: removes the conversation and all its messages, and commits.
12. Reading returns every stored message of the conversation, whatever its role, `reply_status` or `outcome`. Leaving failed and pending messages out of the history sent to Claude is T13's job.
13. Deleting a conversation leaves every `ai_call` row untouched.

### Non-functional

- **Privacy (hard rule 1).** `message.text` is the owner's private words. Nothing in this PR logs, prints or puts message text, a `client_token` or headings into an exception. `ConversationNotFound` carries only the id. The app engine already has `hide_parameters=True`. Tests use invented text only, and nothing from `private/`.
- **Rules stay deterministic (hard rule 2).** No AI is involved; the operations are plain queries.
- **Build only what is stated (hard rule 3).** No send, retry, sweep, route, question table, conversation list, title, search, export, or setting.
- **Layering.** `miles.db.conversation` imports only `sqlalchemy`, `sqlmodel`, the standard library and `miles.db.base` (`tests/test_db_imports.py`). `miles.ai.conversation` imports from MILES only `miles.db` (`tests/test_ai_imports.py`): no FastAPI, no `miles.api`, no settings needed.
- **Sessions.** Each function takes the `Engine`, opens one short `Session` and closes it before returning. Only `delete_conversation` writes, and it commits explicitly. Nothing relies on a session committing by itself.
- **Safety of the migration.** Migrations run on the real database at every start with no backup. The revision only creates two new tables and their indexes; it touches no existing table or row. The executor generates it with `MILES_DB_PATH` set to a temporary file.
- **Performance.** A page is one indexed query (`ix_message_conversation_id`, which SQLite orders by row id inside each conversation) that reads at most `limit + 1` rows, however long the conversation is.
- **Manual steps (hard rule 7).** None. The tables appear at the next start through `migrate_to_head`. There is no UI here, so the keyboard-first rule, `docs/design.md` and accessibility don't apply. Delete's confirmation belongs to the later route and Chat section tasks of this epic.
- `pyproject.toml` and `uv.lock` must not appear in the diff. `npm run check` passes.

## Proposed implementation

### Files

| File | Change |
|---|---|
| `src/miles/db/conversation.py` | New. The two models and the value tuples. |
| `src/miles/db/models.py` | Import `conversation`; one more clause in the docstring. |
| `src/miles/migrations/versions/<id>_conversation_and_message_tables.py` | New, autogenerated, then read. |
| `src/miles/ai/conversation.py` | New. `PAGE_SIZE`, `ConversationNotFound`, `MessagePage`, the three functions. |
| `tests/test_db_conversation.py` | New. Schema, constraint and revision tests. |
| `tests/test_ai_conversation.py` | New. Current conversation, paging and delete tests. |
| `tests/test_db_base.py` | `test_registry_registers_exactly_the_known_tables`: add `conversation` and `message`. |
| `tests/test_db_migrate.py` | `test_second_call_changes_nothing`: add the two names to the sorted list. |
| `tests/test_db_systems.py` | The `expected \|= {...}` table set near line 274: add the two names. |
| `docs/architecture.md` | "Model registry": name the two tables and their module (one clause). |
| `README.md` | One new "Conversation tables." bullet after "Calendar tables." in "Backend conventions". |
| `docs/TODO.md` | Two existing entries get a clause each (id reuse; backup). See "Documentation". |
| `docs/TESTING_AND_EVALUATION.md` | Only the expected values that the new head and the two new tables make wrong. See "Documentation". |

No other file changes. In particular `src/miles/ai/context.py` and `documents.py` (#96, PR #212), the AI service module (#92), `src/miles/api/`, `frontend/` and `.claude/` are not touched.

### Approach

1. Write `src/miles/db/conversation.py` in the style of `ai_call.py` and `calendar.py`: module docstring, value tuples, the private `_one_of` helper (copied, as `calendar.py` did), `__table_args__` with named checks and the autoincrement dict last.
2. Add the import to `models.py`: `from miles.db import ai_call, base, calendar, conversation, systems  # noqa: F401`.
3. Set `MILES_DB_PATH` to a temporary file, run `npm run alembic -- upgrade head`, then `npm run alembic -- revision --autogenerate -m "conversation and message tables"`. Read the result against "Design notes":
   - `conversation` is created before `message`;
   - both have `sqlite_autoincrement=True`;
   - both foreign keys carry `ondelete="CASCADE"` and their convention names;
   - all six checks, the unique constraint and the two indexes are there;
   - `context_headings` is `sa.JSON(none_as_null=True)`, nullable;
   - `downgrade` drops the two indexes, then `message`, then `conversation`;
   - the header matches `7353c1d58eb8_calendar_tables.py`.
   The message must stay "conversation and message tables": `tests/test_db_ai_call.py` and `tests/test_db_calendar.py` find their own revision by the words "ai_call" and "calendar" in the message and expect exactly one match.
4. Write `src/miles/ai/conversation.py`, following `src/miles/ai/budget.py` for how a service function uses the engine (`with Session(engine) as session:`).
5. Write the tests, update the three pinned table lists and the docs.
6. **Before opening the PR, and again immediately before merge**, do the single-head check below.

### The single-head check (must be done right before merge)

Two heads on `main` stop MILES from starting, and CI only sees the clash when the branch contains the latest `main`.

- **Known risk today:** PR #217 (`feat/issue-179-task-tables`, revision `eefb818b2246`) is open and also chains on `7353c1d58eb8`. Whichever of the two merges second must be re-pointed.
- Steps, every time: `git fetch origin`, bring the branch up to date with `origin/main`, then run `npm run alembic -- heads`. It must print exactly one line.
- If it prints two: set this revision's `down_revision` (and the "Revises:" line in its docstring) to the head that came from `main`. Nothing else in the revision changes, because these tables depend on no other epic's tables. Don't create a merge revision.
- After re-pointing, the pinned lists in `tests/test_db_base.py`, `tests/test_db_migrate.py` and `tests/test_db_systems.py` will have conflicted as text with the other PR's names: keep both sets. Update the head id in `docs/TESTING_AND_EVALUATION.md` to this revision's id again.
- Then run `npm run check`; `test_single_head_and_base` and `test_every_registered_model_has_a_revision` must pass.
- If `main` moves again between this check and the merge, repeat it.

### Key decisions

- **Module names.** Tables in `miles.db.conversation` (table models must stay in `miles.db`), operations in `miles.ai.conversation`, the file the issue names and the one T13 extends with send, retry and the sweep.
- **Value tuples** exported from the table module: `ROLES = ("owner", "miles")`, `REPLY_STATUSES = ("pending", "answered", "failed")`, `OUTCOMES = ("ok", "truncated", "refused")`.
- **Role rules live in the database**, as two named checks, rather than only in tests. The acceptance criterion allows either; a check also protects against a later writer (T13, #9, #73) getting it wrong, and it matches `ck_calendar_event_time_shape`.
- **`reply_to_id` also cascades.** It is a foreign key to `message.id` with `ON DELETE CASCADE`, so a reply can't outlive the owner message it answers and deleting a conversation never depends on the order SQLite removes rows in.
- **Both foreign key columns are indexed** (`index=True`), as every foreign key in `systems.py` and `calendar.py` is. Paging uses the `conversation_id` index; T13 finds a reply by `reply_to_id`.
- **`client_token` uses `Field(unique=True)`.** SQLite's unique constraint ignores nulls, which is exactly "unique when present". It gets the convention name `uq_message_client_token`; no partial index is needed.
- **`context_headings` is `JSON(none_as_null=True)` and nullable**, so Python `None` on an owner message is a real SQL `NULL` (which the role checks can test) and never the JSON text `null`. An empty list is a valid value for a MILES message. As with the systems tables, assign a new list; never change one in place.
- **Functions take the engine**, like `miles.ai.budget` and as the README's service-package rule says ("takes a `Settings` and an `Engine`"). T13 must use short transactions on the engine anyway, so the whole module has one style.
- **A page is returned oldest first**, with `older_before` telling the caller how to get the page before it. That is the order a chat shows, so no caller has to reverse it.
- **Unknown ids raise `ConversationNotFound`** (a `LookupError`) from both `read_messages` and `delete_conversation`, so #99 can map one type to `not_found`.
- **Delete relies on the cascade.** One `DELETE` on `conversation`; SQLite removes the messages because the app engine turns foreign keys on for every connection. A test deletes through the real engine and counts the messages.

### Alternatives rejected

| Rejected | Why |
|---|---|
| A list of past conversations, titles, a "new conversation" operation | Owner decision of 2026-12-19 and scope §3.6: one conversation; not asked for. |
| Python `Enum` columns | The repo's pattern is text plus a named `CHECK` (README, "Call log table"). |
| A `CHECK` listing the allowed `failure_code` values | The codes belong to the AI service and T13 (§3.9), and `interrupted` is added by T13. A list here would need a migration for every new code. `ai_call.error_type` is unchecked for the same reason. |
| A unique constraint on `reply_to_id`, or checks on text length or emptiness | Not asked for; the service (T13) owns those rules. |
| Functions that take a `Session` | The route for sending can't hold a session (§3.6), and mixing both styles in one module invites a commit being forgotten. |
| Offset paging (`page=2`) | A new message would shift every page; paging by message id is stable and is what the issue asks for. |
| Returning plain dataclasses copied from each row | Ten fields copied for no gain yet; `Message` rows read in a closed session are plain loaded objects (no relationships, nothing lazy). T14 defines its own response models. |
| Deleting messages explicitly before the conversation | The issue specifies `ON DELETE CASCADE`; a second code path would hide a missing cascade instead of testing it. |
| A merge revision if two heads appear | The README rule is to re-point `down_revision`; a merge revision adds a file for nothing. |

### Documentation

Edits to shared documents are kept to single clauses or lines, because #92, #96 (PR #212) and PR #217 edit the same files.

- `docs/architecture.md`, "Model registry": add "`conversation` and `message`, MILES chat's stored conversation, in `miles.db.conversation`".
- `src/miles/db/models.py` docstring: the same clause.
- `README.md`, "Backend conventions": one bullet, "**Conversation tables.**", stating: where the tables and the operations live; that deleting a conversation removes its messages through `ON DELETE CASCADE` and leaves `ai_call` alone; which columns belong to which role and that the database checks it; that `failure_code` is set exactly when `reply_status` is `failed`; that message text must never be logged; that a later `batch_alter_table` must pass `sqlite_autoincrement=True` again.
- `docs/TODO.md`: in "Decide on id reuse…", add that `conversation` and `message` (#97) use `AUTOINCREMENT`. In "Decide on a backup…", add that the conversation tables exist since this PR but nothing writes them until #98, so the decision is due before #98 merges.
- `docs/TESTING_AND_EVALUATION.md`: line 377 says the expected ids and table lists are those of the latest revision and must be updated when one is added. Update only those expected values (the head id `7353c1d58eb8` where it means "the current head", the table lists and the table counts). Do this in one commit after the final update from `main`, so a conflict with PR #217 is resolved once. A new manual testing section for this PR, if the pipeline's Summarize stage wants one, follows §23's shape.

## Acceptance criteria

- [ ] `src/miles/db/conversation.py` exists with the two models, exactly the columns and constraints in "Design notes", and nothing more.
- [ ] `miles.db.models` imports it.
- [ ] Exactly one new revision, chained on the single head of `origin/main`; `npm run alembic -- heads` prints one line; `tests/test_migrations_layout.py` passes unchanged (one head and one base, every model has a revision, downgrade to `base` leaves only `alembic_version`).
- [ ] The single-head check was repeated after the last update from `main`, immediately before merge, and the PR says so.
- [ ] The pinned lists in `tests/test_db_base.py`, `tests/test_db_migrate.py` and `tests/test_db_systems.py` include `conversation` and `message`.
- [ ] `tests/test_db_conversation.py`, against a database migrated by the real revisions (`migrate_to_head`, never `create_all`), shows:
  - [ ] each table's columns and nullability equal the tables below;
  - [ ] check, unique, foreign key and index names equal the names below, and both foreign keys report `ON DELETE CASCADE`;
  - [ ] each table's stored SQL contains `AUTOINCREMENT`;
  - [ ] a deleted conversation's id is not reused, including after the table is emptied; the same for a message;
  - [ ] an owner message and a MILES message round-trip through a new session: `context_headings` comes back as the same list (also for `[]`), `advisory` as a `bool`, and an owner message's `context_headings` is SQL `NULL`;
  - [ ] a second message with the same `client_token` raises `IntegrityError`, in the same and in another conversation, and the error's text doesn't contain the message text or the token; several messages with no token are accepted;
  - [ ] every listed `role`, `reply_status` and `outcome` is accepted and an unknown one refused;
  - [ ] the role rules: an owner message is refused with no `reply_status`, or with any of `reply_to_id`, `advisory`, `outcome`, `context_headings` set; a MILES message is refused with any of `client_token`, `reply_status`, `failure_code` set, or with any of `reply_to_id`, `advisory`, `outcome`, `context_headings` missing (one parametrised case per column);
  - [ ] `failure_code`: refused on a `pending` or `answered` message, required on a `failed` one;
  - [ ] a message with an unknown `conversation_id` or `reply_to_id` is refused;
  - [ ] a raw `DELETE` of a conversation removes its messages and no other conversation's; a raw `DELETE` of an owner message removes its reply;
  - [ ] downgrading this revision removes exactly `conversation` and `message`, and upgrading brings them back.
- [ ] `tests/test_ai_conversation.py` shows:
  - [ ] `current_conversation_id` is `None` on an empty database and the highest id otherwise;
  - [ ] paging: for a conversation of 0, 1, 49, 50, 51, 100 and 120 messages (with another conversation's messages interleaved by id), following `older_before` until it is `None` returns every message of that conversation exactly once and none of the other's; every page but the oldest has exactly `PAGE_SIZE` messages; each page is in ascending id order and every id in an older page is smaller than every id in a newer one; the last page's `older_before` is `None` (no empty trailing page at exact multiples of 50);
  - [ ] messages added after the first page was read don't change any older page;
  - [ ] failed, pending and answered owner messages and MILES replies are all returned;
  - [ ] a smaller `limit` is honoured; a `limit` below 1 or above `PAGE_SIZE`, or a `before` below 1, raises `ValueError`;
  - [ ] `read_messages` and `delete_conversation` raise `ConversationNotFound` for an unknown id, and its text holds no message text;
  - [ ] `delete_conversation` removes the conversation and all its messages (owner messages with replies), is committed (checked through a new session), leaves another conversation and its messages alone, and leaves the `ai_call` rows identical, column for column;
  - [ ] after deleting the only conversation, `current_conversation_id` is `None`, and the next conversation created has a higher id than the deleted one;
  - [ ] the returned `Message` objects are readable after the function returns.
- [ ] `tests/test_ai_imports.py` and `tests/test_db_imports.py` pass unchanged.
- [ ] No send, retry, sweep, route, `question` table, conversation list, setting or dependency change is in the diff.
- [ ] Permanent documentation updated as listed under "Documentation".
- [ ] Tests written and passing; `npm run check` passes; CI green.

## Design notes

### `conversation`

Only `id`, `created_at`, `updated_at` from `MilesModel`. `__table_args__ = {"sqlite_autoincrement": True}`. The current conversation is the row with the highest id.

### `message`

| Column | Python type | Null | Notes |
|---|---|---|---|
| `conversation_id` | `int` | no | `Field(foreign_key="conversation.id", ondelete="CASCADE", index=True)` |
| `role` | `str` | no | `owner` or `miles` |
| `text` | `str` | no | Plain text, as typed or as returned. No default |
| `client_token` | `str \| None` | yes | `Field(default=None, unique=True)`. Owner only, optional |
| `reply_status` | `str \| None` | yes | Owner only, required there |
| `failure_code` | `str \| None` | yes | Owner only; set exactly when `reply_status` is `failed` |
| `reply_to_id` | `int \| None` | yes | `Field(default=None, foreign_key="message.id", ondelete="CASCADE", index=True)`. MILES only, required there |
| `advisory` | `bool \| None` | yes | MILES only, required there |
| `outcome` | `str \| None` | yes | MILES only, required there |
| `context_headings` | `list[str] \| None` | yes | `Field(default=None, sa_type=JSON(none_as_null=True))`. MILES only, required there; may be `[]` |

If the installed SQLModel refuses `ondelete` on a non-nullable `Field`, use `sa_column=Column(ForeignKey("conversation.id", ondelete="CASCADE"), nullable=False, index=True)` and check the generated names are unchanged.

Names in the database:

| Kind | Name |
|---|---|
| Foreign keys | `fk_message_conversation_id_conversation`, `fk_message_reply_to_id_message` |
| Unique | `uq_message_client_token` |
| Indexes | `ix_message_conversation_id`, `ix_message_reply_to_id` |
| Primary keys | `pk_conversation`, `pk_message` (in the model and revision only; with `AUTOINCREMENT` SQLite stores the key inline) |
| Checks | `ck_message_role_valid`, `ck_message_reply_status_valid`, `ck_message_outcome_valid`, `ck_message_owner_columns`, `ck_message_miles_columns`, `ck_message_failure_code_when_failed` |

The checks (the names given to `CheckConstraint` are the part after `ck_message_`):

```sql
-- role_valid
role IN ('owner', 'miles')

-- reply_status_valid
reply_status IS NULL OR reply_status IN ('pending', 'answered', 'failed')

-- outcome_valid
outcome IS NULL OR outcome IN ('ok', 'truncated', 'refused')

-- owner_columns
role <> 'owner' OR (reply_status IS NOT NULL AND reply_to_id IS NULL
  AND advisory IS NULL AND outcome IS NULL AND context_headings IS NULL)

-- miles_columns
role <> 'miles' OR (client_token IS NULL AND reply_status IS NULL
  AND failure_code IS NULL AND reply_to_id IS NOT NULL AND advisory IS NOT NULL
  AND outcome IS NOT NULL AND context_headings IS NOT NULL)

-- failure_code_when_failed
(failure_code IS NOT NULL) = (reply_status IS NOT NULL AND reply_status = 'failed')
```

Every term is an `IS NULL` test or is guarded by one, so no check can evaluate to `NULL` and pass by accident.

### `miles.ai.conversation`

```python
PAGE_SIZE = 50
"""Messages in a page. A starting value."""


class ConversationNotFound(LookupError):
    """No conversation has this id. Holds the id only."""


@dataclass(frozen=True)
class MessagePage:
    messages: list[Message]
    """Oldest first."""

    older_before: int | None
    """Pass as `before` to read the page before this one; None when there is none."""


def current_conversation_id(engine: Engine) -> int | None: ...


def read_messages(
    engine: Engine,
    conversation_id: int,
    *,
    before: int | None = None,
    limit: int = PAGE_SIZE,
) -> MessagePage: ...


def delete_conversation(engine: Engine, conversation_id: int) -> None: ...
```

- `current_conversation_id`: `SELECT max(id) FROM conversation`.
- `read_messages`: validate `limit` (1 to `PAGE_SIZE`) and `before` (`None` or at least 1) first, raising `ValueError`. In one session: raise `ConversationNotFound` if the conversation doesn't exist; select messages `WHERE conversation_id = :id` (`AND id < :before` when given) `ORDER BY id DESC LIMIT :limit + 1`. If `limit + 1` rows came back there is an older page: drop the extra row. Reverse to ascending. `older_before` is the smallest id in the page when there is an older page, otherwise `None`. An existing conversation with no (more) messages gives `MessagePage([], None)`.
- Order is by `id` only, never by `created_at`: ids are unique and, with `AUTOINCREMENT`, only grow, so the order is total and never changes.
- `delete_conversation`: in one session, `DELETE FROM conversation WHERE id = :id`; if no row was removed, raise `ConversationNotFound` (nothing to roll back); otherwise `session.commit()`.
- The module docstring says that T13 adds send, retry and the sweep here, and that message text must never be logged.

### Edge cases

- **Older conversations.** With one endless conversation there is normally at most one row. The tables still allow several (scope §3.6), and "current" is simply the highest id, so if an older one ever exists it becomes current after the newest is deleted. Nothing lists them.
- **Deleting while a reply is pending.** Not refused here. T13's second transaction must cope with its owner message having been deleted; #99 decides whether the route refuses. Noted for those tasks.
- **Foreign keys off.** The cascade needs `PRAGMA foreign_keys=ON`, which `create_db_engine` sets on every connection. Alembic runs with them off, which doesn't matter: this revision moves no rows.
- **`sqlite_sequence`** stays after a downgrade, as the README already notes.
- **Returned rows are detached.** They can be read but not lazily refreshed; callers that want to change a message load it in their own session.

### Assumptions

- ASSUMED: the role rules are enforced by `CHECK` constraints, not only by tests (because the issue allows either, and the database is the only place that covers every later writer).
- ASSUMED: on a MILES message `reply_to_id`, `advisory`, `outcome` and `context_headings` are all required, and on an owner message `reply_status` is required (because scope §3.3 describes each as a property of that role's messages, and in v0 every MILES message answers an owner message). A later feature that lets MILES speak first needs a migration.
- ASSUMED: `client_token` is optional on an owner message (because the scope says "unique when present", and #73's spoken input may have none).
- ASSUMED: `failure_code` is set exactly when `reply_status` is `failed`, enforced by a check, so T13's retry must clear it when it sets `pending` again (because the scope says "set when `failed`").
- ASSUMED: the database doesn't list the allowed `failure_code` values (because the codes are owned by the AI service and T13, and a list would need a migration for each new code).
- ASSUMED: `reply_to_id` is a foreign key to `message.id` with `ON DELETE CASCADE`, and both foreign key columns are indexed (because a reply is meaningless without its question, deleting must never be refused by row order, and every foreign key on `main` is indexed).
- ASSUMED: the three functions take an `Engine` and open their own short session (because the issue allows "an engine or session", `miles.ai.budget` and the README's service rule use the engine, and T13 must).
- ASSUMED: a page is returned oldest first with an `older_before` cursor, and `limit` may be 1 to `PAGE_SIZE` (because that is display order, and an upper bound stops a later route from reading a whole conversation in one request).
- ASSUMED: an unknown conversation id raises `ConversationNotFound` from read and delete (because §3.9 has a `not_found` code for it and a typed error is what a route can map).
- ASSUMED: reading returns `Message` table objects, not separate value types (because nothing needs another shape yet; T14 defines the HTTP shape).
- ASSUMED: nothing here creates a conversation or a message (because creation is step 3 of sending, which is T13); tests insert rows directly.
- ASSUMED: this task goes ahead before the backup decision in `docs/TODO.md`, which names T12 (because no code writes a conversation until #98; the entry is updated to say the decision is due before #98 merges, and it is flagged for the owner below).
- ASSUMED: the README gets one bullet and `docs/TESTING_AND_EVALUATION.md` only corrected expected values (because each earlier table PR did the same, and parallel PRs edit both files).

## Open Questions

None blocks the build. For the owner, when convenient:

1. **Backup before conversations are stored.** `docs/TODO.md` asks for a decision before conversations are stored. This PR adds empty tables only; the first writer is #98. Should #98 wait for a backup (#40), or go ahead?
2. **Strict role rules.** A MILES message must answer an owner message (`reply_to_id` required). Fine for v0; say so if MILES should be able to speak first sooner than #9 or #73.
