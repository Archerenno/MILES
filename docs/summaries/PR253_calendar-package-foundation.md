# PR #253: calendar package foundation (#158)

## 1. Criticality
Criticality: LOW

- Technical risk: low. The code is new, nothing in the app calls it yet, and it opens no database or connection and adds no dependency. If it were subtly wrong, later calendar work could show events at the wrong hour, miss some at the edge of the window, or put a library's error (which can hold a password or token) in a log. None of that can happen until a provider exists, so reverting the PR would put things right. Automated tests cover every acceptance criterion, CI passes, and the review took one round.
- Design decisions: low. Nothing changes for the user yet. The choices in §3.1 are details of a part that isn't connected.
- Considered higher: med, because every later calendar task builds on this contract. It didn't apply: nothing depends on it today, and it is one isolated, well-tested package.
- Criteria resting only on testing-table rows: none

## 2. What was built

It matches the plan, with no divergence. The only later change was an extra test that the named zone is used whatever the computer's is.

### 2.1 One agreed shape for Google and iCloud

MILES will read calendars from two services whose libraries work very differently. The rest of the calendar service shouldn't need to know which one an event came from. `src/miles/calendar/model.py` therefore sets the contract. A provider is given a range of dates and returns calendars and their events in one plain shape, or reports that the whole source failed. Each calendar also says whether it was read completely, so later code can tell "no events" from "couldn't read them all". The event fields match the stored ones, and a test keeps the two in step.

### 2.2 Failures that can't leak a password

When a calendar library fails, its error can hold addresses, a password or a token, and Python normally attaches that error to whatever is raised next. `ProviderError` carries only one of four reasons (needs sign-in, sign-in failed, unreachable, rejected) and the name of the library's error type. It always hides the attached error, and refuses anything that isn't a plain name, so a message can't be passed by mistake. The plan chose to guarantee this in one place rather than trust each provider to get it right.

### 2.3 Which dates are pulled

A pull covers one calendar month back to six months ahead. Where the target month is shorter, the day moves to that month's end, so 31 March goes back to 28 February. `pull_window` works this out from a given date.

### 2.4 Moments and the owner's clock

Services send moments in time, while the owner thinks in local time, and daylight saving makes some local times happen twice or not at all. `src/miles/calendar/localtime.py` converts both ways. The caller must always say which zone it means, so nobody uses the computer's by forgetting. A repeated time means its first occurrence, and a skipped one uses the offset from before the change, as the activity history already does.

### 2.5 Cleaning event text

Anyone can write an invite, so its text may hold invisible control characters or be very long. `src/miles/calendar/text.py` removes those characters, keeping line breaks and tabs, then cuts titles and locations at 300 characters and descriptions at 4,000.

### 2.6 Import rules and a stand-in provider

Tests now fail if the calendar service imports the web, window or AI code, or if any module imports a calendar library before it is named as that library's owner. `tests/fake_calendar.py` is a stand-in provider, so later tasks can be tested without contacting Google or Apple.

## 3. Design decisions

There are no conceptual changes to the product.

### 3.1 Decisions made for you

The planner assumed these four. All are easy to change:

- The calendar service may not import the activity history, although other service packages may. The issue lists the allowed imports without it, and nothing here records history. An earlier follow-up in `docs/TODO.md` said to allow it, so that entry now records this choice.
- A carriage return counts as a line break and is kept, because invite descriptions often use them. Every other control character is removed, before the text is cut.
- The window ends on the date six months after today, and that date itself isn't included.
- Each provider cleans the text itself. The event shape checks nothing, so a provider that forgets would pass raw text on.

## 4. Technical notes and risks

### 4.1 Broken emoji halves aren't repaired

This is the reviewer's one non-blocking note. Text holding half of a broken emoji pair (a lone surrogate) passes through the repair, and SQLite can't store it. One such event could make a whole pull fail. The provider or store task should handle it before saving. It is in `docs/TODO.md`.

### 4.2 Two code comments are now slightly too broad

`src/miles/activity/__init__.py` and `tests/test_activity_imports.py` still say every service package may import the activity history. The calendar service is now the exception. This affects no behaviour, and the summary stage doesn't change code.

### 4.3 Main has moved on

PR #244 merged to `main` after this branch was cut, and changed `README.md`, `docs/architecture.md`, `docs/TODO.md` and `docs/TESTING_AND_EVALUATION.md` too. Expect to merge `main` in first, possibly with small documentation conflicts. Its testing section is number 41, so this one is 42.

## 5. Check before merging

Nothing needs a decision. If the calendar service should be able to record history, say so (first point in §3.1).

## 6. Docs updated

- `README.md`: the "Activity history" and "API" bullets now state the calendar exception correctly (the reviewer's two fixes).
- `docs/TODO.md`: the surrogate follow-up (§4.1), the settled import question, and where text cutting now lives.
- `docs/TESTING_AND_EVALUATION.md`: new section 42 with the setup script and the rows below.

The implementation had already updated `docs/architecture.md` and added the README's "Calendar service" bullet.

## 7. Manual testing for this branch

First run the setup script in section 42 of `docs/TESTING_AND_EVALUATION.md`. Run every row in Git Bash from the worktree root. No backend or dev server is needed.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | The pull window runs from one month back to six months ahead, clamped at a shorter month's end and correct across a year boundary | `. "$TEMP/miles-pr253/env.sh"; check window 2031-04-15 2031-03-31 2032-03-30 2031-08-31 2031-01-15` | Five lines: `2031-03-15 2031-10-15`, `2031-02-28 2031-09-30`, `2032-02-29 2032-09-30`, `2031-07-31 2032-02-29`, `2030-12-15 2031-07-15` | cli | ✅ auto: all five date pairs matched |
| 2 | Moments become the right local time on both sides of each daylight-saving change | `. "$TEMP/miles-pr253/env.sh"; check local Pacific/Auckland 2031-04-05T13:30+00:00 2031-04-05T14:30+00:00 2031-09-27T13:59+00:00 2031-09-27T14:00+00:00` | Four lines: `2031-04-06T02:30:00+13:00`, `2031-04-06T02:30:00+12:00`, `2031-09-28T01:59:00+12:00`, `2031-09-28T03:00:00+13:00` | cli | ✅ auto: all four local times matched |
| 3 | Local times become the right moment. A repeated time means its first occurrence, and a skipped one uses the offset from before the change | `. "$TEMP/miles-pr253/env.sh"; check instant Pacific/Auckland 2031-04-06T02:30 2031-09-28T02:30 2031-04-05T09:00 2031-04-06T09:00` | Four lines: `2031-04-05T13:30:00+00:00`, `2031-09-27T14:30:00+00:00`, `2031-04-04T20:00:00+00:00`, `2031-04-05T21:00:00+00:00` | cli | ✅ auto: all four UTC moments matched |
| 4 | The named zone is used, whatever the computer's is | `. "$TEMP/miles-pr253/env.sh"; check local America/Halifax 2031-03-31T20:00+00:00; check local Pacific/Auckland 2031-03-31T20:00+00:00` | `2031-03-31T17:00:00-03:00`, then `2031-04-01T09:00:00+13:00` | cli | ✅ auto: Halifax -03:00 and Auckland +13:00 lines matched |
| 5 | With no zone, the computer's own zone is used | `. "$TEMP/miles-pr253/env.sh"; check computer` | `True` | cli | ✅ auto: printed True |
| 6 | A time of the wrong kind is refused | `. "$TEMP/miles-pr253/env.sh"; check wrong-kind` | `instant must have a time zone`, then `local must have no time zone` | cli | ✅ auto: both refusal messages matched |
| 7 | A provider failure never shows the library's error, even in a logged traceback | `. "$TEMP/miles-pr253/env.sh"; check leak` | First line `None None`, then `pull failed` and one traceback ending `ProviderError: calendar provider failed (unreachable: OSError)`. `made-up-password` appears nowhere | cli | ✅ auto: None None, pull failed, one traceback ending unreachable: OSError; password absent |
| 8 | An unknown category, or a message in place of a class name, is refused without being repeated | `. "$TEMP/miles-pr253/env.sh"; check refuse` | `unknown provider error category`, then `error_class must be a class name`. `made-up` appears nowhere | cli | ✅ auto: both refusal messages; made-up absent |
| 9 | Event text loses control characters but keeps line breaks and tabs, and is cut at its limit | `. "$TEMP/miles-pr253/env.sh"; check text` | `'ab\r\n\tc'`, then `300` (title), `300` (location) and `4000` (description), one per line | cli | ✅ auto: 'ab\r\n\tc', 300, 300, 4000 |
| 10 | The fake provider gives its queued answers in order, then an empty one, and records each window | `. "$TEMP/miles-pr253/env.sh"; check fake` | `['Home']`, `calendar provider failed (auth_failed: OSError)`, `[]`, then `2031-03-01 2031-04-01 2031-05-01` | cli | ✅ auto: all four lines matched |
| 11 | The import rules hold: what the calendar service may import, that no module imports a calendar library yet, and that the API may import the service | `uv run --frozen pytest -q tests/test_calendar_imports.py tests/test_api_imports.py; echo "exit $?"` | Every test passes (52 at the time of writing) and the last line is `exit 0` | cli | ✅ auto: 52 passed, exit 0 |

### Verification run
- Commit: a3e287e · Date: 2026-12-22 · Result: PASS
- ✅ 11 · ❌ 0 · 👤 0 (of which 0 were automatable rows that could not run)

## 8. Recommendation

Ready to merge once Verify passes and `main` is merged in. No further changes suggested on this branch.
