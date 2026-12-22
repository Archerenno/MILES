# PR #255: Pull one calendar source into the calendar tables

Issue #159 (T5 of epic #5). Plan: `plan/issue-159-pull-one-source.md`.

## 1. Criticality
Criticality: med

- Technical risk: med. This is the code that decides which stored calendar events to delete, and later tasks build on it. A mistake could make meetings vanish from MILES or leave cancelled ones showing. Reverting the PR and pulling again would put that right for the pull window, because the originals stay in Google or iCloud and MILES never writes to them. Nothing in the app calls it yet, and no real event is stored.
- Design decisions: low. Users see nothing yet (§3).
- Considered higher: high, because it deletes stored data. It doesn't apply: the tables are a copy that can be pulled again, and they hold no real data yet. The exception is events older than the window, which a normal pull wouldn't fetch again (§4.2).
- Criteria resting only on testing-table rows: none

## 2. What was built

### 2.1 One pull, from question to stored answer
MILES will keep its own copy of the owner's calendars so it can show them quickly and offline. This PR adds the step that refreshes the copy for one source (Google or iCloud). `pull_source` in `src/miles/calendar/store.py` first asks the provider for a range of dates. Only once the answer is in does it open the database, so a slow network never blocks the rest of MILES. It then makes every change in one go: all of them are saved, or none.

### 2.2 Making the copy match
An event that is still there is updated in place and keeps its id. New events are added, and events that have gone are deleted. A calendar that has left the account is deleted with its events. New calendars are marked as work (Google) or personal (iCloud).

Deleting is limited to what the answer can prove. If a calendar couldn't be read in full, nothing about it changes. If the provider failed, no calendar or event changes. An event outside the dates asked for is kept, even though the answer didn't mention it.

### 2.3 Recording how it went
Each source has a status row with the last attempt, the last full success, the dates covered and an outcome. Only a full success moves the success time and the dates, so MILES can later say honestly how old its data is. If saving fails, the outcome is `storage_failed`, and only the type of error is logged, never its message, which could contain event text.

### 2.4 Compared with the plan
Built as planned, with no divergence. Two items that `docs/TODO.md` had left to this task are not done here (§5.1).

## 3. Design decisions
None that users experience yet: the app doesn't call this code. The rules in §2.2 come from the epic scope (§3.6), not from this PR.

## 4. Technical notes

### 4.1 Planner assumptions
- **ASSUMED: recording a failed save is a second, separate write.** If that fails too, the status row stays as it was and only the returned result says so. The database may still be locked, and a pull must not crash.
- **ASSUMED: the error's class name is returned and logged, not stored,** because no column holds it. A later screen can say that saving failed, but not why.
- **ASSUMED: every recorded time is when the pull started.** Data never looks fresher than it is.

### 4.2 Risks and gotchas
- **A provider that wrongly claims a full answer causes deletions.** If it silently missed a calendar or a page of events, those would vanish from MILES until the next good pull. The Google and iCloud tasks must get this right, and the rule is now in `README.md`.
- **Old events go with their calendar.** Unsubscribing from a calendar also removes its events from before the window. If it came back, only events inside the window would return. The scope asks for this.
- **What the status row can miss** (from the review, for #162 and #163). A failed save can hide the provider's own error, such as "needs sign-in". If the failure can't be recorded, the last attempt time doesn't move. An unexpected exception from a provider isn't caught here, so #162 must guard its thread.

## 5. Check before merging

### 5.1 One odd event can stop a source from updating
`docs/TODO.md` said that this task should handle broken text (half of an emoji pair) and check event times. The plan left both to the providers. I confirmed the first: a single such title makes the whole pull fail, and it would fail again every time until that event changed. The owner would see a calendar that had stopped updating. Nothing is lost, and no real provider exists yet, so it doesn't block this merge. It must be fixed before the first one lands (#166 or #168), and the TODO entries now say so.

## 6. Docs updated
- `README.md`: the storing rules a provider must follow, in "Calendar service".
- `docs/architecture.md`: where the code that stores a pull lives.
- `docs/TODO.md`: the two leftover items moved to the provider tasks, and a new item for #162.
- `docs/TESTING_AND_EVALUATION.md`: new section 44. `main` already has a section 43, so the Contents list will conflict when `main` is merged in: keep both lines.

## 7. Manual testing for this branch

Run the setup script in section 44 of `docs/TESTING_AND_EVALUATION.md` first. It creates the `check` command and explains how to read the output.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | A second pull updates a changed event in place, adds a new one, removes one that left, and renames the calendar | `. "$TEMP/miles-pr255/env.sh"; check second` | Two `result: ok None` lines, `calendars: [('home', 'Renamed', 'work')]`, `events: [(1, 'kept', 'moved'), (3, 'new', 'new')]` (`kept` still has id 1, `left` is gone), then `status: ok tried 09:00 succeeded 09:00 covers from 2031-03-01` | cli | ✅ auto: two `ok None`, calendar `Renamed`, events (1 kept moved) and (3 new), status ok 09:00/09:00 |
| 2 | A complete answer with no events removes only events inside the window | `. "$TEMP/miles-pr255/env.sh"; check empty` | The calendar stays, and `events: [(1, 'before', 'before'), (3, 'after', 'after')]`: `inside` is gone, while the events before and after the window remain | cli | ✅ auto: calendar `home` stays, events `before` (1) and `after` (3) only |
| 3 | A calendar that has left the account is deleted with all its events, old ones included. The other source is untouched, and each source has its own workspace | `. "$TEMP/miles-pr255/env.sh"; check gone` | `calendars: [('a', 'a', 'work'), ('p', 'p', 'personal')]` and `events: [(1, 'a1', 'a1'), (4, 'p1', 'p1')]`: nothing of calendar `b` is left. Two `status: ok` lines | cli | ✅ auto: calendars `a` work and `p` personal, events `a1` (1) and `p1` (4), two `status: ok` lines |
| 4 | A failed sign-in removes nothing and moves only the attempt time and outcome | `. "$TEMP/miles-pr255/env.sh"; check error needs_sign_in` | Second result `needs_sign_in SomeError`. `kept` is still in `events:`. Last line `status: needs_sign_in tried 09:00 succeeded 08:00 covers from 2031-03-01` | cli | ✅ auto: `needs_sign_in SomeError`, `kept` remains, status tried 09:00 succeeded 08:00 |
| 5 | An unreachable provider does the same | `. "$TEMP/miles-pr255/env.sh"; check error unreachable` | As row 4, with `unreachable` in place of `needs_sign_in` in the result and status lines | cli | ✅ auto: `unreachable SomeError`, `kept` remains, status tried 09:00 succeeded 08:00 |
| 6 | A calendar that couldn't be read in full is left alone while the others are updated, and the pull counts as partial | `. "$TEMP/miles-pr255/env.sh"; check partial` | Second result `partial None`. `events: [(2, 'b1', 'b1'), (3, 'g2', 'g2')]`: `bad` keeps `b1`, and `good` swaps `g1` for `g2`. Last line `status: partial tried 09:00 succeeded 08:00 covers from 2031-03-01` | cli | ✅ auto: `partial None`, events (2 b1) and (3 g2), status partial 09:00/08:00 |
| 7 | The same invite in two calendars is stored twice | `. "$TEMP/miles-pr255/env.sh"; check uid` | `events: [(1, 'same', 'same'), (2, 'same', 'same')]` | cli | ✅ auto: events (1 same) and (2 same) |
| 8 | A locked database gives a storage failure, changes nothing and shows no event text. Takes about 10 seconds | `. "$TEMP/miles-pr255/env.sh"; check locked` | `log: storing the google pull failed: OperationalError`, `log: recording the google failure failed: OperationalError`, then `result: storage_failed OperationalError`. Only `kept` is stored. The status line still says `ok tried 08:00`, because the lock blocked that write too. `made-up-secret` appears nowhere | cli | ✅ auto: both log lines, `storage_failed OperationalError`, only `kept`, status `ok` 08:00, no secret, 15 s including startup |
| 9 | A write the database refuses is undone whole and recorded. The cause here is a broken emoji half in one title, a known gap (see `docs/TODO.md`) | `. "$TEMP/miles-pr255/env.sh"; check refused` | `log: storing the google pull failed: UnicodeEncodeError`, then `result: storage_failed UnicodeEncodeError`. Only `kept` is stored, without `new`. Last line `status: storage_failed tried 09:00 succeeded 08:00 covers from 2031-03-01`. `made-up-secret` appears nowhere | cli | ✅ auto: log line and `storage_failed UnicodeEncodeError`, only `kept`, status storage_failed 09:00/08:00, no secret |
| 10 | Nothing is locked while the provider is being asked, and the import rules still hold | `uv run --frozen pytest -q tests/test_calendar_store.py tests/test_calendar_imports.py; echo "exit $?"` | Every test passes (51 at the time of writing) and the last line is `exit 0` | cli | ✅ auto: 51 passed, `exit 0` |

### Verification run
- Commit: 5c4a8e9 · Date: 2026-12-23 · Result: PASS
- ✅ 10 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Ready to merge? / Suggested further changes?
Ready to merge once Verify passes. No change is needed on this branch. Suggested follow-up: the text repair in §5.1, before #166 or #168 lands.
