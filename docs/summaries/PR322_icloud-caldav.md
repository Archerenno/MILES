# PR #322: iCloud calendars can be read (issue #169)

Plan: `plan/issue-169-icloud-caldav.md`. Epic #5, task T15.

## 1. Criticality
Criticality: high

- Technical risk: high. This is the first code that sends the owner's Apple ID and app password off the computer, and that password also allows changes to the calendar. A mistake could put the password in a log or on another server, or change the real calendar. Reverting the PR would undo neither. This meets a critical criterion (a credential that could reach logs or a third party); it is rated high because the project is solo.
- Design decisions: high. Real calendars can reach MILES from start to finish for the first time (§3.1), as Google's sign-in isn't merged yet.
- Considered higher: critical, which exists only for team projects.
- Criteria resting only on testing-table rows: none. Rows 9 and 10 check the real service, which the issue says doesn't block merging.

### 1.1 Formal review checklist

Irreversible risks:

- [ ] **Password sent elsewhere.** In `src/miles/calendar/icloud/gateway.py`, `_guard` and `_check_address` allow only `icloud.com` and its subdomains over HTTPS, redirects included. See the gaps in §4.2.
- [ ] **Password or calendar text in a log.** `quiet_library_logs`, `_call` and `_category` in the same file. Round 1 of review found a leak of calendar addresses and server text here (§4.1).
- [ ] **Real calendar changed.** The gateway sends only `PROPFIND` and `REPORT`, which are both reads.

Decisions to confirm:

- [ ] What counts as a failure (§3.2).
- [ ] Very dense repeat rules (§3.3).

Rows to run yourself: 1, 4 and 7 before merging. Rows 9 and 10 after merging, once the Apple password exists.

### 1.2 How it works now

MILES can show your personal iCloud events next to your other calendar.

1. You put your Apple ID and an app-specific password in the settings file and restart MILES.
2. About once an hour, or when you press refresh, MILES signs in to iCloud and asks which calendars you have. It skips reminder lists.
3. For each calendar it asks for the events from one month back to six months ahead, and saves a copy on this computer. It never changes anything in iCloud.
4. If one calendar can't be read, MILES keeps the events it already had for that calendar and updates the others.
5. If Apple refuses the password, MILES stops trying by itself and Calendar says the sign-in was refused. A restart or a refresh tries again.

If the settings are empty, nothing is sent to Apple.

You could adjust: which calendars are read (now all of them), how often, how far ahead, and whether one unreadable event should hold back its whole calendar.

## 2. What was built

### 2.1 Reading iCloud

Until now, filling in the iCloud settings did nothing: Calendar said "not fetched yet". Now MILES signs in and reads the calendars. The part that talks to Apple (`gateway.py`) is separate from the part that turns answers into events (`provider.py`, with the parser from PR #264). That keeps the code that must never write or leak small enough to check by eye.

### 2.2 Failing safely

MILES deletes stored events that a complete pull no longer contains. So an answer that only looks empty, such as an error page, would wipe the calendar. The gateway therefore treats anything it can't trust as a failure or an incomplete calendar, and stored events stay.

### 2.3 Built only when set up

`build_providers` in `src/miles/calendar/providers.py` creates the iCloud provider only when both settings are present. Otherwise the iCloud library isn't even loaded.

### 2.4 Compared with the plan

Everything planned was built. Added after review: the libraries' own log lines are stopped (§4.1). The plan only set them to warnings and above, as the issue asked.

## 3. Design decisions

### 3.1 Personal calendars reach MILES

- **Component:** Calendar, which daily planning and chat will build on.
- **Before:** Calendar could show only invented events.
- **After:** with the two settings filled in, it shows the real iCloud events, read-only.
- **Chosen by:** the issue and scope.

### 3.2 What counts as a failure

A 401 answer means "the sign-in was refused", which also stops automatic tries. A 403 counts as another refusal, so MILES keeps trying. An account that lists no calendars counts as a failure too, because believing it would delete everything stored. The alternative for 403 was to treat it as a wrong password. All `ASSUMED:` by the planner.

### 3.3 Very dense repeat rules

An event that repeats every second or minute, or at several set minutes or seconds, counts as unreadable, because one such invite could stall every pull. Its whole calendar then stops updating until the event is gone, and Calendar says some calendars couldn't be read. The alternative is to skip only that event; `docs/TODO.md` says to do that if it happens for real. `ASSUMED:` by the planner.

## 4. Technical notes and risks

### 4.1 Hidden library warnings

The iCloud library and the two HTTP libraries under it can log calendar addresses and server text. Their log lines now go nowhere, and tests check it. The side effect is app-wide: `urllib3` warnings are hidden for Google's client too, once iCloud is set up. A connection problem is harder to diagnose, but Calendar still shows its kind. Recorded in `docs/TODO.md`.

### 4.2 Gaps in the host check

- Certificate checks that the HTTP library makes by itself aren't covered. They carry no password.
- A proxy set on the computer sees where the traffic goes.
- A `.netrc` entry for an `icloud.com` host could replace the password after a redirect.

All three are in `docs/TODO.md`.

### 4.3 Not proven against Apple

The tests run the real library against an invented iCloud placed at the HTTP level (`ASSUMED:` by the planner, as it proves more than replacing the whole client). If that imitation is wrong about Apple, pulls would fail or miss events until fixed. Rows 9 and 10 are the only real check, and they are pending.

### 4.4 A slow rule that is still accepted

A repeat rule that can never match, such as hourly on 30 February, can hold up a pull for over 15 seconds. It is in `docs/TODO.md`.

### 4.5 A small mislabel, found while writing this summary

If iCloud's list request fails with a 5xx answer that claims to be XML but is broken, Calendar says the answer couldn't be read instead of that iCloud couldn't be reached. No events are lost. Not fixed; it is in `docs/TODO.md`.

## 5. Check before merging

- The checklist in §1.1.
- Review took two rounds. Round 1 was declined for the logging leak in §4.1; round 2 approved with no required changes.
- Verify hasn't run yet, so every row in §7 is pending.

## 6. Docs updated

- `docs/manual-tests/icloud-provider.md`: new, the rows in §7 with their setup.
- `docs/architecture.md`: which module may import the iCloud library, where iCloud reading lives, and that both providers are now built.
- `docs/TESTING_AND_EVALUATION.md`: section 60 no longer says that nothing uses the parser.
- `docs/TODO.md`: the decisions in §3.2 and the mislabel in §4.5. The build had already added the other follow-ups.

## 7. Manual testing for this branch

Run the setup in `docs/manual-tests/icloud-provider.md` first. Rows 1 to 8 use an invented iCloud and need no account or network.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | A pull reads every event calendar and leaves reminder lists out. It only reads, moves to the account's numbered host, and gives up on any request after 30 seconds | `. "$TEMP/miles-pr322/env.sh"; check pull` | `Gym complete 1`, `Home complete 1`, `sent: 8 ['PROPFIND', 'REPORT']`, `hosts: ['caldav.icloud.com', 'p07-caldav.icloud.com']`, `timeouts: {30}`. `Reminders` doesn't appear | cli | pending |
| 2 | A refused password, a refused request and an unavailable server give three different failures, and none is retried | `. "$TEMP/miles-pr322/env.sh"; check failures` | `failed: auth_failed AuthorizationError`, `failed: rejected AuthorizationError`, `failed: unreachable PropfindError`, each followed by `sent: 3 ['PROPFIND']` | cli | pending |
| 3 | One failing calendar is marked incomplete and the others are still read | `. "$TEMP/miles-pr322/env.sh"; check one-bad` | `log: miles.calendar.icloud.provider: an icloud calendar failed: unreachable (ReportError)`, `Gym incomplete 0`, `Home complete 1`, `sent: 8 ['PROPFIND', 'REPORT']` | cli | pending |
| 4 | Nothing is sent to another host, over plain HTTP, or to a host that only ends in the same letters | `. "$TEMP/miles-pr322/env.sh"; check hosts` | Three times: `failed: rejected RefusedAddress`, `sent: 2 ['PROPFIND']`, `reached: False` | cli | pending |
| 5 | An account that lists no calendars is a failure, not an empty account | `. "$TEMP/miles-pr322/env.sh"; check empty` | `failed: rejected NoCalendars`, `sent: 3 ['PROPFIND']` | cli | pending |
| 6 | Two very dense repeat rules make only their own calendar incomplete, and an ordinary daily rule is read | `. "$TEMP/miles-pr322/env.sh"; check dense` | Twice: `log: miles.calendar.icloud.provider: an icloud calendar failed: UnreadableCalendarText`, `Gym incomplete 0`, `Home complete 1`, `sent: 8 ['PROPFIND', 'REPORT']`. Then `Gym complete 2`, `Home complete 1`, `sent: 8 ['PROPFIND', 'REPORT']` | cli | pending |
| 7 | Server text and library warnings aren't logged, even at debug level, and other warnings still are | `. "$TEMP/miles-pr322/env.sh"; check quiet` | `log: miles.calendar.icloud.provider: an icloud calendar failed: rejected (XMLSyntaxError)`, `Gym incomplete 0`, `Home complete 1`, `sent: 8 ['PROPFIND', 'REPORT']`, `log: root: ordinary warning`. Neither `secret-body` nor `secret-address` appears | cli | pending |
| 8 | iCloud is built only when both settings are set, and its library isn't loaded before that | `. "$TEMP/miles-pr322/env.sh"; imports` | `[] caldav loaded: False`, then `['icloud'] caldav loaded: True` | cli | pending |
| 9 | **Owner only, real Apple account.** The first real pull works | Follow the iCloud part of `docs/setup/calendar-credentials.md`, start MILES normally, open **Calendar** and press `r` | The `personal · icloud` line shows `updated` and the time. Events from every iCloud calendar appear, the same as in Apple's Calendar app. Reminder lists don't, and invites you declined don't. Nothing in Apple's Calendar changed | human | 👤 human |
| 10 | **Owner only, real Apple account.** A wrong password is reported. Do this once only: repeated tries could make Apple lock the password | Change one letter of `MILES_ICLOUD_APP_PASSWORD` in `.env`, restart MILES and open **Calendar**. Then put the right password back and restart | The `personal · icloud` line says `the sign-in was refused`. After the right password is back, it shows `updated` and the time | human | 👤 human |

## 8. Ready to merge? / Suggested further changes?

Ready once rows 1 to 8 pass and the owner has done the review in §1.1. No change is needed first. Rows 9 and 10 need real iCloud credentials and don't block the merge.
