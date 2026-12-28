# Manual iCloud Provider Testing (dev/test-only)

Covers reading an iCloud account's calendars, `src/miles/calendar/icloud/gateway.py` and `provider.py` (PR #322, issue #169). Reading the event text itself is in section 60 of [`TESTING_AND_EVALUATION.md`](../TESTING_AND_EVALUATION.md).

Rows 1 to 8 need no Apple account or network: the real library talks to an invented iCloud (`tests/fake_icloud.py`). Rows 9 and 10 are for the owner, with a real account, and nothing else proves the real service works.

Run this once in Git Bash from the worktree root, after `npm run setup`. It should print `ready`.

```bash
mkdir -p "$TEMP/miles-pr322"
cat > "$TEMP/miles-pr322/check.py" <<'EOF'
import logging
import sys
from datetime import UTC, date

sys.path.insert(0, "tests")
from fake_icloud import HOME, Calendar, FakeICloud, event_response
from pydantic import SecretStr

from miles.calendar.icloud.provider import ICloudProvider
from miles.calendar.model import ProviderError, Window

logging.basicConfig(level=logging.DEBUG, stream=sys.stdout, format="log: %(name)s: %(message)s")
WINDOW = Window(start=date(2031, 3, 1), end=date(2031, 6, 1))


def server(**more):
    return FakeICloud(calendars={
        "home": Calendar("Home", (event_response("home", "one"),)),
        "gym": Calendar("Gym", (event_response("gym", "two"),)),
        "tasks": Calendar("Reminders", components=("VTODO",)),
    }, **more)


def pull(fake):
    provider = ICloudProvider(SecretStr("made-up-user"), SecretStr("made-up-pass"),
                              client_factory=fake.client, zone=UTC)
    try:
        for c in sorted(provider.pull(WINDOW), key=lambda c: c.name):
            print(c.name, "complete" if c.complete else "incomplete", len(c.events))
    except ProviderError as error:
        print("failed:", error.category, error.error_class)
    print("sent:", len(fake.requests), sorted({r.method for r in fake.requests}))


what = sys.argv[1]
if what == "pull":
    fake = server()
    pull(fake)
    print("hosts:", sorted({r.url.split("/")[2] for r in fake.requests}))
    print("timeouts:", {r.timeout for r in fake.requests})
elif what == "failures":
    for status in (401, 403, 503):
        pull(server(answers={("PROPFIND", HOME): (status, "")}))
elif what == "one-bad":
    pull(server(answers={("REPORT", f"{HOME}gym/"): (500, "")}))
elif what == "hosts":
    for home in ("https://other.invalid", "http://p07-caldav.icloud.com", "https://noticloud.com"):
        fake = server(home=home + HOME)
        pull(fake)
        print("reached:", any(r.url.startswith(home) for r in fake.requests))
elif what == "empty":
    pull(FakeICloud())
elif what == "dense":
    for rule in ("FREQ=SECONDLY", "FREQ=DAILY;BYMINUTE=0,30", "FREQ=DAILY;COUNT=2"):
        fake = server()
        fake.calendars["gym"].events = (event_response("gym", "x", "DTSTART:20310310T090000Z", f"RRULE:{rule}"),)
        pull(fake)
elif what == "quiet":
    fake = server(answers={("REPORT", f"{HOME}gym/"): (207, "secret-body <not xml")})
    pull(fake)
    logging.getLogger("urllib3_future.connectionpool").warning("secret-address")
    logging.warning("ordinary warning")
EOF
cat > "$TEMP/miles-pr322/imports.py" <<'EOF'
import sys
from pathlib import Path

from miles.calendar.providers import build_providers
from miles.calendar.sources import check_sources
from miles.config import Settings

for pair in ((None, None), ("made-up-user", "made-up-pass")):
    s = Settings(_env_file=None, private_dir=Path(sys.argv[1]), icloud_username=pair[0], icloud_app_password=pair[1])
    print([p.source for p in build_providers(s, check_sources(s))], "caldav loaded:", "caldav" in sys.modules)
EOF
cat > "$TEMP/miles-pr322/env.sh" <<EOF
cd "$(cygpath -m "$PWD")"
EOF
cat >> "$TEMP/miles-pr322/env.sh" <<'EOF'
unset VIRTUAL_ENV
check() { .venv/Scripts/python "$TEMP/miles-pr322/check.py" "$1"; }
imports() { .venv/Scripts/python "$TEMP/miles-pr322/imports.py" "$TEMP/miles-pr322/private"; }
EOF
echo ready
```

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | A pull reads every event calendar and leaves reminder lists out. It only reads, moves to the account's numbered host, and limits each network wait to 30 seconds | `. "$TEMP/miles-pr322/env.sh"; check pull` | `Gym complete 1`, `Home complete 1`, `sent: 8 ['PROPFIND', 'REPORT']`, `hosts: ['caldav.icloud.com', 'p07-caldav.icloud.com']`, `timeouts: {30}`. `Reminders` doesn't appear | cli |
| 2 | A refused password, a refused request and an unavailable server give three different failures, and none is retried | `. "$TEMP/miles-pr322/env.sh"; check failures` | `log: miles.calendar.icloud.provider: the icloud pull failed: stage=list_calendars category=auth_failed error=AuthorizationError status=401`, `failed: auth_failed AuthorizationError`, `log: miles.calendar.icloud.provider: the icloud pull failed: stage=list_calendars category=rejected error=AuthorizationError status=403`, `failed: rejected AuthorizationError`, `log: miles.calendar.icloud.provider: the icloud pull failed: stage=list_calendars category=unreachable error=PropfindError status=503`, `failed: unreachable PropfindError`. Each `failed:` line is followed by `sent: 3 ['PROPFIND']` | cli |
| 3 | One failing calendar is marked incomplete and the others are still read | `. "$TEMP/miles-pr322/env.sh"; check one-bad` | `log: miles.calendar.icloud.provider: an icloud calendar failed: calendar=2 name='Gym' stage=request_events category=unreachable error=HTTPError status=500`, `Gym incomplete 0`, `Home complete 1`, `sent: 8 ['PROPFIND', 'REPORT']` | cli |
| 4 | Nothing is sent to another host, over plain HTTP, or to a host that only ends in the same letters | `. "$TEMP/miles-pr322/env.sh"; check hosts` | Three times: `log: miles.calendar.icloud.provider: the icloud pull failed: stage=list_calendars category=rejected error=RefusedAddress status=none`, `failed: rejected RefusedAddress`, `sent: 2 ['PROPFIND']`, `reached: False` | cli |
| 5 | An account that lists no calendars is a failure, not an empty account | `. "$TEMP/miles-pr322/env.sh"; check empty` | `log: miles.calendar.icloud.provider: the icloud pull failed: stage=list_calendars category=rejected error=NoCalendars status=207`, `failed: rejected NoCalendars`, `sent: 3 ['PROPFIND']` | cli |
| 6 | Two very dense repeat rules make only their own calendar incomplete, and an ordinary daily rule is read | `. "$TEMP/miles-pr322/env.sh"; check dense` | Twice: `log: miles.calendar.icloud.provider: an icloud calendar failed: calendar=2 name='Gym' stage=parse_events category=rejected error=UnreadableCalendarText cause=ValueError status=none`, `Gym incomplete 0`, `Home complete 1`, `sent: 8 ['PROPFIND', 'REPORT']`. Then `Gym complete 2`, `Home complete 1`, `sent: 8 ['PROPFIND', 'REPORT']` | cli |
| 7 | A failure and the libraries' warnings are logged without server text, even at debug level, and other warnings are logged as written | `. "$TEMP/miles-pr322/env.sh"; check quiet` | `log: root: icloud library message, text withheld: logger=root level=INFO at=response._init_from_response:420 error=XMLSyntaxError status=none`, `log: miles.calendar.icloud.provider: an icloud calendar failed: calendar=2 name='Gym' stage=read_answer category=rejected error=XMLSyntaxError status=207`, `Gym incomplete 0`, `Home complete 1`, `sent: 8 ['PROPFIND', 'REPORT']`, `log: urllib3_future.connectionpool: icloud library message, text withheld: logger=urllib3_future.connectionpool level=WARNING at=check.<module>:61 error=none status=none`, `log: root: ordinary warning`. Neither `secret-body` nor `secret-address` appears | cli |
| 8 | iCloud is built only when both settings are set, and its library isn't loaded before that | `. "$TEMP/miles-pr322/env.sh"; imports` | `[] caldav loaded: False`, then `['icloud'] caldav loaded: True` | cli |
| 9 | **Owner only, real Apple account.** The first real pull works | Follow the iCloud part of `docs/setup/calendar-credentials.md`, start MILES normally, open **Calendar** and press `r` | The `personal · icloud` line shows `updated` and the time. Events from every iCloud calendar appear, the same as in Apple's Calendar app. Reminder lists don't, and invites you declined don't. Nothing in Apple's Calendar changed | human |
| 10 | **Owner only, real Apple account.** A wrong password is reported. Do this once only: repeated tries could make Apple lock the password | Change one letter of `MILES_ICLOUD_APP_PASSWORD` in `.env`, restart MILES, open **Calendar** and press `r`. Then put the right password back, restart, open **Calendar** and press `r` again | The `personal · icloud` line says `the sign-in was refused`. After the right password is back, it shows `updated` and the time | human |
