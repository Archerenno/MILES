# Garmin key settings, the key guide and the plan's record (#450)

## Source
Issue #450 (epic #411, task T1). Scope `plan/epics/issue-411-garmin-runs/scope.md` §2.1, §2.4, §2.11 "Key and token", §3.8 (settings table and guess), §3.14, §4 "Secrets" and "Manual steps".

## Acceptance criteria
- `test_settings_has_exactly_expected_fields` and `test_env_example_matches_settings_defaults` are updated and pass; `fake_settings` in `tests/fake_claude_server.py` covers both fields.
- Blank and whitespace-only values give `None`. `repr(settings)` and a start error never show the key.
- `tests/test_isolation.py` proves `GARMIN_*` is cleared.

The issue's "Delivers" list is also required: the two settings, `.env.example`, `docs/setup/garmin-key.md`, the `GARMIN_*` clearing in `tests/conftest.py`, the "Settings" paragraph in `docs/architecture.md`, and the ML-50 row and decision entry in `plan/MASTER_PLAN.md`.

## Approach
- `src/miles/config.py`: add both fields to the shared `_blank_is_unset` validator, as `anthropic_api_key` does. No format check on the key.
- `cli._describe_setting` needs no change: it prints pydantic's message, which doesn't echo the input, so a key pasted on the expiry line isn't shown. A test covers that case.
- `tests/conftest.py`: add `GARMIN_` to the cleared prefixes.
- The guide doesn't mention the check command (T4). It says MILES doesn't use the key yet.
- The decision entry is dated 2026-12-28, the day of the owner's approval. Earlier entries stay as history.

## Assumptions
- `ASSUMED:` The ML-50 row says "In progress" and depends on ML-01 (because this is the epic's first task and #411 depends on #2).
