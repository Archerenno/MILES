# PR #497: calendar brief for today and tomorrow (issue #468, epic #73)

## 1. Criticality
Criticality: med
Rated: 61a06c0694432165b10dace02314c18b02f552ca

Raised from low by the pipeline's floor: testing row 11 is the only check of the setup page criterion, and Verify hasn't run it yet.

- Technical risk: low. This is one new module that only reads stored events, and nothing in the app calls it yet, so a mistake can't reach the owner until chat uses it. Its rules are well covered by tests, and it passed review in one round. If it were wrong once connected, MILES could describe the day wrongly or call a hidden calendar a free day. Reverting the PR would put that right, because nothing is stored, sent or deleted.
- Design decisions: low. Nothing the owner sees or does changes yet (§3).
- Considered higher: med for technical risk, because no automated test covers the criterion on the setup page's wording. It didn't apply because that is one sentence of documentation, and every criterion about behaviour has a test. High for design didn't apply because calendar-aware answers first work when chat calls the brief, in a later task of the epic.
- Criteria resting only on testing-table rows: 11

## 2. What was built

### 2.1 The brief
MILES's chat can't see the owner's day. Before it can, something has to turn the stored calendar into text that is short, safe to put in a prompt, and honest about what is missing. `calendar_brief` in `src/miles/calendar/brief.py` does that for today and tomorrow. It gives up to two labelled texts, such as "Today, Wednesday 2 April", with one line for each event, and a separate statement of what can be seen, the "sight".

It doesn't connect to chat. The prompt's wording and the call from chat are separate tasks (T2 and T3 in `plan/epics/issue-73-voice-and-calendar/tasks.md`).

### 2.2 "Nothing on" and "can't see" stay apart
An empty list of events could mean a free day or a calendar that was never fetched, and mixing them up would make MILES give bad advice. A day therefore counts as seen only if a configured calendar source has succeeded and its fetched dates include that day. A seen day with nothing on says "No events.". If today isn't seen, no text is given at all, even if old events are stored.

A source with a problem marks the sight as incomplete, but events from its earlier successful pull still count. The update time given is the oldest among the sources used, so it never makes the data look fresher than it is.

### 2.3 One event, one line
Event text is written by other people. A description with line breaks could otherwise add a line that looks like a second event, so every field is flattened to one line first.

### 2.4 Fitting the size limit
Chat refuses extra text over 8,000 characters with an error. The brief keeps to 6,000, labels included, by giving up the least useful text first: descriptions are cut to 300 characters, then 100, then dropped; then locations go; then whole events, from the end of tomorrow and only then of today. A day that loses events says how many.

### 2.5 Compared with the plan
Built as planned, with no divergence. The setup page `docs/setup/calendar-credentials.md` now says iCloud works and Google sign-in isn't built yet.

## 3. Design decisions
None that the owner experiences yet. These planner assumptions (`ASSUMED:`) fill in details and will show in answers once chat uses the brief:

- **3.1** A source that isn't configured counts for nothing, and its leftover events aren't sent, because they are never refreshed.
- **3.2** With today unseen, the sight is always the empty one, whatever the sources report, because the prompt then says nothing about the calendar.
- **3.3** If a source never fully succeeded but some of its events were stored, they are sent when another source covers the day. The sight is already incomplete then.
- **3.4** Each day has its own "N more events not shown" line, worded that way for one event too.
- **3.5** A timed event that isn't wholly within its day shows both dates.
- **3.6** An event without a title shows "(no title)", and empty locations and descriptions are left out.

## 4. Technical notes
- **4.1** The brief returns plain values because `miles.calendar` may not import `miles.ai`; `miles.api` will turn them into prompt sections.
- **4.2** "Today" is read once, so a call at midnight can't use one day for what is covered and another for the events.
- **4.3** Risk: flattening stops a fake event line, but a field can still contain ` | ` and imitate other fields of its own line. The owner could then see a wrong detail about that one event. Whether the model obeys text inside an event isn't tested here; the data marking in the prompt is what guards against that.
- **4.4** Minor gaps from the review: a title made only of control characters or line breaks shows blank, such a location or description leaves an empty label, and spaces beside a line break are kept. Flattening also runs again at each trimming step, at negligible cost.

## 5. Anything the human should check
Nothing before merging. The choices in §3 are easier to judge once chat uses the brief, and are listed in `docs/TODO.md` for then.

GitHub CI passes. In the cloud container two existing iCloud tests fail only because of its HTTP proxy, which `docs/TODO.md` already records.

## 6. Docs updated
- `docs/architecture.md`: a row in "Where code goes" for the brief, because the next tasks build on it.
- `docs/TODO.md`: the choices to confirm, the small text gaps, and how much of the extra-section limit the brief uses.
- `docs/TESTING_AND_EVALUATION.md` and `docs/manual-tests/calendar-brief.md`: the testing rows.

The TODO item about the prompt's "can't see the calendar" wording stays, because that is T2.

## 7. Manual testing for this branch

Set up with the script at the top of [`docs/manual-tests/calendar-brief.md`](../manual-tests/calendar-brief.md), in Git Bash (or any bash shell) from the worktree root. Run the rows in the same window.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Each event is one line with its time, title, location, calendar, "free", an unsettled answer and description. An event over midnight is in both days with its dates | `uv run python "$W/check.py" fields` | Under `[Today, Wednesday 2 April]`, six lines in this order: `all day \| Holiday`, `09:00-10:00 \| Review \| at Room 2` ending `description: Bring notes`, `Gym` ending `free`, `Lunch` ending `tentative`, `Call` ending `needs action`, and `2 April 22:00 to 3 April 02:00 \| Night shift`. Tomorrow has only that last line. Then `days ['2031-04-02', '2031-04-03'] incomplete False as_of 2031-04-02 08:00:00+13:00` | cli | ✅ auto: six lines in order under today, only Night shift under tomorrow, both days, as_of 08:00 |
| 2 | A covered day with nothing on says so | `uv run python "$W/check.py" empty` | `No events.` after both labels, and both days in `days` | cli | ✅ auto: `No events.` under both labels, both days listed |
| 3 | Never pulled, or nothing configured, is unseen, even with an event stored | `uv run python "$W/check.py" unseen` | `days [] incomplete False as_of None` and `size 0`, twice, with no label and no `Old` | cli | ✅ auto: `days []`, `as_of None`, `size 0` twice, no label, no `Old` |
| 4 | Stored dates that end before today are unseen | `uv run python "$W/check.py" outside` | `days [] incomplete False as_of None` and `size 0`, with no `Today thing` | cli | ✅ auto: `days []`, `as_of None`, `size 0`, no `Today thing` |
| 5 | A day that isn't covered gets no section | `uv run python "$W/check.py" today_only` | Only the `[Today, Wednesday 2 April]` section, `days ['2031-04-02']`, and no `Tomorrow thing` | cli | ✅ auto: only the Today section, `days ['2031-04-02']` |
| 6 | After a failed pull, earlier events still show, the sight is incomplete, and the oldest update time is given | `uv run python "$W/check.py" problem` | `10:00-11:00 \| Kept` under today, then `incomplete True as_of 2031-04-02 06:00:00+13:00` | cli | ✅ auto: `Kept` under today, `incomplete True`, as_of 06:00 |
| 7 | A source that isn't configured is ignored, even with an old failure stored | `uv run python "$W/check.py" unconfigured` | `No events.` twice, then `incomplete False as_of 2031-04-02 08:00:00+13:00` | cli | ✅ auto: `No events.` twice, `incomplete False`, as_of 08:00 |
| 8 | A description can't start a line that looks like another event | `uv run python "$W/check.py" imitate` | One line under today: `10:00-11:00 \| Real \| calendar Home (personal) \| description: Hi 08:00-09:00 \| Invented order end` | cli | ✅ auto: one line under today, matching the expected text |
| 9 | Too much text shortens descriptions before anything else goes | `uv run python "$W/check.py" trim` | `10 lines` for each day, a `size` of at most 6000, and `description 100 location 100` | cli | ✅ auto: 10 lines each day, `size 5368`, `description 100 location 100` |
| 10 | Whole events go from the end of tomorrow first, with a count | `uv run python "$W/check.py" drop` | `1 lines, last: 10:00-11:00 \| Today thing` for today, `19 lines, last: 22 more events not shown` for tomorrow, and a `size` of at most 6000 | cli | ✅ auto: today 1 line `Today thing`, tomorrow 19 lines ending `22 more events not shown`, `size 5976` |
| 11 | The setup page says iCloud works | `grep -n "Status:" docs/setup/calendar-credentials.md` | One line, starting `**Status:** iCloud works.`, without the word `deferred` | cli | ✅ auto: one line starting `**Status:** iCloud works.`, no `deferred` |

### Verification run
- Commit: a2bd248 · Date: 2027-01-03 · Result: PASS
- ✅ 11 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Ready to merge? / Suggested further changes?
Ready to merge once Verify has run the rows in §7. No changes are needed first. An optional small follow-up is to strip flattened fields, which fixes the blank title and empty labels in §4.4.

## Cloud handoff
Issue: #468
PR: #497
Branch: feat/issue-468-calendar-brief
Base: main
Plan: plan/issue-468-calendar-brief.md
Reviewed: 5d124f6b0bfb32915242ac78d303384ad53a1c00
Needs Verify: none
