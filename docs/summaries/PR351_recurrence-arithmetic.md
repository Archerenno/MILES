# PR #351: Recurrence arithmetic (issue #181, epic #6)

## 1. Criticality
Criticality: low

- Technical risk: low. This is one new, self-contained module that nothing in the app calls yet, so a mistake can't reach the owner today. Once recurring tasks (T7) and checklist series (T9) use it, a wrong date would make a task or checklist fall due on the wrong day. It reads and writes no data, so reverting the PR puts everything right. Automated tests cover every schedule and next-date rule.
- Design decisions: low. The owner experiences no change yet, and the date rules are the ones already set in the epic scope (see §3).
- Considered higher: med, because two later features will share this code. It didn't apply because nothing existing changed, the plan was followed, there was one review round and every behavioural criterion has an automated test.
- Criteria resting only on testing-table rows: none

## 2. What was built

### 2.1 Working out when something repeats

A repeating task needs an answer to "when is it due next?" that stays right for years. The usual trap is short months: a task due on the 31st moves to 28 February, and if the next date is worked out from that one, it stays on the 28th forever. This module avoids that by always counting from the rule's first date (its anchor). Monthly from 31 January gives 28 February, then 31 March. Yearly from 29 February gives 28 February in ordinary years and 29 February again in the next leap year.

A rule is a unit (day, month or year), a number from 1 to 999 and the first date. Weekly and fortnightly are simply every 7 and every 14 days. In the code this is `Rule` in `src/miles/tasks/recurrence.py`.

### 2.2 The three questions it answers

- **What is date number k?** (`occurrence`) The building block for the other two.
- **What is the first date after this day?** (`first_after`) Completing a task will use this. Given a date already on the schedule, it returns the one that follows.
- **Which dates fall in this period?** (`between`) Both ends count. Catching up after an absence and generating checklists will use this.

### 2.3 Where the schedule ends

No date outside 2000-01-01 to 2100-12-31 is ever returned. Past the end, the answer is "none" (or an empty list). The starting point is calculated directly instead of stepping through the dates from the beginning, so a far-off date costs no more than a near one.

### 2.4 Compared with the plan

It matches the plan, with no divergence. The import and time guards from T2 cover the new file and weren't changed.

## 3. Design decisions

None. Nothing the owner sees changes, and the date rules come from the epic scope §3.5.

## 4. Technical notes

### 4.1 Choices the planner made

Each was an `ASSUMED:` in the plan:

- One function serves both "first date after a day" and "the date that follows this one", because the second is the first applied to a date on the schedule.
- A rule with an unknown unit, an interval outside 1 to 999 or a first date outside the range is refused with an error (`ValueError`), as is a negative date number. The first date is itself on the schedule, so accepting one outside the range would break the limit in §2.3.
- The days a caller asks about may lie outside the range. Only the dates returned are limited.
- The schedule starts at its first date. Nothing comes before it.
- A period whose start is later than its end gives an empty list, not an error.

### 4.2 For the tasks that build on this

- **"None" is a real answer.** T7 has to decide what happens to a recurring task with no date left. If it doesn't, completing such a task could fail. This can only happen near 2100, or with a very long interval such as every 999 years.
- **A long period can return many dates.** A daily rule over the whole range gives about 36,900. The epic scope already lists writing many rows after a long absence as a risk (§6.7 item 36).

## 5. Check before merging

Nothing.

## 6. Docs updated

- `docs/architecture.md`: the reviewer's correction to the description of `miles.tasks`, and a "Where code goes" row for repeat rule dates.
- `docs/manual-tests/recurrence-arithmetic.md`: new page with the table in §7.

## 7. Manual testing for this branch

Run everything in Git Bash from the worktree root, after `npm run setup`. No row needs the app running, and all dates are made up. Lines from `uv` that start with `warning:` don't matter.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | Monthly, yearly and three-monthly schedules use a short month's last day, then return to the first date's day | `uv run python -c $'from datetime import date as d\nfrom miles.tasks.recurrence import Rule as R\nfor r, n in ((R("month", 1, d(2031, 1, 31)), 4), (R("year", 1, d(2032, 2, 29)), 5), (R("month", 3, d(2031, 11, 30)), 3)):\n    print(*(r.occurrence(k) for k in range(n)))'` | Three lines: `2031-01-31 2031-02-28 2031-03-31 2031-04-30`, `2032-02-29 2033-02-28 2034-02-28 2035-02-28 2036-02-29`, `2031-11-30 2032-02-29 2032-05-30` | cli | pending |
| 2 | The next date is strictly after the given one, and is the first date when the given one is earlier | `uv run python -c $'from datetime import date as d\nfrom miles.tasks.recurrence import Rule as R\nprint(R("day", 1, d(2031, 6, 2)).first_after(d(2031, 6, 5)))\nprint(R("day", 1, d(2031, 6, 6)).first_after(d(2031, 6, 6)))\nprint(R("month", 1, d(2031, 1, 31)).first_after(d(2031, 2, 2)))\nprint(R("month", 1, d(2031, 1, 31)).first_after(d(2031, 2, 28)))\nprint(R("day", 7, d(2031, 6, 2)).first_after(d(2031, 5, 1)))'` | Five lines: `2031-06-06`, `2031-06-07`, `2031-02-28`, `2031-03-31`, `2031-06-02` | cli | pending |
| 3 | Every 7 and 14 days give weekly and fortnightly dates, both ends of a range count, and a backwards range is empty | `uv run python -c $'from datetime import date as d\nfrom miles.tasks.recurrence import Rule as R\nfor n in (7, 14):\n    print(*R("day", n, d(2031, 6, 2)).between(d(2031, 6, 2), d(2031, 6, 30)))\nprint(R("day", 7, d(2031, 6, 2)).between(d(2031, 6, 23), d(2031, 6, 9)))'` | Three lines: `2031-06-02 2031-06-09 2031-06-16 2031-06-23 2031-06-30`, `2031-06-02 2031-06-16 2031-06-30`, `[]` | cli | pending |
| 4 | The schedule stops at the end of 2100, at once | `uv run python -c $'from datetime import date as d\nfrom miles.tasks.recurrence import Rule as R\nr = R("month", 1, d(2100, 10, 31))\nprint(*r.between(d.min, d.max))\nprint(r.first_after(d(2100, 12, 31)), r.occurrence(10**12))'` | `2100-10-31 2100-11-30 2100-12-31`, then `None None`, with no hang | cli | pending |
| 5 | A rule with an unknown unit, or an interval or first date outside the limits, is refused | `uv run python -c $'from datetime import date as d\nfrom miles.tasks.recurrence import Rule as R\nfor a in (("week", 1, d(2031, 6, 2)), ("day", 0, d(2031, 6, 2)), ("day", 1000, d(2031, 6, 2)), ("day", 1, d(1999, 12, 31))):\n    try:\n        print("ACCEPTED", R(*a))\n    except ValueError as e:\n        print(e)'` | Four lines and no `ACCEPTED`: `unit must be day, month or year`, `interval must be from 1 to 999` twice, `anchor must be from 2000-01-01 to 2100-12-31` | cli | pending |
| 6 | The import and time guards pass with the module in place | `uv run pytest -q tests/test_tasks_imports.py tests/test_tasks_time_guard.py` | The last line has only passes (`43 passed` at the time of writing) and no `failed` | cli | pending |

### Verification run
- Skipped (--skip-verify)

## 8. Ready to merge?

Yes. The review approved it in one round (at commit `7c9aa04`), and I suggest no further changes.

## Cloud handoff
Issue: #181
PR: #351
Branch: feat/issue-181-recurrence-arithmetic
Base: main
Plan: plan/issue-181-recurrence-arithmetic.md
Reviewed: 7c9aa04415af478d2985f8a15ada5022b995feea
Needs Verify: none
