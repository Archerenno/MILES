# PR #262: map Google calendar and event JSON to MILES's own events

Issue #166 (task T12 of epic #5). Plan: `plan/issue-166-google-json-map.md`.

## 1. Criticality
Criticality: low

- Technical risk: low. This is one new, self-contained module that nothing in the app calls yet, and every mapping rule has an automated test. If a rule were wrong, then once #167 connects it, an event could show at the wrong time, as busy instead of free, or not at all. Reverting or fixing the code would put that right, because each pull rewrites the stored events inside its window from Google's answer. It sends nothing, stores nothing and logs nothing.
- Design decisions: low. The owner sees no change from this PR. The rules in §3 come from the scope or fill in details.
- Considered higher: med, because this is new feature code that all Google events will pass through. It didn't apply: the change stays in one module, adds no dependency or migration, matches the plan and was approved in one review round.
- Criteria resting only on testing-table rows: none

## 2. What was built

### 2.1 Turning a Google event into a MILES event
Google describes events in its own format, with many fields MILES doesn't want and some awkward cases. This PR adds the translation step (`map_event` in `src/miles/calendar/google/mapping.py`). It takes one event from Google's answer and gives back either a MILES event or nothing.

- **Kept:** title, location, description, times, busy or free, the owner's own answer to an invite, and the ids that identify the event, its series and its invite. Birthdays, focus time and out-of-office entries are ordinary events with Google's own busy or free mark.
- **Dropped:** cancelled events, working-location entries and invites the owner declined.
- **Other people:** only the owner's own attendee entry is used. No guest details are kept.

### 2.2 Awkward times and text
Timed events are converted to UTC. An event with no usable end still gets a sensible one: a timed event ends when it starts, and an all-day event lasts one day. Control characters are removed and overlong text is cut, using the repairs already shared by the calendar service.

### 2.3 Items that can't be read
If an item is malformed, the code raises `UnreadableItem` instead of guessing. The error has a fixed message and holds nothing from the event, so private text can't reach a log through it. The Google provider (#167) will catch it and mark the answer as rejected.

### 2.4 Naming a calendar
`map_calendar` takes a calendar's id and name from Google's calendar list. It is separate from building the full calendar record, because only the provider knows whether all of a calendar's events were fetched.

### 2.5 Planned vs. built
No divergence. The module is kept apart from the network code so that its rules can be tested without a Google account. A test checks that it imports no Google library.

## 3. Design decisions
None that change how MILES works today. These planner assumptions fill in details, and will show once Google is connected:

1. **Calendar names.** A calendar the owner renamed in Google shows under that name, otherwise under its original one.
2. **The owner's answer.** It comes from the owner's attendee entry, even when the owner organised the event (see §5).
3. **An end before the start.** A timed event like this ends when it starts, the same as one with no end.
4. **What counts as unreadable.** A field of the wrong type, an answer value Google doesn't document, or a start with both or neither of a date and a time.
5. **Times without an offset.** They are read in the event's named zone if Python knows it, otherwise in the owner's zone. This rule is from scope §3.4.

## 4. Technical notes

- **One bad item affects more than itself.** The issue asks for an unreadable item to make the answer `rejected`. An event that stays malformed would therefore keep its answer from being used on every pull, and the owner would see out-of-date events until it changes or leaves the window. #167 decides how far that reaches.
- **Known gap, not from this PR:** half of a broken emoji pair in a title still passes the shared text repair, and the database can't store it, so that source would stop updating. Nothing can trigger it until a provider is connected. `docs/TODO.md` says to fix it before #167 or #169 lands.
- **For #167:** the calendar list request must ask for `summaryOverride`, or renamed calendars show their original names.

## 5. Check before merging

- **Scope wording, not blocking.** Scope §3.3 says the answer is `none` when the owner organises the event. §3.5, the issue and the code use the owner's attendee entry whenever there is one. The reviewer suggested that §3.3 say "(the owner has no attendee entry)". `docs/TODO.md` records this. If you do want `none` for events you organise, the code needs a small change instead.

## 6. Docs updated

- `README.md`: the calendar service convention now covers the Google mapping and `UnreadableItem`.
- `docs/architecture.md`: a row saying where the Google mapping lives.
- `docs/TESTING_AND_EVALUATION.md`: new §47, and updated test counts in §42 and §45.
- `docs/TODO.md`: notes for #167 and the scope wording added; the provider and broken-emoji items updated.

## 7. Manual testing for this branch

Run the setup block in `docs/TESTING_AND_EVALUATION.md` §47 first, then each row in Git Bash from the worktree root.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | A timed event is converted to UTC and every kept field is filled in | `. "$TEMP/miles-pr262/env.sh"; check timed` | `2031-03-31 20:00:00+00:00 \| 2031-03-31 21:00:00+00:00`, then `evt-1 \| series-1 \| uid-1 \| Kite club \| Shed 4 \| Bring string` | cli | ✅ auto: printed both UTC times and all six fields as expected |
| 2 | An all-day event keeps Google's exclusive end, and an end that is missing or not after the start gives one day | `. "$TEMP/miles-pr262/env.sh"; check allday` | Three lines starting `True 2031-04-01` and ending `None`. The end dates are `2031-04-03`, `2031-04-02`, `2031-04-02` | cli | ✅ auto: three lines, end dates 2031-04-03, 2031-04-02, 2031-04-02, all ending None |
| 3 | A timed event with no end, or an end before its start, ends when it starts | `. "$TEMP/miles-pr262/env.sh"; check ends` | `True` twice | cli | ✅ auto: True, True |
| 4 | Cancelled events, working locations and invites the owner declined are dropped | `. "$TEMP/miles-pr262/env.sh"; check dropped` | `None None None` | cli | ✅ auto: None None None |
| 5 | Birthdays, focus time and out-of-office are kept, busy or free as Google marks them | `. "$TEMP/miles-pr262/env.sh"; check special` | `birthday busy free`, `focusTime busy free`, `outOfOffice busy free` | cli | ✅ auto: birthday, focusTime, outOfOffice each busy free |
| 6 | Only the owner's own entry gives the answer, even when the owner is also the organiser | `. "$TEMP/miles-pr262/env.sh"; check response` | `none none`, then `accepted`, `tentative`, `needs_action`, `accepted` | cli | ✅ auto: none none, accepted, tentative, needs_action, accepted |
| 7 | An offset beats the named zone; without an offset the named zone is used, or the owner's zone if the name is unknown or missing | `. "$TEMP/miles-pr262/env.sh"; check zones` | `2031-04-01 07:00:00+00:00`, `2031-04-01 00:00:00+00:00`, then `2031-03-31 20:00:00+00:00` twice | cli | ✅ auto: 07:00, 00:00 on 2031-04-01, then 2031-03-31 20:00 twice (UTC) |
| 8 | Overlong text is cut, control characters are removed, line breaks stay, and a missing title is empty | `. "$TEMP/miles-pr262/env.sh"; check text` | `300 300 4000 False True`, then `''` | cli | ✅ auto: 300 300 4000 False True, then '' |
| 9 | An item that can't be read is reported, not guessed at, and the error shows nothing from it | `. "$TEMP/miles-pr262/env.sh"; check unreadable` | Six lines, each ending `-> a Google Calendar item can't be read \| leaked: False`. None contains `READ:` | cli | ✅ auto: six lines with the fixed message and leaked: False, no READ: |
| 10 | A calendar takes the name the owner gave it, else its own name, else an empty one | `. "$TEMP/miles-pr262/env.sh"; check calendar` | Three lines with `external_id='cal-1'` and the names `'Kites'`, `'My kites'` and `''` | cli | ✅ auto: three cal-1 entries named 'Kites', 'My kites', '' |
| 11 | The mapping loads no calendar library | `. "$TEMP/miles-pr262/env.sh"; check libraries` | `[]` | cli | ✅ auto: [] |
| 12 | The automated tests for the mapping and the import rules pass | `uv run --frozen pytest -q tests/test_calendar_google_mapping.py tests/test_calendar_imports.py; echo "exit $?"` | Every test passes (112 at the time of writing) and the last line is `exit 0` | cli | ✅ auto: 112 passed, exit 0 |

### Verification run
- Commit: b81602c · Date: 2026-12-23 · Result: PASS
- ✅ 12 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Ready to merge?

Yes, once the rows in §7 have been verified. No further changes are suggested on this branch.
