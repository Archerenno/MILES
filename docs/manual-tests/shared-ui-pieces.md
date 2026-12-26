# Manual Shared UI Pieces Testing (dev/test-only)

Covers the row grid, the status message and the date helpers in `frontend/src/ui/` (PR #216, issue #194). No screen uses the row grid yet, so there is nothing to try by hand; the first Tasks screen (#198) adds those rows. The Systems pages use the status message: section 63 of [`TESTING_AND_EVALUATION.md`](../TESTING_AND_EVALUATION.md) covers it. Calendar uses the day arithmetic: sections 40, 55 and 56 of [`TESTING_AND_EVALUATION.md`](../TESTING_AND_EVALUATION.md) cover it.

Run the rows in Git Bash from the worktree root, after `npm run setup`. They need no server.

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | The three pieces pass their tests | `npm --prefix frontend run test -- src/ui; echo "exit $?"` | Every test in 3 files passes (74 at the time of writing) and the last line is `exit 0` | cli |
| 2 | Dates show and compare the same in any time zone, and a date that doesn't exist is refused | `for z in UTC Pacific/Kiritimati Pacific/Pago_Pago; do ZONE=$z node -e "process.env.TZ=process.env.ZONE;import('./frontend/src/ui/dates.ts').then(d=>{console.log(d.shortDate('2026-12-18','2026-12-18'), d.shortDate('2027-12-18','2026-12-18'), d.daysBetween('2026-12-18','2027-01-02'));try{d.shortDate('2026-02-30','2026-12-18')}catch(e){console.log(e.name+': '+e.message)}})"; done` | The same two lines, three times: `Fri 18 Dec Sat 18 Dec 2027 15`, then `RangeError: Not a real YYYY-MM-DD date: "2026-02-30"` | cli |
