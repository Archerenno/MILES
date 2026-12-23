# PR #271: the calendar events route (#165)

Plan: `plan/issue-165-calendar-events-route.md`. Epic #5 (ML-07), task T11.

## 1. Criticality
Criticality: med

- Technical risk: med. This is the first route that hands out calendar event text, and the coming calendar screens and other features (#73, #18, #44, #13) will read it. If it were wrong, they would show wrong times or fail for a week. It only reads, on this computer, and sends nothing out, so reverting the PR would put things right. One real defect is known (§4.1).
- Design decisions: low. Nothing visible changes yet (§3).
- Considered higher: high, for privacy, because event text is private. It didn't apply: the text goes only to programs on this computer that ask at MILES's own address, and errors and MILES's log lines hold none of it. Tests check both.
- Criteria resting only on testing-table rows: none

## 2. What shipped

### 2.1 Reading a range of days
MILES already stores events pulled from the calendars, but nothing outside the backend could read them. A screen can now ask `GET /api/calendar/events` for a range of days and get today's date, the range, and every event in it, in the computer's local time. Timed events carry their offset from UTC; all-day events have plain dates, with the end date being the day after the last. The order and choice of events come from the existing query (#160). The route, `get_events` in `src/miles/api/calendar.py`, only checks the range and shapes the answer.

### 2.2 Refusing a bad range
The query gives an empty answer to a backwards range and has no size limit, so a mistake would look like a free week. The route refuses a missing or unreal date, an end that isn't after the start, more than 62 days, and dates outside 1900 to 3000. It says which date is wrong, without repeating what was sent.

### 2.3 Failing without leaking
Database errors can quote the stored value that caused them, which could be event text. Any failure while reading therefore gives one fixed sentence, "Something went wrong. Try again.", and the log gets only the kind of error. Requests that arrive under a foreign host name are refused by the existing check before they reach the route.

### 2.4 Built vs. planned
It matches the plan and the issue, with no divergence. The reviewer approved in round 1.

## 3. Design decisions
None: no screen uses the route yet, so the owner experiences no change.

## 4. Technical notes

### 4.1 Known defect: a far-future event
Windows can't work out local time near the year 9999. If one stored timed event ends there (say 2031-03-02 to 9999-12-30), every range it overlaps answers 500. That is every week from its start onwards, not only its first week, so the calendar would look broken from then on until the event is changed or leaves the stored window. Nothing leaks. The cause is in the events query or in normalising (#160), not in this route, and it is in `docs/TODO.md`.

### 4.2 Choices the planner assumed
- ASSUMED: a `start` before 1900-01-01 or an `end` after 3000-01-01 gets 422, because of the same Windows limit. No real calendar use lies outside these.
- ASSUMED: a failure while reading answers 500 `internal_error`, with no advice beyond "Try again", like the chat and question routes.

### 4.3 Gotchas
- Event text is returned exactly as stored, including characters such as `<`. A screen must show it as text, never as HTML.
- The local-time test can't tell the computer's zone from UTC on a computer set to UTC.

## 5. Anything the human should check
- Nothing blocks the merge. Decide when to fix §4.1; before the calendar screens (T19, T20) is a sensible time.
- Say if either assumption in §4.2 is wrong.

## 6. Docs updated
- `docs/TODO.md`: removed the finished note for T11, added the far-future defect, and noted that the frontend's event types match the route.
- `docs/architecture.md`: the route in the list of addresses and in the "where code goes" table.
- `docs/conventions/backend.md`: the route's rules in "Calendar routes".
- `docs/TESTING_AND_EVALUATION.md`: new §53, and §46 no longer says no route uses the query.

## 7. Manual testing for this branch
Do the setup in `docs/TESTING_AND_EVALUATION.md` §53 first. It fills a temporary database with invented events and starts the real backend on it at port 8765.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | A week's events come back with their stored text, in the computer's local time | `. "$TEMP/miles-pr271/env.sh"; week 2031-03-17 2031-03-24` | One line ending `200`, with `today` as today's date, `"start":"2031-03-17"`, `"end":"2031-03-24"` and two events. First `ZQ planning <b>&` (`google`, `work`, `ZQ team`, `ZQ room`, `ZQ notes`), `"all_day":false`, from `2031-03-18T09:00:00` to `2031-03-18T10:30:00`, each followed by an offset such as `+13:00`, never `Z`. Then `ZQ holiday`, `"all_day":true`, `"start":"2031-03-20"`, `"end":"2031-03-21"` | cli | ✅ auto: 200, today 2026-12-23, both events with stored text, times +13:00, all-day 2031-03-20 to 03-21 |
| 2 | An all-day event's end date is exclusive, so it isn't there the day after | `. "$TEMP/miles-pr271/env.sh"; week 2031-03-21 2031-03-22` | `"events":[]`, ending `200` | cli | ✅ auto: `"events":[]`, 200 |
| 3 | A missing date is refused | `. "$TEMP/miles-pr271/env.sh"; ask "end=2031-03-24"; ask "start=2031-03-17"` | Two lines ending `422` with `"code":"validation_failed"` and `"type":"missing"`; the first names `start`, the second `end` | cli | ✅ auto: two 422 `missing`, naming `start` then `end` |
| 4 | A date that isn't real is refused and not repeated | `. "$TEMP/miles-pr271/env.sh"; week 2031-02-30 2031-03-24; week nonsense 2031-03-24` | Two lines ending `422` with `"type":"day_format"` for `start`. Neither `2031-02-30` nor `nonsense` appears | cli | ✅ auto: two 422 `day_format` for `start`, input not repeated |
| 5 | An end that isn't after the start is refused | `. "$TEMP/miles-pr271/env.sh"; week 2031-03-24 2031-03-24; week 2031-03-24 2031-03-17` | Two lines ending `422` with `"type":"end_not_after_start"` for `end` | cli | ✅ auto: two 422 `end_not_after_start` for `end` |
| 6 | 62 days is allowed and 63 isn't | `. "$TEMP/miles-pr271/env.sh"; week 2031-05-01 2031-07-02; week 2031-05-01 2031-07-03` | First `"events":[]` ending `200`, then `"type":"range_too_long"` ending `422` | cli | ✅ auto: 62 days 200 with no events, 63 days 422 `range_too_long` |
| 7 | Dates before 1900 or after 3000 are refused, not a server error | `. "$TEMP/miles-pr271/env.sh"; week 1899-12-31 1900-01-02; week 0001-01-01 0001-01-02; week 9999-12-30 9999-12-31` | Three lines ending `422`: `date_too_early`, `date_too_early`, `date_too_late` | cli | ✅ auto: 422 `date_too_early`, `date_too_early`, `date_too_late` |
| 8 | A request with a foreign `Host` gets no event data | `. "$TEMP/miles-pr271/env.sh"; week 2031-03-17 2031-03-24 -H "Host: attacker.invalid"` | `"code":"host_not_allowed"`, ending `400`. No `ZQ` | cli | ✅ auto: 400 `host_not_allowed`, no ZQ |
| 9 | A stored value the database code can't read gives a plain error that shows and logs nothing of it | `. "$TEMP/miles-pr271/env.sh"; week 2032-03-01 2032-03-08; grep "get_events failed" "$TEMP/miles-pr271/server.log"; grep -c ZQ "$TEMP/miles-pr271/server.log"` | `{"detail":"Something went wrong. Try again.","code":"internal_error"} 500`, then at least one line `get_events failed: ` followed only by a class name, then `0` | cli | ✅ auto: 500 `internal_error` body, log `get_events failed: ValueError`, ZQ count 0 |
| 10 | Known defect on Windows (`docs/TODO.md`): an event ending near year 9999 makes every week from its start onwards fail, and nothing leaks | `. "$TEMP/miles-pr271/env.sh"; week 2033-03-01 2033-03-08; week 2033-02-01 2033-02-08` | On Windows, the same `internal_error` body ending `500` with no `ZQ`, then `"events":[]` ending `200`. Once the defect is fixed, the first line lists `ZQ far` and ends `200` | cli | ✅ auto: known defect as described: 500 `internal_error` with no ZQ, then 200 with no events |
| 11 | The automated tests pass | `uv run --frozen pytest -q tests/test_api_calendar_events.py; echo "exit $?"` | Every test passes and the last line is `exit 0` | cli | ✅ auto: 22 passed, exit 0 |

### Verification run
- Commit: 65d4039 · Date: 2026-12-23 · Result: PASS
- ✅ 11 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Ready to merge?
Yes, once Verify has run the table. Suggested follow-up, not for this PR: fix §4.1.
