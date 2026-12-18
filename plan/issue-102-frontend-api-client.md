# Frontend API client: a JSON write helper

Issue #102 (epic #17, task T17). Scope: `plan/epics/issue-17-miles-chat-core/scope.md` §2.3 ("API client", "Loading data"), §3.9 ("Errors"), §3.10 ("API client"), §6.6 item 34.

## Problem statement

The Chat section (T19 onwards) sends messages, retries, deletes conversations and answers questions. All of these are writes. Today a caller of `apiFetch` in `frontend/src/api/client.ts` has to set the method, the JSON body and the `Content-Type` header itself, so every write would repeat the same three lines and could get one wrong. This task adds one small shared helper for that.

The other half of the original T17, `ApiError.code`, moved to #115 (epic #3, T7) by the owner decision of 2026-12-18. It isn't built here.

### State of `main` and work in flight (checked 2026-12-18)

- `origin/main` has `apiFetch<T>(path, init?)` and an `ApiError` with only `status`. There is no write helper and no caller that writes.
- **#115** (`feat/issue-115-frontend-foundations`) holds only its plan so far, with no code and no PR. It will change `ApiError` (adds `code`, `detail`, `errors`), one line of `apiFetch`, `client.test.ts`, the README "Frontend conventions", the "API client" paragraph in `docs/architecture.md`, and the "API client" entry in `docs/TODO.md`. Its plan says explicitly that the write helper is left to this task.
- **PR #149** (#109) is backend only. It touches no frontend file, but it edits the same `docs/TODO.md` "API client" entry.
- This task **depends on #115** (the issue says so). See "Order of work" under Design notes.

## Requirements

### Functional

1. **A write helper.** `frontend/src/api/client.ts` exports `apiWrite<T>(method, path, body?, init?)`. `method` is one of `"POST"`, `"PUT"`, `"PATCH"`, `"DELETE"`. `path` follows the same rule as in `apiFetch` (starts with `/`, relative to `/api`).
2. **With a body.** When `body` isn't `undefined`, the request carries the given method, `JSON.stringify(body)` as its body, and the header `Content-Type: application/json`.
3. **Without a body.** When `body` is `undefined` (for example a `DELETE`), the request carries the method, no body and no `Content-Type` header.
4. **Other options pass through.** `init` takes the rest of `RequestInit` except `method` and `body` (the type leaves them out). `signal` and any caller headers reach `fetch`. If a caller's headers include `Content-Type` and there is a body, the helper's `application/json` wins.
5. **It goes through `apiFetch`.** The helper builds the options and calls `apiFetch<T>`. So a write gets the same behaviour as a read: the `/api` prefix, the parsed JSON answer, an `ApiError` on a non-2xx status (with the `code` that #115 adds), and fetch's own error on a network failure.
6. **`apiFetch` is unchanged.** Same signature, same behaviour. `getHealth` and Home are untouched.

### Non-functional

- **No new dependency.** `frontend/package.json` and `frontend/package-lock.json` aren't in the diff. No data-fetching library.
- **Privacy.** The helper never logs or renders the request body or an error body's raw text. It adds nothing to `ApiError.message`.
- **Tests** stub `fetch` with `vi.stubGlobal`, import from `vitest`, use invented data only, and make no real request.
- **Hard rule 7 (manual steps, keyboard-first).** This task adds no screen, action or manual step, so nothing is registered and nothing changes for the keyboard.
- **Hard rule 8 (design).** No visual change.
- `fetch(` still appears only in `frontend/src/api/client.ts` (the check in `docs/TESTING_AND_EVALUATION.md` stays true).
- `npm run check` passes.

## Proposed implementation

### Files

| File | Change |
|---|---|
| `frontend/src/api/client.ts` | Add the `WriteMethod` type and `apiWrite`. Nothing else changes. |
| `frontend/src/api/client.test.ts` | A new `describe("apiWrite")` block. Existing tests unchanged. |
| `README.md` | "Frontend conventions": one bullet for the write helper. |
| `docs/architecture.md` | "API client" paragraph: one sentence saying writes go through `apiWrite`. |
| `docs/TODO.md` | Only if needed: see "Docs" below. |

### `client.ts`

```ts
export type WriteMethod = "POST" | "PUT" | "PATCH" | "DELETE";

/**
 * A write to the backend. Sends `body` as JSON when it's given. Otherwise the same as `apiFetch`.
 */
export function apiWrite<T>(
  method: WriteMethod,
  path: string,
  body?: unknown,
  init?: Omit<RequestInit, "method" | "body">,
): Promise<T>
```

- With a body: copy the caller's headers with `new Headers(init?.headers)`, `set("Content-Type", "application/json")`, and call `apiFetch<T>(path, { ...init, method, headers, body: JSON.stringify(body) })`.
- Without a body: call `apiFetch<T>(path, { ...init, method })`.
- About ten lines. No `any`.

### Tests (`client.test.ts`)

Read the call that reached the `fetch` stub and check its parts (the URL, `init.method`, `init.body`, and `new Headers(init.headers).get("Content-Type")`).

1. A `POST` with a body requests `/api<path>` with method `POST`, `Content-Type: application/json`, the body as a JSON string, and returns the parsed answer.
2. A `DELETE` with no body sends the method, no body and no `Content-Type`.
3. `signal` and a caller's own header are passed on, and the caller's `Content-Type` is replaced when there is a body.
4. **A coded error from a write:** the stub answers a `POST` with 409 and the MILES body `{ detail: "…", code: "some_code" }` (invented values). The call rejects with an `ApiError` whose `status` is 409 and whose `code` is `"some_code"`. This test needs #115.
5. A network failure from a write reaches the caller as fetch's own error.

### Docs

- **README, "Frontend conventions":** a bullet such as "**Writes.** Use `apiWrite(method, path, body)` from `api/client.ts` for `POST`, `PUT`, `PATCH` and `DELETE`. It sets the method, the JSON body and `Content-Type`, and otherwise behaves as `apiFetch`. Every answer must be JSON, so a route answers with a small JSON body, not `204`." Put it beside the `ApiError` bullet that #115 adds.
- **`docs/architecture.md`, "API client":** one sentence to the same effect.
- **`docs/TODO.md`:** the "drops error details" half of the "API client" entry belongs to #115, which closes or shortens it. Here, only check that the entry doesn't still say error details are dropped once #115 is in. Change nothing else in that file.

### Alternatives considered and rejected

- **One helper per method (`apiPost`, `apiDelete`, …).** Rejected: four near-identical exports where one does it; the scope asks for "a small helper".
- **Change `apiFetch` to take a `json` option.** Rejected: the scope and the issue say `apiFetch` keeps its signature.
- **Handle an empty `204` answer.** Rejected: not asked for. The scope's routes answer with a small JSON body for this reason (§3.9, `DELETE`).
- **Build `ApiError.code` here if #115 isn't in yet.** Rejected: the issue says not to build it again, and two branches changing the same class would conflict.
- **Skip the coded-error test and ship the helper before #115.** Rejected: the issue lists that test as an acceptance criterion.

## Acceptance criteria

- [ ] `apiWrite` exists with the signature above; `apiFetch` and `ApiError` are not changed by this PR.
- [ ] `frontend/src/api/client.test.ts` covers a write sending the right method, header and body (tests 1 to 3), a coded error from a write (test 4) and a network failure (test 5).
- [ ] The existing Home and client tests pass unchanged.
- [ ] `frontend/package.json` and `frontend/package-lock.json` aren't in the diff.
- [ ] Tests are written and passing, `npm run check` passes, and CI is green.
- [ ] Permanent documentation is updated: README "Frontend conventions" and `docs/architecture.md`.

## Design notes

### Order of work

Execute starts only when #115 is on `main`. First step: fetch, rebase this branch onto `origin/main`, and confirm that `ApiError` has `code`. If it doesn't, stop and report; don't add it here. After #115 merges, expect small conflicts only in `client.test.ts` (both add tests at the end), the README bullet list and `docs/architecture.md`; rebasing first avoids them.

### Edge cases

- `body` of `null`, `0`, `""` or `false` is a body: it's sent as JSON. Only `undefined` means "no body".
- `init.headers` may be a `Headers` object, a plain object or a list of pairs; `new Headers(...)` accepts all three.
- A `GET` isn't a `WriteMethod`; reads keep using `apiFetch`.
- The answer is always parsed as JSON, as in `apiFetch`. A route that answers with an empty body would fail; none is planned.

### Overlap with other work

- **#115:** same file (`client.ts`), different parts. #115 changes `ApiError` and the `throw` line in `apiFetch`; this task only adds a new export below them. No contradiction: #115's plan leaves the write helper to this task.
- **PR #149 (#109):** backend only. The error body it defines, `{detail, code, errors?}`, is the one the issue names, and test 4 uses that shape. If the owner's shape decision changed again, only the invented body in test 4 would change, not the helper.
- **Epic scope §3.9** still shows the older `{detail: {code, message}}` shape. The issue replaces it; this plan follows the issue.

## Open Questions

None that block. Assumptions made in pipeline mode:

- ASSUMED: this PR is built only after #115 merges, and Execute stops if `ApiError.code` isn't on `main` (because the issue depends on #115, says not to build `code` again, and lists a coded-error test as an acceptance criterion).
- ASSUMED: one helper named `apiWrite(method, path, body?, init?)` (because the scope asks for "a small helper" and names no signature; one function covers send, retry, delete and answer).
- ASSUMED: with no body, no `Content-Type` is sent (because a header describing a body that isn't there is wrong, and `DELETE /chat/conversations/{id}` has none).
- ASSUMED: the helper's `Content-Type` wins over a caller's when there is a body (because the body is always JSON).
- ASSUMED: empty `204` answers stay unsupported (because the scope has routes answer with a small JSON body instead).
- ASSUMED: `docs/architecture.md` gets one sentence too, although the issue names only the README (because that page describes the API client and should stay current).
- ASSUMED: the `docs/TODO.md` "drops error details" entry is left to #115 (because `ApiError.code` moved there; this task only checks the entry is no longer wrong).
- ASSUMED: test 4 uses the body `{detail, code}` from the issue, not the `{detail: {code, message}}` in scope §3.9 (because the issue records the owner decision of 2026-12-18 that replaces it).
