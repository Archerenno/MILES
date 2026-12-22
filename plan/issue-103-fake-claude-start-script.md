# Plan: fake-Claude start script and Chat manual testing (#103, T18)

## Source

Issue #103. Scope `plan/epics/issue-17-miles-chat-core/scope.md`: §4.6 items 5 and 6, §2.8,
§4.1 items 8 and 9, §7.1 "Interface and verification".

## Acceptance criteria

From the issue, word for word:

- The script starts on `127.0.0.1`, answers `POST /api/chat/messages` with a canned reply, and makes no outside request.
- A test proves nothing under `src/` imports it and that it refuses to run against a non-temporary database or private folder.
- Every listed option produces the state it names.

Also delivered, from the issue's "Delivers" list: the root `package.json` script, the Chat
section of `docs/TESTING_AND_EVALUATION.md` and the owner-run rows.

## Approach

- `tests/fake_claude_server.py` builds `Settings` with every field passed, so no `MILES_*`
  variable can point it at real data or a real key, and passes a `FakeClaudeClient` subclass
  to `create_app`. It reuses `bind_socket`, `HOST` and `SHUTDOWN_TIMEOUT` from `miles.server`.
- Database and private folder are in a new temporary folder. `--folder` names another one;
  it must resolve to somewhere inside the system temporary folder, outside this checkout,
  and be new or empty, so a spend option gives exactly the percentage it names. The resolved
  database and document paths are checked the same way, so a link can't lead out.
- Options: `--port`, `--folder`, `--no-key`, `--questions`, `--spend 14|80|100`, `--hard-stop`.
- A message holding `please fail` fails once, then succeeds, so retry can be checked.
- `package.json`: `fake-claude`, a plain `uv run python` command that works under `cmd.exe`.
- `tests/test_fake_claude_server.py` runs the script as a child process with the outside
  connection guard installed, and drives it over HTTP.
- `docs/TESTING_AND_EVALUATION.md`: a new section with API rows and owner-run rows.

## Assumptions

- ASSUMED: `--folder` exists so the refusal has something to refuse, and it must be new or empty (because reusing one would add up spend and questions and miss the named state).
- ASSUMED: a message holding `please fail` makes every other such call fail, starting with the first (because retry can't be checked unless a send can fail).
- ASSUMED: the short timeout is 60 seconds (because a check must be able to see it both waiting and timed out).
- ASSUMED: the temporary folder is left in place after the script stops (because a check may want to look at the database).
- ASSUMED: the owner-run rows use the API on a running `miles serve` (because the Chat screen doesn't exist yet).
