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
- [ ] **Password or calendar text in a log.** `make_library_logs_safe`, `_withhold` and `_call` in the same file, `_label` and `_log_failure` in `provider.py`, and the warning filter near the top of `parse.py`. Review found leaks here in both cycles (§4.1, §5).
- [ ] **Real calendar changed.** The gateway sends only `PROPFIND` and `REPORT`, which are both reads.

Decisions to confirm:

- [ ] What counts as a failure (§3.2).
- [ ] Very dense repeat rules (§3.3).
- [ ] What the log says about a failure, and when a calendar's name is left out (§3.4).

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

Everything planned was built. The logging changed twice. After the first review the libraries' log lines were silenced. The owner rejected that, because errors couldn't be diagnosed, so the plan was updated and the logging now works as in §3.4 and §4.1.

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

### 3.4 What the log says when iCloud fails

- **Component:** MILES's log, which matters only when something goes wrong. Calendar's own messages are unchanged.
- **Before:** in this PR's first version, one short line with the kind of failure, and nothing from the libraries.
- **After:** one line per failure, with the calendar's number and name, the stage that failed, the category, the error class and the HTTP status. For example: `an icloud calendar failed: calendar=2 name='Gym' stage=request_events category=unreachable error=HTTPError status=500`. If the whole pull fails, the line starts with `the icloud pull failed`, and names a calendar only if one caused it. Library warnings are in the log too, without their text but with where they came from (§4.1).
- **Never logged:** the Apple ID, the password, calendar addresses, event text and server replies.
- **Chosen by:** the owner. `ASSUMED:` by the planner: the name is left out, and only the number kept, when it looks like an address or phone number or contains part of the sign-in. Other names are logged, cut at 60 characters.

## 4. Technical notes and risks

### 4.1 Library warnings without their text

The iCloud library and the HTTP libraries under it can put calendar addresses and server text in their log lines. MILES replaces the text of each line with the logger, the level, the place in the library's code, the error class and the status. It replaces all the text because searching free text for private parts would miss some. Tests check that private text doesn't get through. If a leak remained, calendar text or an address would sit in a log on this computer, and reverting the PR wouldn't remove it.

Limits to know:

- A library warning says where it was raised, not what it said. `docs/TODO.md` says how to see the full text for one local run.
- It has a status only if its error carries one (`ASSUMED:` by the planner). MILES's own failure line has the status of the last answer, if there was one.
- The replacement sits where Python creates every log record (a log record factory), so it runs for the whole process. Only the iCloud libraries' records are changed. Google's `urllib3` warnings are no longer hidden.
- Python's separate `warnings` output isn't covered in general. The one `icalendar` warning known to print an invite's zone name is hidden for the whole process. A future library version could add another, so recheck when upgrading.
- Retry records from `urllib3_future` keep a host name in an extra attribute. No log format in MILES prints it.
- If closing the connection fails while another failure is being handled, the log and Calendar show the closing error, not the first one.

All of these except the status limit and the process-wide replacement are in `docs/TODO.md`. The code explains the replacement.

### 4.2 Gaps in the host check

- Certificate checks that the HTTP library makes by itself aren't covered. They carry no password.
- A proxy set on the computer sees where the traffic goes.
- A `.netrc` entry for an `icloud.com` host could replace the password only after a redirected `GET`, which the gateway never sends.

All three are in `docs/TODO.md`.

### 4.3 Not proven against Apple

The tests run the real library against an invented iCloud placed at the HTTP level (`ASSUMED:` by the planner, as it proves more than replacing the whole client). If that imitation is wrong about Apple, pulls would fail or miss events until fixed. Rows 9 and 10 are the only real check, and they are pending.

### 4.4 A slow rule that is still accepted

A repeat rule that can never match, such as hourly on 30 February, can hold up a pull for over 15 seconds. It is in `docs/TODO.md`.

### 4.5 A small mislabel, found while writing this summary

If iCloud's list request fails with a 5xx answer that claims to be XML but is broken, Calendar says the answer couldn't be read instead of that iCloud couldn't be reached. No events are lost. Not fixed; it is in `docs/TODO.md`.

### 4.6 An event file with an unusual name is skipped

iCloud's answer can list the calendar itself next to its events, and `_event_texts` in `gateway.py` skips that entry. An event file whose name starts with `#` or `?` (sent as `%23` or `%3F`) is mistaken for it and skipped too, while its calendar still counts as complete. So the event is missing from MILES, or deleted from its stored copy. The event in iCloud isn't touched. The thorough review found this by reading, and the cloud orchestrator confirmed it by running it against the invented iCloud. Such names are very unlikely on iCloud. Suggested fix: apply the "calendar itself" skip only when `result.calendar_data` is empty. Not fixed; it is in `docs/TODO.md`.

### 4.7 The timeout is per network wait

The 30 seconds limit each wait for the network, not the whole request. A server that sends data very slowly can make a pull take longer. It is in `docs/TODO.md`.

### 4.8 A deprecated library call

The gateway reads a calendar's name with `calendar.name`, which `caldav` has deprecated. `get_display_name()` replaces it. If a later version removes the old name before MILES changes, iCloud pulls would fail. It is in `docs/TODO.md`.

## 5. Check before merging

- The checklist in §1.1.
- **Decide on the skipped event file in §4.6.** This is still open: you were asked and haven't answered yet. It doesn't block the merge, but you can ask for the small fix first.
- Review ran in two cycles.
  - First cycle, three rounds: round 1 was declined because library log lines leaked addresses and server text. Rounds 2 and 3 approved. Round 3 was a fresh, thorough review and found the gaps in §4.6 to §4.8.
  - Second cycle, after the owner's logging change: round 1 was declined for two leaks. An `icalendar` warning printed an invite's zone name, and the loggers of the HTTP/2 and HTTP/3 libraries weren't covered. Round 2 approved the fixes (b7bceae), then the merge of `main` (ea004e0).
- The cloud orchestrator reran the commands of rows 1 to 8 on Linux at b7bceae against the invented iCloud, and the output matched the table in §7. This was not the Verify stage, so the rows stay pending.

## 6. Docs updated

- `docs/manual-tests/icloud-provider.md`: new, the rows in §7 with their setup.
- `docs/architecture.md`: which module may import the iCloud library, where iCloud reading lives, what its errors carry, and that both providers are now built.
- `docs/TESTING_AND_EVALUATION.md`: section 60 no longer says that nothing uses the parser.
- `docs/TODO.md`: the decisions in §3.2, the mislabel in §4.5, the gaps in §4.6 to §4.8, the logging limits in §4.1, the calendar name choice in §3.4, and a corrected `.netrc` note. The build had already added the other follow-ups.

## 7. Manual testing for this branch

Run the setup in `docs/manual-tests/icloud-provider.md` first. Rows 1 to 8 use an invented iCloud and need no account or network.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | A pull reads every event calendar and leaves reminder lists out. It only reads, moves to the account's numbered host, and limits each network wait to 30 seconds | `. "$TEMP/miles-pr322/env.sh"; check pull` | `Gym complete 1`, `Home complete 1`, `sent: 8 ['PROPFIND', 'REPORT']`, `hosts: ['caldav.icloud.com', 'p07-caldav.icloud.com']`, `timeouts: {30}`. `Reminders` doesn't appear | cli | pending |
| 2 | A refused password, a refused request and an unavailable server give three different failures, and none is retried | `. "$TEMP/miles-pr322/env.sh"; check failures` | `log: miles.calendar.icloud.provider: the icloud pull failed: stage=list_calendars category=auth_failed error=AuthorizationError status=401`, `failed: auth_failed AuthorizationError`, `log: miles.calendar.icloud.provider: the icloud pull failed: stage=list_calendars category=rejected error=AuthorizationError status=403`, `failed: rejected AuthorizationError`, `log: miles.calendar.icloud.provider: the icloud pull failed: stage=list_calendars category=unreachable error=PropfindError status=503`, `failed: unreachable PropfindError`. Each `failed:` line is followed by `sent: 3 ['PROPFIND']` | cli | pending |
| 3 | One failing calendar is marked incomplete and the others are still read | `. "$TEMP/miles-pr322/env.sh"; check one-bad` | `log: miles.calendar.icloud.provider: an icloud calendar failed: calendar=2 name='Gym' stage=request_events category=unreachable error=HTTPError status=500`, `Gym incomplete 0`, `Home complete 1`, `sent: 8 ['PROPFIND', 'REPORT']` | cli | pending |
| 4 | Nothing is sent to another host, over plain HTTP, or to a host that only ends in the same letters | `. "$TEMP/miles-pr322/env.sh"; check hosts` | Three times: `log: miles.calendar.icloud.provider: the icloud pull failed: stage=list_calendars category=rejected error=RefusedAddress status=none`, `failed: rejected RefusedAddress`, `sent: 2 ['PROPFIND']`, `reached: False` | cli | pending |
| 5 | An account that lists no calendars is a failure, not an empty account | `. "$TEMP/miles-pr322/env.sh"; check empty` | `log: miles.calendar.icloud.provider: the icloud pull failed: stage=list_calendars category=rejected error=NoCalendars status=207`, `failed: rejected NoCalendars`, `sent: 3 ['PROPFIND']` | cli | pending |
| 6 | Two very dense repeat rules make only their own calendar incomplete, and an ordinary daily rule is read | `. "$TEMP/miles-pr322/env.sh"; check dense` | Twice: `log: miles.calendar.icloud.provider: an icloud calendar failed: calendar=2 name='Gym' stage=parse_events category=rejected error=UnreadableCalendarText cause=ValueError status=none`, `Gym incomplete 0`, `Home complete 1`, `sent: 8 ['PROPFIND', 'REPORT']`. Then `Gym complete 2`, `Home complete 1`, `sent: 8 ['PROPFIND', 'REPORT']` | cli | pending |
| 7 | A failure and the libraries' warnings are logged without server text, even at debug level, and other warnings are logged as written | `. "$TEMP/miles-pr322/env.sh"; check quiet` | `log: root: icloud library message, text withheld: logger=root level=INFO at=response._init_from_response:420 error=XMLSyntaxError status=none`, `log: miles.calendar.icloud.provider: an icloud calendar failed: calendar=2 name='Gym' stage=read_answer category=rejected error=XMLSyntaxError status=207`, `Gym incomplete 0`, `Home complete 1`, `sent: 8 ['PROPFIND', 'REPORT']`, `log: urllib3_future.connectionpool: icloud library message, text withheld: logger=urllib3_future.connectionpool level=WARNING at=check.<module>:61 error=none status=none`, `log: root: ordinary warning`. Neither `secret-body` nor `secret-address` appears | cli | pending |
| 8 | iCloud is built only when both settings are set, and its library isn't loaded before that | `. "$TEMP/miles-pr322/env.sh"; imports` | `[] caldav loaded: False`, then `['icloud'] caldav loaded: True` | cli | pending |
| 9 | **Owner only, real Apple account.** The first real pull works | Follow the iCloud part of `docs/setup/calendar-credentials.md`, start MILES normally, open **Calendar** and press `r` | The `personal · icloud` line shows `updated` and the time. Events from every iCloud calendar appear, the same as in Apple's Calendar app. Reminder lists don't, and invites you declined don't. Nothing in Apple's Calendar changed | human | 👤 human |
| 10 | **Owner only, real Apple account.** A wrong password is reported. Do this once only: repeated tries could make Apple lock the password | Change one letter of `MILES_ICLOUD_APP_PASSWORD` in `.env`, restart MILES and open **Calendar**. Then put the right password back and restart | The `personal · icloud` line says `the sign-in was refused`. After the right password is back, it shows `updated` and the time | human | 👤 human |

### Verification run

- Skipped (--skip-verify: cloud run; Verify runs on the laptop)

## 8. Ready to merge? / Suggested further changes?

Ready once rows 1 to 8 pass and the owner has done the review in §1.1. No change is required first; the fix in §4.6 is optional. Rows 9 and 10 need real iCloud credentials and don't block the merge.

## Cloud handoff
Issue: #169
PR: #322
Branch: feat/issue-169-icloud-caldav
Base: main
Plan: plan/issue-169-icloud-caldav.md
Reviewed: ea004e0d5eb063028df12c831fabfeefbbd1dc7c
Needs Verify: none
