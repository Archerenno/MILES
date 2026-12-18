# Conversation and message tables (PR #221, issue #97, task T12 of epic #17)

Plan: `plan/issue-97-conversation-tables.md`. Reviewed at `be7e802`: approved in one round, with no declined round.

## 1. Criticality
Criticality: med

- Technical risk: med. This is an additive migration: it creates two empty tables and touches no existing table or row. Nothing writes a message until #98, so the stored format holds no real data yet and can still be changed cheaply. The main risk is at merge time: if another revision lands on the same parent, MILES won't start (§5.1). Reverting loses no data, but a database that has already been upgraded must be downgraded first, or the older code refuses to start (§4).
- Design decisions: low. Nobody can see or use this yet. The choices in §3 only take effect when chat works.
- Considered higher: high, because this sets the format that will hold the owner's private conversations. It doesn't apply: the rubric excludes a format that holds no real data yet, and no data would be lost by reverting. #98, which first stores real messages, should be rated afresh.
- Criteria resting only on testing-table rows: none

## 2. What was built

**Somewhere to keep the chat.** MILES chat had nowhere to store what the owner and MILES say. MILES now creates two tables at its next start. One has a row per conversation, the other a row per message (`src/miles/db/conversation.py` and revision `fcd812f39f71`). An owner message records whether its reply is pending, answered or failed, and why it failed. It can also carry a token, so a message sent twice by accident is stored once. A MILES message records which owner message it answers, whether it is only advice, how the answer ended, and which parts of the system document it was given.

**The database guards the data itself.** A message with the wrong details for its sender is refused, such as a MILES reply that answers nothing. These checks are in the database and not only in code, so every later feature that writes messages is covered.

**Reading back a long chat.** One endless conversation can become very long, so it is read in pages of 50, newest page first, with each page in reading order. Pages are found by message number, not by position, so a message that arrives while the owner scrolls back can't make another one repeat or disappear (`read_messages` in `src/miles/ai/conversation.py`).

**Deleting a conversation.** One operation removes a conversation and all its messages. The Claude call log, which holds costs but no text, stays, so deleting a chat never changes the spending total. A deleted conversation's number is never reused, so an old reference can't point at a new chat.

**Compared with the plan.** Built as planned, with no divergence found. There is no sending, retry, web address, screen or list of past conversations; those are later tasks or were ruled out. Nothing in the app calls the new code yet.

## 3. Design decisions

None changes what the owner experiences today. These take effect once chat works, largest first.

### 3.1 Every MILES message must answer an owner message
- **Component:** stored chat, which is core to MILES chat.
- **Before and after:** there was no stored chat. In v0, MILES can reply but can't start a conversation, for example with a reminder. Allowing that later needs a small migration.
- **Who chose:** the planner, as an `ASSUMED:`, from the scope's description. The alternative was to leave the link optional. This is an open owner question (§5.3).

### 3.2 Deleting a chat is permanent and keeps the cost log
- **Component:** deleting a conversation, a secondary action.
- **Before and after:** there was nothing to delete. Later, deleting removes the text for good, with no undo, while spending totals stay right. The confirmation step belongs to the later screen.
- **Who chose:** the issue.

### 3.3 One endless conversation
- **Component:** the chat's basic structure.
- **Before and after:** the newest conversation is always the current one. There are no titles and no list of old chats.
- **Who chose:** the owner, on 2026-12-19. This PR only follows that decision.

## 4. Technical notes

- **Reverting after a start needs one extra step.** Once MILES has started with this version, its database is marked with the new revision. Older code doesn't know that mark and stops with `Can't locate revision`. Run `npm run alembic -- downgrade <parent revision>` before reverting. That removes the two tables, so from #98 on it would also delete the stored chat.
- **Deletion depends on a database setting.** Messages go with their conversation because SQLite enforces links, which MILES turns on for every connection. Another tool that deletes a conversation with links off would leave private messages behind. The tests delete through the app's own connection.
- **A reply can point into another conversation.** The database checks that the answered message exists, not that it is in the same conversation. If the send code got this wrong, a reply would show in one chat and silently disappear when the other chat was deleted. The reviewer raised it for #98; §6.1 drafts the follow-up.
- **Failure codes aren't listed in the database.** #98 and the AI service own them, and a list would need a migration for each new code. A mistyped code would be stored, so the code that writes it must use constants.
- **Retry must clear the failure code.** The code is allowed only while a message is marked failed, so #98 must clear it when it sets the message back to pending, or the save is refused.
- **Message text stays out of errors.** The "not found" error holds only the conversation's number, and the app's connection hides values in database errors.
- **Later table rebuilds** must pass `sqlite_autoincrement=True` again, or deleted numbers could be reused. The README says so.
- No dependency was added. CI passed on `be7e802`.

## 5. Check before merging

### 5.1 Merge hazard: exactly one Alembic head
Revision `fcd812f39f71` follows `7353c1d58eb8`. PR #217, from another session, adds `eefb818b2246` after the same parent. If both merge unchanged, there are two heads and **MILES won't start**. CI doesn't see the clash unless the branch contains the latest `main`.

Just before merging:
1. Bring the branch up to date with `origin/main` and run `npm run alembic -- heads`. It must print exactly one revision.
2. If it prints two, point `down_revision` and the "Revises:" line in this revision at the head from `main`. Don't add a merge revision.
3. Keep both PRs' table names in `tests/test_db_base.py`, `tests/test_db_migrate.py` and `tests/test_db_systems.py`. Correct the expected ids, table lists and counts in `docs/TESTING_AND_EVALUATION.md` and in §7 below.
4. Run `npm run check`. If `main` moves again before the merge, repeat from step 1.

### 5.2 Testing section number
The next free section in `docs/TESTING_AND_EVALUATION.md` on `main` is 25, but PR #212 is expected to take it first. Recheck the number at merge.

### 5.3 Open owner questions (neither blocks this PR)
1. **Should #98 wait for a database backup (#40)?** MILES upgrades its database at every start without a copy. That is harmless while these tables are empty. From #98 on they hold conversations that can't be rebuilt.
2. **Is it fine that every MILES message must answer an owner message in v0?** See §3.1.

## 6. Proposed doc changes

Drafted here, for Finish & Cleanup to apply. This branch already updates the README, `docs/architecture.md`, two entries in `docs/TODO.md` and the expected values in the existing testing sections.

### 6.1 `docs/TODO.md`, under "Chat core (ML-16)"

```markdown
- **T13 (#98): keep a reply in the same conversation as the message it answers.** The database checks that `message.reply_to_id` points to an existing message, not that both have the same `conversation_id`. A reply linked across conversations would be stored, and would disappear when the other conversation is deleted. Take the reply's `conversation_id` from the owner message in the send code, with a test. (From PR #221's review.)
- **T13 (#98) and T14 (#99): deleting a conversation while a reply is pending.** `delete_conversation` doesn't refuse it. When the reply arrives, the send code must cope with its owner message being gone. #99 decides whether the route refuses the delete. (From PR #221.)
- **Owner to confirm: every MILES message must answer an owner message in v0.** The database refuses one that doesn't, so letting MILES speak first needs a migration. (From PR #221.)
```

The backup question is already in `docs/TODO.md` ("Decide on a backup before MILES holds data that can't be rebuilt").

### 6.2 `docs/TESTING_AND_EVALUATION.md`

Add §7 as a new section, "Manual Conversation Storage Testing (dev/test-only)", with its line in the Contents list. Number it as in §5.2, and drop the Verified column as the other sections do. It doesn't replace any existing rows.

## 7. Manual testing for this branch

Run everything in Git Bash on Windows from the worktree root, after `npm run setup`. The app doesn't need to be running; row 9 starts and stops its own copy on port 8821, which must be free. All data is invented and lives in `$TEMP/miles-pr221`, never in a real database. Run this block once; it must end with `ready`.

```bash
W="$(cygpath -m "$TEMP")/miles-pr221"
rm -rf "$W" && mkdir -p "$W"

cat > "$W/env.sh" <<EOF
cd "$(cygpath -m "$PWD")"
W="$W"
unset VIRTUAL_ENV
export MILES_DB_PATH="\$W/db/miles.db" MILES_PRIVATE_DIR="\$W/private" MILES_PORT=8821
py() { .venv/Scripts/python "\$@"; }
EOF

cat > "$W/tables.py" <<'EOF'
# Every table in the database, and whether its definition says AUTOINCREMENT.
import os, sqlite3
db = sqlite3.connect(os.environ["MILES_DB_PATH"])
for name, sql in db.execute("SELECT name, sql FROM sqlite_master WHERE type='table' ORDER BY name"):
    print(name, "AUTOINCREMENT" in sql)
EOF

cat > "$W/chat.py" <<'EOF'
# Stores invented messages through the app's own engine.
# Usage: python chat.py paging|growing|rules|delete|errors
import sys
from sqlalchemy import text
from sqlmodel import Session
from miles.ai.conversation import current_conversation_id, delete_conversation, read_messages
from miles.config import load_settings
from miles.db import create_db_engine
from miles.db.conversation import Conversation, Message
from miles.db.migrate import migrate_to_head

settings = load_settings()
migrate_to_head(settings)
engine = create_db_engine(settings)

def add(row):
    with Session(engine) as session:
        session.add(row)
        session.commit()
        return row.id

def question(chat, **values):
    base = {"conversation_id": chat, "role": "owner", "text": "Invented question", "reply_status": "answered"}
    return Message(**(base | values))

def answer(chat, to, **values):
    base = {"conversation_id": chat, "role": "miles", "text": "Invented answer", "reply_to_id": to,
            "advisory": False, "outcome": "ok", "context_headings": []}
    return Message(**(base | values))

def attempt(label, action):
    try:
        action()
        print(label, "-> accepted")
    except Exception as error:
        print(label, "->", getattr(error, "orig", None) or f"{type(error).__name__}: {error}")

def count(table):
    with engine.connect() as connection:
        return connection.scalar(text(f"SELECT count(*) FROM {table}"))

def pages(chat, limit, between=lambda: None):
    found, before = [], None
    while True:
        page = read_messages(engine, chat, before=before, limit=limit)
        found.append([message.id for message in page.messages])
        before = page.older_before
        if before is None:
            return found
        between()

def paging():
    print("current:", current_conversation_id(engine))
    other, chat = add(Conversation()), add(Conversation())
    print("current:", current_conversation_id(engine))
    mine = []
    for _ in range(120):
        mine.append(add(question(chat)))
        add(question(other))
    found = pages(chat, 50)
    print("page sizes:", [len(page) for page in found])
    print("each message once, in order:", [i for page in reversed(found) for i in page] == mine)

def growing():
    chat = add(Conversation())
    for _ in range(6):
        add(question(chat))
    print("while messages arrive:", pages(chat, 2, between=lambda: add(question(chat))))
    print("read again:", pages(chat, 2))

def rules():
    chat = add(Conversation())
    first = add(question(chat, client_token="token-1"))
    attempt("answer", lambda: add(answer(chat, first)))
    attempt("same token again", lambda: add(question(chat, client_token="token-1")))
    attempt("no token", lambda: add(question(chat)))
    attempt("no token again", lambda: add(question(chat)))
    attempt("question with an outcome", lambda: add(question(chat, outcome="ok")))
    attempt("answer to nothing", lambda: add(answer(chat, None)))
    attempt("failed without a code", lambda: add(question(chat, reply_status="failed")))
    attempt("failed with a code", lambda: add(question(chat, reply_status="failed", failure_code="made_up")))
    attempt("unknown role", lambda: add(question(chat, role="system")))
    attempt("unknown conversation", lambda: add(question(9999)))

def delete():
    with engine.begin() as connection:
        connection.execute(text(
            "INSERT INTO ai_call (created_at, updated_at, request_type, origin, essential, model, outcome,"
            " cost_usd_micros, cost_nzd_micros, cost_is_estimate, nzd_per_usd) VALUES ('2031-01-01 00:00:00',"
            " '2031-01-01 00:00:00', 'chat', 'owner', 1, 'synthetic-model', 'started', 0, 0, 1, '1.80')"))
    kept, gone = add(Conversation()), add(Conversation())
    for chat in (kept, gone):
        add(answer(chat, add(question(chat))))
    show = lambda: print("conversations", count("conversation"), "messages", count("message"), "calls", count("ai_call"))
    show()
    delete_conversation(engine, gone)
    show()
    print("kept messages:", len(read_messages(engine, kept).messages))
    print("deleted id:", gone, "next id:", add(Conversation()))

def errors():
    chat = add(Conversation())
    add(question(chat))
    attempt("read unknown", lambda: read_messages(engine, 9999))
    attempt("delete unknown", lambda: delete_conversation(engine, 9999))
    attempt("limit 0", lambda: read_messages(engine, chat, limit=0))
    attempt("limit 51", lambda: read_messages(engine, chat, limit=51))
    attempt("before 0", lambda: read_messages(engine, chat, before=0))
    print("messages:", count("message"))

{"paging": paging, "growing": growing, "rules": rules, "delete": delete, "errors": errors}[sys.argv[1]]()
engine.dispose()
EOF

cat > "$W/seed.py" <<'EOF'
# Puts one invented row in an existing table.
import os, sqlite3
db = sqlite3.connect(os.environ["MILES_DB_PATH"])
now = "2031-01-01 00:00:00"
db.execute("INSERT INTO system (created_at, updated_at, uid, name, description, version) VALUES (?, ?, 's1', 'Synthetic', '', 1)", (now, now))
db.commit()
EOF

cat > "$W/kept.py" <<'EOF'
# Prints the rows of that table.
import os, sqlite3
print(sqlite3.connect(os.environ["MILES_DB_PATH"]).execute("SELECT id, uid, name, created_at FROM system").fetchall())
EOF

cat > "$W/start.sh" <<'EOF'
# Starts the app, prints its health check, then stops it.
.venv/Scripts/miles serve > "$W/serve.log" 2>&1 & P=$!
for i in $(seq 60); do curl -s "http://127.0.0.1:$MILES_PORT/api/health" && break; sleep 0.5; done; echo
kill $P; wait $P 2>/dev/null; true
EOF

. "$W/env.sh" && echo ready
```

- Each row starts by loading `env.sh`, which points MILES at the temporary folder. Rows 2 to 9 each use their own database, so they can run in any order. To repeat a row, run the block again first.
- `npm` also prints the command it runs, as lines starting with `>`. Ignore those and blank lines.
- In the table's source, `\|` stands for a plain `|`.
- If the revision was re-pointed (§5.1), use the new parent instead of `7353c1d58eb8` in rows 8 and 9, and add the other PR's tables to the lists in rows 2 and 8.
- When finished: `rm -rf "$TEMP/miles-pr221"`.

| Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|
| 1. Exactly one newest revision, so MILES can start (merge safety; repeat right before merging) | `. "$TEMP/miles-pr221/env.sh"; npm run alembic -- heads` | Exactly one revision line: `fcd812f39f71 (head)` | cli | ✅ auto: exactly one revision line, `fcd812f39f71 (head)` |
| 2. A new database gets the two chat tables, and the models and migration agree | `. "$TEMP/miles-pr221/env.sh"; npm run alembic -- upgrade head; npm run alembic -- current; npm run alembic -- check; echo "exit $?"; py "$W/tables.py"` | `fcd812f39f71 (head)`, then `No new upgrade operations detected.` and `exit 0`. Then exactly twelve lines: `active_system True`, `ai_call True`, `alembic_version False`, `calendar True`, `calendar_event True`, `calendar_source True`, `conversation True`, `ledger_entry True`, `message True`, `sqlite_sequence False`, `system True`, `system_primitive True` | cli | ✅ auto: `fcd812f39f71 (head)`, `No new upgrade operations detected.`, `exit 0`, and the twelve listed table lines |
| 3. The newest conversation is the current one, and reading back 120 messages gives each exactly once, in order, without the other conversation's | `. "$TEMP/miles-pr221/env.sh"; export MILES_DB_PATH="$W/paging/miles.db"; py "$W/chat.py" paging` | Exactly four lines: `current: None`, `current: 2`, `page sizes: [50, 50, 20]`, `each message once, in order: True` | cli | ✅ auto: the four expected lines, page sizes `[50, 50, 20]`, order `True` |
| 4. Messages that arrive while older pages are being read don't shift those pages | `. "$TEMP/miles-pr221/env.sh"; export MILES_DB_PATH="$W/growing/miles.db"; py "$W/chat.py" growing` | Exactly two lines: `while messages arrive: [[5, 6], [3, 4], [1, 2]]` and `read again: [[7, 8], [5, 6], [3, 4], [1, 2]]` | cli | ✅ auto: the two expected lines, earlier pages unchanged while messages arrived |
| 5. The database accepts valid messages and refuses a repeated token and wrong columns for the role | `. "$TEMP/miles-pr221/env.sh"; export MILES_DB_PATH="$W/rules/miles.db"; py "$W/chat.py" rules` | Exactly ten lines: `answer -> accepted`, `same token again -> UNIQUE constraint failed: message.client_token`, `no token -> accepted`, `no token again -> accepted`, `question with an outcome -> CHECK constraint failed: ck_message_owner_columns`, `answer to nothing -> CHECK constraint failed: ck_message_miles_columns`, `failed without a code -> CHECK constraint failed: ck_message_failure_code_when_failed`, `failed with a code -> accepted`, `unknown role -> CHECK constraint failed: ck_message_role_valid`, `unknown conversation -> FOREIGN KEY constraint failed` | cli | ✅ auto: all ten expected lines, in order |
| 6. Deleting a conversation removes only its own messages, keeps the Claude call log, and its id isn't reused | `. "$TEMP/miles-pr221/env.sh"; export MILES_DB_PATH="$W/delete/miles.db"; py "$W/chat.py" delete` | Exactly four lines: `conversations 2 messages 4 calls 1`, `conversations 1 messages 2 calls 1`, `kept messages: 2`, `deleted id: 2 next id: 3` | cli | ✅ auto: the four expected lines, calls stayed 1, `deleted id: 2 next id: 3` |
| 7. An unknown conversation and impossible page requests are refused, and the errors show no message text | `. "$TEMP/miles-pr221/env.sh"; export MILES_DB_PATH="$W/errors/miles.db"; py "$W/chat.py" errors` | Exactly six lines: `read unknown -> ConversationNotFound: no conversation with id 9999`, `delete unknown -> ConversationNotFound: no conversation with id 9999`, `limit 0 -> ValueError: limit must be 1 to 50, not 0`, `limit 51 -> ValueError: limit must be 1 to 50, not 51`, `before 0 -> ValueError: before must be at least 1, not 0`, `messages: 1` | cli | ✅ auto: all six expected lines, `messages: 1` |
| 8. Undoing the revision removes only the two chat tables, even with rows in them, and upgrading restores them | `. "$TEMP/miles-pr221/env.sh"; export MILES_DB_PATH="$W/down/miles.db"; py "$W/chat.py" delete; npm run alembic -- downgrade 7353c1d58eb8; py "$W/tables.py"; npm run alembic -- upgrade head; npm run alembic -- current; py "$W/tables.py" \| grep -E "^(conversation\|message) "` | The four lines of row 6. After the downgrade, exactly ten lines: `active_system True`, `ai_call True`, `alembic_version False`, `calendar True`, `calendar_event True`, `calendar_source True`, `ledger_entry True`, `sqlite_sequence False`, `system True`, `system_primitive True`. Then `fcd812f39f71 (head)`, `conversation True`, `message True` | cli | ✅ auto: the four lines of row 6, ten tables after the downgrade, then `fcd812f39f71 (head)` and both chat tables back |
| 9. A normal start upgrades a database from the previous version and keeps its rows | `. "$TEMP/miles-pr221/env.sh"; export MILES_DB_PATH="$W/old/miles.db"; npm run alembic -- upgrade 7353c1d58eb8; py "$W/seed.py"; py "$W/kept.py"; . "$W/start.sh"; py "$W/tables.py" \| grep -E "^(conversation\|message) "; py "$W/kept.py"` | `[(1, 's1', 'Synthetic', '2031-01-01 00:00:00')]`, then `{"status":"ok","name":"MILES","version":"0.1.0","db_revision":"fcd812f39f71"}`, then `conversation True`, `message True`, then the same first line again | cli | ✅ auto: health returned `db_revision` `fcd812f39f71`, both chat tables present, same row before and after |

### Verification run

- Commit: 6fa2b85 · Date: 2026-12-19 · Result: PASS
- ✅ 9 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Ready to merge? / Suggested further changes?

**Ready to merge** once the rows in §7 pass and the single-head check in §5.1 has been repeated. No further changes are suggested on this branch. The cross-conversation link belongs in #98, and the two owner questions can be answered before that task merges.
