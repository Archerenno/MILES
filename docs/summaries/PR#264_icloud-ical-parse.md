# PR #264: iCloud calendar text to events (#168)

Issue #168, task T14 of epic #5. Plan: `plan/issue-168-icloud-ical-parse.md`.

## 1. Criticality
Criticality: med

- Technical risk: med. Review took several rounds and found real bugs, such as some repeating events losing their last occurrence (§3.2). The remaining danger is an event shown at the wrong time or missing. Nothing in the app calls this code yet, and it stores nothing, so reverting the PR would put things right fully.
- Design decisions: low. The owner sees no change (§4).
- Considered higher: high, because this will read private calendar text and choose the keys events are stored under. It didn't apply: the error carries none of the text and nothing is logged or sent, and stored events are a copy that a new pull rebuilds.
- Criteria resting only on testing-table rows: none

## 2. What was built
### 2.1 The problem
Apple sends each calendar event as a block of iCalendar text. A weekly meeting arrives as one event plus a rule, with separate notes for weeks that were moved or removed. MILES stores one plain entry per occurrence, so something has to translate. This PR adds that translator, `parse_events` in `src/miles/calendar/icloud/parse.py`. It does no fetching: the caller gives it the text, the date window, the owner's Apple ID and time zone.

### 2.2 How it behaves
- **Repeats** become separate occurrences, only inside the window, so an endless series is safe. A 09:00 meeting stays at 09:00 when the clocks change. Removed occurrences disappear, and a moved one keeps the identity of its original time, so a later pull updates it instead of adding a second one.
- **Time zones.** A time with no zone is read in the owner's zone. For a zone name nobody knows, as Outlook writes, it uses the definition in the file, or else the owner's zone. A default zone named by the calendar itself is ignored.
- **Bad ends.** An event with a missing or impossible end is kept: one day long if all-day, otherwise ending when it starts.
- **Lengths.** An event may give a length (`DURATION`) instead of an end. Its days keep the local time and its hours are elapsed time, so three hours is still three hours on the night the clocks change.
- **What is dropped:** cancelled events, invites the owner declined, and tasks. Events marked as not blocking time are kept as `free`.
- **Unreadable text.** If any event in the text can't be placed, or any repeat rule is malformed, the whole text is reported as unreadable with a fixed message. The caller can then keep what it already stored instead of deleting it.

### 2.3 Compared with the plan
Built as planned, with no divergence. The plan didn't cover three things that review added: ignoring the calendar's default zone, checking repeat rules before parsing, and lengths over a clock change. The plan added one criterion to the issue's: a zone defined in one text must never affect another.

## 3. Technical notes
### 3.1 Choices and gotchas
- **Shared zone memory.** The `icalendar` library remembers zone definitions for the whole process, so one invite's odd zone could shift another's times. The parser clears that memory before each text, under a lock.
- **Tidying before expansion.** The repeat library swaps a start and end that are the wrong way round, and reads zoneless exception dates in the event's zone. Events are corrected first, so neither can put a meeting at the wrong time.
- **Repeat rules are checked first**, on the raw text, because the library silently drops parts of a rule it can't read, and an interval below 1 in a zone definition could make it hang.
- **Window edges** follow the same rule as the store. If they differed, events at the edge could appear and vanish between pulls.
- **Import rule.** Only this module may import `icalendar` and `recurring_ical_events`, and a test enforces it.

### 3.2 Review history
Round 1 was declined for one reason: a repeating series with no time zone lost its last occurrence when its end date (`UNTIL`) was given in UTC. Fixed in db7dae7, with tests. Round 2 approved. Later reviews led to more fixes: the calendar's own default zone (`X-WR-TIMEZONE`) is ignored, malformed repeat rules and intervals below 1 make the text unreadable, and a `DURATION`'s days keep wall-clock time while its hours are elapsed time over a clock change.

- **Thorough review: declined**, over the default zone, malformed repeat rules and intervals below 1. The owner approved these as a follow-up, fixed in 337e6a9.
- **Latest run, round 1: declined** for three reasons: a merge conflict with `main` in `tests/test_calendar_imports.py` and the docs, no passing CI on the new commit, and `DURATION` adding wall-clock time across a clock change. `main` was merged in 98aad70 and the length fixed in 607b268, where CI passes.
- **Latest run, round 2: approved**, with no required changes.

### 3.3 Risks
- **A very dense repeat rule**, such as one every second, could make a calendar refresh very slow. No limit was added. It can't happen until T15 connects this to a real account.
- **A date-only `UNTIL` on a timed series** with no zone, or in UTC, drops the last occurrence. The standard calls this input invalid, so it was left alone unless real iCloud data contains it.
- **A `DURATION` of 24 hours or more written in hours** (`PT24H`) is read as days, so over a clock change its end is an hour off.

## 4. Design decisions
None that change how the product works, because nothing uses the parser yet. The planner filled in these details (`ASSUMED:`):

1. An occurrence's key is `UID/YYYYMMDDTHHMMSSZ`, or `UID/YYYYMMDD` when all-day.
2. One event with no UID, no readable start, or an unreadable repeat rule or exception makes the whole text unreadable. A broken end only counts as missing.
3. An invite answer that is missing, or isn't accepted, tentative or declined, counts as "needs action".
4. The owner is recognised only by an attendee's `mailto:` address, not Apple's separate `EMAIL` field.
5. A lone moved occurrence, without its series, still counts as repeating.

## 5. Check before merging
Nothing blocks the merge. Items 1 to 3 are for T15, and are in `docs/TODO.md`:

1. Decide on a limit for dense repeat rules (§3.3).
2. Watch for a date-only `UNTIL` in real data (§3.3).
3. Check on real invites that the owner's answer is found (§4 item 4). If it isn't, declined invites would stay in the calendar.
4. The limit on a `DURATION` of 24 hours or more written in hours (§3.3) isn't in `docs/TODO.md` yet. Add it there before the merge, because this summary is deleted then.

## 6. Docs updated
- `docs/TESTING_AND_EVALUATION.md`: new §60, and the test count in §42 row 11.
- `docs/architecture.md`: where iCalendar text is read, and which module imports the libraries.
- `docs/conventions/backend.md`: how to use the parser, its key format and what to do with unreadable text.
- `docs/TODO.md`: three follow-ups added, and the note asking #168 to check event times and text length removed.

## 7. Manual testing for this branch
Run this once in Git Bash from the worktree root, after `npm run setup`. It should print `ready`. Run the rows from the worktree root too.

```bash
mkdir -p "$TEMP/miles-pr264"
cat > "$TEMP/miles-pr264/check.py" <<'EOF'
import sys
import traceback
from datetime import date
from zoneinfo import ZoneInfo

from miles.calendar.icloud.parse import UnreadableCalendarText, parse_events
from miles.calendar.model import Window

WINDOW = Window(start=date(2031, 3, 1), end=date(2031, 6, 1))
A = ";TZID=Pacific/Auckland:"
WEEKLY = [f"DTSTART{A}20310327T090000", f"DTEND{A}20310327T100000", "RRULE:FREQ=WEEKLY;COUNT=4"]
AT_NINE = "DTSTART:20310401T090000"


def event(*lines, uid="u1"):
    return ["BEGIN:VEVENT", f"UID:{uid}", *lines, "END:VEVENT"]


def zone_definition(offset):
    return ["BEGIN:VTIMEZONE", "TZID:Custom Zone", "BEGIN:STANDARD", "DTSTART:19700101T000000",
            f"TZOFFSETFROM:{offset}", f"TZOFFSETTO:{offset}", "END:STANDARD", "END:VTIMEZONE"]


def read(*blocks):
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//invented//EN", *sum(blocks, []), "END:VCALENDAR"]
    found = parse_events("\r\n".join(lines) + "\r\n", window=WINDOW, apple_id="owner@example.com",
                         zone=ZoneInfo("Pacific/Auckland"))
    return sorted(found, key=lambda e: str(e.starts_at or e.start_date))


def show(*blocks):
    found = read(*blocks)
    for e in found:
        print(e.external_key, e.series_key, e.starts_at or e.start_date, e.ends_at or e.end_date,
              e.shows_as, e.response, e.title)
    if not found:
        print("no events")


what = sys.argv[1]
if what == "weekly":
    show(event(*WEEKLY))
elif what == "moved":
    show(event(*WEEKLY, f"EXDATE{A}20310403T090000"),
         event(f"RECURRENCE-ID{A}20310410T090000", f"DTSTART{A}20310411T140000",
               f"DTEND{A}20310411T150000", "SUMMARY:Moved"))
elif what == "endless":
    found = read(event("DTSTART:20200101T090000", "RRULE:FREQ=DAILY"))
    print(len(found), found[0].starts_at, found[-1].starts_at)
elif what == "until":
    show(event(AT_NINE, "RRULE:FREQ=WEEKLY;UNTIL=20310414T210000Z"))
elif what == "zones":
    lines = event("DTSTART;TZID=Custom Zone:20310401T090000")
    show(event(AT_NINE))
    show(zone_definition("+0300"), lines)
    show(lines)
elif what == "all-day":
    show(event("DTSTART;VALUE=DATE:20310401", "DTEND;VALUE=DATE:20310403"))
    show(event("DTSTART;VALUE=DATE:20310401", "RRULE:FREQ=DAILY;COUNT=2"))
elif what == "ends":
    show(event("DTSTART;VALUE=DATE:20310401"))
    show(event(AT_NINE))
    show(event(AT_NINE, "DTEND:20310401T080000"))
    show(event(AT_NINE, "DURATION:PT90M"))
elif what == "answers":
    for status in ("ACCEPTED", "TENTATIVE", "NEEDS-ACTION", "DECLINED"):
        show(event(AT_NINE, f"ATTENDEE;PARTSTAT={status}:MAILTO:Owner@Example.COM"))
    show(event(AT_NINE, "ATTENDEE;PARTSTAT=DECLINED:mailto:other@example.com"))
elif what == "drops":
    show(event(AT_NINE, "TRANSP:TRANSPARENT"))
    show(event(AT_NINE, "STATUS:CANCELLED"))
    show(["BEGIN:VTODO", "UID:t1", AT_NINE, "END:VTODO"])
elif what == "unreadable":
    good = event(AT_NINE, "SUMMARY:Secret title", uid="ok")
    for bad in (event("DTSTART:nonsense"), event("SUMMARY:no start"), event(AT_NINE, "RRULE:FREQ=NOPE")):
        try:
            show(good, bad)
        except UnreadableCalendarText:
            traceback.print_exc(file=sys.stdout)
elif what == "duration":
    show(event("DTSTART:20310406T010000", "DURATION:PT3H"))
    show(event("DTSTART:20310405T090000", "DURATION:P1D"))
elif what == "default-zone":
    show(["X-WR-TIMEZONE:America/New_York"], event(AT_NINE))
elif what == "bad-rules":
    for rule in ("COUNT=2", "FREQ=DAILY;COUNT", "FREQ=DAILY;INTERVAL=0"):
        try:
            show(event(AT_NINE, f"RRULE:{rule}"))
        except UnreadableCalendarText:
            print("refused")
EOF
cat > "$TEMP/miles-pr264/env.sh" <<'EOF'
check() { uv run --frozen python "$TEMP/miles-pr264/check.py" "$@"; }
EOF
echo ready
```

- **Output columns:** external key, series key, start, end, `busy` or `free`, the owner's answer, title. Times are in UTC. The owner's zone is Pacific/Auckland.
- **A `VIRTUAL_ENV` warning** from `uv` in a worktree is harmless.
- **When finished,** delete the `miles-pr264` folder in the temporary folder.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | A weekly 09:00 event keeps its local time when the clocks go back on 6 April, and each occurrence has its own key but the same series key | `. "$TEMP/miles-pr264/env.sh"; check weekly` | Four lines starting `u1/20310326T200000Z u1`, `u1/20310402T200000Z u1`, `u1/20310409T210000Z u1` and `u1/20310416T210000Z u1`. The start on each line is the time in its key (20:00 UTC, then 21:00 after the change), and the end is one hour later | cli | ✅ auto: four lines with the expected keys and series u1, 20:00 then 21:00 UTC, each one hour long |
| 2 | In a series, a removed occurrence is gone, and a moved one has its new time but keeps the key of its original time | `. "$TEMP/miles-pr264/env.sh"; check moved` | Three lines. `u1/20310402T200000Z` doesn't appear. The second line is `u1/20310409T210000Z u1 2031-04-11 02:00:00+00:00 2031-04-11 03:00:00+00:00 busy none Moved` | cli | ✅ auto: three lines, no `u1/20310402T200000Z`, second line exactly as expected |
| 3 | A daily event with no end, begun in 2020, gives only the occurrences in the window (1 March to 31 May 2031) | `. "$TEMP/miles-pr264/env.sh"; check endless` | `92 2031-02-28 20:00:00+00:00 2031-05-30 21:00:00+00:00` | cli | ✅ auto: `92 2031-02-28 20:00:00+00:00 2031-05-30 21:00:00+00:00` |
| 4 | A series with no time zone, whose last date is given in UTC, keeps its last occurrence | `. "$TEMP/miles-pr264/env.sh"; check until` | Three lines, starting `u1/20310331T200000Z`, `u1/20310407T210000Z` and `u1/20310414T210000Z` | cli | ✅ auto: three lines with the three expected keys |
| 5 | A time with no zone is read in the owner's zone. An unknown zone uses the file's own definition, and one with no definition uses the owner's zone, even straight after a file that defined it | `. "$TEMP/miles-pr264/env.sh"; check zones` | Three lines, whose start times are, in order, `2031-03-31 20:00:00+00:00`, `2031-04-01 06:00:00+00:00` and `2031-03-31 20:00:00+00:00` | cli | ✅ auto: starts 03-31 20:00, 04-01 06:00, 03-31 20:00 UTC, in that order |
| 6 | An all-day event keeps plain dates with an exclusive end, and a repeating one has dates in its keys | `. "$TEMP/miles-pr264/env.sh"; check all-day` | Three lines: `u1 None 2031-04-01 2031-04-03 busy none`, `u1/20310401 u1 2031-04-01 2031-04-02 busy none`, `u1/20310402 u1 2031-04-02 2031-04-03 busy none` | cli | ✅ auto: the three expected lines |
| 7 | With no end, an all-day event lasts one day and a timed one ends when it starts. An end before the start counts as missing, and a duration gives the end | `. "$TEMP/miles-pr264/env.sh"; check ends` | Four lines. The first runs from `2031-04-01` to `2031-04-02`. The other three start at `2031-03-31 20:00:00+00:00`; the second and third end at that same time, and the fourth at `2031-03-31 21:30:00+00:00` | cli | ✅ auto: four lines with the expected starts and ends |
| 8 | The owner's answer to an invite is read whatever the case of the address, a declined invite is dropped, and someone else's answer is ignored | `. "$TEMP/miles-pr264/env.sh"; check answers` | Five lines: three ending `busy accepted`, `busy tentative` and `busy needs_action`, then `no events`, then one ending `busy none` | cli | ✅ auto: accepted, tentative, needs_action, `no events`, none |
| 9 | An event marked as not blocking time is `free`. Cancelled events and tasks are dropped | `. "$TEMP/miles-pr264/env.sh"; check drops` | Three lines: one ending `free none`, then `no events` twice | cli | ✅ auto: one `free none` line, then `no events` twice |
| 10 | A file with one unreadable event is refused as a whole, with an error that shows none of its text | `. "$TEMP/miles-pr264/env.sh"; check unreadable` | Three tracebacks, each ending `UnreadableCalendarText: calendar text can't be read`. `Secret title` and `During handling` appear nowhere, and no event line is printed | cli | ✅ auto: three tracebacks ending in the fixed message, no `Secret title`, no `During handling`, no event line |
| 11 | The automated tests for the parser pass | `uv run --frozen pytest -q tests/test_calendar_icloud_parse.py; echo "exit $?"` | Every test passes (95 at the time of writing) and the last line is `exit 0` | cli | ✅ auto: 95 passed, `exit 0` |
| 12 | Only the parser module imports the two calendar parsing libraries | `uv run --frozen pytest -q tests/test_calendar_imports.py; echo "exit $?"` | Every test passes and the last line is `exit 0` | cli | ✅ auto: 34 passed, `exit 0` |
| 13 | A length given as a `DURATION` is right over the clock change on 6 April: hours are elapsed time, and days keep the local time | `. "$TEMP/miles-pr264/env.sh"; check duration` | Two lines. The first runs from `2031-04-05 12:00:00+00:00` to `2031-04-05 15:00:00+00:00`, the second from `2031-04-04 20:00:00+00:00` to `2031-04-05 21:00:00+00:00` | cli | ✅ auto: two lines with the expected start and end times |
| 14 | A default zone named by the calendar itself (`X-WR-TIMEZONE`) is ignored, so a time with no zone stays in the owner's zone | `. "$TEMP/miles-pr264/env.sh"; check default-zone` | One line, starting at `2031-03-31 20:00:00+00:00` | cli | ✅ auto: one line starting `2031-03-31 20:00:00+00:00` |
| 15 | A repeat rule with no frequency, a part with no value, or an interval of 0 is refused, without hanging | `. "$TEMP/miles-pr264/env.sh"; check bad-rules` | `refused`, three times, within a few seconds | cli | ✅ auto: `refused` three times, about 1 s |

### Verification run
- Commit: 8270ff8 · Date: 2026-12-24 · Result: PASS
- ✅ 15 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Recommendation
Ready to merge, once Verify has passed the rows in §7. No further changes suggested on this branch.
