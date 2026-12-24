# iCloud CalDAV provider (issue #169, T15)

## Source

Issue #169 (epic #5). `plan/epics/issue-5-calendar/scope.md` §2.7 "iCloud
behaviour", §3.5 "Contract", "iCloud" and "Library logging", §3.9, §6.1 items 2
and 6, §6.8 items 34 to 36, 43 and 48, NFR 1 to 3.

## Acceptance criteria

From the issue:

- A gateway module, the only importer of `caldav`: builds the client with the explicit address `https://caldav.icloud.com`, username and password (never the library's helpers that read environment variables or a config file); lists the calendars that hold events; fetches one calendar's events overlapping the window as iCalendar text. Reading only.
- It refuses to send anything to a host that isn't `icloud.com` or a subdomain over HTTPS, removes `PYTHON_CALDAV_COMMDUMP` from the environment before any request, and uses a timeout of at most 30 seconds.
- The provider: gateway plus the T14 parser; `auth_failed`, `unreachable` and `rejected` categories with class name only; a failing calendar comes back `complete: false`. Library loggers at `WARNING`.
- The factory builds it when iCloud is configured. Import pins updated.
- `docs/TODO.md`: what of the host rule the library gives no hook for, and the proxy and `.netrc` note.
- A guard test reads the gateway's source and fails on any writing or deleting method (`save`, `save_event`, `add_event`, `delete`, `put`, `set_properties`, `make_calendar`).
- An address on another host or over plain HTTP is refused before use.
- Refused sign-in gives `auth_failed`; one failing calendar doesn't fail the source.
- Marker username and password appear in no log, error or status. With iCloud not configured, `caldav` is never imported.
- An owner-run row (real credentials) is listed; it doesn't block merging.

Added:

- An answer that isn't a complete multistatus never counts as a complete, empty
  calendar or account (NFR 4: it would delete stored events).

## Approach

- `calendar/icloud/gateway.py`: a `DAVClient` with explicit values, RFC 6764
  discovery off (it sends requests outside the session), `auth_type="basic"`
  (so a `.netrc` entry can't replace the password on the first request) and
  HTTP multiplexing off (so redirects go through `session.send`). The host rule
  wraps `session.send`, which every request and redirect passes.
- Events are asked for with a `calendar-query` REPORT built here, not with
  `Calendar.search()`, which drops objects it can't load without saying so.
- `error.debug_dump_communication` is also cleared: the library reads the
  variable once, at import.
- `calendar/icloud/provider.py`: the gateway plus `parse_events`.
- Logging, the owner's decision (it replaces silencing the libraries): a failure
  must be diagnosable from the log, and no Apple ID, password, calendar address,
  event text or server reply may reach it. MILES logs one line per failure with
  the calendar's place and name, the stage, the category, the error's class name
  and the HTTP status. Status and UI still get the category and class name only.
- Library records keep their logger and level, and their text is replaced by
  where they were logged from, the exception's class name and status. An
  allowlist, because redacting free text misses things. It's done in the log
  record factory: a logger's filter isn't run for child loggers, and `caldav`
  also writes to the root logger. A handler prints them when no log is set up,
  because the libraries' own do-nothing handlers would swallow them.
- `urllib3`'s records are left alone: iCloud uses the separate `urllib3_future`,
  and `urllib3` carries Google's warnings. It is still held at `WARNING`.
- `urllib3_future` also uses `jh2` (HTTP/2) and `qh3` (HTTP/3, whose loggers are
  `quic` and `http3`). Their records are treated like the other libraries'.
  `charset_normalizer` and `icalendar_searcher` are only held at `WARNING`: only
  their lower levels can quote what they read.
- `icalendar` warns, through `warnings` and not `logging`, with an invite's zone
  name. `parse.py` ignores that one category for the whole process, because
  `warnings.catch_warnings` isn't safe across threads.
- `parse.py`: `UnreadableCalendarText` also says the class name of its cause.
- `parse.py`: refuse the very dense repeat rules (`docs/TODO.md` asks T15 to
  settle this).
- Tests use the real `DAVClient` with a stand-in transport that records every
  request and fails on anything but `PROPFIND` and `REPORT`, so the library's
  own behaviour is tested too.

## Assumptions

- ASSUMED: a repeat rule with `FREQ=SECONDLY` or `FREQ=MINUTELY`, or with more than one `BYSECOND` or `BYMINUTE` value, is unreadable, which leaves its calendar incomplete (because expanding one can stall every pull, and real calendars don't use them). Flagged for review.
- ASSUMED: an account whose calendar list comes back empty is `rejected` (because a real account always lists at least one collection, and believing it would delete everything stored).
- ASSUMED: a 401 is `auth_failed` and a 403 is `rejected` (because only a 401 says the password was refused).
- ASSUMED: a calendar's name is left out of the log, and only its place in the list kept, when it has `@ / \ : %`, seven or more digits, the part of the Apple ID before `@` or the password; otherwise it is cut at 60 characters (because the server chooses it). Flagged for review.
- ASSUMED: library records don't carry an HTTP status unless their exception does (because nothing else in them says it reliably).
- ASSUMED: the stand-in that records calls sits at the HTTP transport, under the real client (because it proves more than replacing the client).
