# PR #149 summary: API foundations for ML-02 (#109)

Task T1 of epic #3 (ML-02 systems framework). Plan: `plan/issue-109-api-foundations.md`. Branch: `feat/issue-109-api-foundations`. Review: two rounds. Round 1: normal review approved and Verify passed (4 of 4), but the thorough review declined because the PR conflicted with `main` in the README "API" bullet, CI hadn't run on the current head, and the `docs/TODO.md` line about #141 was stale. The revision merged `origin/main`, fixed the README and the TODO line, and CI is green. Round 2: approved, with one minor note (§5 item 2). On 2026-12-18 the owner settled the two design questions the review raised, keeping the PR as built (§3.1, §3.2), and `origin/main` was merged in again. Team setting: solo.

## 1. Criticality
Criticality: med

- Technical risk: med. The change sits in the app factory and the shared engine factory, which every request and every database call passes through, and it spans several modules (`miles.api`, `miles.db`, five test files, four docs). A mistake in the new validation handler would show up on every route that takes input, but no such route exists yet (health is the only route), so today nothing a user does reaches it. There is no real data behind the API, nothing is migrated, and no paid call or outside action is involved. Reverting the PR puts everything back exactly. A second review round was needed, but only for a merge conflict and stale doc wording, not for code; every acceptance criterion has an automated test.
- Design decisions: med. The PR fixes the error contract that every ML-02 route and, later, the UI will rely on (§3.1), and epic #17 now uses it too (§3.1). Turning off the documentation pages (§3.3) and putting settings where routes can reach them (§3.2) are plumbing. Nothing changes how the product achieves its outcomes for the owner yet.
- Considered higher: high, on both axes. Technically, `Settings` on `app.state` now holds the Claude API key (merged in #141), which is a privacy area; it didn't apply because the key is a pydantic secret that never prints, no route returns the object, and a revert removes it. On design, this error shape differed from the one epic #17 had planned; it didn't apply because it is a plumbing contract, not a change to how the product works, nothing reads it yet, and the owner has since settled it (§3.1).
- Criteria resting only on testing-table rows: none

## 2. What was built vs. what was planned

Everything in the plan was built as written. PR #126 (#86) had not merged when the work started and still hasn't, so the plan's "not merged" path was taken: the pages-off and hidden-values changes are copied line for line from #126, without its Host check or `BASE_URL`.

### 2.1 Divergence from the plan

None in behaviour. Two small differences in form:

- `clean_loc` takes the error's `type` as a third argument (the plan's signature had two), because the walk needs to know whether an error is `missing` or `json_invalid`.
- `main` moved on while the PR was open: #141 (AI settings), #147 and #143 (the `miles.ai` package) merged. The revision merged `origin/main` into the branch. The only conflict was the README "API" bullet, resolved by keeping `main`'s service-package wording and adding this PR's `SettingsDep`, settings-on-`app.state` and `/docs`, `/redoc` notes. No code under `src/miles/api` or `src/miles/db` changed in the revision.
- A second merge of `origin/main` (2026-12-18) brought in #145 (`miles.privatefiles`, #110), #148 (systems tables, #111) and #152 (Claude client, #89). Only `README.md` and `docs/TESTING_AND_EVALUATION.md` conflicted; both sides were kept. No code conflicted, and this PR's own code is unchanged.

## 3. Design decisions

### 3.1 One error body for everything MILES answers itself (core API contract)

Before: an invalid request got FastAPI's default 422 answer, a list in `detail` whose entries point at fields with paths the UI can't use (`["body", "definition", "rotation", ...]`, where `rotation` is pydantic's internal name for a union member) and which repeat the rejected input back in `input`, and sometimes in `msg`. System definitions are personal, so an echoed value could end up in a log, an issue or CI output.

After: any request that fails validation, on any route, gets status 422 and

```json
{"detail": "The request isn't valid.", "code": "validation_failed",
 "errors": [{"loc": ["definition", "items", 1, "id"], "msg": "Field required", "type": "missing"}]}
```

`detail` is always one sentence, `code` is a stable word the UI can match on, and `errors` appears only with 422. Each entry is a path straight into the JSON the client sent, so the UI can put the message next to the right field. No part of the answer repeats a value the client sent. This is the shape epic #3's scope fixes; T4 will reuse it for the service's own errors (not found, conflicts and so on).

Who chose: the issue and epic scope set the shape; the planner chose the details (the three fixed texts, the safe list, how tags are found) as `ASSUMED:` items listed in the plan.

The alternative, epic #17's earlier plan of `{detail: {code, message}}`, was rejected: it wasn't built, it has no place for per-field errors, and a string `detail` keeps today's `{"detail": "..."}` answers (404, 405, health's 503) valid as a subset. The owner confirmed this on 2026-12-18 as the one shared error body, and #93, #101 and #102 now use it.

### 3.2 Routes can read the settings

Before: no route could reach the settings, so the export route planned in T24 had no way to find `private_dir`. After: `create_app` puts the whole `Settings` object on `app.state` as soon as the app is built, and a route asks for it with `SettingsDep`. Since #141 merged, that object also holds the Claude API key as a pydantic secret. The README rule is that no route returns the object or calls `get_secret_value()` on it. #87 and #93 in epic #17 had said `Settings` must not go on `app.state`; the owner decided on 2026-12-18 that it stays, and #93 now says so. Who chose: the issue asked for it and the owner confirmed it; exposing only the fields routes need was the rejected alternative.

### 3.3 FastAPI's documentation pages are off

`/docs`, `/redoc` and `/docs/oauth2-redirect` no longer serve FastAPI's pages, which loaded scripts from outside sites on the same origin as an API with no login. The addresses fall through to the UI like any unknown path. `/openapi.json` stays. This is the same change as open PR #126, whose summary already explained it; the owner's confirmation is still pending in `docs/TODO.md`.

## 4. Technical notes

### 4.1 How the error body is built

`src/miles/api/errors.py` is new. It defines the body as two small pydantic models, a public `error_response(status, code, detail, errors=None)` helper that T4 will reuse, and a handler that `create_app` installs through `install_error_handlers(app)`. The handler reads only `loc`, `type` and `msg` from each pydantic error, never `input`, `ctx` or `url`, and logs nothing.

**Cleaning `loc`.** Errors on query, path or header parameters keep their whole `loc` (`["query", "limit"]`), so the caller can tell them from body fields. For the body, the leading `body` is dropped and the rest is walked alongside the parsed request body: a segment that is a key or a valid index is kept; a segment that isn't a key of the object it sits on is a tagged-union tag and is dropped, unless it is the last segment of a `missing` error (that is the missing field's own name). Once the walk can't step further, the remaining segments are kept unchanged. Invalid JSON gets `loc` `[]`, because FastAPI reports a character position, not a path. The planner chose walking the body over reading pydantic's internal schema, which changes between versions.

**Cleaning `msg`.** Decided from the error's `type` alone:

1. `json_invalid` gets "The body isn't valid JSON."
2. 26 types in `SAFE_TYPES` (missing, too short, too long, wrong type and similar) keep pydantic's message, which is built from the model's limits, not the input.
3. Every other type pydantic defines, including `value_error` and `union_tag_invalid` (whose messages quote the input), gets "This value isn't valid."
4. A type pydantic doesn't define was raised by MILES code as `PydanticCustomError` with a fixed text, and passes through.

So a plain `ValueError` in a later validator can't leak a value; a validator that wants its own wording must raise `PydanticCustomError` with a fixed text. pydantic's own types are read from `pydantic_core.core_schema.ErrorType`; `pydantic_core` is what pydantic is built on, so this adds no dependency, and a test fails loudly if that list moves.

### 4.2 Gotchas and risks

- **A union member must not have a field named like its own tag.** The walk would then keep the tag as if it were a field, and the UI would point at a field that doesn't exist. No planned schema does this; the README says so. If it happens, the user sees an error message on the wrong field, nothing worse.
- **`loc` can hold a key the client sent**: an extra, forbidden field's name, or the key of a free-form mapping. The reviewer noted the walk keeps such a key as a path segment even where the client also sent an extra key named like a tag value. It's a name, not a value, and it's needed to point at the field, but a definition's own keys could appear in an answer.
- **An empty or missing body is untested.** No test sends one, so its `loc` and message are unpinned (reviewer note).
- **A few pydantic messages could still quote the input.** pydantic raises some custom types that aren't in `ErrorType` (e.g. `zoneinfo_str`, `byte_size_unit`, `import_error`), so rule 4 above passes their message through. No MILES model uses them yet; noted in `docs/TODO.md`.
- **`/openapi.json` still describes 422 answers in FastAPI's default shape.** Nothing reads it yet; noted in `docs/TODO.md`.
- **`HTTPException` answers (404, 405, health's 503) and unhandled errors are unchanged**: they keep `{"detail": "..."}` with no `code`, and unhandled errors still answer a plain-text 500. Adding codes is T4's job.
- **Hidden values are only hidden in text.** `create_db_engine` now passes `hide_parameters=True`, so a failed statement's error text says the parameters are hidden. The exception still carries them in `error.params`; later code must never print or log that. If it did, a definition's text could reach a log.
- **Settings and the API key.** If a later route returned the `Settings` object, the key would show as `**********`, but a route calling `get_secret_value()` would expose it. The README forbids both; nothing enforces it.
- **Conflict with PR #126.** Both PRs make the same edits to `app.py`, `engine.py`, three test files and three docs. Whichever merges second gets textual conflicts; #126's Host check will also need `base_url=BASE_URL` on the `TestClient`s this PR adds in `tests/test_api_errors.py` and `tests/test_api_app.py`, or those tests answer 400.

### 4.3 Tests

New `tests/test_api_errors.py` mounts test-only routes whose body model has a length-limited string, an integer with a minimum, a list of sub-models and a tagged union (with a nested union, a custom error and a leaking `ValueError`). Every bad value sent is one marker string, and each test asserts it never appears in the answer. It covers the exact body, every `loc` case in the plan, missing and unknown tags, the fallback message, invalid JSON, a list where an object is expected, a bad query value, every safe type the model can trigger, pydantic's type list, unchanged 404 and 405 bodies, and the pure functions directly. `tests/test_api_app.py` adds three settings tests; `tests/test_api_health.py`, `tests/test_api_ui.py` and `tests/test_db_engine.py` change as in #126, including a unique-column insert that checks the value is hidden (the executor checked by hand that it fails without the flag).

## 5. What the human should check before merging

The two owner decisions the thorough review raised (the error shape and `Settings` on `app.state`) were settled on 2026-12-18 and are recorded on #109, so they need nothing more.

1. **Merge order with PR #126.** Both turn the pages off and hide values with identical code. Whichever merges second resolves trivial conflicts and, if #126 is second, adds `base_url=BASE_URL` to this PR's new `TestClient`s.
2. **The `docs/TODO.md` entry "Owner to confirm `/docs` and `/redoc` stay off" credits #86** for turning the pages off, though this PR is what turns them off if it merges before #126. Round 2's reviewer accepted it until #126 lands; §6 item 1 corrects it at Finish & Cleanup if #126 is still open then.
3. Confirm the three fixed texts ("The request isn't valid.", "The body isn't valid JSON.", "This value isn't valid.") read well. They can change later without breaking anything, since callers match on `code` and `type`.

## 6. Proposed doc changes

The branch already updates `README.md`, `docs/architecture.md`, `docs/TODO.md`, `docs/TESTING_AND_EVALUATION.md` and `src/miles/api/__init__.py` as the plan required. Remaining corrections for Finish & Cleanup:

1. `docs/TESTING_AND_EVALUATION.md`, the PR #79 row "The API documentation pages are off…": it says "(Changed by #86, which turned the pages off.)", copied from #126 on purpose. If this PR merges before #126, change it to "(Changed by #109, which turned the pages off.)". Same for the `docs/TODO.md` entry "Owner to confirm `/docs` and `/redoc` stay off", which says "#86 turned them off".
2. `docs/TESTING_AND_EVALUATION.md`: add the rows in §7 as a new section "Manual API Foundations Testing (PR #149)". They are new rows; the only existing row they touch is the PR #79 row above, which the branch already replaced.
3. Optional, from the reviewer: once a test pins what an empty body answers, one line about it in the README "API errors" bullet.

## 7. Manual testing for this branch

Start the backend as in `Local verification setup` (the `MILES_DB_PATH=... MILES_PRIVATE_DIR=... MILES_PORT=8765 uv run miles serve` command, from the worktree root, with no UI build in `frontend/dist`). These rows call the backend directly at `http://127.0.0.1:8765`, not the dev server. The 422 body can't be checked by hand: no real route takes a body or a parameter until T4, so it is covered by tests only.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | FastAPI's documentation pages are off | `for p in docs redoc docs/oauth2-redirect; do curl -s -o /dev/null -w "$p %{http_code}\n" http://127.0.0.1:8765/$p; done; curl -s http://127.0.0.1:8765/docs \| grep -ci -e swagger -e redoc -e openapi.json` | `docs 503`, `redoc 503`, `docs/oauth2-redirect 503` (the "UI not built" page, since there is no build), then `0` | cli | ✅ auto: docs/redoc/docs/oauth2-redirect all 503, grep count 0 |
| 2 | The API schema is still served and lists only health | `curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8765/openapi.json; curl -s http://127.0.0.1:8765/openapi.json \| uv run python -c "import json,sys; print(sorted(json.load(sys.stdin)['paths']))"` | `200`, then `['/api/health']` | cli | ✅ auto: 200, then `['/api/health']` |
| 3 | The health check is unchanged | `curl -s -i http://127.0.0.1:8765/api/health` | `HTTP/1.1 200 OK`, `content-type: application/json`, and a body with exactly `status`, `name`, `version` and `db_revision` (`{"status":"ok","name":"MILES","version":"0.1.0","db_revision":"..."}`) | cli | ✅ auto: 200 OK, application/json, `{"status":"ok","name":"MILES","version":"0.1.0","db_revision":"7029ccf01790"}` |
| 4 | Unknown API addresses and wrong methods keep FastAPI's body, with no `code` | `curl -s -i http://127.0.0.1:8765/api/nope; echo; curl -s -i -X POST http://127.0.0.1:8765/api/health` | First: `HTTP/1.1 404 Not Found` and body `{"detail":"Not Found"}`. Second: `HTTP/1.1 405 Method Not Allowed` and body `{"detail":"Method Not Allowed"}` | cli | ✅ auto: 404 `{"detail":"Not Found"}`, 405 `{"detail":"Method Not Allowed"}`, no `code` |

### Verification run
- Commit: 2160210 · Date: 2026-12-18 · Result: PASS
- ✅ 4 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)


## 8. Ready to merge? / Suggested further changes?

Ready to merge once the checks on the new head pass: the owner's two decisions are made (§3.1, §3.2) and keep the PR as built. The README conflict and the stale #141 line from round 1 are fixed. The remaining doc fix (§6 item 1, the #86 credit) is wording only and belongs in Finish & Cleanup. The §7 rows were run again on the merged head and pass. Optional further change for the executor: a test that pins what an empty or missing body answers (reviewer note).
