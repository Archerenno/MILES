# T12: Priority waterfall primitive, schema (#120)

## Source

Issue #120 (ML-02, epic #3), including its "Changed 2026-12-31: backend only" note. [Epic scope](epics/issue-3-systems-framework/scope.md) §3.4 (shared rules and item 2), §3.8, §5 and §7 (the depth assumption).

## Acceptance criteria

From the issue, word for word:

1. Valid and invalid cases are tested: too deep, a duplicate id across levels, an unknown field, an over-long list. Each failure is a 422 with a `loc` naming the nested field.
2. A waterfall can be created, edited and archived through the API.

From "Delivers", word for word:

3. Backend: the `waterfall` definition schema added to the union. Every item has `id`, `label` and `items`. Sub-lists nest two levels below the top list, and an item at the second level must have empty `items`. Item ids are unique across the whole definition, at every level. State is `{}` and `derived` is `{}`.
4. `systems.examples.json` gains a waterfall definition and state, checked by the backend test. `docs/systems-framework.md` gains the kind.

## Approach

- `src/miles/systems/waterfall.py` (new): one model per level, because the depth is fixed and each error path then follows from the types. The deepest level's `items` has a maximum length of 0, so anything in it is refused at that `items` field without being validated further.
- `src/miles/systems/kinds.py`: a `KINDS` entry and a union member. No change to the service, routes, tables or other shared code: nesting already works with the shared id check and `loc` cleaning.
- Tests: `tests/test_systems_definitions.py` for the schema and hooks, `tests/test_api_primitives.py` for the routes, `tests/test_systems_examples.py` for the examples.
- `docs/systems-framework.md`: the kind, and the sentences that said rotation is the only one. The issue asks for this doc change in this PR.
- No frontend code. The examples file only gains keys, so no type is needed.

## Assumptions

- ASSUMED: "two levels below the top list" means three levels of items in all (top, sub-list, sub-sub-list), and the third level's `items` must be empty (because that is the scope's example and §7's "two levels of sub-lists below the top list").
- ASSUMED: the 200-entry limit applies to each list, with no limit on the whole definition (because §3.4 limits a list, and nothing states a total).
- ASSUMED: the Systems pages are left as they are, so a waterfall made through the API is listed by its kind name, and opening its page shows the page's error fallback (because the issue says to build no UI).
