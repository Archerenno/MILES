# API foundations: MILES error shape, settings for routes, /docs and /redoc off, hidden statement values

Issue: #109 (epic #3, task T1). Scope: `plan/epics/issue-3-systems-framework/scope.md` §2.3, §2.6, §3.1, §3.2, §3.6, §6.2 items 9 to 11.

Planned against `origin/main` at `57532e7`. Nothing about systems is built here.

## Problem statement

Every later route in ML-02 needs four shared pieces that `main` doesn't have:

1. **An error shape.** FastAPI's default 422 answer has a list in `detail`, a `loc` the UI can't match to a field, and the rejected input echoed back in `input` and sometimes in `msg`. System definitions are personal, so an echoed input must never reach a log, an issue or CI output.
2. **Settings for routes.** `settings` isn't on `app.state`, so no route can reach `private_dir`. The export route (T24) needs it.
3. **`/docs` and `/redoc` off.** Both pages load scripts from outside sites on the same origin as an API with no login. `docs/TODO.md` asks for a decision before ML-02 stores real data.
4. **Hidden statement values.** A database error on the app's engine prints the statement's bound values, so a constraint error would put a definition's text in a traceback. Only the migration engine hides them today.

### Check of `main` and of work in flight (done 2026-12-17)

`main` has none of the four. Three open draft PRs from epic #17 touch the same area:

| PR | What it changes | Overlap with this task |
|---|---|---|
| #126 (#86, local API hardening) | `docs_url=None, redoc_url=None`, a Host check (`TrustedHostMiddleware`), `hide_parameters=True`, `BASE_URL` in `tests/conftest.py`, the two docs tests, a hidden-values test, README, `docs/TODO.md`, `docs/TESTING_AND_EVALUATION.md` | **Requirements 3 and 4 are the same change.** Same lines in `app.py`, `engine.py`, three test files and three docs. |
| #141 (#87, AI settings) | Four settings, including `anthropic_api_key` as a pydantic secret | Requirement 2 puts the whole `Settings` object, key included, on `app.state`. #87's own constraint says "`Settings` is not put on `app.state`". |
| #143 (#88, `miles.ai` package) | `tests/test_api_imports.py` allow-list, README | Text conflicts only. |

Not yet started, but planned by epic #17: #93 (its T8) sets an error body of `{detail: {code, message}}`, and #102 (its T17) reads it in the frontend. That is a different shape from this epic's `{detail: "<sentence>", code, errors?}`.

How this plan handles each is in "Assumptions" and "Open questions".

## Requirements

### Functional

1. **Error body.** `src/miles/api/errors.py` defines the MILES error body: `detail` (one sentence, a string), `code` (a stable snake_case word) and `errors` (a list, present only with status 422).
2. **Request-validation handler.** `create_app` installs a handler for FastAPI's `RequestValidationError`. Any request that fails FastAPI's validation, on any route, gets status 422 with `code` `validation_failed`, `detail` `"The request isn't valid."` and one `errors` entry per problem, each holding exactly `loc`, `msg` and `type`.
3. **`loc` is a path into the request's JSON.** The leading `body` is removed. A tagged union's tag segment is removed, at any depth. So `["body", "definition", "rotation", "items", 1, "id"]` becomes `["definition", "items", 1, "id"]`.
4. **No input in the answer.** `input`, `ctx` and `url` are dropped. `msg` never quotes a value the client sent (see "Messages" in Design notes).
5. **Other errors keep their bodies.** `health.py`'s 503 `{"detail": "The database is not migrated."}`, the 404 `{"detail": "Not Found"}` and the 405 answer are unchanged.
6. **Settings for routes.** `create_app` sets `app.state.settings = settings` when the app is built (not in the lifespan). `src/miles/api/deps.py` gains `get_settings` and `SettingsDep`, written like `get_engine` and `EngineDep`.
7. **Documentation pages off.** `/docs`, `/redoc` and `/docs/oauth2-redirect` no longer serve FastAPI's pages. `/openapi.json` stays.
8. **Hidden statement values.** `create_db_engine` passes `hide_parameters=True`.

### Non-functional

- **Private.** No error body, test, fixture or doc holds real data. Tests use invented values. Nothing here logs a request body. Never open `private/` or `.env`.
- **Import rule.** `miles.api` imports only `miles.config`, `miles.db` and itself from `miles`. `tests/test_api_imports.py` passes unchanged.
- **No new dependency and no new setting.** `pyproject.toml`, `uv.lock`, `.env.example` and `package-lock.json` stay out of the diff. `pydantic_core` is imported directly; it's the package pydantic is built on and is already installed, so nothing is added.
- **Routes stay plain `def`.** The handler does no I/O.
- **Manual steps (hard rule 7).** This task adds no step for the owner and no UI. Nothing to design for the keyboard.
- **Accessibility and look.** No UI change.
- `npm run check` and CI pass.

## Proposed implementation

### First step for the executor: look at `main` again

Run `git fetch origin` and check whether #126, #141, #143 or #93 has merged. Then:

- **If #126 has merged:** rebase on `main`. Requirements 7 and 8 are then already met. Don't add a second copy of their code, tests or docs. Keep only a check that the tests named below exist and pass. Build every hand-made `TestClient` in the new tests with `base_url=BASE_URL` from `tests/conftest.py`, or the Host check answers 400. Add nothing after the `add_middleware` call that would sit outside it (an exception handler isn't middleware, so `install_error_handlers` is fine anywhere).
- **If #126 has not merged:** make the changes for requirements 7 and 8 exactly as #126 does (same code, same test names and bodies, minus `BASE_URL` and the Host check), so that whichever PR merges second has a trivial conflict.
- **If #93 has merged** with a different error shape: stop and report. Don't add a second shape (scope §3.1, "Check `main` first").

### Files

| File | Change |
|---|---|
| `src/miles/api/errors.py` (new) | The body models, `error_response`, the `loc` and `msg` clean-up, the handler and `install_error_handlers(app)`. Details below. |
| `src/miles/api/app.py` | `FastAPI(..., docs_url=None, redoc_url=None)`. After building the app: `app.state.settings = settings` and `install_error_handlers(app)`. Update the comment above `add_ui_route` ("FastAPI's own pages" is now only `/openapi.json`). One docstring line each for the pages being off and for settings being on `app.state`. |
| `src/miles/api/deps.py` | `get_settings(request) -> Settings` returning `request.app.state.settings`, and `SettingsDep = Annotated[Settings, Depends(get_settings)]`. |
| `src/miles/api/__init__.py` | Add to the conventions docstring: the error body and where it's defined, `SettingsDep`, and that `/docs` and `/redoc` are off. |
| `src/miles/db/engine.py` | `create_engine(url, connect_args={"check_same_thread": False}, hide_parameters=True)`, with the comment `# hide_parameters: a database error must never print personal values.` |
| `tests/test_api_errors.py` (new) | Tests for the handler. See "Tests". |
| `tests/test_api_app.py` | Tests for `SettingsDep` and `app.state.settings`. |
| `tests/test_api_health.py` | `test_api_docs_are_at_the_default_addresses` becomes `test_api_docs_pages_are_off` and `test_the_api_schema_is_still_served`. Add a check that the 503 body is still exactly `{"detail": "The database is not migrated."}` with the handler installed (the existing test already asserts this; keep it unchanged). |
| `tests/test_api_ui.py` | `test_the_api_docs_win_over_the_ui` becomes `test_the_api_docs_addresses_belong_to_the_ui`. |
| `tests/test_db_engine.py` | A test-only table with a unique column, and `test_a_failing_statement_hides_its_values`. |
| `README.md` | "Backend conventions", **API** bullet: the error body and its rules, `SettingsDep`, the pages being off. **UI route details** bullet: drop the oddity about `/docs/` with a trailing slash, which no longer exists. |
| `docs/architecture.md` | "Where code goes": a row for the API error shape (`src/miles/api/errors.py`). Mention `SettingsDep` beside the shared dependencies. |
| `docs/TESTING_AND_EVALUATION.md` | The PR #79 row "The API documentation is at the default addresses…" expects `docs 200` and `redoc 200`. Change its expected result: both give the UI's answer (503 with no build, the app's page with one), and `openapi.json 200`. |
| `docs/TODO.md` | See "TODO entries". |

### `src/miles/api/errors.py`

- `ErrorItem` (pydantic): `loc: list[str | int]`, `msg: str`, `type: str`.
- `ErrorBody` (pydantic): `detail: str`, `code: str`, `errors: list[ErrorItem] | None = None`.
- `error_response(status_code, code, detail, errors=None) -> JSONResponse`. It dumps `ErrorBody` without `None` fields, so `errors` is absent unless given. The handler uses it, and T4's handler for the service's error type will too.
- `clean_loc(loc, body) -> list[str | int]` and `clean_msg(error) -> str`: pure functions, tested directly.
- The handler for `RequestValidationError`: builds one `ErrorItem` per entry of `exc.errors()` from `clean_loc(entry["loc"], exc.body)`, `clean_msg(entry)` and `entry["type"]`, in pydantic's order, and answers `error_response(422, "validation_failed", "The request isn't valid.", items)`. It reads nothing else from the entry and logs nothing.
- `install_error_handlers(app)`: registers the handler. `create_app` calls it once.

### Tests

All use invented values. One marker string, such as `"synthetic-input-that-must-not-echo"`, is sent as the bad value wherever a value is needed, and each test asserts it isn't in `response.text`.

`tests/test_api_errors.py`. The routes are test-only, added to the `app` fixture with an `APIRouter(prefix="/api")` as `test_session_dependency` does. The body model has a string with a length limit, an integer with a minimum, a list of sub-models, and a field holding a tagged union (`Field(discriminator="kind")`) of two invented models. One member has a model validator that raises a `PydanticCustomError` with a fixed text, and one has a field validator that raises `ValueError` with the value in its message.

- A wrong field: 422, the exact body (`detail`, `code`, `errors`), `content-type` `application/json`, and each entry has exactly the keys `loc`, `msg`, `type`.
- `loc` cases, each with the exact expected list: a top-level field; a field inside the union (tag removed); a list item inside the union (index kept); a missing field inside the union (kept); the custom error raised by the union member's model validator (ends at the union's field); a body that is the union itself (first segment is the tag, removed); a second union nested inside a member (both tags removed).
- A missing tag and an unknown tag: `loc` is the union's field, and the unknown tag's text isn't in the answer.
- The `ValueError` case: `msg` is the fallback text and the value isn't in the answer.
- The custom error: its fixed text arrives unchanged, with its own `type`.
- A body that isn't JSON: one entry with `loc` `[]`, `type` `json_invalid`, and no part of the body in the answer.
- A body that is a list where an object is expected: `loc` `[]`.
- A bad query value: `loc` `["query", "<name>"]`, value not in the answer.
- Every type in the safe list (see "Messages") that the test model can trigger: the marker isn't in `msg`.
- The set of pydantic's own error types is not empty and contains `value_error` and `union_tag_invalid` (guards the way the handler tells pydantic's types from MILES's own).
- 404 and 405 under `/api` still answer FastAPI's default bodies.

`tests/test_api_app.py`:

- A test route that takes `SettingsDep` gets the same object passed to `create_app` (compare a field such as `port` in the answer, and identity through `app.state.settings`).
- `app.state.settings` is set on an app that was built but never started.
- Two apps in one process have their own settings.

`tests/test_api_health.py`, `tests/test_api_ui.py`, `tests/test_db_engine.py`: as in PR #126.

- `test_api_docs_pages_are_off`, parametrised over `/docs`, `/redoc`, `/docs/oauth2-redirect`: with the `client` fixture (no build) each gives 503, and the body holds none of `swagger`, `redoc`, `openapi.json`.
- `test_the_api_schema_is_still_served`: `/openapi.json` gives 200 and lists `/api/health`.
- `test_the_api_docs_addresses_belong_to_the_ui`: with the fake build, `/docs` and `/redoc` return the index; with no build, the "UI not built" page; `/openapi.json` gives 200 with exactly `["/api/health"]` in both.
- `test_a_failing_statement_hides_its_values`: a test-only table `test_engine_unique` with a unique text column, added to `TABLES`. Insert the same invented value twice through a `Session` on the `engine` fixture, which is built by `create_db_engine`, the factory the app uses. Expect `IntegrityError`. The value isn't in `str(error)` and "parameters hidden" is. Check once by hand that the test fails without the flag.

### TODO entries

- Replace "Owner to decide before ML-02 (#3) adds real data: the API documentation pages load outside scripts" with "Owner to confirm `/docs` and `/redoc` stay off": they were turned off without the owner as the cautious choice, `/openapi.json` stays, and the other option is serving the pages' files from MILES. (Same wording as #126, so the two edits merge cleanly.)
- Shorten "The API client doesn't check response shapes and drops error details": the backend's error shape is now set in `src/miles/api/errors.py`; the frontend half is #115.
- Add: "Owner to decide: one error shape for #3 and #17", describing the two shapes and that #93 and #102 haven't started (see Open questions).
- Add: "`Settings` is on `app.state`", noting that once #141 merges it holds the Claude API key as a pydantic secret, that no route may return the object or call `get_secret_value()` outside `miles.ai`, and that #87 and #93 state the opposite rule.
- Add: "`/openapi.json` still describes 422 answers in FastAPI's default shape", since nothing reads it yet.

### Alternatives considered and rejected

- **Leave requirements 7 and 8 to #126.** Rejected: the issue's acceptance lists them, #126 is a draft in another session with no merge date, and ML-02's first table must not land before they're in. The plan copies #126's changes so the duplicate costs a trivial conflict.
- **Use #17's planned shape, `{detail: {code, message}}`.** Rejected for now: it isn't on `main`, the task's brief and the epic scope fix `{detail, code, errors?}`, a string `detail` keeps `health.py`'s answer valid in the same shape, and #17's shape has no place for per-field errors. Flagged for the owner.
- **Put only `private_dir` on `app.state`.** Rejected: the issue asks for `settings` and `SettingsDep`, and later routes may need other fields. The risk is recorded instead.
- **Find the tag segment from the model's schema.** Rejected: it needs a walk over pydantic's core schema, which is internal and changes between versions. Walking the request body is a few lines and uses only public data (`exc.body`).
- **Pass pydantic's `msg` through and remove only `input`.** Rejected: some messages quote the input (probed: `union_tag_invalid` and `value_error`).
- **Replace every message with MILES's own text.** Rejected: a translation table for about 110 types is upkeep nothing asks for. A short safe list plus one fallback is enough.
- **Also handle `HTTPException` and unhandled errors in the new shape.** Rejected: the issue says `health.py`'s answer stays as it is, and the other codes belong to T4.

## Acceptance criteria

- [ ] A test route with a body model that includes a tagged union answers bad input with 422 and exactly `{detail, code, errors}`; each entry has exactly `loc`, `msg`, `type`.
- [ ] `loc` has no leading `body` and no tag segment, in every case listed under "Tests".
- [ ] No value sent by the client appears anywhere in any 422 answer in the tests, including the unknown-tag, `ValueError` and invalid-JSON cases.
- [ ] `GET /api/health` on an unmigrated database still answers 503 with exactly `{"detail": "The database is not migrated."}`. Unknown `/api` paths still answer `{"detail": "Not Found"}`.
- [ ] A route taking `SettingsDep` receives the `Settings` given to `create_app`; `app.state.settings` exists before the app starts.
- [ ] `/docs`, `/redoc` and `/docs/oauth2-redirect` don't serve FastAPI's pages; `/openapi.json` still answers and lists only `/api/health`. The two tests that required the pages now require that they're gone.
- [ ] A failing statement on an engine from `create_db_engine` doesn't show its values in the error's text, and that test fails when `hide_parameters=True` is removed (checked by hand once).
- [ ] `tests/test_api_imports.py` and `tests/test_config.py` pass unchanged. No dependency, lock file or setting changes.
- [ ] Tests written and passing; `npm run check` passes; CI green.
- [ ] Permanent documentation updated: README "Backend conventions" describes the error shape, its no-input rule and `SettingsDep`; `src/miles/api/__init__.py`, `docs/architecture.md` and the PR #79 row in `docs/TESTING_AND_EVALUATION.md` match; the `docs/TODO.md` entries above are closed, changed or added.
- [ ] If #126 merged first, nothing it already did is duplicated.

## Design notes

### Data shape

```json
{
  "detail": "The request isn't valid.",
  "code": "validation_failed",
  "errors": [
    { "loc": ["definition", "items", 1, "id"], "msg": "Field required", "type": "missing" }
  ]
}
```

`errors` is left out, not `null`, for any status other than 422. `detail` is always a string, so `{"detail": "…"}` from an `HTTPException` is a valid subset that only lacks `code`.

### What FastAPI gives the handler (probed on fastapi 0.165.1, pydantic 2.14.4)

| Request | `loc` | `type` | Note |
|---|---|---|---|
| Bad field in a union member | `("body", "definition", "rotation", "items", 0, "id")` | `string_too_short` | `rotation` is the tag |
| Missing field in a union member | `("body", "definition", "rotation", "items", 1, "id")` | `missing` | |
| Custom error from a member's model validator | `("body", "definition", "rotation")` | the custom type | ends in the tag |
| Unknown tag | `("body", "definition")` | `union_tag_invalid` | **`msg` quotes the tag sent** |
| No tag | `("body", "definition")` | `union_tag_not_found` | |
| `ValueError` in a validator | `("body", "definition", "mode", "states")` | `value_error` | **`msg` holds the validator's text** |
| Body is the union itself | `("body", "rotation", "items", 0, "id")` | | tag comes first |
| Not JSON | `("body", 1)` | `json_invalid` | the number is a character position; `exc.body` is the raw text |
| A list where an object is expected | `("body",)` | `model_attributes_type` | |
| Bad query value | `("query", "limit")` | `int_parsing` | |

`exc.body` holds the parsed request body in every case but invalid JSON.

### Cleaning `loc`

If the first segment isn't `body`, return `loc` unchanged (query, path and header errors keep their first segment, so the caller can tell them apart). If `type` is `json_invalid`, return `[]`.

Otherwise drop `body` and walk the rest alongside `exc.body`:

- The current value is an object and the segment is one of its keys, or it's a list and the segment is an index in range: keep the segment and step into that value.
- Otherwise, if the current value is an object, the segment isn't one of its keys, and either it isn't the last segment or `type` isn't `missing`: it's a tag. Drop it and stay on the same value.
- Otherwise (the last segment of a `missing` error, or a value that can't be stepped into): keep this segment and every one after it unchanged, and stop walking.

Why this works: a tag segment names the chosen member, not a key the client sent, and it always sits where the current value is the union's object. The only other segment that isn't a key of its object is the missing field of a `missing` error, which is always last.

Edge cases:

- **A member with a field named like its own tag** (a `rotation` model with a field `rotation`) would be read wrongly. Later tasks mustn't do that; say so in the README line. No schema in scope §3.4 does.
- **Several body parameters** on one route: FastAPI nests them under the parameter's name in both `loc` and `exc.body`, so the walk needs no special case.
- **`loc` can hold a key the client sent**: an extra field that's forbidden, or a key of a free-form mapping. That is needed to point at the field, and it's a name, not a value. Recorded as an assumption.

### Messages

`msg` is decided from `type` alone:

1. `json_invalid`: `"The body isn't valid JSON."`
2. A type in `SAFE_TYPES`, a constant in `errors.py`: pydantic's own `msg`. These messages are built only from the model's limits and names, never from the input. Starting list: `missing`, `extra_forbidden`, `string_type`, `string_too_short`, `string_too_long`, `int_type`, `int_parsing`, `int_from_float`, `float_type`, `float_parsing`, `bool_type`, `bool_parsing`, `list_type`, `dict_type`, `model_type`, `model_attributes_type`, `too_short`, `too_long`, `greater_than`, `greater_than_equal`, `less_than`, `less_than_equal`, `literal_error`, `enum`, `none_required`, `union_tag_not_found`. The executor drops any whose message turns out to hold the input, and adds none without a test that sends the marker.
3. Any other type pydantic defines itself (the members of `pydantic_core.core_schema.ErrorType`, read with `typing.get_args`), including `value_error`, `assertion_error` and `union_tag_invalid`: the fallback `"This value isn't valid."`
4. A type pydantic doesn't define: it was raised by MILES code as a `PydanticCustomError`, and its `msg` passes through.

Rule for later tasks, to go in the README: a validator that needs its own wording raises `PydanticCustomError(type, text)` with a fixed text that has no placeholder for the value. A plain `ValueError` reaches the client as the fallback, so a careless message can't leak.

### Settings on `app.state`

Set in `create_app`'s body, next to building the app, because `settings` is known then and tests that never start the app can still read it. The engine stays in the lifespan.

### Hidden values, exactly

`hide_parameters=True` changes the error's text and SQLAlchemy's own logging. The exception still carries the values in its `params` attribute, so later code must never print or log `error.params`. SQLite's own message names the column, not the value. Values written into the SQL text itself aren't hidden, which is why the README already says to pass data as bound values.

### Documentation pages

`docs_url=None` and `redoc_url=None` remove both pages and `/docs/oauth2-redirect`. Those addresses then fall through to the UI route like any unknown path: the app's `index.html` with a build, the 503 "UI not built" page without one. They aren't reserved as 404s, because that would need a route outside `/api`.

### Manual checks (candidates for the Summarize stage)

- `for p in docs redoc docs/oauth2-redirect; do curl -s -o /dev/null -w "$p %{http_code}\n" http://127.0.0.1:8765/$p; done` gives 503 with no build or 200 (the app's page) with one, never FastAPI's pages. `curl -s http://127.0.0.1:8765/openapi.json` answers 200.
- `curl -s http://127.0.0.1:8765/api/health` is unchanged.
- The 422 shape can't be checked by hand yet: no real route takes a body or a parameter until T4. It's covered by tests only.

### Assumptions

- ASSUMED: this task builds the epic #3 shape `{detail: "<sentence>", code, errors?}`, not epic #17's planned `{detail: {code, message}}` (because nothing is on `main`, the issue and scope §3.6 fix this shape, and #93 hasn't started; the clash is raised in Open questions).
- ASSUMED: `/docs` and `/redoc` off and `hide_parameters=True` are implemented here even though open PR #126 does the same, written identically to #126 (because the issue's acceptance requires them and #126 may not merge first); if #126 merges first the executor drops these parts.
- ASSUMED: the whole `Settings` object goes on `app.state`, although #87 and #93 in epic #17 say it must not (because the issue asks for exactly that, and the key added by PR #141 is a pydantic secret that doesn't print); the README states that no route returns the object or a secret.
- ASSUMED: new tests don't pass `base_url` unless `BASE_URL` already exists in `tests/conftest.py` when the work starts (because the Host check is #126's, not on `main`).
- ASSUMED: the tag segment is found by walking the request body, and a union member may not have a field named like its own tag (because the schema route needs pydantic internals, and no planned schema has such a field).
- ASSUMED: errors outside the body (query, path, header) keep their whole `loc`, first segment included (because the issue only says to drop the leading `body`, and the caller needs to tell a query error from a body field).
- ASSUMED: `loc` may contain a key the client sent, such as a forbidden extra field's name (because it's needed to locate the problem and is a name, not a value).
- ASSUMED: invalid JSON answers 422 `validation_failed` with one entry, `loc` `[]` and a fixed message (because the character position FastAPI reports isn't a path into the JSON).
- ASSUMED: pydantic's own messages pass through only for a short safe list; every other built-in type gets `"This value isn't valid."`; types pydantic doesn't know are MILES's own and pass through (because "no message quotes a value" must hold by default, not by each validator's care).
- ASSUMED: pydantic's own types are read from `pydantic_core.core_schema.ErrorType`, and importing `pydantic_core` directly is not a new dependency (because pydantic can't be installed without it; a test fails loudly if that list moves).
- ASSUMED: the fixed texts are `"The request isn't valid."`, `"The body isn't valid JSON."` and `"This value isn't valid."` (because none was given; they can be reworded without changing the contract, since callers match on `code` and `type`).
- ASSUMED: `HTTPException` answers (404, 405, health's 503) get no `code` and no handler (because the issue says health's answer is unchanged and the other codes are T4's).
- ASSUMED: unhandled errors still answer a plain-text 500 (because the issue doesn't mention it, and `stored_data_invalid` is T4's).
- ASSUMED: `/openapi.json` keeps describing 422 answers in FastAPI's default shape (because nothing reads the schema and correcting it isn't asked for); noted in `docs/TODO.md`.
- ASSUMED: `error_response` is a public helper in `errors.py` (because the handler needs it and T4's handler must produce the same body).
- ASSUMED: `docs/architecture.md` and the PR #79 row in `docs/TESTING_AND_EVALUATION.md` are updated as well as the README (because `docs/TODO.md` asks to keep the architecture page current, and the row would otherwise expect `docs 200`).
- ASSUMED: the "API client drops error details" entry in `docs/TODO.md` is shortened, not closed (because its frontend half is #115).

## Open Questions

None block this task. For the owner or the planning session:

1. **Two error shapes are planned.** Epic #3 (this task) uses `{detail: "<sentence>", code, errors?}`; epic #17's #93 and #102 plan `{detail: {code, message}}`. Whichever merges second should adopt the first. If this one stays, #93 and #102 need their text changed.
2. **`Settings` on `app.state`.** Epic #17 (#87, #93) says it must not be there; this task puts it there for `private_dir`. Keep it, or expose only the fields routes need?
3. **#126 and this task both turn the pages off and hide statement values.** Which should merge first? This plan works either way.
4. `/docs` and `/redoc` stay off, or are served from MILES? (Already an owner decision in `docs/TODO.md`.)
