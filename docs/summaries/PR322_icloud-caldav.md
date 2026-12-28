# PR #322: iCloud calendars can be read (issue #169)

Plan: `plan/issue-169-icloud-caldav.md`. Epic #5, task T15.

## 1. Criticality
Criticality: high

- Technical risk: high. This is the first code that sends the owner's Apple ID and app password off the computer, and that password also allows changes to the calendar. A mistake could put the password in a log or on another server, or change the real calendar. Reverting the PR would undo neither. This meets a critical criterion (a credential that could reach logs or a third party); it is rated high because the project is solo.
- Design decisions: high. Real calendars can reach MILES from start to finish for the first time (§3.1), because signing in to Google isn't built yet.
- Considered higher: critical, which exists only for team projects.
- Criteria resting only on testing-table rows: none. Rows 9 and 10 check the real service, which the issue says doesn't block merging.

### 1.1 Formal review checklist

Irreversible risks:

- [ ] **Password sent elsewhere.** In `src/miles/calendar/icloud/gateway.py`, `_guard` and `_check_address` allow only `icloud.com` and its subdomains over HTTPS, redirects included. See the gaps in §4.2.
- [ ] **Password or calendar text in a log.** `make_library_logs_safe`, `_withhold` and `_call` in the same file, `_label` and `_log_failure` in `provider.py`, and the warning filter near the top of `parse.py`. What is logged is in §3.4, and the limits are in §4.1.
- [ ] **Real calendar changed.** The gateway sends only `PROPFIND` and `REPORT`, which are both reads. A test fails if its source names a writing or deleting method.

Decisions to confirm:

- [ ] What counts as a failure (§3.2).
- [ ] Very dense repeat rules (§3.3).
- [ ] What the log says about a failure, including calendar names, and when a name is left out (§3.4).

Rows to run yourself: 1, 4 and 7 before merging. Rows 9 and 10 after merging, once the Apple password exists.

### 1.2 How it works now

MILES can show your personal iCloud events next to your other calendar.

1. You put your Apple ID and an app-specific password in the settings file and restart MILES.
2. About once an hour, or when you press refresh, MILES signs in to iCloud and asks which calendars you have. It skips reminder lists. After a failed or partial try, it tries again about 15 minutes later.
3. For each calendar it asks for the events from one month back to six months ahead, and saves a copy on this computer. It never changes anything in iCloud.
4. If one calendar can't be read, MILES keeps the events it already had for that calendar and updates the others.
5. If Apple refuses the password, MILES stops trying by itself and Calendar says the sign-in was refused. Refresh tries again at once. A restart lets the automatic tries start again, at least 15 minutes after the last one.

If either setting is empty, nothing is sent to Apple.

You could adjust: which calendars are read (now all of them), how often, how far ahead, and whether one unreadable event should hold back its whole calendar.

## 2. What was built

### 2.1 Reading iCloud

On `main`, filling in the iCloud settings does nothing: Calendar says "not fetched yet". With this PR, MILES signs in and reads the calendars. The part that talks to Apple (`gateway.py`) is separate from the part that turns answers into events (`provider.py`, with the parser from PR #264). That keeps the code that must never write or leak small enough to check by eye.

### 2.2 Failing safely

MILES deletes stored events that a complete pull no longer contains. So an answer that only looks empty, such as an error page, would wipe the calendar. The gateway therefore treats anything it can't trust as a failure or an incomplete calendar, and stored events stay. One unlikely exception, which loses no correctly stored event, is in §4.6.

### 2.3 Built only when set up

`build_providers` in `src/miles/calendar/providers.py` creates the iCloud provider only when both settings are present. Otherwise the iCloud library isn't even loaded.

### 2.4 Changes to the parser

This PR also changes the parser from PR #264, `parse.py`, which nothing in the app used before:

- It refuses very dense repeat rules (§3.3).
- Its "can't be read" error now carries the class name of what went wrong, such as `ValueError`, so the log can show it. It still carries none of the event's text.
- It hides one `icalendar` warning that would print text from an invite (§4.1).

### 2.5 Compared with the plan

Everything in the plan was built. The logging differs from the issue and scope, by the owner's choice, and the plan says so:

- The issue asks for a failure's category and class name only. The log also has the calendar, the stage and the HTTP status (§3.4).
- The scope says no calendar name is logged. Now one is, unless it could be private (§3.4).
- The issue and scope only hold the libraries' loggers at `WARNING`. MILES also replaces the text of the iCloud libraries' lines (§4.1).

## 3. Design decisions

### 3.1 Personal calendars reach MILES

- **Component:** Calendar, which daily planning and chat will build on.
- **Before:** no real events could reach Calendar. Only a development script's invented ones could.
- **After:** with the two settings filled in, it shows the real iCloud events, read-only.
- **Chosen by:** the issue and scope.

### 3.2 What counts as a failure

A 401 answer means "the sign-in was refused", which also stops automatic tries. A 403 counts as another refusal, so MILES keeps trying. An account that lists no calendars counts as a failure too, because believing it would delete everything stored. The alternative for 403 was to treat it as a wrong password. All `ASSUMED:` by the planner.

### 3.3 Very dense repeat rules

An event that repeats every second or minute, or at several set minutes or seconds, counts as unreadable, because one such invite could stall every pull. Its whole calendar then stops updating until the event is gone, and Calendar says some calendars couldn't be read. The alternative is to skip only that event; `docs/TODO.md` says to do that if it happens for real. `ASSUMED:` by the planner.

### 3.4 What the log says when iCloud fails

- **Component:** MILES's log, which matters only when something goes wrong. Calendar's own messages are unchanged.
- **Before:** nothing, because `main` has no iCloud provider.
- **After:** one line per failure, with the calendar's number and name, the stage that failed, the category, the error class and the HTTP status if there was one. For example: `an icloud calendar failed: calendar=2 name='Gym' stage=request_events category=unreachable error=HTTPError status=500`. If the whole pull fails, the line starts with `the icloud pull failed`, and names a calendar only if one caused it. Library warnings are in the log too, without their text but with where they came from (§4.1).
- **Never logged:** the Apple ID, the password, calendar addresses, event text and server replies.
- **Chosen by:** the owner, so that a failure can be diagnosed from the log. `ASSUMED:` by the planner: the name is left out, and only the number kept, when it looks like an address or phone number, or contains the password or the part of the Apple ID before the `@`. Other names are logged, cut at 60 characters.

## 4. Technical notes and risks

### 4.1 Library warnings without their text

The iCloud library and the HTTP libraries under it can put calendar addresses and server text in their log lines. MILES replaces the text of each line with the logger, the level, the place in the library's code, the error class and the status. It replaces all the text because searching free text for private parts would miss some. Tests check that private text doesn't get through. If a leak remained, calendar text or an address would stay wherever MILES's output was kept or copied, and reverting the PR wouldn't remove it.

Limits to know:

- A library warning says where it was raised, not what it said. `docs/TODO.md` says how to see the full text for one local run.
- It has a status only if its error carries one (`ASSUMED:` by the planner). MILES's own failure line has the status of the last answer in the stage that failed, if there was one. For an event that can't be read it says `status=none`.
- The replacement sits where Python creates every log record (a log record factory), so it runs for the whole process. Only the iCloud libraries' records are changed.
- Once iCloud is set up, `urllib3`, `charset_normalizer` and `icalendar_searcher` are also held at `WARNING` for the whole process (`_HELD_AT_WARNING` in `gateway.py`), so their debug lines don't appear for any part of MILES. Their warnings keep their text. `urllib3` is the library Google uses; iCloud uses `urllib3_future`.
- Python's separate `warnings` output isn't covered in general. The one `icalendar` warning known to print an invite's zone name is hidden for the whole process. A future library version could add another, so recheck when upgrading.
- Retry records from `urllib3_future` keep a host name in an extra attribute. No log format in MILES prints it.
- If closing the connection fails while another failure is being handled, the log and Calendar show the closing error, not the first one.

The withheld text, Python's `warnings`, the host name and the closing error are in `docs/TODO.md`. The code explains the others.

### 4.2 Gaps in the host check

- Certificate checks that the HTTP library makes by itself aren't covered. They carry no password.
- A proxy set on the computer sees where the traffic goes.
- A `.netrc` entry for an `icloud.com` host could replace the password only after a redirected `GET`, which the gateway never sends.

All three are in `docs/TODO.md`.

### 4.3 Not proven against Apple

The tests run the real library against an invented iCloud placed at the HTTP level (`ASSUMED:` by the planner, as it proves more than replacing the whole client). If that imitation is wrong about Apple, pulls would fail or miss events until fixed. Rows 9 and 10 are the only real check, and nobody has run them yet.

### 4.4 A slow rule that is still accepted

A repeat rule that can never match, such as hourly on 30 February, can hold up a pull for seconds. It took about 3 seconds when checked for this summary, and `docs/TODO.md` records over 15.

### 4.5 A small mislabel

If iCloud's list request fails with a 5xx answer that claims to be XML but is broken, Calendar says the answer couldn't be read instead of that iCloud couldn't be reached. MILES's log line has the same wrong category (`rejected`), but it also shows the real HTTP status, such as `status=503`, so the cause can be seen there. No events are lost. Not fixed; it is in `docs/TODO.md`.

### 4.6 A calendar with an unusual address is misread

If a calendar's own address holds an encoded `#` or `?` (`%23` or `%3F`), `caldav` cuts the address short there. MILES then asks iCloud for the wrong calendar, so the events of the right one never appear. The calendar can still look complete, and another calendar can be stored under its name. No correctly stored event is lost. Real iCloud ids are UUIDs or simple names such as `home`, so this is very unlikely. Not fixed; it is in `docs/TODO.md`, with a suggested fix.

Event files with such names are not affected. An event file whose name starts with `#` or `?` is read, or makes its calendar incomplete if iCloud sends no data for it. iCloud's answer can also list the calendar itself. `_event_texts` in `gateway.py` leaves out an entry as that one only if it has no data and its address is exactly the calendar's own.

### 4.7 The timeout is per network wait

The 30 seconds limit each wait for the network, not the whole request. A server that sends data very slowly can make a pull take longer. It is in `docs/TODO.md`.

### 4.8 A deprecated library call

The gateway reads a calendar's name with `calendar.name`, which `caldav` has deprecated. `get_display_name()` replaces it. If a later version removes the old name before MILES changes, iCloud pulls would fail. It is in `docs/TODO.md`.

## 5. Check before merging

- The checklist in §1.1.
- Review ran in three cycles. The second followed the owner's logging choice (§2.5). Each of the first two declined the PR because private text could reach the output, and approved it once that was fixed. The third followed the owner's choice to fix skipped event files before merging (§4.6), and approved it with no required changes. The approved code is 3a51a94. The gaps in §4.6 to §4.8 came from review.
- The scripts behind rows 1 to 8 were rerun on Linux on that code, against the invented iCloud, and the output matched the table in §7. This was not the Verify stage, so the rows stay pending.
- `main` has moved well over 100 commits ahead with no conflict, and a trial merge passed ruff and 800 calendar and import tests; the merge stage still has to bring `main` in.

## 6. Docs updated

- `docs/manual-tests/icloud-provider.md`: new, the rows in §7 with their setup.
- `docs/architecture.md`: which module may import the iCloud library, where iCloud reading lives, what its errors carry, and that a provider is now built for each source that is set up.
- `docs/TESTING_AND_EVALUATION.md`: section 60 now says that the iCloud provider uses the parser.
- `docs/TODO.md`: adds the owner's check with a real account, the decisions in §3.2, the calendar name choice in §3.4, the logging limits in §4.1, the host check gaps in §4.2, the mislabel in §4.5 and the gaps in §4.6 to §4.8. The entry on dense repeat rules now says what was decided (§3.3) and covers §4.4. The entry asking for this provider is gone.

## 7. Manual testing for this branch

Run the setup in `docs/manual-tests/icloud-provider.md` first. Rows 1 to 8 use an invented iCloud and need no account or network.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | A pull reads every event calendar and leaves reminder lists out. It only reads, moves to the account's numbered host, and limits each network wait to 30 seconds | `. "$TEMP/miles-pr322/env.sh"; check pull` | `Gym complete 1`, `Home complete 1`, `sent: 8 ['PROPFIND', 'REPORT']`, `hosts: ['caldav.icloud.com', 'p07-caldav.icloud.com']`, `timeouts: {30}`. `Reminders` doesn't appear | cli | ✅ auto: Gym and Home complete 1, sent 8 PROPFIND/REPORT, both icloud hosts, timeouts {30}, no Reminders |
| 2 | A refused password, a refused request and an unavailable server give three different failures, and none is retried | `. "$TEMP/miles-pr322/env.sh"; check failures` | `log: miles.calendar.icloud.provider: the icloud pull failed: stage=list_calendars category=auth_failed error=AuthorizationError status=401`, `failed: auth_failed AuthorizationError`, `log: miles.calendar.icloud.provider: the icloud pull failed: stage=list_calendars category=rejected error=AuthorizationError status=403`, `failed: rejected AuthorizationError`, `log: miles.calendar.icloud.provider: the icloud pull failed: stage=list_calendars category=unreachable error=PropfindError status=503`, `failed: unreachable PropfindError`. Each `failed:` line is followed by `sent: 3 ['PROPFIND']` | cli | ✅ auto: 401 auth_failed, 403 rejected, 503 unreachable, log lines as written, sent 3 PROPFIND each |
| 3 | One failing calendar is marked incomplete and the others are still read | `. "$TEMP/miles-pr322/env.sh"; check one-bad` | `log: miles.calendar.icloud.provider: an icloud calendar failed: calendar=2 name='Gym' stage=request_events category=unreachable error=HTTPError status=500`, `Gym incomplete 0`, `Home complete 1`, `sent: 8 ['PROPFIND', 'REPORT']` | cli | ✅ auto: calendar=2 'Gym' HTTPError status=500, Gym incomplete 0, Home complete 1, sent 8 |
| 4 | Nothing is sent to another host, over plain HTTP, or to a host that only ends in the same letters | `. "$TEMP/miles-pr322/env.sh"; check hosts` | Three times: `log: miles.calendar.icloud.provider: the icloud pull failed: stage=list_calendars category=rejected error=RefusedAddress status=none`, `failed: rejected RefusedAddress`, `sent: 2 ['PROPFIND']`, `reached: False` | cli | ✅ auto: three RefusedAddress failures, sent 2 PROPFIND and reached False each time |
| 5 | An account that lists no calendars is a failure, not an empty account | `. "$TEMP/miles-pr322/env.sh"; check empty` | `log: miles.calendar.icloud.provider: the icloud pull failed: stage=list_calendars category=rejected error=NoCalendars status=207`, `failed: rejected NoCalendars`, `sent: 3 ['PROPFIND']` | cli | ✅ auto: NoCalendars status=207, failed rejected, sent 3 PROPFIND |
| 6 | Two very dense repeat rules make only their own calendar incomplete, and an ordinary daily rule is read | `. "$TEMP/miles-pr322/env.sh"; check dense` | Twice: `log: miles.calendar.icloud.provider: an icloud calendar failed: calendar=2 name='Gym' stage=parse_events category=rejected error=UnreadableCalendarText cause=ValueError status=none`, `Gym incomplete 0`, `Home complete 1`, `sent: 8 ['PROPFIND', 'REPORT']`. Then `Gym complete 2`, `Home complete 1`, `sent: 8 ['PROPFIND', 'REPORT']` | cli | ✅ auto: both dense rules left only Gym incomplete (ValueError); daily rule gave Gym complete 2, Home complete 1 |
| 7 | A failure and the libraries' warnings are logged without server text, even at debug level, and other warnings are logged as written | `. "$TEMP/miles-pr322/env.sh"; check quiet` | `log: root: icloud library message, text withheld: logger=root level=INFO at=response._init_from_response:420 error=XMLSyntaxError status=none`, `log: miles.calendar.icloud.provider: an icloud calendar failed: calendar=2 name='Gym' stage=read_answer category=rejected error=XMLSyntaxError status=207`, `Gym incomplete 0`, `Home complete 1`, `sent: 8 ['PROPFIND', 'REPORT']`, `log: urllib3_future.connectionpool: icloud library message, text withheld: logger=urllib3_future.connectionpool level=WARNING at=check.<module>:61 error=none status=none`, `log: root: ordinary warning`. Neither `secret-body` nor `secret-address` appears | cli | ✅ auto: library text withheld, ordinary warning as written, neither secret-body nor secret-address in output |
| 8 | iCloud is built only when both settings are set, and its library isn't loaded before that | `. "$TEMP/miles-pr322/env.sh"; imports` | `[] caldav loaded: False`, then `['icloud'] caldav loaded: True` | cli | ✅ auto: [] with caldav loaded False, then ['icloud'] with True |
| 9 | **Owner only, real Apple account.** The first real pull works | Follow the iCloud part of `docs/setup/calendar-credentials.md`, start MILES normally, open **Calendar** and press `r` | The `personal · icloud` line shows `updated` and the time. Events from every iCloud calendar appear, the same as in Apple's Calendar app. Reminder lists don't, and invites you declined don't. Nothing in Apple's Calendar changed | human | ✅ owner: pull and refresh worked, the events matched Apple's Calendar app. Not tested: that a declined invite is left out |
| 10 | **Owner only, real Apple account.** A wrong password is reported. Do this once only: repeated tries could make Apple lock the password | Change one letter of `MILES_ICLOUD_APP_PASSWORD` in `.env`, restart MILES, open **Calendar** and press `r`. Then put the right password back, restart, open **Calendar** and press `r` again | The `personal · icloud` line says `the sign-in was refused`. After the right password is back, it shows `updated` and the time | human | ✅ owner: one attempt with a wrong password was refused (`auth_failed`, 401) and not retried, stored events were kept, and the right password showed `updated` again |

### Verification run

- Commit: 4012de0e · Date: 2026-12-27 · Result: PASS
- ✅ 8 · ❌ 0 · 👤 2 (of which 0 were automatable rows that could not run)
- Rows 9 and 10: run by the owner with a real account on 2026-12-27, on commit 93fe5585, with a temporary database. Both passed. Whether a declined invite is left out was not tested; it stays in `docs/TODO.md`.

## 8. Ready to merge? / Suggested further changes?

Ready once rows 1 to 8 pass and the owner has done the review in §1.1. No change is required first. Rows 9 and 10 need real iCloud credentials and don't block the merge.

## Cloud handoff
Issue: #169
PR: #322
Branch: feat/issue-169-icloud-caldav
Base: main
Plan: plan/issue-169-icloud-caldav.md
Reviewed: 3a51a94417be46a299379d4adc459c1c7d92c6d1
Needs Verify: none
