# PR #306: Days off, service and API (issue #291, T6 of epic #121)

[PR #306](https://github.com/Archerenno/MILES/pull/306), [issue #291](https://github.com/Archerenno/MILES/issues/291), [plan](../../plan/issue-291-days-off-service.md).

## 1. Criticality
Criticality: low

- Technical risk: low. This is new, isolated code with thorough tests: one small service, three routes and no migration. The worst mistake would mark or unmark a wrong day, which would later skew the weekly average. Nothing uses the routes yet, so reverting the PR puts things right. Marks are one plain row per day, in a table that already existed.
- Design decisions: low. The owner sees no change until the Hours page gets its controls (T12); see §3.
- Considered higher: high, because the routes will store and delete the owner's real days off. It didn't apply: nothing calls them yet, only marks the owner asks to remove are deleted, and a mark is quick to re-enter. Med, because no automated test covers the criterion that the architecture page lists the routes. That criterion is about documentation, not behaviour.
- Criteria resting only on testing-table rows: 10 (the architecture page lists the routes)

## 2. What was built

**The problem.** The focus timer will show an average of hours per working day. Without a way to say "I wasn't meant to work that day", a holiday would drag that average down. This PR stores those days; the average itself is T5, and the controls are T12.

**Marking and unmarking.** One request marks a day or a whole range, and another unmarks one. Each day is stored on its own, so removing the middle of a holiday leaves the days on both sides, with no range-splitting logic. Repeating a request, or marking over days that are already marked, changes nothing extra. This lives in `src/miles/timer/days_off.py`.

**Reading.** A third request gives the marked days inside a range, in order. The routes are in `src/miles/api/days_off.py`, in their own file so that the other timer tasks can be built alongside.

**Bad input.** Days must be real and written `YYYY-MM-DD`, the end can't be before the start, and a range holds at most 62 days. Anything else is refused with fixed wording that never repeats what was sent.

**Compared with the plan:** built as planned, with no divergence. It was approved in the first review round.

## 3. Design decisions

There is no conceptual change for the owner yet, because no screen uses the routes. The planner made four choices, which shape what T12 can show:

1. **ASSUMED: both `POST` routes answer with every marked day from the server's local today onwards**, with no upper limit, whatever range was sent. That is the list the Hours page shows, and it covers days more than 62 days ahead. A past day just marked is stored but isn't in the answer.
2. **ASSUMED: all three answers are `{"days": ["YYYY-MM-DD", ...]}`.**
3. **ASSUMED: `GET` has the same bounds as the `POST` bodies, `end` included**, so a range holds 1 to 62 days. T12 must cover later days in its own way.
4. **ASSUMED: `start` is 1900-01-01 or later and `end` 3000-01-01 or earlier**, as the calendar route bounds a range.

## 4. Technical notes

1. **Two requests at once.** Marking inserts each day and skips any that exist, without looking first. Looking first could let two requests both see "not marked", and one would then fail with an error.
2. **Failed saves.** Both write routes use the shared commit guard, so a failed save can't be stored later by accident or leave the database locked.
3. **`end` is included here but not in the calendar route.** Mixing them up in the frontend would mark or show one day too many or too few.
4. **T12 has two gaps to handle.** The first page load can't fetch an open-ended list in one request, and days joined into a range longer than 62 days need more than one request to remove. Recorded in `docs/TODO.md`.
5. **"Today" is worked out in the days-off module**, not in a shared helper, so that T5 can be built alongside without both adding the same file.

## 5. Check before merging

Nothing needs a formal review. If you'd rather have a past day appear in the answer after marking it, say so before T12 is built (§3, item 1).

## 6. Docs updated

- `docs/architecture.md`: lists the three routes (added with the code).
- `docs/conventions/backend.md`: a "Days off" bullet with the range, answer and race rules.
- `docs/TODO.md`: the two gaps for T12.
- `docs/manual-tests/days-off-routes.md`: new, with the setup and the table in §7.
- `docs/manual-tests/commit-guard.md`: no longer says that only two routes use the guard.

## 7. Manual testing for this branch

Run the setup block in [`docs/manual-tests/days-off-routes.md`](../manual-tests/days-off-routes.md) once first. It must end with `ready`. Each live row starts its own app and sets `$BASE_URL` itself.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | A range is marked in one step, and `GET` gives only the marked days of its range, in order | `. "$TEMP/miles-pr306/env.sh"; start; mark 2041-03-20 2041-03-20; mark 2041-03-17 2041-03-18; get 2041-03-18 2041-03-31; stop` | `{"days":["2041-03-20"]} 200`, `{"days":["2041-03-17","2041-03-18","2041-03-20"]} 200`, `{"days":["2041-03-18","2041-03-20"]} 200` | cli | ✅ auto: all three replies matched, each 200 |
| 2 | Marking again, or over a partly marked range, is safe | `. "$TEMP/miles-pr306/env.sh"; start; mark 2041-03-18 2041-03-18; mark 2041-03-17 2041-03-19; mark 2041-03-17 2041-03-19; stop` | `{"days":["2041-03-18"]} 200`, then `{"days":["2041-03-17","2041-03-18","2041-03-19"]} 200` twice | cli | ✅ auto: one day, then the three days twice, each 200 |
| 3 | Removing the middle of a range keeps both sides, and removing again is safe | `. "$TEMP/miles-pr306/env.sh"; start; mark 2041-03-17 2041-03-21; remove 2041-03-18 2041-03-20; remove 2041-03-18 2041-03-20; stop` | All five days from `2041-03-17` to `2041-03-21` with `200`, then `{"days":["2041-03-17","2041-03-21"]} 200` twice | cli | ✅ auto: five days, then 17 and 21 twice, each 200 |
| 4 | Past days can be marked, but the `POST` answers list only today onwards | `. "$TEMP/miles-pr306/env.sh"; start; mark 2020-03-17 2020-03-17; get 2020-03-17 2020-03-17; D=$(date +%F); [ "$(mark $D $D)" = "{\"days\":[\"$D\"]} 200" ] && echo "today only"; stop` | `{"days":[]} 200`, `{"days":["2020-03-17"]} 200`, `today only` | cli | ✅ auto: `{"days":[]}` 200, the 2020 day from GET 200, `today only` |
| 5 | A range holds at most 62 days, on all three routes | `. "$TEMP/miles-pr306/env.sh"; start; mark 2041-05-01 2041-07-01 \| grep -o 2041- \| wc -l; for r in mark remove get; do $r 2041-05-01 2041-07-02; done; stop` | `62`, then three lines, each with `"msg":"A range can hold at most 62 days."`, `"type":"range_too_long"` and `422` | cli | ✅ auto: `62`, then three `range_too_long` 422 replies with the expected message |
| 6 | An end before the start, and days outside 1900 to 3000, are refused without repeating them | `. "$TEMP/miles-pr306/env.sh"; start; mark 2041-03-18 2041-03-17; mark 1899-12-31 1899-12-31; mark 3000-01-02 3000-01-02; stop` | Three `422` answers with the types `end_before_start`, `date_too_early` and `date_too_late`, in that order. None contains a day that was sent | cli | ✅ auto: 422 `end_before_start`, `date_too_early`, `date_too_late` in order, no sent day echoed |
| 7 | A day that isn't strict `YYYY-MM-DD` is refused without repeating it | `. "$TEMP/miles-pr306/env.sh"; start; for d in 2041-3-17 20410317 2041-02-30 ZQ-marker; do mark $d 2041-03-18; get $d 2041-03-18; done; stop` | Eight `422` answers, each with the type `day_format`. None contains the value that was sent | cli | ✅ auto: eight 422 `day_format` replies, no sent value echoed |
| 8 | Many requests marking the same days at once all succeed | `. "$TEMP/miles-pr306/env.sh"; start; R=; for i in $(seq 10); do mark 2041-03-17 2041-03-18 > "$T/r$i" & R="$R $!"; done; wait $R; sort "$T"/r* \| uniq -c; get 2041-03-01 2041-03-31; stop` | One line: `10 {"days":["2041-03-17","2041-03-18"]} 200`. Then the same answer once, without the count | cli | ✅ auto: `10` identical 200 replies, then the same answer from GET |
| 9 | A failed commit leaves no lock and no change, and a request that loses a race waits, then succeeds | `uv run pytest -q tests/test_api_days_off.py -k "failed_commit or at_once"` | `3 passed`, and none fail | cli | ✅ auto: `3 passed`, 33 deselected, none failed |
| 10 | The architecture page lists the three routes | `grep -oE "(GET\|POST) /api/days-off(/remove)?" docs/architecture.md` | `GET /api/days-off`, `POST /api/days-off` and `POST /api/days-off/remove` | cli | ✅ auto: all three routes printed |

### Verification run
- Commit: 525b4ef · Date: 2026-12-24 · Result: PASS
- ✅ 10 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Ready to merge? / Suggested further changes?

Ready to merge once Verify passes. No further changes are suggested on this branch.
