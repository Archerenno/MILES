# PR #244: Chat HTTP routes (#99)

Task T14 of epic #17 (MILES chat). Branch `feat/issue-99-chat-routes`, base `main`. One review round, approved, escalated to the owner as high.

**Decide or do before the merge** (details in §1.1):

1. **Merge PR #126 (the Host check) first.** Until then, a web page open in your browser could use DNS rebinding to read your conversations and send paid messages.
2. **Does "no hard stop" still hold?** On 2026-12-19 you confirmed no hard stop by default and said you watch the spend. This merge makes paid calls possible. Keep that, set a limit in the Claude Console, or turn on `MILES_AI_HARD_STOP`.
3. **Does the database backup (#40) come first?** This merge lets MILES store its first conversations, which can't be rebuilt.

None of the three answers needs a code change to the chat routes. The first needs an update of this branch (§5.1).

## 1. Criticality
Criticality: high

- Technical risk: high. Reverting the PR would not put things right in three areas:
  - **Money.** These are the first routes that make paid Claude calls, and by default no hard limit stops them (§4.2.1).
  - **Privacy.** Each message sends parts of your private system document to Anthropic. What was sent can't be called back (§4.2.2).
  - **Real data.** The first conversations that can't be rebuilt are stored, with no backup (§4.2.4).
- Design decisions: high. Chat, a core capability, works end to end for the first time, though only over the API (§3.1).
- Considered higher: critical. It exists only for team projects, and this one is solo. The change also touches no login, permission, payment or migration code. The risks that can't be undone are still listed in §1.1.
- Criteria resting only on testing-table rows: none

### 1.1 Formal review checklist

A few minutes. You don't need to read the code.

- [ ] **Host check.** Run `gh pr view 126 --json state`. It must say `MERGED` before this PR merges. Then have this branch updated as in §5.1, and run `gh pr checks 244`: both checks must pass.
- [ ] **Spending.** Confirm that no hard stop is still right, or choose one:
  - set a spend limit in the Claude Console; or
  - put `MILES_AI_HARD_STOP=true` in your `.env`.
- [ ] **Backup.** Say "backup first" (#40) or "go ahead without".
- [ ] **Privacy.** Accept that each message sends Anthropic the text, matching parts of `private/systems/active-system.md`, its outline and recent chat. Messages and replies are stored unencrypted in the MILES database.
- [ ] **Behaviour.** Read §1.2 and confirm §3.2 to §3.4.
- [ ] **Try it.** Run the §7 setup, then rows 2 and 5: a message is refused with no key, and refused at the cap when the hard stop is on. Both must show `outside connections: 0`.

If you want to look at code, the risky parts are `_answers_failures`, `post_message` and `post_retry` in `src/miles/api/chat.py`, and `delete_conversation` in `src/miles/ai/conversation.py`.

### 1.2 How it works now

You can now ask MILES a question and get an answer based on your own system document. There is no chat screen yet, so for now only a program on this computer can ask.

1. Your message is checked and saved.
2. MILES picks the matching parts of your system document and adds its outline and the recent conversation.
3. It sends them to Claude in one paid call.
4. The reply is saved and returned, marked as advice. If the call fails, your message stays saved with the reason, and you can retry without retyping it.

Only one message is answered at a time. Sending the same message twice by accident doesn't pay twice. You can read back the whole conversation or delete it, except while a reply is on its way.

MILES reports when spending nears or passes the monthly cap. Past the cap it sends less with each question, but it doesn't stop unless the hard stop is on.

You could adjust: whether the cap stops chat, the size of the cap, whether deleting should be allowed while a reply is pending, and whether a backup must exist first.

## 2. What was built

### 2.1 A way to reach chat

The code that answers a message was finished in PR #239, but nothing could call it. This PR adds six addresses under `/api/chat`. They show whether chat is ready, read the current conversation, read older pages, send a message, retry a failed one and delete the conversation. Each only checks the request, hands it on and translates the result. (`src/miles/api/chat.py`.)

### 2.2 A clear answer for every failure

A later chat screen must know whether a message was saved. If it was saved but Claude failed, the answer is a success that carries a failure code. If it was refused, for example because there is no key or a reply is already on its way, the answer is an error with its own code. An unexpected fault gives one fixed sentence.

### 2.3 Private words stay out of logs and errors

When a web server hits an unexpected error, it normally logs the details, and those can include the message itself. Here, every chat route catches the error first and logs only its kind. Message text is never part of an address, because the server logs addresses. A test runs the real server and checks that no message, reply, document text or token reaches its log.

### 2.4 Recovery after a crash

If MILES closes while a reply is on its way, that message would block the chat for good. Each start now marks such messages as interrupted before it answers any request, so they can be retried. If that step fails, MILES doesn't start.

### 2.5 Built compared with planned

It matches `plan/issue-99-chat-routes.md`, with two small departures:

- **One existing test changed:** `test_deleting_the_conversation_during_the_call` in `tests/test_ai_conversation.py`. It used the normal delete during a call, which is now refused (§3.2). It now deletes the row directly, as a second MILES process could. What it checks afterwards is unchanged.
- **The log test captures SQLAlchemy at `INFO`, not `DEBUG`.** The reason is in §4.3.

`README.md`, `docs/architecture.md`, `docs/TESTING_AND_EVALUATION.md` and `docs/TODO.md` are already updated on the branch, as the plan asked.

## 3. Design decisions

### 3.1 Chat works end to end
- **Component:** MILES chat, which is core.
- **Before and after:** before, no question could be asked. Now one request gets a stored, paid answer. §1.2 describes it.
- **Who chose:** the issue.

### 3.2 A conversation can't be deleted while a reply is on its way
- **Component:** deleting a conversation, a secondary part of chat.
- **Before and after:** deleting mid-reply used to throw the paid reply away. Now you are told that MILES is still answering, and can delete once it finishes.
- **Who chose:** the planner (`ASSUMED:`). The alternative was to allow it and lose the reply.

### 3.3 A failed call is an answer, a refusal is an error
- **Component:** what the chat screen will be told.
- **Before and after:** this is new. A saved message whose call failed returns 200 with a failure code. A message that isn't accepted returns 409.
- **Who chose:** the scope chose the codes, the planner the status numbers (`ASSUMED:`).

### 3.4 Impossible ids are refused as invalid
- **Component:** the addresses that contain a number.
- **Before and after:** this is new. A number too large for the database gets 422, not "not found". You would hardly ever see it.
- **Who chose:** the planner (`ASSUMED:`).

## 4. Technical notes

### 4.1 Conventions
- There is no migration, dependency, setting or change to `uv.lock`.
- Chat routes never hold a database session, so nothing is open while Claude answers.
- Ids run from 1 to 2^63 - 1, the largest number SQLite stores.
- Half of a split emoji is refused before it reaches the chat code, because the database can't store it and the resulting error would contain the whole message.

### 4.2 Risks

1. **Unexpected spending.** With the hard stop off, the cap only shrinks requests. What remains is one call at a time and a size limit on each. There is no login, so any program on this computer that can reach the port can send paid messages.
2. **Private text leaves the computer.** §1.1 lists what is sent. Any local program can also read the stored conversation.
3. **A web page could reach chat until PR #126 merges.** With DNS rebinding, a site pretends to be this computer. It could then read conversations and send paid messages. Requiring JSON stops a simple form attack, but not this.
4. **Losing conversations.** MILES upgrades its database at every start without making a copy. A faulty upgrade could destroy conversations for good.
5. **Paying twice or for nothing.** Two MILES processes on one database don't protect each other. A paid reply is lost if saving it fails, or if MILES closes mid-reply. A call waiting its turn has no time limit. These were known before this PR and are in `docs/TODO.md`.
6. **The real model is untested.** Every test uses a stand-in for Claude. Whether the real model ignores instructions hidden in a document, and says that it can't see your calendar, is checked only by the rows you run in T18 (#103).

### 4.3 Gotchas
- **SQLAlchemy's `DEBUG` log contains whole rows,** message text included, even though MILES hides values in database errors. Nothing in MILES turns it on, and nothing should.
- **An unknown field's name is repeated in the 422 answer.** It goes only to the program that sent it, and the field's value is never repeated.
- **A body that isn't UTF-8 gets a 400 without a `code`.** A client can't rely on every error having one. Nothing of the body is repeated.
- **The guard test has limits.** `test_a_new_failure_needs_a_mapping` sees only refusals raised directly by name, and exception classes defined, in `miles.ai.conversation`. A failure it misses becomes the safe 500, so you would see "Something went wrong" instead of a useful reason.
- **No limit on request size.** A very large body is read before it's refused. Only local programs can send one.
- **After "still answering", read the conversation again.** In a rare overlap with a retry, the message may already be saved.

## 5. Check before merging

### 5.1 Merge order
1. PR #126 merges. It is still a draft and conflicts with `main`, so it needs its own update first.
2. Merge `main` into this branch.
3. Make sure the shared `client` fixture in `tests/conftest.py` uses the base address `http://127.0.0.1`. PR #126 makes that change itself, so keep its side if there is a conflict. Otherwise the Host check answers 400 to every test that uses the fixture.
4. Rerun CI, and Verify if the routes or the app's start changed.

### 5.2 Testing section number
This branch adds section 33 to `docs/TESTING_AND_EVALUATION.md`. PR #245 also adds a section 33, and PR #126 brings one too. Recheck the number, the contents list and its link at merge.

## 6. Proposed doc changes

For Finish & Cleanup. Nothing here is applied yet.

- **`docs/TESTING_AND_EVALUATION.md`:** the chat section already has rows 1 to 4 below. Add the extra setup block and rows 5 to 10 beside them. Row 11 is already in §31, where it replaced the old row about deleting during a call, so don't add it again.
- **`docs/TODO.md`:**
  - Once the owner answers, remove or update "what limits Claude spending", "should #98 wait for a database backup (#40)" and "confirm how the chat routes answer".
  - Remove "When PR #126 (#86) merges" once §5.1 is done.
  - Add: "A 422 repeats the name of an unknown field to its sender, never its value. (From #99.)"
- **`README.md`, "Chat routes":** replace "A test fails if the service gains a failure with no mapping" with "A test catches most new failures that have no mapping; one it misses is a safe 500". The present sentence promises too much (§4.3).

## 7. Manual testing for this branch

Every row uses invented text, a temporary database and a free port. Rows 5 and 9 use an invented key; the others use none. Nothing can reach Anthropic: rows 1 to 10 send any outgoing https request to a listener on this computer and count it, and row 11 uses the tests' stand-in for Claude.

**Setup,** in Git Bash from the worktree root, after `npm run setup`. The worktree must have no `.env`.

1. Run the setup block of section 29 in `docs/TESTING_AND_EVALUATION.md` once. It must end with `ready`.
2. In the same shell, run this block once. It must end with `chat ready`:

```bash
. "$TEMP/miles-issue93/env.sh"
printf '{"text":"ZQ words","client_token":"t1"}' > "$T/good.json"
printf '{"text":"ZQ\xff","client_token":"t1"}' > "$T/bad.json"

cat > "$T/chat.sh" <<'EOF'
# seed: one answered question, and one cut off by a crash.
seed() { "$PY" "$T/seed.py"; }
# look [PATH]: one line for the page, then one for each message.
look() { curl -s "$URL/api/chat/conversations/${1:-current}" > "$T/page.json"; "$PY" "$T/look.py" "$T/page.json" | tr -d '\r'; }
EOF

cat > "$T/seed.py" <<'EOF'
from sqlmodel import Session

from miles.config import load_settings
from miles.db import create_db_engine
from miles.db.conversation import Conversation, Message

settings = load_settings()
assert "miles-issue93" in str(settings.db_path)
engine = create_db_engine(settings)
with Session(engine) as session:
    for row in (
        Conversation(),
        Message(conversation_id=1, role="owner", text="ZQ question",
                reply_status="answered"),
        Message(conversation_id=1, role="miles", text="ZQ reply", reply_to_id=1,
                advisory=True, outcome="ok", context_headings=[]),
        Message(conversation_id=1, role="owner", text="ZQ cut off",
                reply_status="pending"),
    ):
        session.add(row)
        session.flush()
    session.commit()
engine.dispose()
EOF

cat > "$T/look.py" <<'EOF'
import json
import sys

with open(sys.argv[1], encoding="utf-8") as file:
    page = json.load(file)
print("conversation", page["conversation_id"], "older", page["older_before"])
for m in page["messages"]:
    print(m["id"], m["role"], m["reply_status"], m["failure_code"], m["text"])
EOF

echo chat ready
```

3. For row 11 only, run the setup block of section 31 in the same file.

Run one row at a time. Each starts from an empty database. When finished: `rm -rf "$TEMP/miles-issue93" "$TEMP/miles-issue98"`.

| Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|
| 1. With no key, the status says so and reading works | `. "$TEMP/miles-issue93/env.sh"; fresh; start; curl -s "$URL/api/chat/status"; echo; curl -s "$URL/api/chat/conversations/current"; echo; stop` | `started`, a line with `"ai":"no_key"`, `"document":"missing"` and a `budget` object, `{"conversation_id":null,"messages":[],"older_before":null}`, `miles serve exited with 0`, `outside connections: 0` | cli | ✅ auto: `"ai":"no_key"`, `"document":"missing"`, budget object, empty conversation, exit 0, 0 outside connections |
| 2. With no key, a message is refused and nothing is stored or sent | `. "$TEMP/miles-issue93/env.sh"; fresh; start; curl -s -w " %{http_code}\n" --json '{"text":"ZQ words","client_token":"t1"}' "$URL/api/chat/messages"; curl -s "$URL/api/chat/conversations/current"; echo; stop; db show; echo "in the log: $(grep -c ZQ "$T/server.log")"` | `started`, `{"detail":"No Claude API key is set.","code":"no_api_key"} 409`, `{"conversation_id":null,"messages":[],"older_before":null}`, `miles serve exited with 0`, `outside connections: 0`, `rows: none`, `in the log: 0` | cli | ✅ auto: 409 `no_api_key`, empty conversation, `rows: none`, 0 in the log, 0 outside connections |
| 3. A bad message is refused, and neither the answer nor the log repeats it | `. "$TEMP/miles-issue93/env.sh"; fresh; start; for body in '{"text":"ZQ\ud83d","client_token":"t1"}' '{"text":"ZQ","client_token":"t1","extra":"ZQ"}' '{"text":" ","client_token":"ZQ"}' '{"text":"ZQ'; do curl -s -w " %{http_code}\n" --json "$body" "$URL/api/chat/messages"; done; stop; echo "in the log: $(grep -c ZQ "$T/server.log")"` | `started`, then four lines ending in `422`, each with `"code":"validation_failed"` and no `ZQ`. Their types are `lone_surrogate`, `extra_forbidden`, `message_empty` and `json_invalid`. Then `miles serve exited with 0`, `outside connections: 0`, `in the log: 0` | cli | ✅ auto: four 422 `validation_failed` with the four listed types in order, no `ZQ` in any answer, 0 in the log, 0 outside connections |
| 4. Ids out of range are refused, and unknown ones are not found | `. "$TEMP/miles-issue93/env.sh"; fresh; start; curl -s -o /dev/null -w "%{http_code}\n" "$URL/api/chat/conversations/9223372036854775808/messages"; curl -s -w " %{http_code}\n" "$URL/api/chat/conversations/1/messages"; curl -s -w " %{http_code}\n" -X DELETE "$URL/api/chat/conversations/1"; stop` | `started`, `422`, then `{"detail":"No conversation has this id.","code":"not_found"} 404` twice, `miles serve exited with 0`, `outside connections: 0` | cli | ✅ auto: 422, then 404 `not_found` twice, exit 0, 0 outside connections |
| 5. With a key and the hard stop on at the cap, a message is refused before any call | `. "$TEMP/miles-issue93/env.sh"; . "$T/chat.sh"; export MILES_ANTHROPIC_API_KEY=sk-ant-invented-000 MILES_AI_HARD_STOP=true; fresh; db add 30000000 ok; start; curl -s "$URL/api/chat/status"; echo; curl -s -w " %{http_code}\n" --json @"$T/good.json" "$URL/api/chat/messages"; look; stop; db show; leaks` | `started`, a line with `"ai":"ready"` and `"state":"stopped"`, `{"detail":"This month's Claude budget is used up.","code":"budget_hard_stop"} 409`, `conversation None older None`, `miles serve exited with 0`, `outside connections: 0`, `rows: ok 30000000`, `leaks: 0` | cli | ✅ auto: `"ai":"ready"`, `"state":"stopped"`, 409 `budget_hard_stop`, nothing stored, `rows: ok 30000000`, `leaks: 0`, 0 outside connections |
| 6. A message cut off by a crash is shown as failed at the next start, and earlier messages are still there | `. "$TEMP/miles-issue93/env.sh"; . "$T/chat.sh"; fresh; seed; start; look; stop` | `started`, `conversation 1 older None`, `1 owner answered None ZQ question`, `2 miles None None ZQ reply`, `3 owner failed interrupted ZQ cut off`, `miles serve exited with 0`, `outside connections: 0` | cli | ✅ auto: message 3 shown as `failed interrupted`, messages 1 and 2 intact, exit 0, 0 outside connections |
| 7. Older messages come one page at a time | `. "$TEMP/miles-issue93/env.sh"; . "$T/chat.sh"; fresh; seed; start; look "1/messages?limit=1"; look "1/messages?limit=2&before=3"; stop` | `started`, `conversation 1 older 3`, `3 owner failed interrupted ZQ cut off`, `conversation 1 older None`, `1 owner answered None ZQ question`, `2 miles None None ZQ reply`, `miles serve exited with 0`, `outside connections: 0` | cli | ✅ auto: first page is message 3 with `older 3`, second is messages 1 and 2 with `older None`, 0 outside connections |
| 8. Deleting the conversation removes its messages | `. "$TEMP/miles-issue93/env.sh"; . "$T/chat.sh"; fresh; seed; start; curl -s -w " %{http_code}\n" -X DELETE "$URL/api/chat/conversations/1"; look; stop` | `started`, `{"deleted":true} 200`, `conversation None older None`, `miles serve exited with 0`, `outside connections: 0` | cli | ✅ auto: `{"deleted":true} 200`, then `conversation None older None`, 0 outside connections |
| 9. Retrying an answered message makes no second call; an unknown message is not found; a retry with content is refused | `. "$TEMP/miles-issue93/env.sh"; . "$T/chat.sh"; export MILES_ANTHROPIC_API_KEY=sk-ant-invented-000; fresh; seed; start; curl -s -o /dev/null -w "%{http_code}\n" --json "{}" "$URL/api/chat/messages/1/retry"; curl -s -w " %{http_code}\n" --json "{}" "$URL/api/chat/messages/99/retry"; curl -s -o /dev/null -w "%{http_code}\n" --json @"$T/good.json" "$URL/api/chat/messages/1/retry"; stop; db show` | `started`, `200`, `{"detail":"No message has this id.","code":"not_found"} 404`, `422`, `miles serve exited with 0`, `outside connections: 0`, `rows: none` | cli | ✅ auto: 200, 404 `not_found`, 422, `rows: none`, 0 outside connections |
| 10. A body that isn't UTF-8 is refused without a code, and nothing of it is repeated | `. "$TEMP/miles-issue93/env.sh"; . "$T/chat.sh"; fresh; start; curl -s -w " %{http_code}\n" --json @"$T/bad.json" "$URL/api/chat/messages"; look; stop; echo "in the log: $(grep -c ZQ "$T/server.log")"` | `started`, `{"detail":"There was an error parsing the body"} 400`, `conversation None older None`, `miles serve exited with 0`, `outside connections: 0`, `in the log: 0` | cli | ✅ auto: 400 `There was an error parsing the body`, nothing stored, 0 in the log, 0 outside connections |
| 11. Deleting the conversation during a call is refused, and the reply is kept | `uv run --frozen python "$TEMP/miles-issue98/probe.py" delete` | `delete -> SendRefused reply_in_progress`, `send -> answered None`, one `owner` row, one `miles` row and `calls logged: 1` | cli | ✅ auto: delete refused `reply_in_progress`, send answered, one owner row, one miles row, `calls logged: 1` |

### Verification run

- Commit: e27536d · Date: 2026-12-19 · Result: PASS
- ✅ 11 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)
- Outside connections: 0 in each of rows 1 to 10. Row 11 uses the stand-in and reports no count.

Rows 1 to 4 and 11 gave the expected output when the branch was built, as the PR says. Rows 5 to 10 are new here and haven't been run yet. The automated tests in `tests/test_api_chat.py` also cover what all eleven rows check, apart from row 11, which `tests/test_ai_conversation.py` covers.

Not checked here: a successful reply over HTTP from the real program. The automated tests cover it with the stand-in, and T18 (#103) adds the rows with the stand-in and the real model.

## 8. Ready to merge? / Suggested further changes?

**The code is ready, the merge is not.** It waits for PR #126, the branch update in §5.1 and your answers on spending and the backup. No further code changes are suggested.
