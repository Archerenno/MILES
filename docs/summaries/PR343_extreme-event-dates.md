# PR #343: one calendar event with an extreme date no longer hides the rest

Issue: #309. Plan: `plan/issue-309-extreme-event-dates.md`.

## 1. Criticality
Criticality: med

- Technical risk: med. It took two review rounds. The change itself is small and confined to reading calendar events. If it is wrong, a calendar week shows an odd time for an extreme event, or fails to load as it could before. No stored data is written or changed, so reverting the PR would put things right.
- Design decisions: low. This is a bug fix that restores intended behaviour. The one visible detail, a held time, affects only events dated near the ends of the calendar (§3.1).
- Considered higher: no. Nothing would remain broken after a revert, and no concept of the product changes.
- Criteria resting only on testing-table rows: none

## 2. What shipped

**The problem.** Calendar events are stored as moments in UTC and shown in the computer's local time. Some moments have no local time: a zone ahead of UTC would need the year 10000, and Windows gives up well before that. One such event made the whole request fail, so every week it overlapped showed none of its events.

**The fix.** When a stored time can't be converted, MILES now uses the nearest time that can be. The odd event stays in the list with that held time, and the others appear as usual. This is done where stored events are turned into local ones (`list_events` in `miles.calendar.events`, using the new `to_local_held` in `miles.calendar.localtime`), not in the route, as the issue asked.

**How the nearest time is found.** The limits differ by operating system and time zone, so none are written into the code. It starts from the year 2000, which always converts, and repeatedly halves the gap to the bad time until it reaches the edge. This runs only for a time that failed to convert, so ordinary events cost nothing extra.

**Compared with the plan.** Built as planned. Review round 1 changed only tests and plan wording: one test would have failed on real Windows, and the stand-in for Windows described the wrong limits.

## 3. Design decisions

### 3.1 An extreme event is shown with a held time, not hidden
- **Component:** the calendar's event list. The calendar is a core part, but this touches only events dated near the ends of the calendar.
- **Before and after:** before, the whole week failed to load. Now it loads, and an event ending in year 9999 may show a slightly earlier end, or on Windows one around the year 3000.
- **Alternatives and who chose:** the issue allowed holding the time or leaving the event out, and the plan chose to hold it, because the event is real time on the owner's calendar.
- **Not marked:** neither the API nor the screen says that a time was held (planner's `ASSUMED:`, because a marker would be a new field).

## 4. Technical notes

- **Other conversions stay strict.** `to_local` still raises for a time it can't convert. Only the event list uses the held version.
- **Which events match is unchanged.** The search for events in a range, and the order of timed events within a day, still use the stored moments. Only the day an event sorts under uses the held time.
- **All-day events are untouched** (`ASSUMED:`), because their dates are never converted.
- **Range limits are untouched** (`ASSUMED:`). The route already refuses dates before 1900 or after 3000.
- **Risk: real Windows behaviour is simulated.** The tests use a stand-in time zone that fails before 1601 and after 3000, as Windows does with Python 3.15. If Windows raised some other kind of error, the week would still fail there with the plain error message, and nothing would leak. Rows 1 and 2 below check this on the laptop.
- **Nothing new is logged.** A test checks that no event text reaches the log.

## 5. Check before merging

1. **Nothing has been run on real Windows.** Run rows 1 to 3 of §7 on the laptop. The bug was reported there, and the issue asks for tests covering Windows.
2. Confirm that you're happy for a held time to look like any other time (§3.1).

## 6. Docs updated

- `docs/conventions/backend.md`: the calendar routes rule says that an unconvertible time is held, and that the answer doesn't mark it.
- `docs/TODO.md`: the entry for this defect is removed.
- `docs/TESTING_AND_EVALUATION.md`, section 53: row 10 no longer describes a known defect, a new row 11 covers an event starting in year 1 (with two more invented events in the setup), and row 12 runs all three test files. The test count in the event query's section is corrected.

## 7. Manual testing for this branch

Set up and start the backend as in section 53 of `docs/TESTING_AND_EVALUATION.md`. Run the rows in Git Bash from the worktree root.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | An event ending near year 9999 is listed, and doesn't make its weeks fail | `. "$TEMP/miles-pr271/env.sh"; week 2033-03-01 2033-03-08; week 2033-02-01 2033-02-08` | The first line lists `ZQ far` and ends `200`; the second has `"events":[]` and ends `200` | cli | ✅ auto: `ZQ far` listed (end held at 3001-01-19), 200; second week `"events":[]`, 200 (port 8793) |
| 2 | An event starting in year 1 doesn't hide the other events of a week it overlaps, and nothing of it is logged | `. "$TEMP/miles-pr271/env.sh"; week 1950-02-27 1950-03-06; grep -c ZQ "$TEMP/miles-pr271/server.log"` | One line ending `200` with two events: `ZQ ancient`, whose `"start"` is in the year 1 (on Windows, a much later year), then `ZQ ordinary`, `"start":"1950-03-04"`. Then `0` | cli | ✅ auto: 200 with `ZQ ancient` (start 1601-01-01T13:00:00+13:00) then `ZQ ordinary` (1950-03-04); grep count `0` (port 8793) |
| 3 | The automated tests pass, including held times | `uv run --frozen pytest -q tests/test_api_calendar_events.py tests/test_calendar_events.py tests/test_calendar_localtime.py; echo "exit $?"` | Every test passes and the last line is `exit 0` | cli | ✅ auto: 69 passed, 1 warning, `exit 0` |

### Verification run
- Commit: 186a77f · Date: 2026-12-26 · Result: PASS
- ✅ 3 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)
- Run on the Windows laptop. Port 8765 was already held by another process, so the section 53 setup and backend used port 8793 instead.

## 8. Recommendation

**Ready to merge?** Yes. The review approved the code, and the one gap is the Windows run in §5.

**Suggested further changes?** None.

## Cloud handoff
Issue: #309
PR: #343
Branch: feat/issue-309-extreme-event-dates
Base: main
Plan: plan/issue-309-extreme-event-dates.md
Reviewed: 3ff6b1887fd6c36bc4309b9f14dff46efb3729de
Needs Verify: 1, 2, 3
