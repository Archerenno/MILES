# iCloud credential settings (issue #155, epic #5 task T1)

## Problem statement

ML-07 (#5) pulls the owner's personal calendar from iCloud over CalDAV. That needs an Apple ID and an app-specific password, and MILES has no setting for either. The setup guide on `main` also tells the owner to put `ICLOUD_USERNAME` and `ICLOUD_APP_PASSWORD` in `.env`. `Settings` uses the prefix `MILES_` and `extra="ignore"`, so those keys would be ignored without any message, and the owner would see "not configured" with no hint why (scope §6.1 item 1).

This task adds the two settings and corrects the guide. Nothing reads the settings yet: deciding whether the iCloud source is configured is T7, and the provider comes later.

Epic scope: `plan/epics/issue-5-calendar/scope.md` §2.3, §3.2 (settings table), §6.1 item 1, §2.8.

## Requirements

### Functional

1. `Settings` has two new fields, `icloud_username` and `icloud_app_password`, both `SecretStr | None` with default `None`. They're read from `MILES_ICLOUD_USERNAME` and `MILES_ICLOUD_APP_PASSWORD`.
2. A blank or whitespace-only value for either field gives `None`, from the environment, from `.env` and from an init argument. This is done by adding the two field names to the existing `mode="before"` validator of `anthropic_api_key`. `env_ignore_empty` isn't used.
3. A non-blank value is kept exactly as typed (no stripping), as for `anthropic_api_key`.
4. `.env.example` has `MILES_ICLOUD_USERNAME=` and `MILES_ICLOUD_APP_PASSWORD=`, both empty, each with one comment line that points to `docs/setup/calendar-credentials.md`. Loading `.env.example` still equals the defaults.
5. `docs/setup/calendar-credentials.md` uses the `MILES_ICLOUD_*` names in both places (the table and the `.env` snippet) and says a secret takes effect at the next start. Its status stays "deferred".
6. `docs/architecture.md` "Settings" gives the new count (nine) and names the two fields and their variables.
7. `README.md` "Settings" lists nine keys, with one bullet for each new key (see Assumptions).

### Non-functional

- **Security.** Neither value appears in `repr(settings)` or `str(settings)`. A start error never shows either value, whether the bad setting is one of these two or another one (`_load_settings` and `_describe_setting` in `src/miles/cli.py`, which need no change). No validator message repeats a value.
- **Privacy.** Tests and docs use invented values only (for example `someone@example.invalid` and `abcd-efgh-ijkl-mnop`). Nothing reads `private/` or `.env`.
- **Manual steps are fast (hard rule 7).** The owner's whole iCloud setup stays two lines in `.env` and a restart. The `.env.example` lines are already there to fill in after `cp .env.example .env`, so no key name is typed by hand.
- **Scope.** No other setting: no time zone, interval, window size or auto-pull switch. No calendar code, no Google files, no "is it configured" logic.
- No new dependency. No UI change, so `docs/design.md` and keyboard rules don't apply.

## Proposed implementation

### Files to change

| File | Change |
|---|---|
| `src/miles/config.py` | Add the two fields after `anthropic_api_key`'s group (after `ai_nzd_per_usd`, so the AI fields stay together), each with a docstring naming its variable and "`None` when unset or blank". Change the validator's decorator to `@field_validator("anthropic_api_key", "icloud_username", "icloud_app_password", mode="before")`. Update the module docstring's last paragraph so it says the Claude API key and the two iCloud values are secrets and blank counts as unset. |
| `.env.example` | Append the two keys, each under one comment line, for example `# Apple ID email for the iCloud calendar. Leave blank until set up: docs/setup/calendar-credentials.md.` and `# iCloud app-specific password. Leave blank until set up: docs/setup/calendar-credentials.md.` |
| `tests/test_config.py` | Change the two pinned tests; add the new cases listed under "Tests". |
| `tests/test_cli.py` | Add the start-error cases listed under "Tests". |
| `docs/setup/calendar-credentials.md` | Rename the keys on the four lines; add a step about restarting. Details under "The setup guide and PR #74". |
| `docs/architecture.md` | "Settings": "Seven exist" becomes "Nine exist", with the two fields and variables added to both lists. Say the three secret fields share the blank-means-`None` validator, and widen "a key can't fail validation" to the three secrets (a string from the environment or `.env` always validates as `SecretStr`). |
| `README.md` | "It has seven keys" becomes "nine", plus two bullets in the same style as the `MILES_ANTHROPIC_API_KEY` one, each linking to `docs/setup/calendar-credentials.md`. |

`src/miles/cli.py` isn't changed. `_describe_setting` already prints `MILES_<FIELD>: <pydantic message>`, and pydantic's messages for a `SecretStr` field don't contain the input. The new tests prove this.

### Key decisions

- **Keep the validator's name `_blank_key_is_no_key`.** The epic scope and other T-tasks refer to it by name, and a rename adds churn for no behaviour change. Its body is unchanged.
- **One validator for all three fields, no new helper.** This is the "extend" the issue asks for.
- **`icloud_username` is a secret type** even though an email isn't a password, as scope §3.2 decides: printing the settings never shows it.

### Alternatives rejected

- **`env_ignore_empty=True` on the model.** Rejected before (`docs/architecture.md`, "Settings"): it changes how a blank `MILES_PORT=` or `MILES_DB_PATH=` behaves and misses whitespace-only values. The issue forbids it.
- **`hide_input_in_errors=True`.** Not needed: these fields can't fail from the environment or `.env`, and the CLI prints only each error's message. Not in the issue.
- **A special case in `_describe_setting` for the new fields**, like the one for `port`. Not needed, since the message can't carry the value; a test pins that.
- **A second validator for the iCloud fields.** Same body twice.

### The setup guide and PR #74

`planning/session-2` (PR #74, still open on 2026-12-18) renames the same four lines of the guide and changes nothing else in it. To merge cleanly in either order:

- Make exactly these four lines, byte for byte as PR #74 has them:
  - `| Apple ID email | \`.env\`: \`MILES_ICLOUD_USERNAME\` |`
  - `| iCloud app-specific password | \`.env\`: \`MILES_ICLOUD_APP_PASSWORD\` |`
  - `   MILES_ICLOUD_USERNAME=your-apple-id-email`
  - `   MILES_ICLOUD_APP_PASSWORD=xxxx-xxxx-xxxx-xxxx`
- Add the restart note as a **new step 4 after** the existing step 3 ("MILES connects via CalDAV…"), not next to the snippet, so the new line doesn't touch the lines PR #74 edits. Suggested text: "MILES reads `.env` only when it starts, so restart MILES after adding or changing these lines. Use the names exactly as shown: MILES ignores a key it doesn't know, without a warning."
- Before opening the PR, run `git fetch origin` and check whether PR #74 has reached `main`. If it has, merge `origin/main`, keep its wording on those lines and keep the new step on top.
- Leave the status line, the Google section and the last paragraph as they are. The Google sign-in step is T23.

### Tests

In `tests/test_config.py` (new invented constants, for example `FAKE_APPLE_ID = "someone@example.invalid"` and `FAKE_APP_PASSWORD = "abcd-efgh-ijkl-mnop"`):

1. `test_settings_has_exactly_expected_fields`: the set gains `icloud_username` and `icloud_app_password`.
2. `test_env_example_matches_settings_defaults`: the key set gains the two variables; assert both are `""`. The existing `from_example == defaults` check then proves blank means the default.
3. Defaults: both fields are `None` with no `.env` and no variables.
4. Blank in the environment (`""`, `"   "`, `"\t"`), for each of the two fields: the field is `None` and the settings equal the defaults.
5. Blank in a `.env` file (`KEY=` and `KEY="  "`), for each field: same result.
6. Kept as a secret: with both set, `get_secret_value()` returns each exactly, and neither value is in `repr(settings)` or `str(settings)`.
7. A value with surrounding spaces is kept as typed (pins requirement 3).
8. The environment beats `.env` for each field.
9. A bad cap with both iCloud values set: the `ValidationError` names only the cap, and neither value is in `str(error)` or `repr(error.errors())`.

Prefer parametrising the existing `anthropic_api_key` tests over the three fields where that reads clearly; otherwise add sibling tests.

In `tests/test_cli.py`:

10. Both iCloud values set plus a bad cap: `main(["serve"])` returns 1, stderr names `MILES_AI_MONTHLY_CAP_NZD`, and neither value is in stderr.
11. A start error **for** either field: patch `cli.load_settings` to return `Settings(icloud_username=["made-up-secret"], icloud_app_password=["made-up-secret"])`, as `test_any_other_bad_setting_is_named_but_its_value_is_not_shown` does. Stderr contains `MILES_ICLOUD_USERNAME: ` and `MILES_ICLOUD_APP_PASSWORD: `, and doesn't contain `made-up`.

`tests/conftest.py` already clears every `MILES_*` variable, so no fixture changes.

## Acceptance criteria

- [ ] `Settings.model_fields` is exactly the seven existing fields plus `icloud_username` and `icloud_app_password`; both are `SecretStr | None`, default `None`.
- [ ] Blank or whitespace-only values for either field give `None`, from the environment and from `.env`.
- [ ] `repr(settings)` and `str(settings)` show neither value.
- [ ] A start error for either field, or for another field while these are set, never shows either value (tests 10 and 11).
- [ ] `.env.example` has both keys, empty, each with one comment line pointing to `docs/setup/calendar-credentials.md`.
- [ ] `test_settings_has_exactly_expected_fields` and `test_env_example_matches_settings_defaults` are changed on purpose and pass.
- [ ] `env_ignore_empty` isn't used; no other setting is added; `src/miles/cli.py` is unchanged.
- [ ] `docs/setup/calendar-credentials.md` has the `MILES_ICLOUD_*` names (the four lines match PR #74's wording), says a secret takes effect at the next start, and still says "deferred".
- [ ] `docs/architecture.md` "Settings" and `README.md` "Settings" give nine settings and name the new ones.
- [ ] No real credential, Apple ID or personal data in code, tests, docs, the PR or commits.
- [ ] Tests written and passing; `npm run check` passes; CI green.
- [ ] Permanent documentation updated to reflect the change (the three docs above).

## Design notes

**Data shape.**

| Field | Variable | Type | Default |
|---|---|---|---|
| `icloud_username` | `MILES_ICLOUD_USERNAME` | `SecretStr \| None` | `None` |
| `icloud_app_password` | `MILES_ICLOUD_APP_PASSWORD` | `SecretStr \| None` | `None` |

**Edge cases.**

- Only one of the two set: allowed here. Each field is independent; T7 decides that the source needs both and reports which is missing.
- A quoted blank in `.env` (`MILES_ICLOUD_USERNAME="  "`): dotenv parsing strips the quotes, the validator sees whitespace, the result is `None`.
- No format check on the email or the password (no `@` rule, no `xxxx-xxxx-xxxx-xxxx` rule). A check would need a message, and a wrong value is reported later by the provider as `auth_failed`.
- A non-string init argument (only possible in code, never from `.env`) fails with pydantic's type message, which doesn't contain the input. `str(ValidationError)` itself does include the input, which is why the CLI prints only `detail["msg"]`. This is unchanged behaviour.
- The old unprefixed names (`ICLOUD_USERNAME`) stay ignored. No alias is added: the guide was never followed (status "deferred"), so nobody has them in `.env`.
- Equality: `SecretStr` compares by value, so `from_example == defaults` keeps working.

**Order of work.** Tests first for the two pinned tests (they fail), then `config.py` and `.env.example`, then the remaining tests, then the docs.

## Assumptions

- ASSUMED: `README.md` "Settings" is updated too, from seven keys to nine with two new bullets (because it states the exact count and lists every key, so leaving it would make a permanent doc wrong; the issue's list names only `docs/architecture.md`, but the plan must keep permanent docs true).
- ASSUMED: the validator keeps its name `_blank_key_is_no_key` and only its field list grows (because the epic scope and later tasks cite that name, and "extended" doesn't ask for a rename).
- ASSUMED: non-blank values aren't stripped (because the issue says to follow the `anthropic_api_key` pattern exactly, and that field keeps a non-blank key as typed).
- ASSUMED: the two fields go after `ai_nzd_per_usd` in `Settings`, and their keys at the end of `.env.example` (because that keeps the AI settings together and field order has no effect on behaviour).
- ASSUMED: the guide's four key-name lines are written exactly as PR #74 has them, and the restart note is a new step 4 (because PR #74 is still open, and identical lines plus a separate new line merge cleanly in either order).
- ASSUMED: the restart step also says unknown key names are ignored without a warning (because that is the hazard in scope §6.1 item 1, and one sentence prevents it; drop it in review if unwanted).
- ASSUMED: no rows are added to `docs/TESTING_AND_EVALUATION.md` by this plan (because nothing reads the settings yet and the summary stage drafts manual test rows; the automated tests cover every acceptance item).
- ASSUMED: no check that the two values are well formed, and no rule that both must be set together (because the issue defines only the fields, and "is it configured" is T7).

## Open questions

None that block the work. For review: whether the `README.md` edit and the "unknown keys are ignored" sentence in the guide are wanted (both are recorded as assumptions above).
